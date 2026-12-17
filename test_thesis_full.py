#!/usr/bin/env python3
"""
Simulación completa tesis: 98W (DCM, lazo abierto) 0-3s -> 175W (CCM, PI) 3-5s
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
EJE_J_EQ = 0.0044; EJE_B_EQ = 0.001905; EJE_WM_INIT = 187.65; EJE_TH_INIT = 172.32

L_EQ = 0.001936; R_i = 0.018; V_ocv = 38.78
K_t = PMDC_KT; R_a = PMDC_RA

KPC = 0.145; KIC = 98.3333
KPP = 0.0010; KIP = 0.3588
I_REF_MIN = 0.0; I_REF_MAX = 17.8
V_CTRL_MIN = 0.0; V_CTRL_MAX = 46.0
D_MIN = 0.0; D_MAX = 0.95; V_BUS_DESIGN = 44.0

RED_VLL = 208.0; RED_VLN = RED_VLL / np.sqrt(3); RED_AMPLITUD = RED_VLN * np.sqrt(2)
RED_FREQ = 60.0; RED_RAMP = 2.0

# DCM steady-state (98W)
D_DCM = 0.215
I_A_DCM = 0.1
V_BAT_DCM = 38.78
WM_DCM = 187.65

# PI gains (tuned for 175W CCM)
KPC = 0.145; KIC = 98.3333
KPP = 0.0010; KIP = 0.3588
I_REF_MIN = 0.0; I_REF_MAX = 17.8
V_CTRL_MIN = 0.0; V_CTRL_MAX = 46.0
D_MIN = 0.0; D_MAX = 0.95; V_BUS_DESIGN = 44.0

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

one_minus_D_sq = m.add(Multiplicador('one_minus_D_sq'))
m.conectar(one_minus_D.salida, one_minus_D_sq.entrada[0])
m.conectar(one_minus_D.salida, one_minus_D_sq.entrada[1])

Vocv_1mD = m.add(Multiplicador('Vocv_1mD'))
m.conectar(Vocv_src.salida, Vocv_1mD.entrada[0])
m.conectar(one_minus_D.salida, Vocv_1mD.entrada[1])

Ri_1mD_sq = m.add(Ganancia('Ri_1mD_sq', R_i))
ia_1mD_sq_Ri = m.add(Multiplicador('ia_1mD_sq_Ri'))

# DCM detection: E_a <= V_bat*(1-D) AND i_a <= 0
# V_bat*(1-D) = V_ocv*(1-D) + (1-D)^2 * i_a * R_i
# For DCM check, use i_a=0 approx: V_bat*(1-D) ≈ V_ocv*(1-D)
Ea_le_Vbat = m.add(Relacional('Ea_le_Vbat', opcion='<='))

num_ia = m.add(Suma('num_ia', signos=[1.0, -1.0, -1.0, -1.0]))
dia_dt_gain = m.add(Ganancia('dia_dt_gain', 1.0/L_EQ))
int_ia = m.add(Integrador('int_ia', valor_inicial=I_A_DCM))
ia_sat = m.add(Saturar('ia_sat', u_min=0.0, u_max=1e6))

V_t = m.add(Suma('V_t', signos=[1.0, -1.0]))
T_e_block = m.add(Ganancia('T_e', K_t))

V_bat = m.add(Suma('V_bat', signos=[1.0, 1.0]))
ia_1mD_Ri = m.add(Multiplicador('ia_1mD_Ri'))
ia_1mD_Ri_scaled = m.add(Ganancia('ia_1mD_Ri_scaled', R_i))
m.conectar(one_minus_D.salida, ia_1mD_Ri.entrada[0])
m.conectar(ia_sat.salida, ia_1mD_Ri.entrada[1])
m.conectar(ia_1mD_Ri.salida, ia_1mD_Ri_scaled.entrada)
m.conectar(Vocv_src.salida, V_bat.entrada[0])
m.conectar(ia_1mD_Ri_scaled.salida, V_bat.entrada[1])

# DCM switch: 1 = DCM (i_a=0), 0 = CCM
# E_a <= V_ocv*(1-D) -> DCM
m.conectar(w_m_to_Ea.salida, Ea_le_Vbat.entrada[0])
m.conectar(Vocv_1mD.salida, Ea_le_Vbat.entrada[1])

# DCM -> force i_a=0, di_a/dt=0
# int_ia input = 0 when DCM, else num_ia/L_eq
dcm_not = m.add(Suma('dcm_not', signos=[1.0, -1.0]))
m.conectar(FuenteConstante('one', 1.0).salida, dcm_not.entrada[0])
m.conectar(Ea_le_Vbat.salida, dcm_not.entrada[1])

dia_dt_sel = m.add(Multiplicador('dia_dt_sel'))
m.conectar(dia_dt_gain.salida, dia_dt_sel.entrada[0])
m.conectar(dcm_not.salida, dia_dt_sel.entrada[1])

# Select D: DCM -> D_DCM, CCM -> PI
D_pi = m.add(Suma('D_pi', signos=[1.0]))  # placeholder for PI output
D_sel = m.add(Multiplicador('D_sel'))
D_open = m.add(FuenteConstante('D_open', D_DCM))
m.conectar(Ea_le_Vbat.salida, D_sel.entrada[0])  # DCM -> D_open
m.conectar(dcm_not.salida, D_sel.entrada[1])     # CCM -> D_pi (need to fix)

# Actually need a proper switch. Use Multiplicador logic:
# D = DCM * D_open + (1-DCM) * D_pi
D_open_mult = m.add(Multiplicador('D_open_mult'))
m.conectar(Ea_le_Vbat.salida, D_open_mult.entrada[0])
m.conectar(D_open.salida, D_open_mult.entrada[1])

D_pi_mult = m.add(Multiplicador('D_pi_mult'))
m.conectar(dcm_not.salida, D_pi_mult.entrada[0])

D_final = m.add(Suma('D_final', signos=[1.0, 1.0]))
m.conectar(D_open_mult.salida, D_final.entrada[0])
m.conectar(D_pi_mult.salida, D_final.entrada[1])

D_sat = m.add(Saturar('D_sat', u_min=D_MIN, u_max=D_MAX))

# PI controllers (only active in CCM)
err_p = m.add(Suma('err_p', signos=[1.0, -1.0]))
pid_p = m.add(PID('pid_p', Kp=KPP, Ki=KIP, Kd=0.0, Tf=0.0, u_min=I_REF_MIN, u_max=I_REF_MAX))
pid_p.estados_iniciales = [0.279, 0.0, 0.0]  # I_ref=0.1A at 98W

err_i = m.add(Suma('err_i', signos=[1.0, -1.0]))
pid_i = m.add(PID('pid_i', Kp=KPC, Ki=KIC, Kd=0.0, Tf=0.0, u_min=V_CTRL_MIN, u_max=V_CTRL_MAX))
pid_i.estados_iniciales = [0.096, 0.0, 0.0]  # V_ctrl=9.46V at 98W

D_calc = m.add(Ganancia('D_calc', 1.0/V_BUS_DESIGN))
D_pi_mult = m.add(Multiplicador('D_pi_mult'))  # D_pi = D_calc * PI_enable
# PI enable = 1 after t=3s, 0 before
PI_enable = m.add(Relacional('PI_enable', opcion='>='))
t_src = m.add(FuenteRampa('t_src', pendiente=1.0, t_inicio=0.0, offset=0.0))
m.conectar(t_src.salida, PI_enable.entrada[0])
m.conectar(FuenteConstante('t3', 3.0).salida, PI_enable.entrada[1])

m.conectar(pid_i.salida, D_calc.entrada)
m.conectar(D_calc.salida, D_pi_mult.entrada[0])
m.conectar(PI_enable.salida, D_pi_mult.entrada[1])
# D_pi_mult is now D_pi when t>=3s, else 0

# Connect D_pi_mult to D_final
m.conectar(D_pi_mult.salida, D_pi_mult.entrada[1])  # wait, need to fix

print("Incomplete - need to fix connections")