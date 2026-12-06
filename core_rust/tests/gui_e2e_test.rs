//! GUI End-to-End Test
//!
//! Tests the exact JSON format that gui/src/main.rs sends to NativeSimulator

use bloques_crysi_core::{NativeSimulator, SimConfig};
use serde_json::json;
use uuid::Uuid;

fn make_block(block_type: &str, name: &str, params: serde_json::Value) -> serde_json::Value {
    let mut ports = vec![];
    // Add default ports based on block type (simplified - real GUI has full port defs)
    match block_type {
        "Constant" | "Step" | "Sine" | "Ramp" | "Pulse" 
        | "SignalGenerator" | "Chirp" | "RandomNumber" | "UniformRandom" 
        | "Clock" | "DigitalClock" | "CounterFreeRunning" | "CounterLimited" 
        | "RepeatingSequence" | "Ground" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "ThreePhaseSource" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Va", "port_type": "Power", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Vb", "port_type": "Power", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Vc", "port_type": "Power", "dir": "Output"}));
        }
        "Gain" | "Abs" | "MathFunction" | "Trigonometric" | "Rounding" | "Sqrt" | "MinMax" 
        | "Polynomial" | "Saturation" | "DeadZone" | "Backlash" | "Quantizer" 
        | "Relay" | "RateLimiter" | "Integrator" | "TransferFcn" | "StateSpace" 
        | "ZeroPole" | "Derivative" | "TransportDelay"
        | "UnitDelay" | "DiscreteTransferFcn" | "DiscreteFilter" | "DiscretePID" 
        | "Memory" | "ZeroOrderHold" | "PID" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "SecondOrderIntegrator" => {
            // 2 inputs (u1, u2), 2 outputs (y1=position, y2=velocity)
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u1", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u2", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y1", "port_type": "Signal", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y2", "port_type": "Signal", "dir": "Output"}));
        }
        "Sum" => {
            // Support up to 3 inputs for this test
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u1", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u2", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u3", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "Product" | "Divide" | "DotProduct" | "MatrixMultiply" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u1", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u2", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "Transpose" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u1", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "DCMachine" => {
            // MaqCC: 3 inputs (Va, Vf, Tm), 4 outputs (Ia, If, w, theta)
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Va", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Vf", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Tm", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Ia", "port_type": "Signal", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "If", "port_type": "Signal", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "w", "port_type": "Signal", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "theta", "port_type": "Signal", "dir": "Output"}));
        }
        "SyncMachine" | "InductionMachine" | "PMSM" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "A", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "B", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "C", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Tm", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "w", "port_type": "Signal", "dir": "Output"}));
        }
        "BuckConverter" | "BoostConverter" | "BuckBoostConverter" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Vin", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "D", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Vout", "port_type": "Power", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Iin", "port_type": "Power", "dir": "Output"}));
        }
        "ThreePhaseRectifier" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "A", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "B", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "C", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "DC+", "port_type": "Power", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "DC-", "port_type": "Power", "dir": "Output"}));
        }
        "ThreePhaseInverter" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "m", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "A", "port_type": "Power", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "B", "port_type": "Power", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "C", "port_type": "Power", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Ab", "port_type": "Power", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Bb", "port_type": "Power", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "Cb", "port_type": "Power", "dir": "Output"}));
        }
        "SinglePhaseInverter" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "m", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "AC", "port_type": "Power", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "GND", "port_type": "Power", "dir": "Output"}));
        }
        "Transformer" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "P1", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "P2", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "S1", "port_type": "Power", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "S2", "port_type": "Power", "dir": "Output"}));
        }
        "Resistor" | "Inductor" | "Capacitor" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "+", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "-", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "I", "port_type": "Signal", "dir": "Output"}));
        }
        "Scope" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u1", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u2", "port_type": "Signal", "dir": "Input"}));
        }
        "Display" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u", "port_type": "Signal", "dir": "Input"}));
        }
        "Mux" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u1", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u2", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "Demux" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y1", "port_type": "Signal", "dir": "Output"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y2", "port_type": "Signal", "dir": "Output"}));
        }
        "Switch" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u1", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u2", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "ctrl", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "MultiportSwitch" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u1", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u2", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u3", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "ctrl", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "Merge" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u1", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u2", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "Selector" | "BusSelector" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "BusCreator" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u1", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u2", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "PowerMeter" => {
            // 6 inputs, 4 outputs
            for i in 0..6 {
                ports.push(json!({"id": Uuid::new_v4().to_string(), "name": format!("u{}", i+1), "port_type": "Signal", "dir": "Input"}));
            }
            for i in 0..4 {
                ports.push(json!({"id": Uuid::new_v4().to_string(), "name": format!("y{}", i+1), "port_type": "Signal", "dir": "Output"}));
            }
        }
        "VoltageMeasurement" | "CurrentMeasurement" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "+", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "-", "port_type": "Power", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "OvercurrentRelay" | "DifferentialRelay" | "DistanceRelay" | "CircuitBreaker" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "BatteryECM" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "I", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "V", "port_type": "Signal", "dir": "Output"}));
        }
        "SolarPanel" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "G", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "T", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "I", "port_type": "Signal", "dir": "Output"}));
        }
        "LogicalOperator" | "RelationalOperator" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u1", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u2", "port_type": "Signal", "dir": "Input"}));
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "y", "port_type": "Signal", "dir": "Output"}));
        }
        "Outport" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u", "port_type": "Signal", "dir": "Input"}));
        }
        "Terminator" => {
            ports.push(json!({"id": Uuid::new_v4().to_string(), "name": "u", "port_type": "Signal", "dir": "Input"}));
        }
        _ => {}
    }
    
    json!({
        "id": Uuid::new_v4().to_string(),
        "block_type": block_type,
        "name": name,
        "pos": [0.0, 0.0],
        "params": params,
        "ports": ports
    })
}

