import pyvisa
import numpy as np
import matplotlib.pyplot as plt
import csv
import time
from datetime import datetime
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class PWMParams:
    freq_hz: float
    duty_pct: float
    vpp_v: float
    vmax_v: float
    vmin_v: float
    rise_time_us: Optional[float] = None
    fall_time_us: Optional[float] = None
    overshoot_pct: Optional[float] = None
    undershoot_pct: Optional[float] = None


@dataclass
class DeadTimeResult:
    dt_rising_us: float
    dt_falling_us: float
    dt_avg_us: float


class RigolDHO800:
    def __init__(self, ip: str, timeout: int = 10000):
        self.ip = ip
        self.rm = pyvisa.ResourceManager("@py")
        self.osc = self.rm.open_resource(f"TCPIP0::{ip}::INSTR")
        self.osc.timeout = timeout
        self.osc.read_termination = "\n"
        self.osc.write_termination = "\n"

    def idn(self) -> str:
        return self.osc.query("*IDN?")

    def run(self):
        self.osc.write(":RUN")

    def stop(self):
        self.osc.write(":STOP")

    def single(self):
        self.osc.write(":SINGle")

    def autoset(self):
        self.osc.write(":AUToset")
        time.sleep(1.5)

    def set_channel_scale(self, ch: int, scale_v: float):
        self.osc.write(f":CHANnel{ch}:SCALe {scale_v}")

    def set_timebase_scale(self, scale_s: float):
        self.osc.write(f":TIMebase:MAIN:SCALe {scale_s}")

    def set_trigger_edge(self, ch: int, level_v: float, slope: str = "POS"):
        self.osc.write(f":TRIGger:EDGE:SOURce CHANnel{ch}")
        self.osc.write(f":TRIGger:EDGE:LEVel {level_v}")
        self.osc.write(f":TRIGger:EDGE:SLOPe {slope}")

    def measure_item(self, item: str, ch: int) -> float:
        return float(self.osc.query(f":MEASure:ITEM? {item},CHANnel{ch}"))

    def get_waveform(self, ch: int, mode: str = "NORMal") -> Tuple[np.ndarray, np.ndarray]:
        self.osc.write(f":WAVeform:SOURce CHANnel{ch}")
        self.osc.write(f":WAVeform:MODE {mode}")
        self.osc.write(":WAVeform:FORMat BYTE")

        pre = self.osc.query(":WAVeform:PREamble?").split(",")
        xinc = float(pre[4])
        xorig = float(pre[5])
        yinc = float(pre[7])
        yorig = float(pre[8])
        yref = float(pre[9])

        raw = self.osc.query_binary_values(":WAVeform:DATA?", datatype="B", container=np.array)
        volts = (raw - yorig - yref) * yinc
        t = xorig + np.arange(len(volts)) * xinc
        return t, volts

    def get_waveform_max(self, ch: int) -> Tuple[np.ndarray, np.ndarray]:
        self.osc.write(f":WAVeform:SOURce CHANnel{ch}")
        self.osc.write(":WAVeform:MODE RAW")
        self.osc.write(":WAVeform:FORMat BYTE")
        self.osc.write(":WAVeform:POINts MAXimum")

        pre = self.osc.query(":WAVeform:PREamble?").split(",")
        xinc = float(pre[4])
        xorig = float(pre[5])
        yinc = float(pre[7])
        yorig = float(pre[8])
        yref = float(pre[9])

        raw = self.osc.query_binary_values(":WAVeform:DATA?", datatype="B", container=np.array)
        volts = (raw - yorig - yref) * yinc
        t = xorig + np.arange(len(volts)) * xinc
        return t, volts

    def close(self):
        self.osc.write(":RUN")
        self.osc.close()
        self.rm.close()


