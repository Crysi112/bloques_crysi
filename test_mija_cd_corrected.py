#!/usr/bin/env python3
"""
Simulación MIJA-CD CORREGIDA:
- Boost construido con elementos pasivos (L, C, R) - SIN batería integrada
- Batería separada (modelo Bateria básico Li-ion)
- Sintonía PI usando valores EXACTOS de la tesis (Tabla 4.4)
- MIJA impone la velocidad (motor primario)
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaInduccion, MaquinaDCImanesPermanentes
from bloques_crysi.potencia import ConvertidorBoost, Resistencia
from bloques_crysi.baterias import Bateria
from bloques_crysi.scope import Scope
import numpy as np

# ============================================================
# PARÁMETROS EXACTOS DE LA TESIS (Tablas 4.1, 4.3, 4.4)
# ============================================================

# MIJA Lab-Volt 8221 (Motor primario - IMPONE VELOCIDAD)
MIJA_PARAMS = dict(
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False)

# PMDC MY1020 (Generador)
PMDC_PARAMS = dict(
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False)

# Eje acoplado
EJE_PARAMS = dict(n_maquinas=2, J_eq=0.0044, Bm_eq=0.0014,
                  wm_init=187.65, th_init=172.32)

# Boost (Tabla 4.3) - Componentes pasivos
L_BOOST = 0.0015      # 1.5 mH
C_BOOST = 0.00047     # 470 µF
R_LOAD_EQ = 25.37     # Resistencia equivalente vista por el boost

# Batería Li-ion 36V 20Ah (modelo básico)
BAT_PARAMS = dict(
    tipo="litio", Vnom=36.0, Qrated=20.0,
    SOCinit=50.0, tau=30.0, R=0.018,
    eta_c=1.0, histeresis=False, termica=True,
    C_th=30000.0, R_th=0.3, alpha=0.0035, T_amb=25.0)

# Red AC
RED_PARAMS = dict(amplitud=169.83, frecuencia=60.0, fase=0.0, t_ramp=2.0)

# ============================================================
# SINTONÍA PI EXACTA DE LA TESIS (Tabla 4.4)
# ============================================================
# Lazo interno corriente: τc = 3ms
tau_c = 0.003
Kpc = 0.145    # L_a / τc = 0.000436 / 0.003
Kic = 98.33    # R_a / τc = 0.295 / 0.003

# Lazo externo potencia: τp = 20*τc = 60ms
tau_p = 0.06
Kdc = 46.45    # Ganancia estática planta (W/A)
Kpp = 0.0010   # τc / (Kdc * τp)
Kip = 0.3588   # 1 / (Kdc * τp)

P_BASE = 98.0  # Potencia en vacío (W)

CONTROL_CORRIENTE = dict(Kp=0.145, Ki=98.33, Kd=0.0, Tf=0.0, u_min=0.05, u_max=0.95)
CONTROL_POTENCIA = dict(Kp=0.0010, Ki=0.3588, Kd=0.0, Tf=0.0, u_min=0.0, u_max=20.0)

P_BASE = 98.0

# ============================================================
# MODELO
# ============================================================

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaInduccion, MaquinaDCImanesPermanentes
from bloques_crysi.potencia import ConvertidorBoost, Resistencia
from bloques_crysi.baterias import Bateria
from bloques_crysi.scope import Scope
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# ============================================================
# 1. RED AC
# ============================================================
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# ============================================================
# 2. MÁQUINAS
# ============================================================
mija = m.add(MaquinaInduccion('mija', 
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

# Eje mecánico
eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))
tl = m.add(FuenteConstante('tl', 0.0))

# Boost promediado
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))

# Batería simple (modelo Bateria básico Li-ion)
bat = m.add(Bateria('bat',
    tipo="litio", Vnom=36.0, Qrated=20.0,
    SOCinit=50.0, tau=30.0, R=0.018,
    eta_c=1.0, histeresis=False, termica=True,
    C_th=30000.0, R_th=0.3, alpha=0.0035, T_amb=25.0))

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))

# ============================================================
# CONEXIONES AC
# ============================================================
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# ============================================================
# CONEXIONES MECÁNICAS
# ============================================================
m.conectar(mija.salida[8], eje.entrada[0])    # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])    # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])         # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# ============================================================
# CONEXIONES DC: PMDC -> Boost -> Batería
# ============================================================
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a
m.conectar(boost.salida[1], bat.entrada[0])    # IL -> I_bat (corriente de carga)

# Duty fijo
m.conectar(duty.salida, boost.d)

# ============================================================
# SCOPES
# ============================================================
s_b = m.add(Scope('scope_boost', anchos=[1,1], guiones=['Vout', 'IL'], mostrar=False))
m.conectar(pmdc.salida[5], s_b.canales[0])  # V_t
m.conectar(boost.salida[0], s_b.canales[1])  # Vout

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
Vt = np.asarray(res.get('scope_elec'))[:, 0]
Ea = np.asarray(res.get('scope_elec'))[:, 1]
Ia = np.asarray(res.get('scope_elec'))[:, 2]

print(f'Vout: {Vout[-1]:.2f} V')
print(f'Vt: {Vt[-1]:.2f} V')
print(f'Ea: {Ea[-1]:.2f} V')
print(f'Ia: {Ia[-1]:.4f} A')
print(f'Vt < Ea? {Vt[-1] < Ea[-1]}')
print(f'Potencia PMDC: {Vt[-1]*Ia[-1]:.2f} W')
print('Simulación completada')