fn make_conn(from_block: &str, from_port: &str, to_block: &str, to_port: &str) -> serde_json::Value {
    json!({
        "id": Uuid::new_v4().to_string(),
        "from_block": from_block,
        "from_port": from_port,
        "to_block": to_block,
        "to_port": to_port,
        "waypoints": [],
        "label": null
    })
}

#[test]
fn test_gui_boost_converter_e2e() {
    // Replicates gui/src/main.rs ModelGui::example() exactly
    let vin = make_block("Constant", "Vin", json!({"value": 12.0}));
    let duty = make_block("Constant", "Duty", json!({"value": 0.5}));
    let boost = make_block("BoostConverter", "Boost", json!({"L": 0.0022, "C": 0.00022, "R": 20.0, "fsw": 2000.0}));
    let scope_v = make_block("Scope", "Vout", json!({}));
    let scope_i = make_block("Scope", "Iin", json!({}));
    
    // Extract port UUIDs for connections
    let vin_id = vin["id"].as_str().unwrap();
    let vin_y_port = vin["ports"][0]["id"].as_str().unwrap();
    let duty_id = duty["id"].as_str().unwrap();
    let duty_y_port = duty["ports"][0]["id"].as_str().unwrap();
    let boost_id = boost["id"].as_str().unwrap();
    let boost_vin_port = boost["ports"][0]["id"].as_str().unwrap(); // Vin
    let boost_d_port = boost["ports"][1]["id"].as_str().unwrap();   // D
    let boost_vout_port = boost["ports"][2]["id"].as_str().unwrap(); // Vout
    let boost_iin_port = boost["ports"][3]["id"].as_str().unwrap();  // Iin
    let scope_v_id = scope_v["id"].as_str().unwrap();
    let scope_v_u1_port = scope_v["ports"][0]["id"].as_str().unwrap();
    let scope_i_id = scope_i["id"].as_str().unwrap();
    let scope_i_u1_port = scope_i["ports"][0]["id"].as_str().unwrap();
    
    let model_json = json!({
        "version": 4,
        "dt": 1e-4,
        "method": 0,
        "t_final": 2.0,
        "num_samples": 20001,
        "blocks": [vin, duty, boost, scope_v, scope_i],
        "connections": [
            make_conn(vin_id, vin_y_port, boost_id, boost_vin_port),
            make_conn(duty_id, duty_y_port, boost_id, boost_d_port),
            make_conn(boost_id, boost_vout_port, scope_v_id, scope_v_u1_port),
            make_conn(boost_id, boost_iin_port, scope_i_id, scope_i_u1_port),
        ]
    }).to_string();
    
    println!("Testing Boost converter with GUI JSON format...");
    let config = SimConfig {
        dt: 1e-4,
        t_final: 2.0,
        method: 0,
        num_samples: Some(2001),
        record_scopes: true,
    };
    
    let mut simulator = NativeSimulator::from_gui_model(&model_json, config)
        .expect("Failed to create simulator from Boost converter model");
    
    let result = simulator.run();
    
    // Verify we got results
    assert!(!result.time.is_empty(), "Time vector should not be empty");
    assert!(result.signals.contains_key("Vout"), "Should have Vout signal");
    assert!(result.signals.contains_key("Iin"), "Should have Iin signal");
    assert_eq!(result.time.len(), result.signals["Vout"].len(), "Time and signal lengths should match");
    
    // Numerical verification: Vout should approach Vin/(1-D) = 12/(1-0.5) = 24V
    let vout = &result.signals["Vout"];
    let vout_max = vout.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    let vout_final = vout.last().copied().unwrap_or(0.0);
    println!("  Vout max: {:.3}V, final: {:.3}V (expected ~24V)", vout_max, vout_final);
    assert!(vout_max > 1.0, "Vout should have non-zero values, max={}", vout_max);
    assert!((vout_final - 24.0).abs() < 5.0, "Vout final ≈ 24V (Vin/(1-D)), got {}", vout_final);
    
    // Iin should be non-zero
    let iin = &result.signals["Iin"];
    let iin_max = iin.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    println!("  Iin max: {:.3}A", iin_max);
    assert!(iin_max > 0.1, "Iin should be non-zero, max={}", iin_max);
    
    // CRITICAL: Vout should NOT equal Iin (different physical quantities!)
    assert!((vout_final - iin.last().copied().unwrap_or(0.0)).abs() > 1.0, 
            "Vout and Iin are different physical quantities - they must not converge to same value (0.5 fallback)");
}

