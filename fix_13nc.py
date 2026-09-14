s = open('C:/Users/CRYSI/Documents/bloques_crysi_c/ejemplos/03_protecciones/13NCORDINACION.py', encoding='utf-8').read()
s = s.replace('r52_650 = crear_proteccion("52", "52_Cab650", t_apertura_mecanica=0.05)2", "52_Cab650", t_apertura_mecanica=0.05)', 'r52_650 = crear_proteccion("52", "52_Cab650", t_apertura_mecanica=0.05)')
with open('C:/Users/CRYSI/Documents/bloques_crysi_c/ejemplos/03_protecciones/13NCORDINACION.py', 'w', encoding='utf-8') as f:
    f.write(s)
print('Fixed')