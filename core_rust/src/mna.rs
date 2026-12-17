//! MNA (Modified Nodal Analysis) implementation

use crate::{Bloque, Modelo, SimError, SimResult};
use std::collections::HashMap;

const MNA_MAX_NX: usize = 128;
const MNA_MAX_SW: usize = 20;

/// MNA Subcircuit block
#[derive(Debug, Clone)]
pub struct MNABlock {
    pub nx: usize,
    pub nu: usize,
    pub n_sw_ctrl: usize,
    pub n_out: usize,
    pub n_diodos: usize,
    pub n_mv: usize,
    pub mv_pairs: Vec<(usize, usize)>,
    pub n_mi: usize,
    pub mi_indices: Vec<usize>,
    pub sw_ctrl_indices: Vec<usize>,
    pub diodos: Vec<Diode>,
    pub resistors: Vec<Resistor>,
    pub capacitors: Vec<Capacitor>,
    pub inductors: Vec<Inductor>,
    pub v_sources: Vec<VSource>,
    pub i_sources: Vec<ISource>,
    pub switches: Vec<Switch>,
    pub vcvs: Vec<VCVS>,
    pub vccs: Vec<VCCS>,
    pub mutual: Vec<MutualInductor>,
    pub precomputed: Option<PrecomputedMNA>,
    pub method: i32,
}

#[derive(Debug, Clone, Copy)]
pub struct Diode {
    pub n1: usize,
    pub n2: usize,
    pub vf: f64,
    pub ron: f64,
    pub roff: f64,
}

#[derive(Debug, Clone, Copy)]
pub struct Resistor {
    pub n1: usize,
    pub n2: usize,
    pub r: f64,
}

#[derive(Debug, Clone, Copy)]
pub struct Capacitor {
    pub n1: usize,
    pub n2: usize,
    pub c: f64,
}

#[derive(Debug, Clone, Copy)]
pub struct Inductor {
    pub n1: usize,
    pub n2: usize,
    pub current_idx: usize,
    pub l: f64,
}

#[derive(Debug, Clone, Copy)]
pub struct VSource {
    pub n1: usize,
    pub n2: usize,
    pub input_idx: usize,
    pub current_idx: usize,
}

#[derive(Debug, Clone, Copy)]
pub struct ISource {
    pub n1: usize,
    pub n2: usize,
    pub input_idx: usize,
}

#[derive(Debug, Clone, Copy)]
pub struct Switch {
    pub n1: usize,
    pub n2: usize,
    pub ron: f64,
    pub roff: f64,
}

#[derive(Debug, Clone, Copy)]
pub struct VCVS {
    pub n1: usize,
    pub n2: usize,
    pub input_idx: usize,
    pub current_idx: usize,
    pub gain: f64,
}

#[derive(Debug, Clone, Copy)]
pub struct VCCS {
    pub n1: usize,
    pub n2: usize,
    pub input_idx: usize,
    pub gm: f64,
}

#[derive(Debug, Clone, Copy)]
pub struct MutualInductor {
    pub n1: usize,
    pub n2: usize,
    pub n3: usize,
    pub n4: usize,
    pub i1: usize,
    pub i2: usize,
    pub l1: f64,
    pub l2: f64,
    pub m: f64,
}

#[derive(Debug, Clone)]
pub struct PrecomputedMNA {
    pub num_states: usize,
    pub bx: Vec<Vec<f64>>,  // [state][nx*nx]
    pub bu: Vec<Vec<f64>>,  // [state][nx*nu]
}

impl MNABlock {
    pub fn new() -> Self {
        Self {
            nx: 0,
            nu: 0,
            n_sw_ctrl: 0,
            n_out: 0,
            n_diodos: 0,
            n_mv: 0,
            mv_pairs: Vec::new(),
            n_mi: 0,
            mi_indices: Vec::new(),
            sw_ctrl_indices: Vec::new(),
            diodos: Vec::new(),
            resistors: Vec::new(),
            capacitors: Vec::new(),
            inductors: Vec::new(),
            v_sources: Vec::new(),
            i_sources: Vec::new(),
            switches: Vec::new(),
            vcvs: Vec::new(),
            vccs: Vec::new(),
            mutual: Vec::new(),
            precomputed: None,
            method: 0,
        }
    }

