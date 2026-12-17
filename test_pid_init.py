#!/usr/bin/env python3
"""
Test PID with initial states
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
int_ia = m.add(Integrador('int_ia', valor_inicial=0.1))  # 98W DCM
ia_1mD = m.add(Multiplicador('ia_1mD'))
Vbat_minus_Vocv = m.add(Suma('Vbat_minus_Vocv', signos=[1.0, -1.0]))
Vocv_src = m.add(FuenteConstante('Vocv', V_ocv))
m.conectar(Vocv_src.salida, Vbat_minus_Vocv.entrada[1])
Ri_inv_gain = m.add(Ganancia('Ri_inv', 1.0/R_i))
num_Vbat = m.add(Suma('num_Vbat', signos=[1.0, -1.0]))
dVbat_dt_gain = m.add(Ganancia('dVbat_dt_gain', 1.0/C))
int_Vbat = m.add(Integrador('int_Vbat', valor_inicial=38.78))
V_t = m.add(Suma('V_t', signos=[1.0, -1.0]))
T_e_block = m.add(Ganancia('T_e', K_t))
ia_sat = m.add(Saturar('ia_sat', u_min=0.0, u_max=1e6))

# P_ref: 98W constante (no-load)
P_ref = m.add(FuenteConstante('P_ref', 98.0))

err_p = m.add(Suma('err_p', signos=[1.0, -1.0]))
pid_p = m.add(PID('pid_p', Kp=KPP, Ki=KIP, Kd=0.0, Tf=0.0, u_min=I_REF_MIN, u_max=I_REF_MAX))
# Inicializar integral: I_ref = 0.1A, error=0 -> integral = 0.1/0.3588 = 0.279
pid_p.estados_iniciales = [0.279, 0.0, 0.0]

err_i = m.add(Suma('err_i', signos=[1.0, -1.0]))
pid_i = m.add(PID('pid_i', Kp=KPC, Ki=KIC, Kd=0.0, Tf=0.0, u_min=V_CTRL_MIN, u_max=V_CTRL_MAX))
# Inicializar integral: V_ctrl = D*44 = 0.215*44 = 9.46V, error=0 -> integral = 9.46/98.33 = 0.096
pid_i.estados_iniciales = [0.096, 0.0, 0.0]

D_calc = m.add(Ganancia('D_calc', 1.0/V_BUS_DESIGN))
D_sat = m.add(Saturar('D_sat', u_min=D_MIN, u_max=D_MAX))

medidor = m.add(MedidorPotencia('med_MIJA', 3, True))

s_p = m.add(Scope('scope_pot', anchos=[1,1], guiones=['P_ref', 'P_MIJA'], mostrar=False))
s_m = m.add(Scope('scope_mec', anchos=[1,1,1], guiones=['wm_RPM', 'T_e_MIJA', 'T_e_PMDC'], mostrar=False))
s_e = m.add(Scope('scope_elec', anchos=[1,1,1,1], guiones=['V_t', 'V_bat', 'E_a', 'i_a'], mostrar=False))
s_d = m.add(Scope('scope_duty', anchos=[1], guiones=['D'], mostrar=False))

for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

m.conectar(mija.salida[8], eje.entrada[0])
m.conectar(T_e_block.salida, eje.entrada[1])
m.conectar(tl.salida, eje.entrada[2])
m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])

m.conectar(eje.salida[0], w_m_to_Ea.entrada)
m.conectar(w_m_to_Ea.salida, num_ia.entrada[0])
m.conectar(int_ia.salida, Ra_ia.entrada)
m.conectar(Ra_ia.salida, num_ia.entrada[1])
m.conectar(int_Vbat.salida, Vbat_1mD.entrada[0])
m.conectar(one_minus_D.salida, Vbat_1mD.entrada[1])
m.conectar(Vbat_1mD.salida, num_ia.entrada[2])
m.conectar(num_ia.salida, dia_dt_gain.entrada)
m.conectar(dia_dt_gain.salida, int_ia.entrada)
m.conectar(one_minus_D.salida, ia_1mD.entrada[0])
m.conectar(ia_sat.salida, ia_1mD.entrada[1])
m.conectar(int_Vbat.salida, Vbat_minus_Vocv.entrada[0])
m.conectar(Vbat_minus_Vocv.salida, Ri_inv_gain.entrada)
m.conectar(ia_1mD.salida, num_Vbat.entrada[0])
m.conectar(Ri_inv_gain.salida, num_Vbat.entrada[1])
m.conectar(num_Vbat.salida, dVbat_dt_gain.entrada)
m.conectar(dVbat_dt_gain.salida, int_Vbat.entrada)
m.conectar(w_m_to_Ea.salida, V_t.entrada[0])
m.conectar(Ra_ia.salida, V_t.entrada[1])
m.conectar(ia_sat.salida, T_e_block.entrada)
m.conectar(int_ia.salida, ia_sat.entrada)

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
m.conectar(int_Vbat.salida, s_e.canales[1])
m.conectar(w_m_to_Ea.salida, s_e.canales[2])
m.conectar(ia_sat.salida, s_e.canales[3])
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