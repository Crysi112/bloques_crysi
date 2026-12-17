import math
from typing import List, Optional, Sequence, Tuple, Union
import numpy as np
from . import opcodes as ops
from .puertos import Puerto
class Bloque:
    op: Optional[int] = None
    n_in: int = 0
    n_out: int = 1
    n_state: int = 0
    etiqueta: str = "Base"
    PARAMS: Tuple[str, ...] = ()
    def __init__(self, nombre: str, Ts: float = 0.0,
                 t_offset: float = 0.0) -> None:
        self.nombre: str = nombre
        self.Ts: float = float(Ts)
        self.t_offset: float = float(t_offset)
        self.param: List[float] = []
        self.estados_iniciales: List[float] = [0.0] * self.n_state
        self.entrada: Optional[Puerto] = Puerto(self, "ent", 0, self.n_in) if self.n_in else None
        self.salida: Puerto = Puerto(self, "sal", 0, self.n_out)
    def __repr__(self) -> str:
        return f"<{self.etiqueta} {self.nombre!r}>"

    def parametros_serializables(self) -> dict:
        """Parámetros con nombre (o p0, p1... si el bloque no los declara)."""
        nombres = self.PARAMS
        if len(nombres) != len(self.param):
            nombres = tuple(f"p{i}" for i in range(len(self.param)))
        return dict(zip(nombres, self.param))

    def puertos_serializables(self) -> dict:
        def _describir(p: Puerto) -> dict:
            return {"tipo": p.tipo, "offset": p.offset, "n": p.n,
                    "canales": list(p.canales) if p.canales else None}
        return {"ent": [_describir(p) for p in self._iterar_puertos(self, "ent")],
                "sal": [_describir(p) for p in self._iterar_puertos(self, "sal")]}

    def to_dict(self) -> dict:
        """Descriptor genérico para que un frontend instancie el bloque."""
        return {"tipo": type(self).__name__, "etiqueta": self.etiqueta,
                "nombre": self.nombre, "n_in": self.n_in, "n_out": self.n_out,
                "n_state": self.n_state,
                "Ts": float(self.Ts),
                "t_offset": float(self.t_offset),
                "puertos": self.puertos_serializables(),
                "param": list(self.param),
                "parametros": self.parametros_serializables(),
                "estados_iniciales": list(self.estados_iniciales)}

    @staticmethod
    def _iterar_puertos(bloque, tipo: str):
        """Recorre los Puerto de `bloque` (atributos sueltos o en listas)."""
        for valor in vars(bloque).values():
            if isinstance(valor, Puerto):
                if valor.tipo == tipo:
                    yield valor
            elif isinstance(valor, (list, tuple)):
                for item in valor:
                    if isinstance(item, Puerto) and item.tipo == tipo:
                        yield item

    def _puerto_en_indice(self, tipo: str, k: int) -> Puerto:
        """Puerto de ancho 1 que cubre el indice logico k de una entrada/salida.

        Los bloques pueden exponer un bus dividido en varios Puerto con
        distinto offset (p. ej. ConvertidorBoost: `entrada` + `d`). El
        indice logico que usa la GUI es el offset dentro de in_idx/out_idx,
        asi que aqui se resuelve a la vista que lo contiene.
        """
        n_total = self.n_in if tipo == "ent" else self.n_out
        if not (0 <= k < n_total):
            raise IndexError(
                f"Indice {k} fuera de rango para {tipo} de {self.nombre!r} "
                f"(tiene {n_total})."
            )
        candidatos = [
            p for p in Bloque._iterar_puertos(self, tipo)
            if p.offset <= k < p.offset + p.n
        ]
        if not candidatos:
            raise ValueError(
                f"El bloque {self.nombre!r} no expone un puerto {tipo!r} "
                f"para el indice logico {k}."
            )
        p = min(candidatos, key=lambda q: (q.n, q.offset))
        return p[k - p.offset:k - p.offset + 1]

    def puerto_entrada(self, j: int) -> Puerto:
        return self._puerto_en_indice("ent", j)

    def puerto_salida(self, i: int) -> Puerto:
        return self._puerto_en_indice("sal", i)


class FuenteConstante(Bloque):
    op = ops.OP_SRC_CONST
    etiqueta = "FuenteConstante"
    def __init__(self, nombre: str, valor: float = 0.0) -> None:
        super().__init__(nombre)
        self.param = [float(valor)]
        self.etiqueta = f"FuenteConst({valor})"
class FuenteEscalon(Bloque):
    op = ops.OP_SRC_STEP
    etiqueta = "FuenteEscalon"
    def __init__(self, nombre: str, valor_final: float = 1.0,
                 t_paso: float = 0.0, valor_inicial: float = 0.0) -> None:
        super().__init__(nombre)
        self.param = [float(valor_final), float(t_paso), float(valor_inicial)]
class FuenteRampa(Bloque):
    op = ops.OP_SRC_RAMP
    etiqueta = "FuenteRampa"
    def __init__(self, nombre: str, pendiente: float = 1.0,
                 t_inicio: float = 0.0, offset: float = 0.0) -> None:
        super().__init__(nombre)
        self.param = [float(pendiente), float(t_inicio), float(offset)]
class FuenteSeno(Bloque):
    op = ops.OP_SRC_SIN
    etiqueta = "FuenteSeno"
    def __init__(self, nombre: str, amplitud: float = 1.0,
                 frecuencia: float = 1.0, fase: float = 0.0,
                 offset: float = 0.0) -> None:
        super().__init__(nombre)
        self.param = [float(amplitud), float(frecuencia), float(fase), float(offset)]
class FuenteTrifasica(Bloque):
    op = ops.OP_SRC_TRIF
    n_out = 3
    etiqueta = "FuenteTrifasica"
    def __init__(self, nombre: str, amplitud: float = 1.0,
                 frecuencia: float = 50.0, fase: float = 0.0, t_ramp: float = 0.0,
                 suavizado: bool = False) -> None:
        super().__init__(nombre)
        self.param = [float(amplitud), float(frecuencia), float(fase), float(t_ramp),
                      float(suavizado)]
        self.etiqueta = f"Fuente3F({amplitud} V, {frecuencia} Hz)"
class Ganancia(Bloque):
    op = ops.OP_GAIN
    n_in = 1
    etiqueta = "Ganancia"
    def __init__(self, nombre: str, valor: float = 1.0) -> None:
        super().__init__(nombre)
        self.param = [float(valor)]
class Suma(Bloque):
    op = ops.OP_SUM
    etiqueta = "Suma"
    def __init__(self, nombre: str, signos: Sequence[float] = (1.0, -1.0)) -> None:
        super().__init__(nombre)
        self.n_in = len(signos)
        self.param = [float(s) for s in signos]
        self.etiqueta = f"Suma({signos})"
        self.entrada = Puerto(self, "ent", 0, self.n_in)
class Integrador(Bloque):
    op = ops.OP_INTEGRADOR
    n_in = 1
    n_state = 1
    etiqueta = "Integrador"
    PARAMS = ("u_min", "u_max")
    def __init__(self, nombre: str, valor_inicial: float = 0.0, Ts: float = 0.0,
                 u_min: Optional[float] = None, u_max: Optional[float] = None,
                 t_offset: float = 0.0) -> None:
        super().__init__(nombre, Ts=Ts, t_offset=t_offset)
        self.estados_iniciales = [float(valor_inicial)]
        if (u_min is None) != (u_max is None):
            raise ValueError("u_min y u_max deben darse juntos.")
        if u_min is not None and u_min > u_max:
            raise ValueError("u_min no puede ser mayor que u_max.")
        self.param = [] if u_min is None else [float(u_min), float(u_max)]
class FuncionTransferencia(Bloque):
    op = ops.OP_TF
    n_in = 1
    etiqueta = "FuncionTransferencia"
    def __init__(self, nombre: str, num: Sequence[float],
                 den: Sequence[float], Ts: float = 0.0,
                 t_offset: float = 0.0) -> None:
        super().__init__(nombre, Ts=Ts, t_offset=t_offset)
        self.orden = max(len(num), len(den)) - 1
        self.param = self._tustin(num, den)
        self.n_state = 2 * self.orden
        self.estados_iniciales = [0.0] * self.n_state

    def _tustin(self, num, den, dt=0.0):
        self._num = [float(c) for c in num]
        self._den = [float(c) for c in den]
        return [0.0]
    def _discretizar(self, dt):
        from scipy.signal import bilinear
        import numpy as np
        num, den = self._num, self._den
        bd, ad = bilinear(num, den, fs=1.0 / dt)
        n = len(ad) - 1
        bd_padded = list(bd) + [0.0] * (n + 1 - len(bd))
        bd_norm = (np.asarray(bd_padded) / ad[0]).tolist()
        ad_norm = (np.asarray(ad) / ad[0]).tolist()
        return [float(n)] + bd_norm + ad_norm[1:]
class PID(Bloque):
    op = ops.OP_PID
    n_in = 1
    n_state = 3
    etiqueta = "PID"
    PARAMS = ("Kp", "Ki", "Kd", "Tf", "u_min", "u_max")
    def __init__(self, nombre: str, Kp: float = 1.0, Ki: float = 0.0,
                 Kd: float = 0.0, Tf: float = 0.0,
                 u_min: float = -1e12, u_max: float = 1e12,
                 Ts: float = 0.0, t_offset: float = 0.0) -> None:
        super().__init__(nombre, Ts=Ts, t_offset=t_offset)
        self.param = [float(Kp), float(Ki), float(Kd), float(Tf),
                      float(u_min), float(u_max)]
class Clarke(Bloque):
    op = ops.OP_CLARKE
    n_in = 3
    n_out = 2
    etiqueta = "Clarke"
    def __init__(self, nombre):
        super().__init__(nombre)
class InvClarke(Bloque):
    op = ops.OP_INV_CLARKE
    n_in = 2
    n_out = 3
    etiqueta = "InvClarke"
    def __init__(self, nombre):
        super().__init__(nombre)
class Park(Bloque):
    op = ops.OP_PARK
    n_in = 3
    n_out = 2
    etiqueta = "Park"
    def __init__(self, nombre):
        super().__init__(nombre)
class InvPark(Bloque):
    op = ops.OP_INV_PARK
    n_in = 3
    n_out = 2
    etiqueta = "InvPark"
    def __init__(self, nombre):
        super().__init__(nombre)
class TransformadaQD(Bloque):
    op = ops.OP_QD
    n_in = 7
    n_out = 4
    etiqueta = "TransformadaQD"
    def __init__(self, nombre):
        super().__init__(nombre)
        self.vabc = Puerto(self, "ent", 0, 3, canales=["va", "vb", "vc"])
        self.iabc = Puerto(self, "ent", 3, 3, canales=["ia", "ib", "ic"])
        self.th = Puerto(self, "ent", 6, 1, canales=["th"])
        self.salida = Puerto(self, "sal", 0, 4,
                             canales=["vqs", "vds", "iqs", "ids"])
class Saturar(Bloque):
    op = ops.OP_SATURAR
    n_in = 1
    etiqueta = "Saturar"
    def __init__(self, nombre, u_min=0.0, u_max=1.0):
        super().__init__(nombre)
        if u_min > u_max:
            raise ValueError("u_min no puede ser mayor que u_max.")
        self.param = [float(u_min), float(u_max)]
class Relay(Bloque):
    op = ops.OP_RELAY
    n_in = 1
    n_out = 1
    n_state = 1
    etiqueta = "Relay"
    def __init__(self, nombre, umbral_on=1.0, umbral_off=0.0,
                 salida_on=1.0, salida_off=0.0):
        super().__init__(nombre)
        if umbral_off > umbral_on:
            raise ValueError("umbral_off no puede ser mayor que umbral_on.")
        self.param = [float(umbral_on), float(umbral_off),
                      float(salida_on), float(salida_off)]
        self.estados_iniciales = [float(salida_off)]
class PulsoRectangular(Bloque):
    op = ops.OP_PULSO_RECT
    n_out = 1
    etiqueta = "PulsoRectangular"
    def __init__(self, nombre, amplitud=1.0, periodo=1.0, duty=0.5,
                 fase=0.0, offset=0.0):
        super().__init__(nombre)
        if periodo <= 0:
            raise ValueError("periodo debe ser > 0.")
        if not (0.0 < duty <= 1.0):
            raise ValueError("duty debe estar en (0, 1].")
        self.param = [float(amplitud), float(periodo), float(duty),
                      float(fase), float(offset)]
class Display(Bloque):
    op = ops.OP_GAIN
    n_in = 1
    n_out = 1
    etiqueta = "Display"
    def __init__(self, nombre, formato="%.4g"):
        super().__init__(nombre)
        self.formato = formato
        self.param = [1.0]
class PLLTrifasico(Bloque):
    op = ops.OP_PLL
    n_in = 3
    n_out = 2
    n_state = 2
    etiqueta = "PLLTrifasico"
    def __init__(self, nombre, Kp=10.0, Ki=100.0, f_ff=50.0, theta0=0.0):
        super().__init__(nombre)
        if f_ff <= 0:
            raise ValueError("f_ff debe ser > 0.")
        self.param = [float(Kp), float(Ki), 2.0 * math.pi * f_ff, float(theta0)]
        self.estados_iniciales = [float(theta0), 0.0]
class EjeMecanico(Bloque):
    op = ops.OP_EJE_MECANICO
    n_out = 2
    n_state = 2
    etiqueta = "EjeMecanico"
    PARAMS = ("J_eq", "Bm_eq", "T_f")
    def __init__(self, nombre, n_maquinas=2, J_eq=0.1, Bm_eq=0.0, wm_init=0.0, th_init=0.0, T_f=0.0):
        super().__init__(nombre)
        self.param = [float(J_eq), float(Bm_eq), float(T_f)]
        self.estados_iniciales = [float(wm_init), float(th_init)]
        self.n_in = n_maquinas + 1
        self.entrada = Puerto(self, "ent", 0, self.n_in)
        self.salida = Puerto(self, "sal", 0, 2)
class MedidorPotencia(Bloque):
    op = ops.OP_MEDIDOR_POTENCIA
    etiqueta = "MedidorPotencia"
    def __init__(self, nombre: str, fases: int = 3, con_Q: bool = True):
        super().__init__(nombre)
        if fases not in (1, 3):
            raise ValueError("fases debe ser 1 (DC) o 3 (AC).")
        self.fases = fases
        self.n_out = 3 if (fases == 3 and con_Q) else 2
        self.n_in = 2 * fases + 2
        self.NOMBRES = (["P_e", "Q_e", "P_m"] if self.n_out == 3
                        else ["P_e", "P_m"])
        self.entrada = Puerto(self, "ent", 0, fases)
        self.corrientes = Puerto(self, "ent", fases, fases)
        self.mecanica = Puerto(self, "ent", 2 * fases, 2)
        self.salida = Puerto(self, "sal", 0, self.n_out,
                             canales=list(self.NOMBRES))
        self.opcionales = 2
