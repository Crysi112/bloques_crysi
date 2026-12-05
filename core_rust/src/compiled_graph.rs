//! Compiled execution graph with topological sorting and flat signal arrays
//!
//! Replaces per-block HashMap/Vec allocations with pre-allocated flat arrays
//! and a fixed execution order for maximum performance.

use crate::{Bloque, OpCode, SimError, SimResult};
use std::collections::{HashMap, HashSet};

/// Phase of block execution
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ExecPhase {
    Init,
    StaticEval,
    Deriv,
    Update,
    Out,
}

/// Execution step for a single block in a specific phase
#[derive(Debug, Clone)]
pub struct ExecStep {
    pub block_idx: usize,
    pub phase: ExecPhase,
}

/// Compiled execution graph
pub struct CompiledGraph {
    /// Blocks in topological execution order
    pub exec_order: Vec<usize>,
    /// All execution steps in order (phase-ordered) - kept for compatibility
    pub exec_steps: Vec<ExecStep>,
    /// Execution steps grouped by phase for fast iteration
    pub init_steps: Vec<usize>,
    pub static_eval_steps: Vec<usize>,
    pub deriv_steps: Vec<usize>,
    pub update_steps: Vec<usize>,
    pub out_steps: Vec<usize>,
    /// Total number of signals
    pub n_signals: usize,
    /// Total number of continuous states
    pub n_states: usize,
    /// Mapping from block idx to its state offset in flat state array
    pub state_offsets: Vec<usize>,
    /// Mapping from block idx to its number of states
    pub state_lens: Vec<usize>,
    /// Indices of blocks that have continuous states
    pub continuous_blocks: Vec<usize>,
    /// Indices of blocks that need discrete update
    pub discrete_blocks: Vec<usize>,
    /// PWM event blocks (for exact switching detection)
    pub pwm_blocks: Vec<usize>,
    /// Algebraic loop block indices
    pub alg_blocks: Vec<usize>,
    /// Signal index ranges for each block (in_idx, out_idx)
    pub block_signal_ranges: Vec<(Vec<usize>, Vec<usize>)>,
}

