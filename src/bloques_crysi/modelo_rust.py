"""High-level Python wrapper for Rust simulation core."""
from typing import Optional, Sequence, List, Dict, Any
import numpy as np
from . import opcodes as ops
from ._core import PyModelo as _PyModelo, PyBloque as _PyBloque, PyOpCode as OpCode, sim_run
from .puertos import Puerto, Sensor
from .bloques import Bloque
from .scope import Scope


class Modelo:
    """High-level simulation model using Rust core."""
    
    def __init__(self, dt: float = 0.001, n_bloques: int = 10, n_sig: int = 20,
                 n_alg: int = 0, max_iter: int = 10, tol: float = 1e-6,
                 w_opt: float = 1.0, method: int = 0, t_fin: float = 1.0):
        self._rust_modelo = _PyModelo(dt, n_bloques, n_sig, n_alg, max_iter, tol, w_opt, method, t_fin)
        self.dt = dt
        self.t_fin = t_fin
        self.bloques: List[Bloque] = []
        self._conexiones: List[tuple] = []
        self._nsig = 0
        self._pending_connections: List[tuple] = []
    
    def add(self, bloque: Bloque) -> Bloque:
        """Add a block to the model."""
        # Assign signal indices
        bloque.in_idx = list(range(self._nsig, self._nsig + bloque.n_in))
        self._nsig += bloque.n_in
        bloque.out_idx = list(range(self._nsig, self._nsig + bloque.n_out))
        self._nsig += bloque.n_out
        
        self.bloques.append(bloque)
        
        # Process pending connections
        pendientes = getattr(bloque, "_pendientes_conectar", None)
        if pendientes:
            for origen, destino in pendientes:
                self.conectar(origen, destino)
        
        return bloque
    
    def conectar(self, origen: Puerto, destino: Puerto) -> None:
        """Connect output to input."""
        if origen.n != destino.n:
            raise ValueError(f"Puertos con distinto tamaño: {origen.n} != {destino.n}")
        if origen.tipo not in ("sal", "ent") or destino.tipo != "ent":
            raise ValueError("Debe conectar salida -> entrada.")
        self._conexiones.append((origen, destino))
    
    def _resolver(self):
        """Resolve connections and build signal indices."""
        for origen, destino in self._conexiones:
            o = origen.indices()
            for k in range(destino.n):
                destino.bloque.in_idx[destino.offset + k] = o[k]
        
        for b in self.bloques:
            if hasattr(b, "T_L") and getattr(b, "mecanica_interna", True):
                tl_puerto = b.T_L
                if all(k < 0 for k in tl_puerto.indices()):
                    cero_nombre = f"_TL_cero_{b.nombre}"
                    cero = next((bl for bl in self.bloques if bl.nombre == cero_nombre), None)
                    if cero is None:
                        from .bloques import FuenteConstante
                        cero = self.add(FuenteConstante(cero_nombre, 0.0))
                    self.conectar(cero.salida, tl_puerto)
        
        for b in self.bloques:
            if getattr(b, "es_scope", False):
                continue
            n_opc = getattr(b, "opcionales", 0)
            if b.n_in - n_opc and any(k < 0 for k in b.in_idx[:b.n_in - n_opc]):
                raise ValueError(f"El bloque {b.nombre} tiene entradas sin conectar: {b.in_idx}")
    
    def simular(self, t_fin: Optional[float] = None) -> Dict[str, np.ndarray]:
        """Run simulation and return results."""
        if t_fin is not None:
            self.t_fin = t_fin
        
        self._resolver()
        
        # Build Rust blocks
        self._rust_modelo = _PyModelo(self.dt, len(self.bloques), self._nsig, 
                                       0, 10, 1e-6, 1.0, 0, self.t_fin)
        
        for b in self.bloques:
            rust_bloque = _PyBloque(
                b.op, b.n_in, b.in_idx, b.n_out, b.out_idx,
                len(b.param), b.param, b.n_state, self.dt, b.Ts
            )
            # Set initial states
            if b.estados_iniciales:
                rust_bloque.set_state(b.estados_iniciales.copy())
            self._rust_modelo.add_bloque(rust_bloque)
        
        # Run simulation: registrar TODAS las salidas de cada bloque.
        n_steps = int(self.t_fin / self.dt)
        n_rec = n_steps + 1
        rec_map = []  # lista de (bloque, k_salida) por columna
        rec_idx = []
        for b in self.bloques:
            if b.n_out > 0:
                for k in range(b.n_out):
                    rec_idx.append(b.out_idx[k])
                    rec_map.append((b, k))
        rec_buf = np.zeros((n_rec, len(rec_idx)), dtype=np.float64)
        
        sim_run(self._rust_modelo, n_steps, n_rec, rec_idx, rec_buf)
        
        # Build results: clave "nombre" para la salida 0, "nombre:k" para k>0
        result = {"t": np.linspace(0, self.t_fin, n_rec)}
        for col, (b, k) in enumerate(rec_map):
            key = b.nombre if k == 0 else f"{b.nombre}:{k}"
            result[key] = rec_buf[:, col]
        
        return result
    
    @property
    def sig(self):
        return self._rust_modelo.sig
    
    @property
    def t(self):
        return self._rust_modelo.t


# For backward compatibility
def simular(modelo, t_fin: float, dt: float = 0.001) -> Dict[str, np.ndarray]:
    """Standalone simulation function."""
    modelo.dt = dt
    modelo.t_fin = t_fin
    return modelo.simular()