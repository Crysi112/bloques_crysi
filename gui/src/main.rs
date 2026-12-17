// crysi-gui — Editor de diagramas de bloques estilo LTspice / Simscape Electrical
// GUI nativa en Rust (eframe/egui). Lienzo estilo LTspice, rejilla de puntos, bloques vectoriales,
// puertos diferenciados (señal vs potencia), iconos IEEE/IEC, enrutamiento ortogonal,
// librería lateral con drag & drop, simulación via Python/C.
//
// El modelo se guarda como JSON y se simula con el núcleo C existente a
// través de gui/runner.py (Python). La GUI no reimplementa la física.

use eframe::egui;
use egui::{
    Align2, Align, Color32, FontId, Key, Id,
    Painter, PointerButton, Pos2, Rect, Response, Sense, Shape, Stroke,
    StrokeKind, Ui, Vec2,
    Window, Layout,
};
use egui_plot::{Line, Plot, PlotPoints, PlotUi};
use serde::{Deserialize, Serialize};
use serde_json;
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::path::PathBuf;
use std::sync::mpsc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::{Instant, Duration};
use std::io::Write;
use std::env;
use uuid::Uuid;
use csv::Writer;
use serialport;

// Native simulation
use bloques_crysi_core::{NativeSimulator, SimConfig, SimulationResult};

mod hil_vm;
pub use hil_vm::{compile_model, CompileResult, TunableParam, serialize_cmd_load, serialize_cmd_set_reg, serialize_cmd_ctrl, CTRL_STOP, CTRL_RUN, CTRL_RESET, CTRL_PWM_ENABLE, CTRL_PWM_DISABLE, CTRL_TRIGGER_TRANSIENT};

mod icons;
pub use icons::{CadIcon, draw_cad_icon};

// ============================================================ CONSTANTES VISUALES (tema oscuro)

const GRID_SPACING: f32 = 20.0;
const GRID_DOT_RADIUS: f32 = 1.0;

// Superficies: lienzo < paneles < tarjetas, con contraste creciente.
const CANVAS_BG: Color32 = Color32::from_rgb(24, 27, 33);               // #181B21 - lienzo
const PANEL_BG: Color32 = Color32::from_rgb(32, 36, 44);                // #20242C - paneles laterales
const CARD_BG: Color32 = Color32::from_rgb(42, 47, 57);                 // #2A2F39 - controles/tarjetas
const CARD_HOVER_BG: Color32 = Color32::from_rgb(52, 58, 70);           // #343A46
const BORDER_COLOR: Color32 = Color32::from_rgb(58, 65, 78);            // #3A414E - separadores
const GRID_DOT_COLOR: Color32 = Color32::from_rgb(48, 54, 64);          // #303640 - puntos de rejilla

// Texto
const TEXT_PRIMARY: Color32 = Color32::from_rgb(230, 234, 242);         // #E6EAF2
const TEXT_MUTED: Color32 = Color32::from_rgb(154, 164, 181);           // #9AA4B5

// Acento global de la interfaz.
const ACCENT: Color32 = Color32::from_rgb(76, 141, 255);                // #4C8DFF

// Bloques
const BLOCK_BG: Color32 = Color32::from_rgb(47, 53, 64);                // #2F3540
const BLOCK_HEADER_BG: Color32 = Color32::from_rgb(58, 66, 82);         // #3A4252
const BLOCK_BORDER: Color32 = Color32::from_rgb(74, 82, 98);            // #4A5262
const BLOCK_BORDER_WIDTH: f32 = 1.0;
const BLOCK_BORDER_RADIUS: f32 = 6.0;
const BLOCK_HEADER_HEIGHT: f32 = 14.0;
const BLOCK_SHADOW: Color32 = Color32::from_rgba_premultiplied(0, 0, 0, 90);
const BLOCK_SELECTED_BORDER: Color32 = ACCENT;
const BLOCK_SELECTED_BORDER_WIDTH: f32 = 2.0;
const PORT_SIGNAL_COLOR: Color32 = Color32::from_rgb(127, 178, 255);    // #7FB2FF - señal
const PORT_POWER_COLOR: Color32 = Color32::from_rgb(255, 184, 107);     // #FFB86B - potencia
const PORT_SIGNAL_SIZE: f32 = 6.0;
const PORT_POWER_SIZE: f32 = 5.0;
const PORT_LABEL_FONT_SIZE: f32 = 10.0;
const PORT_LABEL_COLOR: Color32 = Color32::from_rgb(174, 184, 200);     // #AEB8C8 - etiquetas
const PORT_SPACING: f32 = 20.0;
const BLOCK_NAME_FONT_SIZE: f32 = 11.0;
const BLOCK_NAME_COLOR: Color32 = TEXT_PRIMARY;
const BLOCK_NAME_OFFSET: f32 = 18.0;
const WIRE_COLOR: Color32 = Color32::from_rgb(110, 203, 139);           // #6ECB8B - cables
const WIRE_WIDTH: f32 = 1.5;
const WIRE_ARROW_SIZE: f32 = 6.0;
const BRANCH_POINT_RADIUS: f32 = 3.0;
const DISCONNECTED_PORT_COLOR: Color32 = Color32::from_rgb(255, 107, 107); // #FF6B6B
const SELECTION_RECT_FILL: Color32 = Color32::from_rgba_premultiplied(76, 141, 255, 40);
const SELECTION_RECT_STROKE: Color32 = ACCENT;
const RESIZE_HANDLE_SIZE: f32 = 6.0;
const RESIZE_HANDLE_COLOR: Color32 = ACCENT;
const SIDEBAR_WIDTH: f32 = 270.0;
const INSPECTOR_WIDTH: f32 = 290.0;
const TOPBAR_HEIGHT: f32 = 34.0;
const SCOPE_WINDOW_WIDTH: f32 = 640.0;
const SCOPE_WINDOW_HEIGHT: f32 = 320.0;
const ICON_STROKE_WIDTH: f32 = 1.5;
const ICON_COLOR: Color32 = Color32::from_rgb(201, 212, 228);           // #C9D4E4 - iconos

// ============================================================ TIPOS DE PUERTO

#[derive(Clone, Copy, PartialEq, Eq, Debug, Serialize, Deserialize)]
pub enum PortType {
    Signal,  // Chevron arrow (>)
    Power,   // Solid square
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, Serialize, Deserialize)]
pub enum PortDir {
    Input,
    Output,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct PortDef {
    #[serde(default = "uuid::Uuid::new_v4")]
    pub id: Uuid,
    pub name: String,
    pub port_type: PortType,
    pub dir: PortDir,
}

// ============================================================ TIPO DE BLOQUE CON ICONOS

#[derive(Serialize, Deserialize, Clone, Copy, PartialEq, Eq, Debug, Hash)]
#[serde(rename_all = "PascalCase")]
pub enum BlockType {
    // Sources
    Constant,
    Step,
    Sine,
    Ramp,
    Pulse,
    ThreePhaseSource,
    SignalGenerator,
    Chirp,
    RandomNumber,
    UniformRandom,
    Clock,
    DigitalClock,
    CounterFreeRunning,
    CounterLimited,
    RepeatingSequence,
    Ground,
    // Math
    Gain,
    Sum,
    Product,
    Divide,
    Abs,
    MathFunction,
    Trigonometric,
    Rounding,
    Sqrt,
    MinMax,
    Polynomial,
    DotProduct,
    MatrixMultiply,
    Transpose,
    // Nonlinear
    Saturation,
    DeadZone,
    Backlash,
    Quantizer,
    Relay,
    RateLimiter,
    // Continuous
    Integrator,
    TransferFcn,
    StateSpace,
    ZeroPole,
    Derivative,
    SecondOrderIntegrator,
    TransportDelay,
    // Discrete
    UnitDelay,
    DiscreteTransferFcn,
    DiscreteFilter,
    DiscretePID,
    Memory,
    ZeroOrderHold,
    // Electrical Machines
    DCMachine,
    SyncMachine,
    InductionMachine,
    PMSM,
    // Power Electronics
    BuckConverter,
    BoostConverter,
    BuckBoostConverter,
    ThreePhaseRectifier,
    ThreePhaseInverter,
    SinglePhaseInverter,
    Transformer,
    // Passive
    Resistor,
    Inductor,
    Capacitor,
    // Control
    PID,
    Scope,
    Display,
    // Signal Routing
    Mux,
    Demux,
    Switch,
    MultiportSwitch,
    Merge,
    Selector,
    BusCreator,
    BusSelector,
    // Measurements
    PowerMeter,
    VoltageMeasurement,
    CurrentMeasurement,
    // Protection
    OvercurrentRelay,
    DifferentialRelay,
    DistanceRelay,
    CircuitBreaker,
    // Battery/Solar
    BatteryECM,
    SolarPanel,
    // Logic
    LogicalOperator,
    RelationalOperator,
    // Other
    Subsystem,
    Inport,
    Outport,
    Terminator,
    Goto,
    From,
}

impl BlockType {
    fn label(&self) -> &'static str {
        match self {
            BlockType::Constant => "Constant",
            BlockType::Step => "Step",
            BlockType::Sine => "Sine Wave",
            BlockType::Ramp => "Ramp",
            BlockType::Pulse => "Pulse Generator",
            BlockType::ThreePhaseSource => "Three-Phase Source",
            BlockType::SignalGenerator => "Signal Generator",
            BlockType::Chirp => "Chirp Signal",
            BlockType::RandomNumber => "Random Number",
            BlockType::UniformRandom => "Uniform Random",
            BlockType::Clock => "Clock",
            BlockType::DigitalClock => "Digital Clock",
            BlockType::CounterFreeRunning => "Free-Running Counter",
            BlockType::CounterLimited => "Limited Counter",
            BlockType::RepeatingSequence => "Repeating Sequence",
            BlockType::Ground => "Ground",
            BlockType::Gain => "Gain",
            BlockType::Sum => "Sum",
            BlockType::Product => "Product",
            BlockType::Divide => "Divide",
            BlockType::Abs => "Abs",
            BlockType::MathFunction => "Math Function",
            BlockType::Trigonometric => "Trigonometric",
            BlockType::Rounding => "Rounding",
            BlockType::Sqrt => "Sqrt",
            BlockType::MinMax => "MinMax",
            BlockType::Polynomial => "Polynomial",
            BlockType::DotProduct => "Dot Product",
            BlockType::MatrixMultiply => "Matrix Multiply",
            BlockType::Transpose => "Transpose",
            BlockType::Saturation => "Saturation",
            BlockType::DeadZone => "Dead Zone",
            BlockType::Backlash => "Backlash",
            BlockType::Quantizer => "Quantizer",
            BlockType::Relay => "Relay",
            BlockType::RateLimiter => "Rate Limiter",
            BlockType::Integrator => "Integrator",
            BlockType::TransferFcn => "Transfer Fcn",
            BlockType::StateSpace => "State-Space",
            BlockType::ZeroPole => "Zero-Pole",
            BlockType::Derivative => "Derivative",
            BlockType::SecondOrderIntegrator => "Second-Order Integrator",
            BlockType::TransportDelay => "Transport Delay",
            BlockType::UnitDelay => "Unit Delay",
            BlockType::DiscreteTransferFcn => "Discrete Transfer Fcn",
            BlockType::DiscreteFilter => "Discrete Filter",
            BlockType::DiscretePID => "Discrete PID",
            BlockType::Memory => "Memory",
            BlockType::ZeroOrderHold => "Zero-Order Hold",
            BlockType::DCMachine => "DC Machine",
            BlockType::SyncMachine => "Synchronous Machine",
            BlockType::InductionMachine => "Induction Machine",
            BlockType::PMSM => "PMSM",
            BlockType::BuckConverter => "Buck Converter",
            BlockType::BoostConverter => "Boost Converter",
            BlockType::BuckBoostConverter => "Buck-Boost Converter",
            BlockType::ThreePhaseRectifier => "3-Phase Rectifier",
            BlockType::ThreePhaseInverter => "3-Phase Inverter",
            BlockType::SinglePhaseInverter => "1-Phase Inverter",
            BlockType::Transformer => "Transformer",
            BlockType::Resistor => "Resistor",
            BlockType::Inductor => "Inductor",
            BlockType::Capacitor => "Capacitor",
            BlockType::PID => "PID Controller",
            BlockType::Scope => "Scope",
            BlockType::Display => "Display",
            BlockType::Mux => "Mux",
            BlockType::Demux => "Demux",
            BlockType::Switch => "Switch",
            BlockType::MultiportSwitch => "Multiport Switch",
            BlockType::Merge => "Merge",
            BlockType::Selector => "Selector",
            BlockType::BusCreator => "Bus Creator",
            BlockType::BusSelector => "Bus Selector",
            BlockType::PowerMeter => "Power Meter",
            BlockType::VoltageMeasurement => "Voltage Measurement",
            BlockType::CurrentMeasurement => "Current Measurement",
            BlockType::OvercurrentRelay => "Overcurrent Relay",
            BlockType::DifferentialRelay => "Differential Relay",
            BlockType::DistanceRelay => "Distance Relay",
            BlockType::CircuitBreaker => "Circuit Breaker",
            BlockType::BatteryECM => "Battery (ECM)",
            BlockType::SolarPanel => "Solar Panel",
            BlockType::LogicalOperator => "Logical Operator",
            BlockType::RelationalOperator => "Relational Operator",
            BlockType::Subsystem => "Subsystem",
            BlockType::Inport => "Inport",
            BlockType::Outport => "Outport",
            BlockType::Terminator => "Terminator",
            BlockType::Goto => "Goto",
            BlockType::From => "From",
        }
    }

    fn category(&self) -> BlockCategory {
        match self {
            BlockType::Constant | BlockType::Step | BlockType::Sine | BlockType::Ramp
            | BlockType::Pulse | BlockType::ThreePhaseSource | BlockType::SignalGenerator
            | BlockType::Chirp | BlockType::RandomNumber | BlockType::UniformRandom
            | BlockType::Clock | BlockType::DigitalClock | BlockType::CounterFreeRunning
            | BlockType::CounterLimited | BlockType::RepeatingSequence | BlockType::Ground
            => BlockCategory::Sources,

            BlockType::Gain | BlockType::Sum | BlockType::Product | BlockType::Divide
            | BlockType::Abs | BlockType::MathFunction | BlockType::Trigonometric
            | BlockType::Rounding | BlockType::Sqrt | BlockType::MinMax
            | BlockType::Polynomial | BlockType::DotProduct | BlockType::MatrixMultiply
            | BlockType::Transpose => BlockCategory::Math,

            BlockType::Saturation | BlockType::DeadZone | BlockType::Backlash
            | BlockType::Quantizer | BlockType::Relay | BlockType::RateLimiter
            => BlockCategory::Nonlinear,

            BlockType::Integrator | BlockType::TransferFcn | BlockType::StateSpace
            | BlockType::ZeroPole | BlockType::Derivative | BlockType::SecondOrderIntegrator
            | BlockType::TransportDelay => BlockCategory::Continuous,

            BlockType::UnitDelay | BlockType::DiscreteTransferFcn | BlockType::DiscreteFilter
            | BlockType::DiscretePID | BlockType::Memory | BlockType::ZeroOrderHold
            => BlockCategory::Discrete,

            BlockType::DCMachine | BlockType::SyncMachine | BlockType::InductionMachine
            | BlockType::PMSM => BlockCategory::Machines,

            BlockType::BuckConverter | BlockType::BoostConverter | BlockType::BuckBoostConverter
            | BlockType::ThreePhaseRectifier | BlockType::ThreePhaseInverter
            | BlockType::SinglePhaseInverter => BlockCategory::PowerElectronics,

            BlockType::Transformer | BlockType::Resistor | BlockType::Inductor
            | BlockType::Capacitor => BlockCategory::Passive,

            BlockType::PID | BlockType::Scope | BlockType::Display
            => BlockCategory::Control,

            BlockType::Mux | BlockType::Demux | BlockType::Switch | BlockType::MultiportSwitch
            | BlockType::Merge | BlockType::Selector | BlockType::BusCreator
            | BlockType::BusSelector => BlockCategory::SignalRouting,

            BlockType::PowerMeter | BlockType::VoltageMeasurement | BlockType::CurrentMeasurement
            => BlockCategory::Measurements,

            BlockType::OvercurrentRelay | BlockType::DifferentialRelay
            | BlockType::DistanceRelay | BlockType::CircuitBreaker
            => BlockCategory::Protection,

            BlockType::BatteryECM | BlockType::SolarPanel => BlockCategory::EnergyStorage,

            BlockType::LogicalOperator | BlockType::RelationalOperator => BlockCategory::Logic,

            BlockType::Subsystem | BlockType::Inport | BlockType::Outport
            | BlockType::Terminator | BlockType::Goto | BlockType::From
            => BlockCategory::PortsSubsystems,
        }
    }

