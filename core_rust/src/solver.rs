//! Solver module - integration methods and algebraic loop solver

use crate::{Bloque, Modelo, OpCode, SimError, SimResult};

/// Integration method
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum IntegrationMethod {
    Euler = 0,
    RK4 = 1,
    Trapezoidal = 2,
    RK45 = 3,  // Dormand-Prince adaptive step
}

impl From<i32> for IntegrationMethod {
    fn from(val: i32) -> Self {
        match val {
            0 => IntegrationMethod::Euler,
            1 => IntegrationMethod::RK4,
            2 => IntegrationMethod::Trapezoidal,
            3 => IntegrationMethod::RK45,
            _ => IntegrationMethod::Euler,
        }
    }
}

/// Configuration for adaptive solvers
#[derive(Debug, Clone)]
pub struct SolverConfig {
    pub rel_tol: f64,
    pub abs_tol: f64,
    pub min_dt: f64,
    pub max_dt: f64,
    pub init_dt: f64,
}

impl Default for SolverConfig {
    fn default() -> Self {
        Self {
            rel_tol: 1e-6,
            abs_tol: 1e-9,
            min_dt: 1e-12,
            max_dt: 1e-3,
            init_dt: 1e-6,
        }
    }
}

/// Algebraic loop solver using fixed-point iteration
pub struct AlgebraicSolver {
    pub max_iter: usize,
    pub tol: f64,
    pub w_opt: f64,
}

impl AlgebraicSolver {
    pub fn new(max_iter: usize, tol: f64, w_opt: f64) -> Self {
        Self { max_iter, tol, w_opt }
    }

    pub fn solve(&self, modelo: &mut Modelo, alg_indices: &[usize]) -> SimResult<()> {
        let n_alg = alg_indices.len();
        if n_alg == 0 { return Ok(()); }

        let mut x_old = vec![0.0; n_alg];
        let mut x_new = vec![0.0; n_alg];

        // Initial guess
        for (i, &idx) in alg_indices.iter().enumerate() {
            x_old[i] = modelo.sig[idx];
        }

        for _iter in 0..self.max_iter {
            // Evaluate algebraic blocks
            let n = modelo.bloques.len();
            for i in 0..n {
                if alg_indices.contains(&(modelo.bloques[i].out_idx[0] as usize)) {
                    modelo.bloques[i].eval_estatico(&mut modelo.sig, modelo.t, modelo.dt);
                }
            }

            // Check convergence
            let mut max_diff = 0.0;
            for (i, &idx) in alg_indices.iter().enumerate() {
                x_new[i] = modelo.sig[idx];
                let diff = (x_new[i] - x_old[i]).abs();
                if diff > max_diff { max_diff = diff; }
            }

            if max_diff < self.tol {
                return Ok(());
            }

            // Relaxation
            for (i, &idx) in alg_indices.iter().enumerate() {
                modelo.sig[idx] = x_old[i] + self.w_opt * (x_new[i] - x_old[i]);
                x_old[i] = modelo.sig[idx];
            }
        }

        Err(SimError::ConvergenceFailed)
    }
}

/// State vector management
pub struct StateVector {
    pub values: Vec<f64>,
    pub block_offsets: Vec<(usize, usize)>, // (start, n_state) for each block
}

impl StateVector {
    pub fn new() -> Self {
        Self {
            values: Vec::new(),
            block_offsets: Vec::new(),
        }
    }

    pub fn collect_from_model(&mut self, modelo: &Modelo) {
        self.values.clear();
        self.block_offsets.clear();
        
        for bloque in &modelo.bloques {
            let start = self.values.len();
            self.values.extend_from_slice(&bloque.state);
            self.block_offsets.push((start, bloque.n_state));
        }
    }

    pub fn apply_to_model(&self, modelo: &mut Modelo) {
        for (i, bloque) in modelo.bloques.iter_mut().enumerate() {
            let (start, n) = self.block_offsets[i];
            if n > 0 {
                bloque.state.copy_from_slice(&self.values[start..start+n]);
            }
        }
    }
}

/// Euler integration
pub fn integrate_euler(
    bloques: &mut [Bloque],
    sig: &mut [f64],
    t: f64,
    dt: f64,
    x: &mut [f64],
    dx: &mut [f64],
    block_state_idx: &[(usize, usize, usize)], // (start, n_state, block_idx)
) {
    // Compute derivatives
    for (start, n_state, block_idx) in block_state_idx {
        if *n_state > 0 {
            bloques[*block_idx].deriv(sig, t, dt, &x[*start..*start+*n_state], &mut dx[*start..*start+*n_state]);
        }
    }

    // Update states
    for (start, n_state, _block_idx) in block_state_idx {
        for j in 0..*n_state {
            x[*start + j] += dt * dx[*start + j];
        }
    }
}

