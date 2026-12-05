# Mapeo Simulink → bloques_crysi

Este documento mapea cada bloque de Simulink (documentado en `docs/phase*.md`) a su implementación en `bloques_crysi` (en `src/bloques_crysi/bloques.py`).

## Leyenda
- ✅ **Implementado** — Existe en `bloques.py` con opcode y backend
- 🔄 **Parcial** — Existe pero faltan parámetros/funcionalidades
- ❌ **Falta** — No implementado aún
- 📝 **En docs** — Documentado en `simulink_block_reference.md`

---

## 1. Fuentes (Sources)

| Bloque Simulink | Bloque bloques_crysi | Estado | Opcode | Parámetros clave |
|---|---|---|---|---|
| Constant | `FuenteConstante` | ✅ | `OP_SRC_CONST` | `valor` |
| Step | `FuenteEscalon` | ✅ | `OP_SRC_STEP` | `valor_final`, `t_paso`, `valor_inicial` |
| Ramp | `FuenteRampa` | ✅ | `OP_SRC_RAMP` | `pendiente`, `t_inicio`, `offset` |
| Sine Wave | `FuenteSeno` | ✅ | `OP_SRC_SIN` | `amplitud`, `frecuencia`, `fase`, `offset` |
| Pulse Generator | `PulsoRectangular` | ✅ | `OP_PULSO_RECT` | `amplitud`, `periodo`, `duty`, `fase`, `offset` |
| Sine Wave (Sources) | `FuenteSeno` | ✅ | `OP_SRC_SIN` | (mismo) |
| Signal Generator | — | ❌ | — | `Wave form`, `Amplitude`, `Frequency` |
| Waveform Generator | — | ❌ | — | `Output signal`, `Expression` |
| Chirp Signal | — | ❌ | — | `Initial frequency`, `Target time`, `Final frequency` |
| Band-Limited White Noise | — | ❌ | — | `Noise power`, `Seed` |
| Random Number | — | ❌ | — | `Mean`, `Variance`, `Seed` |
| Uniform Random Number | — | ❌ | — | `Minimum`, `Maximum`, `Seed` |
| Clock | — | ❌ | — | `Decimation` |
| Digital Clock | — | ❌ | — | `Sample time` |
| Counter Free-Running | — | ❌ | — | `Number of bits` |
| Counter Limited | — | ❌ | — | `Upper limit` |
| From File | `FuenteCSV` | ✅ | `OP_SRC_CSV` | `archivo`, `columna_t`, `columna_y` |
| From Workspace | `FuenteTabla` | ✅ | `OP_SRC_TABLE` | `puntos` (lista), `interpolar` |
| From Spreadsheet | — | ❌ | — | `File name`, `Sheet`, `Range` |
| Playback | — | ❌ | — | `Data source` |
| Signal Editor | — | ❌ | — | (GUI interactivo) |
| Repeating Sequence | — | ❌ | — | `Time values`, `Output values` |
| Repeating Sequence Interpolated | — | ❌ | — | `Time values`, `Output values` |
| Repeating Sequence Stair | — | ❌ | — | `Time values`, `Output values` |
| Ground | — | ❌ | — | (constante 0) |
| Enumerated Constant | — | ❌ | — | `Output data type`, `Value` |
| Inport | — | ❌ | — | `Port number` |
| In Bus Element | — | ❌ | — | `Element` |

### Fuentes Trifásicas / Simscape
| Bloque Simulink/Simscape | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Voltage Source (Three-Phase) | `FuenteTrifasica` | ✅ | `OP_SRC_TRIF` |
| Three-Phase Programmable Voltage Source | — | ❌ | — |
| Controlled Voltage Source | — | ❌ | — |
| Battery (Simscape) | `BateriaECM` | ✅ | `OP_BATERIA_ECM` |
| PV Array | `PanelSolar` | 🔄 | `OP_PANEL_SOLAR` |

---

## 2. Operaciones Matemáticas (Math Operations)