#[test]
fn test_gui_buck_converter_e2e() {
    let vin = make_block("Constant", "Vin", json!({"value": 24.0}));
    let duty = make_block("Constant", "Duty", json!({"value": 0.5}));
    let buck = make_block("BuckConverter", "Buck", json!({"L": 0.0022, "C": 0.00022, "R": 10.0, "fsw": 20000.0}));
    let scope_v = make_block("Scope", "Vout", json!({}));
    let scope_i = make_block("Scope", "Iout", json!({}));
    
    let vin_id = vin["id"].as_str().unwrap();
    let vin_y_port = vin["ports"][0]["id"].as_str().unwrap();
    let duty_id = duty["id"].as_str().unwrap();
    let duty_y_port = duty["ports"][0]["id"].as_str().unwrap();
    let buck_id = buck["id"].as_str().unwrap();
    let buck_vin_port = buck["ports"][0]["id"].as_str().unwrap();
    let buck_d_port = buck["ports"][1]["id"].as_str().unwrap();
    let buck_vout_port = buck["ports"][2]["id"].as_str().unwrap();
    let buck_iout_port = buck["ports"][3]["id"].as_str().unwrap();
    let scope_v_id = scope_v["id"].as_str().unwrap();
    let scope_v_u1_port = scope_v["ports"][0]["id"].as_str().unwrap();
    let scope_i_id = scope_i["id"].as_str().unwrap();
    let scope_i_u1_port = scope_i["ports"][0]["id"].as_str().unwrap();
    
    let model_json = json!({
        "version": 4,
        "dt": 1e-4,
        "method": 0,
        "t_final": 0.1,
        "num_samples": 10001,
        "blocks": [vin, duty, buck, scope_v, scope_i],
        "connections": [
            make_conn(vin_id, vin_y_port, buck_id, buck_vin_port),
            make_conn(duty_id, duty_y_port, buck_id, buck_d_port),
            make_conn(buck_id, buck_vout_port, scope_v_id, scope_v_u1_port),
            make_conn(buck_id, buck_iout_port, scope_i_id, scope_i_u1_port),
        ]
    }).to_string();
    
    let config = SimConfig { dt: 1e-6, t_final: 0.1, method: 0, num_samples: Some(10001), record_scopes: true };
    let mut simulator = NativeSimulator::from_gui_model(&model_json, config).unwrap();
    let result = simulator.run();
    
    let vout = &result.signals["Vout"];
    let iout = &result.signals["Iout"];
    let start = vout.len() * 9 / 10;
    let vout_avg = vout[start..].iter().sum::<f64>() / (vout.len() - start) as f64;
    let start_i = iout.len() * 9 / 10;
    let iout_avg = iout[start_i..].iter().sum::<f64>() / (iout.len() - start_i) as f64;
    
    println!("Buck: Vout={:.3}V (theory=12V), Iout={:.3}A (theory=1.2A)", vout_avg, iout_avg);
    assert!((vout_avg - 12.0).abs() < 1.0, "Buck Vout error > 1V: got {:.3}", vout_avg);
    assert!((iout_avg - 1.2).abs() < 0.3, "Buck Iout error > 0.3A: got {:.3}", iout_avg);
}

