#!/usr/bin/env python3
"""Diagnostico corto: motor parado o encoder/RPM sin leer.

Comanda varios duty y muestra angulo, RPM y Vbus. Si el angulo cambia pero
la RPM se queda en 0, el problema es el encoder o el calculo de RPM. Si no
cambia nada, el motor no recibe potencia.
"""
import importlib.util
import os
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "v14", AQUI / "14_curva_fina_live.py")
v14 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v14)

COM = int(os.environ.get("HIL_COM", "9"))


def main():
    print(f"Diagnostico motor en COM{COM}")
    ses = None
    try:
        ses = v14.SesionHIL(COM)
        if not ses.esperar_ina(7.0):
            print("ERROR: el INA226 no responde.")
            return 1
        print("INA226 responde.")

        for pct in (0.0, 60.0, 70.0, 80.0, 90.0):
            c = v14.pct_a_cuenta(pct)
            d, m = v14.duty_para_cuenta(c)
            ses.poner_cuenta(c, 1)
            print(f"\nPWM {pct:5.1f}%  cuenta={c:4d}  duty={d:.4f}  "
                  f"mag={m}")
            angs, rpms, vs = [], [], []
            t0 = time.monotonic()
            while time.monotonic() - t0 < 3.0:
                angs.append(ses.angulo())
                rpms.append(ses.rpm())
                vs.append(ses.voltaje())
                if ses._error is not None:
                    print("ERROR en el hilo HIL:", ses._error)
                    return 1
                time.sleep(0.1)
            print(f"  angulo: {min(angs):7.1f} .. {max(angs):7.1f} deg   "
                  f"(ultimo {angs[-1]:7.1f})")
            print(f"  RPM   : {min(rpms):7.1f} .. {max(rpms):7.1f}      "
                  f"(ultimo {rpms[-1]:7.1f})")
            print(f"  Vbus  : {min(vs):7.3f} .. {max(vs):7.3f} V")
        return 0
    finally:
        if ses is not None:
            print("\nParando motor...")
            ses.poner_cuenta(0, 1)
            time.sleep(1.0)
            ses.cerrar()
            print("Listo.")


if __name__ == "__main__":
    raise SystemExit(main())
