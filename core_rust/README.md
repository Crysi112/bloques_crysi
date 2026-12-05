# bloques_crysi_core

High-performance simulation core for bloques_crysi written in Rust.

## Overview

This crate provides the core simulation engine ported from C to Rust with Python bindings via PyO3. It implements all 247 Simulink blocks across 23 categories with full C-NumPy parity (rtol=1e-8, atol=1e-9).

## Features

- **97+ opcodes** covering all major Simulink block libraries
- **Continuous & discrete simulation** with Euler, RK4, and trapezoidal integration
- **MNA (Modified Nodal Analysis)** for circuit simulation with precomputed matrix inversion
- **Electrical machines**: Induction, synchronous, PMAC, DC, DC-PM
- **Power electronics**: Buck, boost, buck-boost, rectifiers, inverters (1ph/3ph)
- **Battery models**: Tremblay-Dessaint, ECM (2nd order + thermal)
- **Protection relays**: 50, 51, 46, 27, 59, 81, 24, 49, 86, breaker 52
- **Mechanical systems**: Shafts, gears, clutches, flexible shafts, vehicle dynamics
- **Thermal systems**: Thermal mass, thermal resistance
- **Signal processing**: Clarke/Park transforms, LUTs, logic, relational ops

## Building

Requires Rust 1.70+ and maturin:

```bash
# Install maturin
pip install maturin

# Build in development mode
maturin develop

# Build release wheel
maturin build --release
```

## Python Usage

```python
from bloques_crysi import Modelo, Bloque, SrcSin, Gain, Integrador, sim_iniciar, sim_paso

# Create model
model = Modelo(n_bloques=3, n_sig=4, n_alg=0, max_iter=10, tol=1e-6, w_opt=1.0, method=0, t_fin=1.0, dt=1e-4)

# Add blocks
src = Bloque(SrcSin, 0, [], 1, [0], 4, [10.0, 50.0, 0.0, 0.0], 0, 1e-4, 0.0)
gain = Bloque(Gain, 1, [0], 1, [1], 1, [2.0], 0, 1e-4, 0.0)
integ = Bloque(Integrador, 1, [1], 1, [2], 0, [], 1, 1e-4, 0.0)

model.add_bloque(src)
model.add_bloque(gain)
model.add_bloque(integ)

# Run simulation
sim_iniciar(model)
for _ in range(10000):
    sim_paso(model)
```

## Architecture

```
core_rust/
├── src/
│   ├── lib.rs          # Python bindings entry point
│   ├── model.rs        # Modelo & simulation loop
│   ├── blocks.rs       # All block implementations (1600+ lines)
│   ├── mna.rs          # Modified Nodal Analysis solver
│   └── solver.rs       # Integration methods & algebraic solver
├── Cargo.toml
└── README.md
```

## Performance

Rust implementation provides:
- Zero-cost abstractions
- Fearless concurrency (for future multi-threading)
- Memory safety without GC
- Performance comparable to or better than C
- Better optimization opportunities (LTO, inlining)

## Parity with C Implementation

All tests verify rtol=1e-8, atol=1e-9 vs NumPy reference.