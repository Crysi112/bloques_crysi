# Fase 3 — Continuous + Discrete (Simulink)

Investigación de los bloques de las librerías **Continuous** y **Discrete** de Simulink (R2026b).
Fuente: https://www.mathworks.com/help/simulink/continuous.html y /discrete.html

Convención: `in` = entradas, `out` = salidas (0-based).

---

## A. Continuous

### Derivative
- in: 1 | out: 1
- Parámetros: (ninguno específico; advierte sobre uso con señales no diferenciables).
- Nota: aproxima derivada continua; direct feedthrough yes. Alternativa: Transfer Fcn con cero.

### Descriptor State-Space
- in: u (vector) | out: y (vector)
- Parámetros: E, A, B, C, D (matrices), Initial condition, State name.
- Nota: sistema implícito Eẋ = Ax + Bu, y = Cx + Du.

### Entity Transport Delay
- in: 1 (mensaje) | out: 1
- Parámetros: (SimEvents) delay.
- Nota: retardo en propagación de mensajes SimEvents.

### First Order Hold
- in: 1 | out: 1
- Parámetros: Sample time.
- Nota: extrapolación lineal de primer orden.

### Integrator
- in: 1 (+ reset, initial condition externa, limits opcionales) | out: 1 (+ sat port, state port opcionales)
- Ecuación: ẋ = u, y = x, x(t₀)=x₀
- Parámetros: External reset (none/rising/falling/either/level/level hold),
  Initial condition source (internal/external), Initial condition value,
  Limit output, Upper/Lower saturation limit, Wrap state, Wrapped state upper/lower,
  Absolute tolerance, Zero-crossing detection, State name.
- Nota: estado continuo; solver numérico.

### PID Controller
- in: 1 (error) | out: 1
- Parámetros: Controller (P/PI/PD/PID), Form (Parallel/Ideal), Time domain (Continuous/Discrete),
  Proportional/Integral/Derivative gain, Filter coefficient, Integrator initial condition,
  Filter initial condition, External reset, Limit output, Upper/Lower saturation,
  Anti-windup (None/Back-calculation/Clamping), Back-calculation gain, Tracking mode,
  Sample time (discrete), State name.
- Nota: idéntico al Discrete PID Controller con Time domain=Continuous.

### PID Controller (2DOF)
- in: 2 (r, y) | out: 1
- Parámetros: igual que PID + Setpoint weighting (b, c), Feedforward.
- Nota: dos grados de libertad (setpoint weighting).

### Second-Order Integrator
- in: 1 (aceleración) | out: 1 (posición) [+ velocidad]
- Ecuación: ẍ = u, integración doble.
- Parámetros: Initial condition source, Initial position/velocity, Limit x, Limit dx/dt,
  Upper/Lower limits, Wrap state, Absolute tolerance, Zero-crossing detection.

### State-Space
- in: u (vector) | out: y (vector)
- Ecuación: ẋ = Ax + Bu, y = Cx + Du, x(t₀)=x₀
- Parámetros: A, B, C, D (matrices), Initial conditions, Absolute tolerance, State name.
- Nota: sistemas lineales explícitos; A,B,C,D pueden ser variables (time-variant).

### Transfer Fcn
- in: 1 | out: 1 (o N para SIMO)
- Parámetros: Numerator coefficients, Denominator coefficients, Absolute tolerance, State name.
- Nota: SISO/SIMO; asume condiciones iniciales cero.

### Transport Delay
- in: 1 | out: 1
- Parámetros: Delay time, Initial output, Initial buffer size, Use fixed buffer size, Pade order (0/1/2/3), Absolute tolerance.
- Nota: retardo fijo de tiempo.

### Variable Time Delay
- in: 2 (señal + retardo variable) | out: 1
- Parámetros: Maximum delay, Initial buffer size, Use fixed buffer size, Pade order, Absolute tolerance.

### Variable Transport Delay
- in: 2 (señal + retardo variable) | out: 1
- Parámetros: igual que Variable Time Delay.
- Nota: variante con retardo variable.

### Zero-Pole
- in: 1 | out: 1
- Parámetros: Zeros, Poles, Gain, Absolute tolerance.
- Nota: modelo por ceros/polos/ganancia.

---

## B. Discrete

