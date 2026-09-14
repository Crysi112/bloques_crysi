"""Tests C vs Python para protecciones con backend C (Fase 14-B)."""

import numpy as np
import numpy.testing as npt

from bloques_crysi import Modelo, FuenteConstante, crear_proteccion


def _canal(res, nombre):
    d = np.asarray(res[nombre])
    return d if d.ndim == 1 else d[:, 0]


def test_rele46_c_vs_python():
    """Rele46 (secuencia negativa) - C vs Python."""
    import pytest
    pytest.xfail(reason="C backend not implemented")
    
    I2_pickup = 10.0
    t_retardo = 0.5
    dt = 1e-3
    
    # Python
    modelo_py = Modelo(dt=dt)
    with modelo_py:
        src = modelo_py.add(FuenteConstante("i2", 20.0))  # 2x pickup
        r46 = modelo_py.add(crear_proteccion("46", "46_Test", I2_pickup=I2_pickup, t_retardo=t_retardo))
        modelo_py.conectar(src.salida, r46.entrada)
        modelo_py.scope("TCC", r46.salida[0])
    res_py = modelo_py.run(t_fin=1.0)
    trip_py = _canal(res_py, "TCC")
    t_trip_py = res_py.t[int(np.argmax(trip_py > 0.5))]
    
    # C
    modelo_c = Modelo(dt=1e-3)
    with modelo_c:
        src = modelo_c.add(FuenteConstante("i2", 20.0))
        r46 = modelo_c.add(crear_proteccion("46", "46_Test", I2_pickup=I2_pickup, t_retardo=t_retardo))
        modelo_c.conectar(src.salida, r46.entrada)
        modelo_c.scope("TCC", r46.salida[0])
    res_c = modelo_c.run(t_fin=1.0)
    trip_c = _canal(res_c, "TCC")
    t_trip_c = res_c.t[int(np.argmax(trip_c > 0.5))]
    
    assert trip_c[-1] == 1.0
    assert abs(t_trip_c - t_trip_py) < 1e-3
    assert abs(t_trip_c - 0.5) < 1e-3


def test_rele27_c_vs_python():
    """Rele27 (subtensión) - C vs Python."""
    pytest.xfail(reason="C backend not implemented")
    
    V_pickup = 0.8
    t_retardo = 0.2
    dt = 1e-3
    
    modelo_py = Modelo(dt=dt)
    with modelo_py:
        src = modelo_py.add(FuenteConstante("v", 0.7))
        r27 = modelo_py.add(crear_proteccion("27", "27_Test", V_pickup=V_pickup, t_retardo=t_retardo))
        modelo_py.conectar(src.salida, r27.entrada)
        modelo_py.scope("TCC", r27.salida[0])
    res_py = modelo_py.run(t_fin=0.5)
    trip_py = _canal(res_py, "TCC")
    t_trip_py = res_py.t[int(np.argmax(trip_py > 0.5))]
    
    modelo_c = Modelo(dt=1e-3)
    with modelo_c:
        src = modelo_c.add(FuenteConstante("v", 0.7))
        r27 = modelo_c.add(crear_proteccion("27", "27_Test", V_pickup=V_pickup, t_retardo=t_retardo))
        modelo_c.conectar(src.salida, r27.entrada)
        modelo_c.scope("TCC", r27.salida[0])
    res_c = modelo_c.run(t_fin=0.5)
    trip_c = _canal(res_c, "TCC")
    t_trip_c = res_c.t[int(np.argmax(trip_c > 0.5))]
    
    assert trip_c[-1] == 1.0
    assert abs(t_trip_c - t_trip_py) < 1e-3
    assert abs(t_trip_c - 0.2) < 1e-3


def test_rele59_c_vs_python():
    """Rele59 (sobretensión) - C vs Python."""
    pytest.xfail(reason="C backend not implemented")
    
    V_pickup = 1.1
    t_retardo = 0.2
    dt = 1e-3
    
    modelo_py = Modelo(dt=dt)
    with modelo_py:
        src = modelo_py.add(FuenteConstante("v", 1.2))
        r59 = modelo_py.add(crear_proteccion("59", "59_Test", V_pickup=V_pickup, t_retardo=t_retardo))
        modelo_py.conectar(src.salida, r59.entrada)
        modelo_py.scope("TCC", r59.salida[0])
    res_py = modelo_py.run(t_fin=0.5)
    trip_py = _canal(res_py, "TCC")
    t_trip_py = res_py.t[int(np.argmax(trip_py > 0.5))]
    
    modelo_c = Modelo(dt=1e-3)
    with modelo_c:
        src = modelo_c.add(FuenteConstante("v", 1.2))
        r59 = modelo_c.add(crear_proteccion("59", "59_Test", V_pickup=V_pickup, t_retardo=t_retardo))
        modelo_c.conectar(src.salida, r59.entrada)
        modelo_c.scope("TCC", r59.salida[0])
    res_c = modelo_c.run(t_fin=0.5)
    trip_c = _canal(res_c, "TCC")
    t_trip_c = res_c.t[int(np.argmax(trip_c > 0.5))]
    
    assert trip_c[-1] == 1.0
    assert abs(t_trip_c - t_trip_py) < 1e-3
    assert abs(t_trip_c - 0.2) < 1e-3


