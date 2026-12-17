//! Block implementations ported from C

use crate::{OpCode, clarke, inv_clarke, park, inv_park};
use std::f64::consts::PI;

/// Block trait - each block type implements this
pub trait BlockImpl {
    fn init(&mut self, sig: &mut [f64], t: f64, dt: f64);
    fn eval_estatico(&mut self, sig: &mut [f64], t: f64, dt: f64);
    fn deriv(&mut self, sig: &mut [f64], t: f64, dt: f64, x: &[f64], dx: &mut [f64]);
    fn out(&mut self, sig: &mut [f64], t: f64, dt: f64, x: &[f64]);
    fn update(&mut self, sig: &mut [f64], t: f64, dt: f64);
}

/// Bloque - main block structure
#[derive(Clone)]
pub struct Bloque {
    pub op: OpCode,
    pub n_in: usize,
    pub in_idx: Vec<i64>,
    pub n_out: usize,
    pub out_idx: Vec<i64>,
    pub n_param: usize,
    pub param: Vec<f64>,
    pub n_state: usize,
    pub state: Vec<f64>,
    pub n_ws: usize,
    pub ws: Vec<f64>,
    pub dt: f64,
    pub ts: f64,
    pub t_offset: f64,
    pub t_next_update: f64,
}

impl Bloque {
    pub fn new(
        op: OpCode,
        n_in: usize,
        in_idx: Vec<i64>,
        n_out: usize,
        out_idx: Vec<i64>,
        n_param: usize,
        param: Vec<f64>,
        n_state: usize,
        dt: f64,
        ts: f64,
        t_offset: f64,
    ) -> Self {
        let n_ws = if matches!(op, OpCode::HWSerial) { 16 } else { 0 };
        Self {
            op,
            n_in,
            in_idx,
            n_out,
            out_idx,
            n_param,
            param,
            n_state,
            state: vec![0.0; n_state],
            n_ws,
            ws: vec![0.0; n_ws],
            dt,
            ts,
            t_offset,
            t_next_update: t_offset,
        }
    }

    /// Returns true if this block has direct feedthrough (output depends directly on input in the same time step)
    /// Blocks WITH direct feedthrough: Gain, Sum, Product, Math, Switch, Comparators, etc.
    /// Blocks WITHOUT direct feedthrough: Integrator, SecondOrderIntegrator, UnitDelay, Memory, TransferFcn (proper), PID (stateful), etc.
    pub fn has_direct_feedthrough(&self) -> bool {
        match self.op {
            // Sources - no inputs, so no feedthrough concept
            OpCode::SrcConst | OpCode::SrcStep | OpCode::SrcRamp | OpCode::SrcSin | OpCode::SrcTrif
            | OpCode::SignalGenerator | OpCode::ChirpSignal | OpCode::RandomNumber | OpCode::UniformRandomNumber
            | OpCode::Clock | OpCode::DigitalClock | OpCode::CounterFreeRunning | OpCode::CounterLimited
            | OpCode::RepeatingSequence | OpCode::RepeatingSequenceInterpolated | OpCode::RepeatingSequenceStair
            | OpCode::Ground | OpCode::EnumeratedConstant | OpCode::WaveformGenerator | OpCode::FromFile
            | OpCode::FromWorkspace => false,

            // Continuous - no direct feedthrough (state-based)
            OpCode::Integrador | OpCode::SecondOrderIntegrator | OpCode::TF | OpCode::StateSpace
            | OpCode::DescriptorStateSpace | OpCode::ZeroPole | OpCode::TransportDelay
            | OpCode::VariableTimeDelay | OpCode::VariableTransportDelay | OpCode::Derivative
            | OpCode::FirstOrderHold => false,

            // Discrete - no direct feedthrough (state-based)
            OpCode::UnitDelay | OpCode::Delay | OpCode::TappedDelay | OpCode::ResettableDelay
            | OpCode::VariableIntegerDelay | OpCode::DiscreteTimeIntegrator | OpCode::DiscreteTransferFcn
            | OpCode::DiscreteFilter | OpCode::DiscreteFIRFilter | OpCode::DiscretePID
            | OpCode::DiscreteStateSpace | OpCode::DiscreteZeroPole | OpCode::Difference
            | OpCode::DiscreteDerivative | OpCode::Memory | OpCode::ZeroOrderHold | OpCode::FirstOrderHold
            | OpCode::TransferFcnFirstOrder | OpCode::TransferFcnLeadLag | OpCode::TransferFcnRealZero
            | OpCode::PropagationDelay => false,

            // Machines - state-based
            OpCode::MaqInduccion | OpCode::MaqSincrona | OpCode::MaqPmac | OpCode::MaqCC
            | OpCode::MaqDCPM | OpCode::EjeMecanico | OpCode::EjeFlexible | OpCode::Engranaje => false,

            // Power electronics - state-based (switching handled in Update)
            OpCode::PotBuck | OpCode::PotBoost | OpCode::PotBuckBoost | OpCode::PotRect3F
            | OpCode::PotInv3F | OpCode::PotInv1F | OpCode::Transformador => false,

            // Passive components - state-based
            OpCode::Resistencia | OpCode::Inductor | OpCode::Capacitor => false,

            // Control - some have feedthrough
            OpCode::PID => false,  // Has internal state (integral, deriv)

            // Direct feedthrough blocks (output = f(input) without internal state delay)
            OpCode::Gain | OpCode::Sum | OpCode::Multiplicador | OpCode::Divide | OpCode::Abs
            | OpCode::MathFunction | OpCode::TrigonometricFunction | OpCode::RoundingFunction | OpCode::Sqrt
            | OpCode::MinMax | OpCode::MinMaxRunning | OpCode::Polynomial | OpCode::DotProduct | OpCode::MatrixMultiply
            | OpCode::CrossProduct | OpCode::HermitianTranspose | OpCode::Transpose
            | OpCode::MatrixConcatenate | OpCode::VectorConcatenate | OpCode::MatrixSum
            | OpCode::Reshape | OpCode::Squeeze | OpCode::PermuteDimensions
            | OpCode::ProductOfElements | OpCode::WeightedSampleTimeMath => true,

            // Switching/logic - direct feedthrough
            OpCode::Switch | OpCode::MultiportSwitch | OpCode::Merge | OpCode::Selector
            | OpCode::Relacional | OpCode::Logico | OpCode::BitwiseOperator
            | OpCode::ExtractBits | OpCode::BitSet | OpCode::BitClear
            | OpCode::ShiftArithmetic | OpCode::CombinatorialLogic | OpCode::CompareToConstant
            | OpCode::CompareToZero | OpCode::DetectChange | OpCode::DetectIncrease | OpCode::DetectDecrease => true,

            // Signal routing - direct feedthrough
            OpCode::Mux | OpCode::Demux | OpCode::BusCreator | OpCode::BusSelector
            | OpCode::BusAssignment | OpCode::SignalConversion | OpCode::SignalSpecification
            | OpCode::IndexVector => true,

            // Clarke/Park transforms - direct feedthrough
            OpCode::Clarke | OpCode::InvClarke | OpCode::Park | OpCode::InvPark | OpCode::QD => true,

            // Protection relays - typically direct feedthrough (comparison)
            OpCode::Rele50 | OpCode::Rele51 | OpCode::Rele46 | OpCode::Rele27 | OpCode::Rele59
            | OpCode::Rele81 | OpCode::Rele24 | OpCode::Rele49 | OpCode::Rele86
            | OpCode::Disyuntor52 => true,

            // Measurements - direct feedthrough
            OpCode::MedidorPotencia => true,

            // Lookup tables - direct feedthrough
            OpCode::LUT1D | OpCode::LUT2D | OpCode::LUT3D
            | OpCode::DirectLookupTable | OpCode::InterpolationUsingPrelookup
            | OpCode::LookupTableDynamic | OpCode::Prelookup | OpCode::SineLookup => true,

            // Sinks - no output feedthrough
            OpCode::ToWorkspace | OpCode::ToFile | OpCode::Outport | OpCode::Terminator
            | OpCode::StopSimulation | OpCode::Record => false,

            // User-defined - assume feedthrough
            OpCode::MATLABFunction | OpCode::CFunction | OpCode::SFunction
            | OpCode::SimulinkFunction | OpCode::InterpretedMATLABFunction | OpCode::CCaller
            | OpCode::Level2SFunction => true,

            // Signal attributes - feedthrough
            OpCode::DataTypeConversion | OpCode::DataTypeConversionInherited
            | OpCode::DataTypeDuplicate | OpCode::DataTypePropagation
            | OpCode::DataTypeScalingStrip | OpCode::RateTransition => true,

            // Messages & Events - feedthrough
            OpCode::Send | OpCode::Receive | OpCode::Queue | OpCode::MessageTriggeredSubsystem
            | OpCode::EventBasedSubsystem => true,

            // PWM - no direct feedthrough (switching in Update)
            OpCode::PWM | OpCode::PWM1F | OpCode::PWMSPWM | OpCode::PWMSVPWM | OpCode::VariablePulseGenerator => false,

            // Goto/From - handled specially
            OpCode::Goto | OpCode::From | OpCode::GotoTagVisibility => false,

            // Matrix ops - feedthrough
            OpCode::IdentityMatrix => true,

            // Variants
            OpCode::VariantSource | OpCode::VariantSink => true,

            // Other/Unknown - conservative: assume feedthrough
            _ => true,
        }
    }

    /// Get input signal
    pub fn get_input(&self, sig: &[f64], idx: usize) -> f64 {
        if idx < self.n_in && self.in_idx[idx] >= 0 {
            let sig_idx = self.in_idx[idx] as usize;
            if sig_idx < sig.len() {
                return sig[sig_idx];
            }
        }
        0.0
    }

    /// Set output signal
    pub fn set_output(&mut self, sig: &mut [f64], idx: usize, value: f64) {
        if idx < self.n_out && self.out_idx[idx] >= 0 {
            let sig_idx = self.out_idx[idx] as usize;
            if sig_idx < sig.len() {
                sig[sig_idx] = value;
            }
        }
    }

    /// Initialize block
    pub fn init(&mut self, sig: &mut [f64], t: f64, dt: f64) {
        match self.op {
            OpCode::Integrador => {
                // Integrator: state[0] = 0
            }
            OpCode::TF => {
                // Transfer function: initialize state history
            }
            OpCode::PID => {
                // PID: state = [integral, prev_error, deriv_term]
            }
            OpCode::MaqInduccion | OpCode::MaqSincrona | OpCode::MaqPmac | OpCode::MaqCC | OpCode::MaqDCPM => {
                // Machines: states initialized to 0
            }
            OpCode::PotBuck | OpCode::PotBoost | OpCode::PotBuckBoost => {
                // DC-DC: state = [iL, vC]
            }
            OpCode::PotRect3F => {
                // Rectifier: state = [vC]
            }
            OpCode::PotInv3F | OpCode::PotInv1F => {
                // Inverter: state = [iLa, iLb, iLc, vCa, vCb, vCc] or [iL, vC]
            }
            OpCode::EjeMecanico => {
                // Mechanical shaft: state = [wm, theta]
            }
            OpCode::Bateria => {
                // Battery: state = [it, i_f, exp_h?, T?]
            }
            OpCode::BateriaECM => {
                // Battery ECM: state = [SOC, V_rc1, V_rc2, T]
            }
            OpCode::CargaRL3F => {
                // RL load: state = [ia, ib]
            }
            OpCode::Inductor => {
                // Inductor: state = [i]
            }
            OpCode::Capacitor => {
                // Capacitor: state = [v]
            }
            OpCode::MasaTermica => {
                // Thermal mass: state = [T]
            }
            OpCode::EjeFlexible => {
                // Flexible shaft: state = [theta1, theta2]
            }
            OpCode::Vehiculo => {
                // Vehicle: state = [v]
            }
            OpCode::LimRapidez => {
                // Rate limiter: state = [output]
            }
            OpCode::Retenedor => {
                // Memory/Retentive: state = [value]
            }
            OpCode::Relay => {
                // Relay: state = [output]
            }
            OpCode::Rele50 => {
                // Overcurrent relay: state = [tac, trip]
            }
            OpCode::Rele51 => {
                // Inverse time relay: state = [disco, trip]
            }
            OpCode::Rele86 => {
                // Lockout relay: state = [locked]
            }
            OpCode::Rele46 | OpCode::Rele27 | OpCode::Rele59 | OpCode::Rele81 | OpCode::Rele24 | OpCode::Rele49 => {
                // Other relays
            }
            OpCode::Disyuntor52 => {
                // Breaker
            }
            OpCode::Interruptor => {
                // Switch
            }
            OpCode::Diodo => {
                // Diode
            }
            OpCode::Transformador => {
                // Transformer
            }
            OpCode::PanelSolar => {
                // Solar panel
            }
            OpCode::MutualInductor => {
                // Mutual inductor
            }
            OpCode::MNA => {
                // MNA subcircuit
            }
            OpCode::PLL => {
                // PLL
            }
            OpCode::PWM1F | OpCode::PWMSPWM | OpCode::PWMSVPWM => {
                // PWM
            }
            OpCode::QD => {
                // Q-D transform
            }
            OpCode::SatVectorial => {
                // Vector saturation
            }
            OpCode::Engranaje => {
                // Gear
            }
            OpCode::Embrague => {
                // Clutch
            }
            // New Sources
            OpCode::SignalGenerator => {
                // Signal generator: state = [phase]
            }
            OpCode::ChirpSignal => {
                // Chirp: state = [phase]
            }
            OpCode::RandomNumber => {
                // Random: state = [seed]
            }
            OpCode::UniformRandomNumber => {
                // Uniform random: state = [seed]
            }
            OpCode::Clock => {
                // Clock: no state
            }
            OpCode::DigitalClock => {
                // Digital clock: state = [sample_count]
            }
            OpCode::CounterFreeRunning => {
                // Free-running counter: state = [count]
            }
            OpCode::CounterLimited => {
                // Limited counter: state = [count]
            }
            OpCode::RepeatingSequence => {
                // Repeating sequence: state = [index]
            }
            OpCode::RepeatingSequenceInterpolated => {
                // Repeating sequence interpolated: state = [index]
            }
            OpCode::RepeatingSequenceStair => {
                // Repeating sequence stair: state = [index]
            }
            OpCode::Ground => {
                // Ground: no state
            }
            OpCode::EnumeratedConstant => {
                // Enumerated constant: no state
            }
            OpCode::WaveformGenerator => {
                // Waveform generator: state = [phase]
            }
            OpCode::FromFile => {
                // From file: state = [buffer_index]
            }
            OpCode::FromWorkspace => {
                // From workspace: state = [buffer_index]
            }
            // New Math Operations
            OpCode::Abs => { /* no state */ }
            OpCode::Bias => { /* no state */ }
            OpCode::MathFunction => { /* no state */ }
            OpCode::TrigonometricFunction => { /* no state */ }
            OpCode::RoundingFunction => { /* no state */ }
            OpCode::Sqrt => { /* no state */ }
            OpCode::MinMax => { /* no state */ }
            OpCode::MinMaxRunning => {
                // MinMax running: state = [current_min/max]
            }
            OpCode::Polynomial => { /* no state */ }
            OpCode::DotProduct => { /* no state */ }
            OpCode::MatrixMultiply => { /* no state */ }
            OpCode::CrossProduct => { /* no state */ }
            OpCode::HermitianTranspose => { /* no state */ }
            OpCode::Transpose => { /* no state */ }
            OpCode::MatrixConcatenate => { /* no state */ }
            OpCode::VectorConcatenate => { /* no state */ }
            OpCode::MatrixSum => { /* no state */ }
            OpCode::Reshape => { /* no state */ }
            OpCode::Squeeze => { /* no state */ }
            OpCode::PermuteDimensions => { /* no state */ }
            OpCode::ProductOfElements => { /* no state */ }
            OpCode::WeightedSampleTimeMath => { /* no state */ }
            OpCode::Divide => { /* no state */ }
            // New Continuous
            OpCode::StateSpace => {
                // State-space: states = A, B, C, D matrices + x
            }
            OpCode::DescriptorStateSpace => {
                // Descriptor state-space
            }
            OpCode::ZeroPole => {
                // Zero-pole: states = filter states
            }
            OpCode::TransportDelay => {
                // Transport delay: state = [buffer]
            }
            OpCode::VariableTimeDelay => {
                // Variable time delay: state = [buffer]
            }
            OpCode::VariableTransportDelay => {
                // Variable transport delay: state = [buffer]
            }
            OpCode::Derivative => {
                // Derivative: state = [prev_input, prev_output]
            }
            OpCode::SecondOrderIntegrator => {
                // Second order integrator: state = [x, dx]
            }
            OpCode::FirstOrderHold => {
                // First order hold: state = [prev_input]
            }
            // New Discrete
            OpCode::UnitDelay => {
                // Unit delay: state = [value]
            }
            OpCode::Delay => {
                // Delay: state = [buffer]
            }
            OpCode::TappedDelay => {
                // Tapped delay: state = [buffer]
            }
            OpCode::ResettableDelay => {
                // Resettable delay: state = [buffer]
            }
            OpCode::VariableIntegerDelay => {
                // Variable integer delay: state = [buffer]
            }
            OpCode::DiscreteTimeIntegrator => {
                // Discrete integrator: state = [value]
            }
            OpCode::DiscreteTransferFcn => {
                // Discrete TF: state = [input_history, output_history]
            }
            OpCode::DiscreteFilter => {
                // Discrete filter: state = [filter_states]
            }
            OpCode::DiscreteFIRFilter => {
                // Discrete FIR: state = [delay_line]
            }
            OpCode::DiscretePID => {
                // Discrete PID: state = [integral, prev_error, deriv]
            }
            OpCode::DiscreteStateSpace => {
                // Discrete state-space: state = [x]
            }
            OpCode::DiscreteZeroPole => {
                // Discrete zero-pole: state = [filter_states]
            }
            OpCode::Difference => {
                // Difference: state = [prev_input]
            }
            OpCode::DiscreteDerivative => {
                // Discrete derivative: state = [prev_input]
            }
            OpCode::Memory => {
                // Memory: state = [value]
            }
            OpCode::ZeroOrderHold => {
                // Zero-order hold: state = [value]
            }
            OpCode::TransferFcnFirstOrder => {
                // First order TF: state = [value]
            }
            OpCode::TransferFcnLeadLag => {
                // Lead-lag: state = [value]
            }
            OpCode::TransferFcnRealZero => {
                // Real zero: state = [value]
            }
            OpCode::PropagationDelay => {
                // Propagation delay: state = [buffer]
            }
            // New Discontinuities
            OpCode::DeadZone => { /* no state */ }
            OpCode::DeadZoneDynamic => { /* no state */ }
            OpCode::Backlash => {
                // Backlash: state = [prev_output, engaged]
            }
            OpCode::CoulombFriction => {
                // Coulomb friction: state = [prev_velocity]
            }
            OpCode::Quantizer => { /* no state */ }
            OpCode::RateLimiterDynamic => {
                // Rate limiter dynamic: state = [output]
            }
            OpCode::PWM => {
                // PWM: state = [counter]
            }
            OpCode::VariablePulseGenerator => {
                // Variable pulse generator: state = [counter]
            }
            OpCode::WrapToZero => {
                // Wrap to zero: state = [accumulator]
            }
            OpCode::HitCrossing => {
                // Hit crossing: state = [prev_input]
            }
            OpCode::SaturationDynamic => {
                // Dynamic saturation: state = [output]
            }
            // New Logic & Bit Operations
            OpCode::BitwiseOperator => { /* no state */ }
            OpCode::BitClear => { /* no state */ }
            OpCode::BitSet => { /* no state */ }
            OpCode::BitToIntegerConverter => { /* no state */ }
            OpCode::IntegerToBitConverter => { /* no state */ }
            OpCode::ExtractBits => { /* no state */ }
            OpCode::ShiftArithmetic => { /* no state */ }
            OpCode::CombinatorialLogic => {
                // Combinatorial logic: state = [truth_table_index]
            }
            OpCode::CompareToConstant => { /* no state */ }
            OpCode::CompareToZero => { /* no state */ }
            OpCode::DetectChange => {
                // Detect change: state = [prev_input]
            }
            OpCode::DetectDecrease => {
                // Detect decrease: state = [prev_input]
            }
            OpCode::DetectFallNegative => {
                // Detect fall negative: state = [prev_input]
            }
            OpCode::DetectFallNonpositive => {
                // Detect fall nonpositive: state = [prev_input]
            }
            OpCode::DetectIncrease => {
                // Detect increase: state = [prev_input]
            }
            OpCode::DetectRiseNonnegative => {
                // Detect rise nonnegative: state = [prev_input]
            }
            OpCode::DetectRisePositive => {
                // Detect rise positive: state = [prev_input]
            }
            OpCode::IntervalTest => { /* no state */ }
            OpCode::IntervalTestDynamic => { /* no state */ }
            OpCode::LogicalOperator => { /* no state */ }
            // New Signal Routing
            OpCode::Switch => { /* no state */ }
            OpCode::MultiportSwitch => { /* no state */ }
            OpCode::Merge => { /* no state */ }
            OpCode::Selector => { /* no state */ }
            OpCode::IndexVector => { /* no state */ }
            OpCode::ManualSwitch => { /* no state */ }
            OpCode::Goto => { /* no state */ }
            OpCode::From => { /* no state */ }
            OpCode::GotoTagVisibility => { /* no state */ }
            OpCode::BusCreator => { /* no state */ }
            OpCode::BusSelector => { /* no state */ }
            OpCode::BusAssignment => { /* no state */ }
            OpCode::DataStoreMemory => {
                // Data store memory: state = [value]
            }
            OpCode::DataStoreRead => { /* no state */ }
            OpCode::DataStoreWrite => { /* no state */ }
            OpCode::StateReader => { /* no state */ }
            OpCode::StateWriter => { /* no state */ }
            OpCode::ParameterWriter => { /* no state */ }
            OpCode::VariantSource => { /* no state */ }
            OpCode::VariantSink => { /* no state */ }
            // New Lookup Tables
            OpCode::DirectLookupTable => { /* no state */ }
            OpCode::InterpolationUsingPrelookup => { /* no state */ }
            OpCode::LookupTableDynamic => { /* no state */ }
            OpCode::Prelookup => { /* no state */ }
            OpCode::SineLookup => { /* no state */ }
            // New Sinks
            OpCode::ToWorkspace => {
                // To workspace: state = [buffer]
            }
            OpCode::ToFile => {
                // To file: state = [buffer]
            }
            OpCode::Outport => { /* no state */ }
            OpCode::Terminator => { /* no state */ }
            OpCode::StopSimulation => { /* no state */ }
            OpCode::Record => {
                // Record: state = [buffer]
            }
            // New Matrix Operations
            OpCode::IdentityMatrix => { /* no state */ }
            // User-Defined Functions
            OpCode::MATLABFunction => { /* no state */ }
            OpCode::CFunction => { /* no state */ }
            OpCode::SFunction => { /* no state */ }
            OpCode::SimulinkFunction => { /* no state */ }
            OpCode::InterpretedMATLABFunction => { /* no state */ }
            OpCode::CCaller => { /* no state */ }
            OpCode::Level2SFunction => { /* no state */ }
            // Signal Attributes
            OpCode::DataTypeConversion => { /* no state */ }
            OpCode::DataTypeConversionInherited => { /* no state */ }
            OpCode::DataTypeDuplicate => { /* no state */ }
            OpCode::DataTypePropagation => { /* no state */ }
            OpCode::DataTypeScalingStrip => { /* no state */ }
            OpCode::RateTransition => {
                // Rate transition: state = [value]
            }
            OpCode::SignalConversion => { /* no state */ }
            OpCode::SignalSpecification => { /* no state */ }
            OpCode::UnitConversion => { /* no state */ }
            OpCode::Width => { /* no state */ }
            OpCode::Probe => { /* no state */ }
            OpCode::WeightedSampleTime => { /* no state */ }
            // Model Verification
            OpCode::Assertion => { /* no state */ }
            OpCode::CheckStaticRange => { /* no state */ }
            OpCode::CheckDynamicRange => { /* no state */ }
            OpCode::CheckDiscreteGradient => { /* no state */ }
            OpCode::CheckInputResolution => { /* no state */ }
            OpCode::CheckStaticGap => { /* no state */ }
            OpCode::CheckDynamicGap => { /* no state */ }
            OpCode::CheckStaticBound => { /* no state */ }
            OpCode::CheckDynamicBound => { /* no state */ }
            // Model-Wide Utilities
            OpCode::ModelInfo => { /* no state */ }
            OpCode::DocBlock => { /* no state */ }
            OpCode::BlockSupportTable => { /* no state */ }
            // DateTime
            OpCode::DateTimeClock => { /* no state */ }
            OpCode::DateTimeConverter => { /* no state */ }
            // String
            OpCode::StringConstant => { /* no state */ }
            OpCode::StringToASCII => { /* no state */ }
            OpCode::ASCIIToString => { /* no state */ }
            OpCode::ComposeString => { /* no state */ }
            OpCode::ScanString => { /* no state */ }
            OpCode::StringCompare => { /* no state */ }
            OpCode::StringConcatenate => { /* no state */ }
            OpCode::StringFind => { /* no state */ }
            OpCode::StringLength => { /* no state */ }
            OpCode::StringToDouble => { /* no state */ }
            OpCode::StringToSingle => { /* no state */ }
            OpCode::StringToEnum => { /* no state */ }
            OpCode::Substring => { /* no state */ }
            OpCode::ToString => { /* no state */ }
            // Dashboard
            OpCode::Knob => { /* no state */ }
            OpCode::Slider => { /* no state */ }
            OpCode::Gauge => { /* no state */ }
            OpCode::Lamp => { /* no state */ }
            OpCode::DashboardDisplay => { /* no state */ }
            OpCode::Button => { /* no state */ }
            OpCode::CallbackButton => { /* no state */ }
            OpCode::CircularGauge => { /* no state */ }
            // Additional Math
            OpCode::IncrementStoredInteger => {
                // Increment: state = [value]
            }
            OpCode::DecrementStoredInteger => {
                // Decrement: state = [value]
            }
            OpCode::TransferFcnDirectFormII => {
                // Direct Form II: state = [filter_states]
            }
            OpCode::TransferFcnDirectFormIITranspose => {
                // Direct Form II Transpose: state = [filter_states]
            }
            // Messages & Events
            OpCode::Send => { /* no state */ }
            OpCode::Receive => { /* no state */ }
            OpCode::Queue => { /* no state */ }
            OpCode::MessageTriggeredSubsystem => { /* no state */ }
            OpCode::EventBasedSubsystem => { /* no state */ }
            _ => {}
        }
    }