| Bloque Simulink | Bloque bloques_crysi | Estado | Opcode | Parámetros clave |
|---|---|---|---|---|
| Gain | `Ganancia` | ✅ | `OP_GAIN` | `valor` |
| Sum | `Suma` | ✅ | `OP_SUM` | `signos` (lista) |
| Product | `Multiplicador` | ✅ | `OP_MULTIPLICADOR` | (ninguno) |
| Divide | — | ❌ | — | (usar Product + Gain -1) |
| Abs | — | ❌ | — | |
| Bias | — | ❌ | — | `Bias` |
| Math Function | — | ❌ | — | `Function` (exp, log, sqrt, pow, etc.) |
| Trigonometric Function | — | ❌ | — | `Function` (sin, cos, tan, atan2, etc.) |
| Rounding Function | — | ❌ | — | `Function` (floor, ceil, round, fix) |
| Sign | — | ❌ | — | |
| Sqrt | — | ❌ | — | `Function` (sqrt, signedSqrt, reciprocalSqrt) |
| MinMax | — | ❌ | — | `Function` (min/max), `n_entradas` |
| MinMax Running Resettable | — | ❌ | — | `Function`, `Initial value` |
| Polynomial | — | ❌ | — | `Polynomial coefficients` |
| Dot Product | — | ❌ | — | |
| Matrix Multiply | — | ❌ | — | `Multiplication` (Matrix/Element-wise) |
| Cross Product | — | ❌ | — | |
| Hermitian Transpose | — | ❌ | — | |
| Transpose | — | ❌ | — | |
| Matrix Concatenate | — | ❌ | — | `Mode`, `Concatenate dimension` |
| Vector Concatenate | `Multiplexor` | 🔄 | `OP_MUX` | `n_canales` |
| Matrix Sum | — | ❌ | — | `Sum over`, `Dimension` |
| Reshape | — | ❌ | — | `Output dimensions` |
| Squeeze | — | ❌ | — | |
| Permute Dimensions | — | ❌ | — | `Order` |
| Product of Elements | — | ❌ | — | |
| Weighted Sample Time Math | — | ❌ | — | `Operation`, `Weight value` |

### Discontinuities
| Bloque Simulink | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Saturation | `Saturar` | ✅ | `OP_SATURAR` |
| Saturation Dynamic | `SaturarVectorial` | 🔄 | `OP_SAT_VECTORIAL` |
| Relay | `Relay` | ✅ | `OP_RELAY` |
| Dead Zone | — | ❌ | — |
| Dead Zone Dynamic | — | ❌ | — |
| Backlash | — | ❌ | — |
| Coulomb and Viscous Friction | — | ❌ | — |
| Quantizer | — | ❌ | — |
| Rate Limiter | `LimitadorRapidez` | ✅ | `OP_LIM_RAPIDEZ` |
| Rate Limiter Dynamic | — | ❌ | — |
| PWM | — | ❌ | — |
| Variable Pulse Generator | — | ❌ | — |
| Wrap To Zero | — | ❌ | — |
| Hit Crossing | — | ❌ | — |

### Continuous
| Bloque Simulink | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Integrator | `Integrador` | ✅ | `OP_INTEGRADOR` |
| Transfer Fcn | `FuncionTransferencia` | ✅ | `OP_TF` |
| PID Controller | `PID` | ✅ | `OP_PID` |
| PID Controller (2DOF) | — | ❌ | — |
| State-Space | — | ❌ | — |
| Descriptor State-Space | — | ❌ | — |
| Zero-Pole | — | ❌ | — |
| Transport Delay | — | ❌ | — |
| Variable Time Delay | — | ❌ | — |
| Variable Transport Delay | — | ❌ | — |
| Derivative | — | ❌ | — |
| Second-Order Integrator | — | ❌ | — |
| First Order Hold | — | ❌ | — |

