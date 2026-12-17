#!/usr/bin/env python3
"""
Demostración simplificada de resultados de la tesis MIJA-CD
Integración por pasos fijos (Euler) para velocidad
"""

import numpy as np
import matplotlib.pyplot as plt

# ============================================================
# PARÁMETROS DE LA TESIS
# ============================================================

Kt = 0.1098         # Nm/A
Ra = 0.295          # Ω
La = 0.000436       # H
J_eq = 0.0044       # kg·m²
Bm_eq = 0.0014      # N·m·s/rad
L_boost = 0.0015    # H
C_boost = 0.00047   # F
R_bat = 0.018       # Ω
ws = 188.5          # rad/s (1800 RPM)

# Control (Tabla 4.4)
tau_c = 0.003
tau_p = 0.06
Kdc = 46.45

Kpc = La/tau_c      # 0.145
Kic = Ra/tau_c      # 98.33
Kpp = tau_c/(Kdc*tau_p)  # 0.0010
Kip = 1/(Kdc*tau_p)      # 0.3588

P_BASE = 98.0

# Simulación
dt = 1e-4
t_final = 5.0
n_steps = int(t_final / dt)
t = np.linspace(0, t_final, n_steps+1)

# Referencia escalón
P_ref = np.where(t < 3.0, P_BASE, 175.0)

# ============================================================
# LAZO ABIERTO (Euler forward)
# ============================================================

wm_ol = np.zeros(n_steps+1)
iL_ol = np.zeros(n_steps+1)
vC_ol = np.zeros(n_steps+1)
wm_ol[0] = 187.0
iL_ol[0] = 5.4
vC_ol[0] = 36.0

for k in range(n_steps):
    Ea = Kt * wm_ol[k]
    ia = iL_ol[k]
    Vt = Ea - Ra * ia
    
    # Duty lazo abierto
    D = 0.5 + 0.002 * (P_ref[k] - P_BASE)
    D = np.clip(D, 0.05, 0.95)
    
    # MIJA torque (simplificado)
    s = (ws - wm_ol[k]) / ws
    T_mija = 1.0 * s / 0.05
    T_mija = np.clip(T_mija, 0, 2.0)
    
    T_pmdc = Kt * ia
    dwm = (T_mija - T_pmdc - Bm_eq * wm_ol[k]) / J_eq
    
    # Boost
    diL = (Vt - (1-D)*vC_ol[k]) / L_boost
    dvC = ((1-D)*iL_ol[k] - vC_ol[k]/R_bat) / C_boost
    
    wm_ol[k+1] = wm_ol[k] + dwm * dt
    iL_ol[k+1] = iL_ol[k] + diL * dt
    vC_ol[k+1] = vC_ol[k] + dvC * dt

P_med_ol = (Kt * wm_ol - Ra * iL_ol) * iL_ol

# Estado estable
k_ss = t > 4.0
ess_ol = abs(np.mean(P_ref[k_ss]) - np.mean(P_med_ol[k_ss])) / np.mean(P_ref[k_ss]) * 100

print(f"Lazo abierto ess: {ess_ol:.1f}% (Tesis: 18.34%)")
print(f"wm final: {wm_ol[-1]*60/(2*np.pi):.0f} RPM")


# ============================================================
# LAZO CERRADO (Euler forward)
# ============================================================

wm_cl = np.zeros(n_steps+1)
iL_cl = np.zeros(n_steps+1)
vC_cl = np.zeros(n_steps+1)
xi_p = np.zeros(n_steps+1)
xi_i = np.zeros(n_steps+1)

wm_cl[0] = 187.0
iL_cl[0] = 5.4
vC_cl[0] = 36.0

for k in range(n_steps):
    Ea = Kt * wm_cl[k]
    ia = iL_cl[k]
    Vt = Ea - Ra * ia
    P_med = Vt * ia
    
    # Lazo externo
    e_p = P_ref[k] - P_med
    xi_p[k+1] = xi_p[k] + e_p * dt
    I_ref = Kpp * e_p + Kip * xi_p[k+1]
    I_ref = np.clip(I_ref, 0, 20)
    
    # Lazo interno
    e_i = I_ref - ia
    xi_i[k+1] = xi_i[k] + e_i * dt
    D = Kpc * e_i + Kic * xi_i[k+1]
    D = np.clip(D, 0.05, 0.95)
    
    # MIJA torque
    s = (ws - wm_cl[k]) / ws
    T_mija = 1.0 * s / 0.05
    T_mija = np.clip(T_mija, 0, 2.0)
    
    T_pmdc = Kt * ia
    dwm = (T_mija - T_pmdc - Bm_eq * wm_cl[k]) / J_eq
    
    # Boost
    diL = (Vt - (1-D)*vC_cl[k]) / L_boost
    dvC = ((1-D)*iL_cl[k] - vC_cl[k]/R_bat) / C_boost
    
    wm_cl[k+1] = wm_cl[k] + dwm * dt
    iL_cl[k+1] = iL_cl[k] + diL * dt
    vC_cl[k+1] = vC_cl[k] + dvC * dt

