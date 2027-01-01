# MadFlow

Plataforma de datos **en tiempo real** sobre la movilidad de Madrid: autobuses de la EMT y estaciones de BiciMAD.

MadFlow recoge los datos de la API oficial de EMT MobilityLabs, los valida al momento, calcula cómo va el servicio minuto a minuto (tiempos de espera, buses que circulan pegados, estaciones vacías o llenas), detecta anomalías con Machine Learning y permite hacer preguntas sobre los datos en lenguaje natural con un LLM que se ejecuta en local.

> Datos: EMT Madrid MobilityLabs. Proyecto personal sin relación con la EMT.

---

## Estado

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Exploración de la API de la EMT | Hecha |
| 1 | Camino mínimo: API -> Kafka -> PostgreSQL | En curso |
| 1b | Línea interurbana 687 (Collado Villalba - Moncloa): horario GTFS y tiempo real del CRTM | Pendiente |
| 2 | Calidad de datos: esquemas, validación, cola de errores | Pendiente |
| 3 | Procesamiento en streaming con Spark | Pendiente |
| 4 | Almacenamiento: TimescaleDB y data lake en MinIO | Pendiente |
| 5 | API con FastAPI: REST, WebSocket y JWT | Pendiente |
| 6 | IA: anomalías, previsión y asistente con LLM local | Pendiente |
| 7 | Dashboard en Grafana, monitorización y CI | Pendiente |

## Arquitectura prevista

```mermaid
flowchart LR
    A[API EMT<br/>buses y BiciMAD] --> B[Ingesta<br/>Python]
    B --> C[(Kafka)]
    C --> D[Spark<br/>Structured Streaming]
    D --> E[(TimescaleDB)]
    D --> F[(Data lake<br/>MinIO)]
    D --> G[Cola de errores]
    E --> H[API<br/>FastAPI]
    E --> I[Grafana]
    H --> J[Modelos de IA]
    H --> K[Asistente LLM<br/>Ollama]
```

## Stack

| Área | Tecnología |
|---|---|
| Fuente de datos | API REST de EMT MobilityLabs · CRTM (GTFS y tiempo real) |
| Ingesta | Python · requests · confluent-kafka |
| Mensajería | Apache Kafka |
| Procesamiento | Apache Spark Structured Streaming |
| Almacenamiento | TimescaleDB · MinIO (Parquet) |
| Backend | FastAPI |
| IA | scikit-learn · Ollama (LLM local) |
| Visualización | Grafana |
| Infraestructura | Docker · Docker Compose |
| Calidad y CI | pytest · ruff · GitHub Actions |

---

## Estructura

```
madflow/
├── docker-compose.yml      Kafka, Kafka UI y PostgreSQL
├── ingesta/
│   ├── configuracion.py    endpoints, líneas, topics y credenciales (desde el .env)
│   ├── emt_cliente.py      cliente de la API: login, token, reintentos
│   ├── explorar_api.py     exploración de la fase 0
│   ├── descubrir_paradas.py  elige las paradas que vigila MadFlow
│   ├── productor_emt.py    EMT -> Kafka cada minuto
│   ├── consumidor_postgres.py  Kafka -> PostgreSQL
│   └── paradas_seleccionadas.json
├── scripts/
│   ├── crear_topics.py     crea los topics de Kafka
│   └── comprobar_pipeline.py  resumen de lo que ha llegado a PostgreSQL
├── sql/init/               esquema de PostgreSQL (se aplica al crear el contenedor)
├── tests/                  tests con pytest (sin llamar a la API real)
├── docs/                   informes y capturas
├── .env.example            plantilla de credenciales
├── requirements.txt
├── requirements-dev.txt
└── pyproject.toml          configuración de ruff y pytest
```

## Puesta en marcha (fase 0)

Requisitos: Python 3.12 y una cuenta en [EMT MobilityLabs](https://mobilitylabs.emtmadrid.es).

```powershell
# 1. Entorno virtual y dependencias
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt

# 2. Credenciales
copy .env.example .env
# Edita .env con tu X-ClientId y tu passKey (portal de MobilityLabs -> Mis Aplicaciones)

# 3. Tests
pytest

# 4. Exploración de la API
python ingesta/explorar_api.py
python ingesta/explorar_api.py --paradas 72 1234 --repeticiones 4 --intervalo 30
```

La exploración guarda las respuestas en `data/raw/exploracion/` y genera el informe `docs/exploracion_api.md`, con los campos de cada endpoint, la latencia, el límite diario de peticiones y si las llegadas cambian entre consultas.

## Fase 1: camino mínimo (EMT -> Kafka -> PostgreSQL)

Requisito adicional: Docker Desktop.

```powershell
copy .env.example .env               # si ya lo tenías, añade solo las líneas nuevas
pip install -r requirements.txt
docker compose up -d                 # Kafka, Kafka UI y PostgreSQL
docker compose ps                    # los tres en estado "running" / "healthy"
python scripts/crear_topics.py       # topics emt.llegadas y emt.bicimad
python ingesta/descubrir_paradas.py  # elige las paradas de las líneas 27 y 44
python ingesta/productor_emt.py --una-vez   # un ciclo de prueba
python ingesta/productor_emt.py             # sin parar (Ctrl+C para parar)
python ingesta/consumidor_postgres.py       # en otra terminal, también sin parar
python scripts/comprobar_pipeline.py        # ¿están llegando los datos?
```

- Kafka UI: http://localhost:8085
- PostgreSQL: `localhost:5433` (usuario y contraseña del `.env`)

## Autor

Alejandro del Valle López · [GitHub](https://github.com/BongoDeveloper26)
