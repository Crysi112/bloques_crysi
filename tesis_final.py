#!/usr/bin/env python3
"""
Replicación funcional de la tesis MIJA-CD
Usa BoostConBateriaMNA con control PI sintonizado empíricamente
"""

import sys
import numpy as np
sys.path.insert(0, '/home/crysi/OneDrive/bloques_crysi/src')

from bloques_crysi.modelo import Modelo
from bloques_crysi import (
    FuenteTrifasica, FuenteConstante, FuenteEscalon, FuenteTabla,
    MaquinaInduccion, MaquinaDCImanesPermanentes,
    EjeMecanico, BoostConBateriaMNA,
    MedidorPotencia, PID, Suma, Saturar, Scope, Ganancia
)

# Parámetros de la tesis
MIJA_PARAMS = dict(
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False,
    estados_iniciales=[
        -0.12289143482604664, -0.7075277901471555,
        0.24342096130584992, -0.18559352711365532,
        187.64563581112444, 172.32133040258626
    ]
)

PMDC_PARAMS = dict(
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False,
    estados_iniciales=[0.0, 187.64563581112444, 172.32133040258626]
)

EJE_PARAMS = dict(n_maquinas=2, J_eq=0.0044, Bm_eq=0.0014,
                  wm_init=187.64563581112444, th_init=172.32133040258626)

# BoostConBateriaMNA - parámetros de la tesis
BOOST_BAT_PARAMS = dict(
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]
)

V_OCV_REF = 35.5  # Referencia constante como en JSON

RED_PARAMS = dict(amplitud=169.83, frecuencia=60.0, fase=0.0, t_ramp=2.0)

# Ganancias PI sintonizadas para el modelo switching (inductor corriente)
# El lazo interno controla I_L (corriente del inductor)
# Dinámica: L*diL/dt = Vin - (1-D)*Vout
# Para L=1.5mH, Vout≈36V, Vin≈20V: D≈0.44
# Ganancias empíricas para respuesta rápida
CONTROL_I = dict(Kp=0.05, Ki=50.0, Kd=0.0, Tf=0.0, u_min=0.05, u_max=0.95)
CONTROL_P = dict(Kp=0.005, Ki=0.5, Kd=0.0, Tf=0.0, u_min=0.0, u_max=20.0)

P_BASE = 98.0


def crear_modelo(dt=1e-4, metodo="rk4"):
    m = Modelo(dt=dt, metodo=metodo, max_iter=100, tol=1e-7, w_opt=1.2)
    
    red = m.add(FuenteTrifasica("red_ac", **RED_PARAMS))
    medidor = m.add(MedidorPotencia("medidor", fases=3, con_Q=True))
    mija = m.add(MaquinaInduccion("mija", **MIJA_PARAMS))
    pmdc = m.add(MaquinaDCImanesPermanentes("pmdc", **PMDC_PARAMS))
    eje = m.add(EjeMecanico("eje", **EJE_PARAMS))
    boost = m.add(BoostConBateriaMNA("boost_bat", **BOOST_BAT_PARAMS))
    v_ocv = m.add(FuenteConstante("v_ocv_ref", V_OCV_REF))
    tl_cero = m.add(FuenteConstante("tl_cero", 0.0))
    
    # AC
    for i in range(3):
        m.conectar(red.salida[i], medidor.entrada[i])
        m.conectar(red.salida[i], mija.terminales[i])
        m.conectar(mija.salida[i], medidor.corrientes[i])
    
    # Mecánico
    m.conectar(mija.salida[8], eje.entrada[0])
    m.conectar(pmdc.salida[3], eje.entrada[1])
    m.conectar(tl_cero.salida, eje.entrada[2])
    m.conectar(eje.salida[0], mija.puerto_mecanico[0])
    m.conectar(eje.salida[1], mija.puerto_mecanico[1])
    m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
    m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])
    
    # DC
    m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
    m.conectar(v_ocv.salida, boost.entrada[2])     # V_ocv -> V_ocv
    m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a
    
    return m, dict(red=red, medidor=medidor, mija=mija, pmdc=pmdc,
                   eje=eje, boost=boost, v_ocv=v_ocv, tl_cero=tl_cero)


def agregar_control(m, bloques, ref_block):
    """Control en cascada: Potencia -> Corriente Inductor"""
    err_p = m.add(Suma("err_p", signos=[1.0, -1.0]))
    pid_p = m.add(PID("pid_p", **CONTROL_P))
    
    err_i = m.add(Suma("err_i", signos=[1.0, -1.0]))
    pid_i = m.add(PID("pid_i", **CONTROL_I))
    
    sat_d = m.add(Saturar("sat_d", u_min=0.05, u_max=0.95))
    
    m.conectar(ref_block.salida, err_p.entrada[0])
    m.conectar(bloques['medidor'].salida[0], err_p.entrada[1])
    m.conectar(err_p.salida, pid_p.entrada)
    m.conectar(pid_p.salida, err_i.entrada[0])   # I_L_ref
    m.conectar(bloques['boost'].salida[1], err_i.entrada[1])  # I_L medido
    m.conectar(err_i.salida, pid_i.entrada)
    m.conectar(pid_i.salida, sat_d.entrada)
    m.conectar(sat_d.salida, bloques['boost'].entrada[1])  # duty
    
    return dict(err_p=err_p, pid_p=pid_p, err_i=err_i, pid_i=pid_i, sat_d=sat_d)


