"""
Ajuste de la curva del generador a partir de un CSV de caracterizacion.

Lee el CSV que genera 09_caracterizacion_generador.py, ajusta
    V = a*RPM + b        y        V = Ke*w   (por el origen)
y reporta Ke, Kv, R^2 y los residuos. Genera un CSV con los residuos y
un PNG con tres graficas.

Uso:
    python 10_ajuste_generador.py                 (usa el CSV mas reciente)
    python 10_ajuste_generador.py ruta\\al.csv
"""
import csv
import glob
import math
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

AQUI = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(AQUI, "resultados")


def buscar_csv():
    patrones = [os.path.join(RES, "caracterizacion_*.csv"),
                os.path.join(RES, "*.csv")]
    for pat in patrones:
        cand = []
        for p in glob.glob(pat):
            with open(p, "r", encoding="utf-8", errors="ignore") as f:
                cab = f.readline()
            if "voltaje_V" in cab:
                cand.append(p)
        if cand:
            return max(cand, key=os.path.getmtime)
    return None


def leer(ruta):
    filas = []
    with open(ruta, "r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            v = (r.get("voltaje_V") or "").strip()
            if not v:
                continue
            try:
                filas.append((float(r["punto"]), float(r["cuenta_pwm"]),
                              float(r["pwm_pct"]), float(r["rpm_media"]),
                              float(r["rpm_std"] or 0.0),
                              float(v.replace(",", "."))))
            except (KeyError, ValueError):
                continue
    return filas


def main():
    ruta = sys.argv[1] if len(sys.argv) > 1 else buscar_csv()
    if not ruta or not os.path.isfile(ruta):
        print("No encontre un CSV de caracterizacion con voltajes.")
        return 1
    filas = leer(ruta)
    if len(filas) < 3:
        print(f"{ruta}: solo {len(filas)} puntos con voltaje. Nada que ajustar.")
        return 1

    punto = np.array([f[0] for f in filas])
    pct = np.array([f[2] for f in filas])
    rpm = np.array([f[3] for f in filas])
    volt = np.array([f[5] for f in filas])
    w = rpm * 2.0 * math.pi / 60.0

    print(f"Archivo: {ruta}")
    print(f"n = {len(filas)} puntos   RPM {rpm.min():.0f}..{rpm.max():.0f}   "
          f"V {volt.min():.4f}..{volt.max():.4f}")

    a, b = np.polyfit(rpm, volt, 1)
    pred = a * rpm + b
    res = volt - pred
    ss_res = float(np.sum(res ** 2))
    ss_tot = float(np.sum((volt - volt.mean()) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    rmse = float(np.sqrt(np.mean(res ** 2)))
    ke = a * 60.0 / (2.0 * math.pi)

    print("\n--- V = a*RPM + b ---")
    print(f"  a = {a:.6e} V/RPM   ({a * 1e6:.3f} uV/RPM)")
    print(f"  b = {b * 1e3:+.3f} mV")
    print(f"  R^2 = {r2:.6f}   RMSE = {rmse * 1e3:.3f} mV   "
          f"max|res| = {np.max(np.abs(res)) * 1e3:.3f} mV")
    print(f"  Ke = {ke * 1e3:.4f} mV/(rad/s)   "
          f"Kv = {1.0 / ke:.1f} rad/s/V = {60.0 / (2 * math.pi * ke):.0f} RPM/V")
    print(f"  Kt (misma constante, motor) = {ke:.6f} N*m/A")

    a0 = float(np.sum(rpm * volt) / np.sum(rpm * rpm))
    r0 = volt - a0 * rpm
    r2_0 = 1.0 - float(np.sum(r0 ** 2)) / ss_tot if ss_tot > 0 else float("nan")
    ke0 = a0 * 60.0 / (2.0 * math.pi)
    print("\n--- Por el origen: V = Ke*w ---")
    print(f"  V = {a0:.6e} * RPM")
    print(f"  Ke = {ke0 * 1e3:.4f} mV/(rad/s)   "
          f"Kv = {60.0 / (2 * math.pi * ke0):.0f} RPM/V   R^2 = {r2_0:.6f}")

    print("\n--- Pendiente local por tramos ---")
    n = len(rpm)
    cortes = np.quantile(rpm, [0.0, 0.25, 0.5, 0.75, 1.0])
    for i in range(4):
        m = (rpm >= cortes[i]) & (rpm <= cortes[i + 1])
        if m.sum() >= 3:
            p = np.polyfit(rpm[m], volt[m], 1)
            print(f"  {rpm[m].min():5.0f}-{rpm[m].max():5.0f} RPM  "
                  f"n={int(m.sum()):2d}  Ke={p[0] * 60 / (2 * math.pi) * 1e3:6.3f}"
                  f" mV/(rad/s)")

    # Relacion entre el voltaje y la PWM en la zona alta
    alto = pct >= np.percentile(pct, 85)
    if alto.sum() >= 3:
        dv = volt[alto].max() - volt[alto].min()
        dr = rpm[alto].max() - rpm[alto].min()
        print(f"\nZona alta (PWM >= {np.percentile(pct, 85):.1f} %): "
              f"dRPM = {dr:.1f}  dV = {dv * 1e3:.1f} mV   "
              f"V/RPM = {(dv / dr) * 1e6 if dr else float('nan'):.1f} uV/RPM")

    base = os.path.splitext(os.path.basename(ruta))[0]
    out_csv = os.path.join(RES, f"ajuste_{base}.csv")
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["punto", "pwm_pct", "rpm", "voltaje_V", "v_ajuste_V",
                     "residuo_mV"])
        for k in range(len(filas)):
            wr.writerow([f"{punto[k]:.0f}", f"{pct[k]:.5f}", f"{rpm[k]:.3f}",
                         f"{volt[k]:.4f}", f"{pred[k]:.6f}",
                         f"{res[k] * 1e3:.3f}"])

    fig, ax = plt.subplots(1, 3, figsize=(15, 4.4))
    ax[0].plot(rpm, volt * 1e3, "o", ms=3.5, label="medido")
    xx = np.linspace(0, rpm.max() * 1.02, 120)
    ax[0].plot(xx, (a * xx + b) * 1e3, "-", lw=1,
               label=f"{a * 1e6:.2f} uV/RPM (R2={r2:.5f})")
    ax[0].plot(xx, a0 * xx * 1e3, "--", lw=1,
               label=f"Ke = {ke0 * 1e3:.3f} mV/(rad/s)")
    ax[0].set_xlabel("Velocidad (RPM)")
    ax[0].set_ylabel("Tension generada (mV)")
    ax[0].set_title("Generador en vacio: V vs velocidad")
    ax[0].grid(True)
    ax[0].legend(fontsize=8)

    ax[1].plot(rpm, res * 1e3, "o-", ms=3, lw=0.8)
    ax[1].axhline(0, color="k", lw=0.6)
    ax[1].set_xlabel("Velocidad (RPM)")
    ax[1].set_ylabel("Residuo (mV)")
    ax[1].set_title(f"Residuos (RMSE {rmse * 1e3:.3f} mV)")
    ax[1].grid(True)

    ax[2].plot(pct, volt * 1e3, "o-", ms=3.5)
    ax[2].set_xlabel("PWM (%)")
    ax[2].set_ylabel("Tension generada (mV)")
    ax[2].set_title("V vs PWM")
    ax[2].grid(True)
    plt.tight_layout()
    out_png = os.path.join(RES, f"ajuste_{base}.png")
    plt.savefig(out_png, dpi=140)
    plt.close(fig)

    print(f"\nCSV: {out_csv}\nPNG: {out_png}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
