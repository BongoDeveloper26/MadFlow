"""
conftest.py -> pytest lo carga antes de los tests.

Igual que en TechNova: los módulos no son un paquete instalable, así que añadimos
sus carpetas a la ruta de búsqueda de Python.
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
for carpeta in ("ingesta",):
    sys.path.insert(0, str(RAIZ / carpeta))
