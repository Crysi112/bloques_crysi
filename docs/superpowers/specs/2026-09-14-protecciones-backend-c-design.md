# Design Doc: Protecciones Backend C (6 ops)

**Fecha:** 2026-09-14  
**Estado:** Aprobado para implementación (Fase 2)  
**Autor:** Auditor técnico senior  
**Decisiones usuario:** Enfoque B, 79/25 en Python, 49+24 a C, TDD obligatorio

---

## 1. Resumen Ejecutivo

Implementar backend C para 6 relés de protección escalares (46, 27, 59, 81, 24, 49) que hoy solo existen en Python. Las otras 6 ops (87, 21, 67, 79, 25, 63) quedan offline/documentadas en Python.

**Objetivo:** 50% cobertura backend C en protecciones, riesgo bajo, 4-6 semanas.

---

## 2. Alcance

### En alcance (6 ops → C)
| Op | Relé | Tipo | Complejidad | Tests TDD |
|---|---|---|---|---|
| OP_RELE_46 | 46 (secuencia neg.) | Fasor I2 → escalar | Media | 3 tests |
| OP_RELE_27 | 27 (subtensión) | Escalar V | Baja | 2 tests |
| OP_RELE_59 | 59 (sobretensión) | Escalar V | Baja | 2 tests |
| OP_RELE_81 | 81 (frecuencia) | Escalar f | Baja | 2 tests |
| OP_RELE_24 | 24 (V/f) | Ratio V/f | Media | 2 tests |
| OP_RELE_49 | 49 (térmica) | Réplica térmica 1er orden | Media | 3 tests |

### Fuera de alcance (Python/offline)
| Op | Relé | Estado |
|---|---|---|
| OP_RELE_87 | 87T | OFFLINE documentado |
| OP_RELE_21 | 21 | OFFLINE documentado |
| OP_RELE_67 | 67 | OFFLINE documentado + test #15 |
| OP_RELE_79 | 79 | Python (máquina estados) |
| OP_RELE_25 | 25 | Python (fasores V/f/θ) |
| OP_RELE_63 | 63 | Binario simple |
| OP_RELE_62 | 62 | Timer simple |
| OP_RELE_63 | 63 | Binario |
| OP_RELE_46 | 46 | **EN ESTE ALCANCE** |

---

## 3. Arquitectura

### 3.1 Flujo de datos
```
Python (protecciones.py) → Model.run() → C backend (block_core.c)
                    ↑
            codegen.py genera C embebible
```

### 3.2 Puntos de integración
| Archivo | Qué tocar |
|---|---|
| `src/bloques_crysi/core/block_core.h` | +6 opcodes en enum + en ES_DINAMICO |
| `src/bloques_crysi/core/block_core.c` | 6 funciones `update_*` + registro en `setup_block` |
| `src/bloques_crysi/opcodes.py` | OpCodes ya existen (78-91) |
| `src/bloques_crysi/codegen.py` | `_gen_dinamico` + 6 casos |
| `src/bloques_crysi/protecciones.py` | `paso()` ya existe → mapear a C |
| `tests/test_protecciones.py` | +6 tests TDD |

### 3.3 Estructura de estado por relé
| Relé | n_state | Estado |
|---|---|---|
| 46 | 1 | acum_I2 (integrador I²) |
| 27 | 1 | timer |
| 59 | 1 | timer |
| 81 | 1 | timer |
| 24 | 1 | timer |
| 49 | 2 | theta (térmico), timer_alarma |

---

## 4. Especificación por Relé

### 4.1 Rele46 (OP_RELE_46) — Secuencia Negativa 46
**Python:** `paso(i2_medida, dt)` → I2 acumulado vs pickup  
**C:** `update_rele46`  
```c
// state[0] = acum_I2
double i2 = fabs(sig[in_idx[0]]);
double pickup = (i2 >= param[0]) ? 1.0 : 0.0;
double acum = state[0] + (pickup ? dt : -dt/5.0); // reset con inercia
acum = fmax(0.0, acum);
state[0] = acum;
sig[out_idx[0]] = (acum >= 1.0) ? 1.0 : 0.0;
```