def agregar_scopes(m, bloques, control, ref_block):
    scopes = {}
    s_p = m.add(Scope("P", anchos=[1,1], guiones=["P_ref","P_med"], mostrar=False))
    m.conectar(ref_block.salida, s_p.canales[0])
    m.conectar(bloques['medidor'].salida[0], s_p.canales[1])
    scopes['P'] = s_p
    
    s_i = m.add(Scope("I", anchos=[1,1], guiones=["I_ref","I_L"], mostrar=False))
    m.conectar(control['pid_p'].salida, s_i.canales[0])
    m.conectar(bloques['boost'].salida[1], s_i.canales[1])
    scopes['I'] = s_i
    
    s_d = m.add(Scope("D", anchos=[1], guiones=["Duty"], mostrar=False))
    m.conectar(control['sat_d'].salida, s_d.canales[0])
    scopes['D'] = s_d
    
    s_m = m.add(Scope("M", anchos=[1,1,1], guiones=["wm","Te_M","Te_P"], mostrar=False))
    m.conectar(bloques['eje'].salida[0], s_m.canales[0])
    m.conectar(bloques['mija'].salida[8], s_m.canales[1])
    m.conectar(bloques['pmdc'].salida[3], s_m.canales[2])
    scopes['M'] = s_m
    
    s_e = m.add(Scope("E", anchos=[1,1,1], guiones=["V_t","Ea","Ia"], mostrar=False))
    m.conectar(bloques['pmdc'].salida[5], s_e.canales[0])
    m.conectar(bloques['pmdc'].salida[4], s_e.canales[1])
    m.conectar(bloques['pmdc'].salida[0], s_e.canales[2])
    scopes['E'] = s_e
    
    return scopes


def run_test(name, t_final, ref_block, ref_type="step"):
    print(f"\n{'='*60}")
    print(f"{name}")
    print(f"{'='*60}")
    
    m, bloques = crear_modelo()
    control = agregar_control(m, bloques, ref_block)
    scopes = agregar_scopes(m, bloques, control, ref_block)
    
    print(f"Ejecutando {t_final}s...")
    res = m.run(t_final, registrar=list(scopes.values()) + list(bloques.values()))
    
    # Análisis
    t = res.t
    P_data = np.asarray(res.get_2d("P"))
    P_ref = P_data[:, 0]
    P_med = P_data[:, 1]
    I_data = np.asarray(res.get_2d("I"))
    I_ref = I_data[:, 0]
    I_L = I_data[:, 1]
    D = np.asarray(res.get("D")).ravel()
    M = np.asarray(res.get_2d("M"))
    wm = M[:, 0]
    Te_m = M[:, 1]
    Te_p = M[:, 2]
    E = np.asarray(res.get_2d("E"))
    V_t = E[:, 0]
    Ea = E[:, 1]
    Ia = E[:, 2]
    
    if ref_type == "step":
        t_step = 3.0
        k_ss = t > (t_step + 1.0)
        k_trans = (t >= t_step) & (t <= t_step + 0.5)
        
        P_ss = np.mean(P_med[k_ss]) if np.any(k_ss) else P_med[-1]
        ess = abs(175.0 - P_ss) / 175.0 * 100
        Mp = (np.max(P_med[k_trans]) - 175.0) / 175.0 * 100 if np.any(k_trans) else 0
        
        print(f"P_ss: {P_ss:.1f}W, ess: {ess:.2f}%, Mp: {Mp:.2f}%")
        print(f"wm: {wm[-1]*60/(2*np.pi):.1f} RPM, Te: {Te_p[-1]:.4f} Nm")
        print(f"V_t: {np.mean(V_t[k_ss]):.1f}V, Ia: {np.mean(Ia[k_ss]):.2f}A")
        print(f"Duty: {np.mean(D[k_ss]):.4f}")
    
    elif ref_type == "profile":
        R = 1.0 - np.linalg.norm(P_ref - P_med) / np.linalg.norm(P_ref) if np.linalg.norm(P_ref) > 0 else 0
        MAE = np.mean(np.abs(P_ref - P_med))
        RMSE = np.sqrt(np.mean((P_ref - P_med)**2))
        wm_rpm = wm * 60 / (2*np.pi)
        print(f"R: {R*100:.2f}%, MAE: {MAE:.2f}W, RMSE: {RMSE:.2f}W")
        print(f"wm: {np.min(wm_rpm):.1f}-{np.max(wm_rpm):.1f} RPM")
        print(f"Te_max: {np.max(Te_p):.4f} Nm, Ia_max: {np.max(Ia):.2f} A")
    
    return res, scopes