def analyze_pwm(t: np.ndarray, v: np.ndarray, vdd: float = 5.0, filter_window: int = 5) -> PWMParams:
    # Filtrado para reducir ruido en detección de flancos
    v_smooth = np.convolve(v, np.ones(filter_window)/filter_window, mode='same')
    
    vmax = float(np.max(v_smooth))
    vmin = float(np.min(v_smooth))
    vpp = vmax - vmin

    vth_high = vmin + 0.9 * vpp
    vth_low = vmin + 0.1 * vpp
    vth_mid = (vmax + vmin) / 2

    # Detectar flancos: rising = low->high, falling = high->low
    rising_edges = np.where((v_smooth[:-1] < vth_mid) & (v_smooth[1:] >= vth_mid))[0]
    falling_edges = np.where((v_smooth[:-1] > vth_mid) & (v_smooth[1:] <= vth_mid))[0]

    freq_hz = 0.0
    duty_pct = 0.0
    rise_time_us = None
    fall_time_us = None

    # Limitar análisis a máx 50 flancos para velocidad
    max_edges = min(50, len(rising_edges), len(falling_edges))
    
    if len(rising_edges) >= 2:
        periods = np.diff(t[rising_edges[:max_edges+1]])
        freq_hz = 1.0 / np.mean(periods)

    if max_edges > 0:
        duty_list = []
        rise_times = []
        fall_times = []
        
        for i, re in enumerate(rising_edges[:max_edges]):
            fe_after = falling_edges[falling_edges > re]
            if len(fe_after) > 0:
                fe = fe_after[0]
                duty_list.append(fe - re)
                
                # Rise time en este flanco (10%-90%) - búsqueda local
                search_window = min(fe - re, 10000)
                t10_idx = np.where(v_smooth[re:re+search_window] >= vth_low)[0]
                t90_idx = np.where(v_smooth[re:re+search_window] >= vth_high)[0]
                if len(t10_idx) > 0 and len(t90_idx) > 0:
                    rise_times.append((t[re + t90_idx[0]] - t[re + t10_idx[0]]) * 1e6)
                
                # Fall time en este flanco (90%-10%)
                next_re = rising_edges[i+1] if i+1 < len(rising_edges) else fe + search_window
                search_window_f = min(next_re - fe, 10000)
                t90f_idx = np.where(v_smooth[fe:fe+search_window_f] <= vth_high)[0]
                t10f_idx = np.where(v_smooth[fe:fe+search_window_f] <= vth_low)[0]
                if len(t90f_idx) > 0 and len(t10f_idx) > 0:
                    fall_times.append((t[fe + t10f_idx[0]] - t[fe + t90f_idx[0]]) * 1e6)

        if duty_list:
            duty_samples = np.array(duty_list)
            if len(rising_edges) > 1:
                period_samples = np.diff(rising_edges[:len(duty_list)+1])
            else:
                period_samples = np.array([len(v)] * len(duty_samples))
            min_len = min(len(duty_samples), len(period_samples))
            duty_pct = float(np.mean(duty_samples[:min_len] / period_samples[:min_len]) * 100)

        if rise_times:
            rise_time_us = float(np.median(rise_times))
        if fall_times:
            fall_time_us = float(np.median(fall_times))

    overshoot_pct = None
    undershoot_pct = None

    if vmax > vdd * 1.05:
        overshoot_pct = (vmax - vdd) / vdd * 100
    if vmin < -0.05 * vdd:
        undershoot_pct = abs(vmin) / vdd * 100

    return PWMParams(
        freq_hz=freq_hz,
        duty_pct=duty_pct,
        vpp_v=vpp,
        vmax_v=vmax,
        vmin_v=vmin,
        rise_time_us=rise_time_us,
        fall_time_us=fall_time_us,
        overshoot_pct=overshoot_pct,
        undershoot_pct=undershoot_pct
    )


