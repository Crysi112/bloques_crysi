#!/usr/bin/env python3
"""
Simulación MIJA-CD CORREGIDA:
- Control interno usa corriente de armadura PMDC (I_a), no I_L del boost
- Duty inicial en steady-state (~0.45 para 98W)
- Sin fuente de duty constante que conflicte
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaInduccion, MaquinaDCImanesPermanentes
from bloques_crysi.potencia import ConvertidorBoost
from bloques_crysi.scope import Scope
import numpy as np

# ============================================================
# PARÁMETROS EXACTOS DE LA TESIS
# ============================================================

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# 1. RED AC
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# 2. MÁQUINAS
mija = m.add(MaquinaInduccion('mija', 
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

# Eje mecánico
eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))
tl = m.add(FuenteConstante('tl', 0.0))

# Boost promediado con carga resistiva equivalente
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))

# Referencia de potencia (escalón 98W -> 175W en t=3s)
ref = m.add(FuenteEscalon('ref_pot', valor_inicial=98.0, valor_final=175.0, t_paso=3.0))

# Control en cascada PI (Valores EXACTOS Tesis Tabla 4.4)
# Bucle interno: corriente de armadura PMDC (τc=3ms)
# Kpc = L_a/τc = 0.000436/0.003 = 0.145
# Kic = R_a/τc = 0.295/0.003 = 98.33
err_i = m.add(Suma('err_curr', signos=[1.0, -1.0]))
pid_i = m.add(PID('pid_curr', Kp=0.145, Ki=98.33, Kd=0.0, Tf=0.0, u_min=0.05, u_max=0.95))

# Bucle externo: potencia (τp=60ms)
# Kdc = 46.45 W/A (ganancia estática)
# Kpp = τc/(Kdc*τp) = 0.003/(46.45*0.06) = 0.001076
# Kip = 1/(Kdc*τp) = 1/(46.45*0.06) = 0.3588
err_p = m.add(Suma('err_pot', signos=[1.0, -1.0]))
pid_p = m.add(PID('pid_pot', Kp=0.001076, Ki=0.3588, Kd=0.0, Tf=0.0, u_min=0.0, u_max=20.0))

sat_d = m.add(Saturar('sat_duty', u_min=0.05, u_max=0.95))

# ============================================================
# CONEXIONES
# ============================================================
# AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])    # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])    # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])         # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC: PMDC -> Boost
# PMDC terminal voltage (V_t) -> Boost Vin
m.conectar(pmdc.salida[5], boost.entrada[0])
# Boost Vout -> PMDC armature voltage (V_a) [algebraic loop but framework handles]
m.conectar(boost.salida[0], pmdc.entrada[0])

# Control en cascada
# Externo: P_ref - P_med -> pid_p -> I_ref (corriente armadura)
m.conectar(ref.salida, err_p.entrada[0])
m.conectar(medidor.salida[0], err_p.entrada[1])
m.conectar(err_p.salida, pid_p.entrada)

# Interno: I_ref - I_a_PMDC -> pid_i -> duty
m.conectar(pid_p.salida, err_i.entrada[0])
m.conectar(pmdc.salida[0], err_i.entrada[1])   # I_a medido (salida[0] de PMDC)
m.conectar(err_i.salida, pid_i.entrada)
m.conectar(pid_i.salida, sat_d.entrada)
m.conectar(sat_d.salida, boost.d)              # duty -> boost.d

# ============================================================
# SCOPES
# ============================================================
s_p = m.add(Scope('scope_pot', anchos=[1,1], guiones=['P_ref', 'P_med'], mostrar=False))
m.conectar(ref.salida, s_p.canales[0])
m.conectar(medidor.salida[0], s_p.canales[1])

s_i = m.add(Scope('scope_curr', anchos=[1,1], guiones=['I_ref', 'I_a'], mostrar=False))
m.conectar(pid_p.salida, s_i.canales[0])
m.conectar(pmdc.salida[0], s_i.canales[1])

s_d = m.add(Scope('scope_duty', anchos=[1], guiones=['Duty'], mostrar=False))
m.conectar(sat_d.salida, s_d.canales[0])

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

# Run 5s
print('Ejecutando 5s con control PI cascada...')
res = m.run(5.0, registrar=[s_p, s_d, s_m, s_e, s_b])
print('OK')

# Análisis
t = res.t
P_ref = np.asarray(res.get('scope_pot'))[:, 0]
P_med = np.asarray(res.get('scope_pot'))[:, 1]
D = np.asarray(res.get('scope_duty')).ravel()
wm = np.asarray(res.get('scope_mec'))[:, 0] * 60 / (2*np.pi)
Te_mija = np.asarray(res.get('scope_mec'))[:, 1]
Te_pmdc = np.asarray(res.get('scope_mec'))[:, 2]
V_t = np.asarray(res.get('scope_elec'))[:, 0]
Ea = np.asarray(res.get('scope_elec'))[:, 1]
Ia = np.asarray(res.get('scope_elec'))[:, 2]
Vout = np.asarray(res.get('scope_boost'))[:, 0]
IL = np.asarray(res.get('scope_boost'))[:, 1]

t_step = 3.0
k_trans = (t >= 3.0) & (t <= 3.5)
k_ss = t > 4.0

P_peak = np.max(P_med[k_trans]) if np.any(k_trans) else np.max(P_med[t >= 3.0])
Mp = (P_peak - 175.0) / 175.0 * 100
P_ss = np.mean(P_med[k_ss]) if np.any(k_ss) else P_med[-1]
ess = abs(175.0 - P_ss) / 175.0 * 100

tol = 0.02 * 175.0
t_settle = 5.0
for i in np.where(t > 3.0)[0]:
    if np.all(np.abs(P_med[i:] - 175.0) <= tol):
        t_settle = t[i] - 3.0
        break

print(f"\n--- KPIs vs TESIS (Tabla 4.5) ---")
print(f"Mp:       {Mp:.2f}% (Tesis: 1.78%)")
print(f"ess:      {ess:.2f}% (Tesis: 0.00%)")
print(f"ts:       {t_settle:.3f}s (Tesis: 0.192s)")
print(f"V_t ss:   {np.mean(V_t[k_ss]):.1f}V (Tesis: 18.7V)")
print(f"Ia ss:    {np.mean(Ia[k_ss]):.2f}A (Tesis: 3.48A)")
print(f"wm min:   {np.min(wm[k_trans]):.1f}RPM (Tesis: 1718.7)")
print(f"wm final: {wm[-1]:.1f}RPM (Tesis: 1719.4)")
print(f"Te final: {np.mean(Te_pmdc[k_ss]):.4f}Nm (Tesis: 0.635)")
print(f"Duty ss:  {np.mean(D[k_ss]):.4f} (Tesis: 0.529)")
print(f"Vout ss:  {np.mean(Vout[k_ss]):.1f}V")
print(f"IL ss:    {np.mean(IL[k_ss]):.2f}A")

print("\n✅ SIMULACIÓN COMPLETADA")