# Fase 7 — User-Defined Functions + Librerías restantes (Simulink)

Investigación de las librerías restantes de Simulink (R2026b) no cubiertas en las fases anteriores.
Fuente: https://www.mathworks.com/help/simulink/block-libraries.html

---

## A. User-Defined Functions

### MATLAB Function
- in: N (argumentos) | out: M (retornos)
- Parámetros: (editor de código MATLAB).
- Nota: implementa algoritmo en MATLAB; genera código C.

### C Function
- in: N | out: M
- Parámetros: (código C, headers, etc.).
- Nota: bloque C personalizado.

### S-Function
- in/out: definidos por el S-function
- Parámetros: S-function name, parameters.
- Nota: bloque programable en MATLAB/C/MEX.

### Simulink Function
- in: N (argumentos) | out: M
- Parámetros: (prototype y bloques internos).
- Nota: define una función reutilizable con bloques Simulink.

### Interpreted MATLAB Function (MATLAB Fcn)
- in: 1 (vector) | out: 1
- Parámetros: MATLAB function (string), Output dimensions, Output signal type, Collapse 2-D results.
- Nota: evalúa expresión MATLAB (más lento).

### C Caller
- in: N | out: M
- Parámetros: Function name, Port specification.
- Nota: llama funciones C externas.

### Level-2 MATLAB S-Function
- in/out: definidos por el S-function.
- Nota: S-function en MATLAB con más capacidades.

### (HDL Coder) MATLAB Function (HDL)
- in/out: definidos.
- Nota: versión para generación de HDL.

---

## B. Signal Attributes

### Data Type Conversion (ya en Fase 1)
- in: 1 | out: 1

### Data Type Conversion Inherited
- in: 1 | out: 1
- Parámetros: (hereda tipo del bloque downstream).

### Data Type Duplicate
- in: 1 | out: 1
- Parámetros: (duplica tipo de dato).

### Data Type Propagation
- in: 1 | out: 1
- Parámetros: (propaga tipo de dato).

### Data Type Scaling Strip
- in: 1 | out: 1
- Parámetros: (elimina escalado).

### Rate Transition
- in: 1 | out: 1
- Parámetros: (transición de sample time entre bloques de diferente tasa).

### Signal Conversion
- in: 1 | out: 1
- Parámetros: (conversión de señal virtual/no-virtual).

### Signal Specification
- in: 1 | out: 1
- Parámetros: Dimensions, Sample time, Data type, Complexity, Unit.

### Unit Conversion
- in: 1 | out: 1
- Parámetros: (conversión de unidades).

### Width
- in: 1 | out: 1
- Parámetros: (ancho de la señal).

### Probe
- in: 1 | out: 3 (dimensiones, sample time, tipo)
- Parámetros: Probe width, Probe sample time, Probe data type, Probe complexity, Probe signal dimensions.

### Weighted Sample Time
- in: 1 | out: 1
- Parámetros: (sample time ponderado).

---

## C. Matrix Operations

### Transpose
- in: 1 | out: 1
- Parámetros: (transpone matriz).

### Matrix Concatenate
- in: N | out: 1
- Parámetros: Number of inputs, Mode (Vector/Matrix), Concatenate dimension.

### Matrix Multiply
- in: 2 | out: 1
- Parámetros: Multiplication (Matrix/Element-wise), Sample time.

### Cross Product
- in: 2 | out: 1
- Parámetros: (producto cruz).

### Dot Product (ya en Fase 1)
- in: 2 | out: 1

### Hermitian Transpose
- in: 1 | out: 1
- Parámetros: (transpuesta hermitiana).

### Identity Matrix
- in: 0 | out: 1
- Parámetros: Size, Data type.

### Matrix Sum
- in: 1 | out: 1
- Parámetros: Sum over (All dimensions/Specified dimension), Dimension.

### Reshape (ya en Fase 1)
- in: 1 | out: 1

### Squeeze (ya en Fase 1)
- in: 1 | out: 1

### Permute Dimensions (ya en Fase 1)
- in: 1 | out: 1

---

## D. Messages & Events

### Send
- in: 1 (mensaje) | out: 0
- Parámetros: (envía mensaje).

### Receive
- in: 0 | out: 1 (mensaje)
- Parámetros: (recibe mensaje).

### Queue
- in: 1 | out: 1
- Parámetros: (cola de mensajes).

### Message Triggered Subsystem
- in/out: var
- Parámetros: (subsystem activado por mensaje).

### Event-Based Subsystem
- in/out: var
- Parámetros: (subsystem basado en eventos).

---

## E. Model Verification

### Assertion
- in: 1 | out: 0
- Parámetros: Enable assertion, Simulation callback when assertion fails, Stop simulation when assertion fails, Output assertion signal.

