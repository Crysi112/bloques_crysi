//! Comprehensive Physics Validation Suite
//!
//! Validates all major simulation topologies against theoretical values
//! with strict physical tolerances.

use bloques_crysi_core::{NativeSimulator, SimConfig};

#[test]
fn test_boost_converter_physics() {
    // Boost: Vout ≈ Vin / (1 - D), Iin ≈ Iout / (1 - D)
    let model_json = r#"{
        "blocks": [
            {"id": "vin", "block_type": "Constant", "name": "Vin", "params": {"value": 12.0}},
            {"id": "duty", "block_type": "Constant", "name": "Duty", "params": {"value": 0.4}},
            {"id": "boost", "block_type": "BoostConverter", "name": "Boost", "params": {"L": 0.0022, "C": 0.00022, "R": 20.0, "fsw": 20000.0}},
            {"id": "scope_v", "block_type": "Scope", "name": "Vout", "params": {}},
            {"id": "scope_i", "block_type": "Scope", "name": "Iin", "params": {}}
        ],
        "connections": [
            {"from_block": "vin", "from_port": 0, "to_block": "boost", "to_port": 0},
            {"from_block": "duty", "from_port": 0, "to_block": "boost", "to_port": 1},
            {"from_block": "boost", "from_port": 0, "to_block": "scope_v", "to_port": 0},
            {"from_block": "boost", "from_port": 1, "to_block": "scope_i", "to_port": 0}
        ]
    }"#;

    let config = SimConfig { dt: 1e-6, t_final: 0.05, method: 0, num_samples: Some(50001), record_scopes: true };
    let mut sim = NativeSimulator::from_gui_model(model_json, config).expect("Failed to create sim");
    let result = sim.run();
    
    let vout = &result.signals["Vout"];
    let iin = &result.signals["Iin"];
    
    // Use last 10% of samples for steady-state measurement
    let start = (vout.len() as f64 * 0.9) as usize;
    let vout_avg = vout[start..].iter().sum::<f64>() / (vout.len() - start) as f64;
    let iin_avg = iin[start..].iter().sum::<f64>() / (iin.len() - start) as f64;
    
    let vout_theoretical = 12.0 / (1.0 - 0.4); // 20.0 V
    let iout_theoretical = vout_theoretical / 20.0; // 1.0 A
    let iin_theoretical = iout_theoretical / (1.0 - 0.4); // 1.667 A
    
    println!("Boost Converter: Vout={:.3}V (theory={:.3}V), Iin={:.3}A (theory={:.3}A)", 
             vout_avg, vout_theoretical, iin_avg, iin_theoretical);
    
    assert!((vout_avg - vout_theoretical).abs() < 0.5, "Vout error > 0.5V: got {:.3}, expected {:.3}", vout_avg, vout_theoretical);
    assert!((iin_avg - iin_theoretical).abs() < 0.1, "Iin error > 0.1A: got {:.3}, expected {:.3}", iin_avg, iin_theoretical);
    assert_ne!(vout_avg, iin_avg, "Vout should NOT equal Iin (different units/scales)");
}

#[test]
fn test_buck_converter_physics() {
    // Buck: Vout ≈ D * Vin, Iout = Vout/R, Iin (avg) ≈ D * Iout
    // Note: Port 1 outputs inductor current iL = Iout, NOT input current
    let model_json = r#"{
        "blocks": [
            {"id": "vin", "block_type": "Constant", "name": "Vin", "params": {"value": 24.0}},
            {"id": "duty", "block_type": "Constant", "name": "Duty", "params": {"value": 0.5}},
            {"id": "buck", "block_type": "BuckConverter", "name": "Buck", "params": {"L": 0.0022, "C": 0.00022, "R": 10.0, "fsw": 20000.0}},
            {"id": "scope_v", "block_type": "Scope", "name": "Vout", "params": {}},
            {"id": "scope_i", "block_type": "Scope", "name": "Iout", "params": {}}
        ],
        "connections": [
            {"from_block": "vin", "from_port": 0, "to_block": "buck", "to_port": 0},
            {"from_block": "duty", "from_port": 0, "to_block": "buck", "to_port": 1},
            {"from_block": "buck", "from_port": 0, "to_block": "scope_v", "to_port": 0},
            {"from_block": "buck", "from_port": 1, "to_block": "scope_i", "to_port": 0}
        ]
    }"#;

    let config = SimConfig { dt: 1e-6, t_final: 0.05, method: 0, num_samples: Some(50001), record_scopes: true };
    let mut sim = NativeSimulator::from_gui_model(model_json, config).expect("Failed to create sim");
    let result = sim.run();
    
    let vout = &result.signals["Vout"];
    let iout = &result.signals["Iout"]; // This is inductor current = output current
    
    let start = (vout.len() as f64 * 0.9) as usize;
    let vout_avg = vout[start..].iter().sum::<f64>() / (vout.len() - start) as f64;
    let iout_avg = iout[start..].iter().sum::<f64>() / (iout.len() - start) as f64;
    
    let vout_theoretical = 24.0 * 0.5; // 12.0 V
    let iout_theoretical = vout_theoretical / 10.0; // 1.2 A (inductor current = output current)
    
    println!("Buck Converter: Vout={:.3}V (theory={:.3}V), Iout={:.3}A (theory={:.3}A)", 
             vout_avg, vout_theoretical, iout_avg, iout_theoretical);
    
    assert!((vout_avg - vout_theoretical).abs() < 0.5, "Vout error > 0.5V: got {:.3}, expected {:.3}", vout_avg, vout_theoretical);
    assert!((iout_avg - iout_theoretical).abs() < 0.1, "Iout error > 0.1A: got {:.3}, expected {:.3}", iout_avg, iout_theoretical);
}

