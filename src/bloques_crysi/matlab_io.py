#!/usr/bin/env python3
"""
Módulo de I/O para formatos MATLAB/Simulink
Soporta: .mat (v4-v7.3), .slx (Simulink), .m (scripts)
Permite migración MATLAB/Simulink → bloques_crysi
"""

import numpy as np
import zipfile
import xml.etree.ElementTree as ET
import json
import re
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field

# ============================================================
# 1. FORMATO .MAT (MATLAB Data Files)
# ============================================================

def cargar_mat(ruta: str, squeeze_me: bool = True, simplify_cells: bool = True) -> Dict[str, Any]:
    """
    Carga archivo .mat (v4 a v7.3) usando scipy.io o h5py para v7.3+
    
    Args:
        ruta: Ruta al archivo .mat
        squeeze_me: Eliminar dimensiones unitarias
        simplify_cells: Convertir cell arrays a listas/dicts Python
    
    Returns:
        Dict con variables del archivo
    """
    ruta = Path(ruta)
    if not ruta.exists():
        raise FileNotFoundError(f"No existe: {ruta}")
    
    # Detectar versión v7.3+ (formato HDF5)
    if _es_mat_v73(ruta):
        return _cargar_mat_v73(ruta, squeeze_me, simplify_cells)
    
    # v4-v7: usar scipy.io
    try:
        import scipy.io as sio
        data = sio.loadmat(str(ruta), squeeze_me=squeeze_me, 
                          simplify_cells=simplify_cells)
        # Limpiar metadatos internos
        return {k: v for k, v in data.items() if not k.startswith('__')}
    except ImportError:
        raise ImportError("scipy requerido para .mat v4-v7: pip install scipy")
    except NotImplementedError:
        # A veces scipy falla con v7.3, intentar h5py
        return _cargar_mat_v73(ruta, squeeze_me, simplify_cells)


def _es_mat_v73(ruta: Path) -> bool:
    """Detecta si es formato MATLAB v7.3+ (HDF5)"""
    try:
        with open(ruta, 'rb') as f:
            header = f.read(128)
        return b'MATLAB 7.3' in header or b'HDF5' in header[:8]
    except:
        return False


def _cargar_mat_v73(ruta: Path, squeeze_me: bool, simplify_cells: bool) -> Dict[str, Any]:
    """Carga .mat v7.3+ usando h5py"""
    try:
        import h5py
    except ImportError:
        raise ImportError("h5py requerido para .mat v7.3+: pip install h5py")
    
    data = {}
    with h5py.File(ruta, 'r') as f:
        def _leer_grupo(grupo, prefijo=""):
            for key in grupo.keys():
                item = grupo[key]
                nombre = f"{prefijo}{key}"
                if isinstance(item, h5py.Dataset):
                    val = item[()]
                    if squeeze_me and val.ndim > 0 and all(d == 1 for d in val.shape):
                        val = val.item()
                    data[nombre] = val
                elif isinstance(item, h5py.Group):
                    _leer_grupo(item, f"{nombre}/")
        
        _leer_grupo(f)
    
    return data


def guardar_mat(ruta: str, variables: Dict[str, Any], 
                formato: str = '5', oned_as: str = 'row') -> None:
    """
    Guarda variables en formato .mat
    
    Args:
        ruta: Archivo de salida
        variables: Dict {nombre: array/valor}
        formato: '4', '5', '7.3' (v7.3 usa HDF5)
        oned_as: 'row' o 'column' para arrays 1D
    """
    ruta = Path(ruta)
    
    if formato == '7.3':
        _guardar_mat_v73(ruta, variables)
    else:
        try:
            import scipy.io as sio
            sio.savemat(str(ruta), variables, format=formato, oned_as=oned_as)
        except ImportError:
            raise ImportError("scipy requerido: pip install scipy")


def _guardar_mat_v73(ruta: Path, variables: Dict[str, Any]) -> None:
    """Guarda .mat v7.3+ usando h5py"""
    try:
        import h5py
    except ImportError:
        raise ImportError("h5py requerido: pip install h5py")
    
    with h5py.File(ruta, 'w') as f:
        for nombre, valor in variables.items():
            if isinstance(valor, (dict, list)):
                # Guardar como grupo con atributos
                grp = f.create_group(nombre)
                if isinstance(valor, dict):
                    for k, v in valor.items():
                        grp.attrs[k] = _a_h5py(v)
                else:
                    grp.attrs['__list__'] = _a_h5py(valor)
            else:
                arr = np.asarray(valor)
                f.create_dataset(nombre, data=arr)


