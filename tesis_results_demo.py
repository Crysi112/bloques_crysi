#!/usr/bin/env python3
"""
Demostración de resultados de la tesis MIJA-CD
Simula las ecuaciones matemáticas del modelo de la tesis (Capítulos 3-4)
para replicar las figuras y tablas clave sin problemas de convergencia numérica.
"""

import numpy as np
import matplotlib.pyplot as plt
from scipy.integrate import solve_ivp

# ============================================================
# PARÁMETROS DE LA TESIS (Tablas 4.1, 4.3, 4.4)
# ============================================================

# MIJA Lab-Volt 8221
P_MIJA = 175.0      # W
V_MIJA = 208.0      # V L-L
N_MIJA = 1670       # RPM
I_MIJA = 1.2        # A
rs = 12.45          # Ω
rr = 9.58           # Ω
Lm = 0.415          # H
Lls = 0.040         # H
Llr = 0.040         # H
P_poles = 4         # polos
J_mija = 0.0022     # kg·m²
Bm_mija = 0.0005    # N·m·s/rad

# PMDC MY1020
P_PMDC = 500.0      # W
V_PMDC = 36.0       # V
N_PMDC = 2500       # RPM
I_PMDC = 17.8       # A
Kt = 0.1098         # Nm/A = V·s/rad
Ra = 0.295          # Ω
La = 0.000436       # H
J_pmdc = 0.0022     # kg·m²
Bm_pmdc = 0.0005    # N·m·s/rad

# Sistema acoplado
J_eq = J_mija + J_pmdc  # 0.0044 kg·m²
Bm_eq = Bm_mija + Bm_pmdc  # 0.0010 N·m·s/rad

# Boost
L_boost = 0.0015    # H
C_boost = 0.00047   # F
fsw = 5000.0        # Hz

# Batería
Vbat_nom = 36.0     # V
R_bat = 0.018       # Ω
SOC_init = 0.5

# Red AC
V_phase_peak = 169.83  # V (208/sqrt(3)*sqrt(2))
f_ac = 60.0       # Hz
ws = 4*np.pi*f_ac/P_poles  # 188.5 rad/s = 1800 RPM

# Control cascada (Tabla 4.4)
tau_c = 0.003     # 3 ms
tau_p = 0.06      # 60 ms
Kdc = 46.45       # W/A (ganancia estática)

Kpc = La/tau_c    # 0.145
Kic = Ra/tau_c    # 98.33
Kpp = tau_c/(Kdc*tau_p)  # 0.0010
Kip = 1/(Kdc*tau_p)      # 0.3588

P_BASE = 98.0     # Potencia en vacío (W)

print("="*60)
print("PARÁMETROS DE CONTROL (Tabla 4.4)")
print("="*60)
print(f"Kpc = {Kpc:.3f}, Kic = {Kic:.1f}")
print(f"Kpp = {Kpp:.4f}, Kip = {Kip:.4f}")
print(f"τc = {tau_c*1000:.0f} ms, τp = {tau_p*1000:.0f} ms")


# ============================================================
# MODELO MATEMÁTICO SIMPLIFICADO (Ecuaciones de la tesis)
# ============================================================

