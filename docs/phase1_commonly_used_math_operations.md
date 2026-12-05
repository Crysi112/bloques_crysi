# Fase 1 — Commonly Used Blocks + Math Operations (Simulink)

Investigación de los bloques de la Fase 1 de Simulink (Commonly Used Blocks + Math Operations),
con entradas, salidas y parámetros, según la documentación oficial de MathWorks (R2026b).
Fuente: https://www.mathworks.com/help/simulink/

Convención: `in` = número de puertos de entrada, `out` = número de puertos de salida.
Los índices son 0-based y coinciden con el orden de conexión en el GUI.

---

## A. Commonly Used Blocks

### Bus Creator
- **Librería:** Simulink / Commonly Used Blocks, Signal Routing
- in: N (señales/buses/mensajes) | out: 1 (bus)
- Parámetros: número de entradas, nombres de elementos.
- Nota: agrupa señales en un bus (virtual o no-virtual).

### Bus Selector
- **Librería:** Simulink / Commonly Used Blocks, Signal Routing
- in: 1 (bus) | out: N (elementos seleccionados)
- Parámetros: selección de elementos del bus.

### Constant
- **Librería:** Simulink / Commonly Used Blocks, Sources
- in: 0 | out: 1
- Parámetros: `valor` (Constant value), Interpret vector parameters as 1-D, Output data type, Sample time.
- Nota: genera valor constante real o complejo; salida con mismas dimensiones que el parámetro.

### Data Type Conversion
- **Librería:** Simulink / Commonly Used Blocks, Signal Attributes
- in: 1 | out: 1
- Parámetros: Output data type, Input and output to have same (real/complex), Integer rounding mode, Saturate on integer overflow.

### Delay
- **Librería:** Simulink / Commonly Used Blocks, Discrete
- in: 1 (señal) [+ retardo variable] | out: 1
- Parámetros: Delay length, Initial condition, Sample time, Input processing.

### Demux
- **Librería:** Simulink / Commonly Used Blocks, Signal Routing
- in: 1 (vector) | out: N
- Parámetros: Number of outputs.

### Discrete-Time Integrator
- **Librería:** Simulink / Commonly Used Blocks, Discrete
- in: 1 | out: 1
- Parámetros: Integrator method (Forward/Backward/Trapezoidal), Gain value, Initial condition, Sample time, Limit output, Saturation (upper/lower), Reset port.

### Gain
- **Librería:** Simulink / Commonly Used Blocks, Math Operations
- in: 1 | out: 1
- Parámetros: Gain (K), Multiplication (Element-wise/Matrix), Sample time, Output min/max, Output data type.
- Nota: multiplicación elemento a elemento o matricial; conversión de tipo offline.

### Ground
- **Librería:** Simulink / Commonly Used Blocks
- in: 0 | out: 1 (señal cero/ground)
- Parámetros: ninguno. Termina puertos de entrada no conectados.

### Inport
- **Librería:** Simulink / Commonly Used Blocks, Ports and Subsystems
- in: 0 | out: 1
- Parámetros: Port number, Icon display, Latch input, Interpolate data, Output data type, Sample time.

### Integrator
- **Librería:** Simulink / Commonly Used Blocks, Continuous
- in: 1 (u) [+ reset, initial condition externa, limits] | out: 1 (y=x)
- Ecuación: ẋ=u, y=x, x(t₀)=x₀
- Parámetros: External reset, Initial condition source (internal/external), Initial condition value, Limit output, Upper/Lower saturation limit, Wrap state, State name, Absolute tolerance, Zero-crossing detection.

### Logical Operator
- **Librería:** Simulink / Commonly Used Blocks, Logic and Bit Operations
- in: N | out: 1
- Parámetros: Operator (AND, OR, NAND, NOR, XOR, NXOR, NOT), Number of input ports, Icon shape, Sample time.
- Nota: NOT tiene 1 entrada.

### Mux
- **Librería:** Simulink / Commonly Used Blocks, Signal Routing
- in: N | out: 1 (vector virtual)
- Parámetros: Number of inputs (scalar/vector/cell array/lista de nombres), Display option.
- Nota: combina señales del mismo tipo/complejidad en vector virtual.

