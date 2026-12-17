#!/usr/bin/env python3
"""
PI manual con anti-windup clamping e inicialización
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import *
from bloques_crysi.maquinas import MaquinaInduccion
from bloques_crysi.scope import Scope
import numpy as np

# Parámetros
MIJA_RS = 12.45; MIJA_RR = 9.58; MIJA_LM = 0.415; MIJA_LLS = 0.040; MIJA_LLR = 0.040
MIJA_P = 4; MIJA_J = 0.0022; MIJA_B = 0.001405; MIJA_MEC_INTERNA = False

PMDC_RA = 0.295; PMDC_KT = 0.1098; PMDC_J = 0.0022; PMDC_B = 0.0005
EJE_J_EQ = 0.0044; EJE_B_EQ = 0.001905; EJE_WM_INIT = 179.9; EJE_TH_INIT = 172.32

L_EQ = 0.001936; C = 0.00047; R_i = 0.018; V_ocv = 38.78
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
Vbat_1mD = m.add(Multiplicador('Vbat_1mD'))
Ra_ia = m.add(Ganancia('Ra_ia', R_a))
num_ia = m.add(Suma('num_ia', signos=[1.0, -1.0, -1.0]))
dia_dt_gain = m.add(Ganancia('dia_dt_gain', 1.0/L_EQ))
int_ia = m.add(Integrador('int_ia', valor_inicial=3.48))
ia_1mD = m.add(Multiplicador('ia_1mD'))
Vbat_minus_Vocv = m.add(Suma('Vbat_minus_Vocv', signos=[1.0, -1.0]))
Vocv_src = m.add(FuenteConstante('Vocv', V_ocv))
m.conectar(Vocv_src.salida, Vbat_minus_Vocv.entrada[1])
Ri_inv_gain = m.add(Ganancia('Ri_inv', 1.0/R_i))
num_Vbat = m.add(Suma('num_Vbat', signos=[1.0, -1.0]))
dVbat_dt_gain = m.add(Ganancia('dVbat_dt_gain', 1.0/C))
int_Vbat = m.add(Integrador('int_Vbat', valor_inicial=38.81))
V_t = m.add(Suma('V_t', signos=[1.0, -1.0]))
T_e_block = m.add(Ganancia('T_e', K_t))
ia_sat = m.add(Saturar('ia_sat', u_min=0.0, u_max=1e6))

# P_ref: 175W constante
P_ref = m.add(FuenteConstante('P_ref', 175.0))

medidor = m.add(MedidorPotencia('med_MIJA', 3, True))

# ============================================================
# PI MANUAL EXTERNO (Potencia -> I_ref)
# u = Kpp * e + Kip * ∫e dt
# Anti-windup clamping: si u saturado y e tiene mismo signo, no integrar
# ============================================================
err_p = m.add(Suma('err_p', signos=[1.0, -1.0]))

# Término proporcional
Kpp_gain = m.add(Ganancia('Kpp_gain', KPP))
m.conectar(err_p.salida, Kpp_gain.entrada)

# Término integral con clamping
Kip_gain = m.add(Ganancia('Kip_gain', KIP))
int_err_p = m.add(Integrador('int_err_p', valor_inicial=9.7))  # 3.48/0.3588 ≈ 9.7

# Clamping: detectar saturación de salida
I_ref_sum = m.add(Suma('I_ref_sum', signos=[1.0, 1.0]))  # Kpp*e + Kip*∫e
I_ref_sat = m.add(Saturar('I_ref_sat', u_min=I_REF_MIN, u_max=I_REF_MAX))

# Lógica anti-windup: si I_ref_sat en límite y error mismo signo, detener integrador
# I_ref >= I_REF_MAX y err_p > 0 -> no integrar
# I_ref <= I_REF_MIN y err_p < 0 -> no integrar
# Usamos Relacional y Logico
I_ref_ge_max = m.add(Relacional('I_ref_ge_max', opcion='>='))
m.conectar(I_ref_sum.salida, I_ref_ge_max.entrada[0])
m.conectar(FuenteConstante('I_ref_max_val', I_REF_MAX).salida, I_ref_ge_max.entrada[1])

I_ref_le_min = m.add(Relacional('I_ref_le_min', opcion='<='))
m.conectar(I_ref_sum.salida, I_ref_le_min.entrada[0])
m.conectar(FuenteConstante('I_ref_min_val', I_REF_MIN).salida, I_ref_le_min.entrada[1])

err_p_gt_0 = m.add(Relacional('err_p_gt_0', opcion='>'))
m.conectar(err_p.salida, err_p_gt_0.entrada[0])
m.conectar(FuenteConstante('zero', 0.0).salida, err_p_gt_0.entrada[1])

err_p_lt_0 = m.add(Relacional('err_p_lt_0', opcion='<'))
m.conectar(err_p.salida, err_p_lt_0.entrada[0])
m.conectar(FuenteConstante('zero', 0.0).salida, err_p_lt_0.entrada[1])

# Condiciones de clamping
clamp_high = m.add(Logico('clamp_high', opcion='AND'))
m.conectar(I_ref_ge_max.salida, clamp_high.entrada[0])
m.conectar(err_p_gt_0.salida, clamp_high.entrada[1])

clamp_low = m.add(Logico('clamp_low', opcion='AND'))
m.conectar(I_ref_le_min.salida, clamp_low.entrada[0])
m.conectar(err_p_lt_0.salida, clamp_low.entrada[1])

clamp_any = m.add(Logico('clamp_any', opcion='OR'))
m.conectar(clamp_high.salida, clamp_any.entrada[0])
m.conectar(clamp_low.salida, clamp_any.entrada[1])

# Multiplicador para habilitar/deshabilitar integración
int_enable = m.add(Multiplicador('int_enable'))
m.conectar(err_p.salida, int_err_p.entrada)
m.conectar(clamp_any.salida, int_enable.entrada[0])  # 1 = clamping activo
m.conectar(FuenteConstante('one', 1.0).salida, int_enable.entrada[1])  # temporal

# Actually need: if clamp_any=1, then integration = 0
# int_err_p input = err_p * (1 - clamp_any)
not_clamp = m.add(Suma('not_clamp', signos=[1.0, -1.0]))
m.conectar(FuenteConstante('one', 1.0).salida, not_clamp.entrada[0])
m.conectar(clamp_any.salida, not_clamp.entrada[1])

int_err_p_mult = m.add(Multiplicador('int_err_p_mult'))
m.conectar(err_p.salida, int_err_p_mult.entrada[0])
m.conectar(not_clamp.salida, int_err_p_mult.entrada[1])
m.conectar(int_err_p_mult.salida, int_err_p.entrada)

# Integral term
m.conectar(int_err_p.salida, Kip_gain.entrada)

# I_ref = Kpp*e + Kip*∫e
m.connect(Kpp_gain.salida, I_ref_sum.entrada[0])
m.connect(Kip_gain.salida, I_ref_sum.entrada[1])

# Wait, need to fix connections

print("PI manual setup incomplete - need to fix connections")