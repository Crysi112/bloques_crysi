#!/usr/bin/env python3
"""Test PMDC con boost promediado - con eje mecánico"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaDCImanesPermanentes
from bloques_crysi.bloques import EjeMecanico
from bloques_crysi.potencia import ConvertidorBoost
from bloques_crysi.scope import Scope
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# 1. PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

# 2. Boost promediado
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))

# 3. Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))

# 4. Eje mecánico (proporciona wm y th)
eje = m.add(EjeMecanico('eje', 1, 0.0022, 0.0005, 187.65, 0.0))

# Carga mecánica externa (0)
tl = m.add(FuenteConstante('tl', 0.0))

# Conectar boost a PMDC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
m.conectar(duty.salida, boost.d)

# Conectar PMDC a eje mecánico
m.conectar(pmdc.salida[3], eje.entrada[0])  # Te_PMDC -> eje.entrada[0] (Te)
m.conectar(tl.salida, eje.entrada[1])       # T_L -> eje.entrada[1]

# Eje -> PMDC (wm y th)
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])  # wm
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])  # th

# Boost
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Scopes
s_b = m.add(Scope('scope_boost', anchos=[1,1], guiones=['Vout', 'IL'], mostrar=False))
m.conectar(pmdc.salida[5], s_b.canales[0])  # V_t
m.conectar(boost.salida[0], s_b.canales[1])  # Vout

s_e = m.add(Scope('scope_elec', anchos=[1,1,1], guiones=['V_t', 'E_a', 'I_a'], mostrar=False))
m.conectar(pmdc.salida[5], s_e.canales[0])
m.conectar(pmdc.salida[4], s_e.canales[1])
m.conectar(pmdc.salida[0], s_e.canales[2])

print('Ejecutando 0.1s...')
res = m.run(0.1, registrar=[s_b, s_e])
print('OK')

import numpy as np
t = res.t
Vout = np.asarray(res.get('scope_boost'))[:, 0]
IL = np.asarray(res.get('scope_boost'))[:, 1]
Vt = np.asarray(res.get('scope_elec'))[:, 0]
Ea = np.asarray(res.get('scope_elec'))[:, 1]
Ia = np.asarray(res.get('scope_elec'))[:, 2]

print(f'Vout: {Vout[-1]:.2f} V')
print(f'Vt: {Vt[-1]:.2f} V')
print(f'Ea: {Ea[-1]:.2f} V')
print(f'Ia: {Ia[-1]:.4f} A')
print(f'Vt < Ea? {Vt[-1] < Ea[-1]}')
print(f'Potencia PMDC: {Vt[-1]*Ia[-1]:.2f} W')
print('Simulación completada')