    pub fn parse_params(&mut self, params: &[f64]) -> SimResult<()> {
        if params.len() < 6 {
            return Err(SimError::InvalidParameter("MNA: insufficient parameters".to_string()));
        }

        let mut pos = 0;
        self.nx = params[pos] as usize; pos += 1;
        self.nu = params[pos] as usize; pos += 1;
        self.n_sw_ctrl = params[pos] as usize; pos += 1;
        self.n_out = params[pos] as usize; pos += 1;
        self.n_diodos = params[pos] as usize; pos += 1;
        self.n_mv = params[pos] as usize; pos += 1;

        // MV pairs
        self.mv_pairs.clear();
        for _ in 0..self.n_mv {
            if pos + 1 >= params.len() { break; }
            self.mv_pairs.push((params[pos] as usize, params[pos+1] as usize));
            pos += 2;
        }

        self.n_mi = params[pos] as usize; pos += 1;
        self.mi_indices.clear();
        for _ in 0..self.n_mi {
            if pos >= params.len() { break; }
            self.mi_indices.push(params[pos] as usize);
            pos += 1;
        }

        self.sw_ctrl_indices.clear();
        for _ in 0..self.n_sw_ctrl {
            if pos >= params.len() { break; }
            self.sw_ctrl_indices.push(params[pos] as usize);
            pos += 1;
        }

        // Diodes: 5 params each (n1, n2, vf, ron, roff)
        self.diodos.clear();
        for _ in 0..self.n_diodos {
            if pos + 4 >= params.len() { break; }
            self.diodos.push(Diode {
                n1: params[pos] as usize,
                n2: params[pos+1] as usize,
                vf: params[pos+2],
                ron: params[pos+3],
                roff: params[pos+4],
            });
            pos += 5;
        }

        // Resistors: n_R, then 3*n_R params (n1, n2, R)
        if pos >= params.len() { return Ok(()); }
        let n_r = params[pos] as usize; pos += 1;
        self.resistors.clear();
        for _ in 0..n_r {
            if pos + 2 >= params.len() { break; }
            self.resistors.push(Resistor {
                n1: params[pos] as usize,
                n2: params[pos+1] as usize,
                r: params[pos+2].max(1e-12),
            });
            pos += 3;
        }

        // Capacitors: n_C, then 3*n_C params (n1, n2, C)
        if pos >= params.len() { return Ok(()); }
        let n_c = params[pos] as usize; pos += 1;
        self.capacitors.clear();
        for _ in 0..n_c {
            if pos + 2 >= params.len() { break; }
            self.capacitors.push(Capacitor {
                n1: params[pos] as usize,
                n2: params[pos+1] as usize,
                c: params[pos+2],
            });
            pos += 3;
        }

        // Inductors: n_L, then 4*n_L params (n1, n2, current_idx, L)
        if pos >= params.len() { return Ok(()); }
        let n_l = params[pos] as usize; pos += 1;
        self.inductors.clear();
        for _ in 0..n_l {
            if pos + 3 >= params.len() { break; }
            self.inductors.push(Inductor {
                n1: params[pos] as usize,
                n2: params[pos+1] as usize,
                current_idx: params[pos+2] as usize,
                l: params[pos+3].max(1e-12),
            });
            pos += 4;
        }

        // Voltage sources: n_VS, then 4*n_VS params (n1, n2, input_idx, current_idx)
        if pos >= params.len() { return Ok(()); }
        let n_vs = params[pos] as usize; pos += 1;
        self.v_sources.clear();
        for _ in 0..n_vs {
            if pos + 3 >= params.len() { break; }
            self.v_sources.push(VSource {
                n1: params[pos] as usize,
                n2: params[pos+1] as usize,
                input_idx: params[pos+2] as usize,
                current_idx: params[pos+3] as usize,
            });
            pos += 4;
        }

        // Current sources: n_IS, then 3*n_IS params (n1, n2, input_idx)
        if pos >= params.len() { return Ok(()); }
        let n_is = params[pos] as usize; pos += 1;
        self.i_sources.clear();
        for _ in 0..n_is {
            if pos + 2 >= params.len() { break; }
            self.i_sources.push(ISource {
                n1: params[pos] as usize,
                n2: params[pos+1] as usize,
                input_idx: params[pos+2] as usize,
            });
            pos += 3;
        }

        // Switches (topology): n_SW_topo, then 4*n_SW_topo params (n1, n2, ron, roff)
        if pos >= params.len() { return Ok(()); }
        let n_sw_topo = params[pos] as usize; pos += 1;
        self.switches.clear();
        for _ in 0..n_sw_topo {
            if pos + 3 >= params.len() { break; }
            self.switches.push(Switch {
                n1: params[pos] as usize,
                n2: params[pos+1] as usize,
                ron: params[pos+2].max(1e-12),
                roff: params[pos+3].max(1e-12),
            });
            pos += 4;
        }

        // VCVS: n_vcvs, then 5*n_vcvs params (n1, n2, input_idx, current_idx, gain)
        if pos >= params.len() { return Ok(()); }
        let n_vcvs = params[pos] as usize; pos += 1;
        self.vcvs.clear();
        for _ in 0..n_vcvs {
            if pos + 4 >= params.len() { break; }
            self.vcvs.push(VCVS {
                n1: params[pos] as usize,
                n2: params[pos+1] as usize,
                input_idx: params[pos+2] as usize,
                current_idx: params[pos+3] as usize,
                gain: params[pos+4],
            });
            pos += 5;
        }

        // VCCS: n_vccs, then 4*n_vccs params (n1, n2, input_idx, gm)
        if pos >= params.len() { return Ok(()); }
        let n_vccs = params[pos] as usize; pos += 1;
        self.vccs.clear();
        for _ in 0..n_vccs {
            if pos + 3 >= params.len() { break; }
            self.vccs.push(VCCS {
                n1: params[pos] as usize,
                n2: params[pos+1] as usize,
                input_idx: params[pos+2] as usize,
                gm: params[pos+3],
            });
            pos += 4;
        }

        // Mutual inductors: n_mut, then 9*n_mut params
        if pos >= params.len() { return Ok(()); }
        let n_mut = params[pos] as usize; pos += 1;
        self.mutual.clear();
        for _ in 0..n_mut {
            if pos + 8 >= params.len() { break; }
            self.mutual.push(MutualInductor {
                n1: params[pos] as usize,
                n2: params[pos+1] as usize,
                n3: params[pos+2] as usize,
                n4: params[pos+3] as usize,
                i1: params[pos+4] as usize,
                i2: params[pos+5] as usize,
                l1: params[pos+6],
                l2: params[pos+7],
                m: params[pos+8],
            });
            pos += 9;
        }

        // Method (optional)
        if pos < params.len() {
            self.method = params[pos] as i32;
            pos += 1;
        }

        // Precomputed matrices (optional)
        if pos < params.len() {
            let flag = params[pos] as i32; pos += 1;
            if flag == 1 && pos < params.len() {
                let num_states = params[pos] as usize; pos += 1;
                let mut bx = Vec::with_capacity(num_states);
                let mut bu = Vec::with_capacity(num_states);
                let bx_sz = self.nx * self.nx;
                let bu_sz = self.nx * self.nu;
                let blk_sz = bx_sz + bu_sz;
                
                for _ in 0..num_states {
                    if pos + blk_sz > params.len() { break; }
                    let mut bx_state = vec![0.0; bx_sz];
                    let mut bu_state = vec![0.0; bu_sz];
                    bx_state.copy_from_slice(&params[pos..pos+bx_sz]);
                    pos += bx_sz;
                    bu_state.copy_from_slice(&params[pos..pos+bu_sz]);
                    pos += bu_sz;
                    bx.push(bx_state);
                    bu.push(bu_state);
                }
                self.precomputed = Some(PrecomputedMNA { num_states, bx, bu });
            }
        }

        Ok(())
    }

    pub fn update(&mut self, modelo: &mut crate::Modelo, bloque: &mut crate::Bloque) {
        let dt = bloque.dt.max(1e-12);
        let cur_inv = if self.method == 1 { 2.0 / dt } else { 1.0 / dt };
        
        // Read switch control signals
        let mut sw_state = vec![0; self.n_sw_ctrl];
        for (i, &idx) in self.sw_ctrl_indices.iter().enumerate() {
            if idx < bloque.n_in {
                let sig_idx = bloque.in_idx[idx] as usize;
                if sig_idx < modelo.sig.len() {
                    sw_state[i] = if modelo.sig[sig_idx] > 0.5 { 1 } else { 0 };
                }
            }
        }

        let x_prev = bloque.state.clone();

        if let Some(pre) = &self.precomputed {
            self.update_precomputed(modelo, bloque, &x_prev, &sw_state, cur_inv, dt);
        } else {
            self.update_lu(modelo, bloque, &x_prev, &sw_state, cur_inv, dt);
        }
    }

    fn update_precomputed(&mut self, modelo: &mut crate::Modelo, bloque: &mut crate::Bloque, x_prev: &[f64], sw_state: &[i32], cur_inv: f64, dt: f64) {
        let pre = self.precomputed.as_ref().unwrap();
        
        // Determine diode states from previous step
        let mut diode_state = vec![0; self.n_diodos];
        for (d, diode) in self.diodos.iter().enumerate() {
            let va = if diode.n1 < x_prev.len() { x_prev[diode.n1] } else { 0.0 };
            let vc = if diode.n2 < x_prev.len() { x_prev[diode.n2] } else { 0.0 };
            diode_state[d] = if (va - vc) > diode.vf { 1 } else { 0 };
        }

        let mut x_new = vec![0.0; self.nx];

        // Fixed-point iteration for diode states
        for _iter in 0..5 {
            // Compute state index
            let mut estado = 0usize;
            for s in 0..self.n_sw_ctrl { if sw_state[s] == 1 { estado |= 1 << s; } }
            for d in 0..self.n_diodos { if diode_state[d] == 1 { estado |= 1 << (self.n_sw_ctrl + d); } }
            estado = estado.min(pre.num_states - 1);

            let bx = &pre.bx[estado];
            let bu = &pre.bu[estado];

            // x = Bx * x_prev + Bu * u
            for i in 0..self.nx {
                let mut acc = 0.0;
                for j in 0..self.nx { acc += bx[i*self.nx + j] * x_prev[j]; }
                for j in 0..self.nu {
                    if j < bloque.n_in {
                        let sig_idx = bloque.in_idx[j] as usize;
                        if sig_idx < modelo.sig.len() {
                            acc += bu[i*self.nu + j] * modelo.sig[sig_idx];
                        }
                    }
                }
                x_new[i] = acc;
            }

            // Apply diode Vf correction if needed
            let mut need_vf = false;
            let mut b_diode = vec![0.0; self.nx];
            for d in &self.diodos {
                if d.vf.abs() > 1e-12 {
                    need_vf = true;
                }
            }

            if need_vf {
                // Rebuild matrices for Vf correction
                let (g, c) = self.build_gc_matrices(sw_state, &diode_state);
                let mut ap = vec![vec![0.0; self.nx]; self.nx];
                for i in 0..self.nx {
                    for j in 0..self.nx {
                        ap[i][j] = g[i][j] + c[i][j] * cur_inv;
                    }
                    let rs: f64 = ap[i].iter().map(|v| v.abs()).sum();
                    if rs < 1e-14 { ap[i][i] += 1e-12; }
                }

                for d in &self.diodos {
                    if diode_state.iter().any(|&s| s == 1) { // Simplified check
                        let g_d = 1.0 / d.ron;
                        if d.n1 < self.nx { b_diode[d.n1] += g_d * d.vf; }
                        if d.n2 < self.nx { b_diode[d.n2] -= g_d * d.vf; }
                    }
                }

                let delta = lu_solve_dense(&mut ap, &mut b_diode);
                for i in 0..self.nx { x_new[i] += delta[i]; }
            }

            // Check diode state changes
            let mut changed = false;
            for (d, diode) in self.diodos.iter().enumerate() {
                let va = if diode.n1 < x_new.len() { x_new[diode.n1] } else { 0.0 };
                let vc = if diode.n2 < x_new.len() { x_new[diode.n2] } else { 0.0 };
                if diode_state[d] == 0 {
                    if (va - vc) > diode.vf { diode_state[d] = 1; changed = true; }
                } else {
                    let id = (va - vc - diode.vf) / diode.ron;
                    if id < -1e-9 { diode_state[d] = 0; changed = true; }
                }
            }
            if !changed { break; }
        }

        bloque.state = x_new;
        self.write_outputs(&mut modelo.sig, bloque);
    }