/// RK4 integration
pub fn integrate_rk4(
    bloques: &mut [Bloque],
    sig: &mut [f64],
    t: f64,
    dt: f64,
    x: &mut [f64],
    block_state_idx: &[(usize, usize, usize)], // (start, n_state, block_idx)
) {
    let n_total = x.len();
    let mut k1 = vec![0.0; n_total];
    let mut k2 = vec![0.0; n_total];
    let mut k3 = vec![0.0; n_total];
    let mut k4 = vec![0.0; n_total];
    let mut x_temp = vec![0.0; n_total];

    // k1
    for (start, n_state, block_idx) in block_state_idx {
        if *n_state > 0 {
            bloques[*block_idx].deriv(sig, t, dt, &x[*start..*start+*n_state], &mut k1[*start..*start+*n_state]);
        }
    }

    // k2
    for j in 0..n_total { x_temp[j] = x[j] + 0.5 * dt * k1[j]; }
    apply_temp_states(bloques, block_state_idx, &x_temp);
    for (start, n_state, block_idx) in block_state_idx {
        if *n_state > 0 {
            bloques[*block_idx].deriv(sig, t, dt, &x_temp[*start..*start+*n_state], &mut k2[*start..*start+*n_state]);
        }
    }

    // k3
    for j in 0..n_total { x_temp[j] = x[j] + 0.5 * dt * k2[j]; }
    apply_temp_states(bloques, block_state_idx, &x_temp);
    for (start, n_state, block_idx) in block_state_idx {
        if *n_state > 0 {
            bloques[*block_idx].deriv(sig, t, dt, &x_temp[*start..*start+*n_state], &mut k3[*start..*start+*n_state]);
        }
    }

    // k4
    for j in 0..n_total { x_temp[j] = x[j] + dt * k3[j]; }
    apply_temp_states(bloques, block_state_idx, &x_temp);
    for (start, n_state, block_idx) in block_state_idx {
        if *n_state > 0 {
            bloques[*block_idx].deriv(sig, t, dt, &x_temp[*start..*start+*n_state], &mut k4[*start..*start+*n_state]);
        }
    }

    // Update states
    for (start, n_state, _block_idx) in block_state_idx {
        for j in 0..*n_state {
            x[*start + j] += dt / 6.0 * (k1[*start+j] + 2.0*k2[*start+j] + 2.0*k3[*start+j] + k4[*start+j]);
        }
    }
}

fn apply_temp_states(bloques: &mut [Bloque], block_state_idx: &[(usize, usize, usize)], x_temp: &[f64]) {
    for (start, n_state, block_idx) in block_state_idx {
        if *n_state > 0 {
            for j in 0..*n_state {
                bloques[*block_idx].state[j] = x_temp[*start + j];
            }
        }
    }
}

/// Trapezoidal integration (Heun's method - predictor-corrector, explicit trapezoidal)
/// x_{n+1} = x_n + dt/2 * (f(t_n, x_n) + f(t_n+dt, x_n + dt*f(t_n, x_n)))
pub fn integrate_trapezoidal(
    bloques: &mut [Bloque],
    sig: &mut [f64],
    t: f64,
    dt: f64,
    x: &mut [f64],
    block_state_idx: &[(usize, usize, usize)], // (start, n_state, block_idx)
) {
    let n_total = x.len();
    let mut k1 = vec![0.0; n_total];
    let mut k2 = vec![0.0; n_total];
    let mut x_temp = vec![0.0; n_total];

    // k1 = f(t, x)
    for (start, n_state, block_idx) in block_state_idx {
        if *n_state > 0 {
            bloques[*block_idx].deriv(sig, t, dt, &x[*start..*start+*n_state], &mut k1[*start..*start+*n_state]);
        }
    }

    // Predictor: x_temp = x + dt * k1
    for j in 0..n_total {
        x_temp[j] = x[j] + dt * k1[j];
    }
    apply_temp_states(bloques, block_state_idx, &x_temp);

    // k2 = f(t+dt, x_temp)
    for (start, n_state, block_idx) in block_state_idx {
        if *n_state > 0 {
            bloques[*block_idx].deriv(sig, t + dt, dt, &x_temp[*start..*start+*n_state], &mut k2[*start..*start+*n_state]);
        }
    }

    // Corrector: x = x + dt/2 * (k1 + k2)
    for (start, n_state, _block_idx) in block_state_idx {
        for j in 0..*n_state {
            x[*start + j] += dt * 0.5 * (k1[*start + j] + k2[*start + j]);
        }
    }
}

