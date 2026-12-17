#!/usr/bin/env python3
"""Test PMDC con boost promediado"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaDCImanesPermanentes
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

# 4. Velocidad fija (simulando MIJA)
vel = m.add(FuenteConstante('vel', 187.65))  # rad/s

# Conectar boost a PMDC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a
m.conectar(duty.salida, boost.d)  # duty -> boost.d

# Velocidad mecánica
m.conectar(vel.salida, pmdc.puerto_mecanico[0])  # wm

# Scopes
s_b = m.add(Scope('scope_boost', anchos=[1,1], guiones=['Vout', 'IL'], mostrar=False))
m.conectar(pmdc.salida[5], s_b.canales[0])  # V_t
m.conectar(boost.salida[0], s_b.canales[1])  # Vout

s_e = m.add(Scope('scope_elec', anchos=[1,1,1], guiones=['V_t', 'E_a', 'I_a'], mostrar=False))
m.conectar(pmdc.salida[5], s_e.canales[0])
m.conectar(pmdc.salida[4], s_e.canales[1])
m.conectar(pmdc.salida[0], s_e.canales[2])

print('Ejecutando 2s...')
res = m.run(2.0, registrar=[])
print('OK')

import numpy as np
# No scopes, just verify it runs
print('Simulación completada')