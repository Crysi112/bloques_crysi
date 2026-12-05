//! Model structure and simulation loop

use crate::{Bloque, OpCode, SimError, SimResult};
use std::f64::consts::PI;

/// Modelo - main simulation container
pub struct Modelo {
    pub bloques: Vec<Bloque>,
    pub sig: Vec<f64>,
    pub alg_list: Vec<usize>,
    pub max_iter: usize,
    pub tol: f64,
    pub w_opt: f64,
    pub method: i32, // 0 = Euler, 1 = RK4
    pub t: f64,
    pub t_fin: f64,
    pub dt: f64,
    pub error_flag: i32,
}

impl Modelo {
    pub fn new(
        n_bloques: usize,
        n_sig: usize,
        n_alg: usize,
        max_iter: usize,
        tol: f64,
        w_opt: f64,
        method: i32,
        t_fin: f64,
        dt: f64,
    ) -> Self {
        Self {
            bloques: Vec::with_capacity(n_bloques),
            sig: vec![0.0; n_sig],
            alg_list: Vec::with_capacity(n_alg),
            max_iter,
            tol,
            w_opt,
            method,
            t: 0.0,
            t_fin,
            dt,
            error_flag: 0,
        }
    }

    pub fn add_bloque(&mut self, bloque: Bloque) {
        self.bloques.push(bloque);
    }

    pub fn set_alg_list(&mut self, alg_list: Vec<i64>) {
        self.alg_list = alg_list.into_iter().map(|x| x as usize).collect();
    }

    /// Run simulation for n_steps
    pub fn sim_run(&mut self, n_steps: usize, n_rec: usize, rec_idx: &[i64], rec_buf: &mut [Vec<f64>]) {
        // Initialize simulation
        self.sim_iniciar();
        
        // Record initial state (t=0)
        if n_rec > 0 && rec_buf.len() > 0 {
            for (i, &idx) in rec_idx.iter().enumerate() {
                if idx >= 0 && (idx as usize) < self.sig.len() && i < rec_buf[0].len() {
                    rec_buf[0][i] = self.sig[idx as usize];
                }
            }
        }
        
        for step in 0..n_steps {
            self.sim_paso();
            
            if n_rec > 0 && step + 1 < rec_buf.len() {
                for (i, &idx) in rec_idx.iter().enumerate() {
                    if idx >= 0 && (idx as usize) < self.sig.len() && i < rec_buf[step + 1].len() {
                        rec_buf[step + 1][i] = self.sig[idx as usize];
                    }
                }
            }
            
            if self.t > self.t_fin {
                break;
            }
        }
    }

    /// Initialize simulation
    pub fn sim_iniciar(&mut self) -> i32 {
        let n = self.bloques.len();
        for i in 0..n {
            self.bloques[i].init(&mut self.sig, self.t, self.dt);
        }
        0
    }

    /// Single simulation step
    pub fn sim_paso(&mut self) -> i32 {
        // Solve algebraic loops if any
        if !self.alg_list.is_empty() {
            self.solve_algebraic();
        }

        // Evaluate all blocks in order
        let n = self.bloques.len();
        for i in 0..n {
            self.bloques[i].eval_estatico(&mut self.sig, self.t, self.dt);
        }

        // Update discrete blocks
        let n = self.bloques.len();
        for i in 0..n {
            self.bloques[i].update(&mut self.sig, self.t, self.dt);
        }

        // Integrate continuous states (Euler or RK4)
        if self.method == 1 {
            self.integrate_rk4();
        } else {
            self.integrate_euler();
        }

        // Compute outputs
        let n = self.bloques.len();
        for i in 0..n {
            let state_copy = self.bloques[i].state.clone();
            self.bloques[i].out(&mut self.sig, self.t, self.dt, &state_copy);
        }

        self.t += self.dt;
        0
    }

    /// Save simulation state
    pub fn sim_guardar(&self, buf: &mut [f64]) {
        let mut idx = 0;
        buf[idx] = self.t; idx += 1;
        buf[idx] = self.error_flag as f64; idx += 1;
        
        for bloque in &self.bloques {
            for &s in &bloque.state {
                if idx < buf.len() { buf[idx] = s; idx += 1; }
            }
            for &w in &bloque.ws {
                if idx < buf.len() { buf[idx] = w; idx += 1; }
            }
            if idx < buf.len() { buf[idx] = bloque.t_next_update; idx += 1; }
        }
    }

    /// Restore simulation state
    pub fn sim_restaurar(&mut self, buf: &[f64]) {
        let mut idx = 0;
        self.t = buf[idx]; idx += 1;
        self.error_flag = buf[idx] as i32; idx += 1;
        
        for bloque in &mut self.bloques {
            for s in &mut bloque.state {
                if idx < buf.len() { *s = buf[idx]; idx += 1; }
            }
            for w in &mut bloque.ws {
                if idx < buf.len() { *w = buf[idx]; idx += 1; }
            }
            if idx < buf.len() { bloque.t_next_update = buf[idx]; idx += 1; }
        }
    }

