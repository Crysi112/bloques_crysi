//! bloques_crysi_core - Simulation engine for bloques_crysi in Rust
//!
//! This crate provides the core simulation engine ported from C to Rust
//! with optional Python bindings via PyO3.

#[cfg(feature = "python")]
use numpy::{PyArray1, PyArray2, PyArrayMethods, PyUntypedArrayMethods};
#[cfg(feature = "python")]
use pyo3::prelude::*;
#[cfg(feature = "python")]
use pyo3::types::PyModule;
#[cfg(feature = "python")]
use pyo3::{Bound, Python};
use std::f64::consts::PI;
use thiserror::Error;

pub mod blocks;
pub mod model;
pub mod mna;
pub mod solver;
pub mod native_sim;

use blocks::*;
use model::*;
use solver::*;
pub use native_sim::{NativeSimulator, SimConfig, SimulationResult};

// Re-export for native Rust usage
pub use blocks::{Bloque, OpCode};
pub use model::Modelo;
pub use solver::{AlgebraicSolver, IntegrationMethod, StateVector, integrate_euler, integrate_rk4};

/// Opcode constants matching the C implementation
#[repr(i32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OpCode {
    SrcConst = 1,
    SrcStep = 2,
    SrcRamp = 3,
    SrcSin = 4,
    SrcTrif = 5,
    Gain = 6,
    Sum = 7,
    Clarke = 8,
    InvClarke = 9,
    Park = 10,
    InvPark = 11,
    Integrador = 12,
    TF = 13,
    PID = 14,
    MaqInduccion = 15,
    MaqSincrona = 16,
    MaqPmac = 17,
    MaqCC = 18,
    PotBuck = 19,
    PotBoost = 20,
    PotBuckBoost = 21,
    PotRect3F = 22,
    PotInv3F = 23,
    EjeMecanico = 24,
    PWM1F = 25,
    PWMSPWM = 26,
    PWMSVPWM = 27,
    HWSerial = 28,
    Bateria = 29,
    Saturar = 30,
    Relay = 31,
    PulsoRect = 32,
    PLL = 33,
    PotInv1F = 34,
    CargaRL3F = 35,
    Transformador = 36,
    PanelSolar = 37,
    MedidorPotencia = 38,
    MaqDCPM = 39,
    Interruptor = 40,
    Diodo = 41,
    PuenteInv3F = 42,
    PuenteInv1F = 43,
    Mux = 44,
    Demux = 45,
    LUT1D = 46,
    LUT2D = 47,
    LUT3D = 48,
    Logico = 49,
    Relacional = 50,
    LimRapidez = 51,
    Retenedor = 52,
    MaqEstados = 53,
    MasaTermica = 54,
    ResTermica = 55,
    Engranaje = 56,
    EjeFlexible = 57,
    Embrague = 58,
    SrcCSV = 59,
    FalloProg = 60,
    FalloEvento = 61,
    Multiplicador = 62,
    SatVectorial = 63,
    SrcTable = 64,
    BateriaECM = 65,
    CalculoIDC = 66,
    Vehiculo = 67,
    Resistencia = 68,
    Inductor = 69,
    Capacitor = 70,
    QD = 71,
    CargaPQ3F = 72,
    CargaPQ1F = 73,
    MNA = 74,
    MutualInductor = 75,
    VCVS = 76,
    VCCS = 77,
    Rele50 = 78,
    Rele51 = 79,
    Rele46 = 80,
    Rele27 = 81,
    Rele59 = 82,
    Rele81 = 83,
    Rele24 = 84,
    Rele49 = 85,
    Rele62 = 86,
    Rele63 = 87,
    Disyuntor52 = 88,
    Rele86 = 89,
    Rele79 = 90,
    Rele25 = 91,
    
    // Sources
    SignalGenerator = 92,
    ChirpSignal = 93,
    RandomNumber = 94,
    UniformRandomNumber = 95,
    Clock = 96,
    DigitalClock = 97,
    CounterFreeRunning = 98,
    CounterLimited = 99,
    RepeatingSequence = 100,
    RepeatingSequenceInterpolated = 101,
    RepeatingSequenceStair = 102,
    Ground = 103,
    EnumeratedConstant = 104,
    WaveformGenerator = 105,
    FromFile = 106,
    FromWorkspace = 107,
    
    // Math Operations
    Abs = 108,
    Bias = 109,
    MathFunction = 110,
    TrigonometricFunction = 111,
    RoundingFunction = 112,
    Sqrt = 113,
    MinMax = 114,
    MinMaxRunning = 115,
    Polynomial = 116,
    DotProduct = 117,
    MatrixMultiply = 118,
    CrossProduct = 119,
    HermitianTranspose = 120,
    Transpose = 121,
    MatrixConcatenate = 122,
    VectorConcatenate = 123,
    MatrixSum = 124,
    Reshape = 125,
    Squeeze = 126,
    PermuteDimensions = 127,
    ProductOfElements = 128,
    WeightedSampleTimeMath = 129,
    Divide = 130,
    
    // Continuous
    StateSpace = 131,
    DescriptorStateSpace = 132,
    ZeroPole = 133,
    TransportDelay = 134,
    VariableTimeDelay = 135,
    VariableTransportDelay = 136,
    Derivative = 137,
    SecondOrderIntegrator = 138,
    FirstOrderHold = 139,
    
    // Discrete
    UnitDelay = 140,
    Delay = 141,
    TappedDelay = 142,
    ResettableDelay = 143,
    VariableIntegerDelay = 144,
    DiscreteTimeIntegrator = 145,
    DiscreteTransferFcn = 146,
    DiscreteFilter = 147,
    DiscreteFIRFilter = 148,
    DiscretePID = 149,
    DiscreteStateSpace = 150,
    DiscreteZeroPole = 151,
    Difference = 152,
    DiscreteDerivative = 153,
    Memory = 154,
    ZeroOrderHold = 155,
    TransferFcnFirstOrder = 156,
    TransferFcnLeadLag = 157,
    TransferFcnRealZero = 158,
    PropagationDelay = 159,
    
    // Discontinuities
    DeadZone = 160,
    DeadZoneDynamic = 161,
    Backlash = 162,
    CoulombFriction = 163,
    Quantizer = 164,
    RateLimiterDynamic = 165,
    PWM = 166,
    VariablePulseGenerator = 167,
    WrapToZero = 168,
    HitCrossing = 169,
    SaturationDynamic = 170,
    
    // Logic & Bit Operations
    BitwiseOperator = 171,
    BitClear = 172,
    BitSet = 173,
    BitToIntegerConverter = 174,
    IntegerToBitConverter = 175,
    ExtractBits = 176,
    ShiftArithmetic = 177,
    CombinatorialLogic = 178,
    CompareToConstant = 179,
    CompareToZero = 180,
    DetectChange = 181,
    DetectDecrease = 182,
    DetectFallNegative = 183,
    DetectFallNonpositive = 184,
    DetectIncrease = 185,
    DetectRiseNonnegative = 186,
    DetectRisePositive = 187,
    IntervalTest = 188,
    IntervalTestDynamic = 189,
    LogicalOperator = 190,
    
    // Signal Routing
    Switch = 191,
    MultiportSwitch = 192,
    Merge = 193,
    Selector = 194,
    IndexVector = 195,
    ManualSwitch = 196,
    Goto = 197,
    From = 198,
    GotoTagVisibility = 199,
    BusCreator = 200,
    BusSelector = 201,
    BusAssignment = 202,
    DataStoreMemory = 203,
    DataStoreRead = 204,
    DataStoreWrite = 205,
    StateReader = 206,
    StateWriter = 207,
    ParameterWriter = 208,
    VariantSource = 209,
    VariantSink = 210,
    
    // Lookup Tables
    DirectLookupTable = 211,
    InterpolationUsingPrelookup = 212,
    LookupTableDynamic = 213,
    Prelookup = 214,
    SineLookup = 215,
    
    // Sinks
    ToWorkspace = 216,
    ToFile = 217,
    Outport = 218,
    Terminator = 219,
    StopSimulation = 220,
    Record = 221,
    
    // Matrix Operations (additional)
    IdentityMatrix = 222,
    
    // User-Defined Functions
    MATLABFunction = 223,
    CFunction = 224,
    SFunction = 225,
    SimulinkFunction = 226,
    InterpretedMATLABFunction = 227,
    CCaller = 228,
    Level2SFunction = 229,
    
    // Signal Attributes
    DataTypeConversion = 230,
    DataTypeConversionInherited = 231,
    DataTypeDuplicate = 232,
    DataTypePropagation = 233,
    DataTypeScalingStrip = 234,
    RateTransition = 235,
    SignalConversion = 236,
    SignalSpecification = 237,
    UnitConversion = 238,
    Width = 239,
    Probe = 240,
    WeightedSampleTime = 241,
    
    // Model Verification
    Assertion = 242,
    CheckStaticRange = 243,
    CheckDynamicRange = 244,
    CheckDiscreteGradient = 245,
    CheckInputResolution = 246,
    CheckStaticGap = 247,
    CheckDynamicGap = 248,
    CheckStaticBound = 249,
    CheckDynamicBound = 250,
    
    // Model-Wide Utilities
    ModelInfo = 251,
    DocBlock = 252,
    BlockSupportTable = 253,
    
    // DateTime
    DateTimeClock = 254,
    DateTimeConverter = 255,
    
    // String
    StringConstant = 256,
    StringToASCII = 257,
    ASCIIToString = 258,
    ComposeString = 259,
    ScanString = 260,
    StringCompare = 261,
    StringConcatenate = 262,
    StringFind = 263,
    StringLength = 264,
    StringToDouble = 265,
    StringToSingle = 266,
    StringToEnum = 267,
    Substring = 268,
    ToString = 269,
    
    // Dashboard
    Knob = 270,
    Slider = 271,
    Gauge = 272,
    Lamp = 273,
    DashboardDisplay = 274,
    Button = 275,
    CallbackButton = 276,
    CircularGauge = 277,
    
    // Customizable Blocks
    // (CallbackButton, CircularGauge already above)
    
    // Additional Math and Discrete
    IncrementStoredInteger = 278,
    DecrementStoredInteger = 279,
    TransferFcnDirectFormII = 280,
    TransferFcnDirectFormIITranspose = 281,
    
    // Messages & Events
    Send = 282,
    Receive = 283,
    Queue = 284,
    MessageTriggeredSubsystem = 285,
    EventBasedSubsystem = 286,
}

