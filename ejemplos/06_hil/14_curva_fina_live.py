#!/usr/bin/env python3
"""
Curva fina Vbus-RPM con gráficas EN VIVO en el navegador.

Un solo script: mide y publica las curvas en un panel web local
(http://127.0.0.1:8765). No usa Tk: matplotlib 3.11 con Tk 9.0 crea la
ventana pero no la repinta, así que la gráfica "no cargaba".

El panel se abre solo en el navegador y se actualiza 5 veces por segundo.
El CSV se escribe en cada punto, por si quieres analizarlo después.
"""
import csv
import math
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from panel_vivo import PanelVivo

# ----------------------------------------------------------------------
# Configuración
# ----------------------------------------------------------------------
_AQUI = Path(__file__).resolve().parent
OUT_DIR = _AQUI / "resultados"
OUT_DIR.mkdir(exist_ok=True)

# PWM / Protocolo (desde 09_caracterizacion_generador.py)
PWM_COUNTS = 9599
PROTO_FULL = 14399.0

# Parámetros de barrido
COM = os.environ.get("HIL_COM", "9")
PASO_FINO = int(os.environ.get("HIL_PASO_FINO", "24"))
PASO_GRUESO = int(os.environ.get("HIL_PASO_GRUESO", "48"))
SETTLE = float(os.environ.get("HIL_SETTLE", "1.0"))
BAJADA_MIN = float(os.environ.get("HIL_BAJADA_MIN", "45.0"))
RAMP_START = float(os.environ.get("HIL_RAMP_START", "60.0"))
RAMP_END = float(os.environ.get("HIL_RAMP_END", "80.0"))
RAMP_RATE = float(os.environ.get("HIL_RAMP_RATE", "1.0"))
VALIM = float(os.environ.get("HIL_VALIM", "24.0"))
PUERTO = int(os.environ.get("HIL_PANEL_PORT", "8765"))
ABRIR = os.environ.get("HIL_PANEL_ABRIR", "1") != "0"

# ----------------------------------------------------------------------
# Utilidades PWM (copiadas de 09)
# ----------------------------------------------------------------------
def duty_para_cuenta(cuenta):
    """Devuelve (duty_float, magnitud_protocolo) para una cuenta exacta.

    El PC envia round(duty*14399) y el firmware calcula
    compare = (magnitud*9599 + 7199)//14399. Buscamos la magnitud que
    reproduce exactamente la cuenta pedida.

    OJO: duty va en 0..1 (no en cuentas del protocolo). El firmware clampa
    duty_in a +-1, asi que mandar 8641 en vez de 0.60 pone el PWM al 100%.
    """
    cuenta = max(0, min(PWM_COUNTS, int(cuenta)))
    objetivo = int(round(cuenta * PROTO_FULL / PWM_COUNTS))
    for m in range(max(0, objetivo - 4), min(int(PROTO_FULL), objetivo + 4) + 1):
        if (m * PWM_COUNTS + 7199) // int(PROTO_FULL) == cuenta:
            return m / PROTO_FULL, m
    m = max(0, min(int(PROTO_FULL), objetivo))
    return m / PROTO_FULL, m


def pct_a_cuenta(pct):
    return int(round(pct / 100.0 * PWM_COUNTS))


def cuenta_a_pct(c):
    return c * 100.0 / PWM_COUNTS


# ----------------------------------------------------------------------
# SesionHIL (copiada de 09_caracterizacion_generador.py)
# ----------------------------------------------------------------------
sys.path.insert(0, str(_AQUI.parent.parent))
from bloques_crysi import Modelo, MotorHardwareCH32, FuenteConstante  # noqa: E402


