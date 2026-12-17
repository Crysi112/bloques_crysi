#!/usr/bin/env python3
"""Banco de pruebas MIJA-CD (Prieto Talavera, 2026).

Modelo promediado del convertidor Boost + batería con diodo unidireccional
(i_a >= 0) acoplado a la máquina de inducción qd0.  No hay calibraciones
particulares del caso: solo parámetros de placa y el rozamiento viscoso del
acople mecánico.

Dinámica del eje (Fig. 4.3):
    J_eq dw/dt = Te_MIJA - |Te_PMDC| - B_eq w - T_f sign(w)

Los bloques de máquina y `EjeMecanico` aceptan B (viscoso) y T_f (Coulomb)
opcionales con valor por defecto 0.0.  Aquí T_f = 0 y B_eq = B_acop.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from bloques_crysi.bloques import (
    EjeMecanico, FuenteConstante, FuenteEscalon, FuenteTabla,
    FuenteTrifasica, Ganancia, Integrador, MedidorPotencia, Multiplicador,
    PID, Saturar, Suma,
)
from bloques_crysi.maquinas import MaquinaInduccion
from bloques_crysi.potencia import BoostConmutadoPWM
from bloques_crysi.modelo import Modelo
from bloques_crysi.scope import Scope

# --- Tabla 4.1 / 4.3 / 4.4 -------------------------------------------------
RS, RR, LM, LLS, LLR, POLOS = 12.45, 9.58, 0.415, 0.040, 0.040, 4
J_MIJA, F_MIJA = 0.0022, 0.00085          # inercia y fricción viscosa de la MIJA
K_ACOPLE = 0.001405                        # Gain de acople en TODOv2025.slx
B_EQ = F_MIJA + K_ACOPLE                   # 0.002255 N·m·s/rad
RA, KT = 0.295, 0.1098
J_EQ = J_MIJA                              # PMDC en Speed w: no aporta inercia
L_EQ = 0.0015 + 0.000436                   # L_boost + L_armadura
RI, VOCV, VF = 0.018, 38.78, 0.7           # batería Rint + caída del diodo
KPC, KIC = 0.145, 98.3333
KPP, KIP = 0.0010, 0.3588
I_MIN, I_MAX = 0.0, 17.8
V_MIN, V_MAX = 0.0, 46.0
D_MAX, V_BUS = 0.95, 44.0
FSW = 5.0e3                                # conmutación de la tesis (5 kHz)
WM0 = 184.2                                # 1759 RPM (punto de 100 W)
TH0 = 172.32
DT = 1e-6
PI_TS = 1e-6                               # SampleTime de los PID en TODOv2025.slx
V_AC = 169.14                              # Amplitud de fase de la red en TODOv2025.slx
FASE_AC = np.pi / 6.0
T_ARRANQUE_AC = 1.0                        # curva_muy_suave(t) en TODOv2025.slx
T_INICIO_ANALISIS = 2.8                    # ventana de la tesis [2.8, 5] / [2.8, 27]

# Perfil hospitalario de la tesis (perfilEscalon.m): perfil_dia normalizado
# al rango físico [100, 175] W; t < 2 s en vacío, rampa 2-3 s y curva en 3-27 s.
_PERFIL_DIA = np.array([
    47.69, 45.34, 44.64, 42.04, 68.04, 77.07,
    168.30, 161.47, 239.66, 238.47, 256.31, 268.29,
    284.08, 290.24, 291.71, 285.48, 250.93, 197.30,
    145.64, 135.23, 107.11, 117.65, 91.79, 82.19,
])
_DATOS_HOSPITAL = ((_PERFIL_DIA - _PERFIL_DIA.min())
                   / (_PERFIL_DIA.max() - _PERFIL_DIA.min())
                   * (175.0 - 100.0) + 100.0)
PUNTOS_HOSPITAL = (
    [(0.0, 100.0), (1.0, 100.0), (2.0, 100.0)]
    + [(3.0 + i, float(v)) for i, v in enumerate(_DATOS_HOSPITAL)]
    + [(27.0, float(_DATOS_HOSPITAL[-1]))]
)

# Validación de discontinuidades: 175 W (CCM) -> 70 W (DCM) -> 0 W
# (bloqueo del diodo) -> 175 W (CCM).
PUNTOS_REGIMEN = [
    (0.0, 175.0), (1.5, 175.0), (2.0, 70.0), (4.0, 70.0),
    (4.5, 0.0), (6.0, 0.0), (6.5, 175.0), (8.0, 175.0),
]


# Ventana de posprocesamiento: un periodo de conmutación del Boost
N_T_SW = int(round(1.0 / (FSW * DT)))
N_MOVMEAN = 2 * N_T_SW                     # movmean(..., ventana*2) de los scripts


def _construir(perfil: str, t_paso: float = 3.0,
               p0: float = 100.0, p1: float = 175.0):
    """Arma el modelo MIJA-CD con Boost conmutado PWM. Devuelve (modelo, scopes, referencias)."""
    m = Modelo(dt=DT, metodo="rk4", max_iter=50, tol=1e-9, w_opt=1.0)

    red = m.add(FuenteTrifasica("red", V_AC, 60.0, FASE_AC, T_ARRANQUE_AC,
                                suavizado=True))
    mija = m.add(MaquinaInduccion(
        "mija", rs=RS, rr=RR, Lm=LM, Lls=LLS, Llr=LLR, P=POLOS,
        J=J_MIJA, Bm=0.0, mecanica_interna=False,
        estados_iniciales=[0.0]*6, Rc=np.inf))
    eje = m.add(EjeMecanico("eje", 2, J_EQ, B_EQ, WM0, TH0))
    tl = m.add(FuenteConstante("tl", 0.0))          # sin par de carga extra

    # --- lado DC conmutado (Boost PWM + batería + PMDC) --------------------
    boost = m.add(BoostConmutadoPWM(
        "boost", L_boost=1.5e-3, La=436e-6, Ra=0.295,
        C=470e-6, R_bat=0.018, V_f_diodo=0.7,
        fsw=5000.0, dt=DT))
    boost.estados_iniciales = [0.0, VOCV]
    
    Ea = m.add(Ganancia("Ea", KT))
    Te = m.add(Ganancia("Te", -KT))                 # generador
    Vocv = m.add(FuenteConstante("Vocv", VOCV))

    # Control en cascada
    if perfil == "escalon":
        P_ref = m.add(FuenteEscalon("P_ref", valor_final=p1, t_paso=t_paso,
                                    valor_inicial=p0))
    elif perfil == "hospital":
        P_ref = m.add(FuenteTabla("P_ref", PUNTOS_HOSPITAL, interpolar=True))
    elif perfil == "regimen":
        P_ref = m.add(FuenteTabla("P_ref", PUNTOS_REGIMEN, interpolar=True))
    else:
        raise ValueError(f"perfil desconocido: {perfil!r}")

    medidor = m.add(MedidorPotencia("med", 3, True))
    err_p = m.add(Suma("err_p", signos=[1.0, -1.0]))
    pid_p = m.add(PID("pid_p", Kp=KPP, Ki=KIP, Kd=0.0, Tf=0.0,
                      u_min=I_MIN, u_max=I_MAX, Ts=PI_TS, t_offset=0.0))
    err_i = m.add(Suma("err_i", signos=[1.0, -1.0]))
    pid_i = m.add(PID("pid_i", Kp=KPC, Ki=KIC, Kd=0.0, Tf=0.0,
                      u_min=V_MIN, u_max=V_MAX, Ts=PI_TS, t_offset=0.0))
    # Mismo Gain = 1/44 de TODOv2025.slx a la salida del PI de corriente.
    D_calc = m.add(Ganancia("D_calc", 1.0 / V_BUS))
    D_sat = m.add(Saturar("D_sat", u_min=0.0, u_max=D_MAX))

    # Conexiones lado AC
    for i in range(3):
        m.conectar(red.salida[i], mija.terminales[i])
        m.conectar(red.salida[i], medidor.entrada[i])
        m.conectar(mija.salida[i], medidor.corrientes[i])

    m.conectar(mija.salida[8], eje.entrada[0])      # Te_MIJA -> eje
    m.conectar(Te.salida, eje.entrada[1])           # Te_PMDC -> eje
    m.conectar(tl.salida, eje.entrada[2])           # TL -> eje
    m.conectar(eje.salida[0], mija.puerto_mecanico[0])  # wm -> MIJA
    m.conectar(eje.salida[1], mija.puerto_mecanico[1])  # th -> MIJA

    # Lazo de potencia
    m.conectar(P_ref.salida, err_p.entrada[0])
    m.conectar(medidor.salida[0], err_p.entrada[1])
    m.conectar(err_p.salida, pid_p.entrada)
    m.conectar(pid_p.salida, err_i.entrada[0])
    # La corriente real i_a viene directa del Boost (sin filtros)
    m.conectar(boost.salida[1], err_i.entrada[1])
    m.conectar(err_i.salida, pid_i.entrada)
    m.conectar(pid_i.salida, D_calc.entrada)
    m.conectar(D_calc.salida, D_sat.entrada)
    m.conectar(D_sat.salida, boost.entrada[1])      # duty -> Boost

    # Conexiones Boost
    m.conectar(Ea.salida, boost.entrada[0])         # E_a -> Boost Vin
    m.conectar(Vocv.salida, boost.entrada[2])       # V_ocv -> Boost
    m.conectar(eje.salida[0], Ea.entrada)           # wm -> E_a
    m.conectar(boost.salida[1], Te.entrada)         # i_a directa -> Te

    # --- scopes ----------------------------------------------------------
    s_p = m.add(Scope("scope_pot", anchos=[1, 1], guiones=["P_ref", "P_MIJA"],
                      mostrar=False))
    s_err = m.add(Scope("scope_err", anchos=[1], guiones=["err_p"],
                        mostrar=False))
    s_c = m.add(Scope("scope_curr", anchos=[1, 1], guiones=["I_ref", "I_a"],
                      mostrar=False))
    s_d = m.add(Scope("scope_duty", anchos=[1], guiones=["D"], mostrar=False))
    s_m = m.add(Scope("scope_mec", anchos=[1, 1, 1],
                      guiones=["wm_RPM", "Te_MIJA", "Te_PMDC"], mostrar=False))
    s_e = m.add(Scope("scope_elec", anchos=[1, 1, 1, 1],
                      guiones=["V_t", "V_bat", "E_a", "I_a"], mostrar=False))
    wm_RPM = m.add(Ganancia("wm_RPM", 60.0 / (2 * np.pi)))

    m.conectar(P_ref.salida, s_p.canales[0])
    m.conectar(medidor.salida[0], s_p.canales[1])
    m.conectar(err_p.salida, s_err.canales[0])
    m.conectar(pid_p.salida, s_c.canales[0])
    m.conectar(boost.salida[1], s_c.canales[1])     # I_a instantánea
    m.conectar(D_sat.salida, s_d.canales[0])
    m.conectar(eje.salida[0], wm_RPM.entrada)
    m.conectar(wm_RPM.salida, s_m.canales[0])
    m.conectar(mija.salida[8], s_m.canales[1])
    m.conectar(Te.salida, s_m.canales[2])
    # V_t = E_a - Ra*i_a (calculado desde boost)
    Vt_calc = m.add(Suma("Vt", signos=[1.0, -1.0]))
    Ra_ia = m.add(Ganancia("Ra_ia", RA))
    m.conectar(Ea.salida, Vt_calc.entrada[0])
    m.conectar(boost.salida[1], Ra_ia.entrada)
    m.conectar(Ra_ia.salida, Vt_calc.entrada[1])
    m.conectar(Vt_calc.salida, s_e.canales[0])
    m.conectar(boost.salida[0], s_e.canales[1])     # V_bat
    m.conectar(Ea.salida, s_e.canales[2])
    m.conectar(boost.salida[1], s_e.canales[3])     # I_a instantánea

    return m, [s_p, s_err, s_c, s_d, s_m, s_e]


def _simular(perfil: str, t_final: float = 5.0,
             t_paso: float = 3.0, p0: float = 100.0, p1: float = 175.0):
    m, scopes = _construir(perfil, t_paso=t_paso, p0=p0, p1=p1)
    t0 = time.perf_counter()
    res = m.run(t_final, registrar=scopes)
    return res, time.perf_counter() - t0


def _series(res):
    from scipy.ndimage import uniform_filter1d
    def _ma(x):
        return uniform_filter1d(np.asarray(x, dtype=float),
                                size=N_MOVMEAN, mode="nearest")
    P_raw = np.asarray(res.get("scope_pot"))[:, 1]
    Ia_raw = np.asarray(res.get("scope_curr"))[:, 1]
    Vt_raw = np.asarray(res.get("scope_elec"))[:, 0]
    wm_raw = np.asarray(res.get("scope_mec"))[:, 0]
    Te_MIJA = np.asarray(res.get("scope_mec"))[:, 1]
    Te_PMDC_raw = np.asarray(res.get("scope_mec"))[:, 2]
    # Scope MECANICA de TODOv2025.slx: -Te_PMDC + 0.001405*wm (wm en rad/s).
    Te_scope_raw = -Te_PMDC_raw + K_ACOPLE * wm_raw * (2.0 * np.pi / 60.0)
    D_raw = np.asarray(res.get("scope_duty")).ravel()
    Vb_raw = np.asarray(res.get("scope_elec"))[:, 1]
    return {
        "t": np.asarray(res.t),
        "P_ref": np.asarray(res.get("scope_pot"))[:, 0],
        "P_raw": P_raw,
        "P": _ma(P_raw),
        "err": np.asarray(res.get("scope_err")).ravel(),
        "I_ref": np.asarray(res.get("scope_curr"))[:, 0],
        "Ia_raw": Ia_raw,
        "Ia": _ma(Ia_raw),
        "D_raw": D_raw,
        "D": _ma(D_raw),
        "wm_raw": wm_raw,
        "wm": _ma(wm_raw),
        "Te_MIJA": Te_MIJA,
        "Te_PMDC_raw": Te_PMDC_raw,
        "Te_PMDC": _ma(Te_PMDC_raw),
        "Te_scope_raw": Te_scope_raw,
        "Te_scope": _ma(Te_scope_raw),
        "Vt_raw": Vt_raw,
        "Vt": _ma(Vt_raw),
        "Vb_raw": Vb_raw,
        "Vb": _ma(Vb_raw),
        "Ea": np.asarray(res.get("scope_elec"))[:, 2],
    }


def _check(s: dict) -> None:
    for nombre, arr in s.items():
        assert not np.any(np.isnan(arr)), f"NaN en {nombre}"
    assert np.all(s["Ia_raw"] >= -1e-9), "i_a negativa: el diodo es unidireccional"


def mascara_analisis(t, t_inicio=None, t_fin=None):
    """Máscara booleana de la ventana de evaluación [t_inicio, t_fin]."""
    t = np.asarray(t, dtype=float)
    mask = np.ones(t.shape, dtype=bool)
    if t_inicio is not None:
        mask &= t >= t_inicio
    if t_fin is not None:
        mask &= t <= t_fin
    if not np.any(mask):
        raise ValueError(
            f"Ventana de análisis vacía: [{t_inicio}, {t_fin}] s"
        )
    return mask


def metricas_escalon(t, P_ref, P, t_inicio=None, t_fin=None):
    """Métricas de escalón con las definiciones de escalonp.m de la tesis.

    Se recorta primero la ventana de análisis; dentro de ella se detecta el
    escalón en la referencia, se calcula Mp sobre DeltaP = P_target - P_base,
    td al 50 % de DeltaP y ts como la última salida de la banda +-2 % de DeltaP.
    """
    mask = mascara_analisis(t, t_inicio, t_fin)
    win = np.flatnonzero(mask)
    tw = np.asarray(t, dtype=float)[mask]
    Pr = np.asarray(P_ref, dtype=float)[mask]
    Pw = np.asarray(P, dtype=float)[mask]
    n = len(tw)

    delta = np.diff(Pr)
    if delta.size == 0:
        raise ValueError("La ventana de análisis es demasiado corta para detectar el escalón")
    kstep = int(np.argmax(np.abs(delta)))
    t_step = float(tw[kstep])

    if kstep < 9:
        P_base = float(Pr[0])
    else:
        P_base = float(np.mean(Pr[:kstep]))
    P_target = float(np.mean(Pr[-50:]))
    delta_T = P_target - P_base
    direccion = float(np.sign(delta_T))

    umbral_10 = P_base + 0.10 * delta_T
    umbral_50 = P_base + 0.50 * delta_T
    umbral_90 = P_base + 0.90 * delta_T
    seg = Pw[kstep:]
    tseg = tw[kstep:]

    def _primero(umbral):
        hits = (np.nonzero(seg >= umbral)[0] if direccion >= 0
                else np.nonzero(seg <= umbral)[0])
        return int(hits[0]) + kstep if hits.size else None

    i10, i50, i90 = _primero(umbral_10), _primero(umbral_50), _primero(umbral_90)
    if direccion >= 0:
        P_pico = float(np.max(seg))
        sobre = P_pico - P_target
    else:
        P_pico = float(np.min(seg))
        sobre = P_target - P_pico

    t_rise = float(tw[i90] - tw[i10]) if i10 is not None and i90 is not None else float("nan")
    td = float(tw[i50] - t_step) if i50 is not None else float("nan")
    Mp = (sobre / abs(delta_T)) * 100.0 if sobre > 0.0 and abs(delta_T) > 0.0 else 0.0

    banda_sup = P_target + abs(0.02 * delta_T)
    banda_inf = P_target - abs(0.02 * delta_T)
    fuera = np.nonzero((seg > banda_sup) | (seg < banda_inf))[0]
    if fuera.size == 0:
        ts = 0.0
    elif int(fuera[-1]) == len(seg) - 1:
        ts = float("nan")
    else:
        ts = float(tw[kstep + int(fuera[-1])] - t_step)

    # Tesis: úlitmo 10 % de la ventana de análisis (round de MATLAB).
    ss_start = max(0, int(np.floor(n * 0.9 + 0.5)) - 1)
    ss_mask = np.zeros_like(mask)
    ss_mask[win[ss_start:]] = True
    trans_mask = np.zeros_like(mask)
    trans_mask[win[kstep:]] = True

    P_ss = float(np.mean(Pw[ss_start:]))
    ess = abs(P_target - P_ss) / P_target * 100.0 if P_target != 0.0 else float("nan")
    return {
        "mask": mask,
        "ss_mask": ss_mask,
        "trans_mask": trans_mask,
        "kstep": kstep,
        "t_step": t_step,
        "P_base": P_base,
        "P_target": P_target,
        "P_pico": P_pico,
        "P_ss": P_ss,
        "delta_T": delta_T,
        "td": td,
        "t_rise": t_rise,
        "Mp": Mp,
        "ess": ess,
        "ts": ts,
        "tw": tw,
        "Pw": Pw,
        "Pr": Pr,
    }


def run_step_benchmark(t_step: float = 3.0, t_final: float = 5.0,
                       p0: float = 100.0, p1: float = 175.0,
                       t_inicio_analisis: float = T_INICIO_ANALISIS,
                       t_fin_analisis: float | None = None) -> dict:
    """Prueba escalón limpia con la ventana y definiciones de la tesis."""
    res, runtime = _simular("escalon", t_final, t_step, p0, p1)
    s = _series(res)
    _check(s)
    t = s["t"]
    t_fin = t_final if t_fin_analisis is None else t_fin_analisis
    met = metricas_escalon(t, s["P_ref"], s["P"], t_inicio_analisis, t_fin)
    mask, ss = met["mask"], met["ss_mask"]
    kstep = met["kstep"]
    pwin = met["Pw"]
    P_pre = float(np.mean(pwin[:kstep])) if kstep > 0 else met["P_base"]

    def _ss(nombre):
        return float(np.mean(s[nombre][ss]))

    kpis = {
        "P_pre": P_pre,
        "P_base": met["P_base"],
        "P_target": met["P_target"],
        "P_pico": met["P_pico"],
        "P_ss": met["P_ss"],
        "P_final": met["P_ss"],
        "td": met["td"],
        "t_rise": met["t_rise"],
        "Mp": met["Mp"],
        "ess": met["ess"],
        "ts": met["ts"],
        "t_step": met["t_step"],
        "wm_min": float(np.min(s["wm"][met["trans_mask"]])),
        "wm_final": float(np.mean(s["wm"][ss])),
        "Vt": _ss("Vt"),
        "Vbat": _ss("Vb"),
        "Ia": _ss("Ia"),
        "D": _ss("D"),
        "Te_MIJA": _ss("Te_MIJA"),
        "Te_PMDC": _ss("Te_PMDC"),
        "Te_scope": _ss("Te_scope"),
    }
    return {"series": s, "kpis": kpis, "metricas": met, "runtime": runtime}


def run_hospital_profile_benchmark(t_final: float = 27.0,
                                   t_inicio_analisis: float = T_INICIO_ANALISIS,
                                   t_fin_analisis: float | None = None,
                                   validar_regimenes: bool = True,
                                   t_descarte: float | None = None) -> dict:
    """Perfil de demanda hospitalario 100 W -> 175 W -> 112 W (27 s)."""
    if t_descarte is not None:
        t_inicio_analisis = t_descarte
    res, runtime = _simular("hospital", t_final)
    s = _series(res)
    _check(s)
    t = s["t"]
    t_fin = t_final if t_fin_analisis is None else t_fin_analisis
    mask = mascara_analisis(t, t_inicio_analisis, t_fin)
    Pref, P = s["P_ref"][mask], s["P"][mask]
    e = Pref - P

    mae = float(np.mean(np.abs(e)))
    rmse = float(np.sqrt(np.mean(e ** 2)))
    R = float(np.corrcoef(Pref, P)[0, 1] * 100.0)

    # Frontera DCM/CCM del boost (informativa: el modelo es promediado).
    i_crit = s["Vt"][mask] * s["D"][mask] / (2.0 * L_EQ * FSW)
    bloqueo = s["Ia_raw"][mask] <= 1e-9
    dcm = (~bloqueo) & (s["Ia"][mask] > 1e-9) & (s["Ia"][mask] < i_crit)
    ccm = (~bloqueo) & (s["Ia"][mask] >= i_crit)

    kpis = {
        "MAE": mae,
        "RMSE": rmse,
        "R": R,
        "wm_min": float(np.min(s["wm"][mask])),
        "wm_max": float(np.max(s["wm"][mask])),
        "wm_media": float(np.mean(s["wm"][mask])),
        "Te_scope_max": float(np.max(s["Te_scope"][mask])),
        "Ia_max": float(np.max(s["Ia"][mask])),
        "Ia_media": float(np.mean(s["Ia"][mask])),
        "D_media": float(np.mean(s["D"][mask])),
        "Vbat_min": float(np.min(s["Vb"][mask])),
        "Vbat_max": float(np.max(s["Vb"][mask])),
        "Vbat_media": float(np.mean(s["Vb"][mask])),
        "bloqueo_pct": float(np.mean(bloqueo) * 100.0),
        "dcm_pct": float(np.mean(dcm) * 100.0),
        "ccm_pct": float(np.mean(ccm) * 100.0),
    }
    assert 38.78 - 0.05 <= kpis["Vbat_min"] <= 38.86 + 0.05
    assert kpis["Vbat_max"] <= 38.86 + 0.05
    # Meseta alta (16-18 s) y valle final (26-27 s) del perfil.
    k_alto = (t >= 16.0) & (t <= 18.0)
    k_final = t >= 26.0
    assert abs(float(np.mean(s["P"][k_alto] - s["P_ref"][k_alto]))) < 1.0
    assert abs(float(np.mean(s["P"][k_final] - s["P_ref"][k_final]))) < 2.0
    out = {"series": s, "kpis": kpis, "runtime": runtime,
           "ventana": (t_inicio_analisis, t_fin)}
    if validar_regimenes:
        out["regimen"] = run_regime_transition_benchmark()
    return out


def run_regime_transition_benchmark(t_final: float = 8.0,
                                    t_inicio_analisis: float = T_INICIO_ANALISIS,
                                    t_fin_analisis: float | None = None) -> dict:
    """175 W (CCM) -> 70 W (DCM) -> 0 W (bloqueo) -> 175 W (CCM)."""
    res, runtime = _simular("regimen", t_final)
    s = _series(res)
    _check(s)
    t_fin = t_final if t_fin_analisis is None else t_fin_analisis
    mask = mascara_analisis(s["t"], t_inicio_analisis, t_fin)
    i_crit = s["Vt"][mask] * s["D"][mask] / (2.0 * L_EQ * FSW)
    bloqueo = s["Ia_raw"][mask] <= 1e-9
    dcm = (~bloqueo) & (s["Ia"][mask] > 1e-9) & (s["Ia"][mask] < i_crit)
    ccm = (~bloqueo) & (s["Ia"][mask] >= i_crit)
    # V_bat físico (sin filtro) para validar la ventana de operación; el filtro
    # movmean arrastra el cero de la muestra inicial t=0.
    Vb = s["Vb_raw"][mask & (s["t"] > 0.0)]
    kpis = {
        "bloqueo_pct": float(np.mean(bloqueo) * 100.0),
        "dcm_pct": float(np.mean(dcm) * 100.0),
        "ccm_pct": float(np.mean(ccm) * 100.0),
        "Ia_max": float(np.max(s["Ia"][mask])),
        "Vbat_min": float(np.min(Vb)),
        "Vbat_max": float(np.max(Vb)),
    }
    assert kpis["bloqueo_pct"] > 1.0, "no se alcanzó la zona de bloqueo"
    assert kpis["dcm_pct"] > 1.0, "no se alcanzó DCM"
    assert kpis["ccm_pct"] > 1.0, "no se alcanzó CCM"
    assert 38.78 - 0.05 <= kpis["Vbat_min"] <= 38.86 + 0.05
    assert kpis["Vbat_max"] <= 38.86 + 0.05
    return {"series": s, "kpis": kpis, "runtime": runtime,
            "ventana": (t_inicio_analisis, t_fin)}


def _linea(nombre: str, valor: float, tesis: float, formato: str,
           unidad: str = "") -> None:
    print(f"{nombre:<18} {valor:{formato}} {unidad:<3} "
          f"(Tesis {tesis:{formato}})  Δ={valor - tesis:+g}")


def _imprimir_escalon(r: dict) -> None:
    k = r["kpis"]
    print("\n" + "=" * 78)
    print("TABLA 4.5 — ESCALÓN 100 W -> 175 W (t = 3 s, ventana [2.8, 5.0] s)")
    print("=" * 78)
    _linea("P pre", k["P_pre"], 100.0, ".2f", "W")
    _linea("P final", k["P_final"], 175.0, ".2f", "W")
    _linea("td (retardo)", k["td"], 0.1270, ".4f", "s")
    _linea("Mp", k["Mp"], 1.78, ".2f", "%")
    _linea("ess", k["ess"], 0.00, ".2f", "%")
    _linea("ts (2%)", k["ts"], 0.1915, ".4f", "s")
    _linea("wm min", k["wm_min"], 1718.69, ".1f", "RPM")
    _linea("wm final", k["wm_final"], 1719.42, ".1f", "RPM")
    _linea("V_t ss", k["Vt"], 18.7, ".2f", "V")
    _linea("V_bat ss", k["Vbat"], 38.81, ".3f", "V")
    _linea("I_a ss", k["Ia"], 3.48, ".2f", "A")
    _linea("D ss", k["D"], 0.5293, ".4f", "")
    _linea("Te scope final", k["Te_scope"], 0.6346, ".4f", "Nm")
    print(f"  Te MIJA: {k['Te_MIJA']:.4f} Nm | Te PMDC: {k['Te_PMDC']:.4f} Nm")
    print(f"  P_base={k['P_base']:.2f} W  P_target={k['P_target']:.2f} W  "
          f"P_ss={k['P_ss']:.2f} W  t_rise={k['t_rise']:.4f} s")
    print(f"Tiempo de ejecución: {r['runtime']:.2f} s")


def _imprimir_hospital(r: dict) -> None:
    k = r["kpis"]
    t0, t1 = r.get("ventana", (T_INICIO_ANALISIS, 27.0))
    print("\n" + "=" * 78)
    print(f"TABLA 4.6 — PERFIL HOSPITALARIO 27 s, ventana [{t0:g}, {t1:g}] s")
    print("=" * 78)
    _linea("MAE", k["MAE"], 0.7952, ".3f", "W")
    _linea("RMSE", k["RMSE"], 1.1958, ".3f", "W")
    _linea("R (correlación)", k["R"], 99.90, ".2f", "%")
    _linea("wm mínimo", k["wm_min"], 1719.45, ".1f", "RPM")
    _linea("wm máximo", k["wm_max"], 1759.03, ".1f", "RPM")
    _linea("wm media", k["wm_media"], 1739.90, ".1f", "RPM")
    _linea("Te scope máx", k["Te_scope_max"], 0.6350, ".4f", "Nm")
    _linea("I_a máx", k["Ia_max"], 3.48, ".2f", "A")
    _linea("I_a media", k["Ia_media"], 1.75, ".2f", "A")
    _linea("D media", k["D_media"], 0.4998, ".4f", "")
    _linea("V_bat media", k["Vbat_media"], 38.80, ".3f", "V")
    print(f"V_bat rango: {k['Vbat_min']:.3f} .. {k['Vbat_max']:.3f} V")
    print("Régimen tras el descarte (frontera DCM/CCM del boost):")
    print(f"  bloqueo={k['bloqueo_pct']:.1f}%  DCM={k['dcm_pct']:.1f}%  "
          f"CCM={k['ccm_pct']:.1f}%")
    print(f"Tiempo de ejecución: {r['runtime']:.2f} s")
    reg = r.get("regimen")
    if reg is not None:
        kr = reg["kpis"]
        print("\nValidación de discontinuidades (175 -> 70 -> 0 -> 175 W):")
        print(f"  bloqueo={kr['bloqueo_pct']:.1f}%  DCM={kr['dcm_pct']:.1f}%  "
              f"CCM={kr['ccm_pct']:.1f}%")
        print(f"  I_a máx={kr['Ia_max']:.2f} A  "
              f"V_bat={kr['Vbat_min']:.3f}..{kr['Vbat_max']:.3f} V")
        print(f"  Tiempo de ejecución: {reg['runtime']:.2f} s")


def main() -> None:
    print(f"Ejecutando prueba escalón (dt={DT:g})...")
    paso = run_step_benchmark()
    _imprimir_escalon(paso)
    print("\nEjecutando perfil hospitalario (27 s)...")
    hospital = run_hospital_profile_benchmark()
    _imprimir_hospital(hospital)
    print("\nAsserts: sin NaN, i_a >= 0 y V_bat dentro de 38.78-38.86 V: OK")


if __name__ == "__main__":
    main()