#[test]
fn test_gui_buckboost_converter_e2e() {
    let vin = make_block("Constant", "Vin", json!({"value": 12.0}));
    let duty = make_block("Constant", "Duty", json!({"value": 0.4}));
    let bb = make_block("BuckBoostConverter", "BuckBoost", json!({"L": 0.0022, "C": 0.00022, "R": 20.0, "fsw": 20000.0}));
    let scope_v = make_block("Scope", "Vout", json!({}));
    
    let vin_id = vin["id"].as_str().unwrap();
    let vin_y_port = vin["ports"][0]["id"].as_str().unwrap();
    let duty_id = duty["id"].as_str().unwrap();
    let duty_y_port = duty["ports"][0]["id"].as_str().unwrap();
    let bb_id = bb["id"].as_str().unwrap();
    let bb_vin_port = bb["ports"][0]["id"].as_str().unwrap();
    let bb_d_port = bb["ports"][1]["id"].as_str().unwrap();
    let bb_vout_port = bb["ports"][2]["id"].as_str().unwrap();
    let scope_v_id = scope_v["id"].as_str().unwrap();
    let scope_v_u1_port = scope_v["ports"][0]["id"].as_str().unwrap();
    
    let model_json = json!({
        "version": 4, "dt": 1e-6, "method": 0, "t_final": 0.1, "num_samples": 10001,
        "blocks": [vin, duty, bb, scope_v],
        "connections": [
            make_conn(vin_id, vin_y_port, bb_id, bb_vin_port),
            make_conn(duty_id, duty_y_port, bb_id, bb_d_port),
            make_conn(bb_id, bb_vout_port, scope_v_id, scope_v_u1_port),
        ]
    }).to_string();
    
    let config = SimConfig { dt: 1e-6, t_final: 0.1, method: 0, num_samples: Some(10001), record_scopes: true };
    let mut simulator = NativeSimulator::from_gui_model(&model_json, config).unwrap();
    let result = simulator.run();
    
    let vout = &result.signals["Vout"];
    let start = vout.len() * 9 / 10;
    let vout_avg = vout[start..].iter().sum::<f64>() / (vout.len() - start) as f64;
    let vout_theoretical: f64 = -0.4 / (1.0 - 0.4) * 12.0; // -8V (inverting)
    
    println!("Buck-Boost: Vout={:.3}V (theory={:.3}V)", vout_avg, vout_theoretical);
    assert!((vout_avg.abs() - vout_theoretical.abs()).abs() < 2.0, "Vout magnitude error > 2V: got {:.3}", vout_avg);
}

