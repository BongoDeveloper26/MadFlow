"""
productor_emt.py -> Fase 1.2: pregunta a la EMT cada minuto y manda los datos a Kafka.

En cada ciclo:
  1. Para cada parada de paradas_seleccionadas.json pide las llegadas (versión ligera).
  2. Convierte cada bus en un mensaje JSON y lo manda al topic emt.llegadas.
     La CLAVE del mensaje es el número de parada: Kafka manda todos los mensajes con la
     misma clave a la misma partición, así que los de una parada llegan siempre en orden.
  3. Pide el estado de BiciMAD y manda un mensaje por estación al topic emt.bicimad.
  4. Espera hasta el siguiente ciclo.

Si una parada falla, se apunta y se sigue con las demás: un error puntual no para el productor.
Se para con Ctrl+C (antes de salir manda a Kafka lo que tenga pendiente).

Uso:
    python ingesta/productor_emt.py               # sin parar, cada MADFLOW_INTERVALO segundos
    python ingesta/productor_emt.py --una-vez     # un solo ciclo (para probar)
"""
import argparse
import json
import logging
import math
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import configuracion as cfg  # noqa: E402
from emt_cliente import ClienteEMT, ErrorEMT  # noqa: E402

log = logging.getLogger("productor_emt")


# ----------------------------------------------------------------------
# Transformar respuestas de la EMT en mensajes (funciones puras: fáciles de testear)
# ----------------------------------------------------------------------
def _entero(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def mensajes_llegadas(respuesta: dict, parada: int, consultado_en: str) -> list[tuple[str, dict]]:
    """Una respuesta de llegadas -> lista de (clave, mensaje), un mensaje por bus."""
    mensajes = []
    for bloque in respuesta.get("data") or []:
        for bus in bloque.get("Arrive") or []:
            coords = (bus.get("geometry") or {}).get("coordinates") or [None, None]
            mensajes.append((str(parada), {
                "fuente": "emt",
                "consultado_en": consultado_en,
                "parada": parada,
                "linea": str(bus.get("line", "")),
                "bus": _entero(bus.get("bus")),
                "destino": bus.get("destination"),
                "segundos_llegada": _entero(bus.get("estimateArrive")),
                "distancia_m": _entero(bus.get("DistanceBus")),
                "lon": coords[0],
                "lat": coords[1],
            }))
    return mensajes


def mensajes_bicimad(respuesta: dict, consultado_en: str) -> list[tuple[str, dict]]:
    """Una respuesta de BiciMAD -> lista de (clave, mensaje), un mensaje por estación."""
    mensajes = []
    for est in respuesta.get("data") or []:
        id_est = _entero(est.get("id"))
        if id_est is None:
            continue
        coords = (est.get("geometry") or {}).get("coordinates") or [None, None]
        mensajes.append((str(id_est), {
            "fuente": "bicimad",
            "consultado_en": consultado_en,
            "estacion": id_est,
            "nombre": est.get("name"),
            "bicis": _entero(est.get("dock_bikes")),
            "anclajes_libres": _entero(est.get("free_bases")),
            "anclajes_total": _entero(est.get("total_bases")),
            "nivel_ocupacion": _entero(est.get("light")),
            "activa": est.get("activate") == 1,
            "lon": coords[0],
            "lat": coords[1],
        }))
    return mensajes


def paradas_a_vigilar() -> list[int]:
    """Paradas distintas de paradas_seleccionadas.json (una parada puede estar en varias líneas)."""
    if not cfg.FICHERO_PARADAS.exists():
        raise SystemExit("Falta ingesta/paradas_seleccionadas.json: ejecuta antes python ingesta/descubrir_paradas.py")
    datos = json.loads(cfg.FICHERO_PARADAS.read_text(encoding="utf-8"))
    return sorted({p["parada"] for p in datos["paradas"]})


def intervalo_seguro(peticiones_por_ciclo: int, limite_diario: int, deseado: int) -> int:
    """
    El intervalo mínimo para no pasarse del MARGEN_CUPO del límite diario.
    Ej.: 13 peticiones por ciclo con límite 20.000 -> 86.400 x 13 / 18.000 = 62,4 -> 63 s.
    """
    if not limite_diario:
        return deseado
    minimo = math.ceil(86400 * peticiones_por_ciclo / (limite_diario * cfg.MARGEN_CUPO))
    return max(deseado, minimo)


def ahora_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ----------------------------------------------------------------------
# Kafka
# ----------------------------------------------------------------------
class Envios:
    """Lleva la cuenta de lo que Kafka confirma (o rechaza)."""

    def __init__(self):
        self.ok = 0
        self.errores = 0

    def confirmacion(self, error, mensaje):
        # Kafka llama a esta función cuando el mensaje se ha guardado (o ha fallado)
        if error is not None:
            self.errores += 1
            log.error("Kafka no ha guardado un mensaje de %s: %s", mensaje.topic(), error)
        else:
            self.ok += 1


def crear_productor():
    from confluent_kafka import Producer

    return Producer({
        "bootstrap.servers": cfg.KAFKA_BOOTSTRAP,
        "client.id": "madflow-productor-emt",
        "acks": "all",                 # Kafka confirma cuando el mensaje está guardado de verdad
        "enable.idempotence": True,    # si reintenta un envío, no se duplica
        "linger.ms": 100,              # espera 100 ms para mandar mensajes en grupo
        "compression.type": "zstd",
    })


def enviar(productor, envios: Envios, topic: str, mensajes: list[tuple[str, dict]]):
    for clave, valor in mensajes:
        productor.produce(topic, key=clave, value=json.dumps(valor, ensure_ascii=False).encode("utf-8"),
                          on_delivery=envios.confirmacion)
        productor.poll(0)   # atiende las confirmaciones que vayan llegando


# ----------------------------------------------------------------------
# Bucle principal
# ----------------------------------------------------------------------
def ciclo(cliente, productor, envios, paradas, con_bicimad=True) -> dict:
    consultado_en = ahora_utc()
    resumen = {"buses": 0, "estaciones": 0, "fallos": 0}

    for parada in paradas:
        try:
            respuesta = cliente.llegadas(parada, completo=False)
        except ErrorEMT as e:
            resumen["fallos"] += 1
            log.warning("Parada %s: %s", parada, e)
            continue
        mensajes = mensajes_llegadas(respuesta, parada, consultado_en)
        enviar(productor, envios, "emt.llegadas", mensajes)
        resumen["buses"] += len(mensajes)

    if con_bicimad:
        try:
            mensajes = mensajes_bicimad(cliente.estaciones_bicimad(), consultado_en)
            enviar(productor, envios, "emt.bicimad", mensajes)
            resumen["estaciones"] = len(mensajes)
        except ErrorEMT as e:
            resumen["fallos"] += 1
            log.warning("BiciMAD: %s", e)

    productor.flush(10)   # espera a que Kafka confirme todo lo de este ciclo
    return resumen


def configurar_logs():
    cfg.CARPETA_LOGS.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(), logging.FileHandler(cfg.CARPETA_LOGS / "productor_emt.log", encoding="utf-8")],
    )


