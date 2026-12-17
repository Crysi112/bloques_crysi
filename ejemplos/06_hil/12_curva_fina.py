"""
Curva fina Vbus-RPM del generador trifasico rectificado.

Mejora sobre 09_caracterizacion_generador.py:

- Barrido de SUBIDA con paso fino (24 cuentas = 0.25 %) para resolver
  bien la zona lineal y la saturacion.
- Barrido de BAJADA (48 cuentas = 0.5 %): una vez girando, el motor se
  mantiene por debajo del umbral de arranque, asi que se pueden medir
  puntos de RPM baja que no se alcanzan arrancando desde parado. Eso
  define el codo del puente rectificador (Vbus ~ 0 hasta que el EMF
  supera ~2 caidas de diodo).
- Repite la medida de cada punto (RPM y Vbus) y guarda media y desvio.

Reutiliza la sesion HIL de 09 (misma clase SesionHIL), para no tener dos
copias de la logica del modelo.

Uso:
    python 12_curva_fina.py

Variables de entorno:
    HIL_COM=7
    HIL_PASO_FINO=24        paso de subida en cuentas (24 = 0.25 %)
    HIL_PASO_GRUESO=48      paso de bajada en cuentas (48 = 0.5 %)
    HIL_BAJADA_MIN=45       PWM minimo de la bajada (%); se corta antes si
                            el motor se para
    HIL_SETTLE=0.8          asentamiento por punto [s]
    HIL_RAMP_START=60       inicio de la rampa de busqueda [%]
    HIL_RAMP_END=80         fin de la rampa de busqueda [%]
    HIL_RAMP_RATE=1.0       velocidad de la rampa [%/s]
    HIL_VALIM=24            tension de alimentacion del motor [V] (solo
                            etiqueta los resultados y los titulos)
"""
import csv
import importlib.util
import os
import pathlib
import sys
import time
from datetime import datetime

import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

_AQUI = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "carac09", _AQUI / "09_caracterizacion_generador.py")
c09 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(c09)

PWM_COUNTS = c09.PWM_COUNTS
pct_a_cuenta = c09.pct_a_cuenta
cuenta_a_pct = c09.cuenta_a_pct

COM = int(os.environ.get("HIL_COM", "7"))
PASO_FINO = max(1, int(os.environ.get("HIL_PASO_FINO", "24")))
PASO_GRUESO = max(1, int(os.environ.get("HIL_PASO_GRUESO", "48")))
BAJADA_MIN = float(os.environ.get("HIL_BAJADA_MIN", "45.0"))
SETTLE = float(os.environ.get("HIL_SETTLE", "0.8"))
RAMP_START = float(os.environ.get("HIL_RAMP_START", "60.0"))
RAMP_END = float(os.environ.get("HIL_RAMP_END", "80.0"))
RAMP_RATE = float(os.environ.get("HIL_RAMP_RATE", "1.0"))
VALIM = float(os.environ.get("HIL_VALIM", "24.0"))

OUT_DIR = _AQUI / "resultados"
OUT_DIR.mkdir(exist_ok=True)


def medir_punto(ses, cuenta, settle):
    ses.poner_cuenta(cuenta, 1)
    time.sleep(settle)
    rpm, rpm_std = ses.medir_rpm(0.50)
    v, v_std = ses.medir_voltaje(0.60)
    return rpm, rpm_std, v, v_std


def pwm_inicio_bajada(filas, fraccion=0.985, defecto=95.0):
    """PWM por debajo del codo de saturacion de la subida."""
    sub = [f for f in filas if f[0] == "subida" and f[3] > 100.0]
    if len(sub) < 8:
        return defecto
    rpm_max = max(f[3] for f in sub)
    for f in reversed(sub):
        if f[3] < fraccion * rpm_max:
            return f[2]
    return defecto


