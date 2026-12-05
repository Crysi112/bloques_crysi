from bloques_crysi import Modelo, FuenteSeno, Scope, Ganancia
from bloques_crysi.mna import Nodo, Resistor, Inductor, VSource, SubredMNA

# Circuito RL serie con fuente AC: fuente 10 V pico, 50 Hz, R = 10 ohm, L = 20 mH.
# Teoria: Xl = 6.28 ohm, corriente atrasada respecto a la tension.

m = Modelo(dt=1e-5)

gnd = Nodo("GND")
n1 = Nodo("N1")
n2 = Nodo("N2")

vs = VSource("Vs", n1, gnd, idx_u=0)
r = Resistor("R", n1, n2, R=10.0)
l = Inductor("L", n2, gnd, L=20e-3)

red = m.add(SubredMNA("red_RL", nodos=[gnd, n1, n2], componentes=[vs, r, l], dt=m.dt, mediciones_v=[(n1, n2), (n2, gnd)], mediciones_i=[vs]))

src = m.add(FuenteSeno("src", amplitud=10.0, frecuencia=50.0))

sc = m.add(Scope("scope_RL", anchos=[1, 1, 1], guiones=["v_R [V]", "v_L [V]", "i [A]"], titulo="RL serie"))

# La corriente MNA de la fuente sale con signo opuesto a la serie
# (convencion pasiva), se invierte con Ganancia -1.
inv = m.add(Ganancia("inv_i", -1.0))

m.conectar(src.salida, red.entrada)
m.conectar(red.salida[0], sc.canales[0])
m.conectar(red.salida[1], sc.canales[1])
m.conectar(red.salida[2], inv.entrada)
m.conectar(inv.salida, sc.canales[2])

res = m.run(0.2, registrar=[sc])

t_rl, d_rl = sc.datos(res)

print("RL: V_R pico [V]:", abs(d_rl).max(axis=0)[0])
print("RL: V_L pico [V]:", abs(d_rl).max(axis=0)[1])
print("RL: I pico [A]:", abs(d_rl).max(axis=0)[2])