#[test]
fn test_gui_three_phase_rectifier_e2e() {
    // Test with physics_suite's exact JSON format (legacy) to compare
    let legacy_json = r#"{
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
    let mut simulator = NativeSimulator::from_gui_model(legacy_json, config).unwrap();
    let result = simulator.run();
    
    let vdc = &result.signals["Vdc"];
    let start = vdc.len() * 8 / 10;
    let vdc_avg = vdc[start..].iter().sum::<f64>() / (vdc.len() - start) as f64;
    let vdc_theoretical = 1.654 * 325.0;
    
    println!("3-Phase Rectifier (legacy JSON): Vdc={:.1}V (theory={:.1}V)", vdc_avg, vdc_theoretical);
    assert!((vdc_avg - vdc_theoretical).abs() < 80.0, "Vdc error > 80V: got {:.1}", vdc_avg);
}

#[test]
fn test_gui_rlc_second_order_e2e() {
    // Test RLC circuit using SecondOrderIntegrator with feedback (equivalent to physics_suite)
    // Series RLC: L=1mH, C=1uF, R=10 -> w0=31623 rad/s, zeta=R/(2*sqrt(L/C))=0.158 (underdamped)
    // Step response should settle to 10V with overshoot
    // RLC: L=1mH, C=1uF, R=10 -> w0=31623, zeta=0.158
// v'' + (R/L)v' + (1/LC)v = (1/LC)*v_in
// v'' + 10000*v' + 1e9*v = 1e9*10 = 1e10
    let step = make_block("Step", "Step", json!({"value": 1e10, "step_time": 0.0, "initial_time": 0.0}));
    let soi = make_block("SecondOrderIntegrator", "SOI", json!({}));
    let gain_v = make_block("Gain", "GainV", json!({"gain": -10000.0}));  // -R/L
    let gain_x = make_block("Gain", "GainX", json!({"gain": -1e9}));     // -1/LC
    let sum = make_block("Sum", "Sum", json!({"num_inputs": 3, "signs": [1.0, 1.0, 1.0]}));
    let scope_vc = make_block("Scope", "Vc", json!({}));
    let scope_il = make_block("Scope", "Il", json!({}));
    
    let step_id = step["id"].as_str().unwrap();
    let step_y_port = step["ports"][0]["id"].as_str().unwrap();
    let soi_id = soi["id"].as_str().unwrap();
    let soi_u1_port = soi["ports"][0]["id"].as_str().unwrap();
    let soi_u2_port = soi["ports"][1]["id"].as_str().unwrap();
    let soi_y1_port = soi["ports"][2]["id"].as_str().unwrap(); // position
    let soi_y2_port = soi["ports"][3]["id"].as_str().unwrap(); // velocity
    let gain_v_id = gain_v["id"].as_str().unwrap();
    let gain_v_u = gain_v["ports"][0]["id"].as_str().unwrap();
    let gain_v_y = gain_v["ports"][1]["id"].as_str().unwrap();
    let gain_x_id = gain_x["id"].as_str().unwrap();
    let gain_x_u = gain_x["ports"][0]["id"].as_str().unwrap();
    let gain_x_y = gain_x["ports"][1]["id"].as_str().unwrap();
    let sum_id = sum["id"].as_str().unwrap();
    let sum_u1 = sum["ports"][0]["id"].as_str().unwrap();
    let sum_u2 = sum["ports"][1]["id"].as_str().unwrap();
    let sum_u3 = sum["ports"][2]["id"].as_str().unwrap();
    let sum_y = sum["ports"][3]["id"].as_str().unwrap();
    let scope_vc_id = scope_vc["id"].as_str().unwrap();
    let scope_vc_u1 = scope_vc["ports"][0]["id"].as_str().unwrap();
    let scope_il_id = scope_il["id"].as_str().unwrap();
    let scope_il_u1 = scope_il["ports"][0]["id"].as_str().unwrap();
    
    let model_json = json!({
        "version": 4, "dt": 1e-7, "method": 0, "t_final": 0.001, "num_samples": 10001,
        "blocks": [step, soi, gain_v, gain_x, sum, scope_vc, scope_il],
        "connections": [
            make_conn(step_id, step_y_port, sum_id, sum_u1),
            make_conn(soi_id, soi_y2_port, gain_v_id, gain_v_u),  // velocity -> gain_v
            make_conn(gain_v_id, gain_v_y, sum_id, sum_u2),
            make_conn(soi_id, soi_y1_port, gain_x_id, gain_x_u),  // position -> gain_x
            make_conn(gain_x_id, gain_x_y, sum_id, sum_u3),
            make_conn(sum_id, sum_y, soi_id, soi_u1_port),  // acceleration input
            make_conn(soi_id, soi_y1_port, scope_vc_id, scope_vc_u1),  // position = voltage
            make_conn(soi_id, soi_y2_port, scope_il_id, scope_il_u1),  // velocity = current
        ]
    }).to_string();
    
    let config = SimConfig { dt: 1e-7, t_final: 0.001, method: 0, num_samples: Some(10001), record_scopes: true };
    let mut simulator = NativeSimulator::from_gui_model(&model_json, config).unwrap();
    let result = simulator.run();
    
    let vc = &result.signals["Vc"];
    let final_vc = vc.last().copied().unwrap_or(0.0);
    println!("RLC Series (2nd Order): Final Vc={:.3}V (theory=10V)", final_vc);
    assert!((final_vc - 10.0).abs() < 1.0, "Final Vc should reach 10V, got {:.3}", final_vc);
    
    // Check oscillation (underdamped)
    let max_vc = vc.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    assert!(max_vc > 10.0, "Should overshoot (underdamped RLC): max={:.3}", max_vc);
}

