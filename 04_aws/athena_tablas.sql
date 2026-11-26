-- Athena: de CSV (staging) a Parquet (Silver / Gold). BORRADOR sin probar en su cuenta.
-- Cambien TU-BUCKET por el nombre de su bucket de S3.
-- Regla de oro: Radicado SIEMPRE como string (hay codigos de 20 a 22 digitos y ceros a la izquierda).

CREATE DATABASE IF NOT EXISTS proyecto_lluvia;

-- 1) Staging de accidentes limpios (salida de preparar_accidentes.py: incidentes_limpio.csv.gz)
--    OpenCSVSerDe lee todo como string; los tipos se aplican en el CTAS.
CREATE EXTERNAL TABLE IF NOT EXISTS proyecto_lluvia.incidentes_csv (
  radicado string, fecha string, hora string, clase string, comuna_cod string, comuna string,
  barrio string, lat string, lon string, n_victimas string, n_muertos string,
  ts string, anio string)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"')
LOCATION 's3://TU-BUCKET/silver_staging/incidentes/'
TBLPROPERTIES ('skip.header.line.count' = '1');

-- 2) Silver: accidentes en Parquet con tipos, particionado por anio
CREATE TABLE proyecto_lluvia.incidentes_silver
WITH (format = 'PARQUET', parquet_compression = 'SNAPPY',
      external_location = 's3://TU-BUCKET/silver/incidentes/', partitioned_by = ARRAY['anio']) AS
SELECT radicado,
       TRY_CAST(fecha AS date)                    AS fecha,
       TRY_CAST(hora AS integer)                  AS hora,
       clase,
       TRY_CAST(NULLIF(comuna_cod, '') AS integer) AS comuna_cod,
       comuna, barrio,
       TRY_CAST(NULLIF(lat, '') AS double)        AS lat,
       TRY_CAST(NULLIF(lon, '') AS double)        AS lon,
       TRY_CAST(n_victimas AS integer)            AS n_victimas,
       TRY_CAST(n_muertos AS integer)             AS n_muertos,
       TRY_CAST(ts AS timestamp)                  AS ts,
       TRY_CAST(anio AS integer)                  AS anio
FROM proyecto_lluvia.incidentes_csv;

-- 3) Staging y Gold de la grilla comuna x hora (grilla_comuna_hora.csv.gz)
CREATE EXTERNAL TABLE IF NOT EXISTS proyecto_lluvia.grilla_csv (
  comuna_cod string, ts string, n_accidentes string, y string, anio string, mes string,
  dia_semana string, hora string, festivo string)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"')
LOCATION 's3://TU-BUCKET/gold_staging/grilla/'
TBLPROPERTIES ('skip.header.line.count' = '1');

CREATE TABLE proyecto_lluvia.grilla_gold
WITH (format = 'PARQUET', parquet_compression = 'SNAPPY',
      external_location = 's3://TU-BUCKET/gold/grilla/', partitioned_by = ARRAY['anio']) AS
SELECT CAST(comuna_cod AS integer) AS comuna_cod, CAST(ts AS timestamp) AS ts,
       CAST(n_accidentes AS integer) AS n_accidentes, CAST(y AS integer) AS y,
       CAST(mes AS integer) AS mes, CAST(dia_semana AS integer) AS dia_semana,
       CAST(hora AS integer) AS hora, CAST(festivo AS integer) AS festivo,
       CAST(anio AS integer) AS anio
FROM proyecto_lluvia.grilla_csv;

-- Consultas utiles --------------------------------------------------------------
-- Buscar un radicado (string, entre comillas simples):
SELECT * FROM proyecto_lluvia.incidentes_silver WHERE radicado = '500160000206201000000';

-- Frecuencia de horas con accidente por hora del dia (2014-2019):
SELECT hora, AVG(CAST(y AS double)) AS prob_accidente
FROM proyecto_lluvia.grilla_gold WHERE anio BETWEEN 2014 AND 2019
GROUP BY hora ORDER BY hora;

-- Accidentes por comuna y anio:
SELECT comuna_cod, anio, COUNT(*) AS accidentes
FROM proyecto_lluvia.incidentes_silver GROUP BY comuna_cod, anio ORDER BY anio, accidentes DESC;