    fn update_lu(&mut self, modelo: &mut crate::Modelo, bloque: &mut crate::Bloque, x_prev: &[f64], sw_state: &[i32], cur_inv: f64, dt: f64) {
        // Build G, C, W matrices
        let mut g = vec![vec![0.0; self.nx]; self.nx];
        let mut c = vec![vec![0.0; self.nx]; self.nx];
        let mut w = vec![vec![0.0; self.nu]; self.nx];
        let mut b_diode = vec![0.0; self.nx];

        // Initial diode states
        let mut diode_state = vec![0; self.n_diodos];
        for (d, diode) in self.diodos.iter().enumerate() {
            let va = if diode.n1 < x_prev.len() { x_prev[diode.n1] } else { 0.0 };
            let vc = if diode.n2 < x_prev.len() { x_prev[diode.n2] } else { 0.0 };
            diode_state[d] = if (va - vc) > diode.vf { 1 } else { 0 };
        }

        let mut x_new = vec![0.0; self.nx];

        for _iter in 0..5 {
            // Clear matrices
            for i in 0..self.nx {
                b_diode[i] = 0.0;
                for j in 0..self.nx { g[i][j] = 0.0; c[i][j] = 0.0; }
                for j in 0..self.nu { w[i][j] = 0.0; }
            }

            // Resistors
            for r in &self.resistors {
                let g_val = 1.0 / r.r;
                if r.n1 < self.nx { g[r.n1][r.n1] += g_val; }
                if r.n2 < self.nx { g[r.n2][r.n2] += g_val; }
                if r.n1 < self.nx && r.n2 < self.nx {
                    g[r.n1][r.n2] -= g_val;
                    g[r.n2][r.n1] -= g_val;
                }
            }

            // Capacitors
            for cap in &self.capacitors {
                if cap.n1 < self.nx { c[cap.n1][cap.n1] += cap.c; }
                if cap.n2 < self.nx { c[cap.n2][cap.n2] += cap.c; }
                if cap.n1 < self.nx && cap.n2 < self.nx {
                    c[cap.n1][cap.n2] -= cap.c;
                    c[cap.n2][cap.n1] -= cap.c;
                }
            }

            // Inductors
            for ind in &self.inductors {
                if ind.n1 < self.nx && ind.current_idx < self.nx {
                    g[ind.n1][ind.current_idx] += 1.0;
                    g[ind.current_idx][ind.n1] += 1.0;
                }
                if ind.n2 < self.nx && ind.current_idx < self.nx {
                    g[ind.n2][ind.current_idx] -= 1.0;
                    g[ind.current_idx][ind.n2] -= 1.0;
                }
                if ind.current_idx < self.nx { c[ind.current_idx][ind.current_idx] = -ind.l; }
            }

            // Voltage sources
            for vs in &self.v_sources {
                if vs.n1 < self.nx && vs.current_idx < self.nx {
                    g[vs.n1][vs.current_idx] += 1.0;
                    g[vs.current_idx][vs.n1] += 1.0;
                }
                if vs.n2 < self.nx && vs.current_idx < self.nx {
                    g[vs.n2][vs.current_idx] -= 1.0;
                    g[vs.current_idx][vs.n2] -= 1.0;
                }
                if vs.current_idx < self.nx && vs.input_idx < self.nu {
                    w[vs.current_idx][vs.input_idx] = 1.0;
                }
            }

            // Current sources
            for is in &self.i_sources {
                if is.n1 < self.nx && is.input_idx < self.nu {
                    w[is.n1][is.input_idx] -= 1.0;
                }
                if is.n2 < self.nx && is.input_idx < self.nu {
                    w[is.n2][is.input_idx] += 1.0;
                }
            }

            // Switches
            for (i, sw) in self.switches.iter().enumerate() {
                let r = if i < sw_state.len() && sw_state[i] == 1 { sw.ron } else { sw.roff };
                let g_val = 1.0 / r;
                if sw.n1 < self.nx { g[sw.n1][sw.n1] += g_val; }
                if sw.n2 < self.nx { g[sw.n2][sw.n2] += g_val; }
                if sw.n1 < self.nx && sw.n2 < self.nx {
                    g[sw.n1][sw.n2] -= g_val;
                    g[sw.n2][sw.n1] -= g_val;
                }
            }

            // Diodes
            for (i, d) in self.diodos.iter().enumerate() {
                let r = if diode_state[i] == 1 { d.ron } else { d.roff };
                let g_val = 1.0 / r;
                if d.n1 < self.nx { g[d.n1][d.n1] += g_val; }
                if d.n2 < self.nx { g[d.n2][d.n2] += g_val; }
                if d.n1 < self.nx && d.n2 < self.nx {
                    g[d.n1][d.n2] -= g_val;
                    g[d.n2][d.n1] -= g_val;
                }
                if diode_state[i] == 1 {
                    if d.n1 < self.nx { b_diode[d.n1] += g_val * d.vf; }
                    if d.n2 < self.nx { b_diode[d.n2] -= g_val * d.vf; }
                }
            }

            // VCVS
            for vcvs in &self.vcvs {
                if vcvs.n1 < self.nx && vcvs.current_idx < self.nx {
                    g[vcvs.n1][vcvs.current_idx] += 1.0;
                    g[vcvs.current_idx][vcvs.n1] += 1.0;
                }
                if vcvs.n2 < self.nx && vcvs.current_idx < self.nx {
                    g[vcvs.n2][vcvs.current_idx] -= 1.0;
                    g[vcvs.current_idx][vcvs.n2] -= 1.0;
                }
                if vcvs.current_idx < self.nx && vcvs.input_idx < self.nu {
                    w[vcvs.current_idx][vcvs.input_idx] = vcvs.gain;
                }
            }

            // VCCS
            for vccs in &self.vccs {
                if vccs.n1 < self.nx && vccs.input_idx < self.nu {
                    w[vccs.n1][vccs.input_idx] -= vccs.gm;
                }
                if vccs.n2 < self.nx && vccs.input_idx < self.nu {
                    w[vccs.n2][vccs.input_idx] += vccs.gm;
                }
            }

            // Mutual inductors
            for mut_ in &self.mutual {
                if mut_.n1 < self.nx && mut_.i1 < self.nx {
                    g[mut_.n1][mut_.i1] += 1.0;
                    g[mut_.i1][mut_.n1] += 1.0;
                }
                if mut_.n2 < self.nx && mut_.i1 < self.nx {
                    g[mut_.n2][mut_.i1] -= 1.0;
                    g[mut_.i1][mut_.n2] -= 1.0;
                }
                if mut_.n3 < self.nx && mut_.i2 < self.nx {
                    g[mut_.n3][mut_.i2] += 1.0;
                    g[mut_.i2][mut_.n3] += 1.0;
                }
                if mut_.n4 < self.nx && mut_.i2 < self.nx {
                    g[mut_.n4][mut_.i2] -= 1.0;
                    g[mut_.i2][mut_.n4] -= 1.0;
                }
                if mut_.i1 < self.nx { c[mut_.i1][mut_.i1] = -mut_.l1; }
                if mut_.i2 < self.nx { c[mut_.i2][mut_.i2] = -mut_.l2; }
                if mut_.i1 < self.nx && mut_.i2 < self.nx {
                    c[mut_.i1][mut_.i2] = -mut_.m;
                    c[mut_.i2][mut_.i1] = -mut_.m;
                }
            }

            // Build A = G + C*cur_inv
            let mut a = vec![vec![0.0; self.nx]; self.nx];
            for i in 0..self.nx {
                for j in 0..self.nx {
                    a[i][j] = g[i][j] + c[i][j] * cur_inv;
                }
                let rs: f64 = a[i].iter().map(|v| v.abs()).sum();
                if rs < 1e-14 { a[i][i] += 1e-12; }
            }

            // Build RHS
            let mut b = vec![0.0; self.nx];
            for i in 0..self.nx {
                let mut acc = b_diode[i];
                for j in 0..self.nu {
                    if j < bloque.n_in {
                        let sig_idx = bloque.in_idx[j] as usize;
                        if sig_idx < modelo.sig.len() {
                            acc += w[i][j] * modelo.sig[sig_idx];
                        }
                    }
                }
                for j in 0..self.nx {
                    acc += c[i][j] * cur_inv * x_prev[j];
                }
                if self.method == 1 {
                    // Trapezoidal - needs history (simplified)
                }
                b[i] = acc;
            }

            // Solve
            let delta = lu_solve_dense(&mut a, &mut b);
            for i in 0..self.nx { x_new[i] = delta[i]; }

            // Check diode changes
            let mut changed = false;
            for (d, diode) in self.diodos.iter().enumerate() {
                let va = if diode.n1 < x_new.len() { x_new[diode.n1] } else { 0.0 };
                let vc = if diode.n2 < x_new.len() { x_new[diode.n2] } else { 0.0 };
                if diode_state[d] == 0 {
                    if (va - vc) > diode.vf { diode_state[d] = 1; changed = true; }
                } else {
                    let id = (va - vc - diode.vf) / diode.ron;
                    if id < -1e-9 { diode_state[d] = 0; changed = true; }
                }
            }
            if !changed { break; }
        }

        bloque.state = x_new;
        self.write_outputs(&mut modelo.sig, bloque);
    }

