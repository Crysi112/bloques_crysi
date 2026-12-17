#!/usr/bin/env python3
"""
Prueba simple del modelo MIJA-CD
"""

import sys
import numpy as np
sys.path.insert(0, '/home/crysi/OneDrive/bloques_crysi/src')

from bloques_crysi.modelo import Modelo
from bloques_crysi import (
    FuenteTrifasica, FuenteConstante,
    MaquinaInduccion, MaquinaDCImanesPermanentes,
    EjeMecanico, BoostConBateriaMNA, Bateria,
    MedidorPotencia, Scope
)

# Parámetros simplificados
dt = 1e-4
t_final = 1.0  # Solo 1 segundo para prueba rápida

print("Creando modelo...")
m = Modelo(dt=dt, metodo="rk4", max_iter=50, tol=1e-9, w_opt=1.0)

# Bloques
red = m.add(FuenteTrifasica("red_ac", amplitud=169.83, frecuencia=60.0, fase=0.0, t_ramp=0.5))
medidor = m.add(MedidorPotencia("medidor", fases=3, con_Q=True))
mija = m.add(MaquinaInduccion("mija", rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040, P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))
pmdc = m.add(MaquinaDCImanesPermanentes("pmdc", r_a=0.295, L_a=0.000436, Kt=0.1098, J=0.0022, Bm=0.0005, mecanica_interna=False))
eje = m.add(EjeMecanico("eje", n_maquinas=2, J_eq=0.0044, Bm_eq=0.0014, wm_init=188.5, th_init=0.0))
boost = m.add(BoostConBateriaMNA("boost_bat", L=0.0015, C=0.00047, Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0, R_load=1e6, fsw=5000.0, dt=1e-4))
bateria = m.add(Bateria("bat", tipo="litio", Vnom=36.0, Qrated=20.0, SOCinit=50.0, R=0.018, tau=30.0, eta_c=1.0, histeresis=False, termica=True, C_th=30000.0, R_th=0.3, alpha=0.0035, T_amb=25.0))
tl_cero = m.add(FuenteConstante("tl_cero", 0.0))

# Conexiones AC
for i in range(3):
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])
m.conectar(pmdc.salida[3], eje.entrada[1])
m.conectar(tl_cero.salida, eje.entrada[2])
m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(bateria.salida[1], boost.entrada[2]) # V_ocv -> V_ocv
m.conectar(boost.salida[1], bateria.entrada[0]) # I_L -> I_bat
m.conectar(boost.salida[0], pmdc.entrada[0])    # Vout -> V_a

# Duty fijo para prueba
duty_fijo = m.add(FuenteConstante("duty_fijo", 0.5))
m.conectar(duty_fijo.salida, boost.entrada[1])   # duty

# Scope (mostrar=False para no bloquear)
s_p = m.add(Scope("scope_pot", anchos=[1], guiones=["P_med"], titulo="Potencia", mostrar=False))
m.conectar(medidor.salida[0], s_p.canales[0])

s_wm = m.add(Scope("scope_wm", anchos=[1], guiones=["wm"], titulo="Velocidad", mostrar=False))
m.conectar(eje.salida[0], s_wm.canales[0])

print(f"Ejecutando simulación {t_final}s...")
res = m.run(t_final, registrar=[s_p, s_wm, medidor, mija, pmdc, eje, boost, bateria])

print("Simulación completada!")
print(f"Keys: {list(res.keys())}")

# Resultados
t = res.t
P_med = np.asarray(res.get_2d("scope_pot"))[:, 0]
wm = np.asarray(res.get_2d("scope_wm"))[:, 0] * 60 / (2*3.14159)

import numpy as np
print(f"P_med final: {P_med[-1]:.1f} W")
print(f"wm final: {wm[-1]:.1f} RPM")
print(f"Pasos: {len(t)}")