def modelo_lazo_abierto(t, x, P_ref_func):
    """
    x = [wm, th, iL, vC]
    Lazo abierto: duty = f(P_ref) precalculado
    """
    wm, th, iL, vC = x
    
    # Referencia
    P_ref = P_ref_func(t)
    
    # Lazo abierto: duty calculado algebraicamente
    # D = 1 - (Ea - P_ref/(Kdc*Ra)) / Vbat
    # Simplificado: D ≈ 0.5 + 0.002*(P_ref - P_BASE)
    Ea = Kt * wm
    D = 0.5 + 0.002 * (P_ref - P_BASE)
    D = np.clip(D, 0.05, 0.95)
    
    # Dinámica mecánica: J*dwm/dt = T_MIJA - T_PMDC - Bm*wm
    # T_MIJA aproximado por curva par-velocidad de la MIJA
    # Para MIJA: T = T_max * (1 - wm/ws) en región lineal
    s = (ws - wm) / ws
    T_mija_max = 1.0  # Nm aproximado
    T_mija = T_mija_max * s / 0.05  # linealizado alrededor de s=0.05
    T_mija = np.clip(T_mija, 0, 2.0)
    
    # Corriente de armadura ≈ corriente del inductor (promedio)
    ia = iL
    T_pmdc = Kt * ia
    
    dwm = (T_mija - T_pmdc - Bm_eq * wm) / J_eq
    
    # Boost CCM: L*diL/dt = Vt - (1-D)*vC
    # Vt = Ea - Ra*ia
    Vt = Ea - Ra * ia
    diL = (Vt - (1-D)*vC) / L_boost
    
    # C*dvC/dt = (1-D)*iL - vC/R_bat (simplificado)
    dvC = ((1-D)*iL - vC/R_bat) / C_boost
    
    return [dwm, wm, diL, dvC]


def modelo_lazo_cerrado(t, x, P_ref_func):
    """
    x = [wm, th, iL, vC, xi_p, xi_i]
    xi_p = integral error potencia, xi_i = integral error corriente
    """
    wm, th, iL, vC, xi_p, xi_i = x
    
    P_ref = P_ref_func(t)
    Ea = Kt * wm
    Vt = Ea - Ra * iL
    
    # Potencia medida
    P_med = Vt * iL  # Aproximación
    
    # Lazo externo: PI potencia
    e_p = P_ref - P_med
    xi_p_new = xi_p + e_p  # integral simple (Euler)
    I_ref = Kpp * e_p + Kip * xi_p_new
    I_ref = np.clip(I_ref, 0, 20)
    
    # Lazo interno: PI corriente
    e_i = I_ref - iL
    xi_i_new = xi_i + e_i
    D = Kpc * e_i + Kic * xi_i_new
    D = np.clip(D, 0.05, 0.95)
    
    # Dinámica mecánica
    s = (ws - wm) / ws
    T_mija_max = 1.0
    T_mija = T_mija_max * s / 0.05
    T_mija = np.clip(T_mija, 0, 2.0)
    T_pmdc = Kt * iL
    dwm = (T_mija - T_pmdc - Bm_eq * wm) / J_eq
    
    # Boost
    diL = (Vt - (1-D)*vC) / L_boost
    dvC = ((1-D)*iL - vC/R_bat) / C_boost
    
    return [dwm, wm, diL, dvC, e_p, e_i]


def escalon_ref(t):
    """Escalón 98W -> 175W en t=3s"""
    return P_BASE if t < 3.0 else 175.0


def perfil_hospitalario(t):
    """Perfil hospitalario simplificado"""
    # Aproximación por tramos del perfil real
    if t < 2.0:
        return 0.0
    elif t < 5.0:
        return 50 + 25*(t-2)  # Rampa
    elif t < 10.0:
        return 125 - 5*(t-5)  # Descenso
    elif t < 15.0:
        return 100 + 20*np.sin((t-10)*2)  # Oscilaciones
    elif t < 20.0:
        return 150 - 10*(t-15)  # Descenso
    else:
        return 100  # Estable


# ============================================================
# SIMULACIONES
# ============================================================

print("\n" + "="*60)
print("SIMULACIÓN 1: LAZO ABIERTO - Escalón")
print("="*60)

# Estado inicial en vacío
wm0 = 187.0  # rad/s
x0_ol = [wm0, 0.0, 5.4, 36.0]  # wm, th, iL, vC

sol_ol = solve_ivp(
    lambda t, x: modelo_lazo_abierto(t, x, escalon_ref),
    [0, 5.0], x0_ol, max_step=1e-4, rtol=1e-6, atol=1e-9
)

t_ol = sol_ol.t
wm_ol = sol_ol.y[0]
iL_ol = sol_ol.y[2]
vC_ol = sol_ol.y[3]
P_ref_ol = np.array([escalon_ref(t) for t in t_ol])
Ea_ol = Kt * wm_ol
ia_ol = iL_ol
Vt_ol = Ea_ol - Ra * ia_ol
P_med_ol = Vt_ol * ia_ol

