"""
Caracterizacion motor-generador DC en HIL.

- Busca con resolucion de 1 cuenta PWM el duty donde el motor arranca.
- Desde ahi hasta el maximo, avanza en pasos configurables.
- En cada punto mantiene el motor girando y lee automaticamente el
  voltaje del puente rectificador con el INA226 del firmware.
- Guarda CSV y genera curvas RPM vs duty y voltaje vs RPM.

Modelo actual: maquina DC (motor de arrastre) acoplada a un motor
trifasico de disco duro (BLDC) + puente rectificador de 3 ramas. La
salida rectificada va al VBUS del INA226 (I2C1: PB6=SCL, PB7=SDA, 0x40).

Resolucion PWM actual: TIM1 a 10 kHz con SYSCLK=96 MHz -> ARR=9599,
es decir 9600 pasos (0.0104 % por paso). El protocolo PC-MCU usa
escala 14399; el script hace la conversion inversa para pedir cuentas
exactas del temporizador.

Uso:
    python 09_caracterizacion_generador.py

En cada punto el motor sigue girando mientras el hilo de fondo mantiene
el modelo HIL avanzando (y el watchdog del firmware alimentado).

Comandos durante la medicion (solo si el INA226 no responde):
    Enter   omitir el voltaje de ese punto (se guarda sin voltaje)
    r       volver a medir la RPM de ese mismo punto
    q       terminar y guardar lo medido
    Ctrl+C  terminar y guardar lo medido

Variables de entorno (todas opcionales):
    HIL_COM=7
    HIL_AUTO=1              modo automatico, no pide datos
    HIL_AUTO_POINTS=5       puntos en modo automatico
    HIL_MAX_PCT=100         PWM maximo
    HIL_STEP=48             paso en cuentas (48 = 0.5 %, 96 = 1 %)
    HIL_SETTLE=1.5          asentamiento por punto [s]
    HIL_RAMP_START=60       inicio de la rampa de busqueda [%]
    HIL_RAMP_END=80         fin de la rampa de busqueda [%]
    HIL_RAMP_RATE=1.0       velocidad de la rampa [%/s]
    HIL_START_PCT=0         salta la busqueda y usa este arranque [%]
"""
import ctypes
import ctypes.wintypes
import csv
import math
import os
import sys
import threading
import time
from collections import deque
from datetime import datetime

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from bloques_crysi import Modelo, MotorHardwareCH32, FuenteConstante

# ------------------------------------------------------------------
# Configuracion de la planta / PWM
# ------------------------------------------------------------------
PWM_COUNTS = 9599          # ARR de TIM1 a 96 MHz y 10 kHz
PROTO_FULL = 14399.0       # escala fija del protocolo PC -> MCU
DUTY_MIN_PCT = 0.0
DUTY_MAX_PCT = 100.0

AUTO = os.environ.get("HIL_AUTO", "0") == "1"
AUTO_POINTS = int(os.environ.get("HIL_AUTO_POINTS", "5"))

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "resultados")
os.makedirs(OUT_DIR, exist_ok=True)


def preguntar(texto, defecto, tipo=str, auto_defecto=None):
    """Pide un dato por consola; en modo AUTO devuelve el defecto."""
    if AUTO:
        return auto_defecto if auto_defecto is not None else defecto
    while True:
        try:
            s = input(f"{texto} [{defecto}]: ").strip()
        except EOFError:
            return defecto
        if not s:
            return defecto
        try:
            return tipo(s)
        except ValueError:
            print("  Valor no valido, intenta de nuevo.")


def pct_a_cuenta(pct):
    return int(round(max(0.0, min(100.0, pct)) / 100.0 * PWM_COUNTS))


def cuenta_a_pct(c):
    return 100.0 * c / PWM_COUNTS


def duty_para_cuenta(cuenta):
    """Devuelve (duty_float, magnitud_protocolo) para una cuenta exacta.

    El PC envia round(duty*14399) y el firmware calcula
    compare = (magnitud*9599 + 7199)//14399. Buscamos la magnitud que
    reproduce exactamente la cuenta pedida.
    """
    cuenta = max(0, min(PWM_COUNTS, int(cuenta)))
    objetivo = int(round(cuenta * PROTO_FULL / PWM_COUNTS))
    for m in range(max(0, objetivo - 4), min(int(PROTO_FULL), objetivo + 4) + 1):
        compare = (m * PWM_COUNTS + 7199) // int(PROTO_FULL)
        if compare == cuenta:
            return m / PROTO_FULL, m
    # Fallback: la cuenta mas cercana
    m = max(0, min(int(PROTO_FULL), objetivo))
    return m / PROTO_FULL, m


