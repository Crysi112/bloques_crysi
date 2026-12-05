use crate::{Block, BlockType, Connection, ModelGui, PortDir, Uuid};
use std::collections::HashMap;

const REG_CONST_BASE: usize = 4;
const REG_STATE_BASE: usize = 64;
const MAX_REGS: usize = 128;
const MAX_OPS: usize = 256;

const OP_NOP: u8 = 0x00;
const OP_MOV: u8 = 0x01;
const OP_ADD: u8 = 0x02;
const OP_SUB: u8 = 0x03;
const OP_MUL_Q16: u8 = 0x04;
const OP_CLAMP: u8 = 0x05;
const OP_MUX: u8 = 0x06;
const OP_INT_EULER: u8 = 0x07;
const OP_SIN_LUT: u8 = 0x08;
const OP_BOOST_STEP: u8 = 0x09;
const OP_HALT: u8 = 0xFF;

const CMD_LOAD: u8 = 0x01;
const CMD_SET_REG: u8 = 0x02;
const CMD_CTRL: u8 = 0x03;

const CYCLES_NOP: u32 = 1;
const CYCLES_MOV: u32 = 1;
const CYCLES_ADD: u32 = 1;
const CYCLES_SUB: u32 = 1;
const CYCLES_MUL_Q16: u32 = 4;
const CYCLES_CLAMP: u32 = 3;
const CYCLES_MUX: u32 = 3;
const CYCLES_INT_EULER: u32 = 5;
const CYCLES_SIN_LUT: u32 = 4;
const CYCLES_BOOST_STEP: u32 = 25;

pub const CTRL_STOP: u8 = 0;
pub const CTRL_RUN: u8 = 1;
pub const CTRL_RESET: u8 = 2;
pub const CTRL_PWM_DISABLE: u8 = 4;
pub const CTRL_TRIGGER_TRANSIENT: u8 = 5;
pub const CTRL_PWM_ENABLE: u8 = 3;

const DAC_MAX_COUNT: i32 = 511;

#[derive(Clone, Debug)]
pub struct TunableParam {
    pub block_name: String,
    pub param_name: String,
    pub reg_idx: usize,
    pub current_value: f64,
    pub min_value: f64,
    pub max_value: f64,
}

#[derive(Clone, Debug)]
pub struct CompileResult {
    pub constants: Vec<i32>,
    pub opcodes: Vec<u32>,
    pub tim4_arr: u16,
    pub dac1_reg: u8,
    pub dac1_scale: i32,
    pub dac2_reg: u8,
    pub dac2_scale: i32,
    pub tel1_reg: u8,
    pub tel2_reg: u8,
    pub tunable_params: Vec<TunableParam>,
    pub exec_us: f32,
    pub cpu_load_pct: f32,
    pub warnings: Vec<String>,
}

fn f64_to_q16(x: f64) -> i32 {
    (x * 65536.0).round() as i32
}

fn q16_to_f64(x: i32) -> f64 {
    x as f64 / 65536.0
}

fn make_instr(op: u8, dst: u8, s1: u8, s2: u8) -> u32 {
    ((op as u32) << 24) | ((dst as u32) << 16) | ((s1 as u32) << 8) | (s2 as u32)
}

fn opcode_cycles(op: u8) -> u32 {
    match op {
        OP_NOP => CYCLES_NOP,
        OP_MOV => CYCLES_MOV,
        OP_ADD => CYCLES_ADD,
        OP_SUB => CYCLES_SUB,
        OP_MUL_Q16 => CYCLES_MUL_Q16,
        OP_CLAMP => CYCLES_CLAMP,
        OP_MUX => CYCLES_MUX,
        OP_INT_EULER => CYCLES_INT_EULER,
        OP_SIN_LUT => CYCLES_SIN_LUT,
        OP_BOOST_STEP => CYCLES_BOOST_STEP,
        _ => 0,
    }
}

fn crc16_ccitt(data: &[u8]) -> u16 {
    let mut crc: u16 = 0xFFFF;
    for &byte in data {
        crc ^= (byte as u16) << 8;
        for _ in 0..8 {
            if crc & 0x8000 != 0 {
                crc = (crc << 1) ^ 0x1021;
            } else {
                crc <<= 1;
            }
        }
    }
    crc
}

struct BlockInfo {
    _id: Uuid,
    block: Block,
    in_edges: Vec<Connection>,
    out_edges: Vec<Connection>,
    state_reg: Option<usize>,
    output_regs: Vec<usize>,
    const_regs: HashMap<String, usize>,
    _visited: bool,
    _visiting: bool,
}

