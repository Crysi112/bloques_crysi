import numpy as np
from . import opcodes as ops
from .bloques import Bloque
from .puertos import Puerto
from .mna import SubredMNA, Nodo, MNAInductor, MNACapacitor, MNAResistor, VSource, Switch, Diodo

class ConvertidorDC_DC(Bloque):
    n_in = 2
    n_out = 2
    n_state = 2
    NOMBRES = ["vout", "iL"]
    def __init__(self, nombre, L, C, R, estados_iniciales=None):
        super().__init__(nombre)
        self.param = [float(L), float(C), float(R)]
        self.etiqueta = f"{self.etiqueta}(L={L}, C={C}, R={R})"
        if estados_iniciales is not None:
            self.estados_iniciales = [float(x) for x in estados_iniciales]
        else:
            self.estados_iniciales = [0.0, 0.0]
        self.entrada = Puerto(self, "ent", 0, 1)
        self.d = Puerto(self, "ent", 1, 1)
        self.salida = Puerto(self, "sal", 0, 2)

class BoostConBateriaMNA(Bloque):
    """
    Boost converter + batería en una sola subred MNA.
    Fuerza KCL en el nodo de salida: i_C = (1-d)*i_L - i_bat
    Entradas: [Vin, duty, V_ocv]  (V_ocv = voltaje de circuito abierto de la batería según SOC)
    Salidas: [Vout, I_L, I_bat]
    Batería: n_vout -- R_bat -- n_vbat_int -- V_ocv (fuente) -- GND
    """
    op = ops.OP_MNA
    etiqueta = "BoostBateriaMNA"

    def __init__(self, nombre, L=1.5e-3, C=470e-6, 
                 Vbat_nom=36.0, R_bat=0.018, Q_bat=20.0, SOC_init=50.0,
                 R_load=1e6, fsw=20000.0, dt=1e-4,
                 estados_iniciales=None):
        super().__init__(nombre)
        
        # Nodos: 0=GND, 1=Vin (entrada PMDC), 2=Nodo switch, 3=Vout/Bat+, 4=nodo interno batería
        n_gnd = Nodo("0")
        n_vin = Nodo("vin")
        n_sw = Nodo("sw")
        n_vout = Nodo("vout")
        n_vbat_int = Nodo("vbat_int")
        
        # Componentes MNA
        componentes = []
        
        # Fuente de voltaje de entrada Vin (idx_u=0)
        componentes.append(VSource("Vin_src", n_vin, n_gnd, idx_u=0))
        
        # Inductor Boost entre Vin y nodo switch
        componentes.append(MNAInductor("L_boost", n_vin, n_sw, L))
        
        # Switch MOSFET (controlado por duty) entre nodo switch y GND
        # idx_u = 1 (duty cycle)
        componentes.append(Switch("sw_mosfet", n_sw, n_gnd, idx_ctrl=1, Ron=1e-3, Roff=1e6))
        
        # Diodo entre nodo switch y Vout
        componentes.append(Diodo("d_boost", n_sw, n_vout, Ron=1e-3, Roff=1e6, Vf=0.7))
        
        # Capacitor de salida entre Vout y GND
        componentes.append(MNACapacitor("C_out", n_vout, n_gnd, C))
        
        # Batería: V_ocv (entrada idx_u=2) con R_bat en serie
        # n_vout -- R_bat -- n_vbat_int -- V_ocv -- GND
        componentes.append(MNAResistor("R_bat", n_vout, n_vbat_int, R_bat))
        # Fuente de voltaje V_ocv variable (idx_u=2) - representa OCV(SOC)
        componentes.append(VSource("V_ocv", n_vbat_int, n_gnd, idx_u=2))
        
        # Carga opcional en paralelo
        if R_load < 1e5:
            componentes.append(MNAResistor("R_load", n_vout, n_gnd, R_load))
        
        # Mediciones: Vout, I_L (corriente del inductor), I_bat (corriente de V_ocv)
        ind_boost = [c for c in componentes if isinstance(c, MNAInductor) and c.nombre == "L_boost"][0]
        v_ocv = [c for c in componentes if isinstance(c, VSource) and c.nombre == "V_ocv"][0]
        
        mediciones_v = [(n_vout, n_gnd)]  # Vout
        mediciones_i = [ind_boost, v_ocv]  # I_L, I_bat
        
        # Crear subred MNA
        mna = SubredMNA(
            nombre=f"{nombre}_mna",
            nodos=[n_gnd, n_vin, n_sw, n_vout, n_vbat_int],
            componentes=componentes,
            dt=dt,
            mediciones_v=mediciones_v,
            mediciones_i=mediciones_i,
            metodo=0  # Backward Euler
        )
        
        # Copiar parámetros del MNA
        self.op = mna.op
        self.n_in = mna.n_in  # 3: Vin, duty, V_ocv
        self.n_out = mna.n_out  # 3: Vout, I_L, I_bat
        self.n_state = mna.n_state
        self.param = mna.param
        self.entrada = Puerto(self, "ent", 0, self.n_in)
        self.salida = Puerto(self, "sal", 0, self.n_out)
        self.etiqueta = f"BoostBateriaMNA(L={L}, C={C}, Vbat={Vbat_nom}, Rbat={R_bat})"
        
        if estados_iniciales is not None:
            self.estados_iniciales = [float(x) for x in estados_iniciales]
        else:
            self.estados_iniciales = [0.0] * self.n_state
        
        # Guardar parámetros de batería para cálculo de SOC
        self.Vbat_nom = float(Vbat_nom)
        self.R_bat = float(R_bat)
        self.Q_bat = float(Q_bat) * 3600.0  # Ah a Coulombs
        self.SOC_init = float(SOC_init)
        
        self.NOMBRES = ["Vout", "I_L", "I_bat"]