    fn build_gc_matrices(&self, sw_state: &[i32], diode_state: &[i32]) -> (Vec<Vec<f64>>, Vec<Vec<f64>>) {
        let mut g = vec![vec![0.0; self.nx]; self.nx];
        let mut c = vec![vec![0.0; self.nx]; self.nx];

        for r in &self.resistors {
            let g_val = 1.0 / r.r;
            if r.n1 < self.nx { g[r.n1][r.n1] += g_val; }
            if r.n2 < self.nx { g[r.n2][r.n2] += g_val; }
            if r.n1 < self.nx && r.n2 < self.nx {
                g[r.n1][r.n2] -= g_val;
                g[r.n2][r.n1] -= g_val;
            }
        }

        for cap in &self.capacitors {
            if cap.n1 < self.nx { c[cap.n1][cap.n1] += cap.c; }
            if cap.n2 < self.nx { c[cap.n2][cap.n2] += cap.c; }
            if cap.n1 < self.nx && cap.n2 < self.nx {
                c[cap.n1][cap.n2] -= cap.c;
                c[cap.n2][cap.n1] -= cap.c;
            }
        }

        for ind in &self.inductors {
            if ind.n1 < self.nx && ind.current_idx < self.nx {
                g[ind.n1][ind.current_idx] += 1.0;
                g[ind.current_idx][ind.n1] += 1.0;
            }
            if ind.n2 < self.nx && ind.current_idx < self.nx {
                g[ind.n2][ind.current_idx] -= 1.0;
                g[ind.current_idx][ind.n2] -= 1.0;
            }
            if ind.current_idx < self.nx { c[ind.current_idx][ind.current_idx] = -ind.l; }
        }

        for vs in &self.v_sources {
            if vs.n1 < self.nx && vs.current_idx < self.nx {
                g[vs.n1][vs.current_idx] += 1.0;
                g[vs.current_idx][vs.n1] += 1.0;
            }
            if vs.n2 < self.nx && vs.current_idx < self.nx {
                g[vs.n2][vs.current_idx] -= 1.0;
                g[vs.current_idx][vs.n2] -= 1.0;
            }
        }

        for (i, sw) in self.switches.iter().enumerate() {
            let r = if i < sw_state.len() && sw_state[i] == 1 { sw.ron } else { sw.roff };
            let g_val = 1.0 / r;
            if sw.n1 < self.nx { g[sw.n1][sw.n1] += g_val; }
            if sw.n2 < self.nx { g[sw.n2][sw.n2] += g_val; }
            if sw.n1 < self.nx && sw.n2 < self.nx {
                g[sw.n1][sw.n2] -= g_val;
                g[sw.n2][sw.n1] -= g_val;
            }
        }

        for (i, d) in self.diodos.iter().enumerate() {
            let r = if diode_state[i] == 1 { d.ron } else { d.roff };
            let g_val = 1.0 / r;
            if d.n1 < self.nx { g[d.n1][d.n1] += g_val; }
            if d.n2 < self.nx { g[d.n2][d.n2] += g_val; }
            if d.n1 < self.nx && d.n2 < self.nx {
                g[d.n1][d.n2] -= g_val;
                g[d.n2][d.n1] -= g_val;
            }
        }

        for vcvs in &self.vcvs {
            if vcvs.n1 < self.nx && vcvs.current_idx < self.nx {
                g[vcvs.n1][vcvs.current_idx] += 1.0;
                g[vcvs.current_idx][vcvs.n1] += 1.0;
            }
            if vcvs.n2 < self.nx && vcvs.current_idx < self.nx {
                g[vcvs.n2][vcvs.current_idx] -= 1.0;
                g[vcvs.current_idx][vcvs.n2] -= 1.0;
            }
        }

        for mut_ in &self.mutual {
            if mut_.n1 < self.nx && mut_.i1 < self.nx {
                g[mut_.n1][mut_.i1] += 1.0;
                g[mut_.i1][mut_.n1] += 1.0;
            }
            if mut_.n2 < self.nx && mut_.i1 < self.nx {
                g[mut_.n2][mut_.i1] -= 1.0;
                g[mut_.i1][mut_.n2] -= 1.0;
            }
            if mut_.n3 < self.nx && mut_.i2 < self.nx {
                g[mut_.n3][mut_.i2] += 1.0;
                g[mut_.i2][mut_.n3] += 1.0;
            }
            if mut_.n4 < self.nx && mut_.i2 < self.nx {
                g[mut_.n4][mut_.i2] -= 1.0;
                g[mut_.i2][mut_.n4] -= 1.0;
            }
            if mut_.i1 < self.nx { c[mut_.i1][mut_.i1] = -mut_.l1; }
            if mut_.i2 < self.nx { c[mut_.i2][mut_.i2] = -mut_.l2; }
            if mut_.i1 < self.nx && mut_.i2 < self.nx {
                c[mut_.i1][mut_.i2] = -mut_.m;
                c[mut_.i2][mut_.i1] = -mut_.m;
            }
        }

        (g, c)
    }

