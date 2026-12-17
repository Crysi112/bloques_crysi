"""Puente entre la GUI Rust (crysi-gui) y el núcleo de bloques_crysi.

Uso:  python runner.py modelo.json resultado.json

Lee el modelo JSON que exporta la GUI, construye el `Modelo` de
bloques_crysi con los mismos bloques/conexiones, simula con el núcleo C
y escribe {"t": [...], "series": {nombre: [...]}} para que la GUI grafique.
En caso de error escribe {"error": "..."} y sale con código 1.

Soporta ambos formatos:
- Nuevo formato (v4): UUIDs, BlockType PascalCase, BlockParams estructurado
- Formato legacy (v1-v3): enteros, Tipo snake_case, Params plano
"""

import json
import pathlib
import sys
import traceback
import uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))  # usar el repo aunque no esté instalado

from bloques_crysi import (
    Modelo, Puerto, Sensor,
    GeneradorCodigo,
    Scope, ScopeTiempoReal,
    ConvertidorBuck, ConvertidorBoost, ConvertidorBuckBoost, BoostConBateriaMNA,
    RectificadorTrifasico, InversorTrifasico, InversorMonofasico,
    CargaRLTrifasica, CargaPQTrifasica, CargaPQMonofasica,
    Transformador, Resistencia, InductorPotencia as Inductor, CapacitorPotencia as Capacitor, Bateria,
    BateriaECM,
    PanelSolar,
    GeneradorPWM, GeneradorSPWM, GeneradorSVPWM,
    FuenteConstante, FuenteEscalon, FuenteRampa, FuenteSeno,
    FuenteTabla, FuenteTrifasica, FuenteCSV, FalloProgramado, FalloEvento,
    Ganancia, Suma, Integrador,
    FuncionTransferencia, PID,
    Clarke, InvClarke, Park, InvPark, TransformadaQD,
    Saturar, SaturarVectorial, Relay, PulsoRectangular, Display,
    MedidorPotencia,
    Multiplicador, CalculoIdc,
    InterruptorIdeal, DiodoIdeal,
    PuenteInversorTrifasico, PuenteInversorMonofasico,
    Multiplexor, Demultiplexor, Tabla1D, Tabla2D, Tabla3D,
    Logico, Relacional,
    LimitadorRapidez, RetenedorDisparado, MaquinaEstados,
    FiltroPasoBajo, FiltroPasoAlto, FiltroNotch,
    MasaTermica, ResistenciaTermica, Engranaje, EjeFlexible,
    PLLTrifasico,
    Vehiculo,
    # Additional blocks for GUI palette support
    SignalGenerator, ChirpSignal, RandomNumber, UniformRandomNumber,
    DigitalClock, CounterFreeRunning, CounterLimited, SignalGenerator,
    RepeatingSequence, RepeatingSequenceInterpolated, RepeatingSequenceStair,
    Ground, EnumeratedConstant,
    Maquina, MaquinaImanesPermanentes, MaquinaInduccion,
    MaquinaSincrona, MaquinaCorrienteContinua, MaquinaDCImanesPermanentes,
    EjeMecanico,
    Embrague,
)
from bloques_crysi.bloques import (
    # New Sources
    Clock, DigitalClock, ChirpSignal, RandomNumber, UniformRandomNumber,
    CounterFreeRunning, CounterLimited, SignalGenerator, WaveformGenerator,
    RepeatingSequence, RepeatingSequenceInterpolated, RepeatingSequenceStair,
    Ground, EnumeratedConstant,
    # New Math Operations (existing)
    MatrixMultiply, CrossProduct, HermitianTranspose, Transpose,
    MatrixConcatenate, VectorConcatenate, MatrixSum,
    # New Continuous
    StateSpace, ZeroPole, TransportDelay, VariableTimeDelay,
    VariableTransportDelay, Derivative, SecondOrderIntegrator, FirstOrderHold,
    # New Discrete
    UnitDelay, Delay, TappedDelay, ResettableDelay, VariableIntegerDelay,
    DiscreteTimeIntegrator, DiscreteTransferFcn, DiscreteFilter, DiscreteFIRFilter,
    DiscretePID, DiscreteStateSpace, DiscreteZeroPole, Difference, DiscreteDerivative,
    Memory, ZeroOrderHold, TransferFcnFirstOrder, TransferFcnLeadLag,
    TransferFcnRealZero, PropagationDelay,
    # New Discontinuities
    DeadZone, DeadZoneDynamic, Backlash, CoulombFriction, Quantizer,
    RateLimiterDynamic, PWMBlock, VariablePulseGenerator, WrapToZero, HitCrossing,
    # New Logic & Bit Operations
    BitwiseOperator, BitClear, BitSet, BitToIntegerConverter, IntegerToBitConverter,
    ExtractBits, ShiftArithmetic, CombinatorialLogic, CompareToConstant, CompareToZero,
    DetectChange, DetectDecrease, DetectFallNegative, DetectFallNonpositive,
    DetectIncrease, DetectRiseNonnegative, DetectRisePositive, IntervalTest,
    IntervalTestDynamic,
    # New Signal Routing
    Switch, MultiportSwitch, Merge, Selector, IndexVector, ManualSwitch, Goto, From,
    GotoTagVisibility, BusCreator, BusSelector, BusAssignment, DataStoreMemory,
    DataStoreRead, DataStoreWrite, StateReader, StateWriter, ParameterWriter,
    VariantSource, VariantSink,
    # New Lookup Tables
    DirectLookupTable, InterpolationUsingPrelookup, LookupTableDynamic, Prelookup,
    SineLookup,
    # New Sinks
    ToWorkspace, ToFile, Outport, Terminator, StopSimulation, Record,
    # New Matrix Operations
    IdentityMatrix,
    # User-Defined Functions
    MATLABFunction, CFunction, SFunction, SimulinkFunction, InterpretedMATLABFunction,
    CCaller, Level2SFunction,
    # Signal Attributes
    DataTypeConversion, DataTypeConversionInherited, DataTypeDuplicate,
    DataTypePropagation, DataTypeScalingStrip, RateTransition, SignalConversion,
    SignalSpecification, UnitConversion, Width, Probe, WeightedSampleTime,
    # Model Verification
    Assertion, CheckStaticRange, CheckDynamicRange, CheckDiscreteGradient,
    CheckInputResolution, CheckStaticGap, CheckDynamicGap, CheckStaticBound,
    CheckDynamicBound,
    # Model-Wide Utilities
    ModelInfo, DocBlock, BlockSupportTable,
    # DateTime
    DateTimeClock, DateTimeConverter,
    # String
    StringConstant, StringToASCII, ASCIIToString, ComposeString, ScanString,
    StringCompare, StringConcatenate, StringFind, StringLength, StringToDouble,
    StringToSingle, StringToEnum, Substring, ToString,
    # Dashboard
    Knob, Slider, Gauge, Lamp, DashboardDisplay, Button, CallbackButton, CircularGauge,
    # Additional Math
    IncrementStoredInteger, DecrementStoredInteger, TransferFcnDirectFormII,
    TransferFcnDirectFormIITranspose,
)


# ============================================================ MAPEO DE TIPOS