def _a_h5py(valor):
    """Convierte valor Python a formato compatible h5py"""
    if isinstance(valor, (str, int, float, bool, np.number)):
        return valor
    elif isinstance(valor, np.ndarray):
        return valor
    elif isinstance(valor, (list, tuple)):
        return np.array(valor)
    else:
        return str(valor)


# ============================================================
# 2. FORMATO .SLX (SIMULINK MODELS)
# ============================================================

@dataclass
class BloqueSimulink:
    """Representa un bloque en un modelo Simulink"""
    nombre: str
    tipo: str              # ej: 'Gain', 'Integrator', 'Sum', 'Scope'
    ruta: str              # ej: 'modelo/Subsistema/Gain'
    parametros: Dict[str, Any] = field(default_factory=dict)
    entradas: List[str] = field(default_factory=list)
    salidas: List[str] = field(default_factory=list)
    posicion: Tuple[float, float, float, float] = (0, 0, 0, 0)  # x, y, w, h


@dataclass
class LineaSimulink:
    """Conexión entre bloques"""
    origen: str            # 'bloque/salida'
    destino: str           # 'bloque/entrada'
    puntos: List[Tuple[float, float]] = field(default_factory=list)


@dataclass
class ModeloSimulink:
    """Modelo Simulink completo parseado"""
    nombre: str
    bloques: List[BloqueSimulink] = field(default_factory=list)
    lineas: List[LineaSimulink] = field(default_factory=list)
    parametros_modelo: Dict[str, Any] = field(default_factory=dict)
    version_sl: str = ""


def cargar_slx(ruta: str) -> ModeloSimulink:
    """
    Carga modelo Simulink .slx (XML comprimido en ZIP)
    
    Returns:
        ModeloSimulink con bloques, conexiones y parámetros
    """
    ruta = Path(ruta)
    if not ruta.exists():
        raise FileNotFoundError(f"No existe: {ruta}")
    
    # .slx es ZIP con archivos XML - mantener abierto para subsistemas
    z = zipfile.ZipFile(ruta, 'r')
    try:
        # Buscar system_root.xml específicamente
        xml_files = [f for f in z.namelist() if f.endswith('.xml')]
        if not xml_files:
            raise ValueError("No se encontró XML en .slx")
        
        # Priorizar system_root.xml, luego el system_*.xml más grande
        system_root = [f for f in xml_files if f.endswith('system_root.xml')]
        if system_root:
            main_xml = system_root[0]
        else:
            system_files = [f for f in xml_files if 'system_' in f and f.endswith('.xml')]
            if system_files:
                main_xml = max(system_files, key=lambda f: len(z.read(f)))
            else:
                # Fallback: el XML más grande
                main_xml = max(xml_files, key=lambda f: len(z.read(f)))
        
        print(f"Usando: {main_xml}")
        xml_content = z.read(main_xml)
        
        # Parsear con zip_ref para subsistemas
        return _parsear_slx_xml(xml_content, ruta.stem, zip_ref=z)
    finally:
        z.close()


def _parsear_slx_xml(xml_bytes: bytes, nombre_modelo: str, zip_ref: zipfile.ZipFile = None) -> ModeloSimulink:
    """Parsea XML de Simulink a estructura Python (formato .slx R2020+)"""
    root = ET.fromstring(xml_bytes)
    
    modelo = ModeloSimulink(nombre=nombre_modelo)
    
    # Parámetros del modelo (sistema raíz) - <P Name="..."> directos
    for p in root.findall('P'):
        nombre = p.get('Name')
        valor = p.text
        if nombre and valor:
            modelo.parametros_modelo[nombre] = valor
    
    # Procesar bloques del sistema raíz (hijos directos <Block>)
    for block in root.findall('Block'):
        _procesar_bloque(block, modelo, "")
    
    # Procesar líneas del sistema raíz (hijos directos <Line> y <Branch>)
    for line in root.findall('Line'):
        _procesar_linea(line, modelo)
    for branch in root.findall('Branch'):
        _procesar_branch(branch, modelo)
    
    # Procesar subsistemas referenciados
    if zip_ref is not None:
        _procesar_subsistemas_recursivo(root, modelo, zip_ref, "")
    
    return modelo


