#!/usr/bin/env python3
"""Prueba directa del PWM por el puerto, sin el modelo HIL.

Envia la trama [AA 55 hi lo XOR] a 115200 y lee las tramas 0x41 para ver
angulo y RPM. Sirve para saber si el problema esta en el HIL o en la
potencia/firmware.

Uso:  python 17_test_pwm.py [COM]
"""
import struct
import sys
import time

import serial

COM = sys.argv[1] if len(sys.argv) > 1 else "COM9"
FULL = 14399.0


class Lector:
    def __init__(self, puerto):
        self.ser = serial.Serial(puerto, 115200, timeout=0)
        self.buf = bytearray()
        self.ang = 0.0
        self.rpm = 0.0
        self.v = 0.0
        self.ina = 0.0

    def enviar(self, duty):
        d = int(round(max(0.0, min(1.0, duty)) * FULL))
        t = bytes([0xAA, 0x55, (d >> 8) & 0xFF, d & 0xFF])
        self.ser.write(t + bytes([t[0] ^ t[1] ^ t[2] ^ t[3]]))

    def leer(self):
        self.buf += self.ser.read(4096)
        while True:
            if len(self.buf) < 3:
                return
            sync = self.buf[0]
            if sync in (0x41, 0x55):
                flen = 8
            elif sync == 0x42:
                flen = 4
            elif sync == 0xFE:
                flen = 3
            else:
                del self.buf[0]
                continue
            if len(self.buf) < flen:
                return
            chk = 0
            for b in self.buf[:flen - 1]:
                chk ^= b
            if chk != self.buf[flen - 1]:
                del self.buf[0]
                continue
            if sync in (0x41, 0x55):
                self.ang = ((self.buf[1] << 8) | self.buf[2]) * 360.0 / 4096.0
                self.rpm = struct.unpack("<f", bytes(self.buf[3:7]))[0]
            elif sync == 0x42:
                self.v = ((self.buf[1] << 8) | self.buf[2]) / 1000.0
                self.ina = 1.0
            else:
                self.ina = float(self.buf[1] != 0)
            del self.buf[:flen]

    def cerrar(self):
        self.enviar(0.0)
        time.sleep(0.1)
        self.ser.close()


def tramo(lec, duty, seg):
    print(f"\nPWM {duty * 100:5.1f}% durante {seg:.0f} s")
    t0 = time.monotonic()
    prox = 0.0
    angs, rpms = [], []
    while time.monotonic() - t0 < seg:
        lec.enviar(duty)
        lec.leer()
        angs.append(lec.ang)
        rpms.append(lec.rpm)
        now = time.monotonic() - t0
        if now >= prox:
            print(f"  t={now:4.1f}  ang={lec.ang:7.1f}  RPM={lec.rpm:8.1f}  "
                  f"Vbus={lec.v:6.3f}  INA={lec.ina:.0f}", flush=True)
            prox += 0.5
        time.sleep(0.02)
    print(f"  resumen: ang {min(angs):.1f}..{max(angs):.1f}   "
          f"RPM {min(rpms):+.1f}..{max(rpms):+.1f}")


def main():
    print(f"Prueba directa en {COM}")
    lec = Lector(COM)
    try:
        lec.enviar(0.0)
        time.sleep(0.5)
        lec.leer()
        print(f"  INA={lec.ina:.0f}  Vbus={lec.v:.3f}")
        for duty, seg in ((0.0, 1.0), (0.60, 3.0), (0.80, 3.0),
                          (0.90, 3.0), (1.00, 2.0)):
            tramo(lec, duty, seg)
        return 0
    finally:
        print("\nParando motor...")
        lec.cerrar()
        print("Listo.")


if __name__ == "__main__":
    raise SystemExit(main())