### Outport
- **Librería:** Simulink / Commonly Used Blocks, Ports and Subsystems
- in: 1 | out: 0
- Parámetros: Port number, Icon display, Output when disabled, Initial output, Must resolve to signal, Data type, Sample time.

### Product
- **Librería:** Simulink / Commonly Used Blocks, Math Operations
- in: N (2 por defecto) | out: 1
- Parámetros: Number of inputs, Multiplication (Element-wise/Matrix), Sample time.
- Nota: Product, Matrix Multiply y Divide son la misma familia.

### Relational Operator
- **Librería:** Simulink / Commonly Used Blocks, Logic and Bit Operations
- in: 2 | out: 1 (booleano)
- Parámetros: Relational operator (==, !=, <, <=, >, >=), Enable zero-crossing detection, Sample time.

### Saturation
- **Librería:** Simulink / Commonly Used Blocks, Discontinuities
- in: 1 | out: 1 (y + puertos sat up / sat lo opcionales)
- Parámetros: Upper limit, Lower limit, Treat as gain when linearizing, Linearize as gain, Zero-crossing detection, Sample time.
- Nota: salida acotada a [lower, upper]; puertos de estado de saturación opcionales.

### Scope
- **Librería:** Simulink / Commonly Used Blocks, Sinks
- in: N | out: 0
- Parámetros: (configuración de visualización: número de puertos, tiempo, Y-limits, etc.)
- Nota: visualización en dominio del tiempo; no usar en librerías bloqueadas.

### Subsystem
- **Librería:** Simulink / Commonly Used Blocks, Ports and Subsystems
- in/out: definidos por Inport/Outport internos
- Parámetros: Show port labels, Block choice, Template, etc.

### Sum
- **Librería:** Simulink / Commonly Used Blocks, Math Operations
- in: N | out: 1
- Parámetros: List of signs (+, -, | espaciador), Sample time.
- Nota: Add, Subtract, Sum of Elements son configuraciones alternativas del mismo bloque.

### Switch
- **Librería:** Simulink / Commonly Used Blocks, Signal Routing
- in: 3 (u1, control, u2) | out: 1
- Parámetros: Criteria for passing first input (u2 >= threshold / u2 > threshold / u2 ~= 0),
  Threshold, Enable zero-crossing detection, Sample time.
- Nota: salida = u1 si condición, si no u2.

### Terminator
- **Librería:** Simulink / Commonly Used Blocks
- in: 1 | out: 0
- Parámetros: ninguno. Termina puertos de salida no conectados.

### Vector Concatenate
- **Librería:** Simulink / Commonly Used Blocks, Signal Routing
- in: N | out: 1 (vector concatenado)
- Parámetros: Number of inputs, Mode (Vector/Matrix).

---

## B. Math Operations (bloques adicionales)

### Abs
- in: 1 | out: 1
- Parámetros: Sample time.
- Nota: valor absoluto; Saturate on integer overflow para enteros.

### Algebraic Constraint
- in: 1 | out: 1
- Parámetros: Algebraic variable, Initial guess.
- Nota: fuerza la entrada a 0 (restricción algebraica).

### Assignment
- in: 2+ (señal base + valores a asignar) | out: 1
- Parámetros: Number of input ports, Output size, Index mode, Initialize output, Sample time.

### Bias
- in: 1 | out: 1
- Parámetros: Bias, Sample time.
- Nota: y = u + bias.

### Complex to Magnitude-Angle
- in: 1 (complejo) | out: 1 o 2 (magnitud, ángulo)
- Parámetros: Output (Magnitude, Angle, Magnitude and angle), Sample time.

### Complex to Real-Imag
- in: 1 (complejo) | out: 1 o 2 (real, imag)
- Parámetros: Output (Real, Imag, Real and imag), Sample time.

### Divide
- in: 2 | out: 1
- Parámetros: Sample time.
- Nota: y = u1 / u2.

### Dot Product
- in: 2 (vectores) | out: 1 (escalar)
- Parámetros: Sample time.

### Find Nonzero Elements
- in: 1 | out: 2 (valores, índices) o 1
- Parámetros: Output (Index, Value, Both), Index base, Output data type, Sample time.