impl From<i32> for OpCode {
    fn from(val: i32) -> Self {
        match val {
            1 => OpCode::SrcConst,
            2 => OpCode::SrcStep,
            3 => OpCode::SrcRamp,
            4 => OpCode::SrcSin,
            5 => OpCode::SrcTrif,
            6 => OpCode::Gain,
            7 => OpCode::Sum,
            8 => OpCode::Clarke,
            9 => OpCode::InvClarke,
            10 => OpCode::Park,
            11 => OpCode::InvPark,
            12 => OpCode::Integrador,
            13 => OpCode::TF,
            14 => OpCode::PID,
            15 => OpCode::MaqInduccion,
            16 => OpCode::MaqSincrona,
            17 => OpCode::MaqPmac,
            18 => OpCode::MaqCC,
            19 => OpCode::PotBuck,
            20 => OpCode::PotBoost,
            21 => OpCode::PotBuckBoost,
            22 => OpCode::PotRect3F,
            23 => OpCode::PotInv3F,
            24 => OpCode::EjeMecanico,
            25 => OpCode::PWM1F,
            26 => OpCode::PWMSPWM,
            27 => OpCode::PWMSVPWM,
            28 => OpCode::HWSerial,
            29 => OpCode::Bateria,
            30 => OpCode::Saturar,
            31 => OpCode::Relay,
            32 => OpCode::PulsoRect,
            33 => OpCode::PLL,
            34 => OpCode::PotInv1F,
            35 => OpCode::CargaRL3F,
            36 => OpCode::Transformador,
            37 => OpCode::PanelSolar,
            38 => OpCode::MedidorPotencia,
            39 => OpCode::MaqDCPM,
            40 => OpCode::Interruptor,
            41 => OpCode::Diodo,
            42 => OpCode::PuenteInv3F,
            43 => OpCode::PuenteInv1F,
            44 => OpCode::Mux,
            45 => OpCode::Demux,
            46 => OpCode::LUT1D,
            47 => OpCode::LUT2D,
            48 => OpCode::LUT3D,
            49 => OpCode::Logico,
            50 => OpCode::Relacional,
            51 => OpCode::LimRapidez,
            52 => OpCode::Retenedor,
            53 => OpCode::MaqEstados,
            54 => OpCode::MasaTermica,
            55 => OpCode::ResTermica,
            56 => OpCode::Engranaje,
            57 => OpCode::EjeFlexible,
            58 => OpCode::Embrague,
            59 => OpCode::SrcCSV,
            60 => OpCode::FalloProg,
            61 => OpCode::FalloEvento,
            62 => OpCode::Multiplicador,
            63 => OpCode::SatVectorial,
            64 => OpCode::SrcTable,
            65 => OpCode::BateriaECM,
            66 => OpCode::CalculoIDC,
            67 => OpCode::Vehiculo,
            68 => OpCode::Resistencia,
            69 => OpCode::Inductor,
            70 => OpCode::Capacitor,
            71 => OpCode::QD,
            72 => OpCode::CargaPQ3F,
            73 => OpCode::CargaPQ1F,
            74 => OpCode::MNA,
            75 => OpCode::MutualInductor,
            76 => OpCode::VCVS,
            77 => OpCode::VCCS,
            78 => OpCode::Rele50,
            79 => OpCode::Rele51,
            80 => OpCode::Rele46,
            81 => OpCode::Rele27,
            82 => OpCode::Rele59,
            83 => OpCode::Rele81,
            84 => OpCode::Rele24,
            85 => OpCode::Rele49,
            86 => OpCode::Rele62,
            87 => OpCode::Rele63,
            88 => OpCode::Disyuntor52,
            89 => OpCode::Rele86,
            90 => OpCode::Rele79,
            91 => OpCode::Rele25,
            92 => OpCode::SignalGenerator,
            93 => OpCode::ChirpSignal,
            94 => OpCode::RandomNumber,
            95 => OpCode::UniformRandomNumber,
            96 => OpCode::Clock,
            97 => OpCode::DigitalClock,
            98 => OpCode::CounterFreeRunning,
            99 => OpCode::CounterLimited,
            100 => OpCode::RepeatingSequence,
            101 => OpCode::RepeatingSequenceInterpolated,
            102 => OpCode::RepeatingSequenceStair,
            103 => OpCode::Ground,
            104 => OpCode::EnumeratedConstant,
            105 => OpCode::WaveformGenerator,
            106 => OpCode::FromFile,
            107 => OpCode::FromWorkspace,
            108 => OpCode::Abs,
            109 => OpCode::Bias,
            110 => OpCode::MathFunction,
            111 => OpCode::TrigonometricFunction,
            112 => OpCode::RoundingFunction,
            113 => OpCode::Sqrt,
            114 => OpCode::MinMax,
            115 => OpCode::MinMaxRunning,
            116 => OpCode::Polynomial,
            117 => OpCode::DotProduct,
            118 => OpCode::MatrixMultiply,
            119 => OpCode::CrossProduct,
            120 => OpCode::HermitianTranspose,
            121 => OpCode::Transpose,
            122 => OpCode::MatrixConcatenate,
            123 => OpCode::VectorConcatenate,
            124 => OpCode::MatrixSum,
            125 => OpCode::Reshape,
            126 => OpCode::Squeeze,
            127 => OpCode::PermuteDimensions,
            128 => OpCode::ProductOfElements,
            129 => OpCode::WeightedSampleTimeMath,
            130 => OpCode::Divide,
            131 => OpCode::StateSpace,
            132 => OpCode::DescriptorStateSpace,
            133 => OpCode::ZeroPole,
            134 => OpCode::TransportDelay,
            135 => OpCode::VariableTimeDelay,
            136 => OpCode::VariableTransportDelay,
            137 => OpCode::Derivative,
            138 => OpCode::SecondOrderIntegrator,
            139 => OpCode::FirstOrderHold,
            140 => OpCode::UnitDelay,
            141 => OpCode::Delay,
            142 => OpCode::TappedDelay,
            143 => OpCode::ResettableDelay,
            144 => OpCode::VariableIntegerDelay,
            145 => OpCode::DiscreteTimeIntegrator,
            146 => OpCode::DiscreteTransferFcn,
            147 => OpCode::DiscreteFilter,
            148 => OpCode::DiscreteFIRFilter,
            149 => OpCode::DiscretePID,
            150 => OpCode::DiscreteStateSpace,
            151 => OpCode::DiscreteZeroPole,
            152 => OpCode::Difference,
            153 => OpCode::DiscreteDerivative,
            154 => OpCode::Memory,
            155 => OpCode::ZeroOrderHold,
            156 => OpCode::TransferFcnFirstOrder,
            157 => OpCode::TransferFcnLeadLag,
            158 => OpCode::TransferFcnRealZero,
            159 => OpCode::PropagationDelay,
            160 => OpCode::DeadZone,
            161 => OpCode::DeadZoneDynamic,
            162 => OpCode::Backlash,
            163 => OpCode::CoulombFriction,
            164 => OpCode::Quantizer,
            165 => OpCode::RateLimiterDynamic,
            166 => OpCode::PWM,
            167 => OpCode::VariablePulseGenerator,
            168 => OpCode::WrapToZero,
            169 => OpCode::HitCrossing,
            170 => OpCode::SaturationDynamic,
            171 => OpCode::BitwiseOperator,
            172 => OpCode::BitClear,
            173 => OpCode::BitSet,
            174 => OpCode::BitToIntegerConverter,
            175 => OpCode::IntegerToBitConverter,
            176 => OpCode::ExtractBits,
            177 => OpCode::ShiftArithmetic,
            178 => OpCode::CombinatorialLogic,
            179 => OpCode::CompareToConstant,
            180 => OpCode::CompareToZero,
            181 => OpCode::DetectChange,
            182 => OpCode::DetectDecrease,
            183 => OpCode::DetectFallNegative,
            184 => OpCode::DetectFallNonpositive,
            185 => OpCode::DetectIncrease,
            186 => OpCode::DetectRiseNonnegative,
            187 => OpCode::DetectRisePositive,
            188 => OpCode::IntervalTest,
            189 => OpCode::IntervalTestDynamic,
            190 => OpCode::LogicalOperator,
            191 => OpCode::Switch,
            192 => OpCode::MultiportSwitch,
            193 => OpCode::Merge,
            194 => OpCode::Selector,
            195 => OpCode::IndexVector,
            196 => OpCode::ManualSwitch,
            197 => OpCode::Goto,
            198 => OpCode::From,
            199 => OpCode::GotoTagVisibility,
            200 => OpCode::BusCreator,
            201 => OpCode::BusSelector,
            202 => OpCode::BusAssignment,
            203 => OpCode::DataStoreMemory,
            204 => OpCode::DataStoreRead,
            205 => OpCode::DataStoreWrite,
            206 => OpCode::StateReader,
            207 => OpCode::StateWriter,
            208 => OpCode::ParameterWriter,
            209 => OpCode::VariantSource,
            210 => OpCode::VariantSink,
            211 => OpCode::DirectLookupTable,
            212 => OpCode::InterpolationUsingPrelookup,
            213 => OpCode::LookupTableDynamic,
            214 => OpCode::Prelookup,
            215 => OpCode::SineLookup,
            216 => OpCode::ToWorkspace,
            217 => OpCode::ToFile,
            218 => OpCode::Outport,
            219 => OpCode::Terminator,
            220 => OpCode::StopSimulation,
            221 => OpCode::Record,
            222 => OpCode::IdentityMatrix,
            223 => OpCode::MATLABFunction,
            224 => OpCode::CFunction,
            225 => OpCode::SFunction,
            226 => OpCode::SimulinkFunction,
            227 => OpCode::InterpretedMATLABFunction,
            228 => OpCode::CCaller,
            229 => OpCode::Level2SFunction,
            230 => OpCode::DataTypeConversion,
            231 => OpCode::DataTypeConversionInherited,
            232 => OpCode::DataTypeDuplicate,
            233 => OpCode::DataTypePropagation,
            234 => OpCode::DataTypeScalingStrip,
            235 => OpCode::RateTransition,
            236 => OpCode::SignalConversion,
            237 => OpCode::SignalSpecification,
            238 => OpCode::UnitConversion,
            239 => OpCode::Width,
            240 => OpCode::Probe,
            241 => OpCode::WeightedSampleTime,
            242 => OpCode::Assertion,
            243 => OpCode::CheckStaticRange,
            244 => OpCode::CheckDynamicRange,
            245 => OpCode::CheckDiscreteGradient,
            246 => OpCode::CheckInputResolution,
            247 => OpCode::CheckStaticGap,
            248 => OpCode::CheckDynamicGap,
            249 => OpCode::CheckStaticBound,
            250 => OpCode::CheckDynamicBound,
            251 => OpCode::ModelInfo,
            252 => OpCode::DocBlock,
            253 => OpCode::BlockSupportTable,
            254 => OpCode::DateTimeClock,
            255 => OpCode::DateTimeConverter,
            256 => OpCode::StringConstant,
            257 => OpCode::StringToASCII,
            258 => OpCode::ASCIIToString,
            259 => OpCode::ComposeString,
            260 => OpCode::ScanString,
            261 => OpCode::StringCompare,
            262 => OpCode::StringConcatenate,
            263 => OpCode::StringFind,
            264 => OpCode::StringLength,
            265 => OpCode::StringToDouble,
            266 => OpCode::StringToSingle,
            267 => OpCode::StringToEnum,
            268 => OpCode::Substring,
            269 => OpCode::ToString,
            270 => OpCode::Knob,
            271 => OpCode::Slider,
            272 => OpCode::Gauge,
            273 => OpCode::Lamp,
            274 => OpCode::DashboardDisplay,
            275 => OpCode::Button,
            276 => OpCode::CallbackButton,
            277 => OpCode::CircularGauge,
            278 => OpCode::IncrementStoredInteger,
            279 => OpCode::DecrementStoredInteger,
            280 => OpCode::TransferFcnDirectFormII,
            281 => OpCode::TransferFcnDirectFormIITranspose,
            282 => OpCode::Send,
            283 => OpCode::Receive,
            284 => OpCode::Queue,
            285 => OpCode::MessageTriggeredSubsystem,
            286 => OpCode::EventBasedSubsystem,
            _ => OpCode::SrcConst,
        }
    }
}

