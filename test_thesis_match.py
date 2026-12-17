#!/usr/bin/env python3
"""
Simulación MIJA-CD modelo tesis:
- MIJA: velocidad IMPUESTA (fuente de velocidad), solo modelo eléctrico para medir potencia
- PMDC: generador con velocidad impuesta
- Boost promediado con carga resistiva equivalente
- Control en cascada PI (valores exactos tesis Tabla 4.4)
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

# 1. RED AC - Rampa 2s como tesis
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))

# 2. MIJA - Solo modelo eléctrico (mecanica_interna=True = autónomo)
# La velocidad se impone externamente, no usamos su puerto mecánico
mija = m.add(MaquinaInduccion('mija', 
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=True))

# 3. PMDC - Generador con velocidad impuesta
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

# 4. Velocidad impuesta constante (steady-state tesis: 1719.4 RPM = 179.9 rad/s)
wm_const = m.add(FuenteConstante('wm_const', 179.9))
th_const = m.add(FuenteRampa('th_const', pendiente=179.9))

# 5. Boost promediado
boost = m.add(ConvertidorBoost('boost', L=0.0015, C=0.00047, R=25.37))

# 6. Memory para romper lazo algebraico V_t <-> V_a
ud = m.add(Memory('ud_break', initial_condition=21.0))

# 7. Control en cascada PI (Valores EXACTOS Tesis Tabla 4.4)
# Bucle interno: corriente armadura (τc=3ms)
err_i = m.add(Suma('err_curr', signos=[1.0, -1.0]))
pid_i = m.add(PID('pid_curr', Kp=0.145, Ki=98.33, Kd=0.0, Tf=0.0, u_min=0.05, u_max=0.95))

# Bucle externo: potencia (τp=60ms)
err_p = m.add(Suma('err_pot', signos=[1.0, -1.0]))
pid_p = m.add(PID('pid_pot', Kp=0.001076, Ki=0.3588, Kd=0.0, Tf=0.0, u_min=0.0, u_max=20.0))

sat_d = m.add(Saturar('sat_duty', u_min=0.05, u_max=0.95))

# 8. Referencia de potencia (escalón 98W -> 175W en t=3s)
ref = m.add(FuenteEscalon('ref_pot', valor_inicial=98.0, valor_final=175.0, t_paso=3.0))

# 9. Medidor potencia AC
medidor = m.add(MedidorPotencia('med', 3, True))

# ============================================================
# CONEXIONES
# ============================================================
# AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Velocidad impuesta a PMDC
m.conectar(wm_const.salida, pmdc.puerto_mecanico[0])
m.conectar(th_const.salida, pmdc.puerto_mecanico[1])

# DC: PMDC -> Boost con Memory
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(boost.entrada[0], ud.entrada[0])    # Vin -> Memory
m.conectar(ud.salida[0], pmdc.entrada[0])      # Memory -> V_a

# Control en cascada
m.conectar(ref.salida, err_p.entrada[0])
m.conectar(medidor.salida[0], err_p.entrada[1])
m.conectar(err_p.salida, pid_p.entrada)

m.conectar(pid_p.salida, err_i.entrada[0])
m.conectar(pmdc.salida[0], err_i.entrada[1])   # I_a medido
m.conectar(err_i.salida, pid_i.entrada)
m.conectar(pid_i.salida, sat_d.entrada)
m.conectar(sat_d.salida, boost.d)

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

s_e = m.add(Scope('scope_elec', anchos=[1,1,1], guiones=['V_t', 'Ea', 'Ia'], mostrar=False))
m.conectar(pmdc.salida[5], s_e.canales[0])
m.conectar(pmdc.salida[4], s_e.canales[1])
m.conectar(pmdc.salida[0], s_e.canales[2])

s_b = m.add(Scope('scope_boost', anchos=[1,1], guiones=['Vout', 'IL'], mostrar=False))
m.conectar(boost.salida[0], s_b.canales[0])
m.conectar(boost.salida[1], s_b.canales[1])

s_m = m.add(Scope('scope_mec', anchos=[1,1], guiones=['wm', 'Te_PMDC'], mostrar=False))
m.conectar(wm_const.salida, s_m.canales[0])
m.conectar(pmdc.salida[3], s_m.canales[1])

# ============================================================
# EJECUCIÓN
# ============================================================
print('Ejecutando 5s con control PI cascada...')
res = m.run(5.0, registrar=[s_p, s_d, s_e, s_b, s_m])
print('OK')

# Análisis
t = res.t
P_ref = np.asarray(res.get('scope_pot'))[:, 0]
P_med = np.asarray(res.get('scope_pot'))[:, 1]
D = np.asarray(res.get('scope_duty')).ravel()
V_t = np.asarray(res.get('scope_elec'))[:, 0]
Ea = np.asarray(res.get('scope_elec'))[:, 1]
Ia = np.asarray(res.get('scope_elec'))[:, 2]
Vout = np.asarray(res.get('scope_boost'))[:, 0]
IL = np.asarray(res.get('scope_boost'))[:, 1]
Te_pmdc = np.asarray(res.get('scope_mec'))[:, 1]
wm = np.asarray(res.get('scope_mec'))[:, 0] * 60 / (2*np.pi)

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
print(f"wm final: {wm[-1]:.1f}RPM (Tesis: 1719.4)")
print(f"Te final: {np.mean(Te_pmdc[k_ss]):.4f}Nm (Tesis: 0.635)")
print(f"Duty ss:  {np.mean(D[k_ss]):.4f} (Tesis: 0.529)")
print(f"Vout ss:  {np.mean(Vout[k_ss]):.1f}V")
print(f"IL ss:    {np.mean(IL[k_ss]):.2f}A")

for name, arr in [('P_med', P_med), ('V_t', V_t), ('Ia', Ia), ('Vout', Vout), ('IL', IL)]:
    if np.any(np.isnan(arr)):
        print(f"⚠️  {name} tiene NaN!")

print("\n✅ SIMULACIÓN COMPLETADA")