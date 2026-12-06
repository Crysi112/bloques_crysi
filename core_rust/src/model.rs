//! Model structure and simulation loop

use crate::Bloque;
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
    // Pre-allocated integration buffers (public for external solver access)
    pub int_x: Vec<f64>,
    pub int_dx: Vec<f64>,
    pub int_block_state_idx: Vec<(usize, usize)>,
    pub int_k1: Vec<f64>,
    pub int_k2: Vec<f64>,
    pub int_k3: Vec<f64>,
    pub int_k4: Vec<f64>,
    pub int_xtmp: Vec<f64>,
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
            int_x: Vec::new(),
            int_dx: Vec::new(),
            int_block_state_idx: Vec::new(),
            int_k1: Vec::new(),
            int_k2: Vec::new(),
            int_k3: Vec::new(),
            int_k4: Vec::new(),
            int_xtmp: Vec::new(),
        }
    }
    
    /// Prepare integration buffers (call after all blocks are added)
    pub fn prepare_integration_buffers(&mut self) {
        let mut total_states = 0;
        self.int_block_state_idx.clear();
        for bloque in &self.bloques {
            let start = total_states;
            total_states += bloque.n_state;
            if bloque.n_state > 0 {
                self.int_block_state_idx.push((start, bloque.n_state));
            }
        }
        if total_states != self.int_x.len() {
            self.int_x.resize(total_states, 0.0);
            self.int_dx.resize(total_states, 0.0);
            self.int_k1.resize(total_states, 0.0);
            self.int_k2.resize(total_states, 0.0);
            self.int_k3.resize(total_states, 0.0);
            self.int_k4.resize(total_states, 0.0);
            self.int_xtmp.resize(total_states, 0.0);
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
        self.prepare_integration_buffers();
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

    /// Euler integration (uses pre-allocated buffers)
    fn integrate_euler(&mut self) {
        // Collect all states into int_x
        let mut idx = 0;
        for bloque in &self.bloques {
            for &s in &bloque.state {
                if idx < self.int_x.len() {
                    self.int_x[idx] = s;
                    idx += 1;
                }
            }
        }

        // Compute derivatives
        self.int_dx.fill(0.0);
        for (start, n_state) in &self.int_block_state_idx {
            if *n_state > 0 && *start + *n_state <= self.int_x.len() {
                // Find the block index for this state range
                // We need to map from state range back to block
                // Since int_block_state_idx is in block order, we can iterate blocks in parallel
            }
        }
        
        // Better: iterate blocks directly and use their state slices
        let mut state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                let x_slice = &self.int_x[state_idx..state_idx + bloque.n_state];
                let dx_slice = &mut self.int_dx[state_idx..state_idx + bloque.n_state];
                bloque.deriv(&mut self.sig, self.t, self.dt, x_slice, dx_slice);
                state_idx += bloque.n_state;
            }
        }

        // Update states
        let dt = self.dt;
        state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                for j in 0..bloque.n_state {
                    bloque.state[j] += dt * self.int_dx[state_idx + j];
                }
                state_idx += bloque.n_state;
            }
        }
    }

    /// RK4 integration (uses pre-allocated buffers)
    fn integrate_rk4(&mut self) {
        // Collect all states into int_x
        let mut idx = 0;
        for bloque in &self.bloques {
            for &s in &bloque.state {
                if idx < self.int_x.len() {
                    self.int_x[idx] = s;
                    idx += 1;
                }
            }
        }
        let dt = self.dt;

        // k1
        self.int_k1.fill(0.0);
        let mut state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                let x_slice = &self.int_x[state_idx..state_idx + bloque.n_state];
                let k1_slice = &mut self.int_k1[state_idx..state_idx + bloque.n_state];
                bloque.deriv(&mut self.sig, self.t, self.dt, x_slice, k1_slice);
                state_idx += bloque.n_state;
            }
        }

        // k2: x_temp = x + 0.5*dt*k1, then apply to block states and compute k2
        state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                for j in 0..bloque.n_state {
                    self.int_xtmp[state_idx + j] = self.int_x[state_idx + j] + 0.5 * dt * self.int_k1[state_idx + j];
                }
                state_idx += bloque.n_state;
            }
        }
        // Apply x_temp to block states
        state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                for j in 0..bloque.n_state {
                    bloque.state[j] = self.int_xtmp[state_idx + j];
                }
                state_idx += bloque.n_state;
            }
        }
        self.int_k2.fill(0.0);
        state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                let x_slice = &self.int_xtmp[state_idx..state_idx + bloque.n_state];
                let k2_slice = &mut self.int_k2[state_idx..state_idx + bloque.n_state];
                bloque.deriv(&mut self.sig, self.t, self.dt, x_slice, k2_slice);
                state_idx += bloque.n_state;
            }
        }

        // k3: x_temp = x + 0.5*dt*k2, then apply to block states and compute k3
        state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                for j in 0..bloque.n_state {
                    self.int_xtmp[state_idx + j] = self.int_x[state_idx + j] + 0.5 * dt * self.int_k2[state_idx + j];
                }
                state_idx += bloque.n_state;
            }
        }
        // Apply x_temp to block states
        state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                for j in 0..bloque.n_state {
                    bloque.state[j] = self.int_xtmp[state_idx + j];
                }
                state_idx += bloque.n_state;
            }
        }
        self.int_k3.fill(0.0);
        state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                let x_slice = &self.int_xtmp[state_idx..state_idx + bloque.n_state];
                let k3_slice = &mut self.int_k3[state_idx..state_idx + bloque.n_state];
                bloque.deriv(&mut self.sig, self.t, self.dt, x_slice, k3_slice);
                state_idx += bloque.n_state;
            }
        }

        // k4: x_temp = x + dt*k3, then apply to block states and compute k4
        state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                for j in 0..bloque.n_state {
                    self.int_xtmp[state_idx + j] = self.int_x[state_idx + j] + dt * self.int_k3[state_idx + j];
                }
                state_idx += bloque.n_state;
            }
        }
        // Apply x_temp to block states
        state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                for j in 0..bloque.n_state {
                    bloque.state[j] = self.int_xtmp[state_idx + j];
                }
                state_idx += bloque.n_state;
            }
        }
        self.int_k4.fill(0.0);
        state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                let x_slice = &self.int_xtmp[state_idx..state_idx + bloque.n_state];
                let k4_slice = &mut self.int_k4[state_idx..state_idx + bloque.n_state];
                bloque.deriv(&mut self.sig, self.t, self.dt, x_slice, k4_slice);
                state_idx += bloque.n_state;
            }
        }

        // Update states: x += dt/6 * (k1 + 2*k2 + 2*k3 + k4)
        state_idx = 0;
        for bloque in &mut self.bloques {
            if bloque.n_state > 0 {
                for j in 0..bloque.n_state {
                    let k_sum = self.int_k1[state_idx + j] + 2.0 * self.int_k2[state_idx + j] + 2.0 * self.int_k3[state_idx + j] + self.int_k4[state_idx + j];
                    bloque.state[j] += dt / 6.0 * k_sum;
                }
                state_idx += bloque.n_state;
            }
        }
    }
}