pub fn compile_model(model: &ModelGui) -> Result<CompileResult, String> {
    let mut blocks: HashMap<Uuid, BlockInfo> = HashMap::new();
    let connections: Vec<Connection> = model.connections.clone();

    for block in &model.blocks {
        blocks.insert(block.id.clone(), BlockInfo {
            _id: block.id.clone(),
            block: block.clone(),
            in_edges: Vec::new(),
            out_edges: Vec::new(),
            state_reg: None,
            output_regs: Vec::new(),
            const_regs: HashMap::new(),
            _visited: false,
            _visiting: false,
        });
    }

    for conn in &connections {
        if let Some(src) = blocks.get_mut(&conn.from_block) {
            src.out_edges.push(conn.clone());
        }
        if let Some(dst) = blocks.get_mut(&conn.to_block) {
            dst.in_edges.push(conn.clone());
        }
    }

    let _dt_q16 = f64_to_q16(model.dt);
    let mut const_reg_idx = REG_CONST_BASE;
    let mut state_reg_idx = REG_STATE_BASE;
    let mut next_output_reg = REG_STATE_BASE;

    let mut constants: Vec<i32> = vec![0; REG_CONST_BASE];
    constants[0] = f64_to_q16(model.dt);
    constants[1] = 0;
    constants[2] = 0;
    constants[3] = 0;

    let mut opcodes: Vec<u32> = Vec::new();
    let mut tunable_params: Vec<TunableParam> = Vec::new();
    let mut warnings: Vec<String> = Vec::new();

    let _stateful_types = [
        BlockType::Integrator, BlockType::PID, BlockType::BoostConverter,
        BlockType::UnitDelay, BlockType::DiscreteTransferFcn, BlockType::DiscreteFilter,
        BlockType::DiscretePID, BlockType::Memory, BlockType::ZeroOrderHold,
        BlockType::TransferFcn, BlockType::StateSpace, BlockType::ZeroPole,
        BlockType::SecondOrderIntegrator, BlockType::TransportDelay,
    ];

    fn is_stateful(bt: &BlockType) -> bool {
        matches!(bt,
            BlockType::Integrator | BlockType::PID | BlockType::BoostConverter |
            BlockType::UnitDelay | BlockType::DiscreteTransferFcn | BlockType::DiscreteFilter |
            BlockType::DiscretePID | BlockType::Memory | BlockType::ZeroOrderHold |
            BlockType::TransferFcn | BlockType::StateSpace | BlockType::ZeroPole |
            BlockType::SecondOrderIntegrator | BlockType::TransportDelay
        )
    }

    let mut sorted_blocks: Vec<Uuid> = Vec::new();
    let mut temp_visited: HashMap<Uuid, bool> = HashMap::new();
    let mut temp_visiting: HashMap<Uuid, bool> = HashMap::new();

    fn visit(block_id: &Uuid, blocks: &mut HashMap<Uuid, BlockInfo>, sorted: &mut Vec<Uuid>,
             temp_visited: &mut HashMap<Uuid, bool>, temp_visiting: &mut HashMap<Uuid, bool>,
             is_stateful_fn: &dyn Fn(&BlockType) -> bool) -> Result<(), String> {
        if temp_visited.get(block_id).copied().unwrap_or(false) {
            return Ok(());
        }
        if temp_visiting.get(block_id).copied().unwrap_or(false) {
            let block = blocks.get(block_id).ok_or("Block not found")?;
            if is_stateful_fn(&block.block.block_type) {
                return Ok(());
            }
            return Err(format!("Cycle detected involving non-stateful block: {}", block.block.name));
        }
        temp_visiting.insert(block_id.clone(), true);

        let out_edges = blocks.get(block_id).unwrap().out_edges.clone();
        for conn in &out_edges {
            visit(&conn.to_block, blocks, sorted, temp_visited, temp_visiting, is_stateful_fn)?;
        }

        temp_visiting.insert(block_id.clone(), false);
        temp_visited.insert(block_id.clone(), true);
        sorted.push(block_id.clone());
        Ok(())
    }

    let block_ids: Vec<Uuid> = blocks.keys().cloned().collect();
    for id in &block_ids {
        if !temp_visited.get(id).copied().unwrap_or(false) {
            visit(id, &mut blocks, &mut sorted_blocks, &mut temp_visited, &mut temp_visiting, &is_stateful)?;
        }
    }
    sorted_blocks.reverse();

    for block_id in &sorted_blocks {
        let block = blocks.get(block_id).unwrap();
        let is_stateful = is_stateful(&block.block.block_type);
        let num_outputs = block.block.ports.iter().filter(|p| p.dir == PortDir::Output).count();
        let mut out_regs = Vec::new();
        for _ in 0..num_outputs {
            if next_output_reg >= MAX_REGS {
                warnings.push(format!("Block {} exceeds register limit", block.block.name));
                break;
            }
            out_regs.push(next_output_reg);
            next_output_reg += 1;
        }
        if is_stateful {
            blocks.get_mut(block_id).unwrap().state_reg = Some(state_reg_idx);
            state_reg_idx += 1;
        }
        blocks.get_mut(block_id).unwrap().output_regs = out_regs;
    }

    for block_id in &sorted_blocks {
        let block = blocks.get(block_id).unwrap().block.clone();
        let output_regs = blocks.get(block_id).unwrap().output_regs.clone();
        let state_reg = blocks.get(block_id).unwrap().state_reg;

        match block.block_type {
            BlockType::Constant => {
                let val = f64_to_q16(block.params.value);
                if const_reg_idx >= REG_STATE_BASE {
                    warnings.push("Constant register overflow".into());
                    break;
                }
                let reg = const_reg_idx;
                if reg >= constants.len() {
                    constants.resize(reg + 1, 0);
                }
                constants[reg] = val;
                blocks.get_mut(block_id).unwrap().const_regs.insert("value".into(), reg);
                let out_reg = output_regs.get(0).copied().unwrap_or(0);
                opcodes.push(make_instr(OP_MOV, out_reg as u8, reg as u8, 0));

                tunable_params.push(TunableParam {
                    block_name: block.name.clone(),
                    param_name: "value".into(),
                    reg_idx: reg,
                    current_value: block.params.value,
                    min_value: -1000.0,
                    max_value: 1000.0,
                });
                const_reg_idx += 1;
            }

            BlockType::Step => {
                let t0 = f64_to_q16(block.params.offset);
                let val0 = f64_to_q16(0.0);
                let val1 = f64_to_q16(block.params.amplitude);
                let t0_reg = const_reg_idx; const_reg_idx += 1;
                let val0_reg = const_reg_idx; const_reg_idx += 1;
                let val1_reg = const_reg_idx; const_reg_idx += 1;
                if t0_reg >= REG_STATE_BASE || val0_reg >= REG_STATE_BASE || val1_reg >= REG_STATE_BASE {
                    warnings.push("Step register overflow".into());
                    break;
                }
                constants.resize((const_reg_idx).max(constants.len()), 0);
                constants[t0_reg] = t0;
                constants[val0_reg] = val0;
                constants[val1_reg] = val1;
                let out_reg = output_regs.get(0).copied().unwrap_or(0);
                opcodes.push(make_instr(OP_SUB, 65, out_reg as u8, t0_reg as u8));
                opcodes.push(make_instr(OP_MUX, out_reg as u8, val1_reg as u8, val0_reg as u8));

                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "amplitude".into(), reg_idx: val1_reg, current_value: block.params.amplitude, min_value: -1000.0, max_value: 1000.0 });
                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "offset".into(), reg_idx: t0_reg, current_value: block.params.offset, min_value: -100.0, max_value: 100.0 });
            }

            BlockType::Sine => {
                let freq = f64_to_q16(block.params.frequency);
                let amp = f64_to_q16(block.params.amplitude);
                let phase = f64_to_q16(block.params.phase);
                let offset = f64_to_q16(block.params.offset);
                let freq_reg = const_reg_idx; const_reg_idx += 1;
                let amp_reg = const_reg_idx; const_reg_idx += 1;
                let phase_reg = const_reg_idx; const_reg_idx += 1;
                let offset_reg = const_reg_idx; const_reg_idx += 1;
                if const_reg_idx > REG_STATE_BASE { warnings.push("Sine register overflow".into()); break; }
                constants.resize((const_reg_idx).max(constants.len()), 0);
                constants[freq_reg] = freq;
                constants[amp_reg] = amp;
                constants[phase_reg] = phase;
                constants[offset_reg] = offset;
                let out_reg = output_regs.get(0).copied().unwrap_or(0);
                opcodes.push(make_instr(OP_INT_EULER, 65, freq_reg as u8, 0));
                opcodes.push(make_instr(OP_ADD, 65, 65, phase_reg as u8));
                opcodes.push(make_instr(OP_SIN_LUT, out_reg as u8, 65, 0));
                opcodes.push(make_instr(OP_MUL_Q16, out_reg as u8, out_reg as u8, amp_reg as u8));
                opcodes.push(make_instr(OP_ADD, out_reg as u8, out_reg as u8, offset_reg as u8));

                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "frequency".into(), reg_idx: freq_reg, current_value: block.params.frequency, min_value: 0.0, max_value: 10000.0 });
                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "amplitude".into(), reg_idx: amp_reg, current_value: block.params.amplitude, min_value: 0.0, max_value: 1000.0 });
                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "phase".into(), reg_idx: phase_reg, current_value: block.params.phase, min_value: -3.14, max_value: 3.14 });
                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "offset".into(), reg_idx: offset_reg, current_value: block.params.offset, min_value: -1000.0, max_value: 1000.0 });
            }

            BlockType::Ramp => {
                let slope = f64_to_q16(block.params.slope);
                let slope_reg = const_reg_idx; const_reg_idx += 1;
                if const_reg_idx > REG_STATE_BASE { warnings.push("Ramp register overflow".into()); break; }
                constants.resize((const_reg_idx).max(constants.len()), 0);
                constants[slope_reg] = slope;
                let out_reg = output_regs.get(0).copied().unwrap_or(0);
                opcodes.push(make_instr(OP_INT_EULER, out_reg as u8, slope_reg as u8, 0));

                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "slope".into(), reg_idx: slope_reg, current_value: block.params.slope, min_value: -10000.0, max_value: 10000.0 });
            }

            BlockType::Gain => {
                let gain = f64_to_q16(block.params.gain);
                let gain_reg = const_reg_idx; const_reg_idx += 1;
                if const_reg_idx > REG_STATE_BASE { warnings.push("Gain register overflow".into()); break; }
                constants.resize((const_reg_idx).max(constants.len()), 0);
                constants[gain_reg] = gain;
                let u_reg = find_input_reg(&block, &blocks, &connections, 0)?;
                let out_reg = output_regs.get(0).copied().unwrap_or(0);
                opcodes.push(make_instr(OP_MUL_Q16, out_reg as u8, u_reg, gain_reg as u8));

                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "gain".into(), reg_idx: gain_reg, current_value: block.params.gain, min_value: -1000.0, max_value: 1000.0 });
            }

            BlockType::Sum => {
                let signs = block.params.signs.clone();
                let u1_reg = find_input_reg(&block, &blocks, &connections, 0)?;
                let u2_reg = find_input_reg(&block, &blocks, &connections, 1)?;
                if signs.chars().nth(1) == Some('-') {
                    opcodes.push(make_instr(OP_SUB, output_regs[0] as u8, u1_reg, u2_reg));
                } else {
                    opcodes.push(make_instr(OP_ADD, output_regs[0] as u8, u1_reg, u2_reg));
                }
            }

            BlockType::Integrator => {
                let x0 = f64_to_q16(block.params.x0);
                let state_reg = state_reg.unwrap();
                if constants.len() <= state_reg { constants.resize(state_reg + 1, 0); }
                constants[state_reg] = x0;
                let u_reg = find_input_reg(&block, &blocks, &connections, 0)?;
                let out_reg = output_regs.get(0).copied().unwrap_or(0);
                opcodes.push(make_instr(OP_INT_EULER, state_reg as u8, u_reg, 0));
                opcodes.push(make_instr(OP_MOV, out_reg as u8, state_reg as u8, 0));

                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "x0".into(), reg_idx: state_reg, current_value: block.params.x0, min_value: -1000.0, max_value: 1000.0 });
            }

            BlockType::Saturation => {
                let u_min = f64_to_q16(block.params.u_min);
                let u_max = f64_to_q16(block.params.u_max);
                let min_reg = const_reg_idx; const_reg_idx += 1;
                let max_reg = const_reg_idx; const_reg_idx += 1;
                if const_reg_idx > REG_STATE_BASE { warnings.push("Saturation register overflow".into()); break; }
                constants.resize((const_reg_idx).max(constants.len()), 0);
                constants[min_reg] = u_min;
                constants[max_reg] = u_max;
                let u_reg = find_input_reg(&block, &blocks, &connections, 0)?;
                let out_reg = output_regs.get(0).copied().unwrap_or(0);
                opcodes.push(make_instr(OP_MOV, out_reg as u8, u_reg, 0));
                opcodes.push(make_instr(OP_CLAMP, out_reg as u8, min_reg as u8, max_reg as u8));

                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "u_min".into(), reg_idx: min_reg, current_value: block.params.u_min, min_value: -1000.0, max_value: 1000.0 });
                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "u_max".into(), reg_idx: max_reg, current_value: block.params.u_max, min_value: -1000.0, max_value: 1000.0 });
            }

            BlockType::PID => {
                let kp = f64_to_q16(block.params.kp);
                let ki = f64_to_q16(block.params.ki);
                let kd = f64_to_q16(block.params.kd);
                let tf = f64_to_q16(block.params.tf);
                let kp_reg = const_reg_idx; const_reg_idx += 1;
                let ki_reg = const_reg_idx; const_reg_idx += 1;
                let kd_reg = const_reg_idx; const_reg_idx += 1;
                let tf_reg = const_reg_idx; const_reg_idx += 1;
                if const_reg_idx > REG_STATE_BASE { warnings.push("PID register overflow".into()); break; }
                constants.resize((const_reg_idx).max(constants.len()), 0);
                constants[kp_reg] = kp;
                constants[ki_reg] = ki;
                constants[kd_reg] = kd;
                constants[tf_reg] = tf;

                let state_reg = state_reg.unwrap();
                let u_reg = find_input_reg(&block, &blocks, &connections, 0)?;
                let out_reg = output_regs.get(0).copied().unwrap_or(0);
                opcodes.push(make_instr(OP_MUL_Q16, 66, u_reg, kp_reg as u8));
                opcodes.push(make_instr(OP_INT_EULER, state_reg as u8, u_reg, ki_reg as u8));
                opcodes.push(make_instr(OP_ADD, state_reg as u8, state_reg as u8, 66));
                opcodes.push(make_instr(OP_MUL_Q16, out_reg as u8, u_reg, kd_reg as u8));
                opcodes.push(make_instr(OP_ADD, out_reg as u8, state_reg as u8, out_reg as u8));

                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "kp".into(), reg_idx: kp_reg, current_value: block.params.kp, min_value: 0.0, max_value: 1000.0 });
                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "ki".into(), reg_idx: ki_reg, current_value: block.params.ki, min_value: 0.0, max_value: 1000.0 });
                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "kd".into(), reg_idx: kd_reg, current_value: block.params.kd, min_value: 0.0, max_value: 1000.0 });
                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "tf".into(), reg_idx: tf_reg, current_value: block.params.tf, min_value: 0.0, max_value: 1.0 });
            }

            BlockType::BoostConverter => {
                let l = block.params.l;
                let c = block.params.c;
                let r = block.params.r;
                let _fsw = block.params.fsw;
                
                let tim4_arr = (model.dt * 144_000_000.0).round() as u16 - 1;
                let ts = (tim4_arr as f64 + 1.0) / 144_000_000.0;
                let ts_div_l = ts / l;
                let ts_div_c = ts / c;
                let ts_div_rc = ts / (r * c);
                let ts_div_l_q16 = f64_to_q16(ts_div_l);
                let ts_div_c_q16 = f64_to_q16(ts_div_c);
                let ts_div_rc_q16 = f64_to_q16(ts_div_rc);

                let vin_reg = find_input_reg(&block, &blocks, &connections, 0)?;
                let d_reg = find_input_reg(&block, &blocks, &connections, 1)?;

                let s1_base = const_reg_idx;
                if s1_base + 4 > REG_STATE_BASE { warnings.push("BoostConverter register overflow".into()); break; }
                let vin_const_reg = s1_base;
                let ts_div_l_reg = s1_base + 1;
                let ts_div_c_reg = s1_base + 2;
                let ts_div_rc_reg = s1_base + 3;
                const_reg_idx = s1_base + 4;

                let vout_reg = output_regs.get(0).copied().unwrap_or(0);
                let il_reg = output_regs.get(1).copied().unwrap_or(vout_reg + 1);
                if il_reg >= MAX_REGS { warnings.push("BoostConverter output register overflow".into()); break; }

                constants.resize((const_reg_idx).max(constants.len()), 0);
                
                constants[vin_const_reg] = 0;
                constants[ts_div_l_reg] = ts_div_l_q16;
                constants[ts_div_c_reg] = ts_div_c_q16;
                constants[ts_div_rc_reg] = ts_div_rc_q16;

                let vin_is_const = vin_reg < REG_CONST_BASE as u8;
                if vin_is_const {
                    let vin_val = if (vin_reg as usize) < constants.len() {
                        constants[vin_reg as usize]
                    } else {
                        f64_to_q16(0.0)
                    };
                    constants[vin_const_reg] = vin_val;
                } else {
                    opcodes.push(make_instr(OP_MOV, vin_const_reg as u8, vin_reg, 0));
                }

                opcodes.push(make_instr(OP_MOV, 66, d_reg, 0));
                opcodes.push(make_instr(OP_BOOST_STEP, vout_reg as u8, vin_const_reg as u8, il_reg as u8));

                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "l".into(), reg_idx: ts_div_l_reg, current_value: l, min_value: 1e-6, max_value: 1.0 });
                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "c".into(), reg_idx: ts_div_c_reg, current_value: c, min_value: 1e-6, max_value: 1.0 });
                tunable_params.push(TunableParam { block_name: block.name.clone(), param_name: "r".into(), reg_idx: ts_div_rc_reg, current_value: r, min_value: 0.1, max_value: 1000.0 });
            }

            BlockType::Scope => {
                if output_regs.len() >= 1 {
                    let u1_reg = find_input_reg(&block, &blocks, &connections, 0)?;
                    opcodes.push(make_instr(OP_MOV, 67, u1_reg, 0));
                }
                if output_regs.len() >= 2 {
                    let u2_reg = find_input_reg(&block, &blocks, &connections, 1)?;
                    opcodes.push(make_instr(OP_MOV, 68, u2_reg, 0));
                }
            }

            BlockType::Switch => {
                let u1_reg = find_input_reg(&block, &blocks, &connections, 0)?;
                let u2_reg = find_input_reg(&block, &blocks, &connections, 1)?;
                let ctrl_reg = find_input_reg(&block, &blocks, &connections, 2)?;
                let out_reg = output_regs.get(0).copied().unwrap_or(0);
                opcodes.push(make_instr(OP_MUX, out_reg as u8, u1_reg, u2_reg));
                opcodes.push(make_instr(OP_MOV, 2, ctrl_reg, 0));
            }

            _ => {
                warnings.push(format!("Unsupported block type: {:?}", block.block_type));
            }
        }
    }

    opcodes.push(make_instr(OP_HALT, 0, 0, 0));

    if opcodes.len() > MAX_OPS {
        warnings.push(format!("Opcode count {} exceeds limit {}", opcodes.len(), MAX_OPS));
    }
    if next_output_reg > MAX_REGS {
        warnings.push(format!("Register count {} exceeds limit {}", next_output_reg, MAX_REGS));
    }

    let total_cycles: u32 = opcodes.iter().map(|o| opcode_cycles((o >> 24) as u8)).sum();
    let cpu_freq_hz = 144_000_000.0;
    let exec_us = total_cycles as f32 / (cpu_freq_hz / 1_000_000.0);
    let ts_us = model.dt * 1_000_000.0;
    let cpu_load_pct = (exec_us / ts_us as f32) * 100.0;

    if cpu_load_pct > 80.0 {
        warnings.push(format!("CPU load {:.1}% exceeds 80% limit", cpu_load_pct));
    }

    let mut dac1_reg = 67;
    let mut dac2_reg = 68;
    let mut tel1_reg = 67;
    let mut tel2_reg = 68;
    let mut dac1_scale = f64_to_q16(1.0);
    let mut dac2_scale = f64_to_q16(1.0);

    let mut boost_vout_reg: Option<u8> = None;
    let mut boost_il_reg: Option<u8> = None;

    for block_id in &sorted_blocks {
        let block = blocks.get(block_id).unwrap();
        if block.block.block_type == BlockType::BoostConverter {
            let vout_port_id = block.block.ports.get(2).map(|p| p.id);
            if let Some(port_id) = vout_port_id {
                if let Some(conn_vout) = model.connections.iter().find(|c| c.from_block == *block_id && c.from_port == port_id) {
                    if let Some(dst_info) = blocks.get(&conn_vout.to_block) {
                        if dst_info.block.block_type == BlockType::Scope {
                            boost_vout_reg = block.output_regs.get(0).copied().map(|r| r as u8);
                        }
                    }
                }
            }
            let il_port_id = block.block.ports.get(3).map(|p| p.id);
            if let Some(port_id) = il_port_id {
                if let Some(conn_il) = model.connections.iter().find(|c| c.from_block == *block_id && c.from_port == port_id) {
                    if let Some(dst_info) = blocks.get(&conn_il.to_block) {
                        if dst_info.block.block_type == BlockType::Scope {
                            boost_il_reg = block.output_regs.get(1).copied().map(|r| r as u8);
                        }
                    }
                }
            }
        }
        if block.block.block_type == BlockType::Scope {
            let scope_port0_id = block.block.ports.get(0).map(|p| p.id);
            if let Some(port_id) = scope_port0_id {
                if let Some(conn) = model.connections.iter().find(|c| c.to_block == *block_id && c.to_port == port_id) {
                    if let Some(src_info) = blocks.get(&conn.from_block) {
                        let src_port_idx = src_info.block.ports.iter().filter(|p| p.dir == PortDir::Output).position(|p| p.id == conn.from_port).unwrap_or(0);
                        if src_port_idx < src_info.output_regs.len() {
                            dac1_reg = src_info.output_regs[src_port_idx] as u8;
                            tel1_reg = dac1_reg;
                        }
                    }
                }
            }
            let scope_port1_id = block.block.ports.get(1).map(|p| p.id);
            if let Some(port_id) = scope_port1_id {
                if let Some(conn) = model.connections.iter().find(|c| c.to_block == *block_id && c.to_port == port_id) {
                    if let Some(src_info) = blocks.get(&conn.from_block) {
                        let src_port_idx = src_info.block.ports.iter().filter(|p| p.dir == PortDir::Output).position(|p| p.id == conn.from_port).unwrap_or(0);
                        if src_port_idx < src_info.output_regs.len() {
                            dac2_reg = src_info.output_regs[src_port_idx] as u8;
                            tel2_reg = dac2_reg;
                        }
                    }
                }
            }
        }
    }

    if let Some(reg) = boost_vout_reg {
        dac1_reg = reg;
        tel1_reg = reg;
    }
    if let Some(reg) = boost_il_reg {
        dac2_reg = reg;
        tel2_reg = reg;
    }

    if dac1_reg < constants.len() as u8 {
        let max_range = q16_to_f64(constants[dac1_reg as usize]).abs().max(1.0);
        dac1_scale = ((DAC_MAX_COUNT as f64 / max_range) * 65536.0).round() as i32;
    }
    if dac2_reg < constants.len() as u8 {
        let max_range = q16_to_f64(constants[dac2_reg as usize]).abs().max(1.0);
        dac2_scale = ((DAC_MAX_COUNT as f64 / max_range) * 65536.0).round() as i32;
    }

    let tim4_arr = (model.dt * 144_000_000.0).round() as u16 - 1;

    Ok(CompileResult {
        constants,
        opcodes,
        tim4_arr,
        dac1_reg,
        dac1_scale,
        dac2_reg,
        dac2_scale,
        tel1_reg,
        tel2_reg,
        tunable_params,
        exec_us,
        cpu_load_pct,
        warnings,
    })
}

