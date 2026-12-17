//! bloques_crysi_core - Simulation engine for bloques_crysi in Rust
//!
//! This crate provides the core simulation engine ported from C to Rust.

use thiserror::Error;

pub mod blocks;
pub mod model;
pub mod mna;
pub mod mna_netlist;
pub mod solver;
pub mod native_sim;
pub mod compiled_graph;
pub mod codegen_hil;

use blocks::*;
use model::*;
use solver::*;
use compiled_graph::*;
pub use native_sim::{NativeSimulator, SimConfig, SimulationResult};

// Re-export for native Rust usage
pub use blocks::Bloque;
pub use model::Modelo;
pub use solver::{AlgebraicSolver, IntegrationMethod, StateVector, integrate_euler, integrate_rk4};
pub use compiled_graph::{CompiledGraph, ExecPhase, ExecStep, PwmEvent, detect_pwm_events};
pub use mna_netlist::{MnaRuntime, compile_from_json, is_mna_block, validate_runtime, MNA_BLOCKS};
pub use codegen_hil::{HilConfig, HilTarget, generate_hil_model, generate_c_code, HilModel, MemoryLayout};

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
    #[error("MNA error: {0}")]
    MnaError(String),
}

/// Result type for simulation operations
pub type SimResult<T> = Result<T, SimError>;

#[cfg(test)]
mod tests {
    use super::{NativeSimulator, SimConfig};

    #[test]
    fn test_boost_converter_with_scope() {
        // Test case that reproduces the panic at native_sim.rs:191
        // Boost converter with Scope - this used to panic with "index out of bounds: the len is 0 but the index is 0"
        let model_json = r#"{
            "blocks": [
                {"id": "vin", "block_type": "Constant", "name": "Vin", "params": {"value": 12.0}},
                {"id": "duty", "block_type": "Constant", "name": "Duty", "params": {"value": 0.5}},
                {"id": "boost", "block_type": "BoostConverter", "name": "Boost", "params": {"L": 0.0022, "C": 0.00022, "R": 20.0, "fsw": 2000.0}},
                {"id": "scope_v", "block_type": "Scope", "name": "Vout", "params": {}},
                {"id": "scope_i", "block_type": "Scope", "name": "Iin", "params": {}}
            ],
            "connections": [
                {"from_block": "vin", "from_port": 0, "to_block": "boost", "to_port": 0},
                {"from_block": "duty", "from_port": 0, "to_block": "boost", "to_port": 1},
                {"from_block": "boost", "from_port": 0, "to_block": "scope_v", "to_port": 0},
                {"from_block": "boost", "from_port": 1, "to_block": "scope_i", "to_port": 0}
            ]
        }"#;

        let config = SimConfig {
            dt: 1e-6,
            t_final: 2.0,
            method: 0,
            num_samples: Some(2001),
            record_scopes: true,
        };

        let mut simulator = NativeSimulator::from_gui_model(model_json, config)
            .expect("Failed to create simulator from Boost converter model");
        
        let result = simulator.run();
        
        // Verify we got results
        assert!(!result.time.is_empty(), "Time vector should not be empty");
        assert!(result.signals.contains_key("Vout"), "Should have Vout signal");
        assert!(result.signals.contains_key("Iin"), "Should have Iin signal");
        assert_eq!(result.time.len(), result.signals["Vout"].len(), "Time and signal lengths should match");
        
        // Numerical verification: Vout should approach Vin/(1-D) = 12/(1-0.5) = 24V
        let vout = &result.signals["Vout"];
        let vout_max = vout.iter().copied().fold(f64::NEG_INFINITY, f64::max);
        let vout_final = vout.last().copied().unwrap_or(0.0);
        assert!(vout_max > 1.0, "Vout should have non-zero values, max={}", vout_max);
        assert!((vout_final - 24.0).abs() < 5.0, "Vout final ≈ 24V (Vin/(1-D)), got {}", vout_final);
        
        // Iin should be non-zero
        let iin = &result.signals["Iin"];
        let iin_max = iin.iter().copied().fold(f64::NEG_INFINITY, f64::max);
        assert!(iin_max > 0.1, "Iin should have non-zero values, max={}", iin_max);
    }

    #[test]
    fn test_empty_diagram() {
        // Test with empty diagram - should fail gracefully
        let model_json = r#"{
            "blocks": [],
            "connections": []
        }"#;

        let config = SimConfig::default();
        let result = NativeSimulator::from_gui_model(model_json, config);
        assert!(result.is_err(), "Empty diagram should return error");
    }

    #[test]
    fn test_scope_with_no_inputs() {
        // Test Scope with no connections - should not panic
        let model_json = r#"{
            "blocks": [
                {"id": "scope", "block_type": "Scope", "name": "Scope1", "params": {}}
            ],
            "connections": []
        }"#;

        let config = SimConfig::default();
        let mut simulator = NativeSimulator::from_gui_model(model_json, config)
            .expect("Failed to create simulator");
        
        let result = simulator.run();
        assert!(!result.time.is_empty(), "Should have time data even with unconnected scope");
    }
}

