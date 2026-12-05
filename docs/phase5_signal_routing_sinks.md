# Fase 5 — Signal Routing + Sinks (Simulink)

Investigación de los bloques de las librerías **Signal Routing** y **Sinks** de Simulink (R2026b).
Fuente: https://www.mathworks.com/help/simulink/signal-routing.html y /sinks.html

Convención: `in` = entradas, `out` = salidas (0-based).

---

## A. Signal Routing

### Bus Assignment
- in: 1 (bus) + N (valores nuevos) | out: 1 (bus modificado)
- Parámetros: Assigned signals (lista de elementos a reemplazar), Output as bus / virtual bus.
- Nota: reemplaza elementos de un bus por nombre.

### Bus Creator
- in: N | out: 1 (bus virtual o no-virtual)
- Parámetros: Number of inputs, Inherit bus signal, Output as nonvirtual bus, Output data type.
- Nota: agrupa señales/buses en un bus; elementos deben tener nombres únicos.

### Bus Selector
- in: 1 (bus) | out: N (elementos seleccionados)
- Parámetros: Selected elements (por nombre completo), Output as bus.
- Nota: extrae elementos por nombre de la jerarquía del bus.

### Data Store Memory
- in: 0 | out: 0 (almacenamiento global)
- Parámetros: Data store name, Initial value, Data type, Signal type, (etc.).
- Nota: define un data store global accesible por Read/Write.

### Data Store Read
- in: 0 | out: 1
- Parámetros: Data store name, Sample time.
- Nota: lee de un data store.

### Data Store Write
- in: 1 | out: 0
- Parámetros: Data store name, Sample time.
- Nota: escribe a un data store.

### Demux (ya en Fase 1)
- in: 1 | out: N

### Environment Controller
- (Removed) ramas de diagrama solo para simulación o solo para codegen.

### From
- in: 0 | out: 1
- Parámetros: Goto tag, Tag visibility (local/global/scoped), Corresponding Goto blocks.
- Nota: acepta señal de un Goto correspondiente.

### Goto
- in: 1 | out: 0
- Parámetros: Goto tag, Tag visibility, (propagación de nombre).
- Nota: pasa la entrada a los From asociados.

### Goto Tag Visibility
- in: 0 | out: 0
- Parámetros: Goto tag, Tag visibility.
- Nota: define el alcance del tag.

### Index Vector
- in: N+1 (control + señales) | out: 1
- Parámetros: Number of input ports, Index mode, Sample time.
- Nota: selecciona salida según el valor del primer input.

### Manual Switch
- in: 2 | out: 1
- Parámetros: (interruptor manual en simulación).
- Nota: switch entre dos entradas (manual).

### Manual Variant Sink
- in: N | out: 0
- Parámetros: Variant choices.
- Nota: switch entre variantes en la salida.

### Manual Variant Source
- in: 0 | out: 1
- Parámetros: Variant choices.
- Nota: switch entre variantes en la entrada.

### Merge
- in: N | out: 1
- Parámetros: Number of inputs, Initial output, Allow unequal port widths, Input port offsets.
- Nota: combina múltiples señales en una (con sample time).

### Multiport Switch
- in: N+1 (control + datos) | out: 1
- Parámetros: Data port order (Zero-based/One-based), Number of data ports, Diagnostic for default case, Sample time, (etc.).
- Nota: selecciona salida según señal de control.

### Mux (ya en Fase 1)
- in: N | out: 1

### Parameter Writer
- in: 1 | out: 0
- Parámetros: (parámetro/variable a escribir).
- Nota: escribe a un parámetro de bloque o variable.

### Selector
- in: 1 | out: 1
- Parámetros: Number of input dimensions, Index Option (Select all/Index vector/Starting and ending indices), Index, Output size, Input port size, Sample time.
- Nota: selecciona elementos de vector/matriz/multidimensional.

### State Reader
- in: 0 | out: 1
- Parámetros: State owner, State name.
- Nota: lee el estado de un bloque.

### State Writer
- in: 1 | out: 0
- Parámetros: State owner, State name.
- Nota: escribe el estado de un bloque.

### Switch (ya en Fase 1)
- in: 3 | out: 1

### Variant End (R2024a+)
- in/out: define fin de región acotada.

### Variant Sink
- in: N | out: 0 (o variantes)
- Parámetros: Variant choices.

### Variant Source
- in: 0 | out: 1 (variantes)
- Parámetros: Variant choices.

### Variant Start (R2024a+)
- in/out: define inicio de región acotada.

### Vector Concatenate (ya en Fase 1)
- in: N | out: 1

---

## B. Sinks

### Display
- in: 1 | out: 0
- Parámetros: Numeric display format (short/long/short_e/long_e/bank/hex/binary/decimal/octal), Decimation, Floating display, Sample time.
- Nota: muestra el valor de la entrada; hasta 200 elementos de vector.

### Floating Scope and Scope Viewer
- in: 0 (flotante) | out: 0
- Parámetros: (igual que Scope pero sin línea de señal).
- Nota: scope flotante.

### Out Bus Element
- in: 1 | out: 0 (puerto externo)
- Parámetros: (elemento del bus de salida).
- Nota: especifica salida de puerto externo (bus element).

### Outport (ya en Fase 1)
- in: 1 | out: 0

### Record
- in: 1 | out: 0
- Parámetros: (R2021a+; log a workspace/archivo).
- Nota: visualiza y registra datos.

### Scope (ya en Fase 1)
- in: N | out: 0

### Stop Simulation
- in: 1 | out: 0
- Parámetros: Sample time.
- Nota: detiene la simulación cuando la entrada es nonzero.

### Terminator (ya en Fase 1)
- in: 1 | out: 0