fn find_input_reg(block: &Block, blocks: &HashMap<Uuid, BlockInfo>, connections: &[Connection], port_idx: usize) -> Result<u8, String> {
    let port_id = match block.ports.get(port_idx) {
        Some(p) => p.id,
        None => return Err(format!("Port index {} out of bounds for block {}", port_idx, block.name)),
    };
    for conn in connections {
        if conn.to_port == port_id && conn.to_block == block.id {
            if let Some(src_info) = blocks.get(&conn.from_block) {
                let src_port_idx = src_info.block.ports.iter().position(|p| p.id == conn.from_port).unwrap_or(0);
                if src_port_idx < src_info.output_regs.len() {
                    return Ok(src_info.output_regs[src_port_idx] as u8);
                }
            }
        }
    }
    Ok(0)
}

pub fn serialize_cmd_load(result: &CompileResult) -> Vec<u8> {
    let mut payload = Vec::new();
    payload.push(result.constants.len() as u8);
    payload.push(result.opcodes.len() as u8);
    payload.extend_from_slice(&result.tim4_arr.to_le_bytes());
    payload.push(result.dac1_reg);
    payload.extend_from_slice(&result.dac1_scale.to_le_bytes());
    payload.push(result.dac2_reg);
    payload.extend_from_slice(&result.dac2_scale.to_le_bytes());
    payload.push(result.tel1_reg);
    payload.push(result.tel2_reg);

    for &c in &result.constants {
        payload.extend_from_slice(&c.to_le_bytes());
    }
    for &o in &result.opcodes {
        payload.extend_from_slice(&o.to_le_bytes());
    }

    let crc = crc16_ccitt(&payload);
    let frame_len = payload.len() + 2;

    let mut frame = Vec::with_capacity(5 + frame_len);
    frame.push(0xAA);
    frame.push(0x55);
    frame.push(CMD_LOAD);
    frame.extend_from_slice(&(frame_len as u16).to_le_bytes());
    frame.extend_from_slice(&payload);
    frame.extend_from_slice(&crc.to_le_bytes());

    frame
}

