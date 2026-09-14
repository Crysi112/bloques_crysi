s = open('C:/Users/CRYSI/Documents/bloques_crysi_c/ejemplos/03_protecciones/13NCORDINACION.py', encoding='utf-8').read()

old = '''import cmath
import math
from pathlib import Path

import numpy as np
from bloques_crysi.red import RedOpenDSS
from bloques_crysi import ('''

new = '''import sys
# Ensure we use the correct bloques_crysi (worktree)
sys.path = [p for p in sys.path if 'bloques_crysi' not in p]
sys.path.insert(0, 'C:/Users/CRYSI/Documents/bloques_crysi_c/src')

import cmath
import math
from pathlib import Path

import numpy as np
from bloques_crysi.red import RedOpenDSS
from bloques_crysi import ('''

if old in s:
    s = s.replace(old, new)
    with open('C:/Users/CRYSI/Documents/bloques_crysi_c/ejemplos/03_protecciones/13NCORDINACION.py', 'w', encoding='utf-8') as f:
        f.write(s)
    print('Fixed')
else:
    print('Pattern not found')