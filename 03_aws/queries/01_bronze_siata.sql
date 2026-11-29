-- Paso bronze (SIATA): los datos de lluvia tal como llegaron, sin cambiar nada.
-- En Athena elija el workgroup proyecto-lluvia y la base de datos proyecto_lluvia.
-- Ejecute UNA sentencia a la vez (seleccionela y presione Run).

-- Sentencia 1: tabla sobre la carpeta raw/siata/ (Athena lee tambien las subcarpetas,
-- una por estacion). Todo como texto: nada se rechaza ni se transforma al entrar.
CREATE EXTERNAL TABLE bronze_siata (
    codigo     string,
    fecha_hora string,
    p1         string,
    p2         string,
    calidad    string
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES (
    'separatorChar' = ',',
    'quoteChar' = '"',
    'escapeChar' = '\\'
)
STORED AS TEXTFILE
LOCATION 's3://proyecto-integrador-accidentes/raw/siata/'
TBLPROPERTIES ('skip.header.line.count' = '1');

-- Sentencia 2: cuantas lecturas llegaron.
-- Esperado: 69399485 (es el conteo que ya verificamos en el computador).
SELECT count(*) AS lecturas FROM bronze_siata;

-- Sentencia 3: las primeras filas.
SELECT * FROM bronze_siata LIMIT 10;

-- Sentencia 4: cuantos archivos y cuantas estaciones hay.
-- Esperado: 1697 archivos y 20 estaciones.
SELECT count(DISTINCT "$path") AS archivos,
       count(DISTINCT codigo)  AS estaciones
FROM bronze_siata;

-- Sentencia 5: lecturas con -999 en p1 (dato faltante segun SIATA).
-- Esperado: la auditoria local conto 423812 lecturas con -999 (en p1 o p2),
-- asi que este numero debe ser menor o igual a ese.
SELECT count(*) AS lecturas_con_999_en_p1
FROM bronze_siata
WHERE trim(p1) = '-999' OR trim(p1) = '-999.0';
