//! Automatic MNA netlist extraction from the GUI JSON model.
//!
//! Power ports are the electrical terminals. Two Power ports joined by a
//! connection are the same equipotential node; an ideal source is a signal
//! source block (Constant/Step/Pulse/...) whose output feeds a Power terminal,
//! referenced to node 0. Measurement is a Scope whose input comes from a Power
//! port (node voltage) or from a CurrentMeasurement block (branch current).
//!
//! Single galvanic system (all Power-port connected components share ground).
//! shortcut: no transformer isolation. Upgrading requires adding transformer
//! mutual-inductor edges and splitting into multiple MnaRuntime.

use crate::mna::{
    Capacitor, Diode, Inductor, MNABlock, Resistor, Switch, VSource,
};
use crate::{Modelo, SimError, SimResult};
use serde_json::Value;
use std::collections::HashMap;

/// Runtime MNA system: static topology + mutable state + signal bindings.
#[derive(Debug, Clone)]
pub struct MnaRuntime {
    pub block: MNABlock,
    pub state: Vec<f64>,
    /// Global signal index consumed by each MNA input (gate drives, source values).
    pub input_sigs: Vec<usize>,
    /// (scope signal, n+, n-) node-voltage measurements.
    pub voltage_outputs: Vec<(usize, usize, usize)>,
    /// (scope signal, state index) branch-current measurements.
    pub current_outputs: Vec<(usize, usize)>,
    /// Index of the ground/reference node in this system's matrix (0 = ground row, usize::MAX = no ground)
    pub ground_row: usize,
}

const SIGNAL_SOURCES: &[&str] = &[
    "Constant", "Step", "Sine Wave", "Sine", "Ramp", "Pulse", "Pulse Generator",
    "SignalGenerator", "PWM",
];

/// Blocks that belong to an extracted electrical network (not signal flow).
pub const MNA_BLOCKS: &[&str] = &[
    "Resistor", "Inductor", "Capacitor", "Diode", "MOSFET",
    "CurrentMeasurement", "VoltageMeasurement",
];

pub fn is_mna_block(block_type: &str) -> bool {
    block_type == "Ground" || MNA_BLOCKS.contains(&block_type)
}

struct Dsu {
    p: Vec<usize>,
}

impl Dsu {
    fn new() -> Self {
        Self { p: Vec::new() }
    }
    fn add(&mut self) -> usize {
        let id = self.p.len();
        self.p.push(id);
        id
    }
    fn find(&mut self, x: usize) -> usize {
        if self.p[x] != x {
            let r = self.find(self.p[x]);
            self.p[x] = r;
        }
        self.p[x]
    }
    fn union(&mut self, a: usize, b: usize) {
        let ra = self.find(a);
        let rb = self.find(b);
        if ra != rb {
            self.p[rb] = ra;
        }
    }
}

#[derive(Clone)]
struct PortMeta {
    name: String,
    ptype: String,
}

struct Compiler<'a> {
    blocks: &'a [Value],
    btype: Vec<String>,
    uuid_meta: Vec<HashMap<String, PortMeta>>,
    name_uuid: Vec<HashMap<String, String>>,
    id_idx: HashMap<String, usize>,
    node_ids: HashMap<(usize, String), usize>,
    dsu: Dsu,
    grounded: Vec<usize>,

    resistors: Vec<(usize, usize, f64)>,
    capacitors: Vec<(usize, usize, f64)>,
    inductors: Vec<(usize, usize, f64)>,
    diodes: Vec<(usize, usize, f64, f64, f64)>,
    switches: Vec<(usize, usize, f64, f64, usize)>,
    vsources: Vec<(usize, usize)>,
    cms: Vec<(usize, usize, usize)>,
    vmeas: Vec<(usize, usize, usize)>,
}

impl<'a> Compiler<'a> {
    fn new(blocks: &'a [Value]) -> Self {
        let n = blocks.len();
        let mut btype = vec![String::new(); n];
        let mut uuid_meta: Vec<HashMap<String, PortMeta>> = vec![HashMap::new(); n];
        let mut name_uuid: Vec<HashMap<String, String>> = vec![HashMap::new(); n];
        let mut id_idx = HashMap::new();
        for (i, b) in blocks.iter().enumerate() {
            btype[i] = b.get("block_type").and_then(|v| v.as_str()).unwrap_or("").to_string();
            id_idx.insert(
                b.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                i,
            );
            if let Some(ports) = b.get("ports").and_then(|v| v.as_array()) {
                for p in ports {
                    let id = p.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string();
                    let name = p.get("name").and_then(|v| v.as_str()).unwrap_or("").to_string();
                    let ptype = p.get("port_type").and_then(|v| v.as_str()).unwrap_or("Signal").to_string();
                    uuid_meta[i].insert(id.clone(), PortMeta { name: name.clone(), ptype });
                    name_uuid[i].insert(name, id);
                }
            }
        }
        Self {
            blocks,
            btype,
            uuid_meta,
            name_uuid,
            id_idx,
            node_ids: HashMap::new(),
            dsu: Dsu::new(),
            grounded: Vec::new(),
            resistors: Vec::new(),
            capacitors: Vec::new(),
            inductors: Vec::new(),
            diodes: Vec::new(),
            switches: Vec::new(),
            vsources: Vec::new(),
            cms: Vec::new(),
            vmeas: Vec::new(),
        }
    }