    fn write_outputs(&self, sig: &mut [f64], bloque: &mut crate::Bloque) {
        for (i, (n1, n2)) in self.mv_pairs.iter().enumerate() {
            let v1 = if *n1 < bloque.state.len() { bloque.state[*n1] } else { 0.0 };
            let v2 = if *n2 < bloque.state.len() { bloque.state[*n2] } else { 0.0 };
            if i < bloque.n_out {
                bloque.set_output(sig, i, v1 - v2);
            }
        }
        for (i, &idx) in self.mi_indices.iter().enumerate() {
            let curr = if idx < bloque.state.len() { bloque.state[idx] } else { 0.0 };
            if self.n_mv + i < bloque.n_out {
                bloque.set_output(sig, self.n_mv + i, curr);
            }
        }
    }
}

/// Dense LU solver
fn lu_solve_dense(a: &mut [Vec<f64>], b: &mut [f64]) -> Vec<f64> {
    let n = a.len();
    let mut x = vec![0.0; n];

    // LU decomposition with partial pivoting
    for k in 0..n {
        // Find pivot
        let mut piv = k;
        let mut maxv = a[k][k].abs();
        for i in k+1..n {
            let v = a[i][k].abs();
            if v > maxv { maxv = v; piv = i; }
        }
        if maxv < 1e-14 { a[k][k] += 1e-12; }

        // Swap rows
        if piv != k {
            let temp_row = a[k].clone();
            a[k] = a[piv].clone();
            a[piv] = temp_row;
            let temp_b = b[k];
            b[k] = b[piv];
            b[piv] = temp_b;
        }

        let akk = a[k][k];
        if akk.abs() < 1e-18 { a[k][k] = if akk >= 0.0 { 1e-12 } else { -1e-12 }; }

        // Eliminate
        for i in k+1..n {
            let f = a[i][k] / a[k][k];
            a[i][k] = f;
            for j in k+1..n {
                a[i][j] -= f * a[k][j];
            }
            b[i] -= f * b[k];
        }
    }

    // Back substitution
    for i in (0..n).rev() {
        let mut s = b[i];
        for j in i+1..n {
            s -= a[i][j] * x[j];
        }
        let d = a[i][i];
        if d.abs() < 1e-18 { x[i] = if d >= 0.0 { 1e-12 } else { -1e-12 }; }
        else { x[i] = s / d; }
    }

    x
}

/// Result of MNA step with zero-crossing detection
#[derive(Debug, Clone)]
pub struct MnaStepResult {
    pub success: bool,
    pub x_new: Vec<f64>,
    pub zero_crossing: Option<ZeroCrossingEvent>,
    pub diode_states: Vec<i32>,
    pub switch_states: Vec<i32>,
}

/// Zero-crossing event detected during MNA step
#[derive(Debug, Clone)]
pub struct ZeroCrossingEvent {
    /// Time of crossing within [t, t+dt]
    pub t_cross: f64,
    /// Index of diode/switch that crossed
    pub element_idx: usize,
    /// Type: 0=diode, 1=switch
    pub element_type: u8,
    /// Previous state (0 or 1)
    pub prev_state: i32,
    /// New state (0 or 1)
    pub new_state: i32,
}

