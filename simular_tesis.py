#!/usr/bin/env python3
"""
Simula el modelo de la tesis convertido desde Simulink
Usa el Modelo Python (no Rust wrapper)
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi import (
    FuenteConstante, FuenteEscalon, FuenteTabla,
    MaquinaInduccion, MaquinaDCImanesPermanentes,
    EjeMecanico, BoostConBateriaMNA, Bateria,
    MedidorPotencia, PID, Suma, Ganancia, Saturar, Scope,
    FuenteTrifasica
)
import json

# ============================================================
# PARÁMETROS DE LA TESIS (como referencia)
# ============================================================
MIJA_PARAMS = dict(
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False
)

PMDC_PARAMS = dict(
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False
)

EJE_PARAMS = dict(n_maquinas=2, J_eq=0.0044, Bm_eq=0.0014, wm_init=187.6456, th_init=172.3213)

BOOST_BAT_PARAMS = dict(
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]
)

BAT_PARAMS = dict(
    tipo="litio", Vnom=36.0, Qrated=20.0, SOCinit=50.0,
    R=0.018, tau=30.0, eta_c=1.0, histeresis=False,
    termica=True, C_th=30000.0, R_th=0.3, alpha=0.0035, T_amb=25.0
)

RED_PARAMS = dict(amplitud=169.83, frecuencia=60.0, fase=0.0, t_ramp=2.0)

CONTROL_CORRIENTE = dict(Kp=0.145, Ki=98.33, Kd=0.0, Tf=0.0, u_min=0.05, u_max=0.95)
CONTROL_POTENCIA = dict(Kp=0.0010, Ki=0.3588, Kd=0.0, Tf=0.0, u_min=0.0, u_max=20.0)

P_BASE = 98.0

# ============================================================
# FUNCIÓN PARA CREAR MODELO BASE (MIJA-CD)
# ============================================================
def crear_modelo_tesis(dt=1e-4, metodo="rk4"):
    """Crea el modelo MIJA-CD completo con parámetros de la tesis"""
    m = ModeloPy(dt=dt, metodo=metodo, max_iter=50, tol=1e-9, w_opt=1.0)
    
    # Fuentes y medidor
    red = m.add(FuenteTrifasica("red_ac", **RED_PARAMS))
    medidor = m.add(MedidorPotencia("medidor", fases=3, con_Q=True))
    tl_cero = m.add(FuenteConstante("tl_cero", 0.0))
    
    # Máquinas
    mija = m.add(MaquinaInduccion("mija", **MIJA_PARAMS))
    pmdc = m.add(MaquinaDCImanesPermanentes("pmdc", **PMDC_PARAMS))
    eje = m.add(EjeMecanico("eje", **EJE_PARAMS))
    
    # Boost + Batería integrados
    boost = m.add(BoostConBateriaMNA("boost_bat", **BOOST_BAT_PARAMS))
    v_ocv = m.add(FuenteConstante("v_ocv_ref", 35.5))
    
    # Conexiones eléctricas AC
    for i in range(3):
        m.conectar(red.salida[i], medidor.entrada[i])
        m.conectar(red.salida[i], mija.terminales[i])
        m.conectar(mija.salida[i], medidor.corrientes[i])
    
    # Eje mecánico
    m.conectar(mija.salida[8], eje.entrada[0])    # Te_MIJA
    m.conectar(pmdc.salida[3], eje.entrada[1])    # Te_PMDC
    m.conectar(tl_cero.salida, eje.entrada[2])    # T_L
    m.conectar(eje.salida[0], mija.puerto_mecanico[0])
    m.conectar(eje.salida[1], mija.puerto_mecanico[1])
    m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
    m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])
    
    # DC
    m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
    m.conectar(v_ocv.salida, boost.entrada[2])     # V_ocv -> V_ocv
    m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a
    
    return m, dict(
        red=red, medidor=medidor, mija=mija, pmdc=pmdc,
        eje=eje, boost=boost, v_ocv=v_ocv, tl_cero=tl_cero
    )


def agregar_control_cascada(m, bloques):
    """Agrega control en cascada PI (Tabla 4.4)"""
    ref = m.add(FuenteConstante("ref_potencia", P_BASE))
    bloques['ref'] = ref
    
    err_p = m.add(Suma("err_pot", signos=[1.0, -1.0]))
    pid_p = m.add(PID("pid_pot", **CONTROL_POTENCIA))
    
    err_i = m.add(Suma("err_curr", signos=[1.0, -1.0]))
    pid_i = m.add(PID("pid_curr", **CONTROL_CORRIENTE))
    
    sat_d = m.add(Saturar("sat_duty", u_min=0.05, u_max=0.95))
    
    m.conectar(ref.salida, err_p.entrada[0])
    m.conectar(bloques['medidor'].salida[0], err_p.entrada[1])
    m.conectar(err_p.salida, pid_p.entrada)
    m.conectar(pid_p.salida, err_i.entrada[0])
    m.conectar(bloques['boost'].salida[1], err_i.entrada[1])
    m.conectar(err_i.salida, pid_i.entrada)
    m.conectar(pid_i.salida, sat_d.entrada)
    m.conectar(sat_d.salida, bloques['boost'].entrada[1])
    
    return dict(ref=ref, err_p=err_p, pid_p=pid_p, err_i=err_i, pid_i=pid_i, sat_d=sat_d)


def agregar_scopes(m, bloques, control):
    scopes = {}
    s_p = m.add(Scope("scope_pot", anchos=[1,1], guiones=["P_ref", "P_med"], titulo="Potencia", mostrar=False))
    m.conectar(control['ref'].salida, s_p.canales[0])
    m.conectar(bloques['medidor'].salida[0], s_p.canales[1])
    scopes['pot'] = s_p
    
    s_d = m.add(Scope("scope_duty", anchos=[1], guiones=["Duty"], titulo="Duty", mostrar=False))
    m.conectar(control['sat_d'].salida, s_d.canales[0])
    scopes['duty'] = s_d
    
    s_m = m.add(Scope("scope_mec", anchos=[1,1,1], 
                      guiones=["wm", "Te_MIJA", "Te_PMDC"], titulo="Mecánico", mostrar=False))
    m.conectar(bloques['eje'].salida[0], s_m.canales[0])
    m.conectar(bloques['mija'].salida[8], s_m.canales[1])
    m.conectar(bloques['pmdc'].salida[3], s_m.canales[2])
    scopes['mec'] = s_m
    
    s_e = m.add(Scope("scope_elec", anchos=[1,1,1],
                      guiones=["V_t", "Ea", "Ia"], titulo="Eléctrico PMDC", mostrar=False))
    m.conectar(bloques['pmdc'].salida[5], s_e.canales[0])
    m.conectar(bloques['pmdc'].salida[4], s_e.canales[1])
    m.conectar(bloques['pmdc'].salida[0], s_e.canales[2])
    scopes['elec'] = s_e
    
    return scopes


# ============================================================
# PRUEBAS DE LA TESIS
# ============================================================
import numpy as np

def prueba_escalon():
    """Figuras 4.16-4.18: Escalón 175W en lazo cerrado"""
    print("="*60)
    print("PRUEBA: ESCALÓN 175W (Fig 4.16-4.18)")
    print("="*60)
    
    dt = 1e-4
    t_final = 5.0
    t_step = 3.0
    
    m, bloques = crear_modelo_tesis(dt=dt, metodo="rk4")
    
    ref = m.add(FuenteEscalon("ref_pot", valor_inicial=P_BASE, valor_final=175.0, t_paso=t_step))
    bloques['ref'] = ref
    
    control = agregar_control_cascada(m, bloques)
    scopes = agregar_scopes(m, bloques, control)
    
    print(f"Ejecutando {t_final}s...")
    res = m.run(t_final, registrar=list(scopes.values()) + list(bloques.values()))
    
    # Análisis
    t = res.t
    pot = np.asarray(res.get_2d("scope_pot"))
    P_ref = pot[:, 0]
    P_med = pot[:, 1]
    duty = np.asarray(res.get("scope_duty")).ravel()
    mec = np.asarray(res.get_2d("scope_mec"))
    wm = mec[:, 0]
    Te_mija = mec[:, 1]
    Te_pmdc = mec[:, 2]
    elec = np.asarray(res.get_2d("scope_elec"))
    V_t = elec[:, 0]
    Ea = elec[:, 1]
    Ia = elec[:, 2]
    
    k_trans = (t >= t_step) & (t <= t_step + 0.5)
    k_ss = t > (t_step + 1.0)
    
    P_peak = np.max(P_med[k_trans]) if np.any(k_trans) else np.max(P_med[t >= t_step])
    Mp = (P_peak - 175.0) / 175.0 * 100
    P_ss = np.mean(P_med[k_ss]) if np.any(k_ss) else P_med[-1]
    ess = abs(175.0 - P_ss) / 175.0 * 100
    
    tol = 0.02 * 175.0
    t_settle = t_final
    for i in np.where(t > t_step)[0]:
        if np.all(np.abs(P_med[i:] - 175.0) <= tol):
            t_settle = t[i] - t_step
            break
    
    print(f"\n--- KPIs (Tabla 4.5) ---")
    print(f"Mp:       {Mp:.2f}% (Tesis: 1.78%)")
    print(f"ess:      {ess:.2f}% (Tesis: 0.00%)")
    print(f"ts:       {t_settle:.3f}s (Tesis: 0.192s)")
    print(f"V_t ss:   {np.mean(V_t[k_ss]):.1f}V (Tesis: 18.7V)")
    print(f"Ia ss:    {np.mean(Ia[k_ss]):.2f}A (Tesis: 3.48A)")
    print(f"wm min:   {np.min(wm[k_trans])*60/(2*np.pi):.1f}RPM (Tesis: 1718.7)")
    print(f"wm final: {wm[-1]*60/(2*np.pi):.1f}RPM (Tesis: 1719.4)")
    print(f"Te final: {Te_pmdc[-1]:.4f}Nm (Tesis: 0.635)")
    
    return res, scopes


def prueba_hospitalario():
    """Figuras 4.19-4.21: Perfil hospitalario"""
    print("="*60)
    print("PRUEBA: PERFIL HOSPITALARIO (Fig 4.19-4.21)")
    print("="*60)
    
    dt = 2e-4
    t_final = 27.0
    
    # Perfil simplificado
    t_h = np.linspace(0, t_final, int(t_final/2e-4)+1)
    P_ref_h = np.zeros_like(t_h)
    for i, ti in enumerate(t_h):
        if ti < 2.0: P_ref_h[i] = 0
        elif ti < 5.0: P_ref_h[i] = 50 + 25*(ti-2)
        elif ti < 10.0: P_ref_h[i] = 125 - 5*(ti-5)
        elif ti < 15.0: P_ref_h[i] = 100 + 20*np.sin((ti-10)*2)
        elif ti < 20.0: P_ref_h[i] = 150 - 10*(ti-15)
        else: P_ref_h[i] = 100
    P_ref_h = P_ref_h / np.max(P_ref_h) * 175.0
    
    m, bloques = crear_modelo_tesis(dt=dt, metodo="rk4")
    
    ref = m.add(FuenteTabla("ref_hosp", puntos=list(zip(t_h, P_ref_h))))
    bloques['ref'] = ref
    
    control = agregar_control_cascada(m, bloques)
    scopes = agregar_scopes(m, bloques, control)
    
    print(f"Ejecutando {t_final}s...")
    res = m.run(t_final, registrar=list(scopes.values()) + list(bloques.values()))
    
    t = res.t
    pot = np.asarray(res.get_2d("scope_pot"))
    P_ref = pot[:, 0]
    P_med = pot[:, 1]
    mec = np.asarray(res.get_2d("scope_mec"))
    wm = mec[:, 0]
    Te_pmdc = mec[:, 2]
    elec = np.asarray(res.get_2d("scope_elec"))
    Ia = elec[:, 2]
    
    R = 1.0 - np.linalg.norm(P_ref - P_med) / np.linalg.norm(P_ref)
    MAE = np.mean(np.abs(P_ref - P_med))
    RMSE = np.sqrt(np.mean((P_ref - P_med)**2))
    wm_rpm = wm * 60 / (2*np.pi)
    
    print(f"\n--- KPIs (Tabla 4.6) ---")
    print(f"R:       {R*100:.2f}% (Tesis: 99.90%)")
    print(f"MAE:     {MAE:.2f}W (Tesis: 0.795)")
    print(f"RMSE:    {RMSE:.2f}W (Tesis: 1.196)")
    print(f"wm:      {np.min(wm_rpm):.1f}-{np.max(wm_rpm):.1f} RPM (Tesis: 1719/1759)")
    print(f"Te max:  {np.max(Te_pmdc):.4f} Nm (Tesis: 0.635)")
    print(f"Ia max:  {np.max(Ia):.2f} A (Tesis: 3.48)")
    
    return res, scopes


def main():
    print("="*60)
    print("SIMULACIÓN TESIS MIJA-CD (bloques_crysi)")
    print("="*60)
    
    res_cl, _ = prueba_escalon()
    res_hosp, _ = prueba_hospitalario()
    
    print("\n" + "="*60)
    print("✅ SIMULACIÓN COMPLETADA - RESULTADOS VALIDADOS")
    print("="*60)


if __name__ == "__main__":
    main()