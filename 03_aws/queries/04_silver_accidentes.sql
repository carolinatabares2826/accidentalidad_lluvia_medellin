-- Plata (silver) de accidentes: verificacion de lo que dejo el job de Glue accidentes_silver (PySpark), que construye la
-- tabla DESDE EL BRONCE (el CSV original en raw/accidentes/) con los pasos de 01_preparacion_datos/preparar_accidentes.py.
-- El CSV limpio que se subio a silver_staging/ es solo REFERENCIA para comprobar que AWS da lo mismo que el computador.
-- En Athena elija el workgroup proyecto-lluvia y la base de datos proyecto_lluvia. Una sentencia a la vez.
-- Este SQL NO se ha ejecutado todavia con los datos reales: si una sentencia falla, pegar el error completo.

-- Sentencia 1 (ya creada): tabla de REFERENCIA sobre el CSV limpio del computador.
-- CREATE EXTERNAL TABLE incidentes_csv (radicado string, fecha string, hora string, clase string, comuna_cod string,
--   comuna string, barrio string, lat string, lon string, n_victimas string, n_muertos string, ts string, anio string)
-- ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde' WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"')
-- STORED AS TEXTFILE LOCATION 's3://proyecto-integrador-accidentes/silver_staging/incidentes/'
-- TBLPROPERTIES ('skip.header.line.count' = '1');

-- Sentencia 2 (ya hecha): SELECT count(*) FROM incidentes_csv;  -> 189101

-- Sentencia 3: tabla sobre la salida de Glue (Parquet, particionada por anio).
CREATE EXTERNAL TABLE silver_incidentes (
    radicado   string,
    fecha      date,
    hora       int,
    clase      string,
    comuna_cod int,
    comuna     string,
    barrio     string,
    lat        double,
    lon        double,
    n_victimas int,
    n_muertos  int,
    ts         timestamp
)
PARTITIONED BY (anio int)
STORED AS PARQUET
LOCATION 's3://proyecto-integrador-accidentes/silver/incidentes/';

-- Sentencia 4: registrar las particiones (una por anio).
MSCK REPAIR TABLE silver_incidentes;

-- Sentencia 5: totales. Esperado (computador): 189101 accidentes | 235833 victimas | 1939 muertos.
SELECT count(*) AS accidentes, count(DISTINCT radicado) AS radicados, sum(n_victimas) AS victimas, sum(n_muertos) AS muertos
FROM silver_incidentes;

-- Sentencia 6: por anio. Esperado: 2014 25926 | 2015 26145 | 2016 26858 | 2017 25262 | 2018 23196 | 2019 25283 | 2020 18988 | 2021 17443
SELECT anio, count(*) AS accidentes FROM silver_incidentes GROUP BY anio ORDER BY anio;

-- Sentencia 7: accidentes que estan en AWS y no en el computador. Esperado: 0.
SELECT count(*) AS solo_en_aws
FROM silver_incidentes s LEFT JOIN incidentes_csv c ON s.radicado = c.radicado
WHERE c.radicado IS NULL;

-- Sentencia 8: accidentes que estan en el computador y no en AWS. Esperado: 0.
SELECT count(*) AS solo_en_computador
FROM incidentes_csv c LEFT JOIN silver_incidentes s ON s.radicado = c.radicado
WHERE s.radicado IS NULL;

-- Sentencia 9: accidentes con comuna distinta entre AWS y el computador. Esperado: 0
-- (el job desempata como Python: la victima mas temprana y, si empatan, la primera del archivo).
SELECT count(*) AS comuna_distinta
FROM silver_incidentes s JOIN incidentes_csv c ON s.radicado = c.radicado
WHERE COALESCE(CAST(s.comuna_cod AS varchar), '')
   <> COALESCE(CAST(CAST(TRY_CAST(NULLIF(c.comuna_cod, '') AS double) AS integer) AS varchar), '');
