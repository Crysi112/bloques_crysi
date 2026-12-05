import serial, struct, time

ser = serial.Serial('COM7', 115200, timeout=0.1)  # ajusta COM
time.sleep(0.5)

def read_frame():
    while True:
        b = ser.read(1)
        if not b: return None
        if b[0] == 0x41:  # angle+rpm
            rest = ser.read(7)
            if len(rest) == 7 and (b[0] ^ rest[0] ^ rest[1] ^ rest[2] ^ rest[3] ^ rest[4] ^ rest[5] ^ rest[6]) == 0:
                angle = (rest[0] << 8) | rest[1]
                rpm = struct.unpack('<f', rest[2:6])[0]
                return ('data', angle, rpm)
        elif b[0] == 0x42:  # voltaje
            rest = ser.read(3)
            if len(rest) == 3 and (b[0] ^ rest[0] ^ rest[1] ^ rest[2]) == 0:
                mv = (rest[0] << 8) | rest[1]
                return ('volt', mv)
        elif b[0] == 0xFE:  # I2C presence check
            rest = ser.read(2)
            if len(rest) == 2 and (b[0] ^ rest[0] ^ rest[1]) == 0:
                return ('i2c', rest[0])  # 0x01 = OK, 0x00 = FAIL

print("Esperando tramas... (Ctrl+C para salir)")
try:
    while True:
        f = read_frame()
        if f:
            if f[0] == 'data':
                print(f"Ángulo: {f[1]}  RPM: {f[2]:.1f}")
            elif f[0] == 'volt':
                print(f"Voltaje bus: {f[1]} mV  ({f[1]/1000:.2f} V)")
            elif f[0] == 'i2c':
                print(f"I2C INA226: {'OK ✓' if f[1] == 1 else 'NO RESPONDE ✗'}")
except KeyboardInterrupt:
    pass