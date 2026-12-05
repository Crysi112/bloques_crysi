# Fase 4 — Discontinuities + Logic and Bit Operations + Lookup Tables (Simulink)

Investigación de los bloques de las librerías **Discontinuities**, **Logic and Bit Operations**
y **Lookup Tables** de Simulink (R2026b).

Convención: `in` = entradas, `out` = salidas (0-based).

---

## A. Discontinuities

### Backlash
- in: 1 | out: 1
- Parámetros: Deadband width, Initial output, Sample time.
- Nota: modelo de holgura (play); tres modos: disengaged/engaged+/engaged-.

### Coulomb and Viscous Friction
- in: 1 | out: 1
- Parámetros: Coulomb friction value, Coefficient of viscous friction, Offset, (Breakaway friction, static friction).
- Nota: discontinuidad en cero con ganancia lineal fuera.

### Dead Zone
- in: 1 | out: 1
- Parámetros: Start of dead zone (LL), End of dead zone (UL), Saturate on integer overflow, Sample time.
- Nota: salida 0 dentro de [LL, UL]; fuera: u - límite.

### Dead Zone Dynamic
- in: 2 (señal + límite dinámico) | out: 1
- Parámetros: (similar a Dead Zone con límite externo).

### Hit Crossing
- in: 1 | out: 0 o 1 (impulso)
- Parámetros: Hit crossing offset, Hit crossing direction (rising/falling/either), Show output port, Zero-crossing detection.
- Nota: detecta cruce de umbral.

### PWM
- in: 1 (duty) | out: 1
- Parámetros: (frecuencia, amplitud).
- Nota: genera señal PWM ideal.

### Quantizer
- in: 1 | out: 1
- Parámetros: Quantization interval.
- Nota: y = q·round(u/q).

### Rate Limiter
- in: 1 | out: 1
- Parámetros: Rising slew rate, Falling slew rate, Initial condition, Sample time.
- Nota: limita la tasa de cambio; modo continuo/discreto.

### Rate Limiter Dynamic
- in: 3 (u, up, lo) | out: 1
- Parámetros: Sample time.
- Nota: límites dinámicos externos; solo discreto.

### Relay
- in: 1 | out: 1
- Parámetros: Switch on point, Switch off point, Output when on, Output when off, Enable zero-crossing detection, Sample time.
- Nota: histéresis; salida conmuta entre dos constantes.

### Saturation (ya en Fase 1)
- in: 1 | out: 1 (+ sat up/sat lo opcionales)

### Saturation Dynamic
- in: 3 (u, upper, lower) | out: 1
- Parámetros: (ninguno fijo; límites externos).

### Variable Pulse Generator
- in: 1 (duty) | out: 1
- Parámetros: (frecuencia, amplitud variables).

### Wrap To Zero
- in: 1 | out: 1
- Parámetros: Threshold, Wrapped value.
- Nota: salida 0 si entrada > umbral.

---

## B. Logic and Bit Operations

### Bit Clear
- in: 1 | out: 1
- Parámetros: Index of bit (0-based), Output data type.
- Nota: pone a 0 el bit especificado.

### Bit Set
- in: 1 | out: 1
- Parámetros: Index of bit, Output data type.
- Nota: pone a 1 el bit especificado.

### Bit to Integer Converter
- in: 1 (vector de bits) | out: 1 (vector de enteros)
- Parámetros: Number of bits per integer, Bit order, Output data type.

### Bitwise Operator
- in: N | out: 1
- Parámetros: Operator (AND/OR/NOR/NAND/XOR/NOT), Number of input ports, Bit mask, Treat as single bit, Use bit mask, Bit mask, Output data type.
- Nota: operación bit a bit; multi-input XOR = mod-2.

### Combinatorial Logic
- in: 1 (vector) | out: 1
- Parámetros: Truth table (matriz), Sample time.
- Nota: tabla de verdad; útil para máquinas de estado con Memory.

### Compare To Constant
- in: 1 | out: 1 (booleano)
- Parámetros: Constant value, Operator (==, !=, <, <=, >, >=), Output data type, Zero-crossing detection, Sample time.

### Compare To Zero
- in: 1 | out: 1 (booleano)
- Parámetros: Operator, Output data type, Zero-crossing detection, Sample time.

### Detect Change
- in: 1 | out: 1 (booleano)
- Parámetros: Initial condition, Output data type, Sample time.
- Nota: detecta cambio en el valor de la señal.

### Detect Decrease
- in: 1 | out: 1 (booleano)
- Parámetros: Initial condition, Output data type, Sample time.

### Detect Fall Negative
- in: 1 | out: 1 (booleano)
- Parámetros: Initial condition, Output data type, Sample time.
- Nota: flanco de bajada a valor estrictamente negativo.

### Detect Fall Nonpositive
- in: 1 | out: 1 (booleano)
- Parámetros: Initial condition, Output data type, Sample time.

### Detect Increase
- in: 1 | out: 1 (booleano)
- Parámetros: Initial condition, Output data type, Sample time.