/// Update MNA system with zero-crossing detection and step subdivision
/// Returns the number of sub-steps taken and the final state
pub fn mna_update_with_zero_crossing(
    mna: &mut MNABlock,
    modelo: &mut Modelo,
    bloque: &mut Bloque,
    dt: f64,
    max_substeps: usize,
) -> SimResult<MnaStepResult> {
    let cur_inv = if mna.method == 1 { 2.0 / dt } else { 1.0 / dt };
    
    // Read switch control signals
    let mut sw_state = vec![0; mna.n_sw_ctrl];
    for (i, &idx) in mna.sw_ctrl_indices.iter().enumerate() {
        if idx < bloque.n_in {
            let sig_idx = bloque.in_idx[idx] as usize;
            if sig_idx < modelo.sig.len() {
                sw_state[i] = if modelo.sig[sig_idx] > 0.5 { 1 } else { 0 };
            }
        }
    }
    
    let x_prev = bloque.state.clone();
    
    // Initial diode states from previous step
    let mut diode_state = vec![0; mna.n_diodos];
    for (d, diode) in mna.diodos.iter().enumerate() {
        let va = if diode.n1 < x_prev.len() { x_prev[diode.n1] } else { 0.0 };
        let vc = if diode.n2 < x_prev.len() { x_prev[diode.n2] } else { 0.0 };
        diode_state[d] = if (va - vc) > diode.vf { 1 } else { 0 };
    }
    
    // Track if any zero-crossing was detected
    let mut crossing_event = None;
    let mut sub_dt = dt;
    let mut t_sub = 0.0;
    let mut x_new = x_prev.clone();
    
    for substep in 0..max_substeps {
        if t_sub >= dt - 1e-12 {
            break;
        }
        
        let remaining_dt = dt - t_sub;
        sub_dt = remaining_dt.min(dt / max_substeps as f64);
        
        // Build matrices and solve for this sub-step
        let mut g = vec![vec![0.0; mna.nx]; mna.nx];
        let mut c = vec![vec![0.0; mna.nx]; mna.nx];
        let mut w = vec![vec![0.0; mna.nu]; mna.nx];
        let mut b_diode = vec![0.0; mna.nx];
        
        // Build matrices (same as update_lu but with zero-crossing detection)
        // Resistors
        for r in &mna.resistors {
            let g_val = 1.0 / r.r;
            if r.n1 < mna.nx { g[r.n1][r.n1] += g_val; }
            if r.n2 < mna.nx { g[r.n2][r.n2] += g_val; }
            if r.n1 < mna.nx && r.n2 < mna.nx {
                g[r.n1][r.n2] -= g_val;
                g[r.n2][r.n1] -= g_val;
            }
        }
        
        // Capacitors
        for cap in &mna.capacitors {
            if cap.n1 < mna.nx { c[cap.n1][cap.n1] += cap.c; }
            if cap.n2 < mna.nx { c[cap.n2][cap.n2] += cap.c; }
            if cap.n1 < mna.nx && cap.n2 < mna.nx {
                c[cap.n1][cap.n2] -= cap.c;
                c[cap.n2][cap.n1] -= cap.c;
            }
        }
        
        // Inductors
        for ind in &mna.inductors {
            if ind.n1 < mna.nx && ind.current_idx < mna.nx {
                g[ind.n1][ind.current_idx] += 1.0;
                g[ind.current_idx][ind.n1] += 1.0;
            }
            if ind.n2 < mna.nx && ind.current_idx < mna.nx {
                g[ind.n2][ind.current_idx] -= 1.0;
                g[ind.current_idx][ind.n2] -= 1.0;
            }
            if ind.current_idx < mna.nx { c[ind.current_idx][ind.current_idx] = -ind.l; }
        }
        
        // Voltage sources
        for vs in &mna.v_sources {
            if vs.n1 < mna.nx && vs.current_idx < mna.nx {
                g[vs.n1][vs.current_idx] += 1.0;
                g[vs.current_idx][vs.n1] += 1.0;
            }
            if vs.n2 < mna.nx && vs.current_idx < mna.nx {
                g[vs.n2][vs.current_idx] -= 1.0;
                g[vs.current_idx][vs.n2] -= 1.0;
            }
            if vs.current_idx < mna.nx && vs.input_idx < mna.nu {
                w[vs.current_idx][vs.input_idx] = 1.0;
            }
        }
        
        // Current sources
        for is in &mna.i_sources {
            if is.n1 < mna.nx && is.input_idx < mna.nu {
                w[is.n1][is.input_idx] -= 1.0;
            }
            if is.n2 < mna.nx && is.input_idx < mna.nu {
                w[is.n2][is.input_idx] += 1.0;
            }
        }
        
        // Switches (topology)
        for (i, sw) in mna.switches.iter().enumerate() {
            let r = if i < sw_state.len() && sw_state[i] == 1 { sw.ron } else { sw.roff };
            let g_val = 1.0 / r;
            if sw.n1 < mna.nx { g[sw.n1][sw.n1] += g_val; }
            if sw.n2 < mna.nx { g[sw.n2][sw.n2] += g_val; }
            if sw.n1 < mna.nx && sw.n2 < mna.nx {
                g[sw.n1][sw.n2] -= g_val;
                g[sw.n2][sw.n1] -= g_val;
            }
        }
        
        // Diodes with zero-crossing detection
        for (i, d) in mna.diodos.iter().enumerate() {
            let r = if diode_state[i] == 1 { d.ron } else { d.roff };
            let g_val = 1.0 / r;
            if d.n1 < mna.nx { g[d.n1][d.n1] += g_val; }
            if d.n2 < mna.nx { g[d.n2][d.n2] += g_val; }
            if d.n1 < mna.nx && d.n2 < mna.nx {
                g[d.n1][d.n2] -= g_val;
                g[d.n2][d.n1] -= g_val;
            }
            if diode_state[i] == 1 {
                if d.n1 < mna.nx { b_diode[d.n1] += g_val * d.vf; }
                if d.n2 < mna.nx { b_diode[d.n2] -= g_val * d.vf; }
            }
        }
        
        // VCVS
        for vcvs in &mna.vcvs {
            if vcvs.n1 < mna.nx && vcvs.current_idx < mna.nx {
                g[vcvs.n1][vcvs.current_idx] += 1.0;
                g[vcvs.current_idx][vcvs.n1] += 1.0;
            }
            if vcvs.n2 < mna.nx && vcvs.current_idx < mna.nx {
                g[vcvs.n2][vcvs.current_idx] -= 1.0;
                g[vcvs.current_idx][vcvs.n2] -= 1.0;
            }
            if vcvs.current_idx < mna.nx && vcvs.input_idx < mna.nu {
                w[vcvs.current_idx][vcvs.input_idx] = vcvs.gain;
            }
        }
        
        // VCCS
        for vccs in &mna.vccs {
            if vccs.n1 < mna.nx && vccs.input_idx < mna.nu {
                w[vccs.n1][vccs.input_idx] -= vccs.gm;
            }
            if vccs.n2 < mna.nx && vccs.input_idx < mna.nu {
                w[vccs.n2][vccs.input_idx] += vccs.gm;
            }
        }
        
        // Mutual inductors
        for mut_ in &mna.mutual {
            if mut_.n1 < mna.nx && mut_.i1 < mna.nx {
                g[mut_.n1][mut_.i1] += 1.0;
                g[mut_.i1][mut_.n1] += 1.0;
            }
            if mut_.n2 < mna.nx && mut_.i1 < mna.nx {
                g[mut_.n2][mut_.i1] -= 1.0;
                g[mut_.i1][mut_.n2] -= 1.0;
            }
            if mut_.n3 < mna.nx && mut_.i2 < mna.nx {
                g[mut_.n3][mut_.i2] += 1.0;
                g[mut_.i2][mut_.n3] += 1.0;
            }
            if mut_.n4 < mna.nx && mut_.i2 < mna.nx {
                g[mut_.n4][mut_.i2] -= 1.0;
                g[mut_.i2][mut_.n4] -= 1.0;
            }
            if mut_.i1 < mna.nx { c[mut_.i1][mut_.i1] = -mut_.l1; }
            if mut_.i2 < mna.nx { c[mut_.i2][mut_.i2] = -mut_.l2; }
            if mut_.i1 < mna.nx && mut_.i2 < mna.nx {
                c[mut_.i1][mut_.i2] = -mut_.m;
                c[mut_.i2][mut_.i1] = -mut_.m;
            }
        }
        
        // Build A = G + C*cur_inv (using sub_dt)
        let sub_cur_inv = if mna.method == 1 { 2.0 / sub_dt } else { 1.0 / sub_dt };
        let mut a = vec![vec![0.0; mna.nx]; mna.nx];
        for i in 0..mna.nx {
            for j in 0..mna.nx {
                a[i][j] = g[i][j] + c[i][j] * sub_cur_inv;
            }
            let rs: f64 = a[i].iter().map(|v| v.abs()).sum();
            if rs < 1e-14 { a[i][i] += 1e-12; }
        }
        
        // Build RHS
        let mut b = vec![0.0; mna.nx];
        for i in 0..mna.nx {
            let mut acc = b_diode[i];
            for j in 0..mna.nu {
                if j < bloque.n_in {
                    let sig_idx = bloque.in_idx[j] as usize;
                    if sig_idx < modelo.sig.len() {
                        acc += w[i][j] * modelo.sig[sig_idx];
                    }
                }
            }
            for j in 0..mna.nx {
                acc += c[i][j] * sub_cur_inv * x_new[j];
            }
            if mna.method == 1 {
                // Trapezoidal uses x_prev from start of full step
                for j in 0..mna.nx {
                    acc += c[i][j] * sub_cur_inv * x_prev[j];
                }
            }
            b[i] = acc;
        }
        
        // Solve
        let delta = lu_solve_dense(&mut a, &mut b);
        let x_candidate = delta;
        
        // Check for zero-crossings in diodes
        let mut crossing = None;
        for (d, diode) in mna.diodos.iter().enumerate() {
            let va = if diode.n1 < x_candidate.len() { x_candidate[diode.n1] } else { 0.0 };
            let vc = if diode.n2 < x_candidate.len() { x_candidate[diode.n2] } else { 0.0 };
            let v_diff = va - vc;
            
            if diode_state[d] == 0 {
                // Diode was OFF, check if it turns ON
                if v_diff > diode.vf {
                    // Zero-crossing detected: diode turns ON
                    let v_diff_prev = if diode.n1 < x_new.len() { x_new[diode.n1] } else { 0.0 }
                                   - if diode.n2 < x_new.len() { x_new[diode.n2] } else { 0.0 };
                    
                    // Interpolate exact crossing time
                    if (v_diff - v_diff_prev).abs() > 1e-12 {
                        let frac = (diode.vf - v_diff_prev) / (v_diff - v_diff_prev);
                        let t_cross = t_sub + frac.max(0.0).min(1.0) * sub_dt;
                        crossing = Some(ZeroCrossingEvent {
                            t_cross,
                            element_idx: d,
                            element_type: 0, // diode
                            prev_state: 0,
                            new_state: 1,
                        });
                    }
                }
            } else {
                // Diode was ON, check if it turns OFF (current goes negative)
                let id = (v_diff - diode.vf) / diode.ron;
                if id < -1e-9 {
                    // Zero-crossing detected: diode turns OFF
                    let v_diff_prev = if diode.n1 < x_new.len() { x_new[diode.n1] } else { 0.0 }
                                   - if diode.n2 < x_new.len() { x_new[diode.n2] } else { 0.0 };
                    let id_prev = (v_diff_prev - diode.vf) / diode.ron;
                    
                    if (id - id_prev).abs() > 1e-12 {
                        let frac = (-id_prev) / (id - id_prev);
                        let t_cross = t_sub + frac.max(0.0).min(1.0) * sub_dt;
                        crossing = Some(ZeroCrossingEvent {
                            t_cross,
                            element_idx: d,
                            element_type: 0,
                            prev_state: 1,
                            new_state: 0,
                        });
                    }
                }
            }
        }
        
        // Check for zero-crossings in switches (topology switches)
        for (i, sw) in mna.switches.iter().enumerate() {
            if i < sw_state.len() {
                // Switches are controlled externally, but we can detect if control changes
                // This is handled by the PWM/event system, not here
            }
        }
        
        if let Some(zc) = crossing {
            crossing_event = Some(zc.clone());
            
            // Subdivide step: only advance to crossing time
            let actual_sub_dt = zc.t_cross - t_sub;
            if actual_sub_dt > 1e-12 {
                // Re-solve with exact sub_dt
                // For simplicity, accept the state at crossing and update diode state
                x_new = x_candidate;
                diode_state[zc.element_idx] = zc.new_state;
                t_sub = zc.t_cross;
            }
            // Continue with remaining time in next sub-step
        } else {
            // No crossing, accept full sub-step
            x_new = x_candidate;
            t_sub += sub_dt;
        }
    }
    
    // Final diode state check (fixed-point iteration for consistency)
    for _ in 0..3 {
        let mut changed = false;
        for (d, diode) in mna.diodos.iter().enumerate() {
            let va = if diode.n1 < x_new.len() { x_new[diode.n1] } else { 0.0 };
            let vc = if diode.n2 < x_new.len() { x_new[diode.n2] } else { 0.0 };
            if diode_state[d] == 0 {
                if (va - vc) > diode.vf { diode_state[d] = 1; changed = true; }
            } else {
                let id = (va - vc - diode.vf) / diode.ron;
                if id < -1e-9 { diode_state[d] = 0; changed = true; }
            }
        }
        if !changed { break; }
    }
    
    Ok(MnaStepResult {
        success: true,
        x_new,
        zero_crossing: crossing_event,
        diode_states: diode_state,
        switch_states: sw_state,
    })
}

