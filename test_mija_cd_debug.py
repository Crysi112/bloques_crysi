#!/usr/bin/env python3
"""
Debug MIJA-CD - check scope data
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

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# BLOQUES
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

mija = m.add(MaquinaInduccion('mija', 
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))
tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))

bat = m.add(Bateria('bat',
    tipo="litio", Vnom=36.0, Qrated=20.0,
    SOCinit=50.0, tau=30.0, R=0.018,
    eta_c=1.0, histeresis=False, termica=True,
    C_th=30000.0, R_th=0.3, alpha=0.0035, T_amb=25.0))

duty = m.add(FuenteConstante('duty', 0.55))

ref = m.add(FuenteEscalon('ref_pot', valor_inicial=98.0, valor_final=175.0, t_paso=3.0))

err_p = m.add(Suma('err_pot', signos=[1.0, -1.0]))
pid_p = m.add(PID('pid_pot', Kp=0.0010, Ki=0.3588, Kd=0.0, Tf=0.0, u_min=0.0, u_max=20.0))

err_i = m.add(Suma('err_curr', signos=[1.0, -1.0]))
pid_i = m.add(PID('pid_curr', Kp=0.145, Ki=98.33, Kd=0.0, Tf=0.0, u_min=0.05, u_max=0.95))
sat_d = m.add(Saturar('sat_duty', u_min=0.05, u_max=0.95))

# CONEXIONES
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
m.conectar(boost.salida[1], bat.entrada[0])

m.conectar(ref.salida, err_p.entrada[0])
m.conectar(medidor.salida[0], err_p.entrada[1])
m.conectar(err_p.salida, pid_p.entrada)
m.conectar(pid_p.salida, err_i.entrada[0])
m.conectar(boost.salida[1], err_i.entrada[1])
m.conectar(err_i.salida, pid_i.entrada)
m.conectar(pid_i.salida, sat_d.entrada)
m.conectar(sat_d.salida, boost.d)

# Scopes
s_p = m.add(Scope('scope_pot', anchos=[1,1], guiones=['P_ref', 'P_med'], mostrar=False))
m.conectar(ref.salida, s_p.canales[0])
m.conectar(medidor.salida[0], s_p.canales[1])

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

s_d = m.add(Scope('scope_duty', anchos=[1], guiones=['Duty'], mostrar=False))
m.conectar(sat_d.salida, s_d.canales[0])

# Run short
res = m.run(0.5, registrar=[s_p, s_m, s_e, s_b, s_d])
print(f"Time steps: {len(res.t)}")
print(f"scope_pot: {res.get('scope_pot')[:5]}")
print(f"scope_mec: {res.get('scope_mec')[:5]}")
print(f"scope_elec: {res.get('scope_elec')[:5]}")
print(f"scope_boost: {res.get('scope_boost')[:5]}")
print(f"scope_duty: {res.get('scope_duty')[:5]}")

# Check shapes
for name in ['scope_pot', 'scope_mec', 'scope_elec', 'scope_boost', 'scope_duty']:
    data = res.get(name)
    arr = np.asarray(data)
    print(f"{name}: shape={arr.shape}, has_nan={np.any(np.isnan(arr))}")
    if np.any(np.isnan(arr)):
        print(f"  First nan at: {np.where(np.isnan(arr))[0][0] if len(np.where(np.isnan(arr))[0]) > 0 else 'N/A'}")