"""
Tests del cliente de la EMT sin llamar a la API de verdad: una sesión falsa
devuelve las respuestas que le preparamos y apunta las peticiones que recibe.
"""
import time

import pytest
import requests

import configuracion as cfg
from emt_cliente import ClienteEMT, ErrorEMT
from explorar_api import describir, huella


class RespuestaFalsa:
    def __init__(self, status=200, json_data=None, texto=""):
        self.status_code = status
        self._json = json_data
        self.text = texto or str(json_data)

    def json(self):
        if self._json is None:
            raise ValueError("no es JSON")
        return self._json


class SesionFalsa:
    """Devuelve las respuestas en orden. Si el elemento es una excepción, la lanza."""

    def __init__(self, respuestas):
        self.respuestas = list(respuestas)
        self.llamadas = []

    def request(self, metodo, url, headers=None, json=None, timeout=None):
        self.llamadas.append({"metodo": metodo, "url": url, "headers": headers, "json": json})
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def login_ok(token="tok-1", segundos=86400):
    return RespuestaFalsa(200, {
        "code": "01",
        "description": "Token created",
        "data": [{"accessToken": token, "tokenSecExpiration": segundos,
                  "apiCounter": {"current": 5, "dailyUse": 150000}}],
    })


def datos_ok(data=None):
    return RespuestaFalsa(200, {"code": "00", "description": "OK", "data": data or [{"a": 1}]})


@pytest.fixture(autouse=True)
def sin_esperas(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)


def cliente_con(respuestas):
    sesion = SesionFalsa(respuestas)
    return ClienteEMT(client_id="id", passkey="clave", email="", password="", sesion=sesion), sesion


def test_login_usa_clientid_y_passkey_y_guarda_token():
    cliente, sesion = cliente_con([login_ok()])
    assert cliente.login() == "tok-1"
    assert sesion.llamadas[0]["headers"] == {"X-ClientId": "id", "passKey": "clave"}
    assert cliente.contador_api["dailyUse"] == 150000


def test_sin_credenciales_da_error_claro():
    cliente = ClienteEMT(client_id="", passkey="", email="", password="", sesion=SesionFalsa([]))
    with pytest.raises(ErrorEMT, match="Faltan credenciales"):
        cliente.login()


def test_reutiliza_el_token_mientras_no_caduca():
    cliente, sesion = cliente_con([login_ok(), datos_ok(), datos_ok()])
    cliente.estaciones_bicimad()
    cliente.estaciones_bicimad()
    urls = [ll["url"] for ll in sesion.llamadas]
    assert sum("login" in u for u in urls) == 1
    assert sesion.llamadas[1]["headers"]["accessToken"] == "tok-1"


def test_renueva_el_token_si_esta_a_punto_de_caducar():
    cliente, sesion = cliente_con([login_ok("viejo", segundos=cfg.MARGEN_TOKEN - 1), login_ok("nuevo"), datos_ok()])
    cliente.login()
    cliente.estaciones_bicimad()
    assert sesion.llamadas[-1]["headers"]["accessToken"] == "nuevo"


def test_token_rechazado_hace_login_y_repite_una_vez():
    rechazo = RespuestaFalsa(401, {"code": "80", "description": "Token not valid"})
    cliente, sesion = cliente_con([login_ok("a"), rechazo, login_ok("b"), datos_ok()])
    assert cliente.estaciones_bicimad()["code"] == "00"
    assert sesion.llamadas[-1]["headers"]["accessToken"] == "b"


def test_reintenta_si_la_api_falla_un_momento():
    cliente, sesion = cliente_con([login_ok(), RespuestaFalsa(503, texto="caida"), requests.ConnectionError("x"), datos_ok()])
    assert cliente.estaciones_bicimad()["code"] == "00"
    assert cliente.peticiones == 3   # login + 503 + OK (la que no conectó no cuenta)


def test_codigo_de_error_de_la_emt_lanza_excepcion():
    cliente, _ = cliente_con([login_ok(), RespuestaFalsa(200, {"code": "90", "description": "Stop not found"})])
    with pytest.raises(ErrorEMT, match="code=90"):
        cliente.detalle_parada(999999)


def test_llegadas_construye_la_url_y_el_cuerpo():
    cliente, sesion = cliente_con([login_ok(), datos_ok(), datos_ok()])
    cliente.llegadas(72)
    cliente.llegadas(72, linea="27")
    assert sesion.llamadas[1]["url"].endswith("/stops/72/arrives/")
    assert sesion.llamadas[2]["url"].endswith("/stops/72/arrives/27/")
    assert sesion.llamadas[1]["metodo"] == "POST"
    assert sesion.llamadas[1]["json"]["Text_EstimationsRequired_YN"] == "Y"


def test_describir_recorre_listas_y_diccionarios():
    filas = describir({"code": "00", "data": [{"bus": 4521, "geo": {"lat": 40.4}}]})
    rutas = [f[0] for f in filas]
    assert rutas == ["code", "data[]", "data[].bus", "data[].geo.lat"]


def test_huella_ignora_la_marca_de_tiempo():
    a = {"code": "00", "datetime": "10:00", "data": [1]}
    b = {"code": "00", "datetime": "10:01", "data": [1]}
    c = {"code": "00", "datetime": "10:01", "data": [2]}
    assert huella(a) == huella(b) != huella(c)


def test_paradas_linea_construye_la_url():
    cliente, sesion = cliente_con([login_ok(), datos_ok()])
    cliente.paradas_linea("27", 2)
    assert sesion.llamadas[1]["url"].endswith("/lines/27/stops/2/")
    assert sesion.llamadas[1]["metodo"] == "GET"


def test_llegadas_ligeras_no_piden_incidencias():
    cliente, sesion = cliente_con([login_ok(), datos_ok()])
    cliente.llegadas(62, completo=False)
    cuerpo = sesion.llamadas[1]["json"]
    assert cuerpo["Text_IncidencesRequired_YN"] == "N" and cuerpo["Text_StopRequired_YN"] == "N"
    assert cuerpo["Text_EstimationsRequired_YN"] == "Y"