Ea_cl = Kt * wm_cl
ia_cl = iL_cl
Vt_cl = Ea_cl - Ra * ia_cl
P_med_cl = Vt_cl * ia_cl

# Métricas
k_trans = (t >= 3.0) & (t <= 3.5)
k_ss = t > 4.0

P_peak = np.max(P_med_cl[k_trans]) if np.any(k_trans) else np.max(P_med_cl[t >= 3.0])
Mp = (P_peak - 175.0) / 175.0 * 100
P_ss = np.mean(P_med_cl[k_ss]) if np.any(k_ss) else P_med_cl[-1]
ess = abs(175.0 - P_ss) / 175.0 * 100

tol = 0.02 * 175.0
t_settle = 5.0
for i in np.where(t > 3.0)[0]:
    if np.all(np.abs(P_med_cl[i:] - 175.0) <= tol):
        t_settle = t[i] - 3.0
        break

print(f"\nLazo cerrado:")
print(f"  Mp: {Mp:.2f}% (Tesis: 1.78%)")
print(f"  ess: {ess:.2f}% (Tesis: 0.00%)")
print(f"  ts: {t_settle:.3f}s (Tesis: 0.192s)")
print(f"  V_t ss: {np.mean(Vt_cl[k_ss]):.1f}V (Tesis: 18.7V)")
print(f"  Ia ss: {np.mean(ia_cl[k_ss]):.2f}A (Tesis: 3.48A)")
print(f"  wm min: {np.min(wm_cl[k_trans])*60/(2*np.pi):.1f}RPM (Tesis: 1718.7)")
print(f"  wm final: {wm_cl[-1]*60/(2*np.pi):.1f}RPM (Tesis: 1719.4)")


# ============================================================
# PERFIL HOSPITALARIO (simplificado, dt=2e-4)
# ============================================================

dt_h = 2e-4
t_final_h = 27.0
n_h = int(t_final_h / dt_h)
t_h = np.linspace(0, t_final_h, n_h+1)

# Perfil simplificado
P_ref_h = np.zeros(n_h+1)
for i, ti in enumerate(t_h):
    if ti < 2.0:
        P_ref_h[i] = 0
    elif ti < 5.0:
        P_ref_h[i] = 50 + 25*(ti-2)
    elif ti < 10.0:
        P_ref_h[i] = 125 - 5*(ti-5)
    elif ti < 15.0:
        P_ref_h[i] = 100 + 20*np.sin((ti-10)*2)
    elif ti < 20.0:
        P_ref_h[i] = 150 - 10*(ti-15)
    else:
        P_ref_h[i] = 100

# Escalar a 175W max
P_ref_h = P_ref_h / np.max(P_ref_h) * 175.0

# Simulación lazo cerrado
wm_h = np.zeros(n_h+1)
iL_h = np.zeros(n_h+1)
vC_h = np.zeros(n_h+1)
xi_p_h = np.zeros(n_h+1)
xi_i_h = np.zeros(n_h+1)

wm_h[0] = 187.0
iL_h[0] = 5.4
vC_h[0] = 36.0

for k in range(n_h):
    Ea = Kt * wm_h[k]
    ia = iL_h[k]
    Vt = Ea - Ra * ia
    P_med = Vt * ia
    
    e_p = P_ref_h[k] - P_med
    xi_p_h[k+1] = xi_p_h[k] + e_p * dt_h
    I_ref = Kpp * e_p + Kip * xi_p_h[k+1]
    I_ref = np.clip(I_ref, 0, 20)
    
    e_i = I_ref - ia
    xi_i_h[k+1] = xi_i_h[k] + e_i * dt_h
    D = Kpc * e_i + Kic * xi_i_h[k+1]
    D = np.clip(D, 0.05, 0.95)
    
    s = (ws - wm_h[k]) / ws
    T_mija = 1.0 * s / 0.05
    T_mija = np.clip(T_mija, 0, 2.0)
    T_pmdc = Kt * ia
    dwm = (T_mija - T_pmdc - Bm_eq * wm_h[k]) / J_eq
    
    diL = (Vt - (1-D)*vC_h[k]) / L_boost
    dvC = ((1-D)*iL_h[k] - vC_h[k]/R_bat) / C_boost
    
    wm_h[k+1] = wm_h[k] + dwm * dt_h
    iL_h[k+1] = iL_h[k] + diL * dt_h
    vC_h[k+1] = vC_h[k] + dvC * dt_h

Ea_h = Kt * wm_h
ia_h = iL_h
Vt_h = Ea_h - Ra * ia_h
P_med_h = Vt_h * ia_h

# KPIs
R = 1.0 - np.linalg.norm(P_ref_h - P_med_h) / np.linalg.norm(P_ref_h)
MAE = np.mean(np.abs(P_ref_h - P_med_h))
RMSE = np.sqrt(np.mean((P_ref_h - P_med_h)**2))
wm_rpm = wm_h * 60 / (2*np.pi)
Te_h = Kt * ia_h

