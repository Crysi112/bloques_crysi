import csv
from collections import deque
from datetime import datetime
import select
import socket
import struct
import sys
import threading
import traceback
import time

import numpy as np
import pyqtgraph as pg
import serial
from serial.tools import list_ports

try:
    from PyQt6 import QtCore, QtWidgets
except ImportError:
    from PySide6 import QtCore, QtWidgets

# ==================== Configuracion Hardware ====================
DEFAULT_PORT = "COM9"
BAUDRATE     = 460800   # firmware CH32: telemetria 2 kHz con lineas de 14 chars
RIGOL_IP     = "192.168.1.9"
RIGOL_PORT   = 5555

# ==================== Opcodes y Comandos VM ====================
OP_BOOST_STEP = 0x09
OP_HALT       = 0xFF

CMD_LOAD      = 0x01
CMD_SET_REG   = 0x02
CMD_CTRL      = 0x03

# ==================== Parametros del Convertidor Boost ====================
TS_US     = 5.0         # Paso del solver en CH32V203: 5 us (200 kHz)
TS        = TS_US * 1e-6
DT_TEL    = 0.0005      # Telemetria UART cada 0.5 ms (2 kHz, TELEM_PERIOD_US=500)
VOUT_DAC_TAU = 0.0      # sin filtro: el DAC reproduce el transitorio real

L_VAL     = 2.2e-3      # 2.2 mH
C_VAL     = 220e-6      # 220 uF
R_INIT    = 20.0        # 20.0 Ohm
RL_INIT   = 0.5         # 0.5 Ohm ESR inductor + MOSFET
VIN_INIT  = 12.0        # 12.0 V
DUTY_INIT = 0.50        # 50%
PWM_FREQ  = 10000       # 10 kHz

# Escalas maximas del DAC (PA0 y PA1)
VOUT_MAX_DAC = 40.0     # 40 V -> 100% duty DAC
IL_MAX_DAC   = 10.0     # 10 A -> 100% duty DAC
VDD_DAC      = 3.32     # Tension real medida en riel de salida del CH32/GS8552

# Ventana de captura transitoria: 150 muestras * 1.2 ms = 180 ms
TRANSIENT_SAMPLES = 150

# Captura determinista de cada escalon: SINGLE + memoria profunda + RAW.
# Con 100k puntos y 10 ms/div el DHO802 entrega 2 us/muestra (50x mejor que
# los 100 us/muestra de :WAV:MODE NORM). El disparo queda en t=0 y el cuadro
# se congela en STOP, asi que no hay respuestas "con un cuadro de retraso".
CAPTURE_TIME_SCALE = 0.01
CAPTURE_MDEP       = "100K"
CAPTURE_POINTS     = 100_000
# Ventana que se guarda/dibuja alrededor del escalon (el cuadro completo es
# -60..+140 ms; recortamos para que el CSV no pese 6 MB por paso).
CAPTURE_PRE_S      = 0.012
CAPTURE_POST_S     = 0.060

# El escalon del CH32 dura ~15 ms: para el visor en vivo se usa 10 ms/div.
STREAM_TIME_SCALE = 0.01

# Periodo de sondeo del DHO802 en adquisicion continua (osciloscopio en RUN).
# El DHO802 entrega la ultima adquisicion con :WAV:DATA? sin necesidad de STOP.
STREAM_INTERVAL = 0.20

# El firmware HIL actual no aplica la caida de ESR del inductor en OP_BOOST_STEP
# (regs[8] se envia pero no se usa). El modelo por defecto reproduce al MCU;
# activar SIM_ESR solo para comparar con el convertidor fisico ideal.
SIM_ESR = False


def to_q16(val: float) -> int:
    q = int(round(val * 65536.0))
    return max(-2147483648, min(2147483647, q))


def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= (b << 8)
        for _ in range(8):
            crc = (((crc << 1) ^ 0x1021) & 0xFFFF) if (crc & 0x8000) else ((crc << 1) & 0xFFFF)
    return crc


