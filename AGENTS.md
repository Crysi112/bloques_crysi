## Reglas de exploración y ahorro de tokens (Graphify)
- Antes de usar herramientas de búsqueda (`grep`, `glob`) o leer archivos completos, consulta SIEMPRE el grafo del proyecto usando las herramientas MCP de `graphify` (`query`, `explain`, `path`, `neighbors`).
- PROHIBIDO leer `graphify-out/graph.json` o `graphify-out/graph.html` directamente (saturan la ventana de contexto).
- Una vez que el grafo te indique el archivo y símbolo exacto, lee únicamente el rango de líneas necesario (`offset` y `limit`).
- Al editar código, entrega cambios puntuales sin reescribir archivos completos ni añadir explicaciones largas al final.

# Reglas de Eficiencia de Tokens (Obligatorias)
1. **Búsqueda quirúrgica:** Nunca leas archivos completos de más de 200 líneas. Usa `grep` para localizar la función o símbolo exacto y lee solo el bloque necesario con `offset` y `limit`.
2. **Respuestas telegráficas:** Prohibido incluir saludos, explicaciones obvias o repetir bloques de código que no cambiaron.
3. **Referencias exactas:** Cita siempre el código como `ruta/archivo.ext:línea` en lugar de pegar fragmentos largos.
4. **Diffs mínimos:** Modifica únicamente las líneas estrictamente necesarias para resolver el problema.## Mapa del Proyecto

- pyproject.toml: configuraci�n del paquete (maturin, dependencias).
- src/bloques_crysi/: m�dulos Python principales (bloques, core, red, mna, opcodes, modelo, potencia, protecciones, hardware, pwm, scope, tcc, subsistemas, baterias, codegen, _clib, _contexto).
- src/bloques_crysi/core/: n�cleo C/Rust del simulador (block_core.c, block_core.h, _core.pyd).
- core_rust/: c�digo Rust (Cargo.toml, src) que compila el m�dulo _core.
- pre_simulacion.py / pre_simulacion_completa.py: scripts de pre-procesamiento y simulaciones completas.
- build_core.py: script de compilaci�n/ensamblado del n�cleo Rust.
- gui/src/main.rs: interfaz gr�fica en Rust que usa los modelos y llama al n�cleo Python.
- gui/modelos/*.json: archivos de datos de ejemplo (hospital, mija_cd, etc.).
- ejemplos/: scripts de ejemplo que demuestran uso de bloques, protecciones, TCC, etc.
- tests/: pruebas unitarias.