impl CompiledGraph {
    /// Build compiled graph from model
    pub fn from_model(modelo: &mut crate::Modelo) -> SimResult<Self> {
        let n_blocks = modelo.bloques.len();
        if n_blocks == 0 {
            return Err(SimError::InvalidParameter("No blocks in model".into()));
        }

        // Build signal dependency graph
        let mut dep_graph = vec![Vec::new(); n_blocks];
        let mut signal_to_producer = HashMap::new();
        let mut block_signal_ranges = Vec::with_capacity(n_blocks);

        // First, collect all signal indices and build producer map
        for (idx, bloque) in modelo.bloques.iter().enumerate() {
            let mut in_sigs = Vec::new();
            let mut out_sigs = Vec::new();
            
            for &sig_idx in &bloque.in_idx {
                if sig_idx >= 0 {
                    in_sigs.push(sig_idx as usize);
                }
            }
            for &sig_idx in &bloque.out_idx {
                if sig_idx >= 0 {
                    out_sigs.push(sig_idx as usize);
                    signal_to_producer.insert(sig_idx as usize, idx);
                }
            }
            block_signal_ranges.push((in_sigs, out_sigs));
        }

        // Build dependency edges: consumer depends on producer
        for (consumer_idx, (in_sigs, _)) in block_signal_ranges.iter().enumerate() {
            for &sig in in_sigs {
                if let Some(&producer_idx) = signal_to_producer.get(&sig) {
                    if producer_idx != consumer_idx {
                        dep_graph[consumer_idx].push(producer_idx);
                    }
                }
            }
        }

        // Topological sort (Kahn's algorithm)
        let mut in_degree = vec![0; n_blocks];
        for deps in &dep_graph {
            for &dep in deps {
                in_degree[dep] += 1;
            }
        }

        let mut queue: Vec<usize> = (0..n_blocks).filter(|&i| in_degree[i] == 0).collect();
        let mut exec_order = Vec::with_capacity(n_blocks);

        while let Some(node) = queue.pop() {
            exec_order.push(node);
            for &dep in &dep_graph[node] {
                in_degree[dep] -= 1;
                if in_degree[dep] == 0 {
                    queue.push(dep);
                }
            }
        }

        if exec_order.len() != n_blocks {
            // Cycle detected - algebraic loop or feedback
            // Fall back to original order for now
            exec_order = (0..n_blocks).collect();
        }

        // Categorize blocks by phase requirements
        let mut continuous_blocks = Vec::new();
        let mut discrete_blocks = Vec::new();
        let mut pwm_blocks = Vec::new();
        let mut alg_blocks = Vec::new();
        let mut state_offsets = vec![0; n_blocks];
        let mut state_lens = vec![0; n_blocks];
        let mut state_counter = 0;

        for &idx in &exec_order {
            let bloque = &modelo.bloques[idx];
            state_offsets[idx] = state_counter;
            state_lens[idx] = bloque.n_state;
            if bloque.n_state > 0 {
                continuous_blocks.push(idx);
                state_counter += bloque.n_state;
            }
            
            // Check if block needs discrete update (has ts > 0 or is discrete type)
            if bloque.ts > 0.0 || matches!(bloque.op, OpCode::PulsoRect | OpCode::PWM | OpCode::PWMSPWM | OpCode::PWMSVPWM | OpCode::PotBuck | OpCode::PotBoost | OpCode::PotBuckBoost) {
                discrete_blocks.push(idx);
            }

            // PWM switching blocks
            if matches!(bloque.op, OpCode::PWM | OpCode::PWMSPWM | OpCode::PWMSVPWM | OpCode::PotBuck | OpCode::PotBoost | OpCode::PotBuckBoost) {
                pwm_blocks.push(idx);
            }

            // Algebraic blocks
            if modelo.alg_list.contains(&(idx)) {
                alg_blocks.push(idx);
            }
        }

        let n_signals = modelo.sig.len();
        let n_states = state_counter;

        // Build flat execution steps ordered by phase
        // Phase order: Init -> StaticEval -> Deriv -> Update -> Out
        let mut exec_steps = Vec::new();
        
        // Init phase
        let mut init_steps = Vec::new();
        for &idx in &exec_order {
            exec_steps.push(ExecStep { block_idx: idx, phase: ExecPhase::Init });
            init_steps.push(idx);
        }
        
        // StaticEval phase
        let mut static_eval_steps = Vec::new();
        for &idx in &exec_order {
            exec_steps.push(ExecStep { block_idx: idx, phase: ExecPhase::StaticEval });
            static_eval_steps.push(idx);
        }
        
        // Deriv phase (only continuous blocks)
        let mut deriv_steps = Vec::new();
        for &idx in &continuous_blocks {
            exec_steps.push(ExecStep { block_idx: idx, phase: ExecPhase::Deriv });
            deriv_steps.push(idx);
        }
        
        // Update phase (discrete blocks)
        let mut update_steps = Vec::new();
        for &idx in &discrete_blocks {
            exec_steps.push(ExecStep { block_idx: idx, phase: ExecPhase::Update });
            update_steps.push(idx);
        }
        
        // Out phase
        let mut out_steps = Vec::new();
        for &idx in &exec_order {
            exec_steps.push(ExecStep { block_idx: idx, phase: ExecPhase::Out });
            out_steps.push(idx);
        }

        Ok(Self {
            exec_order,
            exec_steps,
            init_steps,
            static_eval_steps,
            deriv_steps,
            update_steps,
            out_steps,
            n_signals,
            n_states,
            state_offsets,
            state_lens,
            continuous_blocks,
            discrete_blocks,
            pwm_blocks,
            alg_blocks,
            block_signal_ranges,
        })
    }

