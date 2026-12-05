#!/usr/bin/env python3
"""
Mantiene el motor a un duty fijo y registra RPM y Vbus del INA226.

Sirve para comparar directamente con el osciloscopio:

    2*Vf = Vpp/2 - Vbus

donde Vpp es la tension de linea (punta entre dos fases del motor) y Vbus
es lo que mide el INA226 en el bus rectificado.

Uso:
    python 15_constante.py 85 180     # 85 %, 180 s
    python 15_constante.py 80 0       # 80 %, hasta Ctrl+C

Mientras corre, mide el Vpp entre dos fases y apunta el valor. Al final el
script da la media de Vbus y RPM de la segunda mitad del registro.
"""
import csv
import importlib.util
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
OUT = AQUI / "resultados"
OUT.mkdir(exist_ok=True)

# Reutiliza la sesion HIL de 14 (ya tiene signo_rpm y cerrar_hw)
_spec = importlib.util.spec_from_file_location(
    "v14", AQUI / "14_curva_fina_live.py")
v14 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v14)

COM = int(os.environ.get("HIL_COM", "9"))
DUTY = float(sys.argv[1]) if len(sys.argv) > 1 else 85.0
SEG = float(sys.argv[2]) if len(sys.argv) > 2 else 180.0
VALIM = float(os.environ.get("HIL_VALIM", "24.0"))


def main():
    print("=" * 66)
    print(f" Motor a duty fijo: {DUTY:.2f} %   ({VALIM:g} V)")
    print("=" * 66)
    print("  Mide con el osciloscopio el Vpp entre DOS FASES del motor.")
    print("  La caida de los dos diodos: 2*Vf = Vpp/2 - Vbus")
    print("  Deja el puente conectado y los 1000 uF en el bus.")
    print()

    ses = None
    filas = []
    try:
        ses = v14.SesionHIL(COM)
        if not ses.esperar_ina(7.0):
            print("ERROR: el INA226 no responde.")
            return 1

        # Arranque: subir hasta que gire
        c = v14.pct_a_cuenta(65.0)
        rpm = 0.0
        for _ in range(7):
            ses.poner_cuenta(c, 1)
            time.sleep(1.0)
            rpm = ses.rpm()
            if abs(rpm) > 40.0:
                ses.signo_rpm = 1.0 if rpm > 0 else -1.0
                break
            c += v14.PASO_GRUESO * 2
        else:
            print("No arranca; se cancela.")
            return 1
        print(f"  Arrancado a {v14.cuenta_a_pct(c):.2f} %  "
              f"RPM={ses.signo_rpm * rpm:.1f}")

        # Rampa hasta el duty objetivo (1 % cada 0.08 s)
        c_obj = v14.pct_a_cuenta(DUTY)
        paso = v14.PASO_GRUESO * 2
        while c != c_obj:
            c = min(c + paso, c_obj) if c < c_obj else max(c - paso, c_obj)
            ses.poner_cuenta(c, 1)
            time.sleep(0.08)
        print(f"  Estabilizando a {DUTY:.2f} %...")
        time.sleep(2.0)

        print()
        print("  **********************************************************")
        print("  *  MIDE AHORA: Vpp entre dos fases del motor            *")
        print("  *  El INA sigue registrando Vbus y RPM                   *")
        print("  **********************************************************")
        print()

        t0 = time.monotonic()
        ultimo = -1
        while True:
            t = time.monotonic() - t0
            if SEG > 0 and t >= SEG:
                break
            rpm = ses.signo_rpm * ses.rpm()
            v = ses.voltaje()
            if v > 0.001:
                filas.append((t, DUTY, rpm, v))
            if int(t) != ultimo:
                ultimo = int(t)
                if v > 0.001:
                    print(f"  t={t:6.1f} s   RPM={rpm:8.1f}   "
                          f"Vbus={v:7.4f} V", flush=True)
                else:
                    print(f"  t={t:6.1f} s   RPM={rpm:8.1f}   Vbus=---",
                          flush=True)
            time.sleep(0.1)

        if not filas:
            print("  Sin datos de Vbus (¿puente desconectado?).")
            return 2

        # Media de la segunda mitad (ya asentado)
        t_mitad = filas[-1][0] * 0.5
        sel = [f for f in filas if f[0] >= t_mitad]
        rpm_m = float(np.mean([f[2] for f in sel]))
        v_m = float(np.mean([f[3] for f in sel]))
        rpm_s = float(np.std([f[2] for f in sel]))
        v_s = float(np.std([f[3] for f in sel]))

        print()
        print(f"  RESULTADO: RPM={rpm_m:.1f} +/-{rpm_s:.1f}   "
              f"Vbus={v_m:.4f} +/-{v_s * 1e3:.1f} mV   n={len(sel)}")
        print(f"  Si el osciloscopio dio Vpp = ____ V:")
        print(f"      2*Vf = Vpp/2 - {v_m:.4f}")
        print(f"      Vf   = (Vpp/2 - {v_m:.4f}) / 2")
        print()
        print(f"  RPM/Vbus = {rpm_m / v_m:.1f} RPM/V" if v_m > 0 else "")

        sello = datetime.now().strftime("%Y%m%d_%H%M%S")
        ruta = OUT / f"constante_{VALIM:g}V_{sello}.csv"
        with open(ruta, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["t_s", "pwm_pct", "rpm", "vbus_V"])
            w.writerows(filas)
        print(f"  CSV: {ruta}")
        return 0

    except KeyboardInterrupt:
        print("\nInterrumpido por el usuario.")
        return 1
    finally:
        if ses is not None:
            print("Parando motor...")
            try:
                ses.poner_cuenta(0, 1)
                t0 = time.monotonic()
                while time.monotonic() - t0 < 5.0:
                    if abs(ses.rpm()) < 20.0:
                        break
                    time.sleep(0.1)
                time.sleep(0.3)
            except Exception:
                pass
            print("Cerrando puerto...")
            ses.cerrar()
            print("Listo.")


if __name__ == "__main__":
    sys.exit(main())
