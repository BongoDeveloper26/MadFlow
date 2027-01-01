# MadFlow

Plataforma de datos **en tiempo real** sobre la movilidad de Madrid: autobuses de la EMT y estaciones de BiciMAD.

MadFlow recoge los datos de la API oficial de EMT MobilityLabs, los valida al momento, calcula cómo va el servicio minuto a minuto (tiempos de espera, buses que circulan pegados, estaciones vacías o llenas), detecta anomalías con Machine Learning y permite hacer preguntas sobre los datos en lenguaje natural con un LLM que se ejecuta en local.

> Datos: EMT Madrid MobilityLabs. Proyecto personal sin relación con la EMT.

---

## Estado

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Exploración de la API de la EMT | Hecha |
| 1 | Camino mínimo: API -> Kafka -> PostgreSQL | Hecha |
| 1b | Línea interurbana 687 (Collado Villalba - Moncloa): horario GTFS y tiempo real del CRTM | En curso |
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
│   ├── cargar_gtfs.py      horario programado de la 687 (GTFS del CRTM)
│   ├── productor_crtm.py   tiempo real de la 687 -> Kafka cada 2 minutos
│   └── paradas_seleccionadas.json
├── scripts/
│   ├── crear_topics.py     crea los topics de Kafka
│   ├── aplicar_esquema.py  crea las tablas nuevas sin borrar nada
│   └── comprobar_pipeline.py  resumen de lo que ha llegado a PostgreSQL
├── sql/init/               esquemas de PostgreSQL: raw (datos en bruto) y gtfs (horarios)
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

## Fase 1b: línea 687 (horario programado)

1. Descarga el GTFS de autobuses interurbanos del CRTM desde [Mobility Database](https://mobilitydatabase.org/feeds/gtfs/mdb-791) (botón *Download Latest*).
2. Guárdalo como `data/gtfs/crtm_interurbanos.zip`.
3. Carga la línea 687:

```powershell
python ingesta/cargar_gtfs.py
```

El horario de un día concreto se consulta en SQL:

```sql
SELECT * FROM gtfs.horario_del_dia('crtm', '687', current_date) ORDER BY viaje_id, orden;
```

### Tiempo real

El tiempo real sale de la API que usa la propia web del CRTM para su widget de paradas
(`www.crtm.es/widgets/api/GetStopsTimes.php`). No es una API pública documentada, así que se
consulta con moderación: 8 paradas cada 2 minutos y con un User-Agent que identifica el proyecto.

```powershell
python scripts/aplicar_esquema.py       # crea raw.llegadas_crtm
python scripts/crear_topics.py          # crea el topic crtm.llegadas
python ingesta/productor_crtm.py        # otra terminal, sin parar
```

Datos de horarios: Consorcio Regional de Transportes de Madrid (CRTM), licencia https://www.crtm.es/licencia-de-uso

## Autor

Alejandro del Valle López · [GitHub](https://github.com/BongoDeveloper26)