### Delay
- in: 1 (+ reset, enable opcionales) | out: 1
- Parámetros: Delay length, Initial condition source (Dialog/Input port), Initial condition,
  External reset (None/Rising/Falling/Either/Level/Level hold), Input processing,
  Use circular buffer, Prevent direct feedthrough, Remove delay length check in generated code,
  Diagnostic for delay length (None/Warning/Error), Sample time, State name.
- Nota: retardo fijo o variable; buffer circular.

### Difference
- in: 1 | out: 1
- Parámetros: Sample time.
- Nota: diferencia entre muestras consecutivas (u(k)-u(k-1)).

### Discrete Derivative
- in: 1 | out: 1
- Parámetros: Gain value, Initial condition for previous weighted input K*u/Ts, Sample time.
- Nota: derivada discreta (K*(u(k)-u(k-1))/Ts).

### Discrete FIR Filter
- in: 1 | out: 1
- Parámetros: Coefficients (numerador), Sample time, Filter structure, Input processing, Initial states, Optimize by skipping zeros, (etc.).
- Nota: filtro FIR.

### Discrete Filter
- in: 1 | out: 1
- Parámetros: Numerator coefficients, Denominator coefficients, Sample time, Initial states, Optimize by skipping zeros, (etc.).
- Nota: IIR (transfer function discreta).

### Discrete PID Controller
- in: 1 | out: 1
- Parámetros: igual que PID Controller pero Time domain=Discrete; Sample time obligatorio.
- Nota: PID discreto.

### Discrete PID Controller (2DOF)
- in: 2 (r, y) | out: 1
- Parámetros: igual que PID 2DOF discreto.

### Discrete State-Space
- in: u (vector) | out: y (vector)
- Ecuación: x(k+1) = Ax(k) + Bu(k), y(k) = Cx(k) + Du(k)
- Parámetros: A, B, C, D, Initial conditions, Sample time, State name.

### Discrete Transfer Fcn
- in: 1 | out: 1 (o N para SIMO)
- Parámetros: Numerator coefficients, Denominator coefficients, Sample time, Initial states.

### Discrete Zero-Pole
- in: 1 | out: 1
- Parámetros: Zeros, Poles, Gain, Sample time.

### Discrete-Time Integrator
- in: 1 | out: 1
- Parámetros: Integrator method (Forward/Backward/Trapezoidal/Accumulation), Gain value, External reset, Initial condition source/value, Limit output, Saturation, Sample time, State name.
- Nota: integración discreta.

### Memory
- in: 1 | out: 1
- Parámetros: Initial condition, Inherit sample time, Linearize memory.
- Nota: retardo de un major integration time step; acepta señales continuas.

### Propagation Delay
- in: 2 (señal u, retardo dt) | out: 1
- Parámetros: Initial output, Run at fixed time intervals, Sample time.
- Nota: retardo variable hacia el futuro (R2022b+).

### Resettable Delay
- in: 2 (señal + reset) | out: 1
- Parámetros: Delay length, Initial condition, Sample time.
- Nota: retardo con reset externo.

### Tapped Delay
- in: 1 | out: N
- Parámetros: Number of delays, Delay order (Oldest/Newest), Sample time, Include current input.
- Nota: salida todas las versiones retardadas.

### Transfer Fcn First Order
- in: 1 | out: 1
- Parámetros: Pole (Z-plane), Sample time.
- Nota: transfer function discreta de primer orden.

### Transfer Fcn Lead or Lag
- in: 1 | out: 1
- Parámetros: Zero (Z-plane), Pole (Z-plane), Sample time.

### Transfer Fcn Real Zero
- in: 1 | out: 1
- Parámetros: Zero (Z-plane), Sample time.

### Unit Delay
- in: 1 | out: 1
- Parámetros: Initial condition, Input processing, Sample time, State name.
- Nota: retardo de una muestra (z⁻¹); error si hay cambio de sample rate.

### Variable Integer Delay
- in: 2 (señal + retardo entero) | out: 1
- Parámetros: Maximum delay, Initial condition, Sample time.

### Zero-Order Hold
- in: 1 | out: 1
- Parámetros: Sample time.
- Nota: mantiene el valor durante el período de muestreo; convierte continuo→discreto.

---

## Tabla resumen (Fase 3)

