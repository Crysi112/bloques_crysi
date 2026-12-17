"""
Curva de carga del generador trifasico rectificado.

Modelo: maquina DC (motor de arrastre) acoplada a un motor trifasico de
disco duro (BLDC). Las 3 fases van a un puente rectificador de 3 ramas
y la salida del puente es el VBUS del INA226, que el firmware lee por
I2C1 (PB6=SCL, PB7=SDA) y envia al PC en la trama 0x42.

Mantiene el motor de arrastre a un duty fijo. Para cada resistencia de
carga que conectes, el script lee automaticamente la tension en la
carga (la salida del puente) y la velocidad del encoder.

Con esos datos calcula:
    I = V / R
    P = V * I
    V = Ke*w - Rint*I     (Ke y Rint por minimos cuadrados)
y localiza el punto de maxima transferencia de potencia (R = Rint).

OJO CON LAS RESISTENCIAS: a 24 V el generador da ~3 V en vacio y la
potencia maxima ronda 0.8 W. Las de 1/4 W se queman por debajo de ~22 ohm.
Usa resistencias de 1 W o mas (o varias en paralelo).

Uso:
    python 11_carga_generador.py

En cada punto:
    Enter  -> sin carga (circuito abierto)
    q      -> terminar y calcular
    s      -> saltar ese valor de R
    numero -> valor de la resistencia conectada, en ohmios

Mientras mides, en otra ventana:
    python 13_ver_vivo.py resultados\\carga_generador_live.csv

Variables de entorno:
    HIL_COM=7       puerto serie
    HIL_PWM=100     duty fijo (%)
    HIL_SETTLE=2.0  asentamiento por punto [s]
    HIL_VALIM=24    tension de alimentacion del motor [V] (etiqueta)
"""
import ctypes
import ctypes.wintypes
import csv
import math
import os
import threading
import time
from datetime import datetime

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from bloques_crysi import Modelo, MotorHardwareCH32, FuenteConstante

PWM_COUNTS = 9599
PROTO_FULL = 14399.0

COM = int(os.environ.get("HIL_COM", "7"))
PWM_PCT = float(os.environ.get("HIL_PWM", "100"))
ASENTAR = float(os.environ.get("HIL_SETTLE", "2.0"))
VALIM = float(os.environ.get("HIL_VALIM", "24.0"))

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "resultados")
os.makedirs(OUT_DIR, exist_ok=True)
VIVO = os.path.join(OUT_DIR, "carga_generador_live.csv")

# Valores E12 alrededor de una Rint tipica de motor de juguete (2..8 ohm).
# A 24 V conviene bajar hasta ~1 ohm para pasar del pico de potencia.
CARGAS = [None, 100.0, 47.0, 22.0, 10.0, 6.8, 4.7, 3.3, 2.2, 1.5, 1.0, 0.68]

# Rint de tanteo solo para avisar de la potencia que disipara cada carga
RINT_GUESS = 3.0


def pct_a_cuenta(pct):
    return int(round(max(0.0, min(100.0, pct)) / 100.0 * PWM_COUNTS))


def cuenta_a_pct(c):
    return 100.0 * c / PWM_COUNTS


def duty_para_cuenta(cuenta):
    cuenta = max(0, min(PWM_COUNTS, int(cuenta)))
    objetivo = int(round(cuenta * PROTO_FULL / PWM_COUNTS))
    for m in range(max(0, objetivo - 4), min(int(PROTO_FULL), objetivo + 4) + 1):
        if (m * PWM_COUNTS + 7199) // int(PROTO_FULL) == cuenta:
            return m / PROTO_FULL
    return max(0, min(int(PROTO_FULL), objetivo)) / PROTO_FULL


def enviar_stop():
    try:
        k32 = ctypes.windll.kernel32
        port = f"\\\\.\\COM{COM}".encode()
        h = k32.CreateFileA(port, 0xC0000000, 0, None, 3, 0, None)
        if h and h != ctypes.wintypes.HANDLE(-1).value:
            pkt = bytes([0xAA, 0x55, 0x00, 0x00, 0xFF])
            written = ctypes.wintypes.DWORD(0)
            k32.WriteFile(h, pkt, 5, ctypes.byref(written), None)
            time.sleep(0.10)
            k32.CloseHandle(h)
    except Exception:
        pass


