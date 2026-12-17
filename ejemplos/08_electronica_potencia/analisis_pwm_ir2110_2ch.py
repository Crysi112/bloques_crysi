import pyvisa
import numpy as np
import matplotlib.pyplot as plt
import csv
import time
from datetime import datetime
from dataclasses import dataclass
from typing import Optional, Tuple

try:
    from scipy.signal import find_peaks
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False
    def find_peaks(x, distance=1):
        peaks = []
        for i in range(1, len(x)-1):
            if x[i] > x[i-1] and x[i] > x[i+1]:
                if not peaks or i - peaks[-1] >= distance:
                    peaks.append(i)
        return np.array(peaks), {}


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

    def save_waveform_csv(self, ch: int, filename: str, max_points: int = 100000):
        t, v = self.get_waveform_max(ch)
        if len(t) > max_points:
            step = len(t) // max_points
            t = t[::step]
            v = v[::step]
        np.savetxt(filename, np.column_stack((t, v)), delimiter=',', 
                   header='Time(s),Voltage(V)', comments='')
        print(f"  Captura CH{ch} guardada en: {filename} ({len(v)} puntos)")

    def close(self):
        self.osc.write(":RUN")
        self.osc.close()
        self.rm.close()


def analyze_pwm(t: np.ndarray, v: np.ndarray, vdd: float = 5.0, filter_window: int = 5) -> PWMParams:
    v_smooth = np.convolve(v, np.ones(filter_window)/filter_window, mode='same')
    
    vmax = float(np.max(v_smooth))
    vmin = float(np.min(v_smooth))
    vpp = vmax - vmin

    vth_high = vmin + 0.9 * vpp
    vth_low = vmin + 0.1 * vpp
    vth_mid = (vmax + vmin) / 2

    rising_edges = np.where((v_smooth[:-1] < vth_mid) & (v_smooth[1:] >= vth_mid))[0]
    falling_edges = np.where((v_smooth[:-1] > vth_mid) & (v_smooth[1:] <= vth_mid))[0]

    freq_hz = 0.0
    duty_pct = 0.0
    rise_time_us = None
    fall_time_us = None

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
                
                search_window = min(fe - re, 10000)
                t10_idx = np.where(v_smooth[re:re+search_window] >= vth_low)[0]
                t90_idx = np.where(v_smooth[re:re+search_window] >= vth_high)[0]
                if len(t10_idx) > 0 and len(t90_idx) > 0:
                    rise_times.append((t[re + t90_idx[0]] - t[re + t10_idx[0]]) * 1e6)
                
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


def analyze_ringing(t: np.ndarray, v: np.ndarray, vdd: float, edge: str = 'rising') -> list:
    """Analiza ringing/oscilaciones en flancos de subida o bajada"""
    v_smooth = np.convolve(v, np.ones(5)/5, mode='same')
    vmax = float(np.max(v_smooth))
    vmin = float(np.min(v_smooth))
    vpp = vmax - vmin
    vth_high = vmin + 0.9 * vpp
    vth_low = vmin + 0.1 * vpp
    vth_mid = (vmax + vmin) / 2

    results = []
    
    if edge == 'rising':
        edges = np.where((v_smooth[:-1] < vth_mid) & (v_smooth[1:] >= vth_mid))[0]
        for idx in edges[:10]:
            window_end = min(idx + 5000, len(v))
            segment = v_smooth[idx:window_end]
            t_seg = t[idx:window_end]
            
            peaks, _ = find_peaks(segment, distance=100)
            valleys, _ = find_peaks(-segment, distance=100)
            
            if len(peaks) > 0:
                overshoot = (segment[peaks[0]] - vdd) / vdd * 100 if segment[peaks[0]] > vdd else 0
                results.append({
                    'edge_idx': idx,
                    't_edge': t[idx],
                    'first_peak_v': segment[peaks[0]],
                    'overshoot_pct': overshoot,
                    'num_peaks': len(peaks),
                    'num_valleys': len(valleys),
                    'settling_time_us': (t_seg[peaks[-1]] - t[idx]) * 1e6 if len(peaks) > 1 else 0
                })
    else:
        edges = np.where((v_smooth[:-1] > vth_mid) & (v_smooth[1:] <= vth_mid))[0]
        for idx in edges[:10]:
            window_end = min(idx + 5000, len(v))
            segment = v_smooth[idx:window_end]
            t_seg = t[idx:window_end]
            
            peaks, _ = find_peaks(-segment, distance=100)
            valleys, _ = find_peaks(segment, distance=100)
            
            if len(peaks) > 0:
                undershoot = abs(segment[peaks[0]]) / vdd * 100 if segment[peaks[0]] < 0 else 0
                results.append({
                    'edge_idx': idx,
                    't_edge': t[idx],
                    'first_valley_v': segment[peaks[0]],
                    'undershoot_pct': undershoot,
                    'num_peaks': len(valleys),
                    'num_valleys': len(peaks),
                    'settling_time_us': (t_seg[peaks[-1]] - t[idx]) * 1e6 if len(peaks) > 1 else 0
                })
    return results


