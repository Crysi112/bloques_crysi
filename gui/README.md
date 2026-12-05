# crysi-gui — Editor de diagramas de bloques (Rust)

GUI nativa en **Rust** ([eframe/egui](https://github.com/emilk/egui)) para
dibujar, conectar y simular modelos de `bloques_crysi`. Sin webview ni
recolección de basura: memoria gestionada por el compilador de Rust.

**Interfaz profesional estilo LTspice** con **símbolos estilo Simulink/Xcos**:
lienzo blanco con rejilla de puntos, bloques azules (ganancia = triángulo,
suma = círculo con signos +/−, integrador = 1/s, scope = pantalla con curva),
cables ortogonales negros, barra de menú + toolbar de iconos vectoriales +
barra de estado, y visor de ondas oscuro con trazas de colores. Incluye
undo/redo, atajos de teclado y exportación de resultados a CSV.

## Novedades v0.3

- **8 bloques nuevos**: FuenteSeno, FuenteRampa, PulsoRectangular,
  Multiplicador, Saturar, Relay (histéresis), FuncionTransferencia y PID
  (14 tipos en total, todos simulados por el núcleo C real).
- **Simulación en segundo plano**: el núcleo C corre en un hilo aparte;
  la GUI no se congela, muestra un spinner y el tiempo transcurrido.
- **Scopes con semántica Simulink**: el visor de ondas muestra solo las
  señales conectadas a los scopes (sin scopes conectados, muestra todas).
  El scope indica en el lienzo qué señal mira (`← nombre`); doble clic
  sobre un scope abre el visor. Chips de color para ocultar/mostrar trazas.
- **Drag & drop**: arrastrar un bloque de la paleta y soltarlo en el punto
  exacto del lienzo (con símbolo fantasma mientras se arrastra).
- **Portapapeles**: copiar / cortar / pegar / duplicar bloques con nombres
  únicos automáticos (`base`, `base_2`, …).
- **Validación previa**: nombres duplicados y parámetros inválidos
  (u_min > u_max, duty fuera de rango, coeficientes TF ilegibles…)
  bloquean la simulación con diagnóstico; las entradas sin conectar se
  marcan con un triángulo naranja en el lienzo (avisos, no errores).
- **Flechas del teclado**: mueven la selección 10 px (Shift = 1 px).
- **Título de ventana** con el nombre del archivo y marca de modificado.
- Panel lateral con scroll; el ejecutable localiza `runner.py` relativo
  a su propia posición (ya no depende de la ruta de compilación).
- **Backend de render wgpu (DirectX 12)** en lugar de glow/OpenGL: el
  backend OpenGL presentaba el lienzo en blanco en equipos con gráficos
  híbridos (Intel HD 4600 + AMD RX 6600). wgpu es el backend por defecto
  de eframe y funciona sin cambios de código.
- **11 tests unitarios** (`cargo test`): validación, scopes, portapapeles,
  serialización v0.2↔v0.3 y un frame completo de UI sin ventana (kittest).
- Logger mínimo a stderr: los errores internos de eframe ya no quedan
  silenciados.

## Arquitectura

```
┌────────────────────┐   modelo.json    ┌──────────────┐   ctypes   ┌─────────────┐
│ crysi-gui (Rust)   │ ───────────────► │ runner.py    │ ─────────► │ núcleo C    │
│ lienzo + paleta    │                  │ (Python)     │            │ bloques_core│
│ parámetros + plot  │ ◄─────────────── │ construye el │ ◄───────── │ .dll        │
└────────────────────┘  resultado.json  │ Modelo real  │            └─────────────┘
                                        └──────────────┘
```

- La GUI **no reimplementa la física**: exporta el grafo a JSON y `runner.py`
  construye el `Modelo` real de `bloques_crysi` (mismos bloques, mismos
  parámetros) y simula con el núcleo C existente.
- Formato JSON: `bloques[]` con `id`, `tipo`, `nombre`, `pos`, `params`;
  `conexiones[]` con `de: [id, puerto_salida]`, `a: [id, puerto_entrada]`;
  más `dt`, `metodo` (`rk4`/`euler`) y `t_final`.
## Bloques soportados (v0.3)

| Categoría | Bloques | Parámetros principales |
|---|---|---|
| Fuentes | FuenteConstante, FuenteEscalon, FuenteSeno, FuenteRampa, PulsoRectangular | valor; valor_final/t_paso; amplitud/frecuencia [Hz]/fase [rad]/offset; pendiente/t_inicio; amplitud/periodo/duty |
| Operaciones | Ganancia, Suma, Multiplicador | K; signos (`+-`, cada signo = una entrada); y = a·b |
| No lineales | Saturar, Relay | u_min/u_max; umbral_on/off, salida_on/off |
| Continuo | Integrador, FuncionTransferencia, PID | x₀; num/den (coeficientes en s descendente, p. ej. `1` / `1 1` = 1/(s+1)); Kp/Ki/Kd/Tf, u_min/u_max |
| Registro | Scope | grafica la señal conectada en el visor |

El catálogo completo (máquinas, potencia, MNA…) se añade ampliando
`Tipo`/`Params` en `src/main.rs` y el despacho en `runner.py`.

## Requisitos

- Rust estable (rustup, toolchain `stable-x86_64-pc-windows-gnu`).
- MinGW-w64 con `gcc` **y `dlltool`** (scoop, o MSYS2 UCRT64 en
  `C:\msys64\ucrt64\bin`). Sin `dlltool` en el PATH, `windows-sys` falla
  al compilar. El toolchain GNU de rustup también trae su propio MinGW.
- Python del usuario con `numpy`/`scipy` (el launcher `py` debe apuntar a él;
  el runner usa el `src/` del repo directamente, no requiere `pip install`).

## Compilar y ejecutar

En git-bash (MSYS), agregando cargo y MinGW al PATH:

```bash
export PATH="$HOME/.cargo/bin:/c/msys64/ucrt64/bin:$PATH"
cd gui
cargo run            # primera vez compila ~220 crates (varios minutos)
cargo run --release  # binario optimizado
```

> Nota de versiones: `eframe` está fijado a **0.36** porque `egui_plot 0.37`
> depende de `egui 0.36`; subir eframe a 0.37 mezcla dos egui en el árbol y
> rompe la compilación (además cambia la API de `App`/paneles).
>
> Backend: `eframe` usa la feature `wgpu` (no `glow`). Si se vuelve a glow
> y la ventana aparece en blanco, es el driver OpenGL del equipo, no la GUI.

## Controles

| Acción | Gesto |
|---|---|
| Añadir bloque | clic en la paleta (al centro) o **arrastrar al lienzo** |
| Mover bloque | arrastrar el bloque (ajuste a rejilla al soltar) · flechas = 10 px, Shift+flechas = 1 px |
| Paneo | arrastrar el fondo |
| Zoom | rueda del ratón (centrado en el cursor) |
| Conectar | arrastrar de un puerto a otro (en **ambos sentidos**); los puertos son triángulos estilo Simulink |
| Seleccionar | clic en bloque o cable · doble clic = propiedades (scope: abre el visor) |
| Borrar | tecla `Supr` (o botón en el panel/toolbar) |
| Copiar / Pegar / Duplicar | `Ctrl+C` / `Ctrl+V` / `Ctrl+D` (pegar en la posición del cursor) |
| Simular | botón ▶ verde o `F5` → visor de ondas con las señales de los scopes |
| Visor de ondas | `F6` (alterna) · chips de color = ocultar/mostrar traza · exportar CSV |
| Deshacer / Rehacer | `Ctrl+Z` / `Ctrl+Y` (o `Ctrl+Shift+Z`) |

### Atajos de teclado

| Tecla | Acción |
|---|---|
| `Ctrl+N` / `Ctrl+O` | Nuevo / Abrir… |
| `Ctrl+S` / `Ctrl+Shift+S` | Guardar / Guardar como… |
| `Ctrl+Z` / `Ctrl+Y` | Deshacer / Rehacer |
| `Ctrl+C` / `Ctrl+X` / `Ctrl+V` | Copiar / Cortar / Pegar bloque |
| `Ctrl+D` | Duplicar bloque |
| `Supr` / `Esc` | Borrar selección / Deseleccionar |
| `F5` / `F6` | Simular / Visor de ondas |
| `Ctrl+` / `Ctrl−` | Acercar / Alejar |
| `Ctrl+0` / `Ctrl+1` | Zoom 100% / Ajustar al diagrama |
| Flechas / Shift+flechas | Mover selección 10 px / 1 px |

Una entrada acepta una sola señal (semántica Simulink): conectar otra
sustituye la anterior. Los nombres de bloque deben ser únicos (el núcleo
lo exige); la GUI los genera y valida automáticamente.

## Archivos

- `src/main.rs` — aplicación completa (modelo, lienzo, paneles, plot).
- `runner.py` — puente GUI → núcleo C vía la API Python.
- `.cache/` — modelos y resultados temporales de simulación (gitignored).