class SesionHIL:
    """Modelo HIL ejecutandose en un hilo, con duty actualizable."""

    def __init__(self, com):
        self.com = com
        self.m = Modelo(dt=0.002)
        self.duty_blk = self.m.add(FuenteConstante("Duty", 0.0))
        self.motor = self.m.add(MotorHardwareCH32(
            "Motor", puerto_com=com, baudrate=115200))
        self.m.conectar(self.duty_blk.salida, self.motor.duty)

        print("  Abriendo puerto y arrancando modelo HIL...")
        self.m.iniciar(registrar=[
            self.motor.sensorVelocidad(),
            self.motor.sensorAngulo(),
            self.motor.sensorVoltaje(),
            self.motor.sensorINA(),
        ])
        self.idx = self.m._bloques_activos.index(self.duty_blk)

        self._target = 0.0
        self._latest = {"Motor_rpm": 0.0, "Motor_ang": 0.0,
                        "Motor_v": 0.0, "Motor_ina": 0.0}
        self.signo_rpm = 1.0
        self._stop = threading.Event()
        self._error = None
        self._steps = 0
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        time.sleep(0.4)
        if self._error is not None:
            raise RuntimeError(self._error)

    def _loop(self):
        ultimo = None
        while not self._stop.is_set():
            d = self._target
            if d != ultimo:
                self.m._param_arrays[self.idx][0] = d
                ultimo = d
            try:
                v = self.m.paso()
            except Exception as e:  # noqa: BLE001
                self._error = e
                self._stop.set()
                return
            self._latest = v
            self._steps += 1

    def poner_cuenta(self, cuenta, signo):
        duty, magnitud = duty_para_cuenta(cuenta)
        self._target = float(signo) * duty
        return magnitud

    def rpm(self):
        return float(self._latest.get("Motor_rpm", 0.0))

    def angulo(self):
        return float(self._latest.get("Motor_ang", 0.0))

    def voltaje(self):
        return float(self._latest.get("Motor_v", 0.0))

    def ina_ok(self):
        return float(self._latest.get("Motor_ina", 0.0)) > 0.5

    def esperar_ina(self, timeout=7.0):
        """Espera el latido 0xFE del firmware. True si el INA226 responde."""
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            if self.ina_ok():
                return True
            time.sleep(0.05)
        return False

    def medir_rpm(self, dur=0.35):
        t0 = time.monotonic()
        vals = []
        while time.monotonic() - t0 < dur:
            if self._error is not None:
                raise RuntimeError(self._error)
            vals.append(self.rpm())
            time.sleep(0.02)
        if not vals:
            return 0.0, 0.0
        return (self.signo_rpm * float(np.mean(vals)),
                float(np.std(vals)))

    def medir_voltaje(self, dur=0.60):
        t0 = time.monotonic()
        vals = []
        while time.monotonic() - t0 < dur:
            if self._error is not None:
                raise RuntimeError(self._error)
            v = self.voltaje()
            if v > 0.01:
                vals.append(v)
            time.sleep(0.02)
        if not vals:
            return 0.0, 0.0
        return float(np.mean(vals)), float(np.std(vals))

    def cerrar(self):
        self._target = 0.0
        time.sleep(0.15)
        self._stop.set()
        self._thread.join(timeout=1.5)
        try:
            self.m.cerrar_hw()
        except Exception:
            pass


