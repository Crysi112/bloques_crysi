#!/usr/bin/env python3
"""
Test open-loop with TF to break algebraic loop
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaInduccion, MaquinaDCImanesPermanentes
from bloques_crysi.potencia import ConvertidorBoost
from bloques_crysi.scope import Scope
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# AC
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))

# MIJA
mija = m.add(MaquinaInduccion('mija', 
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

# Eje
eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))
tl = m.add(FuenteConstante('tl', 0.0))

# Boost with fixed duty
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))
duty = m.add(FuenteConstante('duty', 0.45))

# TF to break algebraic loop: V_a = Vout / (1 + s*tau)
# tau very small: 1e-6
tf = m.add(FuncionTransferencia('tf_break', num=[1.0], den=[1e-3, 1.0]))

# Connections
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])

m.conectar(mija.salida[8], eje.entrada[0])
m.conectar(pmdc.salida[3], eje.entrada[1])
m.conectar(tl.salida, eje.entrada[2])

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC: PMDC -> Boost with TF breaking loop
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(boost.salida[0], tf.entrada[0])     # Vout -> TF
m.conectar(tf.salida[0], pmdc.entrada[0])      # TF -> V_a

m.conectar(duty.salida, boost.d)

# Scopes
s_m = m.add(Scope('scope_mec', anchos=[1,1,1], guiones=['wm', 'Te_MIJA', 'Te_PMDC'], mostrar=False))
m.conectar(eje.salida[0], s_m.canales[0])
m.conectar(mija.salida[8], s_m.canales[1])
m.conectar(pmdc.salida[3], s_m.canales[2])

s_e = m.add(Scope('scope_elec', anchos=[1,1,1], guiones=['V_t', 'Ea', 'Ia'], mostrar=False))
m.conectar(pmdc.salida[5], s_e.canales[0])
m.conectar(pmdc.salida[4], s_e.canales[1])
m.conectar(pmdc.salida[0], s_e.canales[2])

s_b = m.add(Scope('scope_boost', anchos=[1,1], guiones=['Vout', 'IL'], mostrar=False))
m.conectar(boost.salida[0], s_b.canales[0])
m.conectar(boost.salida[1], s_b.canales[1])

# Run 3s
res = m.run(3.0, registrar=[s_m, s_e, s_b])
print(f"Time steps: {len(res.t)}")

wm = np.asarray(res.get('scope_mec'))[:, 0] * 60 / (2*np.pi)
Te_mija = np.asarray(res.get('scope_mec'))[:, 1]
Te_pmdc = np.asarray(res.get('scope_mec'))[:, 2]
V_t = np.asarray(res.get('scope_elec'))[:, 0]
Ea = np.asarray(res.get('scope_elec'))[:, 1]
Ia = np.asarray(res.get('scope_elec'))[:, 2]
Vout = np.asarray(res.get('scope_boost'))[:, 0]
IL = np.asarray(res.get('scope_boost'))[:, 1]

print(f"wm: start={wm[0]:.1f}, end={wm[-1]:.1f}")
print(f"Te_MIJA: start={Te_mija[0]:.4f}, end={Te_mija[-1]:.4f}")
print(f"Te_PMDC: start={Te_pmdc[0]:.4f}, end={Te_pmdc[-1]:.4f}")
print(f"V_t: start={V_t[0]:.1f}, end={V_t[-1]:.1f}")
print(f"Ea: start={Ea[0]:.1f}, end={Ea[-1]:.1f}")
print(f"Ia: start={Ia[0]:.2f}, end={Ia[-1]:.2f}")
print(f"Vout: start={Vout[0]:.1f}, end={Vout[-1]:.1f}")
print(f"IL: start={IL[0]:.2f}, end={IL[-1]:.2f}")

for name, arr in [('wm', wm), ('V_t', V_t), ('Ia', Ia), ('Vout', Vout), ('IL', IL)]:
    if np.any(np.isnan(arr)):
        print(f"WARNING: {name} has NaN!")
        idx = np.where(np.isnan(arr))[0][0]
        print(f"  First NaN at index {idx} (t={res.t[idx]:.4f})")