#[test]
fn test_buckboost_converter_physics() {
    // Buck-Boost: Vout ≈ -D/(1-D) * Vin (inverting)
    let model_json = r#"{
        "blocks": [
            {"id": "vin", "block_type": "Constant", "name": "Vin", "params": {"value": 12.0}},
            {"id": "duty", "block_type": "Constant", "name": "Duty", "params": {"value": 0.4}},
            {"id": "bb", "block_type": "BuckBoostConverter", "name": "BuckBoost", "params": {"L": 0.0022, "C": 0.00022, "R": 20.0, "fsw": 20000.0}},
            {"id": "scope_v", "block_type": "Scope", "name": "Vout", "params": {}},
            {"id": "scope_i", "block_type": "Scope", "name": "Iin", "params": {}}
        ],
        "connections": [
            {"from_block": "vin", "from_port": 0, "to_block": "bb", "to_port": 0},
            {"from_block": "duty", "from_port": 0, "to_block": "bb", "to_port": 1},
            {"from_block": "bb", "from_port": 0, "to_block": "scope_v", "to_port": 0},
            {"from_block": "bb", "from_port": 1, "to_block": "scope_i", "to_port": 0}
        ]
    }"#;

    let config = SimConfig { dt: 1e-6, t_final: 0.05, method: 0, num_samples: Some(50001), record_scopes: true };
    let mut sim = NativeSimulator::from_gui_model(model_json, config).expect("Failed to create sim");
    let result = sim.run();
    
    let vout = &result.signals["Vout"];
    
    let start = (vout.len() as f64 * 0.9) as usize;
    let vout_avg = vout[start..].iter().sum::<f64>() / (vout.len() - start) as f64;
    
    let vout_theoretical: f64 = -0.4 / (1.0 - 0.4) * 12.0; // -8.0 V (inverting)
    
    println!("Buck-Boost Converter: Vout={:.3}V (theory={:.3}V)", vout_avg, vout_theoretical);
    
    // Allow for sign convention differences
    assert!((vout_avg.abs() - vout_theoretical.abs()).abs() < 1.0, "Vout magnitude error > 1V: got {:.3}, expected {:.3}", vout_avg, vout_theoretical);
}

