"""
productor_crtm.py -> Fase 1b.2: tiempo real de la línea 687 (CRTM) -> Kafka.

De dónde salen los datos: la web del Consorcio (crtm.es) enseña los próximos autobuses
de cada parada con un "widget" que pide los datos a esta dirección:

    https://www.crtm.es/widgets/api/GetStopsTimes.php?codStop=8_15797&type=1&orderBy=2&stopTimesByIti=3

No es una API pública documentada (la descubrimos mirando las peticiones de la web), así
que la usamos con cuidado: pocas paradas, cada 2 minutos y con un User-Agent que dice
quiénes somos. Si un día cambia, el horario programado (GTFS) sigue en la base de datos.

En cada ciclo:
  1. Para cada parada del 687 (se sacan del GTFS ya cargado en PostgreSQL) pide los
     próximos autobuses.
  2. Se queda solo con los de las líneas de configuracion.LINEAS_CRTM.
  3. Manda un mensaje por autobús al topic crtm.llegadas (clave = parada).

Uso:
    python ingesta/productor_crtm.py --una-vez
    python ingesta/productor_crtm.py
"""
import argparse
import logging
import signal
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

import configuracion as cfg  # noqa: E402
from productor_emt import Envios, ahora_utc, crear_productor, enviar  # noqa: E402

log = logging.getLogger("productor_crtm")


class ErrorCRTM(RuntimeError):
    pass


# ----------------------------------------------------------------------
# Cliente de la API del CRTM
# ----------------------------------------------------------------------
class ClienteCRTM:
    def __init__(self, sesion=None):
        self.sesion = sesion or requests.Session()
        self.sesion.headers.update({"User-Agent": cfg.CRTM_USER_AGENT})
        self.peticiones = 0

    def tiempos_parada(self, parada: str) -> dict:
        url = f"{cfg.CRTM_API_URL}/GetStopsTimes.php"
        params = {"codStop": parada, "type": 1, "orderBy": 2, "stopTimesByIti": 3}
        espera = cfg.ESPERA_REINTENTO
        for intento in range(1, cfg.REINTENTOS + 1):
            try:
                r = self.sesion.get(url, params=params, timeout=cfg.TIEMPO_MAXIMO)
                self.peticiones += 1
                if r.status_code >= 500 and intento < cfg.REINTENTOS:
                    time.sleep(espera)
                    espera *= 2
                    continue
                r.raise_for_status()
                return r.json()
            except (requests.RequestException, ValueError) as e:
                if intento == cfg.REINTENTOS:
                    raise ErrorCRTM(f"Parada {parada}: {e}") from e
                time.sleep(espera)
                espera *= 2
        raise ErrorCRTM(f"Parada {parada}: sin respuesta")


# ----------------------------------------------------------------------
# Respuesta -> mensajes (funciones puras)
# ----------------------------------------------------------------------
def como_lista(x) -> list:
    """La API devuelve un objeto suelto cuando solo hay un autobús y una lista cuando hay varios."""
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def tiene_segundos(hora: str | None) -> bool | None:
    """
    '2027-01-01T19:26:34+01:00' -> True   |   '2027-01-01T19:25:00+01:00' -> False
    Hipótesis (a comprobar en la fase 2): las horas con segundos son estimaciones en tiempo
    real y las que acaban en :00 son la hora programada (p. ej. en las cabeceras).
    """
    if not hora or len(hora) < 19:
        return None
    return hora[17:19] != "00"


