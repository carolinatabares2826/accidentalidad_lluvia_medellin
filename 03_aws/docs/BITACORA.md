# Bitácora técnica de la arquitectura en AWS

Este es el **registro detallado** de cómo se construyó el pipeline, en el orden en que se hizo: incluye los problemas que aparecieron, cómo se diagnosticaron y se corrigieron, las decisiones tomadas y los pasos intermedios que luego se descartaron (por ejemplo, la copia temporal de archivos del computador a S3 que se usó solo para comparar). Sirve para responder preguntas del tipo «¿qué dificultades tuvieron y cómo las resolvieron?».

El documento limpio, pensado para leerlo o seguirlo paso a paso, es el [README](../README.md). **La numeración de los pasos de este archivo es la de la versión larga y no coincide con la del README.**

---

# Arquitectura en AWS: lluvia y accidentalidad vial en Medellín

Cada paso dice **qué se hace, por qué, cómo y qué resultado dio**.

> Regla del proyecto: los datos de SIATA son de uso restringido y **no** se redistribuyen. Viven en el bucket privado de S3 y en el repositorio privado del proyecto; si el repositorio se hiciera público, habría que quitarlos (README de la raíz, sección 7, punto 10).

---

## 1. Resumen

| Elemento | Valor |
|---|---|
| Región | us-east-1 (N. Virginia) |
| Bucket (lago de datos) | `proyecto-integrador-accidentes` (privado) |
| Base de datos (catálogo Glue / Athena) | `proyecto_lluvia` |
| Workgroup de Athena | `primary` (el de la cuenta), sin tope de datos escaneados; resultados en un bucket de S3 de la cuenta |
| Volumen de entrada | SIATA: 1.697 archivos CSV, 2.289.256.810 bytes, 69.399.485 lecturas, 20 estaciones. MEData: 1 CSV de incidentes |
| Tipo de procesamiento | Por lotes (los datos llegan en archivos, no en flujo continuo) |

**Por qué por lotes y sin cluster grande:** 2,2 GB y 69 M de filas caben en un job de Glue de pocos workers. No hay datos en tiempo real, así que no se necesita streaming.

## 2. Diagrama de la arquitectura