# ----------------------------------------------------------------------
# Funciones de barrido
# ----------------------------------------------------------------------
def esperar_reposo(ses, umbral_rpm=5.0, timeout=5.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if ses._error is not None:
            raise RuntimeError(ses._error)
        if abs(ses.rpm()) <= umbral_rpm:
            return True
        time.sleep(0.05)
    return False


def buscar_arranque(ses, signo, inicio_pct, fin_pct, tasa_pct_s,
                    umbral_rpm=25.0):
    ses.poner_cuenta(0, signo)
    print("\nEsperando a que el motor quede quieto...")
    esperar_reposo(ses)
    c_ini = pct_a_cuenta(inicio_pct)
    c_fin = pct_a_cuenta(fin_pct)
    tasa_c = tasa_pct_s / 100.0 * PWM_COUNTS
    print(f"Buscando arranque: rampa {inicio_pct:.1f}% -> {fin_pct:.1f}% "
          f"a {tasa_pct_s:.2f}%/s")
    print(f"Resolución: 1 cuenta = {100.0 / PWM_COUNTS:.4f}%")

    t0 = time.monotonic()
    hist = []
    primera_c = None
    mov_desde = None
    ultimo_print = 0.0
    while True:
        if ses._error is not None:
            raise RuntimeError(ses._error)
        t = time.monotonic()
        c = int(c_ini + tasa_c * (t - t0))
        if c > c_fin:
            c = c_fin
        ses.poner_cuenta(c, signo)
        rpm = ses.rpm()
        hist.append((t, rpm))
        while hist and hist[0][0] < t - 0.10:
            hist.pop(0)
        media = sum(r for _, r in hist) / max(len(hist), 1)
        if t - ultimo_print > 0.5:
            print(f"\r  PWM={cuenta_a_pct(c):6.3f}%  cuenta={c:4d}  "
                  f"RPM={rpm:8.2f}   ", end="", flush=True)
            ultimo_print = t

        if abs(media) > umbral_rpm:
            if mov_desde is None:
                mov_desde = t
                primera_c = c
                ses.signo_rpm = 1.0 if media > 0 else -1.0
            if t - mov_desde > 0.25:
                print()
                print(f"  ARRANQUE detectado en {cuenta_a_pct(primera_c):.3f}% "
                      f"(cuenta {primera_c}/{PWM_COUNTS}, RPM~{media:.1f})")
                return primera_c
        else:
            mov_desde = None
            primera_c = None

        if c >= c_fin:
            print()
            print("  No se detectó movimiento antes del final de la rampa.")
            return None
        time.sleep(0.01)


def asegurar_giro(ses, signo, cuenta, margen_c=96):
    c = cuenta
    for _ in range(12):
        ses.poner_cuenta(c, signo)
        time.sleep(0.9)
        rpm, _ = ses.medir_rpm(0.35)
        print(f"  Verificando giro: PWM={cuenta_a_pct(c):.3f}%  RPM={rpm:.1f}")
        if abs(rpm) > 35.0:
            return c
        c += margen_c
        if c > PWM_COUNTS:
            return None
    return None


def medir_punto(ses, cuenta, settle):
    ses.poner_cuenta(cuenta, 1)
    time.sleep(settle)
    rpm, rpm_std = ses.medir_rpm(0.50)
    v, v_std = ses.medir_voltaje(0.60)
    return rpm, rpm_std, v, v_std


def pwm_inicio_bajada(filas, fraccion=0.985, defecto=95.0):
    """PWM por debajo del codo de saturacion de la subida.

    A 24 V el motor alcanza su velocidad maxima sobre el 96-97 % de PWM:
    los primeros escalones de la bajada (100 -> 97 %) no cambian las RPM y
    parece que la curva se queda clavada arriba.
    """
    sub = [f for f in filas if f[0] == "subida" and f[3] > 100.0]
    if len(sub) < 8:
        return defecto
    rpm_max = max(f[3] for f in sub)
    for f in reversed(sub):
        if f[3] < fraccion * rpm_max:
            return f[2]
    return defecto


# ----------------------------------------------------------------------
# PNG final (matplotlib en modo Agg, sin ventana)
# ----------------------------------------------------------------------
def guardar_png(filas, valim):
    if not filas:
        return None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:  # noqa: BLE001
        print(f"  (sin PNG: {exc})")
        return None

    sub = [f for f in filas if f[0] == "subida"]
    baj = [f for f in filas if f[0] == "bajada"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 5.0))
    for serie, color, marca in ((sub, "tab:blue", "o"), (baj, "tab:red", "s")):
        if not serie:
            continue
        ax1.plot([f[3] for f in serie], [f[5] for f in serie],
                 marca + "-", color=color, ms=3, lw=0.9, label=serie[0][0])
        ax2.plot([f[2] for f in serie], [f[5] for f in serie],
                 marca + "-", color=color, ms=3, lw=0.9, label=serie[0][0])
    ax1.set_xlabel("RPM")
    ax1.set_ylabel("Vbus (V)")
    ax1.set_title(f"Vbus vs RPM   ({valim:g} V)")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.set_xlabel("PWM (%)")
    ax2.set_ylabel("Vbus (V)")
    ax2.set_title(f"Vbus vs PWM   ({valim:g} V)")
    ax2.grid(alpha=0.3)
    ax2.legend()
    fig.tight_layout()
    sello = datetime.now().strftime("%Y%m%d_%H%M%S")
    etiqueta = f"_{valim:g}V" if valim > 0 else ""
    ruta = OUT_DIR / f"curva_fina{etiqueta}_{sello}.png"
    fig.savefig(ruta, dpi=120)
    plt.close(fig)
    return ruta


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------
def main():
    print("=" * 60)
    print(" Curva fina Vbus-RPM (subida 0.25% + bajada 0.5%) - LIVE")
    print("=" * 60)
    print(f"COM{COM}  paso fino={PASO_FINO} ({cuenta_a_pct(PASO_FINO):.4f}%)  "
          f"paso grueso={PASO_GRUESO} ({cuenta_a_pct(PASO_GRUESO):.4f}%)")
    print(f"Alimentación del motor de arrastre: {VALIM:g} V")
    print("El motor va a girar. Sujeta bien el conjunto.\n")

    sello = datetime.now().strftime("%Y%m%d_%H%M%S")
    etiqueta = f"_{VALIM:g}V" if VALIM > 0 else ""
    csv_live = OUT_DIR / f"curva_fina_live{etiqueta}_{sello}.csv"
    csv_final = OUT_DIR / f"curva_fina{etiqueta}_{sello}.csv"
    vivo_fh = open(csv_live, "w", newline="", encoding="utf-8")
    vivo_w = csv.writer(vivo_fh)
    vivo_w.writerow(["pasada", "cuenta_pwm", "pwm_pct", "rpm_media",
                     "rpm_std", "voltaje_V", "voltaje_std"])
    vivo_fh.flush()
    print(f"Datos en vivo: {csv_live}")

    filas = []
    panel = None
    ses = None

    try:
        panel = PanelVivo(titulo="Curva fina Vbus-RPM", tipo="curva",
                          valim=VALIM, puerto=PUERTO, abrir=ABRIR)
        ses = SesionHIL(COM)

        if ses.esperar_ina(7.0):
            print("  INA226 OK: tensión del puente automática.")
        else:
            print("  ERROR: el INA226 no responde; no puedo medir Vbus.")
            return 1

        # Buscar arranque
        c_arranque = buscar_arranque(ses, 1, RAMP_START, RAMP_END, RAMP_RATE)
        if c_arranque is None:
            print("No se detectó arranque; se cancela.")
            return 1

        c_inicio = asegurar_giro(ses, 1, c_arranque + PASO_GRUESO)
        if c_inicio is None:
            print("No se logró giro estable.")
            return 1

        # SUBIDA
        subida = list(range(c_inicio, PWM_COUNTS + 1, PASO_FINO))
        if subida[-1] != PWM_COUNTS:
            subida.append(PWM_COUNTS)
        print(f"\nSUBIDA: {len(subida)} puntos, "
              f"{cuenta_a_pct(subida[0]):.2f}% -> 100%")

        for k, c in enumerate(subida, 1):
            if ses._error is not None:
                raise RuntimeError(ses._error)
            panel.estado(f"subida {k}/{len(subida)}")
            rpm, rpm_std, v, v_std = medir_punto(ses, c, SETTLE)
            pwm_pct = cuenta_a_pct(c)
            fila = ("subida", c, pwm_pct, rpm, rpm_std, v, v_std)
            filas.append(fila)
            vivo_w.writerow(fila)
            vivo_fh.flush()
            panel.anadir(fila)
            ratio = f"{v / rpm * 1e3:7.3f}" if abs(rpm) > 20.0 else "      -"
            print(f"  subida {k:3d}/{len(subida):<3d} PWM={pwm_pct:7.3f}%  "
                  f"cuenta={c:4d}  RPM={rpm:8.2f} +/-{rpm_std:5.1f}  "
                  f"V={v:7.4f} +/-{v_std * 1e3:4.1f}mV  mV/RPM={ratio}")

        # BAJADA: arranca por debajo del codo de saturacion y sigue hasta
        # que el motor se pare, para medir tambien la zona de RPM baja.
        pwm_ini = pwm_inicio_bajada(filas)
        c_max = pct_a_cuenta(pwm_ini)
        c_min = pct_a_cuenta(BAJADA_MIN)
        if c_min >= c_max:
            c_min = 0
        bajada = list(range(c_max, c_min - 1, -PASO_GRUESO))
        print(f"\nBAJADA: {len(bajada)} puntos como máximo, "
              f"{cuenta_a_pct(c_max):.2f}% -> {cuenta_a_pct(c_min):.1f}% "
              f"(se corta cuando el motor se pare)")

        rpm_prev = None
        for k, c in enumerate(bajada, 1):
            if ses._error is not None:
                raise RuntimeError(ses._error)
            panel.estado(f"bajada {k}/{len(bajada)}")
            rpm, rpm_std, v, v_std = medir_punto(ses, c, SETTLE)
            pwm_pct = cuenta_a_pct(c)
            drpm = 0.0 if rpm_prev is None else rpm - rpm_prev
            rpm_prev = rpm
            fila = ("bajada", c, pwm_pct, rpm, rpm_std, v, v_std)
            filas.append(fila)
            vivo_w.writerow(fila)
            vivo_fh.flush()
            panel.anadir(fila)
            ratio = f"{v / rpm * 1e3:7.3f}" if abs(rpm) > 20.0 else "      -"
            print(f"  bajada {k:3d}/{len(bajada):<3d} PWM={pwm_pct:7.3f}%  "
                  f"cuenta={c:4d}  RPM={rpm:8.2f} ({drpm:+6.1f}) "
                  f"+/-{rpm_std:5.1f}  V={v:7.4f} +/-{v_std * 1e3:4.1f}mV  "
                  f"mV/RPM={ratio}")
            if abs(rpm) < 30.0:
                print("  motor detenido: fin de la bajada.")
                break

        # Dejar el motor parado antes del analisis y del "Enter" final.
        ses.poner_cuenta(0, 1)
        time.sleep(0.25)
        panel.estado("motor detenido")
        with open(csv_final, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["pasada", "cuenta_pwm", "pwm_pct", "rpm_media",
                        "rpm_std", "voltaje_V", "voltaje_std"])
            w.writerows(filas)
        print(f"\nCSV: {csv_final}")

        print("\nAjustes V = a*RPM + b")
        print("-" * 68)
        for pasada in ("subida", "bajada", None):
            for rpm_min in (0.0, 800.0) if pasada is None else (0.0,):
                sel = [f for f in filas if pasada is None or f[0] == pasada]
                r = np.array([f[3] for f in sel], dtype=float)
                v = np.array([f[5] for f in sel], dtype=float)
                ok = r >= rpm_min
                if int(ok.sum()) >= 3 and np.ptp(r[ok]) > 1.0:
                    a, b = np.polyfit(r[ok], v[ok], 1)
                    res = v[ok] - (a * r[ok] + b)
                    st = float(np.sum((v[ok] - v[ok].mean()) ** 2))
                    r2 = 1.0 - float(np.sum(res ** 2)) / st if st > 0 else float("nan")
                    ke = a * 60.0 / (2.0 * np.pi) * 1e3
                    tag = f"{pasada or 'todo'}, RPM>={rpm_min:.0f}"
                    print(f"  {tag:25s}  a={a * 1e3:7.4f} mV/RPM  "
                          f"b={b:+7.4f} V  Ke={ke:7.3f} mV/(rad/s)  "
                          f"R²={r2:.6f}  n={ok.sum()}")

        ruta_png = guardar_png(filas, VALIM)
        if ruta_png:
            print(f"PNG: {ruta_png}")
        panel.estado("terminado")
        print("\n¡Completado! Las gráficas siguen en "
              f"{panel.url if panel else 'el panel'}")
        try:
            input("  Pulsa Enter para cerrar el panel y salir... ")
        except (EOFError, KeyboardInterrupt):
            pass
        return 0

    except KeyboardInterrupt:
        print("\nInterrumpido: guardando lo medido...")
        if filas:
            with open(csv_final, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["pasada", "cuenta_pwm", "pwm_pct", "rpm_media",
                            "rpm_std", "voltaje_V", "voltaje_std"])
                w.writerows(filas)
            print(f"CSV parcial: {csv_final}")
        return 1
    finally:
        try:
            vivo_fh.close()
        except Exception:
            pass
        if ses is not None:
            print("Deteniendo motor y cerrando puerto...")
            ses.cerrar()
        if panel is not None:
            panel.cerrar()
        print("Listo.")


if __name__ == "__main__":
    sys.exit(main())