### Discrete
| Bloque Simulink | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Unit Delay | — | ❌ | — |
| Delay | — | ❌ | — |
| Tapped Delay | — | ❌ | — |
| Resettable Delay | — | ❌ | — |
| Variable Integer Delay | — | ❌ | — |
| Discrete-Time Integrator | — | ❌ | — |
| Discrete Transfer Fcn | — | ❌ | — |
| Discrete Filter | — | ❌ | — |
| Discrete FIR Filter | — | ❌ | — |
| Discrete PID Controller | `PID` | 🔄 | `OP_PID` (con Ts) |
| Discrete State-Space | — | ❌ | — |
| Discrete Zero-Pole | — | ❌ | — |
| Difference | — | ❌ | — |
| Discrete Derivative | — | ❌ | — |
| Memory | — | ❌ | — |
| Zero-Order Hold | — | ❌ | — |
| First Order Hold | — | ❌ | — |
| Transfer Fcn First Order | — | ❌ | — |
| Transfer Fcn Lead or Lag | — | ❌ | — |
| Transfer Fcn Real Zero | — | ❌ | — |
| Propagation Delay | — | ❌ | — |

---

## 3. Transformadas de Referencia

| Bloque Simulink/Simscape | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Clarke (abc→αβ) | `Clarke` | ✅ | `OP_CLARKE` |
| InvClarke (αβ→abc) | `InvClarke` | ✅ | `OP_INV_CLARKE` |
| Park (αβ→dq) | `Park` | ✅ | `OP_PARK` |
| InvPark (dq→αβ) | `InvPark` | ✅ | `OP_INV_PARK` |
| Transformada QD (compuesta) | `TransformadaQD` | ✅ | `OP_QD` |
| PLL (Three-Phase) | `PLLTrifasico` | ✅ | `OP_PLL` |

---

## 4. Máquinas Eléctricas (Simscape Electrical)

| Bloque Simscape | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Permanent Magnet Synchronous Machine | `MaquinaImanesPermanentes` | ✅ | `OP_MAQ_PMAC` |
| Induction Machine | `MaquinaInduccion` | ✅ | `OP_MAQ_INDUCCION` |
| Synchronous Machine | `MaquinaSincrona` | ✅ | `OP_MAQ_SINCRONA` |
| DC Machine | `MaquinaCorrienteContinua` | ✅ | `OP_MAQ_CC` |
| DC Machine (Permanent Magnet) | `MaquinaDCImanesPermanentes` | ✅ | `OP_MAQ_DC_PM` |
| Inertia (eje mecánico) | `EjeMecanico` | ✅ | `OP_EJE_MECANICO` |

---

## 5. Electrónica de Potencia

| Bloque Simscape | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Buck Converter (Average) | `ConvertidorBuck` | ✅ | `OP_POT_BUCK` |
| Boost Converter (Average) | `ConvertidorBoost` | ✅ | `OP_POT_BOOST` |
| Buck-Boost Converter (Average) | `ConvertidorBuckBoost` | ✅ | `OP_POT_BUCKBOOST` |
| Three-Phase Bridge Rectifier | `RectificadorTrifasico` | ✅ | `OP_POT_RECT_3F` |
| Three-Phase Inverter (Average) | `InversorTrifasico` | ✅ | `OP_POT_INV_3F` |
| Single-Phase Inverter (Average) | `InversorMonofasico` | ✅ | `OP_POT_INV_1F` |
| Universal Bridge | `PuenteInversorTrifasico` | ✅ | `OP_PUENTE_INV_3F` |
| PWM Generator (2-Level) | `PWM1F`, `SPWM`, `SVPWM` | ✅ | `OP_PWM_1F`, `OP_PWM_SPWM`, `OP_PWM_SVPWM` |
| RLC (Three-Phase) | `CargaRLTrifasica` | ✅ | `OP_CARGA_RL_3F` |
| Three-Phase Dynamic Load | `CargaPQTrifasica` | ✅ | `OP_CARGA_PQ_3F` |
| Three-Phase Transformer | `Transformador` | ✅ | `OP_TRANSFORMADOR` |
| Resistor | `Resistencia` | ✅ | `OP_RESISTENCIA` |
| Inductor | `Inductor` | ✅ | `OP_INDUCTOR` |
| Capacitor | `Capacitor` | ✅ | `OP_CAPACITOR` |
| Battery (Generic) | `BateriaECM` | ✅ | `OP_BATERIA_ECM` |
| Battery (Equivalent Circuit) | `BateriaECM` | ✅ | `OP_BATERIA_ECM` |
| PV Array | `PanelSolar` | 🔄 | `OP_PANEL_SOLAR` |
| InterruptorIdeal | `InterruptorIdeal` | ✅ | `OP_INTERRUPTOR` |
| DiodoIdeal | `DiodoIdeal` | ✅ | `OP_DIODO` |