class InterruptorIdeal(Bloque):
    op = ops.OP_INTERRUPTOR
    n_in = 3
    n_out = 2
    etiqueta = "InterruptorIdeal"
    def __init__(self, nombre: str, R_on: float = 1e-3,
                 R_off: float = 1e6):
        super().__init__(nombre)
        self.param = [float(R_on), float(R_off), 0.0]
        self.NOMBRES = ["I_sw", "V_sw"]
        self.control = Puerto(self, "ent", 0, 1)
        self.terminales = Puerto(self, "ent", 1, 2)
        self.salida = Puerto(self, "sal", 0, 2)
class DiodoIdeal(Bloque):
    op = ops.OP_DIODO
    n_in = 2
    n_out = 2
    n_state = 1
    etiqueta = "DiodoIdeal"
    def __init__(self, nombre: str, R_on: float = 1e-3,
                 R_off: float = 1e6, V_f: float = 0.0,
                 histeresis: float = 1e-3):
        super().__init__(nombre)
        self.param = [float(R_on), float(R_off), float(V_f),
                      float(histeresis)]
        self.estados_iniciales = [0.0]
        self.NOMBRES = ["I_sw", "V_sw"]
        self.terminales = Puerto(self, "ent", 0, 2)
        self.salida = Puerto(self, "sal", 0, 2)
class PuenteInversorTrifasico(Bloque):
    op = ops.OP_PUENTE_INV_3F
    n_in = 4
    n_out = 3
    etiqueta = "PuenteInversorTrifasico"
    def __init__(self, nombre: str, promediado: bool = False):
        super().__init__(nombre)
        self.param = [1.0 if promediado else 0.0]
        self.NOMBRES = ["va", "vb", "vc"]
        self.entrada = Puerto(self, "ent", 0, 4)
        self.salida = Puerto(self, "sal", 0, 3)
class PuenteInversorMonofasico(Bloque):
    op = ops.OP_PUENTE_INV_1F
    n_in = 3
    n_out = 1
    etiqueta = "PuenteInversorMonofasico"
    def __init__(self, nombre: str, promediado: bool = False):
        super().__init__(nombre)
        self.param = [1.0 if promediado else 0.0]
        self.NOMBRES = ["Vout"]
        self.entrada = Puerto(self, "ent", 0, 3)
        self.salida = Puerto(self, "sal", 0, 1)
class Multiplexor(Bloque):
    op = ops.OP_MUX
    etiqueta = "Multiplexor"
    def __init__(self, nombre, n_canales=2):
        super().__init__(nombre)
        if n_canales < 1:
            raise ValueError("n_canales debe ser >= 1.")
        self.n_in = n_canales
        self.n_out = n_canales
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(n_canales)]
        self.salida = Puerto(self, "sal", 0, n_canales)
class Demultiplexor(Bloque):
    op = ops.OP_DEMUX
    etiqueta = "Demultiplexor"
    def __init__(self, nombre, n_canales=2, entrada=None):
        super().__init__(nombre)
        if entrada is not None:
            n_canales = getattr(entrada, "n", None) or n_canales
        if n_canales < 1:
            raise ValueError("n_canales debe ser >= 1.")
        self.n_in = n_canales
        self.n_out = n_canales
        self.entrada = Puerto(self, "ent", 0, n_canales)
        self.salidas = [Puerto(self, "sal", k, 1) for k in range(n_canales)]
        if entrada is not None:
            e = entrada.puerto if hasattr(entrada, "puerto") else entrada
            self._pendientes_conectar = [(e, self.entrada)]
    def __iter__(self):
        return iter(self.salidas)
    def __getitem__(self, item):
        return self.salidas[item]
class Tabla1D(Bloque):
    op = ops.OP_LUT1D
    n_in = 1
    etiqueta = "Tabla1D"
    def __init__(self, nombre, puntos_x, valores_y):
        super().__init__(nombre)
        puntos_x = [float(v) for v in puntos_x]
        valores_y = [float(v) for v in valores_y]
        if len(puntos_x) != len(valores_y):
            raise ValueError("puntos_x y valores_y deben tener igual longitud.")
        if len(puntos_x) < 2:
            raise ValueError("Se necesitan al menos 2 puntos.")
        if any(puntos_x[i + 1] <= puntos_x[i] for i in range(len(puntos_x) - 1)):
            raise ValueError("puntos_x debe ser estrictamente creciente.")
        self.param = [float(len(puntos_x))] + puntos_x + valores_y
class Tabla2D(Bloque):
    op = ops.OP_LUT2D
    n_in = 2
    etiqueta = "Tabla2D"
    def __init__(self, nombre, puntos_x, puntos_y, tabla):
        super().__init__(nombre)
        puntos_x = [float(v) for v in puntos_x]
        puntos_y = [float(v) for v in puntos_y]
        if len(puntos_x) < 2 or len(puntos_y) < 2:
            raise ValueError("Se necesitan al menos 2 puntos por eje.")
        if any(puntos_x[i + 1] <= puntos_x[i] for i in range(len(puntos_x) - 1)):
            raise ValueError("puntos_x debe ser estrictamente creciente.")
        if any(puntos_y[i + 1] <= puntos_y[i] for i in range(len(puntos_y) - 1)):
            raise ValueError("puntos_y debe ser estrictamente creciente.")
        filas = [list(f) for f in tabla]
        if len(filas) != len(puntos_y) or \
           any(len(f) != len(puntos_x) for f in filas):
            raise ValueError(
                "tabla debe tener len(puntos_y) filas de len(puntos_x) "
                "columnas (fila i = puntos_y[i], columna j = puntos_x[j])."
            )
        z = [float(v) for f in filas for v in f]
        self.param = ([float(len(puntos_x)), float(len(puntos_y))]
                      + puntos_x + puntos_y + z)
        self.entrada1 = Puerto(self, "ent", 0, 1)
        self.entrada2 = Puerto(self, "ent", 1, 1)
class Tabla3D(Bloque):
    op = ops.OP_LUT3D
    n_in = 3
    etiqueta = "Tabla3D"
    def __init__(self, nombre, puntos_x, puntos_y, puntos_z, tabla):
        super().__init__(nombre)
        puntos_x = [float(v) for v in puntos_x]
        puntos_y = [float(v) for v in puntos_y]
        puntos_z = [float(v) for v in puntos_z]
        if len(puntos_x) < 2 or len(puntos_y) < 2 or len(puntos_z) < 2:
            raise ValueError("Se necesitan al menos 2 puntos por eje.")
        for nombre_eje, pts in (("puntos_x", puntos_x),
                                ("puntos_y", puntos_y),
                                ("puntos_z", puntos_z)):
            if any(pts[i + 1] <= pts[i] for i in range(len(pts) - 1)):
                raise ValueError(f"{nombre_eje} debe ser estrictamente creciente.")
        capas = [list(c) for c in tabla]
        if (not capas or len(capas) != len(puntos_z)
                or any(len(c) != len(puntos_y) for c in capas)
                or any(len(f) != len(puntos_x) for f in capas[0])):
            raise ValueError(
                "tabla debe tener len(puntos_z) capas de len(puntos_y) "
                "filas de len(puntos_x) columnas."
            )
        z = [float(v) for c in capas for f in c for v in f]
        self.param = ([float(len(puntos_x)), float(len(puntos_y)),
                       float(len(puntos_z))]
                      + puntos_x + puntos_y + puntos_z + z)
        self.entrada1 = Puerto(self, "ent", 0, 1)
        self.entrada2 = Puerto(self, "ent", 1, 1)
        self.entrada3 = Puerto(self, "ent", 2, 1)
class Logico(Bloque):
    op = ops.OP_LOGICO
    etiqueta = "Logico"
    OPS = {"AND": 0, "OR": 1, "NAND": 2, "NOR": 3,
           "XOR": 4, "XNOR": 5, "NOT": 6}
    def __init__(self, nombre, opcion="AND", n_entradas=2, umbral=0.5):
        super().__init__(nombre)
        if opcion not in self.OPS:
            raise ValueError(f"opcion debe ser una de {list(self.OPS)}.")
        if opcion == "NOT":
            n_entradas = 1
        if n_entradas < 1:
            raise ValueError("n_entradas debe ser >= 1.")
        self.n_in = n_entradas
        self.param = [float(self.OPS[opcion]), float(umbral)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(n_entradas)]
class Relacional(Bloque):
    op = ops.OP_RELACIONAL
    n_in = 2
    etiqueta = "Relacional"
    OPS = {"==": 0, "!=": 1, "<": 2, "<=": 3, ">": 4, ">=": 5}
    def __init__(self, nombre, opcion="<", tol=0.0):
        super().__init__(nombre)
        if opcion not in self.OPS:
            raise ValueError(f"opcion debe ser una de {list(self.OPS)}.")
        if tol < 0.0:
            raise ValueError("tol debe ser >= 0.")
        self.param = [float(self.OPS[opcion]), float(tol)]
        self.a = Puerto(self, "ent", 0, 1)
        self.b = Puerto(self, "ent", 1, 1)
class LimitadorRapidez(Bloque):
    op = ops.OP_LIM_RAPIDEZ
    n_in = 1
    n_state = 1
    etiqueta = "LimitadorRapidez"
    def __init__(self, nombre, subida=1.0, bajada=1.0, valor_inicial=0.0):
        super().__init__(nombre)
        if subida < 0.0 or bajada < 0.0:
            raise ValueError("subida y bajada deben ser >= 0.")
        self.param = [float(subida), float(bajada)]
        self.estados_iniciales = [float(valor_inicial)]
class RetenedorDisparado(Bloque):
    op = ops.OP_RETENEDOR
    n_in = 2
    n_state = 2
    etiqueta = "RetenedorDisparado"
    def __init__(self, nombre, umbral=0.5, valor_inicial=0.0):
        super().__init__(nombre)
        self.param = [float(umbral)]
        self.estados_iniciales = [float(valor_inicial), -1.0]
        self.senal = Puerto(self, "ent", 0, 1)
        self.trigger = Puerto(self, "ent", 1, 1)
class MaquinaEstados(Bloque):
    op = ops.OP_MAQ_ESTADOS
    n_state = 1
    etiqueta = "MaquinaEstados"
    OPS = {"<": 0, "<=": 1, ">": 2, ">=": 3, "==": 4, "!=": 5}
    def __init__(self, nombre, n_estados, n_entradas, transiciones,
                 estado_inicial=0):
        super().__init__(nombre)
        if n_estados < 1:
            raise ValueError("n_estados debe ser >= 1.")
        if n_entradas < 1:
            raise ValueError("n_entradas debe ser >= 1.")
        if not (0 <= estado_inicial < n_estados):
            raise ValueError("estado_inicial fuera de rango.")
        self.n_in = n_entradas
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(n_entradas)]
        plano = []
        for tr in transiciones:
            desde, hacia, sig, cond, umb = tr
            if not (0 <= desde < n_estados and 0 <= hacia < n_estados):
                raise ValueError("Transicion con estado fuera de rango.")
            if not (0 <= sig < n_entradas):
                raise ValueError("indice_senal fuera de rango.")
            if cond not in self.OPS:
                raise ValueError(f"condicion debe ser una de {list(self.OPS)}.")
            plano += [float(desde), float(hacia), float(sig),
                      float(self.OPS[cond]), float(umb)]
        self.param = [float(n_estados), float(len(transiciones))] + plano
        self.estados_iniciales = [float(estado_inicial)]
class FiltroPasoBajo(FuncionTransferencia):
    etiqueta = "FiltroPasoBajo"
    def __init__(self, nombre, fc, zeta=0.7071067811865476, orden=2):
        if fc <= 0.0:
            raise ValueError("fc debe ser > 0.")
        w = 2.0 * math.pi * fc
        if orden == 1:
            num, den = [w], [1.0, w]
        elif orden == 2:
            num, den = [w * w], [1.0, 2.0 * zeta * w, w * w]
        else:
            raise ValueError("orden debe ser 1 o 2.")
        super().__init__(nombre, num, den)
class FiltroPasoAlto(FuncionTransferencia):
    etiqueta = "FiltroPasoAlto"
    def __init__(self, nombre, fc, zeta=0.7071067811865476, orden=2):
        if fc <= 0.0:
            raise ValueError("fc debe ser > 0.")
        w = 2.0 * math.pi * fc
        if orden == 1:
            num, den = [1.0, 0.0], [1.0, w]
        elif orden == 2:
            num, den = [1.0, 0.0, 0.0], [1.0, 2.0 * zeta * w, w * w]
        else:
            raise ValueError("orden debe ser 1 o 2.")
        super().__init__(nombre, num, den)
class FiltroNotch(FuncionTransferencia):
    etiqueta = "FiltroNotch"
    def __init__(self, nombre, fn, zeta=0.3):
        if fn <= 0.0:
            raise ValueError("fn debe ser > 0.")
        w = 2.0 * math.pi * fn
        num, den = [1.0, 0.0, w * w], [1.0, 2.0 * zeta * w, w * w]
        super().__init__(nombre, num, den)
class MasaTermica(Bloque):
    op = ops.OP_MASA_TERMICA
    n_out = 1
    n_state = 1
    etiqueta = "MasaTermica"
    def __init__(self, nombre, C_th, *entradas, T_inicial=0.0, n_entradas=None,
                 T_amb=0.0, R_amb=0.0):
        super().__init__(nombre)
        if C_th <= 0.0:
            raise ValueError("C_th debe ser > 0.")
        if entradas:
            n_in = len(entradas)
        else:
            n_in = n_entradas if n_entradas is not None else 1
        if n_in < 1:
            raise ValueError("n_entradas debe ser >= 1.")
        self.n_in = n_in
        self.param = [float(C_th), float(T_amb), float(R_amb)]
        self.estados_iniciales = [float(T_inicial)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(n_in)]
        if entradas:
            self._pendientes_conectar = [
                (e.puerto if hasattr(e, "puerto") else e, self.entradas[k])
                for k, e in enumerate(entradas)
            ]
class ResistenciaTermica(Bloque):
    op = ops.OP_RES_TERMICA
    n_in = 2
    n_out = 1
    etiqueta = "ResistenciaTermica"
    def __init__(self, nombre, R):
        super().__init__(nombre)
        if R <= 0.0:
            raise ValueError("R debe ser > 0.")
        self.param = [float(R)]
        self.T1 = Puerto(self, "ent", 0, 1)
        self.T2 = Puerto(self, "ent", 1, 1)
class Engranaje(Bloque):
    op = ops.OP_ENGRANAJE
    n_in = 2
    n_out = 2
    etiqueta = "Engranaje"
    def __init__(self, nombre, relacion=1.0):
        super().__init__(nombre)
        if relacion <= 0.0:
            raise ValueError("relacion debe ser > 0.")
        self.param = [float(relacion)]
        self.w1 = Puerto(self, "ent", 0, 1)
        self.T1 = Puerto(self, "ent", 1, 1)