def _procesar_subsistemas_recursivo(system: ET.Element, modelo: ModeloSimulink, 
                                     zip_ref: zipfile.ZipFile, padre: str):
    """Procesa subsistemas referenciados recursivamente"""
    for block in system.findall('Block'):
        # Buscar referencia a otro sistema en <System Ref="...">
        ref_system = block.find('System')
        if ref_system is not None:
            ref_name = ref_system.get('Ref')
            if ref_name:
                nombre_bloque = block.get('Name') or "subsystem"
                ruta_padre = f"{padre}/{block.get('Name')}" if padre else block.get('Name')
                
                # Cargar XML del subsistema
                xml_path = f"simulink/systems/{ref_name}.xml"
                try:
                    xml_content = zip_ref.read(f"simulink/systems/{ref_name}.xml")
                    _parsear_sistema_sub(xml_content, modelo, zip_ref, f"{padre}/{block.get('Name')}")
                except KeyError:
                    print(f"⚠ Subsistema no encontrado: simulink/systems/{ref_name}.xml")


def _parsear_sistema_sub(xml_bytes: bytes, modelo: ModeloSimulink, 
                          zip_ref: zipfile.ZipFile, ruta_padre: str):
    """Parsea un archivo system_*.xml y añade sus bloques al modelo"""
    root = ET.fromstring(xml_bytes)
    
    # El nombre del sistema viene del primer <P Name="Name"> o similar
    sys_name = ""
    for p in root.findall('P'):
        if p.get('Name') == 'Name':
            sys_name = p.text
            break
    
    ruta_base = f"{ruta_padre}/{sys_name}" if ruta_padre else sys_name
    
    # Bloques en este subsistema
    for block in root.findall('Block'):
        _procesar_bloque(block, modelo, ruta_base)
    
    # Líneas en este subsistema
    for line in root.findall('Line'):
        _procesar_linea(line, modelo)
    for branch in root.findall('Branch'):
        _procesar_branch(branch, modelo)
    
    # Subsistemas anidados recursivamente
    _procesar_subsistemas_recursivo(root, modelo, zip_ref, ruta_base)


def _procesar_bloque(block: ET.Element, modelo: ModeloSimulink, ruta_padre: str):
    """Extrae información de un bloque Simulink"""
    nombre = block.get('Name') or block.get('name') or "unnamed"
    tipo = block.get('BlockType') or block.get('type') or "Unknown"
    sid = block.get('SID') or ""
    ruta = f"{ruta_padre}/{nombre}" if ruta_padre else nombre
    
    # Parámetros del bloque (en <P Name="..."> directos)
    params = {'SID': sid}
    for p in block.findall('P'):
        pname = p.get('Name')
        pval = p.text
        if pname and pval is not None:
            params[pname] = _parsear_valor_matlab(pval)
    
    # Posición (desde parámetro Position o atributo)
    pos_val = params.get('Position')
    if isinstance(pos_val, list) and len(pos_val) >= 4:
        posicion = tuple(float(x) for x in pos_val[:4])
    elif isinstance(pos_val, str):
        posicion = _parsear_posicion(pos_val)
    else:
        posicion = (0.0, 0.0, 0.0, 0.0)
    
    bl = BloqueSimulink(
        nombre=nombre,
        tipo=tipo,
        ruta=ruta,
        parametros=params,
        posicion=posicion
    )
    modelo.bloques.append(bl)


def _procesar_linea(line: ET.Element, modelo: ModeloSimulink):
    """Procesa una línea de conexión <Line>"""
    # La estructura es: <Line> <P Name="Src">...</P> <P Name="Dst">...</P> ...
    origen = None
    destino = None
    src_port = "1"
    dst_port = "1"
    puntos = []
    
    for p in line.findall('P'):
        name = p.get('Name')
        val = p.text
        if name == 'Src':
            origen = val
        elif name == 'Dst':
            destino = val
        elif name == 'Points':
            # Puntos de la línea: "x1,y1 x2,y2 ..."
            if val:
                try:
                    puntos = [tuple(map(float, pt.split(','))) for pt in val.split()]
                except:
                    pass
    
    if origen and destino:
        # Extraer puerto del origen/destino si está en formato "bloque/puerto"
        if '/' in origen:
            src_block, src_port = origen.rsplit('/', 1)
        else:
            src_block, src_port = origen, "1"
        if '/' in destino:
            dst_block, dst_port = destino.rsplit('/', 1)
        else:
            dst_block, dst_port = destino, "1"
        
        modelo.lineas.append(LineaSimulink(
            origen=f"{src_block}/{src_port}",
            destino=f"{dst_block}/{dst_port}",
            puntos=puntos
        ))