impl From<OpCode> for i32 {
    fn from(op: OpCode) -> Self {
        op as i32
    }
}

/// Python-facing OpCode enum
#[pyclass(eq, eq_int)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PyOpCode {
    SrcConst = 1,
    SrcStep = 2,
    SrcRamp = 3,
    SrcSin = 4,
    SrcTrif = 5,
    Gain = 6,
    Sum = 7,
    Clarke = 8,
    InvClarke = 9,
    Park = 10,
    InvPark = 11,
    Integrador = 12,
    TF = 13,
    PID = 14,
    MaqInduccion = 15,
    MaqSincrona = 16,
    MaqPmac = 17,
    MaqCC = 18,
    PotBuck = 19,
    PotBoost = 20,
    PotBuckBoost = 21,
    PotRect3F = 22,
    PotInv3F = 23,
    EjeMecanico = 24,
    PWM1F = 25,
    PWMSPWM = 26,
    PWMSVPWM = 27,
    HWSerial = 28,
    Bateria = 29,
    Saturar = 30,
    Relay = 31,
    PulsoRect = 32,
    PLL = 33,
    PotInv1F = 34,
    CargaRL3F = 35,
    Transformador = 36,
    PanelSolar = 37,
    MedidorPotencia = 38,
    MaqDCPM = 39,
    Interruptor = 40,
    Diodo = 41,
    PuenteInv3F = 42,
    PuenteInv1F = 43,
    Mux = 44,
    Demux = 45,
    LUT1D = 46,
    LUT2D = 47,
    LUT3D = 48,
    Logico = 49,
    Relacional = 50,
    LimRapidez = 51,
    Retenedor = 52,
    MaqEstados = 53,
    MasaTermica = 54,
    ResTermica = 55,
    Engranaje = 56,
    EjeFlexible = 57,
    Embrague = 58,
    SrcCSV = 59,
    FalloProg = 60,
    FalloEvento = 61,
    Multiplicador = 62,
    SatVectorial = 63,
    SrcTable = 64,
    BateriaECM = 65,
    CalculoIDC = 66,
    Vehiculo = 67,
    Resistencia = 68,
    Inductor = 69,
    Capacitor = 70,
    QD = 71,
    CargaPQ3F = 72,
    CargaPQ1F = 73,
    MNA = 74,
    MutualInductor = 75,
    VCVS = 76,
    VCCS = 77,
    Rele50 = 78,
    Rele51 = 79,
    Rele46 = 80,
    Rele27 = 81,
    Rele59 = 82,
    Rele81 = 83,
    Rele24 = 84,
    Rele49 = 85,
    Rele62 = 86,
    Rele63 = 87,
    Disyuntor52 = 88,
    Rele86 = 89,
    Rele79 = 90,
    Rele25 = 91,
    
    // Sources
    SignalGenerator = 92,
    ChirpSignal = 93,
    RandomNumber = 94,
    UniformRandomNumber = 95,
    Clock = 96,
    DigitalClock = 97,
    CounterFreeRunning = 98,
    CounterLimited = 99,
    RepeatingSequence = 100,
    RepeatingSequenceInterpolated = 101,
    RepeatingSequenceStair = 102,
    Ground = 103,
    EnumeratedConstant = 104,
    WaveformGenerator = 105,
    FromFile = 106,
    FromWorkspace = 107,
    
    // Math Operations
    Abs = 108,
    Bias = 109,
    MathFunction = 110,
    TrigonometricFunction = 111,
    RoundingFunction = 112,
    Sqrt = 113,
    MinMax = 114,
    MinMaxRunning = 115,
    Polynomial = 116,
    DotProduct = 117,
    MatrixMultiply = 118,
    CrossProduct = 119,
    HermitianTranspose = 120,
    Transpose = 121,
    MatrixConcatenate = 122,
    VectorConcatenate = 123,
    MatrixSum = 124,
    Reshape = 125,
    Squeeze = 126,
    PermuteDimensions = 127,
    ProductOfElements = 128,
    WeightedSampleTimeMath = 129,
    Divide = 130,
    
    // Continuous
    StateSpace = 131,
    DescriptorStateSpace = 132,
    ZeroPole = 133,
    TransportDelay = 134,
    VariableTimeDelay = 135,
    VariableTransportDelay = 136,
    Derivative = 137,
    SecondOrderIntegrator = 138,
    FirstOrderHold = 139,
    
    // Discrete
    UnitDelay = 140,
    Delay = 141,
    TappedDelay = 142,
    ResettableDelay = 143,
    VariableIntegerDelay = 144,
    DiscreteTimeIntegrator = 145,
    DiscreteTransferFcn = 146,
    DiscreteFilter = 147,
    DiscreteFIRFilter = 148,
    DiscretePID = 149,
    DiscreteStateSpace = 150,
    DiscreteZeroPole = 151,
    Difference = 152,
    DiscreteDerivative = 153,
    Memory = 154,
    ZeroOrderHold = 155,
    TransferFcnFirstOrder = 156,
    TransferFcnLeadLag = 157,
    TransferFcnRealZero = 158,
    PropagationDelay = 159,
    
    // Discontinuities
    DeadZone = 160,
    DeadZoneDynamic = 161,
    Backlash = 162,
    CoulombFriction = 163,
    Quantizer = 164,
    RateLimiterDynamic = 165,
    PWM = 166,
    VariablePulseGenerator = 167,
    WrapToZero = 168,
    HitCrossing = 169,
    SaturationDynamic = 170,
    
    // Logic & Bit Operations
    BitwiseOperator = 171,
    BitClear = 172,
    BitSet = 173,
    BitToIntegerConverter = 174,
    IntegerToBitConverter = 175,
    ExtractBits = 176,
    ShiftArithmetic = 177,
    CombinatorialLogic = 178,
    CompareToConstant = 179,
    CompareToZero = 180,
    DetectChange = 181,
    DetectDecrease = 182,
    DetectFallNegative = 183,
    DetectFallNonpositive = 184,
    DetectIncrease = 185,
    DetectRiseNonnegative = 186,
    DetectRisePositive = 187,
    IntervalTest = 188,
    IntervalTestDynamic = 189,
    LogicalOperator = 190,
    
    // Signal Routing
    Switch = 191,
    MultiportSwitch = 192,
    Merge = 193,
    Selector = 194,
    IndexVector = 195,
    ManualSwitch = 196,
    Goto = 197,
    From = 198,
    GotoTagVisibility = 199,
    BusCreator = 200,
    BusSelector = 201,
    BusAssignment = 202,
    DataStoreMemory = 203,
    DataStoreRead = 204,
    DataStoreWrite = 205,
    StateReader = 206,
    StateWriter = 207,
    ParameterWriter = 208,
    VariantSource = 209,
    VariantSink = 210,
    
    // Lookup Tables
    DirectLookupTable = 211,
    InterpolationUsingPrelookup = 212,
    LookupTableDynamic = 213,
    Prelookup = 214,
    SineLookup = 215,
    
    // Sinks
    ToWorkspace = 216,
    ToFile = 217,
    Outport = 218,
    Terminator = 219,
    StopSimulation = 220,
    Record = 221,
    
    // Matrix Operations (additional)
    IdentityMatrix = 222,
    
    // User-Defined Functions
    MATLABFunction = 223,
    CFunction = 224,
    SFunction = 225,
    SimulinkFunction = 226,
    InterpretedMATLABFunction = 227,
    CCaller = 228,
    Level2SFunction = 229,
    
    // Signal Attributes
    DataTypeConversion = 230,
    DataTypeConversionInherited = 231,
    DataTypeDuplicate = 232,
    DataTypePropagation = 233,
    DataTypeScalingStrip = 234,
    RateTransition = 235,
    SignalConversion = 236,
    SignalSpecification = 237,
    UnitConversion = 238,
    Width = 239,
    Probe = 240,
    WeightedSampleTime = 241,
    
    // Model Verification
    Assertion = 242,
    CheckStaticRange = 243,
    CheckDynamicRange = 244,
    CheckDiscreteGradient = 245,
    CheckInputResolution = 246,
    CheckStaticGap = 247,
    CheckDynamicGap = 248,
    CheckStaticBound = 249,
    CheckDynamicBound = 250,
    
    // Model-Wide Utilities
    ModelInfo = 251,
    DocBlock = 252,
    BlockSupportTable = 253,
    
    // DateTime
    DateTimeClock = 254,
    DateTimeConverter = 255,
    
    // String
    StringConstant = 256,
    StringToASCII = 257,
    ASCIIToString = 258,
    ComposeString = 259,
    ScanString = 260,
    StringCompare = 261,
    StringConcatenate = 262,
    StringFind = 263,
    StringLength = 264,
    StringToDouble = 265,
    StringToSingle = 266,
    StringToEnum = 267,
    Substring = 268,
    ToString = 269,
    
    // Dashboard
    Knob = 270,
    Slider = 271,
    Gauge = 272,
    Lamp = 273,
    DashboardDisplay = 274,
    Button = 275,
    CallbackButton = 276,
    CircularGauge = 277,
    
    // Additional Math and Discrete
    IncrementStoredInteger = 278,
    DecrementStoredInteger = 279,
    TransferFcnDirectFormII = 280,
    TransferFcnDirectFormIITranspose = 281,
    
    // Messages & Events
    Send = 282,
    Receive = 283,
    Queue = 284,
    MessageTriggeredSubsystem = 285,
    EventBasedSubsystem = 286,
}