# Mapeo de nombres nuevos (PascalCase) a nombres legacy (snake_case)
TYPE_MAP_NEW_TO_LEGACY = {
    # Sources
    "Constant": "FuenteConstante",
    "Step": "FuenteEscalon",
    "Sine": "FuenteSeno",
    "Ramp": "FuenteRampa",
    "Pulse": "PulsoRectangular",
    "ThreePhaseSource": "FuenteTrifasica",
    "SignalGenerator": "SignalGenerator",
    "Chirp": "ChirpSignal",
    "RandomNumber": "RandomNumber",
    "UniformRandom": "UniformRandomNumber",
    "Clock": "Clock",
    "DigitalClock": "DigitalClock",
    "CounterFreeRunning": "CounterFreeRunning",
    "CounterLimited": "CounterLimited",
    "RepeatingSequence": "RepeatingSequence",
    "Ground": "Ground",
    # Math
    "Gain": "Ganancia",
    "Sum": "Suma",
    "Product": "Multiplicador",
    "Divide": "Multiplicador",  # Use Multiplicador with reciprocal gain
    "Abs": "Saturar",           # Approximate with saturation
    "MathFunction": "Ganancia",  # Fallback to gain
    "Trigonometric": "Ganancia", # Fallback to gain
    "Rounding": "Ganancia",     # Fallback to gain
    "Sqrt": "Ganancia",         # Fallback to gain
    "MinMax": "Saturar",        # Use saturation for min/max
    "Polynomial": "Ganancia",   # Fallback to gain
    "DotProduct": "Multiplicador",
    "MatrixMultiply": "MatrixMultiply",
    "Transpose": "Transpose",
    # Nonlinear
    "Saturation": "Saturar",
    "DeadZone": "DeadZone",
    "Backlash": "Backlash",
    "Quantizer": "Quantizer",
    "Relay": "Relay",
    "RateLimiter": "RateLimiterDynamic",
    # Continuous
    "Integrator": "Integrador",
    "TransferFcn": "FuncionTransferencia",
    "StateSpace": "StateSpace",
    "ZeroPole": "ZeroPole",
    "Derivative": "Derivative",
    "SecondOrderIntegrator": "SecondOrderIntegrator",
    "TransportDelay": "TransportDelay",
    # Discrete
    "UnitDelay": "UnitDelay",
    "DiscreteTransferFcn": "DiscreteTransferFcn",
    "DiscreteFilter": "DiscreteFilter",
    "DiscretePID": "DiscretePID",
    "Memory": "Memory",
    "ZeroOrderHold": "ZeroOrderHold",
    # Electrical Machines
    "DCMachine": "MaquinaCorrienteContinua",
    "SyncMachine": "MaquinaSincrona",
    "InductionMachine": "MaquinaInduccion",
    "PMSM": "MaquinaImanesPermanentes",
    # Power Electronics
    "BuckConverter": "ConvertidorBuck",
    "BoostConverter": "ConvertidorBoost",
    "BuckBoostConverter": "ConvertidorBuckBoost",
    "ThreePhaseRectifier": "RectificadorTrifasico",
    "ThreePhaseInverter": "InversorTrifasico",
    "SinglePhaseInverter": "InversorMonofasico",
    # Passive
    "Transformer": "Transformador",
    "Resistor": "Resistencia",
    "Inductor": "Inductor",
    "Capacitor": "Capacitor",
    # Control
    "PID": "PID",
    "Scope": "Scope",
    "Display": "Display",
    # Signal Routing
    "Mux": "Multiplexor",
    "Demux": "Demultiplexor",
    "Switch": "Switch",
    "MultiportSwitch": "MultiportSwitch",
    "Merge": "Merge",
    "Selector": "Selector",
    "BusCreator": "BusCreator",
    "BusSelector": "BusSelector",
    # Measurements
    "PowerMeter": "MedidorPotencia",
    "VoltageMeasurement": "MedidorPotencia",  # mapped to power meter for now
    "CurrentMeasurement": "MedidorPotencia",
    # Protection
    "OvercurrentRelay": "Relay",
    "DifferentialRelay": "Relay",
    "DistanceRelay": "Relay",
    "CircuitBreaker": "InterruptorIdeal",
    # Energy Storage
    "BatteryECM": "BateriaECM",
    "SolarPanel": "PanelSolar",
    # Logic
    "LogicalOperator": "Logico",
    "RelationalOperator": "Relacional",
    # Ports/Subsystems
    "Subsystem": "Subsystem",  # not simulated
    "Inport": "Inport",
    "Outport": "Outport",
    "Terminator": "Terminator",
    "Goto": "Goto",
    "From": "From",
}

# Mapeo inverso para compatibilidad
TYPE_MAP_LEGACY_TO_NEW = {v: k for k, v in TYPE_MAP_NEW_TO_LEGACY.items()}

# La GUI guarda parámetros en inglés; los constructores legacy esperan
# claves en español. Este mapa traduce por tipo de bloque legacy.
_LEGACY_PARAM_ALIASES = {
    "FuenteEscalon": {"value": "valor_final", "period": "t_paso", "offset": "valor_inicial"},
    "FuenteSeno": {"amplitude": "amplitud", "frequency": "frecuencia", "phase": "fase"},
    "FuenteRampa": {"slope": "pendiente", "period": "t_inicio"},
    "PulsoRectangular": {"amplitude": "amplitud", "period": "periodo", "phase": "fase"},
    "FuenteTrifasica": {"amplitude": "amplitud", "frequency": "frecuencia", "phase": "fase"},
    "Relay": {"u_max": "umbral_on", "u_min": "umbral_off"},
}


def _coef(txt):
    """Coeficientes de polinomio separados por espacios/comas/punto y coma."""
    if not txt:
        return [1.0]
    partes = [s for s in str(txt).replace(",", " ").replace(";", " ").split() if s]
    if not partes:
        raise ValueError(f"coeficientes vacíos: {txt!r}")
    try:
        return [float(s) for s in partes]
    except ValueError:
        raise ValueError(f"coeficientes inválidos: {txt!r}")


def _get_param(params: dict, key: str, default=None, legacy_key=None):
    """Obtiene parámetro probando clave nueva, legacy y default."""
    if key in params:
        return params[key]
    if legacy_key and legacy_key in params:
        return params[legacy_key]
    return default


def _normalize_id(id_val):
    """Convierte ID a string UUID compatible."""
    if isinstance(id_val, int):
        # Legacy integer ID - convert to deterministic UUID
        return str(uuid.UUID(int=id_val << 64))
    return str(id_val)


def _parse_uuid(uuid_str):
    """Parsea UUID string a objeto UUID."""
    try:
        return uuid.UUID(uuid_str)
    except (ValueError, AttributeError):
        # Fallback: generate from string
        return uuid.uuid5(uuid.NAMESPACE_DNS, str(uuid_str))


def _is_new_format(doc: dict) -> bool:
    """Detecta si el documento usa el formato nuevo (v4+)."""
    return doc.get("version", 1) >= 4


def _convert_block_new_to_legacy(block: dict) -> dict:
    """Convierte bloque formato nuevo a formato legacy para el builder."""
    # El builder espera: tipo (str legacy), nombre (str), params (dict legacy)
    new_type = block.get("block_type") or block.get("tipo")
    legacy_type = TYPE_MAP_NEW_TO_LEGACY.get(new_type, new_type)

    # Params: BlockParams -> legacy flat dict
    new_params = block.get("params", {})
    legacy_params = {}

    # Common
    # "valor" es el escalar legacy: la GUI lo expone como "value" en fuentes
    # y como "gain" en ganancias. No dejar que "gain" pise a "value" (o al
    # revés) porque BlockParams serializa ambos campos siempre.
    if legacy_type == "Ganancia" and "gain" in new_params:
        legacy_params["valor"] = new_params["gain"]
    elif "value" in new_params:
        legacy_params["valor"] = new_params["value"]
    elif "gain" in new_params:
        legacy_params["valor"] = new_params["gain"]
    if "signs" in new_params:
        legacy_params["signos"] = new_params["signs"]

    # Sources
    for k in ["amplitude", "frequency", "phase", "offset", "slope", "period", "duty"]:
        if k in new_params:
            legacy_params[k] = new_params[k]

    # Control
    for k in ["kp", "ki", "kd", "tf", "x0", "u_min", "u_max"]:
        if k in new_params:
            legacy_params[k] = new_params[k]

    # Transfer function
    if "num" in new_params:
        legacy_params["num"] = new_params["num"]
    if "den" in new_params:
        legacy_params["den"] = new_params["den"]

    # Machines
    for k in ["rs", "ls", "lm", "lr", "rr", "p", "j", "bm"]:
        if k in new_params:
            legacy_params[k] = new_params[k]
    # Alias a los nombres que espera el builder (P, J, Bm, Lm, Lls, Llr, T_f)
    for src, dst in [("ls", "Lls"), ("lr", "Llr"), ("lm", "Lm"),
                     ("p", "P"), ("j", "J"), ("bm", "Bm"),
                     ("t_friction", "T_f"), ("T_f", "T_f")]:
        if src in new_params and dst not in legacy_params:
            legacy_params[dst] = new_params[src]
    if legacy_type == "EjeMecanico":
        if "J" in legacy_params and "J_eq" not in legacy_params:
            legacy_params["J_eq"] = legacy_params["J"]
        if "Bm" in legacy_params and "Bm_eq" not in legacy_params:
            legacy_params["Bm_eq"] = legacy_params["Bm"]

    # Power electronics
    for k in ["l", "c", "r", "fsw"]:
        if k in new_params:
            legacy_params[k] = new_params[k]
    if "l" in new_params:
        legacy_params["L"] = new_params["l"]
    if "c" in new_params:
        legacy_params["C"] = new_params["c"]
    if "r" in new_params:
        legacy_params["R"] = new_params["r"]

    # Passive
    for k in ["resistance", "inductance", "capacitance"]:
        if k in new_params:
            legacy_params[k.replace("resistance", "R").replace("inductance", "L").replace("capacitance", "C")] = new_params[k]

    # Transformer
    for k in ["n1", "n2"]:
        if k in new_params:
            legacy_params[k.upper()] = new_params[k]

    # Battery
    for k in ["q_nom", "v_nom"]:
        if k in new_params:
            legacy_params[k.replace("_", "")] = new_params[k]  # Qnom, Vnom

    # Copy any extra params
    if "extra" in new_params and isinstance(new_params["extra"], dict):
        legacy_params.update(new_params["extra"])

    # Also copy any direct legacy keys that might be present
    for k, v in new_params.items():
        if k not in legacy_params:
            legacy_params[k] = v

    # Alias por tipo (ver _LEGACY_PARAM_ALIASES).
    for new_key, legacy_key in _LEGACY_PARAM_ALIASES.get(legacy_type, {}).items():
        if new_key in new_params:
            legacy_params[legacy_key] = new_params[new_key]

    return {
        "tipo": legacy_type,
        "nombre": block.get("name", block.get("nombre", "")),
        "params": legacy_params,
    }


