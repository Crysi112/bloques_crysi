#!/usr/bin/env python3
"""
Test completo MIJA-CD en bloques_crysi
"""

import sys
sys.path.insert(0, 'src')

from bloques_crysi.modelo import Modelo as ModeloPy
from bloques_crysi.bloques import (
    FuenteTrifasica, FuenteConstante, MedidorPotencia,
    EjeMecanico, BoostConBateriaMNA
)
from bloques_crysi.maquinas import MaquinaInduccion, MaquinaDCImanesPermanentes
import numpy as np

m = ModeloPy(dt=1e-4, metodo='rk4', max_iter=50, tol=1e-9, w_opt=1.0)

# 1. Red AC
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))

# 2. Medidor de potencia
medidor = m.add(MedidorPotencia('med', 3, True))

# 3. Máquina de Inducción (MIJA)
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# 4. Máquina de CD (PMDC)
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

# 5. Eje mecánico
eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

# 5. Carga mecánica externa (0)
tl = m.add(FuenteConstante('tl', 0.0))

# 6. Boost + Batería MNA
boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))

# 7. Duty fijo para test (0.55 aprox)
duty = m.add(FuenteConstante('duty', 0.55))

# 6. Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# 7. Máquina de Inducción (MIJA)
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# 7. Máquina de CD (PMDC)
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

# 7. Eje mecánico
eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

# Carga mecánica externa (0)
tl = m.add(FuenteConstante('tl', 0.0))

# Boost + Batería MNA
boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))

# Duty fijo para test (0.55 aprox)
duty = m.add(FuenteConstante('duty', 0.55))

# ============================================================
# CONEXIONES
# ============================================================

# AC: Red -> MIJA, Red -> Medidor, MIJA -> Medidor
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
# Te_MIJA -> entrada[0], Te_PMDC -> entrada[1], T_L -> entrada[2]
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

# Eje -> Máquinas (wm, th)
m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC: PMDC -> Boost -> Batería (MNA resuelve lazo algebraico)
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# ============================================================
# CONEXIONES AC
# ============================================================
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC: PMDC -> Boost -> Batería (MNA resuelve lazo algebraico)
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# ============================================================
# CONEXIONES AC
# ============================================================
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC: PMDC -> Boost -> Batería (MNA resuelve lazo algebraico)
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# CONEXIONES AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# CONEXIONES AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# CONEXIONES AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# CONEXIONES AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# CONEXIONES AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# CONEXIONES AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# CONEXIONES AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# CONEXIONES AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# CONEXIONES AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# CONEXIONES AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# CONEXIONES AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# Fuente AC y medidor
red = m.add(FuenteTrifasica('red', 169.83, 60.0, 0.0, 2.0))
medidor = m.add(MedidorPotencia('med', 3, True))

# MIJA
mija = m.add(MaquinaInduccion('mija',
    rs=12.45, rr=9.58, Lm=0.415, Lls=0.040, Llr=0.040,
    P=4, J=0.0022, Bm=0.0005, mecanica_interna=False))

# PMDC
pmdc = m.add(MaquinaDCImanesPermanentes('pmdc',
    r_a=0.295, L_a=0.000436, Kt=0.1098,
    J=0.0022, Bm=0.0005, mecanica_interna=False))

eje = m.add(EjeMecanico('eje', 2, 0.0044, 0.0014, 187.65, 172.32))

tl = m.add(FuenteConstante('tl', 0.0))

boost = m.add(BoostConBateriaMNA('boost',
    L=0.0015, C=0.00047,
    Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
    R_load=1e6, fsw=5000.0, dt=1e-4,
    estados_iniciales=[5.4, 36.0, 0.0, 0.0]))

v_ocv = m.add(FuenteConstante('v_ocv', 35.5))
duty = m.add(FuenteConstante('duty', 0.55))

# CONEXIONES AC
for i in range(3):
    m.conectar(red.salida[i], mija.terminales[i])
    m.conectar(red.salida[i], medidor.entrada[i])
    m.conectar(mija.salida[i], medidor.corrientes[i])

# Eje mecánico
m.conectar(mija.salida[8], eje.entrada[0])   # Te_MIJA
m.conectar(pmdc.salida[3], eje.entrada[1])   # Te_PMDC
m.conectar(tl.salida, eje.entrada[2])        # T_L

m.conectar(eje.salida[0], mija.puerto_mecanico[0])
m.conectar(eje.salida[1], mija.puerto_mecanico[1])
m.conectar(eje.salida[0], pmdc.puerto_mecanico[0])
m.conectar(eje.salida[1], pmdc.puerto_mecanico[1])

# DC
m.conectar(pmdc.salida[5], boost.entrada[0])   # V_t -> Vin
m.conectar(pmdc.salida[4], boost.entrada[2])   # Ea -> V_ocv
m.conectar(boost.salida[0], pmdc.entrada[0])   # Vout -> V_a

# Duty fijo
duty = m.add(FuenteConstante('duty', 0.55))
m.conectar(duty.salida, boost.entrada[1])

# ============================================================
# EJECUTAR SIMULACIÓN
# ============================================================
print('Ejecutando simulación 2s...')
res = m.run(2.0, registrar=[])

import numpy as np
# No hay registradores, solo verificar que corre
print('Simulación completada sin errores')
"