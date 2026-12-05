# Design Doc: Protecciones Backend C — 12 Ops (Enfoque B)

**Fecha:** 2026-09-13  
**Autor:** Auditor técnico senior  
**Estado:** Aprobado para implementación (Enfoque B)  
**Gate:** User review → writing-plans → worktree → TDD

---

## 1. Contexto y Decisiones Aprobadas

| Decisión | Valor |
|---|---|
| **Enfoque** | B: Solo sobrecorrientes/voltaje/frecuencia/térmico en C (6 ops) |
| **Ops a C** | OP_RELE_46, OP_RELE_27, OP_RELE_59, OP_RELE_81, OP_RELE_24, OP_RELE_49 (6 ops) |
| **Ops offline (documentadas)** | OP_RELE_87, OP_RELE_21, OP_RELE_67 |
| **Ops a C (estado complejo)** | OP_RELE_79, OP_RELE_25 |
| **Tests TDD** | Obligatorios por op (rojo → C → verde) |
| **Codegen** | Error si opcode sin `_gen` (ya implementado fase 1) |
| **Verificación final** | Suite 314/316 + HTML TCC regenerado |

---

## 2. Ops a Implementar en C (6 ops)

| Op | Relé | Tipo | Estado | Complejidad |
|---|---|---|---|---|
| OP_RELE_46 | 46 (secuencia neg.) | Escalar simple (|I2| > pickup) | ✓ Pendiente | Baja |
| OP_RELE_27 | 27 (subtensión) | Escalar simple (|V| < pickup) | ✓ Pendiente | Baja |
| OP_RELE_59 | 59 (sobretensión) | Escalar simple (|V| > pickup) | ✓ Pendiente | Baja |
| OP_RELE_81 | 81U/81O (frecuencia) | Escalar simple (f >/< pickup) | ✓ Pendiente | Baja |
| OP_RELE_24 | 24 (V/f) | Escalar simple (|V/f| > pickup) | ✓ Pendiente | Baja |
| OP_RELE_49 | 49 (térmico) | Réplica térmica 1er orden (τ, θ) | ✓ Pendiente | Media |

**Excluidos (ya offline o estado complejo):**
- OP_RELE_87, OP_RELE_21, OP_RELE_67 → OFFLINE documentados
- OP_RELE_79, OP_RELE_25 → Máquina de estados compleja (quedan Python)
- OP_RELE_62, OP_RELE_63, OP_RELE_46 → Quedan Python (baja prioridad)

---

## 3. Arquitectura de Integración

### 3.1 `block_core.c` — Punto de entrada único
```c
// En setup_block() switch(op):
case OP_RELE_46:   bl->update = update_rele46; break;
case OP_RELE_27:   bl->update = update_rele27; break;
case OP_RELE_59:   bl->update = update_rele59; break;
case OP_RELE_81:   bl->update = update_rele81; break;
case OP_RELE_24:   bl->update = update_rele24; break;
case OP_RELE_49:   bl->deriv = rele49_deriv; bl->out = rele49_out; break;
```

### 3.2 Estructura de estado por op
```c
// 46: n_state=2 [t_acum, trip]
// 27: n_state=2 [t_acum, trip]
// 59: n_state=2 [t_acum, trip]
// 81: n_state=2 [t_acum, trip]
// 24: n_state=2 [t_acum, trip]
// 49: n_state=2 [theta, trip]  -- réplica térmica 1er orden
```

### 3.3 Parámetros por op (orden fijo)
```c
// 46: [I2_pickup, t_retardo]
// 27: [V_pickup, t_retardo]
// 59: [V_pickup, t_retardo]
// 81: [f_pickup, modo (0=U/1=O), t_retardo]
// 24: [ratio_pickup, t_retardo]
// 49: [I_nom, tau, theta_alarm, theta_trip]
```

---

## 4. Especificación Funcional por Op

### OP_RELE_46 (Secuencia Negativa)
```c
// Entrada: I2 (magnitud) -- escalar float
// Lógica: pickup = |I2| >= I2_pickup
// update_rele46: igual a update_rele50 pero entrada = |I2|
```

### OP_RELE_27 (Subtensión)
```c
// Entrada: |V| -- escalar float
// Lógica: pickup = |V| <= V_pickup
// Igual a update_rele27 actual
```

### OP_RELE_59 (Sobretensión)
```c
// Entrada: |V| -- escalar float
// Lógica: pickup = |V| >= V_pickup
// Igual a update_rele59 actual
```

### OP_RELE_81 (Frecuencia)
```c
// Entrada: f (Hz) -- escalar float
// modo=0 (U): pickup = f <= f_pickup
// modo=1 (O): pickup = f >= f_pickup
```

### OP_RELE_24 (V/f)
```c
// Entradas: V (magnitud), f (Hz)
// ratio = V/f (en p.u. de Vnom/fnom)
// pickup = ratio >= ratio_pickup
```

### OP_RELE_49 (Térmico)
```c
// Réplica térmica 1er orden: tau * d(theta)/dt = (I/I_nom)^2 - theta
// Estados: [theta, trip]
// deriv: d_theta = dt * ((I/I_nom)^2 - theta) / tau
// out: trip = 1.0 si theta >= theta_trip
```

---