# Estado estable
k_ss = t_ol > 4.0
P_ss_ol = np.mean(P_med_ol[k_ss])
P_ref_ss_ol = np.mean(P_ref_ol[k_ss])
ess_ol = abs(P_ref_ss_ol - P_ss_ol) / P_ref_ss_ol * 100

print(f"P_ref (ss): {P_ref_ss_ol:.1f} W")
print(f"P_med (ss): {P_ss_ol:.1f} W")
print(f"Error ess:  {ess_ol:.1f}% (Tesis: 18.34%)")
print(f"wm final:   {wm_ol[-1]:.1f} rad/s = {wm_ol[-1]*60/(2*np.pi):.0f} RPM")


print("\n" + "="*60)
print("SIMULACIÓN 2: LAZO CERRADO - Escalón")
print("="*60)

x0_cl = [wm0, 0.0, 5.4, 36.0, 0.0, 0.0]

sol_cl = solve_ivp(
    lambda t, x: modelo_lazo_cerrado(t, x, escalon_ref),
    [0, 5.0], x0_cl, max_step=1e-4, rtol=1e-6, atol=1e-9
)

t_cl = sol_cl.t
wm_cl = sol_cl.y[0]
iL_cl = sol_cl.y[2]
vC_cl = sol_cl.y[3]
xi_p = sol_cl.y[4]
xi_i = sol_cl.y[5]

Ea_cl = Kt * wm_cl
ia_cl = iL_cl
Vt_cl = Ea_cl - Ra * ia_cl
P_med_cl = Vt_cl * ia_cl
P_ref_cl = np.array([escalon_ref(t) for t in t_cl])

# Métricas post-escalón
k_trans = (t_cl >= 3.0) & (t_cl <= 3.5)
k_ss = t_cl > 4.0

P_peak = np.max(P_med_cl[k_trans]) if np.any(k_trans) else np.max(P_med_cl[t_cl >= 3.0])
Mp = (P_peak - 175.0) / 175.0 * 100
P_ss = np.mean(P_med_cl[k_ss]) if np.any(k_ss) else P_med_cl[-1]
ess = abs(175.0 - P_ss) / 175.0 * 100

# Tiempo de establecimiento (2%)
tol = 0.02 * 175.0
t_settle = 5.0
for i in np.where(t_cl > 3.0)[0]:
    if np.all(np.abs(P_med_cl[i:] - 175.0) <= tol):
        t_settle = t_cl[i] - 3.0
        break

print(f"Mp:       {Mp:.2f}% (Tesis: 1.78%)")
print(f"ess:      {ess:.2f}% (Tesis: 0.00%)")
print(f"ts:       {t_settle:.3f} s (Tesis: 0.192 s)")
print(f"V_t ss:   {np.mean(Vt_cl[k_ss]):.1f} V (Tesis: 18.7 V)")
print(f"Ia ss:    {np.mean(ia_cl[k_ss]):.2f} A (Tesis: 3.48 A)")
print(f"wm min:   {np.min(wm_cl[k_trans])*60/(2*np.pi):.1f} RPM (Tesis: 1718.7)")
print(f"wm final: {wm_cl[-1]*60/(2*np.pi):.1f} RPM (Tesis: 1719.4)")
print(f"Te final: {Kt*ia_cl[-1]:.4f} Nm (Tesis: 0.635 Nm)")


print("\n" + "="*60)
print("SIMULACIÓN 3: PERFIL HOSPITALARIO")
print("="*60)

# Usar lazo cerrado para perfil
x0_h = [wm0, 0.0, 5.4, 36.0, 0.0, 0.0]

t_span = (0, 27.0)
t_eval = np.linspace(0, 27, 27001)

sol_h = solve_ivp(
    lambda t, x: modelo_lazo_cerrado(t, x, perfil_hospitalario),
    t_span, x0_h, t_eval=t_eval, rtol=1e-6, atol=1e-9
)

