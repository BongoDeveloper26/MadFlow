"""
configuracion.py -> Parámetros de la ingesta.

Aquí está TODO lo que puede cambiar sin tocar la lógica:
  - Dirección de la API de la EMT y sus endpoints
  - Credenciales (se leen del .env, nunca se escriben aquí)
  - Paradas que se consultan en la exploración
  - Tiempos de espera, reintentos y rutas de ficheros

Los endpoints salen de la documentación oficial: https://apidocs.emtmadrid.es
Si alguno cambia, solo hay que tocarlo aquí.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

CARPETA_RAW = RAIZ / "data" / "raw"
CARPETA_DOCS = RAIZ / "docs"

# ---------------------------------------------------------------------
# 1. CREDENCIALES (portal de desarrolladores de MobilityLabs)
#    Forma recomendada: X-ClientId + passKey (no hace falta tu contraseña personal).
#    Alternativa: email + password de tu cuenta.
# ---------------------------------------------------------------------
EMT_CLIENT_ID = os.getenv("EMT_CLIENT_ID", "").strip()
EMT_PASSKEY = os.getenv("EMT_PASSKEY", "").strip()
EMT_EMAIL = os.getenv("EMT_EMAIL", "").strip()
EMT_PASSWORD = os.getenv("EMT_PASSWORD", "").strip()

# ---------------------------------------------------------------------
# 2. API
# ---------------------------------------------------------------------
API_URL = os.getenv("EMT_API_URL", "https://openapi.emtmadrid.es").rstrip("/")

ENDPOINTS = {
    "hola":              ("GET",  "/v1/hello/"),
    "login":             ("GET",  "/v1/mobilitylabs/user/login/"),
    "llegadas":          ("POST", "/v2/transport/busemtmad/stops/{parada}/arrives/{linea}"),
    "detalle_parada":    ("GET",  "/v1/transport/busemtmad/stops/{parada}/detail/"),
    "info_lineas":       ("GET",  "/v1/transport/busemtmad/lines/info/{fecha}/"),
    "estaciones_bicimad": ("GET", "/v2/transport/bicimad/stations/"),
    "paradas_linea":     ("GET",  "/v1/transport/busemtmad/lines/{linea}/stops/{sentido}/"),
}

# Códigos de respuesta de la EMT que significan "todo bien"
CODIGOS_OK = {"00", "01"}

TIEMPO_MAXIMO = 15            # segundos de espera por petición
REINTENTOS = 3                # si la API falla un momento (5xx o sin conexión)
ESPERA_REINTENTO = 2          # segundos; se duplica en cada reintento
MARGEN_TOKEN = 300            # se renueva el token 5 minutos antes de que caduque

# ---------------------------------------------------------------------
# 3. EXPLORACIÓN (fase 0)
#    Pon aquí paradas que conozcas. El número está en la marquesina de la parada
#    o en la app de la EMT. También se pueden pasar por el .env: MADFLOW_PARADAS=72,1234
# ---------------------------------------------------------------------
PARADAS_EXPLORACION = [
    int(p) for p in os.getenv("MADFLOW_PARADAS", "72").split(",") if p.strip()
]

# ---------------------------------------------------------------------
# 4. LÍNEAS QUE SIGUE MADFLOW (fase 1)
#    De cada línea y sentido se eligen N paradas repartidas a lo largo del recorrido.
#    Con 2 líneas x 2 sentidos x 3 paradas = 12 paradas consultadas cada minuto
#    -> 12 x 1.440 = 17.280 peticiones al día (límite: 20.000).
# ---------------------------------------------------------------------
LINEAS_EMT = {
    "27": "Embajadores - Plaza de Castilla (Castellana)",
    "44": "Callao - Marqués de Viana (pasa por Moncloa)",
}
SENTIDOS = (1, 2)
PARADAS_POR_SENTIDO = 3                  # paradas intermedias (sin contar las cabeceras)
FICHERO_PARADAS = RAIZ / "ingesta" / "paradas_seleccionadas.json"   # lo genera descubrir_paradas.py

# ---------------------------------------------------------------------
# 5. KAFKA
#    Un "topic" es una cinta con nombre. Las particiones permiten repartir el trabajo
#    entre varios consumidores; dentro de una partición el orden se respeta.
# ---------------------------------------------------------------------
KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "localhost:9092")
TOPICS = {
    "emt.llegadas": {"particiones": 3, "retencion_horas": 168},   # 7 días
    "emt.bicimad":  {"particiones": 1, "retencion_horas": 168},
    "crtm.llegadas": {"particiones": 1, "retencion_horas": 168},
}

# ---------------------------------------------------------------------
# 6. PRODUCTOR
# ---------------------------------------------------------------------
INTERVALO_SEGUNDOS = int(os.getenv("MADFLOW_INTERVALO", "60"))   # cada cuánto se consulta la EMT
MARGEN_CUPO = 0.90             # no gastar más del 90 % del límite diario (deja hueco para pruebas)
CARPETA_LOGS = RAIZ / "logs"

# ---------------------------------------------------------------------
# 7. POSTGRESQL Y CONSUMIDOR
# ---------------------------------------------------------------------
POSTGRES = {
    "host": os.getenv("POSTGRES_HOST", "localhost"),
    "port": int(os.getenv("POSTGRES_PORT", "5433")),
    "dbname": os.getenv("POSTGRES_DB", "madflow"),
    "user": os.getenv("POSTGRES_USER", "madflow"),
    "password": os.getenv("POSTGRES_PASSWORD", ""),
}
GRUPO_CONSUMIDOR = "madflow-postgres"   # Kafka recuerda por qué mensaje va este grupo
TAMANO_LOTE = 500                       # mensajes que se leen y guardan de una vez

# ---------------------------------------------------------------------
# 8. CRTM (autobuses interurbanos) - fase 1b
#    El GTFS (horarios programados) se descarga a mano y se deja en data/gtfs/.
# ---------------------------------------------------------------------
LINEAS_CRTM = {
    "687": "Madrid (Moncloa) - Collado Villalba (Vial Sur)",
}
CARPETA_GTFS = RAIZ / "data" / "gtfs"
FICHERO_GTFS_CRTM = CARPETA_GTFS / "crtm_interurbanos.zip"
SQL_GTFS = RAIZ / "sql" / "init" / "02_gtfs.sql"

# Tiempo real del CRTM: API que usa la propia web del Consorcio (www.crtm.es/widgets).
# NO es una API pública documentada: se consulta con moderación (cada 2 minutos) y
# se identifica con un User-Agent propio. Si deja de funcionar, el GTFS sigue valiendo.
CRTM_API_URL = os.getenv("CRTM_API_URL", "https://www.crtm.es/widgets/api").rstrip("/")
CRTM_INTERVALO_SEGUNDOS = int(os.getenv("MADFLOW_CRTM_INTERVALO", "120"))
CRTM_USER_AGENT = "MadFlow/0.1 (proyecto educativo; github.com/BongoDeveloper26/MadFlow)"
