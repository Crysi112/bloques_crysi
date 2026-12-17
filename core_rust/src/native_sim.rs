//! Native Rust simulation API for direct GUI integration
//!
//! Provides high-performance simulation by combining:
//! - Compiled graph for topological order, flat state arrays, fast scope lookup
//! - Exact PWM event handling (no edge aliasing)
//! - Direct memory access to results (Arc<SimulationResult>)
//! - Adaptive solvers (RK45) with NaN/Inf detection

use crate::{Bloque, Modelo, OpCode, CompiledGraph, SimError, SimResult, mna_netlist::{MnaRuntime, compile_from_json, is_mna_block, validate_runtime}, solver::{integrate_euler, integrate_rk4, integrate_trapezoidal, integrate_rk45, check_finite, SolverConfig, IntegrationMethod}};
use std::collections::HashMap;
use std::sync::{Arc, atomic::{AtomicUsize, AtomicBool, Ordering}};
use std::thread;

/// Simulation result containing time vector and recorded signals
#[derive(Debug, Clone)]
pub struct SimulationResult {
    pub time: Vec<f64>,
    pub signals: HashMap<String, Vec<f64>>, // scope_name -> signal data
}

/// Configuration for native simulation
#[derive(Debug, Clone)]
pub struct SimConfig {
    pub dt: f64,
    pub t_final: f64,
    pub method: i32, // 0 = Euler, 1 = RK4
    pub num_samples: Option<usize>,
    pub record_scopes: bool,
}

impl Default for SimConfig {
    fn default() -> Self {
        Self {
            dt: 1e-4,
            t_final: 2.0,
            method: 0,
            num_samples: None,
            record_scopes: true,
        }
    }
}

/// Progress and cancellation state
pub struct SimControl {
    pub progress: AtomicUsize,
    pub total_steps: AtomicUsize,
    pub cancelled: AtomicBool,
}

impl SimControl {
    pub fn new(total_steps: usize) -> Self {
        Self {
            progress: AtomicUsize::new(0),
            total_steps: AtomicUsize::new(total_steps),
            cancelled: AtomicBool::new(false),
        }
    }

    pub fn increment(&self) {
        self.progress.fetch_add(1, Ordering::Relaxed);
    }

    pub fn get_progress(&self) -> (usize, usize) {
        (self.progress.load(Ordering::Relaxed), self.total_steps.load(Ordering::Relaxed))
    }

    pub fn cancel(&self) {
        self.cancelled.store(true, Ordering::Relaxed);
    }

    pub fn is_cancelled(&self) -> bool {
        self.cancelled.load(Ordering::Relaxed)
    }
}

/// High-performance simulation engine
pub struct NativeSimulator {
    modelo: Modelo,
    graph: CompiledGraph,
    scope_indices: Vec<(String, usize)>, // (scope_name, signal_index)
    config: SimConfig,
    control: Arc<SimControl>,
    flat_states: Vec<f64>, // Pre-allocated flat state array for cache efficiency
    // Electrical networks extracted from Power-port connections.
    mna: Vec<MnaRuntime>,
}

impl NativeSimulator {
    /// Create a new simulator from GUI model JSON
    pub fn from_gui_model(model_json: &str, config: SimConfig) -> SimResult<Self> {
        let model: serde_json::Value = serde_json::from_str(model_json)
            .map_err(|e| SimError::InvalidParameter(format!("JSON parse error: {}", e)))?;
        
        let mut modelo = Modelo::new(
            64, // n_bloques
            256, // n_sig
            0,   // n_alg
            10,  // max_iter
            1e-6, // tol
            1.0,  // w_opt
            config.method,
            config.t_final,
            config.dt,
        );
        
        let scope_indices = Self::build_model_from_json(&mut modelo, &model)?;

        // SimConfig is authoritative: never inherit dt/t_final from the serialized
        // model JSON (it may carry stale values such as 1e-4). num_samples is
        // likewise taken from config in run().
        modelo.t_fin = config.t_final;
        modelo.dt = config.dt;
        
        // Build compiled graph for topological execution order and flat state array
        let mut graph = CompiledGraph::from_model(&mut modelo)
            .map_err(|e| SimError::InvalidParameter(format!("Graph compilation failed: {}", e)))?;

        // Extract the electrical network from Power-port connections.
        let mna = compile_from_json(model_json, &modelo, config.method)
            .map_err(|e| SimError::MnaError(format!("MNA netlist compilation failed: {}", e)))?;
        for rt in &mna {
            validate_runtime(rt)
                .map_err(|e| SimError::MnaError(format!("MNA validation failed: {}", e)))?;
        }

        // MNA components are solved by the electrical network, not by the signal
        // graph. Remove them from every signal execution phase so they cannot
        // integrate duplicate state or overwrite measured signals.
        let mna_idx: Vec<usize> = modelo
            .bloques
            .iter()
            .enumerate()
            .filter(|(_, b)| matches!(b.op, OpCode::Resistencia | OpCode::Inductor | OpCode::Capacitor | OpCode::Diodo | OpCode::Interruptor | OpCode::VCVS | OpCode::VCCS))
            .map(|(i, _)| i)
            .collect();
        let keep = |v: &mut Vec<usize>| v.retain(|i| !mna_idx.contains(i));
        keep(&mut graph.init_steps);
        keep(&mut graph.static_eval_steps);
        keep(&mut graph.deriv_steps);
        keep(&mut graph.update_steps);
        keep(&mut graph.out_steps);
        keep(&mut graph.continuous_blocks);

        // Pre-allocate flat state array
        let flat_states = vec![0.0; graph.n_states];

        let n_steps = (config.t_final / config.dt).ceil() as usize;
        let control = Arc::new(SimControl::new(n_steps));

        Ok(Self {
            modelo,
            graph,
            scope_indices,
            config,
            control,
            flat_states,
            mna,
        })
    }
    
    /// Get control handle for progress/cancellation
    pub fn control(&self) -> Arc<SimControl> {
        self.control.clone()
    }

