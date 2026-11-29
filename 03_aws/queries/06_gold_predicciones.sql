-- Oro (gold): predicciones del modelo con lluvia (gradient boosting, el mismo que esta en S3 y detras de la API),
-- guardadas como Parquet en S3 y registradas en Athena para consultarlas con SQL.
-- Las genera 02_modelo/generar_predicciones_lluvia.py en el computador; se suben a
-- s3://proyecto-integrador-accidentes/gold/predicciones/ (carpetas version_modelo=v1/anio=2019/ ... ).
-- Solo estan los periodos que el modelo NO vio al entrenar: 2019 (prueba), 2020 (pandemia) y 2021 enero a junio.
-- En Athena elija el workgroup proyecto-lluvia y la base de datos proyecto_lluvia. Una sentencia a la vez.
-- Ejecutado el 26 nov en la cuenta del equipo: las sentencias 1, 2, 3 y 5 funcionaron (resultados en el README, Paso 15).

-- Sentencia 1: tabla sobre los archivos Parquet. Particionada por version del modelo y por anio:
-- cuando se publique un modelo nuevo (v2) sus predicciones entran como una particion mas, sin tocar las de v1.
CREATE EXTERNAL TABLE gold_predicciones (
    comuna_cod    int,
    fecha         date,
    hora          int,
    probabilidad  double,   -- probabilidad de al menos un accidente con victimas en esa comuna y hora
    alerta        int,      -- 1 si probabilidad >= umbral del modelo
    y_real        int,      -- 1 si hubo al menos un accidente con victimas (lo que ocurrio)
    periodo       string
)
PARTITIONED BY (version_modelo string, anio int)
STORED AS PARQUET
LOCATION 's3://proyecto-integrador-accidentes/gold/predicciones/';

-- Sentencia 2: registrar las particiones.
MSCK REPAIR TABLE gold_predicciones;

-- Sentencia 3: verificacion contra el computador. Debe dar lo mismo que imprimio el script
-- (y que quedo en resumen_predicciones_v1.json): filas, alertas, y_real, aciertos y suma_probabilidad por anio.
-- Resultado verificado el 26 nov (identico al computador): anio | filas | alertas | y_real | aciertos | suma_probabilidad
--   2019 | 153561 | 25781 | 19239 | 8019 | 17969.94
--   2020 | 153302 | 25856 | 15062 | 6066 | 17978.26
--   2021 |  76151 | 13259 |  7906 | 3313 |  9081.64
SELECT anio,
       count(*)                                              AS filas,
       sum(alerta)                                           AS alertas,
       sum(y_real)                                           AS y_real,
       sum(CASE WHEN alerta = 1 AND y_real = 1 THEN 1 ELSE 0 END) AS aciertos,
       round(sum(probabilidad), 2)                           AS suma_probabilidad
FROM gold_predicciones
WHERE version_modelo = 'v1'
GROUP BY anio
ORDER BY anio;

-- Sentencia 4: uso de negocio. Precision y cobertura (recall) de las alertas de 2019, por comuna.
SELECT comuna_cod,
       sum(alerta)                                                    AS alertas,
       sum(CASE WHEN alerta = 1 AND y_real = 1 THEN 1 ELSE 0 END)     AS aciertos,
       round(1.0 * sum(CASE WHEN alerta = 1 AND y_real = 1 THEN 1 ELSE 0 END) / nullif(sum(alerta), 0), 3) AS precision,
       round(1.0 * sum(CASE WHEN alerta = 1 AND y_real = 1 THEN 1 ELSE 0 END) / nullif(sum(y_real), 0), 3) AS recall
FROM gold_predicciones
WHERE version_modelo = 'v1' AND anio = 2019
GROUP BY comuna_cod
ORDER BY comuna_cod;

-- Sentencia 5: las predicciones junto con la lluvia de la grilla de oro (Iceberg). Probabilidad media del modelo y
-- tasa observada de horas con accidente, segun la lluvia de esa hora, en 2019. Es una asociacion, no una causa.
SELECT CASE WHEN g.lluvia_mm >= 5   THEN '3 fuerte (5 mm o mas)'
            WHEN g.lluvia_mm >= 0.1 THEN '2 lluvia (0.1 a 5 mm)'
            ELSE '1 sin lluvia' END                    AS lluvia_de_la_hora,
       count(*)                                        AS horas_comuna,
       round(avg(p.probabilidad), 4)                   AS probabilidad_media_modelo,
       round(avg(CAST(p.y_real AS double)), 4)         AS tasa_observada
FROM gold_predicciones p
JOIN gold_grilla_iceberg g
  ON g.comuna_cod = p.comuna_cod AND date(g.ts) = p.fecha AND g.hora = p.hora
WHERE p.version_modelo = 'v1' AND p.anio = 2019
GROUP BY 1
ORDER BY 1;