#[test]
fn test_gui_dc_machine_e2e() {
    let va = make_block("Constant", "Va", json!({"value": 100.0}));
    let vf = make_block("Constant", "Vf", json!({"value": 100.0}));
    let tl = make_block("Constant", "TL", json!({"value": 0.0}));
    let motor = make_block("DCMachine", "DCMotor", json!({"Ra": 0.5, "La": 0.01, "Lf": 0.1, "K": 1.0, "J": 0.1, "B": 0.01}));
    let scope_w = make_block("Scope", "Speed", json!({}));
    let scope_ia = make_block("Scope", "Current", json!({}));
    
    let va_id = va["id"].as_str().unwrap(); let va_y = va["ports"][0]["id"].as_str().unwrap();
    let vf_id = vf["id"].as_str().unwrap(); let vf_y = vf["ports"][0]["id"].as_str().unwrap();
    let tl_id = tl["id"].as_str().unwrap(); let tl_y = tl["ports"][0]["id"].as_str().unwrap();
    let motor_id = motor["id"].as_str().unwrap();
    let motor_va = motor["ports"][0]["id"].as_str().unwrap(); // Va
    let motor_vf = motor["ports"][1]["id"].as_str().unwrap(); // Vf
    let motor_tm = motor["ports"][2]["id"].as_str().unwrap(); // Tm
    let motor_ia = motor["ports"][3]["id"].as_str().unwrap(); // Ia
    let motor_if = motor["ports"][4]["id"].as_str().unwrap(); // If
    let motor_w = motor["ports"][5]["id"].as_str().unwrap();  // w
    let motor_theta = motor["ports"][6]["id"].as_str().unwrap(); // theta
    let scope_w_id = scope_w["id"].as_str().unwrap(); let scope_w_u1 = scope_w["ports"][0]["id"].as_str().unwrap();
    let scope_ia_id = scope_ia["id"].as_str().unwrap(); let scope_ia_u1 = scope_ia["ports"][0]["id"].as_str().unwrap();
    
    let model_json = json!({
        "version": 4, "dt": 1e-5, "method": 0, "t_final": 2.0, "num_samples": 20001,
        "blocks": [va, vf, tl, motor, scope_w, scope_ia],
        "connections": [
            make_conn(va_id, va_y, motor_id, motor_va),
            make_conn(vf_id, vf_y, motor_id, motor_vf),
            make_conn(tl_id, tl_y, motor_id, motor_tm),
            make_conn(motor_id, motor_w, scope_w_id, scope_w_u1),
            make_conn(motor_id, motor_ia, scope_ia_id, scope_ia_u1),
        ]
    }).to_string();
    
    let config = SimConfig { dt: 1e-5, t_final: 2.0, method: 0, num_samples: Some(20001), record_scopes: true };
    let mut simulator = NativeSimulator::from_gui_model(&model_json, config).unwrap();
    let result = simulator.run();
    
    let speed = &result.signals["Speed"];
    let current = &result.signals["Current"];
    let start_s = speed.len() * 9 / 10;
    let speed_avg = speed[start_s..].iter().sum::<f64>() / (speed.len() - start_s) as f64;
    let start_c = current.len() * 9 / 10;
    let current_avg = current[start_c..].iter().sum::<f64>() / (current.len() - start_c) as f64;
    
    println!("DC Machine: Speed={:.1} rad/s (theory=100), Ia={:.3}A", speed_avg, current_avg);
    assert!((speed_avg - 100.0).abs() < 10.0, "Speed error > 10: got {:.1}", speed_avg);
    assert!(current_avg < 5.0, "No-load current should be small: {:.3}A", current_avg);
}