def _procesar_branch(branch: ET.Element, modelo: ModeloSimulink):
    """Procesa una rama (branch) - conexión simple sin puntos"""
    origen = None
    destino = None
    
    for p in branch.findall('P'):
        name = p.get('Name')
        val = p.text
        if name == 'Src':
            origen = val
        elif name == 'Dst':
            destino = val
    
    if origen and destino:
        src_block, src_port = (origen.rsplit('/', 1) + ["1"])[:2] if '/' in origen else (origen, "1")
        dst_block, dst_port = (destino.rsplit('/', 1) + ["1"])[:2] if '/' in destino else (destino, "1")
        modelo.lineas.append(LineaSimulink(
            origen=f"{src_block}/{src_port}",
            destino=f"{dst_block}/{dst_port}"
        ))


def _parsear_valor_matlab(valor: str) -> Any:
    """Convierte string MATLAB a tipo Python"""
    valor = valor.strip()
    
    # JSON object (empieza con {)
    if valor.startswith('{') and valor.endswith('}'):
        try:
            import json
            return json.loads(valor)
        except:
            return valor
    
    # Array MATLAB: [1,2,3] o [1 2 3]
    if valor.startswith('[') and valor.endswith(']'):
        inner = valor[1:-1].replace(',', ' ')
        # Intentar parsear como números, si falla devolver strings
        result = []
        for x in inner.split():
            try:
                if '.' in x or 'e' in x.lower():
                    result.append(float(x))
                else:
                    result.append(int(x))
            except:
                result.append(x)
        return result
    
    # Número
    try:
        if '.' in valor or 'e' in valor.lower():
            return float(valor)
        return int(valor)
    except:
        return valor


def _parsear_posicion(pos_str: str) -> Tuple[float, float, float, float]:
    """Parsea '[x, y, w, h]' o '[x y w h]'"""
    try:
        # Limpiar corchetes y separar por comas o espacios
        s = pos_str.strip().strip('[]')
        # Reemplazar comas por espacios y separar
        partes = s.replace(',', ' ').split()
        nums = [float(x) for x in partes[:4] if x]
        if len(nums) >= 4:
            return tuple(nums[:4])
    except:
        pass
    return (0.0, 0.0, 0.0, 0.0)


# ============================================================
# 3. CONVERSIÓN SIMULINK → BLOQUES_CRYSI
# ============================================================