---

## 6. Medición (Measurements)

| Bloque Simulink/Simscape | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Scope | `Scope` | ✅ | (clase Scope) |
| Display | `Display` | ✅ | `OP_GAIN` (display) |
| To Workspace | — | ❌ | — |
| To File | — | ❌ | — |
| Outport | — | ❌ | — |
| Terminator | — | ❌ | — |
| Stop Simulation | — | ❌ | — |
| Record | — | ❌ | — |
| Power Measurement (Three-Phase) | `MedidorPotencia` | ✅ | `OP_MEDIDOR_POTENCIA` |
| Power Sensor | `MedidorPotencia` | 🔄 | `OP_MEDIDOR_POTENCIA` |
| RMS Measurement | — | ❌ | — |
| Voltage Sensor / Current Sensor | — | ❌ | — |
| Sinusoidal Measurement (PLL) | `PLLTrifasico` | ✅ | `OP_PLL` |

---

## 7. Lógica y Control

| Bloque Simulink | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Logical Operator | `Logico` | ✅ | `OP_LOGICO` |
| Relational Operator | `Relacional` | ✅ | `OP_RELACIONAL` |
| Bitwise Operator | — | ❌ | — |
| Bit Clear | — | ❌ | — |
| Bit Set | — | ❌ | — |
| Bit to Integer Converter | — | ❌ | — |
| Integer to Bit Converter | — | ❌ | — |
| Extract Bits | — | ❌ | — |
| Shift Arithmetic | — | ❌ | — |
| Combinatorial Logic | — | ❌ | — |
| Compare To Constant | — | ❌ | — |
| Compare To Zero | — | ❌ | — |
| Detect Change | — | ❌ | — |
| Detect Decrease | — | ❌ | — |
| Detect Fall Negative | — | ❌ | — |
| Detect Fall Nonpositive | — | ❌ | — |
| Detect Increase | — | ❌ | — |
| Detect Rise Nonnegative | — | ❌ | — |
| Detect Rise Positive | — | ❌ | — |
| Interval Test | — | ❌ | — |
| Interval Test Dynamic | — | ❌ | — |
| Stateflow / Mealy/Moore | `MaquinaEstados` | ✅ | `OP_MAQ_ESTADOS` |

---

## 8. Signal Routing

| Bloque Simulink | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Mux | `Multiplexor` | ✅ | `OP_MUX` |
| Demux | `Demultiplexor` | ✅ | `OP_DEMUX` |
| Switch | — | ❌ | — |
| Multiport Switch | — | ❌ | — |
| Merge | — | ❌ | — |
| Selector | — | ❌ | — |
| Index Vector | — | ❌ | — |
| Manual Switch | — | ❌ | — |
| Goto | — | ❌ | — |
| From | — | ❌ | — |
| Goto Tag Visibility | — | ❌ | — |
| Bus Creator | — | ❌ | — |
| Bus Selector | — | ❌ | — |
| Bus Assignment | — | ❌ | — |
| Data Store Memory | — | ❌ | — |
| Data Store Read | — | ❌ | — |
| Data Store Write | — | ❌ | — |
| State Reader | — | ❌ | — |
| State Writer | — | ❌ | — |
| Parameter Writer | — | ❌ | — |
| Vector Concatenate | `Multiplexor` | 🔄 | `OP_MUX` |
| Matrix Concatenate | — | ❌ | — |
| Variant Source/Sink | — | ❌ | — |