### To File
- in: 1 | out: 0
- Parámetros: File name, Variable name, Decimation, Sample time, Save format, (etc.).
- Nota: escribe datos a archivo MAT.

### To Workspace
- in: 1 | out: 0
- Parámetros: Variable name, Limit data points to last, Decimation, Sample time, Save format, Log fixed-point data as, (etc.).
- Nota: registra datos al workspace.

---

## Tabla resumen (Fase 5)

| Bloque | in | out | Librería |
|---|---|---|---|
| Bus Assignment | 1+N | 1 | Signal Routing |
| Bus Creator | N | 1 | Signal Routing |
| Bus Selector | 1 | N | Signal Routing |
| Data Store Memory | 0 | 0 | Signal Routing |
| Data Store Read | 0 | 1 | Signal Routing |
| Data Store Write | 1 | 0 | Signal Routing |
| Demux | 1 | N | Signal Routing / Commonly Used |
| From | 0 | 1 | Signal Routing |
| Goto | 1 | 0 | Signal Routing |
| Goto Tag Visibility | 0 | 0 | Signal Routing |
| Index Vector | N+1 | 1 | Signal Routing |
| Manual Switch | 2 | 1 | Signal Routing |
| Manual Variant Sink | N | 0 | Signal Routing |
| Manual Variant Source | 0 | 1 | Signal Routing |
| Merge | N | 1 | Signal Routing |
| Multiport Switch | N+1 | 1 | Signal Routing |
| Mux | N | 1 | Signal Routing / Commonly Used |
| Parameter Writer | 1 | 0 | Signal Routing |
| Selector | 1 | 1 | Signal Routing |
| State Reader | 0 | 1 | Signal Routing |
| State Writer | 1 | 0 | Signal Routing |
| Switch | 3 | 1 | Signal Routing / Commonly Used |
| Variant End | var | var | Signal Routing |
| Variant Sink | N | 0 | Signal Routing |
| Variant Source | 0 | 1 | Signal Routing |
| Variant Start | var | var | Signal Routing |
| Vector Concatenate | N | 1 | Signal Routing / Math Operations |
| Display | 1 | 0 | Sinks |
| Floating Scope | 0 | 0 | Sinks |
| Out Bus Element | 1 | 0 | Sinks |
| Outport | 1 | 0 | Sinks / Commonly Used |
| Record | 1 | 0 | Sinks |
| Scope | N | 0 | Sinks / Commonly Used |
| Stop Simulation | 1 | 0 | Sinks |
| Terminator | 1 | 0 | Sinks / Commonly Used |
| To File | 1 | 0 | Sinks |
| To Workspace | 1 | 0 | Sinks |

---

## Notas para implementación futura

- **Signal Routing**: Mux/Demux/Switch ya existen en el GUI. Faltan: Bus Creator/Selector, Goto/From, Selector, Merge, Multiport Switch, Data Store, Variant blocks, Manual Switch.
- **Buses**: el GUI no tiene concepto de bus (composite signals). Sería un cambio grande (tipos de señal, puertos compuestos). Se puede aproximar con vectores.
- **Goto/From**: en el GUI equivaldría a conexiones "virtuales" por tag; útil para evitar cruces de cables.
- **Sinks**: Scope y Display ya existen. Faltan: To Workspace/File (exportar CSV ya existe parcialmente), Record, Stop Simulation, Out Bus Element, Floating Scope.
- **Data Store**: equivalente a variables globales; en el GUI se podría mapear a un bloque de variable compartida.

## Referencias

- Signal Routing: https://www.mathworks.com/help/simulink/signal-routing.html
- Sinks: https://www.mathworks.com/help/simulink/sinks.html
- Bus Creator: https://www.mathworks.com/help/simulink/slref/buscreator.html
- Bus Selector: https://www.mathworks.com/help/simulink/slref/busselector.html
- Mux: https://www.mathworks.com/help/simulink/slref/mux.html
- Switch: https://www.mathworks.com/help/simulink/slref/switch.html
- Goto: https://www.mathworks.com/help/simulink/slref/goto.html
- From: https://www.mathworks.com/help/simulink/slref/from.html
- Selector: https://www.mathworks.com/help/simulink/slref/selector.html
- Merge: https://www.mathworks.com/help/simulink/slref/merge.html
- Multiport Switch: https://www.mathworks.com/help/simulink/slref/multiportswitch.html
- To Workspace: https://www.mathworks.com/help/simulink/slref/toworkspace.html
- To File: https://www.mathworks.com/help/simulink/slref/tofile.html
- Display: https://www.mathworks.com/help/simulink/slref/display.html
- Scope: https://www.mathworks.com/help/simulink/slref/scope.html
- Outport: https://www.mathworks.com/help/simulink/slref/outport.html
- Terminator: https://www.mathworks.com/help/simulink/slref/terminator.html
- Stop Simulation: https://www.mathworks.com/help/simulink/slref/stopsimulation.html
- Out Bus Element: https://www.mathworks.com/help/simulink/slref/outbuselement.html
- Data Store Memory: https://www.mathworks.com/help/simulink/slref/datastorememory.html
- Data Store Read: https://www.mathworks.com/help/simulink/slref/datastoreread.html
- Data Store Write: https://www.mathworks.com/help/simulink/slref/datastorewrite.html
- Parameter Writer: https://www.mathworks.com/help/simulink/slref/parameterwriter.html
- State Reader/Writer: https://www.mathworks.com/help/simulink/slref/statereader.html
- Manual Switch: https://www.mathworks.com/help/simulink/slref/manualswitch.html
- Index Vector: https://www.mathworks.com/help/simulink/slref/indexvector.html
- Vector Concatenate: https://www.mathworks.com/help/simulink/slref/vectorconcatenate.html
