#!/usr/bin/env python3
"""Test control PI cascada para MIJA-CD"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaInduccion, MaquinaDCImanesPermanentes
from bloques_crysi.potencia import BoostConBateriaMNA
from bloques_crysi.scope import Scope
import numpy as np

# Ganancias PI (probar con signos ajustados)
CONTROL_CORRIENTE = dict(Kp=0.145, Ki=98.33, Kd=0.0, Tf=0.0, u_min=0.05, u_max=0.95)
CONTROL_POTENCIA = dict(Kp=0.0010, Ki=0.3588, Kd=0.0, Tf=0.0, u_min=0.0, u_max=20.0)

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))
mija = m.add(MaquinaInduccion('mija', 12.45, 9.58, 0.415, 0.040, 0.040, 4, 0.0022, 0.0005, 0.0, False))
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc', 0.295, 0.000436, 0.1098, 0.0022, 0.0005, False))
eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))
tl = m.add(FuenteConstante('tl', 0.0))
boost = m.add(BoostConBateriaMNA('boost', L=0.0015, C=0.00047, Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0, R_load=1e6, fsw=5000.0, dt=1e-4, estados_iniciales=[5.4, 36.0, 0.0, 0.0]))
v_ocv = m.add(FuenteConstante('v_ocv', 35.5))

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
m.conectar(pmdc.salida[4], boost.entrada[2])
m.conectar(boost.salida[0], pmdc.entrada[0])

# Control en cascada - GANANCIAS POSITIVAS (originales)
err_p = m.add(Suma('err_pot', signos=[1.0, -1.0]))
pid_p = m.add(PID('pid_pot', Kp=0.0010, Ki=0.3588, Kd=0.0, Tf=0.0, u_min=0.0, u_max=20.0))
err_i = m.add(Suma('err_curr', signos=[1.0, -1.0]))
pid_i = m.add(PID('pid_curr', Kp=0.145, Ki=98.33, Kd=0.0, Tf=0.0, u_min=0.05, u_max=0.95))
sat_d = m.add(Saturar('sat_duty', u_min=0.05, u_max=0.95))

# Referencia escalón (antes del control)
ref = m.add(FuenteEscalon('ref_pot', valor_inicial=98.0, valor_final=175.0, t_paso=3.0))

# Conexiones control
m.conectar(ref.salida, err_p.entrada[0])
m.conectar(medidor.salida[0], err_p.entrada[1])
m.conectar(err_p.salida, pid_p.entrada)
m.conectar(pid_p.salida, err_i.entrada[0])
m.conectar(boost.salida[1], err_i.entrada[1])
m.conectar(err_i.salida, pid_i.entrada)
m.conectar(pid_i.salida, sat_d.entrada)
m.conectar(sat_d.salida, boost.entrada[1])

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
m.conectar(pmdc.salida[4], boost.entrada[2])
m.conectar(boost.salida[0], pmdc.entrada[0])

# Scopes
s_p = m.add(Scope('scope_pot', anchos=[1,1], guiones=['P_ref', 'P_med'], mostrar=False))
m.conectar(ref.salida, s_p.canales[0])
m.conectar(medidor.salida[0], s_p.canales[1])

s_i = m.add(Scope('scope_curr', anchos=[1,1], guiones=['I_ref', 'I_L'], mostrar=False))
m.conectar(pid_p.salida, s_i.canales[0])
m.conectar(boost.salida[1], s_i.canales[1])

s_d = m.add(Scope('scope_duty', anchos=[1], guiones=['Duty'], mostrar=False))
m.conectar(sat_d.salida, s_d.canales[0])

s_m = m.add(Scope('scope_mec', anchos=[1,1,1], guiones=['wm', 'Te_MIJA', 'Te_PMDC'], mostrar=False))
m.conectar(eje.salida[0], s_m.canales[0])
m.conectar(mija.salida[8], s_m.canales[1])
m.conectar(pmdc.salida[3], s_m.canales[2])

print('Ejecutando 5s...')
res = m.run(5.0, registrar=[s_p, s_d, s_m])
print('OK')

import numpy as np
t = res.t
P_ref = np.asarray(res.get('scope_pot'))[:, 0]
P_med = np.asarray(res.get('scope_pot'))[:, 1]
D = np.asarray(res.get('scope_duty')).ravel()
wm = np.asarray(res.get('scope_mec'))[:, 0] * 60 / (2*np.pi)
Te_pmdc = np.asarray(res.get('scope_mec'))[:, 2]

k_trans = (t >= 3.0) & (t <= 3.5)
k_ss = t > 4.0

P_peak = np.max(P_med[k_trans]) if np.any(k_trans) else np.max(P_med[t >= 3.0])
Mp = (P_peak - 175.0) / 175.0 * 100
P_ss = np.mean(P_med[t > 4.0]) if np.any(t > 4.0) else P_med[-1]
ess = abs(175.0 - P_ss) / 175.0 * 100

print(f'Mp: {Mp:.2f}%')
print(f'ess: {ess:.2f}%')
print(f'wm final: {wm[-1]:.1f} RPM')
print(f'Te final: {Te_pmdc[-1]:.4f} Nm')
print(f'Duty final: {np.mean(D[t > 4.0]):.4f}')