# Mapeo de tipos Simulink → bloques_crysi
MAPEO_SIMULINK_CRYSI = {
    # Matemáticos
    'Gain': 'Ganancia',
    'Sum': 'Suma',
    'Product': 'Multiplicador',
    'Abs': 'Abs',
    'MathFunction': 'MathFunction',
    'TrigonometricFunction': 'TrigonometricFunction',
    'Sqrt': 'Sqrt',
    'MinMax': 'MinMax',
    'Polynomial': 'Polynomial',
    'DotProduct': 'DotProduct',
    'MatrixMultiply': 'MatrixMultiply',
    
    # Continuos
    'Integrator': 'Integrador',
    'DiscreteTimeIntegrator': 'DiscreteTimeIntegrator',
    'StateSpace': 'StateSpace',
    'TransferFcn': 'FuncionTransferencia',
    'ZeroPole': 'ZeroPole',
    'TransportDelay': 'TransportDelay',
    'Derivative': 'Derivative',
    
    # Discretos
    'UnitDelay': 'UnitDelay',
    'Delay': 'Delay',
    'DiscreteTransferFcn': 'DiscreteTransferFcn',
    'DiscreteFilter': 'DiscreteFilter',
    'DiscreteStateSpace': 'DiscreteStateSpace',
    'Difference': 'Difference',
    'Memory': 'Memory',
    'ZeroOrderHold': 'ZeroOrderHold',
    
    # Fuentes
    'Constant': 'FuenteConstante',
    'Step': 'FuenteEscalon',
    'Ramp': 'FuenteRampa',
    'Sine': 'FuenteSeno',
    'SignalGenerator': 'SignalGenerator',
    'PulseGenerator': 'PulsoRectangular',
    'FromWorkspace': 'FuenteCSV',  # o FuenteTabla
    'FromFile': 'FuenteCSV',
    'Clock': 'Clock',
    
    # Sumideros
    'Scope': 'Scope',
    'ToWorkspace': 'ToWorkspace',
    'ToFile': 'ToFile',
    'Display': 'Display',
    'Outport': 'Outport',
    
    # Lógicos
    'LogicalOperator': 'Logico',
    'RelationalOperator': 'Relacional',
    'Switch': 'Switch',
    'MultiportSwitch': 'MultiportSwitch',
    
    # Transformaciones
    'Demux': 'Demultiplexor',
    'Mux': 'Multiplexor',
    'BusCreator': 'Multiplexor',
    'BusSelector': 'Demultiplexor',
    
    # LUTs
    'LookupTable': 'Tabla1D',
    'LookupTable2D': 'Tabla2D',
    'LookupTable3D': 'Tabla3D',
    'Prelookup': 'Prelookup',
    
    # No lineales
    'Saturation': 'Saturar',
    'DeadZone': 'DeadZone',
    'Backlash': 'Backlash',
    'Quantizer': 'Quantizer',
    'RateLimiter': 'LimitadorRapidez',
    'HitCrossing': 'HitCrossing',
    
    # Eléctricos (Simscape Electrical)
    'ControlledVoltageSource': 'FuenteConstante',
    'ControlledCurrentSource': 'FuenteConstante',
    'Resistor': 'Resistencia',
    'Inductor': 'Inductor',
    'Capacitor': 'Capacitor',
    'Diode': 'DiodoIdeal',
    'Switch': 'InterruptorIdeal',
    'Transformer': 'Transformador',
    
    # Máquinas (Simscape Electrical)
    'InductionMachine': 'MaquinaInduccion',
    'PMSM': 'MaquinaImanesPermanentes',
    'DCMotor': 'MaquinaCorrienteContinua',
    'DCMachine': 'MaquinaDCImanesPermanentes',
    'SynchronousMachine': 'MaquinaSincrona',
    
    # Subsistemas y flujo de señales
    'SubSystem': 'Subsistema',  # Se expande recursivamente
    'From': 'From',
    'Goto': 'Goto',
    'Reference': 'Reference',  # Bloque de librería
    'BusSelector': 'Demultiplexor',
    'BusCreator': 'Multiplexor',
    'Demux': 'Demultiplexor',
    'Mux': 'Multiplexor',
    'Inport': 'Inport',
    'Outport': 'Outport',
    'Terminator': 'Terminator',
    'Goto': 'Goto',
    'From': 'From',
    'PMIOPort': 'PMIOPort',  # Puerto Simscape
    'S-Function': 'SFunction',
    'Terminator': 'Terminator',
    'Clock': 'Clock',
    'Sin': 'FuenteSeno',
    'Demux': 'Demultiplexor',
    'Inport': 'Inport',
    'S-Function': 'SFunction',
    'Terminator': 'Terminator',
    'Outport': 'Outport',
    'Clock': 'Clock',
    'Sin': 'FuenteSeno',
    'Demux': 'Demultiplexor',
}