def barrido(ses, cuentas, pasada, settle, filas, vivo=None, vivo_fh=None):
    total = len(cuentas)
    for k, c in enumerate(cuentas, 1):
        if ses._error is not None:
            raise RuntimeError(ses._error)
        rpm, rpm_std, v, v_std = medir_punto(ses, c, settle)
        fila = (pasada, c, cuenta_a_pct(c), rpm, rpm_std, v, v_std)
        filas.append(fila)
        if vivo is not None:
            vivo.writerow(fila)
            if vivo_fh is not None:
                vivo_fh.flush()
        ratio = f"{v / rpm * 1e3:7.3f}" if abs(rpm) > 20.0 else "      -"
        print(f"  {pasada:5s} {k:3d}/{total:<3d} PWM={cuenta_a_pct(c):7.3f}% "
              f"cuenta={c:4d}  RPM={rpm:8.2f} +/-{rpm_std:5.1f}  "
              f"V={v:7.4f} +/-{v_std * 1e3:4.1f}mV  mV/RPM={ratio}",
              flush=True)
        # Si en la bajada el motor se para, no tiene sentido seguir bajando
        if pasada == "bajada" and abs(rpm) < 30.0:
            print("  motor detenido: fin de la bajada.")
            return False
    return True


def ajuste(filas, pasada=None, rpm_min=0.0, etiqueta=""):
    sel = [f for f in filas if pasada is None or f[0] == pasada]
    r = np.array([f[3] for f in sel], dtype=float)
    v = np.array([f[5] for f in sel], dtype=float)
    ok = r >= rpm_min
    if int(ok.sum()) < 3 or np.ptp(r[ok]) < 1.0:
        return None
    a, b = np.polyfit(r[ok], v[ok], 1)
    res = v[ok] - (a * r[ok] + b)
    st = float(np.sum((v[ok] - v[ok].mean()) ** 2))
    r2 = 1.0 - float(np.sum(res ** 2)) / st if st > 0 else float("nan")
    ke = a * 60.0 / (2.0 * np.pi)
    print(f"  {etiqueta:26s} a={a * 1e3:8.4f} mV/RPM  b={b:+8.4f} V  "
          f"Ke={ke * 1e3:7.4f} mV/(rad/s)  R2={r2:.6f}  "
          f"res_max={np.abs(res).max() * 1e3:5.2f} mV  n={int(ok.sum())}")
    return a, b, r2, int(ok.sum())