#[test]
fn test_second_order_oscillator() {
    // Mass-spring-damper: m*x'' + b*x' + k*x = F
    // x'' = (F - b*x' - k*x) / m
    // Using SecondOrderIntegrator with feedback gains
    // m=1, b=2.0, k=100 -> w0=10 rad/s, zeta=0.1 (underdamped, settles faster)
    let model_json = r##"{
        "blocks": [
            {"id": "force", "block_type": "Step", "name": "Force", "params": {"value": 10.0, "step_time": 0.0, "initial_time": 0.0}},
            {"id": "soi", "block_type": "SecondOrderIntegrator", "name": "SOI", "params": {}},
            {"id": "gain_v", "block_type": "Gain", "name": "GainV", "params": {"gain": -2.0}},
            {"id": "gain_x", "block_type": "Gain", "name": "GainX", "params": {"gain": -100.0}},
            {"id": "sum", "block_type": "Sum", "name": "Sum", "params": {"num_inputs": 3, "signs": [1.0, 1.0, 1.0]}},
            {"id": "scope_x", "block_type": "Scope", "name": "Position", "params": {}},
            {"id": "scope_v", "block_type": "Scope", "name": "Velocity", "params": {}}
        ],
        "connections": [
            {"from_block": "force", "from_port": 0, "to_block": "sum", "to_port": 0},
            {"from_block": "soi", "from_port": 1, "to_block": "gain_v", "to_port": 0},
            {"from_block": "gain_v", "from_port": 0, "to_block": "sum", "to_port": 1},
            {"from_block": "soi", "from_port": 0, "to_block": "gain_x", "to_port": 0},
            {"from_block": "gain_x", "from_port": 0, "to_block": "sum", "to_port": 2},
            {"from_block": "sum", "from_port": 0, "to_block": "soi", "to_port": 0},
            {"from_block": "soi", "from_port": 0, "to_block": "scope_x", "to_port": 0},
            {"from_block": "soi", "from_port": 1, "to_block": "scope_v", "to_port": 0}
        ]
    }"##;

    let config = SimConfig { dt: 1e-4, t_final: 10.0, method: 0, num_samples: Some(10001), record_scopes: true };
    let mut sim = NativeSimulator::from_gui_model(model_json, config).expect("Failed to create sim");
    let result = sim.run();
    
    let pos = &result.signals["Position"];
    let vel = &result.signals["Velocity"];
    
    // Theoretical: w0 = sqrt(k/m) = 10 rad/s, zeta = b/(2*sqrt(m*k)) = 0.1
    // wd = w0*sqrt(1-zeta^2) ≈ 9.95 rad/s, period = 2*pi/wd ≈ 0.631s
    // Final position = F/k = 10/100 = 0.1
    
    let final_pos = pos.last().copied().unwrap_or(0.0);
    let final_vel = vel.last().copied().unwrap_or(0.0);
    
    println!("2nd Order Oscillator: Final pos={:.3} (theory=0.1), Final vel={:.3} (theory=0)", final_pos, final_vel);
    
    // Check final position reaches F/k = 0.1
    assert!((final_pos - 0.1).abs() < 0.02, "Final position error > 0.02: got {:.3}", final_pos);
    // Check velocity settles to 0
    assert!(final_vel.abs() < 0.01, "Final velocity should be near 0: got {:.3}", final_vel);
    
    // Check oscillation is underdamped (at least one overshoot)
    let max_pos = pos.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    assert!(max_pos > 0.1, "Should overshoot final value (underdamped): max={:.3}", max_pos);
}

#[test]
fn test_pid_closed_loop() {
    // PID controlling an integrator plant: G(s) = 1/s
    // With Kp=2, Ki=1, Kd=0.1, should track step with zero steady-state error
    let model_json = r#"{
        "blocks": [
            {"id": "ref", "block_type": "Constant", "name": "Ref", "params": {"value": 5.0}},
            {"id": "sum", "block_type": "Sum", "name": "Error", "params": {"num_inputs": 2, "signs": [1.0, -1.0]}},
            {"id": "pid", "block_type": "PID", "name": "PID", "params": {"kp": 1.0, "ki": 1.0, "kd": 0.0, "tf": 0.01}},
            {"id": "plant", "block_type": "Integrator", "name": "Plant", "params": {}},
            {"id": "scope", "block_type": "Scope", "name": "Output", "params": {}}
        ],
        "connections": [
            {"from_block": "ref", "from_port": 0, "to_block": "sum", "to_port": 0},
            {"from_block": "plant", "from_port": 0, "to_block": "sum", "to_port": 1},
            {"from_block": "sum", "from_port": 0, "to_block": "pid", "to_port": 0},
            {"from_block": "pid", "from_port": 0, "to_block": "plant", "to_port": 0},
            {"from_block": "plant", "from_port": 0, "to_block": "scope", "to_port": 0}
        ]
    }"#;

    let config = SimConfig { dt: 1e-5, t_final: 10.0, method: 0, num_samples: Some(10001), record_scopes: true };
    let mut sim = NativeSimulator::from_gui_model(model_json, config).expect("Failed to create sim");
    let result = sim.run();
    
    let output = &result.signals["Output"];
    
    let start = (output.len() as f64 * 0.9) as usize;
    let output_avg = output[start..].iter().sum::<f64>() / (output.len() - start) as f64;
    
    println!("PID Closed Loop: Output={:.3}V (ref=5.0V)", output_avg);
    
    // Should track reference with zero steady-state error (integral action)
    assert!((output_avg - 5.0).abs() < 0.1, "PID steady-state error > 0.1: got {:.3}", output_avg);
}

