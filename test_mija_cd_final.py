#!/usr/bin/env python3
"""Ejecuta los benchmarks MIJA-CD: escalón 98->175 W y perfil hospitalario 27 s."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from benchmarks.benchmark_mija_cd import main

if __name__ == "__main__":
    main()