def main():
    print("=" * 68)
    print(" Curva fina Vbus-RPM (subida 0.25 % + bajada 0.5 %)")
    print("=" * 68)
    print(f"COM{COM}  paso fino={PASO_FINO} ({cuenta_a_pct(PASO_FINO):.4f}%)  "
          f"paso grueso={PASO_GRUESO} ({cuenta_a_pct(PASO_GRUESO):.4f}%)")
    print(f"Alimentacion del motor de arrastre: {VALIM:g} V")
    print("El motor va a girar. Sujeta bien el conjunto.\n")

    ses = None
    filas = []
    vivo_fh = open(OUT_DIR / "curva_fina_live.csv", "w", newline="",
                   encoding="utf-8")
    vivo = csv.writer(vivo_fh)
    vivo.writerow(["pasada", "cuenta_pwm", "pwm_pct", "rpm_media",
                   "rpm_std", "voltaje_V", "voltaje_std"])
    vivo_fh.flush()
    print(f"  Datos en vivo: {OUT_DIR / 'curva_fina_live.csv'}")
    print("  (para verlos: python 13_ver_vivo.py)\n")
    try:
        ses = c09.SesionHIL(COM)
        if ses.esperar_ina(7.0):
            print("  INA226 OK: tension del puente automatica.")
        else:
            print("  ERROR: el INA226 no responde; no puedo medir Vbus.")
            return 1

        c_arranque = c09.buscar_arranque(ses, 1, RAMP_START, RAMP_END,
                                         RAMP_RATE)
        if c_arranque is None:
            print("No se detecto arranque; se cancela.")
            return 1
        c_inicio = c09.asegurar_giro(ses, 1, c_arranque + PASO_GRUESO)

        subida = list(range(c_inicio, PWM_COUNTS + 1, PASO_FINO))
        if subida[-1] != PWM_COUNTS:
            subida.append(PWM_COUNTS)
        print(f"\nSUBIDA: {len(subida)} puntos, "
              f"{cuenta_a_pct(subida[0]):.2f}% -> 100%")
        barrido(ses, subida, "subida", SETTLE, filas, vivo, vivo_fh)

        pwm_ini = pwm_inicio_bajada(filas)
        c_max = pct_a_cuenta(pwm_ini)
        c_min = pct_a_cuenta(BAJADA_MIN)
        if c_min >= c_max:
            c_min = 0
        bajada = list(range(c_max, c_min - 1, -PASO_GRUESO))
        print(f"\nBAJADA: {len(bajada)} puntos como maximo, "
              f"{cuenta_a_pct(c_max):.2f}% -> {cuenta_a_pct(c_min):.1f}% "
              f"(se corta cuando el motor se pare)")
        barrido(ses, bajada, "bajada", SETTLE, filas, vivo, vivo_fh)

        ses.poner_cuenta(0, 1)

        print("\nAjustes V = a*RPM + b")
        print("-" * 68)
        ajuste(filas, "subida", 0.0, "subida, todo")
        ajuste(filas, "subida", 800.0, "subida, RPM>=800")
        ajuste(filas, "bajada", 0.0, "bajada, todo")
        ajuste(filas, "bajada", 500.0, "bajada, RPM>=500")
        ajuste(filas, None, 0.0, "todo junto")
        ajuste(filas, None, 800.0, "todo, RPM>=800")

        sello = datetime.now().strftime("%Y%m%d_%H%M%S")
        etiqueta = f"_{VALIM:g}V" if VALIM > 0 else ""
        csv_path = OUT_DIR / f"curva_fina{etiqueta}_{sello}.csv"
        with open(csv_path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["pasada", "cuenta_pwm", "pwm_pct", "rpm_media",
                        "rpm_std", "voltaje_V", "voltaje_std"])
            w.writerows(filas)
        print(f"\nCSV: {csv_path}")

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 5.0))
        for pasada, color, marca in (("subida", "tab:blue", "o"),
                                     ("bajada", "tab:red", "s")):
            sel = [f for f in filas if f[0] == pasada]
            if not sel:
                continue
            r = [f[3] for f in sel]
            v = [f[5] for f in sel]
            ax1.plot(r, v, marca + "-", color=color, ms=3, lw=0.9,
                     label=pasada)
            ax2.plot([f[2] for f in sel], v, marca + "-", color=color, ms=3,
                     lw=0.9, label=pasada)
        ax1.set_xlabel("RPM")
        ax1.set_ylabel("Vbus (V)")
        ax1.set_title(f"Vbus vs RPM   ({VALIM:g} V)")
        ax1.grid(alpha=0.3)
        ax1.legend()
        ax2.set_xlabel("PWM (%)")
        ax2.set_ylabel("Vbus (V)")
        ax2.set_title(f"Vbus vs PWM   ({VALIM:g} V)")
        ax2.grid(alpha=0.3)
        ax2.legend()
        fig.tight_layout()
        png_path = OUT_DIR / f"curva_fina{etiqueta}_{sello}.png"
        fig.savefig(png_path, dpi=120)
        plt.close(fig)
        print(f"PNG: {png_path}")
        return 0
    except KeyboardInterrupt:
        print("\nInterrumpido: guardando lo medido...")
        if filas:
            sello = datetime.now().strftime("%Y%m%d_%H%M%S")
            ruta = OUT_DIR / f"curva_fina_parcial_{sello}.csv"
            with open(ruta, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["pasada", "cuenta_pwm", "pwm_pct", "rpm_media",
                            "rpm_std", "voltaje_V", "voltaje_std"])
                w.writerows(filas)
            print(f"CSV parcial: {ruta}")
            ajuste(filas, None, 0.0, "parcial")
        return 1
    finally:
        try:
            vivo_fh.close()
        except Exception:
            pass
        if ses is not None:
            print("Deteniendo motor y cerrando puerto...")
            ses.cerrar()
        print("Listo.")


if __name__ == "__main__":
    sys.exit(main())