/// Constants
const SQ3: f64 = 1.7320508075688772;
const SQ3_2: f64 = 0.8660254037844386;
const CV_THIRD: f64 = 1.0 / 3.0;
const TWO_THIRD: f64 = 2.0 / 3.0;

/// Clarke transform
#[inline]
pub fn clarke(va: f64, vb: f64, vc: f64) -> (f64, f64) {
    let al = TWO_THIRD * (va - 0.5 * vb - 0.5 * vc);
    let be = CV_THIRD * (vb - vc) * SQ3;
    (al, be)
}

/// Inverse Clarke transform
#[inline]
pub fn inv_clarke(al: f64, be: f64) -> (f64, f64, f64) {
    let va = al;
    let vb = -0.5 * al + SQ3_2 * be;
    let vc = -0.5 * al - SQ3_2 * be;
    (va, vb, vc)
}

/// Park transform
#[inline]
pub fn park(al: f64, be: f64, th: f64) -> (f64, f64) {
    let c = th.cos();
    let s = th.sin();
    let d = al * c + be * s;
    let q = -al * s + be * c;
    (d, q)
}

/// Inverse Park transform
#[inline]
pub fn inv_park(d: f64, q: f64, th: f64) -> (f64, f64) {
    let c = th.cos();
    let s = th.sin();
    let al = d * c - q * s;
    let be = d * s + q * c;
    (al, be)
}