    fn num(&self, bi: usize, key: &str, default: f64) -> f64 {
        self.blocks[bi]
            .get("params")
            .and_then(|p| p.get(key))
            .and_then(|v| v.as_f64())
            .unwrap_or(default)
    }

    fn node(&mut self, bi: usize, name: &str) -> usize {
        let key = (bi, name.to_string());
        if let Some(&id) = self.node_ids.get(&key) {
            return id;
        }
        let id = self.dsu.add();
        self.node_ids.insert(key, id);
        id
    }

    fn port_meta(&self, bi: usize, val: &Value) -> Option<PortMeta> {
        val.as_str().and_then(|s| self.uuid_meta[bi].get(s).cloned())
    }

    fn out_sig(&self, modelo: &Modelo, bi: usize) -> Option<usize> {
        modelo.bloques.get(bi)?.out_idx.get(0).copied().filter(|&s| s >= 0).map(|s| s as usize)
    }

    fn in_sig(&self, modelo: &Modelo, bi: usize, pos: usize) -> Option<usize> {
        modelo.bloques.get(bi)?.in_idx.get(pos).copied().filter(|&s| s >= 0).map(|s| s as usize)
    }

    fn process_connections(&mut self, modelo: &Modelo, conns: &[Value]) {
        for c in conns {
            let fi = match c.get("from_block").and_then(|v| v.as_str()).and_then(|s| self.id_idx.get(s)) {
                Some(&i) => i,
                None => continue,
            };
            let ti = match c.get("to_block").and_then(|v| v.as_str()).and_then(|s| self.id_idx.get(s)) {
                Some(&i) => i,
                None => continue,
            };
            let fmeta = match c.get("from_port").and_then(|v| self.port_meta(fi, v)) {
                Some(m) => m,
                None => continue,
            };
            let tmeta = match c.get("to_port").and_then(|v| self.port_meta(ti, v)) {
                Some(m) => m,
                None => continue,
            };
            let ft = self.btype[fi].clone();
            let tt = self.btype[ti].clone();

            if ft == "Ground" || tt == "Ground" {
                if ft == "Ground" {
                    if is_mna_block(&tt) {
                        let id = self.node(ti, &tmeta.name);
                        self.grounded.push(id);
                    }
                } else {
                    if is_mna_block(&ft) {
                        let id = self.node(fi, &fmeta.name);
                        self.grounded.push(id);
                    }
                }
                continue;
            }

            let fp = fmeta.ptype == "Power";
            let tp = tmeta.ptype == "Power";
            let from_mna = is_mna_block(&ft);
            let to_mna = is_mna_block(&tt);

            if fp && tp && from_mna && to_mna {
                let a = self.node(fi, &fmeta.name);
                let b = self.node(ti, &tmeta.name);
                self.dsu.union(a, b);
                continue;
            }
            if tp && to_mna && !fp && SIGNAL_SOURCES.contains(&ft.as_str()) {
                if let Some(sig) = self.out_sig(modelo, fi) {
                    let n = self.node(ti, &tmeta.name);
                    self.vsources.push((n, sig));
                }
                continue;
            }
            if fp && from_mna && !tp {
                if let Some(sig) = self.in_sig(modelo, ti, 0) {
                    let n = self.node(fi, &fmeta.name);
                    self.vmeas.push((n, usize::MAX, sig));
                }
                continue;
            }
        }

        for bi in 0..self.blocks.len() {
            let t = self.btype[bi].clone();
            match t.as_str() {
                "Resistor" => {
                    let a = self.node(bi, "+");
                    let b = self.node(bi, "-");
                    self.resistors.push((a, b, self.num(bi, "R", 1.0).max(1e-12)));
                }
                "Inductor" => {
                    let a = self.node(bi, "+");
                    let b = self.node(bi, "-");
                    self.inductors.push((a, b, self.num(bi, "L", 1e-3).max(1e-12)));
                }
                "Capacitor" => {
                    let a = self.node(bi, "+");
                    let b = self.node(bi, "-");
                    self.capacitors.push((a, b, self.num(bi, "C", 1e-6).max(1e-12)));
                }
                "Diode" => {
                    let a = self.node(bi, "A");
                    let k = self.node(bi, "K");
                    self.diodes.push((
                        a, k,
                        self.num(bi, "vf", 0.7),
                        self.num(bi, "ron", 0.01).max(1e-6),
                        self.num(bi, "roff", 1e6).max(1e3),
                    ));
                }
                "MOSFET" => {
                    let d = self.node(bi, "D");
                    let s = self.node(bi, "S");
                    let gate = self.gate_signal(modelo, bi, conns).unwrap_or(usize::MAX);
                    self.switches.push((
                        d, s,
                        self.num(bi, "ron", 0.01).max(1e-6),
                        self.num(bi, "roff", 1e6).max(1e3),
                        gate,
                    ));
                }
                "CurrentMeasurement" => {
                    let a = self.node(bi, "+");
                    let b = self.node(bi, "-");
                    if let Some(sig) = self.out_sig(modelo, bi) {
                        self.cms.push((a, b, sig));
                    }
                }
                "VoltageMeasurement" => {
                    let a = self.node(bi, "+");
                    let b = self.node(bi, "-");
                    if let Some(sig) = self.out_sig(modelo, bi) {
                        self.vmeas.push((a, b, sig));
                    }
                }
                _ => {}
            }
        }
    }