def analyze_dead_time(t_h: np.ndarray, v_h: np.ndarray, t_l: np.ndarray, v_l: np.ndarray) -> DeadTimeResult:
    # Suavizar para detección robusta de flancos
    v_h_s = np.convolve(v_h, np.ones(5)/5, mode='same')
    v_l_s = np.convolve(v_l, np.ones(5)/5, mode='same')

    vth_h = (np.max(v_h_s) + np.min(v_h_s)) / 2
    vth_l = (np.max(v_l_s) + np.min(v_l_s)) / 2

    rising_h = np.where((v_h_s[:-1] < vth_h) & (v_h_s[1:] >= vth_h))[0]
    falling_h = np.where((v_h_s[:-1] > vth_h) & (v_h_s[1:] <= vth_h))[0]
    rising_l = np.where((v_l_s[:-1] < vth_l) & (v_l_s[1:] >= vth_l))[0]
    falling_l = np.where((v_l_s[:-1] > vth_l) & (v_l_s[1:] <= vth_l))[0]

    # Limitar a 50 flancos para velocidad
    max_e = 50
    falling_l = falling_l[:max_e]
    rising_h = rising_h[:max_e]
    falling_h = falling_h[:max_e]
    rising_l = rising_l[:max_e]

    dt_rising_list = []
    dt_falling_list = []

    # Rising dead time: LO falling -> HO rising (both low period)
    for fl in falling_l:
        rh_after = rising_h[rising_h > fl]
        if len(rh_after) > 0:
            dt_rising_list.append((t_h[rh_after[0]] - t_l[fl]) * 1e6)

    # Falling dead time: HO falling -> LO rising (both low period)
    for fh in falling_h:
        rl_after = rising_l[rising_l > fh]
        if len(rl_after) > 0:
            dt_falling_list.append((t_l[rl_after[0]] - t_h[fh]) * 1e6)

    # Filtrar outliers (valores > 3x mediana)
    def filter_outliers(vals):
        if len(vals) < 3:
            return vals
        med = np.median(vals)
        return [v for v in vals if v < 3 * med]

    dt_rising_list = filter_outliers(dt_rising_list)
    dt_falling_list = filter_outliers(dt_falling_list)

    dt_rising = float(np.mean(dt_rising_list)) if dt_rising_list else 0.0
    dt_falling = float(np.mean(dt_falling_list)) if dt_falling_list else 0.0
    dt_avg = (dt_rising + dt_falling) / 2

    return DeadTimeResult(dt_rising, dt_falling, dt_avg)


def decimate(t: np.ndarray, v: np.ndarray, max_points: int = 50000) -> Tuple[np.ndarray, np.ndarray]:
    if len(t) <= max_points:
        return t, v
    step = len(t) // max_points + 1
    return t[::step], v[::step]