El diagrama de la arquitectura final, con los componentes que realmente se construyeron, está en la sección 2 del [README](../README.md#2-arquitectura).

## 3. Organización del bucket (zonas)

```
s3://proyecto-integrador-accidentes/
  raw/siata/<estacion>/...csv     bronze: datos de SIATA tal como llegaron (no se modifican)
  raw/accidentes/                 bronze: CSV original de MEData
  silver/                         datos limpios, Parquet, con tipos
  gold/                           grilla comuna x hora lista para el modelo (Parquet e Iceberg), predicciones del modelo y tabla de víctimas del tablero (`tablero_victimas/`)
  models/                         modelo versionado (`gb_lluvia/v1/`)
```

---

## 4. Pasos

### Paso 1: bucket de S3

- **Qué:** un bucket privado, que es el "disco" donde viven los datos.
- **Cómo:** consola de S3, Create bucket, nombre `proyecto-integrador-accidentes`, región us-east-1, Block all public access activado.
- **Esperado:** el bucket aparece en la lista de S3.
- **Resultado:** creado. Captura: `docs/capturas/01_bucket.png`

### Paso 2: workgroup de Athena y base de datos

- **Qué:** se usa el workgroup `primary` de Athena (el que trae la cuenta) y se crea la base de datos, que es el catálogo donde se registran las tablas.
- **Cómo:** Athena, Query editor, workgroup `primary`. Los resultados de las consultas se guardan en un bucket de S3 de la cuenta (pestaña *Query settings*); no se puso tope de datos escaneados. Luego en el editor:
  ```sql
  CREATE DATABASE proyecto_lluvia;
  ```
- **Esperado:** `proyecto_lluvia` aparece en la lista de bases de datos.
- **Resultado:** `proyecto_lluvia` aparece en la lista de bases de datos. Captura: `docs/capturas/02_athena.png`

### Paso 3: subir los datos originales a `raw/`

- **Qué:** SIATA y MEData tal como se descargaron, sin modificar. De aquí se puede reconstruir todo lo demás.
- **Cómo:** consola de S3, entrar a `raw/`, Upload, Add folder (`siata`) y el CSV de accidentes en `raw/accidentes/`.
- **Verificación (CloudShell):**
  ```bash
  aws s3 ls s3://proyecto-integrador-accidentes/raw/siata/ --recursive --summarize | tail -2
  ```
- **Esperado:** `Total Objects: 1697` y `Total Size: 2289256810`.
- **Resultado:** `Total Objects: 1697` y `Total Size: 2289256810`. Captura: `docs/capturas/03_raw.png`

### Paso 4: tabla bronze de SIATA

- **Qué:** una tabla de Athena sobre `raw/siata/`, con todas las columnas como texto, para ver los datos exactamente como llegaron. No copia nada.
- **Cómo:** ejecutar una sentencia a la vez de [`queries/01_bronze_siata.sql`](../queries/01_bronze_siata.sql).
- **Esperado:**

  | Sentencia | Esperado |
  |---|---|
  | 2 (conteo de lecturas) | 69.399.485 |
  | 4 (archivos y estaciones) | 1.697 archivos y 20 estaciones |
  | 5 (lecturas con -999 en p1) | menor o igual a 423.812 |

- **Resultado:** 69.399.485 lecturas, 1.697 archivos y 20 estaciones, que coinciden con los archivos subidos. Captura: `docs/capturas/04_bronze_siata.png`

### Paso 5: tabla bronze de accidentes (MEData)

- **Qué:** una tabla de Athena sobre `raw/accidentes/`, con las 19 columnas del CSV original como texto. No copia nada.
- **Hallazgo sobre el archivo:** `Mede_Victimas_inci.csv` tiene 1.048.317 filas, pero 812.474 están completamente vacías (relleno por el límite de filas de Excel). Solo 235.843 filas tienen datos (2014 a 2021). El bronze las conserva tal como llegaron; la limpieza las quita después (silver), igual que ya hace `preparar_accidentes.py`.
- **Limitación conocida del bronce (1 fila):** la línea 158.585 del CSV (choque del 1 de enero de 2019 en Robledo) trae una dirección hecha solo de comillas y barras invertidas. Python (módulo `csv` y pandas) la lee bien, como una sola dirección de 19 campos. El lector de CSV de Athena (OpenCSVSerDe) la separa mal y corre las columnas, de modo que esa fila cae en un año vacío y 2019 da 31.875 en vez de 31.876. Se probó cambiar el carácter de escape a comillas y el resultado no cambió. El total de filas sí coincide (1.048.317). Se deja así en el bronce, que conserva el archivo tal como llegó, y se corrige al pasar a silver leyendo el CSV con la regla estándar de comillas dobles (en Spark, la opción `escape` con comillas dobles).
- **Cómo:** ejecutar una sentencia a la vez de [`queries/02_bronze_accidentes.sql`](../queries/02_bronze_accidentes.sql).
- **Esperado:**

  | Sentencia | Esperado |
  |---|---|
  | 2 (filas totales) | 1.048.317 |
  | 3 (filas por año) | 235.843 con año: 2014 31.411; 2015 32.622; 2016 33.791; 2017 31.658; 2018 29.082; 2019 31.876; 2020 23.676; 2021 21.727. **Resultado obtenido:** igual, salvo 2019 con 31.875 y una fila aparte con año vacío (la fila de la limitación conocida) |
  | 4 (primeras filas con datos) | las columnas en su lugar; latitud y longitud completas; comuna como `04 - Aranjuez` |

- **Resultado:** el conteo por año coincide con lo esperado, salvo 2019 (31.875) y la fila aparte sin año que describe la limitación conocida.

### Paso 6: job de Glue (PySpark): lluvia de minuto a hora con la regla de calidad C

- **Qué:** convierte las 69 millones de lecturas por minuto en una fila por estación y hora, con la misma regla C que `01_preparacion_datos/lluvia_horaria.py`. Es el paso que de verdad necesita Spark.
- **Entrada y salida:** lee `raw/siata/`; escribe Parquet en `silver/lluvia_estacion_hora/` particionado por año. Script: [`glue/lluvia_estacion_hora.py`](../glue/lluvia_estacion_hora.py).
- **Cómo (consola):**
  1. **Rol de IAM.** IAM, Roles, Create role, servicio **Glue**. Adjuntar la política administrada `AWSGlueServiceRole` y crear una política en línea con acceso solo al bucket del proyecto:
     ```json
     {
       "Version": "2012-10-17",
       "Statement": [
         {"Effect": "Allow", "Action": ["s3:ListBucket"], "Resource": "arn:aws:s3:::proyecto-integrador-accidentes"},
         {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], "Resource": "arn:aws:s3:::proyecto-integrador-accidentes/*"}
       ]
     }
     ```
     Nombre del rol: `rol-glue-proyecto-lluvia`.
  2. **Crear el job.** Glue, ETL jobs, Script editor, motor **Spark**, Start fresh y pegar el script `lluvia_estacion_hora.py`. En Job details: nombre `lluvia_estacion_hora`, rol `rol-glue-proyecto-lluvia`, Glue 4.0, tipo de worker **G.1X**, número de workers **5**, reintentos **0**, timeout **30 minutos**. En Advanced properties, Job parameters: clave `--BUCKET`, valor `proyecto-integrador-accidentes`.
  3. **Ejecutar** (Run) y seguir el estado en la pestaña Runs.
- **Esperado:** el job termina en Succeeded y el registro del job (CloudWatch, `Output logs`) imprime `RESUMEN glue` con filas 1.172.697, estaciones 20, filas con dato de lluvia 1.106.723 y suma de mm 222.824,04, que son los valores calculados en el computador con `lluvia_horaria.py`.
- **Costo:** 5 workers G.1X por unos 10 a 15 minutos son del orden de 1 dólar (estimado antes de correrlo; el costo medido está en el Resultado de abajo). El timeout de 30 minutos evita que el job se quede corriendo.
- **Verificación en Athena:** [`queries/03_silver_lluvia_estacion_hora.sql`](../queries/03_silver_lluvia_estacion_hora.sql) (la sentencia 4 compara año por año).
- **Resultado:** terminó en Succeeded: 3 min 19 s, 5 DPU, 0,276 DPU-horas (unos 0,12 dólares a precio de lista; el cobro real se ve en Billing, con un día de retraso). La validación contra el computador está en el Paso 7. Captura: `docs/capturas/07_glue_run.png`.
- **Nota honesta:** este script se escribió sin poder ejecutarlo en el entorno de Claude (no hay Spark). Se da por bueno solo si el resumen y la verificación de Athena coinciden con los valores del computador.

### Paso 7: verificación de la salida de Glue (lluvia por estación y hora)

- **Qué:** una tabla de Athena sobre `silver/lluvia_estacion_hora/` y una comparación contra lo calculado en el computador con `lluvia_horaria.py`.
- **Cómo:** sentencias 1 a 3 de [`queries/03_silver_lluvia_estacion_hora.sql`](../queries/03_silver_lluvia_estacion_hora.sql).
- **Esperado:** filas 1.172.697; estaciones 20; filas con dato de lluvia 1.106.723; suma 222.824,04 mm.
- **Resultado:** **coincide exactamente** (1.172.697; 20; 1.106.723; 222.824,04). El job de Glue y el script local producen lo mismo. Ejecución del job: 3 min 19 s, 5 DPU, 0,276 DPU-horas, Succeeded. Capturas: `docs/capturas/07_glue_run.png`, `docs/capturas/08_silver_verificacion.png`.

### Paso 8: subir las salidas limpias a S3 (staging)

- **Qué:** tres archivos pequeños generados en el computador por `01_preparacion_datos`, que las capas siguientes necesitan. Solo se leen; no se modifican.
- **Cómo (consola de S3):**

  | Archivo | Carpeta en S3 |
  |---|---|
  | `01_preparacion_datos/salidas_accidentes/incidentes_limpio.csv.gz` | `silver_staging/incidentes/` |
  | `01_preparacion_datos/salidas_accidentes/grilla_comuna_hora.csv.gz` | `gold_staging/grilla/` |
  | `01_preparacion_datos/comuna_estaciones.csv` | `reference/comuna_estaciones/` |

- **Nota de diseño:** estos archivos **no son la fuente** de las capas siguientes. La plata de accidentes se construye desde el bronce en AWS (Paso 9); el CSV limpio y la grilla del computador se usan para **comparar** que AWS dio lo mismo. Solo `comuna_estaciones.csv` entra como dato de referencia.
- **Resultado:** los tres archivos se subieron y se usaron para comparar. **Tras validar silver y gold (25 nov, 22:35) se borraron `silver_staging/` y `gold_staging/` y la tabla de Athena `incidentes_csv`**, para que todo quede construido solo desde `raw/`. Se conserva `reference/comuna_estaciones/` (la única entrada de referencia: reconstruirla exigiría datos geoespaciales).

### Paso 9: plata de accidentes, construida desde el bronce (job de Glue 2)

- **Qué:** una tabla de accidentes limpios (una fila por accidente, con tipos, particionada por año), construida con un job de Glue (PySpark) que lee el CSV original de `raw/accidentes/` y repite los pasos de `preparar_accidentes.py`: quitar filas vacías y sin fecha u hora válidas, corregir coordenadas invertidas y anular las que caen fuera de Medellín, separar código y nombre de la comuna, y juntar las víctimas por radicado. Script: [`glue/accidentes_silver.py`](../glue/accidentes_silver.py).
- **Por qué Glue y no una consulta de Athena:** todo el procesamiento queda en jobs de Glue (uno por paso), Athena queda solo para consultar y verificar, y Step Functions los encadena directamente. Además, Spark lee el CSV con la regla estándar de comillas (`escape` con comillas dobles), así que la fila 158.585 que el lector de Athena parte mal (Paso 5) se lee bien aquí; y el desempate de víctimas de un mismo accidente usa el orden del archivo, como Python.
- **Cómo:** igual que el Paso 6: job `accidentes_silver`, mismo rol, 5 workers G.1X, timeout 30 minutos, parámetro `--BUCKET`. Luego, verificación con [`queries/04_silver_accidentes.sql`](../queries/04_silver_accidentes.sql) (la tabla de referencia `incidentes_csv` usa el CSV limpio del computador solo para comparar).
- **Esperado:** 189.101 accidentes; 235.833 víctimas; 1.939 muertos; 171.767 con comuna; por año 25.926; 26.145; 26.858; 25.262; 23.196; 25.283; 18.988; 17.443; y 0 diferencias contra el computador (sentencias 7 a 9).
- **Conciliación con el bronce (para el informe):** el CSV original tiene 235.843 filas con datos; 5 se descartan por no tener fecha u hora válidas y 5 más porque no tienen número de radicado, de modo que quedan 235.833 víctimas en 189.101 accidentes.
- **Resultado:** el job terminó en Succeeded en 1 min 47 s (5 DPU, 0,149 DPU-horas). Totales en Athena: **189.101 accidentes, 189.101 radicados, 235.833 víctimas, 1.939 muertos: coincide exactamente** con el cálculo local. Comparación accidente por accidente contra el CSV limpio del computador: 0 accidentes solo en AWS, 0 solo en el computador y **2 accidentes con comuna distinta** (de 189.101). Es una diferencia mínima y **su causa está confirmada**: son los accidentes 1644292 (2018-10-01, comuna 60 San Cristóbal en el computador) y 1662846 (2019-03-07, comuna 6 Doce de Octubre), cada uno con 2 víctimas; una de las filas trae comuna `Sin Inf` y la otra la comuna real. El script de Python usa `groupby(...).agg("first")`, que en pandas salta los vacíos y toma la primera comuna no vacía; el job de Spark toma la fila completa de la primera víctima, que en esos 2 casos tiene la comuna vacía. Por eso en AWS esos 2 accidentes quedan sin comuna y salen de la grilla (1 en 2018 y 1 en 2019). **Corrección (25 nov, 22:25):** se cambió el job para que cada columna tome el primer valor no vacío entre las víctimas (`first(..., ignorenulls=True)` en una ventana por radicado, igual que pandas) y se volvió a correr. Resultado en Athena: 189.101 accidentes, 235.833 víctimas, 1.939 muertos y **171.767 con comuna** (igual que el computador); la comparación accidente por accidente da **0 accidentes con comuna distinta**. Ahora la plata de accidentes es idéntica a la del computador. Captura: `docs/capturas/09_glue_accidentes.png`.

### Paso 10: job de Glue 3: grilla comuna x hora con lluvia (oro)

- **Qué:** construye la grilla (una fila por comuna y hora entre 2014-01-01 y 2021-09-30, con n_accidentes, y, calendario y festivos de Colombia) desde la plata de accidentes, y le une la lluvia de cada comuna (primera estación de su lista con dato, acumulados de 3, 6 y 24 horas, horas secas) desde la plata de lluvia. Es la tabla que usa el modelo.
- **Cómo:** igual que el Paso 6 (job 3), con el script [`glue/grilla_con_lluvia.py`](../glue/grilla_con_lluvia.py): nombre del job `grilla_con_lluvia`, mismo rol, 5 workers G.1X, timeout 30 minutos, parámetro `--BUCKET`. Salida en `gold/grilla_con_lluvia/`. Los festivos se calculan en el propio script (la función se comprobó contra la de `preparar_accidentes.py`: los mismos 142 días de 2014 a 2021).
- **Esperado (valores del computador, `data/procesado/grilla_con_lluvia.csv.gz`):** filas 1.426.320; comunas 21; suma de y 148.241; filas con dato de lluvia 1.416.848; suma de lluvia_mm 281.208,1; lluvia_3h 1.411.793 filas y suma 840.670,78; lluvia_6h 1.405.481 y 1.672.687,15; lluvia_24h 1.373.996 y 6.528.856,13; suma de horas_secas 42.480.473; suma de llueve 140.185. Puede haber diferencias mínimas (de a lo sumo unas pocas filas en y y en los conteos) por los 2 accidentes con comuna distinta del Paso 9.
- **Resultado:** el job terminó en Succeeded a la primera: 1 min 53 s, 5 DPU, 0,157 DPU-horas. Resumen impreso por el job contra el computador: **idénticos** filas (1.426.320), comunas (21), filas con dato de lluvia (1.416.848), suma de lluvia_mm (281.208,1), conteos de lluvia_3h/6h/24h (1.411.793; 1.405.481; 1.373.996), suma de lluvia_24h (6.528.856,13), suma de horas_secas (42.480.473) y suma de llueve (140.185). Toda la parte de lluvia (ventanas y horas secas) coincide exactamente. **Diferencias mínimas:** suma de y 148.239 contra 148.241 (2 menos, de 148.241) y las sumas de lluvia_3h y lluvia_6h difieren en 0,01 (840.670,79 contra .78 y 1.672.687,16 contra .15), que es redondeo por el orden de la suma de decimales. Lo de y es coherente con los 2 accidentes con comuna distinta del Paso 9 (causa confirmada en el Paso 9: esos 2 accidentes quedan sin comuna en AWS). **Segunda corrida (tras corregir el job 2):** suma de y por año igual al computador (2018: 18.315; 2019: 19.980), o sea suma de y **148.241 exacta**; filas, filas con dato de lluvia y mm por año iguales (salvo el redondeo de 0,01 en 2019)..

### Paso 11: oro en Iceberg

- **Qué:** la salida de Glue se registra en Athena y se convierte en una tabla Iceberg particionada por año, con una demostración opcional de versiones y viaje en el tiempo.
- **Cómo:** [`queries/05_gold_grilla_iceberg.sql`](../queries/05_gold_grilla_iceberg.sql).
- **Esperado:** los mismos totales del Paso 10, y por año los de la sentencia 4 del archivo.
- **Resultado:** la tabla `gold_grilla_parquet` (externa sobre la salida de Glue) y la tabla `gold_grilla_iceberg` (CTAS, Iceberg, partición por año) dan los mismos totales: 1.426.320 filas, 21 comunas, suma de y 148.239, 1.416.848 filas con dato de lluvia y 281.208,1 mm de lluvia. Por año coincide con el computador en filas, filas con dato de lluvia y mm (2019: 36.195,63 contra 36.195,64, redondeo); en y hay exactamente 2 de diferencia, **1 en 2018 (18.314 contra 18.315) y 1 en 2019 (19.979 contra 19.980)**. Son 2 de 148.241 celdas (0,001 %), producidas por los 2 accidentes sin comuna en AWS del Paso 9 (1644292 en 2018 y 1662846 en 2019). **Demostración de Iceberg (hecha el 25 nov):** la tabla tenía 1 versión (snapshot `4757819606052972213`, operación `append`); con `UPDATE` se cambió `festivo` de 1 a 0 en la celda comuna 1, 2019-01-01 00:00; la consulta actual dio 0 y `FOR VERSION AS OF 4757819606052972213` dio 1 (la versión original sigue disponible); después se devolvió el valor a 1 con otro `UPDATE`, así que la grilla quedó igual a la del computador. Esa tabla se borró y se volvió a crear (`DROP TABLE` y el mismo `CREATE TABLE ... AS SELECT`) desde la grilla corregida del Paso 10: dio los totales esperados (1.426.320 filas y suma de y 148.241). La demostración se puede repetir con las sentencias 7 a 9 del archivo SQL.

### Paso 12: orquestación con Step Functions

- **Qué:** una máquina de estados (Standard) `pipeline-lluvia-accidentes` que encadena los jobs de Glue: `lluvia_estacion_hora` y `accidentes_silver` corren **en paralelo** (no dependen entre sí) y, cuando terminan, corre `grilla_con_lluvia`. En el Paso 17 se agregó `tablero_victimas` como una tercera rama en paralelo. Cada tarea usa la integración `glue:startJobRun.sync`, así que Step Functions espera a que el job termine y falla si el job falla.
- **Cómo (consola):** Step Functions, Create state machine, Standard, vista Code con la definición de [`step_functions/pipeline_lluvia_accidentes.asl.json`](../step_functions/pipeline_lluvia_accidentes.asl.json), rol nuevo creado por la consola.
- **Resultado:** la ejecución terminó en **Succeeded** (la duración exacta se ve en la captura) y reconstruyó silver y gold desde `raw/`. Verificación posterior en Athena (las 3 tablas, idénticas al computador y a las corridas manuales): lluvia silver 1.172.697 filas, 1.106.723 con dato de lluvia, 222.824,04 mm; accidentes silver 189.101 accidentes, 171.767 con comuna, 235.833 víctimas; grilla oro 1.426.320 filas, 1.416.848 con dato de lluvia, suma de y 148.241. Captura: `docs/capturas/11_step_functions.png` (ejecución del 29 de noviembre con los cuatro jobs: *Succeeded* en 7 min 10 s).
- **No incluido:** Scheduler (cada ejecución se lanza a mano con Execute; los datos históricos no cambian) y el paso de Athena que recrea la tabla Iceberg (se hizo a mano en el Paso 11).

### Paso 13: modelo final con lluvia guardado y versionado en S3

- **Qué:** el modelo final del proyecto (gradient boosting con lluvia, el que eligió la búsqueda de hiperparámetros: 100 iteraciones, 31 hojas, tasa de aprendizaje 0,08), entrenado con 2014 a 2018 y probado en 2019, guardado como una versión (`v1`) con su ficha.
- **Cómo:** [`02_modelo/guardar_modelo_lluvia.py`](../../02_modelo/guardar_modelo_lluvia.py) (se corre en el computador: lee `data/procesado/grilla_con_lluvia.csv.gz` y deja 3 archivos en `02_modelo/modelo_lluvia/`; no modifica nada existente). Los 3 archivos (`modelo_gb_lluvia_v1.joblib`, `ficha_modelo_v1.json`, `ejemplos_prueba_v1.json`) se subieron por la consola a `s3://proyecto-integrador-accidentes/models/gb_lluvia/v1/`. Una versión nueva iría en `v2/` y la anterior queda intacta.
- **Resultado:** modelo de 168 KB, guardado con Python 3.11.3, scikit-learn 1.8.0, numpy 2.3.5 y joblib 1.5.3. PR-AUC 0,3215 en 2019 (0,2365 en 2020 y 0,2523 en 2021 enero a junio), umbral de decisión 0,203 (el del proyecto), en 2019: 25.781 alertas, precisión 0,311 y recall 0,4168. Se comprobó que el estimador solo (sin pandas) da las mismas probabilidades que el pipeline completo. El archivo guarda solo el estimador y el orden de las 12 columnas, para que quepa en una función Lambda.

### Paso 14: API del modelo (Lambda + API Gateway)

- **Qué:** el modelo publicado detrás de una dirección web. Una capa de Lambda con scikit-learn, una función que carga el modelo desde S3 y una API HTTP con dos rutas: `POST /predecir` (probabilidad de al menos un accidente con víctimas por comuna y hora, a partir de la comuna, la hora y la lluvia observada) y `GET /salud` (versión del modelo, umbral y métricas).
- **Capa:** `sklearn-1-8-0-py312` (scikit-learn 1.8.0, numpy 2.3.5, scipy 1.18.1, joblib 1.5.3), construida en CloudShell con `pip install --target` para Python 3.12 en Linux x86_64 (169 MB descomprimida, 52 MB en zip; límite de Lambda 250 MB). Como pasa de 50 MB, se subió a `lambda_layers/sklearn-1.8.0-py312.zip` y se publicó con `aws lambda publish-layer-version`. Se usa el runtime Python 3.12 porque las ruedas nuevas de numpy y scipy no funcionan en el Linux de Python 3.11 de Lambda; el archivo del modelo funciona igual con Python 3.11 y 3.12.
- **Función:** `api-modelo-accidentes`, Python 3.12, x86_64, 1.024 MB, timeout de 30 s, código en [`api/lambda_function.py`](../api/lambda_function.py). Permiso mínimo: política en línea `leer-modelo-s3` con `s3:GetObject` solo sobre `models/*`. Exige una clave en el encabezado `x-api-key` (variable de entorno `API_TOKEN`; no se guarda en el repo). Valida la entrada (campos obligatorios, comuna conocida, lluvia no negativa) y calcula las variables igual que el entrenamiento.
- **API:** HTTP API `api-accidentes` de API Gateway, rutas `POST /predecir` y `GET /salud` hacia la Lambda, etapa `$default` con despliegue automático. La URL de invocación no se publica en el repo.
- **Prueba funcional:** [`api/probar_api.py`](../api/probar_api.py), ejecutado en CloudShell contra la API real con 5 horas reales de 2019. Resultado: **todas las pruebas pasaron**: `GET /salud` con clave 200 (modelo v1, umbral 0,2035, PR-AUC 2019 0,3215); sin clave 401; las 5 probabilidades de la API **coinciden con las del modelo local** (por ejemplo, comuna 10 el 2019-02-20 a las 12:00: 0,442570 en los dos); una comuna inválida da 400 con mensaje claro. Tiempos: la primera llamada, con arranque en frío (carga scikit-learn y el modelo), tardó 8,9 s; una llamada con 5 registros, 0,04 s. Ejemplo de uso: misma comuna y hora, sin lluvia 0,443 y con lluvia fuerte 0,541 (asociación observada, no causa). Captura: `docs/capturas/12_api_prueba.png`.
- **Límites:** la API recibe la lluvia como dato; no está conectada a SIATA en tiempo real (el modelo usa lluvia observada, no pronosticada). La clave en el encabezado es una protección simple, no un sistema completo de autenticación.

### Paso 15: predicciones del modelo en una tabla de Athena

- **Qué:** las predicciones del modelo v1 para 2019, 2020 y enero a junio de 2021 (los periodos que el modelo no vio al entrenar; no se guardan las de 2014 a 2018 porque serían sobre datos de entrenamiento), guardadas como Parquet en S3 y registradas en Athena. Así los resultados del modelo se consultan con SQL y los puede usar el dashboard.
- **Cómo:** [`02_modelo/generar_predicciones_lluvia.py`](../../02_modelo/generar_predicciones_lluvia.py), en el computador: carga el modelo ya guardado (no reentrena), comprueba que las probabilidades de los 5 ejemplos de la API coinciden y que las alertas y aciertos coinciden con la ficha del modelo, y escribe un Parquet por año en `data/procesado/predicciones_lluvia/version_modelo=v1/anio=<año>/` (no modifica nada existente). La carpeta `version_modelo=v1/` se subió por la consola a `s3://proyecto-integrador-accidentes/gold/predicciones/`. La tabla `gold_predicciones` es externa y está particionada por `version_modelo` y `anio` (si se publica un modelo v2, sus predicciones entran como una partición más): [`queries/06_gold_predicciones.sql`](../queries/06_gold_predicciones.sql). Columnas: `comuna_cod`, `fecha`, `hora`, `probabilidad`, `alerta` (1 si la probabilidad llega al umbral 0,2035), `y_real` (1 si hubo al menos un accidente con víctimas en esa comuna y hora) y `periodo`; no lleva la lluvia, que está en la grilla de oro.
- **Resultado (26 nov):** 383.014 filas. Athena dio **exactamente** lo que calculó el computador (filas | alertas | y_real | aciertos | suma de probabilidad): 2019: 153.561 | 25.781 | 19.239 | 8.019 | 17.969,94; 2020: 153.302 | 25.856 | 15.062 | 6.066 | 17.978,26; 2021 (enero a junio): 76.151 | 13.259 | 7.906 | 3.313 | 9.081,64. Una consulta que une las predicciones con la lluvia de `gold_grilla_iceberg` (2019) dio: sin lluvia, 139.321 horas-comuna, probabilidad media 0,1173 y tasa observada 0,1254; lluvia de 0,1 a 5 mm, 12.814, 0,113 y 0,1231; lluvia de 5 mm o más, 1.426, 0,127 y 0,136. Los tres grupos suman 153.561, o sea que la unión no perdió ni duplicó filas. Lectura prudente: la tasa observada es algo mayor con lluvia fuerte, pero la diferencia es pequeña (el margen de error de la tasa del grupo de lluvia fuerte es de unos ±1,8 puntos y el 0,1254 de las horas secas cae dentro) y esta tabla no separa por hora del día ni por comuna; es una asociación observada, no una causa. El modelo queda unos 0,7 a 0,9 puntos por debajo de lo observado en los tres grupos. Captura: `docs/capturas/13_predicciones_athena.png`.
- **Límites:** hoy esta tabla se genera a mano en el computador y se sube por la consola. Una mejora posible es pasar la generación a un job de Glue, como cuarto paso de Step Functions, para que todo quede dentro de AWS; habría que contrastarla contra estos mismos números.

### Paso 16: el tablero consume la API (pestaña Simulador)

- **Qué:** el tablero de Streamlit tiene una pestaña **Simulador** que le pregunta al modelo publicado en AWS cuánto cambia la probabilidad de un accidente con víctimas según la comuna, el día, la hora y la lluvia (sin lluvia, ligera, fuerte o personalizada). Es el consumo del modelo desde el dashboard que pide el criterio 4.
- **Cómo:** carpeta [`04_dashboard`](../../04_dashboard) (el tablero del proyecto, con seis pestañas, entre ellas el Simulador). [`api_modelo.py`](../../04_dashboard/api_modelo.py) llama a `GET /salud` y `POST /predecir` con solo la librería estándar de Python (la clave va en el encabezado `x-api-key`) y traduce los errores a mensajes claros; [`pestanas/simulador.py`](../../04_dashboard/pestanas/simulador.py) arma la pantalla. Una sola llamada a la API trae los tres escenarios de lluvia para la misma comuna, día y hora, y el gráfico los compara contra el umbral de alerta. El modelo no corre en el tablero: se consulta por la API, así que cuando se publique una versión nueva (cambiando `MODEL_KEY` en la Lambda) el tablero la usa sin cambios. La dirección de la API (`API_URL`) y la clave (`API_TOKEN`) están en `04_dashboard/.streamlit/secrets.toml`, en el repositorio privado.
- **Resultado (26 nov):** probado en el computador del equipo con la API real: la primera prueba dio error 401 (clave mal escrita), y el tablero lo mostró con un mensaje claro en la pestaña, sin romper las otras cuatro; con la clave correcta la pestaña funciona sin error. Antes se había probado con una API simulada y un Streamlit simulado (clave ausente o mala, servidor caído, respuesta lenta y los tres escenarios). La primera consulta tarda unos 9 s (arranque en frío de la Lambda); las siguientes, una fracción de segundo.
- **Límites:** el modelo usa lluvia observada, no pronosticada; los escenarios de lluvia son ilustrativos; la pestaña no usa los filtros de la barra lateral. El tablero no consulta Athena: la pestaña Lluvia lee `datos/lluvia.json`, que genera `04_dashboard/preparar_lluvia.py` desde la grilla.

### Paso 17: la tabla de víctimas del tablero sale de AWS (29 nov)

- **Qué:** el tablero dejó de depender de un archivo suelto: la tabla de víctimas que alimenta sus gráficas (una fila por víctima) la construye un cuarto job de Glue desde `raw/`, queda en `gold/tablero_victimas/`, la Lambda la entrega por `GET /datos/victimas` y el tablero la descarga al arrancar. Si no hay clave, internet o la API falla, usa `04_dashboard/datos/victimas.csv.gz`, que es la misma tabla. Las gráficas y los textos no cambian.
- **Por qué un job nuevo:** la plata de accidentes (`silver_incidentes`) tiene una fila por accidente y sirve para el modelo; el tablero necesita una fila por víctima (tipo de víctima, sexo, edad, gravedad). Se hace con Python shell y no con Spark porque el CSV pesa 54 MB, y así se reutiliza el código de pandas de [`04_dashboard/preparar_datos.py`](../../04_dashboard/preparar_datos.py).
- **Decisión sobre las cifras (29 nov):** el tablero contaba 10 víctimas fallecidas más que el pipeline (189.111 accidentes, 235.843 víctimas y 1.949 muertos, frente a 189.101, 235.833 y 1.939): 5 sin número de radicado y 5 sin hora en `Hora` ni en `Hora_incidente`. Se decidió alinear el tablero con el pipeline: tanto `preparar_datos.py` como el job descartan esos 10 registros y, cuando `Hora` dice «Sin Inf», toman la hora de `Hora_incidente` (2 filas). Frente a la tabla anterior solo cambian esas 10 filas y la hora de 2; las gráficas se recalculan solas y varían unas décimas (por ejemplo, 8,3 pasa a 8,2 muertos por 1.000 víctimas y 2018 pasa de 23.199 a 23.196 accidentes).
- **Cómo (consola):**
  1. Job `tablero_victimas` con [`glue/tablero_victimas.py`](../glue/tablero_victimas.py): Script editor, motor **Python shell**, rol `rol-glue-proyecto-lluvia`, Python 3.9, 1 DPU, reintentos 0, timeout de 30 minutos y parámetro `--BUCKET`.
  2. IAM: la política `leer-modelo-s3` del rol de la Lambda pasa de `models/*` a `models/*` y `gold/tablero_victimas/*` (solo `s3:GetObject`).
  3. Lambda: código actualizado de [`api/lambda_function.py`](../api/lambda_function.py) con la ruta nueva. Responde `{"formato", "bytes", "sha256", "datos"}` con el archivo comprimido en base64 (2,2 MB, dentro del límite de 6 MB de respuesta), sin cargar el modelo y con la misma clave `x-api-key`.
  4. API Gateway: ruta `GET /datos/victimas` con una integración que ya existía hacia la Lambda (había dos integraciones con el mismo nombre; las dos apuntan a la misma función).
  5. Step Functions: el job entra como una tercera rama en paralelo; la máquina se actualizó con la nueva [definición](../step_functions/pipeline_lluvia_accidentes.asl.json).
  6. Tablero: `api_modelo.descargar_victimas()` y `datos.leer_victimas()` (AWS primero y archivo local de respaldo; `TABLERO_DATOS=local` fuerza el local; los avisos salen solo por la consola).
- **Pruebas antes de tocar AWS:** con una API y un Streamlit simulados se probaron la ruta (con y sin clave, archivo ausente) y el tablero (AWS bien, clave mala, sin configuración, servidor caído, huella dañada y modo local): en todos los casos el tablero cargó y la tabla era idéntica a la local.
- **Resultado:** las tres ejecuciones del job terminaron en *Succeeded* (31 s la primera y 19 s las otras dos, con 1 DPU). La última dio 235.833 víctimas, 189.101 accidentes y 1.939 muertos (los mismos de `silver_incidentes`) y descartó 10 registros. [`04_dashboard/verificar_datos_aws.py`](../../04_dashboard/verificar_datos_aws.py) comparó la tabla de AWS con la local: **idénticas**, con el mismo sha256 del texto, y el tablero arrancó con el aviso «víctimas leídas desde AWS». La ejecución completa de Step Functions con los cuatro jobs duró 7 min 10 s.
- **Límites:** el tablero necesita internet y la clave para leer de AWS; sin ellos usa el archivo local. Al borrar los recursos de AWS el tablero sigue funcionando con ese archivo; solo el Simulador deja de responder.

---

## 5. Bitácora de decisiones

| Fecha | Decisión | Por qué |
|---|---|---|
| 2026-11-22 | Crear los recursos a mano desde la consola, no con Serverless/Docker | Es como se hicieron los talleres del curso; se documenta cada paso aquí |
| 2026-11-22 | Mantener la lógica de la grilla fuera de AWS hasta definirla | Silver y gold se reconstruyen desde `raw/`; raw no cambia |
| 2026-11-22 | Mantener one-hot de hora y día (no codificación cíclica) | Probado: seno/coseno no mejora (ver `02_modelo/resultados_ciclica/`) |
| 2026-11-29 | Alinear el tablero con el pipeline: descartar los 10 registros sin radicado o sin hora | Que el tablero, el pipeline y el modelo cuenten lo mismo (189.101 accidentes, 235.833 víctimas, 1.939 muertos) |
| 2026-11-29 | La tabla de víctimas del tablero se construye con un job de Python shell, no de Spark | El CSV pesa 54 MB: Spark no aporta, y se reutiliza el código de pandas del tablero |
| 2026-11-29 | El tablero lee la tabla de AWS y usa el archivo local como respaldo | Que el tablero funcione sin internet, sin clave y después de borrar AWS; las dos tablas son idénticas (se comprueba con `verificar_datos_aws.py`) |

## 6. Cómo borrar todo al terminar

El orden para borrar los recursos (API, Lambda, Step Functions, Glue, Athena, S3, IAM y CloudWatch) está en la sección 9 del [README](../README.md#9-cómo-borrar-todo-al-terminar).