    fn gate_signal(&self, modelo: &Modelo, bi: usize, conns: &[Value]) -> Option<usize> {
        let gate_uuid = self.name_uuid[bi].get("G")?;
        for c in conns {
            if c.get("to_block").and_then(|v| v.as_str()) != self.block_id(bi) {
                continue;
            }
            if c.get("to_port").and_then(|v| v.as_str()) != Some(gate_uuid.as_str()) {
                continue;
            }
            let fi = c.get("from_block").and_then(|v| v.as_str()).and_then(|s| self.id_idx.get(s))?;
            return self.out_sig(modelo, *fi);
        }
        None
    }

    fn block_id(&self, bi: usize) -> Option<&str> {
        self.blocks[bi].get("id").and_then(|v| v.as_str())
    }

    fn build(&mut self, method: i32) -> SimResult<Vec<MnaRuntime>> {
        if self.dsu.p.is_empty() {
            return Ok(Vec::new());
        }

        // All electrical-reference nodes are the same node.
        if let Some(&g0) = self.grounded.first() {
            for &g in &self.grounded[1..] {
                self.dsu.union(g0, g);
            }
        }

        // Canonical alias roots -> rows (ground = 0).
        let mut roots: Vec<usize> = (0..self.dsu.p.len()).map(|i| self.dsu.find(i)).collect();
        roots.sort_unstable();
        roots.dedup();
        if roots.is_empty() {
            return Ok(Vec::new());
        }

        let ground_root = self.grounded.iter().map(|&g| self.dsu.find(g)).next();
        let ref_root = ground_root.unwrap_or(roots[0]);
        let ground_id = self
            .grounded
            .first()
            .copied()
            .or_else(|| (0..self.dsu.p.len()).find(|&i| self.dsu.find(i) == ref_root))
            .unwrap_or(0);
        // Ground is the reference: it gets no matrix row. Any row index at or
        // beyond nx is skipped by the solver, so usize::MAX means "ground".
        let mut rows: HashMap<usize, usize> = HashMap::new();
        let mut next = 0usize;
        for &r in &roots {
            if Some(r) == ground_root {
                rows.insert(r, usize::MAX);
            } else {
                rows.insert(r, next);
                next += 1;
            }
        }
        let node_count = next;

        let resistors = self.resistors.clone();
        let capacitors = self.capacitors.clone();
        let inductors = self.inductors.clone();
        let diodes = self.diodes.clone();
        let switches = self.switches.clone();
        let vsources = self.vsources.clone();
        let cms = self.cms.clone();
        let vmeas = self.vmeas.clone();

        let row = |c: &mut Compiler, id: usize| -> usize {
            let r = c.dsu.find(id);
            *rows.get(&r).unwrap_or(&0)
        };

        let mut block = MNABlock::new();
        block.method = method;
        let mut nx = node_count;
        let mut input_sigs: Vec<usize> = Vec::new();
        let mut voltage_outputs = Vec::new();
        let mut current_outputs = Vec::new();

        for &(a, b, r) in &resistors {
            block.resistors.push(Resistor { n1: row(self, a), n2: row(self, b), r });
        }
        for &(a, b, c) in &capacitors {
            block.capacitors.push(Capacitor { n1: row(self, a), n2: row(self, b), c });
        }
        for &(a, b, l) in &inductors {
            let idx = nx;
            nx += 1;
            block.inductors.push(Inductor { n1: row(self, a), n2: row(self, b), current_idx: idx, l });
        }
        for &(a, k, vf, ron, roff) in &diodes {
            block.diodos.push(Diode { n1: row(self, a), n2: row(self, k), vf, ron, roff });
            block.n_diodos += 1;
        }
        for &(d, s, ron, roff, gate) in &switches {
            let j = input_sigs.len();
            input_sigs.push(gate);
            block.sw_ctrl_indices.push(j);
            block.n_sw_ctrl += 1;
            block.switches.push(Switch { n1: row(self, d), n2: row(self, s), ron, roff });
        }
        for &(n, sig) in &vsources {
            let j = input_sigs.len();
            input_sigs.push(sig);
            let ci = nx;
            nx += 1;
            block.v_sources.push(VSource { n1: row(self, n), n2: usize::MAX, input_idx: j, current_idx: ci });
        }
        for &(a, b, sig) in &cms {
            let ci = nx;
            nx += 1;
            // input_idx = usize::MAX -> 0 V enforced (no w column).
            block.v_sources.push(VSource { n1: row(self, a), n2: row(self, b), input_idx: usize::MAX, current_idx: ci });
            current_outputs.push((sig, ci));
        }
        for &(a, b, sig) in &vmeas {
            let n1 = row(self, a);
            let n2 = if b == usize::MAX { usize::MAX } else { row(self, b) };
            voltage_outputs.push((sig, n1, n2));
        }

        block.nx = nx;
        block.nu = input_sigs.len();
        if std::env::var("MNA_DEBUG").is_ok() {
            eprintln!("MNA nx={} nu={}", nx, input_sigs.len());
            for r in &block.resistors { eprintln!("  R {} {} {}", r.n1, r.n2, r.r); }
            for c in &block.capacitors { eprintln!("  C {} {} {}", c.n1, c.n2, c.c); }
            for l in &block.inductors { eprintln!("  L {} {} idx {} {}", l.n1, l.n2, l.current_idx, l.l); }
            for d in &block.diodos { eprintln!("  D {} {} vf {} ron {} roff {}", d.n1, d.n2, d.vf, d.ron, d.roff); }
            for s in &block.switches { eprintln!("  SW {} {} ron {} roff {}", s.n1, s.n2, s.ron, s.roff); }
            for v in &block.v_sources { eprintln!("  V {} {} idx {} ci {}", v.n1, v.n2, v.input_idx, v.current_idx); }
            eprintln!("  vol {:?} cur {:?} inputs {:?}", voltage_outputs, current_outputs, input_sigs);
        }
        let state = vec![0.0; nx];

        Ok(vec![MnaRuntime {
            block,
            state,
            input_sigs,
            voltage_outputs,
            current_outputs,
            ground_row: if ground_root.is_some() { 0 } else { usize::MAX },
        }])
    }
}

