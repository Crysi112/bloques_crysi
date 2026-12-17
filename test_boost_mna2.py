#!/usr/bin/env python3
"""
Test BoostConBateriaMNA - check ports
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.potencia import BoostConBateriaMNA

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

boost = m.add(BoostConBateriaMNA('boost', 
    L=0.0015, C=0.00047, 
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4))

print(f"n_in = {boost.n_in}")
print(f"n_out = {boost.n_out}")
print(f"n_state = {boost.n_state}")
print(f"entrada: {boost.entrada}")
print(f"salida: {boost.salida}")
print(f"d: {getattr(boost, 'd', 'NO d port')}")