#!/usr/bin/env python3
"""Test MIJA-CD con boost promediado"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaInduccion, MaquinaDCImanesPermanentes
from bloques_crysi.potencia import ConvertidorBoost
from bloques_crysi.scope import Scope
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# 1. Red AC
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# 2. MIJA
mija = m.add(MaquinaInduccion('mija', 
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# 3. PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

# 5. Eje
eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

# 6. Carga mecánica
tl = m.add(FuenteConstante('tl', 0.0))

# 6. Boost promediado
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))

# 7. Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))

# ============================================================
# CONEXIONES AC
# ============================================================
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# ============================================================
# CONEXIONES MECÁNICAS
# ============================================================
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# ============================================================
# CONEXIONES DC: PMDC -> Boost
# ============================================================
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
m.conectar(duty.salida, boost.d)

# ============================================================
# SCOPES
# ============================================================
s_p = m.add(Scope('scope_pot', anchos=[1], guiones=['P_med'], mostrar=False))
m.conectar(medidor.salida[0], s_p.canales[0])

s_b = m.add(Scope('scope_boost', anchos=[1,1], guiones=['Vout', 'IL'], mostrar=False))
m.conectar(pmdc.salida[5], s_b.canales[0])  # V_t
m.conectar(boost.salida[0], s_b.canales[1])  # Vout

s_m = m.add(Scope('scope_mec', anchos=[1,1,1], guiones=['wm', 'Te_MIJA', 'Te_PMDC'], mostrar=False))
m.conectar(eje.salida[0], s_m.canales[0])
m.conectar(mija.salida[8], s_m.canales[1])
m.conectar(pmdc.salida[3], s_m.canales[2])

print('Ejecutando 2s duty=0.55 (promediado)...')
res = m.run(2.0, registrar=[s_b, s_p, s_m])
print('OK')

import numpy as np
t = res.t
P = np.asarray(res.get('scope_pot')).ravel()
Vout = np.asarray(res.get('scope_boost'))[:, 0]
IL = np.asarray(res.get('scope_boost'))[:, 1]
wm = np.asarray(res.get('scope_mec'))[:, 0] * 60 / (2*np.pi)
Te_mija = np.asarray(res.get('scope_mec'))[:, 1]
Te_pmdc = np.asarray(res.get('scope_mec'))[:, 2]

print(f'P final: {P[-1]:.1f} W')
print(f'Vout: {Vout[-1]:.2f} V')
print(f'IL: {IL[-1]:.3f} A')
print(f'wm final: {wm[-1]:.1f} RPM')
print(f'Te_MIJA: {Te_mija[-1]:.4f} Nm')
print(f'Te_PMDC: {Te_pmdc[-1]:.4f} Nm')