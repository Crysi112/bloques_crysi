#!/usr/bin/env python3
"""Test boost promediado simple"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaInduccion, MaquinaDCImanesPermanentes
from bloques_crysi.potencia import ConvertidorBoost
from bloques_crysi.scope import Scope
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))
mija = m.add(MaquinaInduccion('mija', 12.45, 9.58, 0.415, 0.040, 0.040, 4, 0.0022, 0.0005, 0.0, False))
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc', 0.295, 0.000436, 0.1098, 0.0022, 0.0005, False))
eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))
tl = m.add(FuenteConstante('tl', 0.0))
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))

for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

mija = m.add(MaquinaInduccion('mija', 12.45, 9.58, 0.415, 0.040, 0.040, 4, 0.0022, 0.0005, 0.0, False))
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc', 0.295, 0.000436, 0.1098, 0.0022, 0.0005, False))
eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))
tl = m.add(FuenteConstante('tl', 0.0))
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))
duty = m.add(FuenteConstante('duty', 0.55))

# AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

mija = m.add(MaquinaInduccion('mija', 12.45, 9.58, 0.415, 0.040, 0.040, 4, 0.0022, 0.0005, 0.0, False))
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc', 0.295, 0.000436, 0.1098, 0.0022, 0.0005, False))
eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))
tl = m.add(FuenteConstante('tl', 0.0))
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))
duty = m.add(FuenteConstante('duty', 0.55))

# AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

m.conectar(mija.salida[8], eje.entrada[0])
m.conectar(pmdc.salida[3], eje.entrada[1])
m.conectar(tl.salida, eje.entrada[2])
m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

m.conectar(pmdc.salida[5], boost.entrada[0])
m.conectar(boost.salida[0], pmdc.entrada[0])
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Scopes
s_b = m.add(Scope('scope_boost', anchos=[1,1], guiones=['Vout', 'IL'], mostrar=False))
m.conectar(pmdc.salida[5], s_b.canales[0])
m.conectar(boost.salida[0], s_b.canales[1])

s_e = m.add(Scope('scope_elec', anchos=[1,1,1], guiones=['V_t', 'E_a', 'I_a'], mostrar=False))
m.conectar(pmdc.salida[5], s_e.canales[0])
m.conectar(pmdc.salida[4], s_e.canales[1])
m.conectar(pmdc.salida[0], s_e.canales[2])

print('Ejecutando 2s duty=0.55 (promediado)...')
res = m.run(2.0, registrar=[s_b, s_e])
print('OK')

import numpy as np
t = res.t
Vout = np.asarray(res.get('scope_boost'))[:, 1]
Vt = np.asarray(res.get('scope_elec'))[:, 0]
Ea = np.asarray(res.get('scope_elec'))[:, 1]
Ia = np.asarray(res.get('scope_elec'))[:, 2]

print(f'Vout: {Vout[-1]:.2f} V')
print(f'Vt: {Vt[-1]:.2f} V')
print(f'Ea: {Ea[-1]:.2f} V')
print(f'Ia: {Ia[-1]:.4f} A')
print(f'Vt < Ea? {Vt[-1] < Ea[-1]}')
print(f'Potencia PMDC: {Vt[-1]*Ia[-1]:.2f} W')