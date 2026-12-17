#!/usr/bin/env python3
"""
Test PMDC with V_a unconnected
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.maquinas import MaquinaDCImanesPermanentes
from bloques_crysi.bloques import FuenteConstante
from bloques_crysi.scope import Scope
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

# NO connection to pmdc.entrada[0] (V_a)

wm = m.add(FuenteConstante('wm', 187.65))
th = m.add(FuenteConstante('th', 0.0))

m.conectar(wm.salida, pmdc.puerto_mecanico[0])
m.conectar(th.salida, pmdc.puerto_mecanico[1])

s_ia = m.add(Scope('scope_ia', anchos=[1], guiones=['ia'], mostrar=False))
m.conectar(pmdc.salida[0], s_ia.canales[0])

s_ea = m.add(Scope('scope_ea', anchos=[1], guiones=['Ea'], mostrar=False))
m.conectar(pmdc.salida[4], s_ea.canales[0])

s_vt = m.add(Scope('scope_vt', anchos=[1], guiones=['V_t'], mostrar=False))
m.conectar(pmdc.salida[5], s_vt.canales[0])

s_te = m.add(Scope('scope_te', anchos=[1], guiones=['Te'], mostrar=False))
m.conectar(pmdc.salida[3], s_te.canales[0])

res = m.run(0.1, registrar=[s_ia, s_ea, s_vt, s_te])
print(f"Time steps: {len(res.t)}")
ia = np.asarray(res.get('scope_ia')).ravel()
ea = np.asarray(res.get('scope_ea')).ravel()
vt = np.asarray(res.get('scope_vt')).ravel()
te = np.asarray(res.get('scope_te')).ravel()
print(f"ia: {ia[:5]} ... {ia[-5:]}")
print(f"Ea: {ea[:5]} ... {ea[-5:]}")
print(f"V_t: {vt[:5]} ... {vt[-5:]}")
print(f"Te: {te[:5]} ... {te[-5:]}")