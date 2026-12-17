#!/usr/bin/env python3
"""
Test PMDC alone with fixed V_a and imposed speed
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.maquinas import MaquinaDCImanesPermanentes
from bloques_crysi.bloques import FuenteConstante
from bloques_crysi.scope import Scope
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# PMDC with mecanica_interna=False (speed imposed externally)
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

# Fixed armature voltage
va = m.add(FuenteConstante('va', 20.0))

# Fixed speed (187.65 rad/s = 1800 RPM)
wm = m.add(FuenteConstante('wm', 187.65))
th = m.add(FuenteConstante('th', 0.0))

# Connect
m.conectar(va.salida, pmdc.entrada[0])
m.conectar(wm.salida, pmdc.puerto_mecanico[0])
m.conectar(th.salida, pmdc.puerto_mecanico[1])

# Scopes
s_ia = m.add(Scope('scope_ia', anchos=[1], guiones=['ia'], mostrar=False))
m.conectar(pmdc.salida[0], s_ia.canales[0])

s_ea = m.add(Scope('scope_ea', anchos=[1], guiones=['Ea'], mostrar=False))
m.conectar(pmdc.salida[4], s_ea.canales[0])

s_vt = m.add(Scope('scope_vt', anchos=[1], guiones=['V_t'], mostrar=False))
m.conectar(pmdc.salida[5], s_vt.canales[0])

s_te = m.add(Scope('scope_te', anchos=[1], guiones=['Te'], mostrar=False))
m.conectar(pmdc.salida[3], s_te.canales[0])

# Run 0.1s
res = m.run(0.1, registrar=[s_ia, s_ea, s_vt, s_te])
print(f"Time steps: {len(res.t)}")
ia = np.asarray(res.get('scope_ia')).ravel()
ea = np.asarray(res.get('scope_ea')).ravel()
vt = np.asarray(res.get('scope_vt')).ravel()
te = np.asarray(res.get('scope_te')).ravel()
print(f"ia: start={ia[0]:.3f}, end={ia[-1]:.3f}")
print(f"Ea: start={ea[0]:.3f}, end={ea[-1]:.3f}")
print(f"V_t: start={vt[0]:.3f}, end={vt[-1]:.3f}")
print(f"Te: start={te[0]:.3f}, end={te[-1]:.3f}")

# Theory: Ea = Kt * wm = 0.1098 * 187.65 = 20.6V
# V_a = 20V
# ia = (V_a - Ea) / R_a = (20 - 20.6) / 0.295 = -2.03A (generator)
# Te = Kt * ia = 0.1098 * -2.03 = -0.223 Nm
print(f"\nTheory: Ea=20.6V, ia=-2.03A, Te=-0.223Nm")