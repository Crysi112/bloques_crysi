"""TCC Motor WEG W22 usando bloques_crysi.protecciones (ANSI/IEEE C37.2)."""

import math
import numpy as np
import matplotlib.pyplot as plt
from bloques_crysi.red import RedOpenDSS
from bloques_crysi import crear_proteccion

v_ll = 0.220
red = RedOpenDSS(nombre="Motor_Protection", v_slack_kv_ll=v_ll, f_hz=60.0)
backend = red.compilar()

bus_fuente = backend.dss.text("? Vsource.source.bus1").strip() or "sourcebus"

R1_src, X1_src = 0.0008543, 0.0042714
backend.dss.text(
    f"Edit Vsource.source basekv={v_ll} pu=1.0 "
    f"R1={R1_src} X1={X1_src} R0={R1_src} X0={X1_src}"
)

backend.dss.text(
    "New Linecode.CABLE_MTR nphases=3 units=km "
    "rmatrix=[2.56 | 0.0 2.56 | 0.0 0.0 2.56] "
    "xmatrix=[0.171 | 0.0 0.171 | 0.0 0.0 0.171]"
)

L_km = 0.0196
backend.dss.text(f"New Line.L_Motor bus1={bus_fuente} bus2=BusMotor length={L_km} phases=3 linecode=CABLE_MTR")

hp = 7.5
eff_motor = 0.917
pf_motor = 0.81
kw_motor = (hp * 0.746) / eff_motor
kvar_motor = kw_motor * math.tan(math.acos(pf_motor))
backend.dss.text(f"New Load.MotorLoad bus1=BusMotor phases=3 kv={v_ll} kw={kw_motor:.3f} kvar={kvar_motor:.3f} model=1")

backend.dss.text(f"Set VoltageBases=[{v_ll}]")
backend.dss.text("CalcVoltageBases")
backend.dss.text("Solve")

V_LN = (v_ll * 1000) / math.sqrt(3)
Z1_total = complex(R1_src, X1_src) + complex(2.56 * L_km, 0.171 * L_km)
Z0_total = complex(R1_src, X1_src) + complex(2.56 * L_km + 0, 0.171 * L_km + 0)

Icc3_motor = V_LN / abs(Z1_total)
Icc1_motor = (3 * V_LN) / abs(2 * Z1_total + Z0_total)

backend.dss.text("Solve mode=FaultStudy")
ruta_faultstudy = backend.dss.text("Export Faultstudy").strip()
icc3_opendss = icc1_opendss = None
try:
    import csv
    with open(ruta_faultstudy, newline="") as f:
        lector = csv.DictReader(f)
        lector.fieldnames = [c.strip() for c in lector.fieldnames]
        for fila in lector:
            fila = {k.strip(): v.strip() for k, v in fila.items()}
            if fila["Bus"].upper() == "BUSMOTOR":
                icc3_opendss = float(fila["3-Phase"])
                icc1_opendss = float(fila["1-Phase"])
                break
except Exception:
    pass

if icc3_opendss is not None:
    print(f"Icc3 manual:   {Icc3_motor:.1f} A")
    print(f"Icc3 OpenDSS:  {icc3_opendss:.1f} A  (dif. {(icc3_opendss - Icc3_motor)/Icc3_motor*100:+.2f}%)")


fla = 19.46
lra = 138.19

rele_51 = crear_proteccion("51P", "51_Feeder",
    I_pickup=fla * 1.25, dial_tds=3.0,
    tipo_curva="IEEE_EXTREMELY_INVERSE")

rele_50 = crear_proteccion("50P", "50_Instantaneo",
    I_pickup=lra * 1.7, t_retardo=0.01)

rele_86 = crear_proteccion("86", "Lockout_Master")
rele_52 = crear_proteccion("52", "CB_Motor", t_apertura_mecanica=0.04)

ct_prim, ct_sec = 75.0, 5.0
rtc = ct_prim / ct_sec
ct_clase_alf, ct_sn_va = 20.0, 15.0

rho_cu75, area_ct_mm2, long_ct_m = 0.0214, 5.26, 20.0
R_cable_ct = 2.0 * long_ct_m * rho_cu75 / area_ct_mm2
S_cable_ct = ct_sec**2 * R_cable_ct
S_rele_ct = 0.10
R_contactos = 0.05
S_contactos = ct_sec**2 * R_contactos
S_total_ct = S_cable_ct + S_rele_ct + S_contactos

n_req = Icc3_motor / ct_prim
Rct_est = 0.05
S_int_est = ct_sec**2 * Rct_est
alf_real = ct_clase_alf * (ct_sn_va + S_int_est) / (S_total_ct + S_int_est)
Rct_max = ((ct_clase_alf * ct_sn_va - n_req * S_total_ct) / (n_req - ct_clase_alf)) / ct_sec**2
Vs_req = (Icc3_motor / rtc) * (R_cable_ct + 0.004 + R_contactos + Rct_est)

