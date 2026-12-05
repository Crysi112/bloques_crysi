"""
Visor EN VIVO por navegador (sin Tk) de las medidas del generador.

Lee un CSV que va creciendo (o un log de consola) y lo publica en el
panel web: http://127.0.0.1:8765 . Se actualiza 5 veces por segundo y
detecta solo el tipo de fichero por su cabecera:

  1) Barrido Vbus-RPM (09, 12, 14):
       pasada,cuenta_pwm,pwm_pct,rpm_media,rpm_std,voltaje_V,voltaje_std
     Dibuja Vbus vs RPM (con ajuste V = a*RPM + b) y Vbus vs PWM.

  2) Curva de carga (11):
       R_ohm,V,I_A,P_W,RPM
     Dibuja la recta de carga V vs I (con V = Voc - Rint*I) y P vs R.

Uso:
    python 13_ver_vivo.py                     # ultimo CSV en vivo
    python 13_ver_vivo.py ruta.csv
    python 13_ver_vivo.py ruta.log --log
    python 13_ver_vivo.py --log               # pide la ruta por consola

Ctrl+C para parar.
"""
import os
import re
import sys
import time
from pathlib import Path

import numpy as np

from panel_vivo import PanelVivo

AQUI = Path(__file__).resolve().parent
RESULTADOS = AQUI / "resultados"
PUERTO = int(os.environ.get("HIL_PANEL_PORT", "8765"))
ABRIR = os.environ.get("HIL_PANEL_ABRIR", "1") != "0"

RX_LOG = re.compile(
    r"^\s*(subida|bajada)\s+(\d+)/(\d+)\s+"
    r"PWM=\s*([\d.]+)%\s+cuenta=\s*(\d+)\s+"
    r"RPM=\s*(-?[\d.]+)\s+\+/-\s*([\d.]+)\s+"
    r"V=\s*([\d.]+)\s+\+/-\s*([\d.]+)mV")

VIVOS = ("curva_fina_live*.csv", "carga_generador_live*.csv")


# ----------------------------------------------------------------------
# Lectores
# ----------------------------------------------------------------------
def leer_csv(ruta):
    """Barrido Vbus-RPM."""
    filas = []
    with open(ruta, "r", encoding="utf-8", errors="replace", newline="") as fh:
        for linea in fh:
            partes = linea.strip().split(",")
            if len(partes) != 7 or partes[0] == "pasada":
                continue
            try:
                filas.append((partes[0], int(partes[1]), float(partes[2]),
                              float(partes[3]), float(partes[4]),
                              float(partes[5]), float(partes[6])))
            except ValueError:
                continue
    return filas


def leer_log(ruta):
    """Log de consola de 09/12/14."""
    filas = []
    with open(ruta, "r", encoding="utf-8", errors="replace") as fh:
        texto = fh.read()
    for linea in texto.replace("\r", "\n").splitlines():
        m = RX_LOG.match(linea)
        if not m:
            continue
        pasada, _k, _n, pwm, cuenta, rpm, rpm_std, v, v_std = m.groups()
        filas.append((pasada, int(cuenta), float(pwm), float(rpm),
                      float(rpm_std), float(v), float(v_std) / 1e3))
    return filas


def leer_carga(ruta):
    """Curva de carga: (R o None, V, I, P, RPM)."""
    filas = []
    with open(ruta, "r", encoding="utf-8", errors="replace", newline="") as fh:
        for linea in fh:
            partes = linea.strip().split(",")
            if len(partes) != 5 or partes[0] == "R_ohm":
                continue
            try:
                r = None if partes[0] == "" else float(partes[0])
                filas.append((r, float(partes[1]), float(partes[2]),
                              float(partes[3]), float(partes[4])))
            except ValueError:
                continue
    return filas


def detectar_tipo(ruta):
    with open(ruta, "r", encoding="utf-8", errors="replace") as fh:
        for linea in fh:
            if not linea.strip():
                continue
            return "carga" if linea.startswith("R_ohm") else "curva"
    return "curva"