def simulate_boost_theoretical(
    vin: float,
    duty: float,
    r_load: float,
    r_esr: float,
    t_total: float = 0.180,
    use_esr: bool = SIM_ESR,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Simulacion exacta paso a paso (Ts = 5 us -> 36,000 puntos en 180 ms)
    con la misma dinamica discreta que ejecuta el CH32V203C8T6.

    use_esr=False reproduce al firmware actual (ignora regs[8] = ESR).
    """
    steps = max(100, int(round(t_total / TS)))
    t_arr = np.arange(steps, dtype=np.float64) * TS
    v_arr = np.empty(steps, dtype=np.float64)
    i_arr = np.empty(steps, dtype=np.float64)

    ts_l = TS / L_VAL
    ts_c = TS / C_VAL
    ts_rc = TS / (max(0.1, r_load) * C_VAL)
    pwm_steps = max(1, int(round((1.0 / PWM_FREQ) / TS)))
    on_steps = int(round(pwm_steps * duty))

    vout = 0.0
    il = 0.0
    for k in range(steps):
        gate = (k % pwm_steps) < on_steps
        v_esr = il * r_esr if use_esr else 0.0
        di = (vin - v_esr - (0.0 if gate else vout)) * ts_l
        il += di
        if il < 0.0:
            il = 0.0

        dv = (0.0 if gate else il) * ts_c - vout * ts_rc
        vout += dv
        if vout < 0.0:
            vout = 0.0

        v_arr[k] = vout
        i_arr[k] = il

    return t_arr, v_arr, i_arr


def simulate_boost_load_step(
    vin: float,
    duty: float,
    r_before: float,
    r_after: float,
    r_esr: float = 0.0,
    t_pre: float = 0.020,
    t_post: float = 0.160,
    use_esr: bool = SIM_ESR,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Teorico de un escalon de carga: el convertidor arranca en regime
    permanente con r_before y cambia a r_after en t=0 (instante del disparo
    del osciloscopio). t_pre replica los 20 ms pre-disparo del DHO802.
    """
    n_pre = max(1, int(round(t_pre / TS)))
    n_post = max(100, int(round(t_post / TS)))
    ts_l = TS / L_VAL
    ts_c = TS / C_VAL
    pwm_steps = max(1, int(round((1.0 / PWM_FREQ) / TS)))
    on_steps = int(round(pwm_steps * duty))
    vout = vin / max(0.05, 1.0 - duty)
    il = vout / (max(0.05, 1.0 - duty) * max(0.1, r_before))

    v_arr = np.empty(n_pre + n_post, dtype=np.float64)
    i_arr = np.empty(n_pre + n_post, dtype=np.float64)
    for k in range(n_pre + n_post):
        r_load = r_before if k < n_pre else r_after
        gate = (k % pwm_steps) < on_steps
        v_esr = il * r_esr if use_esr else 0.0
        il += (vin - v_esr - (0.0 if gate else vout)) * ts_l
        if il < 0.0:
            il = 0.0
        vout += (0.0 if gate else il) * ts_c - vout * (TS / (max(0.1, r_load) * C_VAL))
        if vout < 0.0:
            vout = 0.0
        v_arr[k] = vout
        i_arr[k] = il

    # El Vout medido sale por DAC con filtro de reconstruccion: el ripple y
    # el hundimiento rapido del modelo no llegan al osciloscopio. Suavizamos
    # SOLO la curva teorica dibujada (la dinamica de il no se toca).
    if VOUT_DAC_TAU > 0.0:
        alpha = TS / (VOUT_DAC_TAU + TS)
        filtrado = float(v_arr[0])
        for k in range(1, len(v_arr)):
            filtrado += alpha * (float(v_arr[k]) - filtrado)
            v_arr[k] = filtrado

    t_arr = (np.arange(n_pre + n_post, dtype=np.float64) - n_pre) * TS
    return t_arr, v_arr, i_arr


def align_capture_to_theory(
    t: np.ndarray,
    v: np.ndarray,
    i: np.ndarray,
    teo_t: np.ndarray,
    teo_v: np.ndarray,
    teo_i: np.ndarray,
    max_shift_s: float = 0.005,
) -> float:
    """
    Busca el retardo entre el disparo del DHO802 y el arranque real del HIL.

    El disparo por flanco suele caer ~1 ms despues de que el boost empieza,
    asi que t=0 del preambulo NO es t=0 de la simulacion. Se minimiza el error
    normalizado en la ventana transitoria; devuelve delta tal que
    t_hil = t_dho + delta.
    """
    if len(t) < 10 or len(teo_t) < 10:
        return 0.0

    step = float(np.median(np.diff(t)))
    if step <= 0 or not np.isfinite(step):
        return 0.0

    t_end = min(float(t[-1]), float(teo_t[-1]), 0.050)
    mask = (t >= 0.0) & (t <= t_end)
    if np.count_nonzero(mask) < 10:
        return 0.0

    t_cmp = t[mask]
    v_cmp = v[mask]
    i_cmp = i[mask]
    best_err = np.inf
    best_delta = 0.0

    for delta in np.arange(-max_shift_s, max_shift_s + step * 0.5, step):
        v_teo = np.interp(t_cmp + delta, teo_t, teo_v, left=0.0, right=teo_v[-1])
        i_teo = np.interp(t_cmp + delta, teo_t, teo_i, left=0.0, right=teo_i[-1])
        err = 0.5 * np.mean(((v_cmp - v_teo) / 10.0) ** 2)
        err += 0.5 * np.mean(((i_cmp - i_teo) / 5.0) ** 2)
        if err < best_err:
            best_err = err
            best_delta = float(delta)

    return best_delta


def align_step_to_theory(
    t_meas: np.ndarray,
    i_meas: np.ndarray,
    teo_t: np.ndarray,
    teo_i: np.ndarray,
    max_shift_s: float = 0.010,
) -> tuple[float, bool]:
    """
    Alinea un escalon medido (iL) al escalon teorico usando correlacion de forma.
    Devuelve (delta_t, ok) donde t_aligned = t_meas + delta_t.

    El escalon teorico en simulate_boost_load_step tiene t=0 exactamente en el
    cambio de carga (indice n_pre). Buscamos el cruce real en la medicion y
    lo alineamos a t=0 teorico.
    """
    if len(t_meas) < 20 or len(teo_t) < 20:
        return 0.0, False

    # Nivel pre/post en la medicion (ventanas anchas para robustez)
    n = max(10, len(i_meas) // 20)
    pre_meas = float(np.median(i_meas[:n]))
    post_meas = float(np.median(i_meas[-n:]))
    if abs(post_meas - pre_meas) < 0.2:
        return 0.0, False

    # Cruce del punto medio en la medicion
    mitad = 0.5 * (pre_meas + post_meas)
    cand = np.where((i_meas[:-1] - mitad) * (i_meas[1:] - mitad) <= 0)[0]
    if not len(cand):
        return 0.0, False

    # El mejor cruce: vecindarios parecen mas al pre/post real
    nw = max(5, n // 3)
    best_k, best_score = None, np.inf
    for k in cand:
        if k < nw or k >= len(i_meas) - nw:
            continue
        antes = float(np.median(i_meas[k - nw:k + 1]))
        despues = float(np.median(i_meas[k + 1:k + 1 + nw]))
        score = abs(antes - pre_meas) + abs(despues - post_meas)
        if score < best_score:
            best_score, best_k = score, int(k)

    if best_k is None:
        return 0.0, False

    # En el teorico, t=0 esta exactamente en el cambio de carga (n_pre).
    # simulate_boost_load_step devuelve t con t[0] = -t_pre, t[n_pre] = 0.
    # El maximo di/dt esta cerca de t=0 pero no exacto. Usamos t=0 directo.
    t_step_teo = 0.0

    # Delta para llevar el cruce medido a t=0 teorico
    delta = t_step_teo - float(t_meas[best_k])

    # Ajuste fino por correlacion de forma en ventana +-30 ms del escalon
    step_dt = float(np.median(np.diff(t_meas)))
    if step_dt > 0:
        sel = (t_meas + delta >= -0.005) & (t_meas + delta <= 0.035)
        if np.count_nonzero(sel) >= 10:
            tc = t_meas[sel] + delta
            ic = i_meas[sel] - float(np.mean(i_meas[sel]))
            best_fine, best_err = 0.0, np.inf
            for d_fine in np.arange(-0.015, 0.015 + step_dt * 0.5, step_dt):
                iteo = np.interp(tc + d_fine, teo_t, teo_i, left=float(teo_i[0]), right=float(teo_i[-1]))
                iteo = iteo - float(np.mean(iteo))
                err = float(np.mean((ic - iteo) ** 2))
                if err < best_err:
                    best_err, best_fine = err, float(d_fine)
            delta += best_fine

    return delta, True


def _step_onset_time(t: np.ndarray, y: np.ndarray, frac: float = 0.15):
    """Primer instante en que la senal se separa del nivel previo.

    Se suaviza ~1 ms para eliminar el ripple de conmutacion del boost (10 kHz)
    y se busca el primer cruce del `frac` del escalon total. Devuelve
    (t_onset, pre, post) o (None, pre, post).
    """
    n = len(y)
    if n < 40:
        return None, 0.0, 0.0
    k = max(10, n // 20)
    pre = float(np.median(y[:k]))
    post = float(np.median(y[-k:]))
    d = post - pre
    if not np.isfinite(d) or abs(d) < 1e-9:
        return None, pre, post
    signo = 1.0 if d > 0 else -1.0
    dt = float(np.median(np.diff(t))) if len(t) > 1 else 0.0
    if dt <= 0:
        return None, pre, post
    w = max(3, int(round(0.001 / dt)))
    if w % 2 == 0:
        w += 1
    if w >= n:
        w = max(3, (n // 2) | 1)
    # Media movil con relleno por el borde: np.convolve(..., "same") rellena
    # con ceros y el primer punto parecia un escalon gigante.
    pad = w // 2
    yp = np.pad(y, pad, mode="edge")
    ys = np.convolve(yp, np.ones(w) / w, "valid")
    cruces = np.where((ys - pre) * signo >= frac * abs(d))[0]
    if not len(cruces):
        return None, pre, post
    return float(t[int(cruces[0])]), pre, post


def align_step_onset(
    t_meas: np.ndarray,
    i_meas: np.ndarray,
    teo_t: np.ndarray,
    teo_i: np.ndarray,
    frac: float = 0.15,
) -> tuple[float, bool]:
    """Alinea el INICIO del escalon medido con el inicio del teorico (t=0).

    A diferencia de align_step_to_theory (que alinea el cruce del punto medio),
    esto deja el cambio de carga en t=0, que es donde el modelo lo tiene.
    """
    t_m, pre_m, post_m = _step_onset_time(t_meas, i_meas, frac)
    t_t, pre_t, post_t = _step_onset_time(teo_t, teo_i, frac)
    if t_m is None or t_t is None:
        return 0.0, False
    if abs(post_m - pre_m) < 0.2 or abs(post_t - pre_t) < 0.2:
        return 0.0, False
    if (post_m - pre_m) * (post_t - pre_t) <= 0:
        return 0.0, False
    return float(t_t - t_m), True


def build_boost_load_frame(vin: float, r_load: float, r_esr: float) -> bytes:
    consts = [
        0,
        to_q16(1.0),
        0,
        0,
        to_q16(vin),
        to_q16(TS / L_VAL),
        to_q16(TS / C_VAL),
        to_q16(TS / (r_load * C_VAL)),
        to_q16(r_esr),
    ]
    ops = [
        (OP_BOOST_STEP << 24) | (64 << 16) | (4 << 8) | 0,
        (OP_HALT << 24),
    ]

    arr144 = int(round(144.0 * TS_US)) - 1  # 719
    payload = bytearray()
    payload += struct.pack(
        "<BBHBiBiBB",
        len(consts),
        len(ops),
        arr144,
        64,
        to_q16(511.0 / VOUT_MAX_DAC),
        65,
        to_q16(511.0 / IL_MAX_DAC),
        64,
        65,
    )
    for c in consts:
        payload += struct.pack("<i", c)
    for op in ops:
        payload += struct.pack("<I", op)

    crc = crc16_ccitt(payload)
    frame = bytearray([0xAA, 0x55, CMD_LOAD])
    frame += struct.pack("<H", len(payload) + 2)
    frame += payload
    frame += struct.pack("<H", crc)
    return bytes(frame)


def build_set_reg_frame(reg_idx: int, val: float) -> bytes:
    return bytes([0xAA, 0x55, CMD_SET_REG, reg_idx]) + struct.pack("<i", to_q16(val))


def build_ctrl_frame(sub: int) -> bytes:
    return bytes([0xAA, 0x55, CMD_CTRL, sub])


def build_pwm_frame(freq_hz: float, duty: float) -> bytes:
    arr144 = max(10, int(round(144_000_000.0 / freq_hz)) - 1)
    ccr144 = int(round((arr144 + 1) * max(0.0, min(0.90, duty))))
    return bytes([0xAA, 0x55, CMD_CTRL, 3]) + struct.pack("<HH", arr144, ccr144)


# ==================== Cliente SCPI Rigol DHO802 (LAN) ====================
class RigolDHO802Client:
    def __init__(self, ip: str = RIGOL_IP, port: int = RIGOL_PORT, timeout: float = 3.0):
        self.ip = ip
        self.port = port
        self.timeout = timeout
        self._stream_sock: socket.socket | None = None
        self._stream_pre: str | None = None
        self._last_ch1: np.ndarray | None = None
        # Socket dedicado a la captura SINGLE (se mantiene durante el barrido).
        self._cap_sock: socket.socket | None = None
        self._cap_pre: str | None = None

    def _recv_exact(self, sock: socket.socket, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Conexion cerrada por el DHO802")
            buf.extend(chunk)
        return bytes(buf)

    def _recv_line(self, sock: socket.socket) -> str:
        buf = bytearray()
        while True:
            b = self._recv_exact(sock, 1)
            if b == b"\n":
                return buf.decode("ascii", errors="ignore").strip()
            if b != b"\r":
                buf.extend(b)

    def _pending_bytes(self, sock: socket.socket, wait: float = 0.15) -> bool:
        """Descarta datos pendientes y dice si habia algo en la cola."""
        anterior = sock.gettimeout()
        sock.settimeout(wait)
        hubo = False
        try:
            while sock.recv(65536):
                hubo = True
        except Exception:
            pass
        finally:
            sock.settimeout(anterior)
        return hubo

    def _flush_sock(self, sock: socket.socket, wait: float = 0.03):
        """Descarta respuestas pendientes antes de una consulta SCPI."""
        anterior = sock.gettimeout()
        sock.settimeout(wait)
        try:
            while True:
                if not sock.recv(4096):
                    break
        except Exception:
            pass
        finally:
            sock.settimeout(anterior)

    def wait_ready(self, max_attempts: int = 40) -> bool:
        """Descarta respuestas colgadas hasta que una conexion responda *IDN?.

        El DHO802 entrega la respuesta pendiente mas antigua al primer socket
        que se conecta. Por eso primero leemos sin enviar nada; solo cuando la
        conexion esta limpia hacemos una unica consulta de identificacion.
        """
        for _ in range(max_attempts):
            # Cada conexion consume UNA respuesta pendiente. Enviamos una
            # unica consulta y leemos exactamente una linea: si no es el IDN,
            # era una respuesta atrasada y seguimos con otra conexion.
            with socket.create_connection(
                (self.ip, self.port), timeout=max(1.0, self.timeout)
            ) as sock:
                sock.settimeout(max(1.0, self.timeout))
                try:
                    sock.sendall(b"*IDN?\n")
                    time.sleep(0.15)
                    # El DHO802 duplica la respuesta: hay que leer todas.
                    if any("RIGOL" in x for x in self._collect_lines(sock)):
                        return True
                except Exception:
                    pass
        return False

    def _resync(self, sock: socket.socket) -> bool:
        """Comprueba el equipo con UNA sola consulta (sin llenar su cola)."""
        sock.sendall(b"*IDN?\n")
        time.sleep(0.15)
        return any("RIGOL" in x for x in self._collect_lines(sock))

    def _collect_lines(self, sock: socket.socket, wait: float = 0.5) -> list[str]:
        """Lee todas las lineas SCPI pendientes (descarta respuestas viejas)."""
        anterior = sock.gettimeout()
        sock.settimeout(wait)
        lineas: list[str] = []
        try:
            for _ in range(30):
                lineas.append(self._recv_line(sock))
        except Exception:
            pass
        finally:
            sock.settimeout(anterior)
        return lineas

    @staticmethod
    def _is_no_error(line: str) -> bool:
        txt = line.lower().replace(" ", "").replace("\r", "")
        return txt.startswith('0,"noerror"')

    def _drain_errors(self, sock: socket.socket):
        """Vacia cualquier mensaje pendiente en la cola de errores SCPI."""
        for _ in range(8):
            sock.sendall(b":SYST:ERR?\n")
            err = self._recv_line(sock)
            if err.startswith("0,") or not err:
                break

    def _try_cmd(self, sock: socket.socket, cmd: str) -> bool:
        """Envia un comando SCPI y verifica :SYST:ERR? sin abortar si no aplica."""
        sock.sendall((cmd.strip() + "\n").encode("ascii"))
        time.sleep(0.025)
        sock.sendall(b":SYST:ERR?\n")
        err = self._recv_line(sock)
        return err.startswith("0,")

    def arm_single_trigger(
        self,
        trig_channel: str = "CHAN1",
        level_v: float = 0.35,
        time_scale: float = CAPTURE_TIME_SCALE,
    ):
        """Arma el DHO802 en SINGLE y espera a que quede realmente en WAIT/AUTO."""
        with socket.create_connection((self.ip, self.port), timeout=self.timeout) as sock:
            sock.settimeout(self.timeout)
            self._drain_errors(sock)

            self._try_cmd(sock, ":STOP")
            for cmd in (f":TIM:SCAL {time_scale}", f":TIM:MAIN:SCAL {time_scale}"):
                if self._try_cmd(sock, cmd):
                    break

            for cmd in (f":TIM:OFFS {time_scale * 4.0}", f":TIM:MAIN:OFFS {time_scale * 4.0}"):
                if self._try_cmd(sock, cmd):
                    break

            # El DHO802 acepta EDGE completo; EDG devuelve -100 y era ignorado.
            self._try_cmd(sock, ":TRIG:MODE EDGE")
            self._try_cmd(sock, f":TRIG:EDGE:SOUR {trig_channel}")
            self._try_cmd(sock, ":TRIG:EDGE:SLOP POS")
            self._try_cmd(sock, f":TRIG:EDGE:LEV {level_v}")
            self._try_cmd(sock, ":TRIG:SWE SING")

            for trig_cmd in (":SING", ":SINGLE"):
                if self._try_cmd(sock, trig_cmd):
                    break

            self._drain_errors(sock)
            deadline = time.time() + 1.5
            stat = ""
            while time.time() < deadline:
                sock.sendall(b":TRIG:STAT?\n")
                stat = self._recv_line(sock).upper()
                # RUN/STOP son estados "ya disparado" o "no armado": NO validan
                # que SINGLE haya quedado armado. Solo WAIT/AUTO significan armado.
                if "WAIT" in stat or "AUTO" in stat:
                    return
                time.sleep(0.025)
            raise RuntimeError(f"DHO802 no quedo armado en SINGLE (estado={stat!r})")

    def wait_until_stopped(self, max_wait_s: float = 1.5) -> bool:
        """Espera a que el DHO802 complete la adquisicion y pase a STOP."""
        with socket.create_connection((self.ip, self.port), timeout=self.timeout) as sock:
            sock.settimeout(self.timeout)
            deadline = time.time() + max_wait_s
            while time.time() < deadline:
                sock.sendall(b":TRIG:STAT?\n")
                stat = self._recv_line(sock).upper()
                if "STOP" in stat:
                    return True
                time.sleep(0.03)
        return False

    def _read_response(self, sock: socket.socket, timeout: float | None = None):
        """Lee UNA respuesta SCPI completa: linea de texto o bloque TMC."""
        anterior = sock.gettimeout()
        sock.settimeout(timeout or max(1.0, self.timeout))
        try:
            c = self._recv_exact(sock, 1)
            if c == b"#":
                n_digits = int(self._recv_exact(sock, 1).decode("ascii"))
                n_bytes = int(self._recv_exact(sock, n_digits).decode("ascii"))
                datos = self._recv_exact(sock, n_bytes)
                self._recv_exact(sock, 1)
                return "block", datos
            buf = bytearray(c)
            while True:
                b = self._recv_exact(sock, 1)
                if b == b"\n":
                    return "line", buf.decode("ascii", errors="ignore").strip()
                if b != b"\r":
                    buf.extend(b)
        finally:
            sock.settimeout(anterior)

    def _read_available(self, sock: socket.socket, idle: float = 0.12, timeout: float | None = None):
        """Consume todas las respuestas que ya estan en el socket."""
        respuestas = []
        while select.select([sock], [], [], idle)[0]:
            respuestas.append(self._read_response(sock, timeout))
        return respuestas

    @staticmethod
    def _is_preamble(tipo: str, valor) -> bool:
        if tipo != "line":
            return False
        try:
            partes = [float(x) for x in valor.split(",")]
        except (ValueError, AttributeError):
            return False
        return len(partes) >= 10

    @staticmethod
    def _is_wave_block(tipo: str, valor) -> bool:
        return tipo == "block" and len(valor) >= 100

    def _query_valid(self, sock: socket.socket, cmd: str, predicate, tries: int = 30):
        """Envía una consulta hasta obtener una respuesta del tipo esperado.

        El DHO802 entrega primero respuestas atrasadas de sesiones anteriores;
        descartamos todo lo que no coincida con lo que pedimos.
        """
        for intento in range(tries):
            sock.sendall((cmd + "\n").encode("ascii"))
            time.sleep(0.03)
            respuestas = self._read_available(sock, idle=0.10)
            for tipo, valor in reversed(respuestas):
                if predicate(tipo, valor):
                    self._read_available(sock, idle=0.03)
                    return valor, intento
        raise ValueError(f"Sin respuesta valida para {cmd}")

    def _sync_waveform(self, sock: socket.socket):
        """Drena la cola hasta que :WAV:PRE? responda dos veces seguidas."""
        validas = 0
        pre = ""
        for _ in range(40):
            sock.sendall(b":WAV:PRE?\n")
            time.sleep(0.03)
            respuestas = self._read_available(sock, idle=0.10)
            if len(respuestas) == 1 and self._is_preamble(*respuestas[0]):
                pre = respuestas[0][1]
                validas += 1
                if validas >= 2:
                    self._read_available(sock, idle=0.12)
                    self._stream_pre = pre
                    return
            else:
                validas = 0
        raise RuntimeError("No se pudo sincronizar la cola SCPI del DHO802")

    def _read_channel_waveform(
        self, sock: socket.socket, channel: str
    ) -> tuple[np.ndarray, np.ndarray]:
        # MODE/FORM se configuran una sola vez al abrir el stream: enviarlos
        # en cada cuadro consume respuestas pendientes y desfasa la cola SCPI.
        sock.sendall(f":WAV:SOUR {channel}\n".encode("ascii"))
        time.sleep(0.02)

        pre_str, _ = self._query_valid(sock, ":WAV:PRE?", self._is_preamble)
        parts = [float(x) for x in pre_str.split(",")]
        xinc, xorig, xref = parts[4], parts[5], parts[6]
        yinc, yorig, yref = parts[7], parts[8], parts[9]
        raw_bytes, _ = self._query_valid(sock, ":WAV:DATA?", self._is_wave_block)

        raw = np.frombuffer(raw_bytes, dtype=np.uint8).astype(np.float64)
        volts = (raw - yref - yorig) * yinc
        t = xorig + (np.arange(len(volts), dtype=np.float64) - xref) * xinc
        return t, volts

    def _query_wave_block(
        self, sock: socket.socket, channel: str, idle: float = 0.12
    ) -> np.ndarray | None:
        """Pide un bloque y devuelve el ultimo bloque disponible. El DHO802
        responde con un cuadro de retraso, asi que el bloque leido corresponde
        a la consulta anterior. Devuelve None si la cola aun no lo entrego."""
        sock.sendall(f":WAV:SOUR {channel}\n".encode("ascii"))
        time.sleep(0.02)
        sock.sendall(b":WAV:DATA?\n")
        respuestas = self._read_available(sock, idle=idle)
        for tipo, valor in reversed(respuestas):
            if self._is_wave_block(tipo, valor):
                return np.frombuffer(valor, dtype=np.uint8).astype(np.float64)
        return None

    # ---------- Adquisicion continua: osciloscopio SIEMPRE en RUN ----------
    def open_stream(
        self,
        trig_channel: str = "CHAN1",
        level_v: float = 1.0,
        slope: str = "POS",
        time_scale: float = STREAM_TIME_SCALE,
    ):
        """Configura el DHO802 en RUN con barrido AUTO y deja el socket abierto."""
        sock = socket.create_connection(
            (self.ip, self.port), timeout=max(1.0, self.timeout)
        )
        sock.settimeout(max(1.0, self.timeout))
        for cmd in (
            f":TIM:SCAL {time_scale}",
            f":TIM:OFFS {time_scale * 4.0}",
            # Escala vertical conocida: si el usuario giro el knob a 50 mV/div
            # las senales salen de pantalla y VAVG/WAV devuelven 9.9e37/linea plana.
            ":CHAN1:SCAL 1.0",
            ":CHAN2:SCAL 1.0",
            ":CHAN1:OFFS 0",
            ":CHAN2:OFFS 0",
            ":TRIG:MODE EDGE",
            f":TRIG:EDGE:SOUR {trig_channel}",
            f":TRIG:EDGE:SLOP {slope}",
            f":TRIG:EDGE:LEV {level_v:.4f}",
            ":TRIG:SWE AUTO",
            ":WAV:MODE NORM",
            ":WAV:FORM BYTE",
            ":RUN",
        ):
            sock.sendall((cmd + "\n").encode("ascii"))
            time.sleep(0.025)
        # El DHO802 libera respuestas atrasadas al recibir los primeros
        # comandos; las drenamos antes de empezar a pedir forma de onda.
        self._sync_waveform(sock)
        self._stream_sock = sock
        # El DHO802 responde un cuadro despues de la consulta. Alineamos la
        # cola con dos descargas de calentamiento y guardamos el bloque CHAN1.
        self._last_ch1 = None
        self._query_wave_block(sock, "CHAN1")
        self._last_ch1 = self._query_wave_block(sock, "CHAN2")

    def configure_stream_trigger(
        self,
        level_v: float,
        slope: str = "POS",
        channel: str | None = None,
        sweep: str | None = None,
    ):
        """Cambia nivel/pendiente/barrido del trigger sin detener la adquisicion.

        `sweep` acepta "AUTO" (libre, para el visor en vivo) o "NORMAL"
        (espera el cruce: cada escalon se captura en el instante exacto).
        """
        sock = self._stream_sock
        if sock is None:
            return
        for cmd in (
            f":TRIG:EDGE:SOUR {channel}" if channel else "",
            f":TRIG:EDGE:SLOP {slope}",
            f":TRIG:EDGE:LEV {level_v:.4f}",
            f":TRIG:SWE {sweep}" if sweep else "",
            # RUN (nunca STOP) al volver a AUTO: fuerza una adquisicion nueva
            # y evita que el visor siga mostrando el cuadro retenido.
            ":RUN" if sweep and sweep.upper().startswith("AUTO") else "",
        ):
            if cmd:
                sock.sendall((cmd + "\n").encode("ascii"))
                time.sleep(0.015)

    def stream_trigger_status(self) -> str:
        """Estado del trigger usando el socket del stream (sin abrir otro)."""
        sock = self._stream_sock
        if sock is None:
            return ""
        try:
            texto, _ = self._query_valid(
                sock,
                ":TRIG:STAT?",
                lambda tipo, valor: tipo == "line" and bool(valor),
                tries=8,
            )
            return texto.upper()
        except Exception:
            return ""

    def measure_dc_raw(self, channel: str = "CHAN1") -> float | None:
        """Nivel DC descargando el bloque de forma de onda (sin VAVG).

        El DHO802 devuelve 9.9e37 en :MEAS:ITEM? cuando la medida no esta
        disponible (p.ej. tras un barrido NORMAL); la forma de onda siempre
        esta accesible y da el nivel real del canal.
        """
        sock = None
        try:
            sock = socket.create_connection(
                (self.ip, self.port), timeout=max(1.5, self.timeout)
            )
            sock.settimeout(max(1.5, self.timeout))
            for cmd in (":WAV:MODE NORM", ":WAV:FORM BYTE"):
                sock.sendall((cmd + "\n").encode("ascii"))
                time.sleep(0.03)
            self._sync_waveform(sock)
            # Primera descarga de calentamiento (cola de un cuadro de retraso).
            self._read_channel_waveform(sock, channel)
            _, volts = self._read_channel_waveform(sock, channel)
            return float(np.median(volts)) if len(volts) else None
        except (ValueError, OSError, ConnectionError, RuntimeError):
            return None
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass

    def measure_dc(self, channel: str = "CHAN1") -> float | None:
        """Nivel DC del canal: VAVG si es valido, forma de onda si no.

        VAVG se consulta por canal y no comparte el pipeline `:WAV:*` con el
        hilo del stream (la forma de onda en un segundo socket devolvia el
        bloque del OTRO canal mientras el stream estaba activo).
        """
        valor = self.measure_vavg(channel)
        if valor is not None and 0.01 < valor < 6.0:
            return float(valor)
        return self.measure_dc_raw(channel)

    def measure_live(self, channel: str = "CHAN1") -> float | None:
        """Nivel DC real en RUN/AUTO, midiendo la FORMA DE ONDA.

        Usa un socket NUEVO e independiente: el DHO802 comparte una sola
        cola SCPI para `:WAV:*` entre todas las conexiones. Si el stream
        worker estaba pidiendo CHAN1 (iL), la cola queda con bloques de CHAN1;
        al medir en otro socket se roba ese bloque y se obtiene el canal
        equivocado (CHAN1->Vout). Un socket propio evita la contaminación.
        Además fija las escalas verticales y selecciona el canal ANTES de
        sincronizar para que la preámbulo sea del canal correcto.
        """
        sock = None
        try:
            sock = socket.create_connection(
                (self.ip, self.port), timeout=max(1.5, self.timeout)
            )
            sock.settimeout(max(1.5, self.timeout))
            # Seleccionar canal ANTES de sincronizar: la preámbulo :WAV:PRE?
            # refleja el canal activo (:WAV:SOUR).
            sock.sendall((f":WAV:SOUR {channel}\n").encode("ascii"))
            time.sleep(0.02)
            for cmd in (
                ":TRIG:SWE AUTO", ":RUN",
                ":WAV:MODE NORM", ":WAV:FORM BYTE",
                # Escalas fijas conocidas: si el usuario giró el knob a 50 mV/div
                # las señales salen de pantalla y WAV devuelve 9.9e37 / línea plana.
                ":CHAN1:SCAL 1.0", ":CHAN2:SCAL 1.0",
                ":CHAN1:OFFS 0", ":CHAN2:OFFS 0",
            ):
                sock.sendall((cmd + "\n").encode("ascii"))
                time.sleep(0.03)
            time.sleep(0.20)
            self._sync_waveform(sock)
            self._read_channel_waveform(sock, channel)
            _, volts = self._read_channel_waveform(sock, channel)
            return float(np.median(volts)) if len(volts) else None
        except (ValueError, OSError, ConnectionError, RuntimeError):
            return None
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass

    def measure_vavg(self, channel: str = "CHAN1") -> float | None:
        """VAVG del canal leido directo, sin depender de la cola de WAV:DATA?.

        El DHO802 entrega la respuesta de consultas ANTERIORES: la cola va
        varias respuestas atrasada (se han visto 4 `*IDN?` pendientes de la
        conexion inicial). Con 3 consultas todavia devolvia el OTRO canal
        (CHAN1->Vout, CHAN2->iL). Se envian 10 y se toma la ultima valida,
        que ya corresponde al canal pedido.
        """
        sock = None
        try:
            sock = socket.create_connection(
                (self.ip, self.port), timeout=max(1.0, self.timeout)
            )
            sock.settimeout(max(1.0, self.timeout))
            self._flush_sock(sock, 0.20)
            vals: list[float] = []
            for _ in range(10):
                sock.sendall(f":MEAS:ITEM? VAVG,{channel}\n".encode("ascii"))
                time.sleep(0.07)
                for tipo, valor in self._read_available(sock, idle=0.12):
                    if tipo != "line" or not valor:
                        continue
                    try:
                        v = float(valor)
                    except ValueError:
                        continue
                    if 0.0 < v < 6.0:
                        vals.append(v)
            if not vals:
                return None
            # La cola va atrasada: al final las respuestas ya son del canal
            # pedido. Se exige estabilidad en las 3 ultimas para no devolver
            # una lectura del otro canal.
            cola = vals[-3:]
            if len(cola) >= 2 and (max(cola) - min(cola)) < 0.02 * max(1e-3, abs(cola[-1])):
                return float(np.median(cola))
            return float(vals[-1])
        except (ValueError, OSError, ConnectionError):
            return None
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass

    def read_stream_frame(
        self,
        swap_channels: bool = True,
        vdd: float = VDD_DAC,
        vout_max: float = VOUT_MAX_DAC,
        il_max: float = IL_MAX_DAC,
        cal_vout: float | None = None,
        cal_il: float | None = None,
    ) -> dict:
        """Descarga el ultimo cuadro del DHO802 sin STOP ni SINGLE.

        `cal_vout`/`cal_il` son ganancias medidas (unidad fisica por voltio
        del canal), calibradas contra la telemetria del CH32. Si no se dan,
        se usan las escalas nominales del DAC.
        """
        sock = self._stream_sock
        if sock is None:
            raise ConnectionError("Stream DHO802 no abierto")

        pre_str = self._stream_pre
        if pre_str is None:
            pre_str, _ = self._query_valid(sock, ":WAV:PRE?", self._is_preamble)
            self._stream_pre = pre_str
        parts = [float(x) for x in pre_str.split(",")]
        xinc, xorig, xref = parts[4], parts[5], parts[6]
        yinc, yorig, yref = parts[7], parts[8], parts[9]

        # El DHO802 responde con un cuadro de retraso. La primera lectura
        # corresponde a CHAN2 de la vuelta anterior y la segunda a la consulta
        # CHAN1 recien enviada; guardamos esta ultima para emparejar ambos
        # canales de la misma adquisicion en la siguiente llamada.
        raw_ch1 = self._last_ch1
        raw_ch2 = raw_ch1_nuevo = None
        # El DHO802 a veces tarda mas de 120 ms en soltar el bloque (esta
        # adquiriendo). Reintentar con mas tiempo evita perder el cuadro
        # disparado y no altera el trigger NORMAL.
        for espera in (0.12, 0.35, 0.60):
            raw_ch2 = self._query_wave_block(sock, "CHAN1", idle=espera)
            raw_ch1_nuevo = self._query_wave_block(sock, "CHAN2", idle=espera)
            if raw_ch2 is not None and raw_ch1_nuevo is not None:
                break
        if raw_ch2 is None or raw_ch1_nuevo is None or raw_ch1 is None:
            if raw_ch1_nuevo is not None:
                self._last_ch1 = raw_ch1_nuevo
            raise ValueError("Cuadro incompleto del DHO802 (cola SCPI)")
        self._last_ch1 = raw_ch1_nuevo

        v_ch1 = (raw_ch1 - yref - yorig) * yinc
        v_ch2 = (raw_ch2 - yref - yorig) * yinc
        n = min(len(v_ch1), len(v_ch2))
        t = xorig + (np.arange(n, dtype=np.float64) - xref) * xinc
        if swap_channels:
            v_il_raw, v_vout_raw = v_ch1, v_ch2
        else:
            v_vout_raw, v_il_raw = v_ch1, v_ch2

        # En RUN no hay tramo pre-disparo en 0 V: restar el percentil 1
        # quitaria la componente DC y 24 V se veria como 0.8 V. Aqui se usa
        # la conversion absoluta del DAC (el cero ya viene en WAV:PRE?).
        dac_corr = 512.0 / 511.0
        g_v = cal_vout if cal_vout else (vout_max / vdd) * dac_corr
        g_i = cal_il if cal_il else (il_max / vdd) * dac_corr
        vout_phys = v_vout_raw * g_v
        il_phys = v_il_raw * g_i
        return {
            "t": t,
            "vout_phys": vout_phys,
            "il_phys": il_phys,
            "v_ch1_raw": v_ch1,
            "v_ch2_raw": v_ch2,
            # Huella del cuadro: en barrido NORMAL el osciloscopio repite la
            # misma adquisicion hasta el siguiente trigger; asi se distingue
            # un cuadro nuevo del anterior sin pausar la adquisicion.
            "data_hash": hash(v_ch1.tobytes() + v_ch2.tobytes()),
            "host_t": time.monotonic(),
        }

    def close_stream(self):
        sock = self._stream_sock
        self._stream_sock = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    # ---------- Captura determinista de un escalon (SINGLE + RAW) ----------
    # El visor en vivo usa RUN/AUTO y 1000 puntos, pero para medir un escalon
    # eso es una loteria: el cuadro puede ser anterior al cambio de carga.
    # Aqui se arma SINGLE, se espera a que el disparo ocurra (STOP) y se
    # descarga la memoria completa. Con STOP los datos no cambian, asi que la
    # descarga es determinista (no hay que emparejar cuadros retrasados).
    def open_capture(self):
        """Abre el socket dedicado de captura y limpia respuestas atrasadas."""
        self.close_capture()
        # wait_ready() consume las respuestas pendientes de sesiones previas.
        self.wait_ready()
        sock = socket.create_connection(
            (self.ip, self.port), timeout=max(1.0, self.timeout)
        )
        sock.settimeout(max(1.5, self.timeout))
        self._cap_sock = sock
        self._flush_sock(sock, 0.2)
        self._sync_waveform(sock)
        self._cap_pre = self._stream_pre

    def _cap_status(self) -> str:
        sock = self._cap_sock
        if sock is None:
            return ""
        try:
            texto, _ = self._query_valid(
                sock,
                ":TRIG:STAT?",
                lambda tipo, valor: tipo == "line" and bool(valor),
                tries=6,
            )
            return texto.upper()
        except Exception:
            return ""

    def arm_capture(
        self,
        level_v: float,
        slope: str = "POS",
        trig_channel: str = "CHAN1",
        time_scale: float = CAPTURE_TIME_SCALE,
        mdepth: str = CAPTURE_MDEP,
    ) -> bool:
        """Configura y arma SINGLE; vuelve cuando el scope esta en WAIT."""
        sock = self._cap_sock
        if sock is None:
            raise ConnectionError("Captura DHO802 no abierta")
        self._flush_sock(sock, 0.15)
        for cmd in (
            ":STOP",
            f":TIM:SCAL {time_scale}",
            f":TIM:OFFS {time_scale * 4.0}",
            # Escala vertical fija: si un knob quedo en 50 mV/div las senales
            # salen de pantalla y todo se mide mal.
            ":CHAN1:SCAL 1.0",
            ":CHAN2:SCAL 1.0",
            ":CHAN1:OFFS 0",
            ":CHAN2:OFFS 0",
            ":TRIG:MODE EDGE",
            f":TRIG:EDGE:SOUR {trig_channel}",
            f":TRIG:EDGE:SLOP {slope}",
            f":TRIG:EDGE:LEV {level_v:.4f}",
            f":ACQ:MDEP {mdepth}",
            ":TRIG:SWE SING",
            ":SING",
        ):
            sock.sendall((cmd + "\n").encode("ascii"))
            time.sleep(0.02)
        # Pausa extra para que el osciloscopio aplique escalas y trigger
        time.sleep(0.15)

        deadline = time.monotonic() + 5.0
        stat = ""
        while time.monotonic() < deadline:
            stat = self._cap_status()
            if "WAIT" in stat:
                return True
            if "STOP" in stat:
                # Disparo con el nivel anterior: rearmar.
                sock.sendall(b":SING\n")
                time.sleep(0.05)
            time.sleep(0.03)
        raise RuntimeError(f"DHO802 no quedo armado (estado={stat!r})")

    def _read_raw_block(
        self, channel: str, minimo: int, timeout: float = 6.0
    ) -> bytes | None:
        """Pide :WAV:DATA? hasta recibir un bloque RAW grande.

        La cola SCPI del DHO802 va varias respuestas atrasada: tras el STOP
        quedan lineas de `:TRIG:STAT?` pendientes y el bloque puede tardar en
        llegar. Reintentar la consulta (en vez de solo leer) es lo que hace
        fiable la descarga.
        """
        sock = self._cap_sock
        if sock is None:
            raise ConnectionError("Captura DHO802 no abierta")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            sock.sendall((f":WAV:SOUR {channel}\n").encode("ascii"))
            time.sleep(0.05)
            sock.sendall(b":WAV:DATA?\n")
            t0 = time.monotonic()
            while time.monotonic() - t0 < 2.5:
                for tipo, valor in self._read_available(
                    sock, idle=0.20, timeout=6.0
                ):
                    if tipo == "block" and len(valor) >= minimo:
                        return valor
        return None

    def _download_capture_channel(self, channel: str, points: int) -> bytes:
        """Bloque RAW del canal. Se pide DOS veces: el DHO802 entrega la
        respuesta de la consulta anterior, asi que el primer bloque puede ser
        del canal previo (se veia Vout = CH1). El segundo ya es del canal
        pedido; con la adquisicion en STOP el contenido esta congelado.
        """
        sock = self._cap_sock
        if sock is None:
            raise ConnectionError("Captura DHO802 no abierta")
        minimo = max(1000, int(points * 0.5))
        # Drenar lineas atrasadas de :TRIG:STAT? antes de pedir el bloque.
        self._flush_sock(sock, 0.30)
        self._read_raw_block(channel, minimo, timeout=6.0)
        bloque = self._read_raw_block(channel, minimo, timeout=8.0)
        if bloque is None:
            raise ValueError(f"Sin bloque RAW del {channel}")
        return bloque

    def finish_capture(self, timeout_s: float = 3.0) -> dict | None:
        """Espera el STOP y descarga CH1/CH2 completos en RAW."""
        sock = self._cap_sock
        if sock is None:
            raise ConnectionError("Captura DHO802 no abierta")
        deadline = time.monotonic() + timeout_s
        stat = ""
        while time.monotonic() < deadline:
            stat = self._cap_status()
            if "STOP" in stat:
                break
            time.sleep(0.02)
        else:
            raise RuntimeError(f"DHO802 no disparo (estado={stat!r})")

        # La adquisicion ya esta congelada: descargar la memoria completa.
        time.sleep(0.08)
        self._flush_sock(sock, 0.2)
        for cmd in (":WAV:MODE RAW", ":WAV:FORM BYTE"):
            sock.sendall((cmd + "\n").encode("ascii"))
            time.sleep(0.03)
        pre_str, _ = self._query_valid(sock, ":WAV:PRE?", self._is_preamble)
        poin_txt, _ = self._query_valid(
            sock, ":WAV:POIN?", lambda t, v: t == "line" and bool(v)
        )
        try:
            points = int(float(poin_txt))
        except ValueError:
            points = CAPTURE_POINTS
        if points < 1000:
            points = CAPTURE_POINTS

        bytes1 = self._download_capture_channel("CHAN1", points)
        bytes2 = self._download_capture_channel("CHAN2", points)

        parts = [float(x) for x in pre_str.split(",")]
        xinc, xorig, xref = parts[4], parts[5], parts[6]
        yinc, yorig, yref = parts[7], parts[8], parts[9]
        ch1 = (np.frombuffer(bytes1, dtype=np.uint8).astype(np.float64)
               - yref - yorig) * yinc
        ch2 = (np.frombuffer(bytes2, dtype=np.uint8).astype(np.float64)
               - yref - yorig) * yinc
        n = min(len(ch1), len(ch2))
        ch1, ch2 = ch1[:n], ch2[:n]
        t = xorig + (np.arange(n, dtype=np.float64) - xref) * xinc
        return {
            "t": t,
            "ch1": ch1,
            "ch2": ch2,
            "points": n,
            "stat": stat,
            "host_t": time.monotonic(),
        }

    def resume_run(self):
        """Vuelve a RUN/AUTO (visor en vivo) tras la captura SINGLE."""
        sock = self._cap_sock
        if sock is None:
            return
        for cmd in (":WAV:MODE NORM", ":TRIG:SWE AUTO", ":RUN"):
            try:
                sock.sendall((cmd + "\n").encode("ascii"))
                time.sleep(0.02)
            except OSError:
                break

    def close_capture(self):
        sock = self._cap_sock
        self._cap_sock = None
        self._cap_pre = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    # ---------- Variante robusta: conexion nueva por cada cuadro ----------
    def fetch_stream_frame(
        self,
        swap_channels: bool = True,
        vdd: float = VDD_DAC,
        vout_max: float = VOUT_MAX_DAC,
        il_max: float = IL_MAX_DAC,
    ) -> dict:
        with socket.create_connection(
            (self.ip, self.port), timeout=max(1.0, self.timeout)
        ) as sock:
            sock.settimeout(max(1.0, self.timeout))
            for cmd in (":WAV:MODE NORM", ":WAV:FORM BYTE"):
                sock.sendall((cmd + "\n").encode("ascii"))
                time.sleep(0.02)
            self._sync_waveform(sock)
            t1, v_ch1 = self._read_channel_waveform(sock, "CHAN1")
            t2, v_ch2 = self._read_channel_waveform(sock, "CHAN2")

        n = min(len(t1), len(t2))
        t = t1[:n].copy()
        v_ch1, v_ch2 = v_ch1[:n], v_ch2[:n]
        if swap_channels:
            v_il_raw, v_vout_raw = v_ch1, v_ch2
        else:
            v_vout_raw, v_il_raw = v_ch1, v_ch2
        dac_corr = 512.0 / 511.0
        return {
            "t": t,
            "vout_phys": v_vout_raw * (vout_max / vdd) * dac_corr,
            "il_phys": v_il_raw * (il_max / vdd) * dac_corr,
            "v_ch1_raw": v_ch1,
            "v_ch2_raw": v_ch2,
            "host_t": time.monotonic(),
        }

    def configure_trigger_once(
        self, level_v: float, slope: str, channel: str = "CHAN1", run: bool = False
    ):
        with socket.create_connection(
            (self.ip, self.port), timeout=max(1.0, self.timeout)
        ) as sock:
            sock.settimeout(max(1.0, self.timeout))
            cmds = [
                ":TRIG:MODE EDGE",
                f":TRIG:EDGE:SOUR {channel}",
                f":TRIG:EDGE:SLOP {slope}",
                f":TRIG:EDGE:LEV {level_v:.4f}",
                ":TRIG:SWE AUTO",
            ]
            if run:
                cmds.append(":RUN")
            for cmd in cmds:
                sock.sendall((cmd + "\n").encode("ascii"))
                time.sleep(0.03)
            time.sleep(0.2)

    def read_trigger_status_once(self) -> str:
        with socket.create_connection(
            (self.ip, self.port), timeout=max(1.0, self.timeout)
        ) as sock:
            sock.settimeout(max(1.0, self.timeout))
            sock.sendall(b":TRIG:STAT?\n")
            time.sleep(0.15)
            lineas = self._collect_lines(sock)
            return (lineas[-1] if lineas else "").upper()

    def fetch_scaled_waveforms(
        self,
        swap_channels: bool = True,
        vdd: float = VDD_DAC,
        vout_max: float = VOUT_MAX_DAC,
        il_max: float = IL_MAX_DAC,
    ) -> dict:
        """
        Descarga CH1 y CH2 del DHO802, usa el tiempo del preambulo SCPI
        (xorigin/xreference: t=0 es el disparo) y elimina el offset previo
        al disparo. No realinea por umbral: eso corria la curva y ocultaba
        el transitorio. Convierte a Vout (V) e iL (A).
        """
        with socket.create_connection((self.ip, self.port), timeout=self.timeout) as sock:
            sock.settimeout(self.timeout)
            sock.sendall(b"*IDN?\n")
            time.sleep(0.15)
            lineas = self._collect_lines(sock)
            idn = lineas[-1] if lineas else ""

            t1, v_ch1 = self._read_channel_waveform(sock, "CHAN1")
            t2, v_ch2 = self._read_channel_waveform(sock, "CHAN2")
            self._drain_errors(sock)

        n = min(len(t1), len(t2))
        t = t1[:n].copy()
        v_ch1 = v_ch1[:n]
        v_ch2 = v_ch2[:n]

        if swap_channels:
            v_il_raw, v_vout_raw = v_ch1, v_ch2
        else:
            v_vout_raw, v_il_raw = v_ch1, v_ch2

        # Las salidas DAC son unipolares: el cero fisico es el minimo de la
        # captura. La mediana del pre-disparo falla porque el boost arranca
        # ANTES de que el DHO802 dispare (~1 ms de retardo del trigger).
        v_vout_clean = v_vout_raw - float(np.percentile(v_vout_raw, 1.0))
        v_il_clean = v_il_raw - float(np.percentile(v_il_raw, 1.0))

        dac_corr = 512.0 / 511.0
        vout_phys = v_vout_clean * (vout_max / vdd) * dac_corr
        il_phys = v_il_clean * (il_max / vdd) * dac_corr

        return {
            "idn": idn,
            "t": t,
            "v_ch1_raw": v_ch1,
            "v_ch2_raw": v_ch2,
            "vout_phys": vout_phys,
            "il_phys": il_phys,
        }


# ==================== Cliente Serial CH32V203 ====================
class HilSerialClient:
    def __init__(self):
        self.ser: serial.Serial | None = None
        self.rx_thread: threading.Thread | None = None
        self.stop_event = threading.Event()
        self.lock = threading.Lock()

        self.port_name = self._detect_port()
        self.connected = False
        self.last_msg = "Desconectado"

        self.t_data = deque(maxlen=2500)
        self.v_data = deque(maxlen=2500)
        self.i_data = deque(maxlen=2500)
        self.sample_idx = 0
        self.ack_count = 0
        self.latest_v = 0.0
        self.latest_i = 0.0
        self.transient_mode = True
        self.rx_skip = 0
        # Grabaciones dedicadas, una por escalon (arrancan al enviar el cambio).
        self.mark_buffers: dict[str, list[tuple[float, float, float]]] = {}
        # Detect automatico de escalones en la propia telemetria (real-time).
        self.recent: deque = deque(maxlen=400)
        self.auto_events: list[dict] = []
        self.active_event: dict | None = None
        self.last_event_t = 0.0

    @staticmethod
    def _detect_port() -> str:
        ports = [p.device for p in list_ports.comports()]
        return DEFAULT_PORT if DEFAULT_PORT in ports else (ports[0] if ports else DEFAULT_PORT)

    def connect(self, port: str | None = None) -> bool:
        if self.connected:
            return True
        self.port_name = port if port else self._detect_port()
        try:
            s = serial.Serial()
            s.port = self.port_name
            s.baudrate = BAUDRATE
            s.timeout = 0.03
            s.dtr = False
            s.rts = False
            s.open()

            self.ser = s
            self.stop_event.clear()
            self.connected = True
            self.last_msg = f"Conectado en {self.port_name} @ {BAUDRATE} bps"

            # Desatascar el parser ANTES de arrancar el hilo de lectura: si un
            # CMD_LOAD quedo a medias (p.ej. la app se cerro durante el envio),
            # el firmware espera `expected` bytes y se traga los comandos
            # siguientes. Ver resync().
            self.resync()

            self.rx_thread = threading.Thread(target=self._rx_loop, daemon=True)
            self.rx_thread.start()
            return True
        except Exception as exc:
            self.connected = False
            self.ser = None
            self.last_msg = f"Error {self.port_name}: {exc}"
            return False

    def resync(self, fill: int = 1400) -> bool:
        """Fuerza al parser del CH32 a volver a WAIT_HDR1.

        `HIL_PollRx` (main.c) es una maquina de estados: si un CMD_LOAD queda
        truncado, se queda en WAIT_LOAD_DATA esperando `expected` bytes y
        consume como datos todos los comandos posteriores (la telemetria sigue
        saliendo, pero la planta no reacciona). Un relleno de ceros completa
        esa cuenta; el CRC falla y vuelve al estado inicial. En WAIT_HDR1 los
        ceros se ignoran. Hay que reenviar LOAD/PWM/RUN despues.
        """
        if self.ser is None or not self.ser.is_open:
            return False
        try:
            self.ser.write(b"\x00" * int(fill))
            self.ser.flush()
            time.sleep(0.06)
            return True
        except Exception as exc:
            self.last_msg = f"Error resync: {exc}"
            return False

    def disconnect(self):
        self.stop_event.set()
        self.connected = False
        if self.rx_thread and self.rx_thread.is_alive():
            self.rx_thread.join(timeout=0.3)
        if self.ser:
            try:
                if self.ser.is_open:
                    self.ser.close()
            except Exception:
                pass
            self.ser = None
        time.sleep(0.08)
        self.last_msg = f"Puerto {self.port_name} liberado"

    def _rx_loop(self):
        line_buf = bytearray()
        while not self.stop_event.is_set() and self.ser is not None:
            try:
                b = self.ser.read(1)
                if not b:
                    continue
                if b == b"\x06":
                    with self.lock:
                        self.ack_count += 1
                        acks = self.ack_count
                    self.last_msg = f"ACK (0x06) recibido (Total: {acks})"
                    continue
                if b == b"\n":
                    text = line_buf.decode("ascii", errors="ignore").strip()
                    line_buf.clear()
                    if self.rx_skip > 0:
                        # Linea que ya estaba en el buffer antes del disparo.
                        self.rx_skip -= 1
                        continue
                    if not text:
                        continue
                    if "," in text:
                        parts = text.split(",")
                        if len(parts) == 2:
                            try:
                                vout = float(parts[0])
                                il = float(parts[1])
                                with self.lock:
                                    self.latest_v = vout
                                    self.latest_i = il
                                    if (not self.transient_mode) or (self.sample_idx < TRANSIENT_SAMPLES):
                                        self.t_data.append(self.sample_idx * DT_TEL)
                                        self.v_data.append(vout)
                                        self.i_data.append(il)
                                    self.sample_idx += 1
                                    for _name, _buf in self.mark_buffers.items():
                                        if len(_buf) < 1300:
                                            _buf.append(
                                                (self.sample_idx * DT_TEL, vout, il)
                                            )

                                    # Deteccion de escalon en tiempo real: el
                                    # propio flujo UART guarda 120 muestras
                                    # previas + 180 posteriores al salto.
                                    _now = time.monotonic()
                                    self.recent.append(
                                        (self.sample_idx * DT_TEL, vout, il)
                                    )
                                    if self.active_event is None:
                                        if (
                                            len(self.recent) >= 120
                                            and _now - self.last_event_t > 0.15
                                        ):
                                            _base = float(np.median(
                                                [r[2] for r in list(self.recent)[-100:-20]]
                                            ))
                                            if abs(il - _base) > 0.5:
                                                self.active_event = {
                                                    "t0": _now,
                                                    "samples": list(self.recent)[-120:],
                                                    "n": 0,
                                                }
                                                self.last_event_t = _now
                                    else:
                                        self.active_event["samples"].append(
                                            (self.sample_idx * DT_TEL, vout, il)
                                        )
                                        self.active_event["n"] += 1
                                        if self.active_event["n"] >= 180:
                                            self.auto_events.append(self.active_event)
                                            if len(self.auto_events) > 12:
                                                self.auto_events.pop(0)
                                            self.active_event = None
                            except ValueError:
                                self.last_msg = f"MCU: {text}"
                    else:
                        self.last_msg = f"MCU: {text}"
                elif b != b"\r":
                    line_buf += b
            except Exception as exc:
                if not self.stop_event.is_set():
                    self.last_msg = f"Error RX: {exc}"
                break

    def send(self, frame: bytes, label: str = "") -> bool:
        if not self.connected or self.ser is None or not self.ser.is_open:
            self.last_msg = "Puerto desconectado"
            return False
        try:
            self.ser.write(frame)
            self.ser.flush()
            if label:
                self.last_msg = f"TX: {label} ({len(frame)} B)"
            return True
        except Exception as exc:
            self.last_msg = f"Error TX: {exc}"
            return False

    def start_marker(self, name: str):
        """Empieza a grabar un escalon, con ~70 ms de historia previa."""
        with self.lock:
            n = min(60, len(self.i_data))
            buf = []
            if n:
                ts = list(self.t_data)[-n:]
                vs = list(self.v_data)[-n:]
                ins = list(self.i_data)[-n:]
                buf = list(zip(ts, vs, ins))
            self.mark_buffers[name] = buf

    def take_marker(self, name: str) -> list[tuple[float, float, float]]:
        """Devuelve una copia de la grabacion (no la borra todavia)."""
        with self.lock:
            return list(self.mark_buffers.get(name, []))

    def clear_marker(self, name: str):
        with self.lock:
            self.mark_buffers.pop(name, None)

    def take_auto_events(self, after_t: float):
        """Todos los escalones detectados despues de 'after_t'."""
        with self.lock:
            return [
                {"t0": e["t0"], "samples": list(e["samples"])}
                for e in self.auto_events
                if e["t0"] >= after_t - 0.2
            ]

    def clear_plot(self):
        with self.lock:
            self.t_data.clear()
            self.v_data.clear()
            self.i_data.clear()
            self.sample_idx = 0
            self.latest_v = 0.0
            self.latest_i = 0.0

    def reset_capture(self):
        """Descarta telemetria vieja del buffer serial y rearma el transitorio."""
        with self.lock:
            self.t_data.clear()
            self.v_data.clear()
            self.i_data.clear()
            self.sample_idx = 0
            self.latest_v = 0.0
            self.latest_i = 0.0
            self.rx_skip = 1
        if self.ser is not None and self.ser.is_open:
            try:
                self.ser.reset_input_buffer()
            except Exception:
                pass


# ==================== Hilo de adquisicion continua DHO802 ====================
def rigol_responds(ip: str, port: int = RIGOL_PORT, timeout: float = 1.0) -> bool:
    """Comprueba de verdad que hay un DHO802 contestando en esa IP."""
    try:
        with socket.create_connection((ip, port), timeout=timeout) as s:
            s.settimeout(timeout)
            s.sendall(b"*IDN?\n")
            time.sleep(0.25)
            data = s.recv(1024).decode("ascii", "ignore").upper()
        return "RIGOL" in data or "DHO" in data
    except Exception:
        return False


def discover_rigol(
    ip_hint: str = RIGOL_IP, port: int = RIGOL_PORT, timeout: float = 0.6
) -> str:
    """Devuelve la IP del DHO802: prueba la indicada y, si no responde, escanea la LAN.

    El osciloscopio toma IP por DHCP y a veces cambia (p.ej. .9 -> .7), lo que
    rompia el stream sin motivo aparente.
    """

    def es_rigol(ip: str) -> bool:
        # El DHO802 puede tardar un instante en contestar si esta ocupado:
        # dos intentos evitan descartar la IP correcta por un timeout.
        return rigol_responds(ip, port, timeout) or rigol_responds(ip, port, timeout)

    ip_hint = (ip_hint or "").strip()
    if ip_hint and es_rigol(ip_hint):
        return ip_hint

    try:
        import ipaddress
        import concurrent.futures

        tmp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        tmp.connect(("8.8.8.8", 80))
        local = tmp.getsockname()[0]
        tmp.close()
        net = ipaddress.ip_network(local + "/24", strict=False)
    except Exception:
        return ip_hint

    def puerto_abierto(ip) -> str | None:
        try:
            with socket.create_connection((str(ip), port), timeout=0.9):
                return str(ip)
        except Exception:
            return None

    for _ in range(2):
        with concurrent.futures.ThreadPoolExecutor(max_workers=64) as ex:
            abiertas = [r for r in ex.map(puerto_abierto, net.hosts()) if r]
        for ip in abiertas:
            if es_rigol(ip):
                return ip
    return ip_hint


class RigolStreamWorker(threading.Thread):
    """Sondea :WAV:DATA? en un hilo mientras el osciloscopio sigue en RUN."""

    def __init__(self, ip: str, swap_channels: bool = True, interval: float = STREAM_INTERVAL):
        super().__init__(daemon=True)
        self.ip = ip
        self.swap_channels = swap_channels
        self.interval = interval
        self.running = False
        self.lock = threading.Lock()
        self.latest: dict | None = None
        self.error = ""
        self.count = 0
        self.pending_trigger: tuple | None = None
        self.trigger_ready = True
        self.client: RigolDHO802Client | None = None
        # Ganancias medidas contra la telemetria UART (fisico por voltio).
        self.cal_v: float | None = None
        self.cal_i: float | None = None
        # Ultimo trigger aplicado (para diagnostico de la GUI).
        self.last_trigger: tuple | None = None
        # Captura SINGLE determinista: la pide la GUI y la ejecuta este hilo.
        self.capture_request: tuple | None = None
        self.capture_state = "idle"   # idle|arming|armed|done|failed
        self.capture_go = False
        self.capture_result: dict | None = None
        self.capture_error = ""
        self.sweep_mode = False

    def request_trigger(
        self,
        level_v: float,
        slope: str,
        channel: str | None = None,
        sweep: str | None = None,
    ):
        """Solicita cambiar el trigger del DHO802 sin detener la adquisicion."""
        with self.lock:
            self.pending_trigger = (level_v, slope, channel, sweep)
            self.trigger_ready = False

    def is_trigger_ready(self) -> bool:
        with self.lock:
            return self.trigger_ready

    # ---------- Captura SINGLE pedida por la GUI ----------
    def request_capture(self, level_v: float, slope: str, channel: str):
        """Pide una captura determinista; el hilo la ejecuta y avisa."""
        with self.lock:
            self.capture_request = (level_v, slope, channel)
            self.capture_state = "arming"
            self.capture_go = False
            self.capture_result = None
            self.capture_error = ""

    def set_capture_go(self):
        """La GUI avisa de que ya envio el cambio de carga al CH32."""
        with self.lock:
            self.capture_go = True

    def capture_status(self) -> tuple[str, dict | None, str]:
        with self.lock:
            return self.capture_state, self.capture_result, self.capture_error

    def set_sweep_mode(self, active: bool):
        """Durante el barrido el scope se dedica a capturas (sin visor)."""
        with self.lock:
            self.sweep_mode = bool(active)

    def _do_capture(self, req: tuple):
        level_v, slope, channel = req
        client = self.client
        if client is None:
            with self.lock:
                self.capture_state = "failed"
                self.capture_error = "Cliente DHO802 no inicializado"
            return
        ok = False
        try:
            # Liberar el socket del visor: el DHO802 tiene una sola cola SCPI
            # y dos sockets concurrentes se roban las respuestas.
            if client._stream_sock is not None:
                client.close_stream()
            # El socket de captura se reutiliza en todos los escalones del
            # barrido (abrir/cerrar y resincronizar por paso costaba ~1 s).
            if client._cap_sock is None:
                client.open_capture()
            client.arm_capture(level_v, slope, channel)
            with self.lock:
                self.capture_state = "armed"
            t0 = time.monotonic()
            while self.running:
                with self.lock:
                    go = self.capture_go
                if go:
                    break
                if time.monotonic() - t0 > 6.0:
                    raise RuntimeError("La GUI no envio el escalon")
                time.sleep(0.004)
            frame = client.finish_capture(timeout_s=2.5)
            with self.lock:
                self.capture_result = frame
                self.capture_state = "done" if frame is not None else "failed"
            ok = True
        except Exception as exc:
            with self.lock:
                self.capture_error = str(exc)
                self.capture_state = "failed"
            ok = False
        finally:
            if not ok:
                # Dejar el scope utilizable para el siguiente intento.
                try:
                    client.resume_run()
                except Exception:
                    pass
                client.close_capture()

    def start_stream(self):
        self.running = True
        self.start()

    def stop_stream(self):
        self.running = False
        if self.is_alive():
            self.join(timeout=1.5)

    def get_latest(self) -> tuple[dict | None, str, int]:
        with self.lock:
            return self.latest, self.error, self.count

    def run(self):
        client = RigolDHO802Client(ip=self.ip, timeout=1.5)
        self.client = client
        errores = 0

        while self.running:
            # 1) Capturas SINGLE pedidas por la GUI (barrido de carga).
            with self.lock:
                req = self.capture_request
                self.capture_request = None
            if req is not None:
                self._do_capture(req)
                continue

            # 2) Durante el barrido el scope se dedica a capturas: no se hace
            #    streaming para no compartir la cola SCPI entre dos sockets.
            with self.lock:
                sweep = self.sweep_mode
            if sweep:
                if client._stream_sock is not None:
                    client.close_stream()
                # El socket de captura se abre UNA vez por barrido.
                if client._cap_sock is None:
                    try:
                        client.open_capture()
                    except Exception as exc:
                        with self.lock:
                            self.error = f"Captura DHO802: {exc}"
                        time.sleep(0.3)
                time.sleep(0.02)
                continue

            # Barrido terminado: devolver el scope al visor en vivo.
            if client._cap_sock is not None:
                try:
                    client.resume_run()
                except Exception:
                    pass
                client.close_capture()

            # 3) Visor en vivo: abrir el stream si hace falta.
            if client._stream_sock is None:
                try:
                    client.open_stream(
                        trig_channel="CHAN2" if self.swap_channels else "CHAN1",
                        level_v=1.0,
                        time_scale=STREAM_TIME_SCALE,
                    )
                    errores = 0
                except Exception as exc:
                    with self.lock:
                        self.error = f"No se pudo abrir stream DHO802: {exc}"
                    time.sleep(0.5)
                    continue

            t0 = time.monotonic()
            try:
                frame = client.read_stream_frame(
                    swap_channels=self.swap_channels,
                    cal_vout=self.cal_v,
                    cal_il=self.cal_i,
                )
                with self.lock:
                    self.latest = frame
                    self.count += 1
                    self.error = ""
            except Exception as exc:
                errores += 1
                with self.lock:
                    self.error = str(exc)
                # Si la cola SCPI se desalinea, reabrir el stream (siempre en
                # RUN: nunca STOP/SINGLE) en lugar de quedarnos sin cuadros.
                if errores >= 25:
                    client.close_stream()
                    time.sleep(0.4)
                    errores = 0
            dt = time.monotonic() - t0
            if dt < self.interval:
                time.sleep(self.interval - dt)
        client.close_stream()
        client.close_capture()
        self.client = None


# ==================== Ventana Principal PyQtGraph ====================
class HilBoostProWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HIL CH32V203C8T6 + Rigol DHO802 — Validacion Sincronizada de Boost [v5]")
        self.resize(1340, 840)

        self.hil = HilSerialClient()
        self.hil.connect()

        self.rigol_data: dict | None = None
        self.stream_worker: RigolStreamWorker | None = None
        self.last_stream_host_t = 0.0

        # Maquina de estados del barrido de carga (sin bloquear la GUI).
        self.sweep_timer = QtCore.QTimer(self)
        self.sweep_timer.setInterval(50)
        self.sweep_timer.timeout.connect(self._sweep_tick)
        self.sweep: dict = {}
        self.sweep_results: list[str] = []
        self.sweep_start_pending: tuple | None = None
        # Ultimo escalon capturado: se mantiene en pantalla al terminar el
        # barrido para que el stream en vivo no borre la transicion.
        self.sweep_frozen: dict | None = None
        # Datos de cada escalon para los 4 paneles independientes del barrido.
        self.sweep_steps: list[dict] = []
        self.ch_autodetected = False
        # Canal FISICO del DHO802 que lleva la corriente (se mide en la
        # calibracion; el orden de los campos WAV:DATA? puede invertirse).
        self.i_ch = "CHAN1"

        # Cursor que barre el transitorio: las 3 curvas quedan completas
        # siempre y el barrido hace visible que el UART respondio.
        self.hil_cursor_active = False
        self.hil_cursor_pos = 0.0
        self.hil_time_shift = 0.0
        self.hil_align_done = False
        self.teo_t = np.array([])
        self.teo_v = np.array([])
        self.teo_i = np.array([])

        pg.setConfigOptions(antialias=True, background="#111418", foreground="#e6edf3")
        self._build_ui()
        self._recompute_theoretical()

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._update_plots)
        self.timer.start(100)  # 10 Hz suficiente para osciloscopio; stream DHO802 ~5 Hz

        # Cache para evitar recomputar arrays numpy si no hay datos nuevos
        self._hil_t_cached = None
        self._hil_v_cached = None
        self._hil_i_cached = None
        self._hil_last_sample_idx = -1
        self._hil_data_dirty = True

        # El CH32 arranca con vm_running=0: si no se hace esto, la curva HIL
        # queda vacia hasta que el usuario pulse "Cargar Boost" o "Disparar".
        self._on_load()

    def _build_ui(self):
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root_layout = QtWidgets.QHBoxLayout(central)
        root_layout.setContentsMargins(8, 8, 8, 8)
        root_layout.setSpacing(10)

        # ---- Panel Izquierdo: Controles ----
        ctrl_panel = QtWidgets.QFrame()
        ctrl_panel.setFixedWidth(350)
        ctrl_panel.setStyleSheet(
            "QFrame { background-color: #161b22; border: 1px solid #30363d; border-radius: 6px; }"
            "QLabel { border: none; color: #e6edf3; font-size: 12px; }"
            "QPushButton { background-color: #21262d; color: #f0f6fc; border: 1px solid #363b42; "
            "border-radius: 4px; padding: 6px; font-weight: bold; }"
            "QPushButton:hover { background-color: #30363d; }"
            "QLineEdit { background-color: #0d1117; color: #58a6ff; border: 1px solid #30363d; "
            "border-radius: 4px; padding: 4px; }"
            "QCheckBox { color: #c9d1d9; border: none; }"
        )
        ctrl_layout = QtWidgets.QVBoxLayout(ctrl_panel)
        ctrl_layout.setSpacing(8)

        lbl_sec1 = QtWidgets.QLabel("1. CONEXION MCU (CH32V203 @ 460800)")
        lbl_sec1.setStyleSheet("color: #58a6ff; font-weight: bold;")
        ctrl_layout.addWidget(lbl_sec1)

        row_com = QtWidgets.QHBoxLayout()
        self.in_port = QtWidgets.QLineEdit(self.hil.port_name)
        self.btn_conn = QtWidgets.QPushButton("Desconectar" if self.hil.connected else "Conectar")
        self.btn_conn.clicked.connect(self._on_toggle_conn)
        row_com.addWidget(QtWidgets.QLabel("Puerto:"))
        row_com.addWidget(self.in_port)
        row_com.addWidget(self.btn_conn)
        ctrl_layout.addLayout(row_com)

        row_exec = QtWidgets.QHBoxLayout()
        self.btn_load = QtWidgets.QPushButton("Cargar Boost")
        self.btn_load.setStyleSheet("background-color: #1f6feb; border-color: #388bfd;")
        self.btn_load.clicked.connect(self._on_load)

        self.btn_trig = QtWidgets.QPushButton("Disparar desde 0V")
        self.btn_trig.setStyleSheet("background-color: #238636; border-color: #2ea043;")
        self.btn_trig.clicked.connect(self._on_trigger)
        row_exec.addWidget(self.btn_load)
        row_exec.addWidget(self.btn_trig)
        ctrl_layout.addLayout(row_exec)

        row_stop = QtWidgets.QHBoxLayout()
        self.btn_stop = QtWidgets.QPushButton("Stop")
        self.btn_stop.setStyleSheet("background-color: #da3633; border-color: #f85149;")
        self.btn_stop.clicked.connect(lambda: self.hil.send(build_ctrl_frame(0), "STOP"))

        self.btn_rst = QtWidgets.QPushButton("Reset 0V")
        self.btn_rst.clicked.connect(self._on_reset)
        row_stop.addWidget(self.btn_stop)
        row_stop.addWidget(self.btn_rst)
        ctrl_layout.addLayout(row_stop)

        self.chk_ext_pwm = QtWidgets.QCheckBox("Usar PWM Externo (PA8) en lugar de PA6")
        self.chk_ext_pwm.toggled.connect(self._on_pwm_source_toggle)
        ctrl_layout.addWidget(self.chk_ext_pwm)

        self.chk_cont = QtWidgets.QCheckBox("Modo Ventana Deslizante Continua")
        self.chk_cont.toggled.connect(lambda c: setattr(self.hil, "transient_mode", not c))
        ctrl_layout.addWidget(self.chk_cont)

        lbl_sec2 = QtWidgets.QLabel("2. PARAMETROS DEL BOOST (EN VIVO)")
        lbl_sec2.setStyleSheet("color: #58a6ff; font-weight: bold; margin-top: 6px;")
        ctrl_layout.addWidget(lbl_sec2)

        self.sl_vin, self.lbl_vin = self._add_slider(ctrl_layout, "Vin (V)", 50, 240, int(VIN_INIT * 10), 0.1)
        self.sl_duty, self.lbl_duty = self._add_slider(ctrl_layout, "Duty PA6", 5, 75, int(DUTY_INIT * 100), 0.01)
        self.sl_r, self.lbl_r = self._add_slider(ctrl_layout, "R_load (Ohm)", 5, 100, int(R_INIT), 1.0)
        self.sl_rl, self.lbl_rl = self._add_slider(ctrl_layout, "R_L ESR (Ohm)", 0, 30, int(RL_INIT * 10), 0.1)

        self.sl_vin.valueChanged.connect(self._on_vin_changed)
        self.sl_duty.valueChanged.connect(self._on_duty_changed)
        self.sl_r.valueChanged.connect(self._on_r_changed)
        self.sl_rl.valueChanged.connect(self._on_rl_changed)

        self.chk_esr = QtWidgets.QCheckBox("Incluir ESR en el teórico (firmware actual lo ignora)")
        self.chk_esr.setChecked(SIM_ESR)
        self.chk_esr.setToolTip(
            "El OP_BOOST_STEP del CH32 no resta la caída iL*ESR. "
            "Desactivado = el teórico reproduce lo que mide el DHO802."
        )
        self.chk_esr.toggled.connect(lambda _: self._recompute_theoretical())
        ctrl_layout.addWidget(self.chk_esr)

        lbl_sec3 = QtWidgets.QLabel("3. OSCILOSCOPIO RIGOL DHO802 (LAN)")
        lbl_sec3.setStyleSheet("color: #3fb950; font-weight: bold; margin-top: 6px;")
        ctrl_layout.addWidget(lbl_sec3)

        row_ip = QtWidgets.QHBoxLayout()
        self.in_ip = QtWidgets.QLineEdit(RIGOL_IP)
        self.in_vdd = QtWidgets.QLineEdit(f"{VDD_DAC:.2f}")
        self.in_vdd.setFixedWidth(55)
        row_ip.addWidget(QtWidgets.QLabel("IP:"))
        row_ip.addWidget(self.in_ip)
        row_ip.addWidget(QtWidgets.QLabel("VDD:"))
        row_ip.addWidget(self.in_vdd)
        ctrl_layout.addLayout(row_ip)

        self.chk_sync_rigol = QtWidgets.QCheckBox("Auto-armar DHO802 al Disparar")
        self.chk_sync_rigol.setChecked(False)
        ctrl_layout.addWidget(self.chk_sync_rigol)

        self.chk_swap_ch = QtWidgets.QCheckBox("Invertir puntas (CH1=iL, CH2=Vout)")
        self.chk_swap_ch.setChecked(True)
        ctrl_layout.addWidget(self.chk_swap_ch)

        self.chk_stream = QtWidgets.QCheckBox("Adquisicion continua DHO802 (RUN, sin pausar)")
        self.chk_stream.setToolTip(
            "Sondea :WAV:DATA? con el osciloscopio en RUN y barrido AUTO. "
            "No envia STOP ni SINGLE: las graficas se actualizan todo el tiempo."
        )
        self.chk_stream.toggled.connect(self._on_stream_toggled)
        ctrl_layout.addWidget(self.chk_stream)

        self.lbl_stream = QtWidgets.QLabel("Stream DHO802: detenido")
        self.lbl_stream.setStyleSheet("color: #8b949e; font-family: Consolas; font-size: 11px;")
        ctrl_layout.addWidget(self.lbl_stream)

        lbl_sec4 = QtWidgets.QLabel("4. BARRIDO DE CARGA (cada transicion -> CSV)")
        lbl_sec4.setStyleSheet("color: #d2a8ff; font-weight: bold; margin-top: 6px;")
        ctrl_layout.addWidget(lbl_sec4)

        row_steps = QtWidgets.QHBoxLayout()
        row_steps.addWidget(QtWidgets.QLabel("R_load (Ohm):"))
        self.in_steps = QtWidgets.QLineEdit("20,10,30,15,20")
        row_steps.addWidget(self.in_steps)
        ctrl_layout.addLayout(row_steps)

        row_sweep = QtWidgets.QHBoxLayout()
        self.in_step_s = QtWidgets.QLineEdit("1.5")
        self.in_step_s.setFixedWidth(45)
        row_sweep.addWidget(QtWidgets.QLabel("s/paso:"))
        row_sweep.addWidget(self.in_step_s)
        self.btn_sweep = QtWidgets.QPushButton("Iniciar barrido")
        self.btn_sweep.setStyleSheet("background-color: #8957e5; border-color: #a371f7;")
        self.btn_sweep.clicked.connect(self._on_start_sweep)
        self.btn_sweep_stop = QtWidgets.QPushButton("Detener")
        self.btn_sweep_stop.clicked.connect(self._on_stop_sweep)
        row_sweep.addWidget(self.btn_sweep)
        row_sweep.addWidget(self.btn_sweep_stop)
        ctrl_layout.addLayout(row_sweep)

        self.lbl_sweep = QtWidgets.QLabel("Barrido: detenido")
        self.lbl_sweep.setWordWrap(True)
        self.lbl_sweep.setStyleSheet(
            "background-color: #0d1117; padding: 6px; border-radius: 4px; "
            "color: #d2a8ff; font-family: Consolas; font-size: 11px;"
        )
        ctrl_layout.addWidget(self.lbl_sweep)

        self.btn_rigol = QtWidgets.QPushButton("Descargar DHO802 Ahora + Comparar + CSV")
        self.btn_rigol.setStyleSheet("background-color: #8957e5; border-color: #a371f7;")
        self.btn_rigol.clicked.connect(self._on_capture_rigol)
        ctrl_layout.addWidget(self.btn_rigol)

        self.btn_csv_hil = QtWidgets.QPushButton("Exportar Solo Telemetria HIL (CSV)")
        self.btn_csv_hil.clicked.connect(self._on_export_hil_csv)
        ctrl_layout.addWidget(self.btn_csv_hil)

        self.lbl_metrics = QtWidgets.QLabel(
            "Deja el DHO802 armado en SINGLE\n"
            "y pulsa 'Disparar desde 0V',\n"
            "luego 'Descargar DHO802 Ahora'."
        )
        self.lbl_metrics.setWordWrap(True)
        self.lbl_metrics.setStyleSheet(
            "background-color: #0d1117; padding: 8px; border-radius: 4px; color: #c9d1d9; font-family: Consolas;"
        )
        ctrl_layout.addWidget(self.lbl_metrics)
        ctrl_layout.addStretch()

        root_layout.addWidget(ctrl_panel)

        # ---- Panel Derecho: Graficas PyQtGraph ----
        plot_container = QtWidgets.QWidget()
        plot_layout = QtWidgets.QVBoxLayout(plot_container)
        plot_layout.setContentsMargins(0, 0, 0, 0)
        plot_layout.setSpacing(6)

        self.lbl_header = QtWidgets.QLabel("Iniciando...")
        self.lbl_header.setStyleSheet("color: #8b949e; font-family: Consolas; font-size: 12px;")
        plot_layout.addWidget(self.lbl_header)

        self.plot_v = pg.PlotWidget(title="Voltaje de Salida Vout (V) — Teorico vs HIL vs Rigol DHO802")
        self.plot_v.setLabel("left", "Voltaje", units="V")
        self.plot_v.showGrid(x=True, y=True, alpha=0.25)
        self.plot_v.addLegend(offset=(10, 10))
        self.plot_v.setYRange(-1.0, 42.0)
        self.plot_v.setXRange(-0.005, 0.185, padding=0.02)

        self.curve_v_teo = self.plot_v.plot(
            pen=pg.mkPen("#d2a8ff", width=1.4, style=QtCore.Qt.PenStyle.DashLine),
            name="Teorico Exacto (36,000 pts)",
        )
        self.curve_v_teo.setZValue(45)  # guion fino por encima de todo
        self.curve_v_rigol = self.plot_v.plot(
            pen=pg.mkPen("#f2cc60", width=2.0, alpha=210),
            name="Rigol DHO802 Escalado (V)",
        )
        self.curve_v_hil = self.plot_v.plot(
            pen=pg.mkPen("#38bdf8", width=2.4),
            symbol="o",
            symbolSize=5,
            symbolBrush="#38bdf8",
            name="HIL CH32V203 UART (V)",
        )
        self.curve_v_hil.setZValue(40)  # CH32 opaco, por encima del Rigol
        plot_layout.addWidget(self.plot_v)

        self.plot_i = pg.PlotWidget(title="Corriente del Inductor iL (A) — Teorico vs HIL vs Rigol DHO802")
        self.plot_i.setLabel("left", "Corriente", units="A")
        self.plot_i.setLabel("bottom", "Tiempo", units="s")
        self.plot_i.showGrid(x=True, y=True, alpha=0.25)
        self.plot_i.addLegend(offset=(10, 10))
        self.plot_i.setYRange(-0.5, 9.5)
        self.plot_i.setXLink(self.plot_v)

        self.curve_i_teo = self.plot_i.plot(
            pen=pg.mkPen("#d2a8ff", width=1.4, style=QtCore.Qt.PenStyle.DashLine),
            name="Teorico Exacto (36,000 pts)",
        )
        self.curve_i_teo.setZValue(45)  # guion fino por encima de todo
        self.curve_i_rigol = self.plot_i.plot(
            pen=pg.mkPen("#3fb950", width=2.0, alpha=210),
            name="Rigol DHO802 Escalado (A)",
        )
        self.curve_i_hil = self.plot_i.plot(
            pen=pg.mkPen("#fb923c", width=2.4),
            symbol="o",
            symbolSize=5,
            symbolBrush="#fb923c",
            name="HIL CH32V203 UART (A)",
        )
        self.curve_i_hil.setZValue(40)  # CH32 opaco, por encima del Rigol

        self.hil_cursor_v = pg.InfiniteLine(
            pos=0.0, angle=90, pen=pg.mkPen("#ffffff", width=1.5, alpha=170)
        )
        self.hil_cursor_i = pg.InfiniteLine(
            pos=0.0, angle=90, pen=pg.mkPen("#ffffff", width=1.5, alpha=170)
        )
        self.hil_cursor_v.setVisible(False)
        self.hil_cursor_i.setVisible(False)
        self.plot_v.addItem(self.hil_cursor_v)
        self.plot_i.addItem(self.hil_cursor_i)
        plot_layout.addWidget(self.plot_i)

        # ---- Vistas: en vivo / barrido con un panel por escalon ----
        self.plot_stack = QtWidgets.QStackedWidget()
        self.plot_stack.addWidget(plot_container)  # indice 0: vista en vivo

        self.sweep_view = QtWidgets.QWidget()
        sv_layout = QtWidgets.QVBoxLayout(self.sweep_view)
        sv_layout.setContentsMargins(0, 0, 0, 0)
        sv_layout.setSpacing(4)
        lbl_sv = QtWidgets.QLabel(
            "BARRIDO DE CARGA — un panel por escalon | "
            "morado = teorico, azul/naranja = CH32 UART, amarillo/verde = DHO802"
        )
        lbl_sv.setStyleSheet(
            "color: #d2a8ff; font-family: Consolas; font-size: 12px; font-weight: bold;"
        )
        sv_layout.addWidget(lbl_sv)

        self.lbl_sweep_uart = QtWidgets.QLabel("UART: iniciando...")
        self.lbl_sweep_uart.setStyleSheet(
            "color: #8b949e; font-family: Consolas; font-size: 11px;"
        )
        sv_layout.addWidget(self.lbl_sweep_uart)

        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        inner = QtWidgets.QWidget()
        self.sweep_panels_layout = QtWidgets.QVBoxLayout(inner)
        self.sweep_panels_layout.setContentsMargins(0, 0, 0, 0)
        self.sweep_panels_layout.setSpacing(8)
        scroll.setWidget(inner)
        sv_layout.addWidget(scroll)
        self.plot_stack.addWidget(self.sweep_view)  # indice 1: vista barrido

        root_layout.addWidget(self.plot_stack, stretch=1)

    def _add_slider(self, layout, name: str, s_min: int, s_max: int, s_val: int, scale: float):
        box = QtWidgets.QVBoxLayout()
        box.setSpacing(2)
        lbl = QtWidgets.QLabel(f"{name}: {s_val * scale:.2f}")
        slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        slider.setRange(s_min, s_max)
        slider.setValue(s_val)
        box.addWidget(lbl)
        box.addWidget(slider)
        layout.addLayout(box)
        return slider, lbl

    def _get_params(self) -> tuple[float, float, float, float]:
        vin = self.sl_vin.value() * 0.1
        duty = self.sl_duty.value() * 0.01
        r_load = float(self.sl_r.value())
        r_esr = self.sl_rl.value() * 0.1
        return vin, duty, r_load, r_esr

    def _recompute_theoretical(self):
        vin, duty, r_load, r_esr = self._get_params()
        self.teo_t, self.teo_v, self.teo_i = simulate_boost_theoretical(
            vin, duty, r_load, r_esr, t_total=0.180, use_esr=self.chk_esr.isChecked()
        )
        self.curve_v_teo.setData(self.teo_t, self.teo_v, autoRange=False)
        self.curve_i_teo.setData(self.teo_t, self.teo_i, autoRange=False)

    def _on_toggle_conn(self):
        if self.hil.connected:
            self.hil.disconnect()
            self.btn_conn.setText("Conectar")
        else:
            if self.hil.connect(self.in_port.text().strip()):
                self.btn_conn.setText("Desconectar")

    def _on_load(self):
        vin, duty, r_load, r_esr = self._get_params()
        self.hil.clear_plot()
        # Reconectar puerto serie para emular el test aislado que funcionaba:
        # el test aislado abria el puerto de cero, hacia resync, y LOAD funcionaba.
        self.hil.disconnect()
        time.sleep(0.20)
        if not self.hil.connect():
            self.last_msg = "Error reconectando CH32 en _on_load"
            return
        time.sleep(0.30)
        self.hil.resync()
        time.sleep(0.10)
        self.hil.send(build_boost_load_frame(vin, r_load, r_esr), "CMD_LOAD Boost")
        time.sleep(0.10)

        # El CMD_LOAD del CH32 deja vm_running = 0 (main.c). Sin este RUN no
        # se genera ninguna trama UART y las curvas HIL quedan vacias.
        if not self.chk_ext_pwm.isChecked():
            self.hil.send(build_pwm_frame(PWM_FREQ, duty), "PWM Interno PA6")
        self.chk_cont.setChecked(True)   # transient_mode = False -> ventana deslizante
        self.hil.send(build_ctrl_frame(1), "RUN VM (telemetria UART continua)")

    def _on_trigger(self):
        _, duty, _, _ = self._get_params()
        self.chk_cont.setChecked(False)
        self.hil.transient_mode = True
        self.hil.clear_plot()

        # Borrar la curva anterior y redibujarla progresivamente: asi se ve
        # que el UART del CH32 responde al disparo en lugar de quedar fija.
        for cur in (
            self.curve_v_teo, self.curve_v_rigol, self.curve_v_hil,
            self.curve_i_teo, self.curve_i_rigol, self.curve_i_hil,
        ):
            cur.setVisible(True)
        self.curve_v_hil.setData([], [], autoRange=False)
        self.curve_i_hil.setData([], [], autoRange=False)
        self.hil_cursor_active = True
        self.hil_cursor_pos = 0.0
        self.hil_time_shift = 0.0
        self.hil_align_done = False
        self.hil_cursor_v.setVisible(True)
        self.hil_cursor_i.setVisible(True)
        QtWidgets.QApplication.processEvents()

        self.hil.send(build_ctrl_frame(0), "STOP previo")
        self.hil.send(build_ctrl_frame(2), "RESET 0V previo")
        time.sleep(0.03)

        ip = self._rigol_ip()
        rigol_armed = False
        if self.chk_sync_rigol.isChecked() and ip:
            try:
                rigol = RigolDHO802Client(ip=ip, timeout=1.5)
                trig_ch = "CHAN1" if self.chk_swap_ch.isChecked() else "CHAN2"
                rigol.arm_single_trigger(
                    trig_channel=trig_ch, level_v=0.35, time_scale=CAPTURE_TIME_SCALE
                )
                rigol_armed = True
            except Exception as exc:
                self.lbl_metrics.setText(f"Aviso DHO802: {exc}")

        if self.chk_ext_pwm.isChecked():
            self.hil.send(build_ctrl_frame(4), "PWM Externo PA8")
        else:
            self.hil.send(build_pwm_frame(PWM_FREQ, duty), "PWM Interno PA6")
        time.sleep(0.01)
        self.hil.send(build_ctrl_frame(5), "DISPARAR TRANSITORIO (sub=5)")

        # Clave: el buffer UART puede tener cientos de lineas viejas en regime
        # permanente (~24 V). Sin vaciarlas llenan los 150 puntos del
        # transitorio antes de que llegue la respuesta real del CH32.
        self.hil.reset_capture()

        self.plot_v.setXRange(-0.005, TRANSIENT_SAMPLES * DT_TEL)
        self.plot_i.setXRange(-0.005, TRANSIENT_SAMPLES * DT_TEL)

        if rigol_armed:
            QtWidgets.QApplication.processEvents()
            rigol = RigolDHO802Client(ip=ip, timeout=2.0)
            if rigol.wait_until_stopped(max_wait_s=1.2):
                self._on_capture_rigol()

    def _on_reset(self):
        self.hil.clear_plot()
        self.hil.send(build_ctrl_frame(2), "RESET 0V")

    def _on_pwm_source_toggle(self, ext: bool):
        if ext:
            self.hil.send(build_ctrl_frame(4), "PWM Externo PA8")
        else:
            _, duty, _, _ = self._get_params()
            self.hil.send(build_pwm_frame(PWM_FREQ, duty), "PWM Interno PA6")

    def _on_vin_changed(self, raw: int):
        val = raw * 0.1
        self.lbl_vin.setText(f"Vin (V): {val:.2f}")
        self._recompute_theoretical()
        self.hil.send(build_set_reg_frame(4, val))

    def _on_duty_changed(self, raw: int):
        val = raw * 0.01
        self.lbl_duty.setText(f"Duty PA6: {val:.2f}")
        self._recompute_theoretical()
        if not self.chk_ext_pwm.isChecked():
            self.hil.send(build_pwm_frame(PWM_FREQ, val))

    def _on_r_changed(self, raw: int):
        val = float(raw)
        self.lbl_r.setText(f"R_load (Ohm): {val:.1f}")
        self._recompute_theoretical()
        self.hil.send(build_set_reg_frame(7, TS / (val * C_VAL)))

    def _on_rl_changed(self, raw: int):
        val = raw * 0.1
        self.lbl_rl.setText(f"R_L ESR (Ohm): {val:.2f}")
        self._recompute_theoretical()
        self.hil.send(build_set_reg_frame(8, val))

    # ---------- Adquisicion continua + barrido de carga ----------
    def _rigol_ip(self) -> str:
        """IP actual del DHO802 (DHCP puede cambiarla entre .9 y .7)."""
        actual = self.in_ip.text().strip()
        for _ in range(4):
            ip = discover_rigol(actual)
            if ip and ip != actual:
                self.in_ip.setText(ip)
                self.lbl_stream.setText(f"DHO802 encontrado en {ip}")
                return ip
            if rigol_responds(actual):
                return actual
            time.sleep(0.4)
        return actual

    def _on_stream_toggled(self, active: bool):
        if active:
            try:
                self.stream_worker = RigolStreamWorker(
                    ip=self._rigol_ip(),
                    swap_channels=self.chk_swap_ch.isChecked(),
                )
                self.stream_worker.start_stream()
                self.lbl_stream.setText("Stream DHO802: RUN continuo iniciado")
            except Exception as exc:
                self.stream_worker = None
                self.chk_stream.setChecked(False)
                self.lbl_stream.setText(f"Stream DHO802: error {exc}")
        else:
            if self.stream_worker is not None:
                self.stream_worker.stop_stream()
                self.stream_worker = None
            self.lbl_stream.setText("Stream DHO802: detenido")

    def _on_start_sweep(self):
        if self.sweep_timer.isActive():
            return
        try:
            vals = [
                float(x.strip().replace(",", "."))
                for x in self.in_steps.text().split(",")
                if x.strip()
            ]
            settle = float(self.in_step_s.text().strip().replace(",", "."))
        except ValueError as exc:
            self.lbl_sweep.setText(f"Barrido: valores invalidos ({exc})")
            return
        vals = [max(1.0, min(100.0, r)) for r in vals]
        if len(vals) < 2:
            self.lbl_sweep.setText("Barrido: pon al menos 2 valores de R_load")
            return

        if not self.chk_stream.isChecked():
            self.chk_stream.setChecked(True)
        if self.stream_worker is None or not self.stream_worker.is_alive():
            self.lbl_sweep.setText("Barrido: no se pudo iniciar el stream del DHO802")
            return

        if self.stream_worker.count == 0:
            # open_stream() tarda ~1 s; si el usuario pulsa enseguida, esperamos
            # al primer cuadro para no cambiar la carga con la cola SCPI llena.
            self.sweep_start_pending = (vals, settle, time.monotonic() + 15.0)
            self.btn_sweep.setEnabled(False)
            self.sweep_timer.start()
            self.lbl_sweep.setText("Barrido: esperando primer cuadro del DHO802...")
            return
        self._begin_sweep(vals, settle)

    def _identify_il_channel(self) -> str | None:
        """Decide CHAN1/CHAN2 para iL midiendo ambos canales SIN stream.

        La autodeteccion de arranque puede confundirse: mientras el hilo del
        stream descarga formas de onda, medir en otro socket devuelve el bloque
        del OTRO canal (el DHO802 comparte el pipeline `:WAV:*`) y `i_ch`
        quedaba en CHAN2 (Vout), con lo que todos los triggers del barrido
        apuntaban a la senal equivocada. Con el stream parado la medida por
        forma de onda es fiable.
        """
        if self.stream_worker is None:
            return None
        client = self.stream_worker.client
        if client is None:
            return None
        try:
            ch1 = client.measure_dc_raw("CHAN1")
            ch2 = client.measure_dc_raw("CHAN2")
        except Exception:
            return None
        if ch1 is None or ch2 is None:
            return None
        if not (0.05 < ch1 < 6.0) or not (0.05 < ch2 < 6.0):
            return None
        with self.hil.lock:
            uart_i = float(self.hil.latest_i)
            uart_v = float(self.hil.latest_v)
        v_i = uart_i * (VDD_DAC / IL_MAX_DAC)
        v_v = uart_v * (VDD_DAC / VOUT_MAX_DAC)
        if not (0.05 < v_i < 3.5) or not (0.05 < v_v < 3.5):
            return None
        err_a = abs(ch1 - v_i) + abs(ch2 - v_v)
        err_b = abs(ch1 - v_v) + abs(ch2 - v_i)
        ch1_is_il = err_a < err_b
        old_ich = self.i_ch
        self.i_ch = "CHAN1" if ch1_is_il else "CHAN2"
        return self.i_ch

    def _begin_sweep(self, vals: list[float], settle: float):
        self.chk_cont.setChecked(True)
        self.hil.transient_mode = False
        for cur in (
            self.curve_v_teo, self.curve_v_rigol, self.curve_v_hil,
            self.curve_i_teo, self.curve_i_rigol, self.curve_i_hil,
        ):
            cur.setVisible(True)

        # El barrido usa capturas SINGLE: el visor en vivo se detiene para que
        # la cola SCPI del DHO802 no se comparta entre dos sockets.
        # Cerramos completamente el socket de stream para evitar que su estado
        # (ultimo :WAV:SOUR, cola de respuestas) contamine measure_live.
        if self.stream_worker is not None:
            self.stream_worker.set_sweep_mode(True)
            if self.stream_worker.client is not None:
                self.stream_worker.client.close_stream()
            time.sleep(0.25)

        r0 = vals[0]
        # Reenviar el programa del solver. Si la placa se reinicio (o el parser
        # quedo a medias tras cerrar la app durante un CMD_LOAD), el VM puede
        # estar sin codigo: la telemetria sigue saliendo pero CONGELADA y el
        # barrido no tendria transitorios. Ademas deja la planta en r0.
        # Reconectar el puerto serie para asegurar estado limpio (el test aislado
        # funcionaba porque abria el puerto de cero).
        self.hil.disconnect()
        time.sleep(0.20)
        if not self.hil.connect():
            self.lbl_sweep.setText("Barrido: error reconectando CH32")
            return
        time.sleep(0.30)
        # Resincronizar el parser UART antes de enviar LOAD: evita que basura
        # en el buffer haga que el CMD_LOAD sea ignorado o mal interpretado.
        self.hil.resync()
        time.sleep(0.10)
        vin, duty, _, r_esr = self._get_params()
        self.hil.send(build_boost_load_frame(vin, r0, r_esr), "Barrido: LOAD")
        time.sleep(0.10)
        if not self.chk_ext_pwm.isChecked():
            self.hil.send(build_pwm_frame(PWM_FREQ, duty), "Barrido: PWM")
            time.sleep(0.10)
        self.hil.send(build_ctrl_frame(1), "Barrido: RUN VM")
        # Dejar que el solver llegue al regimen permanente de r0 antes de
        # medir el nivel de reposo del primer escalon.
        time.sleep(0.60)

        # Re-identificar el canal de iL con el stream ya parado: evita que un
        # arranque confundido deje todos los triggers en el canal de Vout.
        self._identify_il_channel()

        self.sl_r.blockSignals(True)
        self.sl_r.setValue(int(round(r0)))
        self.sl_r.blockSignals(False)
        # NO enviar SET_REG redundante: el LOAD ya configuro regs[7].

        self.sweep_results.clear()
        self.sweep_frozen = None
        self.sweep_steps.clear()
        self.plot_stack.setCurrentWidget(self.plot_stack.widget(0))
        self.sweep = {
            "steps": vals,
            "settle": settle,
            "idx": 0,
            "phase": "settle",
            "deadline": time.monotonic() + 0.8,
            "r_before": r0,
            "r_after": vals[1],
            "event_t": 0.0,
            "frame_count": self.stream_worker.count,
            "step_theory": None,
        }
        self.btn_sweep.setEnabled(False)
        self.sweep_timer.start()
        self.lbl_sweep.setText(
            f"Barrido iniciado: {', '.join(f'{r:g}' for r in vals)} Ohm "
            f"({settle:.1f} s/paso)"
        )

    def _on_stop_sweep(self):
        self.sweep_timer.stop()
        self.sweep_start_pending = None
        if self.stream_worker is not None:
            self.stream_worker.set_sweep_mode(False)
        self.sweep = {}
        self.sweep_frozen = None
        self.sweep_steps.clear()
        self.plot_stack.setCurrentWidget(self.plot_stack.widget(0))
        self.btn_sweep.setEnabled(True)
        self._recompute_theoretical()
        self.plot_v.setXRange(-0.005, 0.185, padding=0.02)
        self.lbl_sweep.setText("Barrido detenido")

    def _advance_sweep(self, s: dict):
        s["idx"] += 1
        s["r_before"] = s["r_after"]
        s["r_after"] = (
            s["steps"][s["idx"] + 1]
            if s["idx"] + 1 < len(s["steps"])
            else None
        )
        # Limpiar v_pre_next del paso anterior: si el barrido falla y se
        # reintenta, no queremos arrastrar un nivel de reposo viejo.
        s.pop("v_pre_next", None)
        if s["r_after"] is None:
            self._finish_sweep()
        else:
            # Asegurar que la carga fisica coincide con el nuevo r_before
            # (tras un fallo, la carga quedo en el r_before anterior).
            r0 = s["r_before"]
            self.hil.send(build_set_reg_frame(7, TS / (r0 * C_VAL)), f"Advance R={r0:g}")
            self.hil.send(build_ctrl_frame(1), "Advance: RUN VM")
            time.sleep(0.30)
            s["phase"] = "settle"
            for k in (
                "arm_count", "level_done", "il_before_meas", "il_after_meas",
                "marker_name", "event_t_pc", "il_before", "il_after",
                "attempt", "pre_hash", "arm_ready_at", "trig_off", "trig_dir",
            ):
                s.pop(k, None)
            s["deadline"] = time.monotonic() + s["settle"]

    def _hil_de_filas(self, filas, step: dict):
        """Alinea una grabacion UART y devuelve la ventana [-8, +50] ms."""
        if filas is None or len(filas) < 20:
            return None
        th = np.array([f[0] for f in filas], dtype=np.float64)
        vh = np.array([f[1] for f in filas], dtype=np.float64)
        ih = np.array([f[2] for f in filas], dtype=np.float64)
        # Descartar tramas UART corruptas (p.ej. iL=0.03 o Vout=10676).
        bueno = np.isfinite(th) & np.isfinite(ih) & np.isfinite(vh)
        bueno &= (ih >= 0.0) & (ih <= 12.0) & (vh >= 0.0) & (vh <= 40.0)
        if np.count_nonzero(bueno) < 20:
            return None
        th, vh, ih = th[bueno], vh[bueno], ih[bueno]
        if len(th) < 20:
            return None

        pre_esp, post_esp = step.get("pre_expected"), step.get("post_expected")
        delta = None
        if (
            pre_esp is not None and post_esp is not None
            and np.isfinite(pre_esp) and np.isfinite(post_esp)
            and abs(post_esp - pre_esp) > 0.25
        ):
            ancho = 5
            suav = np.convolve(ih, np.ones(ancho) / ancho, "valid")
            t_suav = th[ancho // 2: ancho // 2 + len(suav)]
            dif = np.diff(suav)
            signo = np.sign(post_esp - pre_esp)
            umbral = 0.10 * abs(post_esp - pre_esp)
            cand = np.where(dif * signo > umbral)[0]
            if len(cand):
                nw = max(4, min(20, len(ih) // 6))
                mejor, mejor_err = None, np.inf
                for k in cand:
                    antes = float(np.median(suav[max(0, k - nw):k + 1]))
                    despues = float(np.median(suav[k + 1:min(len(suav), k + 1 + nw)]))
                    err = abs(antes - pre_esp) + abs(despues - post_esp)
                    if err < mejor_err:
                        mejor_err, mejor = err, int(k)
                delta = -float(t_suav[mejor])

        if delta is None:
            # Sin niveles fiables: alinear el inicio del escalon UART con el
            # del modelo. Es el mismo criterio que usa el cuadro del DHO802.
            delta, ok = align_step_onset(th, ih, step["st"], step["si"])
            if not ok:
                delta, ok = align_step_to_theory(th, ih, step["st"], step["si"])
            if not ok:
                # Ultimo recurso: mayor salto absoluto del flujo suavizado.
                if len(ih) < 10:
                    return None
                suav = np.convolve(ih, np.ones(5) / 5, "valid")
                k = int(np.argmax(np.abs(np.diff(suav))))
                delta = -float(th[min(len(th) - 1, k + 2)])

        th_alineado = th + delta
        m = (th_alineado >= -0.008) & (th_alineado <= 0.050)
        if np.count_nonzero(m) < 8:
            return None
        return (th_alineado[m], vh[m], ih[m])

    def _update_step_hil(self, step: dict, name: str | None = None):
        """Rellena la curva UART del escalon (copia del marker o evento)."""
        name = name or step.get("marker_name") or ""
        candidatos = []
        if step.get("hil_raw"):
            candidatos.append(step["hil_raw"])
        candidatos.append(self.hil.take_marker(name))
        ventana = None
        for filas in candidatos:
            ventana = self._hil_de_filas(filas, step)
            if ventana is not None:
                break
        if ventana is None:
            # El detector de escalones del CH32 guarda 120 muestras antes y
            # 180 despues: es mas fiable que el marker cuando hubo reintentos.
            evt = step.get("event_t_pc", 0.0)
            eventos = self.hil.take_auto_events(evt - 0.05)
            eventos = [e for e in eventos if abs(e["t0"] - evt) < 1.0]
            eventos.sort(key=lambda e: abs(e["t0"] - evt))
            for ev in eventos:
                ventana = self._hil_de_filas(ev["samples"], step)
                if ventana is not None:
                    break
        if ventana is None:
            return False
        step["hil"] = ventana
        self.hil.clear_marker(name)
        return True

    def _build_sweep_panels(self):
            """Un panel por escalon; dentro, Vout e iL con 3 curvas cada uno."""
            while self.sweep_panels_layout.count():
                item = self.sweep_panels_layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()

            xlink = None
            dec = slice(None, None, 40)  # el teorico tiene 36,000 pts: mostrar 900
            # El CH32 aplica el cambio en ~1 ms y el transitorio dura ~15 ms.
            t_min, t_max = -0.008, 0.050

            def recortar(x, y):
                """Las 3 curvas se dibujan en la MISMA ventana de tiempo."""
                if x is None or len(x) == 0:
                    return x, y
                m = (x >= t_min) & (x <= t_max)
                return x[m], y[m]

            for n, step in enumerate(self.sweep_steps, start=1):
                frame = QtWidgets.QFrame()
                frame.setStyleSheet(
                    "QFrame { background-color: #161b22; border: 1px solid #30363d; "
                    "border-radius: 6px; }"
                )
                box = QtWidgets.QVBoxLayout(frame)
                box.setContentsMargins(6, 6, 6, 6)
                box.setSpacing(2)

                th, tv, ti = step["st"], step["sv"], step["si"]
                tr, vr, ir = step["rigol_t"], step["rigol_v"], step["rigol_i"]
                hil = step["hil"]

                # Calcular RMSE para este escalon (solo en ventana comun)
                m_teo = (th >= t_min) & (th <= t_max)
                m_rigol = (tr >= t_min) & (tr <= t_max)
                if (
                    not step.get("unconfirmed")
                    and np.count_nonzero(m_teo) > 10
                    and np.count_nonzero(m_rigol) > 10
                ):
                    # Interpolar teorico al tiempo del Rigol
                    v_teo_r = np.interp(tr[m_rigol], th[m_teo], tv[m_teo])
                    i_teo_r = np.interp(tr[m_rigol], th[m_teo], ti[m_teo])
                    rmse_v = float(np.sqrt(np.mean((vr[m_rigol] - v_teo_r) ** 2)))
                    rmse_i = float(np.sqrt(np.mean((ir[m_rigol] - i_teo_r) ** 2)))
                else:
                    rmse_v = rmse_i = float('nan')

                hil_txt = ""
                if hil is not None:
                    th_h, _, ih_h = hil
                    if len(ih_h) >= 10:
                        mpre = (th_h >= -0.008) & (th_h <= 0.0)
                        mpost = (th_h >= 0.030) & (th_h <= 0.050)
                        if np.count_nonzero(mpre) > 1 and np.count_nonzero(mpost) > 1:
                            pre = float(np.median(ih_h[mpre]))
                            post = float(np.median(ih_h[mpost]))
                        else:
                            pre = float(np.median(ih_h[:5]))
                            post = float(np.median(ih_h[-5:]))
                        hil_txt = f"   |   CH32 iL {pre:.2f} -> {post:.2f} A"

                # Info de alineacion
                align_info = ""
                if step.get("step_aligned"):
                    align_info = (f"   |   trigger_align={step.get('align_trigger_s',0)*1000:+.1f}ms "
                                  f"step_align={step.get('align_step_s',0)*1000:+.1f}ms")

                aviso = "   [DHO802 SIN ESCALON — repetir barrido]" if step.get("unconfirmed") else ""
                title = QtWidgets.QLabel(
                    f"Paso {n}: {step['label']}{hil_txt}{align_info}{aviso}"
                )
                title.setStyleSheet(
                    "color: #e6edf3; font-family: Consolas; font-size: 12px; font-weight: bold;"
                )
                box.addWidget(title)

                # Linea de metricas RMSE
                if np.isfinite(rmse_v):
                    metrics_lbl = QtWidgets.QLabel(
                        f"RMSE: Vout={rmse_v:.3f}V  iL={rmse_i:.3f}A  "
                        f"(ventana {t_min*1000:.0f}..{t_max*1000:.0f} ms)"
                    )
                    metrics_lbl.setStyleSheet(
                        "color: #f2cc60; font-family: Consolas; font-size: 11px;"
                    )
                    box.addWidget(metrics_lbl)

                for kind in ("v", "i"):
                    pw = pg.PlotWidget()
                    pw.setMinimumHeight(205)
                    pw.showGrid(x=True, y=True, alpha=0.22)
                    pw.addLegend(offset=(6, 6))
                    pw.setXRange(t_min, t_max, padding=0.01)

                    if kind == "v":
                        pw.setTitle("Vout (V)")
                        pw.setLabel("left", "Voltaje", units="V")
                        pw.setYRange(-1.0, 42.0)
                        color_rigol, color_hil = "#f2cc60", "#38bdf8"
                        xt, yt = recortar(th[dec], tv[dec])
                        xr, yr = recortar(tr, vr)
                        xh, yh = recortar(hil[0], hil[1]) if hil else (None, None)
                    else:
                        pw.setTitle("iL (A)")
                        pw.setLabel("left", "Corriente", units="A")
                        pw.setLabel("bottom", "Tiempo", units="s")
                        pw.setYRange(-0.5, 9.5)
                        color_rigol, color_hil = "#3fb950", "#fb923c"
                        xt, yt = recortar(th[dec], ti[dec])
                        xr, yr = recortar(tr, ir)
                        xh, yh = recortar(hil[0], hil[2]) if hil else (None, None)

                    if xt is not None and len(xt):
                        pw.plot(
                            xt, yt,
                            pen=pg.mkPen("#d2a8ff", width=1.8, style=QtCore.Qt.PenStyle.DashLine),
                            name="Teorico",
                        )
                    if xr is not None and len(xr) and not step.get("unconfirmed"):
                        pw.plot(xr, yr, pen=pg.mkPen(color_rigol, width=2.2), name="DHO802")
                    if xh is not None and len(xh):
                        pw.plot(
                            xh, yh,
                            pen=pg.mkPen(color_hil, width=2.4),
                            symbol="o", symbolSize=4, symbolBrush=color_hil,
                            name="CH32 UART",
                        )
                    if xlink is None:
                        xlink = pw
                    else:
                        pw.setXLink(xlink)
                    box.addWidget(pw)
                self.sweep_panels_layout.addWidget(frame)

    def _finish_sweep(self):
        self.sweep_timer.stop()
        if self.stream_worker is not None:
            self.stream_worker.set_sweep_mode(False)
        self.sweep = {}
        self.btn_sweep.setEnabled(True)
        self._recompute_theoretical()
        self.plot_v.setXRange(-0.005, 0.185, padding=0.02)
        resumen = "\n".join(self.sweep_results[-4:])
        self.lbl_sweep.setText(
            f"Barrido finalizado ({len(self.sweep_results)} capturas):\n{resumen}"
        )

        # Ultimo intento de rellenar la curva UART de los escalones a los que
        # les falto telemetria al cerrar el marker (con eventos automaticos).
        for step in self.sweep_steps:
            if step.get("hil") is None:
                self._update_step_hil(step)

        # Mostramos un panel por escalon para que las curvas no queden
        # amontonadas: cada panel tiene solo 3 curvas por magnitud.
        self._build_sweep_panels()
        self.plot_stack.setCurrentWidget(self.sweep_view)

    def _capture_hil_window(
        self, st: np.ndarray, si: np.ndarray, evt_idx: int
    ) -> tuple | None:
        """Ventana UART del escalon, capturada despues de que el CH32 responde.

        Se llama al guardar el CSV (1-3 s despues del comando): el cambio de
        carga tarda en aplicarse y aun no estaba en el buffer antes. La
        busqueda del cruce se acota al tramo posterior al comando, asi que no
        se confunde con escalones anteriores.
        """
        with self.hil.lock:
            if len(self.hil.t_data) < 4:
                return None
            t_h = np.array(list(self.hil.t_data), dtype=np.float64)
            v_h = np.array(list(self.hil.v_data), dtype=np.float64)
            i_h = np.array(list(self.hil.i_data), dtype=np.float64)
            now_idx = int(self.hil.sample_idx)
        n = len(i_h)
        pos = int(evt_idx) - (now_idx - n)
        if pos < 5 or pos >= n - 5:
            # El escalon ya salio del deque: usar toda la ventana disponible.
            pos = 5
        ini = max(0, pos - 30)
        fin = n
        tw = t_h[ini:fin] - float(t_h[pos])
        vw, iw = v_h[ini:fin], i_h[ini:fin]

        # Alinear usando la nueva funcion robusta (busca cruce y alinea a t=0 teorico)
        delta, ok = align_step_to_theory(tw, iw, st, si)
        if ok:
            tw = tw + delta
            return tw, vw, iw

        # Fallback: si no se pudo alinear, devolver ventana sin alinear
        t_step = float(st[int(np.argmax(np.abs(np.diff(si))))])
        return tw + t_step, vw, iw

    def _save_step_csv(self, frame: dict, s: dict):
        t = frame["t"]
        v = frame["vout_phys"]
        i = frame["il_phys"]
        st, sv, si = s["step_theory"]

        # 1) Alinear el INICIO del escalon medido con t=0 del modelo. Con el
        #    disparo SINGLE en el 25% del escalon, el cambio de carga queda a
        #    ~0.2 ms del trigger; se corrige con la deteccion de onset.
        delta_step, step_ok = align_step_onset(t, i, st, si)
        if not step_ok:
            delta_step, step_ok = align_step_to_theory(t, i, st, si)
        t_aligned = t + delta_step
        frame["t_plot"] = t_aligned
        frame["align_step_s"] = delta_step
        frame["step_aligned"] = step_ok
        delta_trigger = delta_step

        # 2) Niveles medidos en la ventana ya alineada (referencia real para
        #    la curva UART y para el panel).
        pre_w = (t_aligned >= -0.010) & (t_aligned <= -0.002)
        post_w = (t_aligned >= 0.030) & (t_aligned <= 0.050)
        pre_meas = (
            float(np.median(i[pre_w])) if np.count_nonzero(pre_w) >= 5
            else float("nan")
        )
        post_meas = (
            float(np.median(i[post_w])) if np.count_nonzero(post_w) >= 5
            else float("nan")
        )

        # Nivel de reposo del SIGUIENTE paso, en volts del canal de iL (el
        # trigger del proximo escalon se arma con este valor medido).
        i_ch_used = frame.get("i_ch_used", self.i_ch)
        i_raw = frame["v_ch2_raw"] if i_ch_used == "CHAN2" else frame["v_ch1_raw"]
        if np.count_nonzero(post_w) >= 5:
            s["v_pre_next"] = float(np.median(i_raw[post_w]))

        # 3) Ajuste de nivel inicial: el modelo parte del punto teorico y el
        #    convertidor real del punto medido (puede diferir ~1 V / 0.1 A).
        #    Corregimos la CURVA teorica con ese offset; la dinamica no cambia.
        if np.count_nonzero(pre_w) >= 5:
            v_pre_meas = float(np.median(v[pre_w]))
            dv = v_pre_meas - float(np.median(np.interp(
                t_aligned[pre_w], st, sv, left=sv[0], right=sv[-1]
            )))
            di = pre_meas - float(np.median(np.interp(
                t_aligned[pre_w], st, si, left=si[0], right=si[-1]
            )))
            if np.isfinite(dv) and abs(dv) < 5.0:
                sv = sv + dv
            if np.isfinite(di) and abs(di) < 2.0:
                si = si + di

        # 4) Recortar a la ventana de interes y decimar a ~8 us para el CSV.
        keep = (t_aligned >= -CAPTURE_PRE_S) & (t_aligned <= CAPTURE_POST_S)
        if np.count_nonzero(keep) < 20:
            keep = np.ones_like(t_aligned, dtype=bool)
        t_k, v_k, i_k = t_aligned[keep], v[keep], i[keep]
        dt_k = float(np.median(np.diff(t_k))) if len(t_k) > 1 else 0.0
        dec = max(1, int(round(8e-6 / dt_k))) if dt_k > 0 else 1
        t_k, v_k, i_k = t_k[::dec], v_k[::dec], i_k[::dec]
        v_teo_k = np.interp(t_k, st, sv, left=sv[0], right=sv[-1])
        i_teo_k = np.interp(t_k, st, si, left=si[0], right=si[-1])

        r0, r1 = s["r_before"], s["r_after"]

        # Construir el escalon y rellenar la curva UART ANTES de guardar el
        # CSV: asi el fichero incluye tambien la telemetria del CH32, no solo
        # el DHO802 y el modelo.
        step = {
            "label": f"{r0:g} -> {r1:g} Ohm",
            "st": st.copy(), "sv": sv.copy(), "si": si.copy(),
            "rigol_t": t_k.copy(), "rigol_v": v_k.copy(), "rigol_i": i_k.copy(),
            "hil": None,
            "marker_name": s.get("marker_name"),
            "event_t_pc": s.get("event_t_pc"),
            "il_before": s.get("il_before"),
            "il_after": s.get("il_after"),
            "r_before": r0,
            "r_after": r1,
            "pre_expected": pre_meas,
            "post_expected": post_meas,
            "unconfirmed": bool(s.get("unconfirmed")),
            "align_trigger_s": delta_trigger,
            "align_step_s": delta_step if step_ok else 0.0,
            "step_aligned": step_ok,
        }
        step["hil_raw"] = self.hil.take_marker(s.get("marker_name") or "")
        self._update_step_hil(step)
        hil = step["hil"]
        if hil is not None:
            th_h, vh_h, ih_h = hil
            v_hil_k = np.interp(t_k, th_h, vh_h, left=np.nan, right=np.nan)
            i_hil_k = np.interp(t_k, th_h, ih_h, left=np.nan, right=np.nan)
        else:
            v_hil_k = np.full_like(t_k, np.nan)
            i_hil_k = np.full_like(t_k, np.nan)

        fname = (
            f"rigol_loadstep_{s['idx'] + 1:02d}_{r0:g}to{r1:g}_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        )
        with open(fname, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "tiempo_s", "Rigol_Vout_V", "Teorico_Vout_V", "CH32_Vout_V",
                "Rigol_iL_A", "Teorico_iL_A", "CH32_iL_A",
            ])
            for row in zip(t_k, v_k, v_teo_k, v_hil_k, i_k, i_teo_k, i_hil_k):
                writer.writerow([
                    ("nan" if not np.isfinite(x) else f"{x:.6f}") for x in row
                ])

        rmse_v = float(np.sqrt(np.mean((v_k - v_teo_k) ** 2)))
        rmse_i = float(np.sqrt(np.mean((i_k - i_teo_k) ** 2)))
        msg = (
            f"Paso {s['idx'] + 1}: {r0:g}->{r1:g} Ohm | "
            f"V {float(np.percentile(v_k, 5)):.1f}->{float(np.percentile(v_k, 95)):.1f} | "
            f"iL {float(np.percentile(i_k, 5)):.2f}->{float(np.percentile(i_k, 95)):.2f} | "
            f"RMSE {rmse_v:.2f}V/{rmse_i:.2f}A | "
            f"step_align={delta_step*1000:+.2f}ms"
            f"{'' if step_ok else ' (sin onset)'} | {fname}"
        )
        self.sweep_results.append(msg)
        self.lbl_sweep.setText(msg + f"\n({len(self.sweep_results)} capturas guardadas)")

        # Cuadro del DHO802 ya alineado, recortado y decimado.
        hil_plot = step["hil"]
        self.sweep_frozen = {
            "t": t_k.copy(),
            "v": v_k.copy(),
            "i": i_k.copy(),
            "st": st.copy(),
            "sv": sv.copy(),
            "si": si.copy(),
            "hil": hil_plot,
        }
        self.sweep_steps.append(step)
        # Si al cerrar el marker faltan muestras posteriores, reintentamos
        # 180/600 ms despues. No se deja para el final del barrido.
        if hil_plot is None:
            QtCore.QTimer.singleShot(
                180, lambda st=step: self._update_step_hil(st)
            )
            QtCore.QTimer.singleShot(
                600, lambda st=step: self._update_step_hil(st)
            )
        self.sweep_frozen["hil"] = step["hil"]

    def _sweep_tick(self):
        pendiente = getattr(self, "sweep_start_pending", None)
        if pendiente is not None:
            vals, settle, limite = pendiente
            if self.stream_worker is not None and self.stream_worker.count > 0:
                self.sweep_start_pending = None
                self._begin_sweep(vals, settle)
            elif time.monotonic() > limite:
                self.sweep_start_pending = None
                self.sweep_timer.stop()
                self.btn_sweep.setEnabled(True)
                self.lbl_sweep.setText("Barrido: DHO802 no entrego cuadros")
            return

        if not self.sweep or self.stream_worker is None:
            self._on_stop_sweep()
            return

        now = time.monotonic()
        s = self.sweep
        phase = s["phase"]

        if phase == "settle":
            if now < s["deadline"]:
                return
            r0, r1 = s["r_before"], s["r_after"]
            vin, duty, _, _ = self._get_params()
            denom = max(0.05, 1.0 - duty) ** 2
            s["il_before"] = vin / (denom * max(0.1, r0))
            s["il_after"] = vin / (denom * max(0.1, r1))
            s["phase"] = "arm"
            s["deadline"] = now + 8.0
            self.lbl_sweep.setText(
                f"Paso {s['idx'] + 1}/{len(s['steps']) - 1}: "
                f"{r0:g} -> {r1:g} Ohm | armando DHO802 (SINGLE)..."
            )
            return

        if phase == "arm":
            # Nivel de reposo en VOLTS del canal de iL.
            #   1) `v_pre_next` = nivel final MEDIDO en el cuadro RAW anterior:
            #      es exacto y no depende del osciloscopio en ese instante.
            #   2) Si no hay cuadro previo (primer paso), se mide EN VIVO con el
            #      scope en RUN/AUTO. Nunca se usa VAVG sobre un cuadro STOP: esa
            #      media mezcla pre y post del escalon anterior y desplazaba el
            #      nivel de disparo fuera del escalon real (fallaba 15->20 Ohm).
            with self.hil.lock:
                uart_i = float(self.hil.latest_i)
                uart_v = float(self.hil.latest_v)
            client = self.stream_worker.client
            v_pre = s.get("v_pre_next")
            if v_pre is not None:
                v_pre = float(v_pre)
                s["v_pre_src"] = "cuadro previo"
            else:
                v_scope = None
                if client is not None:
                    try:
                        v_scope = client.measure_live(self.i_ch)
                    except Exception:
                        v_scope = None
                # Validar que la lectura del scope corresponde a iL, no a Vout.
                # iL esperado en volts = uart_i * (VDD_DAC / IL_MAX_DAC).
                # Vout en volts ~= uart_v * (VDD_DAC / VOUT_MAX_DAC) ≈ 1.9-2.0 V.
                # Si v_scope está cerca de Vout y lejos de iL, es el canal equivocado.
                uart_i_v = uart_i * (VDD_DAC / IL_MAX_DAC)
                uart_v_v = uart_v * (VDD_DAC / VOUT_MAX_DAC)
                if (v_scope is not None and 0.02 < v_scope < 3.5
                    and abs(v_scope - uart_i_v) < 0.5 * max(uart_i_v, 0.3)
                    and abs(v_scope - uart_v_v) > 0.3):
                    v_pre = float(v_scope)
                    s["v_pre_src"] = "DHO802 en vivo"
                else:
                    v_scope = None  # forzar fallback
                    teo_pre = float(s["il_before"])
                    if (
                        0.2 < uart_i < IL_MAX_DAC * 1.2
                        and abs(uart_i - teo_pre) < 0.45 * max(teo_pre, 0.2)
                    ):
                        pre_i = uart_i
                    else:
                        pre_i = teo_pre
                    v_pre = pre_i * (VDD_DAC / IL_MAX_DAC)
                    s["v_pre_src"] = "UART/modelo"

            r0, r1 = float(s["r_before"]), float(s["r_after"])
            # El sensor de iL es lineal: el nivel final se escala por R.
            v_post = float(v_pre) * (r0 / max(0.1, r1))
            slope = "POS" if r1 < r0 else "NEG"
            # Nivel de disparo robusto (probado contra el DHO802 real):
            #   POS (iL sube, r1<r0): la senal va de v_pre -> v_post
            #     ej. 0.785 -> 1.553 V. El DHO802 NO dispara si el nivel esta
            #     muy cerca de v_pre (<0.95) ni muy cerca de v_post.
            #     Rango fiable: ~0.95 .. ~1.30 V. Usamos punto medio + margen.
            #   NEG (iL baja, r1>r0): la senal va de v_pre -> v_post
            #     ej. 1.041 -> 0.785 V. El scope dispara fiable DENTRO de la
            #     banda de ripple final (0.785..0.85 V). Usamos v_post + offset
            #     (trig_off en reintentos).
            if slope == "POS":
                level = float(v_pre) + 0.5 * (v_post - float(v_pre))
                # Clamp a zona fiable
                level = max(level, 0.95)
                level = min(level, 1.30)
            else:
                off = float(s.get("trig_off", 0.0))
                level = float(v_post) + off
                # Debe quedar por debajo del reposo para que el flanco lo cruce
                level = min(level, float(v_pre) - 0.02)
            level = float(np.clip(level, -3.5, 3.5))
            s["trig_dir"] = 1.0 if v_post >= float(v_pre) else -1.0
            s["v_pre"] = float(v_pre)
            s["v_post_est"] = v_post
            s["trig_level"] = level
            s["trig_ch"] = self.i_ch
            s["uart_pre_i"] = uart_i
            s["uart_pre_v"] = uart_v
            self.stream_worker.request_capture(level, slope, self.i_ch)
            s["phase"] = "arming"
            s["deadline"] = now + 6.0
            return

        if phase == "arming":
            state, _, err = self.stream_worker.capture_status()
            if state == "armed":
                r0, r1 = s["r_before"], s["r_after"]
                vin, duty, _, r_esr = self._get_params()
                self.sl_r.blockSignals(True)
                self.sl_r.setValue(int(round(r1)))
                self.sl_r.blockSignals(False)

                # Grabar la telemetria UART desde el comando (60 muestras de
                # historia + todo lo posterior).
                marker_name = f"step{s['idx']}_{s.get('attempt', 0)}"
                s["marker_name"] = marker_name
                s["event_t_pc"] = time.monotonic()
                self.hil.start_marker(marker_name)
                self.hil.send(
                    build_set_reg_frame(7, TS / (r1 * C_VAL)),
                    f"R {r0:g}->{r1:g}",
                )

                st, sv, si = simulate_boost_load_step(
                    vin, duty, r0, r1, r_esr,
                    use_esr=self.chk_esr.isChecked(),
                )
                s["step_theory"] = (st, sv, si)
                self.curve_v_teo.setData(st, sv, autoRange=False)
                self.curve_i_teo.setData(st, si, autoRange=False)
                self.plot_v.setXRange(st[0], max(st[-1], 0.18), padding=0.02)

                s["event_t"] = time.monotonic()
                s["phase"] = "capturing"
                s["deadline"] = s["event_t"] + 4.5
                self.stream_worker.set_capture_go()
                self.lbl_sweep.setText(
                    f"Paso {s['idx'] + 1}/{len(s['steps']) - 1}: "
                    f"{r0:g} -> {r1:g} Ohm | capturando transicion..."
                )
                return
            if state == "failed" or now > s["deadline"]:
                self._retry_step(s, f"no se pudo armar ({err or 'timeout'})")
            return

        if phase == "capturing":
            state, raw, err = self.stream_worker.capture_status()
            if state == "done" and raw is not None:
                frame = self._capture_to_frame(raw, s)
                if self._capture_has_step(frame, s):
                    s["unconfirmed"] = False
                    try:
                        self._save_step_csv(frame, s)
                    except Exception as exc:  # noqa: BLE001 - nunca colgar el barrido
                        s["csv_error"] = f"{type(exc).__name__}: {exc}"
                        print(f"[CSV] error en paso {s['idx'] + 1}: {exc}", file=sys.stderr)
                        traceback.print_exc()
                        self.lbl_sweep.setText(
                            f"Paso {s['idx'] + 1}: capturado, error al guardar CSV: {exc}"
                        )
                    self._advance_sweep(s)
                else:
                    self._retry_step(s, "el cuadro no contiene el escalon")
                return
            if state == "failed" or now > s["deadline"]:
                self._retry_step(s, err or "timeout de captura")
            return

    def _capture_to_frame(self, raw: dict, s: dict) -> dict:
        """Convierte el cuadro RAW (volts de CH1/CH2) a Vout e iL fisicos.

        Con la adquisicion parada no hay cuadros retrasados: CH1 y CH2 son
        exactamente los canales fisicos. Aun asi se verifica el mapeo contra la
        telemetria y se recalibran las ganancias con el nivel de reposo.
        """
        t = raw["t"]
        # Ventana de reposo MUY anterior al escalon: con el trigger al 50% del
        # escalon, [-10,-2] ms ya cae sobre el flanco y sesgaria la calibracion.
        pre = (t >= -0.030) & (t <= -0.010)
        uart_i = float(s.get("uart_pre_i") or 0.0)
        uart_v = float(s.get("uart_pre_v") or 0.0)
        i_ch = self.i_ch

        # 1) Identificacion por la DIRECCION del escalon: iL cambia con 1/R y
        #    Vout se queda casi igual. Es independiente de la telemetria y del
        #    orden de las respuestas SCPI.
        r0, r1 = float(s["r_before"]), float(s["r_after"])
        onset, _, _ = _step_onset_time(t, raw["ch1"])
        if onset is not None:
            w_pre = (t >= onset - 0.010) & (t <= onset - 0.002)
            w_post = (t >= onset + 0.030) & (t <= onset + 0.050)
        else:
            w_pre = pre
            w_post = (t >= 0.030) & (t <= 0.050)
        if np.count_nonzero(w_pre) >= 10 and np.count_nonzero(w_post) >= 10:
            d1 = float(np.median(raw["ch1"][w_post]) - np.median(raw["ch1"][w_pre]))
            d2 = float(np.median(raw["ch2"][w_post]) - np.median(raw["ch2"][w_pre]))
            esperado = 1.0 if r1 < r0 else -1.0  # iL sube al bajar R
            if abs(d1) > 1.4 * abs(d2) and np.sign(d1) == esperado:
                i_ch = "CHAN1"
            elif abs(d2) > 1.4 * abs(d1) and np.sign(d2) == esperado:
                i_ch = "CHAN2"
            elif np.count_nonzero(pre) >= 10 and uart_i > 0.3 and uart_v > 3.0:
                # 2) Empate: comparar el reposo con la telemetria.
                vi = uart_i * (VDD_DAC / IL_MAX_DAC)
                vv = uart_v * (VDD_DAC / VOUT_MAX_DAC)
                m1 = float(np.median(raw["ch1"][pre]))
                m2 = float(np.median(raw["ch2"][pre]))
                err_a = abs(m1 - vi) / max(vi, 0.05) + abs(m2 - vv) / max(vv, 0.05)
                err_b = abs(m1 - vv) / max(vv, 0.05) + abs(m2 - vi) / max(vi, 0.05)
                i_ch = "CHAN1" if err_a <= err_b else "CHAN2"

        if i_ch == "CHAN2":
            ch_i, ch_v = raw["ch2"], raw["ch1"]
        else:
            ch_i, ch_v = raw["ch1"], raw["ch2"]

        cal_i = self.stream_worker.cal_i or (IL_MAX_DAC / VDD_DAC) * (512.0 / 511.0)
        cal_v = self.stream_worker.cal_v or (VOUT_MAX_DAC / VDD_DAC) * (512.0 / 511.0)
        if np.count_nonzero(pre) >= 10 and uart_i > 0.3 and uart_v > 3.0:
            ri = float(np.median(ch_i[pre]))
            rv = float(np.median(ch_v[pre]))
            if ri > 0.05:
                c = uart_i / ri
                if 2.0 < c < 5.0:
                    cal_i = c
            if rv > 0.05:
                c = uart_v / rv
                if 8.0 < c < 18.0:
                    cal_v = c
        self.i_ch = i_ch
        self.stream_worker.cal_i = cal_i
        self.stream_worker.cal_v = cal_v
        return {
            "t": t,
            "il_phys": ch_i * cal_i,
            "vout_phys": ch_v * cal_v,
            "v_ch1_raw": raw["ch1"],
            "v_ch2_raw": raw["ch2"],
            "i_ch_used": i_ch,
            "data_hash": hash(raw["ch1"].tobytes()),
            "host_t": raw["host_t"],
        }

    def _capture_has_step(self, frame: dict, s: dict) -> bool:
        """Comprueba que el cuadro disparado contiene de verdad el escalon.

        Las ventanas se miden respecto al ONSET detectado, no al trigger: con
        el disparo al 50% del escalon, [-10,-2] ms ya esta sobre el flanco.
        """
        t, i = frame["t"], frame["il_phys"]
        onset, _, _ = _step_onset_time(t, i)
        if onset is not None and -0.050 < onset < 0.100:
            pre_w = (t >= onset - 0.010) & (t <= onset - 0.002)
            post_w = (t >= onset + 0.030) & (t <= onset + 0.050)
        else:
            pre_w = (t >= -0.010) & (t <= -0.002)
            post_w = (t >= 0.030) & (t <= 0.050)
        if np.count_nonzero(pre_w) < 10 or np.count_nonzero(post_w) < 10:
            return False
        pre = float(np.median(i[pre_w]))
        post = float(np.median(i[post_w]))
        d_meas = post - pre
        d_exp = float(s["il_after"]) - float(s["il_before"])
        if abs(d_exp) < 0.2:
            return abs(d_meas) > 0.2
        return (d_meas * d_exp > 0) and abs(d_meas) > 0.55 * abs(d_exp)

    def _retry_step(self, s: dict, motivo: str):
        """Repite el escalon (vuelve a R previa y rearma la captura)."""
        attempt = int(s.get("attempt", 0))
        if attempt < 3:
            s["attempt"] = attempt + 1
            r0 = s["r_before"]
            self.hil.send(
                build_set_reg_frame(7, TS / (r0 * C_VAL)),
                f"R {r0:g} (rearme)",
            )
            self.hil.send(build_ctrl_frame(1), "rearme: RUN VM")
            # Mover el nivel de disparo HACIA EL REPOSO (dentro del escalon): si
            # la estimacion por 1/R se quedo corta o larga, el nivel cae fuera
            # de la banda de ripple final y el scope no dispara nunca. No se
            # cambia de canal: la identificacion CH1/CH2 ya es fiable.
            if "dispar" in motivo.lower():
                seq = [0.0, 0.015, 0.030, 0.045]
                s["trig_off"] = -float(s.get("trig_dir", 1.0)) * seq[
                    min(attempt + 1, len(seq) - 1)
                ]
            if s.get("marker_name"):
                self.hil.clear_marker(s["marker_name"])
            for key in (
                "marker_name", "event_t_pc", "uart_pre_i",
                "uart_pre_v", "step_theory",
            ):
                s.pop(key, None)
            s["phase"] = "settle"
            s["deadline"] = time.monotonic() + max(0.6, s["settle"] * 0.6)
            self.lbl_sweep.setText(
                f"Paso {s['idx'] + 1}: {motivo}; reintento {s['attempt']}/3"
            )
            return
        s["unconfirmed"] = True
        self.sweep_results.append(
            f"Paso {s['idx'] + 1}: {s['r_before']:g}->{s['r_after']:g} Ohm "
            f"[SIN CAPTURA: {motivo}]"
        )
        self.lbl_sweep.setText(self.sweep_results[-1])
        self._advance_sweep(s)

    def _rearm_stream_auto(self, s: dict, level_hold: bool = False):
        """Devuelve el DHO802 al visor en vivo (RUN/AUTO)."""
        if self.stream_worker is not None:
            self.stream_worker.set_sweep_mode(False)

    def _on_capture_rigol(self):
        ip = self._rigol_ip()
        try:
            vdd = float(self.in_vdd.text().strip().replace(",", "."))
        except ValueError:
            vdd = VDD_DAC

        self.btn_rigol.setEnabled(False)
        self.btn_rigol.setText("Descargando DHO802...")
        QtWidgets.QApplication.processEvents()

        try:
            rigol = RigolDHO802Client(ip=ip)
            res = rigol.fetch_scaled_waveforms(
                swap_channels=self.chk_swap_ch.isChecked(),
                vdd=vdd,
                vout_max=VOUT_MAX_DAC,
                il_max=IL_MAX_DAC,
            )
            self.rigol_data = res
            t_r = res["t"]
            v_r = res["vout_phys"]
            i_r = res["il_phys"]

            # t=0 del preambulo es el disparo, no el arranque del boost.
            # Alinear por correlacion con el teorico para que las curvas
            # se superpongan de verdad.
            delta = align_capture_to_theory(
                t_r, v_r, i_r, self.teo_t, self.teo_v, self.teo_i
            )
            t_r = t_r + delta
            res["t"] = t_r
            res["align_s"] = delta

            for cur in (self.curve_v_teo, self.curve_v_rigol, self.curve_v_hil,
                        self.curve_i_teo, self.curve_i_rigol, self.curve_i_hil):
                cur.setVisible(True)

            # Graficar SIEMPRE que haya datos, antes de cualquier calculo.
            # autoRange=False evita que el zoom salte entre 20 ms y 180 ms
            # cada vez que llega una trama UART del CH32.
            self.curve_v_rigol.setData(t_r, v_r, autoRange=False)
            self.curve_i_rigol.setData(t_r, i_r, autoRange=False)
            x_min = min(-0.005, float(t_r[0]))
            x_max = max(
                float(self.teo_t[-1]) if len(self.teo_t) else 0.0,
                float(t_r[-1]),
                0.18,
            )
            self.plot_v.setXRange(x_min, x_max, padding=0.02)
            self.plot_i.setXRange(x_min, x_max, padding=0.02)
            QtWidgets.QApplication.processEvents()

            if len(t_r) == 0:
                raise ValueError("El DHO802 devolvio 0 puntos: revisa :WAV:DATA?")

            t_end = float(self.teo_t[-1]) if len(self.teo_t) else 0.0
            valid_mask = (t_r >= 0.0) & (t_r <= t_end)
            if np.any(valid_mask) and len(self.teo_t):
                t_cmp = t_r[valid_mask]
                v_teo_interp = np.interp(t_cmp, self.teo_t, self.teo_v)
                i_teo_interp = np.interp(t_cmp, self.teo_t, self.teo_i)
                rmse_v = float(np.sqrt(np.mean((v_r[valid_mask] - v_teo_interp) ** 2)))
                rmse_i = float(np.sqrt(np.mean((i_r[valid_mask] - i_teo_interp) ** 2)))
                n_cmp = int(np.count_nonzero(valid_mask))
            else:
                rmse_v = rmse_i = float("nan")
                n_cmp = 0

            fname = f"rigol_dho802_boost_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            if len(self.teo_t):
                v_teo_all = np.interp(t_r, self.teo_t, self.teo_v, left=0.0, right=self.teo_v[-1])
                i_teo_all = np.interp(t_r, self.teo_t, self.teo_i, left=0.0, right=self.teo_i[-1])
            else:
                v_teo_all = np.zeros_like(t_r)
                i_teo_all = np.zeros_like(t_r)

            with open(fname, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "tiempo_s",
                    "Rigol_CH1_raw_V",
                    "Rigol_CH2_raw_V",
                    "Rigol_Vout_escalado_V",
                    "Teorico_Vout_V",
                    "Rigol_iL_escalado_A",
                    "Teorico_iL_A",
                ])
                for row in zip(t_r, res["v_ch1_raw"], res["v_ch2_raw"], v_r, v_teo_all, i_r, i_teo_all):
                    writer.writerow([f"{x:.6f}" for x in row])

            aviso = ""
            if n_cmp == 0:
                aviso = "\nAVISO: ninguna muestra en 0..teo; revisa el disparo del DHO802."

            self.lbl_metrics.setText(
                f"Equipo: {res['idn'][:36]}\n"
                f"Puntos DHO802 : {len(t_r)} pts | ventana {t_r[0]:.4f}..{t_r[-1]:.4f} s\n"
                f"Alineacion    : {delta * 1000.0:+.2f} ms (t=0=arranque HIL)\n"
                f"Puntos comparados: {n_cmp}\n"
                f"RMSE Vout     : {rmse_v:.3f} V\n"
                f"RMSE iL       : {rmse_i:.3f} A\n"
                f"CSV Guardado  : {fname}{aviso}"
            )
        except Exception as exc:
            self.lbl_metrics.setText(f"Error DHO802 ({ip}):\n{exc}")
        finally:
            self.btn_rigol.setEnabled(True)
            self.btn_rigol.setText("Descargar DHO802 Ahora + Comparar + CSV")

    def _on_export_hil_csv(self):
        with self.hil.lock:
            if not self.hil.t_data:
                self.lbl_metrics.setText("No hay datos HIL para exportar.")
                return
            rows = list(zip(self.hil.t_data, self.hil.v_data, self.hil.i_data))

        fname = f"hil_ch32_boost_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        with open(fname, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["tiempo_s", "HIL_Vout_V", "HIL_iL_A"])
            for tv, vv, iv in rows:
                writer.writerow([f"{tv:.6f}", f"{vv:.4f}", f"{iv:.4f}"])
        self.lbl_metrics.setText(f"Telemetria HIL guardada:\n{fname} ({len(rows)} pts)")

    def _recover_uart(self):
        """Reconecta el CH32 sin borrar el buffer de telemetria."""
        self.hil.disconnect()
        if self.hil.connect(self.in_port.text().strip()):
            vin, duty, r_load, r_esr = self._get_params()
            self.hil.send(build_boost_load_frame(vin, r_load, r_esr), "CMD_LOAD (recuperacion)")
            if not self.chk_ext_pwm.isChecked():
                self.hil.send(build_pwm_frame(PWM_FREQ, duty), "PWM (recuperacion)")
            self.hil.send(build_ctrl_frame(1), "RUN (recuperacion)")

    def _calibrate_rigol(self, frame: dict | None = None) -> bool:
        """Ajusta ganancias y cableado comparando VAVG del DHO802 con el CH32.

        Se usan las medidas VAVG (socket propio, sin la cola de WAV:DATA?) por-
        que el cuadro descargado puede quedar retenido tras un trigger NORMAL y
        hacia que la autodeteccion invirtiera los canales.
        """
        if self.stream_worker is None:
            return False
        with self.hil.lock:
            uart_v, uart_i = self.hil.latest_v, self.hil.latest_i
        if uart_v < 5.0 or uart_i < 0.3:
            return False
        client = self.stream_worker.client
        ch1 = ch2 = None
        if client is not None:
            ch1 = client.measure_dc("CHAN1")
            ch2 = client.measure_dc("CHAN2")
        if (
            ch1 is None or ch2 is None
            or not (0.05 < ch1 < 6.0) or not (0.05 < ch2 < 6.0)
        ):
            if frame is None:
                frame = self.stream_worker.latest
            if frame is None:
                return False
            ch1 = float(np.median(frame["v_ch1_raw"]))
            ch2 = float(np.median(frame["v_ch2_raw"]))
            if ch1 <= 0.05 or ch2 <= 0.05:
                return False

        # VAVG fisico: un canal ~= 0.31 V/A de iL, el otro ~= Vout/12.3.
        v_i = max(0.05, uart_i / (IL_MAX_DAC / VDD_DAC))
        v_v = max(0.05, uart_v / (VOUT_MAX_DAC / VDD_DAC))
        err_a = abs(ch1 - v_i) / max(v_i, 0.1) + abs(ch2 - v_v) / max(v_v, 0.1)
        err_b = abs(ch1 - v_v) / max(v_v, 0.1) + abs(ch2 - v_i) / max(v_i, 0.1)
        ch1_is_il = err_a < err_b
        self.i_ch = "CHAN1" if ch1_is_il else "CHAN2"
        raw_i, raw_v = (ch1, ch2) if ch1_is_il else (ch2, ch1)

        # El orden de los bloques WAV:DATA? no es estable: se comprueba contra
        # los VAVG fisicos para decidir como interpretar v_ch1_raw/v_ch2_raw.
        swap_flag = ch1_is_il
        if frame is None:
            frame = self.stream_worker.latest
        if frame is not None:
            f1 = float(np.median(frame["v_ch1_raw"]))
            f2 = float(np.median(frame["v_ch2_raw"]))
            if f1 > 0.05 and f2 > 0.05:
                directo = abs(f1 - ch1) + abs(f2 - ch2)
                invertido = abs(f1 - ch2) + abs(f2 - ch1)
                swap_flag = directo < invertido
        cal_v = uart_v / max(0.05, raw_v)
        cal_i = uart_i / max(0.05, raw_i)
        # Ganancias fuera de rango = medida VAVG invalida: usamos las
        # nominales verificadas contra este CH32 y este DHO802.
        if not (8.0 < cal_v < 18.0):
            cal_v = VOUT_MAX_DAC / VDD_DAC * (512.0 / 511.0)
        if not (2.0 < cal_i < 5.0):
            cal_i = IL_MAX_DAC / VDD_DAC * (512.0 / 511.0)

        # Validacion final: si con este mapeo el cuadro no da ~24 V y unos
        # amperios razonables, invertimos la interpretacion de los campos.
        if frame is not None:
            f1 = float(np.median(frame["v_ch1_raw"]))
            f2 = float(np.median(frame["v_ch2_raw"]))
            v_field = f2 if swap_flag else f1
            i_field = f1 if swap_flag else f2
            if not (10.0 < v_field * cal_v < 40.0 and 0.1 < i_field * cal_i < 8.0):
                swap_flag = not swap_flag
        if self.chk_swap_ch.isChecked() != swap_flag:
            self.chk_swap_ch.blockSignals(True)
            self.chk_swap_ch.setChecked(swap_flag)
            self.chk_swap_ch.blockSignals(False)
        self.stream_worker.swap_channels = swap_flag
        self.stream_worker.cal_v = cal_v
        self.stream_worker.cal_i = cal_i
        return True

    def _update_plots(self):
            # El stream del DHO802 corre en su propio hilo: aqui solo tomamos el
            # ultimo cuadro y lo graficamos. Nunca enviamos STOP al osciloscopio.
            if (
                not self.ch_autodetected
                and self.stream_worker is not None
                and self.stream_worker.latest is not None
            ):
                if self._calibrate_rigol():
                    self.ch_autodetected = True
            if self.stream_worker is not None:
                frame, err, count = self.stream_worker.get_latest()
                if err:
                    self.lbl_stream.setText(f"Stream DHO802: {err[:90]}")
                else:
                    self.lbl_stream.setText(f"Stream DHO802: RUN continuo | {count} cuadros")
                if frame is not None and frame["host_t"] > self.last_stream_host_t:
                    self.last_stream_host_t = frame["host_t"]
                    if self.sweep_frozen is None:
                        t_r = frame.get("t_plot", frame["t"])
                        self.curve_v_rigol.setData(t_r, frame["vout_phys"], autoRange=False)
                        self.curve_i_rigol.setData(t_r, frame["il_phys"], autoRange=False)
                        self.curve_v_rigol.setVisible(True)
                        self.curve_i_rigol.setVisible(True)
                        if not self.sweep:
                            x_min = min(-0.005, float(frame["t"][0]))
                            x_max = max(float(frame["t"][-1]), 0.18)
                            self.plot_v.setXRange(x_min, x_max, padding=0.02)

            # --- HIL: cache numpy arrays, solo recomputar si hay datos nuevos ---
            with self.hil.lock:
                samples = self.hil.sample_idx
                acks = self.hil.ack_count
                v_now = self.hil.latest_v
                i_now = self.hil.latest_i
                data_dirty = (samples != self._hil_last_sample_idx)

            if data_dirty:
                # Hay datos nuevos: convertir deques a numpy
                with self.hil.lock:
                    self._hil_t_cached = np.array(self.hil.t_data, dtype=np.float64)
                    self._hil_v_cached = np.array(self.hil.v_data, dtype=np.float64)
                    self._hil_i_cached = np.array(self.hil.i_data, dtype=np.float64)
                    self._hil_last_sample_idx = samples
                self._hil_data_dirty = True

            t_h = self._hil_t_cached
            v_h = self._hil_v_cached
            i_h = self._hil_i_cached

            if t_h is None or len(t_h) == 0:
                # No hay datos HIL aun
                self.lbl_header.setText(
                    f"[{self.hil.port_name}] ACKs: {acks} | Esperando telemetria HIL..."
                )
                self.lbl_sweep_uart.setText(
                    f"[{self.hil.port_name}] ACKs: {acks} | Esperando telemetria HIL..."
                )
                return

            # Alinear el UART del CH32 con el teorico (una sola vez)
            if (
                self.hil.transient_mode
                and not self.hil_align_done
                and len(t_h) >= TRANSIENT_SAMPLES
                and len(self.teo_t) >= 10
            ):
                self.hil_time_shift = align_capture_to_theory(
                    t_h, v_h, i_h, self.teo_t, self.teo_v, self.teo_i
                )
                self.hil_align_done = True

            # Con el DHO802 en stream continuo su eje X es fijo (-0.02..0.18 s),
            # mientras que la telemetria UART acumula tiempo sin parar. Llevamos
            # los ultimos 180 ms de HIL a esa misma ventana para que se superponga.
            if self.stream_worker is not None and self.chk_cont.isChecked() and len(t_h) > 1:
                t_h = t_h - float(t_h[-1]) + (TRANSIENT_SAMPLES - 1) * DT_TEL

            t_plot = t_h + self.hil_time_shift

            if self.hil_cursor_active:
                self.hil_cursor_pos += 0.002
                if self.hil_cursor_pos >= TRANSIENT_SAMPLES * DT_TEL:
                    self.hil_cursor_pos = TRANSIENT_SAMPLES * DT_TEL
                    self.hil_cursor_active = False
                    self.hil_cursor_v.setVisible(False)
                    self.hil_cursor_i.setVisible(False)
                else:
                    self.hil_cursor_v.setPos(self.hil_cursor_pos)
                    self.hil_cursor_i.setPos(self.hil_cursor_pos)
                estado = f"BARRIENDO HIL {int(100 * self.hil_cursor_pos / (TRANSIENT_SAMPLES * DT_TEL)):3d}%"
            else:
                estado = self.hil.last_msg

            self.lbl_header.setText(
                f"[{self.hil.port_name}] ACKs: {acks} | Muestras HIL: {len(v_h)} | "
                f"Alineacion HIL: {self.hil_time_shift * 1000.0:+.2f} ms | "
                f"Vout={v_now:6.2f} V | iL={i_now:5.2f} A | Estado: {estado}"
            )
            # La vista del barrido no contiene lbl_header: mostramos aqui el
            # estado del UART para que un fallo no pase desapercibido.
            self.lbl_sweep_uart.setText(
                f"[{self.hil.port_name}] ACKs: {acks} | Muestras HIL: {samples} | "
                f"Vout={v_now:6.2f} V | iL={i_now:5.2f} A | Estado: {estado}"
            )

            # Si el hilo de recepcion murio (p. ej. error al abrir el puerto),
            # reconectamos y reenviamos CMD_LOAD + RUN para recuperar telemetria.
            if (
                self.hil.connected
                and (self.hil.rx_thread is None or not self.hil.rx_thread.is_alive())
                and time.monotonic() - getattr(self, "last_uart_retry", 0.0) > 3.0
            ):
                self.last_uart_retry = time.monotonic()
                self._recover_uart()

            if self.sweep_frozen is None and self._hil_data_dirty:
                self.curve_v_hil.setData(t_plot, v_h, autoRange=False)
                self.curve_i_hil.setData(t_plot, i_h, autoRange=False)
                self._hil_data_dirty = False

                if (
                    self.chk_cont.isChecked()
                    and len(t_plot) > 1
                    and self.stream_worker is None
                ):
                    self.plot_v.setXRange(t_plot[0], max(t_plot[-1], t_plot[0] + 0.08), padding=0.02)

    def closeEvent(self, event):
        self.timer.stop()
        self.sweep_timer.stop()
        if self.stream_worker is not None:
            self.stream_worker.stop_stream()
            self.stream_worker = None
        self.hil.disconnect()
        super().closeEvent(event)


def main():
    app = QtWidgets.QApplication(sys.argv)
    win = HilBoostProWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()