    fn default_ports(&self) -> Vec<PortDef> {
        let make_port = |name: &str, pt: PortType, dir: PortDir| PortDef {
            id: Uuid::new_v4(),
            name: name.into(),
            port_type: pt,
            dir,
        };
        match self {
            BlockType::Constant | BlockType::Step | BlockType::Sine | BlockType::Ramp
            | BlockType::Pulse | BlockType::SignalGenerator | BlockType::Chirp
            | BlockType::RandomNumber | BlockType::UniformRandom | BlockType::Clock
            | BlockType::DigitalClock | BlockType::CounterFreeRunning
            | BlockType::CounterLimited | BlockType::RepeatingSequence | BlockType::Ground
            => vec![make_port("y", PortType::Signal, PortDir::Output)],

            BlockType::ThreePhaseSource => vec![
                make_port("Va", PortType::Power, PortDir::Output),
                make_port("Vb", PortType::Power, PortDir::Output),
                make_port("Vc", PortType::Power, PortDir::Output),
            ],

            BlockType::Gain => vec![
                make_port("u", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],
            BlockType::Sum => vec![
                make_port("u1", PortType::Signal, PortDir::Input),
                make_port("u2", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],
            BlockType::Product | BlockType::Divide => vec![
                make_port("u1", PortType::Signal, PortDir::Input),
                make_port("u2", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],
            BlockType::Abs | BlockType::MathFunction | BlockType::Trigonometric
            | BlockType::Rounding | BlockType::Sqrt | BlockType::MinMax
            | BlockType::Polynomial => vec![
                make_port("u", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],
            BlockType::DotProduct | BlockType::MatrixMultiply | BlockType::Transpose => vec![
                make_port("u1", PortType::Signal, PortDir::Input),
                make_port("u2", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],

            BlockType::Saturation | BlockType::DeadZone | BlockType::Backlash
            | BlockType::Quantizer | BlockType::Relay | BlockType::RateLimiter => vec![
                make_port("u", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],

            BlockType::Integrator | BlockType::TransferFcn | BlockType::StateSpace
            | BlockType::ZeroPole | BlockType::Derivative | BlockType::SecondOrderIntegrator
            | BlockType::TransportDelay => vec![
                make_port("u", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],

            BlockType::UnitDelay | BlockType::DiscreteTransferFcn | BlockType::DiscreteFilter
            | BlockType::DiscretePID | BlockType::Memory | BlockType::ZeroOrderHold => vec![
                make_port("u", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],

            BlockType::DCMachine => vec![
                make_port("A+", PortType::Power, PortDir::Input),
                make_port("A-", PortType::Power, PortDir::Input),
                make_port("F+", PortType::Power, PortDir::Input),
                make_port("F-", PortType::Power, PortDir::Input),
                make_port("Tm", PortType::Signal, PortDir::Input),
                make_port("w", PortType::Signal, PortDir::Output),
            ],
            BlockType::SyncMachine | BlockType::InductionMachine | BlockType::PMSM => vec![
                make_port("A", PortType::Power, PortDir::Input),
                make_port("B", PortType::Power, PortDir::Input),
                make_port("C", PortType::Power, PortDir::Input),
                make_port("Tm", PortType::Signal, PortDir::Input),
                make_port("w", PortType::Signal, PortDir::Output),
            ],

            BlockType::BuckConverter | BlockType::BoostConverter | BlockType::BuckBoostConverter => vec![
                make_port("Vin", PortType::Power, PortDir::Input),
                make_port("D", PortType::Signal, PortDir::Input),
                make_port("Vout", PortType::Power, PortDir::Output),
                make_port("Iin", PortType::Power, PortDir::Output),
            ],
            BlockType::ThreePhaseRectifier => vec![
                make_port("A", PortType::Power, PortDir::Input),
                make_port("B", PortType::Power, PortDir::Input),
                make_port("C", PortType::Power, PortDir::Input),
                make_port("DC+", PortType::Power, PortDir::Output),
                make_port("DC-", PortType::Power, PortDir::Output),
            ],
            BlockType::ThreePhaseInverter => vec![
                make_port("m", PortType::Signal, PortDir::Input),
                make_port("A", PortType::Power, PortDir::Output),
                make_port("B", PortType::Power, PortDir::Output),
                make_port("C", PortType::Power, PortDir::Output),
                make_port("Ab", PortType::Power, PortDir::Output),
                make_port("Bb", PortType::Power, PortDir::Output),
                make_port("Cb", PortType::Power, PortDir::Output),
            ],
            BlockType::SinglePhaseInverter => vec![
                make_port("m", PortType::Signal, PortDir::Input),
                make_port("AC", PortType::Power, PortDir::Output),
                make_port("GND", PortType::Power, PortDir::Output),
            ],

            BlockType::Transformer => vec![
                make_port("P1", PortType::Power, PortDir::Input),
                make_port("P2", PortType::Power, PortDir::Input),
                make_port("S1", PortType::Power, PortDir::Output),
                make_port("S2", PortType::Power, PortDir::Output),
            ],
            BlockType::Resistor | BlockType::Inductor | BlockType::Capacitor => vec![
                make_port("+", PortType::Power, PortDir::Input),
                make_port("-", PortType::Power, PortDir::Output),
            ],

            BlockType::PID => vec![
                make_port("u", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],
            BlockType::Scope => vec![
                make_port("u1", PortType::Signal, PortDir::Input),
                make_port("u2", PortType::Signal, PortDir::Input),
            ],
            BlockType::Display => vec![
                make_port("u", PortType::Signal, PortDir::Input),
            ],

            BlockType::Mux => vec![
                make_port("u1", PortType::Signal, PortDir::Input),
                make_port("u2", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],
            BlockType::Demux => vec![
                make_port("u", PortType::Signal, PortDir::Input),
                make_port("y1", PortType::Signal, PortDir::Output),
                make_port("y2", PortType::Signal, PortDir::Output),
            ],
            BlockType::Switch => vec![
                make_port("u1", PortType::Signal, PortDir::Input),
                make_port("u2", PortType::Signal, PortDir::Input),
                make_port("ctrl", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],
            BlockType::MultiportSwitch => vec![
                make_port("u1", PortType::Signal, PortDir::Input),
                make_port("u2", PortType::Signal, PortDir::Input),
                make_port("u3", PortType::Signal, PortDir::Input),
                make_port("ctrl", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],
            BlockType::Merge => vec![
                make_port("u1", PortType::Signal, PortDir::Input),
                make_port("u2", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],
            BlockType::Selector => vec![
                make_port("u", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],
            BlockType::BusCreator => vec![
                make_port("in1", PortType::Signal, PortDir::Input),
                make_port("in2", PortType::Signal, PortDir::Input),
                make_port("bus", PortType::Signal, PortDir::Output),
            ],
            BlockType::BusSelector => vec![
                make_port("bus", PortType::Signal, PortDir::Input),
                make_port("out1", PortType::Signal, PortDir::Output),
                make_port("out2", PortType::Signal, PortDir::Output),
            ],

            BlockType::PowerMeter => vec![
                make_port("V1", PortType::Power, PortDir::Input),
                make_port("V2", PortType::Power, PortDir::Input),
                make_port("V3", PortType::Power, PortDir::Input),
                make_port("I1", PortType::Power, PortDir::Input),
                make_port("I2", PortType::Power, PortDir::Input),
                make_port("I3", PortType::Power, PortDir::Input),
                make_port("M1", PortType::Power, PortDir::Input),
                make_port("M2", PortType::Power, PortDir::Input),
                make_port("P", PortType::Signal, PortDir::Output),
                make_port("Q", PortType::Signal, PortDir::Output),
                make_port("Pmec", PortType::Signal, PortDir::Output),
            ],
            BlockType::VoltageMeasurement => vec![
                make_port("+", PortType::Power, PortDir::Input),
                make_port("-", PortType::Power, PortDir::Input),
                make_port("V", PortType::Signal, PortDir::Output),
            ],
            BlockType::CurrentMeasurement => vec![
                make_port("+", PortType::Power, PortDir::Input),
                make_port("-", PortType::Power, PortDir::Input),
                make_port("I", PortType::Signal, PortDir::Output),
            ],

            BlockType::OvercurrentRelay | BlockType::DifferentialRelay
            | BlockType::DistanceRelay => vec![
                make_port("I", PortType::Power, PortDir::Input),
                make_port("V", PortType::Power, PortDir::Input),
                make_port("Trip", PortType::Signal, PortDir::Output),
                make_port("PickUp", PortType::Signal, PortDir::Output),
                make_port("Info", PortType::Signal, PortDir::Output),
            ],
            BlockType::CircuitBreaker => vec![
                make_port("In", PortType::Power, PortDir::Input),
                make_port("Out", PortType::Power, PortDir::Output),
                make_port("Ctrl", PortType::Signal, PortDir::Input),
            ],

            BlockType::BatteryECM => vec![
                make_port("+", PortType::Power, PortDir::Input),
                make_port("V", PortType::Power, PortDir::Output),
                make_port("SOC", PortType::Signal, PortDir::Output),
                make_port("I", PortType::Signal, PortDir::Output),
                make_port("T", PortType::Signal, PortDir::Output),
                make_port("V1", PortType::Signal, PortDir::Output),
                make_port("V2", PortType::Signal, PortDir::Output),
            ],
            BlockType::SolarPanel => vec![
                make_port("G", PortType::Signal, PortDir::Input),
                make_port("T", PortType::Signal, PortDir::Input),
                make_port("V", PortType::Power, PortDir::Input),
                make_port("I", PortType::Signal, PortDir::Output),
            ],

            BlockType::LogicalOperator => vec![
                make_port("u1", PortType::Signal, PortDir::Input),
                make_port("u2", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],
            BlockType::RelationalOperator => vec![
                make_port("u1", PortType::Signal, PortDir::Input),
                make_port("u2", PortType::Signal, PortDir::Input),
                make_port("y", PortType::Signal, PortDir::Output),
            ],

            BlockType::Subsystem => vec![],
            BlockType::Inport => vec![
                make_port("y", PortType::Signal, PortDir::Output),
            ],
            BlockType::Outport => vec![
                make_port("u", PortType::Signal, PortDir::Input),
            ],
            BlockType::Terminator => vec![
                make_port("u", PortType::Signal, PortDir::Input),
            ],
            BlockType::Goto => vec![
                make_port("u", PortType::Signal, PortDir::Input),
            ],
            BlockType::From => vec![
                make_port("y", PortType::Signal, PortDir::Output),
            ],
        }
    }

    fn icon_kind(&self) -> IconKind {
        match self {
            BlockType::DCMachine => IconKind::DCMachine,
            BlockType::SyncMachine | BlockType::InductionMachine | BlockType::PMSM
            => IconKind::ACMachine,
            BlockType::Transformer => IconKind::Transformer,
            BlockType::BuckConverter | BlockType::BoostConverter | BlockType::BuckBoostConverter
            => IconKind::Converter,
            BlockType::ThreePhaseRectifier | BlockType::ThreePhaseInverter
            | BlockType::SinglePhaseInverter => IconKind::Inverter,
            BlockType::Integrator => IconKind::Integrator,
            BlockType::Sum => IconKind::Sum,
            BlockType::Step => IconKind::Step,
            BlockType::Scope => IconKind::Scope,
            BlockType::Gain => IconKind::Gain,
            BlockType::Constant => IconKind::Constant,
            BlockType::Sine => IconKind::Sine,
            BlockType::Ramp => IconKind::Ramp,
            BlockType::Pulse => IconKind::Pulse,
            BlockType::ThreePhaseSource => IconKind::ThreePhaseSource,
            BlockType::Product | BlockType::Divide => IconKind::Product,
            _ => IconKind::Generic,
        }
    }

    fn is_triangle_shape(&self) -> bool {
        matches!(self, BlockType::Gain)
    }
}

// ============================================================ CATEGORÍAS DE LIBRERÍA

#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash, Serialize, Deserialize)]
pub enum BlockCategory {
    Sources,
    Math,
    Nonlinear,
    Continuous,
    Discrete,
    Machines,
    PowerElectronics,
    Passive,
    Control,
    SignalRouting,
    Measurements,
    Protection,
    EnergyStorage,
    Logic,
    PortsSubsystems,
}

impl BlockCategory {
    fn label(&self) -> &'static str {
        match self {
            BlockCategory::Sources => "Sources",
            BlockCategory::Math => "Math Operations",
            BlockCategory::Nonlinear => "Nonlinear",
            BlockCategory::Continuous => "Continuous",
            BlockCategory::Discrete => "Discrete",
            BlockCategory::Machines => "Electrical Machines",
            BlockCategory::PowerElectronics => "Power Electronics",
            BlockCategory::Passive => "Passive Components",
            BlockCategory::Control => "Control & Sinks",
            BlockCategory::SignalRouting => "Signal Routing",
            BlockCategory::Measurements => "Measurements",
            BlockCategory::Protection => "Protection & Control",
            BlockCategory::EnergyStorage => "Energy Storage",
            BlockCategory::Logic => "Logic & Bit Ops",
            BlockCategory::PortsSubsystems => "Ports & Subsystems",
        }
    }

    /// Acento de color por categoría, usado en el encabezado de los bloques
    /// y en los títulos de la librería/inspector.
    fn accent(&self) -> Color32 {
        match self {
            BlockCategory::Sources => Color32::from_rgb(94, 196, 122),          // verde
            BlockCategory::Math => Color32::from_rgb(96, 150, 255),             // azul
            BlockCategory::Nonlinear => Color32::from_rgb(240, 160, 82),        // naranja
            BlockCategory::Continuous => Color32::from_rgb(72, 190, 222),       // cian
            BlockCategory::Discrete => Color32::from_rgb(170, 124, 232),        // violeta
            BlockCategory::Machines => Color32::from_rgb(226, 118, 158),        // rosa
            BlockCategory::PowerElectronics => Color32::from_rgb(232, 192, 88), // ámbar
            BlockCategory::Passive => Color32::from_rgb(84, 190, 176),          // teal
            BlockCategory::Control => Color32::from_rgb(150, 132, 240),         // índigo
            BlockCategory::SignalRouting => Color32::from_rgb(140, 160, 184),   // gris azulado
            BlockCategory::Measurements => Color32::from_rgb(158, 205, 106),    // lima
            BlockCategory::Protection => Color32::from_rgb(232, 106, 106),      // rojo
            BlockCategory::EnergyStorage => Color32::from_rgb(78, 200, 200),    // turquesa
            BlockCategory::Logic => Color32::from_rgb(122, 140, 226),           // azul-violeta
            BlockCategory::PortsSubsystems => Color32::from_rgb(154, 166, 182), // gris
        }
    }

    fn icon(&self) -> CadIcon {
        match self {
            BlockCategory::Sources => CadIcon::CategorySources,
            BlockCategory::Math => CadIcon::CategoryMath,
            BlockCategory::Nonlinear => CadIcon::CategoryNonlinear,
            BlockCategory::Continuous => CadIcon::CategoryContinuous,
            BlockCategory::Discrete => CadIcon::CategoryDiscrete,
            BlockCategory::Machines => CadIcon::CategoryMachines,
            BlockCategory::PowerElectronics => CadIcon::CategoryPowerElectronics,
            BlockCategory::Passive => CadIcon::CategoryPassive,
            BlockCategory::Control => CadIcon::CategoryControl,
            BlockCategory::SignalRouting => CadIcon::CategorySignalRouting,
            BlockCategory::Measurements => CadIcon::CategoryMeasurements,
            BlockCategory::Protection => CadIcon::CategoryProtection,
            BlockCategory::EnergyStorage => CadIcon::CategoryEnergyStorage,
            BlockCategory::Logic => CadIcon::CategoryLogic,
            BlockCategory::PortsSubsystems => CadIcon::CategorySubsystems,
        }
    }

    fn blocks(&self) -> Vec<BlockType> {
        match self {
            BlockCategory::Sources => vec![
                BlockType::Constant, BlockType::Step, BlockType::Sine, BlockType::Ramp,
                BlockType::Pulse, BlockType::ThreePhaseSource, BlockType::SignalGenerator,
                BlockType::Chirp, BlockType::RandomNumber, BlockType::UniformRandom,
                BlockType::Clock, BlockType::DigitalClock, BlockType::CounterFreeRunning,
                BlockType::CounterLimited, BlockType::RepeatingSequence, BlockType::Ground,
            ],
            BlockCategory::Math => vec![
                BlockType::Gain, BlockType::Sum, BlockType::Product, BlockType::Divide,
                BlockType::Abs, BlockType::MathFunction, BlockType::Trigonometric,
                BlockType::Rounding, BlockType::Sqrt, BlockType::MinMax,
                BlockType::Polynomial, BlockType::DotProduct, BlockType::MatrixMultiply,
                BlockType::Transpose,
            ],
            BlockCategory::Nonlinear => vec![
                BlockType::Saturation, BlockType::DeadZone, BlockType::Backlash,
                BlockType::Quantizer, BlockType::Relay, BlockType::RateLimiter,
            ],
            BlockCategory::Continuous => vec![
                BlockType::Integrator, BlockType::TransferFcn, BlockType::StateSpace,
                BlockType::ZeroPole, BlockType::Derivative, BlockType::SecondOrderIntegrator,
                BlockType::TransportDelay,
            ],
            BlockCategory::Discrete => vec![
                BlockType::UnitDelay, BlockType::DiscreteTransferFcn, BlockType::DiscreteFilter,
                BlockType::DiscretePID, BlockType::Memory, BlockType::ZeroOrderHold,
            ],
            BlockCategory::Machines => vec![
                BlockType::DCMachine, BlockType::SyncMachine, BlockType::InductionMachine,
                BlockType::PMSM,
            ],
            BlockCategory::PowerElectronics => vec![
                BlockType::BuckConverter, BlockType::BoostConverter, BlockType::BuckBoostConverter,
                BlockType::ThreePhaseRectifier, BlockType::ThreePhaseInverter,
                BlockType::SinglePhaseInverter,
            ],
            BlockCategory::Passive => vec![
                BlockType::Transformer, BlockType::Resistor, BlockType::Inductor,
                BlockType::Capacitor,
            ],
            BlockCategory::Control => vec![
                BlockType::PID, BlockType::Scope, BlockType::Display,
            ],
            BlockCategory::SignalRouting => vec![
                BlockType::Mux, BlockType::Demux, BlockType::Switch, BlockType::MultiportSwitch,
                BlockType::Merge, BlockType::Selector, BlockType::BusCreator,
                BlockType::BusSelector,
            ],
            BlockCategory::Measurements => vec![
                BlockType::PowerMeter, BlockType::VoltageMeasurement, BlockType::CurrentMeasurement,
            ],
            BlockCategory::Protection => vec![
                BlockType::OvercurrentRelay, BlockType::DifferentialRelay,
                BlockType::DistanceRelay, BlockType::CircuitBreaker,
            ],
            BlockCategory::EnergyStorage => vec![
                BlockType::BatteryECM, BlockType::SolarPanel,
            ],
            BlockCategory::Logic => vec![
                BlockType::LogicalOperator, BlockType::RelationalOperator,
            ],
            BlockCategory::PortsSubsystems => vec![
                BlockType::Subsystem, BlockType::Inport, BlockType::Outport,
                BlockType::Terminator, BlockType::Goto, BlockType::From,
            ],
        }
    }
}

const ALL_CATEGORIES: &[BlockCategory] = &[
    BlockCategory::Sources,
    BlockCategory::Math,
    BlockCategory::Nonlinear,
    BlockCategory::Continuous,
    BlockCategory::Discrete,
    BlockCategory::Machines,
    BlockCategory::PowerElectronics,
    BlockCategory::Passive,
    BlockCategory::Control,
    BlockCategory::SignalRouting,
    BlockCategory::Measurements,
    BlockCategory::Protection,
    BlockCategory::EnergyStorage,
    BlockCategory::Logic,
    BlockCategory::PortsSubsystems,
];

// ============================================================ TIPO DE ICONO

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum IconKind {
    Generic,
    DCMachine,
    ACMachine,
    Transformer,
    Converter,
    Inverter,
    Integrator,
    Sum,
    Step,
    Scope,
    Gain,
    Constant,
    Sine,
    Ramp,
    Pulse,
    ThreePhaseSource,
    Product,
}

// ============================================================ PARÁMETROS DE BLOQUE

#[derive(Serialize, Deserialize, Clone, Debug, Default, PartialEq)]
#[serde(default)]
pub struct BlockParams {
    pub value: f64,
    pub gain: f64,
    pub signs: String,
    pub amplitude: f64,
    pub frequency: f64,
    pub phase: f64,
    pub offset: f64,
    pub slope: f64,
    pub period: f64,
    pub duty: f64,
    pub kp: f64,
    pub ki: f64,
    pub kd: f64,
    pub tf: f64,
    pub x0: f64,
    pub u_min: f64,
    pub u_max: f64,
    pub num: String,
    pub den: String,
    pub rs: f64,
    pub ls: f64,
    pub lm: f64,
    pub lr: f64,
    pub rr: f64,
    pub p: f64,
    pub j: f64,
    pub bm: f64,
    pub t_friction: f64,
    pub l: f64,
    pub c: f64,
    pub r: f64,
    pub fsw: f64,
    pub resistance: f64,
    pub inductance: f64,
    pub capacitance: f64,
    pub n1: f64,
    pub n2: f64,
    pub q_nom: f64,
    pub v_nom: f64,
    #[serde(alias = "Ts", alias = "sample_time")]
    pub ts: f64,
    pub t_offset: f64,
    #[serde(flatten)]
    pub extra: HashMap<String, serde_json::Value>,
}

impl BlockParams {
    fn new() -> Self {
        Self {
            value: 1.0,
            gain: 1.0,
            signs: "+-".into(),
            amplitude: 1.0,
            frequency: 1.0,
            phase: 0.0,
            offset: 0.0,
            slope: 1.0,
            period: 1.0,
            duty: 0.5,
            kp: 1.0,
            ki: 0.0,
            kd: 0.0,
            tf: 0.0,
            x0: 0.0,
            u_min: -1.0,
            u_max: 1.0,
            num: "1".into(),
            den: "1 1".into(),
            rs: 0.0, ls: 0.0, lm: 0.0, lr: 0.0, rr: 0.0,
            p: 4.0, j: 0.001, bm: 0.0, t_friction: 0.0,
            l: 1e-3, c: 1e-4, r: 10.0, fsw: 5000.0,
            resistance: 10.0, inductance: 1e-3, capacitance: 1e-4,
            n1: 1.0, n2: 1.0,
            q_nom: 60.0, v_nom: 3.65,
            ts: 0.0, t_offset: 0.0,
            extra: HashMap::new(),
        }
    }
}

// ============================================================ BLOQUE

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct Block {
    pub id: Uuid,
    pub block_type: BlockType,
    pub name: String,
    pub pos: [f32; 2],
    pub params: BlockParams,
    #[serde(default)]
    pub ports: Vec<PortDef>,
    #[serde(default)]
    pub size: Option<[f32; 2]>,
}

impl Block {
    fn new(block_type: BlockType, pos: [f32; 2], name: String) -> Self {
        let ports = block_type.default_ports();
        Self {
            id: Uuid::new_v4(),
            block_type,
            name,
            pos,
            params: BlockParams::new(),
            ports,
            size: None,
        }
    }

    fn rect(&self) -> Rect {
        if let Some(size) = self.size {
            return Rect::from_min_size(Pos2::new(self.pos[0], self.pos[1]), Vec2::new(size[0], size[1]));
        }
        let n_in = self.ports.iter().filter(|p| p.dir == PortDir::Input).count();
        let n_out = self.ports.iter().filter(|p| p.dir == PortDir::Output).count();
        let max_ports = n_in.max(n_out).max(1);

        let auto_h = (max_ports as f32 * PORT_SPACING + 16.0).max(44.0);

        let max_in_chars = self.ports.iter()
            .filter(|p| p.dir == PortDir::Input)
            .map(|p| p.name.len())
            .max()
            .unwrap_or(0);
        let max_out_chars = self.ports.iter()
            .filter(|p| p.dir == PortDir::Output)
            .map(|p| p.name.len())
            .max()
            .unwrap_or(0);
        let in_w = max_in_chars as f32 * 6.2;
        let out_w = max_out_chars as f32 * 6.2;
        let auto_w = (in_w + out_w + 52.0).max(84.0);

        Rect::from_min_size(Pos2::new(self.pos[0], self.pos[1]), Vec2::new(auto_w, auto_h))
    }

    fn input_port_at(&self, idx: usize) -> Pos2 {
        let r = self.rect();
        let n_in = self.ports.iter().filter(|p| p.dir == PortDir::Input).count().max(1);
        let max_ports = n_in.max(self.ports.iter().filter(|p| p.dir == PortDir::Output).count().max(1));
        let center_y = r.center().y;
        let start_y = center_y - (max_ports as f32 - 1.0) * PORT_SPACING * 0.5;
        Pos2::new(r.left(), start_y + idx as f32 * PORT_SPACING)
    }

    fn output_port_at(&self, idx: usize) -> Pos2 {
        let r = self.rect();
        let n_out = self.ports.iter().filter(|p| p.dir == PortDir::Output).count().max(1);
        let max_ports = n_out.max(self.ports.iter().filter(|p| p.dir == PortDir::Input).count().max(1));
        let center_y = r.center().y;
        let start_y = center_y - (max_ports as f32 - 1.0) * PORT_SPACING * 0.5;
        Pos2::new(r.right(), start_y + idx as f32 * PORT_SPACING)
    }
}

// ============================================================ CONEXIÓN

fn serialize_pos2_vec<S>(v: &Vec<Pos2>, s: S) -> Result<S::Ok, S::Error>
where
    S: serde::Serializer,
{
    use serde::ser::SerializeSeq;
    let mut seq = s.serialize_seq(Some(v.len()))?;
    for p in v {
        seq.serialize_element(&[p.x, p.y])?;
    }
    seq.end()
}

fn deserialize_pos2_vec<'de, D>(d: D) -> Result<Vec<Pos2>, D::Error>
where
    D: serde::Deserializer<'de>,
{
    let v: Vec<[f32; 2]> = Vec::deserialize(d)?;
    Ok(v.into_iter().map(|a| Pos2::new(a[0], a[1])).collect())
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct Connection {
    pub id: Uuid,
    pub from_block: Uuid,
    pub from_port: Uuid,
    pub to_block: Uuid,
    pub to_port: Uuid,
    #[serde(default, serialize_with = "serialize_pos2_vec", deserialize_with = "deserialize_pos2_vec")]
    pub waypoints: Vec<Pos2>,
    #[serde(default)]
    pub label: Option<String>,
    #[serde(skip)]
    pub cached_route: RefCell<Option<Vec<Pos2>>>,
}
 
impl Connection {
    fn new(from_block: Uuid, from_port: Uuid, to_block: Uuid, to_port: Uuid) -> Self {
        Self {
            id: Uuid::new_v4(),
            from_block,
            from_port,
            to_block,
            to_port,
            waypoints: Vec::new(),
            label: None,
            cached_route: RefCell::new(None),
        }
    }
}

// ============================================================ MODELO GUI

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct ModelGui {
    #[serde(default)]
    pub version: u32,
    #[serde(default = "default_dt")]
    pub dt: f64,
    #[serde(default)]
    pub method: u32,
    #[serde(default = "default_t_final")]
    pub t_final: f64,
    #[serde(default = "default_num_samples")]
    pub num_samples: usize,
    #[serde(default)]
    pub blocks: Vec<Block>,
    #[serde(default)]
    pub connections: Vec<Connection>,
}

fn default_dt() -> f64 { 1e-4 }
fn default_t_final() -> f64 { 2.0 }
fn default_num_samples() -> usize { 20_001 }

impl ModelGui {
    fn new() -> Self {
        Self {
            version: 4,
            dt: 1e-4,
            method: 0,
            t_final: 2.0,
            num_samples: 20_001,
            blocks: Vec::new(),
            connections: Vec::new(),
        }
    }

    fn example() -> Self {
        let mut m = Self::new();
        let mut vin = Block::new(BlockType::Constant, [60.0, 180.0], "Vin".into());
        vin.params.value = 12.0;
        let mut duty = Block::new(BlockType::Constant, [60.0, 320.0], "Duty".into());
        duty.params.value = 0.5;
        let mut boost = Block::new(BlockType::BoostConverter, [300.0, 200.0], "Boost".into());
        boost.params.l = 0.0022;
        boost.params.c = 0.00022;
        boost.params.r = 20.0;
        boost.params.fsw = 2000.0;
        let scope_v = Block::new(BlockType::Scope, [560.0, 180.0], "Vout".into());
        let scope_i = Block::new(BlockType::Scope, [560.0, 320.0], "Iin".into());

        let blocks = vec![vin.clone(), duty.clone(), boost.clone(), scope_v.clone(), scope_i.clone()];
        let connections = vec![
            Connection::new(vin.id, vin.ports[0].id, boost.id, boost.ports[0].id),
            Connection::new(duty.id, duty.ports[0].id, boost.id, boost.ports[1].id),
            Connection::new(boost.id, boost.ports[2].id, scope_v.id, scope_v.ports[0].id),
            Connection::new(boost.id, boost.ports[3].id, scope_i.id, scope_i.ports[0].id),
        ];

        m.blocks = blocks;
        m.connections = connections;
        m
    }

    fn block(&self, id: Uuid) -> Option<&Block> {
        self.blocks.iter().find(|b| b.id == id)
    }

    fn block_mut(&mut self, id: Uuid) -> Option<&mut Block> {
        self.blocks.iter_mut().find(|b| b.id == id)
    }
    fn connection(&self, id: Uuid) -> Option<&Connection> {
        self.connections.iter().find(|c| c.id == id)
    }
    fn connection_mut(&mut self, id: Uuid) -> Option<&mut Connection> {
        self.connections.iter_mut().find(|c| c.id == id)
    }

    fn invalidate_connection_caches(&mut self) {
        for c in &mut self.connections {
            *c.cached_route.borrow_mut() = None;
        }
    }

    fn add_block(&mut self, block: Block) {
        self.blocks.push(block);
    }

    fn remove_block(&mut self, id: Uuid) {
        // Collect connections that will be removed to handle Scope cleanup
        let removed_connections: Vec<Connection> = self.connections.iter()
            .filter(|c| c.from_block == id || c.to_block == id)
            .cloned()
            .collect();
        
        self.blocks.retain(|b| b.id != id);
        self.connections.retain(|c| c.from_block != id && c.to_block != id);
        
        // Run Scope cleanup for each removed connection that went to a Scope
        for conn in removed_connections {
            if let Some(bt) = self.blocks.iter().find(|b| b.id == conn.to_block).map(|b| b.block_type) {
                if bt == BlockType::Scope {
                    self.cleanup_scope_ports(conn.to_block);
                }
            }
        }
    }

    fn add_connection(&mut self, conn: Connection) {
        self.connections.push(conn);
        self.invalidate_connection_caches();
    }

    fn remove_connection(&mut self, id: Uuid) {
        self.invalidate_connection_caches();
        let conn = self.connections.iter().find(|c| c.id == id).cloned();
        self.connections.retain(|c| c.id != id);
        if let Some(c) = conn {
            self.cleanup_scope_ports(c.to_block);
        }
    }

    fn cleanup_scope_ports(&mut self, scope_id: Uuid) {
        if let Some(bt) = self.blocks.iter().find(|b| b.id == scope_id).map(|b| b.block_type) {
            if bt == BlockType::Scope {
                let conn_ports: HashSet<Uuid> = self.connections.iter()
                    .filter(|cc| cc.to_block == scope_id)
                    .map(|cc| cc.to_port)
                    .collect();
                let mut changed = true;
                while changed {
                    changed = false;
                    let free_indices: Vec<usize> = self.blocks.iter().find(|b| b.id == scope_id)
                        .map(|b| b.ports.iter().enumerate()
                            .filter(|(_, p)| p.dir == PortDir::Input && !conn_ports.contains(&p.id))
                            .map(|(i, _)| i)
                            .collect())
                        .unwrap_or_default();
                    let total_ports = self.blocks.iter().find(|b| b.id == scope_id)
                        .map(|b| b.ports.len()).unwrap_or(0);
                    if free_indices.len() <= 1 || total_ports <= 2 {
                        break;
                    }
                    if let Some(&idx) = free_indices.last() {
                        if let Some(b) = self.blocks.iter_mut().find(|b| b.id == scope_id) {
                            b.ports.remove(idx);
                            changed = true;
                        }
                    }
                }
            }
        }
    }

    fn validate(&self) -> (Vec<String>, Vec<String>) {
        let mut errors = Vec::new();
        let mut warnings = Vec::new();

        if self.blocks.is_empty() {
            errors.push("Diagram is empty".into());
            return (errors, warnings);
        }

        let mut names = HashSet::new();
        for b in &self.blocks {
            if b.name.trim().is_empty() {
                errors.push(format!("Block {:?} has no name", b.id));
            } else if !names.insert(b.name.clone()) {
                errors.push(format!("Duplicate block name: {}", b.name));
            }
            // Check for blocks with no ports (invalid for simulation)
            if b.ports.is_empty() && b.block_type != BlockType::Subsystem {
                warnings.push(format!("Block '{}' has no ports", b.name));
            }
        }

        for c in &self.connections {
            if self.block(c.from_block).is_none() || self.block(c.to_block).is_none() {
                errors.push("Connection references non-existent block".into());
            } else {
                let from_block = self.block(c.from_block).unwrap();
                let to_block = self.block(c.to_block).unwrap();
                // Verify ports exist
                if from_block.ports.iter().find(|p| p.id == c.from_port).is_none() {
                    errors.push(format!("Connection from '{}' references non-existent output port", from_block.name));
                }
                if to_block.ports.iter().find(|p| p.id == c.to_port).is_none() {
                    errors.push(format!("Connection to '{}' references non-existent input port", to_block.name));
                }
            }
        }

        // Check for required simulation parameters
        if self.dt <= 0.0 {
            errors.push("Invalid dt (must be > 0)".into());
        }
        if self.t_final <= 0.0 {
            errors.push("Invalid t_final (must be > 0)".into());
        }
        if self.dt > self.t_final {
            warnings.push("dt larger than t_final".into());
        }

        (errors, warnings)
    }

    fn set_t_final(&mut self, val: f64) {
        if val > 0.0 {
            self.t_final = val;
        }
        if self.dt < 1e-7 {
            self.dt = 1e-7;
        }
        let n = ((self.t_final / self.dt).round() as usize)
            .saturating_add(1)
            .clamp(10, 1_000_000);
        self.num_samples = n;
    }

    fn set_dt(&mut self, val: f64) {
        if val >= 1e-9 {
            self.dt = val;
        }
        if self.t_final <= 0.0 {
            self.t_final = 2.0;
        }
        let n = ((self.t_final / self.dt).round() as usize)
            .saturating_add(1)
            .clamp(100, 2_000_000);
        self.num_samples = n;
    }

    fn set_num_samples(&mut self, n: usize) {
        let n = n.clamp(10, 1_000_000);
        self.num_samples = n;
        if self.t_final <= 0.0 {
            self.t_final = 2.0;
        }
        let denom = n.saturating_sub(1).max(1) as f64;
        let mut dt = self.t_final / denom;
        if dt < 1e-7 {
            dt = 1e-7;
        }
        self.dt = dt;
    }
}

// ============================================================ SELECCIÓN Y ARRASTRE

#[derive(Clone, PartialEq, Debug)]
pub enum Selection {
    Block(Uuid),
    Connection(Uuid),
    Multi(Vec<Uuid>),
    None,
}

#[derive(Clone, PartialEq, Debug)]
pub enum DragState {
    None,
    Canvas { start: Pos2 },
    Block { id: Uuid, offset: Vec2 },
    Connection { from_block: Uuid, from_port: Uuid, from_port_idx: usize, is_output: bool, current_pos: Pos2 },
    ConnectionSegment { id: Uuid, seg: usize },
    SelectionRect { start: Pos2, current: Pos2 },
    ResizeHandle { id: Uuid, handle: ResizeHandle },
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum ResizeHandle {
    TopLeft, TopRight, BottomLeft, BottomRight,
}

/// Eventos del hilo de comunicación serie HIL.
#[derive(Debug)]
enum HilEvent {
    Connected,
    Tx(usize),
    Ack,
    Sample(f64, f64),
    Text(String),
    Error(String),
}

/// Estado de la conexión HIL nativa.
struct HilConnection {
    tx: mpsc::Sender<Vec<u8>>,
    rx: mpsc::Receiver<HilEvent>,
}

#[derive(Debug)]
struct SimResult {
    t: Vec<f64>,
    series: Vec<(String, Vec<f64>)>,
}

// ============================================================ TRABAJO DE SIMULACIÓN

struct SimJob {
    rx: mpsc::Receiver<Result<Arc<SimulationResult>, String>>,
    start: Instant,
}

// ============================================================ UI VIEW STATE (Phase 3)

/// View state separated from model state for cleaner architecture.
/// Currently a placeholder; fields remain in App for incremental migration.
#[derive(Default)]
struct UiViewState {
    // pan, zoom, selection, drag, etc. - to be migrated incrementally
    _placeholder: (),
}

// ============================================================ APLICACIÓN PRINCIPAL

pub struct App {
    model: ModelGui,
    pan: Vec2,
    zoom: f32,
    selection: Selection,
    drag: DragState,
    file_path: Option<PathBuf>,
    modified: bool,
    status: String,
    sim_result: Option<SimResult>,
    sim_job: Option<SimJob>,
    /// Generación de simulación: cambia el Id del Plot para resetear zoom/bounds viejos.
    sim_seq: u64,
    clipboard: Option<Block>,
    /// Ventanas de osciloscopio abiertas (una por bloque Scope).
    open_scopes: HashSet<Uuid>,
    /// Señales seleccionadas en cada Scope (vacío = todas).
    scope_selected: HashMap<Uuid, HashSet<String>>,
    show_library: bool,
    show_help: bool,
    show_about: bool,
    grid_enabled: bool,
    snap_to_grid: bool,
    undo_stack: Vec<ModelGui>,
    redo_stack: Vec<ModelGui>,
    last_snapshot: Instant,
    canvas_size: Vec2,
    cursor_world: Option<Pos2>,
    library_search: String,
    expanded_categories: HashSet<BlockCategory>,
    dragged_from_library: Option<BlockType>,
    editing_connection: Option<Uuid>,
    conn_label_buf: String,
    // HIL Live fields
    hil_compile_result: Option<CompileResult>,
    hil_warnings: Vec<String>,
    show_hil_window: bool,
    hil_connection: Option<HilConnection>,
    hil_connected: bool,
    hil_port: String,
    hil_baudrate: u32,
    hil_ts_us: u32,
    hil_pwm_enabled: bool,
    hil_pwm_freq_hz: u32,
    hil_pwm_duty_pct: f32,
    hil_running: bool,
    hil_scope_data: Vec<(f32, f32)>,
    _hil_csv_file: Option<std::fs::File>,
    hil_csv_writer: Option<csv::Writer<std::fs::File>>,
    hil_selected_block_params: HashMap<Uuid, HashSet<String>>,
    hil_ports: Vec<(String, String)>,
    hil_status: String,
    hil_log: Option<String>,
    hil_tx_bytes: usize,
    hil_ack_count: usize,
    hil_rx_samples: usize,
    hil_stop_flag: Option<Arc<AtomicBool>>,
    hil_thread_handle: Option<std::thread::JoinHandle<()>>,
}

impl Default for ModelGui {
    fn default() -> Self {
        Self::new()
    }
}

impl Default for App {
    fn default() -> Self {
        Self {
            model: ModelGui::example(),
            pan: Vec2::ZERO,
            zoom: 1.0,
            selection: Selection::None,
            drag: DragState::None,
            file_path: None,
            modified: false,
            status: "Example loaded: 1st order closed loop. F5 to simulate.".into(),
            sim_result: None,
            sim_job: None,
            sim_seq: 0,
            clipboard: None,
            open_scopes: HashSet::new(),
            scope_selected: HashMap::new(),
            show_library: true,
            show_help: false,
            show_about: false,
            grid_enabled: true,
            snap_to_grid: true,
            undo_stack: Vec::new(),
            redo_stack: Vec::new(),
            last_snapshot: Instant::now(),
            canvas_size: Vec2::new(1200.0, 800.0),
            cursor_world: None,
            library_search: String::new(),
            // Categories start collapsed by default; state remembered via persistent Id in library_ui
            expanded_categories: HashSet::new(),
            dragged_from_library: None,
            editing_connection: None,
            conn_label_buf: String::new(),
            hil_compile_result: None,
            hil_warnings: Vec::new(),
            show_hil_window: false,
            hil_connection: None,
            hil_connected: false,
            hil_port: String::new(),
            hil_baudrate: 115200,
            hil_ts_us: 10,
            hil_pwm_enabled: false,
            hil_pwm_freq_hz: 10000,
            hil_pwm_duty_pct: 50.0,
            hil_running: false,
            hil_scope_data: Vec::new(),
            _hil_csv_file: None,
            hil_csv_writer: None,
            hil_selected_block_params: HashMap::new(),
            hil_ports: Vec::new(),
            hil_status: String::new(),
            hil_log: None,
            hil_tx_bytes: 0,
            hil_ack_count: 0,
            hil_rx_samples: 0,
            hil_stop_flag: None,
            hil_thread_handle: None,
        }
    }
}

impl App {
    fn to_screen(&self, origin: Pos2, world: Pos2) -> Pos2 {
        origin + (world - self.pan.to_pos2()) * self.zoom
    }

    fn to_world(&self, origin: Pos2, screen: Pos2) -> Pos2 {
        self.pan.to_pos2() + (screen - origin) / self.zoom
    }

    fn rect_to_screen(&self, origin: Pos2, rect: Rect) -> Rect {
        let min = self.to_screen(origin, rect.min);
        let max = self.to_screen(origin, rect.max);
        Rect::from_two_pos(min, max)
    }

    fn snap(&self, pos: Pos2) -> Pos2 {
        if self.snap_to_grid {
            let g = GRID_SPACING;
            Pos2::new(
                (pos.x / g).round() * g,
                (pos.y / g).round() * g,
            )
        } else {
            pos
        }
    }

    fn snapshot(&mut self) {
        self.modified = true;
        if self.last_snapshot.elapsed().as_millis() < 400 && !self.undo_stack.is_empty() {
            return;
        }
        if self.undo_stack.last() == Some(&self.model) {
            return;
        }
        self.undo_stack.push(self.model.clone());
        if self.undo_stack.len() > 100 {
            self.undo_stack.remove(0);
        }
        self.redo_stack.clear();
        self.last_snapshot = Instant::now();
    }

    fn snapshot_forced(&mut self) {
        if self.undo_stack.last() != Some(&self.model) {
            self.undo_stack.push(self.model.clone());
            if self.undo_stack.len() > 100 {
                self.undo_stack.remove(0);
            }
        }
        self.redo_stack.clear();
        self.last_snapshot = Instant::now();
    }

    fn undo(&mut self) {
        if let Some(m) = self.undo_stack.pop() {
            self.redo_stack.push(self.model.clone());
            self.model = m;
            self.selection = Selection::None;
            self.modified = true;
            self.status = "Undo.".into();
        }
    }

    fn redo(&mut self) {
        if let Some(m) = self.redo_stack.pop() {
            self.undo_stack.push(self.model.clone());
            self.model = m;
            self.selection = Selection::None;
            self.modified = true;
            self.status = "Redo.".into();
        }
    }

    fn new_model(&mut self) {
        self.snapshot_forced();
        self.model = ModelGui::new();
        self.selection = Selection::None;
        self.sim_result = None;
        self.file_path = None;
        self.modified = false;
        self.pan = Vec2::ZERO;
        self.zoom = 1.0;
        self.status = "New diagram.".into();
    }

    fn load_example(&mut self) {
        self.snapshot_forced();
        self.model = ModelGui::example();
        self.selection = Selection::None;
        self.sim_result = None;
        self.modified = false;
        self.status = "Example loaded.".into();
        self.fit_view();
    }

    fn save(&mut self) {
        if let Some(path) = self.file_path.clone() {
            self.write_file(path);
        } else {
            self.save_as();
        }
    }

    fn save_as(&mut self) {
        if let Some(path) = rfd::FileDialog::new()
            .add_filter("Crysdi Model", &["crysdi"])
            .set_file_name("model.crysdi")
            .save_file() {
            self.write_file(path);
        }
    }

    fn write_file(&mut self, path: PathBuf) {
        match serde_json::to_string_pretty(&self.model) {
            Ok(txt) => match std::fs::write(&path, txt) {
                Ok(_) => {
                    self.status = format!("Saved: {}", path.display());
                    self.file_path = Some(path);
                    self.modified = false;
                }
                Err(e) => self.status = format!("Save error: {e}"),
            },
            Err(e) => self.status = format!("Serialization error: {e}"),
        }
    }

    fn open_file(&mut self) {
        if let Some(path) = rfd::FileDialog::new()
            .add_filter("Crysdi Model", &["crysdi", "json"])
            .pick_file() {
            match std::fs::read_to_string(&path)
                .map_err(|e| e.to_string())
                .and_then(|txt| serde_json::from_str::<ModelGui>(&txt).map_err(|e| e.to_string())) {
                Ok(m) => {
                    self.snapshot_forced();
                    self.model = m;
                    // El N guardado puede ser incoherente con dt (p. ej. dt=1e-7, N=20001
                    // graficaba cada 1e-4 s). Recalcular muestras desde dt.
                    self.model.set_dt(self.model.dt);
                    self.selection = Selection::None;
                    self.sim_result = None;
                    self.modified = false;
                    self.status = format!("Opened: {}", path.display());
                    self.file_path = Some(path);
                    self.fit_view();
                }
                Err(e) => self.status = format!("Open error: {e}"),
            }
        }
    }

    fn export_csv(&mut self) {
        let Some(res) = &self.sim_result else {
            self.status = "No simulation results to export.".into();
            return;
        };
        if let Some(path) = rfd::FileDialog::new()
            .add_filter("CSV", &["csv"])
            .set_file_name("results.csv")
            .save_file() {
            let mut txt = String::from("t");
            for (name, _) in &res.series {
                txt.push(',');
                txt.push_str(name);
            }
            txt.push('\n');
            for (i, t) in res.t.iter().enumerate() {
                txt.push_str(&format!("{t}"));
                for (_, y) in &res.series {
                    txt.push(',');
                    txt.push_str(&format!("{}", y.get(i).copied().unwrap_or(f64::NAN)));
                }
                txt.push('\n');
            }
            match std::fs::write(&path, txt) {
                Ok(_) => self.status = format!("CSV exported: {}", path.display()),
                Err(e) => self.status = format!("CSV export error: {e}"),
            }
        }
    }

    fn gui_dir() -> PathBuf {
        if let Ok(exe) = std::env::current_exe() {
            if let Some(d) = exe.parent().and_then(|p| p.parent()).and_then(|p| p.parent()) {
                if d.join("runner.py").exists() {
                    return d.to_path_buf();
                }
            }
        }
        PathBuf::from(env!("CARGO_MANIFEST_DIR"))
    }

    fn simulate(&mut self) {
        if self.sim_job.is_some() {
            self.status = "Simulation already running...".into();
            return;
        }
        let (errors, warnings) = self.model.validate();
        if !errors.is_empty() {
            self.status = format!("Cannot simulate: {}", errors.join("; "));
            eprintln!("Validate error: {}", self.status);
            return;
        }
        
        // Descarta resultados y buffers de Scope de la simulación anterior.
        self.sim_result = None;
        self.sim_seq = self.sim_seq.wrapping_add(1);

        // Serialize model to JSON for native simulator
        let model_json = match serde_json::to_string(&self.model) {
            Ok(t) => t,
            Err(e) => {
                self.status = format!("Serialization error: {e}");
                return;
            }
        };
        
        // Configure native simulation
        let config = SimConfig {
            dt: self.model.dt,
            t_final: self.model.t_final,
            method: self.model.method as i32,
            num_samples: Some(self.model.num_samples),
            record_scopes: true,
        };
        
        // Create native simulator
        let simulator = match NativeSimulator::from_gui_model(&model_json, config) {
            Ok(s) => s,
            Err(e) => {
                self.status = format!("Model build error: {e}");
                return;
            }
        };
        
        // Run simulation in background thread
        let (tx, rx) = mpsc::channel();
        let start = Instant::now();
        let handle = simulator.run_async();
        std::thread::spawn(move || {
            let result = handle.join().unwrap_or_else(|_| Arc::new(SimulationResult {
                time: vec![],
                signals: std::collections::HashMap::new(),
            }));
            let _ = tx.send(Ok(result));
        });
        
        self.sim_job = Some(SimJob { rx, start });
        self.status = if warnings.is_empty() {
            "Simulating...".into()
        } else {
            format!("Simulating... (warnings: {})", warnings.join("; "))
        };
    }

    fn poll_sim(&mut self, ctx: &egui::Context) {
        let Some(job) = self.sim_job.take() else { return };
        match job.rx.try_recv() {
            Ok(Ok(native_result)) => {
                // Convert native SimulationResult to GUI SimResult
                let res = self.convert_native_result(native_result);
                self.status = format!(
                    "Simulation OK: {} samples, {} signals (dt = {:.3e} s, t_final = {} s, {:.1} s real).",
                    res.t.len(),
                    res.series.len(),
                    self.model.dt,
                    self.model.t_final,
                    job.start.elapsed().as_secs_f32()
                );
                self.sim_result = Some(res);
                // Mostrar automáticamente los osciloscopios del modelo.
                let scope_ids: Vec<Uuid> = self.model.blocks.iter()
                    .filter(|b| b.block_type == BlockType::Scope)
                    .map(|b| b.id)
                    .collect();
                for id in scope_ids {
                    self.open_scope(id);
                    let names: HashSet<String> = self.scope_signal_names(id).into_iter().collect();
                    if !names.is_empty() {
                        self.scope_selected.insert(id, names);
                    }
                }
            }
            Ok(Err(e)) => self.status = e,
            Err(mpsc::TryRecvError::Empty) => {
                self.status = format!("Simulating... ({:.1} s)", job.start.elapsed().as_secs_f32());
                self.sim_job = Some(job);
                ctx.request_repaint_after(std::time::Duration::from_millis(100));
            }
            Err(mpsc::TryRecvError::Disconnected) => {
                self.status = "Simulation process ended unexpectedly.".into();
            }
        }
    }

    fn convert_native_result(&self, native: Arc<SimulationResult>) -> SimResult {
        // Convert HashMap to Vec of tuples for GUI (clone since we have Arc)
        let mut series: Vec<(String, Vec<f64>)> = native.signals
            .iter()
            .map(|(k, v)| (k.clone(), v.clone()))
            .collect();
        // Sort by name for consistent ordering
        series.sort_by(|a, b| a.0.cmp(&b.0));
        SimResult {
            t: native.time.clone(),
            series,
        }
    }

    fn zoom_centered(&mut self, factor: f32) {
        let center = self.pan.to_pos2() + self.canvas_size * 0.5 / self.zoom.max(0.05);
        self.zoom = (self.zoom * factor).clamp(0.15, 5.0);
        self.pan = (center - self.canvas_size * 0.5 / self.zoom).to_vec2();
    }

    fn fit_view(&mut self) {
        if self.model.blocks.is_empty() {
            self.pan = Vec2::ZERO;
            self.zoom = 1.0;
            return;
        }
        let mut r = self.model.blocks[0].rect();
        for b in &self.model.blocks[1..] {
            r = r.union(b.rect());
        }
        let r = r.expand(100.0);
        if self.canvas_size.x <= 1.0 || self.canvas_size.y <= 1.0 {
            return;
        }
        self.zoom = (self.canvas_size.x / r.width()).min(self.canvas_size.y / r.height()).clamp(0.15, 5.0);
        self.pan = (r.center() - self.canvas_size * 0.5 / self.zoom).to_vec2();
    }

    fn copy_selection(&mut self) {
        if let Selection::Block(id) = self.selection {
            if let Some(b) = self.model.block(id) {
                self.clipboard = Some(b.clone());
                self.status = format!("Copied: {}", b.name);
            }
        }
    }

    fn cut_selection(&mut self) {
        self.copy_selection();
        if self.clipboard.is_some() {
            self.delete_selection();
        }
    }

    fn paste(&mut self) {
        let Some(b) = self.clipboard.clone() else {
            self.status = "Clipboard empty.".into();
            return;
        };
        self.snapshot_forced();
        let center = self.cursor_world.unwrap_or_else(|| {
            self.pan.to_pos2() + self.canvas_size * 0.5 / self.zoom.max(0.1)
        });
        let mut new_block = b.clone();
        new_block.id = Uuid::new_v4();
        new_block.name = self.unique_name(&b.name);
        new_block.pos = [center.x - new_block.rect().width() * 0.5, center.y - new_block.rect().height() * 0.5];
        self.model.add_block(new_block.clone());
        self.selection = Selection::Block(new_block.id);
        self.status = "Pasted.".into();
    }

    fn duplicate_selection(&mut self) {
        if let Selection::Block(id) = self.selection {
            if let Some(b) = self.model.block(id).cloned() {
                self.snapshot_forced();
                let mut new_block = b.clone();
                new_block.id = Uuid::new_v4();
                new_block.name = self.unique_name(&b.name);
                new_block.pos = [b.pos[0] + 30.0, b.pos[1] + 30.0];
                self.model.add_block(new_block.clone());
                self.selection = Selection::Block(new_block.id);
                self.status = "Duplicated.".into();
            }
        }
    }

    fn unique_name(&self, base: &str) -> String {
        if !self.model.blocks.iter().any(|b| b.name == base) {
            return base.into();
        }
        let mut i = 2;
        loop {
            let n = format!("{base}_{i}");
            if !self.model.blocks.iter().any(|b| b.name == n) {
                return n;
            }
            i += 1;
        }
    }

    fn delete_selection(&mut self) {
        let selection = self.selection.clone();
        match selection {
            Selection::Block(id) => {
                self.snapshot();
                self.model.remove_block(id);
                self.selection = Selection::None;
                self.status = "Deleted.".into();
            }
            Selection::Connection(id) => {
                self.snapshot();
                self.model.remove_connection(id);
                self.selection = Selection::None;
                self.status = "Connection deleted.".into();
            }
            Selection::Multi(ids) => {
                self.snapshot();
                for id in ids {
                    self.model.remove_block(id);
                }
                self.selection = Selection::None;
                self.status = "Deleted.".into();
            }
            Selection::None => {}
        }
    }

    fn handle_shortcuts(&mut self, ctx: &egui::Context) {
        let (cmd, shift) = ctx.input(|i| (i.modifiers.command, i.modifiers.shift));
        let editing = ctx.memory(|m| m.focused().is_some());

        if ctx.input(|i| i.key_pressed(Key::N)) && cmd { self.new_model(); }
        if ctx.input(|i| i.key_pressed(Key::O)) && cmd { self.open_file(); }
        if ctx.input(|i| i.key_pressed(Key::S)) && cmd {
            if shift { self.save_as(); } else { self.save(); }
        }
        if ctx.input(|i| i.key_pressed(Key::Z)) && cmd {
            if shift { self.redo(); } else { self.undo(); }
        }
        if ctx.input(|i| i.key_pressed(Key::Y)) && cmd { self.redo(); }
        if ctx.input(|i| i.key_pressed(Key::Delete)) && !editing { self.delete_selection(); }
        if ctx.input(|i| i.key_pressed(Key::Escape)) { self.selection = Selection::None; self.drag = DragState::None; }
        if ctx.input(|i| i.key_pressed(Key::F5)) { self.simulate(); }
        if ctx.input(|i| i.key_pressed(Key::F6)) && self.sim_result.is_some() {
            if self.open_scopes.is_empty() {
                let ids: Vec<Uuid> = self.model.blocks.iter()
                    .filter(|b| b.block_type == BlockType::Scope)
                    .map(|b| b.id)
                    .collect();
                for id in ids { self.open_scope(id); }
            } else {
                self.open_scopes.clear();
            }
        }
        if cmd && ctx.input(|i| i.key_pressed(Key::Plus)) { self.zoom_centered(1.25); }
        if cmd && ctx.input(|i| i.key_pressed(Key::Minus)) { self.zoom_centered(0.8); }
        if cmd && ctx.input(|i| i.key_pressed(Key::Num0)) { self.zoom = 1.0; }
        if cmd && ctx.input(|i| i.key_pressed(Key::Num1)) { self.fit_view(); }
        if !editing {
            if cmd && ctx.input(|i| i.key_pressed(Key::C)) { self.copy_selection(); }
            if cmd && ctx.input(|i| i.key_pressed(Key::X)) { self.cut_selection(); }
            if cmd && ctx.input(|i| i.key_pressed(Key::V)) { self.paste(); }
            if cmd && ctx.input(|i| i.key_pressed(Key::D)) { self.duplicate_selection(); }
            if let Selection::Block(id) = self.selection {
                let step = if shift { 1.0 } else { 10.0 };
                let mut d = Vec2::ZERO;
                if ctx.input(|i| i.key_pressed(Key::ArrowLeft)) { d.x -= step; }
                if ctx.input(|i| i.key_pressed(Key::ArrowRight)) { d.x += step; }
                if ctx.input(|i| i.key_pressed(Key::ArrowUp)) { d.y -= step; }
                if ctx.input(|i| i.key_pressed(Key::ArrowDown)) { d.y += step; }
                if d != Vec2::ZERO {
                    self.snapshot();
                    if let Some(b) = self.model.block_mut(id) {
                        b.pos[0] += d.x;
                        b.pos[1] += d.y;
                    }
                }
            }
        }
    }

    fn block_at(&self, origin: Pos2, pos: Pos2) -> Option<Uuid> {
        for b in self.model.blocks.iter().rev() {
            let r = self.rect_to_screen(origin, b.rect());
            if r.contains(pos) {
                return Some(b.id);
            }
        }
        None
    }

    fn connection_at(&self, origin: Pos2, pos: Pos2) -> Option<Uuid> {
        let world_pos = self.to_world(origin, pos);
        let hit_radius = 6.0 / self.zoom;
        for c in &self.model.connections {
            let pts = self.connection_points(c);
            if pts.len() < 2 { continue; }
            for w in pts.windows(2) {
                if dist_to_segment(world_pos, w[0], w[1]) < hit_radius {
                    return Some(c.id);
                }
            }
        }
        None
    }
 
    fn connection_segment_at(&self, origin: Pos2, pos: Pos2) -> Option<(Uuid, usize)> {
        for c in &self.model.connections {
            let pts = self.connection_points(c);
            if pts.len() < 2 { continue; }
            let screen_pts: Vec<Pos2> = pts.iter().map(|p| self.to_screen(origin, *p)).collect();
            for i in 0..screen_pts.len() - 1 {
                if dist_to_segment(pos, screen_pts[i], screen_pts[i + 1]) < (6.0 * self.zoom).max(6.0) {
                    return Some((c.id, i));
                }
            }
        }
        None
    }
 
    fn port_at(&self, origin: Pos2, pos: Pos2) -> Option<(Uuid, Uuid, PortDir)> {
        const HIT_RADIUS_PX: f32 = 11.0;
        for b in &self.model.blocks {
            for (i, p) in b.ports.iter().filter(|p| p.dir == PortDir::Input).enumerate() {
                let pt = self.to_screen(origin, b.input_port_at(i));
                if (pt - pos).length() < HIT_RADIUS_PX {
                    return Some((b.id, p.id, PortDir::Input));
                }
            }
            for (i, p) in b.ports.iter().filter(|p| p.dir == PortDir::Output).enumerate() {
                let pt = self.to_screen(origin, b.output_port_at(i));
                if (pt - pos).length() < HIT_RADIUS_PX {
                    return Some((b.id, p.id, PortDir::Output));
                }
            }
        }
        None
    }

    fn resize_handle_at(&self, origin: Pos2, pos: Pos2) -> Option<(Uuid, ResizeHandle)> {
        if let Selection::Block(id) = self.selection {
            if let Some(b) = self.model.block(id) {
                let r = self.rect_to_screen(origin, b.rect());
                let hs = RESIZE_HANDLE_SIZE * self.zoom;
                let handles = [
                    (ResizeHandle::TopLeft, Pos2::new(r.left(), r.top())),
                    (ResizeHandle::TopRight, Pos2::new(r.right(), r.top())),
                    (ResizeHandle::BottomLeft, Pos2::new(r.left(), r.bottom())),
                    (ResizeHandle::BottomRight, Pos2::new(r.right(), r.bottom())),
                ];
                for (h, p) in handles {
                    let hr = Rect::from_center_size(p, Vec2::splat(hs));
                    if hr.contains(pos) {
                        return Some((id, h));
                    }
                }
            }
        }
        None
    }

    fn connection_points(&self, c: &Connection) -> Vec<Pos2> {
        let from_block = self.model.block(c.from_block);
        let to_block = self.model.block(c.to_block);
        if from_block.is_none() || to_block.is_none() {
            return vec![];
        }
        let from_block = from_block.unwrap();
        let to_block = to_block.unwrap();

        // Los índices deben contarse SOLO dentro de su dirección: input_port_at /
        // output_port_at indexan la lista filtrada, no el vector completo de puertos.
        let from_idx = from_block.ports.iter()
            .filter(|p| p.dir == PortDir::Output)
            .position(|p| p.id == c.from_port)
            .unwrap_or(0);
        let to_idx = to_block.ports.iter()
            .filter(|p| p.dir == PortDir::Input)
            .position(|p| p.id == c.to_port)
            .unwrap_or(0);

        let p0 = from_block.output_port_at(from_idx);
        let p1 = to_block.input_port_at(to_idx);

        if c.waypoints.is_empty() {
            // Use cached route if available and blocks haven't moved
            let mut cache = c.cached_route.borrow_mut();
            if let Some(ref cached) = *cache {
                // Check if endpoints still match (blocks haven't moved significantly)
                if cached.first() == Some(&p0) && cached.last() == Some(&p1) {
                    return cached.clone();
                }
            }
            // Compute and cache
            let route = orthogonal_route(p0, p1, from_block.rect(), to_block.rect(), &self.model.blocks, c.from_block, c.to_block);
            *cache = Some(route.clone());
            route
        } else {
            let mut pts = vec![p0];
            for w in &c.waypoints {
                pts.push(*w);
            }
            pts.push(p1);
            pts
        }
    }

    fn library_ui(&mut self, ui: &mut Ui) {
        egui::ScrollArea::vertical()
            .auto_shrink([false, false])
            .show(ui, |ui| {
                ui.add_space(2.0);
                ui.label(egui::RichText::new("Block Library").size(15.0).strong().color(TEXT_PRIMARY));
                ui.add_space(8.0);

                ui.add(
                    egui::TextEdit::singleline(&mut self.library_search)
                        .hint_text("Search blocks…")
                        .desired_width(f32::INFINITY),
                );

                ui.add_space(10.0);

                let search = self.library_search.to_lowercase();

                for cat in ALL_CATEGORIES {
                    let blocks = cat.blocks();
                    let filtered: Vec<_> = if search.is_empty() {
                        blocks
                    } else {
                        blocks.into_iter().filter(|b| b.label().to_lowercase().contains(&search)).collect()
                    };
                    if filtered.is_empty() { continue; }

                    // Categories start collapsed by default (expanded_categories is empty)
                    let is_expanded = self.expanded_categories.contains(cat);
                    ui.push_id(*cat as i32, |ui| {
                        ui.horizontal(|ui| {
                            // Icono y triángulo no interactivos: solo el texto captura el clic.
                            draw_cad_icon(ui, cat.icon(), 18.0, cat.accent());
                            let (tri_rect, _) = ui.allocate_exact_size(Vec2::splat(12.0), Sense::hover());
                            let c = tri_rect.center();
                            let sz = 4.0;
                            let pts = if is_expanded {
                                vec![
                                    Pos2::new(c.x - sz, c.y - sz * 0.6),
                                    Pos2::new(c.x + sz, c.y - sz * 0.6),
                                    Pos2::new(c.x, c.y + sz * 0.8),
                                ]
                            } else {
                                vec![
                                    Pos2::new(c.x - sz * 0.6, c.y - sz),
                                    Pos2::new(c.x + sz * 0.8, c.y),
                                    Pos2::new(c.x - sz * 0.6, c.y + sz),
                                ]
                            };
                            ui.painter().add(Shape::convex_polygon(pts, cat.accent(), Stroke::NONE));
                            let title = egui::RichText::new(cat.label()).color(cat.accent()).strong();
                            let resp = ui.add(egui::Label::new(title).sense(Sense::click()));
                            if resp.clicked() {
                                if is_expanded {
                                    self.expanded_categories.remove(cat);
                                } else {
                                    self.expanded_categories.insert(*cat);
                                }
                            }
                        });
                    });

                    if is_expanded {
                        ui.add_space(4.0);
                        ui.indent("library_items", |ui| {
                            egui::Grid::new(format!("lib_grid_{:?}", cat))
                                .num_columns(2)
                                .spacing([10.0, 8.0])
                                .show(ui, |ui| {
                                    for bt in &filtered {
                                        self.library_item(ui, *bt);
                                    }                                });
                        });
                        ui.add_space(6.0);
                    }
                }
            });
    }

    fn library_item(&mut self, ui: &mut Ui, bt: BlockType) {
        // Miniatura con la proporción de un bloque del lienzo (80x40).
        // La tarjeta es el asa de arrastre; la etiqueta va a su derecha.
        let (icon_rect, response) = ui.allocate_exact_size(
            Vec2::new(68.0, 40.0),
            Sense::drag(),
        );
        let accent = bt.category().accent();
        {
            let painter = ui.painter();
            let fill = if response.hovered() { CARD_HOVER_BG } else { BLOCK_BG };
            painter.rect_filled(icon_rect, BLOCK_BORDER_RADIUS, fill);
            painter.rect_stroke(icon_rect, BLOCK_BORDER_RADIUS, Stroke::new(1.0, BLOCK_BORDER), StrokeKind::Middle);
            let r = BLOCK_BORDER_RADIUS.round() as u8;
            painter.rect_filled(
                Rect::from_min_size(icon_rect.min, Vec2::new(icon_rect.width(), 3.0)),
                egui::CornerRadius { nw: r, ne: r, sw: 0, se: 0 },
                accent,
            );
            draw_icon(&painter.with_clip_rect(icon_rect), icon_rect.shrink(3.0), bt.icon_kind(), 1.0);
        }

        ui.label(egui::RichText::new(bt.label()).size(9.5).color(TEXT_MUTED));

        if response.drag_started() {
            self.dragged_from_library = Some(bt);
        }
        if response.dragged() {
            ui.ctx().set_cursor_icon(egui::CursorIcon::Grabbing);
        }
        if response.drag_stopped() {
            if let Some(pos) = self.cursor_world {
                let block = Block::new(bt, [pos.x - 40.0, pos.y - 20.0], self.unique_name(bt.label()));
                self.snapshot_forced();
                self.model.add_block(block);
                self.status = format!("Added: {}", bt.label());
            }
            self.dragged_from_library = None;
        }
        if response.hovered() && !response.dragged() {
            ui.output_mut(|o| o.cursor_icon = egui::CursorIcon::Grab);
        }

        ui.end_row();
    }

    fn canvas_ui(&mut self, ui: &mut Ui) {
        let (response, painter) = ui.allocate_painter(
            ui.available_size(),
            Sense::click_and_drag(),
        );
        let origin = response.rect.min;

        self.canvas_size = response.rect.size();

        // Paint canvas background explicitly over the entire response rect
        painter.rect_filled(response.rect, 0.0, CANVAS_BG);

        // Zoom con rueda del ratón centrado en el cursor
        if response.hovered() {
            let scroll = ui.input(|i| i.smooth_scroll_delta.y);
            if scroll != 0.0 {
                if let Some(hover_pos) = response.hover_pos() {
                    let factor = if scroll > 0.0 { 1.1 } else { 1.0 / 1.1 };
                    let world_before = self.to_world(origin, hover_pos);
                    self.zoom = (self.zoom * factor).clamp(0.15, 5.0);
                    let world_after = self.to_world(origin, hover_pos);
                    self.pan -= world_after - world_before;
                }
            }
        }

        if self.grid_enabled {
            self.draw_grid(&painter, origin);
        }

        for c in &self.model.connections {
            self.draw_connection(&painter, origin, c);
        }

        if let DragState::Connection { from_block, from_port: _, from_port_idx, is_output, current_pos } = self.drag {
            if let Some(fb) = self.model.block(from_block) {
                let from_pos = if is_output {
                    fb.output_port_at(from_port_idx)
                } else {
                    fb.input_port_at(from_port_idx)
                };
                let from_screen = self.to_screen(origin, from_pos);
                self.draw_drag_wire(&painter, from_screen, current_pos, is_output);

                // Visual snap highlight: find nearest compatible target port within 14px
                if let Some((to_block, to_port, to_dir)) = self.port_at(origin, current_pos) {
                    if to_block != from_block && to_dir != if is_output { PortDir::Output } else { PortDir::Input } {
                        let snap_pt = if to_dir == PortDir::Input {
                            self.to_screen(origin, self.model.block(to_block).unwrap().input_port_at(
                                self.model.block(to_block).unwrap().ports.iter()
                                    .filter(|p| p.dir == PortDir::Input)
                                    .position(|p| p.id == to_port).unwrap_or(0)
                            ))
                        } else {
                            self.to_screen(origin, self.model.block(to_block).unwrap().output_port_at(
                                self.model.block(to_block).unwrap().ports.iter()
                                    .filter(|p| p.dir == PortDir::Output)
                                    .position(|p| p.id == to_port).unwrap_or(0)
                            ))
                        };
                        let r = 10.0 * self.zoom;
                        painter.circle_stroke(snap_pt, r, Stroke::new(2.0 * self.zoom, Color32::from_rgb(0, 200, 0)));
                    }
                }
            }
        }

        if let DragState::SelectionRect { start, current } = self.drag {
            let r = Rect::from_two_pos(start, current);
            painter.rect_stroke(r, 0.0, Stroke::new(1.0, SELECTION_RECT_STROKE), StrokeKind::Middle);
            painter.rect_filled(r, 0.0, SELECTION_RECT_FILL);
        }

        for b in &self.model.blocks {
            let selected = matches!(self.selection, Selection::Block(id) if id == b.id)
                || matches!(&self.selection, Selection::Multi(ids) if ids.contains(&b.id));
            self.draw_block(&painter, origin, b, selected, response.hover_pos());
        }

        if let Some(bt) = self.dragged_from_library {
            if let Some(pos) = self.cursor_world {
                let r = Rect::from_min_size(
                    self.to_screen(origin, pos - Vec2::new(40.0, 20.0)),
                    Vec2::new(80.0, 40.0),
                );
                let block = Block::new(bt, [pos.x - 40.0, pos.y - 20.0], "preview".into());
                draw_block(&painter, r, &block, false, self.zoom, None);
            }
        }

        if let Some(pos) = response.hover_pos() {
            if self.port_at(origin, pos).is_some() {
                response.ctx.set_cursor_icon(egui::CursorIcon::Crosshair);
            } else if self.block_at(origin, pos).is_some() {
                if self.drag != DragState::None {
                    response.ctx.set_cursor_icon(egui::CursorIcon::Grabbing);
                } else {
                    response.ctx.set_cursor_icon(egui::CursorIcon::Grab);
                }
            } else if let Some((cid, i)) = self.connection_segment_at(origin, pos) {
                if let Some(c) = self.model.connection(cid) {
                    let p = self.connection_points(c);
                    if p.len() >= 2 && i + 1 < p.len() {
                        let a = self.to_screen(origin, p[i]);
                        let b = self.to_screen(origin, p[i + 1]);
                        if (a.y - b.y).abs() < 1.0 {
                            response.ctx.set_cursor_icon(egui::CursorIcon::ResizeVertical);
                        } else {
                            response.ctx.set_cursor_icon(egui::CursorIcon::ResizeHorizontal);
                        }
                    }
                }
            }
        }
        self.handle_canvas_interaction(&response, origin);
    }

    fn draw_grid(&self, painter: &Painter, origin: Pos2) {
        let screen_rect = painter.clip_rect();
        let step = GRID_SPACING * self.zoom;
        if step < 4.0 { return; }

        // World bounds of visible area
        let world_tl = self.to_world(origin, screen_rect.min);
        let world_br = self.to_world(origin, screen_rect.max);

        let start_x = (world_tl.x / GRID_SPACING).floor() * GRID_SPACING;
        let start_y = (world_tl.y / GRID_SPACING).floor() * GRID_SPACING;

        let dot_r = (GRID_DOT_RADIUS * self.zoom).max(0.5);

        let mut x = start_x;
        while x <= world_br.x {
            let mut y = start_y;
            while y <= world_br.y {
                let screen_pos = self.to_screen(origin, Pos2::new(x, y));
                if screen_rect.contains(screen_pos) {
                    painter.circle_filled(screen_pos, dot_r, GRID_DOT_COLOR);
                }
                y += GRID_SPACING;
            }
            x += GRID_SPACING;
        }
    }

fn handle_canvas_interaction(&mut self, response: &Response, origin: Pos2) {
        let pointer_pos = response.interact_pointer_pos();
        let hover_pos = response.hover_pos();
        let ctx = &response.ctx;
        let primary_pressed_now = ctx.input(|i| i.pointer.primary_pressed());
        let primary_released_now = ctx.input(|i| i.pointer.primary_released());

        if let Some(pos) = pointer_pos {
            self.cursor_world = Some(self.to_world(origin, pos));
        }

        // Bifurcación de cables: arrastrar desde un cable existente con ctrl o botón derecho.
        let drag_started_primary = response.drag_started_by(PointerButton::Primary);
        let drag_started_secondary = response.drag_started_by(PointerButton::Secondary);
        if self.drag == DragState::None && (drag_started_primary || drag_started_secondary) && (ctx.input(|i| i.modifiers.ctrl) || drag_started_secondary) {
            if let Some(pos) = pointer_pos {
                if let Some(conn_id) = self.connection_at(origin, pos) {
                    let conn = self.model.connections.iter().find(|c| c.id == conn_id).cloned();
                    if let Some(c) = conn {
                        let from_block = c.from_block;
                        let from_port = c.from_port;
                        let from_port_idx = self.model.block(from_block)
                            .map(|b| b.ports.iter().filter(|p| p.dir == PortDir::Output).position(|p| p.id == from_port).unwrap_or(0))
                            .unwrap_or(0);
                        self.drag = DragState::Connection {
                            from_block,
                            from_port,
                            from_port_idx,
                            is_output: true,
                            current_pos: pos,
                        };
                        self.selection = Selection::Connection(conn_id);
                        return;
                    }
                }
            }
        }

        if response.dragged_by(PointerButton::Secondary) {
            let delta = response.drag_delta();
            self.pan -= delta / self.zoom;
            if let Some(pos) = pointer_pos {
                self.drag = DragState::Canvas { start: pos };
            }
            return;
        }

        let shift_pressed = ctx.input(|i| i.modifiers.shift);

        // Doble clic sobre un Scope: abre su osciloscopio flotante.
        if response.double_clicked_by(PointerButton::Primary) {
            if let Some(pos) = pointer_pos {
                if let Some(block_id) = self.block_at(origin, pos) {
                    if self.model.block(block_id).map(|b| b.block_type) == Some(BlockType::Scope) {
                        self.open_scope(block_id);
                        self.selection = Selection::Block(block_id);
                        self.drag = DragState::None;
                        return;
                    }
                }
                if let Some(conn_id) = self.connection_at(origin, pos) {
                    let lbl = self.model.connection(conn_id).and_then(|c| c.label.clone()).unwrap_or_default();
                    self.editing_connection = Some(conn_id);
                    self.conn_label_buf = lbl;
                    self.drag = DragState::None;
                    return;
                }
            }
        }

        let clicked = response.clicked_by(PointerButton::Primary);
        let drag_started = response.drag_started_by(PointerButton::Primary);

        // Click-to-complete: if we're already in Connection drag state and user clicks on a valid port
        if clicked && matches!(self.drag, DragState::Connection { .. }) {
            let Some(pos) = pointer_pos else { return; };
            if let Some((to_block, to_port, to_dir)) = self.port_at(origin, pos) {
                if let DragState::Connection { from_block, from_port, is_output, .. } = self.drag {
                    if to_block != from_block && to_dir != if is_output { PortDir::Output } else { PortDir::Input } {
                        // Normalizar: el extremo "from" siempre es una salida.
                        let (fb, fp, tb, tp) = if is_output {
                            (from_block, from_port, to_block, to_port)
                        } else {
                            (to_block, to_port, from_block, from_port)
                        };
                        let conn = Connection::new(fb, fp, tb, tp);
                        self.snapshot();
                        self.model.add_connection(conn);
                        self.status = "Connected.".into();
                        self.drag = DragState::None;
                        return;
                    }
                }
            }
        }

        if self.drag == DragState::None && (primary_pressed_now || drag_started || clicked) {
            let Some(pos) = pointer_pos.or(hover_pos) else { return; };

            // 1) resize handle (solo si el bloque ya está seleccionado)
            if let Some((id, handle)) = self.resize_handle_at(origin, pos) {
                let selected = matches!(self.selection, Selection::Block(x) if x == id)
                    || matches!(&self.selection, Selection::Multi(ids) if ids.contains(&id));
                if selected {
                    self.drag = DragState::ResizeHandle { id, handle };
                    self.selection = Selection::Block(id);
                    return;
                }
            }

            // 2) port_at con radio 11px -> Connection, retorna sin seleccionar/mover bloque
            if let Some((block_id, port_id, dir)) = self.port_at(origin, pos) {
                if let Some(block) = self.model.block(block_id) {
                    let port_idx = block.ports.iter().filter(|p| p.dir == dir).position(|p| p.id == port_id).unwrap_or(0);
                    self.drag = DragState::Connection {
                        from_block: block_id,
                        from_port: port_id,
                        from_port_idx: port_idx,
                        is_output: dir == PortDir::Output,
                        current_pos: pos,
                    };
                    return;
                }
            }

            // 3) block_at -> Block, nunca inicia conexión
            if let Some(block_id) = self.block_at(origin, pos) {
                let Some(block) = self.model.block(block_id) else { return; };
                let block_rect = self.rect_to_screen(origin, block.rect());
                let offset = block_rect.min - pos;
                self.drag = DragState::Block { id: block_id, offset };
                if !shift_pressed {
                    self.selection = Selection::Block(block_id);
                } else {
                    match &self.selection {
                        Selection::Multi(ids) => {
                            let mut new_ids = ids.clone();
                            if new_ids.contains(&block_id) {
                                new_ids.retain(|&x| x != block_id);
                            } else {
                                new_ids.push(block_id);
                            }
                            self.selection = Selection::Multi(new_ids);
                        }
                        Selection::Block(existing) if *existing != block_id => {
                            self.selection = Selection::Multi(vec![*existing, block_id]);
                        }
                        _ => self.selection = Selection::Block(block_id),
                    }
                }
                return;
            }

            // 4) connection_at / segment drag
            if let Some(conn_id) = self.connection_at(origin, pos) {
                if ctx.input(|i| i.modifiers.ctrl) {
                    if let Some(c) = self.model.connection(conn_id).cloned() {
                        let from_block = c.from_block;
                        let from_port = c.from_port;
                        let from_port_idx = self.model.block(from_block)
                            .map(|b| b.ports.iter().filter(|p| p.dir == PortDir::Output).position(|p| p.id == from_port).unwrap_or(0))
                            .unwrap_or(0);
                        self.drag = DragState::Connection {
                            from_block,
                            from_port,
                            from_port_idx,
                            is_output: true,
                            current_pos: pos,
                        };
                        self.selection = Selection::Connection(conn_id);
                        return;
                    }
                } else {
                    self.selection = Selection::Connection(conn_id);
                    let seg = self.connection_segment_at(origin, pos).map(|x| x.1).unwrap_or(0);
                    // Inicializar waypoints si están vacíos.
                    let needs_init = self.model.connection(conn_id).map(|c| c.waypoints.is_empty()).unwrap_or(false);
                    if needs_init {
                        let route = self.model.connection(conn_id).map(|c| self.connection_points(c)).unwrap_or_default();
                        if route.len() >= 2 {
                            if let Some(c) = self.model.connection_mut(conn_id) {
                                c.waypoints = route[1..route.len() - 1].to_vec();
                            }
                        }
                    }
                    self.drag = DragState::ConnectionSegment { id: conn_id, seg };
                    return;
                }
            }

            // 5) fondo vacío
            if primary_pressed_now || drag_started {
                self.drag = DragState::SelectionRect { start: pos, current: pos };
                if !shift_pressed {
                    self.selection = Selection::None;
                }
            }
        }

        let is_dragging = response.dragged_by(PointerButton::Primary);
        let was_dragging = matches!(self.drag, DragState::Connection { .. } | DragState::Block { .. } | DragState::SelectionRect { .. } | DragState::ResizeHandle { .. });

        // Update current_pos for Connection drag state even when not actively dragging (click-to-connect mode)
        if let Some(pos) = hover_pos.or(pointer_pos) {
            if let DragState::Connection { from_block, from_port, from_port_idx, is_output, .. } = &self.drag {
                let from_block = *from_block;
                let from_port = *from_port;
                let from_port_idx = *from_port_idx;
                let is_output = *is_output;
                self.drag = DragState::Connection {
                    from_block,
                    from_port,
                    from_port_idx,
                    is_output,
                    current_pos: pos,
                };
            }
        }

        if is_dragging {
            let pos = pointer_pos.unwrap();
            match self.drag {
                DragState::Block { id, offset } => {
                    let world_pos = self.to_world(origin, pos + offset);
                    let snapped = self.snap(world_pos);
                    if let Some(b) = self.model.block_mut(id) {
                        b.pos = [snapped.x, snapped.y];
                        // Alinear Y del primer puerto a la rejilla.
                        let port_y = if b.ports.iter().any(|p| p.dir == PortDir::Input) {
                            b.input_port_at(0).y
                        } else if b.ports.iter().any(|p| p.dir == PortDir::Output) {
                            b.output_port_at(0).y
                        } else {
                            b.pos[1]
                        };
                        let snapped_port_y = (port_y / GRID_SPACING).round() * GRID_SPACING;
                        b.pos[1] += snapped_port_y - port_y;
                    }
                }
                DragState::Connection { from_block, from_port, from_port_idx, is_output, .. } => {
                    self.drag = DragState::Connection {
                        from_block,
                        from_port,
                        from_port_idx,
                        is_output,
                        current_pos: pos,
                    };
                }
                DragState::SelectionRect { start, .. } => {
                    self.drag = DragState::SelectionRect { start, current: pos };
                }
DragState::ResizeHandle { id, handle } => {
                        let world_pos = self.to_world(origin, pos);
                        let snapped = self.snap(world_pos);
                        if let Some(b) = self.model.block_mut(id) {
                            match handle {
                                ResizeHandle::TopLeft => {
                                    b.pos = [snapped.x, snapped.y];
                                }
                                ResizeHandle::TopRight => {
                                    b.pos[1] = snapped.y;
                                }
                                ResizeHandle::BottomLeft => {
                                    b.pos[0] = snapped.x;
                                }
                                ResizeHandle::BottomRight => {
                                }
                            }
                            b.size = None;
                        }
                    }
                DragState::ConnectionSegment { id, seg } => {
                    let data = self.model.connection(id).map(|c| (c.from_block, c.to_block, c.from_port, c.to_port, c.waypoints.clone()));
                    if let Some((from_block, to_block, from_port, to_port, wps)) = data {
                        let from_idx = self.model.block(from_block).map(|b| b.ports.iter().filter(|p| p.dir == PortDir::Output).position(|p| p.id == from_port).unwrap_or(0)).unwrap_or(0);
                        let to_idx = self.model.block(to_block).map(|b| b.ports.iter().filter(|p| p.dir == PortDir::Input).position(|p| p.id == to_port).unwrap_or(0)).unwrap_or(0);
                        let p0 = self.model.block(from_block).map(|b| b.output_port_at(from_idx)).unwrap_or(Pos2::ZERO);
                        let p1 = self.model.block(to_block).map(|b| b.input_port_at(to_idx)).unwrap_or(Pos2::ZERO);
                        let mut pts = vec![p0];
                        pts.extend(wps);
                        pts.push(p1);
                        let i = seg.min(pts.len().saturating_sub(2));
                        let delta = response.drag_delta();
                        let dx = delta.x / self.zoom;
                        let dy = delta.y / self.zoom;
                        let horizontal = (pts[i].y - pts[i + 1].y).abs() < 1e-3;
                        if horizontal {
                            if i > 0 { pts[i].y += dy; }
                            if i + 1 < pts.len() - 1 { pts[i + 1].y += dy; }
                        } else {
                            if i > 0 { pts[i].x += dx; }
                            if i + 1 < pts.len() - 1 { pts[i + 1].x += dx; }
                        }
                        if let Some(conn) = self.model.connection_mut(id) {
                            conn.waypoints = pts[1..pts.len() - 1].to_vec();
                        }
                    }
                    let _ = seg;
                }
                _ => {}
            }
            // Invalidate connection caches if blocks moved during drag
            // Note: We could track this more precisely, but for now invalidate on any drag end
            if was_dragging && !is_dragging {
                self.model.invalidate_connection_caches();
            }
        }

        if was_dragging && !is_dragging {
            match self.drag {
                DragState::Connection { from_block, from_port, from_port_idx, is_output, current_pos } => {
                    // Si el puntero nunca se separó del puerto de origen fue un
                    // clic: mantener el estado para completar con el 2º clic.
                    let anchor = self.model.block(from_block).map(|b| {
                        let p = if is_output {
                            b.output_port_at(from_port_idx)
                        } else {
                            b.input_port_at(from_port_idx)
                        };
                        self.to_screen(origin, p)
                    });
                    let moved = anchor.map(|a| (a - current_pos).length() > 4.0).unwrap_or(true);

                    if let Some((to_block, to_port, to_dir)) = self.port_at(origin, current_pos) {
                        if to_block != from_block && to_dir != if is_output { PortDir::Output } else { PortDir::Input } {
                            // Normalizar: "from" siempre es una salida.
                            let (fb, fp, tb, tp) = if is_output {
                                (from_block, from_port, to_block, to_port)
                            } else {
                                (to_block, to_port, from_block, from_port)
                            };
                            let conn = Connection::new(fb, fp, tb, tp);
                            self.snapshot();
                            self.model.add_connection(conn);
                            self.status = "Connected.".into();
                            self.drag = DragState::None;
                        }
                    } else if is_output {
                        if let Some(to_block) = self.block_at(origin, current_pos) {
                            if self.model.block(to_block).map(|b| b.block_type) == Some(BlockType::Scope) {
                                let conn_ports: HashSet<Uuid> = self.model.connections.iter()
                                    .filter(|c| c.to_block == to_block)
                                    .map(|c| c.to_port)
                                    .collect();
                                let input_indices: Vec<usize> = self.model.block(to_block)
                                    .map(|b| b.ports.iter().enumerate()
                                        .filter(|(_, p)| p.dir == PortDir::Input)
                                        .map(|(i, _)| i)
                                        .collect())
                                    .unwrap_or_default();
                                let mut chosen: Option<usize> = None;
                                let mut used_last = false;
                                for &i in input_indices.iter().rev() {
                                    let pid = self.model.block(to_block).map(|b| b.ports[i].id).unwrap_or(Uuid::nil());
                                    if !conn_ports.contains(&pid) {
                                        chosen = Some(i);
                                        break;
                                    }
                                }
                                if chosen.is_none() && !input_indices.is_empty() {
                                    // create new port
                                    let n = input_indices.len() + 1;
                                    if let Some(b) = self.model.block_mut(to_block) {
                                        b.ports.push(PortDef {
                                            id: Uuid::new_v4(),
                                            name: format!("u{}", n),
                                            port_type: PortType::Signal,
                                            dir: PortDir::Input,
                                        });
                                    }
                                    chosen = Some(self.model.block(to_block).map(|b| b.ports.len().saturating_sub(1)).unwrap_or(0));
                                    used_last = true;
                                }
                                if let Some(idx) = chosen {
                                    let to_port = self.model.block(to_block).map(|b| b.ports[idx].id).unwrap_or(Uuid::nil());
                                    if !used_last {
                                        let last_input = *input_indices.last().unwrap_or(&0);
                                        used_last = idx == last_input;
                                    }
                                    let conn = Connection::new(from_block, from_port, to_block, to_port);
                                    self.snapshot();
                                    self.model.add_connection(conn);
                                    if used_last {
                                        let n = self.model.block(to_block).map(|b| b.ports.iter().filter(|p| p.dir == PortDir::Input).count() + 1).unwrap_or(1);
                                        if let Some(b) = self.model.block_mut(to_block) {
                                            b.ports.push(PortDef {
                                                id: Uuid::new_v4(),
                                                name: format!("u{}", n),
                                                port_type: PortType::Signal,
                                                dir: PortDir::Input,
                                            });
                                        }
                                    }
                                    self.status = "Connected.".into();
                                    self.drag = DragState::None;
                                }
                            }
                        }
                    } else if moved {
                        self.drag = DragState::None;
                    }
                    return;
                }
                DragState::SelectionRect { start, current } => {
                    let r = Rect::from_two_pos(start, current);
                    let mut selected = Vec::new();
                    for b in &self.model.blocks {
                        let br = self.rect_to_screen(origin, b.rect());
                        if r.contains_rect(br) {
                            selected.push(b.id);
                        }
                    }
                    if !selected.is_empty() {
                        self.selection = Selection::Multi(selected);
                    }
                }
                _ => {}
            }
            self.drag = DragState::None;
        }
        if primary_released_now {
            self.drag = DragState::None;
        }
    }

    fn draw_block(&self, painter: &Painter, origin: Pos2, block: &Block, selected: bool, hover_pos: Option<Pos2>) {
        let r = self.rect_to_screen(origin, block.rect());
        draw_block(painter, r, block, selected, self.zoom, hover_pos);
    }

    fn draw_connection(&self, painter: &Painter, origin: Pos2, conn: &Connection) {
        let pts = self.connection_points(conn);
        if pts.len() < 2 { return; }

        let screen_pts: Vec<Pos2> = pts.iter().map(|p| self.to_screen(origin, *p)).collect();

        let is_selected = matches!(&self.selection, Selection::Connection(id) if *id == conn.id);
        let (wire_color, wire_width) = if is_selected {
            (Color32::from_rgb(0, 120, 215), (2.5 * self.zoom).max(1.0)) // #0078D7
        } else {
            (WIRE_COLOR, (WIRE_WIDTH * self.zoom).max(1.0))
        };

        for w in screen_pts.windows(2) {
            painter.line_segment(
                [w[0], w[1]],
                Stroke::new(wire_width, wire_color),
            );
        }

        if let Some(label) = &conn.label {
            let trimmed = label.trim();
            if !trimmed.is_empty() && screen_pts.len() >= 2 {
                let n = screen_pts.len();
                // Elegir el tramo horizontal más largo, evitando extremos.
                let mut best_idx = 0usize;
                let mut best_len = -1.0f32;
                let mut candidates: Vec<usize> = (0..n - 1).collect();
                if n > 3 {
                    candidates.retain(|&i| i != 0 && i != n - 2);
                }
                if candidates.is_empty() {
                    candidates = (0..n - 1).collect();
                }
                for i in candidates {
                    let a = screen_pts[i];
                    let b = screen_pts[i + 1];
                    let dx = (b.x - a.x).abs();
                    let dy = (b.y - a.y).abs();
                    let len = if dy <= 1.0 { dx } else { (dx * dx + dy * dy).sqrt() * 0.5 };
                    if len > best_len {
                        best_len = len;
                        best_idx = i;
                    }
                }
                let a = screen_pts[best_idx];
                let b = screen_pts[best_idx + 1];
                let mid = Pos2::new((a.x + b.x) * 0.5, (a.y + b.y) * 0.5 - 12.0);
                let galley = painter.layout_no_wrap(trimmed.to_string(), FontId::proportional(11.0), TEXT_PRIMARY);
                let pad = Vec2::new(6.0, 3.0);
                let rect = Rect::from_center_size(mid, galley.size() + pad * 2.0);
                painter.rect_filled(rect, 4.0, Color32::from_rgba_premultiplied(24, 27, 33, 220));
                painter.galley(rect.min + pad, galley, TEXT_PRIMARY);
            }
        }

        let mut branch_points = HashMap::<(Uuid, Uuid), Vec<Pos2>>::new();
        for c in &self.model.connections {
            let c_pts = self.connection_points(c);
            if c_pts.len() >= 2 {
                let key = (c.from_block, c.from_port);
                let first_vertex = self.to_screen(origin, c_pts[1]);
                branch_points.entry(key).or_default().push(first_vertex);
            }
        }
        for (_, vertices) in branch_points {
            if vertices.len() >= 2 {
                let mut sum = Vec2::ZERO;
                for v in &vertices { sum += v.to_vec2(); }
                let center = Pos2::new((sum / vertices.len() as f32).x, (sum / vertices.len() as f32).y);
                painter.circle_filled(center, (BRANCH_POINT_RADIUS * self.zoom).max(2.0), wire_color);
            }
        }

        if screen_pts.len() >= 2 {
            let from_block = self.model.block(conn.from_block);
            let to_block = self.model.block(conn.to_block);
            if let (Some(fb), Some(tb)) = (from_block, to_block) {
                let from_port = fb.ports.iter().find(|p| p.id == conn.from_port);
                let to_port = tb.ports.iter().find(|p| p.id == conn.to_port);
                if let (Some(fp), Some(tp)) = (from_port, to_port) {
                    if fp.port_type == PortType::Signal || tp.port_type == PortType::Signal {
                        draw_arrow_head(painter, screen_pts[screen_pts.len() - 2], *screen_pts.last().unwrap(), self.zoom);
                    }
                }
            }
        }
    }

    fn draw_drag_wire(&self, painter: &Painter, from: Pos2, to: Pos2, _is_output: bool) {
        let mid_x = (from.x + to.x) * 0.5;
        let pts = vec![from, Pos2::new(mid_x, from.y), Pos2::new(mid_x, to.y), to];
        for w in pts.windows(2) {
            painter.line_segment(
                [w[0], w[1]],
                Stroke::new((WIRE_WIDTH * self.zoom).max(1.0), WIRE_COLOR.gamma_multiply(0.7)),
            );
        }
        draw_open_arrow(painter, pts[pts.len() - 2], *pts.last().unwrap(), self.zoom);
    }

    fn plot_ui(&mut self, ui: &mut Ui, scope: Option<Uuid>) {
        let sim_seq = self.sim_seq;
        let App { sim_result, scope_selected, .. } = self;
        let Some(res) = sim_result.as_ref() else { return };

        // Nombre de serie mostrado: label de la Connection al Scope si no vacío.
        let display_name = |name: &str| -> String {
            if let Some(sid) = scope {
                let base = name.split(':').next().unwrap_or(name);
            if let Some(bid) = self.model.blocks.iter().find(|b| b.name == base).map(|b| b.id) {
                    for conn in &self.model.connections {
                        if conn.from_block == bid && conn.to_block == sid {
                            let out_idx = self.model.block(bid).map(|b| b.ports.iter().filter(|p| p.dir == PortDir::Output).position(|p| p.id == conn.from_port).unwrap_or(0)).unwrap_or(0);
                            let expected = if out_idx == 0 { base.to_string() } else { format!("{}:{}", base, out_idx) };
                            if expected != name { continue; }
                            if let Some(l) = &conn.label {
                                let t = l.trim();
                                if !t.is_empty() {
                                    return t.to_string();
                                }
                            }
                        }
                    }
                }
            }
            name.to_string()
        };

        let all_signals: Vec<String> = res.series.iter().map(|(n, _)| display_name(n)).collect();

        // Selección por Scope; vacía = todas las señales.
        let mut selected = match scope {
            Some(id) => scope_selected.get(&id).cloned().unwrap_or_default(),
            None => all_signals.iter().cloned().collect(),
        };
        // Si la selección guardada ya no existe (otra simulación), mostrar todo.
        if !selected.is_empty() && !selected.iter().any(|s| all_signals.contains(s)) {
            selected = all_signals.iter().cloned().collect();
        }

        let summary = if selected.is_empty() || selected.len() == all_signals.len() {
            "All signals".to_string()
        } else if selected.len() == 1 {
            selected.iter().next().cloned().unwrap_or_default()
        } else {
            format!("{} signals", selected.len())
        };

        ui.horizontal(|ui| {
            ui.label(egui::RichText::new("SIGNALS").small().strong().color(TEXT_MUTED));
            egui::ComboBox::from_id_salt(("scope_signals", scope))
                .selected_text(summary)
                .width(180.0)
                .show_ui(ui, |ui| {
                    if ui.small_button("Select all").clicked() {
                        selected = all_signals.iter().cloned().collect();
                    }
                    ui.separator();
                    for s in &all_signals {
                        let mut on = selected.is_empty() || selected.contains(s);
                        if ui.checkbox(&mut on, s).changed() {
                            if selected.is_empty() {
                                selected = all_signals.iter().cloned().collect();
                            }
                            if on { selected.insert(s.clone()); } else { selected.remove(s); }
                        }
                    }
                });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                let sample_dt = res.t.windows(2).next().map(|w| w[1] - w[0]).unwrap_or(0.0);
                ui.label(egui::RichText::new(format!("{} samples · Δt {:.3e} s", res.t.len(), sample_dt)).small().color(TEXT_MUTED));
            });
        });
        ui.add_space(4.0);

        Plot::new(("scope_plot", scope, sim_seq))
            .legend(egui_plot::Legend::default())
            .show(ui, |plot_ui: &mut PlotUi| {
                let bounds = plot_ui.plot_bounds();
                let (x_min, x_max) = (bounds.min()[0], bounds.max()[0]);
                for (name, y) in &res.series {
                    let disp = display_name(name);
                    if !selected.is_empty() && !selected.contains(&disp) { continue; }
                    let n = res.t.len().min(y.len());
                    let t = &res.t[..n];
                    // Decimar solo la ventana visible: al hacer zoom se ven las
                    // muestras reales (2e-6 s) y no buckets de todo el rango.
                    let lo = t.partition_point(|&x| x < x_min).saturating_sub(1);
                    let hi = t.partition_point(|&x| x <= x_max).min(n);
                    let visible = hi.saturating_sub(lo);
                    if visible == 0 { continue; }
                    let points: PlotPoints = if visible > 10_000 {
                        let step = (visible / 2000).max(1);
                        let mut pts: Vec<[f64; 2]> = Vec::with_capacity((visible / step) * 2 + 2);
                        let mut i = lo;
                        while i < hi {
                            let end = (i + step).min(hi);
                            // conservar pico min/max del bucket
                            let mut min_idx = i;
                            let mut max_idx = i;
                            for j in (i + 1)..end {
                                if y[j] < y[min_idx] { min_idx = j; }
                                if y[j] > y[max_idx] { max_idx = j; }
                            }
                            if min_idx <= max_idx {
                                pts.push([t[min_idx], y[min_idx]]);
                                if max_idx != min_idx {
                                    pts.push([t[max_idx], y[max_idx]]);
                                }
                            } else {
                                pts.push([t[max_idx], y[max_idx]]);
                                pts.push([t[min_idx], y[min_idx]]);
                            }
                            i = end;
                        }
                        pts.into()
                    } else {
                        (lo..hi).map(|i| [t[i], y[i]]).collect()
                    };
                    plot_ui.line(Line::new(disp, points));
                }
            });

        if let Some(id) = scope {
            scope_selected.insert(id, selected);
        }
    }

    /// Nombres de los bloques fuente conectados a las entradas de un Scope.
    fn scope_signal_names(&self, scope_id: Uuid) -> Vec<String> {
        let mut names = Vec::new();
        for conn in &self.model.connections {
            if conn.to_block != scope_id { continue; }
            if let Some(src) = self.model.block(conn.from_block) {
                let label = conn.label.as_ref().map(|s| s.trim()).filter(|s| !s.is_empty());
                let out_idx = src.ports.iter().filter(|p| p.dir == PortDir::Output).position(|p| p.id == conn.from_port).unwrap_or(0);
                let key = if out_idx == 0 { src.name.clone() } else { format!("{}:{}", src.name, out_idx) };
                let name = label.map(|s| s.to_string()).unwrap_or(key);
                if !names.contains(&name) {
                    names.push(name);
                }
            }
        }
        names
    }

    /// Abre la ventana de un Scope y preselecciona sus señales conectadas.
    fn open_scope(&mut self, scope_id: Uuid) {
        self.open_scopes.insert(scope_id);
        if !self.scope_selected.contains_key(&scope_id) {
            let names: HashSet<String> = self.scope_signal_names(scope_id).into_iter().collect();
            self.scope_selected.insert(scope_id, names);
        }
    }

    fn inspector_ui(&mut self, ui: &mut Ui, block_id: Uuid) {
        let Some(block) = self.model.block_mut(block_id) else { return; };
        let mut changed = false;
        let accent = block.block_type.category().accent();

        // Cabecera: punto de acento de categoría + tipo de bloque.
        ui.horizontal(|ui| {
            let (dot, _) = ui.allocate_exact_size(Vec2::splat(10.0), Sense::hover());
            ui.painter().circle_filled(dot.center(), 4.0, accent);
            ui.label(egui::RichText::new(block.block_type.label()).size(15.0).strong().color(TEXT_PRIMARY));
        });
        ui.label(egui::RichText::new(format!("{:?}", block.block_type)).small().color(TEXT_MUTED));
        ui.add_space(10.0);

        ui.label(egui::RichText::new("NAME").small().strong().color(TEXT_MUTED));
        ui.add_space(2.0);
        if ui.add(egui::TextEdit::singleline(&mut block.name).desired_width(f32::INFINITY)).changed() {
            changed = true;
        }

        ui.add_space(10.0);
        ui.label(egui::RichText::new("PARAMETERS").small().strong().color(TEXT_MUTED));
        ui.add_space(4.0);
        let mut param_rows = 0usize;
        egui::Grid::new("inspector_params")
            .num_columns(3)
            .spacing([12.0, 6.0])
            .show(ui, |ui| {
                macro_rules! param_row {
                    ($label:expr, $field:expr) => {{
                        ui.label(egui::RichText::new($label).color(TEXT_MUTED));
                        if ui.add_sized([110.0, 20.0], egui::DragValue::new($field).speed(0.1)).changed() {
                            changed = true;
                        }
                        ui.label(""); // placeholder for HIL Live column
                        ui.end_row();
                        param_rows += 1;
                    }};
                }
                macro_rules! param_row_hil {
                    ($label:expr, $field:expr, $param_key:expr) => {{
                        ui.label(egui::RichText::new($label).color(TEXT_MUTED));
                        if ui.add_sized([110.0, 20.0], egui::DragValue::new($field).speed(0.1)).changed() {
                            changed = true;
                        }
                        let key = format!("{}:{}", block.name, $param_key);
                        let mut hil_live = self.hil_selected_block_params.get(&block_id).map(|s| s.contains(&key)).unwrap_or(false);
                        if ui.checkbox(&mut hil_live, "HIL Live").changed() {
                            self.hil_selected_block_params.entry(block_id).or_default().insert(key.clone());
                            if !hil_live {
                                self.hil_selected_block_params.entry(block_id).or_default().remove(&key);
                            }
                        }
                        ui.end_row();
                        param_rows += 1;
                    }};
                }
                macro_rules! param_row_str {
                    ($label:expr, $field:expr) => {{
                        ui.label(egui::RichText::new($label).color(TEXT_MUTED));
                        if ui.add_sized([110.0, 20.0], egui::TextEdit::singleline($field)).changed() {
                            changed = true;
                        }
                        ui.label(""); // placeholder for HIL Live column
                        ui.end_row();
                        param_rows += 1;
                    }};
                }

                match block.block_type {
                    // Sources
                    BlockType::Constant => { param_row_hil!("Value:", &mut block.params.value, "value"); }
                    BlockType::Step => { 
                        param_row!("Step time:", &mut block.params.period);
                        param_row_hil!("Value:", &mut block.params.value, "value");
                        param_row_hil!("Offset:", &mut block.params.offset, "offset");
                    }
                    BlockType::Sine => {
                        param_row_hil!("Amplitude:", &mut block.params.amplitude, "amplitude");
                        param_row_hil!("Frequency:", &mut block.params.frequency, "frequency");
                        param_row!("Phase:", &mut block.params.phase);
                        param_row!("Offset:", &mut block.params.offset);
                    }
                    BlockType::Ramp => {
                        param_row_hil!("Slope:", &mut block.params.slope, "slope");
                        param_row!("Start time:", &mut block.params.period);
                        param_row!("Offset:", &mut block.params.offset);
                    }
                    BlockType::Pulse => {
                        param_row!("Amplitude:", &mut block.params.amplitude);
                        param_row!("Period:", &mut block.params.period);
                        param_row!("Duty:", &mut block.params.duty);
                        param_row!("Phase:", &mut block.params.phase);
                        param_row!("Offset:", &mut block.params.offset);
                    }
                    BlockType::ThreePhaseSource => {
                        param_row!("Amplitude:", &mut block.params.amplitude);
                        param_row!("Frequency:", &mut block.params.frequency);
                        param_row!("Phase:", &mut block.params.phase);
                    }
                    // Math
                    BlockType::Gain => { param_row_hil!("Gain:", &mut block.params.gain, "gain"); }
                    BlockType::Sum => { param_row_str!("Signs:", &mut block.params.signs); }
                    BlockType::Product | BlockType::Divide => {}
                    BlockType::Abs | BlockType::MathFunction | BlockType::Trigonometric
                    | BlockType::Rounding | BlockType::Sqrt | BlockType::MinMax
                    | BlockType::Polynomial => {}
                    BlockType::DotProduct | BlockType::MatrixMultiply | BlockType::Transpose => {}
                    // Nonlinear
                    BlockType::Saturation => {
                        param_row_hil!("Min:", &mut block.params.u_min, "u_min");
                        param_row_hil!("Max:", &mut block.params.u_max, "u_max");
                    }
                    BlockType::DeadZone => {}
                    BlockType::Backlash => {}
                    BlockType::Quantizer => {}
                    BlockType::Relay => {
                        param_row!("On threshold:", &mut block.params.u_max);
                        param_row!("Off threshold:", &mut block.params.u_min);
                    }
                    BlockType::RateLimiter => {}
                    // Continuous
                    BlockType::Integrator => { param_row_hil!("Initial x0:", &mut block.params.x0, "x0"); }
                    BlockType::TransferFcn => {
                        param_row_str!("Num:", &mut block.params.num);
                        param_row_str!("Den:", &mut block.params.den);
                    }
                    BlockType::StateSpace | BlockType::ZeroPole | BlockType::Derivative
                    | BlockType::SecondOrderIntegrator | BlockType::TransportDelay => {}
                    // Discrete
                    BlockType::UnitDelay | BlockType::DiscreteTransferFcn | BlockType::DiscreteFilter
                    | BlockType::DiscretePID | BlockType::Memory | BlockType::ZeroOrderHold => {}
                    // Electrical Machines
                    BlockType::DCMachine => {
                        param_row!("Rs:", &mut block.params.rs);
                        param_row!("Ls:", &mut block.params.ls);
                        param_row!("Rf:", &mut block.params.rr);
                        param_row!("Lf:", &mut block.params.lm);
                        param_row!("Laf:", &mut block.params.lr);
                        param_row!("J:", &mut block.params.j);
                        param_row!("Bm:", &mut block.params.bm);
                        param_row!("T_f:", &mut block.params.t_friction);
                    }
                    BlockType::SyncMachine => {
                        param_row!("Rs:", &mut block.params.rs);
                        param_row!("Rfd:", &mut block.params.rr);
                        param_row!("Lls:", &mut block.params.ls);
                        param_row!("Lmd:", &mut block.params.lm);
                        param_row!("J:", &mut block.params.j);
                        param_row!("Bm:", &mut block.params.bm);
                    }
                    BlockType::InductionMachine => {
                        param_row!("Rs:", &mut block.params.rs);
                        param_row!("Rr:", &mut block.params.rr);
                        param_row!("Lm:", &mut block.params.lm);
                        param_row!("Lls:", &mut block.params.ls);
                        param_row!("Llr:", &mut block.params.lr);
                        param_row!("P:", &mut block.params.p);
                        param_row!("J:", &mut block.params.j);
                        param_row!("Bm:", &mut block.params.bm);
                        param_row!("T_f:", &mut block.params.t_friction);
                    }
                    BlockType::PMSM => {
                        param_row!("Rs:", &mut block.params.rs);
                        param_row!("Ld:", &mut block.params.ls);
                        param_row!("Lq:", &mut block.params.lm);
                        param_row!("Lambda_m:", &mut block.params.lr);
                        param_row!("P:", &mut block.params.p);
                        param_row!("J:", &mut block.params.j);
                        param_row!("Bm:", &mut block.params.bm);
                    }
                    // Power Electronics
                    BlockType::BuckConverter | BlockType::BoostConverter | BlockType::BuckBoostConverter => {
                        param_row_hil!("L:", &mut block.params.l, "l");
                        param_row_hil!("C:", &mut block.params.c, "c");
                        param_row_hil!("R:", &mut block.params.r, "r");
                        param_row!("fsw:", &mut block.params.fsw);
                    }
                    BlockType::ThreePhaseRectifier | BlockType::ThreePhaseInverter
                    | BlockType::SinglePhaseInverter => {}
                    // Passive
                    BlockType::Transformer => {
                        param_row!("N1:", &mut block.params.n1);
                        param_row!("N2:", &mut block.params.n2);
                        param_row!("R:", &mut block.params.r);
                        param_row!("Xm:", &mut block.params.l);
                    }
                    BlockType::Resistor => { param_row!("R:", &mut block.params.resistance); }
                    BlockType::Inductor => { param_row!("L:", &mut block.params.inductance); }
                    BlockType::Capacitor => { param_row!("C:", &mut block.params.capacitance); }
                    // Control
                    BlockType::PID => {
                        param_row_hil!("Kp:", &mut block.params.kp, "kp");
                        param_row_hil!("Ki:", &mut block.params.ki, "ki");
                        param_row_hil!("Kd:", &mut block.params.kd, "kd");
                        param_row!("Tf:", &mut block.params.tf);
                        param_row!("Umin:", &mut block.params.u_min);
                        param_row!("Umax:", &mut block.params.u_max);
                    }
                    // Sinks
                    BlockType::Scope | BlockType::Display => {}
                    // Signal Routing
                    BlockType::Mux | BlockType::Demux | BlockType::Switch
                    | BlockType::MultiportSwitch | BlockType::Merge | BlockType::Selector
                    | BlockType::BusCreator | BlockType::BusSelector => {}
                    // Measurements
                    BlockType::PowerMeter => {}
                    BlockType::VoltageMeasurement | BlockType::CurrentMeasurement => {}
                    // Protection
                    BlockType::OvercurrentRelay | BlockType::DifferentialRelay
                    | BlockType::DistanceRelay => {}
                    BlockType::CircuitBreaker => {}
                    // Energy Storage
                    BlockType::BatteryECM => {
                        param_row!("Q_nom:", &mut block.params.q_nom);
                        param_row!("V_nom:", &mut block.params.v_nom);
                    }
                    BlockType::SolarPanel => {}
                    // Additional Sources
                    BlockType::SignalGenerator | BlockType::Chirp | BlockType::RandomNumber
                    | BlockType::UniformRandom | BlockType::Clock | BlockType::DigitalClock
                    | BlockType::CounterFreeRunning | BlockType::CounterLimited
                    | BlockType::RepeatingSequence | BlockType::Ground => {}
                    // Logic
                    BlockType::LogicalOperator | BlockType::RelationalOperator => {}
                    // Ports/Subsystems
                    BlockType::Subsystem | BlockType::Inport | BlockType::Outport
                    | BlockType::Terminator | BlockType::Goto | BlockType::From => {}
                }
            });
        if param_rows == 0 {
            ui.label(egui::RichText::new("No configurable parameters for this block type.").italics().color(TEXT_MUTED));
        }
        if !block.params.extra.is_empty() {
            ui.add_space(8.0);
            ui.separator();
            ui.label(egui::RichText::new("EXTRA").small().strong().color(TEXT_MUTED));
            ui.add_space(2.0);
        }
        for (key, value) in &mut block.params.extra {
            ui.horizontal(|ui| {
                ui.label(egui::RichText::new(format!("{key}:")).color(TEXT_MUTED));
                let mut s = value.as_str().unwrap_or("").to_string();
                if ui.add(egui::TextEdit::singleline(&mut s).desired_width(110.0)).changed() {
                    *value = serde_json::Value::String(s);
                    changed = true;
                }
            });
        }
        if changed {
            // Marca el documento como modificado para que Ctrl+S/undo lo capturen.
            self.modified = true;
        }
    }

    fn hil_window(&mut self, ctx: &egui::Context) {
        let mut open = self.show_hil_window;
        egui::Window::new("HIL Live")
            .open(&mut open)
            .default_size(egui::vec2(920.0, 560.0))
            .min_size(egui::vec2(760.0, 420.0))
            .resizable(true)
            .show(ctx, |ui| {
                self.hil_window_content(ui);
            });
        self.show_hil_window = open;
    }

    fn hil_window_content(&mut self, ui: &mut Ui) {
        ui.horizontal(|ui| {
            // Panel izquierdo (controles) - ancho fijo 320px
            ui.allocate_ui_with_layout(
                egui::vec2(320.0, ui.available_height()),
                egui::Layout::top_down(egui::Align::Min),
                |ui| {
                    egui::ScrollArea::vertical()
                        .id_salt("hil_controls_scroll")
                        .show(ui, |ui| {
                            self.hil_left_panel(ui);
                        });
                },
            );

            // Separador y panel derecho (osciloscopio) - ocupa el resto
            ui.separator();
            ui.allocate_ui_with_layout(
                ui.available_size(),
                egui::Layout::top_down(egui::Align::Min),
                |ui| {
                    self.hil_right_panel(ui);
                },
            );
        });
    }

    fn hil_left_panel(&mut self, ui: &mut Ui) {
            ui.label(egui::RichText::new("Conexión Serial").strong().color(TEXT_PRIMARY));
            ui.add_space(4.0);

            if !self.hil_status.is_empty() {
                ui.label(egui::RichText::new(self.hil_status.clone()).color(TEXT_MUTED));
                ui.add_space(4.0);
            }

            ui.horizontal(|ui| {
                ui.label("Puerto COM:");
                egui::ComboBox::from_id_salt("hil_port_combo")
                    .selected_text(self.hil_port.clone())
                    .show_ui(ui, |ui| {
                        for (port_name, desc) in &self.hil_ports {
                            ui.selectable_value(&mut self.hil_port, port_name.clone(), format!("{} - {}", port_name, desc));
                        }
                        if ui.button("⟳ Refresh").clicked() {
                            self.hil_refresh_ports();
                        }
                    });
            });
            ui.horizontal(|ui| {
                ui.label("Baudrate:");
                ui.add(egui::DragValue::new(&mut self.hil_baudrate).speed(1000).range(9600..=921600));
            });
            ui.horizontal(|ui| {
                if !self.hil_connected {
                    if ui.add(egui::Button::new("Conectar").fill(ACCENT)).clicked() {
                        self.hil_connect();
                    }
                } else {
                    if ui.add(egui::Button::new("Desconectar").fill(Color32::from_rgb(200, 80, 80))).clicked() {
                        self.hil_disconnect();
                    }
                    ui.label(egui::RichText::new("● Conectado").color(Color32::from_rgb(80, 200, 80)));
                }
            });
            ui.add_space(8.0);
            ui.separator();
            ui.add_space(4.0);

            ui.label(egui::RichText::new("Configuración de Paso").strong().color(TEXT_PRIMARY));
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.label("Ts (µs):");
                egui::ComboBox::from_id_salt("hil_ts_combo")
                    .selected_text(format!("{} µs", self.hil_ts_us))
                    .show_ui(ui, |ui| {
                        for ts in [10, 20, 50, 100, 200, 500, 1000] {
                            ui.selectable_value(&mut self.hil_ts_us, ts, format!("{} µs", ts));
                        }
                    });
            });
            ui.add_space(8.0);
            ui.separator();
            ui.add_space(4.0);

            ui.label(egui::RichText::new("Carga y Disparo").strong().color(TEXT_PRIMARY));
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                if ui.add(egui::Button::new("Cargar en HIL").fill(ACCENT)).clicked() {
                    self.hil_compile_and_load();
                }
                if ui.add(egui::Button::new("Disparar Transitorio (desde 0)").fill(Color32::from_rgb(200, 150, 50))).clicked() {
                    self.hil_trigger_transient();
                }
            });
            ui.add_space(8.0);
            ui.separator();
            ui.add_space(4.0);

            ui.label(egui::RichText::new("PWM Interno PA6 (TIM3_CH1)").strong().color(TEXT_PRIMARY));
            ui.add_space(4.0);
            ui.checkbox(&mut self.hil_pwm_enabled, "Habilitar PWM en PA6");
            if self.hil_pwm_enabled {
                ui.horizontal(|ui| {
                    ui.label("Frecuencia (Hz):");
                    ui.add(egui::DragValue::new(&mut self.hil_pwm_freq_hz).speed(100.0).range(100..=500000));
                });
                ui.horizontal(|ui| {
                    ui.label("Duty (%):");
                    ui.add(egui::DragValue::new(&mut self.hil_pwm_duty_pct).speed(0.1).range(0.0..=100.0).suffix("%"));
                });
                if ui.button("Aplicar PWM").clicked() {
                    self.hil_apply_pwm();
                }
            }
            ui.add_space(8.0);
            ui.separator();
            ui.add_space(4.0);

            ui.label(egui::RichText::new("Control de Ejecución").strong().color(TEXT_PRIMARY));
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                if ui.add(egui::Button::new(if self.hil_running { "■ Stop" } else { "▶ Run" }).fill(if self.hil_running { Color32::from_rgb(200, 80, 80) } else { ACCENT }).min_size(Vec2::new(80.0, 30.0))).clicked() {
                    self.hil_ctrl(if self.hil_running { CTRL_STOP } else { CTRL_RUN });
                }
                if ui.add(egui::Button::new("⟳ Reset").min_size(Vec2::new(80.0, 30.0))).clicked() {
                    self.hil_ctrl(CTRL_RESET);
                }
            });
            ui.add_space(8.0);
            ui.separator();
            ui.add_space(4.0);

            ui.label(egui::RichText::new("Parámetros en Vivo (HIL Live)").strong().color(TEXT_PRIMARY));
            ui.add_space(4.0);
            if let Some(ref compile_result) = self.hil_compile_result {
                let all_params: Vec<TunableParam> = compile_result.tunable_params.clone();
                let selected_keys: std::collections::HashSet<String> = self.hil_selected_block_params.values().flatten().cloned().collect();
                let params: Vec<&TunableParam> = if selected_keys.is_empty() {
                    all_params.iter().filter(|p| {
                        matches!(p.param_name.as_str(),
                            "value" | "amplitude" | "frequency" | "offset" | "slope" |
                            "gain" | "kp" | "ki" | "kd" | "l" | "c" | "r"
                        )
                    }).collect()
                } else {
                    all_params.iter().filter(|p| {
                        let key = format!("{}:{}", p.block_name, p.param_name);
                        selected_keys.contains(&key)
                    }).collect()
                };
                let is_empty = params.is_empty();
                for param in &params {
                    let mut val = param.current_value;
                    ui.horizontal(|ui| {
                        ui.label(format!("{}::{}", param.block_name, param.param_name));
                        let resp = ui.add(egui::DragValue::new(&mut val).speed(0.01).range(param.min_value..=param.max_value));
                        if resp.changed() {
                            self.hil_set_reg(param.reg_idx, val);
                        }
                        ui.label(egui::RichText::new(format!("reg[{}]", param.reg_idx)).small().color(TEXT_MUTED));
                    });
                }
                if is_empty {
                    ui.label(egui::RichText::new("No hay parámetros seleccionados. Marca 'HIL Live' en el Inspector.").italics().color(TEXT_MUTED));
                }
            } else {
                ui.label(egui::RichText::new("Compila el modelo primero (botón 'Cargar en HIL')").italics().color(TEXT_MUTED));
            }
            ui.add_space(8.0);
            ui.separator();
            ui.add_space(4.0);

            ui.label(egui::RichText::new("Log HIL").strong().color(TEXT_PRIMARY));
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.label(egui::RichText::new(format!("TX: {} bytes", self.hil_tx_bytes)).color(TEXT_MUTED).monospace());
                ui.separator();
                ui.label(egui::RichText::new(format!("ACKs: {}", self.hil_ack_count)).color(TEXT_MUTED).monospace());
                ui.separator();
                ui.label(egui::RichText::new(format!("Muestras RX: {}", self.hil_rx_samples)).color(TEXT_MUTED).monospace());
            });
            ui.add_space(4.0);
            egui::ScrollArea::vertical()
                .max_height(200.0)
                .stick_to_bottom(true)
                .show(ui, |ui| {
                    ui.label(egui::RichText::new(format!("Estado: {}", self.hil_status)).color(TEXT_MUTED).monospace());
                    if let Some(ref log) = self.hil_log {
                        ui.label(egui::RichText::new(log).color(TEXT_PRIMARY).monospace());
                    } else {
                        ui.label(egui::RichText::new("—").color(TEXT_MUTED).monospace());
                    }
                });
    }

    fn hil_right_panel(&mut self, ui: &mut Ui) {
        ui.label(egui::RichText::new("Osciloscopio en Vivo (PA0 / PA1)").strong().color(TEXT_PRIMARY));
        ui.add_space(4.0);
        egui::Frame::group(&ui.style()).fill(CANVAS_BG).show(ui, |ui| {
            ui.set_min_height(320.0);
            self.hil_scope_plot(ui);
        });
        ui.add_space(4.0);
        ui.horizontal(|ui| {
            if ui.button("Exportar CSV").clicked() {
                self.hil_export_csv();
            }
            ui.checkbox(&mut self.hil_csv_writer.is_some(), "Grabar CSV");
        });
    }

fn hil_refresh_ports(&mut self) {
        self.hil_ports.clear();
        match serialport::available_ports() {
            Ok(ports) => {
                let mut seen = std::collections::HashSet::new();
                for p in ports {
                    let port_name = p.port_name.clone();
                    if seen.insert(port_name.clone()) {
                        let desc = match &p.port_type {
                            serialport::SerialPortType::UsbPort(info) => {
                                format!("USB-SERIAL {}:{:04X}:{:04X}", 
                                    info.product.as_deref().unwrap_or("Unknown"),
                                    info.vid, info.pid)
                            }
                            serialport::SerialPortType::BluetoothPort => "Bluetooth".into(),
                            serialport::SerialPortType::PciPort => "PCI".into(),
                            serialport::SerialPortType::Unknown => "Unknown".into(),
                        };
                        self.hil_ports.push((port_name, desc));
                    }
                }
            }
            Err(e) => {
                self.hil_status = format!("Error listando puertos: {}", e);
            }
        }
    }

    fn hil_connect(&mut self) {
        if self.hil_port.is_empty() { return; }
        
        let port_name = self.hil_port.clone();
        let baudrate = self.hil_baudrate;
        
        let (tx_cmd, rx_cmd) = mpsc::channel::<Vec<u8>>();
        let (tx_evt, rx_evt) = mpsc::channel::<HilEvent>();
        
        let stop_flag = Arc::new(AtomicBool::new(false));
        let stop_flag_thread = stop_flag.clone();
        
        let thread = std::thread::spawn(move || {
            let mut port = match serialport::new(&port_name, baudrate)
                .timeout(std::time::Duration::from_millis(20))
                .open()
            {
                Ok(p) => p,
                Err(e) => {
                    let _ = tx_evt.send(HilEvent::Error(format!("Error abriendo {}: {}", port_name, e)));
                    return;
                }
            };
            
            let _ = port.write_data_terminal_ready(false);
            let _ = port.write_request_to_send(false);
            
            // Signal successful connection
            let _ = tx_evt.send(HilEvent::Connected);
            
            let mut read_buf = [0u8; 1024];
            let mut line_buf = String::new();
            
            loop {
                if stop_flag_thread.load(Ordering::Relaxed) {
                    break;
                }
                
                // Procesar comandos de envío
                match rx_cmd.try_recv() {
                    Ok(frame) => {
                        if let Err(e) = port.write_all(&frame) {
                            let _ = tx_evt.send(HilEvent::Error(format!("Error TX: {}", e)));
                            break;
                        }
                        if let Err(e) = port.flush() {
                            let _ = tx_evt.send(HilEvent::Error(format!("Error flush: {}", e)));
                            break;
                        }
                        let _ = tx_evt.send(HilEvent::Tx(frame.len()));
                    }
                    Err(mpsc::TryRecvError::Disconnected) => {
                        break;
                    }
                    Err(mpsc::TryRecvError::Empty) => {}
                }
                
                // Leer datos del puerto
                match port.read(&mut read_buf) {
                    Ok(0) => {
                        std::thread::sleep(std::time::Duration::from_millis(1));
                    }
                    Ok(n) => {
                        for &byte in &read_buf[..n] {
                            if byte == 0x06 {
                                let _ = tx_evt.send(HilEvent::Ack);
                            } else if byte == b'\n' {
                                let line = line_buf.trim().to_string();
                                if !line.is_empty() {
                                    if let Some(comma_pos) = line.find(',') {
                                        let v1_str = line[..comma_pos].trim();
                                        let v2_str = line[comma_pos+1..].trim();
                                        if let (Ok(v1), Ok(v2)) = (v1_str.parse::<f64>(), v2_str.parse::<f64>()) {
                                            let _ = tx_evt.send(HilEvent::Sample(v1, v2));
                                        } else {
                                            let _ = tx_evt.send(HilEvent::Text(line));
                                        }
                                    } else {
                                        let _ = tx_evt.send(HilEvent::Text(line));
                                    }
                                }
                                line_buf.clear();
                            } else if byte.is_ascii_graphic() || byte == b' ' || byte == b'\t' {
                                line_buf.push(byte as char);
                            }
                        }
                    }
                    Err(e) => {
                        if e.kind() != std::io::ErrorKind::TimedOut && e.kind() != std::io::ErrorKind::WouldBlock {
                            let _ = tx_evt.send(HilEvent::Error(format!("Error RX: {}", e)));
                            break;
                        }
                    }
                }
            }
        });
        
        self.hil_stop_flag = Some(stop_flag);
        self.hil_thread_handle = Some(thread);
        self.hil_connection = Some(HilConnection {
            tx: tx_cmd,
            rx: rx_evt,
        });
        // hil_connected will be set to true when HilEvent::Connected is received
        self.hil_status = format!("Conectando a {}...", self.hil_port);
        self.hil_tx_bytes = 0;
        self.hil_ack_count = 0;
        self.hil_rx_samples = 0;
        self.hil_log = Some(format!("Conectando a {} @ {} bps", self.hil_port, self.hil_baudrate));
    }

    fn hil_disconnect(&mut self) {
        if let Some(stop_flag) = self.hil_stop_flag.take() {
            stop_flag.store(true, Ordering::Relaxed);
        }
        if let Some(conn) = self.hil_connection.take() {
            drop(conn.tx);
            drop(conn.rx);
        }
        if let Some(handle) = self.hil_thread_handle.take() {
            let _ = handle.join();
        }
        std::thread::sleep(Duration::from_millis(100));
        self.hil_connected = false;
        self.hil_status = "Desconectado".into();
        if let Some(ref mut log) = self.hil_log {
            log.push_str("\nDesconectado");
        }
    }

    fn hil_send_frame(&mut self, frame: Vec<u8>) {
        if let Some(conn) = &self.hil_connection {
            let _ = conn.tx.send(frame);
        }
    }

    fn hil_poll_telemetry(&mut self) {
        if !self.hil_connected && self.hil_connection.is_none() {
            return;
        }
        if let Some(conn) = &self.hil_connection {
            while let Ok(event) = conn.rx.try_recv() {
                match event {
                    HilEvent::Connected => {
                        self.hil_connected = true;
                        self.hil_status = format!("Conectado en {}", self.hil_port);
                        if let Some(ref mut log) = self.hil_log {
                            log.push_str(&format!("\nConectado a {} @ {} bps", self.hil_port, self.hil_baudrate));
                        }
                    }
                    HilEvent::Tx(bytes) => {
                        self.hil_tx_bytes += bytes;
                        if let Some(ref mut log) = self.hil_log {
                            log.push_str(&format!("\nTX: {} bytes", bytes));
                        }
                    }
                    HilEvent::Ack => {
                        self.hil_ack_count += 1;
                        self.hil_status = "ACK recibido (0x06)".into();
                        if let Some(ref mut log) = self.hil_log {
                            log.push_str("\nRX: ACK (0x06)");
                        }
                    }
                    HilEvent::Sample(v1, v2) => {
                        self.hil_rx_samples += 1;
                        self.hil_scope_data.push((v1 as f32, v2 as f32));
                        if self.hil_scope_data.len() > 2000 {
                            self.hil_scope_data.drain(0..self.hil_scope_data.len() - 2000);
                        }
                    }
                    HilEvent::Error(msg) => {
                        self.hil_status = format!("Error: {}", msg);
                        self.hil_connected = false;
                        if let Some(ref mut log) = self.hil_log {
                            log.push_str(&format!("\nERROR: {}", msg));
                        }
                    }
                    HilEvent::Text(line) => {
                        if let Some(ref mut log) = self.hil_log {
                            log.push_str(&format!("\nRX: {}", line));
                        }
                    }
                }
            }
        }
        // Only request repaint if HIL events were processed (scope data updated)
        // The caller (update) will handle repaint for other changes
    }

    fn hil_compile_and_load(&mut self) {
        match compile_model(&self.model) {
            Ok(result) => {
                self.hil_warnings = result.warnings.clone();
                let frame = serialize_cmd_load(&result);
                if self.hil_connected {
                    self.hil_send_frame(frame);
                }
                self.hil_compile_result = Some(result);
                self.status = "Modelo compilado y cargado en HIL".into();
            }
            Err(e) => {
                self.hil_warnings = vec![e.clone()];
                self.status = format!("Error de compilación: {}", e);
            }
        }
    }

    fn hil_set_reg(&mut self, reg_idx: usize, value: f64) {
        if !self.hil_connected { return; }
        let val_q16 = (value * 65536.0).round() as i32;
        let frame = serialize_cmd_set_reg(reg_idx as u8, val_q16);
        self.hil_send_frame(frame);
    }

    fn hil_ctrl(&mut self, sub: u8) {
        if !self.hil_connected { return; }
        let (arr, ccr) = if sub == CTRL_PWM_ENABLE {
            let arr = (self.hil_ts_us as u32 * 144).saturating_sub(1) as u16;
            let ccr = ((self.hil_pwm_duty_pct / 100.0) * arr as f32).round() as u16;
            (Some(arr), Some(ccr))
        } else {
            (None, None)
        };
        let frame = serialize_cmd_ctrl(sub, arr, ccr);
        self.hil_send_frame(frame);
        self.hil_running = sub == CTRL_RUN;
    }

    fn hil_trigger_transient(&mut self) {
        self.hil_scope_data.clear();
        self.hil_ctrl(CTRL_TRIGGER_TRANSIENT);
    }

    fn hil_apply_pwm(&mut self) {
        self.hil_ctrl(CTRL_PWM_ENABLE);
    }

    fn hil_scope_plot(&mut self, ui: &mut Ui) {
        use egui_plot::{Line, Plot, PlotPoints};
        
        let points_ch1: PlotPoints = self.hil_scope_data.iter().enumerate().map(|(i, (x, _))| [i as f64, *x as f64]).collect();
        let points_ch2: PlotPoints = self.hil_scope_data.iter().enumerate().map(|(i, (_, y))| [i as f64, *y as f64]).collect();
        
        let line_ch1 = Line::new("Vout (PA0)", points_ch1).color(ACCENT).width(1.5);
        let line_ch2 = Line::new("iL (PA1)", points_ch2).color(Color32::from_rgb(255, 184, 107)).width(1.5);
        
        Plot::new("hil_scope")
            .height(300.0)
            .show_x(true)
            .show_y(true)
            .show_grid(true)
            .legend(egui_plot::Legend::default())
            .show(ui, |plot_ui| {
                plot_ui.line(line_ch1);
                plot_ui.line(line_ch2);
            });
    }

    fn hil_export_csv(&mut self) {
        if let Some(path) = rfd::FileDialog::new()
            .add_filter("CSV", &["csv"])
            .set_file_name("hil_scope.csv")
            .save_file() {
            if let Ok(mut writer) = Writer::from_path(path) {
                for (x, y) in &self.hil_scope_data {
                    let _ = writer.write_record(&[x.to_string(), y.to_string()]);
                }
                let _ = writer.flush();
                self.status = "CSV exportado".into();
            }
        }
    }

    fn help_dialog(&mut self, ctx: &egui::Context) {
        egui::Window::new("Keyboard Shortcuts")
            .open(&mut self.show_help)
            .resizable(false)
            .show(ctx, |ui| {
                ui.label("File:");
                ui.label("  Ctrl+N  - New diagram");
                ui.label("  Ctrl+O  - Open");
                ui.label("  Ctrl+S  - Save");
                ui.label("  Ctrl+Shift+S  - Save As");
                ui.add_space(4.0);
                ui.label("Edit:");
                ui.label("  Ctrl+Z  - Undo");
                ui.label("  Ctrl+Y  - Redo");
                ui.label("  Ctrl+C  - Copy");
                ui.label("  Ctrl+X  - Cut");
                ui.label("  Ctrl+V  - Paste");
                ui.label("  Ctrl+D  - Duplicate");
                ui.label("  Del     - Delete");
                ui.add_space(4.0);
                ui.label("View:");
                ui.label("  Ctrl+1  - Fit View");
                ui.label("  Ctrl+0  - Zoom 100%");
                ui.label("  Scroll  - Zoom");
                ui.label("  RMB drag - Pan");
                ui.add_space(4.0);
                ui.label("Simulation:");
                ui.label("  F5      - Run");
                ui.label("  F6      - Toggle Plot");
                ui.add_space(4.0);
                ui.label("Canvas:");
                ui.label("  Click block - Select");
                ui.label("  Shift+Click - Multi-select");
                ui.label("  Drag block - Move");
                ui.label("  Drag port - Connect");
                ui.label("  Drag canvas - Selection box");
                ui.label("  Resize handles - Resize block");
            });
    }

    fn about_dialog(&mut self, ctx: &egui::Context) {
        egui::Window::new("About")
            .open(&mut self.show_about)
            .resizable(false)
            .show(ctx, |ui| {
                ui.heading("crysi-gui");
                ui.label("Simulink/Simscape Electrical Style Block Diagram Editor");
                ui.label("Version 0.4.0");
                ui.add_space(8.0);
                ui.label("Built with:");
                ui.label("  - Rust + eframe/egui");
                ui.label("  - bloques_crysi simulation core");
                ui.add_space(8.0);
                ui.label("Visual style: MATLAB Simulink R2020b+ / Simscape Electrical");
            });
    }
}

// ============================================================ EFRAME APP TRAIT IMPL

/// Marco de paneles laterales (librería, inspector, gráfica).
fn panel_frame() -> egui::Frame {
    egui::Frame::default()
        .fill(PANEL_BG)
        .inner_margin(egui::Margin::symmetric(12, 10))
        .corner_radius(10.0)
        .stroke(Stroke::new(1.0, BORDER_COLOR))
        .shadow(egui::epaint::Shadow {
            offset: [0, 8],
            blur: 20,
            spread: 0,
            color: Color32::from_black_alpha(70),
        })
}

/// Marco de la barra superior (sin sombra, pegada al borde).
fn bar_frame() -> egui::Frame {
    egui::Frame::default()
        .fill(PANEL_BG)
        .inner_margin(egui::Margin::symmetric(12, 3))
        .stroke(Stroke::new(1.0, BORDER_COLOR))
}

impl eframe::App for App {
    fn ui(&mut self, ui: &mut Ui, _frame: &mut eframe::Frame) {
        let ctx = ui.ctx().clone();
        self.handle_shortcuts(&ctx);
        self.poll_sim(&ctx);
        self.hil_poll_telemetry();

        let screen_rect = ctx.input(|i| i.raw.screen_rect).unwrap_or_else(|| ctx.content_rect());

        // Top menu bar as a window
        Window::new("Menu")
            .id(Id::unique("menu_bar"))
            .fixed_pos(Pos2::ZERO)
            .fixed_size(Vec2::new(screen_rect.width(), TOPBAR_HEIGHT))
            .title_bar(false)
            .resizable(false)
            .collapsible(false)
            .frame(bar_frame())
            .show(&ctx, |ui| {
                ui.horizontal_centered(|ui| {
                    ui.menu_button("File", |ui| {
                        if ui.button("New  Ctrl+N").clicked() { self.new_model(); ui.close(); }
                        if ui.button("Open  Ctrl+O").clicked() { self.open_file(); ui.close(); }
                        if ui.button("Load Example").clicked() { self.load_example(); ui.close(); }
                        ui.separator();
                        if ui.button("Save  Ctrl+S").clicked() { self.save(); ui.close(); }
                        if ui.button("Save As  Ctrl+Shift+S").clicked() { self.save_as(); ui.close(); }
                        ui.separator();
                        if ui.button("Export CSV").clicked() { self.export_csv(); ui.close(); }
                    });
                    ui.menu_button("Edit", |ui| {
                        if ui.button("Undo  Ctrl+Z").clicked() { self.undo(); ui.close(); }
                        if ui.button("Redo  Ctrl+Y").clicked() { self.redo(); ui.close(); }
                        ui.separator();
                        if ui.button("Copy  Ctrl+C").clicked() { self.copy_selection(); ui.close(); }
                        if ui.button("Cut  Ctrl+X").clicked() { self.cut_selection(); ui.close(); }
                        if ui.button("Paste  Ctrl+V").clicked() { self.paste(); ui.close(); }
                        if ui.button("Duplicate  Ctrl+D").clicked() { self.duplicate_selection(); ui.close(); }
                        ui.separator();
                        if ui.button("Delete  Del").clicked() { self.delete_selection(); ui.close(); }
                    });
                    ui.menu_button("View", |ui| {
                        if ui.button("Fit View  Ctrl+1").clicked() { self.fit_view(); ui.close(); }
                        if ui.button("Zoom 100%  Ctrl+0").clicked() { self.zoom = 1.0; ui.close(); }
                        ui.separator();
                        ui.checkbox(&mut self.grid_enabled, "Grid");
                        ui.checkbox(&mut self.snap_to_grid, "Snap to Grid");
                        ui.checkbox(&mut self.show_library, "Library");
                        ui.menu_button("Scopes", |ui| {
                            let scopes: Vec<(Uuid, String)> = self.model.blocks.iter()
                                .filter(|b| b.block_type == BlockType::Scope)
                                .map(|b| (b.id, b.name.clone()))
                                .collect();
                            if scopes.is_empty() {
                                ui.label(egui::RichText::new("No Scope blocks in model").color(TEXT_MUTED));
                            }
                            for (id, name) in &scopes {
                                let mut open = self.open_scopes.contains(id);
                                if ui.checkbox(&mut open, name).changed() {
                                    if open { self.open_scope(*id); } else { self.open_scopes.remove(id); }
                                }
                            }
                            ui.separator();
                            if ui.button("Open All Scopes").clicked() {
                                for (id, _) in &scopes { self.open_scope(*id); }
                                ui.close();
                            }
                            if ui.button("Close All Scopes").clicked() {
                                self.open_scopes.clear();
                                ui.close();
                            }
                        });
                    });
                    ui.menu_button("Sim Settings", |ui| {
                        ui.horizontal(|ui| {
                            ui.label("t_final (s)");
                            let mut tf = self.model.t_final;
                            if ui.add(egui::DragValue::new(&mut tf).speed(0.1).range(1e-6..=1e6)).changed() {
                                self.model.set_t_final(tf);
                            }
                        });
                        ui.horizontal(|ui| {
                            ui.label("Datos (N)");
                            let mut n = self.model.num_samples;
                            if ui.add(egui::DragValue::new(&mut n).speed(1000.0).range(10usize..=1_000_000usize)).changed() {
                                self.model.set_num_samples(n);
                            }
                            for (lbl, val) in [("1k", 1000usize), ("10k", 10000usize), ("50k", 50000usize), ("200k", 200000usize)] {
                                if ui.small_button(lbl).clicked() {
                                    self.model.set_num_samples(val);
                                }
                            }
                        });
                        ui.horizontal(|ui| {
                            ui.label("Paso dt");
                            let mut dt = self.model.dt;
                            let speed = self.model.dt.max(1e-9) * 0.05;
                            if ui.add(egui::DragValue::new(&mut dt).speed(speed).range(1e-9..=1.0)
                                .custom_formatter(|v, _| format!("{:.3e}", v))).changed() {
                                // set_dt también recalcula num_samples para el nuevo paso.
                                self.model.set_dt(dt);
                            }
                            ui.label(egui::RichText::new(format!("{:.3e} s", self.model.dt)).small().color(TEXT_MUTED));
                        });
                    });
                    ui.menu_button("Simulate", |ui| {
                        if ui.button("Run  F5").clicked() { self.simulate(); ui.close(); }
                    });
                    ui.menu_button("Help", |ui| {
                        if ui.button("Shortcuts").clicked() { self.show_help = true; ui.close(); }
                        if ui.button("About").clicked() { self.show_about = true; ui.close(); }
                    });

                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        // HIL Live button and CPU load indicator
                        if let Some(ref result) = self.hil_compile_result {
                            let load_color = if result.cpu_load_pct > 80.0 {
                                Color32::from_rgb(255, 80, 80)
                            } else if result.cpu_load_pct > 50.0 {
                                Color32::from_rgb(255, 200, 80)
                            } else {
                                Color32::from_rgb(80, 200, 80)
                            };
                            ui.label(egui::RichText::new(format!("HIL: {:.1} µs / {:.0} µs ({:.0}%)", 
                                result.exec_us, result.exec_us * 100.0 / result.cpu_load_pct.max(0.01), result.cpu_load_pct))
                                .color(load_color).monospace());
                            ui.separator();
                            if ui.add(egui::Button::new("HIL Live").fill(ACCENT)).clicked() {
                                self.show_hil_window = true;
                            }
                            ui.separator();
                        } else {
                            if ui.add(egui::Button::new("Cargar en HIL").fill(Color32::from_rgb(80, 160, 255))).clicked() {
                                self.hil_compile_and_load();
                            }
                            ui.separator();
                        }
                        ui.label(egui::RichText::new(format!("Zoom {:.0}%", self.zoom * 100.0)).color(TEXT_MUTED));
                        ui.separator();
                        ui.label(egui::RichText::new(&self.status).color(TEXT_PRIMARY));
                    });
                });
            });

        // Left library sidebar as a window (alto completo: el lienzo no reserva plot).
        if self.show_library {
            Window::new("Library")
                .id(Id::unique("library"))
                .fixed_pos(Pos2::new(0.0, TOPBAR_HEIGHT))
                .fixed_size(Vec2::new(SIDEBAR_WIDTH, screen_rect.height() - TOPBAR_HEIGHT))
                .title_bar(true)
                .resizable(true)
                .collapsible(false)
                .frame(panel_frame())
                .show(&ctx, |ui| {
                    self.library_ui(ui);
                });
        }

        // Ventanas flotantes de Scope (estilo Simulink), una por bloque Scope.
        let scope_ids: Vec<Uuid> = self.open_scopes.iter().copied().collect();
        for (i, id) in scope_ids.iter().enumerate() {
            let Some(block) = self.model.block(*id) else {
                self.open_scopes.remove(id);
                continue;
            };
            let title = block.name.clone();
            let mut is_open = true;
            Window::new(title)
                .id(Id::unique(("scope_window", id)))
                .default_pos(Pos2::new(330.0 + i as f32 * 26.0, 70.0 + i as f32 * 26.0))
                .default_size(Vec2::new(SCOPE_WINDOW_WIDTH, SCOPE_WINDOW_HEIGHT))
                .resizable(true)
                .collapsible(true)
                .open(&mut is_open)
                .frame(panel_frame())
                .show(&ctx, |ui| {
                    if self.sim_result.is_none() {
                        ui.label(egui::RichText::new("Run the simulation (F5) to display signals.").italics().color(TEXT_MUTED));
                    } else {
                        self.plot_ui(ui, Some(*id));
                    }
                });
            if !is_open {
                self.open_scopes.remove(id);
            }
        }

        // Right inspector panel for selected block
        if let Selection::Block(id) = self.selection {
            Window::new("Inspector")
                .id(Id::unique("inspector"))
                .fixed_pos(Pos2::new(screen_rect.width() - INSPECTOR_WIDTH, TOPBAR_HEIGHT))
                .fixed_size(Vec2::new(INSPECTOR_WIDTH, screen_rect.height() - TOPBAR_HEIGHT))
                .title_bar(true)
                .resizable(true)
                .collapsible(false)
                .frame(panel_frame())
                .show(&ctx, |ui| {
                    self.inspector_ui(ui, id);
                });
        }
        if let Selection::Connection(id) = self.selection {
            let cid = id;
            Window::new("Connection")
                .id(Id::unique("conn_inspector"))
                .fixed_pos(Pos2::new(screen_rect.width() - INSPECTOR_WIDTH, TOPBAR_HEIGHT))
                .fixed_size(Vec2::new(INSPECTOR_WIDTH, 200.0))
                .title_bar(true)
                .resizable(false)
                .collapsible(false)
                .frame(panel_frame())
                .show(&ctx, |ui| {
                    ui.label(egui::RichText::new("LABEL").small().strong().color(TEXT_MUTED));
                    if let Some(c) = self.model.connection_mut(cid) {
                        let mut buf = c.label.clone().unwrap_or_default();
                        if ui.add(egui::TextEdit::singleline(&mut buf).desired_width(f32::INFINITY)).changed() {
                            c.label = if buf.trim().is_empty() { None } else { Some(buf.clone()) };
                            self.modified = true;
                        }
                        ui.add_space(6.0);
                        if ui.button("Reset route").clicked() {
                            c.waypoints.clear();
                            self.modified = true;
                        }
                    }
                });
        }

        // HIL Live window
        if self.show_hil_window {
            self.hil_window(&ctx);
        }

        // Floating label editor for a connection.
        if let Some(cid) = self.editing_connection {
            // compute midpoint screen pos from origin? Need origin. We'll use canvas origin approximated? We don't have origin here.
            // Use a simple centered window instead.
            let mut open = true;
            Window::new("Edit label")
                .id(Id::unique("conn_label_edit"))
                .fixed_pos(Pos2::new(screen_rect.width() * 0.5 - 120.0, screen_rect.height() * 0.5 - 40.0))
                .fixed_size(Vec2::new(240.0, 60.0))
                .title_bar(false)
                .resizable(false)
                .collapsible(false)
                .open(&mut open)
                .show(&ctx, |ui| {
                    let resp = ui.add(egui::TextEdit::singleline(&mut self.conn_label_buf).desired_width(f32::INFINITY));
                    if resp.lost_focus() || ui.input(|i| i.key_pressed(Key::Enter)) {
                        if let Some(c) = self.model.connection_mut(cid) {
                            let buf = self.conn_label_buf.trim().to_string();
                            c.label = if buf.is_empty() { None } else { Some(buf) };
                            self.modified = true;
                        }
                        self.editing_connection = None;
                    }
                    if ui.input(|i| i.key_pressed(Key::Escape)) {
                        self.editing_connection = None;
                    }
                });
            if !open { self.editing_connection = None; }
        }

        // Central canvas - use CentralPanel with LTspice background
        egui::CentralPanel::default()
            .frame(egui::Frame::NONE.fill(CANVAS_BG).inner_margin(0.0))
            .show(ui, |ui| {
                self.canvas_ui(ui);
            });

        // Modal dialogs
        if self.show_help { self.help_dialog(&ctx); }
        if self.show_about { self.about_dialog(&ctx); }

        // Repaint is requested automatically by egui when state changes
        // or explicitly by poll_sim when async simulation events arrive
    }
}

// ============================================================ DRAWING FUNCTIONS

fn draw_block(painter: &Painter, rect: Rect, block: &Block, selected: bool, zoom: f32, hover_pos: Option<Pos2>) {
    // Dimensiones mínimas.
    let has_port_labels = block.ports.iter().any(|p| !p.name.trim().is_empty());
    let min_w = if has_port_labels { 110.0 } else { 92.0 };
    let n_in = block.ports.iter().filter(|p| p.dir == PortDir::Input).count();
    let n_out = block.ports.iter().filter(|p| p.dir == PortDir::Output).count();
    let min_h = (n_in.max(n_out) as f32) * 18.0 + 28.0;
    let mut rect = rect;
    if rect.width() < min_w {
        let c = rect.center();
        rect = Rect::from_center_size(c, Vec2::new(min_w, rect.height()));
    }
    if rect.height() < min_h {
        let c = rect.center();
        rect = Rect::from_center_size(c, Vec2::new(rect.width(), min_h));
    }
    let radius = (BLOCK_BORDER_RADIUS * zoom).clamp(2.0, 12.0);
    let border_width = ((if selected { BLOCK_SELECTED_BORDER_WIDTH } else { BLOCK_BORDER_WIDTH }) * zoom).max(1.0);
    let border_color = if selected { BLOCK_SELECTED_BORDER } else { BLOCK_BORDER };
    let accent = block.block_type.category().accent();
    let is_triangle = block.block_type.is_triangle_shape();

    // Sombra sutil: capas translúcidas (evita blur real por bloque).
    if is_triangle {
        let shadow_pts = vec![
            Pos2::new(rect.left() + 3.0, rect.top() + 4.0),
            Pos2::new(rect.left() + 3.0, rect.bottom() + 4.0),
            Pos2::new(rect.right() + 3.0, rect.center().y + 4.0),
        ];
        painter.add(Shape::convex_polygon(shadow_pts, BLOCK_SHADOW, Stroke::new(0.0, Color32::TRANSPARENT)));
    } else {
        let shadow_offset = (2.0 * zoom).clamp(1.0, 4.0);
        for (i, alpha) in [0.45_f32, 0.28, 0.16].iter().enumerate() {
            let grow = (i as f32 + 1.0) * 1.1 * zoom;
            let sr = rect.translate(Vec2::new(0.0, shadow_offset)).expand(grow);
            painter.rect_filled(sr, radius + grow, BLOCK_SHADOW.gamma_multiply(*alpha));
        }
    }

    if is_triangle {
        // Bloques con forma triangular (Gain): cuerpo en vez de tarjeta.
        let pts = vec![
            Pos2::new(rect.left(), rect.top()),
            Pos2::new(rect.left(), rect.bottom()),
            Pos2::new(rect.right(), rect.center().y),
        ];
        painter.add(Shape::convex_polygon(
            pts,
            BLOCK_BG,
            Stroke::new(border_width, border_color),
        ));
    } else {
        painter.rect_filled(rect, radius, BLOCK_BG);

        // Encabezado: tinte de la categoría + línea de acento superior.
        let header_h = (BLOCK_HEADER_HEIGHT * zoom).clamp(6.0, rect.height() * 0.4);
        let header = Rect::from_min_size(rect.min, Vec2::new(rect.width(), header_h));
        let header_corner = egui::CornerRadius { nw: 6, ne: 6, sw: 0, se: 0 };
        let clip_painter = painter.with_clip_rect(rect);
        clip_painter.rect_filled(header, header_corner, BLOCK_HEADER_BG);
        clip_painter.rect_filled(header, header_corner, accent.gamma_multiply(0.35));
        clip_painter.rect_filled(
            Rect::from_min_max(
                Pos2::new(rect.min.x + 6.0, rect.min.y),
                Pos2::new(rect.max.x - 6.0, rect.min.y + (1.5 * zoom).max(1.0)),
            ),
            header_corner,
            accent,
        );

        painter.rect_stroke(rect, radius, Stroke::new(border_width, border_color), StrokeKind::Middle);
    }

    draw_port_labels(painter, rect, block, zoom);

    let header_h = if is_triangle { 0.0 } else { (BLOCK_HEADER_HEIGHT * zoom).clamp(6.0, rect.height() * 0.4) };
    let left_pad = if n_in > 0 { 28.0 } else { 0.0 };
    let right_pad = if n_out > 0 { 24.0 } else { 0.0 };
    let icon_rect = Rect::from_min_max(
        Pos2::new(rect.left() + left_pad, rect.top() + header_h),
        Pos2::new(rect.right() - right_pad, rect.bottom()),
    );
    let clip_painter = painter.with_clip_rect(icon_rect);
    draw_icon(&clip_painter, icon_rect, block.block_type.icon_kind(), zoom);

    let name_pos = Pos2::new(rect.center().x, rect.bottom() + BLOCK_NAME_OFFSET * zoom);
    painter.text(
        name_pos,
        Align2::CENTER_TOP,
        &block.name,
        FontId::proportional(BLOCK_NAME_FONT_SIZE * zoom),
        BLOCK_NAME_COLOR,
    );

    if selected {
        let hs = RESIZE_HANDLE_SIZE * zoom;
        let handles = [
            Pos2::new(rect.left(), rect.top()),
            Pos2::new(rect.right(), rect.top()),
            Pos2::new(rect.left(), rect.bottom()),
            Pos2::new(rect.right(), rect.bottom()),
        ];
        for h in handles {
            let hr = Rect::from_center_size(h, Vec2::splat(hs));
            painter.rect_filled(hr, (hs * 0.3).max(1.0), RESIZE_HANDLE_COLOR);
            painter.rect_stroke(hr, (hs * 0.3).max(1.0), Stroke::new((1.0 * zoom).max(1.0), BLOCK_BG), StrokeKind::Middle);
        }
    }

    draw_port_markers(painter, rect, block, zoom, hover_pos);
}

fn draw_port_markers(painter: &Painter, rect: Rect, block: &Block, zoom: f32, hover_pos: Option<Pos2>) {
    let n_in = block.ports.iter().filter(|p| p.dir == PortDir::Input).count().max(1);
    let n_out = block.ports.iter().filter(|p| p.dir == PortDir::Output).count().max(1);
    let spacing = PORT_SPACING * zoom;
    let center_y = rect.center().y;
    let start_y = center_y - (n_in.max(n_out) as f32 - 1.0) * spacing * 0.5;

    let marker_size = (PORT_SIGNAL_SIZE * zoom).max(6.0);
    let stroke_w = (ICON_STROKE_WIDTH * zoom).max(1.0);

    for (i, port) in block.ports.iter().filter(|p| p.dir == PortDir::Input).enumerate() {
        let y = start_y + i as f32 * spacing;
        let pos = Pos2::new(rect.left(), y);
        if port.port_type == PortType::Signal {
            let hover_scale = if hover_pos.map(|hp| hp.distance(pos) < 11.0).unwrap_or(false) { 1.3 } else { 1.0 };
            let s = marker_size * 0.5 * hover_scale;
            painter.add(Shape::convex_polygon(
                vec![
                    Pos2::new(pos.x - s, pos.y - s),
                    Pos2::new(pos.x, pos.y),
                    Pos2::new(pos.x - s, pos.y + s),
                ],
                PORT_SIGNAL_COLOR,
                Stroke::new(stroke_w, PORT_SIGNAL_COLOR),
            ));
        } else {
            let half = (PORT_POWER_SIZE * zoom * 0.5).max(2.0);
            let pr = Rect::from_min_size(Pos2::new(pos.x - half, pos.y - half), Vec2::splat(half * 2.0));
            painter.rect_filled(pr, (half * 0.4).max(1.0), PORT_POWER_COLOR);
            painter.rect_stroke(pr, (half * 0.4).max(1.0), Stroke::new(stroke_w, BLOCK_BG), StrokeKind::Middle);
        }
    }

    for (i, port) in block.ports.iter().filter(|p| p.dir == PortDir::Output).enumerate() {
        let y = start_y + i as f32 * spacing;
        let pos = Pos2::new(rect.right(), y);
        if port.port_type == PortType::Signal {
            let hover_scale = if hover_pos.map(|hp| hp.distance(pos) < 11.0).unwrap_or(false) { 1.3 } else { 1.0 };
            let s = marker_size * 0.5 * hover_scale;
            painter.add(Shape::convex_polygon(
                vec![
                    Pos2::new(pos.x, pos.y - s),
                    Pos2::new(pos.x + s, pos.y),
                    Pos2::new(pos.x, pos.y + s),
                ],
                PORT_SIGNAL_COLOR,
                Stroke::new(stroke_w, PORT_SIGNAL_COLOR),
            ));
        } else {
            let half = (PORT_POWER_SIZE * zoom * 0.5).max(2.0);
            let pr = Rect::from_min_size(Pos2::new(pos.x - half, pos.y - half), Vec2::splat(half * 2.0));
            painter.rect_filled(pr, (half * 0.4).max(1.0), PORT_POWER_COLOR);
            painter.rect_stroke(pr, (half * 0.4).max(1.0), Stroke::new(stroke_w, BLOCK_BG), StrokeKind::Middle);
        }
    }
}

fn draw_port_labels(painter: &Painter, rect: Rect, block: &Block, zoom: f32) {
    if zoom < 0.55 { return; }
    let n_in = block.ports.iter().filter(|p| p.dir == PortDir::Input).count().max(1);
    let n_out = block.ports.iter().filter(|p| p.dir == PortDir::Output).count().max(1);
    let spacing = PORT_SPACING * zoom;
    let center_y = rect.center().y;
    let start_y = center_y - (n_in.max(n_out) as f32 - 1.0) * spacing * 0.5;
    let font_size = (PORT_LABEL_FONT_SIZE * zoom).max(7.0);
    let label_margin = 22.0 * zoom;

    let marker_w = (PORT_SIGNAL_SIZE * zoom).max(6.0);
    let label_x_in = rect.left() + label_margin + marker_w;
    for (i, port) in block.ports.iter().filter(|p| p.dir == PortDir::Input).enumerate() {
        let y = start_y + i as f32 * spacing;
        painter.text(
            Pos2::new(label_x_in, y),
            Align2::LEFT_CENTER,
            &port.name,
            FontId::proportional(font_size),
            PORT_LABEL_COLOR,
        );
    }

    let label_x_out = rect.right() - label_margin - marker_w;
    for (i, port) in block.ports.iter().filter(|p| p.dir == PortDir::Output).enumerate() {
        let y = start_y + i as f32 * spacing;
        painter.text(
            Pos2::new(label_x_out, y),
            Align2::RIGHT_CENTER,
            &port.name,
            FontId::proportional(font_size),
            PORT_LABEL_COLOR,
        );
    }
}

fn draw_icon(painter: &Painter, rect: Rect, kind: IconKind, zoom: f32) {
    let stroke = Stroke::new((ICON_STROKE_WIDTH * zoom).max(1.0), ICON_COLOR);
    let c = rect.center();
    let s = (rect.width().min(rect.height()) * 0.72).max(10.0 * zoom);

    match kind {
        IconKind::DCMachine => {
            let r = s * 0.36;
            painter.circle_stroke(c, r, stroke);
            painter.text(c, Align2::CENTER_CENTER, "M/G", FontId::proportional((s * 0.5).max(8.0 * zoom)), ICON_COLOR);
            let brush_w = (s * 0.18).max(2.0 * zoom);
            let brush_h = (s * 0.35).max(4.0 * zoom);
            painter.rect_filled(
                Rect::from_min_size(Pos2::new(c.x - r - brush_w - 1.0 * zoom, c.y - brush_h * 0.5), Vec2::new(brush_w, brush_h)),
                0.0, ICON_COLOR);
            painter.rect_filled(
                Rect::from_min_size(Pos2::new(c.x + r + 1.0 * zoom, c.y - brush_h * 0.5), Vec2::new(brush_w, brush_h)),
                0.0, ICON_COLOR);
            painter.line_segment(
                [Pos2::new(c.x - r, c.y - r), Pos2::new(c.x - r - 6.0 * zoom, c.y - r)],
                stroke);
            painter.line_segment(
                [Pos2::new(c.x - r, c.y + r), Pos2::new(c.x - r - 6.0 * zoom, c.y + r)],
                stroke);
        }
        IconKind::ACMachine => {
            let r_ext = s * 0.42;
            let r_int = s * 0.28;
            painter.circle_stroke(c, r_ext, stroke);
            painter.circle_stroke(c, r_int, stroke);
            let sine_pts: Vec<Pos2> = (0..=16).map(|i| {
                let t = i as f32 / 16.0;
                let a = t * std::f32::consts::TAU;
                let x = c.x + (t - 0.5) * (r_int * 1.1);
                let y = c.y - (r_int * 0.35) * a.sin();
                Pos2::new(x, y)
            }).collect();
            for w in sine_pts.windows(2) {
                painter.line_segment([w[0], w[1]], stroke);
            }
            let shaft_len = s * 0.4;
            painter.line_segment(
                [Pos2::new(c.x + r_ext, c.y - 1.5 * zoom), Pos2::new(c.x + r_ext + shaft_len, c.y - 1.5 * zoom)],
                Stroke::new((2.0 * zoom).max(1.0), ICON_COLOR));
            painter.line_segment(
                [Pos2::new(c.x + r_ext, c.y + 1.5 * zoom), Pos2::new(c.x + r_ext + shaft_len, c.y + 1.5 * zoom)],
                Stroke::new((2.0 * zoom).max(1.0), ICON_COLOR));
        }
        IconKind::Transformer => {
            let coil_h = s * 0.85;
            let n_turns = 3;
            let r_arc = coil_h / (n_turns as f32 * 2.0);

            // Primary (left, side == 0): arcs opening LEFT toward core
            let cx_primary = c.x - 4.0 * zoom;
            for i in 0..n_turns {
                let y = c.y - coil_h * 0.5 + (i as f32 + 0.5) * (coil_h / n_turns as f32);
                let steps = 8;
                for j in 0..steps {
                    let a0 = -std::f32::consts::FRAC_PI_2 + j as f32 * std::f32::consts::PI / steps as f32;
                    let a1 = -std::f32::consts::FRAC_PI_2 + (j + 1) as f32 * std::f32::consts::PI / steps as f32;
                    let p0 = Pos2::new(cx_primary - r_arc * a0.cos(), y + r_arc * a0.sin());
                    let p1 = Pos2::new(cx_primary - r_arc * a1.cos(), y + r_arc * a1.sin());
                    painter.line_segment([p0, p1], stroke);
                }
            }

            // Secondary (right, side == 1): arcs opening RIGHT toward core
            let cx_secondary = c.x + 4.0 * zoom;
            for i in 0..n_turns {
                let y = c.y - coil_h * 0.5 + (i as f32 + 0.5) * (coil_h / n_turns as f32);
                let steps = 8;
                for j in 0..steps {
                    let a0 = -std::f32::consts::FRAC_PI_2 + j as f32 * std::f32::consts::PI / steps as f32;
                    let a1 = -std::f32::consts::FRAC_PI_2 + (j + 1) as f32 * std::f32::consts::PI / steps as f32;
                    let p0 = Pos2::new(cx_secondary + r_arc * a0.cos(), y + r_arc * a0.sin());
                    let p1 = Pos2::new(cx_secondary + r_arc * a1.cos(), y + r_arc * a1.sin());
                    painter.line_segment([p0, p1], stroke);
                }
            }

            // Core lines at c.x - 2.0 * zoom and c.x + 2.0 * zoom
            painter.line_segment(
                [Pos2::new(c.x - 2.0 * zoom, c.y - coil_h * 0.5 - 2.0 * zoom), Pos2::new(c.x - 2.0 * zoom, c.y + coil_h * 0.5 + 2.0 * zoom)],
                Stroke::new((2.0 * zoom).max(1.5), ICON_COLOR));
            painter.line_segment(
                [Pos2::new(c.x + 2.0 * zoom, c.y - coil_h * 0.5 - 2.0 * zoom), Pos2::new(c.x + 2.0 * zoom, c.y + coil_h * 0.5 + 2.0 * zoom)],
                Stroke::new((2.0 * zoom).max(1.5), ICON_COLOR));
        }
        IconKind::Converter => {
            painter.rect_stroke(rect, 0.0, stroke, StrokeKind::Middle);
            painter.line_segment([rect.left_top(), rect.right_bottom()], stroke);
            let c1 = Pos2::new(rect.center().x - s * 0.25, rect.center().y - s * 0.25);
            let c2 = Pos2::new(rect.center().x + s * 0.25, rect.center().y + s * 0.25);
            painter.text(c1, Align2::CENTER_CENTER, "=", FontId::proportional((s * 0.4).max(8.0 * zoom)), ICON_COLOR);
            painter.text(c2, Align2::CENTER_CENTER, "~", FontId::proportional((s * 0.4).max(8.0 * zoom)), ICON_COLOR);
        }
        IconKind::Inverter => {
            painter.rect_stroke(rect, 0.0, stroke, StrokeKind::Middle);
            painter.line_segment([rect.left_top(), rect.right_bottom()], stroke);
            let c1 = Pos2::new(rect.center().x - s * 0.25, rect.center().y - s * 0.25);
            let c2 = Pos2::new(rect.center().x + s * 0.25, rect.center().y + s * 0.25);
            painter.text(c1, Align2::CENTER_CENTER, "DC", FontId::proportional((s * 0.28).max(6.0 * zoom)), ICON_COLOR);
            painter.text(c2, Align2::CENTER_CENTER, "AC", FontId::proportional((s * 0.28).max(6.0 * zoom)), ICON_COLOR);
        }
        IconKind::Integrator => {
            painter.text(c, Align2::CENTER_CENTER, "1/s", FontId::proportional((s * 0.5).max(10.0 * zoom)), ICON_COLOR);
        }
        IconKind::Sum => {
            painter.circle_stroke(c, s * 0.45, stroke);
            painter.text(c, Align2::CENTER_CENTER, "∑", FontId::proportional((s * 0.7).max(14.0 * zoom)), ICON_COLOR);
        }
        IconKind::Step => {
            let w = s * 1.2;
            let h = s * 0.7;
            let x0 = c.x - w * 0.5;
            let y0 = c.y + h * 0.5;
            painter.line_segment([Pos2::new(x0, y0), Pos2::new(c.x, y0)], stroke);
            painter.line_segment([Pos2::new(c.x, y0), Pos2::new(c.x, y0 - h)], stroke);
            painter.line_segment([Pos2::new(c.x, y0 - h), Pos2::new(x0 + w, y0 - h)], stroke);
        }
        IconKind::Scope => {
            painter.rect_stroke(rect, (2.0 * zoom).max(1.0), stroke, StrokeKind::Middle);
            let steps = 16;
            let mut pts = Vec::new();
            for i in 0..=steps {
                let x = rect.left() + 4.0 * zoom + i as f32 / steps as f32 * (rect.width() - 8.0 * zoom);
                let y = rect.center().y + (i as f32 * 0.5).sin() * (rect.height() * 0.3);
                pts.push(Pos2::new(x, y));
            }
            for w in pts.windows(2) {
                painter.line_segment([w[0], w[1]], stroke);
            }
        }
        IconKind::Gain => {
            painter.text(c, Align2::CENTER_CENTER, "K", FontId::proportional((s * 0.5).max(10.0 * zoom)), ICON_COLOR);
        }
        IconKind::Constant => {
            painter.text(c, Align2::CENTER_CENTER, "1", FontId::proportional((s * 0.6).max(10.0 * zoom)), ICON_COLOR);
        }
        IconKind::Sine => {
            let mut pts = Vec::new();
            for i in 0..=16 {
                let t = i as f32 / 16.0;
                let x = rect.left() + t * rect.width();
                let y = c.y - (rect.height() * 0.3) * (t * std::f32::consts::TAU).sin();
                pts.push(Pos2::new(x, y));
            }
            for w in pts.windows(2) { painter.line_segment([w[0], w[1]], stroke); }
        }
        IconKind::Ramp => {
            painter.line_segment([Pos2::new(rect.left() + 2.0*zoom, rect.bottom() - 2.0*zoom), Pos2::new(rect.right() - 2.0*zoom, rect.top() + 2.0*zoom)], stroke);
        }
        IconKind::Pulse => {
            let x0 = rect.left() + 2.0*zoom;
            let x1 = rect.center().x;
            let x2 = rect.right() - 2.0*zoom;
            let ylo = rect.bottom() - 3.0*zoom;
            let yhi = rect.top() + 3.0*zoom;
            painter.line_segment([Pos2::new(x0, ylo), Pos2::new(x1, ylo)], stroke);
            painter.line_segment([Pos2::new(x1, ylo), Pos2::new(x1, yhi)], stroke);
            painter.line_segment([Pos2::new(x1, yhi), Pos2::new(x2, yhi)], stroke);
        }
        IconKind::ThreePhaseSource => {
            for k in 0..3 {
                let mut pts = Vec::new();
                for i in 0..=12 {
                    let t = i as f32 / 12.0;
                    let x = rect.left() + t * rect.width();
                    let phase = k as f32 * 2.0 * std::f32::consts::PI / 3.0;
                    let y = c.y - (rect.height() * 0.25) * (t * std::f32::consts::TAU + phase).sin();
                    pts.push(Pos2::new(x, y));
                }
                for w in pts.windows(2) { painter.line_segment([w[0], w[1]], stroke); }
            }
        }
        IconKind::Product => {
            painter.text(c, Align2::CENTER_CENTER, "×", FontId::proportional((s * 0.6).max(10.0 * zoom)), ICON_COLOR);
        }
        IconKind::Generic => {
            painter.rect_stroke(rect.shrink(2.0 * zoom), 0.0, stroke, StrokeKind::Middle);
        }
    }
}

fn draw_arrow_head(painter: &Painter, from: Pos2, to: Pos2, zoom: f32) {
    let dir = (to - from).normalized();
    let perp = Vec2::new(-dir.y, dir.x);
    let size = WIRE_ARROW_SIZE * zoom;
    let base = to - dir * size;
    let left = base + perp * (size * 0.6);
    let right = base - perp * (size * 0.6);
    painter.add(Shape::convex_polygon(vec![to, left, right], WIRE_COLOR, Stroke::new(0.0, Color32::TRANSPARENT)));
}

fn draw_open_arrow(painter: &Painter, from: Pos2, to: Pos2, zoom: f32) {
    let dir = (to - from).normalized();
    let perp = Vec2::new(-dir.y, dir.x);
    let size = WIRE_ARROW_SIZE * zoom;
    let base = to - dir * size;
    let left = base + perp * (size * 0.6);
    let right = base - perp * (size * 0.6);
    let wire_w = (WIRE_WIDTH * zoom).max(1.0);
    painter.line_segment([to, left], Stroke::new(wire_w, DISCONNECTED_PORT_COLOR));
    painter.line_segment([to, right], Stroke::new(wire_w, DISCONNECTED_PORT_COLOR));
}

fn orthogonal_route(p0: Pos2, p1: Pos2, r0: Rect, r1: Rect, blocks: &[Block], from_id: Uuid, to_id: Uuid) -> Vec<Pos2> {
    // Línea recta horizontal si Y casi igual y sin obstáculos.
    if (p0.y - p1.y).abs() <= 3.0 {
        let mut blocked = false;
        for blk in blocks {
            if blk.id == from_id || blk.id == to_id { continue; }
            if segment_intersects_rect(p0, p1, blk.rect().expand(4.0)) {
                blocked = true;
                break;
            }
        }
        if !blocked {
            return vec![p0, p1];
        }
    }
    let stub = 32.0;
    let base = if p1.x - p0.x >= 2.0 * stub {
        let mx = (p0.x + p1.x) * 0.5;
        vec![p0, Pos2::new(mx, p0.y), Pos2::new(mx, p1.y), p1]
    } else {
        let lane = if p1.y <= p0.y {
            r0.top().min(r1.top()) - 30.0
        } else {
            r0.bottom().max(r1.bottom()) + 30.0
        };
        vec![
            p0,
            Pos2::new(p0.x + stub, p0.y),
            Pos2::new(p0.x + stub, lane),
            Pos2::new(p1.x - stub, lane),
            Pos2::new(p1.x - stub, p1.y),
            p1,
        ]
    };

    // Evitar bloques intermedios: desviar la ruta alrededor del rect expandido 14px.
    let mut out: Vec<Pos2> = Vec::new();
    out.push(base[0]);
    for w in base.windows(2) {
        let a = w[0];
        let b = w[1];
        let mut seg_pts = vec![a, b];
        // Check intermediate blocks intersecting segment.
        let mut detour_done = false;
        for blk in blocks {
            if blk.id == from_id || blk.id == to_id { continue; }
            let r = blk.rect().expand(14.0);
            // segment intersection with expanded rect
            let seg_intersects = segment_intersects_rect(a, b, r);
            if !seg_intersects { continue; }
            // horizontal segment
            if (a.y - b.y).abs() < 1e-3 {
                let (x0, x1) = if a.x <= b.x { (a.x, b.x) } else { (b.x, a.x) };
                let bx0 = r.min.x.max(x0);
                let bx1 = r.max.x.min(x1);
                if bx0 >= bx1 { continue; }
                let cy = (r.min.y + r.max.y) * 0.5;
                let detour_y = if a.y < cy { r.min.y } else { r.max.y };
                // build detour
                seg_pts = vec![
                    a,
                    Pos2::new(bx0, a.y),
                    Pos2::new(bx0, detour_y),
                    Pos2::new(bx1, detour_y),
                    Pos2::new(bx1, a.y),
                    b,
                ];
                detour_done = true;
                break;
            } else if (a.x - b.x).abs() < 1e-3 {
                let (y0, y1) = if a.y <= b.y { (a.y, b.y) } else { (b.y, a.y) };
                let by0 = r.min.y.max(y0);
                let by1 = r.max.y.min(y1);
                if by0 >= by1 { continue; }
                let cx = (r.min.x + r.max.x) * 0.5;
                let detour_x = if a.x < cx { r.min.x } else { r.max.x };
                seg_pts = vec![
                    a,
                    Pos2::new(a.x, by0),
                    Pos2::new(detour_x, by0),
                    Pos2::new(detour_x, by1),
                    Pos2::new(a.x, by1),
                    b,
                ];
                detour_done = true;
                break;
            }
        }
        // append seg_pts excluding first to avoid dup
        if out.is_empty() { out.extend(seg_pts); }
        else {
            // remove last if same as seg_pts[0]
            if let Some(last) = out.last() {
                if last.distance(seg_pts[0]) < 1e-3 { out.pop(); }
            }
            out.extend(seg_pts);
        }
        let _ = detour_done;
    }
    // remove consecutive duplicates
    let mut cleaned: Vec<Pos2> = Vec::new();
    for p in out {
        if cleaned.last().map(|l| (*l-p).length() < 1e-3).unwrap_or(false) { continue; }
        cleaned.push(p);
    }
    // Garantizar extremos exactos.
    if cleaned.is_empty() {
        cleaned.push(p0);
    }
    if cleaned.first().map(|p| p.distance(p0) > 1e-3).unwrap_or(true) {
        cleaned.insert(0, p0);
    }
    if cleaned.last().map(|p| p.distance(p1) > 1e-3).unwrap_or(true) {
        cleaned.push(p1);
    }
    let mut final_pts: Vec<Pos2> = Vec::new();
    for p in cleaned {
        if final_pts.last().map(|l| (*l-p).length() < 1e-3).unwrap_or(false) { continue; }
        final_pts.push(p);
    }
    final_pts
}

fn segment_intersects_rect(a: Pos2, b: Pos2, r: Rect) -> bool {
    // Liang-Barsky
    let dx = b.x - a.x;
    let dy = b.y - a.y;
    let mut t0 = 0.0f32;
    let mut t1 = 1.0f32;
    let edges = [( -dx, a.x - r.min.x), (dx, r.max.x - a.x), (-dy, a.y - r.min.y), (dy, r.max.y - a.y)];
    for (p, q) in edges {
        if p.abs() < 1e-9 {
            if q < 0.0 { return false; }
        } else {
            let t = q / p;
            if p < 0.0 {
                if t > t1 { return false; }
                t0 = t0.max(t);
            } else {
                if t < t0 { return false; }
                t1 = t1.min(t);
            }
        }
    }
    t0 <= t1 && t1 >= 0.0 && t0 <= 1.0
}

fn dist_to_segment(p: Pos2, a: Pos2, b: Pos2) -> f32 {
    let ab = b - a;
    let l2 = ab.length_sq();
    if l2 < 1e-6 {
        return p.distance(a);
    }
    let t = ((p - a).dot(ab) / l2).clamp(0.0, 1.0);
    p.distance(a + ab * t)
}

fn parse_result(txt: &str) -> Result<SimResult, String> {
    let v: serde_json::Value = serde_json::from_str(txt).map_err(|e| e.to_string())?;
    if let Some(err) = v.get("error").and_then(|e| e.as_str()) {
        return Err(format!("Core error: {err}"));
    }
    let t: Vec<f64> = v["t"]
        .as_array()
        .map(|a| a.iter().filter_map(|x| x.as_f64()).collect())
        .unwrap_or_default();
    let mut series = vec![];
    if let Some(map) = v["series"].as_object() {
        for (k, arr) in map {
            let y: Vec<f64> = arr
                .as_array()
                .map(|a| a.iter().filter_map(|x| x.as_f64()).collect())
                .unwrap_or_default();
            series.push((k.clone(), y));
        }
    }
    series.sort_by(|a, b| a.0.cmp(&b.0));
    Ok(SimResult { t, series })
}

// ============================================================ MAIN

/// Tema oscuro moderno: lienzo más oscuro que los paneles y estos más que
/// las tarjetas, con acento azul y bordes suaves.
fn apply_theme(ctx: &egui::Context) {
    let mut visuals = egui::Visuals::dark();
    visuals.panel_fill = PANEL_BG;
    visuals.window_fill = PANEL_BG;
    visuals.extreme_bg_color = CANVAS_BG; // fondo de plots y text edits
    visuals.faint_bg_color = CARD_BG;
    visuals.override_text_color = Some(TEXT_PRIMARY);
    visuals.hyperlink_color = ACCENT;
    visuals.window_corner_radius = egui::CornerRadius::same(10);
    visuals.menu_corner_radius = egui::CornerRadius::same(8);
    visuals.window_stroke = Stroke::new(1.0, BORDER_COLOR);
    visuals.window_shadow = egui::epaint::Shadow {
        offset: [0, 8],
        blur: 22,
        spread: 0,
        color: Color32::from_black_alpha(90),
    };
    visuals.popup_shadow = egui::epaint::Shadow {
        offset: [0, 4],
        blur: 14,
        spread: 0,
        color: Color32::from_black_alpha(80),
    };
    visuals.selection.bg_fill = ACCENT.gamma_multiply(0.35);
    visuals.selection.stroke = Stroke::new(1.0, ACCENT);

    let w = &mut visuals.widgets;
    w.noninteractive.bg_fill = PANEL_BG;
    w.noninteractive.bg_stroke = Stroke::new(1.0, BORDER_COLOR);
    w.noninteractive.corner_radius = egui::CornerRadius::same(6);

    w.inactive.bg_fill = CARD_BG;
    w.inactive.weak_bg_fill = CARD_BG;
    w.inactive.bg_stroke = Stroke::new(1.0, BORDER_COLOR);
    w.inactive.corner_radius = egui::CornerRadius::same(6);

    w.hovered.bg_fill = CARD_HOVER_BG;
    w.hovered.weak_bg_fill = CARD_HOVER_BG;
    w.hovered.bg_stroke = Stroke::new(1.0, ACCENT);
    w.hovered.corner_radius = egui::CornerRadius::same(6);

    w.active.bg_fill = ACCENT.gamma_multiply(0.55);
    w.active.weak_bg_fill = ACCENT.gamma_multiply(0.55);
    w.active.bg_stroke = Stroke::new(1.0, ACCENT);
    w.active.corner_radius = egui::CornerRadius::same(6);

    w.open.bg_fill = CARD_BG;
    w.open.weak_bg_fill = CARD_BG;
    w.open.corner_radius = egui::CornerRadius::same(6);

    ctx.set_visuals(visuals);
    ctx.all_styles_mut(|s| {
        s.spacing.item_spacing = Vec2::new(8.0, 6.0);
        s.spacing.button_padding = Vec2::new(10.0, 5.0);
        s.spacing.menu_margin = egui::Margin::same(6);
        s.spacing.indent = 16.0;
    });
}

fn main() -> eframe::Result<()> {
    struct Logger;
    impl log::Log for Logger {
        fn enabled(&self, _: &log::Metadata) -> bool { true }
        fn log(&self, record: &log::Record) { eprintln!("[{}] {}", record.level(), record.args()); }
        fn flush(&self) {}
    }
    static LOGGER: Logger = Logger;
    let _ = log::set_logger(&LOGGER);
    log::set_max_level(log::LevelFilter::Info);

    let opts = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([1400.0, 900.0])
            .with_title("crysi-gui — Simulink/Simscape Style Block Diagram Editor"),
        ..Default::default()
    };

    let args: Vec<String> = std::env::args().collect();
    let file_to_load = if args.len() > 1 {
        Some(PathBuf::from(&args[1]))
    } else {
        let p = PathBuf::from("modelo_mija_cd.json");
        if p.exists() { Some(p) } else { None }
    };

    eframe::run_native(
        "crysi-gui",
        opts,
        Box::new(move |cc| {
            apply_theme(&cc.egui_ctx);
            let mut app = App::default();
            if let Some(path) = file_to_load {
                if let Ok(txt) = std::fs::read_to_string(&path) {
                    if let Ok(m) = serde_json::from_str::<ModelGui>(&txt) {
                        app.model = m;
                        // Sincroniza N con dt para no graficar con un stride obsoleto.
                        app.model.set_dt(app.model.dt);
                        app.file_path = Some(path);
                        app.status = format!("Opened: {}", app.file_path.as_ref().unwrap().display());
                        app.fit_view();
                    }
                }
            }
            Ok(Box::new(app))
        }),
    )
}

// ============================================================ TESTS

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_orthogonal_route() {
        let p0 = Pos2::new(0.0, 0.0);
        let p1 = Pos2::new(100.0, 50.0);
        let r0 = Rect::from_min_size(Pos2::new(-20.0, -20.0), Vec2::new(40.0, 40.0));
        let r1 = Rect::from_min_size(Pos2::new(80.0, 30.0), Vec2::new(40.0, 40.0));
        let route = orthogonal_route(p0, p1, r0, r1, &[], Uuid::nil(), Uuid::nil());
        assert_eq!(route.len(), 4);
        assert_eq!(route[0], p0);
        assert_eq!(route[3], p1);
    }

    #[test]
    fn test_block_ports() {
        let bt = BlockType::DCMachine;
        let ports = bt.default_ports();
        assert_eq!(ports.len(), 6);
        let in_count = ports.iter().filter(|p| p.dir == PortDir::Input).count();
        let out_count = ports.iter().filter(|p| p.dir == PortDir::Output).count();
        assert_eq!(in_count, 5);
        assert_eq!(out_count, 1);
    }
}