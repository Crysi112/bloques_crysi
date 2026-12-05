use bloques_crysi_core::{NativeSimulator, SimConfig};
use std::time::Instant;

fn main() {
    // Test 1: Boost converter with PWM (original benchmark)
    let model_json_boost = r#"{
        "blocks": [
            {"id": "vin", "block_type": "Constant", "name": "Vin", "params": {"value": 12.0}},
            {"id": "duty", "block_type": "Constant", "name": "Duty", "params": {"value": 0.5}},
            {"id": "boost", "block_type": "BoostConverter", "name": "Boost", "params": {"L": 0.0022, "C": 0.00022, "R": 20.0, "fsw": 2000.0}},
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

    // Test 2: Simple RC circuit (no PWM, no switching) - baseline
    let model_json_rc = r#"{
        "blocks": [
            {"id": "vin", "block_type": "Constant", "name": "Vin", "params": {"value": 12.0}},
            {"id": "r", "block_type": "Resistor", "name": "R", "params": {"R": 10.0}},
            {"id": "c", "block_type": "Capacitor", "name": "C", "params": {"C": 1e-4}},
            {"id": "scope", "block_type": "Scope", "name": "Vc", "params": {}}
        ],
        "connections": [
            {"from_block": "vin", "from_port": 0, "to_block": "r", "to_port": 0},
            {"from_block": "r", "from_port": 0, "to_block": "c", "to_port": 0},
            {"from_block": "c", "from_port": 0, "to_block": "scope", "to_port": 0}
        ]
    }"#;

    let config = SimConfig {
        dt: 1e-6,
        t_final: 2.0,
        method: 0, // Euler
        num_samples: Some(2001),
        record_scopes: true,
    };

    fn run_benchmark(name: &str, model_json: &str, config: &SimConfig, runs: usize) -> f64 {
        // Warm-up (includes construction)
        let mut simulator = NativeSimulator::from_gui_model(model_json, config.clone())
            .expect("Failed to create simulator");
        let _ = simulator.run();

        // Benchmark: measure ONLY simulation run, not construction
        let mut times = Vec::new();
        for _ in 0..runs {
            let mut simulator = NativeSimulator::from_gui_model(model_json, config.clone())
                .expect("Failed to create simulator");
            let start = Instant::now();
            let result = simulator.run();
            let elapsed = start.elapsed();
            times.push(elapsed);
            assert!(!result.time.is_empty(), "Time vector should not be empty");
        }

        let avg_ms: f64 = times.iter().map(|d| d.as_secs_f64() * 1000.0).sum::<f64>() / times.len() as f64;
        let min_ms = times.iter().map(|d| d.as_secs_f64() * 1000.0).fold(f64::INFINITY, f64::min);
        let max_ms = times.iter().map(|d| d.as_secs_f64() * 1000.0).fold(f64::NEG_INFINITY, f64::max);

        println!("{} Benchmark (2s @ 1µs dt, Euler):", name);
        println!("  Runs: {}", runs);
        println!("  Average: {:.2} ms", avg_ms);
        println!("  Min: {:.2} ms", min_ms);
        println!("  Max: {:.2} ms", max_ms);
        println!("  Target: < 150 ms");
        println!("  {}", if avg_ms < 150.0 { "✓ PASS" } else { "✗ FAIL" });
        println!();
        
        avg_ms
    }

    // Also benchmark pure run() without construction
    fn run_benchmark_pure(name: &str, model_json: &str, config: &SimConfig, runs: usize) -> f64 {
        let mut simulator = NativeSimulator::from_gui_model(model_json, config.clone())
            .expect("Failed to create simulator");
        let _ = simulator.run(); // warm-up

        // Single run timing (like the test)
        let start = Instant::now();
        let result = simulator.run();
        let single_elapsed = start.elapsed();
        println!("  Single run (after warm-up): {:.2} ms", single_elapsed.as_secs_f64() * 1000.0);

        let mut times = Vec::new();
        for _ in 0..runs {
            let mut simulator = NativeSimulator::from_gui_model(model_json, config.clone())
                .expect("Failed to create simulator");
            let start = Instant::now();
            let result = simulator.run();
            let elapsed = start.elapsed();
            times.push(elapsed);
            assert!(!result.time.is_empty(), "Time vector should not be empty");
        }

        let avg_ms: f64 = times.iter().map(|d| d.as_secs_f64() * 1000.0).sum::<f64>() / times.len() as f64;
        let min_ms = times.iter().map(|d| d.as_secs_f64() * 1000.0).fold(f64::INFINITY, f64::min);
        let max_ms = times.iter().map(|d| d.as_secs_f64() * 1000.0).fold(f64::NEG_INFINITY, f64::max);

        println!("{} Benchmark PURE run() (2s @ 1µs dt, Euler):", name);
        println!("  Runs: {}", runs);
        println!("  Average: {:.2} ms", avg_ms);
        println!("  Min: {:.2} ms", min_ms);
        println!("  Max: {:.2} ms", max_ms);
        println!("  Target: < 150 ms");
        println!("  {}", if avg_ms < 150.0 { "✓ PASS" } else { "✗ FAIL" });
        println!();
        
        avg_ms
    }

    let avg_boost = run_benchmark("Boost Converter (PWM)", model_json_boost, &config, 10);
    let avg_rc = run_benchmark("Simple RC Circuit", model_json_rc, &config, 10);
    
    println!("--- Pure run() only (no construction) ---");
    let avg_boost_pure = run_benchmark_pure("Boost Converter (PWM)", model_json_boost, &config, 10);
    let avg_rc_pure = run_benchmark_pure("Simple RC Circuit", model_json_rc, &config, 10);
    
    println!("Summary (with construction):");
    println!("  Boost (with PWM): {:.1} ms", avg_boost);
    println!("  RC (no switching): {:.1} ms", avg_rc);
    println!("  PWM overhead: {:.1} ms ({:.0}%)", avg_boost - avg_rc, (avg_boost - avg_rc) / avg_rc * 100.0);
    
    println!("\nSummary (pure run()):");
    println!("  Boost (with PWM): {:.1} ms", avg_boost_pure);
    println!("  RC (no switching): {:.1} ms", avg_rc_pure);
    println!("  PWM overhead: {:.1} ms ({:.0}%)", avg_boost_pure - avg_rc_pure, (avg_boost_pure - avg_rc_pure) / avg_rc_pure * 100.0);
}