    /// Solve algebraic equations using fixed-point iteration
    fn solve_algebraic(&mut self) {
        let n_alg = self.alg_list.len();
        if n_alg == 0 { return; }

        let mut x_old = vec![0.0; n_alg];
        let mut x_new = vec![0.0; n_alg];

        // Initial guess
        for (i, &idx) in self.alg_list.iter().enumerate() {
            x_old[i] = self.sig[idx];
        }

        for _iter in 0..self.max_iter {
            let n = self.bloques.len();
            for i in 0..n {
                if self.alg_list.contains(&(self.bloques[i].out_idx[0] as usize)) {
                    self.bloques[i].eval_estatico(&mut self.sig, self.t, self.dt);
                }
            }

            // Check convergence
            let mut max_diff = 0.0;
            for (i, &idx) in self.alg_list.iter().enumerate() {
                x_new[i] = self.sig[idx];
                let diff = (x_new[i] - x_old[i]).abs();
                if diff > max_diff { max_diff = diff; }
            }

            if max_diff < self.tol {
                return;
            }

            // Relaxation
            for (i, &idx) in self.alg_list.iter().enumerate() {
                self.sig[idx] = x_old[i] + self.w_opt * (x_new[i] - x_old[i]);
                x_old[i] = self.sig[idx];
            }
        }

        self.error_flag = 1; // Convergence failed
    }

    /// Euler integration
    fn integrate_euler(&mut self) {
        // Collect all states
        let mut x = Vec::new();
        let mut block_state_idx = Vec::new();
        
        for bloque in &self.bloques {
            let start = x.len();
            x.extend_from_slice(&bloque.state);
            block_state_idx.push((start, bloque.n_state));
        }

        // Compute derivatives
        let mut dx = vec![0.0; x.len()];
        let n = self.bloques.len();
        for i in 0..n {
            let (start, n_state) = block_state_idx[i];
            if n_state > 0 {
                self.bloques[i].deriv(&mut self.sig, self.t, self.dt, &x[start..start+n_state], &mut dx[start..start+n_state]);
            }
        }

        // Update states
        let dt = self.dt;
        let n = self.bloques.len();
        for i in 0..n {
            let (start, n_state) = block_state_idx[i];
            for j in 0..n_state {
                self.bloques[i].state[j] += dt * dx[start + j];
            }
        }
    }

    /// RK4 integration
    fn integrate_rk4(&mut self) {
        // Collect all states
        let mut x = Vec::new();
        let mut block_state_idx = Vec::new();
        
        for bloque in &self.bloques {
            let start = x.len();
            x.extend_from_slice(&bloque.state);
            block_state_idx.push((start, bloque.n_state));
        }

        let n_total = x.len();
        let mut k1 = vec![0.0; n_total];
        let mut k2 = vec![0.0; n_total];
        let mut k3 = vec![0.0; n_total];
        let mut k4 = vec![0.0; n_total];
        let mut x_temp = vec![0.0; n_total];
        let dt = self.dt;

        // k1
        let n = self.bloques.len();
        for i in 0..n {
            let (start, n_state) = block_state_idx[i];
            if n_state > 0 {
                self.bloques[i].deriv(&mut self.sig, self.t, self.dt, &x[start..start+n_state], &mut k1[start..start+n_state]);
            }
        }

        // k2
        for j in 0..n_total { x_temp[j] = x[j] + 0.5 * dt * k1[j]; }
        self.apply_temp_states(&block_state_idx, &x_temp);
        let n = self.bloques.len();
        for i in 0..n {
            let (start, n_state) = block_state_idx[i];
            if n_state > 0 {
                self.bloques[i].deriv(&mut self.sig, self.t, self.dt, &x_temp[start..start+n_state], &mut k2[start..start+n_state]);
            }
        }

        // k3
        for j in 0..n_total { x_temp[j] = x[j] + 0.5 * dt * k2[j]; }
        self.apply_temp_states(&block_state_idx, &x_temp);
        let n = self.bloques.len();
        for i in 0..n {
            let (start, n_state) = block_state_idx[i];
            if n_state > 0 {
                self.bloques[i].deriv(&mut self.sig, self.t, self.dt, &x_temp[start..start+n_state], &mut k3[start..start+n_state]);
            }
        }

        // k4
        for j in 0..n_total { x_temp[j] = x[j] + dt * k3[j]; }
        self.apply_temp_states(&block_state_idx, &x_temp);
        let n = self.bloques.len();
        for i in 0..n {
            let (start, n_state) = block_state_idx[i];
            if n_state > 0 {
                self.bloques[i].deriv(&mut self.sig, self.t, self.dt, &x_temp[start..start+n_state], &mut k4[start..start+n_state]);
            }
        }

        // Update states
        let n = self.bloques.len();
        for i in 0..n {
            let (start, n_state) = block_state_idx[i];
            for j in 0..n_state {
                self.bloques[i].state[j] += dt / 6.0 * (k1[start+j] + 2.0*k2[start+j] + 2.0*k3[start+j] + k4[start+j]);
            }
        }
    }

    fn apply_temp_states(&mut self, block_state_idx: &[(usize, usize)], x_temp: &[f64]) {
        let n = self.bloques.len();
        for i in 0..n {
            let (start, n_state) = block_state_idx[i];
            for j in 0..n_state {
                self.bloques[i].state[j] = x_temp[start + j];
            }
        }
    }
}