/// Variant that takes block index to avoid borrow conflicts
pub fn mna_update_with_zero_crossing_by_idx(
    mna: &mut MNABlock,
    modelo: &mut Modelo,
    block_idx: usize,
    dt: f64,
    max_substeps: usize,
) -> SimResult<MnaStepResult> {
    // Clone the block's in_idx to avoid borrow conflict
    let in_idx = modelo.bloques[block_idx].in_idx.clone();
    let n_in = modelo.bloques[block_idx].n_in;
    
    // We need to manually inline the logic here to avoid double borrow
    // For now, just call the original with a workaround
    let cur_inv = if mna.method == 1 { 2.0 / dt } else { 1.0 / dt };
    
    // Read switch control signals using cloned in_idx
    let mut sw_state = vec![0; mna.n_sw_ctrl];
    for (i, &idx) in mna.sw_ctrl_indices.iter().enumerate() {
        if idx < n_in {
            let sig_idx = in_idx[idx] as usize;
            if sig_idx < modelo.sig.len() {
                sw_state[i] = if modelo.sig[sig_idx] > 0.5 { 1 } else { 0 };
            }
        }
    }
    
    let x_prev = modelo.bloques[block_idx].state.clone();
    
    // Initial diode states from previous step
    let mut diode_state = vec![0; mna.n_diodos];
    for (d, diode) in mna.diodos.iter().enumerate() {
        let va = if diode.n1 < x_prev.len() { x_prev[diode.n1] } else { 0.0 };
        let vc = if diode.n2 < x_prev.len() { x_prev[diode.n2] } else { 0.0 };
        diode_state[d] = if (va - vc) > diode.vf { 1 } else { 0 };
    }
    
    // Track if any zero-crossing was detected
    let mut crossing_event = None;
    let mut sub_dt = dt;
    let mut t_sub = 0.0;
    let mut x_new = x_prev.clone();
    
    for _substep in 0..max_substeps {
        if t_sub >= dt - 1e-12 {
            break;
        }
        
        let remaining_dt = dt - t_sub;
        sub_dt = remaining_dt.min(dt / max_substeps as f64);
        
        // Build matrices and solve for this sub-step
        let mut g = vec![vec![0.0; mna.nx]; mna.nx];
        let mut c = vec![vec![0.0; mna.nx]; mna.nx];
        let mut w = vec![vec![0.0; mna.nu]; mna.nx];
        let mut b_diode = vec![0.0; mna.nx];
        
        // Build matrices (same as update_lu but with zero-crossing detection)
        for r in &mna.resistors {
            let g_val = 1.0 / r.r;
            if r.n1 < mna.nx { g[r.n1][r.n1] += g_val; }
            if r.n2 < mna.nx { g[r.n2][r.n2] += g_val; }
            if r.n1 < mna.nx && r.n2 < mna.nx {
                g[r.n1][r.n2] -= g_val;
                g[r.n2][r.n1] -= g_val;
            }
        }
        
        for cap in &mna.capacitors {
            if cap.n1 < mna.nx { c[cap.n1][cap.n1] += cap.c; }
            if cap.n2 < mna.nx { c[cap.n2][cap.n2] += cap.c; }
            if cap.n1 < mna.nx && cap.n2 < mna.nx {
                c[cap.n1][cap.n2] -= cap.c;
                c[cap.n2][cap.n1] -= cap.c;
            }
        }
        
        for ind in &mna.inductors {
            if ind.n1 < mna.nx && ind.current_idx < mna.nx {
                g[ind.n1][ind.current_idx] += 1.0;
                g[ind.current_idx][ind.n1] += 1.0;
            }
            if ind.n2 < mna.nx && ind.current_idx < mna.nx {
                g[ind.n2][ind.current_idx] -= 1.0;
                g[ind.current_idx][ind.n2] -= 1.0;
            }
            if ind.current_idx < mna.nx { c[ind.current_idx][ind.current_idx] = -ind.l; }
        }
        
        for vs in &mna.v_sources {
            if vs.n1 < mna.nx && vs.current_idx < mna.nx {
                g[vs.n1][vs.current_idx] += 1.0;
                g[vs.current_idx][vs.n1] += 1.0;
            }
            if vs.n2 < mna.nx && vs.current_idx < mna.nx {
                g[vs.n2][vs.current_idx] -= 1.0;
                g[vs.current_idx][vs.n2] -= 1.0;
            }
            if vs.current_idx < mna.nx && vs.input_idx < mna.nu {
                w[vs.current_idx][vs.input_idx] = 1.0;
            }
        }
        
        for is in &mna.i_sources {
            if is.n1 < mna.nx && is.input_idx < mna.nu {
                w[is.n1][is.input_idx] -= 1.0;
            }
            if is.n2 < mna.nx && is.input_idx < mna.nu {
                w[is.n2][is.input_idx] += 1.0;
            }
        }
        
        for (i, sw) in mna.switches.iter().enumerate() {
            let r = if i < sw_state.len() && sw_state[i] == 1 { sw.ron } else { sw.roff };
            let g_val = 1.0 / r;
            if sw.n1 < mna.nx { g[sw.n1][sw.n1] += g_val; }
            if sw.n2 < mna.nx { g[sw.n2][sw.n2] += g_val; }
            if sw.n1 < mna.nx && sw.n2 < mna.nx {
                g[sw.n1][sw.n2] -= g_val;
                g[sw.n2][sw.n1] -= g_val;
            }
        }
        
        for (i, d) in mna.diodos.iter().enumerate() {
            let r = if diode_state[i] == 1 { d.ron } else { d.roff };
            let g_val = 1.0 / r;
            if d.n1 < mna.nx { g[d.n1][d.n1] += g_val; }
            if d.n2 < mna.nx { g[d.n2][d.n2] += g_val; }
            if d.n1 < mna.nx && d.n2 < mna.nx {
                g[d.n1][d.n2] -= g_val;
                g[d.n2][d.n1] -= g_val;
            }
            if diode_state[i] == 1 {
                if d.n1 < mna.nx { b_diode[d.n1] += g_val * d.vf; }
                if d.n2 < mna.nx { b_diode[d.n2] -= g_val * d.vf; }
            }
        }
        
        for vcvs in &mna.vcvs {
            if vcvs.n1 < mna.nx && vcvs.current_idx < mna.nx {
                g[vcvs.n1][vcvs.current_idx] += 1.0;
                g[vcvs.current_idx][vcvs.n1] += 1.0;
            }
            if vcvs.n2 < mna.nx && vcvs.current_idx < mna.nx {
                g[vcvs.n2][vcvs.current_idx] -= 1.0;
                g[vcvs.current_idx][vcvs.n2] -= 1.0;
            }
            if vcvs.current_idx < mna.nx && vcvs.input_idx < mna.nu {
                w[vcvs.current_idx][vcvs.input_idx] = vcvs.gain;
            }
        }
        
        for vccs in &mna.vccs {
            if vccs.n1 < mna.nx && vccs.input_idx < mna.nu {
                w[vccs.n1][vccs.input_idx] -= vccs.gm;
            }
            if vccs.n2 < mna.nx && vccs.input_idx < mna.nu {
                w[vccs.n2][vccs.input_idx] += vccs.gm;
            }
        }
        
        for mut_ in &mna.mutual {
            if mut_.n1 < mna.nx && mut_.i1 < mna.nx {
                g[mut_.n1][mut_.i1] += 1.0;
                g[mut_.i1][mut_.n1] += 1.0;
            }
            if mut_.n2 < mna.nx && mut_.i1 < mna.nx {
                g[mut_.n2][mut_.i1] -= 1.0;
                g[mut_.i1][mut_.n2] -= 1.0;
            }
            if mut_.n3 < mna.nx && mut_.i2 < mna.nx {
                g[mut_.n3][mut_.i2] += 1.0;
                g[mut_.i2][mut_.n3] += 1.0;
            }
            if mut_.n4 < mna.nx && mut_.i2 < mna.nx {
                g[mut_.n4][mut_.i2] -= 1.0;
                g[mut_.i2][mut_.n4] -= 1.0;
            }
            if mut_.i1 < mna.nx { c[mut_.i1][mut_.i1] = -mut_.l1; }
            if mut_.i2 < mna.nx { c[mut_.i2][mut_.i2] = -mut_.l2; }
            if mut_.i1 < mna.nx && mut_.i2 < mna.nx {
                c[mut_.i1][mut_.i2] = -mut_.m;
                c[mut_.i2][mut_.i1] = -mut_.m;
            }
        }
        
        // Build A = G + C*cur_inv (using sub_dt)
        let sub_cur_inv = if mna.method == 1 { 2.0 / sub_dt } else { 1.0 / sub_dt };
        let mut a = vec![vec![0.0; mna.nx]; mna.nx];
        for i in 0..mna.nx {
            for j in 0..mna.nx {
                a[i][j] = g[i][j] + c[i][j] * sub_cur_inv;
            }
            let rs: f64 = a[i].iter().map(|v| v.abs()).sum();
            if rs < 1e-14 { a[i][i] += 1e-12; }
        }
        
        // Build RHS
        let mut b = vec![0.0; mna.nx];
        for i in 0..mna.nx {
            let mut acc = b_diode[i];
            for j in 0..mna.nu {
                if j < n_in {
                    let sig_idx = in_idx[j] as usize;
                    if sig_idx < modelo.sig.len() {
                        acc += w[i][j] * modelo.sig[sig_idx];
                    }
                }
            }
            for j in 0..mna.nx {
                acc += c[i][j] * sub_cur_inv * x_new[j];
            }
            if mna.method == 1 {
                for j in 0..mna.nx {
                    acc += c[i][j] * sub_cur_inv * x_prev[j];
                }
            }
            b[i] = acc;
        }
        
        // Solve
        let delta = lu_solve_dense(&mut a, &mut b);
        let x_candidate = delta;
        
        // Check for zero-crossings in diodes
        let mut crossing = None;
        for (d, diode) in mna.diodos.iter().enumerate() {
            let va = if diode.n1 < x_candidate.len() { x_candidate[diode.n1] } else { 0.0 };
            let vc = if diode.n2 < x_candidate.len() { x_candidate[diode.n2] } else { 0.0 };
            let v_diff = va - vc;
            
            if diode_state[d] == 0 {
                if v_diff > diode.vf {
                    let v_diff_prev = if diode.n1 < x_new.len() { x_new[diode.n1] } else { 0.0 }
                                   - if diode.n2 < x_new.len() { x_new[diode.n2] } else { 0.0 };
                    if (v_diff - v_diff_prev).abs() > 1e-12 {
                        let frac = (diode.vf - v_diff_prev) / (v_diff - v_diff_prev);
                        let t_cross = t_sub + frac.max(0.0).min(1.0) * sub_dt;
                        crossing = Some(ZeroCrossingEvent {
                            t_cross,
                            element_idx: d,
                            element_type: 0,
                            prev_state: 0,
                            new_state: 1,
                        });
                    }
                }
            } else {
                let id = (v_diff - diode.vf) / diode.ron;
                if id < -1e-9 {
                    let v_diff_prev = if diode.n1 < x_new.len() { x_new[diode.n1] } else { 0.0 }
                                   - if diode.n2 < x_new.len() { x_new[diode.n2] } else { 0.0 };
                    let id_prev = (v_diff_prev - diode.vf) / diode.ron;
                    if (id - id_prev).abs() > 1e-12 {
                        let frac = (-id_prev) / (id - id_prev);
                        let t_cross = t_sub + frac.max(0.0).min(1.0) * sub_dt;
                        crossing = Some(ZeroCrossingEvent {
                            t_cross,
                            element_idx: d,
                            element_type: 0,
                            prev_state: 1,
                            new_state: 0,
                        });
                    }
                }
            }
        }
        
        if let Some(zc) = crossing {
            crossing_event = Some(zc.clone());
            let actual_sub_dt = zc.t_cross - t_sub;
            if actual_sub_dt > 1e-12 {
                x_new = x_candidate;
                diode_state[zc.element_idx] = zc.new_state;
                t_sub = zc.t_cross;
            }
        } else {
            x_new = x_candidate;
            t_sub += sub_dt;
        }
    }
    
    // Final diode state check
    for _ in 0..3 {
        let mut changed = false;
        for (d, diode) in mna.diodos.iter().enumerate() {
            let va = if diode.n1 < x_new.len() { x_new[diode.n1] } else { 0.0 };
            let vc = if diode.n2 < x_new.len() { x_new[diode.n2] } else { 0.0 };
            if diode_state[d] == 0 {
                if (va - vc) > diode.vf { diode_state[d] = 1; changed = true; }
            } else {
                let id = (va - vc - diode.vf) / diode.ron;
                if id < -1e-9 { diode_state[d] = 0; changed = true; }
            }
        }
        if !changed { break; }
    }
    
    Ok(MnaStepResult {
        success: true,
        x_new,
        zero_crossing: crossing_event,
        diode_states: diode_state,
        switch_states: sw_state,
    })
}