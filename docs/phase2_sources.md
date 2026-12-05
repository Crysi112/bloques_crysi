# Fase 2 — Sources (Simulink)

Investigación de los bloques de la librería **Sources** de Simulink (R2026b).
Fuente: https://www.mathworks.com/help/simulink/sources.html

Convención: `in` = entradas, `out` = salidas (0-based, coinciden con el GUI).

---

## Bloques de la librería Sources

### Band-Limited White Noise
- in: 0 | out: 1
- Parámetros: Noise power, Sample time, Seed.
- Nota: introduce ruido blanco en sistemas continuos.

### Chirp Signal
- in: 0 | out: 1
- Parámetros: Initial frequency, Target time, Final frequency, Sweep method (linear/logarithmic/quadratic), Sample time.
- Nota: seno con frecuencia creciente.

### Clock
- in: 0 | out: 1
- Parámetros: Decimation, Sample time.
- Nota: muestra y provee el tiempo de simulación.

### Constant (ya en Fase 1)
- in: 0 | out: 1

### Counter Free-Running
- in: 0 | out: 1
- Parámetros: Number of bits, Sample time.
- Nota: cuenta ascendente y desborda a 0 tras el máximo.

### Counter Limited
- in: 0 | out: 1
- Parámetros: Upper limit, Sample time.
- Nota: cuenta ascendente y vuelve a 0 tras el límite.

### Digital Clock
- in: 0 | out: 1
- Parámetros: Sample time.
- Nota: salida del tiempo de simulación a intervalo de muestreo.

### Enumerated Constant
- in: 0 | out: 1
- Parámetros: Output data type, Value.
- Nota: constante enumerada.

### From File
- in: 0 | out: 1
- Parámetros: File name, Extrapolation before first data point, Interpolation within time range, Extrapolation after last data point, Sample time.
- Nota: carga datos de archivo MAT.

### From Spreadsheet
- in: 0 | out: 1
- Parámetros: File name, Sheet name/number, Range, Output data type, Sample time.
- Nota: lee datos de hoja de cálculo.

### From Workspace
- in: 0 | out: 1
- Parámetros: Data, Output data type, Sample time, Interpolate data, Enable zero-crossing detection.
- Nota: carga datos del workspace.

### Ground (ya en Fase 1)
- in: 0 | out: 1

### In Bus Element
- in: 0 | out: 1
- Parámetros: Element (selector de elemento del bus de entrada).
- Nota: selecciona entrada de puerto externo.

### Inport (ya en Fase 1)
- in: 0 | out: 1

### Playback
- in: 0 | out: 1
- Parámetros: Data source (workspace/file/Simulation Data Inspector), Sample time.
- Nota: carga datos (R2022b+).

### Pulse Generator
- in: 0 | out: 1
- Parámetros: Pulse type (Time-based/Sample-based), Time (use simulation time / external), Amplitude, Period, Pulse width, Phase delay, Sample time.
- Nota: pulsos cuadrados a intervalos regulares.

### Ramp
- in: 0 | out: 1
- Parámetros: Slope, Start time, Initial output, Sample time.
- Nota: señal creciente/decreciente constante.

### Random Number
- in: 0 | out: 1
- Parámetros: Mean, Variance, Initial seed, Sample time.
- Nota: números aleatorios distribución normal.

### Repeating Sequence
- in: 0 | out: 1
- Parámetros: Time values, Output values, Sample time.
- Nota: señal periódica de forma arbitraria.

### Repeating Sequence Interpolated
- in: 0 | out: 1
- Parámetros: Time values, Output values, Look-up method, Sample time.
- Nota: secuencia discreta repetida interpolando.

### Repeating Sequence Stair
- in: 0 | out: 1
- Parámetros: Time values, Output values, Sample time.
- Nota: secuencia discreta en escalera repetida.

### Signal Editor
- in: 0 | out: 1
- Parámetros: (interfaz para crear/editar/switch scenarios).
- Nota: crea y edita señales interactivamente.

### Signal Generator
- in: 0 | out: 1
- Parámetros: Wave form (sine/square/sawtooth/random), Amplitude, Frequency, Units, Samples per period.
- Nota: varios waveforms.

### Sine Wave
- in: 0 | out: 1
- Parámetros: Sine type (Time-based/Sample-based), Time (use simulation time / external), Amplitude, Bias, Frequency, Phase, Samples per period, Number of offset samples, Sample time.
- Nota: usa el tiempo de simulación como fuente de tiempo.

### Step
- in: 0 | out: 1
- Parámetros: Step time, Initial value, Final value, Sample time.
- Nota: función escalón.

