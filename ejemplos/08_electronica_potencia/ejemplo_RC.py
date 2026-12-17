from bloques_crysi import Modelo, FuenteSeno, Scope, Ganancia
from bloques_crysi.mna import Nodo, Resistor, Capacitor, VSource, SubredMNA


m = Modelo(dt=1e-5)

gnd = Nodo("GND")
n1 = Nodo("N1")
n2 = Nodo("N2")

vs = VSource("Vs", n1, gnd, idx_u=0)
r = Resistor("R", n1, n2, R=10.0)
c = Capacitor("C", n2, gnd, C=470e-6)

red = m.add(SubredMNA("red_RC", nodos=[gnd, n1, n2], componentes=[vs, r, c], dt=m.dt, mediciones_v=[(n1, n2), (n2, gnd)], mediciones_i=[vs]))

src = m.add(FuenteSeno("src", amplitud=10.0, frecuencia=50.0))

sc = m.add(Scope("scope_RC", anchos=[1, 1, 1], guiones=["v_R [V]", "v_C [V]", "i [A]"], titulo="RC serie"))

# La corriente MNA de la fuente sale con signo opuesto a la serie
# (convencion pasiva), se invierte con Ganancia -1.
inv = m.add(Ganancia("inv_i", -1.0))

m.conectar(src.salida, red.entrada)
m.conectar(red.salida[0], sc.canales[0])
m.conectar(red.salida[1], sc.canales[1])
m.conectar(red.salida[2], inv.entrada)
m.conectar(inv.salida, sc.canales[2])

res = m.run(0.2, registrar=[sc])

t_rc, d_rc = sc.datos(res)

print("RC: V_R pico [V]:", abs(d_rc).max(axis=0)[0])
print("RC: V_C pico [V]:", abs(d_rc).max(axis=0)[1])
print("RC: I pico [A]:", abs(d_rc).max(axis=0)[2])