#[test]
fn test_gui_pid_closed_loop_e2e() {
    let ref_block = make_block("Constant", "Ref", json!({"value": 5.0}));
    let sum = make_block("Sum", "Error", json!({"num_inputs": 2, "signs": [1.0, -1.0]}));
    let pid = make_block("PID", "PID", json!({"kp": 1.0, "ki": 1.0, "kd": 0.0, "tf": 0.01}));
    let plant = make_block("Integrator", "Plant", json!({}));
    let scope = make_block("Scope", "Output", json!({}));
    
    let ref_id = ref_block["id"].as_str().unwrap(); let ref_y = ref_block["ports"][0]["id"].as_str().unwrap();
    let sum_id = sum["id"].as_str().unwrap();
    let sum_u1 = sum["ports"][0]["id"].as_str().unwrap(); // u1
    let sum_u2 = sum["ports"][1]["id"].as_str().unwrap(); // u2
    let _sum_u3 = sum["ports"][2]["id"].as_str().unwrap(); // u3 (unused)
    let sum_y = sum["ports"][3]["id"].as_str().unwrap();  // y
    let pid_id = pid["id"].as_str().unwrap();
    let pid_u = pid["ports"][0]["id"].as_str().unwrap();
    let pid_y = pid["ports"][1]["id"].as_str().unwrap();
    let plant_id = plant["id"].as_str().unwrap();
    let plant_u = plant["ports"][0]["id"].as_str().unwrap();
    let plant_y = plant["ports"][1]["id"].as_str().unwrap();
    let scope_id = scope["id"].as_str().unwrap();
    let scope_u1 = scope["ports"][0]["id"].as_str().unwrap();
    
    let model_json = json!({
        "version": 4, "dt": 1e-5, "method": 0, "t_final": 10.0, "num_samples": 10001,
        "blocks": [ref_block, sum, pid, plant, scope],
        "connections": [
            make_conn(ref_id, ref_y, sum_id, sum_u1),
            make_conn(plant_id, plant_y, sum_id, sum_u2),
            make_conn(sum_id, sum_y, pid_id, pid_u),
            make_conn(pid_id, pid_y, plant_id, plant_u),
            make_conn(plant_id, plant_y, scope_id, scope_u1),
        ]
    }).to_string();
    
    let config = SimConfig { dt: 1e-5, t_final: 10.0, method: 0, num_samples: Some(10001), record_scopes: true };
    let mut simulator = NativeSimulator::from_gui_model(&model_json, config).unwrap();
    let result = simulator.run();
    
    let output = &result.signals["Output"];
    let start = output.len() * 9 / 10;
    let output_avg = output[start..].iter().sum::<f64>() / (output.len() - start) as f64;
    
    println!("PID Closed Loop: Output={:.3}V (ref=5.0V)", output_avg);
    assert!((output_avg - 5.0).abs() < 0.2, "PID steady-state error > 0.2: got {:.3}", output_avg);
}