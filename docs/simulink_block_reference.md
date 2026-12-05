# Referencia de bloques: Simulink / Simscape Electrical

Análisis de los bloques equivalentes en MATLAB/Simulink (y Simscape Electrical para los
bloques de potencia/máquinas) para todos los tipos de bloque soportados por `crysi-gui`.
Fuente: documentación oficial de MathWorks (help.mathworks.com, R2026b).

Convención de puertos: `in` = entradas (izquierda), `out` = salidas (derecha). Los índices
son 0-based y coinciden con el orden de conexión en el GUI.

---

## 1. Fuentes (Sources)

### FuenteConstante
- **Simulink:** Constant (Math Operations / Commonly Used)
- in: 0 | out: 1
- Parámetros: `valor` (Value).

### FuenteEscalon
- **Simulink:** Step (Sources)
- in: 0 | out: 1
- Parámetros: `valor_final` (Final value), `t_paso` (Step time), `valor_inicial` (Initial value).

### FuenteSeno
- **Simulink:** Sine Wave (Sources)
- in: 0 | out: 1
- Parámetros: `amplitud`, `frecuencia` (Hz), `fase` (rad), `offset`.

### FuenteRampa
- **Simulink:** Ramp (Sources)
- in: 0 | out: 1
- Parámetros: `pendiente` (Slope), `t_inicio` (Start time), `offset` (Initial output).

### PulsoRectangular
- **Simulink:** Pulse Generator (Sources)
- in: 0 | out: 1
- Parámetros: `amplitud`, `periodo`, `duty`, `fase`, `offset`.

### FuenteTrifasica
- **Simscape Electrical:** Voltage Source (Three-Phase) / Three-Phase Programmable Voltage Source
- in: 0 | out: 3 (fases a, b, c)
- Parámetros: `amplitud` (peak phase voltage), `frecuencia` (Hz), `fase` (deg).
- Nota: en Simscape el bloque tiene puertos conservadores (~, n); en este GUI se modela
  como fuente de señal de 3 fases (sin puerto de neutro).

### FuenteTabla
- **Simulink:** 1-D Lookup Table / From Workspace (Sources)
- in: 0 | out: 1
- Parámetros: tabla de pares `[t, y]`.

### FuenteCSV
- **Simulink:** From File (Sources)
- in: 0 | out: 1
- Parámetros: `archivo` (CSV).

---

## 2. Operaciones (Math Operations)

### Ganancia
- **Simulink:** Gain
- in: 1 | out: 1
- Parámetros: `valor` (K).

### Suma
- **Simulink:** Sum
- in: N (uno por signo en `signos`, ej. `"+-"` → 2) | out: 1
- Parámetros: `signos` (string de `+`/`-`).

### Multiplicador
- **Simulink:** Product (Math Operations)
- in: 2 | out: 1
- Parámetros: ninguno (y = a·b).

### Saturar
- **Simulink:** Saturation (Discontinuities)
- in: 1 | out: 1
- Parámetros: `u_min`, `u_max`.

### SaturarVectorial
- **Simulink:** Saturation Dynamic / Vector Saturation
- in: 2 (señal + límites) | out: 1
- Parámetros: `u_min`, `u_max`.

### Relay
- **Simulink:** Relay (Discontinuities)
- in: 1 | out: 1
- Parámetros: `umbral_on`, `umbral_off`, `salida_on`, `salida_off`.

### Integrador
- **Simulink:** Integrator (Continuous)
- in: 1 | out: 1
- Parámetros: `x0` (estado inicial).

### FuncionTransferencia
- **Simulink:** Transfer Fcn (Continuous)
- in: 1 | out: 1
- Parámetros: `num`, `den` (coeficientes en s descendente).

### PID
- **Simulink:** PID Controller (Continuous)
- in: 1 (error) | out: 1
- Parámetros: `kp`, `ki`, `kd`, `tf`, `u_min`, `u_max`.

### FiltroPasoBajo / FiltroPasoAlto / FiltroNotch
- **Simulink:** Lowpass/Highpass/Notch Filter (Continuous/Discrete)
- in: 1 | out: 1
- Parámetros: `fc`/`fn`, `zeta`, `orden`.