### Detect Rise Nonnegative
- in: 1 | out: 1 (booleano)
- Parámetros: Initial condition, Output data type, Sample time.

### Detect Rise Positive
- in: 1 | out: 1 (booleano)
- Parámetros: Initial condition, Output data type, Sample time.

### Extract Bits
- in: 1 | out: 1
- Parámetros: Bits to extract (Upper half / Lower half / Range of bits), Bit indices [start end], Output data type.
- Nota: extrae bits contiguos del entero almacenado.

### Float Extract Bits (R2023a+)
- in: 1 (float) | out: 1 (bits)
- Parámetros: (extrae bits de punto flotante).

### Integer to Bit Converter
- in: 1 (vector de enteros) | out: 1 (vector de bits)
- Parámetros: Number of bits per integer (M), Bit order, Output data type.

### Interval Test
- in: 1 | out: 1 (booleano)
- Parámetros: Interval (closed/open/closed-open), Upper limit, Lower limit, Output data type, Sample time.
- Nota: determina si la señal está en el intervalo.

### Interval Test Dynamic
- in: 3 (señal, límite inferior, límite superior) | out: 1 (booleano)
- Parámetros: Interval, Output data type, Sample time.

### Logical Operator
- in: N | out: 1
- Parámetros: Operator (AND/OR/NAND/NOR/XOR/NXOR/NOT), Number of input ports, Icon shape (rectangular/distinctive), Sample time.
- Nota: NOT tiene 1 entrada; salida true=1/false=0.

### Relational Operator
- in: 2 | out: 1 (booleano)
- Parámetros: Relational operator (==, !=, <, <=, >, >=), Enable zero-crossing detection, Sample time.

### Shift Arithmetic
- in: 1 | out: 1
- Parámetros: Bits to shift (source: dialog/input port), Binary points to shift, Diagnostic for out-of-range shift value, Check for out-of-range 'Bits to shift' in generated code.
- Nota: desplaza bits o punto binario.

---

## C. Lookup Tables

### 1-D Lookup Table
- in: 1 | out: 1
- Parámetros: Number of table dimensions (=1), Breakpoints, Table data, Interpolation method (Flat/Nearest/Linear/Lagrange/Cubic spline/Akima spline), Extrapolation method, Index search method, Begin index search using previous index result, Use last table value for inputs at or above last breakpoint, Diagnostic for out-of-range input, Remove protection against out-of-range input in generated code, Sample time, Data type, Lock data type settings.
- Nota: y = F(x) tabulado.

### 2-D Lookup Table
- in: 2 | out: 1
- Parámetros: igual que 1-D pero con 2 dimensiones de breakpoints.
- Nota: y = F(x1, x2).

### Direct Lookup Table (n-D)
- in: N (índices) | out: 1 (elemento/vector/matriz)
- Parámetros: Number of table dimensions, Inputs select this object from table (Element/Vector/2-D matrix), Table data, Sample time, Data type.
- Nota: acceso directo a tabla sin interpolación (y = table(k)).

### Interpolation Using Prelookup
- in: N (índices y fracciones) | out: 1
- Parámetros: Number of table dimensions, Table data, Interpolation method, Extrapolation method, Valid index input may reach last index, Diagnostic for out-of-range input, Remove protection, Sample time.
- Nota: acelera interpolación N-D usando índices precalculados.

### Lookup Table Dynamic
- in: 2 (señal + tabla dinámica) | out: 1
- Parámetros: (tabla dinámica como entrada).
- Nota: tabla 1-D con tabla como entrada.

### n-D Lookup Table
- in: N | out: 1
- Parámetros: Number of table dimensions (1-30), Breakpoints, Table data, Interpolation/Extrapolation/Index search methods, Sample time, Data type.
- Nota: aproxima F(x1,...,xN).

### Prelookup
- in: 1 | out: 2 (índice, fracción)
- Parámetros: Breakpoints, Output selection (Index and fraction/Index only/Fraction only), Index search method, Begin index search using previous index result, Output data type, Sample time.
- Nota: precalcula índice y fracción para Interpolation Using Prelookup.

### Sine (Lookup)
- in: 1 (fase) | out: 1
- Parámetros: ( quarter-wave symmetry ).
- Nota: seno/coseno fixed-point por lookup table.

---

## Tabla resumen (Fase 4)