### Uniform Random Number
- in: 0 | out: 1
- Parámetros: Minimum, Maximum, Initial seed, Sample time.
- Nota: números aleatorios distribución uniforme.

### Waveform Generator
- in: 0 | out: 1
- Parámetros: Output data type, Amplitude, Frequency, Output signal (Sine/Square/Sawtooth/Custom), Expression.
- Nota: waveforms usando notaciones de señal.

---

## Tabla resumen (Fase 2)

| Bloque | in | out | Categoría Simulink |
|---|---|---|---|
| Band-Limited White Noise | 0 | 1 | Sources |
| Chirp Signal | 0 | 1 | Sources |
| Clock | 0 | 1 | Sources |
| Constant | 0 | 1 | Sources / Commonly Used |
| Counter Free-Running | 0 | 1 | Sources |
| Counter Limited | 0 | 1 | Sources |
| Digital Clock | 0 | 1 | Sources |
| Enumerated Constant | 0 | 1 | Sources |
| From File | 0 | 1 | Sources |
| From Spreadsheet | 0 | 1 | Sources |
| From Workspace | 0 | 1 | Sources |
| Ground | 0 | 1 | Sources / Commonly Used |
| In Bus Element | 0 | 1 | Sources / Signal Routing |
| Inport | 0 | 1 | Sources / Ports and Subsystems |
| Playback | 0 | 1 | Sources |
| Pulse Generator | 0 | 1 | Sources |
| Ramp | 0 | 1 | Sources |
| Random Number | 0 | 1 | Sources |
| Repeating Sequence | 0 | 1 | Sources |
| Repeating Sequence Interpolated | 0 | 1 | Sources |
| Repeating Sequence Stair | 0 | 1 | Sources |
| Signal Editor | 0 | 1 | Sources |
| Signal Generator | 0 | 1 | Sources |
| Sine Wave | 0 | 1 | Sources |
| Step | 0 | 1 | Sources |
| Uniform Random Number | 0 | 1 | Sources |
| Waveform Generator | 0 | 1 | Sources |

---

## Notas para implementación futura

- Todos los bloques de Sources tienen **0 entradas y 1 salida** (son generadores).
- Los bloques de carga de datos (From File/Workspace/Spreadsheet/Playback) requieren acceso a archivos del sistema o workspace de MATLAB — en el GUI se mapearían a archivos CSV/JSON del sistema de archivos.
- Repeating Sequence requiere arrays de tiempo/valores — similar a FuenteTabla del GUI.
- Signal Editor es una GUI interactiva — no aplicable directamente; se podría mapear a un editor de escenarios.

## Referencias

- Sources: https://www.mathworks.com/help/simulink/sources.html
- Constant: https://www.mathworks.com/help/simulink/slref/constant.html
- Sine Wave: https://www.mathworks.com/help/simulink/slref/sinewave.html
- Step: https://www.mathworks.com/help/simulink/slref/step.html
- Pulse Generator: https://www.mathworks.com/help/simulink/slref/pulsegenerator.html
- Ramp: https://www.mathworks.com/help/simulink/slref/ramp.html
- From Workspace: https://www.mathworks.com/help/simulink/slref/fromworkspace.html
- From File: https://www.mathworks.com/help/simulink/slref/fromfile.html
- Chirp Signal: https://www.mathworks.com/help/simulink/slref/chirpsignal.html
- Signal Generator: https://www.mathworks.com/help/simulink/slref/signalgnerator.html
- Waveform Generator: https://www.mathworks.com/help/simulink/slref/waveformgenerator.html
- Random Number: https://www.mathworks.com/help/simulink/slref/randomnumber.html
- Uniform Random Number: https://www.mathworks.com/help/simulink/slref/uniformrandomnumber.html
- Repeating Sequence: https://www.mathworks.com/help/simulink/slref/repeatingsequence.html
- Clock: https://www.mathworks.com/help/simulink/slref/clock.html
- Digital Clock: https://www.mathworks.com/help/simulink/slref/digitalclock.html
- Counter Free-Running: https://www.mathworks.com/help/simulink/slref/counterfreerunning.html
- Counter Limited: https://www.mathworks.com/help/simulink/slref/counterlimited.html
- Enumerated Constant: https://www.mathworks.com/help/simulink/slref/enumeratedconstant.html
- Signal Editor: https://www.mathworks.com/help/simulink/slref/signaleditor.html
- Playback: https://www.mathworks.com/help/simulink/slref/playback.html
- From Spreadsheet: https://www.mathworks.com/help/simulink/slref/fromspreadsheet.html
- Band-Limited White Noise: https://www.mathworks.com/help/simulink/slref/bandlimitedwhitenoise.html
- In Bus Element: https://www.mathworks.com/help/simulink/slref/inbuselement.html