### Check Static Range
- in: 1 | out: 1 (pass/fail)
- Parámetros: (rango estático).

### Check Dynamic Range
- in: 1 | out: 1
- Parámetros: (rango dinámico).

### Check Discrete Gradient
- in: 1 | out: 1
- Parámetros: (gradiente discreto).

### Check Input Resolution
- in: 1 | out: 1
- Parámetros: (resolución de entrada).

### Check Static Gap
- in: 1 | out: 1
- Parámetros: (gap estático).

### Check Dynamic Gap
- in: 1 | out: 1
- Parámetros: (gap dinámico).

### Check Static Lower Bound / Upper Bound
- in: 1 | out: 1
- Parámetros: (límite estático).

### Check Dynamic Lower Bound / Upper Bound
- in: 1 | out: 1
- Parámetros: (límite dinámico).

---

## F. Model-Wide Utilities

### Model Info
- in: 0 | out: 0
- Parámetros: (información del modelo).

### DocBlock
- in: 0 | out: 0
- Parámetros: (documentación embebida).

### Block Support Table
- in: 0 | out: 0
- Parámetros: (tabla de soporte de bloques).

### To/From File (Model-Wide)
- in: 1 / out: 1
- Parámetros: (carga/guarda datos del modelo).

---

## G. DateTime

### DateTime Clock
- in: 0 | out: 1 (datetime)
- Parámetros: (reloj de fecha/hora).

### DateTime Data Type Converter
- in: 1 | out: 1
- Parámetros: (conversión de fecha/hora).

### (Otros bloques DateTime)
- in/out: var
- Parámetros: (varios).

---

## H. String

### String Constant
- in: 0 | out: 1 (string)
- Parámetros: String value.

### String to ASCII
- in: 1 (string) | out: 1 (vector de ASCII)
- Parámetros: (conversión).

### ASCII to String
- in: 1 (vector) | out: 1 (string)
- Parámetros: (conversión).

### Compose String
- in: N | out: 1 (string)
- Parámetros: Format specification.

### Scan String
- in: 1 (string) | out: N
- Parámetros: Format specification.

### String Compare
- in: 2 (strings) | out: 1 (booleano)
- Parámetros: (comparación).

### String Concatenate
- in: N | out: 1 (string)
- Parámetros: (concatenación).

### String Find
- in: 2 (string, pattern) | out: 1 (índice)
- Parámetros: (búsqueda).

### String Length
- in: 1 (string) | out: 1 (entero)
- Parámetros: (longitud).

### String to Double
- in: 1 (string) | out: 1 (double)
- Parámetros: (conversión).

### String to Enum
- in: 1 (string) | out: 1 (enumerado)
- Parámetros: (conversión).

### String to Single
- in: 1 (string) | out: 1 (single)
- Parámetros: (conversión).

### Substring
- in: 1 (string) | out: 1 (string)
- Parámetros: (extracción de subcadena).

### To String
- in: 1 | out: 1 (string)
- Parámetros: (conversión a string).

---

## I. Dashboard

### Knob / Slider / Gauge / Lamp / Display / Button / etc.
- in: 1 | out: 0 (visualización/control)
- Parámetros: (apariencia, rango, etc.).
- Nota: bloques de dashboard para controlar/visualizar parámetros durante simulación.

---

## J. Customizable Blocks

### Callback Button / Circular Gauge / etc.
- in/out: var
- Parámetros: (apariencia personalizable).

---

## K. Additional Math and Discrete

### Increment Stored Integer
- in: 1 | out: 1
- Parámetros: (incremento de entero almacenado).

### Decrement Stored Integer
- in: 1 | out: 1
- Parámetros: (decremento).

### Transfer Fcn Direct Form II
- in: 1 | out: 1
- Parámetros: (transfer function en forma directa II).

### Transfer Fcn Direct Form II Transpose
- in: 1 | out: 1
- Parámetros: (forma transpuesta).

---

## L. Matrix Operations (adicionales no en Fase 1)

### Transpose (ya en Fase 1)
### Matrix Concatenate (ya en Fase 1)
### Matrix Multiply (ya en Fase 1)
### Cross Product
- in: 2 | out: 1
- Parámetros: (producto cruz).

### Hermitian Transpose
- in: 1 | out: 1
- Parámetros: (transpuesta hermitiana).

### Identity Matrix
- in: 0 | out: 1
- Parámetros: Size, Data type.

### Matrix Sum
- in: 1 | out: 1
- Parámetros: Sum over (All dimensions/Specified dimension), Dimension.

---

## M. Additional (no cubierto)

### Nonvirtual Bus (bus no-virtual)
- in: N | out: 1 (bus)
- Parámetros: (bus no-virtual).

### Virtual Bus (bus virtual)
- in: N | out: 1 (bus)
- Parámetros: (bus virtual).