def construir(doc):
    m = Modelo(dt=doc.get("dt", 1e-4), method=doc.get("method", 0))
    objs = {}

    is_new = _is_new_format(doc)
    # La GUI v4 escribe "blocks"/"connections"; el formato legacy
    # usa "bloques"/"conexiones". Aceptamos ambos.
    bloques = doc.get("bloques") or doc.get("blocks") or []
    conexiones = doc.get("conexiones") or doc.get("connections") or []

    if is_new:
        # Formato nuevo: blocks tienen UUIDs, block_type PascalCase
        for b in bloques:
            legacy_block = _convert_block_new_to_legacy(b)
            t = legacy_block["tipo"]
            n = legacy_block["nombre"]
            p = legacy_block["params"]
            bid = _parse_uuid(b.get("id", str(uuid.uuid4())))

            # Los Scope y Subsystem son solo visualización/estructura
            if t == "Scope" or t == "Subsystem":
                objs[str(bid)] = None
                continue

            obj = _create_block_legacy(t, n, p)
            m.add(obj)
            objs[str(bid)] = obj
    else:
        # Formato legacy (v1-v3)
        for b in bloques:
            t = b["tipo"]
            n = b["nombre"]
            p = b.get("params", {})
            bid = _normalize_id(b.get("id", 0))

            if t == "Scope" or t == "Subsystem":
                objs[bid] = None
                continue

            obj = _create_block_legacy(t, n, p)
            m.add(obj)
            objs[bid] = obj

    # En formato nuevo los puertos se referencian por UUID: construir
    # (bloque, puerto) -> índice dentro de su dirección.
    puerto_idx = {}
    if is_new:
        for b in bloques:
            bid = str(_parse_uuid(b.get("id", "")))
            i_in = i_out = 0
            for p in (b.get("ports") or []):
                pid = str(_parse_uuid(p.get("id", "")))
                if str(p.get("dir", "Output")).lower().startswith("in"):
                    puerto_idx[(bid, pid)] = i_in
                    i_in += 1
                else:
                    puerto_idx[(bid, pid)] = i_out
                    i_out += 1

    # Conexiones
    entradas_usadas = {}
    for c in conexiones:
        if is_new:
            from_bid = str(_parse_uuid(c["from_block"]))
            to_bid = str(_parse_uuid(c["to_block"]))
            from_port = str(_parse_uuid(c["from_port"]))
            to_port = str(_parse_uuid(c["to_port"]))
        else:
            from_bid = _normalize_id(c["de"][0])
            to_bid = _normalize_id(c["a"][0])
            from_port = str(c["de"][1])
            to_port = str(c["a"][1])

        o = objs.get(from_bid)
        d = objs.get(to_bid)
        if o is None or d is None:
            continue

        if is_new:
            i = puerto_idx.get((from_bid, from_port))
            j = puerto_idx.get((to_bid, to_port))
            if i is None or j is None:
                print(
                    f"aviso: conexión con puerto desconocido {from_bid}:{from_port}"
                    f" -> {to_bid}:{to_port}",
                    file=sys.stderr,
                )
                continue
        else:
            i = int(from_port)
            j = int(to_port)
        entradas_usadas.setdefault(to_bid, set()).add(j)

        m.conectar(o.puerto_salida(i), d.puerto_entrada(j))

    # Completar entradas sin conectar con fuentes de cero
    for bid, b_obj in objs.items():
        if b_obj is None:
            continue
        n_opc = getattr(b_obj, "opcionales", 0)
        usadas = entradas_usadas.get(bid, set())
        for j in range(max(0, b_obj.n_in - n_opc)):
            if j in usadas:
                continue
            cero = m.add(FuenteConstante(f"_cero_{b_obj.nombre}_{j}", 0.0))
            m.conectar(cero.salida, b_obj.puerto_entrada(j))
            print(f"aviso: {b_obj.nombre!r} entrada {j} sin conectar -> 0", file=sys.stderr)

    return m, objs


def _sample_time(p):
    for key in ("Ts", "ts", "sample_time"):
        if key in p and p[key] is not None:
            return float(p[key])
    return 0.0