### Magnitude-Angle to Complex
- in: 1 o 2 (magnitud, ángulo) | out: 1 (complejo)
- Parámetros: Input (Magnitude, Angle, Magnitude and angle), Constant magnitude/angle, Sample time.

### Math Function
- in: 1 (o 2 para hypot, atan2, rem, mod, pow) | out: 1
- Parámetros: Function (exp, log, 10^u, log10, magnitude^2, square, pow, sqrt, hypot, rem, mod, reciprocal, ...), Output signal type, Sample time.
- Nota: muchas funciones en un solo bloque.

### Matrix Concatenate
- in: N | out: 1
- Parámetros: Number of inputs, Mode (Vector/Matrix), Concatenate dimension.

### MinMax
- in: N | out: 1 (mín o máx)
- Parámetros: Function (min/max), Number of input ports, Zero-crossing detection, Sample time.

### MinMax Running Resettable
- in: 2 (señal + reset) | out: 1
- Parámetros: Function, Initial value, Sample time.

### Permute Dimensions
- in: 1 | out: 1
- Parámetros: Order.

### Polynomial
- in: 1 | out: 1
- Parámetros: Polynomial coefficients, Sample time.
- Nota: evalúa p(u) con coeficientes en orden descendente.

### Product of Elements
- in: 1 | out: 1
- Parámetros: (collapse/invert), Sample time.

### Real-Imag to Complex
- in: 1 o 2 (real, imag) | out: 1 (complejo)
- Parámetros: Input (Real, Imag, Real and imag), Constant real/imag, Sample time.

### Reshape
- in: 1 | out: 1
- Parámetros: Output dimensionality, Output dimensions.

### Rounding Function
- in: 1 | out: 1
- Parámetros: Function (floor, ceil, round, fix), Sample time.

### Sign
- in: 1 | out: 1
- Parámetros: Sample time.
- Nota: -1, 0, +1.

### Sine Wave Function
- in: 1 (tiempo externo) | out: 1
- Parámetros: Sine type (Time-based/Sample-based), Time (Use simulation time / external), Amplitude, Bias, Frequency, Phase, Samples per period, Offset samples, Sample time.

### Slider Gain
- in: 1 | out: 1
- Parámetros: Gain (slider), Low/High, Sample time.
- Nota: Gain controlado por slider.

### Sqrt
- in: 1 | out: 1
- Parámetros: Function (sqrt, signedSqrt, reciprocalSqrt), Sample time.

### Squeeze
- in: 1 | out: 1
- Parámetros: Sample time.
- Nota: elimina dimensiones singleton.

### Sum (ya en Commonly Used)
- Ver arriba.

### Trigonometric Function
- in: 1 (o 2 para atan2) | out: 1
- Parámetros: Function (sin, cos, tan, asin, acos, atan, atan2, sinh, cosh, tanh, sincos, cos+jsin), Approximation method (None/CORDIC/Lookup), Number of iterations, Output signal type, Sample time, Angle unit (rad/rev).

### Unary Minus
- in: 1 | out: 1
- Parámetros: Sample time.
- Nota: y = -u.

### Vector Concatenate
- in: N | out: 1
- Parámetros: Number of inputs, Mode (Vector/Matrix), Concatenation dimension.

### Weighted Sample Time Math
- in: 1 | out: 1
- Parámetros: Operation (Ts Only, 1/Ts Only, Weighted Sample Time), Weight value, Sample time.

---

## Resumen de puertos (Phase 1)

