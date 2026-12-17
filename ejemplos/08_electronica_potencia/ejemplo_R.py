from bloques_crysi import Modelo, FuenteSeno, Scope, Ganancia
from bloques_crysi.mna import Nodo, Resistor, VSource, SubredMNA

m = Modelo(dt=1e-5)

gnd = Nodo("GND")
n1 = Nodo("N1")

vs = VSource("Vs", n1, gnd, idx_u=0)
r = Resistor("R", n1, gnd, R=10.0)

red = m.add(SubredMNA("red_R", nodos=[gnd, n1], componentes=[vs, r], dt=m.dt, mediciones_v=[(n1, gnd)], mediciones_i=[vs]))

src = m.add(FuenteSeno("src", amplitud=10.0, frecuencia=50.0))

sc = m.add(Scope("scope_R", anchos=[1, 1], guiones=["v_R [V]", "i_R [A]"], titulo="R"))

# La corriente MNA de la fuente sale con signo opuesto a la del resistor
# (convencion pasiva), se invierte con Ganancia -1.
inv = m.add(Ganancia("inv_i", -1.0))

m.conectar(src.salida, red.entrada)
m.conectar(red.salida[0], sc.canales[0])
m.conectar(red.salida[1], inv.entrada)
m.conectar(inv.salida, sc.canales[1])

res = m.run(0.2, registrar=[sc])

t_r, d_r = sc.datos(res)

print("R: V_R pico [V]:", abs(d_r).max(axis=0)[0])
print("R: I_R pico [A]:", abs(d_r).max(axis=0)[1])
