-- Paso bronze (MEData, accidentes): el CSV original tal como llego, sin cambiar nada.
-- En Athena elija el workgroup proyecto-lluvia y la base de datos proyecto_lluvia.
-- Antes: el archivo Mede_Victimas_inci.csv debe estar en s3://proyecto-integrador-accidentes/raw/accidentes/
-- (en esa carpeta SOLO ese archivo). Ejecute UNA sentencia a la vez.

-- Sentencia 1: tabla sobre raw/accidentes/. Todo como texto.
-- El encabezado original usa "Ano" con enie; aqui se llama anio para evitar problemas en Athena.
-- Las columnas van en el MISMO orden del CSV (19 columnas).
CREATE EXTERNAL TABLE bronze_accidentes (
    gravedad_victima  string,
    fecha_incidente   string,
    hora_incidente    string,
    clase_incidente   string,
    direccion         string,
    sexo              string,
    edad              string,
    condicion         string,
    mes               string,
    dia               string,
    num_dia           string,
    hora              string,
    grupo_edad        string,
    anio              string,
    radicado          string,
    latitud           string,
    longitud          string,
    comuna            string,
    barrio            string
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES (
    'separatorChar' = ',',
    'quoteChar' = '"',
    'escapeChar' = '\\'
)
STORED AS TEXTFILE
LOCATION 's3://proyecto-integrador-accidentes/raw/accidentes/'
TBLPROPERTIES ('skip.header.line.count' = '1');

-- Sentencia 2: filas totales.
-- Esperado: 1048317 (el archivo termina con 812474 filas completamente vacias, por el limite de filas de Excel).
SELECT count(*) AS filas_totales FROM bronze_accidentes;

-- Sentencia 3: filas con datos (anio no vacio).
-- Esperado: 235843. Resultado real: 2019 da 31875 y aparece 1 fila con anio vacio (linea 158585 del CSV; ver README).
--           (31411 en 2014, 32622 en 2015, 33791 en 2016, 31658 en 2017,
--                   29082 en 2018, 31876 en 2019, 23676 en 2020, 21727 en 2021).
SELECT anio, count(*) AS filas
FROM bronze_accidentes
GROUP BY anio
ORDER BY anio;

-- Sentencia 4: las primeras filas con datos (para ver que las columnas cayeron en su lugar).
-- Revise que latitud y longitud lleguen completas (ej. 6,26691466) y comuna sea "04 - Aranjuez".
SELECT * FROM bronze_accidentes WHERE anio <> '' LIMIT 10;