# ----------------------------------------------------------------------
# Resumen por consola
# ----------------------------------------------------------------------
def resumen_curva(filas):
    r = np.array([f[3] for f in filas], dtype=float)
    v = np.array([f[5] for f in filas], dtype=float)
    ok = r >= 800.0
    if int(ok.sum()) < 3:
        return "  (aun sin puntos RPM>=800 para el ajuste)"
    a, b = np.polyfit(r[ok], v[ok], 1)
    res = v[ok] - (a * r[ok] + b)
    st = float(np.sum((v[ok] - v[ok].mean()) ** 2))
    r2 = 1.0 - float(np.sum(res ** 2)) / st if st > 0 else float("nan")
    ke = a * 60.0 / (2.0 * np.pi) * 1e3
    return (f"  n={len(filas):3d}  a={a * 1e3:.4f} mV/RPM  b={b:+.4f} V  "
            f"Ke={ke:.3f} mV/(rad/s)  R2={r2:.6f}  (n_ajuste={int(ok.sum())})")


def resumen_carga(filas):
    carg = [f for f in filas if f[0] is not None and f[2] > 0.0]
    if len(carg) < 3:
        return "  (aun sin 3 cargas para el ajuste)"
    i = np.array([f[2] for f in carg], dtype=float)
    v = np.array([f[1] for f in carg], dtype=float)
    a, b = np.polyfit(i, v, 1)
    res = v - (a * i + b)
    st = float(np.sum((v - v.mean()) ** 2))
    r2 = 1.0 - float(np.sum(res ** 2)) / st if st > 0 else float("nan")
    rint, voc = -float(a), float(b)
    pmax = voc * voc / (4.0 * rint) if rint > 1e-9 else float("nan")
    return (f"  n={len(filas):2d}  Rint={rint:6.2f} ohm  Voc={voc * 1e3:7.1f} mV  "
            f"Isc={voc / rint * 1e3 if rint > 1e-9 else float('nan'):7.1f} mA  "
            f"Pmax={pmax * 1e3:6.2f} mW  R2={r2:.5f}")


def elegir_por_defecto():
    candidatos = [p for patron in VIVOS for p in RESULTADOS.glob(patron)]
    if not candidatos:
        return None
    return max(candidatos, key=lambda p: p.stat().st_mtime)


def main():
    args = [a for a in sys.argv[1:]]
    modo_log = "--log" in args
    args = [a for a in args if a != "--log"]

    if args:
        ruta = Path(args[0])
    elif modo_log:
        texto = input("Ruta del log de consola: ").strip().strip('"')
        ruta = Path(texto)
    else:
        ruta = elegir_por_defecto()
        if ruta is None:
            print("No encuentro ningun CSV en vivo en resultados\\.")
            print("Pasa la ruta a mano: python 13_ver_vivo.py ruta [--log]")
            return 2

    if not ruta.exists():
        print(f"No existe: {ruta}")
        return 2

    tipo = "curva" if modo_log else detectar_tipo(ruta)
    lector = leer_log if modo_log else (leer_carga if tipo == "carga"
                                        else leer_csv)
    resumen = resumen_carga if tipo == "carga" else resumen_curva

    print(f"Vigilando: {ruta}   ({'log' if modo_log else tipo})")

    panel = PanelVivo(titulo="Curva de carga" if tipo == "carga"
                      else "Curva fina Vbus-RPM", tipo=tipo,
                      puerto=PUERTO, abrir=ABRIR)
    ultimo_n = -1
    try:
        while True:
            try:
                filas = lector(ruta)
            except OSError:
                filas = []
            if len(filas) != ultimo_n:
                ultimo_n = len(filas)
                panel.reemplazar(filas)
                panel.estado(f"{len(filas)} puntos")
                print(resumen(filas) if filas else "  (sin datos todavia)",
                      flush=True)
            time.sleep(0.25)
    except KeyboardInterrupt:
        print("\nParando...")
    finally:
        panel.cerrar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