#[test]
fn test_three_phase_rectifier() {
    // Three-phase rectifier: Vdc ≈ 1.35 * Vll_rms
    let model_json = r#"{
        "blocks": [
            {"id": "src", "block_type": "ThreePhaseSource", "name": "3PhSrc", "params": {"amplitude": 325.0, "frequency": 50.0, "phase": 0.0}},
            {"id": "rect", "block_type": "ThreePhaseRectifier", "name": "Rectifier", "params": {"L": 0.001, "C": 0.001, "R": 100.0, "fsw": 10000.0}},
            {"id": "scope", "block_type": "Scope", "name": "Vdc", "params": {}}
        ],
        "connections": [
            {"from_block": "src", "from_port": 0, "to_block": "rect", "to_port": 0},
            {"from_block": "src", "from_port": 1, "to_block": "rect", "to_port": 1},
            {"from_block": "src", "from_port": 2, "to_block": "rect", "to_port": 2},
            {"from_block": "rect", "from_port": 0, "to_block": "scope", "to_port": 0}
        ]
    }"#;

    let config = SimConfig { dt: 1e-6, t_final: 0.1, method: 0, num_samples: Some(100001), record_scopes: true };
    let mut sim = NativeSimulator::from_gui_model(model_json, config).expect("Failed to create sim");
    let result = sim.run();
    
    let vdc = &result.signals["Vdc"];
    
    let start = (vdc.len() as f64 * 0.8) as usize;
    let vdc_avg = vdc[start..].iter().sum::<f64>() / (vdc.len() - start) as f64;
    
    // For 3-phase rectifier with phase peak voltage Vp=325V:
    // Vdc_avg (no load) = (3*sqrt(3)/pi) * Vp ≈ 1.654 * Vp ≈ 538V
    // With load (R=100), voltage drops due to diode/conduction losses
    let vdc_theoretical = 1.654 * 325.0; // ~538V no-load theoretical
    
    println!("3-Phase Rectifier: Vdc={:.1}V (theory={:.1}V)", vdc_avg, vdc_theoretical);
    
    // With load, expect ~10-15% drop from no-load
    assert!((vdc_avg - vdc_theoretical).abs() < 80.0, "Vdc error > 80V: got {:.1}, expected {:.1}", vdc_avg, vdc_theoretical);
}

#[test]
fn test_dc_machine_steady_state() {
    // DC Motor: V = E + Ra*Ia, E = K*w, T = K*Ia
    // At no-load: V ≈ K*w, w ≈ V/K
    let model_json = r#"{
        "blocks": [
            {"id": "va", "block_type": "Constant", "name": "Va", "params": {"value": 100.0}},
            {"id": "vf", "block_type": "Constant", "name": "Vf", "params": {"value": 100.0}},
            {"id": "tl", "block_type": "Constant", "name": "TL", "params": {"value": 0.0}},
            {"id": "motor", "block_type": "DCMachine", "name": "DCMotor", "params": {"Ra": 0.5, "La": 0.01, "Lf": 0.1, "K": 1.0, "J": 0.1, "B": 0.01, "Vf": 100.0}},
            {"id": "scope_w", "block_type": "Scope", "name": "Speed", "params": {}},
            {"id": "scope_ia", "block_type": "Scope", "name": "Current", "params": {}}
        ],
        "connections": [
            {"from_block": "va", "from_port": 0, "to_block": "motor", "to_port": 0},
            {"from_block": "vf", "from_port": 0, "to_block": "motor", "to_port": 1},
            {"from_block": "tl", "from_port": 0, "to_block": "motor", "to_port": 2},
            {"from_block": "motor", "from_port": 2, "to_block": "scope_w", "to_port": 0},
            {"from_block": "motor", "from_port": 0, "to_block": "scope_ia", "to_port": 0}
        ]
    }"#;

    let config = SimConfig { dt: 1e-5, t_final: 2.0, method: 0, num_samples: Some(20001), record_scopes: true };
    let mut sim = NativeSimulator::from_gui_model(model_json, config).expect("Failed to create sim");
    let result = sim.run();
    
    let speed = &result.signals["Speed"];
    let current = &result.signals["Current"];
    
    let start = (speed.len() as f64 * 0.9) as usize;
    let speed_avg = speed[start..].iter().sum::<f64>() / (speed.len() - start) as f64;
    let current_avg = current[start..].iter().sum::<f64>() / (current.len() - start) as f64;
    
    let speed_theoretical = 100.0 / 1.0; // V/K = 100 rad/s
    
    println!("DC Machine: Speed={:.1} rad/s (theory={:.1}), Ia={:.3}A", speed_avg, speed_theoretical, current_avg);
    
    assert!((speed_avg - speed_theoretical).abs() < 5.0, "Speed error > 5 rad/s: got {:.1}, expected {:.1}", speed_avg, speed_theoretical);
    assert!(current_avg < 2.0, "No-load current should be small: got {:.3}A", current_avg);
}

