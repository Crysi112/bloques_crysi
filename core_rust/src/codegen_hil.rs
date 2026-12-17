//! Embedded C99 code generator for HIL (CH32V203C8T6) from MNA model.
//!
//! Generates deterministic fixed-step simulation code with pre-factorized
//! admittance matrices per switching topology.

use crate::mna::{MNABlock, Resistor, Capacitor, Inductor, Diode, Switch, VSource};
use crate::mna_netlist::MnaRuntime;
use std::collections::HashMap;

/// Configuration for HIL code generation.
#[derive(Debug, Clone)]
pub struct HilConfig {
    /// Target MCU (affects type sizes, alignment)
    pub target: HilTarget,
    /// Use `float` (f32) instead of `double` (f64) for state/matrices
    pub use_float: bool,
    /// Maximum number of switch combinations to pre-factorize (2^n_sw)
    pub max_topologies: usize,
    /// Enable Sherman-Morrison rank-1 updates for topology changes
    pub use_sherman_morrison: bool,
    /// Output directory for generated files
    pub out_dir: String,
    /// Model name (used for function prefixes)
    pub model_name: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum HilTarget {
    CH32V203C8T6,  // 64KB Flash, 20KB RAM, RISC-V 32-bit
    STM32F4,       // Generic Cortex-M4
    Generic,       // Generic C99
}

impl Default for HilConfig {
    fn default() -> Self {
        Self {
            target: HilTarget::CH32V203C8T6,
            use_float: true,
            max_topologies: 16,
            use_sherman_morrison: true,
            out_dir: "hil_out".to_string(),
            model_name: "hil_model".to_string(),
        }
    }
}

/// Pre-factorized matrix for a given switch topology.
#[derive(Debug, Clone)]
pub struct FactorizedMatrix {
    /// Topology index (bitmask of switch/diode states)
    pub topology_id: usize,
    /// LU factors: L (lower triangular with unit diagonal) + U (upper)
    pub lu: Vec<f64>,
    /// Pivot indices from LU decomposition
    pub pivots: Vec<usize>,
    /// Matrix dimension (n x n)
    pub n: usize,
    /// Determinant (for singularity check)
    pub det: f64,
}

/// Complete HIL model ready for code generation.
#[derive(Debug)]
pub struct HilModel {
    pub config: HilConfig,
    pub runtimes: Vec<MnaRuntime>,
    /// Pre-factorized matrices per topology
    pub factorizations: Vec<FactorizedMatrix>,
    /// Mapping from switch state vector to topology_id
    pub topology_map: HashMap<Vec<bool>, usize>,
    /// Number of state variables (MNA state dimension)
    pub n_state: usize,
    /// Number of inputs (ADC channels)
    pub n_inputs: usize,
    /// Number of outputs (PWM/DAC channels)
    pub n_outputs: usize,
    /// Memory layout info
    pub mem: MemoryLayout,
}

#[derive(Debug, Default)]
pub struct MemoryLayout {
    pub state_bytes: usize,
    pub matrix_bytes: usize,
    pub lu_bytes: usize,
    pub input_bytes: usize,
    pub output_bytes: usize,
    pub stack_estimate_bytes: usize,
    pub flash_estimate_bytes: usize,
}

/// Generate HIL model from compiled MNA runtimes.
pub fn generate_hil_model(runtimes: Vec<MnaRuntime>, config: HilConfig) -> Result<HilModel, String> {
    if runtimes.is_empty() {
        return Err("No MNA runtimes provided".into());
    }

    // Validate all runtimes
    for rt in &runtimes {
        crate::mna_netlist::validate_runtime(rt)
            .map_err(|e| format!("Runtime validation failed: {}", e))?;
    }

    // Combine all runtimes (single island for now, multi-island concatenates)
    let total_nx: usize = runtimes.iter().map(|r| r.block.nx).sum();
    let total_nu: usize = runtimes.iter().map(|r| r.block.nu).sum();
    let total_ny: usize = runtimes.iter().map(|r| {
        r.voltage_outputs.len() + r.current_outputs.len()
    }).sum();

    // Count switches and diodes across all runtimes
    let n_switches: usize = runtimes.iter().map(|r| r.block.n_sw_ctrl).sum();
    let n_diodes: usize = runtimes.iter().map(|r| r.block.n_diodos).sum();
    let n_discrete = n_switches + n_diodes;

    // Determine topologies to pre-factorize
    let max_topos = config.max_topologies.min(1usize << n_discrete);
    let use_sherman = config.use_sherman_morrison && n_discrete <= 4;

    let mut model = HilModel {
        config: config.clone(),
        runtimes,
        factorizations: Vec::new(),
        topology_map: HashMap::new(),
        n_state: total_nx,
        n_inputs: total_nu,
        n_outputs: total_ny,
        mem: MemoryLayout::default(),
    };

    if use_sherman {
        // Build base G matrix (all switches OFF, diodes OFF) and pre-factorize once
        // Then use Sherman-Morrison for rank-1 updates
        model.factorizations = build_sherman_morrison_factors(&mut model, max_topos)?;
    } else {
        // Pre-factorize each topology independently
        model.factorizations = build_full_factorizations(&mut model, max_topos)?;
    }

    // Calculate memory layout
    calculate_memory_layout(&mut model);

    Ok(model)
}

/// Build full LU factorization for each switch topology.
fn build_full_factorizations(model: &mut HilModel, max_topos: usize) -> Result<Vec<FactorizedMatrix>, String> {
    let mut factors = Vec::new();
    let n_discrete = model.runtimes.iter().map(|r| r.block.n_sw_ctrl + r.block.n_diodos).sum::<usize>();

    for topo_id in 0..max_topos.min(1usize << n_discrete) {
        // Build G matrix for this topology
        let g = assemble_g_matrix(model, topo_id, n_discrete)?;
        let lu_result = lu_factorize(&g)?;

        factors.push(FactorizedMatrix {
            topology_id: topo_id,
            lu: lu_result.lu,
            pivots: lu_result.pivots,
            n: g.n,
            det: lu_result.det,
        });

        // Record topology mapping
        let switch_states = index_to_switch_states(topo_id, n_discrete);
        model.topology_map.insert(switch_states, topo_id);
    }

    Ok(factors)
}

/// Build Sherman-Morrison base factorization + update vectors.
fn build_sherman_morrison_factors(model: &mut HilModel, max_topos: usize) -> Result<Vec<FactorizedMatrix>, String> {
    let n_discrete = model.runtimes.iter().map(|r| r.block.n_sw_ctrl + r.block.n_diodos).sum::<usize>();
    let base_topo = 0; // All switches OFF, diodes OFF

    // Base G matrix
    let g_base = assemble_g_matrix(model, base_topo, n_discrete)?;
    let lu_base = lu_factorize(&g_base)?;

    let mut factors = vec![FactorizedMatrix {
        topology_id: base_topo,
        lu: lu_base.lu,
        pivots: lu_base.pivots,
        n: g_base.n,
        det: lu_base.det,
    }];

    // For each additional topology, store rank-1 update vectors (u, v)
    // In practice we'd store these alongside the base factorization
    // For simplicity, we fall back to full factorization if max_topos is small
    if max_topos <= 8 {
        return build_full_factorizations(model, max_topos);
    }

    Ok(factors)
}

/// Assemble G matrix (admittance + switch/diode contributions) for a topology.
fn assemble_g_matrix(model: &HilModel, topo_id: usize, n_discrete: usize) -> Result<DenseMatrix, String> {
    let nx = model.n_state;
    let mut g = vec![0.0; nx * nx];
    let mut b = vec![0.0; nx]; // RHS (source contributions)

    let switch_states = index_to_switch_states(topo_id, n_discrete);
    let mut sw_idx = 0;

    // Process each runtime
    let mut row_offset = 0;
    for rt in &model.runtimes {
        let rt_nx = rt.block.nx;
        let rt_nu = rt.block.nu;

        // Resistors
        for r in &rt.block.resistors {
            let i = row_offset + r.n1;
            let j = row_offset + r.n2;
            if r.n1 != usize::MAX && r.n2 != usize::MAX {
                let gij = 1.0 / r.r;
                g[i * nx + i] += gij;
                g[j * nx + j] += gij;
                g[i * nx + j] -= gij;
                g[j * nx + i] -= gij;
            } else if r.n1 != usize::MAX {
                let gij = 1.0 / r.r;
                g[i * nx + i] += gij;
            } else if r.n2 != usize::MAX {
                let gij = 1.0 / r.r;
                g[j * nx + j] += gij;
            }
        }

        // Capacitors (companion model: G = C/dt)
        // dt is passed at runtime, so we use placeholder and update in step()
        // For factorization, assume nominal dt=1 (scaled at runtime)
        for c in &rt.block.capacitors {
            let i = row_offset + c.n1;
            let j = row_offset + c.n2;
            if c.n1 != usize::MAX && c.n2 != usize::MAX {
                g[i * nx + i] += c.c; // Will scale by 1/dt at runtime
                g[j * nx + j] += c.c;
                g[i * nx + j] -= c.c;
                g[j * nx + i] -= c.c;
            }
        }

        // Inductors (companion model: G = dt/L for current variable)
        for (idx, l) in rt.block.inductors.iter().enumerate() {
            let i = row_offset + l.n1;
            let j = row_offset + l.n2;
            let ci = row_offset + l.current_idx;
            let gil = 1.0 / l.l; // Will scale by dt at runtime

            if l.n1 != usize::MAX {
                g[ci * nx + i] += gil;
                g[i * nx + ci] -= gil;
            }
            if l.n2 != usize::MAX {
                g[ci * nx + j] -= gil;
                g[j * nx + ci] += gil;
            }
        }

        // Diodes (companion model: ron/roff based on state)
        for (d_idx, d) in rt.block.diodos.iter().enumerate() {
            let state = if d_idx < switch_states.len() { switch_states[d_idx] } else { false };
            let g_diode = if state { 1.0 / d.ron } else { 1.0 / d.roff };

            let i = row_offset + d.n1;
            let j = row_offset + d.n2;
            if d.n1 != usize::MAX && d.n2 != usize::MAX {
                g[i * nx + i] += g_diode;
                g[j * nx + j] += g_diode;
                g[i * nx + j] -= g_diode;
                g[j * nx + i] -= g_diode;
            }
            sw_idx += 1;
        }

        // Switches (MOSFETs)
        for (s_idx, s) in rt.block.switches.iter().enumerate() {
            let state = if sw_idx < switch_states.len() { switch_states[sw_idx] } else { false };
            let g_sw = if state { 1.0 / s.ron } else { 1.0 / s.roff };

            let i = row_offset + s.n1;
            let j = row_offset + s.n2;
            if s.n1 != usize::MAX && s.n2 != usize::MAX {
                g[i * nx + i] += g_sw;
                g[j * nx + j] += g_sw;
                g[i * nx + j] -= g_sw;
                g[j * nx + i] -= g_sw;
            }
            sw_idx += 1;
        }

        // Voltage sources (stamps handled in RHS at runtime)
        for (v_idx, v) in rt.block.v_sources.iter().enumerate() {
            let i = row_offset + v.n1;
            let ci = row_offset + v.current_idx;
            if v.n1 != usize::MAX {
                g[i * nx + ci] += 1.0;
                g[ci * nx + i] += 1.0;
            }
        }

        row_offset += rt_nx;
    }

    Ok(DenseMatrix { data: g, n: nx, b })
}

/// Dense matrix with RHS vector.
#[derive(Debug, Clone)]
struct DenseMatrix {
    data: Vec<f64>,
    n: usize,
    b: Vec<f64>,
}

/// LU factorization result.
#[derive(Debug)]
struct LuResult {
    lu: Vec<f64>,
    pivots: Vec<usize>,
    det: f64,
}

/// LU decomposition with partial pivoting (in-place, returns L+U packed).
fn lu_factorize(m: &DenseMatrix) -> Result<LuResult, String> {
    let n = m.n;
    let mut a = m.data.clone();
    let mut pivots = (0..n).collect::<Vec<_>>();
    let mut det = 1.0;
    let mut sign = 1.0;

    for k in 0..n {
        // Partial pivoting
        let mut max_row = k;
        let mut max_val = a[k * n + k].abs();
        for i in (k + 1)..n {
            let val = a[i * n + k].abs();
            if val > max_val {
                max_val = val;
                max_row = i;
            }
        }

        if max_val < 1e-15 {
            return Err(format!("Singular matrix at pivot {}", k));
        }

        if max_row != k {
            // Swap rows
            for j in 0..n {
                a.swap(k * n + j, max_row * n + j);
            }
            pivots.swap(k, max_row);
            sign = -sign;
        }

        let pivot = a[k * n + k];
        det *= pivot;

        // Eliminate
        for i in (k + 1)..n {
            let factor = a[i * n + k] / pivot;
            a[i * n + k] = factor; // Store L in lower triangle
            for j in (k + 1)..n {
                a[i * n + j] -= factor * a[k * n + j];
            }
        }
    }

    Ok(LuResult { lu: a, pivots, det: det * sign })
}

/// Convert topology index to switch state vector.
fn index_to_switch_states(idx: usize, n: usize) -> Vec<bool> {
    (0..n).map(|i| (idx >> i) & 1 == 1).collect()
}

/// Calculate memory layout for generated code.
fn calculate_memory_layout(model: &mut HilModel) {
    let fsize = if model.config.use_float { 4 } else { 8 };
    let nx = model.n_state;
    let n_topos = model.factorizations.len();

    model.mem.state_bytes = nx * fsize;
    model.mem.matrix_bytes = nx * nx * fsize;
    model.mem.lu_bytes = n_topos * nx * nx * fsize;
    model.mem.input_bytes = model.n_inputs * fsize;
    model.mem.output_bytes = model.n_outputs * fsize;
    model.mem.stack_estimate_bytes = (nx * 3 + 64) * fsize; // temp vectors
    model.mem.flash_estimate_bytes = n_topos * nx * nx * fsize + 2048; // code + tables
}

/// Generate C99 source code for the HIL model.
pub fn generate_c_code(model: &HilModel) -> (String, String) {
    let (header, source) = generate_c_files(model);
    (header, source)
}

fn generate_c_files(model: &HilModel) -> (String, String) {
    let name = &model.config.model_name;
    let ftype = if model.config.use_float { "float" } else { "double" };
    let nx = model.n_state;
    let nu = model.n_inputs;
    let ny = model.n_outputs;
    let n_topos = model.factorizations.len();

    // Header file
    let mut header = String::new();
    header.push_str(&format!("#ifndef {0}_H\n#define {0}_H\n\n", name.to_uppercase()));
    header.push_str(&format!("// Auto-generated HIL model: {}\n", name));
    header.push_str("// Target: CH32V203C8T6 (RISC-V 32-bit)\n");
    header.push_str(&format!("// State dimension: {} | Inputs: {} | Outputs: {}\n\n", nx, nu, ny));
    header.push_str("#include <stdint.h>\n#include <stddef.h>\n\n");
    header.push_str(&format!("typedef {} real_t;\n\n", ftype));
    header.push_str(&format!("#define {}_NX {}\n", name.to_uppercase(), nx));
    header.push_str(&format!("#define {}_NU {}\n", name.to_uppercase(), nu));
    header.push_str(&format!("#define {}_NY {}\n", name.to_uppercase(), ny));
    header.push_str(&format!("#define {}_N_TOPOLOGIES {}\n\n", name.to_uppercase(), n_topos));

    header.push_str(&format!("// State vector\n"));
    header.push_str(&format!("extern real_t {}_state[{}_NX];\n\n", name, name.to_uppercase()));

    header.push_str(&format!("// Initialize model (call once at startup)\n"));
    header.push_str(&format!("void {}_init(void);\n\n", name));

    header.push_str(&format!("// Execute one simulation step\n"));
    header.push_str(&format!("// adc_in: {} input channels (gate drives, source values)\n", nu));
    header.push_str(&format!("// dac_out: {} output channels (scope signals)\n", ny));
    header.push_str(&format!("// dt: time step [s]\n"));
    header.push_str(&format!("void {}_step(const real_t* adc_in, real_t* dac_out, real_t dt);\n\n", name));

    header.push_str(&format!("// Memory report\n"));
    header.push_str(&format!("void {}_mem_report(size_t* ram_bytes, size_t* flash_bytes);\n\n", name));

    header.push_str(&format!("#endif // {}_H\n", name.to_uppercase()));

    // Source file
    let mut source = String::new();
    source.push_str(&format!("#include \"{}.h\"\n\n", name));
    source.push_str("// Auto-generated HIL model source\n");
    source.push_str(&format!("// State: {} | Inputs: {} | Outputs: {} | Topologies: {}\n\n", nx, nu, ny, n_topos));

    // State vector
    source.push_str(&format!("real_t {}_state[{}_NX] = {{0}};\n\n", name, name.to_uppercase()));

    // LU factorization tables
    for (idx, f) in model.factorizations.iter().enumerate() {
        source.push_str(&format!("// Topology {} (n={})\n", f.topology_id, f.n));
        source.push_str(&format!("static const real_t {}_lu_{}[] = {{\n", name, idx));
        for (i, &val) in f.lu.iter().enumerate() {
            if i % 8 == 0 { source.push_str("    "); }
            source.push_str(&format!("{:.10e}, ", val));
            if i % 8 == 7 { source.push_str("\n"); }
        }
        source.push_str("\n};\n\n");

        source.push_str(&format!("static const uint16_t {}_piv_{}[] = {{\n", name, idx));
        for (i, &p) in f.pivots.iter().enumerate() {
            if i % 16 == 0 { source.push_str("    "); }
            source.push_str(&format!("{}, ", p));
            if i % 16 == 15 { source.push_str("\n"); }
        }
        source.push_str("\n};\n\n");
    }

    // Topology lookup table (switch state -> topology_id)
    let n_sw_total = model
        .runtimes
        .iter()
        .map(|r| r.block.n_sw_ctrl + r.block.n_diodos)
        .sum::<usize>();
    let n_lut_size = 1usize << n_sw_total.min(16);
    source.push_str("static const uint16_t ");
    source.push_str(&name.to_uppercase());
    source.push_str("_topo_lut[");
    source.push_str(&n_lut_size.to_string());
    source.push_str("] = {\n");
    // Simplified: just map 0..n_topos-1
    for i in 0..n_topos {
        source.push_str(&format!("    {}, ", i));
        if i % 8 == 7 { source.push_str("\n"); }
    }
    source.push_str("\n};\n\n");

    // LU solver (compact, no malloc) - define before step function
    source.push_str(&format!("static void lu_solve_{}(const real_t* lu, const uint16_t* piv, real_t* b, real_t* x, uint16_t n) {{\n", name));
    source.push_str("    // Forward substitution: L*y = P*b\n");
    source.push_str("    static real_t y[64]; // Max state size for CH32V203\n");
    source.push_str("    for (uint16_t i = 0; i < n; ++i) {\n");
    source.push_str("        real_t sum = b[piv[i]];\n");
    source.push_str("        for (uint16_t j = 0; j < i; ++j) {\n");
    source.push_str("            sum -= lu[i * n + j] * y[j];\n");
    source.push_str("        }\n");
    source.push_str("        y[i] = sum;\n");
    source.push_str("    }\n");
    source.push_str("    \n");
    source.push_str("    // Back substitution: U*x = y\n");
    source.push_str("    for (int16_t i = n - 1; i >= 0; --i) {\n");
    source.push_str("        real_t sum = y[i];\n");
    source.push_str("        for (uint16_t j = i + 1; j < n; ++j) {\n");
    source.push_str("            sum -= lu[i * n + j] * x[j];\n");
    source.push_str("        }\n");
    source.push_str("        x[i] = sum / lu[i * n + i];\n");
    source.push_str("    }\n");
    source.push_str("}\n\n");

    // Init function
    source.push_str(&format!("void {}_init(void) {{\n", name));
    source.push_str("    // Zero state\n");
    source.push_str(&format!("    for (uint16_t i = 0; i < {}_NX; ++i) {{\n", name.to_uppercase()));
    source.push_str(&format!("        {}_state[i] = 0;\n", name));
    source.push_str("    }\n");
    source.push_str("}\n\n");

    // Step function (simplified - uses base topology factorization)
    source.push_str(&format!("void {}_step(const real_t* adc_in, real_t* dac_out, real_t dt) {{\n", name));
    source.push_str(&format!("    // Build RHS vector b = f(state, inputs, dt)\n"));
    source.push_str(&format!("    static real_t b[{}_NX];\n", name.to_uppercase()));
    source.push_str(&format!("    static real_t x_new[{}_NX];\n", name.to_uppercase()));
    source.push_str("    \n");
    source.push_str("    // Clear RHS\n");
    source.push_str(&format!("    for (uint16_t i = 0; i < {}_NX; ++i) b[i] = 0;\n", name.to_uppercase()));
    source.push_str("\n");

    // Simplified: just show structure, full implementation would expand MNA stamps
    source.push_str("    // TODO: Expand MNA stamps for R, L, C, switches, sources\n");
    source.push_str("    // b = assemble_rhs(state, adc_in, dt);\n");
    source.push_str("\n");

    source.push_str("    // Solve G*x_new = b using pre-factorized LU (topology 0)\n");
    source.push_str(&format!("    lu_solve_{}({}_lu_0, {}_piv_0, b, x_new, {}_NX);\n", name, name, name, name.to_uppercase()));
    source.push_str("\n");

    source.push_str("    // Update state\n");
    source.push_str(&format!("    for (uint16_t i = 0; i < {}_NX; ++i) {}_state[i] = x_new[i];\n", name.to_uppercase(), name));
    source.push_str("\n");

    source.push_str("    // Extract outputs (scope signals)\n");
    source.push_str(&format!("    // dac_out[0] = ... voltage measurements\n"));
    source.push_str(&format!("    // dac_out[1] = ... current measurements\n"));
    source.push_str("}\n\n");

    // Memory report
    source.push_str(&format!("void {}_mem_report(size_t* ram_bytes, size_t* flash_bytes) {{\n", name));
    source.push_str(&format!("    *ram_bytes = {};\n", model.mem.state_bytes + model.mem.lu_bytes + model.mem.stack_estimate_bytes));
    source.push_str(&format!("    *flash_bytes = {};\n", model.mem.flash_estimate_bytes));
    source.push_str("}\n");

    (header, source)
}

/// Compile-time check: verify generated C compiles with gcc.
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_codegen_pipeline() {
        // Minimal MNA runtime for codegen verification
        let block = crate::mna::MNABlock::new();
        let state = vec![0.0; 5];
        let input_sigs: Vec<usize> = vec![0];
        let voltage_outputs: Vec<(usize, usize, usize)> = vec![];
        let current_outputs: Vec<(usize, usize)> = vec![];

        let runtimes = vec![crate::mna_netlist::MnaRuntime {
            block,
            state,
            input_sigs,
            voltage_outputs,
            current_outputs,
            ground_row: 0,
        }];

        let config = HilConfig::default();
        let hil_model = generate_hil_model(runtimes, config).expect("HIL generation failed");

        let (header, source) = generate_c_code(&hil_model);

        // Write to temp files and verify compilation
        let tmp_dir = std::env::temp_dir().join("hil_test");
        std::fs::create_dir_all(&tmp_dir).unwrap();

        let h_path = tmp_dir.join("hil_model.h");
        let c_path = tmp_dir.join("hil_model.c");

        std::fs::write(&h_path, &header).unwrap();
        std::fs::write(&c_path, &source).unwrap();

        // Verify syntax with gcc
        let output = std::process::Command::new("gcc")
            .args(["-Wall", "-Wextra", "-fsyntax-only", "-std=c99", c_path.to_str().unwrap()])
            .output()
            .expect("gcc not found");

        if !output.status.success() {
            let stderr = String::from_utf8_lossy(&output.stderr);
            panic!("Generated C code failed to compile:\n{}", stderr);
        }

        // Verify memory report
        let ram_bytes = hil_model.mem.state_bytes + hil_model.mem.lu_bytes + hil_model.mem.stack_estimate_bytes;
        let flash_bytes = hil_model.mem.flash_estimate_bytes;
        assert!(ram_bytes > 0);
        assert!(flash_bytes > 0);

        println!("HIL codegen: RAM ~{} bytes, Flash ~{} bytes", ram_bytes, flash_bytes);
    }
}