def main():
    parser = argparse.ArgumentParser(description="Productor de MadFlow: EMT -> Kafka")
    parser.add_argument("--una-vez", action="store_true", help="hace un solo ciclo y termina")
    parser.add_argument("--sin-bicimad", action="store_true")
    args = parser.parse_args()

    configurar_logs()
    paradas = paradas_a_vigilar()
    cliente = ClienteEMT()
    cliente.login()

    peticiones = len(paradas) + (0 if args.sin_bicimad else 1)
    limite = int(cliente.contador_api.get("dailyUse") or 0)
    intervalo = intervalo_seguro(peticiones, limite, cfg.INTERVALO_SEGUNDOS)
    log.info("Vigilando %d paradas %s | %d peticiones por ciclo | límite diario %s | ciclo cada %d s",
             len(paradas), paradas, peticiones, limite or "?", intervalo)
    if intervalo > cfg.INTERVALO_SEGUNDOS:
        log.warning("Con %d s nos pasaríamos del %d %% del límite: subo el intervalo a %d s",
                    cfg.INTERVALO_SEGUNDOS, int(cfg.MARGEN_CUPO * 100), intervalo)

    productor = crear_productor()
    envios = Envios()

    parar = {"ya": False}
    signal.signal(signal.SIGINT, lambda *_: parar.update(ya=True))

    n = 0
    while not parar["ya"]:
        inicio = time.monotonic()
        n += 1
        r = ciclo(cliente, productor, envios, paradas, con_bicimad=not args.sin_bicimad)
        log.info("Ciclo %d: %d buses, %d estaciones, %d fallos | Kafka: %d OK, %d errores | %d peticiones hoy (este proceso)",
                 n, r["buses"], r["estaciones"], r["fallos"], envios.ok, envios.errores, cliente.peticiones)
        if args.una_vez:
            break
        # Esperar hasta el siguiente ciclo, comprobando cada segundo si se ha pulsado Ctrl+C
        while not parar["ya"] and time.monotonic() - inicio < intervalo:
            time.sleep(1)

    productor.flush(10)
    log.info("Productor parado. Mensajes confirmados por Kafka: %d", envios.ok)


if __name__ == "__main__":
    main()