### Enumerated Constant (ya en Fase 2)
- in: 0 | out: 1

### Bitwise Operator (ya en Fase 4)
- in: N | out: 1

---

## Resumen de puertos (Fase 7 — librerías restantes)

| Bloque | in | out | Librería |
|---|---|---|---|
| MATLAB Function | N | M | User-Defined Functions |
| C Function | N | M | User-Defined Functions |
| S-Function | var | var | User-Defined Functions |
| Simulink Function | N | M | User-Defined Functions |
| Interpreted MATLAB Function | 1 | 1 | User-Defined Functions |
| C Caller | N | M | User-Defined Functions |
| Level-2 MATLAB S-Function | var | var | User-Defined Functions |
| Data Type Conversion (Inherited) | 1 | 1 | Signal Attributes |
| Rate Transition | 1 | 1 | Signal Attributes |
| Signal Specification | 1 | 1 | Signal Attributes |
| Probe | 1 | 3 | Signal Attributes |
| Unit Conversion | 1 | 1 | Signal Attributes |
| Transpose | 1 | 1 | Matrix Operations |
| Matrix Multiply | 2 | 1 | Matrix Operations |
| Cross Product | 2 | 1 | Matrix Operations |
| Hermitian Transpose | 1 | 1 | Matrix Operations |
| Identity Matrix | 0 | 1 | Matrix Operations |
| Matrix Sum | 1 | 1 | Matrix Operations |
| Send | 1 | 0 | Messages & Events |
| Receive | 0 | 1 | Messages & Events |
| Queue | 1 | 1 | Messages & Events |
| Assertion | 1 | 0 | Model Verification |
| Check Static/Dynamic Range | 1 | 1 | Model Verification |
| Model Info | 0 | 0 | Model-Wide Utilities |
| DocBlock | 0 | 0 | Model-Wide Utilities |
| String Constant | 0 | 1 | String |
| String to ASCII | 1 | 1 | String |
| ASCII to String | 1 | 1 | String |
| Compose String | N | 1 | String |
| Scan String | 1 | N | String |
| String Compare | 2 | 1 | String |
| String Concatenate | N | 1 | String |
| String Find | 2 | 1 | String |
| String Length | 1 | 1 | String |
| String to Double/Single/Enum | 1 | 1 | String |
| Substring | 1 | 1 | String |
| To String | 1 | 1 | String |
| Increment/Decrement Stored Integer | 1 | 1 | Additional Math & Discrete |
| Transfer Fcn Direct Form II | 1 | 1 | Additional Math & Discrete |
| Dashboard blocks (Knob, Slider, etc.) | 1 | 0 | Dashboard |
| Customizable blocks | var | var | Customizable Blocks |

---

## Notas para implementación futura

- **User-Defined Functions**: MATLAB Function / S-Function son los más relevantes para
  extender el GUI con código custom. El GUI ya tiene FuncionTransferencia y PID.
- **Signal Attributes**: Rate Transition y Data Type Conversion son útiles para
  conversión de tipos y sample rates. El GUI usa un solo dt global.
- **Matrix Operations**: Transpose, Matrix Multiply, Cross Product son útiles para
  control vectorial. Se pueden añadir fácilmente con numpy en el runner.
- **Messages & Events**: requieren un modelo de ejecución basado en eventos, no
  compatible con el solver continuo actual.
- **Model Verification**: bloques de verificación (assertions, checks) útiles para
  validación de modelos.
- **String**: bloques de manejo de strings; útiles para logging/debugging.
- **Dashboard**: bloques de control/visualización; el GUI ya tiene Scope y Display.
- **Customizable**: bloques personalizables; no aplicable directamente.

## Referencias