class BoostConmutadoPWM(Bloque):
    """
    Boost converter conmutado con PWM a 5 kHz + bateria + armadura PMDC.
    Modelo discreto con conmutación real (no promediado), implementado en C.
    
    Entradas: [E_a (FEM PMDC), duty, V_ocv]
    Salidas: [Vout (V_bat), I_L (i_a), I_bat]
    
    Topologia:
    E_a -- Ra -- La -- L_boost -- MOSFET -- GND
                                    |
                                    Diodo (Vf)
                                    |
                                  Vout -- R_bat -- V_ocv -- GND
                                    |
                                    C_out -- GND
    
    La corriente del inductor i_L = i_a (corriente de armadura).
    El diodo bloquea corriente negativa (DCM natural).
    PWM: portadora diente de sierra ascendente a fsw, comparada con duty -> gate (0/1)
    """
    op = ops.OP_BOOST_PWM
    etiqueta = "BoostConmutadoPWM"
    n_in = 3
    n_out = 3
    n_state = 2
    PARAMS = ("La", "Ra", "L_boost", "C", "R_bat", "V_f", "fsw")
    NOMBRES = ["Vout", "I_L", "I_bat"]
    
    def __init__(self, nombre, 
                 L_boost=1.5e-3, La=436e-6, Ra=0.295,  # La+Ra de armadura PMDC
                 C=470e-6,
                 R_bat=0.018, V_f_diodo=0.7,
                 fsw=5000.0, dt=1e-6,
                 estados_iniciales=None):
        super().__init__(nombre)
        
        self.param = [float(La), float(Ra), float(L_boost), float(C),
                      float(R_bat), float(V_f_diodo), float(fsw)]
        self.estados_iniciales = [0.0, 0.0] if estados_iniciales is None else [float(x) for x in estados_iniciales]
        self.entrada = Puerto(self, "ent", 0, 3)
        self.salida = Puerto(self, "sal", 0, 3)
        self.etiqueta = f"BoostPWM(Lb={L_boost}, La={La}, Ra={Ra}, C={C}, fsw={fsw})"

    
class ConvertidorBuck(ConvertidorDC_DC):
    op = ops.OP_POT_BUCK
    etiqueta = "ConvertidorBuck"
class ConvertidorBoost(ConvertidorDC_DC):
    op = ops.OP_POT_BOOST
    etiqueta = "ConvertidorBoost"
class ConvertidorBuckBoost(ConvertidorDC_DC):
    op = ops.OP_POT_BUCKBOOST
    etiqueta = "ConvertidorBuckBoost"
class RectificadorTrifasico(Bloque):
    op = ops.OP_POT_RECT_3F
    n_in = 3
    n_out = 2
    n_state = 1
    etiqueta = "Rectificador3F"
    NOMBRES = ["vdc", "idc"]
    def __init__(self, nombre, C, R, Rint=1e-3):
        super().__init__(nombre)
        self.param = [float(C), float(R), float(Rint)]
        self.etiqueta = f"Rect3F(C={C}, R={R})"
        self.entrada = Puerto(self, "ent", 0, 3)
        self.salida = Puerto(self, "sal", 0, 2)
class InversorTrifasico(Bloque):
    op = ops.OP_POT_INV_3F
    n_in = 1
    n_out = 6
    n_state = 6
    etiqueta = "Inversor3F"
    NOMBRES = ["vCa", "vCb", "vCc", "iLa", "iLb", "iLc"]
    def __init__(self, nombre, f_out=60.0, fsw=5000.0,
                 m_start=0.4, m_end=1.0, t_ramp=0.0,
                 Lf=5e-3, Cf=20e-6, R=50.0, conmutada=False):
        super().__init__(nombre)
        self.param = [float(f_out), float(fsw), float(m_start), float(m_end),
                      float(t_ramp), float(Lf), float(Cf), float(R),
                      float(1 if conmutada else 0)]
        self.etiqueta = (f"Inv3F(f_out={f_out}, fsw={fsw}, "
                         f"m={m_start}->{m_end})")
        self.entrada = Puerto(self, "ent", 0, 1)
        self.salida = Puerto(self, "sal", 0, 6)
    def sensorVoltajesSalida(self):
        from .puertos import Sensor
        return Sensor("V_f", self, "sal", 0, 3, canales=["vCa", "vCb", "vCc"])
    def sensorCorrientesFase(self):
        from .puertos import Sensor
        return Sensor("I_f", self, "sal", 3, 3, canales=["iLa", "iLb", "iLc"])