### LimitadorRapidez
- **Simulink:** Rate Limiter (Discontinuities)
- in: 1 | out: 1
- Parámetros: `subida`, `bajada`, `valor_inicial`.

### RetenedorDisparado
- **Simulink:** Triggered Subsystem / Unit Delay (Discrete)
- in: 2 | out: 1
- Parámetros: `umbral`, `valor_inicial`.

---

## 3. Transformadas

### Clarke / InvClarke
- **Simulink:** (no bloque nativo; implementación abc↔αβ)
- in: 3 (abc) | out: 2 (αβ) [Clarke] ; in: 2 | out: 3 [InvClarke]

### Park / InvPark
- **Simulink:** (implementación αβ↔dq)
- in: 3 (α,β,θ) | out: 2 (d,q) [Park] ; in: 3 | out: 2/3 [InvPark]

### TransformadaQD
- **Simulink:** (implementación dq)
- in: 7 | out: 4

### PLLTrifasico
- **Simulink:** PLL (Three-Phase) (Simscape Electrical / Control / Measurements)
- in: 3 (voltajes abc) | out: 2 (θ, ω)
- Parámetros: `Kp`, `Ki`, `f_ff`, `theta0`.

---

## 4. Máquinas eléctricas (Simscape Electrical)

### MaquinaPMAC (imanes permanentes)
- **Simscape Electrical:** Permanent Magnet Synchronous Machine (PMSM)
- in: 4 (va,vb,vc + T_L) si mecánica interna; 5 si externa (añade puerto mecánico)
- out: 10 (ia,ib,ic,iqs,ids,wm,th_rm,th_e,Te,P_cu)
- Parámetros: `rs`, `Ld`, `Lq`, `lam_m` (λm), `P` (polos), `J`, `Bm`,
  `mecanica_interna`, `th_inicial`.

