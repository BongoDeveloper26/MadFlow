-- =====================================================================
-- MadFlow - horarios programados (GTFS)  [fase 1b]
--
-- GTFS es el formato estándar de horarios de transporte público (el que usa Google Maps):
-- un zip con ficheros CSV (routes, trips, stop_times, stops, calendar...).
-- Aquí guardamos solo las líneas que nos interesan (ahora, la 687 del CRTM).
--
-- Este fichero lo ejecuta PostgreSQL al crear el contenedor y también
-- ingesta/cargar_gtfs.py antes de cargar (por eso todo es IF NOT EXISTS).
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS gtfs;

-- Una fila por línea                                         (routes.txt)
CREATE TABLE IF NOT EXISTS gtfs.rutas (
    fuente          TEXT NOT NULL,            -- 'crtm' (más adelante podría ser 'emt')
    ruta_id         TEXT NOT NULL,
    linea           TEXT NOT NULL,            -- route_short_name: '687'
    nombre          TEXT,                     -- route_long_name
    PRIMARY KEY (fuente, ruta_id)
);

-- Una fila por parada                                        (stops.txt)
CREATE TABLE IF NOT EXISTS gtfs.paradas (
    fuente          TEXT NOT NULL,
    parada_id       TEXT NOT NULL,
    codigo          TEXT,                     -- stop_code: el número que sale en la marquesina
    nombre          TEXT,
    lat             DOUBLE PRECISION,
    lon             DOUBLE PRECISION,
    PRIMARY KEY (fuente, parada_id)
);

-- Una fila por expedición (cada salida concreta de un autobús)  (trips.txt)
CREATE TABLE IF NOT EXISTS gtfs.viajes (
    fuente          TEXT NOT NULL,
    viaje_id        TEXT NOT NULL,
    ruta_id         TEXT NOT NULL,
    servicio_id     TEXT NOT NULL,            -- qué días funciona (ver calendario)
    destino         TEXT,                     -- trip_headsign
    sentido         SMALLINT,                 -- direction_id: 0 ida, 1 vuelta
    PRIMARY KEY (fuente, viaje_id)
);

-- Una fila por parada de cada expedición: la hora programada    (stop_times.txt)
CREATE TABLE IF NOT EXISTS gtfs.horarios (
    fuente          TEXT NOT NULL,
    viaje_id        TEXT NOT NULL,
    orden           INTEGER NOT NULL,         -- stop_sequence
    parada_id       TEXT NOT NULL,
    llegada         TEXT,                     -- tal cual: '07:45:00' (puede pasar de 24: '25:10:00')
    llegada_seg     INTEGER,                  -- segundos desde las 00:00 del día de servicio
    PRIMARY KEY (fuente, viaje_id, orden)
);
CREATE INDEX IF NOT EXISTS ix_horarios_parada ON gtfs.horarios (fuente, parada_id, llegada_seg);

-- Qué días de la semana funciona cada servicio y entre qué fechas   (calendar.txt)
CREATE TABLE IF NOT EXISTS gtfs.calendario (
    fuente          TEXT NOT NULL,
    servicio_id     TEXT NOT NULL,
    lunes BOOLEAN, martes BOOLEAN, miercoles BOOLEAN, jueves BOOLEAN,
    viernes BOOLEAN, sabado BOOLEAN, domingo BOOLEAN,
    desde           DATE,
    hasta           DATE,
    PRIMARY KEY (fuente, servicio_id)
);

-- Excepciones: festivos, días sueltos que se añaden o se quitan   (calendar_dates.txt)
CREATE TABLE IF NOT EXISTS gtfs.calendario_excepciones (
    fuente          TEXT NOT NULL,
    servicio_id     TEXT NOT NULL,
    fecha           DATE NOT NULL,
    tipo            SMALLINT NOT NULL,        -- 1 = ese día SÍ funciona, 2 = ese día NO funciona
    PRIMARY KEY (fuente, servicio_id, fecha)
);

-- Registro de cargas: qué fichero se cargó, cuándo y cuántas filas (como etl.fichero_procesado en TechNova)
CREATE TABLE IF NOT EXISTS gtfs.cargas (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fuente          TEXT NOT NULL,
    fichero         TEXT NOT NULL,
    sha256          TEXT NOT NULL,
    lineas          TEXT NOT NULL,
    filas           JSONB NOT NULL,
    cargado_en      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ¿Qué servicios funcionan en una fecha? (calendario + excepciones)
CREATE OR REPLACE FUNCTION gtfs.servicios_del_dia(p_fuente TEXT, p_fecha DATE)
RETURNS TABLE (servicio_id TEXT) LANGUAGE sql STABLE AS $$
    SELECT c.servicio_id
    FROM gtfs.calendario c
    WHERE c.fuente = p_fuente
      AND p_fecha BETWEEN c.desde AND c.hasta
      AND CASE extract(isodow FROM p_fecha)
            WHEN 1 THEN c.lunes WHEN 2 THEN c.martes WHEN 3 THEN c.miercoles WHEN 4 THEN c.jueves
            WHEN 5 THEN c.viernes WHEN 6 THEN c.sabado ELSE c.domingo END
      AND NOT EXISTS (SELECT 1 FROM gtfs.calendario_excepciones e
                      WHERE e.fuente = p_fuente AND e.servicio_id = c.servicio_id AND e.fecha = p_fecha AND e.tipo = 2)
    UNION
    SELECT e.servicio_id
    FROM gtfs.calendario_excepciones e
    WHERE e.fuente = p_fuente AND e.fecha = p_fecha AND e.tipo = 1
$$;

-- Horario programado de un día concreto, con nombres y horas legibles
CREATE OR REPLACE FUNCTION gtfs.horario_del_dia(p_fuente TEXT, p_linea TEXT, p_fecha DATE)
RETURNS TABLE (viaje_id TEXT, sentido SMALLINT, destino TEXT, orden INTEGER,
               parada_id TEXT, codigo TEXT, parada TEXT, hora_programada TIMESTAMP) LANGUAGE sql STABLE AS $$
    SELECT v.viaje_id, v.sentido, v.destino, h.orden, h.parada_id, p.codigo, p.nombre,
           p_fecha + make_interval(secs => h.llegada_seg)
    FROM gtfs.rutas r
    JOIN gtfs.viajes v   ON v.fuente = r.fuente AND v.ruta_id = r.ruta_id
    JOIN gtfs.horarios h ON h.fuente = v.fuente AND h.viaje_id = v.viaje_id
    JOIN gtfs.paradas p  ON p.fuente = h.fuente AND p.parada_id = h.parada_id
    WHERE r.fuente = p_fuente AND r.linea = p_linea
      AND v.servicio_id IN (SELECT servicio_id FROM gtfs.servicios_del_dia(p_fuente, p_fecha))
$$;
