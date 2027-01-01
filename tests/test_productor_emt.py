"""Tests del productor sin EMT ni Kafka reales."""
import json

import configuracion as cfg
import productor_emt as prod
from emt_cliente import ErrorEMT

RESPUESTA_LLEGADAS = {"code": "00", "data": [{"Arrive": [
    {"line": "27", "stop": "62", "bus": 513, "destination": "PLAZA CASTILLA", "estimateArrive": 255,
     "DistanceBus": 1173, "geometry": {"type": "Point", "coordinates": [-3.69, 40.40]}},
    {"line": "5", "stop": "62", "bus": "4849", "destination": "CHAMARTIN", "estimateArrive": "x", "DistanceBus": None},
]}]}

RESPUESTA_BICIMAD = {"code": "00", "data": [
    {"id": 1409, "name": "5 - Fuencarral", "dock_bikes": 8, "free_bases": 17, "total_bases": 27, "light": 2,
     "activate": 1, "geometry": {"coordinates": [-3.70, 40.42]}},
    {"name": "sin id"},
]}


def test_mensajes_llegadas_un_mensaje_por_bus_con_clave_parada():
    msgs = prod.mensajes_llegadas(RESPUESTA_LLEGADAS, 62, "2026-12-26T10:00:00+00:00")
    assert [k for k, _ in msgs] == ["62", "62"]
    primero, segundo = msgs[0][1], msgs[1][1]
    assert primero["linea"] == "27" and primero["segundos_llegada"] == 255 and primero["lat"] == 40.40
    assert segundo["bus"] == 4849                # texto -> número
    assert segundo["segundos_llegada"] is None   # valor raro -> None (la fase 2 lo tratará)
    assert segundo["lon"] is None


def test_mensajes_llegadas_respuesta_vacia():
    assert prod.mensajes_llegadas({"code": "00", "data": []}, 62, "t") == []
    assert prod.mensajes_llegadas({"code": "00"}, 62, "t") == []


def test_mensajes_bicimad_salta_estaciones_sin_id():
    msgs = prod.mensajes_bicimad(RESPUESTA_BICIMAD, "t")
    assert len(msgs) == 1
    clave, m = msgs[0]
    assert clave == "1409" and m["bicis"] == 8 and m["activa"] is True and m["nivel_ocupacion"] == 2


def test_intervalo_seguro():
    assert prod.intervalo_seguro(13, 20000, 60) == 63    # 86400*13/18000 = 62.4
    assert prod.intervalo_seguro(5, 20000, 60) == 60     # sobra cupo: se respeta lo pedido
    assert prod.intervalo_seguro(13, 0, 60) == 60        # límite desconocido


def test_paradas_a_vigilar_quita_repetidas(tmp_path, monkeypatch):
    f = tmp_path / "paradas.json"
    f.write_text(json.dumps({"paradas": [{"parada": 62}, {"parada": 57}, {"parada": 62}]}), encoding="utf-8")
    monkeypatch.setattr(cfg, "FICHERO_PARADAS", f)
    assert prod.paradas_a_vigilar() == [57, 62]


class ProductorFalso:
    def __init__(self):
        self.enviados = []

    def produce(self, topic, key, value, on_delivery):
        self.enviados.append((topic, key, json.loads(value)))
        on_delivery(None, None)

    def poll(self, t):
        pass

    def flush(self, t):
        pass


class ClienteFalso:
    def llegadas(self, parada, completo=True):
        assert completo is False          # el productor usa la versión ligera
        if parada == 999:
            raise ErrorEMT("parada caída")
        return RESPUESTA_LLEGADAS

    def estaciones_bicimad(self):
        return RESPUESTA_BICIMAD


def test_ciclo_sigue_aunque_falle_una_parada():
    productor, envios = ProductorFalso(), prod.Envios()
    r = prod.ciclo(ClienteFalso(), productor, envios, [62, 999, 57])
    assert r == {"buses": 4, "estaciones": 1, "fallos": 1}
    topics = [t for t, _, _ in productor.enviados]
    assert topics.count("emt.llegadas") == 4 and topics.count("emt.bicimad") == 1
    assert envios.ok == 5
    # todos los mensajes de un ciclo llevan la misma hora de consulta
    assert len({m["consultado_en"] for _, _, m in productor.enviados}) == 1