/// Error types for the simulation core
#[derive(Error, Debug)]
pub enum SimError {
    #[error("Invalid opcode: {0}")]
    InvalidOpcode(i32),
    #[error("Matrix dimension mismatch: {0}")]
    DimensionMismatch(String),
    #[error("Singular matrix")]
    SingularMatrix,
    #[error("Index out of bounds: {0}")]
    IndexOutOfBounds(String),
    #[error("Invalid parameter: {0}")]
    InvalidParameter(String),
    #[error("Convergence failed")]
    ConvergenceFailed,
}

/// Result type for simulation operations
pub type SimResult<T> = Result<T, SimError>;

#[cfg(feature = "python")]
mod python_bindings {
    use super::*;
    use numpy::{PyArray1, PyArray2, PyArrayMethods, PyUntypedArrayMethods};
    use pyo3::prelude::*;
    use pyo3::types::PyModule;
    use pyo3::{Bound, Python};

    /// Python module definition
    #[pymodule]
    fn _core(m: &Bound<PyModule>) -> PyResult<()> {
        m.add_class::<PyModelo>()?;
        m.add_class::<PyBloque>()?;
        m.add_class::<PyOpCode>()?;
        m.add_function(wrap_pyfunction!(sim_run, m)?)?;
        m.add_function(wrap_pyfunction!(sim_iniciar, m)?)?;
        m.add_function(wrap_pyfunction!(sim_paso, m)?)?;
        m.add_function(wrap_pyfunction!(sim_guardar, m)?)?;
        m.add_function(wrap_pyfunction!(sim_restaurar, m)?)?;
        Ok(())
    }

    /// Python-callable simulation run
    #[pyfunction]
    fn sim_run(
        modelo: &mut PyModelo,
        n_steps: usize,
        n_rec: usize,
        rec_idx: Vec<i64>,
        rec_buf: &Bound<PyArray2<f64>>,
    ) -> PyResult<()> {
        let mut buf_vec: Vec<Vec<f64>> = Vec::with_capacity(n_rec);
        let shape = rec_buf.shape();
        let rows = shape[0];
        let cols = shape[1];
        
        // Read existing data
        let slice = unsafe { rec_buf.as_slice()? };
        for chunk in slice.chunks(cols) {
            buf_vec.push(chunk.to_vec());
        }
        
        modelo.inner.sim_run(n_steps, n_rec, &rec_idx, &mut buf_vec);
        
        // Write back
        let slice_mut = unsafe { rec_buf.as_slice_mut()? };
        for (i, row) in buf_vec.iter().enumerate() {
            let start = i * cols;
            slice_mut[start..start+cols].copy_from_slice(row);
        }
        Ok(())
    }

