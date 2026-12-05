# Fase 6 — Simscape Electrical (Simscape / Electrical)

Investigación de los bloques de **Simscape Electrical** (antes Specialized Power Systems), la
librería que cubre máquinas, convertidores, baterías, fuentes trifásicas y medidores de potencia.
Fuente: https://www.mathworks.com/help/sps/ y https://www.mathworks.com/help/simscape-electrical/

**Nota:** Simscape Electrical usa puertos de conservación (eléctricos/mecánicos/térmicos), no
puertos de señal. En el GUI se modelan como bloques de señal (entradas/salidas numéricas).

---

## A. Sources (Fuentes)

### Voltage Source (Three-Phase)
- in (conservación): ~ (trifásico), n (neutro) | out: (conservación)
- Parámetros: Source representation (None/Harmonics), Rated voltage (phase-to-phase RMS),
  Phase shift, Frequency, (harmonics vector).
- Nota: fuente ideal trifásica wye; puerto ~ expandable (composite/expanded).

### Three-Phase Programmable Voltage Source
- in: 0 (señal de control opcional) | out: (conservación)
- Parámetros: Positive/Negative/Zero sequence (amplitud, fase, frecuencia), Time variation.
- Nota: fuente trifásica con variación temporal programable.

### Controlled Voltage Source / Current Source (DC)
- in: 1 (señal de control) | out: (conservación)
- Nota: fuente controlada por señal.

### Battery
- in/out: conservación (eléctrico) | estados: SOC, T
- Parámetros: Type (Lead-Acid/Lithium/NiCd/NiMH), Vnom, Qrated, SOCinit, Qmax, tau,
  R, eta_c, histeresis, termica, C_th, R_th, alpha, T_amb.
- in (señal): 0 | out: 3 (vbat, SOC, T) en el GUI.

### PV Array
- in: 3 (irradiancia, T, V) | out: 1 (I) en el GUI.
- Parámetros: (curva I-V, Voc, Isc, Vmp, Imp, Ns, Np, etc.).

### AC Voltage Source / DC Voltage Source
- in: 0/1 | out: (conservación).

---

## B. Measurements (Medidores)

### Power Measurement (Three-Phase)
- in: V (vector trifásico), I (vector trifásico) | out: P, Q (por armónico)
- Parámetros: Base frequency, Harmonic numbers, Sequence (Positive/Negative/Zero).
- Nota: mide potencia real/reactiva para señales sinusoidales y no sinusoidales.

### Power Measurement (Three-Phase, Instantaneous)
- in: V, I (abc/αβ0/dq0) | out: P, Q instantáneos.
- Parámetros: Reference frame (abc/αβ0/dq0).

### Power Sensor
- in: (conservación: S, +, -) | out: P (señal física)
- Parámetros: Measurement type (Instantaneous / Average), Averaging period.
- Nota: sensor de potencia ideal.

### Voltage Sensor / Current Sensor (Three-Phase)
- in: (conservación) | out: señal física (vector trifásico).
- Nota: convierte variables eléctricas a señales.

### RMS Measurement
- in: 1 (señal) | out: 1 (RMS).
- Parámetros: True RMS / Fundamental, Sample time.

### Sinusoidal Measurement (PLL)
- in: V (trifásico) | out: θ, ω, Vd, Vq.
- Parámetros: (PLL parameters).

---

## C. Machines (Máquinas)

### Permanent Magnet Synchronous Machine (PMSM)
- in (conservación): va, vb, vc, T (mecánico) | out: (conservación mecánica)
- Señales: ia, ib, ic, iqs, ids, wm, th_rm, th_e, Te, P_cu.
- Parámetros: rs, Ld, Lq, λm, P, J, Bm, th_inicial, mecanica_interna, saturación.
- Nota: en el GUI se modela como espacio de estados con puertos de señal.