class EjeFlexible(Bloque):
    op = ops.OP_EJE_FLEXIBLE
    n_in = 2
    n_out = 1
    n_state = 2
    etiqueta = "EjeFlexible"
    def __init__(self, nombre, K, B=0.0, theta1_0=0.0, theta2_0=0.0):
        super().__init__(nombre)
        if K < 0.0 or B < 0.0:
            raise ValueError("K y B deben ser >= 0.")
        self.param = [float(K), float(B)]
        self.estados_iniciales = [float(theta1_0), float(theta2_0)]
        self.w1 = Puerto(self, "ent", 0, 1)
        self.w2 = Puerto(self, "ent", 1, 1)
class Embrague(Bloque):
    op = ops.OP_EMBRAGUE
    n_in = 2
    n_out = 1
    etiqueta = "Embrague"
    def __init__(self, nombre, T_max, umbral=0.5):
        super().__init__(nombre)
        if T_max < 0.0:
            raise ValueError("T_max debe ser >= 0.")
        self.param = [float(T_max), float(umbral)]
        self.entrada = Puerto(self, "ent", 0, 1)
        self.control = Puerto(self, "ent", 1, 1)
def _leer_csv(archivo, columna_t, columna_y):
    import csv
    with open(archivo, newline="", encoding="utf-8-sig") as f:
        primera = f.readline()
        f.seek(0)
        delim = ";" if ";" in primera else ","
        pts = []
        for fila in csv.reader(f, delimiter=delim):
            if len(fila) <= max(columna_t, columna_y):
                continue
            try:
                t = float(fila[columna_t].strip())
                y = float(fila[columna_y].strip())
            except ValueError:
                continue
            pts.append((t, y))
    return pts
class FuenteCSV(Bloque):
    op = ops.OP_SRC_CSV
    n_out = 1
    etiqueta = "FuenteCSV"
    def __init__(self, nombre, archivo, columna_t=0, columna_y=1,
                 interpolar=True):
        super().__init__(nombre)
        pts = _leer_csv(archivo, columna_t, columna_y)
        if len(pts) < 2:
            raise ValueError(
                "El CSV debe tener al menos 2 puntos validos (t, y).")
        pts.sort(key=lambda p: p[0])
        for (t0, _), (t1, _) in zip(pts, pts[1:]):
            if t1 <= t0:
                raise ValueError("Los tiempos del CSV deben ser estrictamente "
                                 "crecientes.")
        ts = [t for t, _ in pts]
        ys = [y for _, y in pts]
        self.param = ([float(len(pts)), float(1.0 if interpolar else 0.0)]
                      + [float(t) for t in ts] + [float(y) for y in ys])
class FalloProgramado(Bloque):
    op = ops.OP_FALLO_PROG
    n_in = 1
    n_out = 1
    etiqueta = "FalloProgramado"
    def __init__(self, nombre, t_fallo, valor, modo=0):
        super().__init__(nombre)
        if t_fallo < 0.0:
            raise ValueError("t_fallo debe ser >= 0.")
        if modo not in (0, 1):
            raise ValueError("modo debe ser 0 (reemplazar) o 1 (sumar).")
        self.param = [float(t_fallo), float(valor), float(modo)]
class FalloEvento(Bloque):
    op = ops.OP_FALLO_EVENTO
    n_in = 2
    n_out = 1
    etiqueta = "FalloEvento"
    def __init__(self, nombre, umbral, valor, modo=0):
        super().__init__(nombre)
        if modo not in (0, 1):
            raise ValueError("modo debe ser 0 (reemplazar) o 1 (sumar).")
        self.param = [float(umbral), float(valor), float(modo)]
        self.senal = Puerto(self, "ent", 0, 1)
        self.disparo = Puerto(self, "ent", 1, 1)
class Multiplicador(Bloque):
    op = ops.OP_MULTIPLICADOR
    n_in = 2
    n_out = 1
    etiqueta = "Multiplicador"
    NOMBRES = ["y"]
    def __init__(self, nombre):
        super().__init__(nombre)
        self.entrada = Puerto(self, "ent", 0, 2)
        self.salida = Puerto(self, "sal", 0, 1)
class SaturarVectorial(Bloque):
    op = ops.OP_SAT_VECTORIAL
    n_in = 2
    n_out = 2
    n_state = 0
    etiqueta = "SaturarVectorial"
    NOMBRES = ["Vd_sat", "Vq_sat"]
    def __init__(self, nombre, Vmax=1.0):
        super().__init__(nombre)
        self.param = [float(Vmax)]
        self.entrada = Puerto(self, "ent", 0, 2)
        self.salida = Puerto(self, "sal", 0, 2)
class FuenteTabla(Bloque):
    op = ops.OP_SRC_TABLE
    n_in = 0
    n_out = 1
    etiqueta = "FuenteTabla"
    NOMBRES = ["y"]
    def __init__(self, nombre, puntos, interpolar=True):
        super().__init__(nombre)
        if len(puntos) < 2:
            raise ValueError("Necesita al menos 2 puntos (t, y).")
        pts = sorted(puntos, key=lambda p: p[0])
        for (t0, _), (t1, _) in zip(pts, pts[1:]):
            if t1 <= t0:
                raise ValueError("Tiempos deben ser estrictamente crecientes.")
        ts = [float(t) for t, _ in pts]
        ys = [float(y) for _, y in pts]
        n_pts = len(pts)
        self.param = [float(n_pts), float(1.0 if interpolar else 0.0)] + ts + ys
        self.etiqueta = f"FuenteTabla({n_pts} pts)"
class BateriaECM(Bloque):
    op = ops.OP_BATERIA_ECM
    n_in = 1
    n_out = 6
    n_state = 4
    etiqueta = "BateriaECM"
    NOMBRES = ["V_term", "SOC", "T_cell", "P_loss", "I_chg_lim", "I_dch_lim"]
    def __init__(self, nombre,
                 Q_nom=60.0, V_nom=3.65, V_min_cell=2.5, V_max_cell=4.2,
                 R0=0.8e-3, R1=0.5e-3, C1=8000.0, R2=0.3e-3, C2=80000.0,
                 N_series=96, N_parallel=2,
                 ocv_soc=None,
                 I_chg_cont=150.0, I_dch_cont=400.0,
                 T_min_chg=0.0, T_max_chg=45.0, T_min_dch=-20.0, T_max_dch=60.0,
                 R_th_pack=0.3, C_th_pack=10000.0, T_amb=25.0,
                 deg_per_cycle=5e-5,
                 soc_init=0.9):
        super().__init__(nombre)
        if ocv_soc is None:
            ocv_soc = [
                [0.00, 2.80], [0.05, 3.25], [0.10, 3.45], [0.15, 3.52],
                [0.20, 3.58], [0.30, 3.65], [0.40, 3.71], [0.50, 3.75],
                [0.60, 3.80], [0.70, 3.87], [0.80, 3.96], [0.90, 4.05],
                [0.95, 4.12], [1.00, 4.20]
            ]
        n_ocv = len(ocv_soc)
        ocv_flat = [float(v) for pt in ocv_soc for v in pt]
        self.param = [
            float(Q_nom), float(V_nom), float(V_min_cell), float(V_max_cell),
            float(R0), float(R1), float(C1), float(R2), float(C2),
            float(N_series), float(N_parallel),
            float(n_ocv)] + ocv_flat + [
            float(I_chg_cont), float(I_dch_cont),
            float(T_min_chg), float(T_max_chg), float(T_min_dch), float(T_max_dch),
            float(R_th_pack), float(C_th_pack), float(T_amb),
            float(deg_per_cycle)
        ]
        self.estados_iniciales = [float(soc_init), 0.0, 0.0, float(T_amb)]
        self.entrada = Puerto(self, "ent", 0, 1)
        self.salida = Puerto(self, "sal", 0, 6)
class CalculoIdc(Bloque):
    op = ops.OP_CALCULO_IDC
    n_in = 5
    n_out = 1
    etiqueta = "CalculoIdc"
    NOMBRES = ["I_dc"]
    def __init__(self, nombre, eff=1.0):
        super().__init__(nombre)
        self.param = [float(eff)]
        self.entrada = Puerto(self, "ent", 0, 5)
        self.salida = Puerto(self, "sal", 0, 1)
class Vehiculo(Bloque):
    op = ops.OP_VEHICULO
    n_in = 3
    n_out = 7
    n_state = 1
    estados_iniciales = [0.0]
    opcionales = 1
    etiqueta = "Vehiculo"
    NOMBRES = ["T_load", "v_veh", "v_kmh", "omega_ref", "T_ff", "grade",
               "omega_m_real"]
    def __init__(self, nombre,
                 mass=1800.0, Cd=0.28, A_frontal=2.3, Crr=0.01,
                 rho_air=1.225, g=9.81,
                 gear_ratio_total=8.0, wheel_radius=0.33,
                 gear_efficiency=0.95, regen_eff=0.7,
                 ref_timescale=10.0):
        super().__init__(nombre)
        self.param = [
            float(mass), float(Cd), float(A_frontal), float(Crr),
            float(rho_air), float(g),
            float(gear_ratio_total), float(wheel_radius),
            float(gear_efficiency), float(regen_eff),
            float(ref_timescale)
        ]
        self.entrada = Puerto(self, "ent", 0, 3)
        self.salida = Puerto(self, "sal", 0, 7)


class Clock(Bloque):
    op = ops.OP_CLOCK
    etiqueta = "Clock"
    def __init__(self, nombre, decimation=1.0, Ts=0.0) -> None:
        super().__init__(nombre, Ts=Ts)
        self.param = [float(decimation)]
        self.etiqueta = f"Clock(dec={decimation})"


class DigitalClock(Bloque):
    op = ops.OP_DIGITAL_CLOCK
    etiqueta = "DigitalClock"
    def __init__(self, nombre, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        self.param = [float(sample_time)]


class ChirpSignal(Bloque):
    op = ops.OP_CHIRP
    etiqueta = "ChirpSignal"
    def __init__(self, nombre, f_inicial=1.0, t_objetivo=10.0, f_final=10.0,
                 sweep_method="linear", Ts=0.0) -> None:
        super().__init__(nombre, Ts=Ts)
        if sweep_method not in ("linear", "logarithmic", "quadratic"):
            raise ValueError("sweep_method debe ser 'linear', 'logarithmic' o 'quadratic'")
        method_map = {"linear": 0.0, "logarithmic": 1.0, "quadratic": 2.0}
        self.param = [float(f_inicial), float(t_objetivo), float(f_final), method_map[sweep_method]]
        self.etiqueta = f"Chirp({f_inicial}→{f_final} Hz, {sweep_method})"


class RandomNumber(Bloque):
    op = ops.OP_RANDOM_NUMBER
    etiqueta = "RandomNumber"
    def __init__(self, nombre, mean=0.0, variance=1.0, seed=0, Ts=0.0) -> None:
        super().__init__(nombre, Ts=Ts)
        self.param = [float(mean), float(variance), float(seed)]
        self.etiqueta = f"Random(N({mean},{variance}))"


class UniformRandomNumber(Bloque):
    op = ops.OP_UNIFORM_RANDOM
    etiqueta = "UniformRandomNumber"
    def __init__(self, nombre, minimum=0.0, maximum=1.0, seed=0, Ts=0.0) -> None:
        super().__init__(nombre, Ts=Ts)
        if minimum >= maximum:
            raise ValueError("minimum debe ser < maximum")
        self.param = [float(minimum), float(maximum), float(seed)]
        self.etiqueta = f"UniformRandom([{minimum},{maximum}])"


class CounterFreeRunning(Bloque):
    op = ops.OP_COUNTER_FREE
    n_state = 1
    etiqueta = "CounterFreeRunning"
    def __init__(self, nombre, num_bits=32, Ts=0.0) -> None:
        super().__init__(nombre, Ts=Ts)
        if num_bits < 1 or num_bits > 64:
            raise ValueError("num_bits debe estar entre 1 y 64")
        self.param = [float(num_bits)]
        self.estados_iniciales = [0.0]
        self.etiqueta = f"CounterFree({num_bits} bits)"


class CounterLimited(Bloque):
    op = ops.OP_COUNTER_LIMITED
    n_state = 1
    etiqueta = "CounterLimited"
    def __init__(self, nombre, upper_limit=255, Ts=0.0) -> None:
        super().__init__(nombre, Ts=Ts)
        if upper_limit < 1:
            raise ValueError("upper_limit debe ser >= 1")
        self.param = [float(upper_limit)]
        self.estados_iniciales = [0.0]
        self.etiqueta = f"CounterLimited(0-{upper_limit})"


class SignalGenerator(Bloque):
    op = ops.OP_SIGNAL_GENERATOR
    etiqueta = "SignalGenerator"
    WAVEFORMS = {"sine": 0, "square": 1, "sawtooth": 2, "random": 3}
    def __init__(self, nombre, wave_form="sine", amplitude=1.0, frequency=1.0,
                 units="rad", samples_per_period=10, Ts=0.0) -> None:
        super().__init__(nombre, Ts=Ts)
        if wave_form not in self.WAVEFORMS:
            raise ValueError(f"wave_form debe ser una de {list(self.WAVEFORMS)}")
        self.param = [float(self.WAVEFORMS[wave_form]), float(amplitude), float(frequency), float(samples_per_period)]
        self.etiqueta = f"SignalGen({wave_form}, {amplitude}A, {frequency}Hz)"


class WaveformGenerator(Bloque):
    op = ops.OP_WAVEFORM_GENERATOR
    etiqueta = "WaveformGenerator"
    WAVEFORMS = {"sine": 0, "square": 1, "sawtooth": 2, "custom": 3}
    def __init__(self, nombre, output_signal="sine", amplitude=1.0, frequency=1.0,
                 expression="", Ts=0.0) -> None:
        super().__init__(nombre, Ts=Ts)
        if output_signal not in self.WAVEFORMS:
            raise ValueError(f"output_signal debe ser una de {list(self.WAVEFORMS)}")
        self.param = [float(self.WAVEFORMS[output_signal]), float(amplitude), float(frequency)]
        self.expression = expression
        self.etiqueta = f"WaveformGen({output_signal}, {amplitude}A, {frequency}Hz)"


class RepeatingSequence(Bloque):
    op = ops.OP_REPEATING_SEQUENCE
    etiqueta = "RepeatingSequence"
    def __init__(self, nombre, time_values, output_values, Ts=0.0) -> None:
        super().__init__(nombre, Ts=Ts)
        time_values = [float(v) for v in time_values]
        output_values = [float(v) for v in output_values]
        if len(time_values) != len(output_values):
            raise ValueError("time_values y output_values deben tener igual longitud")
        if len(time_values) < 2:
            raise ValueError("Se necesitan al menos 2 puntos")
        if any(time_values[i+1] <= time_values[i] for i in range(len(time_values)-1)):
            raise ValueError("time_values debe ser estrictamente creciente")
        self.param = [float(len(time_values))] + time_values + output_values
        self.etiqueta = f"RepeatingSeq({len(time_values)} pts)"


class RepeatingSequenceInterpolated(Bloque):
    op = ops.OP_REPEATING_SEQ_INTERP
    etiqueta = "RepeatingSequenceInterpolated"
    METHODS = {"linear": 0, "flat": 1, "nearest": 2, "cubic": 3, "akima": 4}
    def __init__(self, nombre, time_values, output_values, lookup_method="linear", Ts=0.0) -> None:
        super().__init__(nombre, Ts=Ts)
        time_values = [float(v) for v in time_values]
        output_values = [float(v) for v in output_values]
        if len(time_values) != len(output_values):
            raise ValueError("time_values y output_values deben tener igual longitud")
        if len(time_values) < 2:
            raise ValueError("Se necesitan al menos 2 puntos")
        if lookup_method not in self.METHODS:
            raise ValueError(f"lookup_method debe ser una de {list(self.METHODS)}")
        self.param = [float(len(time_values)), float(self.METHODS[lookup_method])] + time_values + output_values
        self.etiqueta = f"RepeatingSeqInterp({len(time_values)} pts, {lookup_method})"


class RepeatingSequenceStair(Bloque):
    op = ops.OP_REPEATING_SEQ_STAIR
    etiqueta = "RepeatingSequenceStair"
    def __init__(self, nombre, time_values, output_values, Ts=0.0) -> None:
        super().__init__(nombre, Ts=Ts)
        time_values = [float(v) for v in time_values]
        output_values = [float(v) for v in output_values]
        if len(time_values) != len(output_values):
            raise ValueError("time_values y output_values deben tener igual longitud")
        if len(time_values) < 2:
            raise ValueError("Se necesitan al menos 2 puntos")
        self.param = [float(len(time_values))] + time_values + output_values
        self.etiqueta = f"RepeatingSeqStair({len(time_values)} pts)"


class Ground(Bloque):
    op = ops.OP_GROUND
    etiqueta = "Ground"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.param = [0.0]
        self.etiqueta = "Ground(0)"


class EnumeratedConstant(Bloque):
    op = ops.OP_ENUM_CONSTANT
    etiqueta = "EnumeratedConstant"
    def __init__(self, nombre, value=0, data_type="int32") -> None:
        super().__init__(nombre)
        self.param = [float(value)]
        self.data_type = data_type
        self.etiqueta = f"EnumConst({value})"


class Derivative(Bloque):
    op = ops.OP_DERIVATIVE
    n_in = 1
    etiqueta = "Derivative"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)