def save_csv(filename: str, data: dict):
    with open(filename, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Parameter', 'Value', 'Unit'])
        for k, v in data.items():
            if isinstance(v, (int, float)):
                writer.writerow([k, f"{v:.6f}", ''])
            else:
                writer.writerow([k, str(v), ''])


def main():
    IP = "192.168.1.9"

    print(f"\nConectando a {IP}...")
    osc = RigolDHO800(IP)
    print(f"Identificación: {osc.idn()}")

    print("\nConfiguración de canales:")
    print("  CH1 = PWM Arduino (entrada IR2110)")
    print("  CH2 = High-side gate (salida HO IR2110)")
    print("  CH3 = Low-side gate (salida LO IR2110)")

    vdd_arduino = 5.0
    vdd_gate = 12.0

    print("\nAjustando osciloscopio para máxima resolución...")
    osc.stop()

    # Configurar memoria máxima
    osc.osc.write(":ACQuire:MDEPth MAXimum")
    print(f"  Memoria: {osc.osc.query(':ACQuire:MDEPth?')}")

    osc.set_channel_scale(1, vdd_arduino / 4)
    osc.set_channel_scale(2, vdd_gate / 4)
    osc.set_channel_scale(3, vdd_gate / 4)

    f_est = 20000.0
    # Timebase: 20us/div para capturar ~10 ciclos PWM (200us total)
    osc.set_timebase_scale(20e-6)
    osc.set_trigger_edge(1, vdd_arduino / 2)

    # Single shot para captura sincronizada
    print("\nCapturando formas de onda (SINGLE, máxima memoria)...")
    osc.single()
    time.sleep(0.5)

    t1, v1 = osc.get_waveform_max(1)
    t2, v2 = osc.get_waveform_max(2)
    t3, v3 = osc.get_waveform_max(3)

    print(f"  CH1: {len(v1)} puntos, dt={t1[1]-t1[0]:.2e}s ({1/(t1[1]-t1[0]):.0f} Sa/s)")
    print(f"  CH2: {len(v2)} puntos, dt={t2[1]-t2[0]:.2e}s ({1/(t2[1]-t2[0]):.0f} Sa/s)")
    print(f"  CH3: {len(v3)} puntos, dt={t3[1]-t3[0]:.2e}s ({1/(t3[1]-t3[0]):.0f} Sa/s)")

    osc.run()

    print("\n--- ANÁLISIS PWM ARDUINO (CH1) ---")
    p1 = analyze_pwm(t1, v1, vdd_arduino, filter_window=5)
    print(f"  Frecuencia      : {p1.freq_hz:.1f} Hz")
    print(f"  Duty cycle      : {p1.duty_pct:.2f} %")
    print(f"  Vpp             : {p1.vpp_v:.3f} V")
    print(f"  Vmax            : {p1.vmax_v:.3f} V")
    print(f"  Vmin            : {p1.vmin_v:.3f} V")
    if p1.rise_time_us:
        print(f"  Rise time (10-90%): {p1.rise_time_us:.2f} µs")
    if p1.fall_time_us:
        print(f"  Fall time (90-10%): {p1.fall_time_us:.2f} µs")
    if p1.overshoot_pct:
        print(f"  Overhoot        : {p1.overshoot_pct:.1f} %")
    if p1.undershoot_pct:
        print(f"  Undershoot      : {p1.undershoot_pct:.1f} %")

    print("\n--- ANÁLISIS HIGH-SIDE GATE (CH2) ---")
    p2 = analyze_pwm(t2, v2, vdd_gate, filter_window=50)
    print(f"  Frecuencia      : {p2.freq_hz:.1f} Hz")
    print(f"  Duty cycle      : {p2.duty_pct:.2f} %")
    print(f"  Vpp             : {p2.vpp_v:.3f} V")
    print(f"  Vmax            : {p2.vmax_v:.3f} V")
    print(f"  Vmin            : {p2.vmin_v:.3f} V")
    if p2.rise_time_us:
        print(f"  Rise time (10-90%): {p2.rise_time_us:.2f} µs")
    if p2.fall_time_us:
        print(f"  Fall time (90-10%): {p2.fall_time_us:.2f} µs")
    if p2.overshoot_pct:
        print(f"  Overhoot        : {p2.overshoot_pct:.1f} %")
    if p2.undershoot_pct:
        print(f"  Undershoot      : {p2.undershoot_pct:.1f} %")

    print("\n--- ANÁLISIS LOW-SIDE GATE (CH3) ---")
    p3 = analyze_pwm(t3, v3, vdd_gate, filter_window=50)
    print(f"  Frecuencia      : {p3.freq_hz:.1f} Hz")
    print(f"  Duty cycle      : {p3.duty_pct:.2f} %")
    print(f"  Vpp             : {p3.vpp_v:.3f} V")
    print(f"  Vmax            : {p3.vmax_v:.3f} V")
    print(f"  Vmin            : {p3.vmin_v:.3f} V")
    if p3.rise_time_us:
        print(f"  Rise time (10-90%): {p3.rise_time_us:.2f} µs")
    if p3.fall_time_us:
        print(f"  Fall time (90-10%): {p3.fall_time_us:.2f} µs")
    if p3.overshoot_pct:
        print(f"  Overhoot        : {p3.overshoot_pct:.1f} %")
    if p3.undershoot_pct:
        print(f"  Undershoot      : {p3.undershoot_pct:.1f} %")

    print("\n--- DEAD TIME (CH2 vs CH3) ---")
    # Usar versiones filtradas para dead time
    v2_f = np.convolve(v2, np.ones(50)/50, mode='same')
    v3_f = np.convolve(v3, np.ones(50)/50, mode='same')
    dt = analyze_dead_time(t2, v2_f, t3, v3_f)
    print(f"  Dead time (rising)  : {dt.dt_rising_us:.3f} µs")
    print(f"  Dead time (falling) : {dt.dt_falling_us:.3f} µs")
    print(f"  Dead time (promedio): {dt.dt_avg_us:.3f} µs")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_file = f"pwm_ir2110_analisis_{timestamp}.csv"

    save_csv(csv_file, {
        'Timestamp': timestamp,
        'IP_Osciloscopio': IP,
        'Vdd_Arduino_V': vdd_arduino,
        'Vdd_Gate_V': vdd_gate,
        'Freq_PWM_Arduino_Hz': p1.freq_hz,
        'Duty_Arduino_pct': p1.duty_pct,
        'Vpp_Arduino_V': p1.vpp_v,
        'Vmax_Arduino_V': p1.vmax_v,
        'Vmin_Arduino_V': p1.vmin_v,
        'Rise_Arduino_us': p1.rise_time_us or 0,
        'Fall_Arduino_us': p1.fall_time_us or 0,
        'Overshoot_Arduino_pct': p1.overshoot_pct or 0,
        'Undershoot_Arduino_pct': p1.undershoot_pct or 0,
        'Freq_HighSide_Hz': p2.freq_hz,
        'Duty_HighSide_pct': p2.duty_pct,
        'Vpp_HighSide_V': p2.vpp_v,
        'Vmax_HighSide_V': p2.vmax_v,
        'Vmin_HighSide_V': p2.vmin_v,
        'Rise_HighSide_us': p2.rise_time_us or 0,
        'Fall_HighSide_us': p2.fall_time_us or 0,
        'Overshoot_HighSide_pct': p2.overshoot_pct or 0,
        'Undershoot_HighSide_pct': p2.undershoot_pct or 0,
        'Freq_LowSide_Hz': p3.freq_hz,
        'Duty_LowSide_pct': p3.duty_pct,
        'Vpp_LowSide_V': p3.vpp_v,
        'Vmax_LowSide_V': p3.vmax_v,
        'Vmin_LowSide_V': p3.vmin_v,
        'Rise_LowSide_us': p3.rise_time_us or 0,
        'Fall_LowSide_us': p3.fall_time_us or 0,
        'Overshoot_LowSide_pct': p3.overshoot_pct or 0,
        'Undershoot_LowSide_pct': p3.undershoot_pct or 0,
        'DeadTime_Rising_us': dt.dt_rising_us,
        'DeadTime_Falling_us': dt.dt_falling_us,
        'DeadTime_Avg_us': dt.dt_avg_us,
    })
    print(f"\nResultados guardados en: {csv_file}")

    print("\nGenerando gráficas...")
    t1d, v1d = decimate(t1, v1)
    t2d, v2d = decimate(t2, v2)
    t3d, v3d = decimate(t3, v3)

    fig, axes = plt.subplots(3, 1, figsize=(12, 10), sharex=True)

    axes[0].plot(t1d * 1e6, v1d, 'b-', lw=0.5, label='CH1: Arduino PWM')
    axes[0].set_ylabel('Voltaje (V)')
    axes[0].set_title(f'PWM Arduino - Freq: {p1.freq_hz:.0f} Hz, Duty: {p1.duty_pct:.1f}%')
    axes[0].grid(True, alpha=0.3)
    axes[0].legend()
    axes[0].axhline(vdd_arduino, color='gray', ls='--', alpha=0.5)
    axes[0].axhline(0, color='gray', ls='--', alpha=0.5)

    axes[1].plot(t2d * 1e6, v2d, 'r-', lw=0.5, label='CH2: High-Side Gate (HO)')
    axes[1].set_ylabel('Voltaje (V)')
    axes[1].set_title(f'High-Side Gate - Freq: {p2.freq_hz:.0f} Hz, Duty: {p2.duty_pct:.1f}%')
    axes[1].grid(True, alpha=0.3)
    axes[1].legend()
    axes[1].axhline(vdd_gate, color='gray', ls='--', alpha=0.5)
    axes[1].axhline(0, color='gray', ls='--', alpha=0.5)

    axes[2].plot(t2d * 1e6, v2d, 'r-', lw=0.5, alpha=0.7, label='High-Side (HO)')
    axes[2].plot(t3d * 1e6, v3d, 'g-', lw=0.5, alpha=0.7, label='Low-Side (LO)')
    axes[2].set_xlabel('Tiempo (µs)')
    axes[2].set_ylabel('Voltaje (V)')
    axes[2].set_title(f'Dead Time - Rising: {dt.dt_rising_us:.2f} µs, Falling: {dt.dt_falling_us:.2f} µs')
    axes[2].grid(True, alpha=0.3)
    axes[2].legend()

    plt.tight_layout()
    png_file = f"pwm_ir2110_analisis_{timestamp}.png"
    plt.savefig(png_file, dpi=150)
    print(f"Gráfica guardada en: {png_file}")
    plt.show()

    osc.close()
    print("\n¡Análisis completado!")


if __name__ == "__main__":
    main()