class SesionHIL:
    """Modelo HIL en un hilo; el duty se puede cambiar en caliente."""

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
        # Los cables del motor estan invertidos: duty positivo da RPM
        # negativas. Se detecta al arrancar y se normaliza a positivo.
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

    def poner_cuenta(self, cuenta, signo=1):
        self._target = float(signo) * duty_para_cuenta(cuenta)

    def rpm(self):
        return float(self._latest.get("Motor_rpm", 0.0))

    def voltaje(self):
        return float(self._latest.get("Motor_v", 0.0))

    def ina_ok(self):
        return float(self._latest.get("Motor_ina", 0.0)) > 0.5

    def esperar_ina(self, timeout=7.0):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            if self.ina_ok():
                return True
            time.sleep(0.05)
        return False

    def medir_voltaje(self, duracion=0.6, intervalo=0.05):
        vals = []
        t0 = time.monotonic()
        while time.monotonic() - t0 < duracion:
            vals.append(self.voltaje())
            time.sleep(intervalo)
        if not vals:
            return 0.0, 0.0
        return float(np.mean(vals)), float(np.std(vals))

    def medir_rpm(self, duracion=0.5, intervalo=0.02):
        vals = []
        t0 = time.monotonic()
        while time.monotonic() - t0 < duracion:
            vals.append(self.rpm())
            time.sleep(intervalo)
        if not vals:
            return 0.0, 0.0
        return (self.signo_rpm * float(np.mean(vals)),
                float(np.std(vals)))

    def cerrar(self):
        self._target = 0.0
        time.sleep(0.35)
        self._stop.set()
        self._thread.join(timeout=3.0)
        try:
            self.m.cerrar_hw()
        except Exception:
            pass


def preguntar_r(defecto):
    txt = "sin carga" if defecto is None else f"{defecto:g} ohm"
    while True:
        try:
            s = input(f"  Carga conectada [{txt}]  "
                      f"(Enter=ese valor, q=fin, s=saltar): ").strip()
        except EOFError:
            return "q"
        if s.lower() == "q":
            return "q"
        if s.lower() == "s":
            return "s"
        if not s:
            return defecto
        try:
            v = float(s.replace(",", "."))
        except ValueError:
            print("  Valor no valido. Ejemplo: 10   o   4.7")
            continue
        if v <= 0:
            print("  Usa un valor > 0. Para circuito abierto pulsa Enter.")
            continue
        return v


def pedir_voltaje(pred):
    while True:
        extra = f"  (esperado ~{pred * 1e3:.0f} mV)" if pred else ""
        try:
            s = input(f"  Tension en la carga [V]{extra}: ").strip()
        except EOFError:
            return None
        if not s:
            return None
        try:
            return float(s.replace(",", "."))
        except ValueError:
            print("  Valor no valido. Ejemplo: 0.126")


def escribir_vivo(fh, r, v, rpm):
    """Anade un punto al CSV que vigila 13_ver_vivo.py."""
    i = 0.0 if r is None else v / r
    p = v * i
    fh.write(("" if r is None else f"{r:g}")
             + f",{v:.6f},{i:.6e},{p:.6e},{rpm:.3f}\n")
    fh.flush()


def aviso_potencias(voc):
    """Tabla de I y P esperadas para que elijas resistencias que aguanten."""
    print(f"\n  Con Voc = {voc:.3f} V y suponiendo Rint ~ {RINT_GUESS:g} ohm:")
    print(f"    {'R (ohm)':>9} {'I (mA)':>9} {'P (mW)':>9}  potencia")
    for rr in CARGAS:
        if rr is None:
            continue
        i = voc / (rr + RINT_GUESS)
        p = i * i * rr
        if p > 0.35:
            aviso = "usa 1 W o mas"
        elif p > 0.18:
            aviso = "usa 1/2 W"
        else:
            aviso = "1/4 W vale"
        print(f"    {rr:9.3g} {i * 1e3:9.1f} {p * 1e3:9.1f}  {aviso}")
    print("  (estimacion; si Rint real es menor, la corriente sube)")
    print()


