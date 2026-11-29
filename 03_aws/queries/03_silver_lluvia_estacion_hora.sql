-- Verificacion del job de Glue: la lluvia por estacion y hora que dejo en silver/.
-- En Athena elija el workgroup proyecto-lluvia y la base de datos proyecto_lluvia.
-- Ejecute UNA sentencia a la vez.

-- Sentencia 1: tabla sobre la salida de Glue (Parquet, particionada por anio).
CREATE EXTERNAL TABLE silver_lluvia_estacion_hora (
    estacion   int,
    ts         timestamp,
    lluvia_mm  double,
    n_sensores int,
    p1_mm      double,
    p2_mm      double,
    p1_n       bigint,
    p2_n       bigint
)
PARTITIONED BY (anio int)
STORED AS PARQUET
LOCATION 's3://proyecto-integrador-accidentes/silver/lluvia_estacion_hora/';

-- Sentencia 2: registrar las particiones que escribio Glue.
MSCK REPAIR TABLE silver_lluvia_estacion_hora;

-- Sentencia 3: comparacion contra lo calculado en el computador (data/procesado/lluvia_horaria_estacion.csv.gz).
-- Esperado: filas 1172697 | estaciones 20 | filas_con_lluvia_mm 1106723 | suma_mm 222824.04
SELECT count(*)                  AS filas,
       count(DISTINCT estacion)  AS estaciones,
       count(lluvia_mm)          AS filas_con_lluvia_mm,
       round(sum(lluvia_mm), 2)  AS suma_mm
FROM silver_lluvia_estacion_hora;

-- Sentencia 4: por anio. Esperado (filas | filas con lluvia | suma de mm):
--   2014: 127054 | 118259 | 21467.95     2015: 150178 | 145295 | 20490.94
--   2016: 140930 | 119475 | 22827.49     2017: 151482 | 144958 | 31821.12
--   2018: 158476 | 153641 | 34778.19     2019: 160823 | 158031 | 31504.13
--   2020: 162541 | 152983 | 31085.79     2021: 121213 | 114081 | 28848.43
SELECT anio, count(*) AS filas, count(lluvia_mm) AS filas_con_lluvia_mm, round(sum(lluvia_mm), 2) AS suma_mm
FROM silver_lluvia_estacion_hora
GROUP BY anio
ORDER BY anio;

-- Sentencia 5: horas segun cuantos sensores contaron. Esperado: 0 sensores 65974 | 1 sensor 49585 | 2 sensores 1057138
SELECT n_sensores, count(*) AS filas
FROM silver_lluvia_estacion_hora
GROUP BY n_sensores
ORDER BY n_sensores;
