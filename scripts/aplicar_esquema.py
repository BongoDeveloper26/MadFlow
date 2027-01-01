"""
aplicar_esquema.py -> Ejecuta todos los sql/init/*.sql sobre la base de datos.

PostgreSQL solo ejecuta sql/init la PRIMERA vez que se crea el contenedor. Cuando
añadimos tablas nuevas (como raw.llegadas_crtm en la fase 1b.2), este script las crea
sin borrar nada: todos los ficheros usan CREATE ... IF NOT EXISTS.

Uso:
    python scripts/aplicar_esquema.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ingesta"))

import psycopg  # noqa: E402

import configuracion as cfg  # noqa: E402


def main():
    ficheros = sorted((cfg.RAIZ / "sql" / "init").glob("*.sql"))
    with psycopg.connect(**cfg.POSTGRES, autocommit=True) as con:
        for f in ficheros:
            con.execute(f.read_text(encoding="utf-8"))
            print(f"  {f.name:<18} aplicado")


if __name__ == "__main__":
    main()