def enviar_stop(com):
    """Comando de parada directo, por si el modelo no esta activo."""
    try:
        k32 = ctypes.windll.kernel32
        port = f"\\\\.\\COM{com}".encode()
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
        self.signo_rpm = 1.0   # +1 o -1: se fija al detectar el arranque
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

    def medir_rpm(self, duracion=0.4, intervalo=0.02):
        vals = []
        t0 = time.monotonic()
        while time.monotonic() - t0 < duracion:
            vals.append(self.rpm())
            time.sleep(intervalo)
        if not vals:
            return 0.0, 0.0
        return (self.signo_rpm * float(np.mean(vals)),
                float(np.std(vals)))

    def medir_voltaje(self, duracion=0.5, intervalo=0.05):
        """Media y desviacion de la tension del bus (V).

        El firmware manda una trama 0x42 cada 100 ms; promediar 0.5 s
        promedia tambien el rizado del puente rectificador.
        """
        vals = []
        t0 = time.monotonic()
        while time.monotonic() - t0 < duracion:
            vals.append(self.voltaje())
            time.sleep(intervalo)
        if not vals:
            return 0.0, 0.0
        return float(np.mean(vals)), float(np.std(vals))

    def cerrar(self):
        self._target = 0.0
        time.sleep(0.35)          # que el firmware reciba duty 0
        self._stop.set()
        self._thread.join(timeout=3.0)
        if self._thread.is_alive():
            print("  ADVERTENCIA: el hilo HIL no termino a tiempo.")
        try:
            self.m.cerrar_hw()
        except Exception:
            pass


def esperar_reposo(ses, umbral=5.0, quieto_s=1.0, max_s=8.0):
    """Espera a que el motor quede realmente parado antes de rampar."""
    t0 = time.monotonic()
    estable = 0.0
    while time.monotonic() - t0 < max_s:
        if abs(ses.rpm()) < umbral:
            estable += 0.02
            if estable >= quieto_s:
                return True
        else:
            estable = 0.0
        time.sleep(0.02)
    print("  ADVERTENCIA: el motor no se detuvo del todo antes de la rampa.")
    return False


def buscar_arranque(ses, signo, inicio_pct, fin_pct, tasa_pct_s,
                    umbral_rpm=25.0):
    """Rampa lenta; devuelve la cuenta donde el motor empieza a girar."""
    ses.poner_cuenta(0, signo)
    print("\nEsperando a que el motor quede quieto...")
    esperar_reposo(ses)
    c_ini = pct_a_cuenta(inicio_pct)
    c_fin = pct_a_cuenta(fin_pct)
    tasa_c = tasa_pct_s / 100.0 * PWM_COUNTS
    print(f"\nBuscando arranque: rampa {inicio_pct:.1f}% -> {fin_pct:.1f}% "
          f"a {tasa_pct_s:.2f}%/s")
    print(f"Resolucion: 1 cuenta = {100.0 / PWM_COUNTS:.4f}%")

    t0 = time.monotonic()
    hist = deque()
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
            hist.popleft()
        media = sum(r for _, r in hist) / max(len(hist), 1)
        if t - ultimo_print > 0.5:
            print(f"\r  PWM={cuenta_a_pct(c):6.3f}%  "
                  f"cuenta={c:4d}  RPM={rpm:8.2f}   ", end="", flush=True)
            ultimo_print = t

        if abs(media) > umbral_rpm:
            if mov_desde is None:
                mov_desde = t
                primera_c = c
                ses.signo_rpm = 1.0 if media > 0 else -1.0
            if t - mov_desde > 0.25:
                print()
                if primera_c <= c_ini + 2:
                    print("  AVISO: ya habia movimiento al inicio de la "
                          "rampa; el motor no estaba quieto.")
                print(f"  ARRANQUE detectado en "
                      f"{cuenta_a_pct(primera_c):.3f}% "
                      f"(cuenta {primera_c}/{PWM_COUNTS}, RPM~{media:.1f})")
                return primera_c
        else:
            mov_desde = None
            primera_c = None

        if c >= c_fin:
            print()
            print("  No se detecto movimiento antes del final de la rampa.")
            return None
        time.sleep(0.01)