    /// Get flat state array slice for a block
    pub fn block_state_slice<'a>(&self, states: &'a mut [f64], block_idx: usize) -> &'a mut [f64] {
        let start = self.state_offsets[block_idx];
        let len = self.state_lens[block_idx];
        &mut states[start..start + len]
    }

    /// Get flat state array slice (const)
    pub fn block_state_slice_const<'a>(&self, states: &'a [f64], block_idx: usize) -> &'a [f64] {
        let start = self.state_offsets[block_idx];
        let len = self.state_lens[block_idx];
        &states[start..start + len]
    }
}

/// PWM switching event
#[derive(Debug, Clone, Copy)]
pub struct PwmEvent {
    pub block_idx: usize,
    pub switch_time: f64,
    pub new_state: u8, // 0 or 1 for each switch
}

/// Detect PWM switching events within a time step
pub fn detect_pwm_events(
    modelo: &crate::Modelo,
    graph: &CompiledGraph,
    t: f64,
    dt: f64,
    events: &mut Vec<PwmEvent>,
) {
    events.clear();
    
    for &block_idx in &graph.pwm_blocks {
        let bloque = &modelo.bloques[block_idx];
        match bloque.op {
            OpCode::PotBuck | OpCode::PotBoost | OpCode::PotBuckBoost => {
                // PWM carrier-based switching
                // carrier = sawtooth(0..1) at fsw frequency
                let fsw = if bloque.n_param > 3 { bloque.param[3] } else { 10000.0 };
                let period = 1.0 / fsw;
                let phase = (t / period).fract();
                let next_phase = ((t + dt) / period).fract();
                
                // Check for carrier crossing (rising edge)
                if next_phase < phase {
                    // Rising edge of carrier - switching event
                    let duty = if bloque.n_in > 1 { 
                        bloque.get_input(&modelo.sig, 1).clamp(0.0, 1.0) 
                    } else { 0.5 };
                    
                    // Time within step when crossing occurs
                    let t_cross = t + dt * (1.0 - phase) / (next_phase + 1.0 - phase);
                    
                    events.push(PwmEvent {
                        block_idx,
                        switch_time: t_cross.min(t + dt),
                        new_state: if phase < duty { 1 } else { 0 },
                    });
                }
                
                // Check for falling edge (duty cycle crossing)
                let duty = if bloque.n_in > 1 { 
                    bloque.get_input(&modelo.sig, 1).clamp(0.0, 1.0) 
                } else { 0.5 };
                let duty_next = if bloque.n_in > 1 {
                    // Approximate: assume duty doesn't change within step
                    duty
                } else { 0.5 };
                
                // Rising edge at phase=0, falling edge at phase=duty
                let duty_cross_t = t + (duty - phase) * period;
                if duty_cross_t > t && duty_cross_t <= t + dt {
                    events.push(PwmEvent {
                        block_idx,
                        switch_time: duty_cross_t,
                        new_state: 0,
                    });
                }
            }
            OpCode::PWM | OpCode::PWMSPWM | OpCode::PWMSVPWM => {
                // Generic PWM blocks
                let fsw = if bloque.n_param > 0 { bloque.param[0] } else { 10000.0 };
                let period = 1.0 / fsw;
                let phase = (t / period).fract();
                let next_phase = ((t + dt) / period).fract();
                
                if next_phase < phase {
                    let duty = if bloque.n_in > 0 {
                        bloque.get_input(&modelo.sig, 0).clamp(0.0, 1.0)
                    } else { 0.5 };
                    
                    let t_cross = t + dt * (1.0 - phase) / (next_phase + 1.0 - phase);
                    events.push(PwmEvent {
                        block_idx,
                        switch_time: t_cross.min(t + dt),
                        new_state: if phase < duty { 1 } else { 0 },
                    });
                }
            }
            _ => {}
        }
    }
    
    // Sort events by time
    events.sort_by(|a, b| a.switch_time.partial_cmp(&b.switch_time).unwrap());
}
