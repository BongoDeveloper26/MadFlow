"""
cargar_gtfs.py -> Fase 1b.1: carga en PostgreSQL el HORARIO PROGRAMADO de las líneas del CRTM.

Un GTFS es un zip con varios CSV enlazados entre sí:

    routes.txt      la línea 687                         -> gtfs.rutas
    trips.txt       cada expedición de esa línea          -> gtfs.viajes
    stop_times.txt  a qué hora pasa cada expedición       -> gtfs.horarios
                    por cada parada
    stops.txt       nombre y posición de cada parada      -> gtfs.paradas
    calendar.txt    qué días funciona cada expedición     -> gtfs.calendario
    calendar_dates  festivos y excepciones                -> gtfs.calendario_excepciones

El GTFS del CRTM trae TODAS las líneas interurbanas (cientos). Este script se queda
solo con las de configuracion.LINEAS_CRTM siguiendo los enlaces:
línea -> sus expediciones -> sus horarios -> sus paradas y sus días de servicio.

Igual que el ETL de TechNova: calcula el SHA-256 del fichero y, si ya se cargó ese mismo
fichero para las mismas líneas, no lo vuelve a cargar (salvo con --forzar).

Uso:
    python ingesta/cargar_gtfs.py
    python ingesta/cargar_gtfs.py --fichero data/gtfs/otro.zip --lineas 687 691 --forzar
"""
import argparse
import csv
import hashlib
import io
import json
import sys
import zipfile
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import configuracion as cfg  # noqa: E402

FICHEROS = ("routes.txt", "trips.txt", "stop_times.txt", "stops.txt", "calendar.txt", "calendar_dates.txt")


# ----------------------------------------------------------------------
# Lectura del zip (funciones puras: fáciles de testear)
# ----------------------------------------------------------------------
def abrir_gtfs(ruta: Path) -> zipfile.ZipFile:
    """
    Devuelve el zip que tiene routes.txt. Algunos portales publican un zip que dentro
    lleva otro zip: en ese caso se abre el de dentro.
    """
    z = zipfile.ZipFile(ruta)
    nombres = {Path(n).name for n in z.namelist()}
    if "routes.txt" in nombres:
        return z
    for n in z.namelist():
        if n.lower().endswith(".zip"):
            interior = zipfile.ZipFile(io.BytesIO(z.read(n)))
            if any(Path(m).name == "routes.txt" for m in interior.namelist()):
                return interior
    raise SystemExit(f"{ruta} no parece un GTFS: no tiene routes.txt")


def leer_csv(z: zipfile.ZipFile, nombre: str):
    """Recorre un CSV del zip fila a fila (sin cargarlo entero en memoria: stop_times es enorme)."""
    miembro = next((n for n in z.namelist() if Path(n).name == nombre), None)
    if miembro is None:
        return
    with z.open(miembro) as f:
        lector = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))
        for fila in lector:
            yield {k.strip(): (v or "").strip() for k, v in fila.items() if k}


def hora_a_segundos(texto: str) -> int | None:
    """'07:45:00' -> 27900. En GTFS una expedición que acaba de madrugada puede poner '25:10:00'."""
    try:
        h, m, s = (int(x) for x in texto.split(":"))
        return h * 3600 + m * 60 + s
    except (ValueError, AttributeError):
        return None


def fecha_gtfs(texto: str) -> date | None:
    """'20270101' -> date(2027, 1, 1)."""
    try:
        return datetime.strptime(texto, "%Y%m%d").date()
    except (ValueError, TypeError):
        return None


