#!/usr/bin/env python3
"""Test PMDC con BoostConBateriaMNA (MNA-based)"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaDCImanesPermanentes
from bloques_crysi.bloques import EjeMecanico
from bloques_crysi.potencia import BoostConBateriaMNA
from bloques_crysi.scope import Scope
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# 1. PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

# 2. Boost MNA con batería integrada
boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

# 5. Duty fijo (thesis uses ~0.5)
duty = m.add(FuenteConstante('duty', 0.50))

# 4. Eje mecánico (proporciona wm y th)
eje = m.add(EjeMecanico('eje', 1, 0.0022, 0.0005, 187.65, 0.0))

# V_ocv reference (thesis battery voltage ~38.8V at operating SOC)
v_ocv_ref = m.add(FuenteConstante('v_ocv', 38.8))

# Carga mecánica externa (0)
tl = m.add(FuenteConstante('tl', 0.0))

# Conectar boost a PMDC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
m.conectar(duty.salida, boost.entrada[1])

# V_ocv reference
m.conectar(v_ocv_ref.salida, boost.entrada[2])

# V_ocv reference already connected above (38.8V)
# m.conectar(v_ocv_ref.salida, boost.entrada[2])  # Already connected via v_ocv_ref above

# Conectar PMDC a eje mecánico
m.conectar(pmdc.salida[3], eje.entrada[0])  # Te_PMDC -> eje.entrada[0] (Te)
m.conectar(tl.salida, eje.entrada[1])       # T_L -> eje.entrada[1]

# Eje -> PMDC (wm y th)
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])  # wm
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])  # th

# Boost
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(duty.salida, boost.entrada[1])

# Scopes
s_b = m.add(Scope('scope_boost', anchos=[1,1,1], guiones=['Vout', 'IL', 'I_bat'], mostrar=False))
m.conectar(boost.salida[0], s_b.canales[0])  # Vout
m.conectar(boost.salida[1], s_b.canales[1])  # IL
m.conectar(boost.salida[2], s_b.canales[2])  # I_bat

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
Ibat = np.asarray(res.get('scope_boost'))[:, 2]
Vt = np.asarray(res.get('scope_elec'))[:, 0]
Ea = np.asarray(res.get('scope_elec'))[:, 1]
Ia = np.asarray(res.get('scope_elec'))[:, 2]

print(f'Vout: {Vout[-1]:.2f} V')
print(f'IL: {IL[-1]:.3f} A')
print(f'I_bat: {Ibat[-1]:.3f} A')
print(f'Vt: {Vt[-1]:.2f} V')
print(f'Ea: {Ea[-1]:.2f} V')
print(f'Ia: {Ia[-1]:.4f} A')
print(f'Vt < Ea? {Vt[-1] < Ea[-1]}')
print(f'Potencia PMDC: {Vt[-1]*Ia[-1]:.2f} W')
print('Simulación completada')