    /// Python-callable simulation iniciar
    #[pyfunction]
    fn sim_iniciar(modelo: &mut PyModelo) -> PyResult<i32> {
        Ok(modelo.inner.sim_iniciar() as i32)
    }

    /// Python-callable simulation paso
    #[pyfunction]
    fn sim_paso(modelo: &mut PyModelo) -> PyResult<i32> {
        Ok(modelo.inner.sim_paso() as i32)
    }

    /// Python-callable simulation guardar
    #[pyfunction]
    fn sim_guardar(modelo: &mut PyModelo, buf: &Bound<PyArray1<f64>>) -> PyResult<()> {
        let slice = unsafe { buf.as_slice_mut()? };
        modelo.inner.sim_guardar(slice);
        Ok(())
    }

    /// Python-callable simulation restaurar
    #[pyfunction]
    fn sim_restaurar(modelo: &mut PyModelo, buf: &Bound<PyArray1<f64>>) -> PyResult<()> {
        let slice = unsafe { buf.as_slice()? };
        modelo.inner.sim_restaurar(slice);
        Ok(())
    }

    /// Python wrapper for Modelo
    #[pyclass]
    pub struct PyModelo {
        inner: Modelo,
    }

    #[pymethods]
    impl PyModelo {
    #[new]
    #[pyo3(signature = (dt, n_bloques=10, n_sig=20, n_alg=0, max_iter=10, tol=1e-6, w_opt=1.0, method=0, t_fin=1.0))]
    fn new(
        dt: f64,
        n_bloques: usize,
        n_sig: usize,
        n_alg: usize,
        max_iter: usize,
        tol: f64,
        w_opt: f64,
        method: i32,
        t_fin: f64,
    ) -> Self {
        Self {
            inner: Modelo::new(n_bloques, n_sig, n_alg, max_iter, tol, w_opt, method, t_fin, dt),
        }
    }

    fn add_bloque(&mut self, bloque: &PyBloque) {
        self.inner.add_bloque(bloque.inner.clone());
    }