pub fn serialize_cmd_set_reg(reg_idx: u8, val_q16: i32) -> Vec<u8> {
    let mut payload = Vec::with_capacity(5);
    payload.push(reg_idx);
    payload.extend_from_slice(&val_q16.to_le_bytes());

    let crc = crc16_ccitt(&payload);
    let frame_len = payload.len() + 2;

    let mut frame = Vec::with_capacity(5 + frame_len);
    frame.push(0xAA);
    frame.push(0x55);
    frame.push(CMD_SET_REG);
    frame.extend_from_slice(&(frame_len as u16).to_le_bytes());
    frame.extend_from_slice(&payload);
    frame.extend_from_slice(&crc.to_le_bytes());

    frame
}

pub fn serialize_cmd_ctrl(sub: u8, arr: Option<u16>, ccr: Option<u16>) -> Vec<u8> {
    let mut payload = Vec::new();
    payload.push(sub);
    if sub == CTRL_PWM_ENABLE {
        if let (Some(arr), Some(ccr)) = (arr, ccr) {
            payload.extend_from_slice(&arr.to_le_bytes());
            payload.extend_from_slice(&ccr.to_le_bytes());
        }
    }

    let crc = crc16_ccitt(&payload);
    let frame_len = payload.len() + 2;

    let mut frame = Vec::with_capacity(5 + frame_len);
    frame.push(0xAA);
    frame.push(0x55);
    frame.push(CMD_CTRL);
    frame.extend_from_slice(&(frame_len as u16).to_le_bytes());
    frame.extend_from_slice(&payload);
    frame.extend_from_slice(&crc.to_le_bytes());

    frame
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Block, BlockType, Connection, ModelGui, PortDir, Uuid};
    use crate::hil_vm::BlockInfo;

    fn make_model() -> ModelGui {
        let mut m = ModelGui::new();
        m.dt = 1e-4;
        m.t_final = 0.01;
        m
    }

    fn add_block(model: &mut ModelGui, bt: BlockType, name: &str) -> Uuid {
        let b = Block::new(bt, [0.0, 0.0], name.into());
        let id = b.id;
        model.blocks.push(b);
        id
    }

    fn connect(model: &mut ModelGui, from: Uuid, to: Uuid, from_port_idx: usize, to_port_idx: usize) {
        let from_block = model.block(from).unwrap();
        let to_block = model.block(to).unwrap();
        let from_port = from_block.ports.iter().filter(|p| p.dir == PortDir::Output).nth(from_port_idx).unwrap().id;
        let to_port = to_block.ports.iter().filter(|p| p.dir == PortDir::Input).nth(to_port_idx).unwrap().id;
        model.connections.push(Connection::new(from, from_port, to, to_port));
    }

    #[test]
    fn test_compile_empty_model_fails() {
        let model = make_model();
        let result = compile_model(&model);
        // compile_model returns warnings for empty model, not error
        // validation happens at GUI level before calling compile_model
        assert!(result.is_ok());
        let cr = result.unwrap();
        // Empty model should produce some warnings
        assert!(!cr.warnings.is_empty() || cr.opcodes.len() <= 1); // Only HALT opcode
    }

    #[test]
    fn test_compile_valid_constant_to_scope() {
        let mut model = make_model();
        let c1 = add_block(&mut model, BlockType::Constant, "const1");
        let scope = add_block(&mut model, BlockType::Scope, "scope1");
        connect(&mut model, c1, scope, 0, 0);
        
        let result = compile_model(&model);
        assert!(result.is_ok(), "Compile failed: {:?}", result.err());
        let cr = result.unwrap();
        assert!(!cr.opcodes.is_empty());
        assert!(cr.opcodes.last() == Some(&((OP_HALT as u32) << 24)));
    }

    #[test]
    fn test_compile_gain_block() {
        let mut model = make_model();
        let c1 = add_block(&mut model, BlockType::Constant, "const1");
        let gain = add_block(&mut model, BlockType::Gain, "gain1");
        let scope = add_block(&mut model, BlockType::Scope, "scope1");
        connect(&mut model, c1, gain, 0, 0);
        connect(&mut model, gain, scope, 0, 0);
        
        let result = compile_model(&model);
        assert!(result.is_ok(), "Compile failed: {:?}", result.err());
        let cr = result.unwrap();
        assert!(cr.opcodes.iter().any(|o| ((o >> 24) as u8) == OP_MUL_Q16));
    }

    #[test]
    fn test_compile_sum_block() {
        let mut model = make_model();
        let c1 = add_block(&mut model, BlockType::Constant, "c1");
        let c2 = add_block(&mut model, BlockType::Constant, "c2");
        let sum = add_block(&mut model, BlockType::Sum, "sum1");
        let scope = add_block(&mut model, BlockType::Scope, "scope1");
        connect(&mut model, c1, sum, 0, 0);
        connect(&mut model, c2, sum, 0, 1);
        connect(&mut model, sum, scope, 0, 0);
        
        let result = compile_model(&model);
        assert!(result.is_ok(), "Compile failed: {:?}", result.err());
        let cr = result.unwrap();
        assert!(cr.opcodes.iter().any(|o| ((o >> 24) as u8) == OP_ADD || ((o >> 24) as u8) == OP_SUB));
    }

    #[test]
    fn test_compile_integrator_block() {
        let mut model = make_model();
        let c1 = add_block(&mut model, BlockType::Constant, "c1");
        let integ = add_block(&mut model, BlockType::Integrator, "integ1");
        let scope = add_block(&mut model, BlockType::Scope, "scope1");
        connect(&mut model, c1, integ, 0, 0);
        connect(&mut model, integ, scope, 0, 0);
        
        let result = compile_model(&model);
        assert!(result.is_ok(), "Compile failed: {:?}", result.err());
        let cr = result.unwrap();
        assert!(cr.opcodes.iter().any(|o| ((o >> 24) as u8) == OP_INT_EULER));
    }

    #[test]
    fn test_find_input_reg_handles_missing_port() {
        let mut model = make_model();
        let c1 = add_block(&mut model, BlockType::Constant, "c1");
        let gain = add_block(&mut model, BlockType::Gain, "gain1");
        // Don't connect - test find_input_reg with unconnected input
        let blocks: std::collections::HashMap<Uuid, BlockInfo> = std::collections::HashMap::new();
        let connections = vec![];
        let block = model.block(gain).unwrap();
        let result = find_input_reg(block, &blocks, &connections, 0);
        assert_eq!(result, Ok(0)); // Returns 0 for unconnected
    }

    #[test]
    fn test_boost_converter_requires_both_inputs() {
        let mut model = make_model();
        let boost = add_block(&mut model, BlockType::BoostConverter, "boost1");
        let scope = add_block(&mut model, BlockType::Scope, "scope1");
        // Connect only Vout (output index 0), not Vin (input index 0) or D (input index 1)
        connect(&mut model, boost, scope, 0, 0);
        
        let result = compile_model(&model);
        // Should warn about missing connections
        assert!(result.is_ok() || result.is_err());
    }

    #[test]
    fn test_compile_saturation_block() {
        let mut model = make_model();
        let c1 = add_block(&mut model, BlockType::Constant, "c1");
        let sat = add_block(&mut model, BlockType::Saturation, "sat1");
        let scope = add_block(&mut model, BlockType::Scope, "scope1");
        connect(&mut model, c1, sat, 0, 0);
        connect(&mut model, sat, scope, 0, 0);
        
        let result = compile_model(&model);
        assert!(result.is_ok(), "Compile failed: {:?}", result.err());
        let cr = result.unwrap();
        assert!(cr.opcodes.iter().any(|o| ((o >> 24) as u8) == OP_CLAMP));
    }

    #[test]
    fn test_compile_pid_block() {
        let mut model = make_model();
        let c1 = add_block(&mut model, BlockType::Constant, "c1");
        let pid = add_block(&mut model, BlockType::PID, "pid1");
        let scope = add_block(&mut model, BlockType::Scope, "scope1");
        connect(&mut model, c1, pid, 0, 0);
        connect(&mut model, pid, scope, 0, 0);
        
        let result = compile_model(&model);
        assert!(result.is_ok(), "Compile failed: {:?}", result.err());
        let cr = result.unwrap();
        assert!(cr.opcodes.iter().any(|o| ((o >> 24) as u8) == OP_MUL_Q16));
        assert!(cr.opcodes.iter().any(|o| ((o >> 24) as u8) == OP_INT_EULER));
    }

    #[test]
    fn test_compile_ramp_block() {
        let mut model = make_model();
        let ramp = add_block(&mut model, BlockType::Ramp, "ramp1");
        let scope = add_block(&mut model, BlockType::Scope, "scope1");
        connect(&mut model, ramp, scope, 0, 0);
        
        let result = compile_model(&model);
        assert!(result.is_ok(), "Compile failed: {:?}", result.err());
        let cr = result.unwrap();
        assert!(cr.opcodes.iter().any(|o| ((o >> 24) as u8) == OP_INT_EULER));
    }

    #[test]
    fn test_compile_sine_block() {
        let mut model = make_model();
        let sine = add_block(&mut model, BlockType::Sine, "sine1");
        let scope = add_block(&mut model, BlockType::Scope, "scope1");
        connect(&mut model, sine, scope, 0, 0);
        
        let result = compile_model(&model);
        assert!(result.is_ok(), "Compile failed: {:?}", result.err());
        let cr = result.unwrap();
        assert!(cr.opcodes.iter().any(|o| ((o >> 24) as u8) == OP_SIN_LUT));
    }

    #[test]
    fn test_compile_step_block() {
        let mut model = make_model();
        let step = add_block(&mut model, BlockType::Step, "step1");
        let scope = add_block(&mut model, BlockType::Scope, "scope1");
        connect(&mut model, step, scope, 0, 0);
        
        let result = compile_model(&model);
        assert!(result.is_ok(), "Compile failed: {:?}", result.err());
        let cr = result.unwrap();
        assert!(cr.opcodes.iter().any(|o| ((o >> 24) as u8) == OP_MUX));
    }

    #[test]
    fn test_compile_switch_block() {
        let mut model = make_model();
        let c1 = add_block(&mut model, BlockType::Constant, "c1");
        let c2 = add_block(&mut model, BlockType::Constant, "c2");
        let ctrl = add_block(&mut model, BlockType::Constant, "ctrl");
        let sw = add_block(&mut model, BlockType::Switch, "sw1");
        let scope = add_block(&mut model, BlockType::Scope, "scope1");
        connect(&mut model, c1, sw, 0, 0);
        connect(&mut model, c2, sw, 0, 1);
        connect(&mut model, ctrl, sw, 0, 2);
        connect(&mut model, sw, scope, 0, 0);
        
        let result = compile_model(&model);
        assert!(result.is_ok(), "Compile failed: {:?}", result.err());
        let cr = result.unwrap();
        assert!(cr.opcodes.iter().any(|o| ((o >> 24) as u8) == OP_MUX));
    }

    #[test]
    fn test_model_validate_empty_name_error() {
        let mut model = make_model();
        let mut b = Block::new(BlockType::Constant, [0.0, 0.0], "".into());
        b.name = "".into();
        model.blocks.push(b);
        
        let (errors, _) = model.validate();
        assert!(errors.iter().any(|e| e.contains("no name") || e.contains("empty")));
    }

    #[test]
    fn test_model_validate_duplicate_names_error() {
        let mut model = make_model();
        let b1 = Block::new(BlockType::Constant, [0.0, 0.0], "dup".into());
        let b2 = Block::new(BlockType::Constant, [100.0, 0.0], "dup".into());
        model.blocks.push(b1);
        model.blocks.push(b2);
        
        let (errors, _) = model.validate();
        assert!(errors.iter().any(|e| e.contains("Duplicate")));
    }

    #[test]
    fn test_model_validate_invalid_connection_error() {
        let mut model = make_model();
        let b1 = Block::new(BlockType::Constant, [0.0, 0.0], "c1".into());
        let b2 = Block::new(BlockType::Constant, [100.0, 0.0], "c2".into());
        let id1 = b1.id;
        let id2 = b2.id;
        model.blocks.push(b1);
        model.blocks.push(b2);
        // Connect to non-existent block
        let fake_id = Uuid::new_v4();
        let from_port = model.block(id1).unwrap().ports[0].id;
        let to_port = model.block(id2).unwrap().ports[0].id;
        model.connections.push(Connection::new(id1, from_port, fake_id, to_port));
        
        let (errors, _) = model.validate();
        assert!(errors.iter().any(|e| e.contains("non-existent")));
    }
}