def analyze_dead_time(t_h: np.ndarray, v_h: np.ndarray, t_l: np.ndarray, v_l: np.ndarray) -> DeadTimeResult:
    v_h_s = np.convolve(v_h, np.ones(50)/50, mode='same')
    v_l_s = np.convolve(v_l, np.ones(50)/50, mode='same')

    vth_h = (np.max(v_h_s) + np.min(v_h_s)) / 2
    vth_l = (np.max(v_l_s) + np.min(v_l_s)) / 2

    rising_h = np.where((v_h_s[:-1] < vth_h) & (v_h_s[1:] >= vth_h))[0]
    falling_h = np.where((v_h_s[:-1] > vth_h) & (v_h_s[1:] <= vth_h))[0]
    rising_l = np.where((v_l_s[:-1] < vth_l) & (v_l_s[1:] >= vth_l))[0]
    falling_l = np.where((v_l_s[:-1] > vth_l) & (v_l_s[1:] <= vth_l))[0]

    max_e = 50
    falling_l = falling_l[:max_e]
    rising_h = rising_h[:max_e]
    falling_h = falling_h[:max_e]
    rising_l = rising_l[:max_e]

    dt_rising_list = []
    dt_falling_list = []

    for fl in falling_l:
        rh_after = rising_h[rising_h > fl]
        if len(rh_after) > 0:
            dt_rising_list.append((t_h[rh_after[0]] - t_l[fl]) * 1e6)

    for fh in falling_h:
        rl_after = rising_l[rising_l > fh]
        if len(rl_after) > 0:
            dt_falling_list.append((t_l[rl_after[0]] - t_h[fh]) * 1e6)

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

    print("\nConfiguración de canales (DHO802 = 2 canales):")
    print("  CH1 = PWM Arduino (entrada IR2110)")
    print("  CH2 = High-side gate (salida HO IR2110)  -- O --  Low-side gate (salida LO IR2110)")

    vdd_arduino = 5.0
    vdd_gate = 12.0

    print("\nAjustando osciloscopio para máxima resolución...")
    osc.stop()
    osc.osc.write(":ACQuire:MDEPth MAXimum")
    print(f"  Memoria: {osc.osc.query(':ACQuire:MDEPth?')}")

    osc.set_channel_scale(1, vdd_arduino / 4)
    osc.set_channel_scale(2, vdd_gate / 4)

    f_est = 20000.0
    osc.set_timebase_scale(20e-6)
    osc.set_trigger_edge(1, vdd_arduino / 2)

    print("\nCapturando formas de onda (SINGLE, máxima memoria)...")
    osc.single()
    time.sleep(0.5)

    t1, v1 = osc.get_waveform_max(1)
    t2, v2 = osc.get_waveform_max(2)

    print(f"  CH1: {len(v1)} puntos, dt={t1[1]-t1[0]:.2e}s ({1/(t1[1]-t1[0]):.0f} Sa/s)")
    print(f"  CH2: {len(v2)} puntos, dt={t2[1]-t2[0]:.2e}s ({1/(t2[1]-t2[0]):.0f} Sa/s)")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    osc.save_waveform_csv(1, f"captura_CH1_{timestamp}.csv")
    osc.save_waveform_csv(2, f"captura_CH2_{timestamp}.csv")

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

    print("\n--- ANÁLISIS GATE DRIVER (CH2) ---")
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

    print("\n--- RINGING / OSCILACIONES EN FLANCOS (CH2) ---")
    ring_rise = analyze_ringing(t2, v2, vdd_gate, 'rising')
    ring_fall = analyze_ringing(t2, v2, vdd_gate, 'falling')
    
    if ring_rise:
        avg_overshoot = np.mean([r['overshoot_pct'] for r in ring_rise])
        avg_settle = np.mean([r['settling_time_us'] for r in ring_rise if r['settling_time_us'] > 0])
        print(f"  Flancos subida: {len(ring_rise)} analizados")
        print(f"    Overhoot promedio: {avg_overshoot:.1f}%")
        print(f"    Picos por flanco: {np.mean([r['num_peaks'] for r in ring_rise]):.1f}")
        print(f"    Tiempo estabilización: {avg_settle:.2f} µs")
    
    if ring_fall:
        avg_undershoot = np.mean([r['undershoot_pct'] for r in ring_fall])
        avg_settle = np.mean([r['settling_time_us'] for r in ring_fall if r['settling_time_us'] > 0])
        print(f"  Flancos bajada: {len(ring_fall)} analizados")
        print(f"    Undershoot promedio: {avg_undershoot:.1f}%")
        print(f"    Valles por flanco: {np.mean([r['num_valleys'] for r in ring_fall]):.1f}")
        print(f"    Tiempo estabilización: {avg_settle:.2f} µs")

    print("\n--- RETARDO PROPAGACIÓN (CH1 vs CH2) ---")
    v1_f = np.convolve(v1, np.ones(5)/5, mode='same')
    v2_f = np.convolve(v2, np.ones(50)/50, mode='same')
    dt = analyze_dead_time(t1, v1_f, t2, v2_f)
    print(f"  Delay rising  (CH1 subida -> CH2 subida): {dt.dt_rising_us:.3f} µs")
    print(f"  Delay falling (CH1 bajada -> CH2 bajada): {dt.dt_falling_us:.3f} µs")
    print(f"  Promedio                    : {dt.dt_avg_us:.3f} µs")

    csv_file = f"pwm_analisis_{timestamp}.csv"
    save_csv(csv_file, {
        'Timestamp': timestamp,
        'IP_Osciloscopio': IP,
        'Vdd_Arduino_V': vdd_arduino,
        'Vdd_Gate_V': vdd_gate,
        'Freq_CH1_Hz': p1.freq_hz,
        'Duty_CH1_pct': p1.duty_pct,
        'Vpp_CH1_V': p1.vpp_v,
        'Vmax_CH1_V': p1.vmax_v,
        'Vmin_CH1_V': p1.vmin_v,
        'Rise_CH1_us': p1.rise_time_us or 0,
        'Fall_CH1_us': p1.fall_time_us or 0,
        'Overshoot_CH1_pct': p1.overshoot_pct or 0,
        'Undershoot_CH1_pct': p1.undershoot_pct or 0,
        'Freq_CH2_Hz': p2.freq_hz,
        'Duty_CH2_pct': p2.duty_pct,
        'Vpp_CH2_V': p2.vpp_v,
        'Vmax_CH2_V': p2.vmax_v,
        'Vmin_CH2_V': p2.vmin_v,
        'Rise_CH2_us': p2.rise_time_us or 0,
        'Fall_CH2_us': p2.fall_time_us or 0,
        'Overshoot_CH2_pct': p2.overshoot_pct or 0,
        'Undershoot_CH2_pct': p2.undershoot_pct or 0,
        'Ring_Rise_Overshoot_pct': np.mean([r['overshoot_pct'] for r in ring_rise]) if ring_rise else 0,
        'Ring_Rise_Peaks': np.mean([r['num_peaks'] for r in ring_rise]) if ring_rise else 0,
        'Ring_Rise_Settle_us': np.mean([r['settling_time_us'] for r in ring_rise if r['settling_time_us'] > 0]) if ring_rise else 0,
        'Ring_Fall_Undershoot_pct': np.mean([r['undershoot_pct'] for r in ring_fall]) if ring_fall else 0,
        'Ring_Fall_Valleys': np.mean([r['num_valleys'] for r in ring_fall]) if ring_fall else 0,
        'Ring_Fall_Settle_us': np.mean([r['settling_time_us'] for r in ring_fall if r['settling_time_us'] > 0]) if ring_fall else 0,
        'Delay_Rising_us': dt.dt_rising_us,
        'Delay_Falling_us': dt.dt_falling_us,
        'Delay_Avg_us': dt.dt_avg_us,
    })
    print(f"\nResultados guardados en: {csv_file}")

    print("\nGenerando gráficas...")
    t1d, v1d = decimate(t1, v1)
    t2d, v2d = decimate(t2, v2)

    fig, axes = plt.subplots(4, 1, figsize=(12, 14), sharex=True)

    axes[0].plot(t1d * 1e6, v1d, 'b-', lw=0.5, label='CH1: Arduino PWM')
    axes[0].set_ylabel('Voltaje (V)')
    axes[0].set_title(f'CH1 - PWM Arduino: {p1.freq_hz:.0f} Hz, Duty: {p1.duty_pct:.1f}%')
    axes[0].grid(True, alpha=0.3)
    axes[0].legend()
    axes[0].axhline(vdd_arduino, color='gray', ls='--', alpha=0.5)
    axes[0].axhline(0, color='gray', ls='--', alpha=0.5)

    axes[1].plot(t2d * 1e6, v2d, 'r-', lw=0.5, label='CH2: Gate Driver (HO o LO)')
    axes[1].set_ylabel('Voltaje (V)')
    axes[1].set_title(f'CH2 - Gate Driver: {p2.freq_hz:.0f} Hz, Duty: {p2.duty_pct:.1f}%')
    axes[1].grid(True, alpha=0.3)
    axes[1].legend()
    axes[1].axhline(vdd_gate, color='gray', ls='--', alpha=0.5)
    axes[1].axhline(0, color='gray', ls='--', alpha=0.5)

    axes[2].plot(t1d * 1e6, v1d, 'b-', lw=0.5, alpha=0.7, label='CH1: Arduino PWM')
    axes[2].plot(t2d * 1e6, v2d, 'r-', lw=0.5, alpha=0.7, label='CH2: Gate Driver')
    axes[2].set_xlabel('Tiempo (µs)')
    axes[2].set_ylabel('Voltaje (V)')
    axes[2].set_title(f'Retardo: Rising={dt.dt_rising_us:.2f}µs, Falling={dt.dt_falling_us:.2f}µs')
    axes[2].grid(True, alpha=0.3)
    axes[2].legend()

    # Zoom en primer flanco para ver ringing
    if len(t2) > 0:
        v2_s = np.convolve(v2, np.ones(5)/5, mode='same')
        vth_mid = (np.max(v2_s) + np.min(v2_s)) / 2
        rising = np.where((v2_s[:-1] < vth_mid) & (v2_s[1:] >= vth_mid))[0]
        if len(rising) > 0:
            idx = rising[0]
            zoom_start = max(0, idx - 500)
            zoom_end = min(len(t2), idx + 5000)
            axes[3].plot(t2[zoom_start:zoom_end] * 1e6, v2[zoom_start:zoom_end], 'r-', lw=1, label='CH2 Raw')
            axes[3].plot(t2[zoom_start:zoom_end] * 1e6, v2_s[zoom_start:zoom_end], 'k-', lw=0.8, label='CH2 Suavizado')
            axes[3].axvline(t2[idx] * 1e6, color='gray', ls=':', alpha=0.7, label='Flanco')
            axes[3].axhline(vdd_gate, color='gray', ls='--', alpha=0.5)
            axes[3].set_xlabel('Tiempo (µs)')
            axes[3].set_ylabel('Voltaje (V)')
            axes[3].set_title(f'Zoom primer flanco subida CH2 - Ringing/Overhoot')
            axes[3].grid(True, alpha=0.3)
            axes[3].legend()

    plt.tight_layout()
    png_file = f"pwm_analisis_{timestamp}.png"
    plt.savefig(png_file, dpi=150)
    print(f"Gráfica guardada en: {png_file}")
    plt.show()

    osc.close()
    print("\n¡Análisis completado!")
    print(f"\nArchivos generados:")
    print(f"  - {csv_file} (resultados)")
    print(f"  - captura_CH1_{timestamp}.csv (100k puntos crudos CH1)")
    print(f"  - captura_CH2_{timestamp}.csv (100k puntos crudos CH2)")
    print(f"  - {png_file} (gráfica con zoom en ringing)")


if __name__ == "__main__":
    main()