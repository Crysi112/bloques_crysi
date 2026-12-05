"""Shim for the Rust core - provides the same interface using Python implementation."""

from .modelo import Modelo as PyModelo
from .bloques import Bloque as PyBloque
from . import opcodes as _ops

class OpCode:
    SrcConst = _ops.OP_SRC_CONST
    SrcStep = _ops.OP_SRC_STEP
    SrcRamp = _ops.OP_SRC_RAMP
    SrcSin = _ops.OP_SRC_SIN
    SrcTrif = _ops.OP_SRC_TRIF
    Gain = _ops.OP_GAIN
    Sum = _ops.OP_SUM
    Clarke = _ops.OP_CLARKE
    InvClarke = _ops.OP_INV_CLARKE
    Park = _ops.OP_PARK
    InvPark = _ops.OP_INV_PARK
    Integrador = _ops.OP_INTEGRADOR
    TF = _ops.OP_TF
    PID = _ops.OP_PID
    MaqInduccion = _ops.OP_MAQ_INDUCCION
    MaqSincrona = _ops.OP_MAQ_SINCRONA
    MaqPmac = _ops.OP_MAQ_PMAC
    MaqCC = _ops.OP_MAQ_CC
    MaqDCPM = _ops.OP_MAQ_DC_PM
    PotBuck = _ops.OP_POT_BUCK
    PotBoost = _ops.OP_POT_BOOST
    PotBuckBoost = _ops.OP_POT_BUCKBOOST
    PotRect3F = _ops.OP_POT_RECT_3F
    PotInv3F = _ops.OP_POT_INV_3F
    PotInv1F = _ops.OP_POT_INV_1F
    EjeMecanico = _ops.OP_EJE_MECANICO
    PWM1F = _ops.OP_PWM_1F
    PWMSPWM = _ops.OP_PWM_SPWM
    PWMSVPWM = _ops.OP_PWM_SVPWM
    HWSerial = _ops.OP_HW_SERIAL
    Bateria = _ops.OP_BATERIA
    Saturar = _ops.OP_SATURAR
    Relay = _ops.OP_RELAY
    PulsoRect = _ops.OP_PULSO_RECT
    PLL = _ops.OP_PLL
    CargaRL3F = _ops.OP_CARGA_RL_3F
    Transformador = _ops.OP_TRANSFORMADOR
    PanelSolar = _ops.OP_PANEL_SOLAR
    MedidorPotencia = _ops.OP_MEDIDOR_POTENCIA
    Interruptor = _ops.OP_INTERRUPTOR
    Diodo = _ops.OP_DIODO
    PuenteInv3F = _ops.OP_PUENTE_INV_3F
    PuenteInv1F = _ops.OP_PUENTE_INV_1F
    Mux = _ops.OP_MUX
    Demux = _ops.OP_DEMUX
    LUT1D = _ops.OP_LUT1D
    LUT2D = _ops.OP_LUT2D
    LUT3D = _ops.OP_LUT3D
    Logico = _ops.OP_LOGICO
    Relacional = _ops.OP_RELACIONAL
    LimRapidez = _ops.OP_LIM_RAPIDEZ
    Retenedor = _ops.OP_RETENEDOR
    MaqEstados = _ops.OP_MAQ_ESTADOS
    MasaTermica = _ops.OP_MASA_TERMICA
    ResTermica = _ops.OP_RES_TERMICA
    Engranaje = _ops.OP_ENGRANAJE
    EjeFlexible = _ops.OP_EJE_FLEXIBLE
    Embrague = _ops.OP_EMBRAGUE
    SrcCSV = _ops.OP_SRC_CSV
    FalloProg = _ops.OP_FALLO_PROG
    FalloEvento = _ops.OP_FALLO_EVENTO
    Multiplicador = _ops.OP_MULTIPLICADOR
    SatVectorial = _ops.OP_SAT_VECTORIAL
    SrcTable = _ops.OP_SRC_TABLE
    BateriaECM = _ops.OP_BATERIA_ECM
    CalculoIDC = _ops.OP_CALCULO_IDC
    Vehiculo = _ops.OP_VEHICULO
    Resistencia = _ops.OP_RESISTENCIA
    Inductor = _ops.OP_INDUCTOR
    Capacitor = _ops.OP_CAPACITOR
    QD = _ops.OP_QD
    CargaPQ3F = _ops.OP_CARGA_PQ_3F
    CargaPQ1F = _ops.OP_CARGA_PQ_1F
    MNA = _ops.OP_MNA
    MutualInductor = _ops.OP_MUTUAL_INDUCTOR
    VCVS = _ops.OP_VCVS
    VCCS = _ops.OP_VCCS
    Rele50 = _ops.OP_RELE_50
    Rele51 = _ops.OP_RELE_51
    Rele46 = _ops.OP_RELE_46
    Rele27 = _ops.OP_RELE_27
    Rele59 = _ops.OP_RELE_59
    Rele81 = _ops.OP_RELE_81
    Rele24 = _ops.OP_RELE_24
    Rele49 = _ops.OP_RELE_49
    Disyuntor52 = _ops.OP_DISYUNTOR_52
    Rele86 = _ops.OP_RELE_86