class StateSpace(Bloque):
    op = ops.OP_STATE_SPACE
    etiqueta = "StateSpace"
    def __init__(self, nombre, A, B, C, D, x0=None, Ts=0.0) -> None:
        super().__init__(nombre, Ts=Ts)
        import numpy as np
        A = np.asarray(A, dtype=float)
        B = np.asarray(B, dtype=float)
        C = np.asarray(C, dtype=float)
        D = np.asarray(D, dtype=float)
        n = A.shape[0]
        if A.shape != (n, n):
            raise ValueError("A debe ser cuadrada n×n")
        if B.shape != (n, B.shape[1]):
            raise ValueError("B debe ser n×m")
        if C.shape != (C.shape[0], n):
            raise ValueError("C debe ser p×n")
        if D.shape != (C.shape[0], B.shape[1]):
            raise ValueError("D debe ser p×m")
        self.n_state = n
        self.n_in = B.shape[1]
        self.n_out = C.shape[0]
        self.param = [float(n), float(B.shape[1]), float(C.shape[0])] + A.flatten().tolist() + B.flatten().tolist() + C.flatten().tolist() + D.flatten().tolist()
        self.estados_iniciales = [float(v) for v in x0] if x0 is not None else [0.0] * n
        self.entrada = Puerto(self, "ent", 0, self.n_in)
        self.salida = Puerto(self, "sal", 0, self.n_out)
        self.etiqueta = f"StateSpace(n={n}, m={B.shape[1]}, p={C.shape[0]})"


