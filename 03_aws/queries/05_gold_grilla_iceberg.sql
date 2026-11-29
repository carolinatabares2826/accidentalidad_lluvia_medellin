-- Oro (gold): la grilla comuna x hora con lluvia que dejo el job de Glue 2 (grilla_con_lluvia), registrada en Athena y
-- convertida a tabla ICEBERG. Ejecutar DESPUES de que el job termine en Succeeded.
-- En Athena elija el workgroup proyecto-lluvia y la base de datos proyecto_lluvia. Una sentencia a la vez.
-- Este SQL NO se ha ejecutado todavia en la cuenta del equipo: si una sentencia falla, pegar el error completo.

-- Sentencia 1: tabla sobre la salida de Glue (Parquet particionado por anio).
CREATE EXTERNAL TABLE gold_grilla_parquet (
    comuna_cod        int,
    ts                timestamp,
    n_accidentes      int,
    y                 int,
    mes               int,
    dia_semana        int,
    hora              int,
    festivo           int,
    lluvia_mm         double,
    lluvia_3h         double,
    lluvia_6h         double,
    lluvia_24h        double,
    horas_secas       int,
    llueve            double,
    estacion_usada    int,
    estacion_principal int,
    lluvia_disponible int
)
PARTITIONED BY (anio int)
STORED AS PARQUET
LOCATION 's3://proyecto-integrador-accidentes/gold/grilla_con_lluvia/';

-- Sentencia 2: registrar las particiones.
MSCK REPAIR TABLE gold_grilla_parquet;

-- Sentencia 3: verificacion contra el computador (data/procesado/grilla_con_lluvia.csv.gz).
-- Esperado: filas 1426320 | comunas 21 | suma_y 148241 | lluvia_disponible 1416848 | suma_lluvia_mm 281208.1
SELECT count(*) AS filas, count(DISTINCT comuna_cod) AS comunas, sum(y) AS suma_y,
       sum(lluvia_disponible) AS lluvia_disponible, round(sum(lluvia_mm), 2) AS suma_lluvia_mm
FROM gold_grilla_parquet;

-- Sentencia 4: por anio. Esperado (filas | y | lluvia disponible | mm):
--   2014: 183960 | 20270 | 179211 | 31409.51    2015: 183960 | 20461 | 183555 | 25945.97
--   2016: 184464 | 21057 | 181149 | 34243.14    2017: 183960 | 19841 | 183823 | 39985.82
--   2018: 183960 | 18315 | 183903 | 41483.53    2019: 183960 | 19980 | 183645 | 36195.64
--   2020: 184464 | 15738 | 184177 | 37403.02    2021: 137592 | 12579 | 137385 | 34541.46
SELECT anio, count(*) AS filas, sum(y) AS y, sum(lluvia_disponible) AS lluvia_disponible, round(sum(lluvia_mm), 2) AS mm
FROM gold_grilla_parquet
GROUP BY anio
ORDER BY anio;

-- Sentencia 5: la tabla ICEBERG de oro (la que usaria el modelo), particionada por anio.
CREATE TABLE gold_grilla_iceberg
WITH (
    table_type   = 'ICEBERG',
    format       = 'PARQUET',
    is_external  = false,
    location     = 's3://proyecto-integrador-accidentes/gold/grilla_iceberg/',
    partitioning = ARRAY['anio']
) AS
SELECT * FROM gold_grilla_parquet;

-- Sentencia 6: la misma verificacion sobre la tabla Iceberg. Esperado: igual que la sentencia 3.
SELECT count(*) AS filas, sum(y) AS suma_y, round(sum(lluvia_mm), 2) AS suma_lluvia_mm FROM gold_grilla_iceberg;

-- ---------------------------------------------------------------------------------------------------------
-- OPCIONAL (demostracion de Iceberg): historial de versiones, actualizacion y viaje en el tiempo.
-- Sentencia 7: versiones (snapshots). Debe haber una, la de la creacion.
SELECT snapshot_id, committed_at, operation FROM "gold_grilla_iceberg$snapshots";
-- Sentencia 8: una correccion de ejemplo en UNA celda (anote antes el valor original):
-- SELECT comuna_cod, ts, festivo FROM gold_grilla_iceberg WHERE comuna_cod = 1 AND ts = TIMESTAMP '2019-01-01 00:00:00';
-- UPDATE gold_grilla_iceberg SET festivo = 0 WHERE comuna_cod = 1 AND ts = TIMESTAMP '2019-01-01 00:00:00';
-- Sentencia 9: la version anterior sigue disponible (reemplace SNAPSHOT_ID por el de la sentencia 7):
-- SELECT comuna_cod, ts, festivo FROM gold_grilla_iceberg FOR VERSION AS OF SNAPSHOT_ID WHERE comuna_cod = 1 AND ts = TIMESTAMP '2019-01-01 00:00:00';
-- Para dejar la tabla como estaba: UPDATE gold_grilla_iceberg SET festivo = 1 WHERE comuna_cod = 1 AND ts = TIMESTAMP '2019-01-01 00:00:00';