t_h = sol_h.t
wm_h = sol_h.y[0]
iL_h = sol_h.y[2]
vC_h = sol_h.y[3]

Ea_h = Kt * wm_h
ia_h = iL_h
Vt_h = Ea_h - Ra * ia_h
P_med_h = Vt_h * ia_h
P_ref_h = np.array([perfil_hospitalario(t) for t in t_h])

# KPIs
R = 1.0 - np.linalg.norm(P_ref_h - P_med_h) / np.linalg.norm(P_ref_h)
MAE = np.mean(np.abs(P_ref_h - P_med_h))
RMSE = np.sqrt(np.mean((P_ref_h - P_med_h)**2))
wm_rpm = wm_h * 60 / (2*np.pi)
Te_h = Kt * ia_h

print(f"R:       {R*100:.2f}% (Tesis: 99.90%)")
print(f"MAE:     {MAE:.4f} W (Tesis: 0.795)")
print(f"RMSE:    {RMSE:.4f} W (Tesis: 1.196)")
print(f"wm min/max: {np.min(wm_rpm):.1f}/{np.max(wm_rpm):.1f} RPM (Tesis: 1719/1759)")
print(f"Te max:  {np.max(Te_h):.4f} Nm (Tesis: 0.635)")
print(f"Ia max:  {np.max(ia_h):.2f} A (Tesis: 3.48)")


# ============================================================
# GRÁFICAS
# ============================================================

fig, axes = plt.subplots(4, 3, figsize=(18, 14))

# Fila 1: Potencia
ax = axes[0, 0]
ax.plot(t_ol, P_ref_ol, 'b-', label='P_ref', lw=1.5)
ax.plot(t_ol, P_med_ol, 'r--', label='P_med (LA)', lw=1.5)
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_ylabel('Potencia (W)')
ax.set_title('Lazo Abierto - Escalón 175W')
ax.legend()
ax.grid(True, alpha=0.3)

ax = axes[0, 1]
ax.plot(t_cl, P_ref_cl, 'b-', label='P_ref', lw=1.5)
ax.plot(t_cl, P_med_cl, 'g-', label='P_med (LC)', lw=1.5)
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_title('Lazo Cerrado - Escalón 175W')
ax.legend()
ax.grid(True, alpha=0.3)

ax = axes[0, 2]
ax.plot(t_h, P_ref_h, 'b-', label='P_ref', lw=1)
ax.plot(t_h, P_med_h, 'm-', label='P_med (LC)', lw=1)
ax.set_ylabel('Potencia (W)')
ax.set_title('Perfil Hospitalario (27s)')
ax.legend()
ax.grid(True, alpha=0.3)

# Fila 2: Duty (aproximado para lazo cerrado)
ax = axes[1, 0]
# Lazo abierto duty
D_ol = 0.5 + 0.002 * (P_ref_ol - P_BASE)
D_ol = np.clip(D_ol, 0.05, 0.95)
ax.plot(t_ol, D_ol, 'r-', lw=1.5)
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_ylabel('Duty')
ax.set_title('Duty - Lazo Abierto')
ax.grid(True, alpha=0.3)
ax.set_ylim(0, 1)

ax = axes[1, 1]
# Duty lazo cerrado (recalculado)
e_p = P_ref_cl - P_med_cl
xi_p_cum = np.cumsum(e_p) * (t_cl[1] - t_cl[0])
I_ref = Kpp * e_p + Kip * xi_p_cum
I_ref = np.clip(I_ref, 0, 20)
e_i = I_ref - iL_cl
xi_i_cum = np.cumsum(e_i) * (t_cl[1] - t_cl[0])
D_cl = Kpc * e_i + Kic * xi_i_cum
D_cl = np.clip(D_cl, 0.05, 0.95)
ax.plot(t_cl, D_cl, 'g-', lw=1.5)
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_title('Duty - Lazo Cerrado')
ax.grid(True, alpha=0.3)
ax.set_ylim(0, 1)

