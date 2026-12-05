//! Native Rust simulation API for direct GUI integration
//!
//! Provides high-performance simulation without Python overhead:
//! - Topologically sorted execution graph with flat signal arrays
//! - Pre-allocated buffers for Scope recording
//! - Exact PWM event handling (no edge aliasing)
//! - Direct memory access to results (Arc<SimulationResult>)

use crate::{Bloque, Modelo, OpCode, CompiledGraph, ExecPhase, ExecStep, PwmEvent, detect_pwm_events};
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
    flat_states: Vec<f64>, // Pre-allocated flat state array
    deriv_buffers: Vec<Vec<f64>>, // Pre-allocated derivative buffers per block
}

impl NativeSimulator {
    /// Create a new simulator from GUI model JSON
    pub fn from_gui_model(model_json: &str, config: SimConfig) -> Result<Self, String> {
        let model: serde_json::Value = serde_json::from_str(model_json)
            .map_err(|e| format!("JSON parse error: {}", e))?;
        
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
        
        // Build compiled graph
        let graph = CompiledGraph::from_model(&mut modelo)
            .map_err(|e| format!("Graph compilation failed: {}", e))?;
        
        // Pre-allocate flat state array
        let flat_states = vec![0.0; graph.n_states];
        
        // Pre-allocate derivative buffers for each block
        let deriv_buffers: Vec<Vec<f64>> = modelo.bloques.iter()
            .map(|b| vec![0.0; b.n_state])
            .collect();
        
        let n_steps = (config.t_final / config.dt).ceil() as usize;
        let control = Arc::new(SimControl::new(n_steps));
        
        Ok(Self {
            modelo,
            graph,
            scope_indices,
            config,
            control,
            flat_states,
            deriv_buffers,
        })
    }
    
    /// Get control handle for progress/cancellation
    pub fn control(&self) -> Arc<SimControl> {
        self.control.clone()
    }

