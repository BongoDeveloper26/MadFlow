"""
consumidor_postgres.py -> Fase 1.3: lee de Kafka y guarda en PostgreSQL.

Cómo trabaja (en bucle):
  1. Pide a Kafka un lote de hasta TAMANO_LOTE mensajes de emt.llegadas y emt.bicimad.
  2. Convierte cada mensaje en una fila y las inserta en raw.llegadas_emt / raw.bicimad_estado.
  3. Confirma la transacción en PostgreSQL.
  4. SOLO ENTONCES le dice a Kafka "ya he procesado hasta aquí" (commit del offset).

¿Por qué en ese orden? Si el programa se cae entre el paso 3 y el 4, al volver Kafka le
dará otra vez los mismos mensajes. No pasa nada: la tabla tiene UNIQUE (kafka_particion,
kafka_offset) y el INSERT usa ON CONFLICT DO NOTHING, así que no se duplican.
Resultado: no se pierde ningún mensaje y ninguno se guarda dos veces.

Uso:
    python ingesta/consumidor_postgres.py                  # sin parar (Ctrl+C para parar)
    python ingesta/consumidor_postgres.py --hasta-vaciar   # procesa lo pendiente y termina
"""
import argparse
import json
import logging
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import configuracion as cfg  # noqa: E402

log = logging.getLogger("consumidor_postgres")

# ----------------------------------------------------------------------
# De mensaje de Kafka a fila de la tabla (funciones puras: fáciles de testear)
# ----------------------------------------------------------------------
COLUMNAS = {
    "emt.llegadas": ("raw.llegadas_emt", [
        "consultado_en", "parada", "linea", "bus", "destino", "segundos_llegada", "distancia_m", "lon", "lat",
    ]),
    "emt.bicimad": ("raw.bicimad_estado", [
        "consultado_en", "estacion", "nombre", "bicis", "anclajes_libres", "anclajes_total",
        "nivel_ocupacion", "activa", "lon", "lat",
    ]),
    "crtm.llegadas": ("raw.llegadas_crtm", [
        "consultado_en", "parada", "parada_nombre", "linea", "sentido", "destino",
        "expedicion", "vehiculo", "hora_anunciada", "con_segundos",
    ]),
}


def a_fila(topic: str, valor: bytes, particion: int, offset: int) -> tuple:
    """Mensaje -> tupla con los valores en el orden de COLUMNAS, más partición y offset."""
    datos = json.loads(valor)
    _, columnas = COLUMNAS[topic]
    return tuple(datos.get(c) for c in columnas) + (particion, offset)


def sql_insert(topic: str) -> str:
    tabla, columnas = COLUMNAS[topic]
    todas = columnas + ["kafka_particion", "kafka_offset"]
    huecos = ", ".join(["%s"] * len(todas))
    return (f"INSERT INTO {tabla} ({', '.join(todas)}) VALUES ({huecos}) "
            f"ON CONFLICT (kafka_particion, kafka_offset) DO NOTHING")


def agrupar(mensajes) -> tuple[dict, int]:
    """
    Reparte un lote de mensajes por topic y los convierte en filas.
    Los mensajes que no se pueden leer se cuentan y se saltan (en la fase 2 irán a una cola de errores).
    """
    filas = {t: [] for t in COLUMNAS}
    malos = 0
    for m in mensajes:
        if m.error():
            log.warning("Error de Kafka: %s", m.error())
            continue
        if m.topic() not in COLUMNAS:
            continue
        try:
            filas[m.topic()].append(a_fila(m.topic(), m.value(), m.partition(), m.offset()))
        except (ValueError, TypeError) as e:
            malos += 1
            log.warning("Mensaje ilegible en %s [%s:%s]: %s", m.topic(), m.partition(), m.offset(), e)
    return filas, malos


def guardar(conexion, filas: dict) -> dict:
    """Inserta todas las filas del lote en una sola transacción. Devuelve cuántas eran nuevas."""
    nuevas = {}
    with conexion.transaction():
        with conexion.cursor() as cur:
            for topic, lista in filas.items():
                if not lista:
                    continue
                cur.executemany(sql_insert(topic), lista)
                nuevas[topic] = cur.rowcount   # las repetidas (ON CONFLICT) no cuentan
    return nuevas


# ----------------------------------------------------------------------
# Bucle principal
# ----------------------------------------------------------------------
def crear_consumidor():
    from confluent_kafka import Consumer

    consumidor = Consumer({
        "bootstrap.servers": cfg.KAFKA_BOOTSTRAP,
        "group.id": cfg.GRUPO_CONSUMIDOR,
        "auto.offset.reset": "earliest",   # la primera vez, empieza por el mensaje más antiguo
        "enable.auto.commit": False,       # el offset lo confirmamos nosotros, después de guardar
    })
    consumidor.subscribe(list(COLUMNAS))
    return consumidor


def conectar_postgres():
    import psycopg

    return psycopg.connect(**cfg.POSTGRES, autocommit=True)


def configurar_logs():
    cfg.CARPETA_LOGS.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(), logging.FileHandler(cfg.CARPETA_LOGS / "consumidor_postgres.log", encoding="utf-8")],
    )


def main():
    parser = argparse.ArgumentParser(description="Consumidor de MadFlow: Kafka -> PostgreSQL")
    parser.add_argument("--hasta-vaciar", action="store_true", help="termina cuando no quedan mensajes pendientes")
    args = parser.parse_args()

    configurar_logs()
    try:
        conexion = conectar_postgres()
    except Exception as e:
        log.error("No se puede conectar con PostgreSQL (%s:%s): %s", cfg.POSTGRES["host"], cfg.POSTGRES["port"], e)
        sys.exit(1)
    consumidor = crear_consumidor()
    log.info("Escuchando %s como grupo '%s'", list(COLUMNAS), cfg.GRUPO_CONSUMIDOR)

    parar = {"ya": False}
    signal.signal(signal.SIGINT, lambda *_: parar.update(ya=True))

    total = {t: 0 for t in COLUMNAS}
    leidos = malos_total = 0
    ultimo_informe = time.monotonic()
    vacios_seguidos = 0

    try:
        while not parar["ya"]:
            lote = consumidor.consume(num_messages=cfg.TAMANO_LOTE, timeout=1.0)
            if not lote:
                vacios_seguidos += 1
                if args.hasta_vaciar and vacios_seguidos >= 5:   # 5 s sin mensajes
                    break
                continue
            vacios_seguidos = 0

            filas, malos = agrupar(lote)
            nuevas = guardar(conexion, filas)
            consumidor.commit(asynchronous=False)   # ahora sí: Kafka apunta que vamos por aquí

            leidos += len(lote)
            malos_total += malos
            for t, n in nuevas.items():
                total[t] += n

            if time.monotonic() - ultimo_informe >= 60 or args.hasta_vaciar:
                log.info("Leídos %d | guardados: %d llegadas EMT, %d estaciones, %d llegadas CRTM | ilegibles %d",
                         leidos, total["emt.llegadas"], total["emt.bicimad"], total["crtm.llegadas"], malos_total)
                ultimo_informe = time.monotonic()
    finally:
        consumidor.close()
        conexion.close()
        log.info("Consumidor parado. Total guardado: %d llegadas EMT, %d estaciones, %d llegadas CRTM",
                 total["emt.llegadas"], total["emt.bicimad"], total["crtm.llegadas"])


if __name__ == "__main__":
    main()