/// Compile the electrical network of the GUI JSON model.
pub fn compile_from_json(model_json: &str, modelo: &Modelo, method: i32) -> SimResult<Vec<MnaRuntime>> {
    let json: Value = serde_json::from_str(model_json)
        .map_err(|e| SimError::MnaError(format!("JSON parse error: {}", e)))?;
    let blocks = json
        .get("blocks")
        .or_else(|| json.get("bloques"))
        .and_then(|v| v.as_array())
        .ok_or_else(|| SimError::MnaError("missing blocks".into()))?;
    let conns = json
        .get("connections")
        .or_else(|| json.get("conexiones"))
        .and_then(|v| v.as_array())
        .cloned()
        .unwrap_or_default();

    let mut c = Compiler::new(blocks);
    c.process_connections(modelo, &conns);
    c.build(method)
}

/// Basic singularity checks: parallel ideal voltage sources between the same
/// nodes produce a singular MNA matrix.
pub fn validate_runtime(rt: &MnaRuntime) -> SimResult<()> {
    let vs = &rt.block.v_sources;
    for i in 0..vs.len() {
        for j in i + 1..vs.len() {
            let same = (vs[i].n1 == vs[j].n1 && vs[i].n2 == vs[j].n2)
                || (vs[i].n1 == vs[j].n2 && vs[i].n2 == vs[j].n1);
            let both_ideal = vs[i].input_idx != usize::MAX && vs[j].input_idx != usize::MAX;
            if same && both_ideal {
                return Err(SimError::MnaError(
                    "parallel ideal voltage sources between the same nodes".into(),
                ));
            }
        }
    }
    Ok(())
}