    /// Add a high-level Python block (e.g., FuenteConstante, Integrador, etc.)
    fn add(&mut self, py: Python, block: &Bound<PyAny>) -> PyResult<()> {
        // Extract block class name and parameters
        let class_name: String = block.getattr("__class__")?.getattr("__name__")?.extract()?;
        
        // Get parameters from the block
        let param: Vec<f64> = block.getattr("param")?.extract()?;
        let ts: f64 = block.getattr("Ts").ok().and_then(|v| v.extract().ok()).unwrap_or(0.0);
        let nombre: String = block.getattr("nombre").ok().and_then(|v| v.extract().ok()).unwrap_or_else(|| "block".to_string());
        let estados_iniciales: Vec<f64> = block.getattr("estados_iniciales").ok().and_then(|v| v.extract().ok()).unwrap_or(vec![]);
        
        // Get n_in and n_out
        let n_in: usize = block.getattr("n_in").ok().and_then(|v| v.extract().ok()).unwrap_or(0);
        let n_out: usize = block.getattr("n_out").ok().and_then(|v| v.extract().ok()).unwrap_or(1);
        
        // Map class name to opcode
        let op = match class_name.as_str() {
            "FuenteConstante" => OpCode::SrcConst as i32,
            "FuenteEscalon" => OpCode::SrcStep as i32,
            "FuenteRampa" => OpCode::SrcRamp as i32,
            "FuenteSeno" => OpCode::SrcSin as i32,
            "FuenteTrifasica" => OpCode::SrcTrif as i32,
            "Ganancia" => OpCode::Gain as i32,
            "Suma" => OpCode::Sum as i32,
            "Integrador" => OpCode::Integrador as i32,
            "FuncionTransferencia" => OpCode::TF as i32,
            "PID" => OpCode::PID as i32,
            "Clarke" => OpCode::Clarke as i32,
            "InvClarke" => OpCode::InvClarke as i32,
            "Park" => OpCode::Park as i32,
            "InvPark" => OpCode::InvPark as i32,
            "TransformadaQD" => OpCode::QD as i32,
            "Saturar" => OpCode::Saturar as i32,
            "SaturarVectorial" => OpCode::SatVectorial as i32,
            "Relay" => OpCode::Relay as i32,
            "PulsoRectangular" => OpCode::PulsoRect as i32,
            "Display" => OpCode::Gain as i32,
            "PLLTrifasico" => OpCode::PLL as i32,
            "EjeMecanico" => OpCode::EjeMecanico as i32,
            "MedidorPotencia" => OpCode::MedidorPotencia as i32,
            "InterruptorIdeal" => OpCode::Interruptor as i32,
            "DiodoIdeal" => OpCode::Diodo as i32,
            "PuenteInversorTrifasico" => OpCode::PuenteInv3F as i32,
            "PuenteInversorMonofasico" => OpCode::PuenteInv1F as i32,
            "Multiplexor" => OpCode::Mux as i32,
            "Demultiplexor" => OpCode::Demux as i32,
            "Tabla1D" => OpCode::LUT1D as i32,
            "Tabla2D" => OpCode::LUT2D as i32,
            "Tabla3D" => OpCode::LUT3D as i32,
            "Logico" => OpCode::Logico as i32,
            "Relacional" => OpCode::Relacional as i32,
            "LimitadorRapidez" => OpCode::LimRapidez as i32,
            "RetenedorDisparado" => OpCode::Retenedor as i32,
            "MaquinaEstados" => OpCode::MaqEstados as i32,
            "MasaTermica" => OpCode::MasaTermica as i32,
            "ResistenciaTermica" => OpCode::ResTermica as i32,
            "Engranaje" => OpCode::Engranaje as i32,
            "EjeFlexible" => OpCode::EjeFlexible as i32,
            "Embrague" => OpCode::Embrague as i32,
            "FuenteCSV" => OpCode::SrcCSV as i32,
            "FalloProgramado" => OpCode::FalloProg as i32,
            "FalloEvento" => OpCode::FalloEvento as i32,
            "Multiplicador" => OpCode::Multiplicador as i32,
            "FuenteTabla" => OpCode::SrcTable as i32,
            "BateriaECM" => OpCode::BateriaECM as i32,
            "CalculoIdc" => OpCode::CalculoIDC as i32,
            "Vehiculo" => OpCode::Vehiculo as i32,
            "Clock" => OpCode::Clock as i32,
            "DigitalClock" => OpCode::DigitalClock as i32,
            "ChirpSignal" => OpCode::ChirpSignal as i32,
            "RandomNumber" => OpCode::RandomNumber as i32,
            "UniformRandomNumber" => OpCode::UniformRandomNumber as i32,
            "CounterFreeRunning" => OpCode::CounterFreeRunning as i32,
            "CounterLimited" => OpCode::CounterLimited as i32,
            "SignalGenerator" => OpCode::SignalGenerator as i32,
            "WaveformGenerator" => OpCode::WaveformGenerator as i32,
            "RepeatingSequence" => OpCode::RepeatingSequence as i32,
            "RepeatingSequenceInterpolated" => OpCode::RepeatingSequenceInterpolated as i32,
            "RepeatingSequenceStair" => OpCode::RepeatingSequenceStair as i32,
            "Ground" => OpCode::Ground as i32,
            "EnumeratedConstant" => OpCode::EnumeratedConstant as i32,
            "Derivative" => OpCode::Derivative as i32,
            "StateSpace" => OpCode::StateSpace as i32,
            "DiscreteStateSpace" => OpCode::DiscreteStateSpace as i32,
            "ZeroPole" => OpCode::ZeroPole as i32,
            "DiscreteZeroPole" => OpCode::DiscreteZeroPole as i32,
            "TransportDelay" => OpCode::TransportDelay as i32,
            "VariableTimeDelay" => OpCode::VariableTimeDelay as i32,
            "VariableTransportDelay" => OpCode::VariableTransportDelay as i32,
            "SecondOrderIntegrator" => OpCode::SecondOrderIntegrator as i32,
            "FirstOrderHold" => OpCode::FirstOrderHold as i32,
            "UnitDelay" => OpCode::UnitDelay as i32,
            "Delay" => OpCode::Delay as i32,
            "TappedDelay" => OpCode::TappedDelay as i32,
            "ResettableDelay" => OpCode::ResettableDelay as i32,
            "VariableIntegerDelay" => OpCode::VariableIntegerDelay as i32,
            "DiscreteTimeIntegrator" => OpCode::DiscreteTimeIntegrator as i32,
            "DiscreteTransferFcn" => OpCode::DiscreteTransferFcn as i32,
            "DiscreteFilter" => OpCode::DiscreteFilter as i32,
            "DiscreteFIRFilter" => OpCode::DiscreteFIRFilter as i32,
            "DiscretePID" => OpCode::DiscretePID as i32,
            "Difference" => OpCode::Difference as i32,
            "DiscreteDerivative" => OpCode::DiscreteDerivative as i32,
            "Memory" => OpCode::Memory as i32,
            "ZeroOrderHold" => OpCode::ZeroOrderHold as i32,
            "TransferFcnFirstOrder" => OpCode::TransferFcnFirstOrder as i32,
            "TransferFcnLeadLag" => OpCode::TransferFcnLeadLag as i32,
            "TransferFcnRealZero" => OpCode::TransferFcnRealZero as i32,
            "PropagationDelay" => OpCode::PropagationDelay as i32,
            "DeadZone" => OpCode::DeadZone as i32,
            "DeadZoneDynamic" => OpCode::DeadZoneDynamic as i32,
            "Backlash" => OpCode::Backlash as i32,
            "CoulombFriction" => OpCode::CoulombFriction as i32,
            "Quantizer" => OpCode::Quantizer as i32,
            "RateLimiterDynamic" => OpCode::RateLimiterDynamic as i32,
            "PWMBlock" => OpCode::PWM as i32,
            "VariablePulseGenerator" => OpCode::VariablePulseGenerator as i32,
            "WrapToZero" => OpCode::WrapToZero as i32,
            "HitCrossing" => OpCode::HitCrossing as i32,
            "SaturationDynamic" => OpCode::SaturationDynamic as i32,
            "BitwiseOperator" => OpCode::BitwiseOperator as i32,
            "BitClear" => OpCode::BitClear as i32,
            "BitSet" => OpCode::BitSet as i32,
            "BitToIntegerConverter" => OpCode::BitToIntegerConverter as i32,
            "IntegerToBitConverter" => OpCode::IntegerToBitConverter as i32,
            "ExtractBits" => OpCode::ExtractBits as i32,
            "ShiftArithmetic" => OpCode::ShiftArithmetic as i32,
            "CombinatorialLogic" => OpCode::CombinatorialLogic as i32,
            "CompareToConstant" => OpCode::CompareToConstant as i32,
            "CompareToZero" => OpCode::CompareToZero as i32,
            "DetectChange" => OpCode::DetectChange as i32,
            "DetectDecrease" => OpCode::DetectDecrease as i32,
            "DetectFallNegative" => OpCode::DetectFallNegative as i32,
            "DetectFallNonpositive" => OpCode::DetectFallNonpositive as i32,
            "DetectIncrease" => OpCode::DetectIncrease as i32,
            "DetectRiseNonnegative" => OpCode::DetectRiseNonnegative as i32,
            "DetectRisePositive" => OpCode::DetectRisePositive as i32,
            "IntervalTest" => OpCode::IntervalTest as i32,
            "IntervalTestDynamic" => OpCode::IntervalTestDynamic as i32,
            "LogicalOperator" => OpCode::LogicalOperator as i32,
            "Switch" => OpCode::Switch as i32,
            "MultiportSwitch" => OpCode::MultiportSwitch as i32,
            "Merge" => OpCode::Merge as i32,
            "Selector" => OpCode::Selector as i32,
            "IndexVector" => OpCode::IndexVector as i32,
            "ManualSwitch" => OpCode::ManualSwitch as i32,
            "Goto" => OpCode::Goto as i32,
            "From" => OpCode::From as i32,
            "GotoTagVisibility" => OpCode::GotoTagVisibility as i32,
            "BusCreator" => OpCode::BusCreator as i32,
            "BusSelector" => OpCode::BusSelector as i32,
            "BusAssignment" => OpCode::BusAssignment as i32,
            "DataStoreMemory" => OpCode::DataStoreMemory as i32,
            "DataStoreRead" => OpCode::DataStoreRead as i32,
            "DataStoreWrite" => OpCode::DataStoreWrite as i32,
            "StateReader" => OpCode::StateReader as i32,
            "StateWriter" => OpCode::StateWriter as i32,
            "ParameterWriter" => OpCode::ParameterWriter as i32,
            "VariantSource" => OpCode::VariantSource as i32,
            "VariantSink" => OpCode::VariantSink as i32,
            "DirectLookupTable" => OpCode::DirectLookupTable as i32,
            "InterpolationUsingPrelookup" => OpCode::InterpolationUsingPrelookup as i32,
            "LookupTableDynamic" => OpCode::LookupTableDynamic as i32,
            "Prelookup" => OpCode::Prelookup as i32,
            "SineLookup" => OpCode::SineLookup as i32,
            "ToWorkspace" => OpCode::ToWorkspace as i32,
            "ToFile" => OpCode::ToFile as i32,
            "Outport" => OpCode::Outport as i32,
            "Terminator" => OpCode::Terminator as i32,
            "StopSimulation" => OpCode::StopSimulation as i32,
            "Record" => OpCode::Record as i32,
            "Abs" => OpCode::Abs as i32,
            "Bias" => OpCode::Bias as i32,
            "MathFunction" => OpCode::MathFunction as i32,
            "TrigonometricFunction" => OpCode::TrigonometricFunction as i32,
            "RoundingFunction" => OpCode::RoundingFunction as i32,
            "Sqrt" => OpCode::Sqrt as i32,
            "MinMax" => OpCode::MinMax as i32,
            "MinMaxRunning" => OpCode::MinMaxRunning as i32,
            "Polynomial" => OpCode::Polynomial as i32,
            "DotProduct" => OpCode::DotProduct as i32,
            "MatrixMultiply" => OpCode::MatrixMultiply as i32,
            "CrossProduct" => OpCode::CrossProduct as i32,
            "HermitianTranspose" => OpCode::HermitianTranspose as i32,
            "Transpose" => OpCode::Transpose as i32,
            "MatrixConcatenate" => OpCode::MatrixConcatenate as i32,
            "VectorConcatenate" => OpCode::VectorConcatenate as i32,
            "MatrixSum" => OpCode::MatrixSum as i32,
            "Reshape" => OpCode::Reshape as i32,
            "Squeeze" => OpCode::Squeeze as i32,
            "PermuteDimensions" => OpCode::PermuteDimensions as i32,
            "ProductOfElements" => OpCode::ProductOfElements as i32,
            "WeightedSampleTimeMath" => OpCode::WeightedSampleTimeMath as i32,
            "Divide" => OpCode::Divide as i32,
            "IdentityMatrix" => OpCode::IdentityMatrix as i32,
            "MATLABFunction" => OpCode::MATLABFunction as i32,
            "CFunction" => OpCode::CFunction as i32,
            "SFunction" => OpCode::SFunction as i32,
            "SimulinkFunction" => OpCode::SimulinkFunction as i32,
            "InterpretedMATLABFunction" => OpCode::InterpretedMATLABFunction as i32,
            "CCaller" => OpCode::CCaller as i32,
            "Level2SFunction" => OpCode::Level2SFunction as i32,
            "DataTypeConversion" => OpCode::DataTypeConversion as i32,
            "DataTypeConversionInherited" => OpCode::DataTypeConversionInherited as i32,
            "DataTypeDuplicate" => OpCode::DataTypeDuplicate as i32,
            "DataTypePropagation" => OpCode::DataTypePropagation as i32,
            "DataTypeScalingStrip" => OpCode::DataTypeScalingStrip as i32,
            "RateTransition" => OpCode::RateTransition as i32,
            "SignalConversion" => OpCode::SignalConversion as i32,
            "SignalSpecification" => OpCode::SignalSpecification as i32,
            "UnitConversion" => OpCode::UnitConversion as i32,
            "Width" => OpCode::Width as i32,
            "Probe" => OpCode::Probe as i32,
            "WeightedSampleTime" => OpCode::WeightedSampleTime as i32,
            "Assertion" => OpCode::Assertion as i32,
            "CheckStaticRange" => OpCode::CheckStaticRange as i32,
            "CheckDynamicRange" => OpCode::CheckDynamicRange as i32,
            "CheckDiscreteGradient" => OpCode::CheckDiscreteGradient as i32,
            "CheckInputResolution" => OpCode::CheckInputResolution as i32,
            "CheckStaticGap" => OpCode::CheckStaticGap as i32,
            "CheckDynamicGap" => OpCode::CheckDynamicGap as i32,
            "CheckStaticBound" => OpCode::CheckStaticBound as i32,
            "CheckDynamicBound" => OpCode::CheckDynamicBound as i32,
            "ModelInfo" => OpCode::ModelInfo as i32,
            "DocBlock" => OpCode::DocBlock as i32,
            "BlockSupportTable" => OpCode::BlockSupportTable as i32,
            "DateTimeClock" => OpCode::DateTimeClock as i32,
            "DateTimeConverter" => OpCode::DateTimeConverter as i32,
            "StringConstant" => OpCode::StringConstant as i32,
            "StringToASCII" => OpCode::StringToASCII as i32,
            "ASCIIToString" => OpCode::ASCIIToString as i32,
            "ComposeString" => OpCode::ComposeString as i32,
            "ScanString" => OpCode::ScanString as i32,
            "StringCompare" => OpCode::StringCompare as i32,
            "StringConcatenate" => OpCode::StringConcatenate as i32,
            "StringFind" => OpCode::StringFind as i32,
            "StringLength" => OpCode::StringLength as i32,
            "StringToDouble" => OpCode::StringToDouble as i32,
            "StringToSingle" => OpCode::StringToSingle as i32,
            "StringToEnum" => OpCode::StringToEnum as i32,
            "Substring" => OpCode::Substring as i32,
            "ToString" => OpCode::ToString as i32,
            "Knob" => OpCode::Knob as i32,
            "Slider" => OpCode::Slider as i32,
            "Gauge" => OpCode::Gauge as i32,
            "Lamp" => OpCode::Lamp as i32,
            "DashboardDisplay" => OpCode::DashboardDisplay as i32,
            "Button" => OpCode::Button as i32,
            "CallbackButton" => OpCode::CallbackButton as i32,
            "CircularGauge" => OpCode::CircularGauge as i32,
            "IncrementStoredInteger" => OpCode::IncrementStoredInteger as i32,
            "DecrementStoredInteger" => OpCode::DecrementStoredInteger as i32,
            "TransferFcnDirectFormII" => OpCode::TransferFcnDirectFormII as i32,
            "TransferFcnDirectFormIITranspose" => OpCode::TransferFcnDirectFormIITranspose as i32,
            "Send" => OpCode::Send as i32,
            "Receive" => OpCode::Receive as i32,
            "Queue" => OpCode::Queue as i32,
            "MessageTriggeredSubsystem" => OpCode::MessageTriggeredSubsystem as i32,
            "EventBasedSubsystem" => OpCode::EventBasedSubsystem as i32,
            _ => return Err(pyo3::exceptions::PyValueError::new_err(format!("Unknown block type: {}", class_name))),
        };
        
        // Determine n_state from estados_iniciales or block class
        let n_state = if !estados_iniciales.is_empty() { estados_iniciales.len() } else { 0 };
        
        // Create PyBloque and add to model
        let mut py_bloque = PyBloque::new(
            op,
            n_in,
            vec![], // in_idx will be set by model
            n_out,
            vec![], // out_idx will be set by model
            param.len(),
            param,
            n_state,
            self.inner.dt,
            ts,
        );
        
        // Set initial states
        py_bloque.inner.state = estados_iniciales;
        
        self.inner.add_bloque(py_bloque.inner);
        Ok(())
    }

