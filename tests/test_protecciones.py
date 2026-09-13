"""Protecciones ANSI 50/51 en el motor C: TCC analitica vs simulacion."""

import numpy as np
import numpy.testing as npt

from bloques_crysi import (
    Modelo, FuenteConstante, FuenteEscalon, crear_proteccion,
)


def _canal(res, nombre):
    d = np.asarray(res[nombre])
    return d if d.ndim == 1 else d[:, 0]


def test_curva_inversa_51():
    pickup = 100.0
    tds = 1.0
    m = 3.0
    t_ansi = tds * (19.61 / (m ** 2 - 1.0) + 0.491)
    dt = 1e-3
    modelo = Modelo(dt=dt)
    with modelo:
        src = modelo.add(FuenteConstante("i_falla", m * pickup))
        r51 = modelo.add(crear_proteccion(
            "51P", "51_Test", I_pickup=pickup, dial_tds=tds,
            tipo_curva="IEEE_VERY_INVERSE"))
        modelo.conectar(src.salida, r51.entrada)
        modelo.scope("TCC", r51.salida[0])
    res = modelo.run(t_fin=t_ansi * 1.2)
    trip = _canal(res, "TCC")
    t_sim = res.t[int(np.argmax(trip > 0.5))]
    assert trip[-1] == 1.0
    npt.assert_allclose(t_sim, t_ansi, rtol=0.05)


def test_instantaneo_50():
    inom = 20.0
    dt = 1e-3
    t_falla = 0.005
    modelo = Modelo(dt=dt)
    with modelo:
        src = modelo.add(FuenteEscalon(
            "falla", valor_final=10.0 * inom, t_paso=t_falla,
            valor_inicial=0.5 * inom))
        r50 = modelo.add(crear_proteccion(
            "50P", "50_Test", I_pickup=5.0 * inom, t_retardo=0.0))
        modelo.conectar(src.salida, r50.entrada)
        modelo.scope("T50", r50.salida[0])
    res = modelo.run(t_fin=0.02)
    trip = _canal(res, "T50")
    assert np.all(trip[res.t < t_falla] == 0.0)
    i_trip = int(np.argmax(trip > 0.5))
    assert trip[i_trip] == 1.0
    assert res.t[i_trip] - t_falla <= dt