    /// Build the model from GUI JSON format
    fn build_model_from_json(modelo: &mut Modelo, json: &serde_json::Value) -> Result<Vec<(String, usize)>, String> {
        let blocks = json.get("blocks").or_else(|| json.get("bloques"))
            .ok_or("Missing 'blocks' or 'bloques'")?
            .as_array()
            .ok_or("'blocks' must be an array")?;
        
        let connections = json.get("connections").or_else(|| json.get("conexiones"))
            .ok_or("Missing 'connections' or 'conexiones'")?
            .as_array()
            .ok_or("'connections' must be an array")?;
        
        // Map block UUID to block index
        let mut block_id_to_idx = HashMap::new();
        let mut block_names = Vec::new(); // Track block names by index
        let mut scope_indices = Vec::new();
        let mut signal_counter = 0;
        
        // First pass: create all blocks
        for (idx, block) in blocks.iter().enumerate() {
            let block_type = block.get("block_type").or_else(|| block.get("tipo"))
                .and_then(|v| v.as_str())
                .ok_or("Block missing 'block_type'")?;
            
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
            
            // Create block based on type
            let (op, n_in, n_out, n_state, param_vec) = Self::block_type_to_rust(block_type, &params)?;
            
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
                0.0, // ts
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
        
        // Second pass: connect blocks by matching signal indices
        for conn in connections {
            let from_block = conn.get("from_block").or_else(|| conn.get("de"))
                .and_then(|v| v.as_str())
                .ok_or("Connection missing 'from_block'")?;
            let from_port_val = conn.get("from_port").or_else(|| conn.get("de"))
                .ok_or("Connection missing 'from_port'")?;
            let from_port = if let Some(s) = from_port_val.as_str() {
                s
            } else if let Some(n) = from_port_val.as_u64() {
                &n.to_string()
            } else {
                return Err("Connection 'from_port' must be string or number".into());
            };
            let to_block = conn.get("to_block").or_else(|| conn.get("a"))
                .and_then(|v| v.as_str())
                .ok_or("Connection missing 'to_block'")?;
            let to_port_val = conn.get("to_port").or_else(|| conn.get("a"))
                .ok_or("Connection missing 'to_port'")?;
            let to_port = if let Some(s) = to_port_val.as_str() {
                s
            } else if let Some(n) = to_port_val.as_u64() {
                &n.to_string()
            } else {
                return Err("Connection 'to_port' must be string or number".into());
            };
            
            let from_idx = block_id_to_idx.get(from_block).ok_or("From block not found")?;
            let to_idx = block_id_to_idx.get(to_block).ok_or("To block not found")?;
            
            // Find the signal indices for these ports
            let from_port_idx = from_port.parse::<usize>().unwrap_or(0);
            let to_port_idx = to_port.parse::<usize>().unwrap_or(0);
            
            // Update the signal indices to connect blocks
            if let Some(from_bloque) = modelo.bloques.get(*from_idx) {
                if from_port_idx < from_bloque.out_idx.len() {
                    let source_sig = from_bloque.out_idx[from_port_idx] as usize;
                    if let Some(to_bloque) = modelo.bloques.get_mut(*to_idx) {
                        if to_port_idx < to_bloque.in_idx.len() {
                            to_bloque.in_idx[to_port_idx] = source_sig as i64;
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
    fn block_type_to_rust(block_type: &str, params: &HashMap<String, serde_json::Value>) -> Result<(OpCode, usize, usize, usize, Vec<f64>), String> {
        let get_f64 = |params: &HashMap<String, serde_json::Value>, key: &str, default: f64| -> f64 {
            params.get(key).and_then(|v| v.as_f64()).unwrap_or(default)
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
            
            // Math/Control
            "Gain" => {
                let k = get_f64(params, "gain", 1.0);
                Ok((OpCode::Gain, 1, 1, 0, vec![k]))
            }
            "Sum" => {
                let n_in = get_f64(params, "num_inputs", 2.0) as usize;
                Ok((OpCode::Sum, n_in, 1, 0, vec![]))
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
            "Saturation" => {
                let (min, max) = (
                    get_f64(params, "lower_limit", -1.0),
                    get_f64(params, "upper_limit", 1.0),
                );
                Ok((OpCode::Saturar, 1, 1, 0, vec![min, max]))
            }
            "Integrator" => {
                Ok((OpCode::Integrador, 1, 1, 1, vec![]))
            }
            "Transfer Fcn" | "TransferFcn" => {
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
            
            // Power Electronics
            "Boost Converter" | "BoostConverter" => {
                let (l, c, r, fsw) = (
                    get_f64(params, "L", 1e-3).max(get_f64(params, "l", 1e-3)),
                    get_f64(params, "C", 1e-4).max(get_f64(params, "c", 1e-4)),
                    get_f64(params, "R", 10.0).max(get_f64(params, "r", 10.0)),
                    get_f64(params, "fsw", 10000.0).max(get_f64(params, "f_sw", 10000.0)),
                );
                Ok((OpCode::PotBoost, 2, 2, 2, vec![l, c, r, fsw]))
            }
            "Buck Converter" | "BuckConverter" => {
                let (l, c, r, fsw) = (
                    get_f64(params, "L", 1e-3).max(get_f64(params, "l", 1e-3)),
                    get_f64(params, "C", 1e-4).max(get_f64(params, "c", 1e-4)),
                    get_f64(params, "R", 10.0).max(get_f64(params, "r", 10.0)),
                    get_f64(params, "fsw", 10000.0).max(get_f64(params, "f_sw", 10000.0)),
                );
                Ok((OpCode::PotBuck, 2, 2, 2, vec![l, c, r, fsw]))
            }
            "Buck-Boost Converter" | "BuckBoostConverter" => {
                let (l, c, r, fsw) = (
                    get_f64(params, "L", 1e-3).max(get_f64(params, "l", 1e-3)),
                    get_f64(params, "C", 1e-4).max(get_f64(params, "c", 1e-4)),
                    get_f64(params, "R", 10.0).max(get_f64(params, "r", 10.0)),
                    get_f64(params, "fsw", 10000.0).max(get_f64(params, "f_sw", 10000.0)),
                );
                Ok((OpCode::PotBuckBoost, 2, 2, 2, vec![l, c, r, fsw]))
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
            
            // Measurement
            "Scope" => {
                Ok((OpCode::Gain, 1, 1, 0, vec![1.0])) // Pass-through for recording
            }
            "Display" => {
                Ok((OpCode::Gain, 1, 1, 0, vec![1.0]))
            }
            
            // Logic
            "Switch" => {
                Ok((OpCode::Switch, 3, 1, 0, vec![]))
            }
            "Relay" => {
                Ok((OpCode::Relay, 1, 1, 1, vec![]))
            }
            
            // Machines
            "Induction Machine" | "InductionMachine" => {
                Ok((OpCode::MaqInduccion, 6, 5, 5, vec![]))
            }
            "DC Machine" | "DCMachine" => {
                Ok((OpCode::MaqCC, 4, 4, 4, vec![]))
            }
            "Synchronous Machine" | "SyncMachine" => {
                Ok((OpCode::MaqSincrona, 6, 5, 5, vec![]))
            }
            
            _ => Err(format!("Unknown block type: {}", block_type)),
        }
    }

    /// Run simulation and return results
    pub fn run(&mut self) -> Arc<SimulationResult> {
        let n_steps = (self.config.t_final / self.config.dt).ceil() as usize;
        let n_steps = n_steps.max(1);
        
        // Determine recording sample count
        let record_steps = self.config.num_samples.unwrap_or(n_steps + 1);
        
        // Pre-allocate recording buffers for scopes
        let mut scope_buffers: Vec<Vec<f64>> = self.scope_indices.iter()
            .map(|_| Vec::with_capacity(record_steps))
            .collect();
        
        // Sync block states to flat array
        self.sync_states_to_flat();
        
        // Record initial state
        if self.config.record_scopes {
            for (buf_idx, (_, sig_idx)) in self.scope_indices.iter().enumerate() {
                if *sig_idx < self.modelo.sig.len() {
                    scope_buffers[buf_idx].push(self.modelo.sig[*sig_idx]);
                } else {
                    scope_buffers[buf_idx].push(0.0);
                }
            }
        }
        
        // Initialize simulation (run Init phase)
        self.run_phase(ExecPhase::Init);
        
        // Check if model has PWM blocks
        let has_pwm = !self.graph.pwm_blocks.is_empty();
        let mut pwm_events_buf = Vec::new(); // Pre-allocated buffer
        
        // Main simulation loop
        for step in 0..n_steps {
            if self.control.is_cancelled() {
                break;
            }
            
            let t = self.modelo.t;
            let dt = self.config.dt;
            
            // Detect PWM events within this step (only if model has PWM blocks)
            if has_pwm {
                detect_pwm_events(&self.modelo, &self.graph, t, dt, &mut pwm_events_buf);
            } else {
                pwm_events_buf.clear();
            }
            let pwm_events = &pwm_events_buf;
            
            if pwm_events.is_empty() {
                // No PWM events - single step
                self.simulation_step();
            } else {
                // Sub-step for each PWM event (exact switching)
                let mut t_sub = t;
                for event in pwm_events {
                    if event.switch_time > t_sub + 1e-12 {
                        // Step to event
                        let sub_dt = event.switch_time - t_sub;
                        self.modelo.dt = sub_dt;
                        self.modelo.t = t_sub;
                        self.simulation_step();
                        t_sub = event.switch_time;
                    }
                    // Apply PWM state change (block-specific)
                    self.apply_pwm_event(event);
                }
                // Final sub-step to end of dt
                if t_sub < t + dt - 1e-12 {
                    self.modelo.dt = t + dt - t_sub;
                    self.modelo.t = t_sub;
                    self.simulation_step();
                }
                // Restore dt and t
                self.modelo.dt = dt;
                self.modelo.t = t + dt;
            }
            
            self.control.increment();
            
            // Record at specified intervals
            if self.config.record_scopes {
                let record_every = (n_steps as f64 / record_steps as f64).max(1.0) as usize;
                if step % record_every == 0 || step == n_steps - 1 {
                    for (buf_idx, (_, sig_idx)) in self.scope_indices.iter().enumerate() {
                        if *sig_idx < self.modelo.sig.len() {
                            scope_buffers[buf_idx].push(self.modelo.sig[*sig_idx]);
                        }
                    }
                }
            }
        }
        
        // Build time vector (always, based on record_steps)
        let time: Vec<f64> = (0..record_steps)
            .map(|i| i as f64 * self.config.t_final / (record_steps - 1).max(1) as f64)
            .collect();
        
        // Build signals map
        let mut signals = HashMap::new();
        for (idx, (name, _)) in self.scope_indices.iter().enumerate() {
            let mut buf = scope_buffers[idx].clone();
            buf.truncate(time.len());
            signals.insert(name.clone(), buf);
        }
        
        Arc::new(SimulationResult { time, signals })
    }
    
    /// Single simulation step using compiled graph
    fn simulation_step(&mut self) {
        // StaticEval phase (algebraic loops + discrete eval)
        self.run_phase(ExecPhase::StaticEval);
        
        // Solve algebraic loops if any
        if !self.graph.alg_blocks.is_empty() {
            self.solve_algebraic();
        }
        
        // Deriv phase (continuous states)
        if self.config.method == 1 {
            self.integrate_rk4();
        } else {
            self.integrate_euler();
        }
        
        // Update phase (discrete blocks)
        self.run_phase(ExecPhase::Update);
        
        // Out phase (compute outputs)
        self.run_phase(ExecPhase::Out);
        
        // Sync flat states back to blocks
        self.sync_flat_to_states();
    }
    
    /// Run a specific phase for all blocks in order
    fn run_phase(&mut self, phase: ExecPhase) {
        let block_indices = match phase {
            ExecPhase::Init => &self.graph.init_steps,
            ExecPhase::StaticEval => &self.graph.static_eval_steps,
            ExecPhase::Deriv => &self.graph.deriv_steps,
            ExecPhase::Update => &self.graph.update_steps,
            ExecPhase::Out => &self.graph.out_steps,
        };
        
        for &idx in block_indices {
            let bloque = &mut self.modelo.bloques[idx];
            match phase {
                ExecPhase::Init => bloque.init(&mut self.modelo.sig, self.modelo.t, self.modelo.dt),
                ExecPhase::StaticEval => bloque.eval_estatico(&mut self.modelo.sig, self.modelo.t, self.modelo.dt),
                ExecPhase::Deriv => {
                    if bloque.n_state > 0 {
                        let state_slice = self.graph.block_state_slice(&mut self.flat_states, idx);
                        let dx = &mut self.deriv_buffers[idx];
                        dx.fill(0.0);
                        bloque.deriv(&mut self.modelo.sig, self.modelo.t, self.modelo.dt, state_slice, dx);
                        // Store dx for integration (we'll use it in integrate_euler/rk4)
                        // For now, just update the state directly (Euler-like)
                        for (i, &dx_val) in dx.iter().enumerate() {
                            state_slice[i] += self.modelo.dt * dx_val;
                        }
                    }
                }
                ExecPhase::Update => bloque.update(&mut self.modelo.sig, self.modelo.t, self.modelo.dt),
                ExecPhase::Out => {
                    let state_slice = self.graph.block_state_slice_const(&self.flat_states, idx);
                    bloque.out(&mut self.modelo.sig, self.modelo.t, self.modelo.dt, state_slice);
                }
            }
        }
    }
    
    /// Euler integration using flat state array
    fn integrate_euler(&mut self) {
        let dt = self.modelo.dt;
        
        // Compute derivatives for all continuous blocks
        for &idx in &self.graph.continuous_blocks {
            let bloque = &mut self.modelo.bloques[idx];
            let state_slice = self.graph.block_state_slice(&mut self.flat_states, idx);
            let dx = &mut self.deriv_buffers[idx];
            dx.fill(0.0);
            bloque.deriv(&mut self.modelo.sig, self.modelo.t, self.modelo.dt, state_slice, dx);
            
            // Update states in flat array
            for (i, &dx_val) in dx.iter().enumerate() {
                state_slice[i] += dt * dx_val;
            }
        }
        
        // NOTE: sync_flat_to_states is called by simulation_step after integration
    }
    
    /// RK4 integration using flat state array
    fn integrate_rk4(&mut self) {
        let n_states = self.graph.n_states;
        let mut k1 = vec![0.0; n_states];
        let mut k2 = vec![0.0; n_states];
        let mut k3 = vec![0.0; n_states];
        let mut k4 = vec![0.0; n_states];
        let mut x_temp = self.flat_states.clone();
        let dt = self.modelo.dt;
        
        // k1
        for &idx in &self.graph.continuous_blocks {
            let bloque = &mut self.modelo.bloques[idx];
            let start = self.graph.state_offsets[idx];
            let state_slice = &self.flat_states[start..start + bloque.n_state];
            let mut dx = &mut k1[start..start + bloque.n_state];
            bloque.deriv(&mut self.modelo.sig, self.modelo.t, self.modelo.dt, state_slice, dx);
        }
        
        // k2
        for j in 0..n_states {
            x_temp[j] = self.flat_states[j] + 0.5 * dt * k1[j];
        }
        self.apply_temp_states(&x_temp);
        for &idx in &self.graph.continuous_blocks {
            let bloque = &mut self.modelo.bloques[idx];
            let start = self.graph.state_offsets[idx];
            let state_slice = &x_temp[start..start + bloque.n_state];
            let mut dx = &mut k2[start..start + bloque.n_state];
            bloque.deriv(&mut self.modelo.sig, self.modelo.t, self.modelo.dt, state_slice, dx);
        }
        
        // k3
        for j in 0..n_states {
            x_temp[j] = self.flat_states[j] + 0.5 * dt * k2[j];
        }
        self.apply_temp_states(&x_temp);
        for &idx in &self.graph.continuous_blocks {
            let bloque = &mut self.modelo.bloques[idx];
            let start = self.graph.state_offsets[idx];
            let state_slice = &x_temp[start..start + bloque.n_state];
            let mut dx = &mut k3[start..start + bloque.n_state];
            bloque.deriv(&mut self.modelo.sig, self.modelo.t, self.modelo.dt, state_slice, dx);
        }
        
        // k4
        for j in 0..n_states {
            x_temp[j] = self.flat_states[j] + dt * k3[j];
        }
        self.apply_temp_states(&x_temp);
        for &idx in &self.graph.continuous_blocks {
            let bloque = &mut self.modelo.bloques[idx];
            let start = self.graph.state_offsets[idx];
            let state_slice = &x_temp[start..start + bloque.n_state];
            let mut dx = &mut k4[start..start + bloque.n_state];
            bloque.deriv(&mut self.modelo.sig, self.modelo.t, self.modelo.dt, state_slice, dx);
        }
        
        // Update states
        for &idx in &self.graph.continuous_blocks {
            let start = self.graph.state_offsets[idx];
            let len = self.graph.state_lens[idx];
            let state_slice = &mut self.flat_states[start..start + len];
            for j in 0..len {
                state_slice[j] += dt / 6.0 * (k1[start+j] + 2.0*k2[start+j] + 2.0*k3[start+j] + k4[start+j]);
            }
        }
        
        // Sync back to block states
        self.sync_flat_to_states();
    }
    
    /// Apply temporary states to blocks for RK4 intermediate steps
    fn apply_temp_states(&mut self, x_temp: &[f64]) {
        for &idx in &self.graph.continuous_blocks {
            let start = self.graph.state_offsets[idx];
            let len = self.graph.state_lens[idx];
            let bloque = &mut self.modelo.bloques[idx];
            for j in 0..len {
                bloque.state[j] = x_temp[start + j];
            }
        }
    }
    
    /// Sync block states to flat array
    fn sync_states_to_flat(&mut self) {
        for &idx in &self.graph.continuous_blocks {
            let start = self.graph.state_offsets[idx];
            let len = self.graph.state_lens[idx];
            let bloque = &self.modelo.bloques[idx];
            self.flat_states[start..start + len].copy_from_slice(&bloque.state);
        }
    }
    
    /// Sync flat array to block states
    fn sync_flat_to_states(&mut self) {
        for &idx in &self.graph.continuous_blocks {
            let start = self.graph.state_offsets[idx];
            let len = self.graph.state_lens[idx];
            let bloque = &mut self.modelo.bloques[idx];
            bloque.state.copy_from_slice(&self.flat_states[start..start + len]);
        }
    }
    
    /// Solve algebraic loops
    fn solve_algebraic(&mut self) {
        let n_alg = self.graph.alg_blocks.len();
        if n_alg == 0 { return; }

        // Filter out algebraic blocks that don't have outputs (defensive)
        let valid_alg_blocks: Vec<usize> = self.graph.alg_blocks.iter()
            .filter(|&&idx| {
                let b = &self.modelo.bloques[idx];
                b.n_out > 0 && !b.out_idx.is_empty()
            })
            .copied()
            .collect();
        
        if valid_alg_blocks.is_empty() { return; }

        let mut x_old = vec![0.0; valid_alg_blocks.len()];
        let mut x_new = vec![0.0; valid_alg_blocks.len()];

        // Initial guess
        for (i, &idx) in valid_alg_blocks.iter().enumerate() {
            let out_idx = self.modelo.bloques[idx].out_idx[0] as usize;
            x_old[i] = self.modelo.sig[out_idx];
        }

        for _iter in 0..self.modelo.max_iter {
            // Evaluate algebraic blocks
            for &idx in &valid_alg_blocks {
                self.modelo.bloques[idx].eval_estatico(&mut self.modelo.sig, self.modelo.t, self.modelo.dt);
            }

            // Check convergence
            let mut max_diff = 0.0;
            for (i, &idx) in valid_alg_blocks.iter().enumerate() {
                let out_idx = self.modelo.bloques[idx].out_idx[0] as usize;
                x_new[i] = self.modelo.sig[out_idx];
                let diff = (x_new[i] - x_old[i]).abs();
                if diff > max_diff { max_diff = diff; }
            }

            if max_diff < self.modelo.tol {
                return;
            }

            // Relaxation
            for (i, &idx) in valid_alg_blocks.iter().enumerate() {
                let out_idx = self.modelo.bloques[idx].out_idx[0] as usize;
                self.modelo.sig[out_idx] = x_old[i] + self.modelo.w_opt * (x_new[i] - x_old[i]);
                x_old[i] = self.modelo.sig[out_idx];
            }
        }

        self.modelo.error_flag = 1; // Convergence failed
    }
    
    /// Apply PWM state change to block
    fn apply_pwm_event(&mut self, event: &PwmEvent) {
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