PyOpCode = OpCode  # Alias for __init__.py


def sim_run(modelo, t_fin, registrar=None):
    """Run simulation to t_fin and return results."""
    return modelo.run(t_fin, registrar=registrar or ())


def sim_iniciar(modelo, registrar=None):
    """Initialize simulation."""
    return modelo.iniciar(registrar=registrar or ())


def sim_paso(modelo):
    """Step simulation."""
    return modelo.paso()


def sim_guardar(modelo, buffer=None):
    """Save simulation state."""
    return modelo.guardar_estado(buffer)


def sim_restaurar(modelo, buffer=None):
    """Restore simulation state."""
    return modelo.restaurar_estado(buffer)


Modelo = PyModelo
Bloque = PyBloque

# Export opcode constants at module level for __init__.py
SrcConst = OpCode.SrcConst
SrcStep = OpCode.SrcStep
SrcRamp = OpCode.SrcRamp
SrcSin = OpCode.SrcSin
SrcTrif = OpCode.SrcTrif
Gain = OpCode.Gain
Sum = OpCode.Sum
Clarke = OpCode.Clarke
InvClarke = OpCode.InvClarke
Park = OpCode.Park
InvPark = OpCode.InvPark
Integrador = OpCode.Integrador
TF = OpCode.TF
PID = OpCode.PID
MaqInduccion = OpCode.MaqInduccion
MaqSincrona = OpCode.MaqSincrona
MaqPmac = OpCode.MaqPmac
MaqCC = OpCode.MaqCC
MaqDCPM = OpCode.MaqDCPM
PotBuck = OpCode.PotBuck
PotBoost = OpCode.PotBoost
PotBuckBoost = OpCode.PotBuckBoost
PotRect3F = OpCode.PotRect3F
PotInv3F = OpCode.PotInv3F
PotInv1F = OpCode.PotInv1F
EjeMecanico = OpCode.EjeMecanico
PWM1F = OpCode.PWM1F
PWMSPWM = OpCode.PWMSPWM
PWMSVPWM = OpCode.PWMSVPWM
HWSerial = OpCode.HWSerial
Bateria = OpCode.Bateria
Saturar = OpCode.Saturar
Relay = OpCode.Relay
PulsoRect = OpCode.PulsoRect
PLL = OpCode.PLL
CargaRL3F = OpCode.CargaRL3F
Transformador = OpCode.Transformador
PanelSolar = OpCode.PanelSolar
MedidorPotencia = OpCode.MedidorPotencia
Interruptor = OpCode.Interruptor
Diodo = OpCode.Diodo
PuenteInv3F = OpCode.PuenteInv3F
PuenteInv1F = OpCode.PuenteInv1F
Mux = OpCode.Mux
Demux = OpCode.Demux
LUT1D = OpCode.LUT1D
LUT2D = OpCode.LUT2D
LUT3D = OpCode.LUT3D
Logico = OpCode.Logico
Relacional = OpCode.Relacional
LimRapidez = OpCode.LimRapidez
Retenedor = OpCode.Retenedor
MaqEstados = OpCode.MaqEstados
MasaTermica = OpCode.MasaTermica
ResTermica = OpCode.ResTermica
Engranaje = OpCode.Engranaje
EjeFlexible = OpCode.EjeFlexible
Embrague = OpCode.Embrague
SrcCSV = OpCode.SrcCSV
FalloProg = OpCode.FalloProg
FalloEvento = OpCode.FalloEvento
Multiplicador = OpCode.Multiplicador
SatVectorial = OpCode.SatVectorial
SrcTable = OpCode.SrcTable
BateriaECM = OpCode.BateriaECM
CalculoIDC = OpCode.CalculoIDC
Vehiculo = OpCode.Vehiculo
Resistencia = OpCode.Resistencia
Inductor = OpCode.Inductor
Capacitor = OpCode.Capacitor
QD = OpCode.QD
CargaPQ3F = OpCode.CargaPQ3F
CargaPQ1F = OpCode.CargaPQ1F
MNA = OpCode.MNA
MutualInductor = OpCode.MutualInductor
VCVS = OpCode.VCVS
VCCS = OpCode.VCCS
Rele50 = OpCode.Rele50
Rele51 = OpCode.Rele51
Rele46 = OpCode.Rele46
Rele27 = OpCode.Rele27
Rele59 = OpCode.Rele59
Rele81 = OpCode.Rele81
Rele24 = OpCode.Rele24
Rele49 = OpCode.Rele49
Disyuntor52 = OpCode.Disyuntor52
Rele86 = OpCode.Rele86