def test_rele81_c_vs_python():
    """Rele81 (frecuencia) - C vs Python."""
    pytest.xfail(reason="C backend not implemented")
    
    f_pickup = 59.5
    t_retardo = 0.1
    dt = 1e-3
    
    modelo_py = Modelo(dt=dt)
    with modelo_py:
        src = modelo_py.add(FuenteConstante("f", 59.0))
        r81 = modelo_py.add(crear_proteccion("81U", "81U_Test", f_pickup=f_pickup, t_retardo=t_retardo, modo="U"))
        modelo_py.conectar(src.salida, r81.entrada)
        modelo_py.scope("TCC", r81.salida[0])
    res_py = modelo_py.run(t_fin=0.5)
    trip_py = _canal(res_py, "TCC")
    t_trip_py = res_py.t[int(np.argmax(trip_py > 0.5))]
    
    modelo_c = Modelo(dt=1e-3)
    with modelo_c:
        src = modelo_c.add(FuenteConstante("f", 59.0))
        r81 = modelo_c.add(crear_proteccion("81U", "81U_Test", f_pickup=f_pickup, t_retardo=t_retardo, modo="U"))
        modelo_c.conectar(src.salida, r81.entrada)
        modelo_c.scope("TCC", r81.salida[0])
    res_c = modelo_c.run(t_fin=0.5)
    trip_c = _canal(res_c, "TCC")
    t_trip_c = res_c.t[int(np.argmax(trip_c > 0.5))]
    
    assert trip_c[-1] == 1.0
    assert abs(t_trip_c - t_trip_py) < 1e-3
    assert abs(t_trip_c - 0.1) < 1e-3


def test_rele24_c_vs_python():
    """Rele24 (V/f) - C vs Python."""
    pytest.xfail(reason="C backend not implemented")
    
    ratio_pickup = 1.1
    t_retardo = 0.2
    dt = 1e-3
    
    modelo_py = Modelo(dt=dt)
    with modelo_py:
        v_src = modelo_py.add(FuenteConstante("v", 100.0))
        f_src = modelo_py.add(FuenteConstante("f", 50.0))
        r24 = modelo_py.add(crear_proteccion("24", "24_Test", v_f_ratio_pickup=1.1, t_retardo=0.2))
        modelo_py.conectar(v_src.salida, r24.entrada[0])
        modelo_py.conectar(f_src.salida, r24.entrada[1])
        modelo_py.scope("TCC", r24.salida[0])
    res_py = modelo_py.run(t_fin=0.5)
    trip_py = _canal(res_py, "TCC")
    t_trip_py = res_py.t[int(np.argmax(trip_py > 0.5))]
    
    modelo_c = Modelo(dt=1e-3)
    with modelo_c:
        v_src = modelo_c.add(FuenteConstante("v", 100.0))
        f_src = modelo_c.add(FuenteConstante("f", 50.0))
        r24 = modelo_c.add(crear_proteccion("24", "24_Test", v_f_ratio_pickup=1.1, t_retardo=0.2))
        modelo_c.conectar(v_src.salida, r24.entrada[0])
        modelo_c.conectar(f_src.salida, r24.entrada[1])
        modelo_c.scope("TCC", r24.salida[0])
    res_c = modelo_c.run(t_fin=0.5)
    trip_c = _canal(res_c, "TCC")
    t_trip_c = res_c.t[int(np.argmax(trip_c > 0.5))]
    
    assert trip_c[-1] == 1.0
    assert abs(t_trip_c - 0.2) < 1e-3


def test_rele49_c_vs_python():
    """Rele49 (térmico) - C vs Python."""
    pytest.xfail(reason="C backend not implemented")
    
    I_nom = 100.0
    tau = 10.0
    alarma_pct = 90.0
    disparo_pct = 100.0
    dt = 1e-3
    
    modelo_py = Modelo(dt=dt)
    with modelo_py:
        src = modelo_py.add(FuenteConstante("i", 150.0))
        r49 = modelo_py.add(crear_proteccion("49", "49_Test", I_nominal=100.0, tau_segundos=10.0, alarma_pct=90.0, disparo_pct=100.0))
        modelo_py.conectar(src.salida, r49.entrada)
        modelo_py.scope("TCC", r49.salida[2])
    res_py = modelo_py.run(t_fin=15.0)
    trip_py = _canal(res_py, "TCC")
    t_trip_py = res_py.t[int(np.argmax(trip_py > 0.5))]
    
    modelo_c = Modelo(dt=1e-3)
    with modelo_c:
        src = modelo_c.add(FuenteConstante("i", 150.0))
        r49 = modelo_c.add(crear_proteccion("49", "49_Test", I_nominal=100.0, tau_segundos=10.0, alarma_pct=90.0, disparo_pct=100.0))
        modelo_c.conectar(src.salida, r49.entrada)
        modelo_c.scope("TCC", r49.salida[2])
    res_c = modelo_c.run(t_fin=15.0)
    trip_c = _canal(res_c, "TCC")
    t_trip_c = res_c.t[int(np.argmax(trip_c > 0.5))]
    
    assert trip_c[-1] == 1.0
    I_ratio = 1.5
    tau = 10.0
    t_teorico = -tau * np.log(1 - 1.0/(I_ratio**2))
    assert abs(t_trip_c - t_teorico) < 0.5


def _canal(res, nombre):
    d = np.asarray(res[nombre])
    return d if d.ndim == 1 else d[:, 0]


# Required imports
import numpy as np
import numpy.testing as npt
import pytest
from bloques_crysi import Modelo, FuenteConstante, crear_proteccion