"""Tests del consumidor sin Kafka ni PostgreSQL reales."""
import json

import consumidor_postgres as cons


class MensajeFalso:
    def __init__(self, topic, valor, particion=0, offset=0, error=None):
        self._t, self._v, self._p, self._o, self._e = topic, valor, particion, offset, error

    def topic(self): return self._t
    def value(self): return self._v
    def partition(self): return self._p
    def offset(self): return self._o
    def error(self): return self._e


LLEGADA = {"fuente": "emt", "consultado_en": "2027-01-01T17:17:41+00:00", "parada": 60, "linea": "27", "bus": 513,
           "destino": "PLAZA CASTILLA", "segundos_llegada": 255, "distancia_m": 1173, "lon": -3.69, "lat": 40.43}
ESTACION = {"fuente": "bicimad", "consultado_en": "2027-01-01T17:17:41+00:00", "estacion": 1409, "nombre": "Fuencarral",
            "bicis": 8, "anclajes_libres": 17, "anclajes_total": 27, "nivel_ocupacion": 2, "activa": True, "lon": -3.7, "lat": 40.42}


def json_bytes(d):
    return json.dumps(d).encode()


def test_a_fila_respeta_el_orden_de_columnas_y_anade_particion_y_offset():
    fila = cons.a_fila("emt.llegadas", json_bytes(LLEGADA), 2, 4821)
    assert fila == ("2027-01-01T17:17:41+00:00", 60, "27", 513, "PLAZA CASTILLA", 255, 1173, -3.69, 40.43, 2, 4821)


def test_a_fila_campo_que_falta_queda_a_none():
    fila = cons.a_fila("emt.llegadas", json_bytes({"parada": 60, "linea": "27"}), 0, 1)
    assert fila[0] is None and fila[1] == 60


def test_sql_insert_es_idempotente():
    sql = cons.sql_insert("emt.bicimad")
    assert sql.startswith("INSERT INTO raw.bicimad_estado (consultado_en, estacion,")
    assert "ON CONFLICT (kafka_particion, kafka_offset) DO NOTHING" in sql
    assert sql.count("%s") == len(cons.COLUMNAS["emt.bicimad"][1]) + 2


def test_agrupar_reparte_por_topic_y_salta_los_ilegibles():
    lote = [
        MensajeFalso("emt.llegadas", json_bytes(LLEGADA), 0, 1),
        MensajeFalso("emt.bicimad", json_bytes(ESTACION), 0, 7),
        MensajeFalso("emt.llegadas", b"esto no es json", 1, 2),
        MensajeFalso("emt.llegadas", None, 1, 3, error="fallo de red"),
        MensajeFalso("otro.topic", json_bytes({}), 0, 0),
    ]
    filas, malos = cons.agrupar(lote)
    assert len(filas["emt.llegadas"]) == 1 and len(filas["emt.bicimad"]) == 1
    assert malos == 1