def main():
    print("=" * 66)
    print(" Curva de carga del generador (motor de juguete)")
    print("=" * 66)
    print("Sugerencia de cargas: " +
          ", ".join("sin carga" if c is None else f"{c:g}" for c in CARGAS))
    print("Empezo por la mas alta y baja hasta que la potencia deje de")
    print("subir. Conecta la resistencia entre las terminales del")
    print("generador (salida del puente); la tension la lee el INA226.\n")

    duty_pct = PWM_PCT
    cuenta = pct_a_cuenta(duty_pct)
    print(f"COM{COM}   PWM fijo = {cuenta_a_pct(cuenta):.2f}%   "
          f"asentamiento {ASENTAR:.1f} s   "
          f"alimentacion {VALIM:g} V")

    ses = None
    filas = []
    vivo = open(VIVO, "w", newline="", encoding="utf-8")
    vivo.write("R_ohm,V,I_A,P_W,RPM\n")
    vivo.flush()
    print(f"  Datos en vivo: {VIVO}")
    print("  (para verlos: python 13_ver_vivo.py)\n")
    try:
        ses = SesionHIL(COM)
        usar_ina = ses.esperar_ina(7.0)
        if usar_ina:
            print("  INA226 OK: tension del puente automatica.")
        else:
            print("  AVISO: el INA226 no responde; se pedira la tension")
            print("         a mano en cada punto.")
        ses.poner_cuenta(cuenta, 1)
        time.sleep(ASENTAR)
        rpm0, _ = ses.medir_rpm(0.6)
        if abs(rpm0) > 50.0:
            ses.signo_rpm = 1.0 if rpm0 > 0 else -1.0
            rpm0, _ = ses.medir_rpm(0.6)
        v0, _ = ses.medir_voltaje(0.6) if usar_ina else (0.0, 0.0)
        if usar_ina:
            print(f"\nEn vacio: {rpm0:.1f} RPM   Vbus = {v0 * 1e3:.1f} mV")
            escribir_vivo(vivo, None, v0, rpm0)
            if v0 > 0.2:
                aviso_potencias(v0)
        else:
            print(f"\nVelocidad en vacio: {rpm0:.1f} RPM")
        print("Ahora ve conectando las cargas. En cada una espera ~2 s a")
        print("que la velocidad se estabilice.\n")

        sugeridas = list(CARGAS)
        for k in range(20):
            r_def = sugeridas[k] if k < len(sugeridas) else None
            if ses._error is not None:
                raise RuntimeError(ses._error)
            r = preguntar_r(r_def)
            if r == "q":
                break
            if r == "s":
                continue
            time.sleep(ASENTAR)
            rpm, std = ses.medir_rpm(0.5)
            print(f"    RPM = {rpm:8.2f} +/- {std:5.2f}"
                  + ("" if r is not None else "   (circuito abierto)"))
            if usar_ina:
                v, vstd = ses.medir_voltaje(0.6)
                print(f"    Vbus = {v * 1e3:8.2f} +/- {vstd * 1e3:5.2f} mV")
            else:
                v = pedir_voltaje(None)
                if v is None:
                    print("    punto omitido.")
                    continue
            filas.append((r, v, rpm, std, k))
            escribir_vivo(vivo, r, v, rpm)
            if r is not None:
                i = v / r
                voc_actual = max(f[1] for f in filas)
                ra = (voc_actual - v) / i if i > 0 else float("nan")
                print(f"    I = {i * 1e3:7.2f} mA   "
                      f"P = {v * i * 1e3:7.3f} mW   "
                      f"Rint aparente = {ra:.2f} ohm")
    except KeyboardInterrupt:
        print("\nInterrumpido.")
    finally:
        try:
            vivo.close()
        except Exception:
            pass
        if ses is not None:
            print("Deteniendo motor...")
            ses.cerrar()
        else:
            enviar_stop()
        print("Listo.")

    if len(filas) < 3:
        print("Muy pocos puntos para calcular nada.")
        return 1

    r = np.array([np.inf if f[0] is None else f[0] for f in filas], float)
    v = np.array([f[1] for f in filas], float)
    rpm = np.array([f[2] for f in filas], float)
    w = rpm * 2.0 * math.pi / 60.0
    i = np.where(np.isfinite(r), v / np.where(np.isfinite(r), r, 1.0), 0.0)
    p = v * i

    voc = float(v[0]) if not np.isfinite(r[0]) else float(np.max(v))
    print("\n" + "=" * 66)
    print(f"{'R (ohm)':>9} {'V (mV)':>9} {'I (mA)':>9} {'P (mW)':>9} "
          f"{'RPM':>9}")
    for k in range(len(filas)):
        rr = "abierto" if not np.isfinite(r[k]) else f"{r[k]:9.3g}"
        print(f"{rr:>9} {v[k] * 1e3:9.2f} {i[k] * 1e3:9.2f} "
              f"{p[k] * 1e3:9.3f} {rpm[k]:9.1f}")

    # V = Ke*w - Rint*I  ->  minimos cuadrados con dos parametros
    A = np.column_stack([w, -i])
    sol, *_ = np.linalg.lstsq(A, v, rcond=None)
    ke, rint = float(sol[0]), float(sol[1])
    pred = A @ sol
    res = v - pred
    r2 = 1.0 - float(np.sum(res ** 2)) / float(np.sum((v - v.mean()) ** 2))

    print("\n--- Modelo V = Ke*w - Rint*I ---")
    print(f"  Ke   = {ke * 1e3:.4f} mV/(rad/s)   "
          f"(Kv = {60.0 / (2 * math.pi * ke):.0f} RPM/V)")
    print(f"  Rint = {rint:.3f} ohm")
    print(f"  R^2  = {r2:.5f}   RMSE = {np.sqrt(np.mean(res ** 2)) * 1e3:.3f} mV")

    if np.any(p > 0):
        k = int(np.argmax(p))
        print(f"\n  Pmax medida = {p[k] * 1e3:.3f} mW con "
              f"R = {'abierto' if not np.isfinite(r[k]) else f'{r[k]:g}'} ohm"
              f"  (I = {i[k] * 1e3:.2f} mA)")
        if rint > 0:
            print(f"  Teorico: Pmax = Voc^2/(4*Rint) = "
                  f"{voc ** 2 / (4 * rint) * 1e3:.3f} mW en R = "
                  f"{rint:.2f} ohm")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    etiqueta = f"_{VALIM:g}V" if VALIM > 0 else ""
    csv_path = os.path.join(OUT_DIR, f"carga_generador{etiqueta}_{ts}.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["R_ohm", "V", "I_A", "P_W", "RPM", "v_ajuste",
                     "residuo_mV"])
        for k in range(len(filas)):
            wr.writerow(["" if not np.isfinite(r[k]) else f"{r[k]:g}",
                         f"{v[k]:.6f}", f"{i[k]:.6e}", f"{p[k]:.6e}",
                         f"{rpm[k]:.3f}", f"{pred[k]:.6f}",
                         f"{res[k] * 1e3:.3f}"])

    fig, ax = plt.subplots(1, 3, figsize=(15, 4.4))
    m = i > 0
    ax[0].plot(i[m] * 1e3, v[m] * 1e3, "o-", ms=4, label="medido")
    ii = np.linspace(0, i[m].max() * 1.05, 50) if m.any() else np.array([0])
    ax[0].plot(ii * 1e3, (voc - rint * ii) * 1e3, "--", lw=1,
               label=f"Voc - Rint*I   (Rint={rint:.2f} ohm)")
    ax[0].set_xlabel("Corriente (mA)")
    ax[0].set_ylabel("Tension (mV)")
    ax[0].set_title(f"Recta de carga   ({VALIM:g} V)")
    ax[0].grid(True)
    ax[0].legend(fontsize=8)

    ax[1].plot(r[m], p[m] * 1e3, "o-", ms=4)
    if rint > 0:
        ax[1].axvline(rint, color="r", ls="--", lw=1,
                      label=f"R = Rint = {rint:.2f} ohm")
        ax[1].legend(fontsize=8)
    ax[1].set_xscale("log")
    ax[1].set_xlabel("Resistencia de carga (ohm)")
    ax[1].set_ylabel("Potencia (mW)")
    ax[1].set_title(f"Potencia entregada   ({VALIM:g} V)")
    ax[1].grid(True, which="both")

    ax[2].plot(rpm[m], v[m] * 1e3, "o-", ms=4)
    ax[2].set_xlabel("Velocidad (RPM)")
    ax[2].set_ylabel("Tension (mV)")
    ax[2].set_title(f"V vs velocidad al variar la carga   ({VALIM:g} V)")
    ax[2].grid(True)
    plt.tight_layout()
    png = os.path.join(OUT_DIR, f"carga_generador{etiqueta}_{ts}.png")
    plt.savefig(png, dpi=140)

    print(f"\nCSV: {csv_path}\nPNG: {png}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