---

## 9. Lookup Tables

| Bloque Simulink | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| 1-D Lookup Table | `Tabla1D` | ✅ | `OP_LUT1D` |
| 2-D Lookup Table | `Tabla2D` | ✅ | `OP_LUT2D` |
| n-D Lookup Table | `Tabla3D` | ✅ | `OP_LUT3D` |
| Direct Lookup Table (n-D) | — | ❌ | — |
| Interpolation Using Prelookup | — | ❌ | — |
| Lookup Table Dynamic | — | ❌ | — |
| Prelookup | — | ❌ | — |
| Sine (Lookup) | — | ❌ | — |

---

## 10. Térmica / Mecánica

| Bloque | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Thermal Mass | `MasaTermica` | ✅ | `OP_MASA_TERMICA` |
| Thermal Resistance | `ResistenciaTermica` | ✅ | `OP_RES_TERMICA` |
| Gear | `Engranaje` | ✅ | `OP_ENGRANAJE` |
| Flexible Shaft | `EjeFlexible` | ✅ | `OP_EJE_FLEXIBLE` |
| Clutch | `Embrague` | ✅ | `OP_EMBRAGUE` |
| Vehicle (longitudinal) | `Vehiculo` | ✅ | `OP_VEHICULO` |

---

## 11. Protecciones (Relés IEEE/ANSI)

| Bloque | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Rele 50 (Instantáneo) | `Rele50` | ✅ | `OP_RELE_50` |
| Rele 51 (Tiempo inverso) | `Rele51` | ✅ | `OP_RELE_51` |
| Rele 67 (Direccional) | `Rele67` | ✅ | `OP_RELE_67` |
| Rele 46 (Desbalance) | `Rele46` | ✅ | `OP_RELE_46` |
| Rele 49 (Térmico) | `Rele49` | ✅ | `OP_RELE_49` |
| Rele 27 (Subtensión) | `Rele27` | ✅ | `OP_RELE_27` |
| Rele 59 (Sobretensión) | `Rele59` | ✅ | `OP_RELE_59` |
| Rele 81 (Frecuencia) | `Rele81` | ✅ | `OP_RELE_81` |
| Rele 24 (Volts/Hz) | `Rele24` | ✅ | `OP_RELE_24` |
| Rele 87 (Diferencial) | `Rele87` | ✅ | `OP_RELE_87` |
| Rele 21 (Distancia) | `Rele21` | ✅ | `OP_RELE_21` |
| Rele 52 (Disyuntor) | `Disyuntor52` | ✅ | `OP_DISYUNTOR_52` |
| Rele 86 (Bloqueo) | `Rele86` | ✅ | `OP_RELE_86` |
| Rele 79 (Reconectador) | `Rele79` | ✅ | `OP_RELE_79` |
| Rele 25 (Sincrocheck) | `Rele25` | ✅ | `OP_RELE_25` |
| Rele 62 (Tiempo) | `Rele62` | ✅ | `OP_RELE_62` |
| Rele 63 (Presión) | `Rele63` | ✅ | `OP_RELE_63` |

---

## 12. Fallas

| Bloque Simulink | Bloque bloques_crysi | Estado | Opcode |
|---|---|---|---|
| Fault Injection (custom) | `FalloProgramado` | ✅ | `OP_FALLO_PROG` |
| Fault Injection (evento) | `FalloEvento` | ✅ | `OP_FALLO_EVENTO` |

---

## 13. User-Defined Functions

| Bloque Simulink | Bloque bloques_crysi | Estado |
|---|---|---|
| MATLAB Function | — | ❌ |
| C Function | — | ❌ |
| S-Function | — | ❌ |
| Simulink Function | — | ❌ |
| Interpreted MATLAB Function | — | ❌ |
| C Caller | — | ❌ |
| Level-2 MATLAB S-Function | — | ❌ |

