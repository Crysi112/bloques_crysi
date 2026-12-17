#!/usr/bin/env python3
"""Test boost promediado simple con carga resistiva"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.potencia import ConvertidorBoost, Resistencia
from bloques_crysi.scope import Scope
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

vin = m.add(FuenteConstante('vin', 20.0))
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))
duty = m.add(FuenteConstante('duty', 0.55))
rload = m.add(Resistencia('rload', 25.37))

m.conectar(vin.salida, boost.entrada)
m.conectar(duty.salida, boost.d)
m.conectar(boost.salida[0], rload.entrada)

s_b = m.add(Scope('scope_boost', anchos=[1,1], guiones=['Vout', 'IL'], mostrar=False))
m.conectar(boost.salida[0], s_b.canales[0])
m.conectar(boost.salida[1], s_b.canales[1])

print('Ejecutando 0.1s duty=0.55...')
res = m.run(0.1, registrar=[s_b])
print('OK')

import numpy as np
t = res.t
Vout = np.asarray(res.get('scope_boost'))[:, 0]
IL = np.asarray(res.get('scope_boost'))[:, 1]
print(f'Vout: {Vout[-1]:.2f} V')
print(f'IL: {IL[-1]:.4f} A')