    fn set_alg_list(&mut self, alg_list: Vec<i64>) {
        self.inner.set_alg_list(alg_list);
    }

    fn sim_iniciar(&mut self) -> i32 {
        self.inner.sim_iniciar()
    }

    #[getter]
    fn sig(&self) -> Vec<f64> {
        self.inner.sig.clone()
    }

    #[getter]
    fn t(&self) -> f64 {
        self.inner.t
    }

    #[getter]
    fn dt(&self) -> f64 {
        self.inner.dt
    }
}

/// Python wrapper for Bloque
#[pyclass]
#[derive(Clone)]
pub struct PyBloque {
    inner: Bloque,
}

#[pymethods]
impl PyBloque {
    #[new]
    #[pyo3(signature = (op, n_in, in_idx, n_out, out_idx, n_param, param, n_state, dt, ts))]
    fn new(
        op: i32,
        n_in: usize,
        in_idx: Vec<i64>,
        n_out: usize,
        out_idx: Vec<i64>,
        n_param: usize,
        param: Vec<f64>,
        n_state: usize,
        dt: f64,
        ts: f64,
    ) -> Self {
        Self {
            inner: Bloque::new(
                OpCode::from(op),
                n_in,
                in_idx,
                n_out,
                out_idx,
                n_param,
                param,
                n_state,
                dt,
                ts,
            ),
        }
    }

    /// Set initial states
    fn set_state(&mut self, state: Vec<f64>) {
        self.inner.state = state;
    }
}
} // end python_bindings module