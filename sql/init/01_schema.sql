-- =====================================================================
-- MadFlow - esquema inicial (fase 1)
--
-- raw: los datos tal y como llegan de Kafka, una fila por mensaje.
--      Todavía sin limpiar ni validar (eso es la fase 2).
--
-- Todo es IF NOT EXISTS: se puede volver a ejecutar sin romper nada (scripts/aplicar_esquema.py).
--
-- Cada fila guarda de qué partición y offset de Kafka viene. La restricción UNIQUE
-- sobre esas dos columnas hace que, si el consumidor procesa un mensaje dos veces
-- (por ejemplo, tras un corte), no se dupliquen filas.
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS raw;

-- Una fila por bus que se acerca a una parada en cada consulta
CREATE TABLE IF NOT EXISTS raw.llegadas_emt (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    consultado_en     TIMESTAMPTZ NOT NULL,     -- cuándo preguntamos a la EMT
    parada            INTEGER     NOT NULL,
    linea             TEXT        NOT NULL,
    bus               INTEGER,
    destino           TEXT,
    segundos_llegada  INTEGER,                  -- estimateArrive
    distancia_m       INTEGER,                  -- DistanceBus
    lon               DOUBLE PRECISION,
    lat               DOUBLE PRECISION,
    kafka_particion   INTEGER     NOT NULL,
    kafka_offset      BIGINT      NOT NULL,
    guardado_en       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (kafka_particion, kafka_offset)
);

CREATE INDEX IF NOT EXISTS ix_llegadas_linea_fecha  ON raw.llegadas_emt (linea, consultado_en);
CREATE INDEX IF NOT EXISTS ix_llegadas_parada_fecha ON raw.llegadas_emt (parada, consultado_en);

-- Una fila por estación de BiciMAD en cada consulta
CREATE TABLE IF NOT EXISTS raw.bicimad_estado (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    consultado_en     TIMESTAMPTZ NOT NULL,
    estacion          INTEGER     NOT NULL,
    nombre            TEXT,
    bicis             INTEGER,                  -- dock_bikes
    anclajes_libres   INTEGER,                  -- free_bases
    anclajes_total    INTEGER,                  -- total_bases
    nivel_ocupacion   SMALLINT,                 -- light (0 baja ... 3 alta)
    activa            BOOLEAN,
    lon               DOUBLE PRECISION,
    lat               DOUBLE PRECISION,
    kafka_particion   INTEGER     NOT NULL,
    kafka_offset      BIGINT      NOT NULL,
    guardado_en       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (kafka_particion, kafka_offset)
);

CREATE INDEX IF NOT EXISTS ix_bicimad_estacion_fecha ON raw.bicimad_estado (estacion, consultado_en);