| Bloque | in | out | Librería |
|---|---|---|---|
| Derivative | 1 | 1 | Continuous |
| Descriptor State-Space | 1 | 1 | Continuous |
| Entity Transport Delay | 1 | 1 | Continuous |
| First Order Hold | 1 | 1 | Continuous |
| Integrator | 1 | 1 | Continuous |
| PID Controller | 1 | 1 | Continuous |
| PID Controller (2DOF) | 2 | 1 | Continuous |
| Second-Order Integrator | 1 | 1 | Continuous |
| State-Space | 1 | 1 | Continuous |
| Transfer Fcn | 1 | 1/N | Continuous |
| Transport Delay | 1 | 1 | Continuous |
| Variable Time Delay | 2 | 1 | Continuous |
| Variable Transport Delay | 2 | 1 | Continuous |
| Zero-Pole | 1 | 1 | Continuous |
| Delay | 1 | 1 | Discrete |
| Difference | 1 | 1 | Discrete |
| Discrete Derivative | 1 | 1 | Discrete |
| Discrete FIR Filter | 1 | 1 | Discrete |
| Discrete Filter | 1 | 1 | Discrete |
| Discrete PID Controller | 1 | 1 | Discrete |
| Discrete PID Controller (2DOF) | 2 | 1 | Discrete |
| Discrete State-Space | 1 | 1 | Discrete |
| Discrete Transfer Fcn | 1 | 1 | Discrete |
| Discrete Zero-Pole | 1 | 1 | Discrete |
| Discrete-Time Integrator | 1 | 1 | Discrete |
| Memory | 1 | 1 | Discrete |
| Propagation Delay | 2 | 1 | Discrete |
| Resettable Delay | 2 | 1 | Discrete |
| Tapped Delay | 1 | N | Discrete |
| Transfer Fcn First Order | 1 | 1 | Discrete |
| Transfer Fcn Lead or Lag | 1 | 1 | Discrete |
| Transfer Fcn Real Zero | 1 | 1 | Discrete |
| Unit Delay | 1 | 1 | Discrete |
| Variable Integer Delay | 2 | 1 | Discrete |
| Zero-Order Hold | 1 | 1 | Discrete |

---

## Notas para implementación futura

- **Continuous** requiere solver numérico (RK4/Euler ya soportado por el runner).
- **Integrator** ya existe en el GUI (x0). Falta: External reset, wrap state, saturation port.
- **PID** ya existe (Kp/Ki/Kd/Tf/u_min/u_max). Falta: forma ideal/paralela, 2DOF, anti-windup.
- **Transfer Fcn** ya existe (num/den). Falta: SIMO, state name.
- **Discrete** requiere sample time explícito; el runner usa dt global. Habría que añadir `sample_time` por bloque o usar el dt del modelo.
- **Unit Delay / Memory / Zero-Order Hold** son fundamentales para sistemas discretos; se mapearían a un estado retenido.
- **Derivative** tiene direct feedthrough → puede crear lazos algebraicos; el runner evalúa en orden topológico.

## Referencias

- Continuous: https://www.mathworks.com/help/simulink/continuous.html
- Discrete: https://www.mathworks.com/help/simulink/discrete.html
- Integrator: https://www.mathworks.com/help/simulink/slref/integrator.html
- Transfer Fcn: https://www.mathworks.com/help/simulink/slref/transferfcn.html
- PID Controller: https://www.mathworks.com/help/simulink/slref/pidcontroller.html
- State-Space: https://www.mathworks.com/help/simulink/slref/statespace.html
- Derivative: https://www.mathworks.com/help/simulink/slref/derivative.html
- Unit Delay: https://www.mathworks.com/help/simulink/slref/unitdelay.html
- Memory: https://www.mathworks.com/help/simulink/slref/memory.html
- Zero-Order Hold: https://www.mathworks.com/help/simulink/slref/zeroorderhold.html
- Delay: https://www.mathworks.com/help/simulink/slref/delay.html
- Discrete-Time Integrator: https://www.mathworks.com/help/simulink/slref/discretetimeintegrator.html
- Propagation Delay: https://www.mathworks.com/help/simulink/slref/propagationdelay.html
- Second-Order Integrator: https://www.mathworks.com/help/simulink/slref/secondorderintegrator.html