def _create_block_legacy(t, n, p):
    """Crea bloque usando nombres legacy (igual que runner.py original)."""
    # --- Fuentes ---
    if t == "FuenteConstante":
        return FuenteConstante(n, p.get("valor", 0.0))
    elif t == "FuenteEscalon":
        return FuenteEscalon(n, p.get("valor_final", 1.0), p.get("t_paso", 0.0), p.get("valor_inicial", 0.0))
    elif t == "FuenteRampa":
        return FuenteRampa(n, p.get("pendiente", 1.0), p.get("t_inicio", 0.0), p.get("offset", 0.0))
    elif t == "FuenteSeno":
        return FuenteSeno(n, p.get("amplitud", 1.0), p.get("frecuencia", 1.0), p.get("fase", 0.0), p.get("offset", 0.0))
    elif t == "FuenteTrifasica":
        return FuenteTrifasica(n, p.get("amplitud", 1.0), p.get("frecuencia", 50.0), p.get("fase", 0.0), p.get("t_ramp", 0.0))
    elif t == "FuenteTabla":
        return FuenteTabla(n, p.get("tabla"))
    elif t == "FuenteCSV":
        return FuenteCSV(n, p.get("archivo"))
    elif t == "SignalGenerator":
        return SignalGenerator(n, p.get("freq", 1.0), p.get("amplitude", 1.0),
                               p.get("offset", 0.0), p.get("phase", 0.0))
    elif t == "ChirpSignal":
        return ChirpSignal(n, p.get("f_inicial", 1.0), p.get("t_objetivo", 10.0),
                           p.get("f_final", 10.0), p.get("sweep_method", "linear"),
                           p.get("Ts", 0.0))
    elif t == "RandomNumber":
        return RandomNumber(n, p.get("seed", 0), p.get("Ts", 0.0))
    elif t == "UniformRandomNumber":
        return UniformRandomNumber(n, p.get("seed", 0), p.get("Ts", 0.0))
    elif t == "DigitalClock":
        return DigitalClock(n, p.get("sample_time", 0.0))
    elif t == "CounterFreeRunning":
        return CounterFreeRunning(n, p.get("n_bits", 16), p.get("sample_time", 0.0))
    elif t == "CounterLimited":
        return CounterLimited(n, p.get("upper_limit", 0), p.get("sample_time", 0.0))
    elif t == "RepeatingSequence":
        return RepeatingSequence(n, p.get("vectory"), p.get("period", 1.0),
                                 p.get("t_contained", 1.0))
    elif t == "RepeatingSequenceInterpolated":
        return RepeatingSequenceInterpolated(n, p.get("vectory"), p.get("period", 1.0),
                                             p.get("t_contained", 1.0))
    elif t == "RepeatingSequenceStair":
        return RepeatingSequenceStair(n, p.get("vectory"), p.get("period", 1.0),
                                      p.get("t_contained", 1.0))
    elif t == "Ground":
        return Ground(n)
    elif t == "FalloProgramado":
        return FalloProgramado(n, p.get("inicio", 0.0), p.get("duracion", 0.0), p.get("entonces", 0.0), p.get("sino", 0.0))
    elif t == "FalloEvento":
        return FalloEvento(n, p.get("evento"), p.get("inicio", 0.0))
    # --- Operaciones ---
    elif t == "Ganancia":
        return Ganancia(n, p.get("valor", 1.0))
    elif t == "Suma":
        signos = tuple(1.0 if c == "+" else -1.0 for c in p.get("signos", "+-") if c in "+-")
        return Suma(n, signos or (1.0, -1.0))
    elif t == "Multiplicador":
        return Multiplicador(n)
    elif t == "Saturar":
        return Saturar(n, p.get("u_min", -1.0), p.get("u_max", 1.0))
    elif t == "SaturarVectorial":
        return SaturarVectorial(n, p.get("u_min", -1.0), p.get("u_max", 1.0))
    elif t == "Relay":
        return Relay(n, p.get("umbral_on", 1.0), p.get("umbral_off", 0.0), p.get("salida_on", 1.0), p.get("salida_off", 0.0))
    elif t == "PulsoRectangular":
        return PulsoRectangular(n, p.get("amplitud", 1.0), p.get("periodo", 1.0), p.get("duty", 0.5), p.get("fase", 0.0), p.get("offset", 0.0))
    elif t == "Display":
        return Display(n, p.get("formato", "%.4g"))
    # --- Control ---
    elif t == "Integrador":
        return Integrador(n, p.get("x0", 0.0))
    elif t == "FuncionTransferencia":
        return FuncionTransferencia(n, _coef(p.get("num", "1")), _coef(p.get("den", "1 1")),
                                    Ts=_sample_time(p), t_offset=p.get("t_offset", 0.0))
    elif t == "PID":
        return PID(n, p.get("kp", 1.0), p.get("ki", 0.0), p.get("kd", 0.0), p.get("tf", 0.0),
                   p.get("u_min", -1e12), p.get("u_max", 1e12),
                   Ts=_sample_time(p), t_offset=p.get("t_offset", 0.0))
    # --- Transformadas ---
    elif t == "Clarke":
        return Clarke(n)
    elif t == "InvClarke":
        return InvClarke(n)
    elif t == "Park":
        return Park(n)
    elif t == "InvPark":
        return InvPark(n)
    elif t == "TransformadaQD":
        return TransformadaQD(n)
    # --- Potencia ---
    elif t == "ConvertidorBuck":
        return ConvertidorBuck(n, p.get("L"), p.get("C"), p.get("R"))
    elif t == "ConvertidorBoost":
        return ConvertidorBoost(n, p.get("L"), p.get("C"), p.get("R"), p.get("estados_iniciales", None))
    elif t == "BoostConBateriaMNA":
        return BoostConBateriaMNA(n, L=p.get("L", 1.5e-3), C=p.get("C", 470e-6), Vbat_nom=p.get("Vbat_nom", 36.0), R_bat=p.get("R_bat", 0.018), Q_bat=p.get("Q_bat", 20.0), SOC_init=p.get("SOC_init", 50.0), R_load=p.get("R_load", 1e6), fsw=p.get("fsw", 20000.0), dt=p.get("dt", 1e-4), estados_iniciales=p.get("estados_iniciales", None))
    elif t == "ConvertidorBuckBoost":
        return ConvertidorBuckBoost(n, p.get("L"), p.get("C"), p.get("R"))
    elif t == "RectificadorTrifasico":
        return RectificadorTrifasico(n, p.get("C"), p.get("R"), p.get("Rint", 1e-3))
    elif t == "InversorTrifasico":
        return InversorTrifasico(n)
    elif t == "InversorMonofasico":
        return InversorMonofasico(n)
    elif t == "CargaRLTrifasica":
        return CargaRLTrifasica(n, p.get("R"), p.get("L"))
    elif t == "CargaPQTrifasica":
        return CargaPQTrifasica(n, p.get("P"), p.get("Q"))
    elif t == "CargaPQMonofasica":
        return CargaPQMonofasica(n, p.get("P"), p.get("Q"))
    elif t == "Transformador":
        return Transformador(n, p.get("N1"), p.get("N2"), p.get("R"), p.get("Xm"))
    elif t == "Resistencia":
        return Resistencia(n, p.get("R"))
    elif t == "Inductor":
        return Inductor(n, p.get("L"))
    elif t == "Capacitor":
        return Capacitor(n, p.get("C"))
    elif t == "Bateria":
        return Bateria(n, tipo=p.get("tipo", "plomo_acido"), Vnom=p.get("Vnom"), Qrated=p.get("Qrated"), SOCinit=p.get("SOCinit", 100.0), R=p.get("R"), tau=p.get("tau", 30.0), eta_c=p.get("eta_c", 1.0), histeresis=p.get("histeresis", False), termica=p.get("termica", True), C_th=p.get("C_th", 30000.0), R_th=p.get("R_th", 0.3), alpha=p.get("alpha", 0.0035), T_amb=p.get("T_amb", 25.0))
    elif t == "BateriaECM":
        return BateriaECM(n, p.get("Q_nom", 60.0), p.get("V_nom", 3.65), p.get("V_min_cell", 2.5), p.get("V_max_cell", 4.2), p.get("R0", 0.8e-3), p.get("R1", 0.5e-3), p.get("C1", 8000.0), p.get("R2", 0.3e-3), p.get("C2", 80000.0), p.get("N_series", 96), p.get("N_parallel", 2))
    elif t == "PanelSolar":
        return PanelSolar(n, p.get("Voc"), p.get("Isc"), p.get("Vmp"), p.get("Imp"))
    elif t == "GeneradorPWM":
        return GeneradorPWM(n, p.get("f"), p.get("Vmax"), p.get("fase"))
    elif t == "GeneradorSPWM":
        return GeneradorSPWM(n, p.get("f"), p.get("Vmax"), p.get("mod"), p.get("fase"))
    elif t == "GeneradorSVPWM":
        return GeneradorSVPWM(n, p.get("f"), p.get("Vmax"), p.get("mod"), p.get("fase"))
    # --- Mediciones ---
    elif t == "MedidorPotencia":
        return MedidorPotencia(n, fases=p.get("fases", p.get("fases", 3)), con_Q=p.get("con_Q", p.get("con_q", True)))
    elif t == "MaquinaPMAC" or t == "MaquinaImanesPermanentes":
        return MaquinaImanesPermanentes(n, p.get("rs", p.get("rs", 0.5)), p.get("Ld", p.get("Ld", 0.05)), p.get("Lq", p.get("Lq", 0.05)), p.get("lam_m", p.get("lam_m", 0.1)), p.get("P", p.get("P", 4.0)), p.get("J", p.get("J", 0.001)), p.get("Bm", p.get("Bm", 0.0)), p.get("th_inicial", p.get("th_inicial", 0.0)), p.get("mecanica_interna", True))
    elif t == "MaquinaCC" or t == "MaquinaCorrienteContinua":
        return MaquinaCorrienteContinua(n, p.get("r_a", p.get("ra", 1.0)), p.get("L_a", p.get("La", 0.01)), p.get("r_f", p.get("rf", 100.0)), p.get("L_f", p.get("Lf", 0.1)), p.get("L_AF", p.get("LAF", 0.5)), p.get("J", 0.001), p.get("Bm", 0.0), p.get("mecanica_interna", True), T_f=p.get("T_f", 0.0))
    elif t == "MaquinaInduccion":
        return MaquinaInduccion(n, p.get("rs", 12.45), p.get("rr", 9.58), p.get("Lm", 0.415), p.get("Lls", p.get("Ls", 0.04)), p.get("Llr", p.get("Lr", 0.04)), p.get("P", 4.0), p.get("J", 0.0022), p.get("Bm", 0.0005), p.get("w_frame", 0.0), p.get("mecanica_interna", True), p.get("estados_iniciales", None), T_f=p.get("T_f", 0.0))
    elif t == "MaquinaSincrona":
        return MaquinaSincrona(n, p.get("rs", 0.5), p.get("rfd", 0.01), p.get("rkq1", 0.01), p.get("rkq2", 0.01), p.get("rkd", 0.01), p.get("Lls", p.get("Ls", 0.05)), p.get("Lmq", p.get("Lmq", 0.05)), p.get("Llkq1", p.get("Llkq1", 0.05)), p.get("Llkq2", p.get("Llkq2", 0.05)), p.get("Lmd", p.get("Lmd", 0.05)), p.get("Llf", p.get("Lf", 0.05)), p.get("Llkd", p.get("Llkd", 0.05)), p.get("P", 4.0), p.get("J", 0.001), p.get("Bm", 0.0), p.get("th_inicial", 0.0), p.get("mecanica_interna", True))
    elif t == "MaquinaDCPM" or t == "MaquinaDCImanesPermanentes":
        return MaquinaDCImanesPermanentes(n, p.get("r_a", p.get("ra", 0.295)), p.get("L_a", p.get("La", 0.000436)), p.get("Kt", p.get("km", 0.1098)), p.get("J", 0.0022), p.get("Bm", 0.0005), p.get("mecanica_interna", True), p.get("estados_iniciales", None), T_f=p.get("T_f", 0.0))
    elif t == "EjeMecanico":
        return EjeMecanico(n, p.get("n_maquinas", 2), p.get("J_eq", 0.1), p.get("Bm_eq", 0.0), p.get("wm_init", 0.0), p.get("th_init", 0.0), T_f=p.get("T_f", 0.0))
    # --- Puertos ---
    elif t == "Clarke":
        return Clarke(n)
    elif t == "InvClarke":
        return InvClarke(n)
    elif t == "Park":
        return Park(n)
    elif t == "InvPark":
        return InvPark(n)
    elif t == "TransformadaQD":
        return TransformadaQD(n)
    # --- Interruptores ---
    elif t == "InterruptorIdeal":
        return InterruptorIdeal(n, p.get("R_on", 1e-3), p.get("R_off", 1e6))
    elif t == "DiodoIdeal":
        return DiodoIdeal(n, p.get("R_on", 1e-3), p.get("R_off", 1e6), p.get("V_f", 0.0), p.get("histeresis", 1e-3))
    # --- Puentes ---
    elif t == "PuenteInversorTrifasico":
        return PuenteInversorTrifasico(n, p.get("promediado", False))
    elif t == "PuenteInversorMonofasico":
        return PuenteInversorMonofasico(n, p.get("promediado", False))
    # --- Múltiplexores ---
    elif t == "Multiplexor":
        return Multiplexor(n, p.get("n_canales", 2))
    elif t == "Demultiplexor":
        return Demultiplexor(n, p.get("n_canales", 2), p.get("entrada"))
    # --- Tablas ---
    elif t == "Tabla1D":
        return Tabla1D(n, p.get("puntos_x"), p.get("valores_y"))
    elif t == "Tabla2D":
        return Tabla2D(n, p.get("puntos_x"), p.get("puntos_y"), p.get("tabla"))
    elif t == "Tabla3D":
        return Tabla3D(n, p.get("puntos_x"), p.get("puntos_y"), p.get("puntos_z"), p.get("tabla"))
    # --- Lógica ---
    elif t == "Logico":
        return Logico(n, p.get("opcion", "AND"), p.get("n_entradas", 2), p.get("umbral", 0.5))
    elif t == "Relacional":
        return Relacional(n, p.get("opcion", "<"), p.get("tol", 0.0))
    # --- Límites ---
    elif t == "LimitadorRapidez":
        return LimitadorRapidez(n, p.get("subida", 1.0), p.get("bajada", 1.0), p.get("valor_inicial", 0.0))
    elif t == "RetenedorDisparado":
        return RetenedorDisparado(n, p.get("umbral", 0.5), p.get("valor_inicial", 0.0))
    elif t == "MaquinaEstados":
        return MaquinaEstados(n, p.get("n_estados"), p.get("n_entradas"), p.get("transiciones"), p.get("estado_inicial", 0))
    # --- Filtros ---
    elif t == "FiltroPasoBajo":
        return FiltroPasoBajo(n, p.get("fc"), p.get("zeta", 0.7071), p.get("orden", 2))
    elif t == "FiltroPasoAlto":
        return FiltroPasoAlto(n, p.get("fc"), p.get("zeta", 0.7071), p.get("orden", 2))
    elif t == "FiltroNotch":
        return FiltroNotch(n, p.get("fn"), p.get("zeta", 0.3))
    # --- Mecánica ---
    elif t == "MasaTermica":
        return MasaTermica(n, p.get("C_th"), n_entradas=p.get("n_entradas"), T_inicial=p.get("T_inicial", 0.0))
    elif t == "ResistenciaTermica":
        return ResistenciaTermica(n, p.get("R"))
    elif t == "Engranaje":
        return Engranaje(n, p.get("relacion", 1.0))
    elif t == "EjeFlexible":
        return EjeFlexible(n, p.get("k"), p.get("c"), p.get("delta0"), p.get("x0"))
    # --- Misceláneos ---
    elif t == "PLLTrifasico":
        return PLLTrifasico(n, p.get("Kp", 10.0), p.get("Ki", 100.0), p.get("f_ff", 50.0), p.get("theta0", 0.0))
    elif t == "Vehiculo":
        return Vehiculo(n, mass=p.get("mass", 1800.0), Cd=p.get("Cd", 0.28), A_frontal=p.get("A_frontal", 2.3), Crr=p.get("Crr", 0.01), rho_air=p.get("rho_air", 1.225), g=p.get("g", 9.81), gear_ratio_total=p.get("gear_ratio_total", 8.0), wheel_radius=p.get("wheel_radius", 0.33), gear_efficiency=p.get("gear_efficiency", 0.95), regen_eff=p.get("regen_eff", 0.7), ref_timescale=p.get("ref_timescale", 10.0))
    # --- New Sources ---
    elif t == "Clock":
        return Clock(n, decimation=p.get("decimation", 1.0), Ts=p.get("Ts", 0.0))
    elif t == "DigitalClock":
        return DigitalClock(n, sample_time=p.get("sample_time", 0.0))
    elif t == "ChirpSignal":
        return ChirpSignal(n, f_inicial=p.get("f_inicial", 1.0), t_objetivo=p.get("t_objetivo", 10.0), f_final=p.get("f_final", 10.0), sweep_method=p.get("sweep_method", "linear"), Ts=p.get("Ts", 0.0))
    elif t == "RandomNumber":
        return RandomNumber(n, mean=p.get("mean", 0.0), variance=p.get("variance", 1.0), seed=p.get("seed", 0), Ts=p.get("Ts", 0.0))
    elif t == "UniformRandomNumber":
        return UniformRandomNumber(n, minimum=p.get("minimum", 0.0), maximum=p.get("maximum", 1.0), seed=p.get("seed", 0), Ts=p.get("Ts", 0.0))
    elif t == "CounterFreeRunning":
        return CounterFreeRunning(n, num_bits=p.get("num_bits", 32), Ts=p.get("Ts", 0.0))
    elif t == "CounterLimited":
        return CounterLimited(n, upper_limit=p.get("upper_limit", 255), Ts=p.get("Ts", 0.0))
    elif t == "SignalGenerator":
        return SignalGenerator(n, wave_form=p.get("wave_form", "sine"), amplitude=p.get("amplitude", 1.0), frequency=p.get("frequency", 1.0), units=p.get("units", "rad"), samples_per_period=p.get("samples_per_period", 10), Ts=p.get("Ts", 0.0))
    elif t == "WaveformGenerator":
        return WaveformGenerator(n, output_signal=p.get("output_signal", "sine"), amplitude=p.get("amplitude", 1.0), frequency=p.get("frequency", 1.0), expression=p.get("expression", ""), Ts=p.get("Ts", 0.0))
    elif t == "RepeatingSequence":
        return RepeatingSequence(n, time_values=p.get("time_values", [0.0, 1.0]), output_values=p.get("output_values", [0.0, 1.0]), Ts=p.get("Ts", 0.0))
    elif t == "RepeatingSequenceInterpolated":
        return RepeatingSequenceInterpolated(n, time_values=p.get("time_values", [0.0, 1.0]), output_values=p.get("output_values", [0.0, 1.0]), lookup_method=p.get("lookup_method", "linear"), Ts=p.get("Ts", 0.0))
    elif t == "RepeatingSequenceStair":
        return RepeatingSequenceStair(n, time_values=p.get("time_values", [0.0, 1.0]), output_values=p.get("output_values", [0.0, 1.0]), Ts=p.get("Ts", 0.0))
    elif t == "Ground":
        return Ground(n)
    elif t == "EnumeratedConstant":
        return EnumeratedConstant(n, value=p.get("value", 0), data_type=p.get("data_type", "int32"))
    # --- New Math Operations ---
    elif t == "MatrixMultiply":
        return MatrixMultiply(n, multiplication=p.get("multiplication", "Matrix"))
    elif t == "CrossProduct":
        return CrossProduct(n)
    elif t == "HermitianTranspose":
        return HermitianTranspose(n)
    elif t == "Transpose":
        return Transpose(n)
    elif t == "MatrixConcatenate":
        return MatrixConcatenate(n, num_inputs=p.get("num_inputs", 2), mode=p.get("mode", "Vector"), concat_dim=p.get("concat_dim", 1))
    elif t == "VectorConcatenate":
        return VectorConcatenate(n, num_inputs=p.get("num_inputs", 2), mode=p.get("mode", "Vector"))
    elif t == "MatrixSum":
        return MatrixSum(n, sum_over=p.get("sum_over", "All"), dimension=p.get("dimension", 0))
    # --- New Continuous ---
    elif t == "StateSpace":
        return StateSpace(n, A=p.get("A"), B=p.get("B"), C=p.get("C"), D=p.get("D"), x0=p.get("x0"), Ts=p.get("Ts", 0.0))
    elif t == "ZeroPole":
        return ZeroPole(n, zeros=p.get("zeros", []), poles=p.get("poles", []), gain=p.get("gain", 1.0))
    elif t == "TransportDelay":
        return TransportDelay(n, delay_time=p.get("delay_time", 1.0), initial_output=p.get("initial_output", 0.0), initial_buffer_size=p.get("initial_buffer_size", 1024), use_fixed_buffer=p.get("use_fixed_buffer", True), pade_order=p.get("pade_order", 0))
    elif t == "VariableTimeDelay":
        return VariableTimeDelay(n, max_delay=p.get("max_delay", 1.0), initial_buffer_size=p.get("initial_buffer_size", 1024), use_fixed_buffer=p.get("use_fixed_buffer", True), pade_order=p.get("pade_order", 0))
    elif t == "VariableTransportDelay":
        return VariableTransportDelay(n, max_delay=p.get("max_delay", 1.0), initial_buffer_size=p.get("initial_buffer_size", 1024), use_fixed_buffer=p.get("use_fixed_buffer", True), pade_order=p.get("pade_order", 0))
    elif t == "Derivative":
        return Derivative(n)
    elif t == "SecondOrderIntegrator":
        return SecondOrderIntegrator(n, initial_position=p.get("initial_position", 0.0), initial_velocity=p.get("initial_velocity", 0.0), limit_x=p.get("limit_x", False), upper_limit_x=p.get("upper_limit_x", 1.0), lower_limit_x=p.get("lower_limit_x", -1.0), limit_dxdt=p.get("limit_dxdt", False), upper_limit_dxdt=p.get("upper_limit_dxdt", 1.0), lower_limit_dxdt=p.get("lower_limit_dxdt", -1.0))
    elif t == "FirstOrderHold":
        return FirstOrderHold(n, sample_time=p.get("sample_time", 0.0))
    # --- New Discrete ---
    elif t == "UnitDelay":
        return UnitDelay(n, initial_condition=p.get("initial_condition", 0.0), sample_time=p.get("sample_time", 0.0))
    elif t == "Delay":
        return Delay(n, delay_length=p.get("delay_length", 1), initial_condition=p.get("initial_condition", 0.0), sample_time=p.get("sample_time", 0.0), circular_buffer=p.get("circular_buffer", True), prevent_feedthrough=p.get("prevent_feedthrough", False))
    elif t == "TappedDelay":
        return TappedDelay(n, num_delays=p.get("num_delays", 4), delay_order=p.get("delay_order", "Oldest"), sample_time=p.get("sample_time", 0.0), include_current=p.get("include_current", False))
    elif t == "ResettableDelay":
        return ResettableDelay(n, delay_length=p.get("delay_length", 1), initial_condition=p.get("initial_condition", 0.0), sample_time=p.get("sample_time", 0.0))
    elif t == "VariableIntegerDelay":
        return VariableIntegerDelay(n, max_delay=p.get("max_delay", 10), initial_condition=p.get("initial_condition", 0.0), sample_time=p.get("sample_time", 0.0))
    elif t == "DiscreteTimeIntegrator":
        return DiscreteTimeIntegrator(n, method=p.get("method", "Forward"), gain=p.get("gain", 1.0), initial_condition=p.get("initial_condition", 0.0), limit_output=p.get("limit_output", False), upper_sat=p.get("upper_sat", 1.0), lower_sat=p.get("lower_sat", -1.0), sample_time=p.get("sample_time", 0.0))
    elif t == "DiscreteTransferFcn":
        return DiscreteTransferFcn(n, num=p.get("num", [1.0]), den=p.get("den", [1.0, 1.0]), initial_states=p.get("initial_states"), sample_time=p.get("sample_time", 0.0))
    elif t == "DiscreteFilter":
        return DiscreteFilter(n, num=p.get("num", [1.0]), den=p.get("den", [1.0, 1.0]), initial_states=p.get("initial_states"), sample_time=p.get("sample_time", 0.0))
    elif t == "DiscreteFIRFilter":
        return DiscreteFIRFilter(n, coefficients=p.get("coefficients", [1.0]), sample_time=p.get("sample_time", 0.0))
    elif t == "DiscretePID":
        return DiscretePID(n, Kp=p.get("Kp", 1.0), Ki=p.get("Ki", 0.0), Kd=p.get("Kd", 0.0), Tf=p.get("Tf", 0.0), u_min=p.get("u_min", -1e12), u_max=p.get("u_max", 1e12), sample_time=p.get("sample_time", 0.0))
    elif t == "DiscreteStateSpace":
        return DiscreteStateSpace(n, A=p.get("A"), B=p.get("B"), C=p.get("C"), D=p.get("D"), x0=p.get("x0"), sample_time=p.get("sample_time", 0.0))
    elif t == "DiscreteZeroPole":
        return DiscreteZeroPole(n, zeros=p.get("zeros", []), poles=p.get("poles", []), gain=p.get("gain", 1.0), sample_time=p.get("sample_time", 0.0))
    elif t == "Difference":
        return Difference(n, sample_time=p.get("sample_time", 0.0))
    elif t == "DiscreteDerivative":
        return DiscreteDerivative(n, gain=p.get("gain", 1.0), initial_condition=p.get("initial_condition", 0.0), sample_time=p.get("sample_time", 0.0))
    elif t == "Memory":
        return Memory(n, initial_condition=p.get("initial_condition", 0.0), inherit_sample_time=p.get("inherit_sample_time", True))
    elif t == "ZeroOrderHold":
        return ZeroOrderHold(n, sample_time=p.get("sample_time", 0.0))
    elif t == "TransferFcnFirstOrder":
        return TransferFcnFirstOrder(n, pole=p.get("pole", -1.0), sample_time=p.get("sample_time", 0.0))
    elif t == "TransferFcnLeadLag":
        return TransferFcnLeadLag(n, zero=p.get("zero", -1.0), pole=p.get("pole", -1.0), sample_time=p.get("sample_time", 0.0))
    elif t == "TransferFcnRealZero":
        return TransferFcnRealZero(n, zero=p.get("zero", -1.0), sample_time=p.get("sample_time", 0.0))
    elif t == "PropagationDelay":
        return PropagationDelay(n, initial_output=p.get("initial_output", 0.0), fixed_intervals=p.get("fixed_intervals", False), sample_time=p.get("sample_time", 0.0))
    # --- New Discontinuities ---
    elif t == "DeadZone":
        return DeadZone(n, lower_limit=p.get("lower_limit", -0.5), upper_limit=p.get("upper_limit", 0.5))
    elif t == "DeadZoneDynamic":
        return DeadZoneDynamic(n)
    elif t == "Backlash":
        return Backlash(n, deadband_width=p.get("deadband_width", 1.0), initial_output=p.get("initial_output", 0.0))
    elif t == "CoulombFriction":
        return CoulombFriction(n, coulomb_value=p.get("coulomb_value", 1.0), viscous_coeff=p.get("viscous_coeff", 0.0), offset=p.get("offset", 0.0))
    elif t == "Quantizer":
        return Quantizer(n, quantization_interval=p.get("quantization_interval", 0.5))
    elif t == "RateLimiterDynamic":
        return RateLimiterDynamic(n)
    elif t == "PWMBlock":
        return PWMBlock(n, frequency=p.get("frequency", 1000.0), amplitude=p.get("amplitude", 1.0))
    elif t == "VariablePulseGenerator":
        return VariablePulseGenerator(n, frequency=p.get("frequency", 1000.0), amplitude=p.get("amplitude", 1.0))
    elif t == "WrapToZero":
        return WrapToZero(n, threshold=p.get("threshold", 1.0), wrapped_value=p.get("wrapped_value", 0.0))
    elif t == "HitCrossing":
        return HitCrossing(n, offset=p.get("offset", 0.0), direction=p.get("direction", "either"), show_output=p.get("show_output", False))
    # --- New Logic & Bit Operations ---
    elif t == "BitwiseOperator":
        return BitwiseOperator(n, operator=p.get("operator", "AND"), num_inputs=p.get("num_inputs", 2), bit_mask=p.get("bit_mask", 0), use_bit_mask=p.get("use_bit_mask", False), treat_as_single_bit=p.get("treat_as_single_bit", True))
    elif t == "BitClear":
        return BitClear(n, bit_index=p.get("bit_index", 0))
    elif t == "BitSet":
        return BitSet(n, bit_index=p.get("bit_index", 0))
    elif t == "BitToIntegerConverter":
        return BitToIntegerConverter(n, bits_per_integer=p.get("bits_per_integer", 8), bit_order=p.get("bit_order", "MSB"))
    elif t == "IntegerToBitConverter":
        return IntegerToBitConverter(n, bits_per_integer=p.get("bits_per_integer", 8), bit_order=p.get("bit_order", "MSB"))
    elif t == "ExtractBits":
        return ExtractBits(n, mode=p.get("mode", "Range"), bit_start=p.get("bit_start", 0), bit_end=p.get("bit_end", 7))
    elif t == "ShiftArithmetic":
        return ShiftArithmetic(n, bits_to_shift=p.get("bits_to_shift", 1), binary_points=p.get("binary_points", 0), shift_from_dialog=p.get("shift_from_dialog", True))
    elif t == "CombinatorialLogic":
        return CombinatorialLogic(n, truth_table=p.get("truth_table", [[0, 0], [1, 1]]))
    elif t == "CompareToConstant":
        return CompareToConstant(n, operator=p.get("operator", "<"), constant=p.get("constant", 0.0), tolerance=p.get("tolerance", 0.0))
    elif t == "CompareToZero":
        return CompareToZero(n, operator=p.get("operator", "<"), tolerance=p.get("tolerance", 0.0))
    elif t == "DetectChange":
        return DetectChange(n, initial_condition=p.get("initial_condition", 0.0))
    elif t == "DetectDecrease":
        return DetectDecrease(n, initial_condition=p.get("initial_condition", 0.0))
    elif t == "DetectFallNegative":
        return DetectFallNegative(n, initial_condition=p.get("initial_condition", 0.0))
    elif t == "DetectFallNonpositive":
        return DetectFallNonpositive(n, initial_condition=p.get("initial_condition", 0.0))
    elif t == "DetectIncrease":
        return DetectIncrease(n, initial_condition=p.get("initial_condition", 0.0))
    elif t == "DetectRiseNonnegative":
        return DetectRiseNonnegative(n, initial_condition=p.get("initial_condition", 0.0))
    elif t == "DetectRisePositive":
        return DetectRisePositive(n, initial_condition=p.get("initial_condition", 0.0))
    elif t == "IntervalTest":
        return IntervalTest(n, lower_limit=p.get("lower_limit", -1.0), upper_limit=p.get("upper_limit", 1.0), interval=p.get("interval", "closed"))
    elif t == "IntervalTestDynamic":
        return IntervalTestDynamic(n, interval=p.get("interval", "closed"))
    # --- New Signal Routing ---
    elif t == "Switch":
        return Switch(n, criteria=p.get("criteria", "u2 >= threshold"), threshold=p.get("threshold", 0.0))
    elif t == "MultiportSwitch":
        return MultiportSwitch(n, num_data_ports=p.get("num_data_ports", 2), data_port_order=p.get("data_port_order", "Zero-based"))
    elif t == "Merge":
        return Merge(n, num_inputs=p.get("num_inputs", 2), initial_output=p.get("initial_output", 0.0))
    elif t == "Selector":
        return Selector(n, num_dims=p.get("num_dims", 1), index_option=p.get("index_option", "Index vector"), index=p.get("index"), output_size=p.get("output_size"), input_port_size=p.get("input_port_size"))
    elif t == "IndexVector":
        return IndexVector(n, num_input_ports=p.get("num_input_ports", 2), index_mode=p.get("index_mode", "Zero-based"))
    elif t == "ManualSwitch":
        return ManualSwitch(n)
    elif t == "Goto":
        return Goto(n, tag=p.get("tag", "default"), visibility=p.get("visibility", "local"))
    elif t == "From":
        return From(n, tag=p.get("tag", "default"), visibility=p.get("visibility", "local"))
    elif t == "GotoTagVisibility":
        return GotoTagVisibility(n, tag=p.get("tag", "default"), visibility=p.get("visibility", "local"))
    elif t == "BusCreator":
        return BusCreator(n, num_inputs=p.get("num_inputs", 2), inherit_bus=p.get("inherit_bus", False), nonvirtual=p.get("nonvirtual", False))
    elif t == "BusSelector":
        return BusSelector(n, num_outputs=p.get("num_outputs", 2))
    elif t == "BusAssignment":
        return BusAssignment(n, num_assigned=p.get("num_assigned", 1))
    elif t == "DataStoreMemory":
        return DataStoreMemory(n, name=p.get("name", "store"), initial_value=p.get("initial_value", 0.0))
    elif t == "DataStoreRead":
        return DataStoreRead(n, name=p.get("name", "store"))
    elif t == "DataStoreWrite":
        return DataStoreWrite(n, name=p.get("name", "store"))
    elif t == "StateReader":
        return StateReader(n, state_owner=p.get("state_owner", ""), state_name=p.get("state_name", ""))
    elif t == "StateWriter":
        return StateWriter(n, state_owner=p.get("state_owner", ""), state_name=p.get("state_name", ""))
    elif t == "ParameterWriter":
        return ParameterWriter(n)
    elif t == "VariantSource":
        return VariantSource(n, num_choices=p.get("num_choices", 2))
    elif t == "VariantSink":
        return VariantSink(n, num_choices=p.get("num_choices", 2))
    # --- New Lookup Tables ---
    elif t == "DirectLookupTable":
        return DirectLookupTable(n, table_data=p.get("table_data", [[0.0]]), num_dims=p.get("num_dims", 1), input_select=p.get("input_select", "Element"))
    elif t == "InterpolationUsingPrelookup":
        return InterpolationUsingPrelookup(n, table_data=p.get("table_data", [[0.0]]), num_dims=p.get("num_dims", 1), method=p.get("method", "linear"))
    elif t == "LookupTableDynamic":
        return LookupTableDynamic(n)
    elif t == "Prelookup":
        return Prelookup(n, breakpoints=p.get("breakpoints", [0.0, 1.0]), output_selection=p.get("output_selection", "Index and fraction"))
    elif t == "SineLookup":
        return SineLookup(n)
    # --- New Sinks ---
    elif t == "ToWorkspace":
        return ToWorkspace(n, var_name=p.get("var_name", "out"), limit_data_points=p.get("limit_data_points", -1), decimation=p.get("decimation", 1), save_format=p.get("save_format", "StructureWithTime"))
    elif t == "ToFile":
        return ToFile(n, file_name=p.get("file_name", "output.mat"), var_name=p.get("var_name", "out"), decimation=p.get("decimation", 1), save_format=p.get("save_format", "StructureWithTime"))
    elif t == "Outport":
        return Outport(n, port_number=p.get("port_number", 1))
    elif t == "Terminator":
        return Terminator(n)
    elif t == "StopSimulation":
        return StopSimulation(n)
    elif t == "Record":
        return Record(n)
    # --- New Matrix Operations ---
    elif t == "IdentityMatrix":
        return IdentityMatrix(n, size=p.get("size", 3))
    # --- User-Defined Functions ---
    elif t == "MATLABFunction":
        return MATLABFunction(n, num_inputs=p.get("num_inputs", 1), num_outputs=p.get("num_outputs", 1))
    elif t == "CFunction":
        return CFunction(n, num_inputs=p.get("num_inputs", 1), num_outputs=p.get("num_outputs", 1))
    elif t == "SFunction":
        return SFunction(n, num_inputs=p.get("num_inputs", 1), num_outputs=p.get("num_outputs", 1))
    elif t == "SimulinkFunction":
        return SimulinkFunction(n, num_inputs=p.get("num_inputs", 1), num_outputs=p.get("num_outputs", 1))
    elif t == "InterpretedMATLABFunction":
        return InterpretedMATLABFunction(n, matlab_fcn=p.get("matlab_fcn", "sin"), output_dims=p.get("output_dims", 1), output_signal_type=p.get("output_signal_type", "auto"))
    elif t == "CCaller":
        return CCaller(n, num_inputs=p.get("num_inputs", 1), num_outputs=p.get("num_outputs", 1))
    elif t == "Level2SFunction":
        return Level2SFunction(n, num_inputs=p.get("num_inputs", 1), num_outputs=p.get("num_outputs", 1))
    # --- Signal Attributes ---
    elif t == "DataTypeConversion":
        return DataTypeConversion(n, output_type=p.get("output_type", "double"))
    elif t == "DataTypeConversionInherited":
        return DataTypeConversionInherited(n)
    elif t == "DataTypeDuplicate":
        return DataTypeDuplicate(n)
    elif t == "DataTypePropagation":
        return DataTypePropagation(n)
    elif t == "DataTypeScalingStrip":
        return DataTypeScalingStrip(n)
    elif t == "RateTransition":
        return RateTransition(n)
    elif t == "SignalConversion":
        return SignalConversion(n)
    elif t == "SignalSpecification":
        return SignalSpecification(n, dimensions=p.get("dimensions", 1), sample_time=p.get("sample_time", -1), data_type=p.get("data_type", "double"), complexity=p.get("complexity", "real"))
    elif t == "UnitConversion":
        return UnitConversion(n)
    elif t == "Width":
        return Width(n)
    elif t == "Probe":
        return Probe(n, probe_width=p.get("probe_width", True), probe_sample_time=p.get("probe_sample_time", False), probe_data_type=p.get("probe_data_type", False), probe_complexity=p.get("probe_complexity", False), probe_signal_dims=p.get("probe_signal_dims", False))
    elif t == "WeightedSampleTime":
        return WeightedSampleTime(n, operation=p.get("operation", "Ts Only"), weight=p.get("weight", 1.0))
    # --- Model Verification ---
    elif t == "Assertion":
        return Assertion(n, enable=p.get("enable", True), stop_on_fail=p.get("stop_on_fail", True))
    elif t == "CheckStaticRange":
        return CheckStaticRange(n)
    elif t == "CheckDynamicRange":
        return CheckDynamicRange(n)
    elif t == "CheckDiscreteGradient":
        return CheckDiscreteGradient(n)
    elif t == "CheckInputResolution":
        return CheckInputResolution(n)
    elif t == "CheckStaticGap":
        return CheckStaticGap(n)
    elif t == "CheckDynamicGap":
        return CheckDynamicGap(n)
    elif t == "CheckStaticBound":
        return CheckStaticBound(n)
    elif t == "CheckDynamicBound":
        return CheckDynamicBound(n)
    # --- Model-Wide Utilities ---
    elif t == "ModelInfo":
        return ModelInfo(n)
    elif t == "DocBlock":
        return DocBlock(n)
    elif t == "BlockSupportTable":
        return BlockSupportTable(n)
    # --- DateTime ---
    elif t == "DateTimeClock":
        return DateTimeClock(n)
    elif t == "DateTimeConverter":
        return DateTimeConverter(n)
    # --- String ---
    elif t == "StringConstant":
        return StringConstant(n, value=p.get("value", ""))
    elif t == "StringToASCII":
        return StringToASCII(n)
    elif t == "ASCIIToString":
        return ASCIIToString(n)
    elif t == "ComposeString":
        return ComposeString(n, num_inputs=p.get("num_inputs", 2), format_spec=p.get("format_spec", "%s"))
    elif t == "ScanString":
        return ScanString(n, format_spec=p.get("format_spec", "%s"), num_outputs=p.get("num_outputs", 1))
    elif t == "StringCompare":
        return StringCompare(n)
    elif t == "StringConcatenate":
        return StringConcatenate(n, num_inputs=p.get("num_inputs", 2))
    elif t == "StringFind":
        return StringFind(n)
    elif t == "StringLength":
        return StringLength(n)
    elif t == "StringToDouble":
        return StringToDouble(n)
    elif t == "StringToSingle":
        return StringToSingle(n)
    elif t == "StringToEnum":
        return StringToEnum(n)
    elif t == "Substring":
        return Substring(n)
    elif t == "ToString":
        return ToString(n)
    # --- Dashboard ---
    elif t == "Knob":
        return Knob(n)
    elif t == "Slider":
        return Slider(n)
    elif t == "Gauge":
        return Gauge(n)
    elif t == "Lamp":
        return Lamp(n)
    elif t == "DashboardDisplay":
        return DashboardDisplay(n)
    elif t == "Button":
        return Button(n)
    elif t == "CallbackButton":
        return CallbackButton(n)
    elif t == "CircularGauge":
        return CircularGauge(n)
    # --- Additional Math ---
    elif t == "IncrementStoredInteger":
        return IncrementStoredInteger(n)
    elif t == "DecrementStoredInteger":
        return DecrementStoredInteger(n)
    elif t == "TransferFcnDirectFormII":
        return TransferFcnDirectFormII(n)
    elif t == "TransferFcnDirectFormIITranspose":
        return TransferFcnDirectFormIITranspose(n)
    # --- Additional ---
    elif t == "Embrague":
        return Embrague(n, T_max=p.get("T_max", 1.0), umbral=p.get("umbral", 0.5))
    else:
        raise ValueError(f"Tipo de bloque no soportado aún: {t}")