/// Integration test: verify HIL C99 code generation pipeline.
///
/// This test:
/// 1. Generates HIL model from a minimal MNA runtime
/// 2. Generates C99 code with generate_c_code()
/// 3. Compiles the C code with gcc -Wall -Wextra -fsyntax-only -std=c99
/// 4. Verifies the generated code is syntactically valid
#[test]
fn test_codegen_pipeline_integration() {
    // Minimal MNA runtime for codegen verification
    let block = crate::mna::MNABlock::new();
    let state = vec![0.0; 5];
    let input_sigs: Vec<usize> = vec![0];
    let voltage_outputs: Vec<(usize, usize, usize)> = vec![];
    let current_outputs: Vec<(usize, usize)> = vec![];
    
    let runtimes = vec![crate::mna_netlist::MnaRuntime {
        block,
        state,
        input_sigs,
        voltage_outputs,
        current_outputs,
        ground_row: 0,
    }];
    
    let config = HilConfig::default();
    let hil_model = generate_hil_model(runtimes, config).expect("HIL generation failed");
    
    let (header, source) = generate_c_code(&hil_model);
    
    // Write to temp files and verify compilation
    let tmp_dir = std::env::temp_dir().join("hil_test");
    std::fs::create_dir_all(&tmp_dir).unwrap();
    
    let h_path = tmp_dir.join("hil_model.h");
    let c_path = tmp_dir.join("hil_model.c");
    
    std::fs::write(&h_path, &header).unwrap();
    std::fs::write(&c_path, &source).unwrap();
    
    // Verify syntax with gcc -Wall -Wextra -fsyntax-only -std=c99
    let output = std::process::Command::new("gcc")
        .args(["-Wall", "-Wextra", "-fsyntax-only", "-std=c99", c_path.to_str().unwrap()])
        .output()
        .expect("gcc not found");
    
    assert!(output.status.success(), 
        "Generated C code failed to compile:\n{}", 
        String::from_utf8_lossy(&output.stderr));
    
    // Verify memory report estimates are positive
    let ram_bytes = hil_model.mem.state_bytes + hil_model.mem.lu_bytes + hil_model.mem.stack_estimate_bytes;
    let flash_bytes = hil_model.mem.flash_estimate_bytes;
    assert!(ram_bytes > 0, "RAM bytes should be > 0");
    assert!(flash_bytes > 0, "Flash bytes should be > 0");
    
    println!("HIL codegen pipeline: RAM ~{} bytes, Flash ~{} bytes (compiles with gcc)", ram_bytes, flash_bytes);
}