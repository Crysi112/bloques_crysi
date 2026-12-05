from . import opcodes as ops
from .bloques import Bloque
from .puertos import Puerto, Sensor


class MotorHardwareCH32(Bloque):
    op = ops.OP_HW_SERIAL
    n_in = 1
    n_out = 4
    n_state = 0
    etiqueta = "HW_MOTOR"
    NOMBRES = ["angulo", "rpm", "voltaje", "ina_ok"]

    def __init__(self, nombre, puerto_com, baudrate=115200):
        super().__init__(nombre)
        self.param = [float(puerto_com), float(baudrate)]
        self.etiqueta = f"CH32(COM{puerto_com})"
        self.duty = Puerto(self, "ent", 0, 1)
        self.salida_angulo = Puerto(self, "sal", 0, 1)
        self.salida_rpm = Puerto(self, "sal", 1, 1)
        self.salida_voltaje = Puerto(self, "sal", 2, 1)
        self.salida_ina_ok = Puerto(self, "sal", 3, 1)

    def sensorAngulo(self):
        return Sensor(f"{self.nombre}_ang", self, "sal", 0, 1)

    def sensorVelocidad(self):
        return Sensor(f"{self.nombre}_rpm", self, "sal", 1, 1)

    def sensorVoltaje(self):
        """Tensión de bus del INA226 en voltios (0 si aún no hay trama)."""
        return Sensor(f"{self.nombre}_v", self, "sal", 2, 1)

    def sensorINA(self):
        """1 si el INA226 responde (latido 0xFE), 0 si no."""
        return Sensor(f"{self.nombre}_ina", self, "sal", 3, 1)