def convertir_slx_a_crysi(ruta_slx: str, 
                           salida_json: Optional[str] = None) -> Dict[str, Any]:
    """
    Convierte modelo Simulink .slx a formato JSON de bloques_crysi
    
    Returns:
        Dict compatible con formato GUI (modelo_mija_cd.json)
    """
    modelo_sl = cargar_slx(ruta_slx)
    
    # Convertir bloques
    bloques_json = []
    id_counter = 1
    mapa_rutas = {}  # ruta_sl -> id_json
    
    for bl in modelo_sl.bloques:
        tipo_crysi = MAPEO_SIMULINK_CRYSI.get(bl.tipo)
        if not tipo_crysi:
            print(f"⚠ Tipo no mapeado: {bl.tipo} ({bl.ruta})")
            continue
        
        # Extraer parámetros según tipo
        params = _extraer_parametros(bl.tipo, bl.parametros)
        
        bloque_json = {
            "id": id_counter,
            "tipo": tipo_crysi,
            "nombre": bl.nombre,
            "pos": [bl.posicion[0], bl.posicion[1]],
            "params": params
        }
        if bl.parametros.get('estados_iniciales'):
            bloque_json["estados_iniciales"] = bl.parametros['estados_iniciales']
        
        bloques_json.append(bloque_json)
        mapa_rutas[bl.ruta] = id_counter
        id_counter += 1
    
    # Crear mapa SID -> id_json
    mapa_sid = {}
    for bl in modelo_sl.bloques:
        sid = bl.parametros.get('SID')
        if sid:
            mapa_sid[sid] = mapa_rutas.get(bl.ruta)
    
    # Convertir conexiones (usan SIDs: "SID#port:X/Y")
    conexiones = []
    for ln in modelo_sl.lineas:
        # Formato: "SID#port:X/Y" -> extraer SID
        src_sid = ln.origen.split('#')[0] if '#' in ln.origen else ln.origen.split('/')[0]
        dst_sid = ln.destino.split('#')[0] if '#' in ln.destino else ln.destino.split('/')[0]
        
        src_id = mapa_sid.get(src_sid)
        dst_id = mapa_sid.get(dst_sid)
        
        if src_id and dst_id:
            # Extraer puerto (simplificado: puerto 0)
            conexiones.append({
                "de": [src_id, 0],
                "a": [dst_id, 0]
            })
    
    resultado = {
        "version": 1,
        "dt": float(modelo_sl.parametros_modelo.get('FixedStep', '1e-4')),
        "metodo": "rk4" if modelo_sl.parametros_modelo.get('Solver') == 'ode45' else "euler",
        "t_final": float(modelo_sl.parametros_modelo.get('StopTime', '10.0')),
        "bloques": bloques_json,
        "conexiones": conexiones
    }
    
    if salida_json:
        Path(salida_json).write_text(json.dumps(resultado, indent=2))
        print(f"✅ Guardado en: {salida_json}")
    
    return resultado


def _eval_matlab_expr(expr: str) -> float:
    """Evalúa expresión MATLAB simple de forma segura (ej: '1/44', '1/46.45')"""
    if not isinstance(expr, str):
        return float(expr)
    try:
        # Solo permitir números, operadores básicos y paréntesis
        expr = expr.strip()
        # Validar que solo contiene caracteres seguros
        import re
        if not re.match(r'^[\d\s\+\-\*\/\(\)\.]+$', expr):
            return float(expr)  # Si tiene letras, intentar conversión directa
        return float(eval(expr))
    except:
        try:
            return float(expr)
        except:
            return 1.0