def mensajes_crtm(respuesta: dict, parada: str, consultado_en: str, lineas: set[str]) -> list[tuple[str, dict]]:
    st = (respuesta or {}).get("stopTimes") or {}
    nombre = (st.get("stop") or {}).get("name")
    mensajes = []
    for t in como_lista((st.get("times") or {}).get("Time")):
        linea = str((t.get("line") or {}).get("shortDescription", ""))
        if linea not in lineas:
            continue
        mensajes.append((parada, {
            "fuente": "crtm",
            "consultado_en": consultado_en,
            "parada": parada,
            "parada_nombre": nombre,
            "linea": linea,
            "sentido": t.get("direction"),
            "destino": (t.get("destinationStop") or {}).get("name") or t.get("destination"),
            "expedicion": t.get("codIssue") or None,
            "vehiculo": t.get("codVehicle") or None,
            "hora_anunciada": t.get("time"),
            "con_segundos": tiene_segundos(t.get("time")),
        }))
    return mensajes


def paradas_desde_gtfs(lineas) -> list[str]:
    """Paradas de las líneas, sacadas del GTFS cargado: 'par_8_15797' -> '8_15797'."""
    import psycopg

    sql = """
        SELECT DISTINCT h.parada_id
        FROM gtfs.rutas r
        JOIN gtfs.viajes v   ON v.fuente = r.fuente AND v.ruta_id = r.ruta_id
        JOIN gtfs.horarios h ON h.fuente = v.fuente AND h.viaje_id = v.viaje_id
        WHERE r.fuente = 'crtm' AND r.linea = ANY(%s)
    """
    with psycopg.connect(**cfg.POSTGRES) as con:
        ids = [fila[0] for fila in con.execute(sql, (list(lineas),)).fetchall()]
    if not ids:
        raise SystemExit("No hay paradas del 687 en gtfs.*: ejecuta antes python ingesta/cargar_gtfs.py")
    return sorted(i.removeprefix("par_") for i in ids)


# ----------------------------------------------------------------------
# Bucle principal
# ----------------------------------------------------------------------
def ciclo(cliente, productor, envios, paradas, lineas) -> dict:
    consultado_en = ahora_utc()
    r = {"buses": 0, "tiempo_real": 0, "fallos": 0}
    for parada in paradas:
        try:
            mensajes = mensajes_crtm(cliente.tiempos_parada(parada), parada, consultado_en, lineas)
        except ErrorCRTM as e:
            r["fallos"] += 1
            log.warning("%s", e)
            continue
        enviar(productor, envios, "crtm.llegadas", mensajes)
        r["buses"] += len(mensajes)
        r["tiempo_real"] += sum(1 for _, m in mensajes if m["con_segundos"])
    productor.flush(10)
    return r


def main():
    parser = argparse.ArgumentParser(description="Productor de MadFlow: CRTM (687) -> Kafka")
    parser.add_argument("--una-vez", action="store_true")
    args = parser.parse_args()

    cfg.CARPETA_LOGS.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%Y-%m-%d %H:%M:%S",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(cfg.CARPETA_LOGS / "productor_crtm.log", encoding="utf-8")])

    lineas = set(cfg.LINEAS_CRTM)
    paradas = paradas_desde_gtfs(lineas)
    intervalo = cfg.CRTM_INTERVALO_SEGUNDOS
    log.info("Líneas %s | %d paradas %s | ciclo cada %d s (~%d peticiones al día)",
             sorted(lineas), len(paradas), paradas, intervalo, len(paradas) * 86400 // intervalo)

    cliente, productor, envios = ClienteCRTM(), crear_productor(), Envios()
    parar = {"ya": False}
    signal.signal(signal.SIGINT, lambda *_: parar.update(ya=True))

    n = 0
    while not parar["ya"]:
        inicio = time.monotonic()
        n += 1
        r = ciclo(cliente, productor, envios, paradas, lineas)
        log.info("Ciclo %d: %d autobuses anunciados (%d con segundos), %d fallos | Kafka: %d OK, %d errores",
                 n, r["buses"], r["tiempo_real"], r["fallos"], envios.ok, envios.errores)
        if args.una_vez:
            break
        while not parar["ya"] and time.monotonic() - inicio < intervalo:
            time.sleep(1)

    productor.flush(10)
    log.info("Productor CRTM parado. Mensajes confirmados por Kafka: %d", envios.ok)


if __name__ == "__main__":
    main()