__all__ = [
    'OpCode', 'Modelo', 'Bloque', 'sim_run', 'sim_iniciar', 'sim_paso',
    'sim_guardar', 'sim_restaurar',
    'SrcConst', 'SrcStep', 'SrcRamp', 'SrcSin', 'SrcTrif',
    'Gain', 'Sum', 'Clarke', 'InvClarke', 'Park', 'InvPark',
    'Integrador', 'TF', 'PID',
    'MaqInduccion', 'MaqSincrona', 'MaqPmac', 'MaqCC', 'MaqDCPM',
    'PotBuck', 'PotBoost', 'PotBuckBoost', 'PotRect3F', 'PotInv3F', 'PotInv1F',
    'EjeMecanico', 'PWM1F', 'PWMSPWM', 'PWMSVPWM', 'HWSerial',
    'Bateria', 'Saturar', 'Relay', 'PulsoRect', 'PLL',
    'CargaRL3F', 'Transformador', 'PanelSolar', 'MedidorPotencia',
    'Interruptor', 'Diodo', 'PuenteInv3F', 'PuenteInv1F',
    'Mux', 'Demux', 'LUT1D', 'LUT2D', 'LUT3D', 'Logico', 'Relacional',
    'LimRapidez', 'Retenedor', 'MaqEstados', 'MasaTermica', 'ResTermica',
    'Engranaje', 'EjeFlexible', 'Embrague', 'SrcCSV', 'FalloProg', 'FalloEvento',
    'Multiplicador', 'SatVectorial', 'SrcTable', 'BateriaECM', 'CalculoIDC',
    'Vehiculo', 'Resistencia', 'Inductor', 'Capacitor', 'QD',
    'CargaPQ3F', 'CargaPQ1F', 'MNA', 'MutualInductor', 'VCVS', 'VCCS',
    'Rele50', 'Rele51', 'Rele46', 'Rele27', 'Rele59', 'Rele81', 'Rele24', 'Rele49',
    'Disyuntor52', 'Rele86',
]