    /// Build the model from GUI JSON format
    fn build_model_from_json(modelo: &mut Modelo, json: &serde_json::Value) -> SimResult<Vec<(String, usize)>> {
        let blocks = json.get("blocks").or_else(|| json.get("bloques"))
            .ok_or_else(|| SimError::InvalidParameter("Missing 'blocks' or 'bloques'".into()))?
            .as_array()
            .ok_or_else(|| SimError::InvalidParameter("'blocks' must be an array".into()))?;
        
        let connections = json.get("connections").or_else(|| json.get("conexiones"))
            .ok_or_else(|| SimError::InvalidParameter("Missing 'connections' or 'conexiones'".into()))?
            .as_array()
            .ok_or_else(|| SimError::InvalidParameter("'connections' must be an array".into()))?;
        
        // Map block UUID to block index
        let mut block_id_to_idx = HashMap::new();
        // Map block index -> port UUID -> port index
        let mut block_port_uuid_to_idx: Vec<HashMap<String, usize>> = Vec::new();
        // Track number of input ports per block (for GUI port index -> block port index conversion)
        let mut block_num_input_ports: Vec<usize> = Vec::new();
        let mut block_names = Vec::new();
        let mut scope_indices = Vec::new();
        let mut signal_counter = 0;
        
        // First pass: create all blocks and build port UUID mappings
        for (idx, block) in blocks.iter().enumerate() {
            let block_type = block.get("block_type").or_else(|| block.get("tipo"))
                .and_then(|v| v.as_str())
                .ok_or_else(|| SimError::InvalidParameter("Block missing 'block_type'".into()))?;
            
            let name = block.get("name").or_else(|| block.get("nombre"))
                .and_then(|v| v.as_str())
                .unwrap_or("unnamed");
            
            let params = block.get("params").or_else(|| block.get("params"))
                .and_then(|v| v.as_object())
                .map(|obj| obj.iter().map(|(k, v)| (k.clone(), v.clone())).collect::<HashMap<_, _>>())
                .unwrap_or_default();
            
            let block_id = block.get("id").and_then(|v| v.as_str()).unwrap_or("");
            block_id_to_idx.insert(block_id.to_string(), idx);
            block_names.push(name.to_string());
            
            // Build port UUID -> port index mapping from the block's ports array
            // Also count input ports for index conversion
            let mut port_uuid_to_idx = HashMap::new();
            let mut num_input_ports = 0;
            if let Some(ports) = block.get("ports").and_then(|v| v.as_array()) {
                for (port_idx, port) in ports.iter().enumerate() {
                    if let Some(port_id) = port.get("id").and_then(|v| v.as_str()) {
                        port_uuid_to_idx.insert(port_id.to_string(), port_idx);
                    }
                    // Count input ports for index conversion
                    if let Some(dir) = port.get("dir").and_then(|v| v.as_str()) {
                        if dir == "Input" {
                            num_input_ports += 1;
                        }
                    }
                }
            }
            block_port_uuid_to_idx.push(port_uuid_to_idx);
            block_num_input_ports.push(num_input_ports);
            
            // Create block based on type
            let (op, n_in, n_out, n_state, param_vec) = Self::block_type_to_rust(block_type, &params)?;
            let num_field = |keys: &[&str]| -> Option<f64> {
                for key in keys {
                    if let Some(v) = params.get(*key).and_then(|v| v.as_f64()) {
                        return Some(v);
                    }
                    if let Some(v) = block.get(*key).and_then(|v| v.as_f64()) {
                        return Some(v);
                    }
                }
                None
            };
            let ts = num_field(&["Ts", "ts", "sample_time"]).unwrap_or(0.0);
            let t_offset = num_field(&["t_offset"]).unwrap_or(0.0);
            
            // Pre-allocate in_idx/out_idx with correct size to avoid index out of bounds
            let mut bloque = Bloque::new(
                op,
                n_in,
                vec![-1; n_in], // in_idx initialized with -1 sentinel
                n_out,
                vec![-1; n_out], // out_idx initialized with -1 sentinel
                param_vec.len(),
                param_vec,
                n_state,
                modelo.dt,
                ts,
                t_offset,
            );
            
            // Assign signal indices for inputs/outputs
            let in_start = signal_counter;
            for i in 0..n_in {
                bloque.in_idx[i] = (in_start + i) as i64;
            }
            signal_counter += n_in;
            
            let out_start = signal_counter;
            for i in 0..n_out {
                bloque.out_idx[i] = (out_start + i) as i64;
            }
            signal_counter += n_out;
            
            modelo.add_bloque(bloque);
        }
        
        // Resize signal array
        modelo.sig = vec![0.0; signal_counter];
        
        // Second pass: connect blocks using port UUID to index mapping (GUI format) 
        // or numeric port indices (legacy/test format)
        for conn in connections {
            let from_block = conn.get("from_block").or_else(|| conn.get("de"))
                .and_then(|v| v.as_str())
                .ok_or_else(|| SimError::InvalidParameter("Connection missing 'from_block'".into()))?;
            let to_block = conn.get("to_block").or_else(|| conn.get("a"))
                .and_then(|v| v.as_str())
                .ok_or_else(|| SimError::InvalidParameter("Connection missing 'to_block'".into()))?;
            
            let from_idx = block_id_to_idx.get(from_block).ok_or_else(|| SimError::InvalidParameter(format!("From block '{}' not found", from_block)))?;
            let to_idx = block_id_to_idx.get(to_block).ok_or_else(|| SimError::InvalidParameter(format!("To block '{}' not found", to_block)))?;

            // Try to get port as UUID (GUI format) first, then as number (legacy/test format)
            let from_port_val = conn.get("from_port").or_else(|| conn.get("de"))
                .ok_or_else(|| SimError::InvalidParameter("Connection missing 'from_port'".into()))?;
            let to_port_val = conn.get("to_port").or_else(|| conn.get("a"))
                .ok_or_else(|| SimError::InvalidParameter("Connection missing 'to_port'".into()))?;

            // Determine port index for from_block and track format
            let (from_port_idx, from_is_gui) = if let Some(port_uuid) = from_port_val.as_str() {
                // GUI format: UUID string
                let idx = *block_port_uuid_to_idx[*from_idx].get(port_uuid)
                    .ok_or_else(|| SimError::InvalidParameter(format!("From port '{}' not found on block '{}'", port_uuid, from_block)))?;
                (idx, true)
            } else if let Some(port_num) = from_port_val.as_u64() {
                // Legacy/test format: numeric index (already block port index)
                (port_num as usize, false)
            } else {
                return Err(SimError::InvalidParameter("Connection 'from_port' must be string (UUID) or number".into()));
            };

            // Determine port index for to_block and track format
            let (to_port_idx, to_is_gui) = if let Some(port_uuid) = to_port_val.as_str() {
                // GUI format: UUID string
                let idx = *block_port_uuid_to_idx[*to_idx].get(port_uuid)
                    .ok_or_else(|| SimError::InvalidParameter(format!("To port '{}' not found on block '{}'", port_uuid, to_block)))?;
                (idx, true)
            } else if let Some(port_num) = to_port_val.as_u64() {
                // Legacy/test format: numeric index (already block port index)
                (port_num as usize, false)
            } else {
                return Err(SimError::InvalidParameter("Connection 'to_port' must be string (UUID) or number".into()));
            };

            // Power ports of electrical components (and Ground connections) are solved
            // by the MNA netlist, not by the signal graph. Signal ports on MNA blocks
            // (e.g., CurrentMeasurement.y -> Scope, PWM -> MOSFET.G) are still wired.
            let from_type = blocks[*from_idx].get("block_type").and_then(|v| v.as_str()).unwrap_or("");
            let to_type = blocks[*to_idx].get("block_type").and_then(|v| v.as_str()).unwrap_or("");
            if is_mna_block(from_type) || is_mna_block(to_type) {
                let port_is_power = |bi: usize, pi: usize| -> bool {
                    blocks[bi].get("ports").and_then(|v| v.as_array())
                        .and_then(|a| a.get(pi))
                        .and_then(|p| p.get("port_type"))
                        .and_then(|v| v.as_str()) == Some("Power")
                };
                // Only skip if BOTH ports are Power (electrical connection).
                // Signal ports on MNA blocks (e.g., PWM->MOSFET.G) must still be wired.
                if port_is_power(*from_idx, from_port_idx) && port_is_power(*to_idx, to_port_idx) {
                    continue;
                }
            }
            
            // Convert GUI port index to block port index (only for GUI format)
            // GUI ports array includes both inputs and outputs; block only has separate in_idx/out_idx
            let from_output_idx = if from_is_gui {
                let from_num_inputs = block_num_input_ports[*from_idx];
                if from_port_idx >= from_num_inputs {
                    from_port_idx - from_num_inputs
                } else {
                    // This is an input port on the source block - invalid for output connection
                    continue;
                }
            } else {
                // Legacy format: from_port_idx is already the output port index
                from_port_idx
            };
            
            let to_input_idx = if to_is_gui {
                let to_num_inputs = block_num_input_ports[*to_idx];
                if to_port_idx < to_num_inputs {
                    to_port_idx
                } else {
                    // This is an output port on the target block - invalid for input connection
                    continue;
                }
            } else {
                // Legacy format: to_port_idx is already the input port index
                to_port_idx
            };
            
            // Update the signal indices to connect blocks
            if let Some(from_bloque) = modelo.bloques.get(*from_idx) {
                if from_output_idx < from_bloque.out_idx.len() {
                    let source_sig = from_bloque.out_idx[from_output_idx] as usize;
                    if let Some(to_bloque) = modelo.bloques.get_mut(*to_idx) {
                        if to_input_idx < to_bloque.in_idx.len() {
                            to_bloque.in_idx[to_input_idx] = source_sig as i64;
                        }
                    }
                }
            }
        }
        
        // Third pass: capture scope signal indices AFTER connections are wired
        for (idx, bloque) in modelo.bloques.iter().enumerate() {
            // Check if this block is a Scope (OpCode::Gain used as pass-through for Scope)
            if bloque.op == OpCode::Gain && bloque.param.len() == 1 && bloque.param[0] == 1.0 && bloque.n_in == 1 && bloque.n_out == 1 {
                if bloque.in_idx[0] >= 0 && idx < block_names.len() {
                    scope_indices.push((block_names[idx].clone(), bloque.in_idx[0] as usize));
                }
            }
        }
        
        Ok(scope_indices)
    }
    