| Bloque | in | out | Tipo de bloque Simulink |
|---|---|---|---|
| Abs | 1 | 1 | Math |
| Algebraic Constraint | 1 | 1 | Math |
| Assignment | 2+ | 1 | Math |
| Bias | 1 | 1 | Math |
| Bus Creator | N | 1 | Signal Routing |
| Bus Selector | 1 | N | Signal Routing |
| Complex to Magnitude-Angle | 1 | 1/2 | Math |
| Complex to Real-Imag | 1 | 1/2 | Math |
| Constant | 0 | 1 | Sources |
| Data Type Conversion | 1 | 1 | Signal Attributes |
| Delay | 1 | 1 | Discrete |
| Demux | 1 | N | Signal Routing |
| Discrete-Time Integrator | 1 | 1 | Discrete |
| Divide | 2 | 1 | Math |
| Dot Product | 2 | 1 | Math |
| Find Nonzero Elements | 1 | 1/2 | Math |
| Gain | 1 | 1 | Math |
| Ground | 0 | 1 | Sources |
| Inport | 0 | 1 | Ports and Subsystems |
| Integrator | 1 | 1 | Continuous |
| Logical Operator | N | 1 | Logic |
| Magnitude-Angle to Complex | 1/2 | 1 | Math |
| Math Function | 1/2 | 1 | Math |
| Matrix Concatenate | N | 1 | Math |
| MinMax | N | 1 | Math |
| MinMax Running Resettable | 2 | 1 | Math |
| Mux | N | 1 | Signal Routing |
| Outport | 1 | 0 | Ports and Subsystems |
| Permute Dimensions | 1 | 1 | Math |
| Polynomial | 1 | 1 | Math |
| Product | N | 1 | Math |
| Product of Elements | 1 | 1 | Math |
| Real-Imag to Complex | 1/2 | 1 | Math |
| Relational Operator | 2 | 1 | Logic |
| Reshape | 1 | 1 | Math |
| Rounding Function | 1 | 1 | Math |
| Saturation | 1 | 1 (+status) | Discontinuities |
| Scope | N | 0 | Sinks |
| Sign | 1 | 1 | Math |
| Sine Wave Function | 1 | 1 | Sources |
| Slider Gain | 1 | 1 | Math |
| Sqrt | 1 | 1 | Math |
| Squeeze | 1 | 1 | Math |
| Subsystem | var | var | Ports and Subsystems |
| Sum | N | 1 | Math |
| Switch | 3 | 1 | Signal Routing |
| Terminator | 1 | 0 | Sinks |
| Trigonometric Function | 1/2 | 1 | Math |
| Unary Minus | 1 | 1 | Math |
| Vector Concatenate | N | 1 | Signal Routing |
| Weighted Sample Time Math | 1 | 1 | Math |

---

## Notas para la implementación futura (no se implementó nada)

- Los bloques de **Commonly Used** son mayormente los que ya existen en el GUI (Gain, Sum, Integrator, Saturation, Scope, Mux/Demux, Switch, Constant).
- Los bloques de **Math Operations** añaden operaciones matemáticas elementales (Abs, Trig, MinMax, Math Function, etc.) que son fáciles de añadir al `runner.py` usando Python/numpy.
- Muchos bloques de Simulink tienen **puertos de estado opcionales** (Saturation → sat up/sat lo; Sum → no; MinMax → no). En el GUI se podrían modelar como salidas adicionales.
- **Direct feedthrough**: Gain, Product, Sum, Math Function tienen feedthrough directo → pueden crear lazos algebraicos. El runner (Python) ya maneja esto implícitamente al evaluar en orden.

## Referencias

- Commonly Used Blocks: https://www.mathworks.com/help/simulink/commonly-used-blocks.html
- Math Operations: https://www.mathworks.com/help/simulink/math-operations.html
- Gain: https://www.mathworks.com/help/simulink/slref/gain.html
- Sum: https://www.mathworks.com/help/simulink/slref/sum.html
- Integrator: https://www.mathworks.com/help/simulink/slref/integrator.html
- Transfer Fcn: https://www.mathworks.com/help/simulink/slref/transferfcn.html
- Scope: https://www.mathworks.com/help/simulink/slref/scope.html
- Saturation: https://www.mathworks.com/help/simulink/slref/saturation.html
- Trigonometric Function: https://www.mathworks.com/help/simulink/slref/trigonometricfunction.html
- Mux: https://www.mathworks.com/help/simulink/slref/mux.html
- Constant: https://www.mathworks.com/help/simulink/slref/constant.html
- Math Function: https://www.mathworks.com/help/simulink/slref/mathfunction.html
- MinMax: https://www.mathworks.com/help/simulink/slref/minmax.html
- Abs: https://www.mathworks.com/help/simulink/slref/abs.html