def asegurar_giro(ses, signo, cuenta, margen_c=96):
    """Sube el duty hasta que el motor quede claramente girando."""
    c = cuenta
    for intento in range(12):
        ses.poner_cuenta(c, signo)
        time.sleep(0.9)
        rpm, _ = ses.medir_rpm(0.35)
        print(f"  Verificando giro: PWM={cuenta_a_pct(c):.3f}%  "
              f"RPM={rpm:.1f}")
        if rpm > 35.0:
            return c
        c += margen_c
        if c > PWM_COUNTS:
            return PWM_COUNTS
    return c


def pedir_voltaje(filas, rpm):
    """Pide el voltaje medido.

    Devuelve float, None (omitir), "q" (terminar) o "r" (remedir RPM).
    """
    if AUTO:
        return None

    # Prediccion con los puntos ya validos: sirve para detectar erratas
    pred = None
    if len(filas) >= 3:
        r = np.array([f[1] for f in filas], dtype=float)
        v = np.array([np.nan if f[3] is None else f[3] for f in filas],
                     dtype=float)
        ok = np.isfinite(v)
        if ok.sum() >= 3 and np.ptp(r[ok]) > 1.0:
            p = np.polyfit(r[ok], v[ok], 1)
            pred = float(np.polyval(p, rpm))

    if pred is not None:
        print(f"  (esperado ~{pred:.3f} V para {rpm:.0f} RPM)")

    while True:
        try:
            s = input("  Voltaje [V]  Enter=omitir  r=remedir  q=terminar: "
                      ).strip()
        except EOFError:
            return "q"
        if s.lower() == "q":
            return "q"
        if s.lower() == "r":
            return "r"
        if not s:
            return None
        try:
            v = float(s.replace(",", "."))
        except ValueError:
            print("  Valor no valido. Ejemplo: 1.234")
            continue
        if pred is not None and abs(v - pred) > max(0.05, 0.30 * abs(pred)):
            print(f"  AVISO: se aparta mucho de lo esperado ({pred:.3f} V).")
            if input("  ¿Guardar igual? [s/N]: ").strip().lower() != "s":
                continue
        return v