fuse_std = 35.0
K = 250.0

i_51 = np.linspace(rele_51.I_pickup * 1.001, rele_50.I_pickup, 500)
t_51 = [rele_51.calcular_tiempo_trip(i) for i in i_51]

m_pickup50 = rele_50.I_pickup / rele_51.I_pickup
t_en_pickup50 = rele_51.calcular_tiempo_trip(rele_50.I_pickup)

i_fuse = np.linspace(fuse_std, Icc3_motor * 1.5, 500)
t_fuse = K * (fuse_std / i_fuse) ** 2

S_trafo = 500_000.0
I_fla_trafo = S_trafo / (math.sqrt(3) * v_ll * 1000)
Z_pu_trafo = 0.045
I_max_trafo = I_fla_trafo / Z_pu_trafo
K_trafo = 1250.0

i_pu_trafo = np.linspace(2.0, min(40.0, I_max_trafo / I_fla_trafo), 500)
i_trafo = i_pu_trafo * I_fla_trafo
t_trafo = K_trafo / i_pu_trafo**2

area_mm2 = 8.37
K_cable = 115.0
const_cable = (K_cable * area_mm2) ** 2
i_cable = np.linspace(rele_51.I_pickup, Icc3_motor * 2.0, 500)
t_cable = const_cable / (i_cable**2)

i_alf_real = alf_real * ct_prim
i_ad_sel = 110.0 * rtc
i_ct_therm = np.linspace(max(i_alf_real, rele_50.I_pickup), Icc3_motor * 2.0, 300)
t_ct_therm = (4500.0**2 * 1.0) / i_ct_therm**2

plt.figure(figsize=(10, 7))

plt.loglog(i_51, t_51, label='Curva 51 (EI, IEEE C37.112, TD=3)', color='blue', linewidth=2)
plt.vlines(x=rele_50.I_pickup, ymin=0.01, ymax=t_en_pickup50,
           color='red', linestyle='-', linewidth=2, label=f'Pickup 50 ({rele_50.I_pickup:.1f} A)')
plt.hlines(y=0.01, xmin=rele_50.I_pickup, xmax=Icc3_motor * 1.5, color='red', linestyle='-', linewidth=2)
plt.loglog(i_fuse, t_fuse, label=f'Fusible ({fuse_std:.0f} A)', color='green', linestyle='-.', linewidth=2)

plt.loglog(i_trafo, t_trafo,
           label='Curva Daño Trafo (Cat. I, C57.109, 2x-40x)', color='darkred', linestyle='-', linewidth=2)

plt.loglog(i_cable, t_cable, label='Daño Conductor (8 AWG, Cu/PVC)', color='magenta', linestyle=':', linewidth=2.5)

plt.loglog(i_ct_therm, t_ct_therm, label='Daño Térmico CT (Ith 4500A/1s)', color='teal', linestyle=':', linewidth=1.5)
plt.axvline(x=i_alf_real, color='teal', linestyle='--', linewidth=1.5, label=f'Límite lineal CT (ALF real {alf_real:.1f}, {i_alf_real:.0f} A)')
plt.axvline(x=i_ad_sel, color='gray', linestyle=':', linewidth=1.5, label=f'Saturación A/D SEL-710 ({i_ad_sel:.0f} A)')

plt.axvline(x=rele_51.I_pickup, color='orange', linestyle=':', label=f'Pickup 51 ({rele_51.I_pickup:.1f} A)')
plt.axvline(x=lra, color='purple', linestyle='--', label=f'LRA Arranque ({lra:.1f} A)')
plt.axvline(x=Icc1_motor, color='brown', linestyle='-.', linewidth=1.5, label=f'Icc1 Monofasico ({Icc1_motor:.1f} A)')
plt.axvline(x=Icc3_motor, color='black', linestyle='-.', linewidth=1.5, label=f'Icc3 Trifasico ({Icc3_motor:.1f} A)')

if icc3_opendss is not None:
    plt.axvline(x=icc3_opendss, color='black', linestyle=':', linewidth=1.2,
                label=f'Icc3 OpenDSS ({icc3_opendss:.1f} A)')

plt.xlabel('Corriente Primaria (A)', fontsize=11, fontweight='bold')
plt.ylabel('Tiempo de Disparo (s)', fontsize=11, fontweight='bold')
plt.title('Coordinacion TCC: Motor 7.5 HP Trifasico (220V) - WEG 00718ET3E213T-W22', fontsize=12, fontweight='bold')
plt.grid(True, which="both", ls="--", alpha=0.6)
plt.legend(loc='upper right', frameon=True, fontsize=9)

plt.xlim(10, 50000)
plt.ylim(0.005, 10000)
plt.tight_layout()
plt.show()