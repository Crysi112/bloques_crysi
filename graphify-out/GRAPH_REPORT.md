# Graph Report - bloques_crysi  (2026-11-29)

## Corpus Check
- 186 files · ~29,613,648 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 9 file(s) not represented in the graph (top: (none) 3, .csv 2, .bat 1)

## Summary
- 3935 nodes · 8005 edges · 162 communities (132 shown, 30 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 617 edges (avg confidence: 0.93)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `0a0768d0`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- PyOpCode
- OpCode
- bloques_crysi/__init__.py
- Puerto
- BlockType
- main.rs
- numpy
- Sensor
- correr_c_y_numpy
- backend_numpy.py
- bloques_crysi/red/__init__.py
- ModeloC
- Maquina
- Nodo
- test_potencia.py
- Modelo
- A. Signal Routing
- Modelo
- Bloque
- B. Discrete
- block_core.c
- App
- lib.rs
- test_algebraico.py
- BackendRed
- test_saturacion.py
- pytest
- 13_ver_vivo.py
- Pos2
- ErrorFlujoPotencia
- Bloques de la librería Sources
- BackendPandapower
- potencia.py
- BackendOpenDSS
- B. Math Operations (bloques adicionales)
- modelo.py
- Estudio de Protección — Motor WEG W22 7.5 HP (Trifásico)
- test_maquinas.py
- analisis_pwm_ir2110.py
- 14_curva_fina_live.py
- RedOpenDSS
- 11_carga_generador.py
- Estudio de Coordinación de Protecciones — IEEE 13 Node Test Feeder
- MNABlock
- Design Doc: Protecciones Backend C (6 ops)
- analisis_pwm_ir2110_2ch.py
- A. Commonly Used Blocks
- Mapeo Simulink → bloques_crysi
- Design Doc: Protecciones Backend C — 12 Ops (Enfoque B)
- test_baterias.py
- B. Logic and Bit Operations
- BackendRedMock
- resolver_registro
- Resultado
- Logico
- SesionHIL
- 17_test_pwm.py
- TestCoSimuladorRed
- subsistemas.py
- 09_caracterizacion_generador.py
- solver.rs
- IconKind
- SimError
- BlockCategory
- SistemaUnidades
- .new
- hil_vm.rs
- test_control.py
- pathlib
- time
- MaquinaInduccion
- test_solar.py
- A. Discontinuities
- H. String
- Fundamentos Teóricos y Modelado Matemático en bloques_crysi
- serial_win.h
- Modelo
- matplotlib_pyplot
- test_puente.py
- m_sim_iniciar
- test_termico.py
- Fase 7 — User-Defined Functions + Librerías restantes (Simulink)
- B. Signal Attributes
- 2. Operaciones (Math Operations)
- protecciones.py
- test_sensores.py
- C. Matrix Operations
- 5. Potencia (Simscape Electrical)
- Estudio de Protecciones Complementarias (Voltaje, Frecuencia, Distancia y Térmicas)
- DragState
- TensionBus
- f_clarke
- main.c
- TestSetParam
- test_eventos.py
- E. Model Verification
- Referencia de bloques: Simulink / Simscape Electrical
- crysi-gui — Editor de diagramas de bloques (Rust)
- MotorHardwareCH32
- FalloEvento
- FuncionTransferencia
- bloques_crysi_core
- bloques.py
- C. Lookup Tables
- A. User-Defined Functions
- 1. Fuentes (Sources)
- L. Matrix Operations (adicionales no en Fase 1)
- maq_pmac_out
- A. Sources (Fuentes)
- B. Measurements (Medidores)
- 4. Máquinas eléctricas (Simscape Electrical)
- puertos.py
- test_mna.py
- D. Converters & Power Electronics
- C. Machines (Máquinas)
- D. Messages & Events
- 7. Lógica y control
- 8. Térmica / mecánica
- scope.py
- os
- test_sensor3v.py
- Fase 1 — Commonly Used Blocks + Math Operations (Simulink)
- Fase 4 — Discontinuities + Logic and Bit Operations + Lookup Tables (Simulink)
- F. Connectors & References
- M. Additional (no cubierto)
- F. Model-Wide Utilities
- K. Additional Math and Discrete
- 3. Transformadas
- _core.py
- MaquinaCorrienteContinua
- test_entorno.py
- Fase 6 — Simscape Electrical (Simscape / Electrical)
- E. Passive & Passive Assemblies
- G. Sensors & Transducers
- H. Control
- I. Utilities
- 10. Otros
- graphify
- MaquinaDCImanesPermanentes
- AGENTS.md
- i32
- HilEvent
- bloques_crysi
- bloques_crysi_core
- crysi-gui
- 1. Análisis Numérico y Resolución Temporal
- Uuid
- Scope
- 3.1 Máquina Síncrona de Imanes Permanentes (PMSM/PMAC)
- 4. Electrónica de Potencia y Convertidores Estáticos
- Tabla2D
- Display
- 5. Ingeniería de Vehículos Eléctricos y Almacenamiento
- ejemplo_pll.py

## God Nodes (most connected - your core abstractions)
1. `OpCode` - 289 edges
2. `PyOpCode` - 287 edges
3. `Bloque` - 266 edges
4. `Puerto` - 246 edges
5. `_create_block_legacy()` - 173 edges
6. `BlockType` - 103 edges
7. `App` - 84 edges
8. `Sensor` - 76 edges
9. `Modelo` - 53 edges
10. `correr_c_y_numpy()` - 47 edges

## Surprising Connections (you probably didn't know these)
- `Backend NumPy` --references--> `_eval_estatico()`  [INFERRED]
  docs/simulink_to_bloques_crysi_mapping.md → src/bloques_crysi/backend_numpy.py
- `6.3 Inicialización (*Bootstrapping*)` --references--> `FuenteTrifasica`  [INFERRED]
  docs/diseno_red.md → src/bloques_crysi/bloques.py
- `4.2 Convertidores DC–DC` --references--> `InterruptorIdeal`  [INFERRED]
  docs/teoria_modelado.md → src/bloques_crysi/bloques.py
- `3.1.1 Ecuaciones en el Referencial Síncrono $dq$` --references--> `Multiplicador`  [INFERRED]
  docs/teoria_modelado.md → src/bloques_crysi/bloques.py
- `5.3 Saturación Vectorial y SVPWM` --references--> `SaturarVectorial`  [INFERRED]
  docs/teoria_modelado.md → src/bloques_crysi/bloques.py

## Import Cycles
- 2-file cycle: `src/bloques_crysi/__init__.py -> src/bloques_crysi/baterias.py -> src/bloques_crysi/__init__.py`
- 2-file cycle: `src/bloques_crysi/__init__.py -> src/bloques_crysi/bloques.py -> src/bloques_crysi/__init__.py`
- 2-file cycle: `src/bloques_crysi/__init__.py -> src/bloques_crysi/codegen.py -> src/bloques_crysi/__init__.py`
- 2-file cycle: `src/bloques_crysi/__init__.py -> src/bloques_crysi/_core.py -> src/bloques_crysi/__init__.py`
- 2-file cycle: `core_rust/src/blocks.rs -> core_rust/src/lib.rs -> core_rust/src/blocks.rs`
- 2-file cycle: `core_rust/src/lib.rs -> core_rust/src/model.rs -> core_rust/src/lib.rs`
- 2-file cycle: `core_rust/src/lib.rs -> core_rust/src/solver.rs -> core_rust/src/lib.rs`
- 2-file cycle: `gui/src/hil_vm.rs -> gui/src/main.rs -> gui/src/hil_vm.rs`
- 3-file cycle: `src/bloques_crysi/__init__.py -> src/bloques_crysi/baterias.py -> src/bloques_crysi/bloques.py -> src/bloques_crysi/__init__.py`
- 3-file cycle: `src/bloques_crysi/__init__.py -> src/bloques_crysi/_core.py -> src/bloques_crysi/bloques.py -> src/bloques_crysi/__init__.py`
- 3-file cycle: `src/bloques_crysi/__init__.py -> src/bloques_crysi/_core.py -> src/bloques_crysi/modelo.py -> src/bloques_crysi/__init__.py`
- 4-file cycle: `src/bloques_crysi/__init__.py -> src/bloques_crysi/_core.py -> src/bloques_crysi/modelo.py -> src/bloques_crysi/_clib.py -> src/bloques_crysi/__init__.py`
- 4-file cycle: `src/bloques_crysi/__init__.py -> src/bloques_crysi/_core.py -> src/bloques_crysi/modelo.py -> src/bloques_crysi/bloques.py -> src/bloques_crysi/__init__.py`

## Communities (162 total, 30 thin omitted)

### Community 0 - "PyOpCode"
Cohesion: 0.01
Nodes (287): PyOpCode, Abs, ASCIIToString, Assertion, Backlash, Bateria, BateriaECM, Bias (+279 more)

### Community 1 - "OpCode"
Cohesion: 0.01
Nodes (286): OpCode, Abs, ASCIIToString, Assertion, Backlash, Bateria, BateriaECM, Bias (+278 more)

### Community 2 - "bloques_crysi/__init__.py"
Cohesion: 0.02
Nodes (116): _create_block_legacy(), ASCIIToString, Assertion, Backlash, BitClear, BitSet, BitToIntegerConverter, Bloque (+108 more)

### Community 3 - "Puerto"
Cohesion: 0.02
Nodes (59): 10. Térmica / Mecánica, BitwiseOperator, BusAssignment, BusCreator, BusSelector, CalculoIdc, CCaller, CFunction (+51 more)

### Community 4 - "BlockType"
Cohesion: 0.02
Nodes (92): BlockType, Abs, Backlash, BatteryECM, BoostConverter, BuckBoostConverter, BuckConverter, BusCreator (+84 more)

### Community 5 - "main.rs"
Cohesion: 0.03
Nodes (52): ACCENT, apply_theme(), BLOCK_BG, BLOCK_BORDER, BLOCK_BORDER_RADIUS, BLOCK_BORDER_WIDTH, BLOCK_HEADER_BG, BLOCK_HEADER_HEIGHT (+44 more)

### Community 6 - "numpy"
Cohesion: 0.05
Nodes (53): _armar(), _corre_3hp(), _rms_i(), _arma_pmsm(), main(), par(), _test_fuentes(), 7. Supuestos Frágiles y Limitaciones Conocidas (+45 more)

### Community 8 - "correr_c_y_numpy"
Cohesion: 0.06
Nodes (37): correr_c_y_numpy(), flat_c(), resolver_registro(), test_lazo_estatico_c_numpy(), test_pid_lazo_c_numpy(), _arma_pmac_cc_acopladas(), test_acoplamiento_mecanico_pmac_cc(), test_acople_eje_c_numpy() (+29 more)

### Community 9 - "backend_numpy.py"
Cohesion: 0.17
Nodes (20): _busqueda_bp(), _clarke(), _Ctx, _diodo_update(), _eval_estatico(), _fuentes(), _inv_clarke(), _inv_park() (+12 more)

### Community 10 - "bloques_crysi/red/__init__.py"
Cohesion: 0.09
Nodes (28): _importar_adaptador_opendss(), _importar_adaptador_pandapower(), _importar_red_opendss(), fase_a_volts_linea(), grados_a_rad(), kv_a_volts(), kva_a_va(), kvar_a_vars() (+20 more)

### Community 11 - "ModeloC"
Cohesion: 0.08
Nodes (51): bateria_deriv(), bateria_ecm_deriv(), bateria_out(), capacitor_deriv(), capacitor_out(), carga_rl_deriv(), carga_rl_out(), eje_flexible_deriv() (+43 more)

### Community 13 - "Nodo"
Cohesion: 0.09
Nodes (24): 1. Fuentes (Sources), 6.2 Formulación e Implementación, main(), test_boost(), test_rc(), test_rectificador(), FuenteEscalon, FuenteSeno (+16 more)

### Community 14 - "test_potencia.py"
Cohesion: 0.08
Nodes (44): InversorMonofasico, _arma_carga_rl(), _arma_dcdc(), _arma_inv(), _arma_inv1f(), _arma_medidor_maquina(), _arma_rect(), _arma_transf_trifasico() (+36 more)

### Community 16 - "A. Signal Routing"
Cohesion: 0.04
Nodes (44): A. Signal Routing, B. Sinks, Bus Assignment, Bus Creator, Bus Selector, Data Store Memory, Data Store Read, Data Store Write (+36 more)

### Community 17 - "Modelo"
Cohesion: 0.10
Nodes (7): BloqueC, compilar(), hil_ws_size(), libreria(), _locate_gcc(), ModeloC, Modelo

### Community 18 - "Bloque"
Cohesion: 0.15
Nodes (5): Bloque, clarke(), inv_clarke(), inv_park(), park()

### Community 19 - "B. Discrete"
Cohesion: 0.05
Nodes (41): A. Continuous, B. Discrete, Delay, Derivative, Descriptor State-Space, Difference, Discrete Derivative, Discrete Filter (+33 more)

### Community 20 - "block_core.c"
Cohesion: 0.10
Nodes (36): bateria_ecm_ocv(), bateria_ecm_out(), busca_bp(), estatico_calculo_idc(), estatico_carga_pq_1f(), estatico_carga_pq_3f(), estatico_demux(), estatico_embrague() (+28 more)

### Community 21 - "App"
Cohesion: 0.09
Nodes (4): App, bar_frame(), Block, panel_frame()

### Community 22 - "lib.rs"
Cohesion: 0.09
Nodes (13): _core(), CV_THIRD, From, PyBloque, PyModelo, sim_guardar(), sim_iniciar(), sim_paso() (+5 more)

### Community 23 - "test_algebraico.py"
Cohesion: 0.09
Nodes (25): _arma_pid_velocidad(), _lazo_divergente(), _lazo_estatico(), _lazo_tf(), par(), test_lazo_divergente_lanza_error_c(), test_lazo_divergente_lanza_error_numpy(), test_lazo_estatico_simple() (+17 more)

### Community 24 - "BackendRed"
Cohesion: 0.09
Nodes (9): 1.1 Contexto y Motivación, 1.2 Alcance del Presente Documento, 1.3 Audiencia y Uso Normativo, 1. Introducción y Alcance, main(), BackendRed, CoSimNorton, PuertoNorton (+1 more)

### Community 25 - "test_saturacion.py"
Cohesion: 0.17
Nodes (14): _arma_maq(), _corre_y_compara(), _flujo_ref(), _lds_ref(), par(), _ref_ids(), _sensor_ids(), _sensor_iqs() (+6 more)

### Community 26 - "pytest"
Cohesion: 0.09
Nodes (32): test_eta_c_invalido(), test_tipo_invalido_y_socinit(), test_filtro_validacion(), test_limitador_rapidez_validacion(), test_maquina_estados_validacion(), _arma_logico(), _arma_relacional(), _compara_c_numpy() (+24 more)

### Community 27 - "13_ver_vivo.py"
Cohesion: 0.08
Nodes (10): detectar_tipo(), elegir_por_defecto(), leer_carga(), leer_log(), main(), resumen_carga(), resumen_curva(), _Handler (+2 more)

### Community 28 - "Pos2"
Cohesion: 0.21
Nodes (11): Block, dist_to_segment(), draw_arrow_head(), draw_block(), draw_icon(), draw_open_arrow(), draw_port_labels(), draw_port_markers() (+3 more)

### Community 29 - "ErrorFlujoPotencia"
Cohesion: 0.07
Nodes (28): 10. Hoja de Ruta y Plan de Trabajo, 12. Referencias Normativas y Bibliográficas, 2. Principios Rectores de Diseño, 4.1 Definición Abstracta, 4.2.1 TensionBus, 4.2.2 PotenciaInyectada, 4.2 Tipos de Datos Inmutables, 4.3 Taxonomía de Excepciones (+20 more)

### Community 30 - "Bloques de la librería Sources"
Cohesion: 0.06
Nodes (32): Band-Limited White Noise, Bloques de la librería Sources, Chirp Signal, Clock, Constant (ya en Fase 1), Counter Free-Running, Counter Limited, Digital Clock (+24 more)

### Community 31 - "BackendPandapower"
Cohesion: 0.11
Nodes (4): BackendPandapower, vars_a_mvar(), crear_red_referencia(), TestBackendPandapower

### Community 32 - "potencia.py"
Cohesion: 0.06
Nodes (21): 5. Electrónica de Potencia, Fuentes Trifásicas / Simscape, BateriaECM, DiodoIdeal, InterruptorIdeal, Capacitor, CargaPQMonofasica, CargaPQTrifasica (+13 more)

### Community 33 - "BackendOpenDSS"
Cohesion: 0.10
Nodes (5): BackendOpenDSS, vars_a_kvar(), watts_a_kw(), crear_red_referencia_opendss(), TestBackendOpenDSS

### Community 34 - "B. Math Operations (bloques adicionales)"
Cohesion: 0.06
Nodes (31): Abs, Algebraic Constraint, Assignment, B. Math Operations (bloques adicionales), Bias, Complex to Magnitude-Angle, Complex to Real-Imag, Divide (+23 more)

### Community 35 - "modelo.py"
Cohesion: 0.16
Nodes (11): 11. Trazabilidad con el Núcleo Existente, FuenteTrifasica, MedidorPotencia, _pop_modelo(), _set_modelo_actual(), comparar_backends(), CoSimuladorRed, crear_cosimulador_simple() (+3 more)

### Community 36 - "Estudio de Protección — Motor WEG W22 7.5 HP (Trifásico)"
Cohesion: 0.07
Nodes (28): ALF real, Ampacidad del Conductor, Categoría del Transformador, Caída de Tensión (NOM-001-SEDE-2012), Circuito secundario del CT, Corriente Base del Transformador, Corriente de Cortocircuito en Terminales del Motor, Corriente Máxima de Falla Posible (bornes BT del transformador, sin cable) (+20 more)

### Community 37 - "test_maquinas.py"
Cohesion: 0.14
Nodes (25): _arma_cc(), _arma_dcpm(), _arma_mi(), _arma_pmac(), _arma_sinc(), _compara(), test_cc_ea_vt_fisico(), test_cc_euler_c_numpy() (+17 more)

### Community 38 - "analisis_pwm_ir2110.py"
Cohesion: 0.12
Nodes (8): analyze_dead_time(), analyze_pwm(), DeadTimeResult, decimate(), main(), PWMParams, RigolDHO800, save_csv()

### Community 39 - "14_curva_fina_live.py"
Cohesion: 0.11
Nodes (11): asegurar_giro(), buscar_arranque(), cuenta_a_pct(), duty_para_cuenta(), esperar_reposo(), guardar_png(), main(), medir_punto() (+3 more)

### Community 41 - "11_carga_generador.py"
Cohesion: 0.11
Nodes (10): aviso_potencias(), cuenta_a_pct(), duty_para_cuenta(), enviar_stop(), escribir_vivo(), main(), pct_a_cuenta(), pedir_voltaje() (+2 more)

### Community 42 - "Estudio de Coordinación de Protecciones — IEEE 13 Node Test Feeder"
Cohesion: 0.08
Nodes (23): 0. Datos Base y Niveles de Cortocircuito por Barra, 1.1 Transformador XFM-1 y Baja Tensión (Nodo 634, 480 V), 1.2 Fusible de Media Tensión (Nodo 633) — (Ref. NEC Art. 450.3(A)), 1.3 Acometida Industrial (Nodo 671), 1.4 Ramal Lateral Bifásico (Nodo 645), 2.1 Ajustes de Corriente (Pickup), 2.2 Cálculo del Dial de Tiempo ($TD_{troncal}$) — Coordinación Par 2, 3.1 Ajustes de Corriente (Pickup) (+15 more)

### Community 43 - "MNABlock"
Cohesion: 0.16
Nodes (15): Capacitor, Diode, Inductor, ISource, lu_solve_dense(), MNA_MAX_NX, MNA_MAX_SW, MNABlock (+7 more)

### Community 44 - "Design Doc: Protecciones Backend C (6 ops)"
Cohesion: 0.08
Nodes (24): 1. Resumen Ejecutivo, 2. Alcance, 3.1 Flujo de datos, 3.2 Puntos de integración, 3.3 Estructura de estado por relé, 3. Arquitectura, 4.1 Rele46 (OP_RELE_46) — Secuencia Negativa 46, 4.2 Rele27/59 (OP_RELE_27/59) — Voltaje (+16 more)

### Community 45 - "analisis_pwm_ir2110_2ch.py"
Cohesion: 0.11
Nodes (10): analyze_dead_time(), analyze_pwm(), analyze_ringing(), DeadTimeResult, decimate(), find_peaks(), main(), PWMParams (+2 more)

### Community 46 - "A. Commonly Used Blocks"
Cohesion: 0.08
Nodes (24): A. Commonly Used Blocks, Bus Creator, Bus Selector, Constant, Data Type Conversion, Delay, Demux, Discrete-Time Integrator (+16 more)

### Community 47 - "Mapeo Simulink → bloques_crysi"
Cohesion: 0.08
Nodes (23): 13. User-Defined Functions, 14. Signal Attributes, 15. Matrix Operations (adicionales), 16. Messages & Events, 17. Model Verification, 18. Model-Wide Utilities, 19. DateTime, 20. String (+15 more)

### Community 48 - "Design Doc: Protecciones Backend C — 12 Ops (Enfoque B)"
Cohesion: 0.08
Nodes (23): 10. Siguiente Paso, 1. Contexto y Decisiones Aprobadas, 2. Ops a Implementar en C (6 ops), 3.1 `block_core.c` — Punto de entrada único, 3.2 Estructura de estado por op, 3.3 Parámetros por op (orden fijo), 3. Arquitectura de Integración, 4. Especificación Funcional por Op (+15 more)

### Community 49 - "test_baterias.py"
Cohesion: 0.17
Nodes (17): _arma_carga_descarga(), _arma_descarga(), _compara(), test_bateria_c_numpy_euler(), test_bateria_c_numpy_perfil_carga(), test_bateria_c_numpy_rk4(), test_bateria_carga_acotada_por_vcap(), test_bateria_carga_se_detiene_al_90() (+9 more)

### Community 50 - "B. Logic and Bit Operations"
Cohesion: 0.09
Nodes (23): B. Logic and Bit Operations, Bit Clear, Bit Set, Bit to Integer Converter, Bitwise Operator, Combinatorial Logic, Compare To Constant, Compare To Zero (+15 more)

### Community 51 - "BackendRedMock"
Cohesion: 0.24
Nodes (4): BackendRedMock, PotenciaInyectada, TestBackendRedMock, TestPotenciaInyectada

### Community 52 - "resolver_registro"
Cohesion: 0.20
Nodes (10): _arma_diodo(), _arma_interruptor(), par(), test_diodo_conduce_solo_positivo(), test_diodo_histeresis_retencion(), test_diodo_numpy_igual_a_c(), test_interruptor_abre_y_cierra(), test_interruptor_en_lazo_estatico() (+2 more)

### Community 54 - "Logico"
Cohesion: 0.29
Nodes (4): 7. Lógica y Control, Logico, MaquinaEstados, Relacional

### Community 56 - "17_test_pwm.py"
Cohesion: 0.26
Nodes (4): Lector, main(), tramo(), read_frame()

### Community 58 - "subsistemas.py"
Cohesion: 0.07
Nodes (27): 2. Operaciones Matemáticas (Math Operations), 3. Transformadas de Referencia, 8. Signal Routing, Continuous, Discontinuities, Discrete, 1.3.2 Algoritmo de Resolución: Gauss-Seidel con Relajación Sucesiva, 2.3 Transformada de Park (Componentes $dq0$) (+19 more)

### Community 59 - "09_caracterizacion_generador.py"
Cohesion: 0.18
Nodes (10): asegurar_giro(), buscar_arranque(), cuenta_a_pct(), enviar_stop(), esperar_reposo(), guardar_y_graficar(), main(), pct_a_cuenta() (+2 more)

### Community 60 - "solver.rs"
Cohesion: 0.16
Nodes (11): SimResult, AlgebraicSolver, apply_temp_states(), integrate_euler(), integrate_rk4(), integrate_trapezoidal(), IntegrationMethod, Euler (+3 more)

### Community 61 - "IconKind"
Cohesion: 0.11
Nodes (18): IconKind, ACMachine, Constant, Converter, DCMachine, Gain, Generic, Integrator (+10 more)

### Community 62 - "SimError"
Cohesion: 0.12
Nodes (8): BlockImpl, SimError, ConvergenceFailed, DimensionMismatch, IndexOutOfBounds, InvalidOpcode, InvalidParameter, SingularMatrix

### Community 63 - "BlockCategory"
Cohesion: 0.09
Nodes (17): ALL_CATEGORIES, BlockCategory, Continuous, Control, Discrete, EnergyStorage, Logic, Machines (+9 more)

### Community 66 - ".new"
Cohesion: 0.15
Nodes (9): BlockParams, PortDef, PortDir, Input, Output, PortType, Power, Signal (+1 more)

### Community 67 - "hil_vm.rs"
Cohesion: 0.05
Nodes (48): BlockInfo, CMD_CTRL, CMD_LOAD, CMD_SET_REG, compile_model(), CompileResult, crc16_ccitt(), CTRL_PWM_DISABLE (+40 more)

### Community 68 - "test_control.py"
Cohesion: 0.19
Nodes (14): _compara(), test_display_c_numpy(), test_display_imprime_valor_final(), test_guardar_csv_1d(), test_guardar_csv_2d(), test_pulso_c_numpy(), test_pulso_duty_y_media(), test_pulso_fase() (+6 more)

### Community 69 - "pathlib"
Cohesion: 0.07
Nodes (13): _coef(), construir(), _convert_block_new_to_legacy(), _get_param(), _is_new_format(), main(), _normalize_id(), _parse_uuid() (+5 more)

### Community 70 - "time"
Cohesion: 0.24
Nodes (10): _cerrar_hw(), _enviar_stop(), _graficar(), prueba_escalon(), prueba_fallo(), prueba_identificacion(), prueba_rampa(), prueba_seno() (+2 more)

### Community 71 - "MaquinaInduccion"
Cohesion: 0.20
Nodes (4): 4. Máquinas Eléctricas (Simscape Electrical), MaquinaImanesPermanentes, MaquinaInduccion, MaquinaSincrona

### Community 72 - "test_solar.py"
Cohesion: 0.22
Nodes (12): _arma_panel(), _resolver_panel_sim(), test_panel_c_numpy(), test_panel_cortocircuito_y_circuito_abierto(), test_panel_crece_con_irradiancia(), test_panel_curva_con_el_simulador(), test_panel_curva_mpp(), test_panel_parametros_invalidos() (+4 more)

### Community 73 - "A. Discontinuities"
Cohesion: 0.13
Nodes (15): A. Discontinuities, Backlash, Coulomb and Viscous Friction, Dead Zone, Dead Zone Dynamic, Hit Crossing, PWM, Quantizer (+7 more)

### Community 74 - "H. String"
Cohesion: 0.13
Nodes (15): ASCII to String, Compose String, H. String, Scan String, String Compare, String Concatenate, String Constant, String Find (+7 more)

### Community 75 - "Fundamentos Teóricos y Modelado Matemático en bloques_crysi"
Cohesion: 0.13
Nodes (14): 2.1 Motivación: Limitaciones del Control en el Dominio Temporal, 2.2 Transformada de Clarke (Componentes $\alpha\beta0$), 2. Teoría de Transformaciones en Sistemas Trifásicos, 6.1 Motivación, 6. Análisis Nodal Modificado y Subredes Eléctricas, 7.1 Adquisición y Diezmado, 7.2 Métricas Automáticas, 7. Interfaces de Instrumentación y Análisis de Resultados (+6 more)

### Community 76 - "serial_win.h"
Cohesion: 0.18
Nodes (7): hil_actualizar_salidas(), hil_esperar_tiempo_real(), hw_serial_eval(), serial_close(), serial_open(), serial_recv_data(), serial_send_duty()

### Community 78 - "matplotlib_pyplot"
Cohesion: 0.10
Nodes (9): ver(), buscar_csv(), leer(), main(), ajuste(), barrido(), main(), medir_punto() (+1 more)

### Community 79 - "test_puente.py"
Cohesion: 0.24
Nodes (10): _arma_foc(), _arma_puente_3f(), par(), test_foc_con_generador_svpwm(), test_foc_conmutado_funciona_y_es_finito(), test_foc_promediado_alcanza_velocidad(), test_puente_monofasico(), test_puente_trifasico_c_igual_numpy() (+2 more)

### Community 80 - "m_sim_iniciar"
Cohesion: 0.21
Nodes (12): actualizar_dinamicos(), actualizar_fuentes(), lazo_algebraico(), m_hil_ws_size(), m_hw_serial_cerrar(), m_sim_guardar(), m_sim_iniciar(), m_sim_paso() (+4 more)

### Community 81 - "test_termico.py"
Cohesion: 0.31
Nodes (9): _arma(), test_calentamiento_joule_y_equilibrio(), test_equilibrio_joule_referencia_euler(), test_R_depende_de_temperatura(), test_sensor_temperatura(), test_temperatura_arranca_en_ambiente(), test_termica_c_igual_numpy(), test_termica_false_temperatura_fija() (+1 more)

### Community 82 - "Fase 7 — User-Defined Functions + Librerías restantes (Simulink)"
Cohesion: 0.15
Nodes (12): Callback Button / Circular Gauge / etc., DateTime Clock, DateTime Data Type Converter, Fase 7 — User-Defined Functions + Librerías restantes (Simulink), G. DateTime, I. Dashboard, J. Customizable Blocks, Knob / Slider / Gauge / Lamp / Display / Button / etc. (+4 more)

### Community 83 - "B. Signal Attributes"
Cohesion: 0.15
Nodes (13): B. Signal Attributes, Data Type Conversion Inherited, Data Type Conversion (ya en Fase 1), Data Type Duplicate, Data Type Propagation, Data Type Scaling Strip, Probe, Rate Transition (+5 more)

### Community 84 - "2. Operaciones (Math Operations)"
Cohesion: 0.15
Nodes (13): 2. Operaciones (Math Operations), FiltroPasoBajo / FiltroPasoAlto / FiltroNotch, FuncionTransferencia, Ganancia, Integrador, LimitadorRapidez, Multiplicador, PID (+5 more)

### Community 85 - "protecciones.py"
Cohesion: 0.07
Nodes (20): 11. Protecciones (Relés IEEE/ANSI), crear_proteccion(), Disyuntor52, Rele21, Rele24, Rele25, Rele27, Rele46 (+12 more)

### Community 86 - "test_sensores.py"
Cohesion: 0.31
Nodes (10): _arma(), _compara(), _sensores_todos(), test_nombres_canales(), test_scope_hereda_metadatos_de_sensores(), test_sensores_3I_consistencia(), test_sensores_3V_amplitud(), test_sensores_velocidad_posicion() (+2 more)

### Community 87 - "C. Matrix Operations"
Cohesion: 0.17
Nodes (12): C. Matrix Operations, Cross Product, Dot Product (ya en Fase 1), Hermitian Transpose, Identity Matrix, Matrix Concatenate, Matrix Multiply, Matrix Sum (+4 more)

### Community 88 - "5. Potencia (Simscape Electrical)"
Cohesion: 0.17
Nodes (12): 5. Potencia (Simscape Electrical), Bateria (simple), BateriaECM, CargaPQTrifasica / CargaPQMonofasica, CargaRLTrifasica, ConvertidorBuck / Boost / BuckBoost, GeneradorPWM / SPWM / SVPWM, InversorTrifasico / InversorMonofasico (+4 more)

### Community 89 - "Estudio de Protecciones Complementarias (Voltaje, Frecuencia, Distancia y Térmicas)"
Cohesion: 0.17
Nodes (11): 6.1 Protección de Distancia (ANSI 21/21N) — (Ref. IEEE C37.113), 6. Protección de Línea de Subtransmisión (Acometida 115 kV), 7.1 Bajo y Sobre Voltaje (ANSI 27/59) — (Ref. ANSI C84.1 / IEEE 1547), 7. Protección de Estabilidad de Barra (Subestación 650 y Nodo 671), 8.1 Baja y Sobre Frecuencia (ANSI 81U/81O) — (Ref. NERC PRC-006 / IEEE C37.117), 8. Protección de Frecuencia y Deslastre de Carga, 9.1 Protección Térmica de Devanados y Aceite (ANSI 49 / 26) — (Ref. IEEE C57.91), 9.2 Protección Mecánica de Gases / Presión (ANSI 63 / 71) — (Ref. IEEE C57.104) (+3 more)

### Community 90 - "DragState"
Cohesion: 0.15
Nodes (12): DragState, Canvas, Connection, ConnectionSegment, None, ResizeHandle, SelectionRect, ResizeHandle (+4 more)

### Community 91 - "TensionBus"
Cohesion: 0.31
Nodes (6): 3.1 Fundamento Metrológico, 3.2 Tabla de Correspondencias, 3.3 Reglas Normativas de Conversión, 3. Sistema Canónico de Unidades, TensionBus, TestTensionBus

### Community 92 - "f_clarke"
Cohesion: 0.24
Nodes (12): emit_inicial(), estatico_clarke(), estatico_park(), estatico_qd(), f_clarke(), f_park(), maq_ind_deriv(), maq_pmac_deriv() (+4 more)

### Community 93 - "main.c"
Cohesion: 0.24
Nodes (11): crc16_ccitt(), gpio_init(), main(), process_uart(), tim2_pwm_init(), tim3_pwm_init(), tim4_init(), TIM4_IRQHandler() (+3 more)

### Community 95 - "test_eventos.py"
Cohesion: 0.36
Nodes (6): _arma_relay_rampa(), _corre(), test_evento_no_adelanta_relojes_multirate(), test_evento_no_perturba_estados_de_grilla(), test_evento_refina_el_cruce_en_el_tiempo_correcto(), test_evento_varias_conmutaciones()

### Community 96 - "E. Model Verification"
Cohesion: 0.20
Nodes (10): Assertion, Check Discrete Gradient, Check Dynamic Gap, Check Dynamic Lower Bound / Upper Bound, Check Dynamic Range, Check Input Resolution, Check Static Gap, Check Static Lower Bound / Upper Bound (+2 more)

### Community 97 - "Referencia de bloques: Simulink / Simscape Electrical"
Cohesion: 0.20
Nodes (9): 6. Medición (Sinks / Measurements), 9. Protecciones (relés), Diferencias clave GUI vs Simulink/Simscape, Display, MedidorPotencia, Referencia de bloques: Simulink / Simscape Electrical, Referencias, Rele50 / 51 / 67 / 46 / 62 / 63 / 49 / 27 / 59 / 81 / 24 / 87 / 21 / 52 / 86 / 79 / 25 (+1 more)

### Community 98 - "crysi-gui — Editor de diagramas de bloques (Rust)"
Cohesion: 0.20
Nodes (9): Archivos, Arquitectura, Atajos de teclado, Bloques soportados (v0.3), Compilar y ejecutar, Controles, crysi-gui — Editor de diagramas de bloques (Rust), Novedades v0.3 (+1 more)

### Community 100 - "FalloEvento"
Cohesion: 0.40
Nodes (3): 12. Fallas, FalloEvento, FalloProgramado

### Community 101 - "FuncionTransferencia"
Cohesion: 0.29
Nodes (4): FiltroNotch, FiltroPasoAlto, FiltroPasoBajo, FuncionTransferencia

### Community 102 - "bloques_crysi_core"
Cohesion: 0.22
Nodes (8): Architecture, bloques_crysi_core, Building, Features, Overview, Parity with C Implementation, Performance, Python Usage

### Community 103 - "bloques.py"
Cohesion: 0.06
Nodes (20): _tipo(), BlockSupportTable, Button, CheckStaticBound, CompareToConstant, CounterFreeRunning, DeadZone, DetectDecrease (+12 more)

### Community 104 - "C. Lookup Tables"
Cohesion: 0.22
Nodes (9): 1-D Lookup Table, 2-D Lookup Table, C. Lookup Tables, Direct Lookup Table (n-D), Interpolation Using Prelookup, Lookup Table Dynamic, n-D Lookup Table, Prelookup (+1 more)

### Community 105 - "A. User-Defined Functions"
Cohesion: 0.22
Nodes (9): A. User-Defined Functions, C Caller, C Function, (HDL Coder) MATLAB Function (HDL), Interpreted MATLAB Function (MATLAB Fcn), Level-2 MATLAB S-Function, MATLAB Function, S-Function (+1 more)

### Community 106 - "1. Fuentes (Sources)"
Cohesion: 0.22
Nodes (9): 1. Fuentes (Sources), FuenteConstante, FuenteCSV, FuenteEscalon, FuenteRampa, FuenteSeno, FuenteTabla, FuenteTrifasica (+1 more)

### Community 107 - "L. Matrix Operations (adicionales no en Fase 1)"
Cohesion: 0.25
Nodes (8): Cross Product, Hermitian Transpose, Identity Matrix, L. Matrix Operations (adicionales no en Fase 1), Matrix Concatenate (ya en Fase 1), Matrix Multiply (ya en Fase 1), Matrix Sum, Transpose (ya en Fase 1)

### Community 108 - "maq_pmac_out"
Cohesion: 0.32
Nodes (8): estatico_inv_clarke(), estatico_inv_park(), f_inv_clarke(), f_inv_park(), maq_ind_out(), maq_pmac_out(), maq_sinc_out(), pmac_lut()

### Community 109 - "A. Sources (Fuentes)"
Cohesion: 0.29
Nodes (7): A. Sources (Fuentes), AC Voltage Source / DC Voltage Source, Battery, Controlled Voltage Source / Current Source (DC), PV Array, Three-Phase Programmable Voltage Source, Voltage Source (Three-Phase)

### Community 110 - "B. Measurements (Medidores)"
Cohesion: 0.29
Nodes (7): B. Measurements (Medidores), Power Measurement (Three-Phase), Power Measurement (Three-Phase, Instantaneous), Power Sensor, RMS Measurement, Sinusoidal Measurement (PLL), Voltage Sensor / Current Sensor (Three-Phase)

### Community 111 - "4. Máquinas eléctricas (Simscape Electrical)"
Cohesion: 0.29
Nodes (7): 4. Máquinas eléctricas (Simscape Electrical), EjeMecanico, MaquinaCC (corriente continua), MaquinaDCPM (imanes permanentes), MaquinaInduccion, MaquinaPMAC (imanes permanentes), MaquinaSincrona

### Community 113 - "test_mna.py"
Cohesion: 0.24
Nodes (4): _hacer_circuito_rlc(), test_mna_instancia(), test_mna_rlc_serie(), test_mna_switch()

### Community 114 - "D. Converters & Power Electronics"
Cohesion: 0.33
Nodes (6): Buck / Boost / Buck-Boost Converter (Average / Detailed), D. Converters & Power Electronics, PWM Generator (2-Level / 3-Level), Rectifier (Three-Phase Bridge), Three-Phase Inverter (Average), Universal Bridge

### Community 115 - "C. Machines (Máquinas)"
Cohesion: 0.33
Nodes (6): C. Machines (Máquinas), DC Machine, DC Machine (Permanent Magnet), Induction Machine (Squirrel-Cage / Wound-Rotor), Permanent Magnet Synchronous Machine (PMSM), Synchronous Machine (Round-Rotor / Salient-Pole)

### Community 116 - "D. Messages & Events"
Cohesion: 0.33
Nodes (6): D. Messages & Events, Event-Based Subsystem, Message Triggered Subsystem, Queue, Receive, Send

### Community 117 - "7. Lógica y control"
Cohesion: 0.33
Nodes (6): 7. Lógica y control, Logico, MaquinaEstados, Multiplexor / Demultiplexor, Relacional, Tabla1D / 2D / 3D

### Community 118 - "8. Térmica / mecánica"
Cohesion: 0.33
Nodes (6): 8. Térmica / mecánica, EjeFlexible, Engranaje, MasaTermica, ResistenciaTermica, Vehiculo

### Community 119 - "scope.py"
Cohesion: 0.60
Nodes (3): decimar_datos(), _decimar_lttb(), _decimar_minmax()

### Community 121 - "test_sensor3v.py"
Cohesion: 0.53
Nodes (4): _arma(), test_sensor3V_conectable_a_suma(), test_sensor3V_en_scope(), test_sensor3V_registro()

### Community 122 - "Fase 1 — Commonly Used Blocks + Math Operations (Simulink)"
Cohesion: 0.40
Nodes (4): Fase 1 — Commonly Used Blocks + Math Operations (Simulink), Notas para la implementación futura (no se implementó nada), Referencias, Resumen de puertos (Phase 1)

### Community 123 - "Fase 4 — Discontinuities + Logic and Bit Operations + Lookup Tables (Simulink)"
Cohesion: 0.40
Nodes (4): Fase 4 — Discontinuities + Logic and Bit Operations + Lookup Tables (Simulink), Notas para implementación futura, Referencias, Tabla resumen (Fase 4)

### Community 124 - "F. Connectors & References"
Cohesion: 0.40
Nodes (5): Breaker (Three-Phase), Busbar, Electrical Reference / Grounded Neutral (Three-Phase), F. Connectors & References, Line (Three-Phase)

### Community 125 - "M. Additional (no cubierto)"
Cohesion: 0.40
Nodes (5): Bitwise Operator (ya en Fase 4), Enumerated Constant (ya en Fase 2), M. Additional (no cubierto), Nonvirtual Bus (bus no-virtual), Virtual Bus (bus virtual)

### Community 126 - "F. Model-Wide Utilities"
Cohesion: 0.40
Nodes (5): Block Support Table, DocBlock, F. Model-Wide Utilities, Model Info, To/From File (Model-Wide)

### Community 127 - "K. Additional Math and Discrete"
Cohesion: 0.40
Nodes (5): Decrement Stored Integer, Increment Stored Integer, K. Additional Math and Discrete, Transfer Fcn Direct Form II, Transfer Fcn Direct Form II Transpose

### Community 128 - "3. Transformadas"
Cohesion: 0.40
Nodes (5): 3. Transformadas, Clarke / InvClarke, Park / InvPark, PLLTrifasico, TransformadaQD

### Community 129 - "_core.py"
Cohesion: 0.17
Nodes (5): OpCode, sim_guardar(), sim_iniciar(), sim_restaurar(), sim_run()

### Community 131 - "test_entorno.py"
Cohesion: 0.32
Nodes (11): _compara_c_numpy(), _escribir_csv(), test_fallo_evento_dispara_por_umbral(), test_fallo_evento_no_dispara_sin_trigger(), test_fallo_programado_modo_suma(), test_fallo_programado_reemplaza_desde_instante(), test_fuente_csv_ignora_encabezados_y_filas_raras(), test_fuente_csv_interpola_linealmente() (+3 more)

### Community 132 - "Fase 6 — Simscape Electrical (Simscape / Electrical)"
Cohesion: 0.50
Nodes (3): Diferencias clave GUI vs Simscape Electrical, Fase 6 — Simscape Electrical (Simscape / Electrical), Referencias

### Community 133 - "E. Passive & Passive Assemblies"
Cohesion: 0.50
Nodes (4): E. Passive & Passive Assemblies, RLC (Three-Phase) / Series RLC Branch, Three-Phase Transformer (Two Windings), Transformer (Two Windings) (single-phase)

### Community 134 - "G. Sensors & Transducers"
Cohesion: 0.50
Nodes (4): G. Sensors & Transducers, Phase Voltage Sensor / Line Voltage Sensor (Three-Phase), Power Sensor (single-phase), Voltage Sensor / Current Sensor (Three-Phase)

### Community 135 - "H. Control"
Cohesion: 0.50
Nodes (4): H. Control, PI Controller / PID Controller (Simscape), PLL (Three-Phase), PWM Generator

### Community 136 - "I. Utilities"
Cohesion: 0.50
Nodes (4): I. Utilities, PS-Simulink Converter / Simulink-PS Converter, Scope (Simulink), Solver Configuration

### Community 137 - "10. Otros"
Cohesion: 0.50
Nodes (4): 10. Otros, FalloProgramado / FalloEvento, FiltroPasoBajo/Alto/Notch (ya en §2), LimitadorRapidez / RetenedorDisparado (ya en §2)

### Community 138 - "graphify"
Cohesion: 0.29
Nodes (6): command, enabled, type, mcp, graphify, $schema

### Community 142 - "HilEvent"
Cohesion: 0.22
Nodes (8): HilConnection, HilEvent, Ack, Error, Sample, Text, Tx, SimJob

### Community 152 - "1. Análisis Numérico y Resolución Temporal"
Cohesion: 0.29
Nodes (7): 1.1 Naturaleza del Problema de Valor Inicial, 1.2.1 Método de Euler Explícito (Primer Orden), 1.2.2 Método de Runge-Kutta de Cuarto Orden (RK4), 1.2 Métodos de Integración Implementados, 1.3.1 Definición Formal, 1.3 Causalidad Computacional y Lazos Algebraicos, 1. Análisis Numérico y Resolución Temporal

### Community 153 - "Uuid"
Cohesion: 0.16
Nodes (7): Connection, ModelGui, Selection, Block, Connection, Multi, None

### Community 155 - "3.1 Máquina Síncrona de Imanes Permanentes (PMSM/PMAC)"
Cohesion: 0.33
Nodes (6): 3.1.1 Ecuaciones en el Referencial Síncrono $dq$, 3.1.2 Par Electromagnético, 3.1 Máquina Síncrona de Imanes Permanentes (PMSM/PMAC), 3.2 Máquina de Inducción Trifásica, 3.3 Máquina Síncrona de Polos Salientes y Máquina de Corriente Continua, 3. Modelado Dinámico de Máquinas Eléctricas

### Community 156 - "4. Electrónica de Potencia y Convertidores Estáticos"
Cohesion: 0.33
Nodes (6): 4.1 Dicotomía: Modelos Conmutados y Promediados, 4.2 Convertidores DC–DC, 4.3.1 Puente Monofásico, 4.3.2 Puente Trifásico de Dos Niveles, 4.3 Inversores DC–AC, 4. Electrónica de Potencia y Convertidores Estáticos

### Community 157 - "Tabla2D"
Cohesion: 0.29
Nodes (4): 9. Lookup Tables, Tabla1D, Tabla2D, Tabla3D

### Community 158 - "Display"
Cohesion: 0.40
Nodes (3): 6. Medición (Measurements), Display, PLLTrifasico

### Community 159 - "5. Ingeniería de Vehículos Eléctricos y Almacenamiento"
Cohesion: 0.50
Nodes (4): 5.1 Dinámica Longitudinal, 5.2 Modelo Electroquímico Equivalente de Batería (ECM R0–2RC), 5.3 Saturación Vectorial y SVPWM, 5. Ingeniería de Vehículos Eléctricos y Almacenamiento

## Knowledge Gaps
- **724 isolated node(s):** `bloques_crysi_core`, `SrcConst`, `SrcStep`, `SrcRamp`, `SrcSin` (+719 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1760 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **30 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `PyOpCode` connect `PyOpCode` to `lib.rs`?**
  _High betweenness centrality (0.045) - this node is a cross-community bridge._
- **Are the 4 inferred relationships involving `Bloque` (e.g. with `Agregar nuevo bloque` and `Puerto`) actually correct?**
  _`Bloque` has 4 INFERRED edges - model-reasoned connections that need verification._
- **What connects `bloques_crysi_core`, `SrcConst`, `SrcStep` to the rest of the system?**
  _724 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `PyOpCode` be split into smaller, more focused modules?**
  _Cohesion score 0.006968641114982578 - nodes in this community are weakly interconnected._
- **Why does `OpCode` connect `OpCode` to `i32`, `lib.rs`?**
  _High betweenness centrality (0.043) - this node is a cross-community bridge._
- **Are the 107 inferred relationships involving `Puerto` (e.g. with `Convenciones de bloques_crysi` and `Bateria`) actually correct?**
  _`Puerto` has 107 INFERRED edges - model-reasoned connections that need verification._
- **Should `OpCode` be split into smaller, more focused modules?**
  _Cohesion score 0.006993006993006993 - nodes in this community are weakly interconnected._