def extraer_lineas(z: zipfile.ZipFile, lineas: set[str], fuente: str) -> dict[str, list[tuple]]:
    """Sigue los enlaces del GTFS y devuelve las filas de cada tabla, solo para `lineas`."""
    rutas = [r for r in leer_csv(z, "routes.txt") if r.get("route_short_name") in lineas]
    ruta_ids = {r["route_id"] for r in rutas}

    viajes = [v for v in leer_csv(z, "trips.txt") if v.get("route_id") in ruta_ids]
    viaje_ids = {v["trip_id"] for v in viajes}
    servicio_ids = {v["service_id"] for v in viajes}

    horarios = [h for h in leer_csv(z, "stop_times.txt") if h.get("trip_id") in viaje_ids]
    parada_ids = {h["stop_id"] for h in horarios}

    paradas = [p for p in leer_csv(z, "stops.txt") if p.get("stop_id") in parada_ids]
    calendario = [c for c in leer_csv(z, "calendar.txt") if c.get("service_id") in servicio_ids]
    excepciones = [e for e in leer_csv(z, "calendar_dates.txt") if e.get("service_id") in servicio_ids]

    def num(x, tipo=float):
        try:
            return tipo(x)
        except (TypeError, ValueError):
            return None

    return {
        "rutas": [(fuente, r["route_id"], r["route_short_name"], r.get("route_long_name")) for r in rutas],
        "paradas": [(fuente, p["stop_id"], p.get("stop_code") or None, p.get("stop_name"),
                     num(p.get("stop_lat")), num(p.get("stop_lon"))) for p in paradas],
        "viajes": [(fuente, v["trip_id"], v["route_id"], v["service_id"], v.get("trip_headsign"),
                    num(v.get("direction_id"), int)) for v in viajes],
        "horarios": [(fuente, h["trip_id"], num(h.get("stop_sequence"), int), h["stop_id"],
                      h.get("arrival_time") or h.get("departure_time"),
                      hora_a_segundos(h.get("arrival_time") or h.get("departure_time"))) for h in horarios],
        "calendario": [(fuente, c["service_id"], *(c.get(d) == "1" for d in
                        ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")),
                        fecha_gtfs(c.get("start_date")), fecha_gtfs(c.get("end_date"))) for c in calendario],
        "calendario_excepciones": [(fuente, e["service_id"], fecha_gtfs(e.get("date")), num(e.get("exception_type"), int))
                                   for e in excepciones],
    }


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


# ----------------------------------------------------------------------
# Carga en PostgreSQL
# ----------------------------------------------------------------------
COLUMNAS = {
    "rutas": "fuente, ruta_id, linea, nombre",
    "paradas": "fuente, parada_id, codigo, nombre, lat, lon",
    "viajes": "fuente, viaje_id, ruta_id, servicio_id, destino, sentido",
    "horarios": "fuente, viaje_id, orden, parada_id, llegada, llegada_seg",
    "calendario": "fuente, servicio_id, lunes, martes, miercoles, jueves, viernes, sabado, domingo, desde, hasta",
    "calendario_excepciones": "fuente, servicio_id, fecha, tipo",
}


def cargar(conexion, fuente: str, filas: dict[str, list[tuple]]):
    """Sustituye TODO lo de esa fuente por lo nuevo, en una sola transacción (o todo o nada)."""
    with conexion.transaction(), conexion.cursor() as cur:
        for tabla in reversed(list(COLUMNAS)):
            cur.execute(f"DELETE FROM gtfs.{tabla} WHERE fuente = %s", (fuente,))
        for tabla, columnas in COLUMNAS.items():
            with cur.copy(f"COPY gtfs.{tabla} ({columnas}) FROM STDIN") as copia:
                for fila in filas[tabla]:
                    copia.write_row(fila)


def resumen_hoy(conexion, fuente: str, linea: str, dia: date):
    sql = """
        SELECT destino, count(DISTINCT viaje_id), min(hora_programada)::time, max(hora_programada)::time
        FROM gtfs.horario_del_dia(%s, %s, %s) WHERE orden = 1
        GROUP BY destino ORDER BY destino
    """
    return conexion.execute(sql, (fuente, linea, dia)).fetchall()


def main():
    import psycopg

    parser = argparse.ArgumentParser(description="Carga el horario GTFS de las líneas del CRTM")
    parser.add_argument("--fichero", type=Path, default=cfg.FICHERO_GTFS_CRTM)
    parser.add_argument("--lineas", nargs="+", default=list(cfg.LINEAS_CRTM))
    parser.add_argument("--fuente", default="crtm")
    parser.add_argument("--forzar", action="store_true", help="carga aunque el fichero ya se hubiera cargado")
    args = parser.parse_args()

    if not args.fichero.exists():
        raise SystemExit(f"No encuentro {args.fichero}. Descarga el GTFS de interurbanos del CRTM y déjalo ahí (mira el README).")

    huella = sha256(args.fichero)
    lineas = sorted(set(args.lineas))

    with psycopg.connect(**cfg.POSTGRES, autocommit=True) as con:
        con.execute(cfg.SQL_GTFS.read_text(encoding="utf-8"))   # crea el esquema gtfs si no existe

        ya = con.execute("SELECT cargado_en FROM gtfs.cargas WHERE fuente = %s AND sha256 = %s AND lineas = %s "
                         "ORDER BY id DESC LIMIT 1", (args.fuente, huella, ",".join(lineas))).fetchone()
        if ya and not args.forzar:
            print(f"Este fichero ya se cargó el {ya[0]:%d/%m/%Y %H:%M} para las líneas {lineas}. Usa --forzar para repetir.")
            return

        print(f"Leyendo {args.fichero.name} ({args.fichero.stat().st_size / 1e6:.1f} MB) y filtrando líneas {lineas}...")
        filas = extraer_lineas(abrir_gtfs(args.fichero), set(lineas), args.fuente)
        if not filas["rutas"]:
            raise SystemExit(f"Ninguna de las líneas {lineas} aparece en routes.txt")

        cargar(con, args.fuente, filas)
        cuenta = {t: len(f) for t, f in filas.items()}
        con.execute("INSERT INTO gtfs.cargas (fuente, fichero, sha256, lineas, filas) VALUES (%s, %s, %s, %s, %s)",
                    (args.fuente, args.fichero.name, huella, ",".join(lineas), json.dumps(cuenta)))

        print("\nCargado:")
        for tabla, n in cuenta.items():
            print(f"  gtfs.{tabla:<24} {n:>7,}".replace(",", "."))

        hoy = date.today()
        for linea in lineas:
            print(f"\nLínea {linea}, horario programado de hoy ({hoy:%d/%m/%Y}):")
            filas_hoy = resumen_hoy(con, args.fuente, linea, hoy)
            if not filas_hoy:
                print("  Hoy no tiene expediciones (¿festivo o fichero caducado?)")
            for destino, n, primera, ultima in filas_hoy:
                print(f"  Hacia {destino}: {n} expediciones, la primera sale a las {primera:%H:%M} y la última a las {ultima:%H:%M}")


if __name__ == "__main__":
    main()