### 4.2 Rele27/59 (OP_RELE_27/59) — Voltaje
**Python:** `paso(v_medida, dt)` → timer vs pickup  
**C:** `update_rele27` / `update_rele59` (casi idénticos)
```c
double v = fabs(sig[in_idx[0]]);
double pickup = (op==OP_RELE_27) ? (v <= param[0]) : (v >= param[0]);
double timer = state[0];
if (pickup) timer += dt; else timer = 0.0;
double trip = (timer >= param[1]) ? 1.0 : 0.0;
state[0] = timer;
sig[out_idx[0]] = trip;
sig[out_idx[1]] = pickup;
```

### 4.3 Rele81 (OP_RELE_81) — Frecuencia
Igual a 27/59 pero con frecuencia.

### 4.4 Rele24 (OP_RELE_24) — V/f
```c
double v = fabs(sig[in_idx[0]]);
double f = fabs(sig[in_idx[1]]);
double ratio = (f > 1e-3) ? v/f : 0.0;
double pickup = (ratio >= param[0]) ? 1.0 : 0.0;
// timer igual a 27/59
```

### 4.4 Rele49 (OP_RELE_49) — Térmica
**Python:** `tau`, `theta_alarm`, `theta_trip`  
**C:** 2 estados
```c
double i = fabs(sig[in_idx[0]]);
double i_nom = param[0];
double tau = param[1];
double theta_alarm = param[2];
double theta_trip = param[3];

// d(theta)/dt = (i/i_nom)^2 - theta
double theta = state[0] + dt * ((i/i_nom)*(i/i_nom) - state[0]);
double alarm = (theta >= theta_alarm) ? 1.0 : 0.0;
double trip = (theta >= theta_trip) ? 1.0 : 0.0;
state[0] = theta;
sig[out_idx[0]] = trip;
sig[out_idx[1]] = alarm;
```

---

## 4. Tests TDD (obligatorios por op)

### Template por relé
```python
def test_rele46_trip():
    from bloques_crysi import crear_proteccion, Modelo, FuenteConstante
    import numpy as np
    
    modelo = Modelo(dt=1e-3)
    with modelo:
        src = modelo.add(FuenteConstante("i2", 15.0))  # 1.5× pickup 10A
        r46 = modelo.add(crear_proteccion("46", "46_Test", I2_pickup=10.0, t_retardo=1.0))
        modelo.conectar(src.salida, r46.entrada)
        modelo.scope("T46", r46.salida[0])
    
    res = modelo.run(t_fin=2.0)
    trip = res["T46"][:, 0]
    t_trip = res.t[np.argmax(trip > 0.5)]
    # Verificar t ≈ 1.0 s
    assert abs(t_trip - 1.0) < 0.02
```

---

## 5. Plan de Implementación (4-6 sem)

| Semana | Entregable |
|---|---|
| 1 | `block_core.h` + `opcodes.py` + 2 ops (27, 59) + tests |
| 2 | 2 ops (81, 24) + tests |
| 3 | 2 ops (46, 49) + tests |
| 4 | Integración completa + suite completa |
| 5 | Buffer / bugfix / codegen + docs |

---

## 6. Criterios de Aceptación
- [ ] 314/316 tests pasan (2 preexistentes OpenDSS)
- [ ] 12 nuevos tests (2 por op) pasan
- [ ] `codegen.py` genera C para 6 ops sin AVISOS
- [ ] HTML TCC regenerado idéntico
- [ ] Diff ≤ 200 líneas en `block_core.c` por op

---

## 7. Preguntas finales (resueltas)
1. ✅ Enfoque B (6 ops a C)
2. ✅ 79/25 en Python
3. ✅ Ambas 49 y 24 a C
4. ✅ TDD obligatorio

---

**Firmado:** _________________ **Fecha:** _________________
<tool_call>
<function=bash>
<parameter=command>
git add docs/superpowers/specs/2026-09-14-protecciones-backend-c-design.md; git commit -m "Design doc: protecciones backend C (6 ops, Enfoque B)"; git push origin main