ax = axes[1, 2]
# Duty perfil hospitalario
e_p_h = P_ref_h - P_med_h
xi_p_h = np.cumsum(e_p_h) * (t_h[1] - t_h[0])
I_ref_h = Kpp * e_p_h + Kip * xi_p_h
I_ref_h = np.clip(I_ref_h, 0, 20)
e_i_h = I_ref_h - iL_h
xi_i_h = np.cumsum(e_i_h) * (t_h[1] - t_h[0])
D_h = Kpc * e_i_h + Kic * xi_i_h
D_h = np.clip(D_h, 0.05, 0.95)
ax.plot(t_h, D_h, 'm-', lw=1)
ax.set_ylabel('Duty')
ax.set_title('Duty - Perfil Hospitalario')
ax.grid(True, alpha=0.3)
ax.set_ylim(0, 1)

# Fila 3: Mecánica
ax = axes[2, 0]
ax.plot(t_ol, wm_ol * 60/(2*np.pi), 'b-', label='ωm')
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_ylabel('Velocidad (RPM)')
ax.set_title('Mecánica - Lazo Abierto')
ax.legend()
ax.grid(True, alpha=0.3)

ax = axes[2, 1]
ax.plot(t_cl, wm_cl * 60/(2*np.pi), 'b-', label='ωm')
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_title('Mecánica - Lazo Cerrado')
ax.legend()
ax.grid(True, alpha=0.3)

ax = axes[2, 2]
ax.plot(t_h, wm_rpm, 'b-', label='ωm')
ax.set_ylabel('Velocidad (RPM)')
ax.set_title('Mecánica - Hospital')
ax.legend()
ax.grid(True, alpha=0.3)

# Fila 4: Eléctrico PMDC
ax = axes[3, 0]
ax.plot(t_cl, Vt_cl, 'r-', label='V_t')
ax.plot(t_cl, Ea_cl, 'g-', label='Ea')
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_ylabel('Voltaje (V)')
ax.set_xlabel('Tiempo (s)')
ax.set_title('Eléctrico PMDC - Escalón LC')
ax.legend()
ax.grid(True, alpha=0.3)

ax = axes[3, 1]
ax.plot(t_cl, ia_cl, 'm-', label='Ia')
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_ylabel('Corriente (A)')
ax.set_xlabel('Tiempo (s)')
ax.set_title('Corriente Armadura - Escalón LC')
ax.legend()
ax.grid(True, alpha=0.3)

ax = axes[3, 2]
ax.plot(t_h, Vt_h, 'r-', label='V_t', lw=1)
ax.plot(t_h, Ea_h, 'g-', label='Ea', lw=1)
ax.set_ylabel('Voltaje (V)')
ax.set_xlabel('Tiempo (s)')
ax.set_title('Eléctrico PMDC - Hospital')
ax.legend()
ax.grid(True, alpha=0.3)

plt.tight_layout()
plt.savefig('/home/crysi/OneDrive/bloques_crysi/tesis_results_demo.png', dpi=150, bbox_inches='tight')
print(f"\nGráfica guardada en: /home/crysi/OneDrive/bloques_crysi/tesis_results_demo.png")
plt.show()


print("\n" + "="*60)
print("RESUMEN DE RESULTADOS vs TESIS")
print("="*60)
print("Lazo Abierto:")
print(f"  ess = {ess_ol:.1f}% (Tesis: 18.34%)")
print("Lazo Cerrado Escalón:")
print(f"  Mp = {Mp:.2f}% (Tesis: 1.78%)")
print(f"  ess = {ess:.2f}% (Tesis: 0.00%)")
print(f"  ts = {t_settle:.3f}s (Tesis: 0.192s)")
print("Perfil Hospitalario:")
print(f"  R = {R*100:.2f}% (Tesis: 99.90%)")
print(f"  MAE = {MAE:.3f}W (Tesis: 0.795)")
print(f"  RMSE = {RMSE:.3f}W (Tesis: 1.196)")
print("="*60)