    /// Static evaluation (for algebraic loops and discrete blocks)
    pub fn eval_estatico(&mut self, sig: &mut [f64], t: f64, dt: f64) {
        match self.op {
            OpCode::SrcConst => {
                if self.n_param > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.param[0]);
                }
            }
            OpCode::SrcStep => {
                if self.n_param >= 3 && self.n_out > 0 {
                    let (val, t_step, t0) = (self.param[0], self.param[1], self.param[2]);
                    let out = if t >= t0 + t_step { val } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::SrcRamp => {
                if self.n_param >= 3 && self.n_out > 0 {
                    let (slope, t0, t1) = (self.param[0], self.param[1], self.param[2]);
                    let out = if t < t0 { 0.0 }
                        else if t < t1 { slope * (t - t0) }
                        else { slope * (t1 - t0) };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::SrcSin => {
                if self.n_param >= 4 && self.n_out > 0 {
                    let (amp, freq, phase, offset) = (self.param[0], self.param[1], self.param[2], self.param[3]);
                    let out = amp * (2.0 * PI * freq * t + phase).sin() + offset;
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::SrcTrif => {
                if self.n_param >= 5 && self.n_out >= 3 {
                    let (amp, freq, phase_a, phase_b, phase_c) = (self.param[0], self.param[1], self.param[2], self.param[3], self.param[4]);
                    let w = 2.0 * PI * freq * t;
                    self.set_output(sig, 0, amp * (w + phase_a).sin());
                    self.set_output(sig, 1, amp * (w + phase_b).sin());
                    self.set_output(sig, 2, amp * (w + phase_c).sin());
                }
            }
            OpCode::Gain => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    self.set_output(sig, 0, self.param[0] * u);
                }
            }
            OpCode::Sum => {
                if self.n_out > 0 {
                    let mut sum = 0.0;
                    for i in 0..self.n_in {
                        sum += self.get_input(sig, i);
                    }
                    if self.n_param > 0 { // signs
                        for i in 0..self.n_in.min(self.n_param) {
                            if self.param[i] < 0.0 {
                                sum -= 2.0 * self.get_input(sig, i);
                            }
                        }
                    }
                    self.set_output(sig, 0, sum);
                }
            }
            OpCode::Clarke => {
                if self.n_in >= 3 && self.n_out >= 2 {
                    let (al, be) = clarke(
                        self.get_input(sig, 0),
                        self.get_input(sig, 1),
                        self.get_input(sig, 2)
                    );
                    self.set_output(sig, 0, al);
                    self.set_output(sig, 1, be);
                }
            }
            OpCode::InvClarke => {
                if self.n_in >= 2 && self.n_out >= 3 {
                    let (va, vb, vc) = inv_clarke(
                        self.get_input(sig, 0),
                        self.get_input(sig, 1)
                    );
                    self.set_output(sig, 0, va);
                    self.set_output(sig, 1, vb);
                    self.set_output(sig, 2, vc);
                }
            }
            OpCode::Park => {
                if self.n_in >= 3 && self.n_out >= 2 {
                    let (al, be) = clarke(
                        self.get_input(sig, 0),
                        self.get_input(sig, 1),
                        self.get_input(sig, 2)
                    );
                    let th = self.get_input(sig, 3);
                    let (d, q) = park(al, be, th);
                    self.set_output(sig, 0, d);
                    self.set_output(sig, 1, q);
                }
            }
            OpCode::InvPark => {
                if self.n_in >= 3 && self.n_out >= 3 {
                    let d = self.get_input(sig, 0);
                    let q = self.get_input(sig, 1);
                    let th = self.get_input(sig, 2);
                    let (al, be) = inv_park(d, q, th);
                    let (va, vb, vc) = inv_clarke(al, be);
                    self.set_output(sig, 0, va);
                    self.set_output(sig, 1, vb);
                    self.set_output(sig, 2, vc);
                }
            }
            OpCode::Multiplicador => {
                if self.n_in >= 2 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0) * self.get_input(sig, 1));
                }
            }
            OpCode::Saturar => {
                if self.n_in > 0 && self.n_param >= 2 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let (min, max) = (self.param[0], self.param[1]);
                    self.set_output(sig, 0, u.clamp(min, max));
                }
            }
            OpCode::SatVectorial => {
                if self.n_in >= 2 && self.n_param > 0 && self.n_out >= 2 {
                    let x = self.get_input(sig, 0);
                    let y = self.get_input(sig, 1);
                    let limit = self.param[0];
                    let mag = (x*x + y*y).sqrt();
                    if mag > limit && mag > 1e-12 {
                        let scale = limit / mag;
                        self.set_output(sig, 0, x * scale);
                        self.set_output(sig, 1, y * scale);
                    } else {
                        self.set_output(sig, 0, x);
                        self.set_output(sig, 1, y);
                    }
                }
            }
            OpCode::Logico => {
                if self.n_in > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let out = if self.n_param > 0 {
                        match self.param[0] as i32 {
                            1 => u > 0.5,      // NOT
                            2 => u > 0.5,      // AND (first input)
                            3 => u > 0.5,      // OR
                            4 => u > 0.5,      // XOR
                            5 => u > 0.5,      // NAND
                            6 => u > 0.5,      // NOR
                            _ => u > 0.5,
                        }
                    } else {
                        u > 0.5
                    };
                    self.set_output(sig, 0, out as i32 as f64);
                }
            }
            OpCode::Relacional => {
                if self.n_in >= 2 && self.n_out > 0 {
                    let (a, b) = (self.get_input(sig, 0), self.get_input(sig, 1));
                    let out = if self.n_param > 0 {
                        match self.param[0] as i32 {
                            1 => a == b,
                            2 => a != b,
                            3 => a < b,
                            4 => a <= b,
                            5 => a > b,
                            6 => a >= b,
                            _ => a == b,
                        }
                    } else {
                        a == b
                    };
                    self.set_output(sig, 0, out as i32 as f64);
                }
            }
            OpCode::Mux => {
                for i in 0..self.n_in.min(self.n_out) {
                    self.set_output(sig, i, self.get_input(sig, i));
                }
            }
            OpCode::Demux => {
                for i in 0..self.n_in.min(self.n_out) {
                    self.set_output(sig, i, self.get_input(sig, i));
                }
            }
            OpCode::LUT1D => {
                if self.n_in > 0 && self.n_param >= 2 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let n = self.param[0] as usize;
                    if self.n_param >= 1 + 2*n {
                        let mut out = 0.0;
                        let bp = &self.param[1..1+n];
                        let val = &self.param[1+n..1+2*n];
                        if u <= bp[0] { out = val[0]; }
                        else if u >= bp[n-1] { out = val[n-1]; }
                        else {
                            for i in 0..n-1 {
                                if u >= bp[i] && u <= bp[i+1] {
                                    let t = (u - bp[i]) / (bp[i+1] - bp[i]);
                                    out = val[i] + t * (val[i+1] - val[i]);
                                    break;
                                }
                            }
                        }
                        self.set_output(sig, 0, out);
                    }
                }
            }
            OpCode::PulsoRect => {
                if self.n_param >= 4 && self.n_out > 0 {
                    let (amp, period, duty, phase) = (self.param[0], self.param[1], self.param[2], self.param[3]);
                    let t_mod = (t + phase) % period;
                    let out = if t_mod < duty * period { amp } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::Interruptor => {
                if self.n_in >= 2 && self.n_out > 0 {
                    let (u, ctrl) = (self.get_input(sig, 0), self.get_input(sig, 1));
                    let ron = if self.n_param > 0 { self.param[0] } else { 1e-3 };
                    let roff = if self.n_param > 1 { self.param[1] } else { 1e6 };
                    let out = if ctrl > 0.5 { u } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::Diodo => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let vf = self.param[0];
                    let out = if u > vf { u - vf } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::PanelSolar => {
                // Simplified solar panel model
                if self.n_in >= 2 && self.n_out >= 2 {
                    let (v, g) = (self.get_input(sig, 0), self.get_input(sig, 1));
                    let (isc, voc, imp, vmp) = (self.param[0], self.param[1], self.param[2], self.param[3]);
                    // Simplified single-diode model
                    let i = isc * g / 1000.0 * (1.0 - (-v / voc).exp());
                    let p = v * i;
                    self.set_output(sig, 0, i);
                    self.set_output(sig, 1, p);
                }
            }
            OpCode::MedidorPotencia => {
                if self.n_in >= 6 && self.n_out >= 4 {
                    let (va, vb, vc, ia, ib, ic) = (
                        self.get_input(sig, 0), self.get_input(sig, 1), self.get_input(sig, 2),
                        self.get_input(sig, 3), self.get_input(sig, 4), self.get_input(sig, 5)
                    );
                    let p = va*ia + vb*ib + vc*ic;
                    let q = 0.0; // Simplified
                    let s = (p*p + q*q).sqrt();
                    let pf = if s > 0.0 { p / s } else { 1.0 };
                    self.set_output(sig, 0, p);
                    self.set_output(sig, 1, q);
                    self.set_output(sig, 2, s);
                    self.set_output(sig, 3, pf);
                }
            }
            OpCode::CargaPQ3F | OpCode::CargaPQ1F => {
                // Constant PQ load
                if self.n_in >= 2 && self.n_out >= 2 {
                    let (v, p_ref) = (self.get_input(sig, 0), self.get_input(sig, 1));
                    let q_ref = if self.n_in >= 3 { self.get_input(sig, 2) } else { 0.0 };
                    let v2 = v*v;
                    if v2 > 1e-6 {
                        let i_p = p_ref / v;
                        let i_q = q_ref / v;
                        self.set_output(sig, 0, i_p);
                        self.set_output(sig, 1, i_q);
                    }
                }
            }
            OpCode::SrcCSV => {
                // CSV source - handled in update
            }
            OpCode::SrcTable => {
                // Table source - handled in update
            }
            OpCode::FalloProg | OpCode::FalloEvento => {
                // Faults - handled in update
            }
            OpCode::Engranaje => {
                if self.n_in >= 2 && self.n_out >= 2 {
                    let ratio = if self.n_param > 0 { self.param[0] } else { 1.0 };
                    let (w1, t1) = (self.get_input(sig, 0), self.get_input(sig, 1));
                    self.set_output(sig, 0, w1 / ratio);
                    self.set_output(sig, 1, t1 * ratio);
                }
            }
            OpCode::Embrague => {
                if self.n_in >= 3 && self.n_out >= 2 {
                    let (w1, w2, engaged) = (self.get_input(sig, 0), self.get_input(sig, 1), self.get_input(sig, 2));
                    let (t1, t2) = if engaged > 0.5 { (w1, w2) } else { (0.0, 0.0) };
                    self.set_output(sig, 0, t1);
                    self.set_output(sig, 1, t2);
                }
            }
            OpCode::PLL => {
                // PLL handled in deriv/update
            }
            OpCode::PWM1F | OpCode::PWMSPWM | OpCode::PWMSVPWM => {
                // PWM handled in update
            }
            OpCode::QD => {
                // Q-D transform
                if self.n_in >= 3 && self.n_out >= 2 {
                    let th = self.get_input(sig, 3);
                    let (al, be) = clarke(
                        self.get_input(sig, 0),
                        self.get_input(sig, 1),
                        self.get_input(sig, 2)
                    );
                    let (d, q) = park(al, be, th);
                    self.set_output(sig, 0, d);
                    self.set_output(sig, 1, q);
                }
            }
            OpCode::Resistencia => {
                if self.n_in >= 2 && self.n_param > 0 && self.n_out > 0 {
                    let (v1, v2) = (self.get_input(sig, 0), self.get_input(sig, 1));
                    let r = self.param[0];
                    let i = (v1 - v2) / r;
                    self.set_output(sig, 0, i);
                }
            }
            OpCode::Inductor | OpCode::Capacitor => {
                // Handled in deriv
            }
            OpCode::MasaTermica => {
                if self.n_in > 0 && self.n_param >= 3 && self.n_out > 0 {
                    let mut sum = 0.0;
                    for i in 0..self.n_in {
                        sum += self.get_input(sig, i);
                    }
                    let (c, tamb, ramb) = (self.param[0], self.param[1], self.param[2]);
                    if ramb > 0.0 { sum -= (self.state[0] - tamb) / ramb; }
                    // Derivative handled in deriv
                }
            }
            OpCode::ResTermica => {
                if self.n_in >= 2 && self.n_param > 0 && self.n_out > 0 {
                    let (t1, t2) = (self.get_input(sig, 0), self.get_input(sig, 1));
                    let r = self.param[0];
                    let q = (t1 - t2) / r;
                    self.set_output(sig, 0, q);
                }
            }
            OpCode::Transformador => {
                // Transformer model
            }
            OpCode::MutualInductor => {
                // Mutual inductor
            }
            OpCode::MNA => {
                // MNA subcircuit - complex, handled in mna module
            }
            OpCode::VCVS | OpCode::VCCS => {
                // Controlled sources
            }
            OpCode::Rele50 | OpCode::Rele51 | OpCode::Rele46 | OpCode::Rele27 | OpCode::Rele59 | OpCode::Rele81 | OpCode::Rele24 | OpCode::Rele49 | OpCode::Rele86 => {
                // Relays handled in update
            }
            OpCode::Disyuntor52 => {
                // Breaker handled in update
            }
            // New Sources
            OpCode::SignalGenerator => {
                if self.n_param >= 3 && self.n_out > 0 {
                    let (wave, amp, freq) = (self.param[0], self.param[1], self.param[2]);
                    let phase = if self.n_param > 3 { self.param[3] } else { 0.0 };
                    let w = 2.0 * PI * freq * t + phase;
                    let out = match wave as i32 {
                        1 => w.sin(),      // Sine
                        2 => w.cos(),      // Cosine
                        3 => (w / PI).floor() * 2.0 - 1.0, // Square
                        4 => 2.0 * (w / PI).fract() - 1.0, // Sawtooth
                        5 => 1.0 - 2.0 * (w / PI).fract(), // Triangle
                        _ => w.sin(),
                    };
                    self.set_output(sig, 0, amp * out);
                }
            }
            OpCode::ChirpSignal => {
                if self.n_param >= 4 && self.n_out > 0 {
                    let (f0, t1, f1, amp) = (self.param[0], self.param[1], self.param[2], self.param[3]);
                    let phase = 2.0 * PI * (f0 * t + 0.5 * (f1 - f0) / t1 * t * t);
                    let out = amp * phase.sin();
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::RandomNumber => {
                if self.n_param >= 3 && self.n_out > 0 {
                    let (mean, var, seed) = (self.param[0], self.param[1], self.param[2]);
                    // Simple LCG
                    let mut s = (seed as u64).wrapping_mul(1103515245).wrapping_add(12345);
                    let u = (s >> 16) as f64 / 65536.0;
                    let out = mean + (var.sqrt() * (2.0 * u - 1.0));
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::UniformRandomNumber => {
                if self.n_param >= 3 && self.n_out > 0 {
                    let (min, max, seed) = (self.param[0], self.param[1], self.param[2]);
                    let mut s = (seed as u64).wrapping_mul(1103515245).wrapping_add(12345);
                    let u = (s >> 16) as f64 / 65536.0;
                    let out = min + (max - min) * u;
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::Clock => {
                if self.n_out > 0 {
                    self.set_output(sig, 0, t);
                }
            }
            OpCode::DigitalClock => {
                if self.n_param > 0 && self.n_out > 0 {
                    let sample_time = self.param[0];
                    let out = (t / sample_time).floor() * sample_time;
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::CounterFreeRunning => {
                if self.n_param > 0 && self.n_out > 0 {
                    let bits = self.param[0] as u32;
                    let max_val = (1u64 << bits).wrapping_sub(1) as f64;
                    let out = (self.state[0] + 1.0) % (max_val + 1.0);
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::CounterLimited => {
                if self.n_param > 0 && self.n_out > 0 {
                    let upper = self.param[0];
                    let out = (self.state[0] + 1.0).min(upper);
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::RepeatingSequence => {
                if self.n_param >= 2 && self.n_out > 0 {
                    let n = self.param[0] as usize;
                    let t_vals = &self.param[1..1+n];
                    let y_vals = &self.param[1+n..1+2*n];
                    let period = t_vals[n-1];
                    let t_mod = t % period;
                    let mut out = y_vals[0];
                    for i in 0..n-1 {
                        if t_mod >= t_vals[i] && t_mod <= t_vals[i+1] {
                            let t_frac = (t_mod - t_vals[i]) / (t_vals[i+1] - t_vals[i]);
                            out = y_vals[i] + t_frac * (y_vals[i+1] - y_vals[i]);
                            break;
                        }
                    }
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::RepeatingSequenceInterpolated => {
                // Same as RepeatingSequence for now
                if self.n_param >= 2 && self.n_out > 0 {
                    let n = self.param[0] as usize;
                    let t_vals = &self.param[1..1+n];
                    let y_vals = &self.param[1+n..1+2*n];
                    let period = t_vals[n-1];
                    let t_mod = t % period;
                    let mut out = y_vals[0];
                    for i in 0..n-1 {
                        if t_mod >= t_vals[i] && t_mod <= t_vals[i+1] {
                            let t_frac = (t_mod - t_vals[i]) / (t_vals[i+1] - t_vals[i]);
                            out = y_vals[i] + t_frac * (y_vals[i+1] - y_vals[i]);
                            break;
                        }
                    }
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::RepeatingSequenceStair => {
                if self.n_param >= 2 && self.n_out > 0 {
                    let n = self.param[0] as usize;
                    let t_vals = &self.param[1..1+n];
                    let y_vals = &self.param[1+n..1+2*n];
                    let period = t_vals[n-1];
                    let t_mod = t % period;
                    let mut out = y_vals[0];
                    for i in 0..n-1 {
                        if t_mod < t_vals[i+1] {
                            out = y_vals[i];
                            break;
                        }
                    }
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::Ground => {
                if self.n_out > 0 {
                    self.set_output(sig, 0, 0.0);
                }
            }
            OpCode::EnumeratedConstant => {
                if self.n_param > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.param[0]);
                }
            }
            OpCode::WaveformGenerator => {
                // Similar to SignalGenerator
                if self.n_param >= 3 && self.n_out > 0 {
                    let (wave, amp, freq) = (self.param[0], self.param[1], self.param[2]);
                    let w = 2.0 * PI * freq * t;
                    let out = match wave as i32 {
                        1 => w.sin(),
                        2 => w.cos(),
                        3 => if (w / PI).floor() % 2.0 == 0.0 { 1.0 } else { -1.0 },
                        4 => 2.0 * (w / PI).fract() - 1.0,
                        5 => 1.0 - 2.0 * (w / PI).fract().abs() * 2.0,
                        _ => w.sin(),
                    };
                    self.set_output(sig, 0, amp * out);
                }
            }
            OpCode::FromFile => {
                // CSV file source - handled in update
            }
            OpCode::FromWorkspace => {
                // Workspace source - handled in update
            }
            // New Math Operations
            OpCode::Abs => {
                if self.n_in > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    self.set_output(sig, 0, u.abs());
                }
            }
            OpCode::Bias => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    self.set_output(sig, 0, u + self.param[0]);
                }
            }
            OpCode::MathFunction => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let func = self.param[0] as i32;
                    let out = match func {
                        1 => u.exp(),      // exp
                        2 => u.ln(),       // log
                        3 => u.sqrt(),     // sqrt
                        4 => u * u,        // pow (square)
                        5 => 1.0 / u,      // reciprocal
                        6 => u.powf(self.param[1]), // pow
                        7 => u.log10(),    // log10
                        8 => u.log2(),     // log2
                        _ => u,
                    };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::TrigonometricFunction => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let func = self.param[0] as i32;
                    let out = match func {
                        1 => u.sin(),      // sin
                        2 => u.cos(),      // cos
                        3 => u.tan(),      // tan
                        4 => u.asin(),     // asin
                        5 => u.acos(),     // acos
                        6 => u.atan(),     // atan
                        7 => u.atan2(self.get_input(sig, 1)), // atan2
                        8 => u.sinh(),     // sinh
                        9 => u.cosh(),     // cosh
                        10 => u.tanh(),    // tanh
                        _ => u,
                    };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::RoundingFunction => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let func = self.param[0] as i32;
                    let out = match func {
                        1 => u.floor(),    // floor
                        2 => u.ceil(),     // ceil
                        3 => u.round(),    // round
                        4 => u.trunc(),    // fix
                        _ => u,
                    };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::Sqrt => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let func = self.param[0] as i32;
                    let out = match func {
                        1 => u.sqrt(),           // sqrt
                        2 => u.signum() * u.abs().sqrt(), // signedSqrt
                        3 => 1.0 / u.sqrt(),     // reciprocalSqrt
                        _ => u.sqrt(),
                    };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::MinMax => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let func = self.param[0] as i32;
                    let mut out = self.get_input(sig, 0);
                    for i in 1..self.n_in {
                        let v = self.get_input(sig, i);
                        if func == 1 { out = out.max(v); } // max
                        else { out = out.min(v); } // min
                    }
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::MinMaxRunning => {
                if self.n_in > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    if self.state.is_empty() { self.state = vec![u]; }
                    let func = if self.n_param > 0 { self.param[0] as i32 } else { 1 };
                    if func == 1 { self.state[0] = self.state[0].max(u); }
                    else { self.state[0] = self.state[0].min(u); }
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::Polynomial => {
                if self.n_in > 0 && self.n_param >= 2 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let n = self.param[0] as usize;
                    let coeffs = &self.param[1..1+n];
                    let mut out = 0.0;
                    for c in coeffs.iter().rev() {
                        out = out * u + c;
                    }
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::DotProduct => {
                if self.n_in >= 2 && self.n_out > 0 {
                    let mut out = 0.0;
                    for i in 0..self.n_in {
                        out += self.get_input(sig, i);
                    }
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::MatrixMultiply => {
                // Simplified: element-wise multiplication for now
                if self.n_in >= 2 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let v = self.get_input(sig, 1);
                    self.set_output(sig, 0, u * v);
                }
            }
            OpCode::CrossProduct => {
                if self.n_in >= 2 && self.n_out >= 3 {
                    let u1 = self.get_input(sig, 0);
                    let u2 = self.get_input(sig, 1);
                    let u3 = if self.n_in > 2 { self.get_input(sig, 2) } else { 0.0 };
                    let v1 = self.get_input(sig, 0);
                    let v2 = self.get_input(sig, 1);
                    let v3 = if self.n_in > 2 { self.get_input(sig, 2) } else { 0.0 };
                    self.set_output(sig, 0, u2 * v3 - u3 * v2);
                    self.set_output(sig, 1, u3 * v1 - u1 * v3);
                    self.set_output(sig, 2, u1 * v2 - u2 * v1);
                }
            }
            OpCode::HermitianTranspose => {
                // Conjugate transpose - for real signals same as transpose
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::Transpose => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::MatrixConcatenate => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::VectorConcatenate => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::MatrixSum => {
                if self.n_in > 0 && self.n_out > 0 {
                    let mut sum = 0.0;
                    for i in 0..self.n_in {
                        sum += self.get_input(sig, i);
                    }
                    self.set_output(sig, 0, sum);
                }
            }
            OpCode::Reshape => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::Squeeze => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::PermuteDimensions => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::ProductOfElements => {
                if self.n_in > 0 && self.n_out > 0 {
                    let mut prod = 1.0;
                    for i in 0..self.n_in {
                        prod *= self.get_input(sig, i);
                    }
                    self.set_output(sig, 0, prod);
                }
            }
            OpCode::WeightedSampleTimeMath => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let op = self.param[0] as i32;
                    let weight = if self.n_param > 1 { self.param[1] } else { 1.0 };
                    let out = match op {
                        1 => u * weight * dt,      // Ts * u
                        2 => u * weight / dt,      // u / Ts
                        3 => u * weight,           // weight * u
                        _ => u,
                    };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::Divide => {
                if self.n_in >= 2 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let v = self.get_input(sig, 1);
                    self.set_output(sig, 0, if v != 0.0 { u / v } else { 0.0 });
                }
            }
            // New Continuous
            OpCode::StateSpace => {
                // A, B, C, D matrices in param
            }
            OpCode::DescriptorStateSpace => {
                // E, A, B, C, D
            }
            OpCode::ZeroPole => {
                // Zero-pole-gain
            }
            OpCode::TransportDelay => {
                // Transport delay
            }
            OpCode::VariableTimeDelay => {
                // Variable time delay
            }
            OpCode::VariableTransportDelay => {
                // Variable transport delay
            }
            OpCode::Derivative => {
                // Derivative
            }
            OpCode::SecondOrderIntegrator => {
                // Second order integrator
            }
            OpCode::FirstOrderHold => {
                // First order hold
            }
            // New Discrete
            OpCode::UnitDelay => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::Delay => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::TappedDelay => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::ResettableDelay => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::VariableIntegerDelay => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::DiscreteTimeIntegrator => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::DiscreteTransferFcn => {
                // Discrete TF output
            }
            OpCode::DiscreteFilter => {
                // Discrete filter output
            }
            OpCode::DiscreteFIRFilter => {
                // Discrete FIR output
            }
            OpCode::DiscretePID => {
                if self.n_out > 0 && self.state.len() >= 3 {
                    self.set_output(sig, 0, self.state[0] + self.state[1] + self.state[2]);
                }
            }
            OpCode::DiscreteStateSpace => {
                // Discrete state-space output
            }
            OpCode::DiscreteZeroPole => {
                // Discrete zero-pole output
            }
            OpCode::Difference => {
                if self.n_in > 0 && self.n_out > 0 && !self.state.is_empty() {
                    let u = self.get_input(sig, 0);
                    self.set_output(sig, 0, u - self.state[0]);
                }
            }
            OpCode::DiscreteDerivative => {
                if self.n_in > 0 && self.n_out > 0 && !self.state.is_empty() {
                    let u = self.get_input(sig, 0);
                    self.set_output(sig, 0, (u - self.state[0]) / dt.max(1e-12));
                }
            }
            OpCode::Memory => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::ZeroOrderHold => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::TransferFcnFirstOrder => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::TransferFcnLeadLag => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::TransferFcnRealZero => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::PropagationDelay => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            // New Discontinuities
            OpCode::DeadZone => {
                if self.n_in > 0 && self.n_param >= 2 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let (low, high) = (self.param[0], self.param[1]);
                    let out = if u < low { u - low } else if u > high { u - high } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::DeadZoneDynamic => {
                if self.n_in > 0 && self.n_param >= 2 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let (low, high) = (self.get_input(sig, 1), self.get_input(sig, 2));
                    let out = if u < low { u - low } else if u > high { u - high } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::Backlash => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let deadband = self.param[0];
                    // Simplified backlash
                    self.set_output(sig, 0, u);
                }
            }
            OpCode::CoulombFriction => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let v = self.get_input(sig, 0);
                    let fc = self.param[0];
                    let out = if v > 0.0 { fc } else if v < 0.0 { -fc } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::Quantizer => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let q = self.param[0];
                    let out = (u / q).round() * q;
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::RateLimiterDynamic => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::PWM => {
                // PWM output
            }
            OpCode::VariablePulseGenerator => {
                // Variable pulse generator
            }
            OpCode::WrapToZero => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let threshold = self.param[0];
                    let out = u % threshold;
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::HitCrossing => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let threshold = self.param[0];
                    let out = if (u - threshold).abs() < 1e-6 { 1.0 } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::SaturationDynamic => {
                if self.n_in > 0 && self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            // New Logic & Bit Operations
            OpCode::BitwiseOperator => {
                if self.n_in >= 2 && self.n_param > 0 && self.n_out > 0 {
                    let a = self.get_input(sig, 0) as i64;
                    let b = self.get_input(sig, 1) as i64;
                    let op = self.param[0] as i32;
                    let out = match op {
                        1 => a & b,
                        2 => a | b,
                        3 => a ^ b,
                        4 => !a,
                        5 => a << b,
                        6 => a >> b,
                        _ => a & b,
                    };
                    self.set_output(sig, 0, out as f64);
                }
            }
            OpCode::BitClear => {
                if self.n_in >= 2 && self.n_out > 0 {
                    let a = self.get_input(sig, 0) as i64;
                    let b = self.get_input(sig, 1) as i64;
                    self.set_output(sig, 0, (a & !b) as f64);
                }
            }
            OpCode::BitSet => {
                if self.n_in >= 2 && self.n_out > 0 {
                    let a = self.get_input(sig, 0) as i64;
                    let b = self.get_input(sig, 1) as i64;
                    self.set_output(sig, 0, (a | b) as f64);
                }
            }
            OpCode::BitToIntegerConverter => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::IntegerToBitConverter => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::ExtractBits => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::ShiftArithmetic => {
                if self.n_in >= 2 && self.n_out > 0 {
                    let a = self.get_input(sig, 0) as i64;
                    let b = self.get_input(sig, 1) as i64;
                    let op = if self.n_param > 0 { self.param[0] as i32 } else { 1 };
                    let out = if op == 1 { a << b } else { a >> b };
                    self.set_output(sig, 0, out as f64);
                }
            }
            OpCode::CombinatorialLogic => {
                // Truth table lookup
                if self.n_out > 0 {
                    self.set_output(sig, 0, 0.0);
                }
            }
            OpCode::CompareToConstant => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let const_val = self.param[0];
                    let op = if self.n_param > 1 { self.param[1] as i32 } else { 1 };
                    let out = match op {
                        1 => u == const_val,
                        2 => u != const_val,
                        3 => u < const_val,
                        4 => u <= const_val,
                        5 => u > const_val,
                        6 => u >= const_val,
                        _ => u == const_val,
                    };
                    self.set_output(sig, 0, out as i32 as f64);
                }
            }
            OpCode::CompareToZero => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let op = self.param[0] as i32;
                    let out = match op {
                        1 => u == 0.0,
                        2 => u != 0.0,
                        3 => u < 0.0,
                        4 => u <= 0.0,
                        5 => u > 0.0,
                        6 => u >= 0.0,
                        _ => u == 0.0,
                    };
                    self.set_output(sig, 0, out as i32 as f64);
                }
            }
            OpCode::DetectChange => {
                if self.n_in > 0 && self.n_out > 0 && !self.state.is_empty() {
                    let u = self.get_input(sig, 0);
                    let out = if u != self.state[0] { 1.0 } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::DetectDecrease => {
                if self.n_in > 0 && self.n_out > 0 && !self.state.is_empty() {
                    let u = self.get_input(sig, 0);
                    let out = if u < self.state[0] { 1.0 } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::DetectFallNegative => {
                if self.n_in > 0 && self.n_out > 0 && !self.state.is_empty() {
                    let u = self.get_input(sig, 0);
                    let out = if u < 0.0 && self.state[0] >= 0.0 { 1.0 } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::DetectFallNonpositive => {
                if self.n_in > 0 && self.n_out > 0 && !self.state.is_empty() {
                    let u = self.get_input(sig, 0);
                    let out = if u <= 0.0 && self.state[0] > 0.0 { 1.0 } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::DetectIncrease => {
                if self.n_in > 0 && self.n_out > 0 && !self.state.is_empty() {
                    let u = self.get_input(sig, 0);
                    let out = if u > self.state[0] { 1.0 } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::DetectRiseNonnegative => {
                if self.n_in > 0 && self.n_out > 0 && !self.state.is_empty() {
                    let u = self.get_input(sig, 0);
                    let out = if u >= 0.0 && self.state[0] < 0.0 { 1.0 } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::DetectRisePositive => {
                if self.n_in > 0 && self.n_out > 0 && !self.state.is_empty() {
                    let u = self.get_input(sig, 0);
                    let out = if u > 0.0 && self.state[0] <= 0.0 { 1.0 } else { 0.0 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::IntervalTest => {
                if self.n_in > 0 && self.n_param >= 2 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let (low, high) = (self.param[0], self.param[1]);
                    let out = u >= low && u <= high;
                    self.set_output(sig, 0, out as i32 as f64);
                }
            }
            OpCode::IntervalTestDynamic => {
                if self.n_in >= 3 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let low = self.get_input(sig, 1);
                    let high = self.get_input(sig, 2);
                    let out = u >= low && u <= high;
                    self.set_output(sig, 0, out as i32 as f64);
                }
            }
            OpCode::LogicalOperator => {
                if self.n_in >= 2 && self.n_param > 0 && self.n_out > 0 {
                    let a = self.get_input(sig, 0) > 0.5;
                    let b = self.get_input(sig, 1) > 0.5;
                    let op = self.param[0] as i32;
                    let out = match op {
                        1 => !a,           // NOT
                        2 => a && b,       // AND
                        3 => a || b,       // OR
                        4 => a ^ b,        // XOR
                        5 => !(a && b),    // NAND
                        6 => !(a || b),    // NOR
                        7 => !(a ^ b),     // XNOR
                        _ => a && b,
                    };
                    self.set_output(sig, 0, out as i32 as f64);
                }
            }
            // New Signal Routing
            OpCode::Switch => {
                if self.n_in >= 3 && self.n_out > 0 {
                    let (u1, u2, ctrl) = (self.get_input(sig, 0), self.get_input(sig, 1), self.get_input(sig, 2));
                    let out = if ctrl > 0.5 { u2 } else { u1 };
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::MultiportSwitch => {
                if self.n_in >= 2 && self.n_param > 0 && self.n_out > 0 {
                    let idx = self.param[0] as usize;
                    if idx < self.n_in {
                        self.set_output(sig, 0, self.get_input(sig, idx));
                    }
                }
            }
            OpCode::Merge => {
                // Merge: pass through first non-zero input
                if self.n_out > 0 {
                    for i in 0..self.n_in {
                        let v = self.get_input(sig, i);
                        if v != 0.0 {
                            self.set_output(sig, 0, v);
                            break;
                        }
                    }
                }
            }
            OpCode::Selector => {
                // Selector: select elements from input
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::IndexVector => {
                if self.n_in >= 2 && self.n_out > 0 {
                    let idx = self.get_input(sig, 0) as usize;
                    let vec = self.get_input(sig, 1);
                    if idx == 0 {
                        self.set_output(sig, 0, vec);
                    }
                }
            }
            OpCode::ManualSwitch => {
                if self.n_in >= 2 && self.n_param > 0 && self.n_out > 0 {
                    let idx = self.param[0] as usize;
                    if idx < self.n_in {
                        self.set_output(sig, 0, self.get_input(sig, idx));
                    }
                }
            }
            OpCode::Goto => { /* handled by model */ }
            OpCode::From => { /* handled by model */ }
            OpCode::GotoTagVisibility => { /* handled by model */ }
            OpCode::BusCreator => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::BusSelector => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::BusAssignment => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::DataStoreMemory => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::DataStoreRead => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::DataStoreWrite => { /* handled in update */ }
            OpCode::StateReader => { /* handled by model */ }
            OpCode::StateWriter => { /* handled by model */ }
            OpCode::ParameterWriter => { /* handled by model */ }
            OpCode::VariantSource => {
                if self.n_in >= 2 && self.n_param > 0 && self.n_out > 0 {
                    let idx = self.param[0] as usize;
                    if idx < self.n_in {
                        self.set_output(sig, 0, self.get_input(sig, idx));
                    }
                }
            }
            OpCode::VariantSink => {
                if self.n_in >= 2 && self.n_param > 0 && self.n_out >= 2 {
                    let idx = self.param[0] as usize;
                    if idx < self.n_out {
                        self.set_output(sig, idx, self.get_input(sig, 0));
                    }
                }
            }
            // New Lookup Tables
            OpCode::DirectLookupTable => {
                if self.n_in > 0 && self.n_param >= 2 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let n = self.param[0] as usize;
                    let table = &self.param[1..1+n];
                    let idx = (u * (n - 1) as f64).round() as usize;
                    let idx = idx.min(n - 1);
                    self.set_output(sig, 0, table[idx]);
                }
            }
            OpCode::InterpolationUsingPrelookup => {
                if self.n_in >= 2 && self.n_param >= 2 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let bp = self.get_input(sig, 1);
                    // Simplified
                    self.set_output(sig, 0, u);
                }
            }
            OpCode::LookupTableDynamic => {
                if self.n_in >= 2 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let table = self.get_input(sig, 1);
                    self.set_output(sig, 0, table);
                }
            }
            OpCode::Prelookup => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::SineLookup => {
                if self.n_in > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    self.set_output(sig, 0, (2.0 * PI * u).sin());
                }
            }
            // New Sinks
            OpCode::ToWorkspace => { /* handled in update */ }
            OpCode::ToFile => { /* handled in update */ }
            OpCode::Outport => { /* handled by model */ }
            OpCode::Terminator => { /* no output */ }
            OpCode::StopSimulation => { /* handled by model */ }
            OpCode::Record => { /* handled in update */ }
            // New Matrix Operations
            OpCode::IdentityMatrix => {
                if self.n_out > 0 {
                    self.set_output(sig, 0, 1.0);
                }
            }
            // User-Defined Functions
            OpCode::MATLABFunction => { /* placeholder */ }
            OpCode::CFunction => { /* placeholder */ }
            OpCode::SFunction => { /* placeholder */ }
            OpCode::SimulinkFunction => { /* placeholder */ }
            OpCode::InterpretedMATLABFunction => { /* placeholder */ }
            OpCode::CCaller => { /* placeholder */ }
            OpCode::Level2SFunction => { /* placeholder */ }
            // Signal Attributes
            OpCode::DataTypeConversion => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::DataTypeConversionInherited => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::DataTypeDuplicate => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::DataTypePropagation => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::DataTypeScalingStrip => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::RateTransition => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::SignalConversion => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::SignalSpecification => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::UnitConversion => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let factor = self.param[0];
                    self.set_output(sig, 0, u * factor);
                }
            }
            OpCode::Width => {
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.n_in as f64);
                }
            }
            OpCode::Probe => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            OpCode::WeightedSampleTime => {
                if self.n_in > 0 && self.n_param > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    let weight = self.param[0];
                    self.set_output(sig, 0, u * weight * dt);
                }
            }
            // Model Verification
            OpCode::Assertion => {
                if self.n_in > 0 && self.n_out > 0 {
                    let u = self.get_input(sig, 0);
                    self.set_output(sig, 0, u);
                }
            }
            OpCode::CheckStaticRange => { /* no output */ }
            OpCode::CheckDynamicRange => { /* no output */ }
            OpCode::CheckDiscreteGradient => { /* no output */ }
            OpCode::CheckInputResolution => { /* no output */ }
            OpCode::CheckStaticGap => { /* no output */ }
            OpCode::CheckDynamicGap => { /* no output */ }
            OpCode::CheckStaticBound => { /* no output */ }
            OpCode::CheckDynamicBound => { /* no output */ }
            // Model-Wide Utilities
            OpCode::ModelInfo => { /* no output */ }
            OpCode::DocBlock => { /* no output */ }
            OpCode::BlockSupportTable => { /* no output */ }
            // DateTime
            OpCode::DateTimeClock => {
                if self.n_out > 0 {
                    self.set_output(sig, 0, t);
                }
            }
            OpCode::DateTimeConverter => {
                if self.n_in > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, self.get_input(sig, 0));
                }
            }
            // String
            OpCode::StringConstant => { /* no output */ }
            OpCode::StringToASCII => { /* no output */ }
            OpCode::ASCIIToString => { /* no output */ }
            OpCode::ComposeString => { /* no output */ }
            OpCode::ScanString => { /* no output */ }
            OpCode::StringCompare => { /* no output */ }
            OpCode::StringConcatenate => { /* no output */ }
            OpCode::StringFind => { /* no output */ }
            OpCode::StringLength => { /* no output */ }
            OpCode::StringToDouble => { /* no output */ }
            OpCode::StringToSingle => { /* no output */ }
            OpCode::StringToEnum => { /* no output */ }
            OpCode::Substring => { /* no output */ }
            OpCode::ToString => { /* no output */ }
            // Dashboard
            OpCode::Knob => { /* no output */ }
            OpCode::Slider => { /* no output */ }
            OpCode::Gauge => { /* no output */ }
            OpCode::Lamp => { /* no output */ }
            OpCode::DashboardDisplay => { /* no output */ }
            OpCode::Button => { /* no output */ }
            OpCode::CallbackButton => { /* no output */ }
            OpCode::CircularGauge => { /* no output */ }
            // Additional Math
            OpCode::IncrementStoredInteger => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::DecrementStoredInteger => {
                if self.n_out > 0 && !self.state.is_empty() {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::TransferFcnDirectFormII => {
                // Direct Form II output
            }
            OpCode::TransferFcnDirectFormIITranspose => {
                // Direct Form II Transpose output
            }
            // Messages & Events
            OpCode::Send => { /* handled by model */ }
            OpCode::Receive => { /* handled by model */ }
            OpCode::Queue => { /* handled by model */ }
            OpCode::MessageTriggeredSubsystem => { /* handled by model */ }
            OpCode::EventBasedSubsystem => { /* handled by model */ }
            OpCode::TransportDelay => {
                // TransportDelay output is handled in out phase using circular buffer
                // eval_estatico does nothing for TransportDelay
            }
            OpCode::VariableTimeDelay => {
                // Variable time delay output handled in out phase
            }
            OpCode::VariableTransportDelay => {
                // Variable transport delay output handled in out phase
            }
            _ => {}
        }
    }

    /// Continuous derivative computation
    pub fn deriv(&mut self, sig: &mut [f64], t: f64, dt: f64, x: &[f64], dx: &mut [f64]) {
        match self.op {
            OpCode::Integrador => {
                if self.n_in > 0 && x.len() > 0 {
                    dx[0] = self.get_input(sig, 0);
                }
            }
            OpCode::TF => {
                // Transfer function derivatives
                let n = self.param[0] as usize;
                if n > 0 && x.len() >= 2*n {
                    let u = self.get_input(sig, 0);
                    let bd = &self.param[1..1+n+1];
                    let ad = &self.param[1+n+1..1+n+1+n];
                    
                    for k in (1..n).rev() {
                        dx[k] = x[k-1];
                    }
                    if n > 0 { dx[0] = u; }
                    
                    for k in (n+1..2*n).rev() {
                        dx[k] = x[k-1];
                    }
                    if n > 0 { dx[n] = bd[0]*u; }
                    
                    for k in 1..=n {
                        dx[n] += bd[k]*x[k-1] - ad[k-1]*x[n+k-1];
                    }
                }
            }
            OpCode::PID => {
                if x.len() >= 3 {
                    let e = self.get_input(sig, 0);
                    let (kp, ki, kd, tf) = (self.param[0], self.param[1], self.param[2], self.param[3]);
                    let (umin, umax) = (self.param[4], self.param[5]);
                    
                    let ud = (kd*(e - x[1]) + tf*x[2])/(tf + dt);
                    let u = kp*e + ki*x[0] + ud;
                    
                    dx[0] = if !(u > umax && e > 0.0) && !(u < umin && e < 0.0) { dt*e } else { 0.0 };
                    dx[1] = 0.0; // prev_error updated in update
                    dx[2] = 0.0; // deriv_term updated in update
                }
            }
            OpCode::MaqPmac => {
                self.deriv_pmac(sig, t, x, dx);
            }
            OpCode::MaqInduccion => {
                self.deriv_induccion(sig, x, dx);
            }
            OpCode::MaqSincrona => {
                self.deriv_sincrona(sig, x, dx);
            }
            OpCode::MaqCC => {
                self.deriv_cc(sig, x, dx);
            }
            OpCode::MaqDCPM => {
                self.deriv_dcpm(sig, x, dx);
            }
            OpCode::PotBuck | OpCode::PotBoost | OpCode::PotBuckBoost => {
                self.deriv_dcdc(sig, x, dx);
            }
            OpCode::PotRect3F => {
                self.deriv_rect3f(sig, x, dx);
            }
            OpCode::PotInv3F => {
                self.deriv_inv3f(sig, t, x, dx);
            }
            OpCode::PotInv1F => {
                self.deriv_inv1f(sig, t, x, dx);
            }
            OpCode::EjeMecanico => {
                self.deriv_eje(sig, x, dx);
            }
            OpCode::Bateria => {
                self.deriv_bateria(sig, x, dx);
            }
            OpCode::BateriaECM => {
                self.deriv_bateria_ecm(sig, x, dx);
            }
            OpCode::CargaRL3F => {
                self.deriv_carga_rl(sig, x, dx);
            }
            OpCode::Inductor => {
                if x.len() > 0 && self.n_param > 0 {
                    dx[0] = self.get_input(sig, 0) / self.param[0];
                }
            }
            OpCode::Capacitor => {
                if x.len() > 0 && self.n_param > 0 {
                    dx[0] = self.get_input(sig, 0) / self.param[0];
                }
            }
            OpCode::MasaTermica => {
                if x.len() > 0 && self.n_param >= 3 {
                    let mut sum = 0.0;
                    for i in 0..self.n_in {
                        sum += self.get_input(sig, i);
                    }
                    let (c, tamb, ramb) = (self.param[0], self.param[1], self.param[2]);
                    if ramb > 0.0 { sum -= (x[0] - tamb) / ramb; }
                    dx[0] = sum / c;
                }
            }
            OpCode::EjeFlexible => {
                if x.len() >= 2 && self.n_in >= 2 {
                    dx[0] = self.get_input(sig, 0);
                    dx[1] = self.get_input(sig, 1);
                }
            }
            OpCode::Vehiculo => {
                self.deriv_vehiculo(sig, t, x, dx);
            }
            OpCode::LimRapidez => {
                if x.len() > 0 && self.n_param >= 2 {
                    let (up, down) = (self.param[0], self.param[1]);
                    let u = self.get_input(sig, 0);
                    let dt_eff = if dt > 1e-12 { dt } else { 1e-12 };
                    let mut pend = (u - x[0]) / dt_eff;
                    pend = pend.clamp(-down, up);
                    dx[0] = pend;
                }
            }
            OpCode::MutualInductor => {
                if x.len() >= 2 && self.n_param >= 3 {
                    let (l1, l2, m) = (self.param[0], self.param[1], self.param[2]);
                    let v1 = if self.n_in >= 1 { self.get_input(sig, 0) } else { 0.0 };
                    let v2 = if self.n_in >= 2 { self.get_input(sig, 1) } else { 0.0 };
                    let det = l1*l2 - m*m;
                    if det.abs() < 1e-12 { return; }
                    dx[0] = (l2*v1 - m*v2) / det;
                    dx[1] = (-m*v1 + l1*v2) / det;
                }
            }
            // New Sources (no continuous derivatives)
            OpCode::SignalGenerator | OpCode::ChirpSignal | OpCode::RandomNumber | OpCode::UniformRandomNumber |
            OpCode::Clock | OpCode::DigitalClock | OpCode::CounterFreeRunning | OpCode::CounterLimited |
            OpCode::RepeatingSequence | OpCode::RepeatingSequenceInterpolated | OpCode::RepeatingSequenceStair |
            OpCode::Ground | OpCode::EnumeratedConstant | OpCode::WaveformGenerator | OpCode::FromFile |
            OpCode::FromWorkspace => {}
            // New Math Operations (no continuous derivatives - static)
            OpCode::Abs | OpCode::Bias | OpCode::MathFunction | OpCode::TrigonometricFunction |
            OpCode::RoundingFunction | OpCode::Sqrt | OpCode::MinMax | OpCode::MinMaxRunning |
            OpCode::Polynomial | OpCode::DotProduct | OpCode::MatrixMultiply | OpCode::CrossProduct |
            OpCode::HermitianTranspose | OpCode::Transpose | OpCode::MatrixConcatenate |
            OpCode::VectorConcatenate | OpCode::MatrixSum | OpCode::Reshape | OpCode::Squeeze |
            OpCode::PermuteDimensions | OpCode::ProductOfElements | OpCode::WeightedSampleTimeMath |
            OpCode::Divide => {}
            // New Continuous
            OpCode::StateSpace => {
                // dx = A*x + B*u
                if self.n_param >= 4 && x.len() > 0 {
                    let n = self.param[0] as usize;
                    let m = self.param[1] as usize;
                    if x.len() >= n {
                        let a = &self.param[2..2+n*n];
                        let b = &self.param[2+n*n..2+n*n+n*m];
                        let u = self.get_input(sig, 0);
                        for i in 0..n {
                            let mut sum = 0.0;
                            for j in 0..n {
                                sum += a[i*n + j] * x[j];
                            }
                            for j in 0..m {
                                sum += b[i*m + j] * u;
                            }
                            dx[i] = sum;
                        }
                    }
                }
            }
            OpCode::DescriptorStateSpace => {
                // E*dx = A*x + B*u (simplified: dx = A*x + B*u)
                if self.n_param >= 5 && x.len() > 0 {
                    let n = self.param[0] as usize;
                    // Simplified - assumes E = I
                    let a = &self.param[1..1+n*n];
                    let u = self.get_input(sig, 0);
                    for i in 0..n {
                        let mut sum = 0.0;
                        for j in 0..n {
                            sum += a[i*n + j] * x[j];
                        }
                        dx[i] = sum + u;
                    }
                }
            }
            OpCode::ZeroPole => {
                // Zero-pole-gain filter derivatives
            }
            OpCode::TransportDelay => {
                // Transport delay - handled in update
            }
            OpCode::VariableTimeDelay => {
                // Variable time delay - handled in update
            }
            OpCode::VariableTransportDelay => {
                // Variable transport delay - handled in update
            }
            OpCode::Derivative => {
                // Derivative: dx = (u - x[0]) / eps
                if x.len() > 0 && self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    let eps = if self.n_param > 0 { self.param[0] } else { 1e-6 };
                    dx[0] = (u - x[0]) / eps;
                }
            }
            OpCode::SecondOrderIntegrator => {
                // Second order: dx0 = x1, dx1 = u
                if x.len() >= 2 && self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    dx[0] = x[1];
                    dx[1] = u;
                }
            }
            OpCode::FirstOrderHold => {
                // First order hold: dx = (u - x[0]) / Ts
                if x.len() > 0 && self.n_in > 0 && self.n_param > 0 {
                    let u = self.get_input(sig, 0);
                    let ts = self.param[0];
                    dx[0] = (u - x[0]) / ts.max(1e-12);
                }
            }
            // New Discrete (no continuous derivatives)
            OpCode::UnitDelay | OpCode::Delay | OpCode::TappedDelay | OpCode::ResettableDelay |
            OpCode::VariableIntegerDelay | OpCode::DiscreteTimeIntegrator |
            OpCode::DiscreteTransferFcn | OpCode::DiscreteFilter | OpCode::DiscreteFIRFilter |
            OpCode::DiscretePID | OpCode::DiscreteStateSpace | OpCode::DiscreteZeroPole |
            OpCode::Difference | OpCode::DiscreteDerivative | OpCode::Memory |
            OpCode::ZeroOrderHold | OpCode::TransferFcnFirstOrder | OpCode::TransferFcnLeadLag |
            OpCode::TransferFcnRealZero | OpCode::PropagationDelay => {}
            // New Discontinuities (mostly static)
            OpCode::DeadZone | OpCode::DeadZoneDynamic | OpCode::Backlash |
            OpCode::CoulombFriction | OpCode::Quantizer | OpCode::RateLimiterDynamic |
            OpCode::PWM | OpCode::VariablePulseGenerator | OpCode::WrapToZero |
            OpCode::HitCrossing | OpCode::SaturationDynamic => {}
            // New Logic & Bit Operations (static)
            OpCode::BitwiseOperator | OpCode::BitClear | OpCode::BitSet |
            OpCode::BitToIntegerConverter | OpCode::IntegerToBitConverter |
            OpCode::ExtractBits | OpCode::ShiftArithmetic | OpCode::CombinatorialLogic |
            OpCode::CompareToConstant | OpCode::CompareToZero | OpCode::DetectChange |
            OpCode::DetectDecrease | OpCode::DetectFallNegative | OpCode::DetectFallNonpositive |
            OpCode::DetectIncrease | OpCode::DetectRiseNonnegative | OpCode::DetectRisePositive |
            OpCode::IntervalTest | OpCode::IntervalTestDynamic | OpCode::LogicalOperator => {}
            // New Signal Routing (static)
            OpCode::Switch | OpCode::MultiportSwitch | OpCode::Merge | OpCode::Selector |
            OpCode::IndexVector | OpCode::ManualSwitch | OpCode::Goto | OpCode::From |
            OpCode::GotoTagVisibility | OpCode::BusCreator | OpCode::BusSelector |
            OpCode::BusAssignment | OpCode::DataStoreMemory | OpCode::DataStoreRead |
            OpCode::DataStoreWrite | OpCode::StateReader | OpCode::StateWriter |
            OpCode::ParameterWriter | OpCode::VariantSource | OpCode::VariantSink => {}
            // New Lookup Tables (static)
            OpCode::DirectLookupTable | OpCode::InterpolationUsingPrelookup |
            OpCode::LookupTableDynamic | OpCode::Prelookup | OpCode::SineLookup => {}
            // New Sinks
            OpCode::ToWorkspace | OpCode::ToFile | OpCode::Outport |
            OpCode::Terminator | OpCode::StopSimulation | OpCode::Record => {}
            // New Matrix Operations
            OpCode::IdentityMatrix => {}
            // User-Defined Functions
            OpCode::MATLABFunction | OpCode::CFunction | OpCode::SFunction |
            OpCode::SimulinkFunction | OpCode::InterpretedMATLABFunction |
            OpCode::CCaller | OpCode::Level2SFunction => {}
            // Signal Attributes
            OpCode::DataTypeConversion | OpCode::DataTypeConversionInherited |
            OpCode::DataTypeDuplicate | OpCode::DataTypePropagation |
            OpCode::DataTypeScalingStrip | OpCode::RateTransition |
            OpCode::SignalConversion | OpCode::SignalSpecification |
            OpCode::UnitConversion | OpCode::Width | OpCode::Probe |
            OpCode::WeightedSampleTime => {}
            // Model Verification
            OpCode::Assertion | OpCode::CheckStaticRange | OpCode::CheckDynamicRange |
            OpCode::CheckDiscreteGradient | OpCode::CheckInputResolution |
            OpCode::CheckStaticGap | OpCode::CheckDynamicGap |
            OpCode::CheckStaticBound | OpCode::CheckDynamicBound => {}
            // Model-Wide Utilities
            OpCode::ModelInfo | OpCode::DocBlock | OpCode::BlockSupportTable => {}
            // DateTime
            OpCode::DateTimeClock | OpCode::DateTimeConverter => {}
            // String
            OpCode::StringConstant | OpCode::StringToASCII | OpCode::ASCIIToString |
            OpCode::ComposeString | OpCode::ScanString | OpCode::StringCompare |
            OpCode::StringConcatenate | OpCode::StringFind | OpCode::StringLength |
            OpCode::StringToDouble | OpCode::StringToSingle | OpCode::StringToEnum |
            OpCode::Substring | OpCode::ToString => {}
            // Dashboard
            OpCode::Knob | OpCode::Slider | OpCode::Gauge | OpCode::Lamp |
            OpCode::DashboardDisplay | OpCode::Button | OpCode::CallbackButton |
            OpCode::CircularGauge => {}
            // Additional Math
            OpCode::IncrementStoredInteger | OpCode::DecrementStoredInteger |
            OpCode::TransferFcnDirectFormII | OpCode::TransferFcnDirectFormIITranspose => {}
            // Messages & Events
            OpCode::Send | OpCode::Receive | OpCode::Queue |
            OpCode::MessageTriggeredSubsystem | OpCode::EventBasedSubsystem => {}
            _ => {}
        }
    }

    /// Output computation
    pub fn out(&mut self, sig: &mut [f64], t: f64, dt: f64, x: &[f64]) {
        match self.op {
            OpCode::Integrador => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::MaqPmac => {
                self.out_pmac(sig, x);
            }
            OpCode::MaqInduccion => {
                self.out_induccion(sig, x);
            }
            OpCode::MaqSincrona => {
                self.out_sincrona(sig, x);
            }
            OpCode::MaqCC => {
                self.out_cc(sig, x);
            }
            OpCode::MaqDCPM => {
                self.out_dcpm(sig, x);
            }
            OpCode::PotBuck | OpCode::PotBoost | OpCode::PotBuckBoost => {
                if x.len() >= 2 && self.n_out >= 2 {
                    self.set_output(sig, 0, x[1]); // vout = vC
                    self.set_output(sig, 1, x[0]); // iL
                }
            }
            OpCode::PotRect3F => {
                if x.len() > 0 && self.n_out >= 2 {
                    let rint = if self.n_param > 2 { self.param[2] } else { 1e-3 };
                    let va = self.get_input(sig, 0);
                    let vb = self.get_input(sig, 1);
                    let vc = self.get_input(sig, 2);
                    let vmax = va.max(vb).max(vc);
                    let vmin = va.min(vb).min(vc);
                    let vrec = vmax - vmin;
                    let ich = (vrec - x[0]) / rint;
                    self.set_output(sig, 0, x[0]); // vdc
                    self.set_output(sig, 1, ich.max(0.0)); // idc
                }
            }
            OpCode::PotInv3F => {
                if x.len() >= 6 && self.n_out >= 6 {
                    for k in 0..3 {
                        self.set_output(sig, k, x[3+k]); // vCa, vCb, vCc
                        self.set_output(sig, 3+k, x[k]); // iLa, iLb, iLc
                    }
                }
            }
            OpCode::PotInv1F => {
                if x.len() >= 2 && self.n_out >= 2 {
                    self.set_output(sig, 0, x[1]); // vC
                    self.set_output(sig, 1, x[0]); // iL
                }
            }
            OpCode::EjeMecanico => {
                if x.len() >= 2 && self.n_out >= 2 {
                    self.set_output(sig, 0, x[0]); // wm
                    self.set_output(sig, 1, x[1]); // theta
                }
            }
            OpCode::Bateria => {
                self.out_bateria(sig, x);
            }
            OpCode::BateriaECM => {
                self.out_bateria_ecm(sig, x);
            }
            OpCode::CargaRL3F => {
                if x.len() >= 2 && self.n_out >= 3 {
                    self.set_output(sig, 0, x[0]); // ia
                    self.set_output(sig, 1, x[1]); // ib
                    self.set_output(sig, 2, -(x[0] + x[1])); // ic
                }
            }
            OpCode::Inductor => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::Capacitor => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::MasaTermica => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::EjeFlexible => {
                if x.len() >= 2 && self.n_out > 0 {
                    let (k, b) = (self.param[0], self.param[1]);
                    let w1 = if self.n_in >= 1 { self.get_input(sig, 0) } else { 0.0 };
                    let w2 = if self.n_in >= 2 { self.get_input(sig, 1) } else { 0.0 };
                    let torque = k*(x[0]-x[1]) + b*(w1 - w2);
                    self.set_output(sig, 0, torque);
                }
            }
            OpCode::Vehiculo => {
                self.out_vehiculo(sig, t, x);
            }
            OpCode::LimRapidez => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::MutualInductor => {
                if x.len() >= 2 && self.n_out >= 2 {
                    self.set_output(sig, 0, x[0]);
                    self.set_output(sig, 1, x[1]);
                }
            }
            // New Sources (outputs handled in eval_estatico)
            OpCode::SignalGenerator | OpCode::ChirpSignal | OpCode::RandomNumber | OpCode::UniformRandomNumber |
            OpCode::Clock | OpCode::DigitalClock | OpCode::CounterFreeRunning | OpCode::CounterLimited |
            OpCode::RepeatingSequence | OpCode::RepeatingSequenceInterpolated | OpCode::RepeatingSequenceStair |
            OpCode::Ground | OpCode::EnumeratedConstant | OpCode::WaveformGenerator | OpCode::FromFile |
            OpCode::FromWorkspace => {}
            // New Math Operations (outputs handled in eval_estatico)
            OpCode::Abs | OpCode::Bias | OpCode::MathFunction | OpCode::TrigonometricFunction |
            OpCode::RoundingFunction | OpCode::Sqrt | OpCode::MinMax | OpCode::MinMaxRunning |
            OpCode::Polynomial | OpCode::DotProduct | OpCode::MatrixMultiply | OpCode::CrossProduct |
            OpCode::HermitianTranspose | OpCode::Transpose | OpCode::MatrixConcatenate |
            OpCode::VectorConcatenate | OpCode::MatrixSum | OpCode::Reshape | OpCode::Squeeze |
            OpCode::PermuteDimensions | OpCode::ProductOfElements | OpCode::WeightedSampleTimeMath |
            OpCode::Divide => {}
            // New Continuous
            OpCode::StateSpace => {
                // y = C*x + D*u
                if self.n_param >= 4 && x.len() > 0 {
                    let n = self.param[0] as usize;
                    let p = self.param[1] as usize;
                    if self.n_param >= 2 + n*n + n*p + p*n {
                        let c_start = 2 + n*n + n*p;
                        let c: Vec<f64> = self.param[c_start..c_start+p*n].to_vec();
                        for i in 0..p.min(self.n_out) {
                            let mut sum = 0.0;
                            for j in 0..n {
                                sum += c[i*n + j] * x[j];
                            }
                            self.set_output(sig, i, sum);
                        }
                    }
                }
            }
            OpCode::DescriptorStateSpace => {
                // y = C*x + D*u
            }
            OpCode::ZeroPole => {
                // Zero-pole output
            }
            OpCode::TransportDelay => {
                // TransportDelay output: interpolate from circular buffer
                let delay = if self.n_param > 0 { self.param[0] } else { 0.0 };
                let buffer_size = self.state.len().saturating_sub(1);
                if buffer_size > 0 && self.n_in > 0 && self.n_out > 0 {
                    let head = self.state[0] as usize;
                    let delay_steps = (delay / dt).max(0.0);
                    let int_delay = delay_steps.floor() as usize;
                    let frac = delay_steps - int_delay as f64;
                    
                    let idx1 = (head + buffer_size - int_delay.min(buffer_size)) % buffer_size;
                    let idx2 = (head + buffer_size - (int_delay + 1).min(buffer_size)) % buffer_size;
                    
                    let val1 = self.state[idx1 + 1];
                    let val2 = self.state[idx2 + 1];
                    let out = val1 + frac * (val2 - val1);
                    
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::VariableTimeDelay => {
                // Variable time delay output
                let delay = if self.n_in > 1 { self.get_input(sig, 1).max(0.0) } else { 0.0 };
                let buffer_size = self.state.len().saturating_sub(1);
                if buffer_size > 0 && self.n_in > 0 && self.n_out > 0 {
                    let head = self.state[0] as usize;
                    let delay_steps = (delay / dt).max(0.0);
                    let int_delay = delay_steps.floor() as usize;
                    let frac = delay_steps - int_delay as f64;
                    
                    let idx1 = (head + buffer_size - int_delay.min(buffer_size)) % buffer_size;
                    let idx2 = (head + buffer_size - (int_delay + 1).min(buffer_size)) % buffer_size;
                    
                    let val1 = self.state[idx1 + 1];
                    let val2 = self.state[idx2 + 1];
                    let out = val1 + frac * (val2 - val1);
                    
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::VariableTransportDelay => {
                // Variable transport delay output (same as VariableTimeDelay)
                let delay = if self.n_in > 1 { self.get_input(sig, 1).max(0.0) } else { 0.0 };
                let buffer_size = self.state.len().saturating_sub(1);
                if buffer_size > 0 && self.n_in > 0 && self.n_out > 0 {
                    let head = self.state[0] as usize;
                    let delay_steps = (delay / dt).max(0.0);
                    let int_delay = delay_steps.floor() as usize;
                    let frac = delay_steps - int_delay as f64;
                    
                    let idx1 = (head + buffer_size - int_delay.min(buffer_size)) % buffer_size;
                    let idx2 = (head + buffer_size - (int_delay + 1).min(buffer_size)) % buffer_size;
                    
                    let val1 = self.state[idx1 + 1];
                    let val2 = self.state[idx2 + 1];
                    let out = val1 + frac * (val2 - val1);
                    
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::Derivative => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::SecondOrderIntegrator => {
                if x.len() >= 2 && self.n_out >= 2 {
                    self.set_output(sig, 0, x[0]);
                    self.set_output(sig, 1, x[1]);
                }
            }
            OpCode::FirstOrderHold => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            // New Discrete
            OpCode::UnitDelay => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::Delay => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::TappedDelay => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::ResettableDelay => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::VariableIntegerDelay => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::DiscreteTimeIntegrator => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::DiscreteTransferFcn => {
                // Discrete TF output
            }
            OpCode::DiscreteFilter => {
                // Discrete filter output
            }
            OpCode::DiscreteFIRFilter => {
                // Discrete FIR output
            }
            OpCode::DiscretePID => {
                if x.len() >= 3 && self.n_out > 0 {
                    let out = x[0] + x[1] + x[2];
                    self.set_output(sig, 0, out);
                }
            }
            OpCode::DiscreteStateSpace => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::DiscreteZeroPole => {
                // Discrete zero-pole output
            }
            OpCode::Difference => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::DiscreteDerivative => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::Memory => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::ZeroOrderHold => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::TransferFcnFirstOrder => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::TransferFcnLeadLag => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::TransferFcnRealZero => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            OpCode::PropagationDelay => {
                if x.len() > 0 && self.n_out > 0 {
                    self.set_output(sig, 0, x[0]);
                }
            }
            // New Discontinuities
            OpCode::DeadZone | OpCode::DeadZoneDynamic | OpCode::Backlash |
            OpCode::CoulombFriction | OpCode::Quantizer | OpCode::RateLimiterDynamic |
            OpCode::PWM | OpCode::VariablePulseGenerator | OpCode::WrapToZero |
            OpCode::HitCrossing | OpCode::SaturationDynamic => {}
            // New Logic & Bit Operations
            OpCode::BitwiseOperator | OpCode::BitClear | OpCode::BitSet |
            OpCode::BitToIntegerConverter | OpCode::IntegerToBitConverter |
            OpCode::ExtractBits | OpCode::ShiftArithmetic | OpCode::CombinatorialLogic |
            OpCode::CompareToConstant | OpCode::CompareToZero | OpCode::DetectChange |
            OpCode::DetectDecrease | OpCode::DetectFallNegative | OpCode::DetectFallNonpositive |
            OpCode::DetectIncrease | OpCode::DetectRiseNonnegative | OpCode::DetectRisePositive |
            OpCode::IntervalTest | OpCode::IntervalTestDynamic | OpCode::LogicalOperator => {}
            // New Signal Routing
            OpCode::Switch | OpCode::MultiportSwitch | OpCode::Merge | OpCode::Selector |
            OpCode::IndexVector | OpCode::ManualSwitch | OpCode::Goto | OpCode::From |
            OpCode::GotoTagVisibility | OpCode::BusCreator | OpCode::BusSelector |
            OpCode::BusAssignment | OpCode::DataStoreMemory | OpCode::DataStoreRead |
            OpCode::DataStoreWrite | OpCode::StateReader | OpCode::StateWriter |
            OpCode::ParameterWriter | OpCode::VariantSource | OpCode::VariantSink => {}
            // New Lookup Tables
            OpCode::DirectLookupTable | OpCode::InterpolationUsingPrelookup |
            OpCode::LookupTableDynamic | OpCode::Prelookup | OpCode::SineLookup => {}
            // New Sinks
            OpCode::ToWorkspace | OpCode::ToFile | OpCode::Outport |
            OpCode::Terminator | OpCode::StopSimulation | OpCode::Record => {}
            // New Matrix Operations
            OpCode::IdentityMatrix => {}
            // User-Defined Functions
            OpCode::MATLABFunction | OpCode::CFunction | OpCode::SFunction |
            OpCode::SimulinkFunction | OpCode::InterpretedMATLABFunction |
            OpCode::CCaller | OpCode::Level2SFunction => {}
            // Signal Attributes
            OpCode::DataTypeConversion | OpCode::DataTypeConversionInherited |
            OpCode::DataTypeDuplicate | OpCode::DataTypePropagation |
            OpCode::DataTypeScalingStrip | OpCode::RateTransition |
            OpCode::SignalConversion | OpCode::SignalSpecification |
            OpCode::UnitConversion | OpCode::Width | OpCode::Probe |
            OpCode::WeightedSampleTime => {}
            // Model Verification
            OpCode::Assertion | OpCode::CheckStaticRange | OpCode::CheckDynamicRange |
            OpCode::CheckDiscreteGradient | OpCode::CheckInputResolution |
            OpCode::CheckStaticGap | OpCode::CheckDynamicGap |
            OpCode::CheckStaticBound | OpCode::CheckDynamicBound => {}
            // Model-Wide Utilities
            OpCode::ModelInfo | OpCode::DocBlock | OpCode::BlockSupportTable => {}
            // DateTime
            OpCode::DateTimeClock | OpCode::DateTimeConverter => {}
            // String
            OpCode::StringConstant | OpCode::StringToASCII | OpCode::ASCIIToString |
            OpCode::ComposeString | OpCode::ScanString | OpCode::StringCompare |
            OpCode::StringConcatenate | OpCode::StringFind | OpCode::StringLength |
            OpCode::StringToDouble | OpCode::StringToSingle | OpCode::StringToEnum |
            OpCode::Substring | OpCode::ToString => {}
            // Dashboard
            OpCode::Knob | OpCode::Slider | OpCode::Gauge | OpCode::Lamp |
            OpCode::DashboardDisplay | OpCode::Button | OpCode::CallbackButton |
            OpCode::CircularGauge => {}
            // Additional Math
            OpCode::IncrementStoredInteger | OpCode::DecrementStoredInteger |
            OpCode::TransferFcnDirectFormII | OpCode::TransferFcnDirectFormIITranspose => {}
            // Messages & Events
            OpCode::Send | OpCode::Receive | OpCode::Queue |
            OpCode::MessageTriggeredSubsystem | OpCode::EventBasedSubsystem => {}
            _ => {}
        }
    }

    /// Discrete update (for discrete-time blocks)
    pub fn update(&mut self, sig: &mut [f64], t: f64, dt: f64) {
        // Check if it's time to update (for multirate)
        if self.ts > 1e-12 {
            if t < self.t_next_update - 1e-12 {
                return;
            }
            self.t_next_update += self.ts;
            if self.t_next_update < t {
                self.t_next_update = t + self.ts;
            }
        }

        match self.op {
            OpCode::TF => {
                let n = self.param[0] as usize;
                if n > 0 && self.state.len() >= 2*n {
                    let u = self.get_input(sig, 0);
                    let bd = &self.param[1..1+n+1];
                    let ad = &self.param[1+n+1..1+n+1+n];
                    
                    let mut y = bd[0]*u;
                    for k in 1..=n {
                        y += bd[k]*self.state[k-1] - ad[k-1]*self.state[n+k-1];
                    }
                    
                    // Shift input history
                    for k in (1..n).rev() {
                        self.state[k] = self.state[k-1];
                    }
                    self.state[0] = u;
                    
                    // Shift output history
                    for k in (n+1..2*n).rev() {
                        self.state[k] = self.state[k-1];
                    }
                    self.state[n] = y;
                    
                    if self.n_out > 0 {
                        self.set_output(sig, 0, y);
                    }
                }
            }
            OpCode::PID => {
                let e = self.get_input(sig, 0);
                let (kp, ki, kd, tf) = (self.param[0], self.param[1], self.param[2], self.param[3]);
                let (umin, umax) = (self.param[4], self.param[5]);
                
                let ud = (kd*(e - self.state[1]) + tf*self.state[2])/(tf + dt);
                let u = kp*e + ki*self.state[0] + ud;
                
                if !(u > umax && e > 0.0) && !(u < umin && e < 0.0) {
                    self.state[0] += dt*e;
                }
                self.state[1] = e;
                self.state[2] = ud;
                
                let u_clamped = u.clamp(umin, umax);
                if self.n_out > 0 {
                    self.set_output(sig, 0, u_clamped);
                }
            }
            OpCode::Relay => {
                let u = self.get_input(sig, 0);
                let (on, off, y_on, y_off) = (self.param[0], self.param[1], self.param[2], self.param[3]);
                if u >= on { self.state[0] = y_on; }
                else if u <= off { self.state[0] = y_off; }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::Retenedor => {
                let u = self.get_input(sig, 0);
                let enable = if self.n_in >= 2 { self.get_input(sig, 1) } else { 1.0 };
                if enable > 0.5 { self.state[0] = u; }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::Rele50 => {
                self.update_rele50(sig, dt);
            }
            OpCode::Rele51 => {
                self.update_rele51(sig, dt);
            }
            OpCode::Rele86 => {
                self.update_rele86(sig);
            }
            OpCode::PLL => {
                self.update_pll(sig, dt);
            }
            OpCode::PWM1F | OpCode::PWMSPWM | OpCode::PWMSVPWM => {
                self.update_pwm(sig, t);
            }
            OpCode::SrcCSV => {
                // CSV source update
            }
            OpCode::SrcTable => {
                // Table source update
            }
            OpCode::FalloProg | OpCode::FalloEvento => {
                // Fault update
            }
            OpCode::Disyuntor52 => {
                // Breaker update
            }
            OpCode::Interruptor => {
                // Switch update
            }
            // New Sources
            OpCode::SignalGenerator => {
                // Signal generator update
            }
            OpCode::ChirpSignal => {
                // Chirp update
            }
            OpCode::RandomNumber => {
                // Random number update
            }
            OpCode::UniformRandomNumber => {
                // Uniform random update
            }
            OpCode::Clock => {
                // Clock update
            }
            OpCode::DigitalClock => {
                // Digital clock update
            }
            OpCode::CounterFreeRunning => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                self.state[0] = (self.state[0] + 1.0) % ((1u64 << (self.param[0] as u32)) as f64);
            }
            OpCode::CounterLimited => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                let upper = self.param[0];
                self.state[0] = (self.state[0] + 1.0).min(upper);
            }
            OpCode::RepeatingSequence => {
                // Repeating sequence update
            }
            OpCode::RepeatingSequenceInterpolated => {
                // Repeating sequence interpolated update
            }
            OpCode::RepeatingSequenceStair => {
                // Repeating sequence stair update
            }
            OpCode::Ground => {}
            OpCode::EnumeratedConstant => {}
            OpCode::WaveformGenerator => {}
            OpCode::FromFile => {
                // CSV file update
            }
            OpCode::FromWorkspace => {
                // Workspace update
            }
            // New Math Operations (mostly static)
            OpCode::Abs | OpCode::Bias | OpCode::MathFunction | OpCode::TrigonometricFunction |
            OpCode::RoundingFunction | OpCode::Sqrt | OpCode::MinMax | OpCode::Polynomial |
            OpCode::DotProduct | OpCode::MatrixMultiply | OpCode::CrossProduct |
            OpCode::HermitianTranspose | OpCode::Transpose | OpCode::MatrixConcatenate |
            OpCode::VectorConcatenate | OpCode::MatrixSum | OpCode::Reshape | OpCode::Squeeze |
            OpCode::PermuteDimensions | OpCode::ProductOfElements | OpCode::WeightedSampleTimeMath |
            OpCode::Divide => {}
            OpCode::MinMaxRunning => {
                // Running min/max already in eval_estatico
            }
            // New Continuous (discrete updates)
            OpCode::StateSpace | OpCode::DescriptorStateSpace | OpCode::ZeroPole |
            OpCode::TransportDelay | OpCode::VariableTimeDelay | OpCode::VariableTransportDelay |
            OpCode::Derivative | OpCode::SecondOrderIntegrator | OpCode::FirstOrderHold => {}
            // New Discrete
            OpCode::UnitDelay => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 {
                    self.state[0] = self.get_input(sig, 0);
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::Delay => {
                if self.state.is_empty() { self.state = vec![0.0; self.param[0] as usize]; }
                let delay = self.param[0] as usize;
                if delay > 0 && self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    self.state.rotate_right(1);
                    self.state[0] = u;
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[delay.min(self.state.len()-1)]);
                }
            }
            OpCode::TappedDelay => {
                if self.state.is_empty() { self.state = vec![0.0; self.param[0] as usize]; }
                let delay = self.param[0] as usize;
                if delay > 0 && self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    self.state.rotate_right(1);
                    self.state[0] = u;
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[delay.min(self.state.len()-1)]);
                }
            }
            OpCode::ResettableDelay => {
                if self.state.is_empty() { self.state = vec![0.0; self.param[0] as usize]; }
                let delay = self.param[0] as usize;
                let reset = if self.n_in > 1 { self.get_input(sig, 1) > 0.5 } else { false };
                if reset {
                    self.state.fill(0.0);
                } else if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    self.state.rotate_right(1);
                    self.state[0] = u;
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[delay.min(self.state.len()-1)]);
                }
            }
            OpCode::VariableIntegerDelay => {
                if self.state.is_empty() { self.state = vec![0.0; 100]; }
                let delay = if self.n_in > 1 { self.get_input(sig, 1) as usize } else { 0 };
                if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    self.state.rotate_right(1);
                    self.state[0] = u;
                }
                if self.n_out > 0 {
                    let idx = delay.min(self.state.len() - 1);
                    self.set_output(sig, 0, self.state[idx]);
                }
            }
            OpCode::DiscreteTimeIntegrator => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    let method = if self.n_param > 0 { self.param[0] as i32 } else { 1 };
                    match method {
                        1 => self.state[0] += u * dt, // Forward Euler
                        2 => self.state[0] += u * dt, // Backward Euler (simplified)
                        3 => self.state[0] += u * dt, // Trapezoidal (simplified)
                        _ => self.state[0] += u * dt,
                    }
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::DiscreteTransferFcn => {
                let n = self.param[0] as usize;
                if n > 0 && self.state.len() >= 2*n {
                    let u = self.get_input(sig, 0);
                    let bd = &self.param[1..1+n+1];
                    let ad = &self.param[1+n+1..1+n+1+n];
                    
                    let mut y = bd[0]*u;
                    for k in 1..=n {
                        y += bd[k]*self.state[k-1] - ad[k-1]*self.state[n+k-1];
                    }
                    
                    for k in (1..n).rev() { self.state[k] = self.state[k-1]; }
                    self.state[0] = u;
                    for k in (n+1..2*n).rev() { self.state[k] = self.state[k-1]; }
                    self.state[n] = y;
                    
                    if self.n_out > 0 { self.set_output(sig, 0, y); }
                }
            }
            OpCode::DiscreteFilter => {
                // Similar to DiscreteTransferFcn
            }
            OpCode::DiscreteFIRFilter => {
                let n = self.param[0] as usize;
                if n > 0 && self.state.len() >= n {
                    let u = self.get_input(sig, 0);
                    let coeffs = &self.param[1..1+n];
                    self.state.rotate_right(1);
                    self.state[0] = u;
                    let mut y = 0.0;
                    for k in 0..n {
                        y += coeffs[k] * self.state[k];
                    }
                    if self.n_out > 0 { self.set_output(sig, 0, y); }
                }
            }
            OpCode::DiscretePID => {
                if self.state.len() >= 3 {
                    let e = self.get_input(sig, 0);
                    let (kp, ki, kd, tf) = (self.param[0], self.param[1], self.param[2], self.param[3]);
                    let (umin, umax) = (self.param[4], self.param[5]);
                    
                    let ud = (kd*(e - self.state[1]) + tf*self.state[2])/(tf + dt);
                    let u = kp*e + ki*self.state[0] + ud;
                    
                    if !(u > umax && e > 0.0) && !(u < umin && e < 0.0) {
                        self.state[0] += dt*e;
                    }
                    self.state[1] = e;
                    self.state[2] = ud;
                    
                    let u_clamped = u.clamp(umin, umax);
                    if self.n_out > 0 {
                        self.set_output(sig, 0, u_clamped);
                    }
                }
            }
            OpCode::DiscreteStateSpace => {
                // Discrete state-space update
            }
            OpCode::DiscreteZeroPole => {
                // Discrete zero-pole update
            }
            OpCode::Difference => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    let out = u - self.state[0];
                    self.state[0] = u;
                    if self.n_out > 0 { self.set_output(sig, 0, out); }
                }
            }
            OpCode::DiscreteDerivative => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    let out = (u - self.state[0]) / dt.max(1e-12);
                    self.state[0] = u;
                    if self.n_out > 0 { self.set_output(sig, 0, out); }
                }
            }
            OpCode::Memory => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 {
                    let enable = if self.n_in >= 2 { self.get_input(sig, 1) > 0.5 } else { true };
                    if enable { self.state[0] = self.get_input(sig, 0); }
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::ZeroOrderHold => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 && (self.ts > 0.0 || self.state[0].is_nan()) {
                    self.state[0] = self.get_input(sig, 0);
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::TransferFcnFirstOrder => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    let tau = if self.n_param > 0 { self.param[0] } else { 1.0 };
                    let a = dt / (tau + dt);
                    self.state[0] = self.state[0] * (1.0 - a) + u * a;
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::TransferFcnLeadLag => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    let (tau_n, tau_d) = (self.param[0], self.param[1]);
                    let a = dt / (tau_d + dt);
                    let b = tau_n / (tau_d + dt);
                    self.state[0] = self.state[0] * (1.0 - a) + u * (a + b);
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::TransferFcnRealZero => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    let z = self.param[0];
                    self.state[0] = self.state[0] + dt * z * u;
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::PropagationDelay => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 {
                    self.state[0] = self.get_input(sig, 0);
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            // New Discontinuities
            OpCode::DeadZone | OpCode::DeadZoneDynamic | OpCode::Backlash |
            OpCode::CoulombFriction | OpCode::Quantizer | OpCode::RateLimiterDynamic |
            OpCode::PWM | OpCode::VariablePulseGenerator | OpCode::WrapToZero |
            OpCode::HitCrossing | OpCode::SaturationDynamic => {}
            // New Logic & Bit Operations
            OpCode::BitwiseOperator | OpCode::BitClear | OpCode::BitSet |
            OpCode::BitToIntegerConverter | OpCode::IntegerToBitConverter |
            OpCode::ExtractBits | OpCode::ShiftArithmetic | OpCode::CombinatorialLogic |
            OpCode::CompareToConstant | OpCode::CompareToZero | OpCode::DetectChange |
            OpCode::DetectDecrease | OpCode::DetectFallNegative | OpCode::DetectFallNonpositive |
            OpCode::DetectIncrease | OpCode::DetectRiseNonnegative | OpCode::DetectRisePositive |
            OpCode::IntervalTest | OpCode::IntervalTestDynamic | OpCode::LogicalOperator => {}
            // New Signal Routing
            OpCode::Switch | OpCode::MultiportSwitch | OpCode::Merge | OpCode::Selector |
            OpCode::IndexVector | OpCode::ManualSwitch | OpCode::Goto | OpCode::From |
            OpCode::GotoTagVisibility | OpCode::BusCreator | OpCode::BusSelector |
            OpCode::BusAssignment | OpCode::DataStoreMemory | OpCode::DataStoreRead |
            OpCode::DataStoreWrite | OpCode::StateReader | OpCode::StateWriter |
            OpCode::ParameterWriter | OpCode::VariantSource | OpCode::VariantSink => {}
            // New Lookup Tables
            OpCode::DirectLookupTable | OpCode::InterpolationUsingPrelookup |
            OpCode::LookupTableDynamic | OpCode::Prelookup | OpCode::SineLookup => {}
            // New Sinks
            OpCode::ToWorkspace => {
                // To workspace update - record data
            }
            OpCode::ToFile => {
                // To file update - write data
            }
            OpCode::Outport => {}
            OpCode::Terminator => {}
            OpCode::StopSimulation => {}
            OpCode::Record => {
                // Record update
            }
            // New Matrix Operations
            OpCode::IdentityMatrix => {}
            // User-Defined Functions
            OpCode::MATLABFunction | OpCode::CFunction | OpCode::SFunction |
            OpCode::SimulinkFunction | OpCode::InterpretedMATLABFunction |
            OpCode::CCaller | OpCode::Level2SFunction => {}
            // Signal Attributes
            OpCode::DataTypeConversion | OpCode::DataTypeConversionInherited |
            OpCode::DataTypeDuplicate | OpCode::DataTypePropagation |
            OpCode::DataTypeScalingStrip | OpCode::RateTransition |
            OpCode::SignalConversion | OpCode::SignalSpecification |
            OpCode::UnitConversion | OpCode::Width | OpCode::Probe |
            OpCode::WeightedSampleTime => {}
            OpCode::RateTransition => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 && (self.ts > 0.0 || self.state[0].is_nan()) {
                    self.state[0] = self.get_input(sig, 0);
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            // Model Verification
            OpCode::Assertion | OpCode::CheckStaticRange | OpCode::CheckDynamicRange |
            OpCode::CheckDiscreteGradient | OpCode::CheckInputResolution |
            OpCode::CheckStaticGap | OpCode::CheckDynamicGap |
            OpCode::CheckStaticBound | OpCode::CheckDynamicBound => {}
            // Model-Wide Utilities
            OpCode::ModelInfo | OpCode::DocBlock | OpCode::BlockSupportTable => {}
            // DateTime
            OpCode::DateTimeClock | OpCode::DateTimeConverter => {}
            // String
            OpCode::StringConstant | OpCode::StringToASCII | OpCode::ASCIIToString |
            OpCode::ComposeString | OpCode::ScanString | OpCode::StringCompare |
            OpCode::StringConcatenate | OpCode::StringFind | OpCode::StringLength |
            OpCode::StringToDouble | OpCode::StringToSingle | OpCode::StringToEnum |
            OpCode::Substring | OpCode::ToString => {}
            // Dashboard
            OpCode::Knob | OpCode::Slider | OpCode::Gauge | OpCode::Lamp |
            OpCode::DashboardDisplay | OpCode::Button | OpCode::CallbackButton |
            OpCode::CircularGauge => {}
            // Additional Math
            OpCode::IncrementStoredInteger => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    self.state[0] += u;
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::DecrementStoredInteger => {
                if self.state.is_empty() { self.state = vec![0.0]; }
                if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    self.state[0] -= u;
                }
                if self.n_out > 0 {
                    self.set_output(sig, 0, self.state[0]);
                }
            }
            OpCode::TransferFcnDirectFormII => {
                // Direct Form II update
            }
            OpCode::TransferFcnDirectFormIITranspose => {
                // Direct Form II Transpose update
            }
            // Messages & Events
            OpCode::Send | OpCode::Receive | OpCode::Queue |
            OpCode::MessageTriggeredSubsystem | OpCode::EventBasedSubsystem => {}
            OpCode::TransportDelay => {
                // TransportDelay: circular buffer with linear interpolation
                let delay = if self.n_param > 0 { self.param[0] } else { 0.0 };
                let buffer_size = ((delay / dt).ceil() as usize).max(1);
                if self.state.is_empty() || self.state.len() != buffer_size + 1 {
                    // state[0] = head index, state[1..] = buffer
                    self.state = vec![0.0; buffer_size + 1];
                }
                if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    let head = self.state[0] as usize;
                    let next_head = (head + 1) % buffer_size;
                    self.state[next_head + 1] = u;
                    self.state[0] = next_head as f64;
                }
            }
            OpCode::VariableTimeDelay => {
                // Variable time delay: buffer with variable delay time
                let delay = if self.n_in > 1 { self.get_input(sig, 1).max(0.0) } else { 0.0 };
                let buffer_size = 1000; // Fixed max buffer
                if self.state.is_empty() || self.state.len() != buffer_size + 1 {
                    self.state = vec![0.0; buffer_size + 1];
                }
                if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    let head = self.state[0] as usize;
                    let next_head = (head + 1) % buffer_size;
                    self.state[next_head + 1] = u;
                    self.state[0] = next_head as f64;
                }
            }
            OpCode::VariableTransportDelay => {
                // Variable transport delay (same as VariableTimeDelay)
                let delay = if self.n_in > 1 { self.get_input(sig, 1).max(0.0) } else { 0.0 };
                let buffer_size = 1000;
                if self.state.is_empty() || self.state.len() != buffer_size + 1 {
                    self.state = vec![0.0; buffer_size + 1];
                }
                if self.n_in > 0 {
                    let u = self.get_input(sig, 0);
                    let head = self.state[0] as usize;
                    let next_head = (head + 1) % buffer_size;
                    self.state[next_head + 1] = u;
                    self.state[0] = next_head as f64;
                }
            }
            _ => {}
        }
    }

    // Machine derivatives
    fn deriv_pmac(&mut self, sig: &mut [f64], t: f64, x: &[f64], dx: &mut [f64]) {
        if x.len() < 4 { return; }
        let p = &self.param;
        let (rs, ld, lq, lam, p_poles, j, bm) = (p[0], p[1], p[2], p[3], p[4], p[5], p[6]);
        let ext = self.n_param > 7 && p[7] > 0.5;
        
        let (iqs, ids) = (x[0], x[1]);
        let wm = if ext { self.get_input(sig, 3) } else { x[2] };
        let the = if ext { (p_poles/2.0) * self.get_input(sig, 4) } else { x[3] };
        let we = (p_poles/2.0) * wm;
        
        let (va, vb, vc) = (self.get_input(sig, 0), self.get_input(sig, 1), self.get_input(sig, 2));
        let (al, be) = clarke(va, vb, vc);
        let (vd, vq) = park(al, be, the);
        
        // Saturation LUT
        let (lam_d, lds) = self.pmac_lut(ids);
        
        dx[0] = (vq - rs*iqs - we*lam_d) / lq;
        dx[1] = (vd - rs*ids + we*lq*iqs) / lds;
        
        if !ext {
            let tl = self.get_input(sig, 3);
            let te = 1.5 * (p_poles/2.0) * (lam_d*iqs - lq*iqs*ids);
            dx[2] = (te - tl - bm*wm) / j;
            dx[3] = we;
        }
    }

    fn pmac_lut(&self, ids: f64) -> (f64, f64) {
        let p = &self.param;
        if self.n_param < 9 {
            return (p[1]*ids + p[3], p[1]);
        }
        let n = p[8] as usize;
        let t = &p[9..9+2*n];
        if n < 2 { return (p[1]*ids + p[3], p[1]); }
        
        if ids <= t[0] {
            let s = (t[3] - t[1]) / (t[2] - t[0]);
            return (t[1] + s*(ids - t[0]), s);
        }
        
        for k in 0..n-1 {
            let (ia, fa) = (t[2*k], t[2*k+1]);
            let (ib, fb) = (t[2*k+2], t[2*k+3]);
            if ids <= ib {
                let s = (fb - fa) / (ib - ia);
                return (fa + s*(ids - ia), s);
            }
        }
        
        let (ia, fa) = (t[2*(n-2)], t[2*(n-2)+1]);
        let (ib, fb) = (t[2*(n-1)], t[2*(n-1)+1]);
        let s = (fb - fa) / (ib - ia);
        (fb + s*(ids - ib), s)
    }

    fn out_pmac(&mut self, sig: &mut [f64], x: &[f64]) {
        let p = &self.param;
        let rs = p[0];
        let ld = p[1];
        let lq = p[2];
        let lam = p[3];
        let p_poles = p[4];
        let ext = self.n_param > 7 && p[7] > 0.5;
        
        let (iqs, ids) = (x[0], x[1]);
        let wm = if ext { self.get_input(sig, 3) } else { x[2] };
        let the = if ext { (p_poles/2.0) * self.get_input(sig, 4) } else { x[3] };
        
        let (al, be) = inv_park(ids, iqs, the);
        let (ia, ib, ic) = inv_clarke(al, be);
        
        self.set_output(sig, 0, ia);
        self.set_output(sig, 1, ib);
        self.set_output(sig, 2, ic);
        self.set_output(sig, 3, iqs);
        self.set_output(sig, 4, ids);
        self.set_output(sig, 5, wm);
        self.set_output(sig, 6, the / (p_poles/2.0));
        self.set_output(sig, 7, the);
        
        let (lam_d, _) = self.pmac_lut(ids);
        let te = 1.5 * (p_poles/2.0) * (lam_d*iqs - lq*iqs*ids);
        self.set_output(sig, 8, te);
        
        let p_cu = 1.5 * rs * (iqs*iqs + ids*ids);
        if self.n_out > 9 { self.set_output(sig, 9, p_cu); }
    }

    fn deriv_induccion(&mut self, sig: &mut [f64], x: &[f64], dx: &mut [f64]) {
        if x.len() < 6 { return; }
        let p = &self.param;
        let (rs, rr, li00, li01, li11, wf, p_poles, j, bm) = (p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8]);
        let ext = self.n_param > 9 && p[9] > 0.5;
        
        let (lqs, lds, lqr, ldr) = (x[0], x[1], x[2], x[3]);
        let wm = if ext { self.get_input(sig, 3) } else { x[4] };
        let we = (p_poles/2.0) * wm;
        
        let (va, vb, vc) = (self.get_input(sig, 0), self.get_input(sig, 1), self.get_input(sig, 2));
        let (al, be) = clarke(va, vb, vc);
        let (vd, vq) = park(al, be, 0.0);
        
        let iqs = li00*lqs + li01*lqr;
        let iqr = li01*lqs + li11*lqr;
        let ids = li00*lds + li01*ldr;
        let idr = li01*lds + li11*ldr;
        
        dx[0] = vq - rs*iqs - wf*lds;
        dx[1] = vd - rs*ids + wf*lqs;
        dx[2] = -rr*iqr - (wf - we)*ldr;
        dx[3] = -rr*idr + (wf - we)*lqr;
        
        if !ext {
            let tl = self.get_input(sig, 3);
            let te = 1.5 * (p_poles/2.0) * (lds*iqs - lqs*ids);
            dx[4] = (te - tl - bm*wm) / j;
            dx[5] = wm;
        }
    }

    fn out_induccion(&mut self, sig: &mut [f64], x: &[f64]) {
        let p = &self.param;
        let p_poles = p[6];
        let rs = p[0];
        let rr = p[1];
        let li00 = p[2];
        let li01 = p[3];
        let li11 = p[4];
        let ext = self.n_param > 9 && p[9] > 0.5;
        
        let (lqs, lds, lqr, ldr) = (x[0], x[1], x[2], x[3]);
        let wm = if ext { self.get_input(sig, 3) } else { x[4] };
        let thr = if ext { self.get_input(sig, 4) } else { x[5] };
        
        let iqs = li00*x[0] + li01*x[2];
        let iqr = li01*x[0] + li11*x[2];
        let ids = li00*x[1] + li01*x[3];
        let idr = li01*x[1] + li11*x[3];
        
        let (al, be) = (ids, iqs);
        let (ia, ib, ic) = inv_clarke(al, be);
        
        self.set_output(sig, 0, ia);
        self.set_output(sig, 1, ib);
        self.set_output(sig, 2, ic);
        self.set_output(sig, 3, iqs);
        self.set_output(sig, 4, ids);
        self.set_output(sig, 5, wm);
        self.set_output(sig, 6, thr);
        self.set_output(sig, 7, 0.0);
        
        let te = 1.5 * (p_poles/2.0) * (lds*iqs - lqs*ids);
        self.set_output(sig, 8, te);
        
        let p_cu = 1.5 * (rs*(iqs*iqs+ids*ids) + rr*(iqr*iqr+idr*idr));
        if self.n_out > 9 { self.set_output(sig, 9, p_cu); }
        
        if self.n_out > 12 {
            let (alr, ber) = inv_park(idr, iqr, thr);
            let (iar, ibr, icr) = inv_clarke(alr, ber);
            self.set_output(sig, 10, iar);
            self.set_output(sig, 11, ibr);
            self.set_output(sig, 12, icr);
        }
    }

    fn deriv_sincrona(&mut self, sig: &mut [f64], x: &[f64], dx: &mut [f64]) {
        if x.len() < 8 { return; }
        let p = &self.param;
        let (rs, rfd, rkq1, rkq2, rkd, p_poles, j, bm) = (p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7]);
        let ext = self.n_param > 26 && p[26] > 0.5;
        
        let (lqs, lkq1, lkq2, lds, lfd, lkd) = (x[0], x[1], x[2], x[3], x[4], x[5]);
        let wm = if ext { self.get_input(sig, 4) } else { x[6] };
        let the = if ext { (p_poles/2.0) * self.get_input(sig, 5) } else { x[7] };
        let wr = (p_poles/2.0) * wm;
        
        let (va, vb, vc, vfd) = (
            self.get_input(sig, 0), self.get_input(sig, 1),
            self.get_input(sig, 2), self.get_input(sig, 3)
        );
        let (al, be) = clarke(va, vb, vc);
        let (vd, vq) = park(al, be, the);
        
        let liq = &p[8..17];
        let lid = &p[17..26];
        
        let iqs = liq[0]*lqs + liq[1]*lkq1 + liq[2]*lkq2;
        let ikq1 = liq[3]*lqs + liq[4]*lkq1 + liq[5]*lkq2;
        let ikq2 = liq[6]*lqs + liq[7]*lkq1 + liq[8]*lkq2;
        let ids = lid[0]*lds + lid[1]*lfd + lid[2]*lkd;
        let ifd = lid[3]*lds + lid[4]*lfd + lid[5]*lkd;
        let ikd = lid[6]*lds + lid[7]*lfd + lid[8]*lkd;
        
        dx[0] = vq - rs*iqs - wr*lds;
        dx[1] = -rkq1*ikq1;
        dx[2] = -rkq2*ikq2;
        dx[3] = vd - rs*ids + wr*lqs;
        dx[4] = vfd - rfd*ifd;
        dx[5] = -rkd*ikd;
        
        if !ext {
            let tl = self.get_input(sig, 4);
            let te = 1.5 * (p_poles/2.0) * (lds*iqs - lqs*ids);
            dx[6] = (te - tl - bm*wm) / j;
            dx[7] = wr;
        }
    }

    fn out_sincrona(&mut self, sig: &mut [f64], x: &[f64]) {
        let p = &self.param;
        let p_poles = p[5];
        let rs = p[0];
        let ext = self.n_param > 26 && p[26] > 0.5;
        
        let (lqs, lds) = (x[0], x[3]);
        let wm = if ext { self.get_input(sig, 4) } else { x[6] };
        let the = if ext { (p_poles/2.0) * self.get_input(sig, 5) } else { x[7] };
        
        let liq = &p[8..17];
        let lid = &p[17..26];
        
        let iqs = liq[0]*lqs + liq[1]*x[1] + liq[2]*x[2];
        let ids = lid[0]*lds + lid[1]*x[4] + lid[2]*x[5];
        
        let (al, be) = inv_park(ids, iqs, the);
        let (ia, ib, ic) = inv_clarke(al, be);
        
        self.set_output(sig, 0, ia);
        self.set_output(sig, 1, ib);
        self.set_output(sig, 2, ic);
        self.set_output(sig, 3, iqs);
        self.set_output(sig, 4, ids);
        self.set_output(sig, 5, wm);
        self.set_output(sig, 6, the / (p_poles/2.0));
        self.set_output(sig, 7, the);
        
        let te = 1.5 * (p_poles/2.0) * (lds*iqs - lqs*ids);
        self.set_output(sig, 8, te);
        
        let p_cu = 1.5 * rs * (iqs*iqs + ids*ids);
        if self.n_out > 9 { self.set_output(sig, 9, p_cu); }
    }

    fn deriv_cc(&mut self, sig: &mut [f64], x: &[f64], dx: &mut [f64]) {
        if x.len() < 4 { return; }
        let p = &self.param;
        let (ra, la, rf, lf, laf, j, bm) = (p[0], p[1], p[2], p[3], p[4], p[5], p[6]);
        let ext = self.n_param > 7 && p[7] > 0.5;
        
        let (ia, if_) = (x[0], x[1]);
        let wm = if ext { self.get_input(sig, 2) } else { x[2] };
        let (va, vf) = (self.get_input(sig, 0), self.get_input(sig, 1));
        let e = laf * if_ * wm;
        
        dx[0] = (va - ra*ia - e) / la;
        dx[1] = (vf - rf*if_) / lf;
        
        if !ext {
            let tl = self.get_input(sig, 2);
            let te = laf * if_ * ia;
            dx[2] = (te - tl - bm*wm) / j;
            dx[3] = wm;
        }
    }

    fn out_cc(&mut self, sig: &mut [f64], x: &[f64]) {
        let p = &self.param;
        let ext = self.n_param > 7 && p[7] > 0.5;
        let ra = p[0];
        let laf = p[4];
        let rf = p[2];
        
        let wm = if ext { self.get_input(sig, 2) } else { x[2] };
        
        self.set_output(sig, 0, x[0]); // ia
        self.set_output(sig, 1, x[1]); // if
        self.set_output(sig, 2, wm);
        self.set_output(sig, 3, if ext { self.get_input(sig, 3) } else { x[3] });
        
        let te = laf * x[1] * x[0];
        let e = laf * x[1] * wm;
        
        self.set_output(sig, 4, te);
        self.set_output(sig, 5, e);
        self.set_output(sig, 6, e + ra*x[0]);
        
        let p_cu = ra*x[0]*x[0] + rf*x[1]*x[1];
        if self.n_out > 7 { self.set_output(sig, 7, p_cu); }
    }

    fn deriv_dcpm(&mut self, sig: &mut [f64], x: &[f64], dx: &mut [f64]) {
        if x.len() < 3 { return; }
        let p = &self.param;
        let (ra, la, kt, j, bm) = (p[0], p[1], p[2], p[3], p[4]);
        let ext = self.n_param > 5 && p[5] > 0.5;
        
        let ia = x[0];
        let wm = if ext { self.get_input(sig, 1) } else { x[1] };
        let va = self.get_input(sig, 0);
        let e = kt * wm;
        
        dx[0] = (va - ra*ia - e) / la;
        
        if !ext {
            let tl = self.get_input(sig, 1);
            let te = kt * ia;
            dx[1] = (te - tl - bm*wm) / j;
            dx[2] = wm;
        }
    }

    fn out_dcpm(&mut self, sig: &mut [f64], x: &[f64]) {
        let p = &self.param;
        let ext = self.n_param > 5 && p[5] > 0.5;
        let ra = p[0];
        let kt = p[2];
        
        let wm = if ext { self.get_input(sig, 1) } else { x[1] };
        
        self.set_output(sig, 0, x[0]);
        self.set_output(sig, 1, wm);
        self.set_output(sig, 2, if ext { self.get_input(sig, 2) } else { x[2] });
        
        let te = kt * x[0];
        let e = kt * wm;
        
        self.set_output(sig, 3, te);
        self.set_output(sig, 4, e);
        self.set_output(sig, 5, e + ra*x[0]);
        
        let p_cu = ra*x[0]*x[0];
        if self.n_out > 6 { self.set_output(sig, 6, p_cu); }
    }

    // Power electronics
    fn deriv_dcdc(&mut self, sig: &mut [f64], x: &[f64], dx: &mut [f64]) {
        if x.len() < 2 { return; }
        let (l, c, r) = (self.param[0], self.param[1], self.param[2]);
        let (vin, d) = (self.get_input(sig, 0), self.get_input(sig, 1));
        let (il, vc) = (x[0], x[1]);
        
        match self.op {
            OpCode::PotBuck => {
                let vpol = d * vin;
                dx[0] = (vpol - vc) / l;
                dx[1] = (il - vc/r) / c;
            }
            OpCode::PotBoost => {
                let vpol = (1.0 - d) * vc;
                dx[0] = (vin - vpol) / l;
                dx[1] = ((1.0 - d)*il - vc/r) / c;
            }
            OpCode::PotBuckBoost => {
                let vpol = (1.0 - d) * vc;
                dx[0] = (d*vin - vpol) / l;
                dx[1] = ((1.0 - d)*il - vc/r) / c;
            }
            _ => {}
        }
    }

    fn deriv_rect3f(&mut self, sig: &mut [f64], x: &[f64], dx: &mut [f64]) {
        if x.is_empty() { return; }
        let (c, r, rint) = (self.param[0], self.param[1], self.param[2]);
        let (va, vb, vc) = (self.get_input(sig, 0), self.get_input(sig, 1), self.get_input(sig, 2));
        let vmax = va.max(vb).max(vc);
        let vmin = va.min(vb).min(vc);
        let vrec = vmax - vmin;
        let vcout = x[0];
        let ich = (vrec - vcout) / rint;
        dx[0] = (ich.max(0.0) - vcout/r) / c;
    }

    fn inv_vpole(&self, sig: &mut [f64], t: f64, k: usize, vdc: f64) -> f64 {
        let p = &self.param;
        let (f, fsw, m0, m1, tramp) = (p[0], p[1], p[2], p[3], p[4]);
        let conmutada = p[8] > 0.5;
        
        let mt = if tramp > 0.0 { 
            m0 + (m1 - m0) * (t / tramp).min(1.0) 
        } else { m1 };
        
        let w = 2.0 * PI * f;
        let th = w * t - (2.0 * PI / 3.0) * k as f64;
        let ref_ = mt * th.sin();
        
        if !conmutada {
            return 0.5 * vdc * ref_;
        }
        
        let tsw = 1.0 / fsw;
        let frac = (t % tsw) / tsw;
        let carr = if frac < 0.5 { -1.0 + 4.0*frac } else { 3.0 - 4.0*frac };
        
        if ref_ > carr { 0.5 * vdc } else { -0.5 * vdc }
    }

    fn deriv_inv3f(&mut self, sig: &mut [f64], t: f64, x: &[f64], dx: &mut [f64]) {
        if x.len() < 6 { return; }
        let (lf, cf, r) = (self.param[5], self.param[6], self.param[7]);
        let vdc = self.get_input(sig, 0);
        
        for k in 0..3 {
            let vp = self.inv_vpole(sig, t, k, vdc);
            dx[k] = (vp - x[3+k]) / lf;
            dx[3+k] = (x[k] - x[3+k]/r) / cf;
        }
    }

    fn inv1f_vpole(&self, sig: &mut [f64], t: f64, vdc: f64) -> f64 {
        let p = &self.param;
        let (f, fsw, m0, m1, tramp) = (p[0], p[1], p[2], p[3], p[4]);
        let conmutada = p[8] > 0.5;
        
        let mt = if tramp > 0.0 { 
            m0 + (m1 - m0) * (t / tramp).min(1.0) 
        } else { m1 };
        
        let ref_ = mt * (2.0 * PI * f * t).sin();
        
        if !conmutada {
            return 0.5 * vdc * ref_;
        }
        
        let tsw = 1.0 / fsw;
        let frac = (t % tsw) / tsw;
        let carr = if frac < 0.5 { -1.0 + 4.0*frac } else { 3.0 - 4.0*frac };
        
        if ref_ > carr { 0.5 * vdc } else { -0.5 * vdc }
    }

    fn deriv_inv1f(&mut self, sig: &mut [f64], t: f64, x: &[f64], dx: &mut [f64]) {
        if x.len() < 2 { return; }
        let (lf, cf, r) = (self.param[5], self.param[6], self.param[7]);
        let vdc = self.get_input(sig, 0);
        let vp = self.inv1f_vpole(sig, t, vdc);
        
        dx[0] = (vp - x[1]) / lf;
        dx[1] = (x[0] - x[1]/r) / cf;
    }

    fn deriv_eje(&mut self, sig: &mut [f64], x: &[f64], dx: &mut [f64]) {
        if x.len() < 2 { return; }
        let (j_eq, bm_eq) = (self.param[0], self.param[1]);
        let wm = x[0];
        let mut sum_te = 0.0;
        for i in 0..self.n_in - 1 {
            sum_te += self.get_input(sig, i);
        }
        let tl = self.get_input(sig, self.n_in - 1);
        dx[0] = (sum_te - tl - bm_eq*wm) / j_eq;
        dx[1] = wm;
    }

    // Battery models
    fn deriv_bateria(&mut self, sig: &mut [f64], x: &[f64], dx: &mut [f64]) {
        if x.len() < 2 { return; }
        let (e0, k, q, a, b, r, tau) = (self.param[0], self.param[1], self.param[2], self.param[3], self.param[4], self.param[5], self.param[6]);
        let eta_c = if self.n_param > 8 { self.param[8] } else { 1.0 };
        let hyst = self.n_param > 9 && self.param[9] > 0.5;
        let therm = self.n_param >= 14 && self.param[10] > 0.0;
        
        let i = self.get_input(sig, 0);
        let it = x[0];
        let if_ = x[1];
        
        let mut di = i / 3600.0;
        if i < 0.0 { di = i * eta_c / 3600.0; }
        
        if (it >= 0.9*q && di > 0.0) || (it <= 0.1*q && di < 0.0) { di = 0.0; }
        dx[0] = di;
        dx[1] = (i - if_) / tau;
        
        if hyst {
            dx[2] = b * i.abs() * (-x[2] + a);
        }
        
        if therm {
            let r_eff = r * (1.0 + self.param[12] * (x[3] - 25.0));
            dx[3] = (i*i*r_eff - (x[3] - self.param[13])/self.param[11]) / self.param[10];
        }
    }

    fn out_bateria(&mut self, sig: &mut [f64], x: &[f64]) {
        let (e0, k, q, a, b) = (self.param[0], self.param[1], self.param[2], self.param[3], self.param[4]);
        let (vcap, r) = (self.param[7], self.param[5]);
        let hyst = self.n_param > 9 && self.param[9] > 0.5;
        let therm = self.n_param >= 14 && self.param[10] > 0.0;
        
        let mut r_eff = r;
        if therm { r_eff = r * (1.0 + self.param[12] * (x[3] - 25.0)); }
        
        let i = self.get_input(sig, 0);
        let mut it = x[0].clamp(0.0, 0.9*q);
        let den1 = q - it;
        let den2 = (it - 0.1*q).max(1e-9*q);
        let if_ = x[1];
        let exp_h = if hyst { x[2] } else { a * (-b*it).exp() };
        
        let e = if if_ >= 0.0 {
            e0 - k*q*(it + if_)/den1 + exp_h
        } else {
            let mut e = e0 - k*q*if_/den2 - k*q*it/den1 + exp_h;
            if e > vcap { e = vcap; }
            e
        };
        
        if self.n_out > 0 { self.set_output(sig, 0, e - r_eff*i); }
        if self.n_out > 1 { self.set_output(sig, 1, 1.0 - it/q); }
        if self.n_out > 2 && therm { self.set_output(sig, 2, x[3]); }
    }

    fn deriv_bateria_ecm(&mut self, sig: &mut [f64], x: &[f64], dx: &mut [f64]) {
        if x.len() < 4 { return; }
        let p = &self.param;
        let (q_nom, r1, c1, r2, c2, n_p) = (p[0], p[5], p[6], p[7], p[8], p[10]);
        let n_ocv = p[11] as usize;
        let post = &p[12 + 2*n_ocv..];
        let (r_th, c_th, t_amb) = (post[6], post[7], post[8]);
        
        let i_load = self.get_input(sig, 0);
        let i_cell = i_load / n_p;
        
        dx[0] = -i_cell / (q_nom * 3600.0);
        dx[1] = (i_cell - x[1]/r1) / c1;
        dx[2] = (i_cell - x[2]/r2) / c2;
        
        let r0 = p[4];
        let mut p_loss = i_cell*i_cell*r0;
        if r1 > 1e-6 { p_loss += x[1]*x[1]/r1; }
        if r2 > 1e-6 { p_loss += x[2]*x[2]/r2; }
        let p_loss_pack = p_loss * p[9] * n_p;
        
        dx[3] = (p_loss_pack - (x[3] - t_amb)/r_th) / c_th;
    }

    fn out_bateria_ecm(&mut self, sig: &mut [f64], x: &[f64]) {
        let p = &self.param;
        let (r0, r1, r2) = (p[4], p[5], p[7]);
        let (n_s, n_p) = (p[9], p[10]);
        let n_ocv = p[11] as usize;
        let lut = &p[12..12+2*n_ocv];
        let post = &p[12+2*n_ocv..];
        
        let i_load = self.get_input(sig, 0);
        let i_cell = i_load / n_p;
        let soc = x[0].clamp(0.0, 1.0);
        
        // OCV lookup
        let ocv = if soc <= lut[0] { lut[1] }
            else if soc >= lut[2*(n_ocv-1)] { lut[2*(n_ocv-1)+1] }
            else {
                let mut lo = 0;
                let mut hi = n_ocv - 1;
                while hi - lo > 1 {
                    let mid = (lo + hi) / 2;
                    if lut[2*mid] <= soc { lo = mid; } else { hi = mid; }
                }
                let (s0, v0) = (lut[2*lo], lut[2*lo+1]);
                let (s1, v1) = (lut[2*(lo+1)], lut[2*(lo+1)+1]);
                if (s1 - s0).abs() < 1e-12 { v0 }
                else { v0 + (v1 - v0) * (soc - s0) / (s1 - s0) }
            };
        
        let v_cell = ocv - i_cell*r0 - x[1] - x[2];
        let v_term = v_cell * n_s;
        
        let mut p_loss = i_cell*i_cell*r0;
        if r1 > 1e-6 { p_loss += x[1]*x[1]/r1; }
        if r2 > 1e-6 { p_loss += x[2]*x[2]/r2; }
        let p_loss_pack = p_loss * n_s * n_p;
        
        let t = x[3];
        let (ichg_c, idch_c) = (post[0], post[1]);
        let (tmin_c, tmax_c, tmin_d, tmax_d) = (post[2], post[3], post[4], post[5]);
        
        let mut ichg_lim = ichg_c * n_p;
        let mut idch_lim = idch_c * n_p;
        
        if t < tmin_c || t > tmax_c || soc >= 1.0 { ichg_lim = 0.0; }
        if t < tmin_d || t > tmax_d || soc <= 0.0 { idch_lim = 0.0; }
        
        if self.n_out > 0 { self.set_output(sig, 0, v_term); }
        if self.n_out > 1 { self.set_output(sig, 1, soc); }
        if self.n_out > 2 { self.set_output(sig, 2, t); }
        if self.n_out > 3 { self.set_output(sig, 3, p_loss_pack); }
        if self.n_out > 4 { self.set_output(sig, 4, ichg_lim); }
        if self.n_out > 5 { self.set_output(sig, 5, idch_lim); }
    }

    fn deriv_carga_rl(&mut self, sig: &mut [f64], x: &[f64], dx: &mut [f64]) {
        if x.len() < 2 { return; }
        let (r, l) = (self.param[0], self.param[1]);
        let (va, vb, vc) = (self.get_input(sig, 0), self.get_input(sig, 1), self.get_input(sig, 2));
        let vn = (va + vb + vc) / 3.0;
        dx[0] = (va - vn - r*x[0]) / l;
        dx[1] = (vb - vn - r*x[1]) / l;
    }

    fn deriv_vehiculo(&mut self, sig: &mut [f64], t: f64, x: &[f64], dx: &mut [f64]) {
        if x.is_empty() { return; }
        let p = &self.param;
        let (mass, cd, a, crr, rho, g) = (p[0], p[1], p[2], p[3], p[4], p[5]);
        let (gr, rw, eff_g, eff_r) = (p[6], p[7], p[8], p[9]);
        
        let t_mot = if self.n_in >= 2 { self.get_input(sig, 1) } else { 0.0 };
        let grade = if self.n_in >= 3 { self.get_input(sig, 2) } else { 0.0 };
        let v = x[0];
        
        let eff = if t_mot >= 0.0 { eff_g } else { eff_r };
        let f_drive = t_mot * gr * eff / rw;
        let f_aero = 0.5 * rho * cd * a * v * v.abs();
        let sign_v = if v > 1e-3 { 1.0 } else if v < -1e-3 { -1.0 } else { 0.0 };
        let f_rod = mass * g * (crr * sign_v * grade.cos() + grade.sin());
        
        dx[0] = (f_drive - f_aero - f_rod) / mass;
        
        if v.abs() <= 1e-9 && dx[0] < 0.0 && f_drive >= -1e-9 && grade.abs() < 1e-9 {
            dx[0] = 0.0;
        }
    }

    fn out_vehiculo(&mut self, sig: &mut [f64], t: f64, x: &[f64]) {
        let p = &self.param;
        let (mass, cd, a, crr, rho, g) = (p[0], p[1], p[2], p[3], p[4], p[5]);
        let (gr, rw, eff) = (p[6], p[7], p[8]);
        
        let v = x[0];
        let omega_m = if self.n_in >= 1 { self.get_input(sig, 0) } else { 0.0 };
        let grade = if self.n_in >= 3 { self.get_input(sig, 2) } else { 0.0 };
        
        let f_aero = 0.5 * rho * cd * a * v * v.abs();
        let sign_v = if v > 1e-3 { 1.0 } else if v < -1e-3 { -1.0 } else { 0.0 };
        let f_rod = mass * g * (crr * sign_v * grade.cos() + grade.sin());
        let t_load = (f_aero + f_rod) * rw / (gr * eff);
        
        if self.n_out > 0 { self.set_output(sig, 0, t_load); }
        if self.n_out > 1 { self.set_output(sig, 1, v); }
        if self.n_out > 2 { self.set_output(sig, 2, v * 3.6); }
        if self.n_out > 3 { self.set_output(sig, 3, omega_m); }
        
        let v_ref = omega_m * rw / gr;
        let f_aero_ref = 0.5 * rho * cd * a * v_ref * v_ref.abs();
        let t_ff = (f_aero_ref + f_rod) * rw / (gr * eff);
        if self.n_out > 4 { self.set_output(sig, 4, t_ff); }
        if self.n_out > 5 { self.set_output(sig, 5, grade); }
        if self.n_out > 6 { self.set_output(sig, 6, v * gr / rw); }
    }

    // Protection relays
    fn update_rele50(&mut self, sig: &mut [f64], dt: f64) {
        let (ipu, tdel) = (self.param[0], self.param[1]);
        let u = self.get_input(sig, 0);
        let pickup = if u.abs() >= ipu { 1.0 } else { 0.0 };
        
        let mut tac = self.state[0];
        let mut trip = self.state[1];
        
        if pickup > 0.5 {
            tac += dt;
            if tac >= tdel { trip = 1.0; }
        } else {
            tac = 0.0;
        }
        
        self.state[0] = tac;
        self.state[1] = trip;
        
        if self.n_out > 0 { self.set_output(sig, 0, trip); }
        if self.n_out > 1 { self.set_output(sig, 1, pickup); }
        if self.n_out > 2 { self.set_output(sig, 2, tac); }
    }

    fn update_rele51(&mut self, sig: &mut [f64], dt: f64) {
        let (ipu, tds, a, b, p) = (self.param[0], self.param[1], self.param[2], self.param[3], self.param[4]);
        let disco_on = self.param[5] > 0.5;
        let u = self.get_input(sig, 0);
        let imag = u.abs();
        let pickup = if imag >= ipu { 1.0 } else { 0.0 };
        
        let mut disco = self.state[0];
        let mut trip = self.state[1];
        
        if pickup > 0.5 {
            let mm = imag / ipu;
            let mut ttrip = f64::INFINITY;
            if mm > 1.001 {
                let den = mm.powf(p) - 1.0;
                if den > 1e-12 {
                    ttrip = tds * (a/den + b);
                }
            }
            let tref = if ttrip < 1e-4 { 1e-4 } else { ttrip };
            disco += dt / tref;
            if disco >= 1.0 { disco = 1.0; trip = 1.0; }
        } else {
            if disco_on { disco -= dt/(tds*5.0); if disco < 0.0 { disco = 0.0; } }
            else { disco = 0.0; }
        }
        
        self.state[0] = disco;
        self.state[1] = trip;
        
        if self.n_out > 0 { self.set_output(sig, 0, trip); }
        if self.n_out > 1 { self.set_output(sig, 1, pickup); }
        if self.n_out > 2 { self.set_output(sig, 2, disco); }
    }

    fn update_rele86(&mut self, sig: &mut [f64]) {
        let u = self.get_input(sig, 0);
        let reset = if self.n_in >= 2 { self.get_input(sig, 1) } else { 0.0 };
        
        if u > 0.5 { self.state[0] = 1.0; }
        if reset > 0.5 { self.state[0] = 0.0; }
        
        if self.n_out > 0 { self.set_output(sig, 0, self.state[0]); }
    }

    fn update_pll(&mut self, sig: &mut [f64], dt: f64) {
        // Simplified PLL
        let (kp, ki) = (self.param[0], self.param[1]);
        let (vq, vd) = (self.get_input(sig, 0), self.get_input(sig, 1));
        
        let error = vq; // vq should be zero at lock
        self.state[0] += error * dt; // integral
        let w = kp*error + ki*self.state[0];
        self.state[1] += w * dt; // theta
        
        if self.n_out > 0 { self.set_output(sig, 0, w); }
        if self.n_out > 1 { self.set_output(sig, 1, self.state[1]); }
    }

    fn update_pwm(&mut self, sig: &mut [f64], t: f64) {
        // PWM update - generate carrier and compare
        let (fsw, m) = (self.param[0], self.get_input(sig, 0));
        let tsw = 1.0 / fsw;
        let frac = (t % tsw) / tsw;
        let carr = if frac < 0.5 { -1.0 + 4.0*frac } else { 3.0 - 4.0*frac };
        
        let out = if m > carr { 1.0 } else { 0.0 };
        if self.n_out > 0 { self.set_output(sig, 0, out); }
    }
}