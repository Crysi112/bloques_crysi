#!/usr/bin/env python3
"""
Test BoostConBateriaMNA (integrated boost + battery)
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.potencia import BoostConBateriaMNA
from bloques_crysi.scope import Scope
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# BoostConBateriaMNA: L=1.5mH, C=470uF, Vbat_nom=36V, R_bat=0.018, Q_bat=20Ah, SOC=50%
boost = m.add(BoostConBateriaMNA('boost', 
    L=0.0015, C=0.00047, 
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4))

# Fixed input voltage (PMDC terminal voltage)
vin = m.add(FuenteConstante('vin', 20.0))

# Fixed duty
duty = m.add(FuenteConstante('duty', 0.5))

# Connect: Vin, duty, V_ocv (but V_ocv is internal from SOC)
# Inputs: [Vin, duty, V_ocv] - V_ocv is internal
m.conectar(vin.salida, boost.entrada[0])
m.conectar(duty.salida, boost.entrada[1])

# Scopes
s_v = m.add(Scope('scope_v', anchos=[1], guiones=['Vout'], mostrar=False))
m.conectar(boost.salida[0], s_v.canales[0])

s_il = m.add(Scope('scope_il', anchos=[1], guiones=['IL'], mostrar=False))
m.conectar(boost.salida[1], s_il.canales[0])

s_ibat = m.add(Scope('scope_ibat', anchos=[1], guiones=['I_bat'], mostrar=False))
m.conectar(boost.salida[2], s_ibat.canales[0])

# Run 100ms
res = m.run(0.1, registrar=[s_v, s_il, s_ibat])
print(f"Time steps: {len(res.t)}")
vout = np.asarray(res.get('scope_v')).ravel()
il = np.asarray(res.get('scope_il')).ravel()
ibat = np.asarray(res.get('scope_ibat')).ravel()
print(f"Vout: start={vout[0]:.3f}, end={vout[-1]:.3f}, max={np.max(vout):.3f}")
print(f"IL: start={il[0]:.3f}, end={il[-1]:.3f}, max={np.max(il):.3f}")
print(f"I_bat: start={ibat[0]:.3f}, end={ibat[-1]:.3f}, max={np.max(ibat):.3f}")
print(f"Has NaN: Vout={np.any(np.isnan(vout))}, IL={np.any(np.isnan(il))}, Ibat={np.any(np.isnan(ibat))}")

# Theory: Vout = Vin/(1-D) = 20/0.5 = 40V
# Battery 36V with R=0.018, so I_bat = (40-36)/0.018 = 222A (huge!)
# But battery OCV at 50% SOC is not 36V exactly