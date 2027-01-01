-- =====================================================================
-- MadFlow - tiempo real del CRTM (fase 1b.2)
--
-- Una fila por autobús que la web del CRTM anuncia en una parada en cada consulta.
-- "expedicion" (codIssue en la API) identifica la misma salida en todas las paradas,
-- así que permite seguir un autobús a lo largo del recorrido.
-- =====================================================================
CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.llegadas_crtm (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    consultado_en     TIMESTAMPTZ NOT NULL,
    parada            TEXT        NOT NULL,     -- '8_15797' (en el GTFS: 'par_8_15797')
    parada_nombre     TEXT,
    linea             TEXT        NOT NULL,     -- '687'
    sentido           SMALLINT,                 -- direction de la API: 1 o 2
    destino           TEXT,
    expedicion        TEXT,                     -- codIssue
    vehiculo          TEXT,                     -- codVehicle (suele venir vacío)
    hora_anunciada    TIMESTAMPTZ,              -- la hora que enseña la web para esa parada
    con_segundos      BOOLEAN,                  -- hipótesis: segundos <> 00 -> estimación en tiempo real
    kafka_particion   INTEGER     NOT NULL,
    kafka_offset      BIGINT      NOT NULL,
    guardado_en       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (kafka_particion, kafka_offset)
);

CREATE INDEX IF NOT EXISTS ix_llegadas_crtm_exp ON raw.llegadas_crtm (linea, expedicion, consultado_en);
CREATE INDEX IF NOT EXISTS ix_llegadas_crtm_parada ON raw.llegadas_crtm (parada, consultado_en);