---

## 14. Signal Attributes

| Bloque Simulink | Bloque bloques_crysi | Estado |
|---|---|---|
| Data Type Conversion | — | ❌ |
| Data Type Conversion Inherited | — | ❌ |
| Data Type Duplicate | — | ❌ |
| Data Type Propagation | — | ❌ |
| Data Type Scaling Strip | — | ❌ |
| Rate Transition | — | ❌ |
| Signal Conversion | — | ❌ |
| Signal Specification | — | ❌ |
| Unit Conversion | — | ❌ |
| Width | — | ❌ |
| Probe | — | ❌ |
| Weighted Sample Time | — | ❌ |

---

## 15. Matrix Operations (adicionales)

| Bloque Simulink | Bloque bloques_crysi | Estado |
|---|---|---|
| Transpose | — | ❌ |
| Matrix Multiply | — | ❌ |
| Cross Product | — | ❌ |
| Hermitian Transpose | — | ❌ |
| Identity Matrix | — | ❌ |
| Matrix Sum | — | ❌ |

---

## 16. Messages & Events

| Bloque Simulink | Bloque bloques_crysi | Estado |
|---|---|---|
| Send | — | ❌ |
| Receive | — | ❌ |
| Queue | — | ❌ |
| Message Triggered Subsystem | — | ❌ |
| Event-Based Subsystem | — | ❌ |

---

## 17. Model Verification

| Bloque Simulink | Bloque bloques_crysi | Estado |
|---|---|---|
| Assertion | — | ❌ |
| Check Static Range | — | ❌ |
| Check Dynamic Range | — | ❌ |
| Check Discrete Gradient | — | ❌ |
| Check Input Resolution | — | ❌ |
| Check Static Gap | — | ❌ |
| Check Dynamic Gap | — | ❌ |
| Check Static Lower/Upper Bound | — | ❌ |
| Check Dynamic Lower/Upper Bound | — | ❌ |

---

## 18. Model-Wide Utilities

| Bloque Simulink | Bloque bloques_crysi | Estado |
|---|---|---|
| Model Info | — | ❌ |
| DocBlock | — | ❌ |
| Block Support Table | — | ❌ |

---

## 19. DateTime

| Bloque Simulink | Bloque bloques_crysi | Estado |
|---|---|---|
| DateTime Clock | — | ❌ |
| DateTime Data Type Converter | — | ❌ |

---

## 20. String

| Bloque Simulink | Bloque bloques_crysi | Estado |
|---|---|---|
| String Constant | — | ❌ |
| String to ASCII | — | ❌ |
| ASCII to String | — | ❌ |
| Compose String | — | ❌ |
| Scan String | — | ❌ |
| String Compare | — | ❌ |
| String Concatenate | — | ❌ |
| String Find | — | ❌ |
| String Length | — | ❌ |
| String to Double/Single/Enum | — | ❌ |
| Substring | — | ❌ |
| To String | — | ❌ |

---

## 21. Dashboard

| Bloque Simulink | Bloque bloques_crysi | Estado |
|---|---|---|
| Knob / Slider / Gauge / Lamp / Display / Button | — | ❌ |

---

## 22. Customizable Blocks

| Bloque Simulink | Bloque bloques_crysi | Estado |
|---|---|---|
| Callback Button / Circular Gauge | — | ❌ |

---

## 23. Additional Math and Discrete

| Bloque Simulink | Bloque bloques_crysi | Estado |
|---|---|---|
| Increment Stored Integer | — | ❌ |
| Decrement Stored Integer | — | ❌ |
| Transfer Fcn Direct Form II | — | ❌ |
| Transfer Fcn Direct Form II Transpose | — | ❌ |

---

## Resumen de Cobertura

