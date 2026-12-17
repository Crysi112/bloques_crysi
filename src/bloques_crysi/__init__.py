"""
bloques_crysi - Python wrapper for the Rust simulation core.

This module provides a Python interface to the high-performance Rust simulation engine.
"""

from ._core import (
    PyModelo as _PyModelo,
    PyBloque as _PyBloque,
    PyOpCode as OpCode,
)

# High-level model wrapper
from .modelo import Modelo
from .backend_numpy import simular

# Re-export opcode constants via OpCode class (e.g., OpCode.Integrador, OpCode.PID)

# Re-export Python block classes (high-level API)
from .puertos import Puerto, Sensor
from .codegen import GeneradorCodigo
from .scope import Scope, ScopeTiempoReal
from .potencia import (
    ConvertidorBuck, ConvertidorBoost, ConvertidorBuckBoost, BoostConBateriaMNA,
    RectificadorTrifasico, InversorTrifasico, InversorMonofasico,
    CargaRLTrifasica, CargaPQTrifasica, CargaPQMonofasica,
    Transformador, Resistencia, Inductor as InductorPotencia, Capacitor as CapacitorPotencia,
)
from .baterias import Bateria
from .solar import PanelSolar
from .pwm import GeneradorPWM, GeneradorSPWM, GeneradorSVPWM
from .mna import (
    SubredMNA,
    Nodo, Resistor, Capacitor, Inductor, VSource, ISource, Switch,
)
MNACapacitor = Capacitor
MNAInductor = Inductor
from .protecciones import (
    crear_proteccion,
)
from .maquinas import (
    Maquina, MaquinaImanesPermanentes, MaquinaInduccion,
    MaquinaSincrona, MaquinaCorrienteContinua, MaquinaDCImanesPermanentes,
)

# Try to import from bloques, handle missing classes gracefully
_bloques_exports = {}
try:
    from .bloques import (
        FuenteConstante, FuenteEscalon, FuenteRampa, FuenteSeno,
        FuenteTabla, FuenteTrifasica, FuenteCSV,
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
        FalloProgramado, FalloEvento,
        PLLTrifasico,
        Vehiculo,
        EjeMecanico,
        Embrague,
        BateriaECM,
        # New Sources
        Clock, DigitalClock, ChirpSignal, RandomNumber, UniformRandomNumber,
        CounterFreeRunning, CounterLimited, SignalGenerator, WaveformGenerator,
        RepeatingSequence, RepeatingSequenceInterpolated, RepeatingSequenceStair,
        Ground, EnumeratedConstant,
        # New Math Operations
        Abs, Bias, MathFunction, TrigonometricFunction, RoundingFunction, Sqrt,
        MinMax, MinMaxRunning, Polynomial, DotProduct, MatrixMultiply, CrossProduct,
        HermitianTranspose, Transpose, MatrixConcatenate, VectorConcatenate, MatrixSum,
        Reshape, Squeeze, PermuteDimensions, ProductOfElements, WeightedSampleTimeMath,
        Divide,
        # New Continuous
        StateSpace, DescriptorStateSpace, ZeroPole, TransportDelay, VariableTimeDelay,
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
        SaturationDynamic,
        # New Logic & Bit Operations
        BitwiseOperator, BitClear, BitSet, BitToIntegerConverter, IntegerToBitConverter,
        ExtractBits, ShiftArithmetic, CombinatorialLogic, CompareToConstant, CompareToZero,
        DetectChange, DetectDecrease, DetectFallNegative, DetectFallNonpositive,
        DetectIncrease, DetectRiseNonnegative, DetectRisePositive, IntervalTest,
        IntervalTestDynamic, LogicalOperator,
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
        # Messages & Events
        Send, Receive, Queue, MessageTriggeredSubsystem, EventBasedSubsystem,
    )
    # Build exports dict
    for name in dir():
        if name in globals() and not name.startswith('_'):
            _bloques_exports[name] = globals()[name]
except ImportError:
    pass

# MATLAB/Simulink I/O module
try:
    from .matlab_io import (
        cargar_mat, guardar_mat, cargar_slx, convertir_slx_a_crysi,
        migrar_proyecto_matlab, cargar_script_m, convertir_m_a_python,
        ModeloSimulink, BloqueSimulink, LineaSimulink,
        MAPEO_SIMULINK_CRYSI,
    )
    _bloques_exports.update({
        'cargar_mat': cargar_mat,
        'guardar_mat': guardar_mat,
        'cargar_slx': cargar_slx,
        'convertir_slx_a_crysi': convertir_slx_a_crysi,
        'migrar_proyecto_matlab': migrar_proyecto_matlab,
        'cargar_script_m': cargar_script_m,
        'convertir_m_a_python': convertir_m_a_python,
    })
except ImportError:
    pass

# Export all bloques classes
globals().update(_bloques_exports)

__all__ = [
    "Modelo",
    "simular",
    "OpCode",
    "SubredMNA",
    "crear_proteccion",
    "Nodo",
    "Resistor",
    "Capacitor",
    "Inductor",
    "VSource",
    "ISource",
    "Switch",
] + list(_bloques_exports.keys())