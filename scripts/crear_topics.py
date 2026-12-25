"""
crear_topics.py -> Crea en Kafka los topics que usa MadFlow (configuracion.TOPICS).

Kafka podría crearlos solo la primera vez que alguien escribe, pero con 1 partición y
la configuración por defecto. Creándolos nosotros decidimos cuántas particiones tiene
cada uno y cuánto tiempo guarda los mensajes. Si un topic ya existe, no lo toca.

Uso (con Docker levantado):
    python scripts/crear_topics.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ingesta"))

from confluent_kafka.admin import AdminClient, NewTopic  # noqa: E402

import configuracion as cfg  # noqa: E402


def main():
    admin = AdminClient({"bootstrap.servers": cfg.KAFKA_BOOTSTRAP})

    try:
        existentes = set(admin.list_topics(timeout=10).topics)
    except Exception as e:
        print(f"No se puede conectar con Kafka en {cfg.KAFKA_BOOTSTRAP}: {e}")
        print("¿Está levantado Docker?  docker compose up -d")
        sys.exit(1)

    nuevos = [
        NewTopic(
            nombre,
            num_partitions=conf["particiones"],
            replication_factor=1,   # solo hay un broker
            config={"retention.ms": str(conf["retencion_horas"] * 3600 * 1000)},
        )
        for nombre, conf in cfg.TOPICS.items()
        if nombre not in existentes
    ]

    for nombre in cfg.TOPICS:
        if nombre in existentes:
            print(f"  {nombre:<16} ya existía")

    if nuevos:
        for nombre, futuro in admin.create_topics(nuevos).items():
            try:
                futuro.result()
                print(f"  {nombre:<16} creado ({cfg.TOPICS[nombre]['particiones']} particiones)")
            except Exception as e:
                print(f"  {nombre:<16} ERROR: {e}")


if __name__ == "__main__":
    main()