| Categoría | Total Simulink | Implementados | Parciales | Faltantes | % Cobertura |
|---|---|---|---|---|---|
| Sources | 26 | 6 | 1 | 19 | 27% |
| Math Operations | 35 | 8 | 2 | 25 | 29% |
| Continuous | 13 | 3 | 0 | 10 | 23% |
| Discrete | 24 | 1 | 1 | 22 | 8% |
| Discontinuities | 14 | 3 | 1 | 10 | 29% |
| Logic & Bit Ops | 24 | 2 | 0 | 22 | 8% |
| Lookup Tables | 8 | 3 | 0 | 5 | 38% |
| Signal Routing | 24 | 2 | 1 | 21 | 13% |
| Sinks | 9 | 2 | 0 | 7 | 22% |
| Simscape Electrical | 35 | 18 | 2 | 15 | 57% |
| Transformadas | 5 | 5 | 0 | 0 | 100% |
| Máquinas | 5 | 5 | 0 | 0 | 100% |
| Protecciones | 17 | 17 | 0 | 0 | 100% |
| Térmica/Mecánica | 6 | 6 | 0 | 0 | 100% |
| Fallas | 2 | 2 | 0 | 0 | 100% |
| **TOTAL** | **247** | **83** | **8** | **156** | **37%** |

---

## Próximos Pasos Prioritarios

### Alta Prioridad (bloques fundamentales)
1. **Unit Delay / Delay / Memory** — Base para sistemas discretos
2. **Zero-Order Hold / Rate Transition** — Conversión contínuo-discreto
3. **State-Space / Discrete State-Space** — Modelado de sistemas lineales
4. **Switch / Multiport Switch / Merge** — Routing condicional
5. **Derivative / Discrete Derivative** — Diferenciación
6. **To Workspace / To File** — Exportación de datos

### Media Prioridad
7. **Logic bits (Bitwise, Compare, Detect)** — Lógica avanzada
8. **Lookup Table Dynamic / Prelookup / Direct Lookup** — Tablas avanzadas
9. **Bus Creator / Selector / Assignment** — Buses compuestos
10. **Goto / From** — Conexiones virtuales
11. **Math Function / Trigonometric / Rounding** — Funciones matemáticas
12. **MinMax / Polynomial / Dot Product / Cross Product** — Operaciones vectoriales
13. **Matrix Operations (Transpose, Multiply, etc.)** — Álgebra lineal

### Baja Prioridad
14. **User-Defined Functions (MATLAB Function, S-Function)** — Extensibilidad
15. **Signal Attributes (Data Type Conversion, Rate Transition, etc.)** — Tipos
16. **Model Verification (Assertion, Check Range, etc.)** — Validación
17. **String / DateTime / Dashboard** — UI/UX
18. **Messages & Events** — Modelo de eventos

---

## Notas de Implementación

### Convenciones de bloques_crysi
- Todos los bloques heredan de `Bloque(nombre, Ts=0.0)`
- Atributos clave: `op` (opcode), `n_in`, `n_out`, `n_state`, `param`, `estados_iniciales`
- Puertos: `entrada` (tipo `Puerto`), `salida` (tipo `Puerto`)
- Para bloques con múltiples puertos de entrada/salida: usar `entradas[]`, `salidas[]` o `Puerto` con `offset`/`n`

### Agregar nuevo bloque
1. Definir opcode en `opcodes.py`
2. Agregar clase en `bloques.py` heredando de `Bloque`
3. Implementar en `backend_numpy.py` en `_eval_estatico` o `_eval_dinamico`
4. Implementar en C en `core/block_core.c` (opcional, para paridad)
5. Añadir tests en `tests/`

### Backend NumPy
- Bloques estáticos → `_eval_estatico` (Gauss-Seidel con relajación)
- Bloques dinámicos → `_eval_dinamico` (integración RK4/Euler)
- Acceso a señales: `ctx.sig[b.in_idx[i]]`, `ctx.sig[b.out_idx[i]]`
- Estados: `ctx.est[idx_bloque][i]`

### Paridad C-NumPy
- Objetivo: `rtol=1e-8`, `atol=1e-9`
- Tests: `pytest tests/ -k "not red" -v` (259 tests núcleo)