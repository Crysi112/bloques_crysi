#!/usr/bin/env python3
"""
Carga y ejecuta el modelo JSON que ya funciona (modelo_mija_cd.json)
"""

import sys
import json
import numpy as np
sys.path.insert(0, '/home/crysi/OneDrive/bloques_crysi/src')

from bloques_crysi.modelo import Modelo
from bloques_crysi import (
    FuenteTrifasica, FuenteConstante, FuenteEscalon, FuenteTabla,
    MaquinaInduccion, MaquinaDCImanesPermanentes,
    EjeMecanico, BoostConBateriaMNA,
    MedidorPotencia, PID, Suma, Ganancia, Saturar, Scope
)

def load_and_run_model(json_path, t_final=None):
    """Carga un modelo desde JSON y lo ejecuta."""
    
    with open(json_path) as f:
        data = json.load(f)
    
    dt = data.get('dt', 1e-4)
    metodo = data.get('metodo', 'rk4')
    if t_final is None:
        t_final = data.get('t_final', 5.0)
    
    print(f"Modelo: dt={dt}, metodo={metodo}, t_final={t_final}")
    
    m = Modelo(dt=dt, metodo=metodo, max_iter=50, tol=1e-9, w_opt=1.0)
    
    # Crear bloques
    bloques = {}
    for b_data in data['bloques']:
        tipo = b_data['tipo']
        nombre = b_data['nombre']
        params = b_data.get('params', {})
        estados_iniciales = b_data.get('estados_iniciales')
        
        if tipo == 'FuenteTrifasica':
            b = m.add(FuenteTrifasica(nombre, **params))
        elif tipo == 'FuenteConstante':
            b = m.add(FuenteConstante(nombre, params.get('valor', 0.0)))
        elif tipo == 'FuenteEscalon':
            b = m.add(FuenteEscalon(nombre, 
                valor_inicial=params.get('valor_inicial', 0.0),
                valor_final=params.get('valor_final', 1.0),
                t_paso=params.get('t_paso', 1.0)))
        elif tipo == 'FuenteTabla':
            b = m.add(FuenteTabla(nombre, puntos=params.get('tabla', [])))
        elif tipo == 'MaquinaInduccion':
            b = m.add(MaquinaInduccion(nombre, 
                rs=params.get('rs'), rr=params.get('rr'), Lm=params.get('Lm'),
                Lls=params.get('Lls'), Llr=params.get('Llr'),
                P=params.get('P'), J=params.get('J'), Bm=params.get('Bm', 0.0),
                mecanica_interna=params.get('mecanica_interna', False),
                estados_iniciales=estados_iniciales))
        elif tipo == 'MaquinaDCImanesPermanentes':
            b = m.add(MaquinaDCImanesPermanentes(nombre,
                r_a=params.get('r_a'), L_a=params.get('L_a'), Kt=params.get('Kt'),
                J=params.get('J'), Bm=params.get('Bm', 0.0),
                mecanica_interna=params.get('mecanica_interna', False),
                estados_iniciales=estados_iniciales))
        elif tipo == 'EjeMecanico':
            b = m.add(EjeMecanico(nombre,
                n_maquinas=params.get('n_maquinas', 2),
                J_eq=params.get('J_eq', 0.1),
                Bm_eq=params.get('Bm_eq', 0.0),
                wm_init=params.get('wm_init', 0.0),
                th_init=params.get('th_init', 0.0),
                estados_iniciales=estados_iniciales))
        elif tipo == 'BoostConBateriaMNA':
            b = m.add(BoostConBateriaMNA(nombre,
                L=params.get('L'), C=params.get('C'),
                Vbat_nom=params.get('Vbat_nom'), R_bat=params.get('R_bat'),
                Q_bat=params.get('Q_bat'), SOC_init=params.get('SOC_init'),
                R_load=params.get('R_load'), fsw=params.get('fsw'),
                dt=params.get('dt'),
                estados_iniciales=estados_iniciales))
        elif tipo == 'MedidorPotencia':
            b = m.add(MedidorPotencia(nombre, fases=params.get('fases', 3), con_Q=params.get('con_Q', True)))
        elif tipo == 'PID':
            b = m.add(PID(nombre,
                Kp=params.get('kp'), Ki=params.get('ki'), Kd=params.get('kd', 0.0),
                Tf=params.get('tf', 0.0), u_min=params.get('u_min', -1e12),
                u_max=params.get('u_max', 1e12)))
        elif tipo == 'Suma':
            signos = params.get('signos', [1.0, -1.0])
            if isinstance(signos, str):
                signos = [1.0 if c == '+' else -1.0 for c in signos]
            b = m.add(Suma(nombre, signos=signos))
        elif tipo == 'Ganancia':
            b = m.add(Ganancia(nombre, params.get('valor', 1.0)))
        elif tipo == 'Saturar':
            b = m.add(Saturar(nombre, u_min=params.get('u_min', 0.0), u_max=params.get('u_max', 1.0)))
        elif tipo == 'Multiplicador':
            b = m.add(Multiplicador(nombre))
        elif tipo == 'Scope':
            # Scope se crea sin parámetros adicionales
            b = m.add(Scope(nombre, anchos=params.get('anchos', [1]), 
                          guiones=params.get('guiones'), titulo=params.get('titulo'),
                          mostrar=False))
        else:
            print(f"Tipo desconocido: {tipo}")
            continue
        
        bloques[nombre] = b
        print(f"  Creado: {nombre} ({tipo})")
    
    # Conectar bloques
    for c in data.get('conexiones', []):
        de_id = c['de'][0]
        de_port = c['de'][1]
        a_id = c['a'][0]
        a_port = c['a'][1]
        
        de_bloque = list(data['bloques'])[de_id - 1]['nombre']
        a_bloque = list(data['bloques'])[a_id - 1]['nombre']
        
        # Buscar los puertos por índice
        de_obj = bloques[de_bloque]
        a_obj = bloques[a_bloque]
        
        # Conectar usando índices de puerto
        # Para bloques simples, usamos salida/entrada
        if hasattr(de_obj, 'salida') and hasattr(a_obj, 'entrada'):
            m.conectar(de_obj.salida[de_port], a_obj.entrada[a_port])
        else:
            print(f"  Conexión especial: {de_bloque}[{de_port}] -> {a_bloque}[{a_port}]")
    
    print(f"Ejecutando simulación {t_final}s...")
    res = m.run(t_final, registrar=list(bloques.values()))
    
    return res, bloques, data