### Induction Machine (Squirrel-Cage / Wound-Rotor)
- in: va,vb,vc + T_L | out: estados (ia,ib,ic,iqs,ids,wm,th_rm,th_e,Te,P_cu,i'ar,i'br,i'cr).
- Parámetros: rs, rr, Lm, Lls, Llr, P, J, Bm, w_frame, mecanica_interna.

### Synchronous Machine (Round-Rotor / Salient-Pole)
- in: va,vb,vc, vfd, T_L | out: ia,ib,ic,iqs,ids,wm,th_rm,th_e,Te,P_cu.
- Parámetros: rs, rfd, rkq1, rkq2, rkd, Lls, Lmq, Llkq1, Llkq2, Lmd, Llf, Llkd, P, J, Bm, th_inicial, mecanica_interna.

### DC Machine
- in: armadura, campo, T_L | out: ia, if, wm, th_rm, Te, Ea, V_t, P_cu.
- Parámetros: r_a, L_a, r_f, L_f, L_AF, J, Bm, mecanica_interna.

### DC Machine (Permanent Magnet)
- in: armadura, T_L | out: ia, wm, th_rm, Te, Ea, V_t, P_cu.
- Parámetros: r_a, L_a, Kt, J, Bm, mecanica_interna.

---

## D. Converters & Power Electronics

### Buck / Boost / Buck-Boost Converter (Average / Detailed)
- in: V_in, duty | out: V_out, I_in (average).
- Parámetros: L, C, R, (switching frequency, etc.).

### Universal Bridge
- in: (conservación AC/DC) | out: (conservación).
- Parámetros: Number of arms, Snubber resistance/capacitance, Power electronic device (Diode/Thyristor/IGBT/MOSFET/GTO), Ron, Lon, Forward voltage, etc.
- Nota: puente rectificador/inversor universal (6 pulsos).

### Three-Phase Inverter (Average)
- in: modulación | out: (conservación AC).
- Parámetros: (switching frequency, modulation).

### PWM Generator (2-Level / 3-Level)
- in: modulación | out: gates.
- Parámetros: Carrier frequency, Sample time, Modulation (SPWM/SVPWM).

### Rectifier (Three-Phase Bridge)
- in: va,vb,vc | out: Vdc, Idc (average).
- Parámetros: C, R, Rint.

---

## E. Passive & Passive Assemblies

### RLC (Three-Phase) / Series RLC Branch
- in: va,vb,vc (o nodo) | out: ia,ib,ic (o corriente).
- Parámetros: Component structure (R/L/C/RL/RC/RLC), R, L, C, (paralelo/serie).

### Three-Phase Transformer (Two Windings)
- in: primario (trifásico) | out: secundario (trifásico).
- Parámetros: Nominal power, Frequency, Winding 1 (V, R, L), Winding 2 (V, R, L), Magnetization (Rm, Lm), Saturation.

### Transformer (Two Windings) (single-phase)
- in: primario | out: secundario.
- Parámetros: (similares).

---

## F. Connectors & References

### Electrical Reference / Grounded Neutral (Three-Phase)
- in/out: (conservación) | proporciona tierra.

### Busbar
- in/out: (conservación) | medición de V, P, Q, φ.

### Line (Three-Phase)
- in/out: (conservación) | modela línea de transmisión.

### Breaker (Three-Phase)
- in/out: (conservación) | interruptor trifásico.

---

## G. Sensors & Transducers

### Voltage Sensor / Current Sensor (Three-Phase)
- in: (conservación) | out: señal física (vector trifásico).

### Power Sensor (single-phase)
- in: (conservación: S, +, -) | out: P (señal física).
- Parámetros: Measurement type (Instantaneous/Average), Averaging period.

### Phase Voltage Sensor / Line Voltage Sensor (Three-Phase)
- in: (conservación) | out: señal física (vector).

---

## H. Control

### PI Controller / PID Controller (Simscape)
- in: 1 (error) | out: 1.
- Parámetros: (gains, limits, etc.).

### PLL (Three-Phase)
- in: V (trifásico) | out: θ, ω, Vd, Vq.
- Parámetros: (Kp, Ki, etc.).

### PWM Generator
- in: modulación | out: gates.
- Parámetros: carrier frequency, sample time.

---

## I. Utilities

### PS-Simulink Converter / Simulink-PS Converter
- in: señal física / Simulink | out: Simulink / señal física.
- Parámetros: (unidades, etc.).

### Solver Configuration
- in: 0 | out: 0
- Parámetros: (solver settings).

### Scope (Simulink)
- in: N | out: 0.

---

## Diferencias clave GUI vs Simscape Electrical

1. **Puertos conservadores vs de señal:** Simscape usa puertos eléctricos (conserving ports)
   que se conectan por nodos (no por líneas de señal). El GUI modela todo como bloques de
   señal con entradas/salidas numéricas. Por eso los bloques de potencia del GUI (Buck, Boost,
   medidor, etc.) reciben voltajes/corrientes como señales, mientras que en Simscape se
   conectan a los nodos de la red.
2. **Fuentes trifásicas:** en Simscape tienen puerto wye `n` (neutro) y configuración
   composite/expanded. En el GUI son fuentes de señal de 3 fases sin neutro.
3. **Máquinas:** en Simscape son modelos físicos con puertos eléctricos y mecánicos (rotor).
   En el GUI son modelos de espacio de estados con puertos de señal.
4. **Medidores de potencia:** en Simscape miden potencia de la red directamente; en el GUI
   son bloques de medición de señal con entradas V (3) + I (3) + mecánicas (2).
5. **Convertidores:** en Simscape son modelos detallados (switching) o promediados (average).
   En el GUI solo se modela el promediado (average).

## Referencias

- Simscape Electrical: https://www.mathworks.com/help/simscape-electrical/
- Specialized Power Systems (SPS): https://www.mathworks.com/help/sps/
- Power Measurement (Three-Phase): https://www.mathworks.com/help/sps/ref/powermeasurementthreephase.html
- Voltage Source (Three-Phase): https://www.mathworks.com/help/simscape-electrical/ref/voltagesourcethreephase.html
- Power Sensor: https://www.mathworks.com/help/simscape-electrical/ref/powersensor.html
- PMSM: https://www.mathworks.com/help/sps/ref/permanentmagnetsynchronousmachine.html
- Induction Machine: https://www.mathworks.com/help/sps/ref/inductionmachine.html
- Synchronous Machine: https://www.mathworks.com/help/sps/ref/synchronousmachine.html
- DC Machine: https://www.mathworks.com/help/sps/ref/dcmachine.html
- Universal Bridge: https://www.mathworks.com/help/sps/ref/universalbridge.html
- Buck Converter: https://www.mathworks.com/help/sps/ref/buckconverter.html
- Boost Converter: https://www.mathworks.com/help/sps/ref/boostconverter.html
- RLC (Three-Phase): https://www.mathworks.com/help/sps/ref/rlcthreephase.html
- Three-Phase Transformer: https://www.mathworks.com/help/sps/ref/threephasetransformer.html
- Build Three-Phase Models: https://www.mathworks.com/help/sps/ug/build-and-simulate-composite-and-expanded-three-phase-models.html