def main():
    f_in, f_out = sys.argv[1], sys.argv[2]
    try:
        doc = json.loads(pathlib.Path(f_in).read_text(encoding="utf-8"))
        t_final = float(doc.get("t_final", 2.0))
        dt = float(doc.get("dt", 1e-4))
        num_samples = doc.get("num_samples", None)
        m, objs = construir(doc)
        if not objs:
            raise ValueError("El modelo no tiene bloques simulables.")
        m.dt = dt
        res = m.simular(t_final)
        import numpy as np
        series = {}
        for name, arr in res.items():
            if name == "t":
                continue
            series[name] = np.asarray(arr).ravel().tolist()
        t_arr = np.asarray(res["t"]).ravel()
        if num_samples is not None:
            n = int(num_samples)
            if n < 1:
                n = len(t_arr)
        else:
            n = len(t_arr)
        if n < 1:
            n = 1
        t_out = np.linspace(0.0, t_final, n)
        def _fit(arr):
            a = np.asarray(arr).ravel()
            if a.size >= n:
                return a[:n].tolist()
            if a.size == 0:
                return [0.0] * n
            pad = np.full(n - a.size, a[-1])
            return np.concatenate([a, pad]).tolist()
        series = {k: _fit(v) for k, v in series.items()}
        out = {"t": t_out.tolist(), "series": series}
        pathlib.Path(f_out).write_text(json.dumps(out), encoding="utf-8")
    except Exception as e:
        traceback.print_exc()
        pathlib.Path(f_out).write_text(json.dumps({"error": f"{type(e).__name__}: {e}"}), encoding="utf-8")
        sys.exit(1)


if __name__ == "__main__":
    main()