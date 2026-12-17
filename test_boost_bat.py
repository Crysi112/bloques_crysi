#!/usr/bin/env python3
"""
Test ConvertidorBoost with fixed duty and Bateria
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.potencia import ConvertidorBoost
from bloques_crysi.baterias import Bateria
from bloques_crysi.scope import Scope
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# Boost with L=1.5mH, C=470uF, R=1e6 (very large, effectively no load)
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=1e6))

# Battery 36V
bat = m.add(Bateria('bat',
    tipo="litio", Vnom=36.0, Qrated=20.0,
    SOCinit=50.0, tau=30.0, R=0.018,
    eta_c=1.0, histeresis=False, termica=True,
    C_th=30000.0, R_th=0.3, alpha=0.0035, T_amb=25.0))

# Fixed input voltage (PMDC terminal voltage)
vin = m.add(FuenteConstante('vin', 20.0))

# Fixed duty
duty = m.add(FuenteConstante('duty', 0.5))

# Connect
m.conectar(vin.salida, boost.entrada)
m.conectar(duty.salida, boost.d)
m.conectar(boost.salida[0], bat.entrada[0])   # Vout -> battery current input? NO!

# Wait - battery input is current, but boost output[0] is Vout!
# The boost output[1] is IL (inductor current)
# This connection is WRONG - we're connecting Vout to battery current input

# Let me fix: battery takes current, but what current?
# The boost output capacitor current = (1-D)*IL - Vout/R
# But R=1e6 so Vout/R ≈ 0
# So capacitor current ≈ (1-D)*IL
# But battery is connected to Vout, so I_bat = capacitor current

print("Testing WRONG connection (Vout -> I_bat)...")
res = m.run(0.01, registrar=[])
print("Done")