/// RK45 (Dormand-Prince) adaptive step integration
/// Returns (accepted, new_dt, error_estimate)
pub fn integrate_rk45(
    bloques: &mut [Bloque],
    sig: &mut [f64],
    t: f64,
    dt: f64,
    x: &mut [f64],
    config: &SolverConfig,
    block_state_idx: &[(usize, usize, usize)], // (start, n_state, block_idx)
) -> SimResult<(bool, f64)> {
    let n_total = x.len();
    let mut k = vec![vec![0.0; n_total]; 7];
    let mut x_temp = vec![0.0; n_total];
    let mut x_5th = vec![0.0; n_total];
    let mut x_4th = vec![0.0; n_total];

    // Dormand-Prince coefficients
    // c = [0, 1/5, 3/10, 4/5, 8/9, 1, 1]
    // Butcher tableau for Dormand-Prince 5(4)
    let a = [
        [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        [1.0/5.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        [3.0/40.0, 9.0/40.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        [44.0/45.0, -56.0/15.0, 32.0/9.0, 0.0, 0.0, 0.0, 0.0],
        [19372.0/6561.0, -25360.0/2187.0, 64448.0/6561.0, -212.0/729.0, 0.0, 0.0, 0.0],
        [9017.0/3168.0, -355.0/33.0, 46732.0/5247.0, 49.0/176.0, -5103.0/18656.0, 0.0, 0.0],
        [35.0/384.0, 0.0, 500.0/1113.0, 125.0/192.0, -2187.0/6784.0, 11.0/84.0, 0.0],
    ];
    // 5th order weights (b5)
    let b5 = [35.0/384.0, 0.0, 500.0/1113.0, 125.0/192.0, -2187.0/6784.0, 11.0/84.0, 0.0];
    // 4th order weights (b4) for error estimation
    let b4 = [5179.0/57600.0, 0.0, 7571.0/16695.0, 393.0/640.0, -92097.0/339200.0, 187.0/2100.0, 1.0/40.0];

    // Compute k1..k7
    for stage in 0..7 {
        // x_temp = x + dt * sum(a[stage][j] * k[j])
        for j in 0..n_total {
            x_temp[j] = x[j];
            for s in 0..stage {
                x_temp[j] += dt * a[stage][s] * k[s][j];
            }
        }
        apply_temp_states(bloques, block_state_idx, &x_temp);
        
        // k[stage] = f(t + c[stage]*dt, x_temp)
        for (start, n_state, block_idx) in block_state_idx {
            if *n_state > 0 {
                let c_stage = match stage {
                    0 => 0.0, 1 => 1.0/5.0, 2 => 3.0/10.0, 3 => 4.0/5.0,
                    4 => 8.0/9.0, 5 => 1.0, 6 => 1.0, _ => 1.0,
                };
                bloques[*block_idx].deriv(sig, t + c_stage * dt, dt, &x_temp[*start..*start+*n_state], &mut k[stage][*start..*start+*n_state]);
            }
        }
    }

    // 5th order solution
    for j in 0..n_total {
        x_5th[j] = x[j];
        for s in 0..7 {
            x_5th[j] += dt * b5[s] * k[s][j];
        }
    }

    // 4th order solution (for error estimation)
    for j in 0..n_total {
        x_4th[j] = x[j];
        for s in 0..7 {
            x_4th[j] += dt * b4[s] * k[s][j];
        }
    }

    // Error estimate: difference between 5th and 4th order
    let mut max_error = 0.0;
    for j in 0..n_total {
        let scale = config.abs_tol + config.rel_tol * x[j].abs().max(x_5th[j].abs());
        let error = (x_5th[j] - x_4th[j]).abs() / scale.max(1e-15);
        if error > max_error { max_error = error; }
    }

    // Accept/reject step
    if max_error <= 1.0 {
        // Accept step
        x.copy_from_slice(&x_5th);
        
        // Compute new dt using PI controller
        let safety = 0.9;
        let min_factor = 0.2;
        let max_factor = 5.0;
        
        let factor = if max_error > 0.0 {
            (safety / max_error.powf(0.2)).clamp(min_factor, max_factor)
        } else {
            max_factor
        };
        
        let new_dt = (dt * factor).clamp(config.min_dt, config.max_dt);
        Ok((true, new_dt))
    } else {
        // Reject step, reduce dt
        let factor = 0.9 / max_error.powf(0.25);
        let new_dt = (dt * factor.clamp(0.1, 0.9)).max(config.min_dt);
        Ok((false, new_dt))
    }
}

/// Check for NaN/Inf in signals and states, return Err with block info if found
pub fn check_finite(modelo: &Modelo, phase: &str) -> SimResult<()> {
    // Check signals
    for (i, &val) in modelo.sig.iter().enumerate() {
        if !val.is_finite() {
            // Find which block produced this signal
            for (bi, bloque) in modelo.bloques.iter().enumerate() {
                for &out_idx in &bloque.out_idx {
                    if out_idx >= 0 && out_idx as usize == i {
                        return Err(SimError::ConvergenceFailed);
                    }
                }
            }
            return Err(SimError::ConvergenceFailed);
        }
    }
    
    // Check states
    for bloque in &modelo.bloques {
        for &s in &bloque.state {
            if !s.is_finite() {
                return Err(SimError::ConvergenceFailed);
            }
        }
    }
    Ok(())
}