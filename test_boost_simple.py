#!/usr/bin/env python3
"""
Test ConvertidorBoost with fixed duty and resistive load
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.potencia import ConvertidorBoost
from bloques_crysi.scope import Scope
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# Boost with L=1.5mH, C=470uF, R=25.37
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))

# Fixed input voltage (simulating PMDC terminal voltage ~20V)
vin = m.add(FuenteConstante('vin', 20.0))

# Fixed duty
duty = m.add(FuenteConstante('duty', 0.5))

# Connect
m.conectar(vin.salida, boost.entrada)
m.conectar(duty.salida, boost.d)

# Scopes
s_v = m.add(Scope('scope_v', anchos=[1], guiones=['Vout'], mostrar=False))
m.conectar(boost.salida[0], s_v.canales[0])

s_i = m.add(Scope('scope_i', anchos=[1], guiones=['IL'], mostrar=False))
m.conectar(boost.salida[1], s_i.canales[0])

# Run 100ms
res = m.run(0.1, registrar=[s_v, s_i])
print(f"Time steps: {len(res.t)}")
vout = np.asarray(res.get('scope_v')).ravel()
il = np.asarray(res.get('scope_i')).ravel()
print(f"Vout: start={vout[0]:.3f}, end={vout[-1]:.3f}, max={np.max(vout):.3f}")
print(f"IL: start={il[0]:.3f}, end={il[-1]:.3f}, max={np.max(il):.3f}")
print(f"Has NaN: Vout={np.any(np.isnan(vout))}, IL={np.any(np.isnan(il))}")

# Steady state theory: Vout = Vin/(1-D) = 20/0.5 = 40V
# IL = Vout/R = 40/25.37 = 1.58A
print(f"\nTheory: Vout_ss=40V, IL_ss=1.58A")