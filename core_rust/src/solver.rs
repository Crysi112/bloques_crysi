//! Solver module - integration methods and algebraic loop solver

use crate::{Modelo, SimError, SimResult};

/// Integration method
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum IntegrationMethod {
    Euler = 0,
    RK4 = 1,
    Trapezoidal = 2,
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
pub fn integrate_euler(modelo: &mut Modelo, x: &mut [f64], dx: &mut [f64], dt: f64) {
    // Collect block state indices
    let mut block_state_idx = Vec::new();
    let mut offset = 0;
    for bloque in &modelo.bloques {
        if bloque.n_state > 0 {
            block_state_idx.push((offset, bloque.n_state));
            offset += bloque.n_state;
        }
    }

    // Compute derivatives
    for (start, n_state) in &block_state_idx {
        if *n_state > 0 {
            let block_idx = block_state_idx.iter().position(|&(s, _)| s == *start).unwrap_or(0);
            modelo.bloques[block_idx].deriv(&mut modelo.sig, modelo.t, modelo.dt, &x[*start..*start+*n_state], &mut dx[*start..*start+*n_state]);
        }
    }

    // Update states
    for (start, n_state) in &block_state_idx {
        for j in 0..*n_state {
            x[*start + j] += dt * dx[*start + j];
        }
    }
}

/// RK4 integration
pub fn integrate_rk4(modelo: &mut Modelo, x: &mut [f64], dt: f64) {
    // Collect block state indices
    let mut block_state_idx = Vec::new();
    let mut offset = 0;
    for bloque in &modelo.bloques {
        if bloque.n_state > 0 {
            block_state_idx.push((offset, bloque.n_state));
            offset += bloque.n_state;
        }
    }

    let n_total = x.len();
    let mut k1 = vec![0.0; n_total];
    let mut k2 = vec![0.0; n_total];
    let mut k3 = vec![0.0; n_total];
    let mut k4 = vec![0.0; n_total];
    let mut x_temp = vec![0.0; n_total];

    // k1
    for (start, n_state) in &block_state_idx {
        if *n_state > 0 {
            let block_idx = block_state_idx.iter().position(|&(s, _)| s == *start).unwrap_or(0);
            modelo.bloques[block_idx].deriv(&mut modelo.sig, modelo.t, modelo.dt, &x[*start..*start+*n_state], &mut k1[*start..*start+*n_state]);
        }
    }

    // k2
    for j in 0..n_total { x_temp[j] = x[j] + 0.5 * dt * k1[j]; }
    apply_temp_states(modelo, &block_state_idx, &x_temp);
    for (start, n_state) in &block_state_idx {
        if *n_state > 0 {
            let block_idx = block_state_idx.iter().position(|&(s, _)| s == *start).unwrap_or(0);
            modelo.bloques[block_idx].deriv(&mut modelo.sig, modelo.t, modelo.dt, &x_temp[*start..*start+*n_state], &mut k2[*start..*start+*n_state]);
        }
    }

    // k3
    for j in 0..n_total { x_temp[j] = x[j] + 0.5 * dt * k2[j]; }
    apply_temp_states(modelo, &block_state_idx, &x_temp);
    for (start, n_state) in &block_state_idx {
        if *n_state > 0 {
            let block_idx = block_state_idx.iter().position(|&(s, _)| s == *start).unwrap_or(0);
            modelo.bloques[block_idx].deriv(&mut modelo.sig, modelo.t, modelo.dt, &x_temp[*start..*start+*n_state], &mut k3[*start..*start+*n_state]);
        }
    }

    // k4
    for j in 0..n_total { x_temp[j] = x[j] + dt * k3[j]; }
    apply_temp_states(modelo, &block_state_idx, &x_temp);
    for (start, n_state) in &block_state_idx {
        if *n_state > 0 {
            let block_idx = block_state_idx.iter().position(|&(s, _)| s == *start).unwrap_or(0);
            modelo.bloques[block_idx].deriv(&mut modelo.sig, modelo.t, modelo.dt, &x_temp[*start..*start+*n_state], &mut k4[*start..*start+*n_state]);
        }
    }

    // Update states
    for (start, n_state) in &block_state_idx {
        for j in 0..*n_state {
            x[*start + j] += dt / 6.0 * (k1[*start+j] + 2.0*k2[*start+j] + 2.0*k3[*start+j] + k4[*start+j]);
        }
    }
}

fn apply_temp_states(modelo: &mut Modelo, block_state_idx: &[(usize, usize)], x_temp: &[f64]) {
    for (start, n_state) in block_state_idx {
        if *n_state > 0 {
            let block_idx = block_state_idx.iter().position(|&(s, _)| s == *start).unwrap_or(0);
            for j in 0..*n_state {
                modelo.bloques[block_idx].state[j] = x_temp[*start + j];
            }
        }
    }
}

/// Trapezoidal integration (for stiff systems)
pub fn integrate_trapezoidal(modelo: &mut Modelo, x: &mut [f64], _x_prev: &[f64], dt: f64) {
    // x = x_prev + dt/2 * (f(x) + f(x_prev))
    // This is implicit - would need Newton iteration
    // For now, fall back to Euler
    let mut dx = vec![0.0; x.len()];
    integrate_euler(modelo, x, &mut dx, dt);
}