class InversorMonofasico(Bloque):
    op = ops.OP_POT_INV_1F
    n_in = 1
    n_out = 2
    n_state = 2
    etiqueta = "Inversor1F"
    NOMBRES = ["vC", "iL"]
    def __init__(self, nombre, f_out=50.0, fsw=10000.0,
                 m_start=0.4, m_end=1.0, t_ramp=0.0,
                 Lf=5e-3, Cf=20e-6, R=50.0, conmutada=False):
        super().__init__(nombre)
        self.param = [float(f_out), float(fsw), float(m_start), float(m_end),
                      float(t_ramp), float(Lf), float(Cf), float(R),
                      float(1 if conmutada else 0)]
        self.etiqueta = (f"Inv1F(f_out={f_out}, fsw={fsw}, "
                         f"m={m_start}->{m_end})")
class CargaRLTrifasica(Bloque):
    op = ops.OP_CARGA_RL_3F
    n_in = 3
    n_out = 3
    n_state = 2
    etiqueta = "CargaRL3F"
    NOMBRES = ["ia", "ib", "ic"]
    def __init__(self, nombre, R=1.0, L=1e-3):
        super().__init__(nombre)
        self.param = [float(R), float(L)]
    @classmethod
    def desde_pq(cls, nombre: str, p_w: float, q_var: float, v_ll: float = 400.0, f: float = 50.0):
        v_ln = v_ll / np.sqrt(3.0)
        p = float(p_w)
        q = float(q_var)
        den = p * p + q * q
        if den <= 0:
            raise ValueError("P y Q no pueden ser simultáneamente cero.")
        r = 3.0 * (v_ln ** 2) * p / den
        x = 3.0 * (v_ln ** 2) * q / den
        l = x / (2.0 * np.pi * f) if f > 0 else 0.0
        return cls(nombre, R=r, L=l)
class CargaPQTrifasica(Bloque):
    op = ops.OP_CARGA_PQ_3F
    n_in = 3
    n_out = 3
    n_state = 0
    etiqueta = "CargaPQ3F"
    NOMBRES = ["ia", "ib", "ic"]
    def __init__(self, nombre, p_w: float = 1000.0, q_var: float = 500.0):
        super().__init__(nombre)
        self.param = [float(p_w), float(q_var)]
class CargaPQMonofasica(Bloque):
    op = ops.OP_CARGA_PQ_1F
    n_in = 1
    n_out = 1
    n_state = 0
    etiqueta = "CargaPQ1F"
    NOMBRES = ["i"]
    def __init__(self, nombre, p_w: float = 1000.0, q_var: float = 500.0):
        super().__init__(nombre)
        self.param = [float(p_w), float(q_var)]
class Transformador(Bloque):
    op = ops.OP_TRANSFORMADOR
    etiqueta = "Transformador"
    def __init__(self, nombre, a=1.0, fases=1):
        super().__init__(nombre)
        if a <= 0:
            raise ValueError("a debe ser > 0.")
        self.n_in = 2 * fases
        self.n_out = 2 * fases
        self.param = [float(a)]
        self.entrada = Puerto(self, "ent", 0, self.n_in)
        self.salida = Puerto(self, "sal", 0, self.n_out)
        if fases == 3:
            self.NOMBRES = ["va2", "vb2", "vc2", "ia1", "ib1", "ic1"]
        else:
            self.NOMBRES = ["v2", "i1"]
class Resistencia(Bloque):
    op = ops.OP_RESISTENCIA
    n_in = 1
    n_out = 1
    n_state = 0
    etiqueta = "Resistencia"
    NOMBRES = ["i"]
    def __init__(self, nombre, R=1.0):
        super().__init__(nombre)
        if R <= 0:
            raise ValueError("R debe ser > 0.")
        self.param = [float(R)]
        self.etiqueta = f"Resistencia(R={R})"
class Inductor(Bloque):
    op = ops.OP_INDUCTOR
    n_in = 1
    n_out = 1
    n_state = 1
    etiqueta = "Inductor"
    NOMBRES = ["i"]
    def __init__(self, nombre, L=1e-3):
        super().__init__(nombre)
        if L <= 0:
            raise ValueError("L debe ser > 0.")
        self.param = [float(L)]
        self.etiqueta = f"Inductor(L={L})"
class Capacitor(Bloque):
    op = ops.OP_CAPACITOR
    n_in = 1
    n_out = 1
    n_state = 1
    etiqueta = "Capacitor"
    NOMBRES = ["v"]
    def __init__(self, nombre, C=1e-3):
        super().__init__(nombre)
        if C <= 0:
            raise ValueError("C debe ser > 0.")
        self.param = [float(C)]
        self.etiqueta = f"Capacitor(C={C})"
