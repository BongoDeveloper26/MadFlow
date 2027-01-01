"""Tests del productor del CRTM con una respuesta real recortada (parada de Collado Villalba)."""
import productor_crtm as pc

RESPUESTA = {"stopTimes": {
    "actualDate": "2027-01-01T18:45:37+01:00",
    "stop": {"codStop": "8_15817", "name": "CTRA.VIAL SUR-COLEGIOS"},
    "times": {"Time": [
        {"line": {"codLine": "9__6__047_", "shortDescription": "6"}, "direction": 1,
         "destinationStop": {"name": "REAL-EST.VILLALBA"}, "time": "2027-01-01T19:19:17+01:00", "codVehicle": "", "codIssue": "x"},
        {"line": {"codLine": "8__687___", "shortDescription": "687"}, "direction": 2,
         "destination": "COLLADO VILLALBA-MADRID", "destinationStop": {"name": "INTERCAMBIADOR DE MONCLOA"},
         "time": "2027-01-01T19:26:34+01:00", "codVehicle": "", "codIssue": "11160472"},
        {"line": {"codLine": "8__687___", "shortDescription": "687"}, "direction": 2,
         "destinationStop": {"name": "INTERCAMBIADOR DE MONCLOA"}, "time": "2027-01-01T20:10:00+01:00", "codIssue": "11160421"},
    ]},
}}


def test_solo_se_queda_con_la_687():
    msgs = pc.mensajes_crtm(RESPUESTA, "8_15817", "t", {"687"})
    assert [m["expedicion"] for _, m in msgs] == ["11160472", "11160421"]
    clave, m = msgs[0]
    assert clave == "8_15817" and m["parada_nombre"] == "CTRA.VIAL SUR-COLEGIOS"
    assert m["destino"] == "INTERCAMBIADOR DE MONCLOA" and m["sentido"] == 2
    assert m["vehiculo"] is None          # "" -> None


def test_con_segundos():
    assert pc.tiene_segundos("2027-01-01T19:26:34+01:00") is True
    assert pc.tiene_segundos("2027-01-01T20:10:00+01:00") is False
    assert pc.tiene_segundos(None) is None


def test_un_solo_autobus_viene_como_objeto_no_como_lista():
    r = {"stopTimes": {"stop": {"name": "X"}, "times": {"Time": RESPUESTA["stopTimes"]["times"]["Time"][1]}}}
    assert len(pc.mensajes_crtm(r, "8_1", "t", {"687"})) == 1


def test_respuestas_vacias():
    assert pc.mensajes_crtm({}, "8_1", "t", {"687"}) == []
    assert pc.mensajes_crtm({"stopTimes": {"times": None}}, "8_1", "t", {"687"}) == []


def test_consumidor_sabe_guardar_crtm():
    import json

    import consumidor_postgres as cons
    _, m = pc.mensajes_crtm(RESPUESTA, "8_15817", "2027-01-01T17:45:37+00:00", {"687"})[0]
    fila = cons.a_fila("crtm.llegadas", json.dumps(m).encode(), 0, 5)
    assert fila[-2:] == (0, 5) and fila[3] == "687" and fila[9] is True