- User-Defined Functions: https://www.mathworks.com/help/simulink/user-defined-functions.html
- Signal Attributes: https://www.mathworks.com/help/simulink/signal-attributes.html
- Matrix Operations: https://www.mathworks.com/help/simulink/matrix-operations.html
- Messages & Events: https://www.mathworks.com/help/simulink/messages-and-events.html
- Model Verification: https://www.mathworks.com/help/simulink/model-verification.html
- Model-Wide Utilities: https://www.mathworks.com/help/simulink/model-wide-utilities.html
- DateTime: https://www.mathworks.com/help/simulink/datetime.html
- String: https://www.mathworks.com/help/simulink/string.html
- Dashboard: https://www.mathworks.com/help/simulink/dashboard.html
- Customizable: https://www.mathworks.com/help/simulink/customizable-blocks.html
- Additional Math and Discrete: https://www.mathworks.com/help/simulink/additional-math-and-discrete.html
- Matrix Operations: https://www.mathworks.com/help/simulink/matrix-operations.html
- MATLAB Function: https://www.mathworks.com/help/simulink/slref/matlabfunction.html
- S-Function: https://www.mathworks.com/help/simulink/sfg/what-is-an-s-function.html
- Simulink Function: https://www.mathworks.com/help/simulink/slref/simulinkfunction.html
- Rate Transition: https://www.mathworks.com/help/simulink/slref/ratetransition.html
- Data Type Conversion: https://www.mathworks.com/help/simulink/slref/datatypeconversion.html
- Probe: https://www.mathworks.com/help/simulink/slref/probe.html
- To Workspace: https://www.mathworks.com/help/simulink/slref/toworkspace.html
- To File: https://www.mathworks.com/help/simulink/slref/tofile.html
- Display: https://www.mathworks.com/help/simulink/slref/display.html
- Scope: https://www.mathworks.com/help/simulink/slref/scope.html
- Outport: https://www.mathworks.com/help/simulink/slref/outport.html
- Terminator: https://www.mathworks.com/help/simulink/slref/terminator.html
- Stop Simulation: https://www.mathworks.com/help/simulink/slref/stopsimulation.html
- Record: https://www.mathworks.com/help/simulink/slref/record.html
- Out Bus Element: https://www.mathworks.com/help/simulink/slref/outbuselement.html
- Assert: https://www.mathworks.com/help/simulink/slref/assertion.html
- Model Info: https://www.mathworks.com/help/simulink/slref/modelinfo.html
- DocBlock: https://www.mathworks.com/help/simulink/slref/docblock.html
- String Constant: https://www.mathworks.com/help/simulink/slref/stringconstant.html
- Compose String: https://www.mathworks.com/help/simulink/slref/composestring.html
- Scan String: https://www.mathworks.com/help/simulink/slref/scanstring.html
- String Concatenate: https://www.mathworks.com/help/simulink/slref/stringconcatenate.html
- String Length: https://www.mathworks.com/help/simulink/slref/stringlength.html
- String to Double: https://www.mathworks.com/help/simulink/slref/stringtodouble.html
- Substring: https://www.mathworks.com/help/simulink/slref/substring.html
- To String: https://www.mathworks.com/help/simulink/slref/tostring.html
- Cross Product: https://www.mathworks.com/help/simulink/slref/crossproduct.html
- Identity Matrix: https://www.mathworks.com/help/simulink/slref/identitymatrix.html
- Matrix Sum: https://www.mathworks.com/help/simulink/slref/matrixsum.html
- Transpose: https://www.mathworks.com/help/simulink/slref/transpose.html
- Hermitian Transpose: https://www.mathworks.com/help/simulink/slref/hermitiantranspose.html
- Transfer Fcn Direct Form II: https://www.mathworks.com/help/simulink/slref/transferfcndirectformii.html
- Increment Stored Integer: https://www.mathworks.com/help/simulink/slref/incrementstoredinteger.html
- Decrement Stored Integer: https://www.mathworks.com/help/simulink/slref/decrementstoredinteger.html
- Send: https://www.mathworks.com/help/simulink/slref/send.html
- Receive: https://www.mathworks.com/help/simulink/slref/receive.html
- Queue: https://www.mathworks.com/help/simulink/slref/queue.html
- Assertion: https://www.mathworks.com/help/simulink/slref/assertion.html
- Check Static Range: https://www.mathworks.com/help/simulink/slref/checkstaticrange.html
- Dashboard (Knob): https://www.mathworks.com/help/simulink/slref/knob.html
- Dashboard (Slider): https://www.mathworks.com/help/simulink/slref/slider.html
- Dashboard (Gauge): https://www.mathworks.com/help/simulink/slref/gauge.html
- Dashboard (Lamp): https://www.mathworks.com/help/simulink/slref/lamp.html
- DateTime Clock: https://www.mathworks.com/help/simulink/slref/datetimeclock.html
- DateTime Data Type Converter: https://www.mathworks.com/help/simulink/slref/datetimedatatypeconverter.html
- Bit to Integer Converter: https://www.mathworks.com/help/simulink/slref/bittointegerconverter.html
- Integer to Bit Converter: https://www.mathworks.com/help/simulink/slref/integertobitconverter.html
- Bitwise Operator: https://www.mathworks.com/help/simulink/slref/bitwiseoperator.html
- Combinatorial Logic: https://www.mathworks.com/help/simulink/slref/combinatoriallogic.html
- Extract Bits: https://www.mathworks.com/help/simulink/slref/extractbits.html
- Interval Test: https://www.mathworks.com/help/simulink/slref/intervaltest.html
- Interval Test Dynamic: https://www.mathworks.com/help/simulink/slref/intervaltestdynamic.html
- Shift Arithmetic: https://www.mathworks.com/help/simulink/slref/shiftarithmetic.html
- Float Extract Bits: https://www.mathworks.com/help/simulink/slref/floatextractbits.html