def main():
    print("="*60)
    print("TESIS MIJA-CD: REPLICACIÓN FUNCIONAL")
    print("="*60)
    
    # Test 1: Lazo abierto (escalón)
    print("\n--- TEST 1: LAZO ABIERTO ---")
    m, bloques = crear_modelo()
    ref_ol = m.add(FuenteEscalon("ref_ol", valor_inicial=P_BASE, valor_final=175.0, t_paso=3.0))
    g_ol = m.add(Ganancia("g_ol", 0.002))
    off_ol = m.add(FuenteConstante("off_ol", 0.5))
    sum_ol = m.add(Suma("sum_ol", signos=[1.0, 1.0]))
    sat_ol = m.add(Saturar("sat_ol", u_min=0.05, u_max=0.95))
    
    m.conectar(ref_ol.salida, g_ol.entrada)
    m.conectar(g_ol.salida, sum_ol.entrada[0])
    m.conectar(off_ol.salida, sum_ol.entrada[1])
    m.conectar(sum_ol.salida, sat_ol.entrada)
    m.conectar(sat_ol.salida, bloques['boost'].entrada[1])
    
    s_p = m.add(Scope("P_ol", anchos=[1,1], guiones=["P_ref","P_med"], mostrar=False))
    m.conectar(ref_ol.salida, s_p.canales[0])
    m.conectar(bloques['medidor'].salida[0], s_p.canales[1])
    
    res_ol = m.run(5.0, registrar=[s_p, bloques['medidor'], bloques['mija'], bloques['pmdc'], bloques['eje'], bloques['boost']])
    t = res_ol.t
    P_ol = np.asarray(res_ol.get_2d("P_ol"))
    print(f"Lazo abierto - P_med final: {P_ol[-1,1]:.1f}W, ess: {abs(P_ol[-1,0]-P_ol[-1,1])/P_ol[-1,0]*100:.1f}%")
    
    # Test 2: Lazo cerrado - Escalón
    print("\n--- TEST 2: LAZO CERRADO - ESCALÓN 175W ---")
    m, bloques = crear_modelo()
    ref_cl = m.add(FuenteEscalon("ref_cl", valor_inicial=P_BASE, valor_final=175.0, t_paso=3.0))
    res_cl, _ = run_test("TEST 2: LAZO CERRADO - ESCALÓN 175W", 5.0, ref_cl, "step")
    
    # Test 3: Perfil hospitalario
    import json
    with open('/home/crysi/OneDrive/bloques_crysi/gui/modelo_hospital.json') as f:
        hosp = json.load(f)
    tabla = hosp['bloques'][0]['params']['tabla']
    t_tabla = [p[0] for p in tabla]
    p_tabla = [p[1] for p in tabla]
    p_max = max(p_tabla)
    p_esc = [p * 175.0 / p_max for p in p_tabla]
    
    m, bloques = crear_modelo(dt=2e-4)
    ref_h = m.add(FuenteTabla("ref_h", puntos=list(zip(t_tabla, p_esc))))
    control = agregar_control(m, bloques, ref_h)
    scopes = agregar_scopes(m, bloques, control, ref_h)
    
    t_final = max(t_tabla)
    print(f"\n--- TEST 3: PERFIL HOSPITALARIO ({t_final:.1f}s) ---")
    res_h = m.run(t_final, registrar=list(scopes.values()) + list(bloques.values()))
    
    t = res_h.t
    P_data = np.asarray(res_h.get_2d("P"))
    I_data = np.asarray(res_h.get_2d("I"))
    D = np.asarray(res_h.get("D")).ravel()
    M = np.asarray(res_h.get_2d("M"))
    E = np.asarray(res_h.get_2d("E"))
    
    P_ref = P_data[:, 0]
    P_med = P_data[:, 1]
    I_ref = I_data[:, 0]
    I_L = I_data[:, 1]
    wm = M[:, 0]
    Te_p = M[:, 2]
    Ia = E[:, 2]
    
    R = 1.0 - np.linalg.norm(P_ref - P_med) / np.linalg.norm(P_ref)
    MAE = np.mean(np.abs(P_ref - P_med))
    RMSE = np.sqrt(np.mean((P_ref - P_med)**2))
    wm_rpm = wm * 60 / (2*np.pi)
    
    print(f"R: {R*100:.2f}%, MAE: {MAE:.2f}W, RMSE: {RMSE:.2f}W")
    print(f"wm: {np.min(wm_rpm):.1f}-{np.max(wm_rpm):.1f} RPM")
    print(f"Te_max: {np.max(Te_p):.4f} Nm, Ia_max: {np.max(Ia):.2f} A")
    print(f"Duty avg: {np.mean(D):.4f}")
    
    print("\n" + "="*60)
    print("REPLICACIÓN COMPLETADA")
    print("="*60)


if __name__ == "__main__":
    main()