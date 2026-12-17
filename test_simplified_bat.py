#!/usr/bin/env python3
"""
Modelo simplificado: V_bat = V_ocv + (1-D)*i_a*R_i (sin capacitor stiff)
Ecuación: (L_a+L)*di_a/dt = E_a - R_a*i_a - V_ocv*(1-D) - (1-D)^2 * i_a * R_i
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
MIJA_RS = 12.45; MIJA_RR = 9.58; MIJA_LM = 0.415; MIJA_LLS = 0.040; MIJA_LLR = 0.040
MIJA_P = 4; MIJA_J = 0.0022; MIJA_B = 0.001405; MIJA_MEC_INTERNA = False

PMDC_RA = 0.295; PMDC_KT = 0.1098; PMDC_J = 0.0022; PMDC_B = 0.0005
EJE_J_EQ = 0.0044; EJE_B_EQ = 0.001905; EJE_WM_INIT = 179.9; EJE_TH_INIT = 172.32

L_EQ = 0.001936; R_i = 0.018; V_ocv = 38.78
K_t = PMDC_KT; R_a = PMDC_RA

KPC = 0.145; KIC = 98.3333
KPP = 0.0010; KIP = 0.3588
I_REF_MIN = 0.0; I_REF_MAX = 17.8
V_CTRL_MIN = 0.0; V_CTRL_MAX = 46.0
D_MIN = 0.0; D_MAX = 0.95; V_BUS_DESIGN = 44.0

RED_VLL = 208.0; RED_VLN = RED_VLL / np.sqrt(3); RED_AMPLITUD = RED_VLN * np.sqrt(2)
RED_FREQ = 60.0; RED_RAMP = 2.0

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

red = m.add(FuenteTrifasica('red', RED_AMPLITUD, RED_FREQ, 0.0, RED_RAMP))
mija = m.add(MaquinaInduccion('mija', rs=MIJA_RS, rr=MIJA_RR, Lm=MIJA_LM, Lls=MIJA_LLS, Llr=MIJA_LLR, P=MIJA_P, J=MIJA_J, Bm=MIJA_B, mecanica_interna=MIJA_MEC_INTERNA))
eje = m.add(EjeMecanico('eje', 2, EJE_J_EQ, EJE_B_EQ, EJE_WM_INIT, EJE_TH_INIT))
tl = m.add(FuenteConstante('tl', 0.0))

w_m_to_Ea = m.add(Ganancia('w_m_to_Ea', K_t))
one = m.add(FuenteConstante('one', 1.0))
one_minus_D = m.add(Suma('one_minus_D', signos=[1.0, -1.0]))
m.conectar(one.salida, one_minus_D.entrada[0])

Ra_ia = m.add(Ganancia('Ra_ia', R_a))
Vocv_src = m.add(FuenteConstante('Vocv', V_ocv))

# (1-D)^2
one_minus_D_sq = m.add(Multiplicador('one_minus_D_sq'))
m.conectar(one_minus_D.salida, one_minus_D_sq.entrada[0])
m.conectar(one_minus_D.salida, one_minus_D_sq.entrada[1])

# V_ocv * (1-D)
Vocv_1mD = m.add(Multiplicador('Vocv_1mD'))
m.conectar(Vocv_src.salida, Vocv_1mD.entrada[0])
m.conectar(one_minus_D.salida, Vocv_1mD.entrada[1])

# (1-D)^2 * R_i
Ri_1mD_sq = m.add(Ganancia('Ri_1mD_sq', R_i))

# (1-D)^2 * i_a * R_i
ia_1mD_sq_Ri = m.add(Multiplicador('ia_1mD_sq_Ri'))

# num_ia = E_a - R_a*i_a - V_ocv*(1-D) - (1-D)^2 * i_a * R_i
num_ia = m.add(Suma('num_ia', signos=[1.0, -1.0, -1.0, -1.0]))

dia_dt_gain = m.add(Ganancia('dia_dt_gain', 1.0/L_EQ))
int_ia = m.add(Integrador('int_ia', valor_inicial=0.1))
ia_sat = m.add(Saturar('ia_sat', u_min=0.0, u_max=1e6))

V_t = m.add(Suma('V_t', signos=[1.0, -1.0]))
T_e_block = m.add(Ganancia('T_e', K_t))

# V_bat = V_ocv + (1-D)*i_a*R_i (for scope)
V_bat = m.add(Suma('V_bat', signos=[1.0, 1.0]))
ia_1mD_Ri = m.add(Multiplicador('ia_1mD_Ri'))
ia_1mD_Ri_scaled = m.add(Ganancia('ia_1mD_Ri_scaled', R_i))
m.conectar(one_minus_D.salida, ia_1mD_Ri.entrada[0])
m.conectar(ia_sat.salida, ia_1mD_Ri.entrada[1])
m.conectar(ia_1mD_Ri.salida, ia_1mD_Ri_scaled.entrada)
m.conectar(Vocv_src.salida, V_bat.entrada[0])
m.conectar(ia_1mD_Ri_scaled.salida, V_bat.entrada[1])

P_ref = m.add(FuenteConstante('P_ref', 98.0))

err_p = m.add(Suma('err_p', signos=[1.0, -1.0]))
pid_p = m.add(PID('pid_p', Kp=KPP, Ki=KIP, Kd=0.0, Tf=0.0, u_min=I_REF_MIN, u_max=I_REF_MAX))
pid_p.estados_iniciales = [0.279, 0.0, 0.0]

err_i = m.add(Suma('err_i', signos=[1.0, -1.0]))
pid_i = m.add(PID('pid_i', Kp=KPC, Ki=KIC, Kd=0.0, Tf=0.0, u_min=V_CTRL_MIN, u_max=V_CTRL_MAX))
pid_i.estados_iniciales = [0.096, 0.0, 0.0]

D_calc = m.add(Ganancia('D_calc', 1.0/V_BUS_DESIGN))
D_sat = m.add(Saturar('D_sat', u_min=D_MIN, u_max=D_MAX))

medidor = m.add(MedidorPotencia('med_MIJA', 3, True))

s_p = m.add(Scope('scope_pot', anchos=[1,1], guiones=['P_ref', 'P_MIJA'], mostrar=False))
s_m = m.add(Scope('scope_mec', anchos=[1,1,1], guiones=['wm_RPM', 'T_e_MIJA', 'T_e_PMDC'], mostrar=False))
s_e = m.add(Scope('scope_elec', anchos=[1,1,1,1,1], guiones=['V_t', 'V_bat', 'E_a', 'i_a', 'D'], mostrar=False))
s_d = m.add(Scope('scope_duty', anchos=[1], guiones=['D'], mostrar=False))

for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    # Flip current sign for motor convention (MedidorPotencia uses generator convention)
    inv = m.add(Ganancia(f'inv_i{i}', -1.0))
    m.conectar(mija.salida[i], inv.entrada)
    m.conectar(inv.salida, medidor.corrientes[i])

m.conectar(mija.salida[8], eje.entrada[0])
m.conectar(T_e_block.salida, eje.entrada[1])
m.conectar(tl.salida, eje.entrada[2])
m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])

# Electrical
m.conectar(eje.salida[0], w_m_to_Ea.entrada)

m.conectar(w_m_to_Ea.salida, num_ia.entrada[0])
m.conectar(Ra_ia.salida, num_ia.entrada[1])
m.conectar(Vocv_1mD.salida, num_ia.entrada[2])
m.conectar(ia_1mD_sq_Ri.salida, num_ia.entrada[3])

m.conectar(int_ia.salida, Ra_ia.entrada)
m.conectar(one_minus_D.salida, Vocv_1mD.entrada[1])
m.conectar(Vocv_src.salida, Vocv_1mD.entrada[0])

m.conectar(one_minus_D.salida, one_minus_D_sq.entrada[0])
m.conectar(one_minus_D.salida, one_minus_D_sq.entrada[1])
m.conectar(one_minus_D_sq.salida, Ri_1mD_sq.entrada)
m.conectar(Ri_1mD_sq.salida, ia_1mD_sq_Ri.entrada[0])
m.conectar(int_ia.salida, ia_1mD_sq_Ri.entrada[1])

m.conectar(num_ia.salida, dia_dt_gain.entrada)
m.conectar(dia_dt_gain.salida, int_ia.entrada)
m.conectar(int_ia.salida, ia_sat.entrada)

# V_t = E_a - R_a*i_a
m.conectar(w_m_to_Ea.salida, V_t.entrada[0])
m.conectar(Ra_ia.salida, V_t.entrada[1])

# T_e = K_t * i_a
m.conectar(ia_sat.salida, T_e_block.entrada)

# V_bat = V_ocv + (1-D)*i_a*R_i
m.conectar(Vocv_src.salida, V_bat.entrada[0])
m.conectar(one_minus_D.salida, ia_1mD_Ri.entrada[0])
m.conectar(ia_sat.salida, ia_1mD_Ri.entrada[1])
m.conectar(ia_1mD_Ri.salida, ia_1mD_Ri_scaled.entrada)
m.conectar(ia_1mD_Ri_scaled.salida, V_bat.entrada[1])

# Control
m.conectar(P_ref.salida, err_p.entrada[0])
m.conectar(medidor.salida[0], err_p.entrada[1])
m.conectar(err_p.salida, pid_p.entrada)
m.conectar(pid_p.salida, err_i.entrada[0])
m.conectar(ia_sat.salida, err_i.entrada[1])
m.conectar(err_i.salida, pid_i.entrada)
m.conectar(pid_i.salida, D_calc.entrada)
m.conectar(D_calc.salida, D_sat.entrada)
m.conectar(D_sat.salida, one_minus_D.entrada[1])
m.conectar(T_e_block.salida, eje.entrada[1])

wm_RPM = m.add(Ganancia('wm_RPM', 60.0/(2*np.pi)))
m.conectar(P_ref.salida, s_p.canales[0])
m.conectar(medidor.salida[0], s_p.canales[1])
m.conectar(eje.salida[0], wm_RPM.entrada)
m.conectar(wm_RPM.salida, s_m.canales[0])
m.conectar(mija.salida[8], s_m.canales[1])
m.conectar(T_e_block.salida, s_m.canales[2])
m.conectar(V_t.salida, s_e.canales[0])
m.conectar(V_bat.salida, s_e.canales[1])
m.conectar(w_m_to_Ea.salida, s_e.canales[2])
m.conectar(ia_sat.salida, s_e.canales[3])
m.conectar(D_sat.salida, s_e.canales[4])
m.conectar(D_sat.salida, s_d.canales[0])

# Run 3s
res = m.run(3.0, registrar=[s_p, s_m, s_e, s_d])
print(f"Time steps: {len(res.t)}")
for name in ['scope_pot', 'scope_mec', 'scope_elec', 'scope_duty']:
    data = res.get(name)
    arr = np.asarray(data)
    print(f"{name}: shape={arr.shape}, has_nan={np.any(np.isnan(arr))}")
    if np.any(np.isnan(arr)):
        idx = np.where(np.isnan(arr))[0][0]
        print(f"  First nan at index {idx} (t={res.t[idx]:.4f})")
    else:
        print(f"  Last values: {arr[-3:]}")