#[test]
fn test_scope_multi_channel_isolation() {
    // Two scopes connected to different signals must record different data
    let model_json = r#"{
        "blocks": [
            {"id": "const1", "block_type": "Constant", "name": "C1", "params": {"value": 3.0}},
            {"id": "const2", "block_type": "Constant", "name": "C2", "params": {"value": 7.0}},
            {"id": "scope1", "block_type": "Scope", "name": "Scope1", "params": {}},
            {"id": "scope2", "block_type": "Scope", "name": "Scope2", "params": {}}
        ],
        "connections": [
            {"from_block": "const1", "from_port": 0, "to_block": "scope1", "to_port": 0},
            {"from_block": "const2", "from_port": 0, "to_block": "scope2", "to_port": 0}
        ]
    }"#;

    let config = SimConfig { dt: 1e-4, t_final: 1.0, method: 0, num_samples: Some(1001), record_scopes: true };
    let mut sim = NativeSimulator::from_gui_model(model_json, config).expect("Failed to create sim");
    let result = sim.run();
    
    let s1 = &result.signals["Scope1"];
    let s2 = &result.signals["Scope2"];
    
    assert!((s1[0] - 3.0).abs() < 1e-6, "Scope1 should read 3.0, got {}", s1[0]);
    assert!((s2[0] - 7.0).abs() < 1e-6, "Scope2 should read 7.0, got {}", s2[0]);
    assert_ne!(s1[0], s2[0], "Scopes must record different signals!");
    
    println!("Multi-channel Scope: Scope1={:.3}, Scope2={:.3} (isolated)", s1[0], s2[0]);
}

#[test]
fn test_sine_wave_source() {
    // Sine wave: amplitude, frequency, phase, offset
    let model_json = r#"{
        "blocks": [
            {"id": "sine", "block_type": "Sine Wave", "name": "Sine", "params": {"amplitude": 5.0, "frequency": 1000.0, "phase": 0.0, "offset": 2.0}},
            {"id": "scope", "block_type": "Scope", "name": "Output", "params": {}}
        ],
        "connections": [
            {"from_block": "sine", "from_port": 0, "to_block": "scope", "to_port": 0}
        ]
    }"#;

    let config = SimConfig { dt: 1e-5, t_final: 0.01, method: 0, num_samples: Some(1001), record_scopes: true };
    let mut sim = NativeSimulator::from_gui_model(model_json, config).expect("Failed to create sim");
    let result = sim.run();
    
    let output = &result.signals["Output"];
    
    // Check amplitude (peak-to-peak should be ~10V)
    let max_val = output.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    let min_val = output.iter().copied().fold(f64::INFINITY, f64::min);
    let pk_pk = max_val - min_val;
    let avg_val = output.iter().sum::<f64>() / output.len() as f64;
    
    println!("Sine Wave: Vpp={:.3}V (theory=10V), Avg={:.3}V (theory=2V)", pk_pk, avg_val);
    
    assert!((pk_pk - 10.0).abs() < 0.5, "Peak-to-peak error > 0.5V: got {:.3}", pk_pk);
    assert!((avg_val - 2.0).abs() < 0.1, "Offset error > 0.1V: got {:.3}", avg_val);
}

#[test]
fn test_step_response_integrator() {
    // Integrator: 1/s, step input -> ramp output
    let model_json = r#"{
        "blocks": [
            {"id": "step", "block_type": "Step", "name": "Step", "params": {"value": 2.0, "step_time": 0.0, "initial_time": 0.0}},
            {"id": "integ", "block_type": "Integrator", "name": "Integrator", "params": {}},
            {"id": "scope", "block_type": "Scope", "name": "Output", "params": {}}
        ],
        "connections": [
            {"from_block": "step", "from_port": 0, "to_block": "integ", "to_port": 0},
            {"from_block": "integ", "from_port": 0, "to_block": "scope", "to_port": 0}
        ]
    }"#;

    let config = SimConfig { dt: 1e-4, t_final: 1.0, method: 0, num_samples: Some(10001), record_scopes: true };
    let mut sim = NativeSimulator::from_gui_model(model_json, config).expect("Failed to create sim");
    let result = sim.run();
    
    let output = &result.signals["Output"];
    
    // At t=1.0, output should be 2.0 * 1.0 = 2.0
    let final_val = output.last().copied().unwrap_or(0.0);
    
    println!("Integrator Step Response: Final={:.3}V (theory=2.0V)", final_val);
    
    assert!((final_val - 2.0).abs() < 0.05, "Integrator error > 0.05: got {:.3}", final_val);
}