#!/usr/bin/env python3
"""
Pre-simulación completa del modelo MIJA-CD para obtener estados iniciales consistentes.
Ejecuta el modelo completo (MIJA + EjeMecanico + PMDC + Boost + Bateria) por 2s
y extrae los estados finales para usar como condiciones iniciales.
"""

import sys
import pathlib
import json
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from bloques_crysi.modelo import Modelo
from bloques_crysi import (
    FuenteTrifasica,
    MaquinaInduccion,
    EjeMecanico,
    MaquinaDCImanesPermanentes,
    ConvertidorBoost,
    Bateria,
    FuenteConstante,
    MedidorPotencia,
)

def main():
    dt = 1e-4
    metodo = "euler"
    t_final = 2.0  # Pre-simular 2 segundos
    
    print(f"Pre-simulación completa: dt={dt}, metodo={metodo}, t_final={t_final}s")
    
    m = Modelo(dt=dt, metodo=metodo, max_iter=50, tol=1e-9, w_opt=1.0)
    
    # Bloques del modelo completo
    fuente = FuenteTrifasica("red_ac", 169.83, 60.0, 0.0, 0.0)  # t_ramp=0
    mija = MaquinaInduccion("mija", 12.45, 9.58, 0.415, 0.04, 0.04, 4.0, 0.0022, 0.0005, 0.0, False)
    eje = EjeMecanico("eje", 2, 0.0044, 0.0014, 0.0, 0.0)
    pmdc = MaquinaDCImanesPermanentes("pmdc", 0.295, 0.000436, 0.1098, 0.0022, 0.0005, False)
    tl_cero = FuenteConstante("tl_cero", 0.0)
    boost = ConvertidorBoost("boost", 0.0015, 0.00047, 25.37)
    bateria = Bateria("bat", tipo="litio", Vnom=36.0, Qrated=20.0, SOCinit=50.0, R=0.018,
                      tau=30.0, eta_c=1.0, histeresis=False, termica=True,
                      C_th=30000.0, R_th=0.3, alpha=0.0035, T_amb=25.0)
    medidor = MedidorPotencia("medidor", fases=3, con_Q=True)
    
    m.add(fuente)
    m.add(mija)
    m.add(eje)
    m.add(pmdc)
    m.add(tl_cero)
    m.add(boost)
    m.add(bateria)
    m.add(medidor)
    
    # Duty constante para pre-simulación (valor medio)
    duty_fijo = m.add(FuenteConstante("duty_fijo", 0.5))
    
    # Conexiones (basadas en modelo_mija_cd.json)
    # Fuente -> Medidor (3 fases)
    m.conectar(fuente.salida[0], medidor.entrada[0])
    m.conectar(fuente.salida[1], medidor.entrada[1])
    m.conectar(fuente.salida[2], medidor.entrada[2])
    
    # Fuente -> MIJA (3 fases)
    m.conectar(fuente.salida[0], mija.terminales[0])
    m.conectar(fuente.salida[1], mija.terminales[1])
    m.conectar(fuente.salida[2], mija.terminales[2])
    
    # MIJA -> Medidor (corrientes)
    m.conectar(mija.salida[0], medidor.corrientes[0])
    m.conectar(mija.salida[1], medidor.corrientes[1])
    m.conectar(mija.salida[2], medidor.corrientes[2])
    
    # MIJA -> Eje (Te, wm, th_rm)
    m.conectar(mija.salida[8], eje.entrada[0])  # Te -> entrada 0
    m.conectar(eje.salida[0], mija.puerto_mecanico[0])  # wm -> entrada 3
    m.conectar(eje.salida[1], mija.puerto_mecanico[1])  # th_rm -> entrada 4
    
    # PMDC -> Eje
    m.conectar(pmdc.salida[3], eje.entrada[1])  # Te -> entrada 1
    m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])  # wm -> entrada 1
    m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])  # th_rm -> entrada 2
    
    # TL_CERO -> Eje
    m.conectar(tl_cero.salida, eje.entrada[2])  # T_L -> entrada 2
    
    # PMDC -> Boost
    m.conectar(pmdc.salida[5], boost.entrada[0])  # V_t -> Vin
    m.conectar(duty_fijo.salida, boost.d)  # duty -> boost.d
    m.conectar(boost.salida[0], pmdc.entrada[0])  # Vout -> V_a (armadura)
    
    # Boost -> Bateria
    m.conectar(boost.salida[1], bateria.entrada[0])  # I_L -> I_load
    
    # Actually, let me check the connections more carefully from the JSON
    # The JSON shows:
    # - PMDC output 5 (V_t) -> Boost input 0
    # - Boost output 1 (I_dc) -> Bateria input 0
    # - Boost output 0 (V_dc?) -> PMDC input 0 (armadura)
    # - Bateria output 0 -> PMDC input 0? No, that doesn't match
    
    # Let me just run and see what happens
    
    print("Ejecutando pre-simulación...")
    res = m.run(t_final, registrar=[mija, eje, pmdc, boost, bateria, medidor])
    
    print(f"Simulación completada: {len(res.t)} pasos")
    
    # Ver qué claves tiene el resultado
    print(f"\nClaves en resultado: {list(res.keys())}")
    for key in res.keys():
        arr = np.asarray(res[key])
        print(f"  {key}: shape={arr.shape}")
    
    # Extraer estados de MIJA
    mija_data = np.asarray(res["mija"]).reshape(-1, 13)
    eje_data = np.asarray(res["eje"]).reshape(-1, 2)
    pmdc_data = np.asarray(res["pmdc"]).reshape(-1, 7)
    boost_data = np.asarray(res["boost"]).reshape(-1, 2)
    bateria_data = np.asarray(res["bat"]).reshape(-1, 3)
    medidor_data = np.asarray(res["medidor"]).reshape(-1, 3)
    
    print("\n=== ESTADOS FINALES ===")
    
    # MIJA
    print("\nMIJA (mija_175w):")
    for i, name in enumerate(['ia','ib','ic','iqs','ids','wm','th_rm','th_e','Te','P_cu','iar','ibr','icr']):
        print(f"  {name}: {mija_data[-1,i]:.6f}")
    
    # Eje
    print("\nEje (eje_acople):")
    for i, name in enumerate(['wm', 'th_rm']):
        print(f"  {name}: {eje_data[-1,i]:.6f}")
    
    # PMDC
    print("\nPMDC (pmdc_my1020):")
    for i, name in enumerate(['ia','if','wm','th_rm','Te','Ea','V_t','P_cu']):
        if i < pmdc_data.shape[1]:
            print(f"  {name}: {pmdc_data[-1,i]:.6f}")
    
    # Boost
    print("\nBoost:")
    for i, name in enumerate(['I_L', 'V_C']):
        print(f"  {name}: {boost_data[-1,i]:.6f}")
    
    # Bateria
    print("\nBateria:")
    for i, name in enumerate(['SOC', 'V_oc', 'I']):
        print(f"  {name}: {bateria_data[-1,i]:.6f}")
    
    # Medidor
    print("\nMedidor (P, Q, Pm):")
    print(f"  P: {medidor_data[-1,0]:.6f}")
    print(f"  Q: {medidor_data[-1,1]:.6f}")
    print(f"  Pm: {medidor_data[-1,2]:.6f}")
    
    # Preparar estados iniciales para MIJA (orden C: iqs, ids, iqr, idr, wm, th)
    # Necesitamos iqr, idr de las corrientes de rotor
    iar = mija_data[-1, 10]
    ibr = mija_data[-1, 11]
    icr = mija_data[-1, 12]
    th_e = mija_data[-1, 7]
    
    # Clarke + Park
    i_alphar = (2/3) * (iar - 0.5*ibr - 0.5*icr)
    i_betar = (2/3) * (np.sqrt(3)/2 * (ibr - icr))
    c = np.cos(th_e)
    s = np.sin(th_e)
    iqr = c * i_alphar + s * i_betar
    idr = -s * i_alphar + c * i_betar
    
    iqs_final = mija_data[-1, 3]
    ids_final = mija_data[-1, 4]
    wm_final = mija_data[-1, 5]
    th_final = mija_data[-1, 6]
    
    estados_mija = [iqs_final, ids_final, iqr, idr, wm_final, th_final]
    
    print(f"\n=== ESTADOS INICIALES MIJA (orden C) ===")
    print(f"estados_iniciales = {estados_mija}")
    
    # Estados iniciales Eje (wm, th)
    wm_eje = eje_data[-1, 0]
    th_eje = eje_data[-1, 1]
    print(f"\n=== ESTADOS INICIALES EJE ===")
    print(f"wm_init = {wm_eje:.6f}")
    print(f"th_init = {th_eje:.6f}")
    
    # Estados iniciales PMDC (ia, if, wm, th) - 4 estados
    # PMDC estados: [ia, if, wm, th] (n_state=4)
    ia_pmdc = pmdc_data[-1, 0]
    if_pmdc = pmdc_data[-1, 1] if pmdc_data.shape[1] > 1 else 0.0
    wm_pmdc = pmdc_data[-1, 2]
    th_pmdc = pmdc_data[-1, 3]
    estados_pmdc = [ia_pmdc, if_pmdc, wm_pmdc, th_pmdc]
    print(f"\n=== ESTADOS INICIALES PMDC ===")
    print(f"estados_iniciales = {estados_pmdc}")
    
    # Estados iniciales Boost (I_L, V_C) - 2 estados
    iL_boost = boost_data[-1, 0]
    vC_boost = boost_data[-1, 1]
    estados_boost = [iL_boost, vC_boost]
    print(f"\n=== ESTADOS INICIALES BOOST ===")
    print(f"estados_iniciales = {estados_boost}")
    
    # Estados iniciales Bateria (SOC, V_oc, V_term?) - 3 estados
    soc_bat = bateria_data[-1, 0]
    voc_bat = bateria_data[-1, 1]
    i_bat = bateria_data[-1, 2]
    estados_bat = [soc_bat, voc_bat, i_bat]
    print(f"\n=== ESTADOS INICIALES BATERIA ===")
    print(f"estados_iniciales = {estados_bat}")
    
    # Guardar todo
    out = {
        "mija": {"estados_iniciales": estados_mija},
        "eje": {"wm_init": wm_eje, "th_init": th_eje},
        "pmdc": {"estados_iniciales": estados_pmdc},
        "boost": {"estados_iniciales": estados_boost},
        "bateria": {"estados_iniciales": estados_bat}
    }
    
    pathlib.Path("estados_iniciales_completos.json").write_text(json.dumps(out, indent=2))
    print("\nGuardado en estados_iniciales_completos.json")
    
    return out

if __name__ == "__main__":
    main()