### MaquinaInduccion
- **Simscape Electrical:** Induction Machine (Squirrel-Cage / Wound-Rotor)
- in: 4 (va,vb,vc + T_L) si mecánica interna; 5 si externa
- out: 13 (ia,ib,ic,iqs,ids,wm,th_rm,th_e,Te,P_cu,i'ar,i'br,i'cr)
- Parámetros: `rs`, `rr`, `Lm`, `Lls`, `Llr`, `P`, `J`, `Bm`, `w_frame`, `mecanica_interna`.

### MaquinaSincrona
- **Simscape Electrical:** Synchronous Machine (Round-Rotor / Salient-Pole)
- in: 5 (va,vb,vc,vfd,T_L) si mecánica interna; 6 si externa
- out: 10
- Parámetros: `rs`, `rfd`, `rkq1`, `rkq2`, `rkd`, `Lls`, `Lmq`, `Llkq1`,
  `Llkq2`, `Lmd`, `Llf`, `Llkd`, `P`, `J`, `Bm`, `th_inicial`, `mecanica_interna`.

### MaquinaCC (corriente continua)
- **Simscape Electrical:** DC Machine
- in: 3 (armadura, campo, T_L) si mecánica interna; 4 si externa
- out: 8 (ia,if,wm,th_rm,Te,Ea,V_t,P_cu)
- Parámetros: `r_a`, `L_a`, `r_f`, `L_f`, `L_AF`, `J`, `Bm`, `mecanica_interna`.

### MaquinaDCPM (imanes permanentes)
- **Simscape Electrical:** DC Machine (permanent magnet)
- in: 2 (armadura, T_L) si mecánica interna; 3 si externa
- out: 7 (ia,wm,th_rm,Te,Ea,V_t,P_cu)
- Parámetros: `r_a`, `L_a`, `Kt`, `J`, `Bm`, `mecanica_interna`.

### EjeMecanico
- **Simscape Electrical:** (eje mecánico / Inertia + Damper)
- in: N+1 (N máquinas + T_L externo) | out: 2 (ω, T)
- Parámetros: `n_maquinas`, `J_eq`, `Bm_eq`.

---

## 5. Potencia (Simscape Electrical)

### ConvertidorBuck / Boost / BuckBoost
- **Simscape Electrical:** Buck/Boost/Buck-Boost Converter (Average / Detailed)
- in: 2 (V_in, duty) | out: 2 (V_out, I_in)
- Parámetros: `L`, `C`, `R`.

### RectificadorTrifasico
- **Simscape Electrical:** Three-Phase Bridge Rectifier / Universal Bridge
- in: 3 (va,vb,vc) | out: 2 (Vdc, Idc)
- Parámetros: `C`, `R`, `Rint`.

### InversorTrifasico / InversorMonofasico
- **Simscape Electrical:** Three-Phase / Single-Phase Inverter (Average)
- in: 1 (modulación) | out: 6 (trifásico) / 2 (monofásico)
- Parámetros: (ninguno en el GUI; control externo).

### CargaRLTrifasica
- **Simscape Electrical:** RLC (Three-Phase) / Series RLC Branch
- in: 3 (va,vb,vc) | out: 3 (ia,ib,ic)
- Parámetros: `R`, `L`.

### CargaPQTrifasica / CargaPQMonofasica
- **Simscape Electrical:** Three-Phase Dynamic Load
- in: 3 (trifásica) / 1 (monofásica) | out: 3 / 1
- Parámetros: `P`, `Q`.

### Transformador
- **Simscape Electrical:** Three-Phase Transformer (Two Windings)
- in: 2·fases | out: 2·fases
- Parámetros: `N1`, `N2`, `R`, `Xm`, `fases`.

### Resistencia / Inductor / Capacitor
- **Simscape Electrical:** Resistor / Inductor / Capacitor (basic)
- in: 1 | out: 1
- Parámetros: `R` / `L` / `C`.

### Bateria (simple)
- **Simscape Electrical:** Battery (generic)
- in: 1 (corriente) | out: 3 (vbat, SOC, T)
- Parámetros: `V0`, `R0`, `R1`, `C1`, `Q`.

### BateriaECM
- **Simscape Electrical:** Battery (Equivalent Circuit) / Battery (Table-Based)
- in: 1 | out: 6 (V, SOC, I, T, V1, V2)
- Parámetros: `Q_nom`, `V_nom`, `V_min_cell`, `V_max_cell`, `R0`, `R1`, `C1`,
  `R2`, `C2`, `N_series`, `N_parallel`.

### PanelSolar
- **Simscape Electrical:** PV Array
- in: 3 (irradiancia, T, V) | out: 1 (I)
- Parámetros: `Voc`, `Isc`, `Vmp`, `Imp`, `Ns`, `Np`.

### GeneradorPWM / SPWM / SVPWM
- **Simscape Electrical:** PWM Generator (2-Level) / SPWM / SVPWM
- in: 1 (modulación) / 2 (SPWM) | out: 3 (gates trifásicos)
- Parámetros: `f`, `Vmax`, `mod`, `fase`.

---

## 6. Medición (Sinks / Measurements)

### MedidorPotencia
- **Simscape Electrical:** Power Measurement (Three-Phase) / Power Sensor
- **Simulink (base):** (no equivalente directo; se usa Power (Simulink) o Product+Sum)
- in: 2·fases + 2 (voltajes + corrientes + 2 mecánicos) | out: 3 (P, Q, P_mec) si fases=3 y con_Q; 2 si no
- Parámetros: `fases` (1 o 3), `con_Q`.
- Nota: en Simscape el bloque es de conservación (puertos eléctricos); en este GUI
  se modela como bloque de señal con entradas de voltaje/corriente.

### Scope
- **Simulink:** Scope (Sinks)
- in: 1 (señal) | out: 0 (visualización)
- Parámetros: ninguno (grafica la señal conectada).

### Display
- **Simulink:** Display (Sinks)
- in: 1 | out: 0
- Parámetros: `formato`.

---

## 7. Lógica y control

### Logico
- **Simulink:** Logical Operator (Logic and Bit Operations)
- in: N | out: 1
- Parámetros: `opcion` (AND/OR/NAND/NOR/XOR/XNOR/NOT), `n_entradas`, `umbral`.

### Relacional
- **Simulink:** Relational Operator (Logic and Bit Operations)
- in: 2 | out: 1
- Parámetros: `opcion` (==, !=, <, <=, >, >=), `tol`.

### MaquinaEstados
- **Simulink:** Stateflow / Mealy/Moore State Machine (no bloque base único)
- in: N | out: M
- Parámetros: `n_estados`, `n_entradas`, `estado_inicial`, `transiciones`.

### Multiplexor / Demultiplexor
- **Simulink:** Mux / Demux (Signal Routing)
- in: N (mux) / 1 (demux) | out: 1 (mux) / N (demux)
- Parámetros: `n_canales`.

### Tabla1D / 2D / 3D
- **Simulink:** n-D Lookup Table (Lookup Tables)
- in: 1/2/3 | out: 1
- Parámetros: puntos y tabla.

---

## 8. Térmica / mecánica

### MasaTermica
- **Simulink:** (no bloque base; modelo térmico custom)
- in: N | out: 1
- Parámetros: `C_th`, `n_entradas`, `T_inicial`.

### ResistenciaTermica
- in: 1 | out: 1
- Parámetros: `R`.

### Engranaje
- in: 2 (ω_in, T_in) | out: 2 (ω_out, T_out)
- Parámetros: `relacion`.

### EjeFlexible
- in: 2 | out: 2
- Parámetros: `k`, `c`, `delta0`, `x0`.

### Vehiculo
- in: 3 | out: 7
- Parámetros: masa, Cd, A_frontal, Crr, rho_air, g, gear_ratio, wheel_radius, etc.

---

## 9. Protecciones (relés)

### Rele50 / 51 / 67 / 46 / 62 / 63 / 49 / 27 / 59 / 81 / 24 / 87 / 21 / 52 / 86 / 79 / 25
- **Simscape Electrical:** (no bloques estándar equivalentes; implementación custom de
  protección IEEE/ANSI)
- in: 2–6 (según función) | out: 3
- Parámetros: `Ipick`, `t_dial`, `curva`, `angulo`, `direccional`, etc.

---

## 10. Otros

### FalloProgramado / FalloEvento
- **Simulink:** (no bloque base; fault injection custom)
- in: 0/1 | out: 1
- Parámetros: `inicio`, `duracion`, `entonces`, `sino` / `evento`.

### FiltroPasoBajo/Alto/Notch (ya en §2)
### LimitadorRapidez / RetenedorDisparado (ya en §2)

---

## Diferencias clave GUI vs Simulink/Simscape

1. **Puertos conservadores vs de señal:** Simscape Electrical usa puertos eléctricos
   (conserving ports) para máquinas, convertidores y medidores; este GUI los modela como
   bloques de señal con entradas/salidas numéricas. Por eso el MedidorPotencia del GUI
   recibe voltajes/corrientes como señales, mientras que el bloque Simscape
   `Power Measurement (Three-Phase)` se conecta directamente a los nodos de la red.
2. **FuenteTrifasica:** en Simscape es un Voltage Source (Three-Phase) con puerto
   wye `n`; en el GUI es una fuente de señal de 3 fases sin neutro.
3. **MedidorPotencia:** en Simscape mide potencia activa/reactiva de la red; en el GUI
   es un bloque de medición de señal con entradas V (3) + I (3) + mecánicas (2).
4. **Máquinas:** en Simscape son modelos físicos con puertos eléctricos y mecánicos
   (rotor); en el GUI son modelos de espacio de estados con puertos de señal.

## Referencias

- Simulink Block Libraries: https://www.mathworks.com/help/simulink/block-libraries.html
- Simulink Blocks: https://www.mathworks.com/help/simulink/blocks.html
- Simscape Electrical (Power Systems): https://www.mathworks.com/help/sps/
- Power Measurement (Three-Phase): https://www.mathworks.com/help/sps/ref/powermeasurementthreephase.html
- Voltage Source (Three-Phase): https://www.mathworks.com/help/simscape-electrical/ref/voltagesourcethreephase.html
- Power Sensor: https://www.mathworks.com/help/simscape-electrical/ref/powersensor.html
