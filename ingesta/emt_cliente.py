"""
emt_cliente.py -> Cliente de la API de EMT MobilityLabs.

El resto del proyecto solo usa esta clase y no sabe nada de tokens, cabeceras ni reintentos:

    cliente = ClienteEMT()
    llegadas = cliente.llegadas(72)          # buses que llegan a la parada 72
    estaciones = cliente.estaciones_bicimad()

Qué hace por dentro:
  - Login con X-ClientId + passKey (o email + password) y guarda el accessToken.
  - Renueva el token solo cuando está a punto de caducar (no hace login en cada petición).
  - Si la API dice que el token no vale, hace login otra vez y repite la petición UNA vez.
  - Reintenta con espera creciente si la API falla un momento (errores 5xx o sin conexión).
  - Cuenta las peticiones hechas, para no pasarse del límite diario.
"""
import time
from datetime import date

import requests

import configuracion as cfg


class ErrorEMT(RuntimeError):
    """La API de la EMT ha respondido con un error o algo inesperado."""


class ClienteEMT:
    def __init__(self, client_id=None, passkey=None, email=None, password=None, sesion=None):
        self.client_id = client_id if client_id is not None else cfg.EMT_CLIENT_ID
        self.passkey = passkey if passkey is not None else cfg.EMT_PASSKEY
        self.email = email if email is not None else cfg.EMT_EMAIL
        self.password = password if password is not None else cfg.EMT_PASSWORD
        self.sesion = sesion or requests.Session()

        self.token = None
        self.caduca_en = 0.0          # instante (time.time()) en el que caduca el token
        self.contador_api = {}        # apiCounter que devuelve el login (uso diario y límite)
        self.peticiones = 0           # peticiones hechas por este cliente

    # ------------------------------------------------------------------
    # Autenticación
    # ------------------------------------------------------------------
    def _cabeceras_login(self) -> dict:
        if self.client_id and self.passkey:
            return {"X-ClientId": self.client_id, "passKey": self.passkey}
        if self.email and self.password:
            return {"email": self.email, "password": self.password}
        raise ErrorEMT(
            "Faltan credenciales: pon EMT_CLIENT_ID y EMT_PASSKEY en el .env "
            "(o EMT_EMAIL y EMT_PASSWORD)"
        )

    def login(self) -> str:
        """Pide un token nuevo y lo guarda. Devuelve el token."""
        datos = self._enviar("login", cabeceras=self._cabeceras_login(), con_token=False)
        try:
            info = datos["data"][0]
            self.token = info["accessToken"]
        except (KeyError, IndexError, TypeError) as e:
            raise ErrorEMT(f"Respuesta de login inesperada: {datos}") from e

        segundos = int(info.get("tokenSecExpiration", 3600))
        self.caduca_en = time.time() + segundos
        self.contador_api = info.get("apiCounter", {}) or {}
        return self.token

    def _token_valido(self) -> str:
        if not self.token or time.time() > self.caduca_en - cfg.MARGEN_TOKEN:
            self.login()
        return self.token

    # ------------------------------------------------------------------
    # Petición genérica
    # ------------------------------------------------------------------
    def _enviar(self, endpoint, params_ruta=None, cuerpo=None, cabeceras=None, con_token=True, reintento_token=True):
        metodo, ruta = cfg.ENDPOINTS[endpoint]
        url = cfg.API_URL + ruta.format(**(params_ruta or {}))

        cab = dict(cabeceras or {})
        if con_token:
            cab["accessToken"] = self._token_valido()

        respuesta = None
        espera = cfg.ESPERA_REINTENTO
        for intento in range(1, cfg.REINTENTOS + 1):
            try:
                respuesta = self.sesion.request(metodo, url, headers=cab, json=cuerpo, timeout=cfg.TIEMPO_MAXIMO)
                self.peticiones += 1
            except requests.RequestException as e:
                if intento == cfg.REINTENTOS:
                    raise ErrorEMT(f"Sin conexión con la API ({endpoint}): {e}") from e
                time.sleep(espera)
                espera *= 2
                continue

            if respuesta.status_code >= 500 and intento < cfg.REINTENTOS:
                time.sleep(espera)
                espera *= 2
                continue
            break

        # Token rechazado: login de nuevo y se repite la petición una sola vez
        if con_token and reintento_token and respuesta.status_code in (401, 403):
            self.token = None
            return self._enviar(endpoint, params_ruta, cuerpo, cabeceras, con_token, reintento_token=False)

        if respuesta.status_code >= 400:
            raise ErrorEMT(f"HTTP {respuesta.status_code} en {endpoint}: {respuesta.text[:300]}")

        try:
            datos = respuesta.json()
        except ValueError as e:
            raise ErrorEMT(f"La API no ha devuelto JSON en {endpoint}: {respuesta.text[:300]}") from e

        codigo = str(datos.get("code", ""))
        if codigo not in cfg.CODIGOS_OK:
            descripcion = str(datos.get("description", ""))
            if con_token and reintento_token and "token" in descripcion.lower():
                self.token = None
                return self._enviar(endpoint, params_ruta, cuerpo, cabeceras, con_token, reintento_token=False)
            raise ErrorEMT(f"La EMT responde code={codigo} en {endpoint}: {descripcion}")

        return datos

    # ------------------------------------------------------------------
    # Endpoints que usa MadFlow
    # ------------------------------------------------------------------
    def hola(self) -> dict:
        """Estado de la API (no necesita token)."""
        return self._enviar("hola", con_token=False)

    def llegadas(self, parada: int, linea: str = "", completo: bool = True) -> dict:
        """
        Buses que llegan a una parada (todas las líneas, o solo una).
        completo=False no pide la info de la parada ni las incidencias: la respuesta pasa
        de unos 60 KB a unos pocos KB. Es lo que usa el productor cada minuto.
        """
        extra = "Y" if completo else "N"
        cuerpo = {
            "cultureInfo": "ES",
            "Text_StopRequired_YN": extra,
            "Text_EstimationsRequired_YN": "Y",
            "Text_IncidencesRequired_YN": extra,
            "DateTime_Referenced_Incidencies_YYYYMMDD": date.today().strftime("%Y%m%d"),
        }
        return self._enviar("llegadas", {"parada": parada, "linea": f"{linea}/" if linea else ""}, cuerpo=cuerpo)

    def detalle_parada(self, parada: int) -> dict:
        """Nombre, posición y líneas de una parada."""
        return self._enviar("detalle_parada", {"parada": parada})

    def info_lineas(self, fecha: date | None = None) -> dict:
        """Todas las líneas de autobús en servicio en una fecha."""
        return self._enviar("info_lineas", {"fecha": (fecha or date.today()).strftime("%Y%m%d")})

    def paradas_linea(self, linea: str, sentido: int) -> dict:
        """Paradas de una línea en un sentido (1 = ida, 2 = vuelta), en orden de recorrido."""
        return self._enviar("paradas_linea", {"linea": linea, "sentido": sentido})

    def estaciones_bicimad(self) -> dict:
        """Estado de todas las estaciones de BiciMAD (bicis y anclajes libres)."""
        return self._enviar("estaciones_bicimad")