def analyze_results(res, data):
    """Analiza resultados comparando con tesis."""
    t = res.t
    
    # Buscar scopes de potencia
    for b_data in data['bloques']:
        if b_data['tipo'] == 'Scope' and 'Potencia' in b_data.get('nombre', ''):
            scope_name = b_data['nombre']
            scope_data = np.asarray(res.get_2d(scope_name))
            print(f"\n{scope_name}: shape={scope_data.shape}")
            if scope_data.shape[1] >= 2:
                P_ref = scope_data[:, 0]
                P_med = scope_data[:, 1]
                print(f"  P_ref final: {P_ref[-1]:.1f}")
                print(f"  P_med final: {P_med[-1]:.1f}")
                ess = abs(P_ref[-1] - P_med[-1]) / abs(P_ref[-1]) * 100 if P_ref[-1] != 0 else 0
                print(f"  ess: {ess:.2f}%")
    
    # Buscar scope de duty
    for b_data in data['bloques']:
        if b_data['tipo'] == 'Scope' and 'Duty' in b_data.get('nombre', ''):
            scope_name = b_data['nombre']
            duty = np.asarray(res.get(scope_name)).ravel()
            print(f"\n{scope_name}: duty final = {duty[-1]:.4f}")
    
    # Buscar scope mecánico
    for b_data in data['bloques']:
        if b_data['tipo'] == 'Scope' and 'Mecanico' in b_data.get('nombre', '') or 'Mec' in b_data.get('nombre', ''):
            scope_name = b_data['nombre']
            mec_data = np.asarray(res.get_2d(scope_name))
            print(f"\n{scope_name}: shape={mec_data.shape}")
            if mec_data.shape[1] >= 1:
                wm = mec_data[:, 0]
                print(f"  wm final: {wm[-1]:.1f} rad/s = {wm[-1]*60/(2*np.pi):.1f} RPM")
            if mec_data.shape[1] >= 3:
                Te_pmdc = mec_data[:, 2]
                print(f"  Te final: {Te_pmdc[-1]:.4f} Nm")


if __name__ == "__main__":
    print("="*60)
    print("EJECUTANDO MODELO JSON: modelo_mija_cd.json")
    print("="*60)
    
    res, bloques, data = load_and_run_model(
        '/home/crysi/OneDrive/bloques_crysi/gui/modelo_mija_cd.json',
        t_final=5.0
    )
    
    analyze_results(res, data)
    
    print("\n" + "="*60)
    print("COMPLETADO")
    print("="*60)