print(f"\nPerfil hospitalario:")
print(f"  R: {R*100:.2f}% (Tesis: 99.90%)")
print(f"  MAE: {MAE:.2f}W (Tesis: 0.795)")
print(f"  RMSE: {RMSE:.2f}W (Tesis: 1.196)")
print(f"  wm: {np.min(wm_rpm):.1f}-{np.max(wm_rpm):.1f} RPM (Tesis: 1719/1759)")
print(f"  Te_max: {np.max(Te_h):.4f} Nm (Tesis: 0.635)")
print(f"  Ia_max: {np.max(ia_h):.2f} A (Tesis: 3.48)")


# ============================================================
# GRÁFICAS
# ============================================================

fig, axes = plt.subplots(4, 3, figsize=(18, 14))

# Fila 1: Potencia
ax = axes[0, 0]
ax.plot(t, P_ref, 'b-', label='P_ref', lw=1.5)
ax.plot(t, P_med_ol, 'r--', label='P_med (LA)', lw=1.5)
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_ylabel('Potencia (W)')
ax.set_title('Lazo Abierto - Escalón 175W')
ax.legend()
ax.grid(True, alpha=0.3)

ax = axes[0, 1]
ax.plot(t, P_ref, 'b-', label='P_ref', lw=1.5)
ax.plot(t, P_med_cl, 'g-', label='P_med (LC)', lw=1.5)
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

# Fila 2: Duty
ax = axes[1, 0]
D_ol = 0.5 + 0.002 * (P_ref - P_BASE)
D_ol = np.clip(D_ol, 0.05, 0.95)
ax.plot(t, D_ol, 'r-', lw=1.5)
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_ylabel('Duty')
ax.set_title('Duty - Lazo Abierto')
ax.grid(True, alpha=0.3)
ax.set_ylim(0, 1)

ax = axes[1, 1]
e_p = P_ref - P_med_cl
xi_p_cum = np.cumsum(e_p) * dt
I_ref = Kpp * e_p + Kip * xi_p_cum
I_ref = np.clip(I_ref, 0, 20)
e_i = I_ref - iL_cl
xi_i_cum = np.cumsum(e_i) * dt
D_cl = Kpc * e_i + Kic * xi_i_cum
D_cl = np.clip(D_cl, 0.05, 0.95)
ax.plot(t, D_cl, 'g-', lw=1.5)
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_title('Duty - Lazo Cerrado')
ax.grid(True, alpha=0.3)
ax.set_ylim(0, 1)

ax = axes[1, 2]
e_p_h = P_ref_h - P_med_h
xi_p_h = np.cumsum(e_p_h) * dt_h
I_ref_h = Kpp * e_p_h + Kip * xi_p_h
I_ref_h = np.clip(I_ref_h, 0, 20)
e_i_h = I_ref_h - iL_h
xi_i_h = np.cumsum(e_i_h) * dt_h
D_h = Kpc * e_i_h + Kic * xi_i_h
D_h = np.clip(D_h, 0.05, 0.95)
ax.plot(t_h, D_h, 'm-', lw=1)
ax.set_ylabel('Duty')
ax.set_title('Duty - Hospital')
ax.grid(True, alpha=0.3)
ax.set_ylim(0, 1)

# Fila 3: Mecánica
ax = axes[2, 0]
ax.plot(t, wm_ol * 60/(2*np.pi), 'b-', label='ωm')
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_ylabel('Velocidad (RPM)')
ax.set_title('Mecánica - Lazo Abierto')
ax.legend()
ax.grid(True, alpha=0.3)

ax = axes[2, 1]
ax.plot(t, wm_cl * 60/(2*np.pi), 'b-', label='ωm')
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

# Fila 4: Eléctrico
ax = axes[3, 0]
ax.plot(t, Vt_cl, 'r-', label='V_t')
ax.plot(t, Ea_cl, 'g-', label='Ea')
ax.axvline(3.0, color='k', ls=':', alpha=0.5)
ax.set_ylabel('Voltaje (V)')
ax.set_xlabel('Tiempo (s)')
ax.set_title('Eléctrico PMDC - Escalón LC')
ax.legend()
ax.grid(True, alpha=0.3)

ax = axes[3, 1]
ax.plot(t, ia_cl, 'm-', label='Ia')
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
plt.savefig('/home/crysi/OneDrive/bloques_crysi/tesis_results_simple.png', dpi=150, bbox_inches='tight')
print(f"\nGráfica guardada en: /home/crysi/OneDrive/bloques_crysi/tesis_results_simple.png")
plt.show()


print("\n" + "="*60)
print("RESUMEN vs TESIS")
print("="*60)
print(f"Lazo Abierto ess: {ess_ol:.1f}% (Tesis: 18.34%)")
print(f"Lazo Cerrado Mp: {Mp:.2f}% (Tesis: 1.78%)")
print(f"Lazo Cerrado ess: {ess:.2f}% (Tesis: 0.00%)")
print(f"Lazo Cerrado ts: {t_settle:.3f}s (Tesis: 0.192s)")
print(f"Perfil R: {R*100:.2f}% (Tesis: 99.90%)")
print(f"Perfil MAE: {MAE:.2f}W (Tesis: 0.795)")
print(f"Perfil RMSE: {RMSE:.2f}W (Tesis: 1.196)")
print("="*60)