def _extraer_parametros(tipo_sl: str, params: Dict) -> Dict:
    """Extrae parámetros relevantes según tipo de bloque"""
    out = {}
    
    if tipo_sl == 'Gain':
        out['valor'] = _eval_matlab_expr(params.get('Gain', '1'))
    elif tipo_sl == 'Sum':
        out['signos'] = params.get('Inputs', '|++')
    elif tipo_sl == 'Constant':
        out['valor'] = _eval_matlab_expr(params.get('Value', '1'))
    elif tipo_sl == 'Step':
        out['valor_inicial'] = _eval_matlab_expr(params.get('InitialValue', '0'))
        out['valor_final'] = _eval_matlab_expr(params.get('FinalValue', '1'))
        out['t_paso'] = _eval_matlab_expr(params.get('StepTime', '1'))
    elif tipo_sl == 'Sine':
        out['amplitud'] = _eval_matlab_expr(params.get('Amplitude', '1'))
        out['frecuencia'] = _eval_matlab_expr(params.get('Frequency', '1'))
        out['fase'] = _eval_matlab_expr(params.get('Phase', '0'))
    elif tipo_sl == 'PulseGenerator':
        out['amplitud'] = _eval_matlab_expr(params.get('Amplitude', '1'))
        out['periodo'] = _eval_matlab_expr(params.get('Period', '1'))
        out['duty'] = _eval_matlab_expr(params.get('PulseWidth', '50')) / 100
    elif tipo_sl == 'Integrator':
        out['valor_inicial'] = _eval_matlab_expr(params.get('InitialCondition', '0'))
    elif tipo_sl == 'TransferFcn':
        num = params.get('Numerator', '[1]')
        den = params.get('Denominator', '[1, 1]')
        out['num'] = _parsear_valor_matlab(num)
        out['den'] = _parsear_valor_matlab(den)
    elif tipo_sl == 'Saturation':
        out['u_min'] = _eval_matlab_expr(params.get('LowerLimit', '0'))
        out['u_max'] = _eval_matlab_expr(params.get('UpperLimit', '1'))
    elif tipo_sl == 'Scope':
        pass  # Parámetros se manejan aparte
    elif tipo_sl == 'From':
        # From/Goto - mapear a bloques_crysi (simplificado)
        out['tag'] = params.get('GotoTag', '')
    elif tipo_sl == 'Goto':
        out['tag'] = params.get('GotoTag', '')
    elif tipo_sl == 'SubSystem':
        # Los subsistemas se expanden recursivamente
        pass
    elif tipo_sl == 'Reference':
        # Referencia a librería - extraer parámetros del InstanceData
        pass
    elif tipo_sl == 'Product':
        out['entradas'] = params.get('Inputs', '*/')
    elif tipo_sl == 'Sum':
        out['signos'] = params.get('Inputs', '|++')
    elif tipo_sl == 'Integrator':
        out['valor_inicial'] = _eval_matlab_expr(params.get('InitialCondition', '0'))
    elif tipo_sl == 'TransferFcn':
        num = params.get('Numerator', '[1]')
        den = params.get('Denominator', '[1, 1]')
        out['num'] = _parsear_valor_matlab(num)
        out['den'] = _parsear_valor_matlab(den)
    elif tipo_sl == 'Saturation':
        out['u_min'] = _eval_matlab_expr(params.get('LowerLimit', '0'))
        out['u_max'] = _eval_matlab_expr(params.get('UpperLimit', '1'))
    elif tipo_sl == 'Scope':
        pass
    elif tipo_sl in ['InductionMachine', 'PMSM', 'DCMotor', 'DCMachine', 'Asynchronous Machine']:
        out.update(_mapear_parametros_maquina(tipo_sl, params))
    
    return out


def _mapear_parametros_maquina(tipo_sl: str, params: Dict) -> Dict:
    """Mapea parámetros Simscape Electrical a bloques_crysi"""
    out = {}
    # Simplificado - expandir según necesidad
    return out


# ============================================================
# 4. SCRIPTS .M (MATLAB) → PYTHON
# ============================================================

def cargar_script_m(ruta: str) -> str:
    """Lee script .m como texto"""
    return Path(ruta).read_text(encoding='utf-8')


def convertir_m_a_python(codigo_m: str) -> str:
    """
    Conversión básica .m → Python (heurística)
    Para conversión completa usar: matlab2python, liberty, o transpilador dedicado
    """
    codigo = codigo_m
    
    # Comentarios
    codigo = re.sub(r'%(.*)', r'#\1', codigo)
    
    # Funciones comunes
    reemplazos = {
        r'\bdisp\(': 'print(',
        r'\bfprintf\(': 'print(',
        r'\bfprintf\(([^,]+),\s*': r'print(\1, ',
        r'\bfprintf\([^)]+\)': 'print("...")',
        r'\bfprintf': 'print',
        r'\bzeros\(': 'np.zeros(',
        r'\bones\(': 'np.ones(',
        r'\beye\(': 'np.eye(',
        r'\blinspace\(': 'np.linspace(',
        r'\blogspace\(': 'np.logspace(',
        r'\bsize\(': 'np.shape(',
        r'\blength\(': 'len(',
        r'\bfind\(': 'np.where(',
        r'\bmax\(': 'np.max(',
        r'\bmin\(': 'np.min(',
        r'\bmean\(': 'np.mean(',
        r'\bstd\(': 'np.std(',
        r'\bsqrt\(': 'np.sqrt(',
        r'\bsin\(': 'np.sin(',
        r'\bcos\(': 'np.cos(',
        r'\btan\(': 'np.tan(',
        r'\bexp\(': 'np.exp(',
        r'\blog\(': 'np.log(',
        r'\blog10\(': 'np.log10(',
        r'\babs\(': 'np.abs(',
        r'\bsum\(': 'np.sum(',
        r'\bplot\(': 'plt.plot(',
        r'\bfigure\(': 'plt.figure(',
        r'\bhold on': 'plt.hold(True)',
        r'\bhold off': 'plt.hold(False)',
        r'\bgrid on': 'plt.grid(True)',
        r'\bgrid off': 'plt.grid(False)',
        r'\bxlabel\(': 'plt.xlabel(',
        r'\bylabel\(': 'plt.ylabel(',
        r'\btitle\(': 'plt.title(',
        r'\blegend\(': 'plt.legend(',
        r'\bfor\b': 'for',
        r'\bwhile\b': 'while',
        r'\bif\b': 'if',
        r'\belse\b': 'else',
        r'\belseif\b': 'elif',
        r'\bend\b': '# end',
        r'\bbreak\b': 'break',
        r'\bcontinue\b': 'continue',
        r'\breturn\b': 'return',
        r'\bfunction\s+(\w+)\s*=\s*(\w+)': r'def \2(\1):',  # Muy simplificado
        r'\.\.\.': '',  # Continuación de línea
    }
    
    for patron, repl in reemplazos.items():
        codigo = re.sub(patron, repl, codigo)
    
    # Índices 1-based → 0-based (advertencia)
    codigo = re.sub(r'\((\d+)\)', lambda m: f'({int(m.group(1))-1})', codigo)
    
    return codigo