def guardar_y_graficar(filas, sentido, etiqueta):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = os.path.join(OUT_DIR, f"caracterizacion_{etiqueta}_{ts}")
    csv_path = base + ".csv"
    png_path = base + ".png"

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["punto", "cuenta_pwm", "pwm_pct", "rpm_media",
                    "rpm_std", "voltaje_V", "sentido"])
        for i, (c, rpm, std, v) in enumerate(filas, 1):
            w.writerow([i, c, f"{cuenta_a_pct(c):.5f}",
                        f"{rpm:.3f}", f"{std:.3f}",
                        "" if v is None else f"{v:.6f}", sentido])

    rpm = np.array([f[1] for f in filas], dtype=float)
    pct = np.array([cuenta_a_pct(f[0]) for f in filas], dtype=float)
    volt = np.array([np.nan if f[3] is None else f[3] for f in filas],
                    dtype=float)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    ax = axes[0]
    ax.plot(pct, rpm, marker="o", ms=3, lw=1.2)
    ax.set_xlabel("PWM (%)")
    ax.set_ylabel("Velocidad (RPM)")
    ax.set_title("RPM vs PWM")
    ax.grid(True)

    ax = axes[1]
    ok = np.isfinite(volt)
    if ok.any():
        ax.plot(volt[ok], rpm[ok], marker="o", ms=3, lw=1.2,
                label="medido")
        if ok.sum() >= 2:
            p = np.polyfit(volt[ok], rpm[ok], 1)
            x = np.linspace(volt[ok].min(), volt[ok].max(), 100)
            ax.plot(x, np.polyval(p, x), "--", lw=1,
                    label=f"RPM = {p[0]:.1f}*V + {p[1]:.1f}")
            ax.legend(fontsize=8)
        ax.set_xlabel("Voltaje generado (V)")
        ax.set_ylabel("Velocidad (RPM)")
        ax.set_title("RPM vs voltaje en vacio")
        ax.grid(True)
    else:
        ax.text(0.5, 0.5, "Sin datos de voltaje", ha="center",
                va="center", transform=ax.transAxes)
        ax.set_axis_off()
    plt.tight_layout()
    plt.savefig(png_path, dpi=140)
    plt.close(fig)

    print(f"\nCSV: {csv_path}")
    print(f"PNG: {png_path}")

    if ok.sum() >= 2:
        p = np.polyfit(rpm[ok], volt[ok], 1)
        v_pred = np.polyval(p, rpm[ok])
        ss_res = float(np.sum((volt[ok] - v_pred) ** 2))
        ss_tot = float(np.sum((volt[ok] - np.mean(volt[ok])) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
        ke_v_rpm = p[0]
        ke_si = ke_v_rpm * 60.0 / (2.0 * math.pi)
        print("\nAjuste V = a*RPM + b (todos los puntos):")
        print(f"  a = {ke_v_rpm:.6f} V/RPM")
        print(f"  b = {p[1]:.6f} V")
        print(f"  Ke = {ke_si:.6f} V/(rad/s)  = {ke_si * 1000.0:.3f} mV/(rad/s)")
        print(f"  R^2 = {r2:.5f}   (n={int(ok.sum())})")
        print(f"  RPM max = {rpm[ok].max():.1f}   "
              f"V max = {volt[ok].max():.3f} V")

        # Segundo ajuste descartando la zona de baja velocidad (stick-slip)
        ok2 = ok & (rpm >= 200.0)
        if int(ok2.sum()) >= 3:
            p2 = np.polyfit(rpm[ok2], volt[ok2], 1)
            v2 = np.polyval(p2, rpm[ok2])
            sr = float(np.sum((volt[ok2] - v2) ** 2))
            st = float(np.sum((volt[ok2] - np.mean(volt[ok2])) ** 2))
            r22 = 1.0 - sr / st if st > 0 else float("nan")
            ke2 = p2[0] * 60.0 / (2.0 * math.pi)
            print(f"\nAjuste solo con RPM >= 200 (recomendado):")
            print(f"  a = {p2[0]:.6f} V/RPM   b = {p2[1]:.6f} V")
            print(f"  Ke = {ke2:.6f} V/(rad/s)   R^2 = {r22:.5f} "
                  f"(n={int(ok2.sum())})")
            print(f"  Kt = {ke2:.6f} N*m/A  (misma constante en el motor)")
            if p2[0] > 0:
                print(f"  RPM por voltio = {1.0 / p2[0]:.1f}")
    return csv_path, png_path


def main():
    print("=" * 62)
    print(" Caracterizacion motor DC acoplado a generador DC")
    print("=" * 62)
    print(f"PWM: {PWM_COUNTS + 1} pasos (0..{PWM_COUNTS}), "
          f"resolucion {100.0 / PWM_COUNTS:.4f}%")
    print("El motor va a girar. Sujeta bien el conjunto y revisa el")
    print("rango del multimetro antes de continuar.\n")

    com = preguntar("Puerto COM", int(os.environ.get("HIL_COM", "7")), int)
    sentido = preguntar("Sentido (1=adelante, -1=atras)", 1, int)
    if sentido not in (1, -1):
        sentido = 1
    max_pct = preguntar("PWM maximo (%)",
                        float(os.environ.get("HIL_MAX_PCT", "100.0")), float)
    paso_c = preguntar("Paso entre puntos (cuentas PWM, 1=maxima "
                       "resolucion, 48=0.5%)",
                       int(os.environ.get("HIL_STEP", "48")), int)
    paso_c = max(1, paso_c)
    asentar = preguntar("Tiempo de estabilizacion por punto (s)",
                        float(os.environ.get("HIL_SETTLE", "1.5")), float)
    inicio_rampa = preguntar("Inicio de la rampa de busqueda (%)",
                             float(os.environ.get("HIL_RAMP_START", "60.0")),
                             float)
    fin_rampa = preguntar("Fin de la rampa de busqueda (%)",
                          float(os.environ.get("HIL_RAMP_END", "80.0")),
                          float)
    tasa_rampa = preguntar("Velocidad de la rampa (%/s)",
                           float(os.environ.get("HIL_RAMP_RATE", "1.0")),
                           float)
    arranque_pct = preguntar("Arranque ya conocido (%, 0=buscar)",
                             float(os.environ.get("HIL_START_PCT", "0")),
                             float)

    c_max = pct_a_cuenta(max_pct)
    print(f"\nCOM{com}  sentido={sentido}  max={cuenta_a_pct(c_max):.2f}%")
    print(f"Paso={paso_c} cuentas ({cuenta_a_pct(paso_c):.4f}%)")

    ses = None
    filas = []
    try:
        ses = SesionHIL(com)
        usar_ina = ses.esperar_ina(7.0)
        if usar_ina:
            print("  INA226 OK: el voltaje del puente se lee automaticamente.")
        else:
            print("  AVISO: el INA226 no responde (no llegan tramas 0x42/0xFE).")
            print("         Se pedira el voltaje a mano en cada punto.")
        if arranque_pct > 0.0:
            c_arranque = pct_a_cuenta(arranque_pct)
            print(f"\nArranque dado por el usuario: "
                  f"{cuenta_a_pct(c_arranque):.3f}% "
                  f"(cuenta {c_arranque})")
        else:
            c_arranque = buscar_arranque(ses, sentido, inicio_rampa,
                                        fin_rampa, tasa_rampa)
        if c_arranque is None:
            print("No se pudo determinar el arranque. Se cancela.")
            return 1

        c_inicio = asegurar_giro(ses, sentido, c_arranque + 48)
        if c_inicio >= c_max:
            print("El arranque ya esta en el maximo; no hay curva.")
            return 1

        puntos = list(range(c_inicio, c_max + 1, paso_c))
        if puntos[-1] != c_max:
            puntos.append(c_max)
        if AUTO:
            puntos = puntos[:max(1, AUTO_POINTS)]

        print(f"\nCurva: {len(puntos)} puntos desde "
              f"{cuenta_a_pct(c_inicio):.3f}% hasta "
              f"{cuenta_a_pct(c_max):.3f}%")
        if len(puntos) > 200 and not AUTO:
            print("  ADVERTENCIA: son muchos puntos para medir a mano.")
            if input("  ¿Continuar? [S/n]: ").strip().lower() == "n":
                return 0
        if not usar_ina:
            print("  En cada punto mide el voltaje del generador y "
                  "escribelo.\n")

        for i, c in enumerate(puntos, 1):
            if ses._error is not None:
                raise RuntimeError(ses._error)
            ses.poner_cuenta(c, sentido)
            time.sleep(max(0.2, asentar))
            rpm, std = ses.medir_rpm(0.40)
            print(f"Punto {i:3d}/{len(puntos)}  "
                  f"PWM={cuenta_a_pct(c):7.3f}%  cuenta={c:4d}  "
                  f"RPM={rpm:8.2f} +/- {std:5.2f}", flush=True)
            if usar_ina:
                v, vstd = ses.medir_voltaje(0.5)
                print(f"    Vbus = {v:.4f} +/- {vstd:.4f} V", flush=True)
            else:
                while True:
                    v = pedir_voltaje(filas, rpm)
                    if v == "r":
                        rpm, std = ses.medir_rpm(0.40)
                        print(f"    re-medido: RPM={rpm:8.2f} +/- {std:5.2f}")
                        continue
                    break
                if v == "q":
                    print("  Terminado por el usuario.")
                    break
            filas.append((c, rpm, std, v))
            if v is not None:
                extra = f"   V/RPM = {v / rpm:.6f}" if rpm else ""
                print(f"    guardado: {v:.4f} V{extra}")

        if filas:
            guardar_y_graficar(filas, sentido,
                               "adelante" if sentido > 0 else "atras")
        else:
            print("No se registraron puntos.")
        return 0
    except KeyboardInterrupt:
        print("\nInterrumpido por el usuario.")
        if filas:
            print("Guardando los puntos medidos hasta ahora...")
            guardar_y_graficar(filas, sentido,
                               "parcial" if sentido > 0 else "parcial_atras")
        return 1
    finally:
        if ses is not None:
            print("Deteniendo motor y cerrando puerto...")
            ses.cerrar()
        else:
            enviar_stop(com)
        print("Listo.")


if __name__ == "__main__":
    sys.exit(main())
