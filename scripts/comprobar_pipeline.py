"""
comprobar_pipeline.py -> ¿Están llegando los datos? Resumen rápido de PostgreSQL.

Muestra, para cada tabla: filas totales, primera y última consulta y cuánto hace de la última.
Si la última consulta es de hace más de 3 minutos, algo se ha parado (productor o consumidor).

Uso:
    python scripts/comprobar_pipeline.py
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ingesta"))

import psycopg  # noqa: E402

import configuracion as cfg  # noqa: E402

CONSULTAS = {
    "raw.llegadas_emt": "SELECT count(*), min(consultado_en), max(consultado_en), count(DISTINCT consultado_en) FROM raw.llegadas_emt",
    "raw.bicimad_estado": "SELECT count(*), min(consultado_en), max(consultado_en), count(DISTINCT consultado_en) FROM raw.bicimad_estado",
    "raw.llegadas_crtm": "SELECT count(*), min(consultado_en), max(consultado_en), count(DISTINCT consultado_en) FROM raw.llegadas_crtm",
}

LINEAS = """
SELECT linea, count(*) AS filas, count(DISTINCT bus) AS buses, round(avg(segundos_llegada) / 60.0, 1) AS espera_media_min
FROM raw.llegadas_emt
WHERE consultado_en > now() - interval '1 hour'
GROUP BY linea ORDER BY filas DESC LIMIT 10
"""


def main():
    with psycopg.connect(**cfg.POSTGRES) as con, con.cursor() as cur:
        cur.execute("SET TIME ZONE 'Europe/Madrid'")   # las fechas se guardan en UTC; las enseñamos en hora de Madrid
        ahora = datetime.now(timezone.utc)
        print(f"{'Tabla':<20} {'Filas':>9} {'Consultas':>10}  {'Primera':<17} {'Última':<17} Hace")
        for tabla, sql in CONSULTAS.items():
            filas, primera, ultima, consultas = cur.execute(sql).fetchone()
            if not filas:
                print(f"{tabla:<20} {0:>9} {0:>10}  (vacía)")
                continue
            hace = int((ahora - ultima).total_seconds())
            aviso = "  <- ¿se ha parado algo?" if hace > 180 else ""
            print(f"{tabla:<20} {filas:>9,} {consultas:>10}  {primera:%d/%m %H:%M:%S}   {ultima:%d/%m %H:%M:%S}   {hace} s{aviso}"
                  .replace(",", "."))

        print("\nLíneas con más datos en la última hora:")
        print(f"  {'Línea':<6} {'Filas':>7} {'Buses':>6} {'Espera media':>13}")
        for linea, filas, buses, espera in cur.execute(LINEAS).fetchall():
            print(f"  {linea:<6} {filas:>7} {buses:>6} {espera:>10} min")


if __name__ == "__main__":
    main()