class DiscreteStateSpace(Bloque):
    op = ops.OP_DISCRETE_STATE_SPACE
    etiqueta = "DiscreteStateSpace"
    def __init__(self, nombre, A, B, C, D, x0=None, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        import numpy as np
        A = np.asarray(A, dtype=float)
        B = np.asarray(B, dtype=float)
        C = np.asarray(C, dtype=float)
        D = np.asarray(D, dtype=float)
        n = A.shape[0]
        if A.shape != (n, n):
            raise ValueError("A debe ser cuadrada n×n")
        if B.shape != (n, B.shape[1]):
            raise ValueError("B debe ser n×m")
        if C.shape != (C.shape[0], n):
            raise ValueError("C debe ser p×n")
        if D.shape != (C.shape[0], B.shape[1]):
            raise ValueError("D debe ser p×m")
        self.n_state = n
        self.n_in = B.shape[1]
        self.n_out = C.shape[0]
        self.param = [float(sample_time), float(n), float(B.shape[1]), float(C.shape[0])] + A.flatten().tolist() + B.flatten().tolist() + C.flatten().tolist() + D.flatten().tolist()
        self.estados_iniciales = [float(v) for v in x0] if x0 is not None else [0.0] * n
        self.entrada = Puerto(self, "ent", 0, self.n_in)
        self.salida = Puerto(self, "sal", 0, self.n_out)
        self.etiqueta = f"DiscStateSpace(n={n}, m={B.shape[1]}, p={C.shape[0]}, Ts={sample_time})"


class ZeroPole(Bloque):
    op = ops.OP_ZERO_POLE
    etiqueta = "ZeroPole"
    def __init__(self, nombre, zeros, poles, gain=1.0) -> None:
        super().__init__(nombre)
        zeros = [float(v) for v in zeros]
        poles = [float(v) for v in poles]
        self.n_state = len(poles)
        self.param = [float(len(zeros)), float(len(poles)), float(gain)] + zeros + poles
        self.estados_iniciales = [0.0] * self.n_state
        self.etiqueta = f"ZeroPole(zeros={len(zeros)}, poles={len(poles)})"


class DiscreteZeroPole(Bloque):
    op = ops.OP_DISCRETE_ZERO_POLE
    etiqueta = "DiscreteZeroPole"
    def __init__(self, nombre, zeros, poles, gain=1.0, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        zeros = [float(v) for v in zeros]
        poles = [float(v) for v in poles]
        self.n_state = len(poles)
        self.param = [float(sample_time), float(len(zeros)), float(len(poles)), float(gain)] + zeros + poles
        self.estados_iniciales = [0.0] * self.n_state
        self.etiqueta = f"DiscZeroPole(zeros={len(zeros)}, poles={len(poles)}, Ts={sample_time})"


class TransportDelay(Bloque):
    op = ops.OP_TRANSPORT_DELAY
    n_in = 1
    n_state = 1
    etiqueta = "TransportDelay"
    def __init__(self, nombre, delay_time=1.0, initial_output=0.0,
                 initial_buffer_size=1024, use_fixed_buffer=True, pade_order=0) -> None:
        super().__init__(nombre)
        if delay_time < 0:
            raise ValueError("delay_time debe ser >= 0")
        if pade_order not in (0, 1, 2, 3):
            raise ValueError("pade_order debe ser 0, 1, 2 o 3")
        self.param = [float(delay_time), float(initial_output), float(initial_buffer_size), float(1.0 if use_fixed_buffer else 0.0), float(pade_order)]
        self.estados_iniciales = [float(initial_output)]
        self.etiqueta = f"TransportDelay({delay_time}s)"


class VariableTimeDelay(Bloque):
    op = ops.OP_VAR_TIME_DELAY
    n_in = 2
    n_state = 1
    etiqueta = "VariableTimeDelay"
    def __init__(self, nombre, max_delay=1.0, initial_buffer_size=1024, use_fixed_buffer=True, pade_order=0) -> None:
        super().__init__(nombre)
        if max_delay < 0:
            raise ValueError("max_delay debe ser >= 0")
        if pade_order not in (0, 1, 2, 3):
            raise ValueError("pade_order debe ser 0, 1, 2 o 3")
        self.param = [float(max_delay), float(initial_buffer_size), float(1.0 if use_fixed_buffer else 0.0), float(pade_order)]
        self.estados_iniciales = [0.0]
        self.entrada = Puerto(self, "ent", 0, 2)
        self.etiqueta = f"VarTimeDelay(max={max_delay}s)"


class VariableTransportDelay(Bloque):
    op = ops.OP_VAR_TRANSPORT_DELAY
    n_in = 2
    n_state = 1
    etiqueta = "VariableTransportDelay"
    def __init__(self, nombre, max_delay=1.0, initial_buffer_size=1024, use_fixed_buffer=True, pade_order=0) -> None:
        super().__init__(nombre)
        if max_delay < 0:
            raise ValueError("max_delay debe ser >= 0")
        if pade_order not in (0, 1, 2, 3):
            raise ValueError("pade_order debe ser 0, 1, 2 o 3")
        self.param = [float(max_delay), float(initial_buffer_size), float(1.0 if use_fixed_buffer else 0.0), float(pade_order)]
        self.estados_iniciales = [0.0]
        self.entrada = Puerto(self, "ent", 0, 2)
        self.etiqueta = f"VarTransportDelay(max={max_delay}s)"


class SecondOrderIntegrator(Bloque):
    op = ops.OP_SECOND_ORDER_INTEGRATOR
    n_in = 1
    n_out = 2
    n_state = 2
    etiqueta = "SecondOrderIntegrator"
    def __init__(self, nombre, initial_position=0.0, initial_velocity=0.0,
                 limit_x=False, upper_limit_x=1.0, lower_limit_x=-1.0,
                 limit_dxdt=False, upper_limit_dxdt=1.0, lower_limit_dxdt=-1.0) -> None:
        super().__init__(nombre)
        self.param = [float(1.0 if limit_x else 0.0), float(upper_limit_x), float(lower_limit_x),
                      float(1.0 if limit_dxdt else 0.0), float(upper_limit_dxdt), float(lower_limit_dxdt)]
        self.estados_iniciales = [float(initial_position), float(initial_velocity)]
        self.salida = Puerto(self, "sal", 0, 2, canales=["posicion", "velocidad"])
        self.etiqueta = f"SecondOrderIntegrator(x0={initial_position}, v0={initial_velocity})"


class FirstOrderHold(Bloque):
    op = ops.OP_FIRST_ORDER_HOLD
    n_in = 1
    etiqueta = "FirstOrderHold"
    def __init__(self, nombre, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        self.param = [float(sample_time)]
        self.etiqueta = f"FirstOrderHold(Ts={sample_time})"


class UnitDelay(Bloque):
    op = ops.OP_UNIT_DELAY
    n_in = 1
    n_state = 1
    etiqueta = "UnitDelay"
    def __init__(self, nombre, initial_condition=0.0, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        self.param = [float(sample_time)]
        self.estados_iniciales = [float(initial_condition)]
        self.etiqueta = f"UnitDelay(x0={initial_condition}, Ts={sample_time})"


class Delay(Bloque):
    op = ops.OP_DELAY
    n_in = 1
    etiqueta = "Delay"
    def __init__(self, nombre, delay_length=1, initial_condition=0.0, sample_time=0.0,
                 circular_buffer=True, prevent_feedthrough=False) -> None:
        super().__init__(nombre, Ts=sample_time)
        if delay_length < 1:
            raise ValueError("delay_length debe ser >= 1")
        self.param = [float(delay_length), float(initial_condition), float(sample_time),
                      float(1.0 if circular_buffer else 0.0), float(1.0 if prevent_feedthrough else 0.0)]
        self.n_state = int(delay_length)
        self.estados_iniciales = [float(initial_condition)] * self.n_state
        self.etiqueta = f"Delay(len={delay_length}, Ts={sample_time})"


class TappedDelay(Bloque):
    op = ops.OP_TAPPED_DELAY
    n_in = 1
    etiqueta = "TappedDelay"
    def __init__(self, nombre, num_delays=4, delay_order="Oldest", sample_time=0.0, include_current=False) -> None:
        super().__init__(nombre, Ts=sample_time)
        if num_delays < 1:
            raise ValueError("num_delays debe ser >= 1")
        if delay_order not in ("Oldest", "Newest"):
            raise ValueError("delay_order debe ser 'Oldest' o 'Newest'")
        self.param = [float(num_delays), float(1.0 if delay_order == "Oldest" else 0.0), float(sample_time), float(1.0 if include_current else 0.0)]
        self.n_out = num_delays + (1 if include_current else 0)
        self.n_state = num_delays
        self.estados_iniciales = [0.0] * self.n_state
        self.salida = Puerto(self, "sal", 0, self.n_out)
        self.etiqueta = f"TappedDelay({num_delays}, {delay_order})"


class ResettableDelay(Bloque):
    op = ops.OP_RESETTABLE_DELAY
    n_in = 2
    etiqueta = "ResettableDelay"
    def __init__(self, nombre, delay_length=1, initial_condition=0.0, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        if delay_length < 1:
            raise ValueError("delay_length debe ser >= 1")
        self.param = [float(delay_length), float(initial_condition), float(sample_time)]
        self.n_state = int(delay_length)
        self.estados_iniciales = [float(initial_condition)] * self.n_state
        self.senal = Puerto(self, "ent", 0, 1)
        self.reset = Puerto(self, "ent", 1, 1)
        self.etiqueta = f"ResettableDelay(len={delay_length}, Ts={sample_time})"


class VariableIntegerDelay(Bloque):
    op = ops.OP_VAR_INTEGER_DELAY
    n_in = 2
    etiqueta = "VariableIntegerDelay"
    def __init__(self, nombre, max_delay=10, initial_condition=0.0, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        if max_delay < 1:
            raise ValueError("max_delay debe ser >= 1")
        self.param = [float(max_delay), float(initial_condition), float(sample_time)]
        self.n_state = int(max_delay)
        self.estados_iniciales = [float(initial_condition)] * self.n_state
        self.senal = Puerto(self, "ent", 0, 1)
        self.delay = Puerto(self, "ent", 1, 1)
        self.etiqueta = f"VarIntegerDelay(max={max_delay}, Ts={sample_time})"


class DiscreteTimeIntegrator(Bloque):
    op = ops.OP_DISCRETE_TIME_INTEGRATOR
    n_in = 1
    n_state = 1
    etiqueta = "DiscreteTimeIntegrator"
    METHODS = {"Forward": 0, "Backward": 1, "Trapezoidal": 2, "Accumulation": 3}
    def __init__(self, nombre, method="Forward", gain=1.0, initial_condition=0.0,
                 limit_output=False, upper_sat=1.0, lower_sat=-1.0, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        if method not in self.METHODS:
            raise ValueError(f"method debe ser una de {list(self.METHODS)}")
        self.param = [float(self.METHODS[method]), float(gain), float(initial_condition),
                      float(1.0 if limit_output else 0.0), float(upper_sat), float(lower_sat), float(sample_time)]
        self.estados_iniciales = [float(initial_condition)]
        self.etiqueta = f"DiscIntegrator({method}, gain={gain}, Ts={sample_time})"


class DiscreteTransferFcn(Bloque):
    op = ops.OP_DISCRETE_TRANSFER_FCN
    etiqueta = "DiscreteTransferFcn"
    def __init__(self, nombre, num, den, initial_states=None, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        num = [float(v) for v in num]
        den = [float(v) for v in den]
        if len(den) < 2:
            raise ValueError("den debe tener al menos 2 coeficientes")
        if den[0] == 0:
            raise ValueError("den[0] no puede ser 0")
        n = len(den) - 1
        if len(num) > n + 1:
            raise ValueError("num no puede tener grado mayor que den")
        num_padded = [0.0] * (n + 1 - len(num)) + num
        self.param = [float(sample_time), float(n)] + [v/den[0] for v in den] + [v/den[0] for v in num_padded]
        self.n_state = n
        self.estados_iniciales = [float(v) for v in initial_states] if initial_states is not None else [0.0] * n
        self.etiqueta = f"DiscTF(orden={n}, Ts={sample_time})"


class DiscreteFilter(Bloque):
    op = ops.OP_DISCRETE_FILTER
    etiqueta = "DiscreteFilter"
    def __init__(self, nombre, num, den, initial_states=None, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        num = [float(v) for v in num]
        den = [float(v) for v in den]
        if len(den) < 2:
            raise ValueError("den debe tener al menos 2 coeficientes")
        if den[0] == 0:
            raise ValueError("den[0] no puede ser 0")
        n = len(den) - 1
        if len(num) > n + 1:
            raise ValueError("num no puede tener grado mayor que den")
        num_padded = [0.0] * (n + 1 - len(num)) + num
        self.param = [float(sample_time), float(n)] + [v/den[0] for v in den] + [v/den[0] for v in num_padded]
        self.n_state = n
        self.estados_iniciales = [float(v) for v in initial_states] if initial_states is not None else [0.0] * n
        self.etiqueta = f"DiscFilter(orden={n}, Ts={sample_time})"


class DiscreteFIRFilter(Bloque):
    op = ops.OP_DISCRETE_FIR_FILTER
    etiqueta = "DiscreteFIRFilter"
    def __init__(self, nombre, coefficients, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        coefficients = [float(v) for v in coefficients]
        if len(coefficients) < 1:
            raise ValueError("coefficients debe tener al menos 1 elemento")
        self.param = [float(sample_time), float(len(coefficients))] + coefficients
        self.n_state = len(coefficients) - 1
        self.estados_iniciales = [0.0] * self.n_state
        self.etiqueta = f"DiscFIR(taps={len(coefficients)}, Ts={sample_time})"


class DiscretePID(Bloque):
    op = ops.OP_DISCRETE_PID
    n_in = 1
    n_state = 3
    etiqueta = "DiscretePID"
    def __init__(self, nombre, Kp=1.0, Ki=0.0, Kd=0.0, Tf=0.0,
                 u_min=-1e12, u_max=1e12, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        if sample_time <= 0:
            raise ValueError("sample_time debe ser > 0 para PID discreto")
        self.param = [float(Kp), float(Ki), float(Kd), float(Tf), float(u_min), float(u_max), float(sample_time)]
        self.estados_iniciales = [0.0, 0.0, 0.0]
        self.etiqueta = f"DiscPID(Kp={Kp}, Ki={Ki}, Kd={Kd}, Ts={sample_time})"


class Difference(Bloque):
    op = ops.OP_DIFFERENCE
    n_in = 1
    n_state = 1
    etiqueta = "Difference"
    def __init__(self, nombre, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        self.param = [float(sample_time)]
        self.estados_iniciales = [0.0]
        self.etiqueta = f"Difference(Ts={sample_time})"


class DiscreteDerivative(Bloque):
    op = ops.OP_DISCRETE_DERIVATIVE
    n_in = 1
    n_state = 1
    etiqueta = "DiscreteDerivative"
    def __init__(self, nombre, gain=1.0, initial_condition=0.0, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        self.param = [float(gain), float(initial_condition), float(sample_time)]
        self.estados_iniciales = [float(initial_condition)]
        self.etiqueta = f"DiscDerivative(gain={gain}, Ts={sample_time})"


class Memory(Bloque):
    op = ops.OP_MEMORY
    n_in = 1
    n_state = 1
    etiqueta = "Memory"
    def __init__(self, nombre, initial_condition=0.0, inherit_sample_time=True) -> None:
        super().__init__(nombre)
        self.param = [float(initial_condition), float(1.0 if inherit_sample_time else 0.0)]
        self.estados_iniciales = [float(initial_condition)]
        self.etiqueta = f"Memory(x0={initial_condition})"


class ZeroOrderHold(Bloque):
    op = ops.OP_ZERO_ORDER_HOLD
    n_in = 1
    etiqueta = "ZeroOrderHold"
    def __init__(self, nombre, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        self.param = [float(sample_time)]
        self.etiqueta = f"ZeroOrderHold(Ts={sample_time})"


class TransferFcnFirstOrder(Bloque):
    op = ops.OP_TRANSFER_FCN_FIRST_ORDER
    n_in = 1
    n_state = 1
    etiqueta = "TransferFcnFirstOrder"
    def __init__(self, nombre, pole, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        self.param = [float(pole), float(sample_time)]
        self.estados_iniciales = [0.0]
        self.etiqueta = f"DiscTF1st(pole={pole}, Ts={sample_time})"


class TransferFcnLeadLag(Bloque):
    op = ops.OP_TRANSFER_FCN_LEAD_LAG
    n_in = 1
    n_state = 1
    etiqueta = "TransferFcnLeadLag"
    def __init__(self, nombre, zero, pole, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        self.param = [float(zero), float(pole), float(sample_time)]
        self.estados_iniciales = [0.0]
        self.etiqueta = f"DiscLeadLag(zero={zero}, pole={pole}, Ts={sample_time})"


class TransferFcnRealZero(Bloque):
    op = ops.OP_TRANSFER_FCN_REAL_ZERO
    n_in = 1
    n_state = 1
    etiqueta = "TransferFcnRealZero"
    def __init__(self, nombre, zero, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        self.param = [float(zero), float(sample_time)]
        self.estados_iniciales = [0.0]
        self.etiqueta = f"DiscRealZero(zero={zero}, Ts={sample_time})"


class PropagationDelay(Bloque):
    op = ops.OP_PROPAGATION_DELAY
    n_in = 2
    n_state = 1
    etiqueta = "PropagationDelay"
    def __init__(self, nombre, initial_output=0.0, fixed_intervals=False, sample_time=0.0) -> None:
        super().__init__(nombre, Ts=sample_time)
        self.param = [float(initial_output), float(1.0 if fixed_intervals else 0.0), float(sample_time)]
        self.estados_iniciales = [float(initial_output)]
        self.senal = Puerto(self, "ent", 0, 1)
        self.delay = Puerto(self, "ent", 1, 1)
        self.etiqueta = f"PropagationDelay(Ts={sample_time})"


class DeadZone(Bloque):
    op = ops.OP_DEAD_ZONE
    n_in = 1
    etiqueta = "DeadZone"
    def __init__(self, nombre, lower_limit=-0.5, upper_limit=0.5) -> None:
        super().__init__(nombre)
        if lower_limit >= upper_limit:
            raise ValueError("lower_limit debe ser < upper_limit")
        self.param = [float(lower_limit), float(upper_limit)]
        self.etiqueta = f"DeadZone([{lower_limit},{upper_limit}])"


class DeadZoneDynamic(Bloque):
    op = ops.OP_DEAD_ZONE_DYNAMIC
    n_in = 2
    etiqueta = "DeadZoneDynamic"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.entrada = Puerto(self, "ent", 0, 2)
        self.etiqueta = "DeadZoneDynamic"


class Backlash(Bloque):
    op = ops.OP_BACKLASH
    n_in = 1
    n_state = 1
    etiqueta = "Backlash"
    def __init__(self, nombre, deadband_width=1.0, initial_output=0.0) -> None:
        super().__init__(nombre)
        if deadband_width < 0:
            raise ValueError("deadband_width debe ser >= 0")
        self.param = [float(deadband_width)]
        self.estados_iniciales = [float(initial_output)]
        self.etiqueta = f"Backlash(deadband={deadband_width})"


class CoulombFriction(Bloque):
    op = ops.OP_COULOMB_FRICTION
    n_in = 1
    etiqueta = "CoulombFriction"
    def __init__(self, nombre, coulomb_value=1.0, viscous_coeff=0.0, offset=0.0) -> None:
        super().__init__(nombre)
        self.param = [float(coulomb_value), float(viscous_coeff), float(offset)]
        self.etiqueta = f"CoulombFric(coulomb={coulomb_value}, viscous={viscous_coeff})"


class Quantizer(Bloque):
    op = ops.OP_QUANTIZER
    n_in = 1
    etiqueta = "Quantizer"
    def __init__(self, nombre, quantization_interval=0.5) -> None:
        super().__init__(nombre)
        if quantization_interval <= 0:
            raise ValueError("quantization_interval debe ser > 0")
        self.param = [float(quantization_interval)]
        self.etiqueta = f"Quantizer(q={quantization_interval})"


class RateLimiterDynamic(Bloque):
    op = ops.OP_RATE_LIMITER_DYNAMIC
    n_in = 3
    etiqueta = "RateLimiterDynamic"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.u = Puerto(self, "ent", 0, 1)
        self.up = Puerto(self, "ent", 1, 1)
        self.lo = Puerto(self, "ent", 2, 1)
        self.etiqueta = "RateLimiterDynamic"


class PWMBlock(Bloque):
    op = ops.OP_PWM_BLOCK
    n_in = 1
    etiqueta = "PWMBlock"
    def __init__(self, nombre, frequency=1000.0, amplitude=1.0) -> None:
        super().__init__(nombre)
        if frequency <= 0:
            raise ValueError("frequency debe ser > 0")
        self.param = [float(frequency), float(amplitude)]
        self.etiqueta = f"PWM({frequency}Hz, {amplitude}A)"


class VariablePulseGenerator(Bloque):
    op = ops.OP_VAR_PULSE_GENERATOR
    n_in = 1
    etiqueta = "VariablePulseGenerator"
    def __init__(self, nombre, frequency=1000.0, amplitude=1.0) -> None:
        super().__init__(nombre)
        if frequency <= 0:
            raise ValueError("frequency debe ser > 0")
        self.param = [float(frequency), float(amplitude)]
        self.etiqueta = f"VarPulseGen({frequency}Hz, {amplitude}A)"


class WrapToZero(Bloque):
    op = ops.OP_WRAP_TO_ZERO
    n_in = 1
    etiqueta = "WrapToZero"
    def __init__(self, nombre, threshold=1.0, wrapped_value=0.0) -> None:
        super().__init__(nombre)
        self.param = [float(threshold), float(wrapped_value)]
        self.etiqueta = f"WrapToZero(th={threshold}, val={wrapped_value})"


class HitCrossing(Bloque):
    op = ops.OP_HIT_CROSSING
    n_in = 1
    n_out = 1
    etiqueta = "HitCrossing"
    def __init__(self, nombre, offset=0.0, direction="either", show_output=False) -> None:
        super().__init__(nombre)
        dir_map = {"rising": 0, "falling": 1, "either": 2}
        if direction not in dir_map:
            raise ValueError(f"direction debe ser una de {list(dir_map)}")
        self.param = [float(offset), float(dir_map[direction]), float(1.0 if show_output else 0.0)]
        self.etiqueta = f"HitCrossing(off={offset}, dir={direction})"


class BitwiseOperator(Bloque):
    op = ops.OP_BITWISE
    etiqueta = "BitwiseOperator"
    OPS = {"AND": 0, "OR": 1, "NOR": 2, "NAND": 3, "XOR": 4, "NOT": 5}
    def __init__(self, nombre, operator="AND", num_inputs=2, bit_mask=0, use_bit_mask=False, treat_as_single_bit=True) -> None:
        super().__init__(nombre)
        if operator not in self.OPS:
            raise ValueError(f"operator debe ser una de {list(self.OPS)}")
        if operator == "NOT":
            num_inputs = 1
        if num_inputs < 1:
            raise ValueError("num_inputs debe ser >= 1")
        self.n_in = num_inputs
        self.param = [float(self.OPS[operator]), float(bit_mask), float(1.0 if use_bit_mask else 0.0), float(1.0 if treat_as_single_bit else 0.0)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.etiqueta = f"Bitwise({operator}, {num_inputs} in)"


class BitClear(Bloque):
    op = ops.OP_BIT_CLEAR
    n_in = 1
    etiqueta = "BitClear"
    def __init__(self, nombre, bit_index=0) -> None:
        super().__init__(nombre)
        if bit_index < 0:
            raise ValueError("bit_index debe ser >= 0")
        self.param = [float(bit_index)]
        self.etiqueta = f"BitClear(bit={bit_index})"


class BitSet(Bloque):
    op = ops.OP_BIT_SET
    n_in = 1
    etiqueta = "BitSet"
    def __init__(self, nombre, bit_index=0) -> None:
        super().__init__(nombre)
        if bit_index < 0:
            raise ValueError("bit_index debe ser >= 0")
        self.param = [float(bit_index)]
        self.etiqueta = f"BitSet(bit={bit_index})"


class BitToIntegerConverter(Bloque):
    op = ops.OP_BIT_TO_INTEGER
    n_in = 1
    etiqueta = "BitToIntegerConverter"
    def __init__(self, nombre, bits_per_integer=8, bit_order="MSB") -> None:
        super().__init__(nombre)
        if bits_per_integer < 1:
            raise ValueError("bits_per_integer debe ser >= 1")
        if bit_order not in ("MSB", "LSB"):
            raise ValueError("bit_order debe ser 'MSB' o 'LSB'")
        self.param = [float(bits_per_integer), float(1.0 if bit_order == "MSB" else 0.0)]
        self.etiqueta = f"BitToInt({bits_per_integer} bits, {bit_order})"


class IntegerToBitConverter(Bloque):
    op = ops.OP_INTEGER_TO_BIT
    n_in = 1
    etiqueta = "IntegerToBitConverter"
    def __init__(self, nombre, bits_per_integer=8, bit_order="MSB") -> None:
        super().__init__(nombre)
        if bits_per_integer < 1:
            raise ValueError("bits_per_integer debe ser >= 1")
        if bit_order not in ("MSB", "LSB"):
            raise ValueError("bit_order debe ser 'MSB' o 'LSB'")
        self.n_out = bits_per_integer
        self.param = [float(bits_per_integer), float(1.0 if bit_order == "MSB" else 0.0)]
        self.salida = Puerto(self, "sal", 0, bits_per_integer)
        self.etiqueta = f"IntToBit({bits_per_integer} bits, {bit_order})"


class ExtractBits(Bloque):
    op = ops.OP_EXTRACT_BITS
    n_in = 1
    etiqueta = "ExtractBits"
    def __init__(self, nombre, mode="Range", bit_start=0, bit_end=7) -> None:
        super().__init__(nombre)
        if mode not in ("UpperHalf", "LowerHalf", "Range"):
            raise ValueError("mode debe ser 'UpperHalf', 'LowerHalf' o 'Range'")
        if bit_start < 0 or bit_end < bit_start:
            raise ValueError("bit_start/bit_end inválidos")
        mode_map = {"UpperHalf": 0, "LowerHalf": 1, "Range": 2}
        self.param = [float(mode_map[mode]), float(bit_start), float(bit_end)]
        self.etiqueta = f"ExtractBits({mode}, {bit_start}-{bit_end})"


class ShiftArithmetic(Bloque):
    op = ops.OP_SHIFT_ARITHMETIC
    n_in = 1
    etiqueta = "ShiftArithmetic"
    def __init__(self, nombre, bits_to_shift=1, binary_points=0, shift_from_dialog=True) -> None:
        super().__init__(nombre)
        self.param = [float(bits_to_shift), float(binary_points), float(1.0 if shift_from_dialog else 0.0)]
        self.etiqueta = f"ShiftArith(shift={bits_to_shift}, bp={binary_points})"


class CombinatorialLogic(Bloque):
    op = ops.OP_COMBINATORIAL_LOGIC
    n_in = 1
    etiqueta = "CombinatorialLogic"
    def __init__(self, nombre, truth_table) -> None:
        super().__init__(nombre)
        truth_table = [list(row) for row in truth_table]
        if not truth_table:
            raise ValueError("truth_table no puede estar vacío")
        n_in = len(truth_table[0]) - 1
        if any(len(row) != n_in + 1 for row in truth_table):
            raise ValueError("Cada fila debe tener n_in + 1 elementos")
        flat = [float(v) for row in truth_table for v in row]
        self.param = [float(n_in), float(len(truth_table))] + flat
        self.n_in = n_in
        self.entrada = Puerto(self, "ent", 0, n_in)
        self.etiqueta = f"CombinatorialLogic({n_in} in, {len(truth_table)} rows)"


class CompareToConstant(Bloque):
    op = ops.OP_COMPARE_TO_CONSTANT
    n_in = 1
    etiqueta = "CompareToConstant"
    OPS = {"==": 0, "!=": 1, "<": 2, "<=": 3, ">": 4, ">=": 5}
    def __init__(self, nombre, operator="<", constant=0.0, tolerance=0.0) -> None:
        super().__init__(nombre)
        if operator not in self.OPS:
            raise ValueError(f"operator debe ser una de {list(self.OPS)}")
        if tolerance < 0:
            raise ValueError("tolerance debe ser >= 0")
        self.param = [float(self.OPS[operator]), float(constant), float(tolerance)]
        self.etiqueta = f"CompareToConst({operator} {constant}, tol={tolerance})"


class CompareToZero(Bloque):
    op = ops.OP_COMPARE_TO_ZERO
    n_in = 1
    etiqueta = "CompareToZero"
    OPS = {"==": 0, "!=": 1, "<": 2, "<=": 3, ">": 4, ">=": 5}
    def __init__(self, nombre, operator="<", tolerance=0.0) -> None:
        super().__init__(nombre)
        if operator not in self.OPS:
            raise ValueError(f"operator debe ser una de {list(self.OPS)}")
        if tolerance < 0:
            raise ValueError("tolerance debe ser >= 0")
        self.param = [float(self.OPS[operator]), float(tolerance)]
        self.etiqueta = f"CompareToZero({operator} 0, tol={tolerance})"


class DetectChange(Bloque):
    op = ops.OP_DETECT_CHANGE
    n_in = 1
    n_state = 1
    etiqueta = "DetectChange"
    def __init__(self, nombre, initial_condition=0.0) -> None:
        super().__init__(nombre)
        self.param = [float(initial_condition)]
        self.estados_iniciales = [float(initial_condition)]
        self.etiqueta = f"DetectChange(x0={initial_condition})"


class DetectDecrease(Bloque):
    op = ops.OP_DETECT_DECREASE
    n_in = 1
    n_state = 1
    etiqueta = "DetectDecrease"
    def __init__(self, nombre, initial_condition=0.0) -> None:
        super().__init__(nombre)
        self.param = [float(initial_condition)]
        self.estados_iniciales = [float(initial_condition)]
        self.etiqueta = f"DetectDecrease(x0={initial_condition})"


class DetectFallNegative(Bloque):
    op = ops.OP_DETECT_FALL_NEGATIVE
    n_in = 1
    n_state = 1
    etiqueta = "DetectFallNegative"
    def __init__(self, nombre, initial_condition=0.0) -> None:
        super().__init__(nombre)
        self.param = [float(initial_condition)]
        self.estados_iniciales = [float(initial_condition)]
        self.etiqueta = f"DetectFallNeg(x0={initial_condition})"


class DetectFallNonpositive(Bloque):
    op = ops.OP_DETECT_FALL_NONPOSITIVE
    n_in = 1
    n_state = 1
    etiqueta = "DetectFallNonpositive"
    def __init__(self, nombre, initial_condition=0.0) -> None:
        super().__init__(nombre)
        self.param = [float(initial_condition)]
        self.estados_iniciales = [float(initial_condition)]
        self.etiqueta = f"DetectFallNonPos(x0={initial_condition})"


class DetectIncrease(Bloque):
    op = ops.OP_DETECT_INCREASE
    n_in = 1
    n_state = 1
    etiqueta = "DetectIncrease"
    def __init__(self, nombre, initial_condition=0.0) -> None:
        super().__init__(nombre)
        self.param = [float(initial_condition)]
        self.estados_iniciales = [float(initial_condition)]
        self.etiqueta = f"DetectIncrease(x0={initial_condition})"


class DetectRiseNonnegative(Bloque):
    op = ops.OP_DETECT_RISE_NONNEGATIVE
    n_in = 1
    n_state = 1
    etiqueta = "DetectRiseNonnegative"
    def __init__(self, nombre, initial_condition=0.0) -> None:
        super().__init__(nombre)
        self.param = [float(initial_condition)]
        self.estados_iniciales = [float(initial_condition)]
        self.etiqueta = f"DetectRiseNonNeg(x0={initial_condition})"


class DetectRisePositive(Bloque):
    op = ops.OP_DETECT_RISE_POSITIVE
    n_in = 1
    n_state = 1
    etiqueta = "DetectRisePositive"
    def __init__(self, nombre, initial_condition=0.0) -> None:
        super().__init__(nombre)
        self.param = [float(initial_condition)]
        self.estados_iniciales = [float(initial_condition)]
        self.etiqueta = f"DetectRisePos(x0={initial_condition})"


class IntervalTest(Bloque):
    op = ops.OP_INTERVAL_TEST
    n_in = 1
    etiqueta = "IntervalTest"
    INTERVALS = {"closed": 0, "open": 1, "closed-open": 2, "open-closed": 3}
    def __init__(self, nombre, lower_limit=-1.0, upper_limit=1.0, interval="closed") -> None:
        super().__init__(nombre)
        if interval not in self.INTERVALS:
            raise ValueError(f"interval debe ser una de {list(self.INTERVALS)}")
        if lower_limit >= upper_limit:
            raise ValueError("lower_limit debe ser < upper_limit")
        self.param = [float(self.INTERVALS[interval]), float(lower_limit), float(upper_limit)]
        self.etiqueta = f"IntervalTest([{lower_limit},{upper_limit}], {interval})"


class IntervalTestDynamic(Bloque):
    op = ops.OP_INTERVAL_TEST_DYNAMIC
    n_in = 3
    etiqueta = "IntervalTestDynamic"
    INTERVALS = {"closed": 0, "open": 1, "closed-open": 2, "open-closed": 3}
    def __init__(self, nombre, interval="closed") -> None:
        super().__init__(nombre)
        if interval not in self.INTERVALS:
            raise ValueError(f"interval debe ser una de {list(self.INTERVALS)}")
        self.param = [float(self.INTERVALS[interval])]
        self.senal = Puerto(self, "ent", 0, 1)
        self.lower = Puerto(self, "ent", 1, 1)
        self.upper = Puerto(self, "ent", 2, 1)
        self.etiqueta = f"IntervalTestDyn({interval})"


class DirectLookupTable(Bloque):
    op = ops.OP_DIRECT_LOOKUP_TABLE
    etiqueta = "DirectLookupTable"
    def __init__(self, nombre, table_data, num_dims=1, input_select="Element") -> None:
        super().__init__(nombre)
        if input_select not in ("Element", "Vector", "Matrix"):
            raise ValueError("input_select debe ser 'Element', 'Vector' o 'Matrix'")
        flat = [float(v) for row in table_data for v in row] if isinstance(table_data[0], (list, tuple)) else [float(v) for v in table_data]
        self.param = [float(num_dims), float(len(flat))] + flat
        self.n_in = num_dims
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_dims)]
        self.etiqueta = f"DirectLookup({num_dims}D, {len(flat)} elems)"


class InterpolationUsingPrelookup(Bloque):
    op = ops.OP_INTERPOLATION_PRELOOKUP
    etiqueta = "InterpolationUsingPrelookup"
    METHODS = {"flat": 0, "nearest": 1, "linear": 2, "cubic": 3, "akima": 4}
    def __init__(self, nombre, table_data, num_dims=1, method="linear") -> None:
        super().__init__(nombre)
        if method not in self.METHODS:
            raise ValueError(f"method debe ser una de {list(self.METHODS)}")
        flat = [float(v) for row in table_data for v in row] if isinstance(table_data[0], (list, tuple)) else [float(v) for v in table_data]
        self.param = [float(num_dims), float(self.METHODS[method]), float(len(flat))] + flat
        self.n_in = num_dims * 2
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(self.n_in)]
        self.etiqueta = f"InterpPrelookup({num_dims}D, {method})"


class LookupTableDynamic(Bloque):
    op = ops.OP_LOOKUP_TABLE_DYNAMIC
    n_in = 2
    etiqueta = "LookupTableDynamic"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.senal = Puerto(self, "ent", 0, 1)
        self.table = Puerto(self, "ent", 1, 1)
        self.etiqueta = "LookupTableDynamic"


class Prelookup(Bloque):
    op = ops.OP_PRELOOKUP
    n_in = 1
    n_out = 2
    etiqueta = "Prelookup"
    def __init__(self, nombre, breakpoints, output_selection="Index and fraction") -> None:
        super().__init__(nombre)
        breakpoints = [float(v) for v in breakpoints]
        if len(breakpoints) < 2:
            raise ValueError("breakpoints debe tener al menos 2 puntos")
        sel_map = {"Index and fraction": 0, "Index only": 1, "Fraction only": 2}
        if output_selection not in sel_map:
            raise ValueError(f"output_selection debe ser una de {list(sel_map)}")
        self.param = [float(len(breakpoints)), float(sel_map[output_selection])] + breakpoints
        self.salida = Puerto(self, "sal", 0, 2, canales=["index", "fraction"])
        self.etiqueta = f"Prelookup({len(breakpoints)} bp, {output_selection})"


class SineLookup(Bloque):
    op = ops.OP_SINE_LOOKUP
    n_in = 1
    etiqueta = "SineLookup"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "SineLookup"


class Switch(Bloque):
    op = ops.OP_SWITCH
    n_in = 3
    etiqueta = "Switch"
    CRITERIA = {"u2 >= threshold": 0, "u2 > threshold": 1, "u2 != 0": 2}
    def __init__(self, nombre, criteria="u2 >= threshold", threshold=0.0) -> None:
        super().__init__(nombre)
        if criteria not in self.CRITERIA:
            raise ValueError(f"criteria debe ser una de {list(self.CRITERIA)}")
        self.param = [float(self.CRITERIA[criteria]), float(threshold)]
        self.u1 = Puerto(self, "ent", 0, 1)
        self.control = Puerto(self, "ent", 1, 1)
        self.u2 = Puerto(self, "ent", 2, 1)
        self.etiqueta = f"Switch({criteria}, th={threshold})"


class MultiportSwitch(Bloque):
    op = ops.OP_MULTIPORT_SWITCH
    etiqueta = "MultiportSwitch"
    def __init__(self, nombre, num_data_ports=2, data_port_order="Zero-based") -> None:
        super().__init__(nombre)
        if num_data_ports < 1:
            raise ValueError("num_data_ports debe ser >= 1")
        order_map = {"Zero-based": 0, "One-based": 1}
        if data_port_order not in order_map:
            raise ValueError(f"data_port_order debe ser una de {list(order_map)}")
        self.n_in = num_data_ports + 1
        self.param = [float(num_data_ports), float(order_map[data_port_order])]
        self.control = Puerto(self, "ent", 0, 1)
        self.data_ports = [Puerto(self, "ent", k+1, 1) for k in range(num_data_ports)]
        self.etiqueta = f"MultiportSwitch({num_data_ports} data, {data_port_order})"


class Merge(Bloque):
    op = ops.OP_MERGE
    etiqueta = "Merge"
    def __init__(self, nombre, num_inputs=2, initial_output=0.0) -> None:
        super().__init__(nombre)
        if num_inputs < 1:
            raise ValueError("num_inputs debe ser >= 1")
        self.n_in = num_inputs
        self.param = [float(initial_output)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.etiqueta = f"Merge({num_inputs} in)"


class Selector(Bloque):
    op = ops.OP_SELECTOR
    n_in = 1
    etiqueta = "Selector"
    def __init__(self, nombre, num_dims=1, index_option="Index vector", index=None, output_size=None, input_port_size=None) -> None:
        super().__init__(nombre)
        if index_option not in ("Select all", "Index vector", "Starting and ending indices"):
            raise ValueError("index_option inválido")
        self.param = [float(num_dims), float(1.0 if index_option == "Index vector" else 0.0)]
        self.etiqueta = f"Selector({num_dims}D, {index_option})"


class IndexVector(Bloque):
    op = ops.OP_INDEX_VECTOR
    etiqueta = "IndexVector"
    def __init__(self, nombre, num_input_ports=2, index_mode="Zero-based") -> None:
        super().__init__(nombre)
        if num_input_ports < 2:
            raise ValueError("num_input_ports debe ser >= 2")
        mode_map = {"Zero-based": 0, "One-based": 1}
        if index_mode not in mode_map:
            raise ValueError(f"index_mode debe ser una de {list(mode_map)}")
        self.n_in = num_input_ports
        self.param = [float(num_input_ports - 1), float(mode_map[index_mode])]
        self.control = Puerto(self, "ent", 0, 1)
        self.senales = [Puerto(self, "ent", k, 1) for k in range(1, num_input_ports)]
        self.etiqueta = f"IndexVector({num_input_ports-1} data, {index_mode})"


class ManualSwitch(Bloque):
    op = ops.OP_MANUAL_SWITCH
    n_in = 2
    etiqueta = "ManualSwitch"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.u1 = Puerto(self, "ent", 0, 1)
        self.u2 = Puerto(self, "ent", 1, 1)
        self.etiqueta = "ManualSwitch"


class Goto(Bloque):
    op = ops.OP_GOTO
    n_in = 1
    n_out = 0
    etiqueta = "Goto"
    def __init__(self, nombre, tag="default", visibility="local") -> None:
        super().__init__(nombre)
        vis_map = {"local": 0, "global": 1, "scoped": 2}
        if visibility not in vis_map:
            raise ValueError(f"visibility debe ser una de {list(vis_map)}")
        self.param = [float(vis_map[visibility])]
        self.tag = tag
        self.etiqueta = f"Goto({tag}, {visibility})"


class From(Bloque):
    op = ops.OP_FROM
    n_in = 0
    n_out = 1
    etiqueta = "From"
    def __init__(self, nombre, tag="default", visibility="local") -> None:
        super().__init__(nombre)
        vis_map = {"local": 0, "global": 1, "scoped": 2}
        if visibility not in vis_map:
            raise ValueError(f"visibility debe ser una de {list(vis_map)}")
        self.param = [float(vis_map[visibility])]
        self.tag = tag
        self.etiqueta = f"From({tag}, {visibility})"


class GotoTagVisibility(Bloque):
    op = ops.OP_GOTO_TAG_VISIBILITY
    n_in = 0
    n_out = 0
    etiqueta = "GotoTagVisibility"
    def __init__(self, nombre, tag="default", visibility="local") -> None:
        super().__init__(nombre)
        vis_map = {"local": 0, "global": 1, "scoped": 2}
        if visibility not in vis_map:
            raise ValueError(f"visibility debe ser una de {list(vis_map)}")
        self.param = [float(vis_map[visibility])]
        self.tag = tag
        self.etiqueta = f"GotoTagVis({tag}, {visibility})"


class BusCreator(Bloque):
    op = ops.OP_BUS_CREATOR
    etiqueta = "BusCreator"
    def __init__(self, nombre, num_inputs=2, inherit_bus=False, nonvirtual=False) -> None:
        super().__init__(nombre)
        if num_inputs < 1:
            raise ValueError("num_inputs debe ser >= 1")
        self.n_in = num_inputs
        self.param = [float(num_inputs), float(1.0 if inherit_bus else 0.0), float(1.0 if nonvirtual else 0.0)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.etiqueta = f"BusCreator({num_inputs} in)"


class BusSelector(Bloque):
    op = ops.OP_BUS_SELECTOR
    etiqueta = "BusSelector"
    def __init__(self, nombre, num_outputs=2) -> None:
        super().__init__(nombre)
        if num_outputs < 1:
            raise ValueError("num_outputs debe ser >= 1")
        self.n_out = num_outputs
        self.n_in = 1
        self.param = [float(num_outputs)]
        self.entrada = Puerto(self, "ent", 0, 1)
        self.salidas = [Puerto(self, "sal", k, 1) for k in range(num_outputs)]
        self.etiqueta = f"BusSelector({num_outputs} out)"


class BusAssignment(Bloque):
    op = ops.OP_BUS_ASSIGNMENT
    etiqueta = "BusAssignment"
    def __init__(self, nombre, num_assigned=1) -> None:
        super().__init__(nombre)
        if num_assigned < 1:
            raise ValueError("num_assigned debe ser >= 1")
        self.n_in = 1 + num_assigned
        self.n_out = 1
        self.param = [float(num_assigned)]
        self.bus_in = Puerto(self, "ent", 0, 1)
        self.assigned = [Puerto(self, "ent", k, 1) for k in range(1, 1 + num_assigned)]
        self.etiqueta = f"BusAssignment({num_assigned} assigned)"


class DataStoreMemory(Bloque):
    op = ops.OP_DATA_STORE_MEMORY
    n_in = 0
    n_out = 0
    etiqueta = "DataStoreMemory"
    def __init__(self, nombre, name="store", initial_value=0.0) -> None:
        super().__init__(nombre)
        self.param = [float(initial_value)]
        self.name = name
        self.etiqueta = f"DataStoreMem({name})"


class DataStoreRead(Bloque):
    op = ops.OP_DATA_STORE_READ
    n_in = 0
    n_out = 1
    etiqueta = "DataStoreRead"
    def __init__(self, nombre, name="store") -> None:
        super().__init__(nombre)
        self.name = name
        self.etiqueta = f"DataStoreRead({name})"


class DataStoreWrite(Bloque):
    op = ops.OP_DATA_STORE_WRITE
    n_in = 1
    n_out = 0
    etiqueta = "DataStoreWrite"
    def __init__(self, nombre, name="store") -> None:
        super().__init__(nombre)
        self.name = name
        self.etiqueta = f"DataStoreWrite({name})"


class StateReader(Bloque):
    op = ops.OP_STATE_READER
    n_in = 0
    n_out = 1
    etiqueta = "StateReader"
    def __init__(self, nombre, state_owner="", state_name="") -> None:
        super().__init__(nombre)
        self.state_owner = state_owner
        self.state_name = state_name
        self.etiqueta = f"StateReader({state_owner}.{state_name})"


class StateWriter(Bloque):
    op = ops.OP_STATE_WRITER
    n_in = 1
    n_out = 0
    etiqueta = "StateWriter"
    def __init__(self, nombre, state_owner="", state_name="") -> None:
        super().__init__(nombre)
        self.state_owner = state_owner
        self.state_name = state_name
        self.etiqueta = f"StateWriter({state_owner}.{state_name})"


class ParameterWriter(Bloque):
    op = ops.OP_PARAMETER_WRITER
    n_in = 1
    n_out = 0
    etiqueta = "ParameterWriter"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "ParameterWriter"


class VectorConcatenate(Bloque):
    op = ops.OP_VECTOR_CONCATENATE
    etiqueta = "VectorConcatenate"
    def __init__(self, nombre, num_inputs=2, mode="Vector") -> None:
        super().__init__(nombre)
        if num_inputs < 1:
            raise ValueError("num_inputs debe ser >= 1")
        if mode not in ("Vector", "Matrix"):
            raise ValueError("mode debe ser 'Vector' o 'Matrix'")
        self.n_in = num_inputs
        self.param = [float(num_inputs), float(1.0 if mode == "Vector" else 0.0)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.etiqueta = f"VecConcat({num_inputs} in, {mode})"


class MatrixConcatenate(Bloque):
    op = ops.OP_MATRIX_CONCATENATE
    etiqueta = "MatrixConcatenate"
    def __init__(self, nombre, num_inputs=2, mode="Vector", concat_dim=1) -> None:
        super().__init__(nombre)
        if num_inputs < 1:
            raise ValueError("num_inputs debe ser >= 1")
        if mode not in ("Vector", "Matrix"):
            raise ValueError("mode debe ser 'Vector' o 'Matrix'")
        self.n_in = num_inputs
        self.param = [float(num_inputs), float(1.0 if mode == "Vector" else 0.0), float(concat_dim)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.etiqueta = f"MatConcat({num_inputs} in, {mode}, dim={concat_dim})"


class VariantSource(Bloque):
    op = ops.OP_VARIANT_SOURCE
    n_in = 0
    etiqueta = "VariantSource"
    def __init__(self, nombre, num_choices=2) -> None:
        super().__init__(nombre)
        if num_choices < 1:
            raise ValueError("num_choices debe ser >= 1")
        self.n_out = num_choices
        self.param = [float(num_choices)]
        self.choices = [Puerto(self, "sal", k, 1) for k in range(num_choices)]
        self.etiqueta = f"VariantSource({num_choices} choices)"


class VariantSink(Bloque):
    op = ops.OP_VARIANT_SINK
    etiqueta = "VariantSink"
    def __init__(self, nombre, num_choices=2) -> None:
        super().__init__(nombre)
        if num_choices < 1:
            raise ValueError("num_choices debe ser >= 1")
        self.n_in = num_choices
        self.param = [float(num_choices)]
        self.choices = [Puerto(self, "ent", k, 1) for k in range(num_choices)]
        self.etiqueta = f"VariantSink({num_choices} choices)"


class ToWorkspace(Bloque):
    op = ops.OP_TO_WORKSPACE
    n_in = 1
    n_out = 0
    etiqueta = "ToWorkspace"
    def __init__(self, nombre, var_name="out", limit_data_points=-1, decimation=1, save_format="StructureWithTime") -> None:
        super().__init__(nombre)
        self.param = [float(limit_data_points), float(decimation)]
        self.var_name = var_name
        self.save_format = save_format
        self.etiqueta = f"ToWorkspace({var_name})"


class ToFile(Bloque):
    op = ops.OP_TO_FILE
    n_in = 1
    n_out = 0
    etiqueta = "ToFile"
    def __init__(self, nombre, file_name="output.mat", var_name="out", decimation=1, save_format="StructureWithTime") -> None:
        super().__init__(nombre)
        self.param = [float(decimation)]
        self.file_name = file_name
        self.var_name = var_name
        self.save_format = save_format
        self.etiqueta = f"ToFile({file_name}, {var_name})"


class Outport(Bloque):
    op = ops.OP_OUTPORT
    n_in = 1
    n_out = 0
    etiqueta = "Outport"
    def __init__(self, nombre, port_number=1) -> None:
        super().__init__(nombre)
        if port_number < 1:
            raise ValueError("port_number debe ser >= 1")
        self.port_number = port_number
        self.etiqueta = f"Outport({port_number})"


class Terminator(Bloque):
    op = ops.OP_TERMINATOR
    n_in = 1
    n_out = 0
    etiqueta = "Terminator"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "Terminator"


class StopSimulation(Bloque):
    op = ops.OP_STOP_SIMULATION
    n_in = 1
    n_out = 0
    etiqueta = "StopSimulation"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "StopSimulation"


class Record(Bloque):
    op = ops.OP_RECORD
    n_in = 1
    n_out = 0
    etiqueta = "Record"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "Record"


class Transpose(Bloque):
    op = ops.OP_TRANSPOSE
    n_in = 1
    n_out = 1
    etiqueta = "Transpose"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "Transpose"


class MatrixMultiply(Bloque):
    op = ops.OP_MATRIX_MULTIPLY
    n_in = 2
    n_out = 1
    etiqueta = "MatrixMultiply"
    def __init__(self, nombre, multiplication="Matrix") -> None:
        super().__init__(nombre)
        if multiplication not in ("Matrix", "Element-wise"):
            raise ValueError("multiplication debe ser 'Matrix' o 'Element-wise'")
        self.param = [float(1.0 if multiplication == "Matrix" else 0.0)]
        self.entrada = Puerto(self, "ent", 0, 2)
        self.etiqueta = f"MatMul({multiplication})"


class CrossProduct(Bloque):
    op = ops.OP_CROSS_PRODUCT
    n_in = 2
    n_out = 1
    etiqueta = "CrossProduct"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.entrada = Puerto(self, "ent", 0, 2)
        self.etiqueta = "CrossProduct"


class HermitianTranspose(Bloque):
    op = ops.OP_HERMITIAN_TRANSPOSE
    n_in = 1
    n_out = 1
    etiqueta = "HermitianTranspose"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "HermitianTranspose"


class IdentityMatrix(Bloque):
    op = ops.OP_IDENTITY_MATRIX
    n_in = 0
    n_out = 1
    etiqueta = "IdentityMatrix"
    def __init__(self, nombre, size=3) -> None:
        super().__init__(nombre)
        if size < 1:
            raise ValueError("size debe ser >= 1")
        self.param = [float(size)]
        self.n_out = size * size
        self.etiqueta = f"IdentityMatrix({size}x{size})"


class MatrixSum(Bloque):
    op = ops.OP_MATRIX_SUM
    n_in = 1
    n_out = 1
    etiqueta = "MatrixSum"
    def __init__(self, nombre, sum_over="All", dimension=0) -> None:
        super().__init__(nombre)
        if sum_over not in ("All", "Specified"):
            raise ValueError("sum_over debe ser 'All' o 'Specified'")
        self.param = [float(1.0 if sum_over == "All" else 0.0), float(dimension)]
        self.etiqueta = f"MatrixSum({sum_over}, dim={dimension})"


class MATLABFunction(Bloque):
    op = ops.OP_MATLAB_FUNCTION
    etiqueta = "MATLABFunction"
    def __init__(self, nombre, num_inputs=1, num_outputs=1) -> None:
        super().__init__(nombre)
        self.n_in = num_inputs
        self.n_out = num_outputs
        self.param = [float(num_inputs), float(num_outputs)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.salidas = [Puerto(self, "sal", k, 1) for k in range(num_outputs)]
        self.etiqueta = f"MATLABFunction({num_inputs} in, {num_outputs} out)"


class CFunction(Bloque):
    op = ops.OP_C_FUNCTION
    etiqueta = "CFunction"
    def __init__(self, nombre, num_inputs=1, num_outputs=1) -> None:
        super().__init__(nombre)
        self.n_in = num_inputs
        self.n_out = num_outputs
        self.param = [float(num_inputs), float(num_outputs)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.salidas = [Puerto(self, "sal", k, 1) for k in range(num_outputs)]
        self.etiqueta = f"CFunction({num_inputs} in, {num_outputs} out)"


class SFunction(Bloque):
    op = ops.OP_S_FUNCTION
    etiqueta = "SFunction"
    def __init__(self, nombre, num_inputs=1, num_outputs=1) -> None:
        super().__init__(nombre)
        self.n_in = num_inputs
        self.n_out = num_outputs
        self.param = [float(num_inputs), float(num_outputs)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.salidas = [Puerto(self, "sal", k, 1) for k in range(num_outputs)]
        self.etiqueta = f"SFunction({num_inputs} in, {num_outputs} out)"


class SimulinkFunction(Bloque):
    op = ops.OP_SIMULINK_FUNCTION
    etiqueta = "SimulinkFunction"
    def __init__(self, nombre, num_inputs=1, num_outputs=1) -> None:
        super().__init__(nombre)
        self.n_in = num_inputs
        self.n_out = num_outputs
        self.param = [float(num_inputs), float(num_outputs)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.salidas = [Puerto(self, "sal", k, 1) for k in range(num_outputs)]
        self.etiqueta = f"SimulinkFunction({num_inputs} in, {num_outputs} out)"


class InterpretedMATLABFunction(Bloque):
    op = ops.OP_INTERPRETED_MATLAB_FUNCTION
    n_in = 1
    n_out = 1
    etiqueta = "InterpretedMATLABFunction"
    def __init__(self, nombre, matlab_fcn="sin", output_dims=1, output_signal_type="auto") -> None:
        super().__init__(nombre)
        self.matlab_fcn = matlab_fcn
        self.output_dims = output_dims
        self.output_signal_type = output_signal_type
        self.etiqueta = f"InterpMATLAB({matlab_fcn})"


class CCaller(Bloque):
    op = ops.OP_C_CALLER
    etiqueta = "CCaller"
    def __init__(self, nombre, num_inputs=1, num_outputs=1) -> None:
        super().__init__(nombre)
        self.n_in = num_inputs
        self.n_out = num_outputs
        self.param = [float(num_inputs), float(num_outputs)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.salidas = [Puerto(self, "sal", k, 1) for k in range(num_outputs)]
        self.etiqueta = f"CCaller({num_inputs} in, {num_outputs} out)"


class Level2SFunction(Bloque):
    op = ops.OP_LEVEL2_S_FUNCTION
    etiqueta = "Level2SFunction"
    def __init__(self, nombre, num_inputs=1, num_outputs=1) -> None:
        super().__init__(nombre)
        self.n_in = num_inputs
        self.n_out = num_outputs
        self.param = [float(num_inputs), float(num_outputs)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.salidas = [Puerto(self, "sal", k, 1) for k in range(num_outputs)]
        self.etiqueta = f"Level2SFunction({num_inputs} in, {num_outputs} out)"


class DataTypeConversion(Bloque):
    op = ops.OP_DATA_TYPE_CONVERSION
    n_in = 1
    n_out = 1
    etiqueta = "DataTypeConversion"
    def __init__(self, nombre, output_type="double") -> None:
        super().__init__(nombre)
        self.output_type = output_type
        self.etiqueta = f"DataTypeConv({output_type})"


class DataTypeConversionInherited(Bloque):
    op = ops.OP_DATA_TYPE_CONVERSION_INHERITED
    n_in = 1
    n_out = 1
    etiqueta = "DataTypeConversionInherited"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "DataTypeConvInherited"


class DataTypeDuplicate(Bloque):
    op = ops.OP_DATA_TYPE_DUPLICATE
    n_in = 1
    n_out = 1
    etiqueta = "DataTypeDuplicate"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "DataTypeDuplicate"


class DataTypePropagation(Bloque):
    op = ops.OP_DATA_TYPE_PROPAGATION
    n_in = 1
    n_out = 1
    etiqueta = "DataTypePropagation"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "DataTypePropagation"


class DataTypeScalingStrip(Bloque):
    op = ops.OP_DATA_TYPE_SCALING_STRIP
    n_in = 1
    n_out = 1
    etiqueta = "DataTypeScalingStrip"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "DataTypeScalingStrip"


class RateTransition(Bloque):
    op = ops.OP_RATE_TRANSITION
    n_in = 1
    n_out = 1
    etiqueta = "RateTransition"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "RateTransition"


class SignalConversion(Bloque):
    op = ops.OP_SIGNAL_CONVERSION
    n_in = 1
    n_out = 1
    etiqueta = "SignalConversion"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "SignalConversion"


class SignalSpecification(Bloque):
    op = ops.OP_SIGNAL_SPECIFICATION
    n_in = 1
    n_out = 1
    etiqueta = "SignalSpecification"
    def __init__(self, nombre, dimensions=1, sample_time=-1, data_type="double", complexity="real") -> None:
        super().__init__(nombre)
        self.param = [float(dimensions), float(sample_time)]
        self.dimensions = dimensions
        self.sample_time = sample_time
        self.data_type = data_type
        self.complexity = complexity
        self.etiqueta = f"SignalSpec({dimensions}D, Ts={sample_time}, {data_type})"


class UnitConversion(Bloque):
    op = ops.OP_UNIT_CONVERSION
    n_in = 1
    n_out = 1
    etiqueta = "UnitConversion"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "UnitConversion"


class Width(Bloque):
    op = ops.OP_WIDTH
    n_in = 1
    n_out = 1
    etiqueta = "Width"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "Width"


class Probe(Bloque):
    op = ops.OP_PROBE
    n_in = 1
    n_out = 3
    etiqueta = "Probe"
    def __init__(self, nombre, probe_width=True, probe_sample_time=False, probe_data_type=False, probe_complexity=False, probe_signal_dims=False) -> None:
        super().__init__(nombre)
        self.param = [float(1.0 if probe_width else 0.0), float(1.0 if probe_sample_time else 0.0),
                      float(1.0 if probe_data_type else 0.0), float(1.0 if probe_complexity else 0.0),
                      float(1.0 if probe_signal_dims else 0.0)]
        self.n_out = sum([probe_width, probe_sample_time, probe_data_type, probe_complexity, probe_signal_dims])
        self.salida = Puerto(self, "sal", 0, self.n_out)
        self.etiqueta = f"Probe(w={probe_width}, Ts={probe_sample_time}, dt={probe_data_type}, cx={probe_complexity}, dim={probe_signal_dims})"


class WeightedSampleTime(Bloque):
    op = ops.OP_WEIGHTED_SAMPLE_TIME
    n_in = 1
    n_out = 1
    etiqueta = "WeightedSampleTime"
    def __init__(self, nombre, operation="Ts Only", weight=1.0) -> None:
        super().__init__(nombre)
        op_map = {"Ts Only": 0, "1/Ts Only": 1, "Weighted Sample Time": 2}
        if operation not in op_map:
            raise ValueError(f"operation debe ser una de {list(op_map)}")
        self.param = [float(op_map[operation]), float(weight)]
        self.etiqueta = f"WeightedSampleTime({operation}, w={weight})"


class Assertion(Bloque):
    op = ops.OP_ASSERTION
    n_in = 1
    n_out = 0
    etiqueta = "Assertion"
    def __init__(self, nombre, enable=True, stop_on_fail=True) -> None:
        super().__init__(nombre)
        self.param = [float(1.0 if enable else 0.0), float(1.0 if stop_on_fail else 0.0)]
        self.etiqueta = f"Assertion(enable={enable}, stop={stop_on_fail})"


class CheckStaticRange(Bloque):
    op = ops.OP_CHECK_STATIC_RANGE
    n_in = 1
    n_out = 1
    etiqueta = "CheckStaticRange"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "CheckStaticRange"


class CheckDynamicRange(Bloque):
    op = ops.OP_CHECK_DYNAMIC_RANGE
    n_in = 1
    n_out = 1
    etiqueta = "CheckDynamicRange"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "CheckDynamicRange"


class CheckDiscreteGradient(Bloque):
    op = ops.OP_CHECK_DISCRETE_GRADIENT
    n_in = 1
    n_out = 1
    etiqueta = "CheckDiscreteGradient"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "CheckDiscreteGradient"


class CheckInputResolution(Bloque):
    op = ops.OP_CHECK_INPUT_RESOLUTION
    n_in = 1
    n_out = 1
    etiqueta = "CheckInputResolution"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "CheckInputResolution"


class CheckStaticGap(Bloque):
    op = ops.OP_CHECK_STATIC_GAP
    n_in = 1
    n_out = 1
    etiqueta = "CheckStaticGap"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "CheckStaticGap"


class CheckDynamicGap(Bloque):
    op = ops.OP_CHECK_DYNAMIC_GAP
    n_in = 1
    n_out = 1
    etiqueta = "CheckDynamicGap"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "CheckDynamicGap"


class CheckStaticBound(Bloque):
    op = ops.OP_CHECK_STATIC_BOUND
    n_in = 1
    n_out = 1
    etiqueta = "CheckStaticBound"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "CheckStaticBound"


class CheckDynamicBound(Bloque):
    op = ops.OP_CHECK_DYNAMIC_BOUND
    n_in = 1
    n_out = 1
    etiqueta = "CheckDynamicBound"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "CheckDynamicBound"


class ModelInfo(Bloque):
    op = ops.OP_MODEL_INFO
    n_in = 0
    n_out = 0
    etiqueta = "ModelInfo"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "ModelInfo"


class DocBlock(Bloque):
    op = ops.OP_DOCBLOCK
    n_in = 0
    n_out = 0
    etiqueta = "DocBlock"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "DocBlock"


class BlockSupportTable(Bloque):
    op = ops.OP_BLOCK_SUPPORT_TABLE
    n_in = 0
    n_out = 0
    etiqueta = "BlockSupportTable"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "BlockSupportTable"


class DateTimeClock(Bloque):
    op = ops.OP_DATETIME_CLOCK
    n_in = 0
    n_out = 1
    etiqueta = "DateTimeClock"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "DateTimeClock"


class DateTimeConverter(Bloque):
    op = ops.OP_DATETIME_CONVERTER
    n_in = 1
    n_out = 1
    etiqueta = "DateTimeConverter"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "DateTimeConverter"


class StringConstant(Bloque):
    op = ops.OP_STRING_CONSTANT
    n_in = 0
    n_out = 1
    etiqueta = "StringConstant"
    def __init__(self, nombre, value="") -> None:
        super().__init__(nombre)
        self.value = value
        self.etiqueta = f"StringConst('{value}')"


class StringToASCII(Bloque):
    op = ops.OP_STRING_TO_ASCII
    n_in = 1
    n_out = 1
    etiqueta = "StringToASCII"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "StringToASCII"


class ASCIIToString(Bloque):
    op = ops.OP_ASCII_TO_STRING
    n_in = 1
    n_out = 1
    etiqueta = "ASCIIToString"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "ASCIIToString"


class ComposeString(Bloque):
    op = ops.OP_COMPOSE_STRING
    etiqueta = "ComposeString"
    def __init__(self, nombre, num_inputs=2, format_spec="%s") -> None:
        super().__init__(nombre)
        self.n_in = num_inputs
        self.format_spec = format_spec
        self.param = [float(num_inputs)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.etiqueta = f"ComposeString({num_inputs} in, '{format_spec}')"


class ScanString(Bloque):
    op = ops.OP_SCAN_STRING
    n_in = 1
    etiqueta = "ScanString"
    def __init__(self, nombre, format_spec="%s", num_outputs=1) -> None:
        super().__init__(nombre)
        self.format_spec = format_spec
        self.n_out = num_outputs
        self.salidas = [Puerto(self, "sal", k, 1) for k in range(num_outputs)]
        self.etiqueta = f"ScanString('{format_spec}', {num_outputs} out)"


class StringCompare(Bloque):
    op = ops.OP_STRING_COMPARE
    n_in = 2
    n_out = 1
    etiqueta = "StringCompare"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "StringCompare"


class StringConcatenate(Bloque):
    op = ops.OP_STRING_CONCATENATE
    etiqueta = "StringConcatenate"
    def __init__(self, nombre, num_inputs=2) -> None:
        super().__init__(nombre)
        self.n_in = num_inputs
        self.param = [float(num_inputs)]
        self.entradas = [Puerto(self, "ent", k, 1) for k in range(num_inputs)]
        self.etiqueta = f"StringConcat({num_inputs} in)"


class StringFind(Bloque):
    op = ops.OP_STRING_FIND
    n_in = 2
    n_out = 1
    etiqueta = "StringFind"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "StringFind"


class StringLength(Bloque):
    op = ops.OP_STRING_LENGTH
    n_in = 1
    n_out = 1
    etiqueta = "StringLength"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "StringLength"


class StringToDouble(Bloque):
    op = ops.OP_STRING_TO_DOUBLE
    n_in = 1
    n_out = 1
    etiqueta = "StringToDouble"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "StringToDouble"


class StringToSingle(Bloque):
    op = ops.OP_STRING_TO_SINGLE
    n_in = 1
    n_out = 1
    etiqueta = "StringToSingle"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "StringToSingle"


class StringToEnum(Bloque):
    op = ops.OP_STRING_TO_ENUM
    n_in = 1
    n_out = 1
    etiqueta = "StringToEnum"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "StringToEnum"


class Substring(Bloque):
    op = ops.OP_SUBSTRING
    n_in = 1
    n_out = 1
    etiqueta = "Substring"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "Substring"


class ToString(Bloque):
    op = ops.OP_TO_STRING
    n_in = 1
    n_out = 1
    etiqueta = "ToString"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "ToString"


class Knob(Bloque):
    op = ops.OP_KNOB
    n_in = 1
    n_out = 0
    etiqueta = "Knob"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "Knob"


class Slider(Bloque):
    op = ops.OP_SLIDER
    n_in = 1
    n_out = 0
    etiqueta = "Slider"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "Slider"


class Gauge(Bloque):
    op = ops.OP_GAUGE
    n_in = 1
    n_out = 0
    etiqueta = "Gauge"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "Gauge"


class Lamp(Bloque):
    op = ops.OP_LAMP
    n_in = 1
    n_out = 0
    etiqueta = "Lamp"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "Lamp"


class DashboardDisplay(Bloque):
    op = ops.OP_DASHBOARD_DISPLAY
    n_in = 1
    n_out = 0
    etiqueta = "DashboardDisplay"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "DashboardDisplay"


class Button(Bloque):
    op = ops.OP_BUTTON
    n_in = 1
    n_out = 0
    etiqueta = "Button"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "Button"


class CallbackButton(Bloque):
    op = ops.OP_CALLBACK_BUTTON
    n_in = 1
    n_out = 0
    etiqueta = "CallbackButton"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "CallbackButton"


class CircularGauge(Bloque):
    op = ops.OP_CIRCULAR_GAUGE
    n_in = 1
    n_out = 0
    etiqueta = "CircularGauge"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "CircularGauge"


class IncrementStoredInteger(Bloque):
    op = ops.OP_INCREMENT_STORED_INTEGER
    n_in = 1
    n_out = 1
    etiqueta = "IncrementStoredInteger"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "IncrementStoredInteger"


class DecrementStoredInteger(Bloque):
    op = ops.OP_DECREMENT_STORED_INTEGER
    n_in = 1
    n_out = 1
    etiqueta = "DecrementStoredInteger"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "DecrementStoredInteger"


class TransferFcnDirectFormII(Bloque):
    op = ops.OP_TRANSFER_FCN_DIRECT_FORM_II
    n_in = 1
    n_out = 1
    etiqueta = "TransferFcnDirectFormII"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "TransferFcnDirectFormII"


class TransferFcnDirectFormIITranspose(Bloque):
    op = ops.OP_TRANSFER_FCN_DIRECT_FORM_II_T
    n_in = 1
    n_out = 1
    etiqueta = "TransferFcnDirectFormIITranspose"
    def __init__(self, nombre) -> None:
        super().__init__(nombre)
        self.etiqueta = "TransferFcnDirectFormIITranspose"