| Bloque | in | out | Librería |
|---|---|---|---|
| Backlash | 1 | 1 | Discontinuities |
| Coulomb and Viscous Friction | 1 | 1 | Discontinuities |
| Dead Zone | 1 | 1 | Discontinuities |
| Dead Zone Dynamic | 2 | 1 | Discontinuities |
| Hit Crossing | 1 | 0/1 | Discontinuities |
| PWM | 1 | 1 | Discontinuities |
| Quantizer | 1 | 1 | Discontinuities |
| Rate Limiter | 1 | 1 | Discontinuities |
| Rate Limiter Dynamic | 3 | 1 | Discontinuities |
| Relay | 1 | 1 | Discontinuities |
| Saturation | 1 | 1 | Discontinuities / Commonly Used |
| Saturation Dynamic | 3 | 1 | Discontinuities |
| Variable Pulse Generator | 1 | 1 | Discontinuities |
| Wrap To Zero | 1 | 1 | Discontinuities |
| Bit Clear | 1 | 1 | Logic and Bit Operations |
| Bit Set | 1 | 1 | Logic and Bit Operations |
| Bit to Integer Converter | 1 | 1 | Logic and Bit Operations |
| Bitwise Operator | N | 1 | Logic and Bit Operations |
| Combinatorial Logic | 1 | 1 | Logic and Bit Operations |
| Compare To Constant | 1 | 1 | Logic and Bit Operations |
| Compare To Zero | 1 | 1 | Logic and Bit Operations |
| Detect Change | 1 | 1 | Logic and Bit Operations |
| Detect Decrease | 1 | 1 | Logic and Bit Operations |
| Detect Fall Negative | 1 | 1 | Logic and Bit Operations |
| Detect Fall Nonpositive | 1 | 1 | Logic and Bit Operations |
| Detect Increase | 1 | 1 | Logic and Bit Operations |
| Detect Rise Nonnegative | 1 | 1 | Logic and Bit Operations |
| Detect Rise Positive | 1 | 1 | Logic and Bit Operations |
| Extract Bits | 1 | 1 | Logic and Bit Operations |
| Float Extract Bits | 1 | 1 | Logic and Bit Operations |
| Integer to Bit Converter | 1 | 1 | Logic and Bit Operations |
| Interval Test | 1 | 1 | Logic and Bit Operations |
| Interval Test Dynamic | 3 | 1 | Logic and Bit Operations |
| Logical Operator | N | 1 | Logic and Bit Operations |
| Relational Operator | 2 | 1 | Logic and Bit Operations |
| Shift Arithmetic | 1 | 1 | Logic and Bit Operations |
| 1-D Lookup Table | 1 | 1 | Lookup Tables |
| 2-D Lookup Table | 2 | 1 | Lookup Tables |
| Direct Lookup Table (n-D) | N | 1 | Lookup Tables |
| Interpolation Using Prelookup | N | 1 | Lookup Tables |
| Lookup Table Dynamic | 2 | 1 | Lookup Tables |
| n-D Lookup Table | N | 1 | Lookup Tables |
| Prelookup | 1 | 2 | Lookup Tables |
| Sine (Lookup) | 1 | 1 | Lookup Tables |

---

## Notas para implementación futura

- **Discontinuities**: Saturation, Relay, Dead Zone, Rate Limiter ya existen en el GUI. Faltan: Backlash, Coulomb Friction, Dead Zone Dynamic, Hit Crossing, Quantizer, Rate Limiter Dynamic, Saturation Dynamic, Wrap To Zero, PWM, Variable Pulse Generator.
- **Logic**: Logical Operator y Relational ya existen. Faltan: todos los Detect *, Compare To *, Bitwise, Combinatorial Logic, Interval Test, Extract Bits, Shift Arithmetic.
- **Lookup Tables**: Tabla1D/2D/3D ya existen. Faltan: Direct Lookup, Interpolation Using Prelookup, Prelookup, Lookup Table Dynamic, Sine (Lookup).
- Zero-crossing detection: Simulink soporta zero-crossing en Saturation, Relay, Dead Zone, etc. El runner (RK4/Euler) no maneja zero-crossing de forma nativa — se podría aproximar.

## Referencias

- Discontinuities: https://www.mathworks.com/help/simulink/discontinuities.html
- Logic and Bit Operations: https://www.mathworks.com/help/simulink/logic-and-bit-operations.html
- Lookup Tables: https://www.mathworks.com/help/simulink/lookup-tables.html
- Saturation: https://www.mathworks.com/help/simulink/slref/saturation.html
- Relay: https://www.mathworks.com/help/simulink/slref/relay.html
- Dead Zone: https://www.mathworks.com/help/simulink/slref/deadzone.html
- Rate Limiter: https://www.mathworks.com/help/simulink/slref/ratelimiter.html
- Quantizer: https://www.mathworks.com/help/simulink/slref/quantizer.html
- Backlash: https://www.mathworks.com/help/simulink/slref/backlash.html
- Logical Operator: https://www.mathworks.com/help/simulink/slref/logicaloperator.html
- Relational Operator: https://www.mathworks.com/help/simulink/slref/relationaloperator.html
- Combinatorial Logic: https://www.mathworks.com/help/simulink/slref/combinatoriallogic.html
- Bitwise Operator: https://www.mathworks.com/help/simulink/slref/bitwiseoperator.html
- 1-D Lookup Table: https://www.mathworks.com/help/simulink/slref/1dlookuptable.html
- n-D Lookup Table: https://www.mathworks.com/help/simulink/slref/ndlookuptable.html
- Prelookup: https://www.mathworks.com/help/simulink/slref/prelookup.html
- Direct Lookup Table (n-D): https://www.mathworks.com/help/simulink/slref/directlookuptablend.html
