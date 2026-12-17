#!/usr/bin/env python3
"""
Pre-simulación para calcular flux linkages en estado estacionario de la MIJA.
Ejecuta solo MIJA + FuenteTrifasica por 2s (t_ramp) y extrae los 6 estados finales.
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
    FuenteConstante,
)

def main():
    # Parámetros de la MIJA (del modelo JSON)
    rs = 12.45
    rr = 9.58
    Lm = 0.415
    Lls = 0.04
    Llr = 0.04
    P = 4.0
    J = 0.0022
    Bm = 0.0005
    
    # Fuente trifásica
    V_amp = 169.83  # 208V RMS * sqrt(2) * sqrt(2/3) = 169.83 peak phase
    freq = 60.0
    t_ramp = 2.0
    
    dt = 1e-4
    metodo = "euler"
    t_final = t_ramp  # Solo hasta que termina la rampa
    
    print(f"Pre-simulación MIJA: dt={dt}, metodo={metodo}, t_final={t_final}s")
    print(f"  rs={rs}, rr={rr}, Lm={Lm}, Lls={Lls}, Llr={Llr}, P={P}, J={J}, Bm={Bm}")
    print(f"  V_amp={V_amp}, freq={freq}, t_ramp={t_ramp}")
    
    # Modelo mínimo: solo MIJA + FuenteTrifasica
    m = Modelo(dt=dt, metodo=metodo)
    
    fuente = FuenteTrifasica("red_ac", V_amp, freq, 0.0, t_ramp)
    # Usar mecanica_interna=True para pre-simulación (necesita solo T_L como entrada mecánica)
    mija = MaquinaInduccion("mija", rs, rr, Lm, Lls, Llr, P, J, Bm, 0.0, True)
    tl_cero = FuenteConstante("tl_cero", 0.0)  # Torque de carga cero
    
    m.add(fuente)
    m.add(mija)
    m.add(tl_cero)
    
    # Conectar fuente -> MIJA (3 fases)
    m.conectar(fuente.salida[0], mija.terminales[0])  # va -> ia
    m.conectar(fuente.salida[1], mija.terminales[1])  # vb -> ib
    m.conectar(fuente.salida[2], mija.terminales[2])  # vc -> ic
    
    # Conectar torque de carga (entrada mecánica T_L, índice 3 cuando mecanica_interna=True)
    m.conectar(tl_cero.salida, mija.T_L)
    
    # Ejecutar pre-simulación
    res = m.run(t_final, registrar=[mija])
    
    # Debug: ver qué claves tiene el resultado
    print(f"\nClaves en resultado: {list(res.keys())}")
    for key in res.keys():
        arr = np.asarray(res[key])
        print(f"  {key}: shape={arr.shape}, ndim={arr.ndim}")
    
    # Los outputs están en res["mija"] como array (n_steps, 13)
    # NOMBRES = ["ia", "ib", "ic", "iqs", "ids", "wm", "th_rm", "th_e", "Te", "P_cu", "i'ar", "i'br", "i'cr"]
    mija_data = np.asarray(res["mija"])  # shape (n_steps, 13)
    print(f"\nOutputs finales (13 canales):")
    for i, nombre in enumerate(mija.NOMBRES):
        val = mija_data[-1, i]
        print(f"  {nombre}: {val:.6f}")
    
    # Extraer estados finales
    # Estados de MaquinaInduccion (n_state=6): [iqs, ids, iqr, idr, wm, th]
    # Los outputs indices: 3=iqs, 4=ids, 5=wm, 6=th_rm, 7=th_e, 10=i'ar, 11=i'br, 12=i'cr
    
    iqs_final = mija_data[-1, 3]
    ids_final = mija_data[-1, 4]
    wm_final = mija_data[-1, 5]
    th_final = mija_data[-1, 6]
    th_e = mija_data[-1, 7]
    
    # Corrientes de rotor referidas al estator (i'ar, etc. -> iqr, idr)
    # Transformada de Clarke + Park para obtener iqr, idr
    # i'ar, i'br, i'cr son las corrientes de rotor referidas en abc
    iar = mija_data[-1, 10]
    ibr = mija_data[-1, 11]
    icr = mija_data[-1, 12]
    
    # Clarke (abc -> alpha-beta)
    i_alphar = (2/3) * (iar - 0.5*ibr - 0.5*icr)
    i_betar = (2/3) * (np.sqrt(3)/2 * (ibr - icr))
    
    # Park (alpha-beta -> dq) - ángulo eléctrico th_e
    c = np.cos(th_e)
    s = np.sin(th_e)
    iqr = c * i_alphar + s * i_betar
    idr = -s * i_alphar + c * i_betar
    
    print(f"\nCorrientes dq finales:")
    print(f"  iqs = {iqs_final:.6f} A")
    print(f"  ids = {ids_final:.6f} A")
    print(f"  iqr = {iqr:.6f} A")
    print(f"  idr = {idr:.6f} A")
    print(f"  wm  = {wm_final:.6f} rad/s")
    print(f"  th  = {th_final:.6f} rad")
    
    # Calcular flux linkages (lambda = L*i + Lm*i_rotor)
    Ls = Lls + Lm
    Lr = Llr + Lm
    lqs = Ls * iqs_final + Lm * iqr
    lds = Ls * ids_final + Lm * idr
    lqr = Lm * iqs_final + Lr * iqr
    ldr = Lm * ids_final + Lr * idr
    
    print(f"\nFlux linkages (estado estacionario estimado):")
    print(f"  lqs = {lqs:.6f} Wb")
    print(f"  lds = {lds:.6f} Wb")
    print(f"  lqr = {lqr:.6f} Wb")
    print(f"  ldr = {ldr:.6f} Wb")
    print(f"  wm  = {wm_final:.6f} rad/s")
    print(f"  th  = {th_final:.6f} rad")
    
    # Estado en orden del modelo C: [iqs, ids, iqr, idr, wm, th]
    estados = [iqs_final, ids_final, iqr, idr, wm_final, th_final]
    
    print(f"\nEstados iniciales para modelo completo (orden C):")
    print(f"  estados_iniciales = {estados}")
    
    # También guardar como JSON para fácil uso
    out = {
        "estados_iniciales": estados,
        "flux_linkages": {"lqs": lqs, "lds": lds, "lqr": lqr, "ldr": ldr},
        "corrientes_dq": {"iqs": iqs_final, "ids": ids_final, "iqr": iqr, "idr": idr},
        "mecanica": {"wm": wm_final, "th": th_final}
    }
    
    pathlib.Path("estados_iniciales_mija.json").write_text(json.dumps(out, indent=2))
    print("\nGuardado en estados_iniciales_mija.json")
    
    return estados

if __name__ == "__main__":
    main()