    /// Map GUI block type to Rust OpCode and parameters
    fn block_type_to_rust(block_type: &str, params: &HashMap<String, serde_json::Value>) -> SimResult<(OpCode, usize, usize, usize, Vec<f64>)> {
        let get_f64 = |params: &HashMap<String, serde_json::Value>, key: &str, default: f64| -> f64 {
            params.get(key).and_then(|v| v.as_f64()).unwrap_or(default)
        };
        let get_f64_req = |params: &HashMap<String, serde_json::Value>, key: &str| -> SimResult<f64> {
            params.get(key).and_then(|v| v.as_f64())
                .ok_or_else(|| SimError::InvalidParameter(format!("Required parameter '{}' missing for block type '{}'", key, block_type)))
        };
        
        match block_type {
            // Sources
            "Constant" => {
                let value = get_f64(params, "value", 0.0);
                Ok((OpCode::SrcConst, 0, 1, 0, vec![value]))
            }
            "Step" => {
                let (value, t_step, t0) = (
                    get_f64(params, "value", 1.0),
                    get_f64(params, "step_time", 1.0),
                    get_f64(params, "initial_time", 0.0),
                );
                Ok((OpCode::SrcStep, 0, 1, 0, vec![value, t_step, t0]))
            }
            "Sine Wave" | "Sine" => {
                let (amp, freq, phase, offset) = (
                    get_f64(params, "amplitude", 1.0),
                    get_f64(params, "frequency", 1.0),
                    get_f64(params, "phase", 0.0),
                    get_f64(params, "offset", 0.0),
                );
                Ok((OpCode::SrcSin, 0, 1, 0, vec![amp, freq, phase, offset]))
            }
            "Ramp" => {
                let (slope, t0, t1) = (
                    get_f64(params, "slope", 1.0),
                    get_f64(params, "start_time", 0.0),
                    get_f64(params, "end_time", 1.0),
                );
                Ok((OpCode::SrcRamp, 0, 1, 0, vec![slope, t0, t1]))
            }
            "Pulse Generator" | "Pulse" => {
                let (amp, period, duty, phase) = (
                    get_f64(params, "amplitude", 1.0),
                    get_f64(params, "period", 1.0),
                    get_f64(params, "duty_cycle", 0.5),
                    get_f64(params, "phase_delay", 0.0),
                );
                Ok((OpCode::PulsoRect, 0, 1, 0, vec![amp, period, duty, phase]))
            }
            "ThreePhaseSource" => {
                let (amp, freq, phase) = (
                    get_f64(params, "amplitude", 1.0),
                    get_f64(params, "frequency", 1.0),
                    get_f64(params, "phase", 0.0),
                );
                // SrcTrif expects 5 params: amp, freq, phase_a, phase_b, phase_c
                // Default to balanced 3-phase: 0, -120°, +120°
                let phase_a = phase;
                let phase_b = phase - 2.0 * std::f64::consts::PI / 3.0;
                let phase_c = phase + 2.0 * std::f64::consts::PI / 3.0;
                Ok((OpCode::SrcTrif, 0, 3, 0, vec![amp, freq, phase_a, phase_b, phase_c]))
            }
            "SignalGenerator" => {
                let (waveform, amp, freq, phase, offset) = (
                    get_f64(params, "waveform", 0.0), // 0=sine, 1=square, 2=sawtooth
                    get_f64(params, "amplitude", 1.0),
                    get_f64(params, "frequency", 1.0),
                    get_f64(params, "phase", 0.0),
                    get_f64(params, "offset", 0.0),
                );
                Ok((OpCode::SignalGenerator, 0, 1, 1, vec![waveform, amp, freq, phase, offset]))
            }
            "Chirp" => {
                let (f0, f1, t1, amp) = (
                    get_f64(params, "f0", 1.0),
                    get_f64(params, "f1", 10.0),
                    get_f64(params, "t1", 1.0),
                    get_f64(params, "amplitude", 1.0),
                );
                Ok((OpCode::ChirpSignal, 0, 1, 1, vec![f0, f1, t1, amp]))
            }
            "RandomNumber" => {
                let (mean, variance, seed) = (
                    get_f64(params, "mean", 0.0),
                    get_f64(params, "variance", 1.0),
                    get_f64(params, "seed", 0.0) as i64,
                );
                Ok((OpCode::RandomNumber, 0, 1, 0, vec![mean, variance, seed as f64]))
            }
            "UniformRandom" => {
                let (min, max, seed) = (
                    get_f64(params, "min", 0.0),
                    get_f64(params, "max", 1.0),
                    get_f64(params, "seed", 0.0) as i64,
                );
                Ok((OpCode::UniformRandomNumber, 0, 1, 0, vec![min, max, seed as f64]))
            }
            "Clock" => {
                Ok((OpCode::Clock, 0, 1, 0, vec![]))
            }
            "DigitalClock" => {
                Ok((OpCode::DigitalClock, 0, 1, 0, vec![]))
            }
            "CounterFreeRunning" => {
                Ok((OpCode::CounterFreeRunning, 0, 1, 0, vec![]))
            }
            "CounterLimited" => {
                let max = get_f64(params, "max", 10.0);
                Ok((OpCode::CounterLimited, 0, 1, 0, vec![max]))
            }
            "RepeatingSequence" => {
                let time_vec = params.get("time").and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_f64()).collect::<Vec<_>>())
                    .unwrap_or(vec![0.0, 1.0]);
                let val_vec = params.get("values").and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_f64()).collect::<Vec<_>>())
                    .unwrap_or(vec![0.0, 1.0]);
                let mut param = vec![time_vec.len() as f64];
                param.extend(time_vec);
                param.extend(val_vec);
                Ok((OpCode::RepeatingSequence, 0, 1, 0, param))
            }
            "Ground" => {
                Ok((OpCode::Ground, 0, 1, 0, vec![0.0]))
            }
            
            // Math Operations
            "Gain" => {
                let k = get_f64(params, "gain", 1.0);
                Ok((OpCode::Gain, 1, 1, 0, vec![k]))
            }
            "Sum" => {
                let n_in = get_f64(params, "num_inputs", 2.0) as usize;
                // signs parameter: array of +1/-1 for each input, default all +1
                let signs = params.get("signs").and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_f64()).collect::<Vec<_>>())
                    .unwrap_or_else(|| vec![1.0; n_in]);
                // Sum block expects param[i] = sign for input i
                Ok((OpCode::Sum, n_in, 1, 0, signs))
            }
            "Product" => {
                Ok((OpCode::Multiplicador, 2, 1, 0, vec![]))
            }
            "Divide" => {
                Ok((OpCode::Divide, 2, 1, 0, vec![]))
            }
            "Abs" => {
                Ok((OpCode::Abs, 1, 1, 0, vec![]))
            }
            "MathFunction" => {
                let func = get_f64(params, "function", 0.0) as i32; // 0=exp, 1=log, 2=sin, 3=cos, etc.
                Ok((OpCode::MathFunction, 1, 1, 0, vec![func as f64]))
            }
            "Trigonometric" => {
                let func = get_f64(params, "function", 0.0) as i32;
                Ok((OpCode::TrigonometricFunction, 1, 1, 0, vec![func as f64]))
            }
            "Rounding" => {
                let func = get_f64(params, "function", 0.0) as i32;
                Ok((OpCode::RoundingFunction, 1, 1, 0, vec![func as f64]))
            }
            "Sqrt" => {
                Ok((OpCode::Sqrt, 1, 1, 0, vec![]))
            }
            "MinMax" => {
                let func = get_f64(params, "function", 0.0) as i32; // 0=min, 1=max
                Ok((OpCode::MinMax, 2, 1, 0, vec![func as f64]))
            }
            "Polynomial" => {
                let coeffs = params.get("coefficients").and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_f64()).collect::<Vec<_>>())
                    .unwrap_or(vec![1.0, 0.0]);
                let mut param = vec![coeffs.len() as f64 - 1.0];
                param.extend(coeffs);
                Ok((OpCode::Polynomial, 1, 1, 0, param))
            }
            "DotProduct" => {
                Ok((OpCode::DotProduct, 2, 1, 0, vec![]))
            }
            "MatrixMultiply" => {
                Ok((OpCode::MatrixMultiply, 2, 1, 0, vec![]))
            }
            "Transpose" => {
                Ok((OpCode::Transpose, 1, 1, 0, vec![]))
            }
            
            // Nonlinear
            "Saturation" => {
                let (min, max) = (
                    get_f64(params, "lower_limit", -1.0),
                    get_f64(params, "upper_limit", 1.0),
                );
                Ok((OpCode::Saturar, 1, 1, 0, vec![min, max]))
            }
            "DeadZone" => {
                let (low, high) = (
                    get_f64(params, "lower_limit", -0.5),
                    get_f64(params, "upper_limit", 0.5),
                );
                Ok((OpCode::DeadZone, 1, 1, 0, vec![low, high]))
            }
            "Backlash" => {
                let (width, initial) = (
                    get_f64(params, "width", 1.0),
                    get_f64(params, "initial_output", 0.0),
                );
                Ok((OpCode::Backlash, 1, 1, 1, vec![width, initial]))
            }
            "Quantizer" => {
                let interval = get_f64(params, "interval", 1.0);
                Ok((OpCode::Quantizer, 1, 1, 0, vec![interval]))
            }
            "Relay" => {
                let (on, off) = (
                    get_f64(params, "on_value", 1.0),
                    get_f64(params, "off_value", 0.0),
                );
                Ok((OpCode::Relay, 1, 1, 1, vec![on, off]))
            }
            "RateLimiter" => {
                let (rising, falling) = (
                    get_f64(params, "rising_slew", 1.0),
                    get_f64(params, "falling_slew", 1.0),
                );
                Ok((OpCode::LimRapidez, 1, 1, 1, vec![rising, falling]))
            }
            
            // Continuous
            "Integrator" => {
                Ok((OpCode::Integrador, 1, 1, 1, vec![]))
            }
            "TransferFcn" | "Transfer Fcn" => {
                let num = params.get("numerator").and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_f64()).collect::<Vec<_>>())
                    .unwrap_or(vec![1.0]);
                let den = params.get("denominator").and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_f64()).collect::<Vec<_>>())
                    .unwrap_or(vec![1.0, 1.0]);
                let n = num.len().max(den.len()) - 1;
                let mut param = vec![n as f64];
                param.extend(num);
                param.extend(den);
                Ok((OpCode::TF, 1, 1, 2 * n, param))
            }
            "StateSpace" => {
                // A, B, C, D matrices flattened
                let n = get_f64(params, "states", 1.0) as usize;
                let m = get_f64(params, "inputs", 1.0) as usize;
                let p = get_f64(params, "outputs", 1.0) as usize;
                // Parameters would be A(n*n), B(n*m), C(p*n), D(p*m)
                // For now, return placeholder
                Ok((OpCode::StateSpace, m, p, n, vec![]))
            }
            "ZeroPole" => {
                let num = params.get("numerator").and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_f64()).collect::<Vec<_>>())
                    .unwrap_or(vec![1.0]);
                let den = params.get("denominator").and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_f64()).collect::<Vec<_>>())
                    .unwrap_or(vec![1.0]);
                let n = num.len().max(den.len()) - 1;
                let mut param = vec![n as f64];
                param.extend(num);
                param.extend(den);
                Ok((OpCode::ZeroPole, 1, 1, 2 * n, param))
            }
            "Derivative" => {
                Ok((OpCode::Derivative, 1, 1, 0, vec![]))
            }
            "SecondOrderIntegrator" => {
                Ok((OpCode::SecondOrderIntegrator, 2, 2, 2, vec![]))
            }
            "TransportDelay" => {
                let delay = get_f64(params, "delay", 1.0);
                Ok((OpCode::TransportDelay, 1, 1, 1, vec![delay]))
            }
            
            // Discrete
            "UnitDelay" => {
                let initial = get_f64(params, "initial_condition", 0.0);
                Ok((OpCode::UnitDelay, 1, 1, 1, vec![initial]))
            }
            "DiscreteTransferFcn" => {
                let num = params.get("numerator").and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_f64()).collect::<Vec<_>>())
                    .unwrap_or(vec![1.0]);
                let den = params.get("denominator").and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_f64()).collect::<Vec<_>>())
                    .unwrap_or(vec![1.0, 1.0]);
                let n = num.len().max(den.len()) - 1;
                let mut param = vec![n as f64];
                param.extend(num);
                param.extend(den);
                Ok((OpCode::DiscreteTransferFcn, 1, 1, n, param))
            }
            "DiscreteFilter" => {
                let num = params.get("numerator").and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_f64()).collect::<Vec<_>>())
                    .unwrap_or(vec![1.0]);
                let den = params.get("denominator").and_then(|v| v.as_array())
                    .map(|a| a.iter().filter_map(|x| x.as_f64()).collect::<Vec<_>>())
                    .unwrap_or(vec![1.0, 1.0]);
                let n = num.len().max(den.len()) - 1;
                let mut param = vec![n as f64];
                param.extend(num);
                param.extend(den);
                Ok((OpCode::DiscreteFilter, 1, 1, n, param))
            }
            "DiscretePID" => {
                let (kp, ki, kd, tf, ts) = (
                    get_f64(params, "kp", 1.0),
                    get_f64(params, "ki", 0.0),
                    get_f64(params, "kd", 0.0),
                    get_f64(params, "tf", 0.01),
                    get_f64(params, "sample_time", 0.01),
                );
                Ok((OpCode::DiscretePID, 1, 1, 2, vec![kp, ki, kd, tf, ts]))
            }
            "Memory" => {
                let initial = get_f64(params, "initial_condition", 0.0);
                Ok((OpCode::Retenedor, 1, 1, 1, vec![initial]))
            }
            "ZeroOrderHold" => {
                Ok((OpCode::ZeroOrderHold, 1, 1, 0, vec![]))
            }
            
            // Electrical Machines
            "DCMachine" => {
                let (ra, la, lf, k, j, b) = (
                    get_f64(params, "Ra", 0.1),
                    get_f64(params, "La", 0.01),
                    get_f64(params, "Lf", 0.1),
                    get_f64(params, "K", 1.0),
                    get_f64(params, "J", 0.01),
                    get_f64(params, "B", 0.001),
                );
                // MaqCC params: [ra, la, rf, lf, laf, j, bm]
                // rf (field resistance) not provided, use default 100.0
                // laf (mutual inductance) = K
                Ok((OpCode::MaqCC, 3, 4, 4, vec![ra, la, 100.0, lf, k, j, b]))
            }
            "SyncMachine" => {
                let (rs, ld, lq, lam, p_poles, j, b) = (
                    get_f64(params, "Rs", 0.01),
                    get_f64(params, "Ld", 0.001),
                    get_f64(params, "Lq", 0.001),
                    get_f64(params, "Lambda", 0.1),
                    get_f64(params, "p_poles", 2.0),
                    get_f64(params, "J", 0.1),
                    get_f64(params, "B", 0.01),
                );
                Ok((OpCode::MaqSincrona, 6, 5, 5, vec![rs, ld, lq, lam, p_poles, j, b]))
            }
            "InductionMachine" => {
                let (rs, rr, ls, lr, lm, p_poles, j, b) = (
                    get_f64(params, "Rs", 0.1),
                    get_f64(params, "Rr", 0.05),
                    get_f64(params, "Ls", 0.01),
                    get_f64(params, "Lr", 0.01),
                    get_f64(params, "Lm", 0.005),
                    get_f64(params, "p_poles", 2.0),
                    get_f64(params, "J", 0.1),
                    get_f64(params, "B", 0.01),
                );
                Ok((OpCode::MaqInduccion, 6, 5, 5, vec![rs, rr, ls, lr, lm, p_poles, j, b]))
            }
            "PMSM" => {
                let (rs, ld, lq, lam, p_poles, j, b) = (
                    get_f64(params, "Rs", 0.01),
                    get_f64(params, "Ld", 0.001),
                    get_f64(params, "Lq", 0.001),
                    get_f64(params, "Lambda", 0.1),
                    get_f64(params, "p_poles", 4.0),
                    get_f64(params, "J", 0.1),
                    get_f64(params, "B", 0.01),
                );
                Ok((OpCode::MaqPmac, 6, 5, 5, vec![rs, ld, lq, lam, p_poles, j, b]))
            }
            
            // Power Electronics
            "BuckConverter" => {
                let (l, c, r, fsw) = (
                    get_f64(params, "L", 1e-3).max(get_f64(params, "l", 1e-3)),
                    get_f64(params, "C", 1e-4).max(get_f64(params, "c", 1e-4)),
                    get_f64(params, "R", 10.0).max(get_f64(params, "r", 10.0)),
                    get_f64(params, "fsw", 10000.0).max(get_f64(params, "f_sw", 10000.0)),
                );
                Ok((OpCode::PotBuck, 2, 2, 2, vec![l, c, r, fsw]))
            }
            "BoostConverter" => {
                let (l, c, r, fsw) = (
                    get_f64(params, "L", 1e-3).max(get_f64(params, "l", 1e-3)),
                    get_f64(params, "C", 1e-4).max(get_f64(params, "c", 1e-4)),
                    get_f64(params, "R", 10.0).max(get_f64(params, "r", 10.0)),
                    get_f64(params, "fsw", 10000.0).max(get_f64(params, "f_sw", 10000.0)),
                );
                Ok((OpCode::PotBoost, 2, 2, 2, vec![l, c, r, fsw]))
            }
            "BuckBoostConverter" => {
                let (l, c, r, fsw) = (
                    get_f64(params, "L", 1e-3).max(get_f64(params, "l", 1e-3)),
                    get_f64(params, "C", 1e-4).max(get_f64(params, "c", 1e-4)),
                    get_f64(params, "R", 10.0).max(get_f64(params, "r", 10.0)),
                    get_f64(params, "fsw", 10000.0).max(get_f64(params, "f_sw", 10000.0)),
                );
                Ok((OpCode::PotBuckBoost, 2, 2, 2, vec![l, c, r, fsw]))
            }
            "ThreePhaseRectifier" => {
                let (c, r, rint) = (
                    get_f64(params, "C", 1e-4).max(get_f64(params, "c", 1e-4)),
                    get_f64(params, "R", 10.0).max(get_f64(params, "r", 10.0)),
                    get_f64(params, "Rint", 1e-3).max(get_f64(params, "r_int", 1e-3)),
                );
                // PotRect3F params: [C, R, rint], n_out=2 (vdc, idc)
                Ok((OpCode::PotRect3F, 3, 2, 1, vec![c, r, rint]))
            }
            "ThreePhaseInverter" => {
                let (lf, cf, r, f, fsw, m, tramp) = (
                    get_f64(params, "Lf", 1e-3).max(get_f64(params, "l_f", 1e-3)),
                    get_f64(params, "Cf", 1e-4).max(get_f64(params, "c_f", 1e-4)),
                    get_f64(params, "R", 10.0).max(get_f64(params, "r", 10.0)),
                    get_f64(params, "frequency", 50.0).max(get_f64(params, "f", 50.0)),
                    get_f64(params, "fsw", 10000.0).max(get_f64(params, "f_sw", 10000.0)),
                    get_f64(params, "modulation_index", 0.8).max(get_f64(params, "m", 0.8)),
                    get_f64(params, "tramp", 0.0).max(get_f64(params, "t_ramp", 0.0)),
                );
                // PotInv3F params: [f, fsw, m0, m1, tramp, lf, cf, r, conmutada]
                Ok((OpCode::PotInv3F, 1, 6, 6, vec![f, fsw, m, m, tramp, lf, cf, r, 1.0]))
            }
            "SinglePhaseInverter" => {
                let (lf, cf, r, f, fsw, m, tramp) = (
                    get_f64(params, "Lf", 1e-3).max(get_f64(params, "l_f", 1e-3)),
                    get_f64(params, "Cf", 1e-4).max(get_f64(params, "c_f", 1e-4)),
                    get_f64(params, "R", 10.0).max(get_f64(params, "r", 10.0)),
                    get_f64(params, "frequency", 50.0).max(get_f64(params, "f", 50.0)),
                    get_f64(params, "fsw", 10000.0).max(get_f64(params, "f_sw", 10000.0)),
                    get_f64(params, "modulation_index", 0.8).max(get_f64(params, "m", 0.8)),
                    get_f64(params, "tramp", 0.0).max(get_f64(params, "t_ramp", 0.0)),
                );
                // PotInv1F params similar
                Ok((OpCode::PotInv1F, 1, 2, 2, vec![f, fsw, m, m, tramp, lf, cf, r, 1.0]))
            }
            "Transformer" => {
                let (n1, n2, lm, r1, r2) = (
                    get_f64(params, "n1", 1.0),
                    get_f64(params, "n2", 1.0),
                    get_f64(params, "Lm", 0.1),
                    get_f64(params, "R1", 0.01),
                    get_f64(params, "R2", 0.01),
                );
                Ok((OpCode::Transformador, 2, 2, 0, vec![n1, n2, lm, r1, r2]))
            }
            "MOSFET" => {
                let ron = get_f64(params, "ron", 0.01).max(get_f64(params, "Ron", 0.01));
                let roff = get_f64(params, "roff", 1e6).max(get_f64(params, "Roff", 1e6));
                // OpCode::Interruptor = 40, 3 inputs (D, S, G), 1 output (I), 0 states
                Ok((OpCode::Interruptor, 3, 1, 0, vec![ron, roff]))
            }
            "Diode" => {
                let vf = get_f64(params, "vf", 0.7).max(get_f64(params, "Vf", 0.7));
                let ron = get_f64(params, "ron", 0.01).max(get_f64(params, "Ron", 0.01));
                let roff = get_f64(params, "roff", 1e6).max(get_f64(params, "Roff", 1e6));
                // OpCode::Diodo = 41, 2 inputs (A, K), 1 output (I), 0 states
                Ok((OpCode::Diodo, 2, 1, 0, vec![vf, ron, roff]))
            }
            
            // Passive components
            "Resistor" => {
                let r = get_f64(params, "R", 1.0).max(get_f64(params, "r", 1.0));
                Ok((OpCode::Resistencia, 2, 1, 0, vec![r]))
            }
            "Inductor" => {
                let l = get_f64(params, "L", 1e-3).max(get_f64(params, "l", 1e-3));
                Ok((OpCode::Inductor, 2, 1, 1, vec![l]))
            }
            "Capacitor" => {
                let c = get_f64(params, "C", 1e-6).max(get_f64(params, "c", 1e-6));
                Ok((OpCode::Capacitor, 2, 1, 1, vec![c]))
            }
            
            // Control
            "PID" => {
                let (kp, ki, kd, tf, umin, umax) = (
                    get_f64(params, "kp", 1.0),
                    get_f64(params, "ki", 0.0),
                    get_f64(params, "kd", 0.0),
                    get_f64(params, "tf", 0.01),
                    get_f64(params, "lower_limit", -f64::INFINITY),
                    get_f64(params, "upper_limit", f64::INFINITY),
                );
                Ok((OpCode::PID, 1, 1, 3, vec![kp, ki, kd, tf, umin, umax]))
            }
            "Scope" => {
                Ok((OpCode::Gain, 1, 1, 0, vec![1.0])) // Pass-through for recording
            }
            "Display" => {
                Ok((OpCode::Gain, 1, 1, 0, vec![1.0]))
            }
            
            // Signal Routing
            "Mux" => {
                let n = get_f64(params, "num_inputs", 2.0) as usize;
                Ok((OpCode::Mux, n, 1, 0, vec![]))
            }
            "Demux" => {
                let n = get_f64(params, "num_outputs", 2.0) as usize;
                Ok((OpCode::Demux, 1, n, 0, vec![]))
            }
            "Switch" => {
                Ok((OpCode::Switch, 3, 1, 0, vec![]))
            }
            "MultiportSwitch" => {
                let n = get_f64(params, "num_inputs", 2.0) as usize;
                Ok((OpCode::MultiportSwitch, n + 1, 1, 0, vec![]))
            }
            "Merge" => {
                let n = get_f64(params, "num_inputs", 2.0) as usize;
                Ok((OpCode::Merge, n, 1, 0, vec![]))
            }
            "Selector" => {
                let idx = get_f64(params, "index", 0.0) as usize;
                Ok((OpCode::Selector, 1, 1, 0, vec![idx as f64]))
            }
            "BusCreator" => {
                let n = get_f64(params, "num_inputs", 2.0) as usize;
                Ok((OpCode::BusCreator, n, 1, 0, vec![]))
            }
            "BusSelector" => {
                let idx = get_f64(params, "index", 0.0) as usize;
                Ok((OpCode::BusSelector, 1, 1, 0, vec![idx as f64]))
            }
            
            // Measurements
            "PowerMeter" => {
                Ok((OpCode::MedidorPotencia, 6, 4, 0, vec![]))
            }
            "VoltageMeasurement" => {
                Ok((OpCode::VCVS, 2, 1, 0, vec![]))
            }
            "CurrentMeasurement" => {
                Ok((OpCode::VCCS, 2, 1, 0, vec![]))
            }
            
            // Protection
            "OvercurrentRelay" => {
                let (pickup, time_dial, curve) = (
                    get_f64(params, "pickup", 1.0),
                    get_f64(params, "time_dial", 1.0),
                    get_f64(params, "curve_type", 0.0),
                );
                Ok((OpCode::Rele51, 1, 1, 2, vec![pickup, time_dial, curve]))
            }
            "DifferentialRelay" => {
                Ok((OpCode::Rele86, 2, 1, 1, vec![])) // Lockout relay
            }
            "DistanceRelay" => {
                Ok((OpCode::Rele46, 4, 1, 2, vec![])) // Negative sequence overcurrent
            }
            "CircuitBreaker" => {
                Ok((OpCode::Disyuntor52, 1, 1, 1, vec![]))
            }
            
            // Battery/Solar
            "BatteryECM" => {
                let (capacity, r0, r1, c1, r2, c2, v_nom) = (
                    get_f64(params, "capacity", 10.0),
                    get_f64(params, "R0", 0.01),
                    get_f64(params, "R1", 0.02),
                    get_f64(params, "C1", 100.0),
                    get_f64(params, "R2", 0.05),
                    get_f64(params, "C2", 500.0),
                    get_f64(params, "V_nom", 3.7),
                );
                Ok((OpCode::BateriaECM, 1, 1, 4, vec![capacity, r0, r1, c1, r2, c2, v_nom]))
            }
            "SolarPanel" => {
                let (isc, voc, imp, vmp, n_series, n_parallel) = (
                    get_f64(params, "Isc", 5.0),
                    get_f64(params, "Voc", 20.0),
                    get_f64(params, "Imp", 4.5),
                    get_f64(params, "Vmp", 17.0),
                    get_f64(params, "N_series", 1.0),
                    get_f64(params, "N_parallel", 1.0),
                );
                Ok((OpCode::PanelSolar, 2, 1, 0, vec![isc, voc, imp, vmp, n_series, n_parallel]))
            }
            
            // Logic
            "LogicalOperator" => {
                let op = get_f64(params, "operator", 0.0) as i32; // 0=AND, 1=OR, 2=NOT, etc.
                Ok((OpCode::Logico, 2, 1, 0, vec![op as f64]))
            }
            "RelationalOperator" => {
                let op = get_f64(params, "operator", 0.0) as i32;
                Ok((OpCode::Relacional, 2, 1, 0, vec![op as f64]))
            }
            
            // Other
            "Subsystem" => {
                Err(SimError::InvalidParameter("Subsystem blocks must be flattened before simulation".into()))
            }
            "Inport" => {
                // Inport doesn't exist as OpCode, use SrcConst as placeholder
                Err(SimError::InvalidParameter("Inport blocks must be resolved before simulation".into()))
            }
            "Outport" => {
                Ok((OpCode::Outport, 1, 0, 0, vec![]))
            }
            "Terminator" => {
                Ok((OpCode::Terminator, 1, 0, 0, vec![]))
            }
            "Goto" => {
                Err(SimError::InvalidParameter("Goto blocks must be resolved before simulation".into()))
            }
            "From" => {
                Err(SimError::InvalidParameter("From blocks must be resolved before simulation".into()))
            }
            
            _ => Err(SimError::InvalidParameter(format!("Unknown block type: '{}'. Add mapping in block_type_to_rust()", block_type))),
        }
    }

    /// Execute MNA systems and write their measurements back to the signal graph.
    fn execute_mna_step(&mut self, dt: f64) -> SimResult<()> {
        for rt in &mut self.mna {
            // Reuse the tested MNABlock solver through a lightweight synthetic
            // block: in_idx points at the real signal indices (source values and
            // gate drives), state holds the MNA unknowns.
            let in_idx: Vec<i64> = rt.input_sigs.iter().map(|&s| s as i64).collect();
            let mut tmp = Bloque::new(
                OpCode::MNA,
                in_idx.len(),
                in_idx,
                0,
                Vec::new(),
                0,
                Vec::new(),
                rt.block.nx,
                dt,
                0.0,
                0.0,
            );
            tmp.state = rt.state.clone();

            rt.block.update(&mut self.modelo, &mut tmp);
            rt.state = tmp.state;

            for &(sig, n1, n2) in &rt.voltage_outputs {
                let v = rt.state.get(n1).copied().unwrap_or(0.0)
                    - rt.state.get(n2).copied().unwrap_or(0.0);
                if sig < self.modelo.sig.len() {
                    self.modelo.sig[sig] = v;
                }
            }
            for &(sig, idx) in &rt.current_outputs {
                let i = rt.state.get(idx).copied().unwrap_or(0.0);
                if sig < self.modelo.sig.len() {
                    self.modelo.sig[sig] = i;
                }
            }
            if std::env::var("MNA_DEBUG").is_ok() {
                let k = (self.modelo.t / dt) as i64;
                if k % 1000 == 0 {
                    eprintln!("t={:.4e} state={:?} sigs={:?}", self.modelo.t, rt.state,
                        rt.input_sigs.iter().map(|&s| self.modelo.sig.get(s).copied().unwrap_or(f64::NAN)).collect::<Vec<_>>());
                }
            }
        }
        Ok(())
    }


    /// Execute one simulation step with both signal graph and MNA
    fn execute_step_with_mna(&mut self, solver_config: &SolverConfig, method: IntegrationMethod, dt: f64) -> SimResult<()> {
        let t = self.modelo.t;
        
        // Phase 1: StaticEval for signal blocks (provides control signals to MNA)
        for &idx in &self.graph.static_eval_steps {
            self.modelo.bloques[idx].eval_estatico(&mut self.modelo.sig, t, dt);
        }
        
        // Phase 2: Execute MNA (reads control signals, writes measurements)
        self.execute_mna_step(dt)?;
        
        // Phase 3: Update phase (discrete blocks)
        for &idx in &self.graph.update_steps {
            self.modelo.bloques[idx].update(&mut self.modelo.sig, t, dt);
        }
        
        // Phase 4: Deriv/Integration phase (continuous blocks)
        if !self.graph.continuous_blocks.is_empty() {
            let mut state_idx = 0;
            let mut block_state_idx = Vec::new();
            for &idx in &self.graph.continuous_blocks {
                let bloque = &self.modelo.bloques[idx];
                self.modelo.int_x[state_idx..state_idx + bloque.n_state].copy_from_slice(&bloque.state);
                block_state_idx.push((state_idx, bloque.n_state, idx));
                state_idx += bloque.n_state;
            }
            
            let bloques = &mut self.modelo.bloques;
            let sig = &mut self.modelo.sig;
            let int_x = &mut self.modelo.int_x;
            let int_dx = &mut self.modelo.int_dx;
            
            match method {
                IntegrationMethod::Euler => {
                    integrate_euler(bloques, sig, t, dt, int_x, int_dx, &block_state_idx);
                }
                IntegrationMethod::RK4 => {
                    integrate_rk4(bloques, sig, t, dt, int_x, &block_state_idx);
                }
                IntegrationMethod::Trapezoidal => {
                    integrate_trapezoidal(bloques, sig, t, dt, int_x, &block_state_idx);
                }
                IntegrationMethod::RK45 => {
                    let mut accepted = false;
                    let mut local_dt = dt;
                    while !accepted {
                        let (ok, new_dt) = integrate_rk45(bloques, sig, t, local_dt, int_x, solver_config, &block_state_idx)?;
                        if ok { accepted = true; } else { local_dt = new_dt; }
                    }
                }
            }
            
            state_idx = 0;
            for &idx in &self.graph.continuous_blocks {
                let bloque = &mut self.modelo.bloques[idx];
                bloque.state.copy_from_slice(&self.modelo.int_x[state_idx..state_idx + bloque.n_state]);
                state_idx += bloque.n_state;
            }
        }
        
        // Phase 5: Out phase (in exec_order)
        for &idx in &self.graph.out_steps {
            let bloque = &mut self.modelo.bloques[idx];
            let state_copy = bloque.state.clone();
            bloque.out(&mut self.modelo.sig, t, dt, &state_copy);
        }
        
        Ok(())
    }

    /// Run simulation and return results using compiled graph execution
    pub fn run(&mut self) -> Arc<SimulationResult> {
        let n_steps = (self.config.t_final / self.config.dt).ceil() as usize;
        let n_steps = n_steps.max(1);
        
        // Determine recording sample count
        let record_steps = self.config.num_samples.unwrap_or(n_steps + 1);
        
        // Pre-allocate recording buffers for scopes
        let mut scope_buffers: Vec<Vec<f64>> = self.scope_indices.iter()
            .map(|_| Vec::with_capacity(record_steps))
            .collect();
        let mut time_buffer: Vec<f64> = Vec::with_capacity(record_steps);
        // Stride so the recorded time axis matches the actual solver step (dt).
        // Se redondea n_steps/N (no ceil con N-1): con N≈n_steps eso daba
        // stride 2 y duplicaba el dt aparente (500k muestras para 2e-6).
        let record_every = ((n_steps as f64 / record_steps.max(1) as f64).round() as usize).max(1);
        
        // Initialize simulation (run Init phase on all blocks in exec_order)
        for &idx in &self.graph.init_steps {
            self.modelo.bloques[idx].init(&mut self.modelo.sig, self.modelo.t, self.modelo.dt);
        }
        
        // Compute initial outputs (StaticEval phase in exec_order)
        for &idx in &self.graph.static_eval_steps {
            self.modelo.bloques[idx].eval_estatico(&mut self.modelo.sig, self.modelo.t, self.modelo.dt);
        }
        
        // Prepare integration buffers
        self.modelo.prepare_integration_buffers();
        
        // Sync flat states to blocks initially
        self.sync_flat_to_blocks();
        
        // Record initial state (t=0)
        if self.config.record_scopes {
            for (buf_idx, (_, sig_idx)) in self.scope_indices.iter().enumerate() {
                if *sig_idx < self.modelo.sig.len() {
                    scope_buffers[buf_idx].push(self.modelo.sig[*sig_idx]);
                } else {
                    scope_buffers[buf_idx].push(0.0);
                }
            }
            time_buffer.push(self.modelo.t);
        }
        
        // Solver config for adaptive methods
        let solver_config = SolverConfig {
            rel_tol: 1e-6,
            abs_tol: 1e-9,
            min_dt: 1e-12,
            max_dt: self.config.dt,
            init_dt: self.config.dt,
        };
        
        // Main simulation loop using compiled graph
        let method = IntegrationMethod::from(self.config.method as i32);
        let mut dt = self.config.dt;
        
        for step in 0..n_steps {
            if self.control.is_cancelled() {
                break;
            }
            
            // Detect PWM events within this step for exact switching
            let pwm_events = if !self.graph.pwm_blocks.is_empty() {
                let mut events = Vec::new();
                crate::compiled_graph::detect_pwm_events(&self.modelo, &self.graph, self.modelo.t, dt, &mut events);
                events
            } else {
                Vec::new()
            };
            
            let mut step_successful = false;
            let mut sub_dt = dt;
            let mut t_sub = self.modelo.t;
            let step_end_t = self.modelo.t + dt;
            
            // Handle PWM events with sub-stepping
            if !pwm_events.is_empty() {
                // Process events in order
                for event in &pwm_events {
                    if event.switch_time > t_sub + 1e-12 {
                        sub_dt = event.switch_time - t_sub;
                        self.modelo.dt = sub_dt;
                        self.modelo.t = t_sub;
                        
                        // Execute one step using compiled graph (signal + MNA)
                        if let Err(_) = self.execute_step_with_mna(&solver_config, method, sub_dt) {
                            break;
                        }
                        step_successful = true;
                        
                        t_sub = event.switch_time;
                    }
                    // Apply PWM state change
                    self.apply_pwm_event(event);
                }
                
                // Final sub-step to end of dt
                if t_sub < step_end_t - 1e-12 {
                    sub_dt = step_end_t - t_sub;
                    self.modelo.dt = sub_dt;
                    self.modelo.t = t_sub;
                    if let Err(_) = self.execute_step_with_mna(&solver_config, method, sub_dt) {
                        break;
                    }
                    step_successful = true;
                }
                
                // Restore dt and t
                self.modelo.dt = dt;
                self.modelo.t = step_end_t;
            } else {
                // No PWM events - single step
                self.modelo.dt = dt;
                self.modelo.t += dt;  // Advance time for this step
                if let Err(_) = self.execute_step_with_mna(&solver_config, method, dt) {
                    break;
                }
                step_successful = true;
            }
            
            if !step_successful {
                return Arc::new(SimulationResult { time: vec![], signals: HashMap::new() });
            }
            
            // Check for NaN/Inf after each step
            if let Err(_) = check_finite(&self.modelo, "step") {
                eprintln!("Simulation stopped: NaN/Inf detected at step {}, t={}", step, self.modelo.t);
                break;
            }
            
            // Sync flat states after simulation step
            self.sync_blocks_to_flat();
            
            self.control.increment();
            
            // Record at specified intervals
            if self.config.record_scopes {
                if (step + 1) % record_every == 0 || step == n_steps - 1 {
                    for (buf_idx, (_, sig_idx)) in self.scope_indices.iter().enumerate() {
                        if *sig_idx < self.modelo.sig.len() {
                            scope_buffers[buf_idx].push(self.modelo.sig[*sig_idx]);
                        }
                    }
                    time_buffer.push(self.modelo.t);
                }
            }
        }
        
        // Time vector from the actual recorded simulation times.
        let time: Vec<f64> = time_buffer;
        
        // Build signals map
        let mut signals = HashMap::new();
        for (idx, (name, _)) in self.scope_indices.iter().enumerate() {
            let mut buf = scope_buffers[idx].clone();
            buf.truncate(time.len());
            signals.insert(name.clone(), buf);
        }
        
        Arc::new(SimulationResult { time, signals })
    }
    
    /// Execute one simulation step using compiled graph phases
    fn execute_step(&mut self, solver_config: &SolverConfig, method: IntegrationMethod) -> SimResult<()> {
        let dt = self.modelo.dt;
        let t = self.modelo.t;
        
        // 1. Solve algebraic loops if any
        if !self.graph.alg_blocks.is_empty() {
            self.solve_algebraic_loops()?;
        }
        
        // 2. StaticEval phase (in topological order)
        for &idx in &self.graph.static_eval_steps {
            self.modelo.bloques[idx].eval_estatico(&mut self.modelo.sig, t, dt);
        }
        
        // 3. Update phase (discrete blocks)
        for &idx in &self.graph.update_steps {
            self.modelo.bloques[idx].update(&mut self.modelo.sig, t, dt);
        }
        
        // 4. Deriv/Integration phase (continuous blocks)
        if !self.graph.continuous_blocks.is_empty() {
            // Collect flat states in continuous_blocks order (matches int_x layout)
            // block_state_idx: (start_offset, n_state, block_index)
            let mut state_idx = 0;
            let mut block_state_idx = Vec::new();
            for &idx in &self.graph.continuous_blocks {
                let bloque = &self.modelo.bloques[idx];
                self.modelo.int_x[state_idx..state_idx + bloque.n_state].copy_from_slice(&bloque.state);
                block_state_idx.push((state_idx, bloque.n_state, idx));
                state_idx += bloque.n_state;
            }
            
            // Get mutable references
            let bloques = &mut self.modelo.bloques;
            let sig = &mut self.modelo.sig;
            let int_x = &mut self.modelo.int_x;
            let int_dx = &mut self.modelo.int_dx;
            
            match method {
                IntegrationMethod::Euler => {
                    integrate_euler(bloques, sig, t, dt, int_x, int_dx, &block_state_idx);
                }
                IntegrationMethod::RK4 => {
                    integrate_rk4(bloques, sig, t, dt, int_x, &block_state_idx);
                }
                IntegrationMethod::Trapezoidal => {
                    integrate_trapezoidal(bloques, sig, t, dt, int_x, &block_state_idx);
                }
                IntegrationMethod::RK45 => {
                    // For fixed-step RK45, use adaptive internally but accept step
                    let mut accepted = false;
                    let mut local_dt = dt;
                    while !accepted {
                        let (ok, new_dt) = integrate_rk45(bloques, sig, t, local_dt, int_x, solver_config, &block_state_idx)?;
                        if ok {
                            accepted = true;
                        } else {
                            local_dt = new_dt;
                        }
                    }
                }
            }
            
            // Update block states from flat array
            state_idx = 0;
            for &idx in &self.graph.continuous_blocks {
                let bloque = &mut self.modelo.bloques[idx];
                bloque.state.copy_from_slice(&self.modelo.int_x[state_idx..state_idx + bloque.n_state]);
                state_idx += bloque.n_state;
            }
        }
        
        // 5. Out phase (in exec_order)
        for &idx in &self.graph.out_steps {
            let bloque = &mut self.modelo.bloques[idx];
            let state_copy = bloque.state.clone();
            bloque.out(&mut self.modelo.sig, t, dt, &state_copy);
        }
        
        Ok(())
    }
    
    /// Solve algebraic loops using fixed-point iteration
    fn solve_algebraic_loops(&mut self) -> SimResult<()> {
        // Collect algebraic signal indices
        let alg_signals: Vec<usize> = self.graph.alg_blocks.iter()
            .flat_map(|&idx| {
                self.modelo.bloques[idx].out_idx.iter()
                    .filter_map(|&o| if o >= 0 { Some(o as usize) } else { None })
                    .collect::<Vec<_>>()
            })
            .collect();
        
        if alg_signals.is_empty() {
            return Ok(());
        }
        
        let max_iter = self.modelo.max_iter;
        let tol = self.modelo.tol;
        let w_opt = self.modelo.w_opt;
        
        let mut x_old = vec![0.0; alg_signals.len()];
        let mut x_new = vec![0.0; alg_signals.len()];
        
        // Initial guess
        for (i, &sig_idx) in alg_signals.iter().enumerate() {
            x_old[i] = self.modelo.sig[sig_idx];
        }
        
        for _iter in 0..max_iter {
            // Evaluate algebraic blocks in exec_order
            for &idx in &self.graph.alg_blocks {
                self.modelo.bloques[idx].eval_estatico(&mut self.modelo.sig, self.modelo.t, self.modelo.dt);
            }
            
            // Check convergence
            let mut max_diff = 0.0;
            for (i, &sig_idx) in alg_signals.iter().enumerate() {
                x_new[i] = self.modelo.sig[sig_idx];
                let diff = (x_new[i] - x_old[i]).abs();
                if diff > max_diff { max_diff = diff; }
            }
            
            if max_diff < tol {
                return Ok(());
            }
            
            // Relaxation
            for (i, &sig_idx) in alg_signals.iter().enumerate() {
                self.modelo.sig[sig_idx] = x_old[i] + w_opt * (x_new[i] - x_old[i]);
                x_old[i] = self.modelo.sig[sig_idx];
            }
        }
        
        Err(SimError::ConvergenceFailed)
    }
    
    /// Sync flat state array to block states (for cache efficiency in scope recording)
    fn sync_blocks_to_flat(&mut self) {
        for &idx in &self.graph.continuous_blocks {
            let start = self.graph.state_offsets[idx];
            let len = self.graph.state_lens[idx];
            let bloque = &self.modelo.bloques[idx];
            self.flat_states[start..start + len].copy_from_slice(&bloque.state);
        }
    }
    
    /// Sync flat state array back to blocks (not typically needed since Modelo is source of truth)
    fn sync_flat_to_blocks(&mut self) {
        for &idx in &self.graph.continuous_blocks {
            let start = self.graph.state_offsets[idx];
            let len = self.graph.state_lens[idx];
            let bloque = &mut self.modelo.bloques[idx];
            bloque.state.copy_from_slice(&self.flat_states[start..start + len]);
        }
    }
    
    /// Apply PWM state change to block
    fn apply_pwm_event(&mut self, event: &crate::compiled_graph::PwmEvent) {
        let bloque = &mut self.modelo.bloques[event.block_idx];
        match bloque.op {
            OpCode::PotBuck | OpCode::PotBoost | OpCode::PotBuckBoost => {
                // Store switch state in ws (workspace)
                if bloque.n_ws > 0 {
                    bloque.ws[0] = event.new_state as f64;
                }
            }
            OpCode::PWM | OpCode::PWMSPWM | OpCode::PWMSVPWM => {
                if bloque.n_ws > 0 {
                    bloque.ws[0] = event.new_state as f64;
                }
            }
            _ => {}
        }
    }

    /// Run simulation in a background thread
    pub fn run_async(self) -> thread::JoinHandle<Arc<SimulationResult>> {
        thread::spawn(move || {
            let mut sim = self;
            sim.run()
        })
    }
}