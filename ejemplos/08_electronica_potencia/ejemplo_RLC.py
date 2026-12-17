from bloques_crysi import Modelo, FuenteSeno, Scope, Ganancia
from bloques_crysi.mna import Nodo, Resistor, Capacitor, Inductor, VSource, SubredMNA

# Circuito RLC serie con fuente AC: fuente 10 V pico, 50 Hz, R = 10 ohm, L = 20 mH, C = 470 uF.
# Teoria: f0 = 51.9 Hz, a 50 Hz el circuito esta casi en resonancia, V_L y V_C casi se cancelan.

m = Modelo(dt=1e-5)

gnd = Nodo("GND")
n1 = Nodo("N1")
n2 = Nodo("N2")
n3 = Nodo("N3")

vs = VSource("Vs", n1, gnd, idx_u=0)
r = Resistor("R", n1, n2, R=10.0)
l = Inductor("L", n2, n3, L=20e-3)
c = Capacitor("C", n3, gnd, C=470e-6)

red = m.add(SubredMNA("red_RLC", nodos=[gnd, n1, n2, n3], componentes=[vs, r, l, c], dt=m.dt, mediciones_v=[(n1, n2), (n2, n3), (n3, gnd)], mediciones_i=[vs]))

src = m.add(FuenteSeno("src", amplitud=10.0, frecuencia=50.0))

sc = m.add(Scope("scope_RLC", anchos=[1, 1, 1, 1], guiones=["v_R [V]", "v_L [V]", "v_C [V]", "i [A]"], titulo="RLC serie"))

# La corriente MNA de la fuente sale con signo opuesto a la serie
# (convencion pasiva), se invierte con Ganancia -1.
inv = m.add(Ganancia("inv_i", -1.0))

m.conectar(src.salida, red.entrada)
m.conectar(red.salida[0], sc.canales[0])
m.conectar(red.salida[1], sc.canales[1])
m.conectar(red.salida[2], sc.canales[2])
m.conectar(red.salida[3], inv.entrada)
m.conectar(inv.salida, sc.canales[3])

res = m.run(0.2, registrar=[sc])

t_rlc, d_rlc = sc.datos(res)

print("RLC: V_R pico [V]:", abs(d_rlc).max(axis=0)[0])
print("RLC: V_L pico [V]:", abs(d_rlc).max(axis=0)[1])
print("RLC: V_C pico [V]:", abs(d_rlc).max(axis=0)[2])
print("RLC: I pico [A]:", abs(d_rlc).max(axis=0)[3])