# ============================================================
# 5. FUNCIONES DE ALTO NIVEL
# ============================================================

def migrar_proyecto_matlab(carpeta_origen: str, 
                            carpeta_destino: str,
                            patrones: List[str] = None) -> Dict[str, int]:
    """
    Migra proyecto MATLAB/Simulink a bloques_crysi
    
    Args:
        carpeta_origen: Directorio con .slx, .m, .mat
        carpeta_destino: Directorio salida (JSON + CSV)
        patrones: Lista de glob patterns (ej: ['*.slx', '*.m'])
    
    Returns:
        Dict con estadísticas de migración
    """
    if patrones is None:
        patrones = ['*.slx', '*.m', '*.mat']
    
    origen = Path(carpeta_origen)
    destino = Path(carpeta_destino)
    destino.mkdir(parents=True, exist_ok=True)
    
    stats = {'slx': 0, 'm': 0, 'mat': 0, 'errores': 0}
    
    for patron in patrones:
        for archivo in origen.rglob(patron):
            try:
                if archivo.suffix == '.slx':
                    out_json = destino / f"{archivo.stem}.json"
                    convertir_slx_a_crysi(str(archivo), str(out_json))
                    stats['slx'] += 1
                elif archivo.suffix == '.m':
                    out_py = destino / f"{archivo.stem}.py"
                    codigo_m = cargar_script_m(str(archivo))
                    codigo_py = convertir_m_a_python(codigo_m)
                    out_py.write_text(codigo_py)
                    stats['m'] += 1
                elif archivo.suffix == '.mat':
                    out_csv = destino / f"{archivo.stem}.csv"
                    data = cargar_mat(str(archivo))
                    # Exportar variables principales a CSV
                    for nombre, valor in data.items():
                        if isinstance(valor, np.ndarray) and valor.ndim <= 2:
                            sub_csv = destino / f"{archivo.stem}_{nombre}.csv"
                            np.savetxt(sub_csv, valor, delimiter=',')
                    stats['mat'] += 1
            except Exception as e:
                print(f"❌ Error en {archivo}: {e}")
                stats['errores'] += 1
    
    return stats


# ============================================================
# EJEMPLO DE USO
# ============================================================

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Uso:")
        print("  python matlab_io.py archivo.slx [salida.json]")
        print("  python matlab_io.py archivo.mat")
        print("  python matlab_io.py carpeta_origen carpeta_destino")
        sys.exit(1)
    
    entrada = sys.argv[1]
    
    if entrada.endswith('.slx'):
        salida = sys.argv[2] if len(sys.argv) > 2 else None
        resultado = convertir_slx_a_crysi(entrada, salida)
        print(f"✅ Convertido: {len(resultado['bloques'])} bloques, {len(resultado['conexiones'])} conexiones")
    
    elif entrada.endswith('.mat'):
        data = cargar_mat(entrada)
        print(f"Variables en {entrada}:")
        for k, v in data.items():
            if isinstance(v, np.ndarray):
                print(f"  {k}: {v.shape} {v.dtype}")
            else:
                print(f"  {k}: {type(v).__name__} = {v}")
    
    elif Path(entrada).is_dir():
        destino = sys.argv[2] if len(sys.argv) > 2 else "crysi_out"
        stats = migrar_proyecto_matlab(entrada, destino)
        print(f"Migración completada: {stats}")