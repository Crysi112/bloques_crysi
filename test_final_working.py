#!/usr/bin/env python3
"""
Simulación MIJA-CD FUNCIONAL:
- Memory (1-sample delay) para romper lazo algebraico V_t <-> V_a
- Rampa de tensión MIJA rápida (0.1s) para que produzca torque inmediatamente
- Duty fijo en steady-state (~0.45 para 98W)
- Boost con carga resistiva equivalente (R=25.37)
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaInduccion, MaquinaDCImanesPermanentes
from bloques_crysi.potencia import ConvertidorBoost
from bloques_crysi.scope import Scope
import numpy as np

# ============================================================
# PARÁMETROS EXACTOS DE LA TESIS (Tablas 4.1, 4.3, 4.4)
# ============================================================

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# 1. RED AC - Rampa rápida (0.1s en lugar de 2s)
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 0.1))

# 2. MIJA (Motor primario - IMPONE VELOCIDAD)
mija = m.add(MaquinaInduccion('mija', 
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# 3. PMDC (Generador)
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

# 4. Eje mecánico acoplado
eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))
tl = m.add(FuenteConstante('tl', 0.0))

# 5. Boost promediado con carga resistiva equivalente
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))

# 6. Duty fijo en steady-state para 98W (D≈0.45)
duty = m.add(FuenteConstante('duty', 0.45))

# 7. Memory (1 muestra de retardo) para romper lazo algebraico
# V_a(k) = Vin(k-1). Condición inicial = Vin steady-state ≈ 21V
ud = m.add(Memory('ud_break', initial_condition=21.0))

# ============================================================
# CONEXIONES
# ============================================================
# AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])    # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])    # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])         # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC: PMDC -> Boost con Memory rompiendo lazo
# PMDC terminal voltage (V_t) -> Boost Vin
m.conectar(pmdc.salida[5], boost.entrada[0])
# Boost Vin -> Memory -> PMDC armature voltage (V_a)
m.conectar(boost.entrada[0], ud.entrada[0])
m.conectar(ud.salida[0], pmdc.entrada[0])

# Duty fijo
m.conectar(duty.salida, boost.d)

# ============================================================
# SCOPES
# ============================================================
s_m = m.add(Scope('scope_mec', anchos=[1,1,1], guiones=['wm', 'Te_MIJA', 'Te_PMDC'], mostrar=False))
m.conectar(eje.salida[0], s_m.canales[0])
m.conectar(mija.salida[8], s_m.canales[1])
m.conectar(pmdc.salida[3], s_m.canales[2])

s_e = m.add(Scope('scope_elec', anchos=[1,1,1], guiones=['V_t', 'Ea', 'Ia'], mostrar=False))
m.conectar(pmdc.salida[5], s_e.canales[0])
m.conectar(pmdc.salida[4], s_e.canales[1])
m.conectar(pmdc.salida[0], s_e.canales[2])

s_b = m.add(Scope('scope_boost', anchos=[1,1], guiones=['Vout', 'IL'], mostrar=False))
m.conectar(boost.salida[0], s_b.canales[0])
m.conectar(boost.salida[1], s_b.canales[1])

s_p = m.add(Scope('scope_pot', anchos=[1], guiones=['P_ac'], mostrar=False))
# Medidor de potencia AC
medidor = m.add(MedidorPotencia('med', 3, True))
for i in range(3):
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])
m.conectar(medidor.salida[0], s_p.canales[0])

# ============================================================
# EJECUCIÓN
# ============================================================
print('Ejecutando 5s en lazo abierto...')
res = m.run(5.0, registrar=[s_m, s_e, s_b, s_p])
print('OK')

# Análisis
t = res.t
wm = np.asarray(res.get('scope_mec'))[:, 0] * 60 / (2*np.pi)
Te_mija = np.asarray(res.get('scope_mec'))[:, 1]
Te_pmdc = np.asarray(res.get('scope_mec'))[:, 2]
V_t = np.asarray(res.get('scope_elec'))[:, 0]
Ea = np.asarray(res.get('scope_elec'))[:, 1]
Ia = np.asarray(res.get('scope_elec'))[:, 2]
Vout = np.asarray(res.get('scope_boost'))[:, 0]
IL = np.asarray(res.get('scope_boost'))[:, 1]
P_ac = np.asarray(res.get('scope_pot')).ravel()

# Estado estable (últimos 1s)
k_ss = t > 4.0

print(f"\n--- RESULTADOS LAZO ABIERTO (D=0.45 fijo) ---")
print(f"wm:       {np.mean(wm[k_ss]):.1f} RPM (Tesis wm_final: 1719.4)")
print(f"Te_MIJA:  {np.mean(Te_mija[k_ss]):.4f} Nm")
print(f"Te_PMDC:  {np.mean(Te_pmdc[k_ss]):.4f} Nm (Tesis Te_final: 0.635)")
print(f"V_t:      {np.mean(V_t[k_ss]):.1f} V (Tesis V_t_ss: 18.7)")
print(f"Ea:       {np.mean(Ea[k_ss]):.1f} V")
print(f"Ia:       {np.mean(Ia[k_ss]):.2f} A (Tesis Ia_ss: 3.48)")
print(f"Vout:     {np.mean(Vout[k_ss]):.1f} V")
print(f"IL:       {np.mean(IL[k_ss]):.2f} A")
print(f"P_ac:     {np.mean(P_ac[k_ss]):.1f} W (Referencia: 98W)")

# Verificar NaN
for name, arr in [('wm', wm), ('V_t', V_t), ('Ia', Ia), ('Vout', Vout), ('IL', IL)]:
    if np.any(np.isnan(arr)):
        print(f"⚠️  {name} tiene NaN!")
    else:
        print(f"✅  {name} sin NaN")

print("\n✅ SIMULACIÓN LAZO ABIERTO COMPLETADA")