## 5. Tests TDD (Obligatorios por Op)

### Plantilla por Op
```python
# tests/test_protecciones_c.py
def test_releXX_c_vs_python():
    """Compara backend C vs Python para op XX."""
    from bloques_crysi import Modelo, FuenteConstante, crear_proteccion
    import numpy as np
    
    # Casos de prueba: (entrada, trip_esperado, t_esperado)
    casos = [...]
    
    for entrada, trip_esp, t_esp in casos:
        # Python
        m_py = Modelo(dt=1e-3)
        with m_py:
            src = m_py.add(FuenteConstante("src", entrada))
            r = m_py.add(crear_proteccion("XX", "test", ...))
            m_py.conectar(src.salida, r.entrada)
            m_py.scope("s", r.salida[0])
        res_py = m_py.run(t_fin=1.0)
        
        # C (Modelo.run usa C por defecto)
        m_c = Modelo(dt=1e-3)
        with m_c:
            src = m_c.add(FuenteConstante("src", entrada))
            r = m_c.add(crear_proteccion("XX", "test", ...))
            m_c.conectar(src.salida, r.entrada)
            m_c.scope("s", r.salida[0])
        res_c = m_c.run(t_fin=1.0)
        
        # Comparar
        assert np.allclose(res_py["s"], res_c["s"], rtol=1e-4)
```

### Casos mínimos por op:
| Op | Casos |
|---|---|
| 46 | I2=0.5×pickup (no trip), 2×pickup (trip), reset |
| 27 | V=1.1×pickup (no), 0.9×pickup (trip t_retardo) |
| 59 | V=0.9×pickup (no), 1.1×pickup (trip t_retardo) |
| 81 | f=1.1×pickup U (no), 0.9×pickup U (trip), modo O |
| 24 | V/f=0.9×pickup (no), 1.1×pickup (trip t_retardo) |
| 49 | I=0.9×Inom (θ→0), 1.5×Inom (θ→1, trip) |

---

## 6. Integración con Codegen (Fase 1 ya hecha)

### codegen.py `_gen_dinamico`:
```python
def _gen_dinamico(self, i: int, b) -> Optional[str]:
    op = b.op
    if op not in ops.ES_DINAMICO:
        return None
    
    # Ops con backend C implementado
    if op == ops.OP_RELE_46: return self._gen_rele46(i, b)
    if op == ops.OP_RELE_27: return self._gen_rele27(i, b)
    if op == ops.OP_RELE_59: return self._gen_rele59(i, b)
    if op == ops.OP_RELE_81: return self._gen_rele81(i, b)
    if op == ops.OP_RELE_24: return self._gen_rele24(i, b)
    if op == ops.OP_RELE_49: return self._gen_rele49(i, b)
    
    # OFFLINE documentados
    if op in (ops.OP_RELE_87, ops.OP_RELE_21, ops.OP_RELE_67):
        return f"/* CALCULADORA OFFLINE: {b.etiqueta} ({b.nombre}) */"
    
    # Pendientes (Python)
    if op in (ops.OP_RELE_62, ops.OP_RELE_63, ops.OP_RELE_46,
              ops.OP_RELE_79, ops.OP_RELE_25):
        return f"/* OPCODE {b.op} ({b.etiqueta}) - Python fallback */"
    
    return f"/* AVISO: opcode {b.op} sin generación de código */"
```

---

## 7. Plan de Ejecución (Worktree + TDD)

```bash
# 1. Worktree
git worktree add ../bloques_crysi_c feat/protecciones-backend-c

# 2. Por cada op (orden: 46, 27, 59, 81, 24, 49):
#    a) test rojo: test_protecciones_c.py::test_releXX_c_vs_python (falla)
#    b) C: update_releXX / rele49_deriv en block_core.c
#    c) test verde: pytest tests/test_protecciones_c.py::test_releXX_c_vs_python -v
#    d) codegen: _gen_releXX en codegen.py

# 3. Suite completa
pytest tests/ -q --ignore=tests/red/test_adaptador_opendss.py

# 4. Regresiones: script principal + HTML TCC
python ejemplos/03_protecciones/13NCORDINACION.py
```

---

## 8. Criterios de Aceptación (Gate Final)

| Criterio | Umbral |
|---|---|
| Suite tests | 314/316 OK (2 preexistentes OpenDSS) |
| Tests C vs Python | 6 ops × ≥3 casos = 18 casos verdes |
| Codegen | Sin AVISOS para 6 ops; error si opcode sin `_gen` |
| Regresiones | 13NCORDINACION.py → 314/316 + HTML TCC OK |
| Diff | Solo archivos del plan (ningún archivo no planificado) |

---

## 9. Preguntas de Confirmación (Respondidas)

| Pregunta | Respuesta |
|---|---|
| Enfoque | B (6 ops a C) ✓ |
| 79/25 a C | Sí ✓ |
| 49 y 24 prioridad | Ambas ✓ |
| TDD obligatorio | Sí ✓ |

---

## 10. Siguiente Paso

**Gate**: Aprobación de este design doc → `writing-plans` → `git worktree add` → TDD por op (46 → 27 → 59 → 81 → 24 → 49).

---

*Documento generado automáticamente tras aprobación de items #12, #15, #14-A. Listo para writing-plans.*