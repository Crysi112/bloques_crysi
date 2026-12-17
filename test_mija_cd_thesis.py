#!/usr/bin/env python3
"""
Simulación MIJA-CD EXACTA según tesis (Christian Giovanni Prieto Talavera, 2026)
Replica Prueba Escalón Lazo Cerrado: 98W -> 175W en t=3s
KPIs objetivo (Tabla 4.5 / Table V): Mp=1.78%, ess=0%, ts=0.1915s
V_t_ss=18.7V, V_bat_ss=38.81V, I_a_ss=3.48A, D_ss=0.5293, T_e=0.6346Nm
wm_min=1718.69 RPM, wm_final=1719.42 RPM

Modelo acoplado promediado (sin lazo algebraico):
- MIJA: J=0.0022, B=0.001405, parámetros Tabla 4.1
- PMDC + Boost + Batería (Rint): estados i_a, V_bat
  (L_a+L) di_a/dt = E_a(w_m) - R_a*i_a - (1-D)*V_bat
  C dV_bat/dt = (1-D)*i_a - (V_bat - V_OCV)/R_i
- DCM ignorado (modelo CCM válido para 175W)
- Control PI cascada con anti-windup clamping
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaInduccion
from bloques_crysi.scope import Scope
import numpy as np

# ============================================================
# PARÁMETROS EXACTOS DE LA TESIS
# ============================================================

# MIJA Lab-Volt 8221 (Tabla 4.1)
MIJA_RS = 12.45
MIJA_RR = 9.58
MIJA_LM = 0.415
MIJA_LLS = 0.040
MIJA_LLR = 0.040
MIJA_P = 4
MIJA_J = 0.0022
MIJA_B = 0.001405  # fricción viscosa por acoplamiento (Fig 4.3)
MIJA_MEC_INTERNA = False

# PMDC MY1020 (Tabla 4.1)
PMDC_RA = 0.295
PMDC_LA = 0.000436  # 436 µH
PMDC_KT = 0.1098
PMDC_J = 0.0022
PMDC_B = 0.0005
PMDC_MEC_INTERNA = False

# Eje acoplado
EJE_J_EQ = MIJA_J + PMDC_J  # 0.0044
EJE_B_EQ = MIJA_B + PMDC_B  # 0.001905
EJE_WM_INIT = 187.65  # rad/s (1791.9 RPM)
EJE_TH_INIT = 172.32

# Boost + Batería (Tabla 4.3, Sección 4.3)
L_BOOST = 0.0015      # 1.5 mH
C_BOOST = 0.00047     # 470 µF
R_I_BAT = 0.018       # resistencia interna batería
V_OCV = 38.78         # OCV a SOC=50% (batería 36V nominal / 20Ah)
L_EQ = PMDC_LA + L_BOOST  # inductancia equivalente serie

# Red AC
RED_VLL = 208.0
RED_VLN = RED_VLL / np.sqrt(3)
RED_AMPLITUD = RED_VLN * np.sqrt(2)  # 169.71 V
RED_FREQ = 60.0
RED_RAMP = 2.0

# Sintonía PI Tabla 4.4
# Bucle interno corriente (τc=3ms): Kpc = L_a/τc = 0.145, Kic = R_a/τc = 98.33
KPC = 0.145
KIC = 98.3333

# Bucle externo potencia (τp=60ms): Kpp = 0.0010, Kip = 0.3588
KPP = 0.0010
KIP = 0.3588

# Límites saturación
I_REF_MIN = 0.0
I_REF_MAX = 17.8     # A
V_CTRL_MIN = 0.0
V_CTRL_MAX = 46.0    # V
D_MIN = 0.0
D_MAX = 0.95
V_BUS_DESIGN = 44.0  # para D = V_ctrl / 44

# Potencia base (vacío)
P_BASE = 98.0

# ============================================================
# MODELO
# ============================================================
m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# ------------------------------------------------------------------
# 1. RED AC
# ------------------------------------------------------------------
red = m.add(FuenteTrifasica('red', RED_AMPLITUD, RED_FREQ, 0.0, RED_RAMP))

# ------------------------------------------------------------------
# 2. MIJA (motor primario)
# ------------------------------------------------------------------
mija = m.add(MaquinaInduccion('mija',
    rs=MIJA_RS, rr=MIJA_RR, Lm=MIJA_LM, Lls=MIJA_LLS, Llr=MIJA_LLR,
    P=MIJA_P, J=MIJA_J, Bm=MIJA_B, mecanica_interna=MIJA_MEC_INTERNA))

# ------------------------------------------------------------------
# 3. EJE MECÁNICO (acopla MIJA + PMDC virtual)
# ------------------------------------------------------------------
eje = m.add(EjeMecanico('eje', 2, EJE_J_EQ, EJE_B_EQ, EJE_WM_INIT, EJE_TH_INIT))
tl = m.add(FuenteConstante('tl', 0.0))

# ------------------------------------------------------------------
# 4. MODELO ELÉCTRICO PMDC + BOOST + BATERÍA (bloques básicos)
#    Estados: i_a, V_bat
#    di_a/dt = (E_a - R_a*i_a - (1-D)*V_bat) / L_eq
#    dV_bat/dt = ((1-D)*i_a - (V_bat - V_ocv)/R_i) / C
#    E_a = K_t * w_m
#    V_t = E_a - R_a*i_a
#    T_e = K_t * i_a
# ------------------------------------------------------------------

R_a = PMDC_RA
K_t = PMDC_KT
L_eq = L_EQ
C = C_BOOST
R_i = R_I_BAT
V_ocv = V_OCV

I_A_INIT = 0.1
V_BAT_INIT = 38.8

# --- Bloques del modelo eléctrico ---
w_m_to_Ea = m.add(Ganancia('w_m_to_Ea', K_t))

one = m.add(FuenteConstante('one', 1.0))
one_minus_D = m.add(Suma('one_minus_D', signos=[1.0, -1.0]))
m.conectar(one.salida, one_minus_D.entrada[0])

Vbat_1mD = m.add(Multiplicador('Vbat_1mD'))
Ra_ia = m.add(Ganancia('Ra_ia', R_a))
num_ia = m.add(Suma('num_ia', signos=[1.0, -1.0, -1.0]))
dia_dt_gain = m.add(Ganancia('dia_dt_gain', 1.0/L_eq))
int_ia = m.add(Integrador('int_ia', valor_inicial=I_A_INIT))

ia_1mD = m.add(Multiplicador('ia_1mD'))
Vbat_minus_Vocv = m.add(Suma('Vbat_minus_Vocv', signos=[1.0, -1.0]))
Vocv_src = m.add(FuenteConstante('Vocv', V_ocv))
m.conectar(Vocv_src.salida, Vbat_minus_Vocv.entrada[1])
Ri_inv_gain = m.add(Ganancia('Ri_inv', 1.0/R_i))
num_Vbat = m.add(Suma('num_Vbat', signos=[1.0, -1.0]))
dVbat_dt_gain = m.add(Ganancia('dVbat_dt_gain', 1.0/C))
int_Vbat = m.add(Integrador('int_Vbat', valor_inicial=V_BAT_INIT))

V_t = m.add(Suma('V_t', signos=[1.0, -1.0]))
T_e_block = m.add(Ganancia('T_e', K_t))

# Saturador i_a >= 0 (aproximación simple DCM)
ia_sat = m.add(Saturar('ia_sat', u_min=0.0, u_max=1e6))

# ------------------------------------------------------------------
# 5. CONTROL PI EN CASCADA CON ANTI-WINDUP
# ------------------------------------------------------------------
err_p = m.add(Suma('err_p', signos=[1.0, -1.0]))
pid_p = m.add(PID('pid_p', Kp=KPP, Ki=KIP, Kd=0.0, Tf=0.0,
                  u_min=I_REF_MIN, u_max=I_REF_MAX))

err_i = m.add(Suma('err_i', signos=[1.0, -1.0]))
pid_i = m.add(PID('pid_i', Kp=KPC, Ki=KIC, Kd=0.0, Tf=0.0,
                  u_min=V_CTRL_MIN, u_max=V_CTRL_MAX))

D_calc = m.add(Ganancia('D_calc', 1.0/V_BUS_DESIGN))
D_sat = m.add(Saturar('D_sat', u_min=D_MIN, u_max=D_MAX))

# ------------------------------------------------------------------
# 6. REFERENCIA Y MEDICIÓN
# ------------------------------------------------------------------
P_ref = m.add(FuenteEscalon('P_ref', valor_inicial=P_BASE, valor_final=175.0, t_paso=3.0))
medidor = m.add(MedidorPotencia('med_MIJA', 3, True))

# ------------------------------------------------------------------
# 7. SCOPES
# ------------------------------------------------------------------
s_p = m.add(Scope('scope_pot', anchos=[1,1], guiones=['P_ref', 'P_MIJA'], mostrar=False))
s_i = m.add(Scope('scope_curr', anchos=[1,1], guiones=['I_ref', 'i_a'], mostrar=False))
s_d = m.add(Scope('scope_duty', anchos=[1], guiones=['D'], mostrar=False))
s_m = m.add(Scope('scope_mec', anchos=[1,1,1], guiones=['wm_RPM', 'T_e_MIJA', 'T_e_PMDC'], mostrar=False))
s_e = m.add(Scope('scope_elec', anchos=[1,1,1,1], guiones=['V_t', 'V_bat', 'E_a', 'i_a'], mostrar=False))

# ============================================================
# CONEXIONES
# ============================================================

# --- AC: Red -> MIJA + Medidor ---
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# --- Eje mecánico: MIJA + T_e_PMDC (de bloques) ---
m.conectar(mija.salida[8], eje.entrada[0])    # T_e_MIJA
m.conectar(T_e_block.salida, eje.entrada[1])  # T_e_PMDC
m.conectar(tl.salida, eje.entrada[2])         # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])

# --- Modelo eléctrico PMDC+Boost+Batería ---
# w_m del eje -> E_a = K_t * w_m
m.conectar(eje.salida[0], w_m_to_Ea.entrada)

# E_a -> num_ia
m.conectar(w_m_to_Ea.salida, num_ia.entrada[0])

# i_a -> Ra_ia -> num_ia
m.conectar(int_ia.salida, Ra_ia.entrada)
m.conectar(Ra_ia.salida, num_ia.entrada[1])

# V_bat -> Vbat_1mD
m.conectar(int_Vbat.salida, Vbat_1mD.entrada[0])
# (1-D) -> Vbat_1mD
m.conectar(one_minus_D.salida, Vbat_1mD.entrada[1])
# Vbat_1mD -> num_ia
m.conectar(Vbat_1mD.salida, num_ia.entrada[2])

# num_ia -> dia_dt_gain -> int_ia
m.conectar(num_ia.salida, dia_dt_gain.entrada)
m.conectar(dia_dt_gain.salida, int_ia.entrada)

# (1-D) * i_a (usando i_a saturado >=0)
m.conectar(one_minus_D.salida, ia_1mD.entrada[0])
m.conectar(ia_sat.salida, ia_1mD.entrada[1])

# V_bat -> Vbat_minus_Vocv
m.conectar(int_Vbat.salida, Vbat_minus_Vocv.entrada[0])
# (V_bat - V_ocv) / R_i
m.conectar(Vbat_minus_Vocv.salida, Ri_inv_gain.entrada)
m.conectar(ia_1mD.salida, num_Vbat.entrada[0])
m.conectar(Ri_inv_gain.salida, num_Vbat.entrada[1])

# num_Vbat -> dVbat_dt_gain -> int_Vbat
m.conectar(num_Vbat.salida, dVbat_dt_gain.entrada)
m.conectar(dVbat_dt_gain.salida, int_Vbat.entrada)

# V_t = E_a - R_a*i_a
m.conectar(w_m_to_Ea.salida, V_t.entrada[0])
m.conectar(Ra_ia.salida, V_t.entrada[1])

# T_e = K_t * i_a
m.conectar(ia_sat.salida, T_e_block.entrada)

# Saturador i_a >= 0
m.conectar(int_ia.salida, ia_sat.entrada)

# --- Control PI ---
m.conectar(P_ref.salida, err_p.entrada[0])
m.conectar(medidor.salida[0], err_p.entrada[1])
m.conectar(err_p.salida, pid_p.entrada)

m.conectar(pid_p.salida, err_i.entrada[0])
m.conectar(ia_sat.salida, err_i.entrada[1])
m.conectar(err_i.salida, pid_i.entrada)

m.conectar(pid_i.salida, D_calc.entrada)
m.conectar(D_calc.salida, D_sat.entrada)

m.conectar(D_sat.salida, one_minus_D.entrada[1])

# --- Eje: T_e_PMDC ---
m.conectar(T_e_block.salida, eje.entrada[1])

# --- Scopes ---
m.conectar(P_ref.salida, s_p.canales[0])
m.conectar(medidor.salida[0], s_p.canales[1])

m.conectar(pid_p.salida, s_i.canales[0])
m.conectar(ia_sat.salida, s_i.canales[1])

m.conectar(D_sat.salida, s_d.canales[0])

wm_RPM = m.add(Ganancia('wm_RPM', 60.0/(2*np.pi)))
m.conectar(eje.salida[0], wm_RPM.entrada)
m.conectar(wm_RPM.salida, s_m.canales[0])
m.conectar(mija.salida[8], s_m.canales[1])  # T_e_MIJA
m.conectar(T_e_block.salida, s_m.canales[2])  # T_e_PMDC

m.conectar(V_t.salida, s_e.canales[0])
m.conectar(int_Vbat.salida, s_e.canales[1])
m.conectar(w_m_to_Ea.salida, s_e.canales[2])
m.conectar(ia_sat.salida, s_e.canales[3])

# ============================================================
# EJECUCIÓN
# ============================================================
print('Ejecutando 5s...')
res = m.run(5.0, registrar=[s_p, s_d, s_m, s_e, s_i])
print('OK')

# ============================================================
# ANÁLISIS KPIs
# ============================================================
t = res.t
P_ref = np.asarray(res.get('scope_pot'))[:, 0]
P_MIJA = np.asarray(res.get('scope_pot'))[:, 1]
D = np.asarray(res.get('scope_duty')).ravel()
wm = np.asarray(res.get('scope_mec'))[:, 0]
Te_MIJA = np.asarray(res.get('scope_mec'))[:, 1]
Te_PMDC = np.asarray(res.get('scope_mec'))[:, 2]
V_t_arr = np.asarray(res.get('scope_elec'))[:, 0]
V_bat_arr = np.asarray(res.get('scope_elec'))[:, 1]
E_a_arr = np.asarray(res.get('scope_elec'))[:, 2]
i_a_arr = np.asarray(res.get('scope_elec'))[:, 3]
I_ref = np.asarray(res.get('scope_curr'))[:, 0]
i_a_meas = np.asarray(res.get('scope_curr'))[:, 1]

t_step = 3.0
k_trans = (t >= 3.0) & (t <= 3.5)
k_ss = t > 4.0

P_peak = np.max(P_MIJA[k_trans]) if np.any(k_trans) else np.max(P_MIJA[t >= 3.0])
Mp = (P_peak - 175.0) / 175.0 * 100
P_ss = np.mean(P_MIJA[k_ss]) if np.any(k_ss) else P_MIJA[-1]
ess = abs(175.0 - P_ss) / 175.0 * 100

tol = 0.02 * 175.0
t_settle = 5.0
for i in np.where(t > 3.0)[0]:
    if np.all(np.abs(P_MIJA[i:] - 175.0) <= tol):
        t_settle = t[i] - 3.0
        break

print(f"\n{'='*60}")
print(f"KPIs vs TESIS (Tabla 4.5 / Table V)")
print(f"{'='*60}")
print(f"Mp:        {Mp:6.2f}%  (Tesis: 1.78%)")
print(f"ess:       {ess:6.2f}%  (Tesis: 0.00%)")
print(f"ts:        {t_settle:6.3f}s  (Tesis: 0.1915s)")
print(f"wm min:    {np.min(wm[k_trans]):6.1f} RPM  (Tesis: 1718.69)")
print(f"wm final:  {wm[-1]:6.1f} RPM  (Tesis: 1719.42)")
print(f"V_t ss:    {np.mean(V_t_arr[k_ss]):6.1f} V  (Tesis: 18.7)")
print(f"V_bat ss:  {np.mean(V_bat_arr[k_ss]):6.2f} V  (Tesis: 38.81)")
print(f"i_a ss:    {np.mean(i_a_arr[k_ss]):6.2f} A  (Tesis: 3.48)")
print(f"D ss:      {np.mean(D[k_ss]):6.4f}  (Tesis: 0.5293)")
print(f"T_e ss:    {np.mean(Te_PMDC[k_ss]):6.4f} Nm  (Tesis: 0.6346)")

for name, arr in [('P_MIJA', P_MIJA), ('wm', wm), ('V_t', V_t_arr), ('V_bat', V_bat_arr), ('i_a', i_a_arr), ('D', D)]:
    if np.any(np.isnan(arr)):
        print(f"⚠️  {name} tiene NaN!")
    else:
        print(f"✅  {name} sin NaN")

print("\n✅ SIMULACIÓN COMPLETADA")