# Pipeline en AWS: lluvia y accidentalidad vial en Medellín

Este documento explica **qué se construyó en AWS, por qué y cómo repetirlo**, paso a paso. Cada paso dice qué se hace, para qué sirve, cómo se hace y qué resultado debe dar.
Los resultados son los que se obtuvieron y se comprobaron contra el cálculo hecho en el computador con los scripts de Python del proyecto.
El registro detallado de decisiones y problemas está en [`docs/BITACORA.md`](docs/BITACORA.md).

> Los datos del SIATA no se redistribuyen: en AWS viven en un bucket privado.

---

## 1. Qué hace este pipeline y para qué

El proyecto estudia si la lluvia se asocia con más accidentes viales en Medellín. Para eso cruza dos fuentes:

| Fuente | Contenido | Volumen |
|---|---|---|
| Accidentes (MEData, Alcaldía de Medellín) | Víctimas de incidentes viales, enero de 2014 a septiembre de 2021 | 1 CSV; 235.843 víctimas |
| Lluvia (SIATA) | Lecturas de pluviómetros cada pocos minutos, 20 estaciones | 1.697 CSV; 2.289.256.810 bytes (2,3 GB); 69.399.485 lecturas |

El pipeline toma los CSV originales, los limpia y los une con Spark, deja una tabla comuna x hora lista para modelar, guarda el modelo entrenado, lo publica en una API,
guarda sus predicciones en una tabla que se consulta con SQL y las muestra en un tablero, que además lee de AWS la tabla de víctimas de sus gráficas.

**Tipo de procesamiento: por lotes.** Los datos son históricos y llegan en archivos, no en un flujo continuo, así que no se necesita streaming. El paso pesado (69 millones de lecturas) se hace con Spark, que lee todos los archivos en paralelo.

## 2. Arquitectura

```mermaid
flowchart LR
    SIATA["SIATA<br/>lluvia por minuto"] --> RAW
    MEDATA["MEData<br/>accidentes"] --> RAW
    RAW["S3 raw/<br/>CSV originales"] --> J1["Glue job 1<br/>lluvia por estación y hora"]
    RAW --> J2["Glue job 2<br/>accidentes limpios"]
    RAW --> J4["Glue job 4 (Python shell)<br/>tabla de víctimas del tablero"]
    J1 --> SIL["S3 silver/<br/>Parquet"]
    J2 --> SIL
    SIL --> J3["Glue job 3<br/>grilla comuna x hora con lluvia"]
    J3 --> GOLD["S3 gold/<br/>Parquet e Iceberg"]
    J4 --> GOLD
    SF["Step Functions<br/>orquesta los 4 jobs"] -.-> J1
    SF -.-> J2
    SF -.-> J3
    SF -.-> J4
    RAW --> ATH
    SIL --> ATH
    GOLD --> ATH["Athena<br/>consultas SQL y catálogo"]
    ENT["Entrenamiento en el computador<br/>con la grilla local, idéntica a gold"] --> MOD["S3 models/<br/>modelo versionado"]
    MOD --> LAM["Lambda<br/>api-modelo-accidentes"]
    GOLD --> LAM
    LAM --> API["API Gateway<br/>POST /predecir, GET /salud<br/>y GET /datos/victimas"]
    API --> DASH["Tablero Streamlit<br/>datos de las gráficas y Simulador"]
    ENT --> PRED["S3 gold/predicciones/<br/>Parquet"]
    PRED --> ATH
```

| Componente | Qué hace aquí | Por qué se eligió |
|---|---|---|
| **S3, por zonas** (`raw/`, `silver/`, `gold/`, `models/`) | Guarda todos los datos | Almacenamiento duradero y barato. Separar el dato original (`raw`), el limpio (`silver`) y el listo para modelar (`gold`) permite reconstruir todo desde `raw`, que nunca se modifica |
| **Parquet particionado por año** | Formato de `silver` y `gold` | Es columnar y comprimido: Athena y Spark leen solo las columnas y los años que necesitan, en vez del archivo completo |
| **Athena + catálogo de Glue** | Consultas SQL sobre S3 y registro de tablas | No hay servidores que administrar y se paga por los datos que escanea cada consulta; sirve para explorar y para verificar cada capa |
| **Glue** | Cuatro jobs de procesamiento: tres de PySpark y uno de Python shell (la tabla de víctimas del tablero, un CSV de 54 MB que no necesita Spark) | Procesamiento sin administrar servidores; el de Spark es distribuido y escala agregando workers si los datos crecen |
| **Step Functions** | Encadena los jobs | Ejecuta en paralelo los que no dependen entre sí, espera a que cada uno termine y se detiene si alguno falla |
| **Iceberg** | Formato de la tabla de oro | Guarda versiones de la tabla: permite corregir una celda con `UPDATE` y consultar cómo era antes |
| **Lambda + API Gateway** | Publican el modelo y entregan la tabla de víctimas del tablero | Servir sin servidor: se paga solo cuando alguien lo consulta |

## 3. Organización del bucket

```
s3://proyecto-integrador-accidentes/
  raw/siata/<estacion>/...csv                 SIATA tal como llegó (no se modifica)
  raw/accidentes/Mede_Victimas_inci.csv       MEData tal como llegó (no se modifica)
  reference/comuna_estaciones/                estaciones de lluvia de cada comuna (dato de referencia)
  silver/lluvia_estacion_hora/anio=<año>/     lluvia por estación y hora (Parquet)
  silver/incidentes/anio=<año>/               accidentes limpios (Parquet)
  gold/grilla_con_lluvia/anio=<año>/          grilla comuna x hora con lluvia (Parquet)
  gold/grilla_iceberg/                        la misma grilla como tabla Iceberg
  gold/predicciones/version_modelo=v1/anio=<año>/   predicciones del modelo (Parquet)
  gold/tablero_victimas/                      tabla de víctimas del tablero (CSV comprimido) y su resumen
  models/gb_lluvia/v1/                        modelo versionado y su ficha
  lambda_layers/                              capa de Lambda con scikit-learn
```

## 4. Antes de empezar

- Una cuenta de AWS y la región **us-east-1 (N. Virginia)**.
- Los datos originales descargados: los CSV del SIATA, `Mede_Victimas_inci.csv` de MEData y el archivo `01_preparacion_datos/comuna_estaciones.csv` (estaciones de cada comuna) de este repositorio.
- En el computador: Python 3.11 con `pandas`, `numpy`, `scikit-learn`, `joblib` y `pyarrow`, y los archivos de `data/procesado/` que genera el proyecto.
- Nombres que usa esta guía: bucket `proyecto-integrador-accidentes`, base de datos `proyecto_lluvia`, workgroup de Athena `primary` (el que trae la cuenta), rol de Glue `rol-glue-proyecto-lluvia`.

---

## 5. Paso a paso

### Paso 1: bucket de S3

- **Qué:** un bucket privado, que es el "disco" donde viven los datos.
- **Por qué:** S3 guarda los archivos de forma duradera y barata. Es privado porque los datos del SIATA no se redistribuyen.
- **Cómo:** consola de S3 → Create bucket → nombre `proyecto-integrador-accidentes`, región us-east-1, con *Block all public access* activado.
- **Resultado:** el bucket aparece en la lista de S3.

![Bucket de S3](docs/capturas/01_bucket.png)

### Paso 2: workgroup de Athena y base de datos

- **Qué:** usar el workgroup `primary` de Athena y crear una base de datos donde se registran las tablas.
- **Por qué:** el workgroup es el espacio donde Athena ejecuta las consultas. Usamos el que viene por defecto (`primary`), sin tope de datos escaneados: Athena cobra por datos escaneados, pero las consultas de este proyecto leen pocos megabytes. Los resultados de cada consulta se guardan en un bucket de S3 de la cuenta. La base de datos es el catálogo que le dice a Athena qué tablas hay y dónde están los archivos.
- **Cómo:** Athena → *Query editor* con el workgroup `primary`. La carpeta de resultados se ve y se cambia en la pestaña *Query settings* (campo *Query result location*). Luego, en el editor:
  ```sql
  CREATE DATABASE proyecto_lluvia;
  ```
- **Resultado:** `proyecto_lluvia` aparece en la lista de bases de datos.

![Athena](docs/capturas/02_athena.png)

### Paso 3: subir los datos originales y el archivo de referencia

- **Qué:** los datos del SIATA y de MEData, sin modificar, más el archivo con las estaciones de cada comuna.
- **Por qué:** `raw/` es la fuente de verdad: todo lo demás se puede reconstruir desde aquí. El archivo de referencia dice qué estaciones de lluvia corresponden a cada comuna (la primera de la lista es la principal); reconstruirlo exigiría datos geográficos que no están en el proyecto.
- **Cómo:** consola de S3 → carpeta `raw/` → Upload → Add folder `siata`, y `Mede_Victimas_inci.csv` en `raw/accidentes/`. El archivo `01_preparacion_datos/comuna_estaciones.csv` va en `reference/comuna_estaciones/`.
- **Verificación (CloudShell):**
  ```bash
  aws s3 ls s3://proyecto-integrador-accidentes/raw/siata/ --recursive --summarize | tail -2
  ```
- **Resultado:** `Total Objects: 1697` y `Total Size: 2289256810`.

![Datos originales en raw/](docs/capturas/03_raw.png)

### Paso 4: tabla bronze del SIATA

- **Qué:** una tabla de Athena sobre `raw/siata/`, con todas las columnas como texto. No copia ni mueve nada.
- **Por qué:** permite ver los datos exactamente como llegaron y contarlos con SQL antes de transformarlos. Todo como texto para que ninguna fila se rechace al entrar.
- **Cómo:** ejecutar, una sentencia a la vez, [`queries/01_bronze_siata.sql`](queries/01_bronze_siata.sql).
- **Resultado:** 69.399.485 lecturas, 1.697 archivos y 20 estaciones, que coinciden con los archivos subidos.

![Bronze del SIATA](docs/capturas/04_bronze_siata.png)

### Paso 5: tabla bronze de accidentes

- **Qué:** una tabla de Athena sobre `raw/accidentes/`, con las 19 columnas del CSV original como texto.
- **Por qué:** igual que el paso anterior: ver el archivo tal como llegó. Aquí se ve que `Mede_Victimas_inci.csv` tiene 1.048.317 filas pero solo 235.843 traen datos; las otras 812.474 están completamente vacías (relleno de la exportación a Excel). El bronce las conserva y la limpieza las quita después.
- **Cómo:** ejecutar, una sentencia a la vez, [`queries/02_bronze_accidentes.sql`](queries/02_bronze_accidentes.sql).
- **Resultado:** 1.048.317 filas en total y 235.843 con año: 2014: 31.411; 2015: 32.622; 2016: 33.791; 2017: 31.658; 2018: 29.082; 2019: 31.875; 2020: 23.676; 2021: 21.727. Una fila de 2019 (una dirección hecha solo de comillas y barras) la lee corrida el lector de CSV de Athena y queda en una fila aparte sin año; por eso 2019 muestra 31.875 y no 31.876. El paso siguiente (Spark) la lee bien.

![Tabla bronze de accidentes: filas por año](docs/capturas/05_bronze_accidentes.png)

### Paso 6: rol de IAM para Glue

- **Qué:** el rol con el que corren los jobs de Glue.
- **Por qué:** permiso mínimo: solo puede usar el bucket del proyecto.
- **Cómo:** IAM → Roles → Create role → servicio **Glue**. Se adjunta la política administrada `AWSGlueServiceRole` y una política en línea con acceso solo al bucket:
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
- **Resultado:** el rol aparece en la lista de roles y se puede elegir al crear los jobs.

![Rol de IAM de Glue: política administrada y política en línea](docs/capturas/06_rol_iam_glue.png)

### Cómo se crea cada job de Glue (pasos 7, 8 y 9)

Los tres jobs se crean igual; solo cambia el script:

1. Glue → ETL jobs → *Script editor*, motor **Spark**, *Start fresh*, y se pega el script (Glue lo guarda junto con el job).
2. En *Job details*: nombre del job, rol `rol-glue-proyecto-lluvia`, **Glue 4.0**, tipo de worker **G.1X**, **5 workers**, reintentos **0** y timeout de **30 minutos** (evita que un job se quede corriendo y cobrando).
3. En *Advanced properties → Job parameters*: clave `--BUCKET`, valor `proyecto-integrador-accidentes`.
4. *Run*, y se sigue el estado en la pestaña *Runs*. El job imprime al final una línea `RESUMEN glue` con sus totales (en CloudWatch, *Output logs*).

### Paso 7: job 1, lluvia de minuto a hora por estación

- **Qué:** convierte las 69 millones de lecturas por minuto en una fila por estación y hora, aplicando la regla de calidad C que eligió el equipo (la misma de `01_preparacion_datos/lluvia_horaria.py`).
- **Por qué:** es el paso que de verdad necesita procesamiento distribuido: Spark lee los 1.697 archivos en paralelo. Reduce el volumen de 69 millones de filas a 1,2 millones.
- **Cómo:** job `lluvia_estacion_hora` con el script [`glue/lluvia_estacion_hora.py`](glue/lluvia_estacion_hora.py). Lee `raw/siata/` y escribe Parquet particionado por año en `silver/lluvia_estacion_hora/`. Después se crea la tabla de Athena y se verifica con [`queries/03_silver_lluvia_estacion_hora.sql`](queries/03_silver_lluvia_estacion_hora.sql).
- **Resultado:** terminó en *Succeeded* en 3 min 19 s con 5 DPU (0,276 DPU-horas). Totales idénticos a los del computador: 1.172.697 filas, 20 estaciones, 1.106.723 filas con dato de lluvia y 222.824,04 mm.

![Ejecución del job 1](docs/capturas/07_glue_run.png)
![Verificación en Athena](docs/capturas/08_silver_verificacion.png)

### Paso 8: job 2, accidentes limpios

- **Qué:** una tabla de accidentes limpios, una fila por accidente, con tipos de dato y particionada por año. Lee el CSV original y repite los pasos de `01_preparacion_datos/preparar_accidentes.py`: quita las filas vacías y las que no tienen fecha u hora válidas, corrige las coordenadas invertidas y anula las que caen fuera de Medellín, separa el código y el nombre de la comuna, y junta las víctimas de un mismo accidente (mismo radicado). Para cada accidente toma, columna por columna, el primer valor no vacío entre sus víctimas.
- **Por qué un job de Glue:** todo el procesamiento queda en jobs de Spark que Step Functions puede encadenar, y Athena queda solo para consultar y verificar. Además, Spark lee el CSV con la regla estándar de comillas dobles, así que no tiene el problema de lectura del Paso 5.
- **Cómo:** job `accidentes_silver` con el script [`glue/accidentes_silver.py`](glue/accidentes_silver.py). Lee `raw/accidentes/` y escribe `silver/incidentes/` particionado por año. La tabla de Athena y la verificación están en [`queries/04_silver_accidentes.sql`](queries/04_silver_accidentes.sql).
- **Resultado:** *Succeeded* en 1 min 47 s con 5 DPU (0,149 DPU-horas). Totales idénticos a los del computador, accidente por accidente: 189.101 accidentes, 235.833 víctimas, 1.939 muertos y 171.767 accidentes con comuna. Conciliación con el bronce: de las 235.843 filas con datos, 5 se descartan por no tener fecha u hora válidas y 5 por no tener número de radicado. Por año: 25.926; 26.145; 26.858; 25.262; 23.196; 25.283; 18.988; 17.443 (2014 a 2021).

![Ejecución del job 2](docs/capturas/09_glue_accidentes.png)

### Paso 9: job 3, grilla comuna x hora con lluvia

- **Qué:** construye la grilla con una fila por comuna y hora entre 2014-01-01 y 2021-09-30, con el número de accidentes, la variable `y` (1 si hubo al menos un accidente con víctimas), el calendario y los festivos de Colombia. A cada fila le une la lluvia de la comuna: la de la primera estación de su lista que tenga dato, los acumulados de 3, 6 y 24 horas y las horas secas. Es la tabla que usa el modelo.
- **Por qué:** junta las dos fuentes en una sola tabla donde cada fila es lo que el modelo necesita: qué pasó en una comuna y una hora, y cuánto llovió.
- **Cómo:** job `grilla_con_lluvia` con el script [`glue/grilla_con_lluvia.py`](glue/grilla_con_lluvia.py). Lee `silver/lluvia_estacion_hora/`, `silver/incidentes/` y `reference/comuna_estaciones/`, y escribe `gold/grilla_con_lluvia/` particionado por año. Los festivos se calculan en el propio script (los mismos 142 días de 2014 a 2021 que calcula `preparar_accidentes.py`).
- **Resultado:** *Succeeded* en 1 min 52 s con 5 DPU (0,156 DPU-horas). Idéntico al computador: 1.426.320 filas, 21 comunas, suma de `y` 148.241, 1.416.848 filas con dato de lluvia, 281.208,1 mm de lluvia y 42.480.473 horas secas en total. La suma de `y` por año también coincide: 2014: 20.270; 2015: 20.461; 2016: 21.057; 2017: 19.841; 2018: 18.315; 2019: 19.980; 2020: 15.738; 2021: 12.579.

![Ejecución del job 3](docs/capturas/09_glue_grilla.png)

### Paso 10: tablas de oro (Parquet e Iceberg)

- **Qué:** la salida del job 3 se registra en Athena como tabla externa y luego se convierte en una tabla **Iceberg** particionada por año.
- **Por qué:** la tabla externa lee los archivos tal como los dejó Spark. Iceberg guarda además un historial de versiones: permite corregir datos con `UPDATE` y volver a consultar la versión anterior, algo que un archivo Parquet suelto no ofrece.
- **Cómo:** [`queries/05_gold_grilla_iceberg.sql`](queries/05_gold_grilla_iceberg.sql), una sentencia a la vez: crear `gold_grilla_parquet`, registrar las particiones con `MSCK REPAIR TABLE`, verificar totales y crear `gold_grilla_iceberg` con `CREATE TABLE ... AS SELECT`.
- **Resultado:** las dos tablas dan los mismos totales del paso anterior. Demostración opcional de versiones (sentencias 7 a 9 del archivo): la tabla tenía una versión; con `UPDATE` se cambió el valor de `festivo` en una celda (comuna 1, 2019-01-01 00:00), la consulta actual mostró el valor nuevo, `FOR VERSION AS OF` mostró el original, y después se devolvió el valor a su estado inicial.

![Totales de la tabla Iceberg en Athena](docs/capturas/10_gold_iceberg.png)

### Paso 11: orquestación con Step Functions

- **Qué:** una máquina de estados *Standard* llamada `pipeline-lluvia-accidentes` que encadena los cuatro jobs: `lluvia_estacion_hora`, `accidentes_silver` y `tablero_victimas` (paso 16) corren **en paralelo** (no dependen entre sí: solo leen `raw/`) y, cuando los tres terminan, corre `grilla_con_lluvia`.
- **Por qué:** una sola ejecución reconstruye `silver` y `gold` (incluida la tabla de víctimas del tablero) desde `raw/`, sin lanzar los jobs a mano ni vigilar cuándo termina cada uno. Cada tarea usa la integración `glue:startJobRun.sync`: Step Functions espera a que el job termine y falla si el job falla.
- **Cómo:** Step Functions → Create state machine → *Standard* → vista *Code* con la definición de [`step_functions/pipeline_lluvia_accidentes.asl.json`](step_functions/pipeline_lluvia_accidentes.asl.json) y un rol nuevo creado por la consola. Se lanza con *Start execution*. La definición incluye el job del paso 16, así que conviene crear la máquina cuando ya existen los cuatro jobs.
- **Resultado:** la ejecución termina en *Succeeded* (7 min 10 s de punta a punta) y las salidas dan los mismos totales de los pasos 7, 8, 9 y 16.

![Ejecución de Step Functions](docs/capturas/11_step_functions.png)

### Paso 12: guardar el modelo versionado en S3

- **Qué:** el modelo final del proyecto (gradient boosting con lluvia: 100 iteraciones, 31 hojas, tasa de aprendizaje 0,08, los hiperparámetros que eligió la búsqueda con validación cruzada temporal), entrenado con 2014 a 2018 y probado en 2019, guardado como la versión `v1` junto con su ficha.
- **Por qué:** un modelo guardado con versión se puede publicar, comparar y reemplazar sin perder el anterior: una versión nueva va en `v2/` y `v1/` queda intacta. El archivo guarda solo el estimador y el orden de sus 12 columnas, sin pandas, para que quepa en una función Lambda.
- **Cómo:** en el computador, desde la carpeta del proyecto:
  ```
  python 02_modelo/guardar_modelo_lluvia.py --grilla data/procesado/grilla_con_lluvia.csv.gz --version v1
  ```
  El script ([`02_modelo/guardar_modelo_lluvia.py`](../02_modelo/guardar_modelo_lluvia.py)) deja en `02_modelo/modelo_lluvia/` tres archivos: `modelo_gb_lluvia_v1.joblib`, `ficha_modelo_v1.json` (versión, umbral, métricas, librerías) y `ejemplos_prueba_v1.json` (cinco horas reales de 2019 con la probabilidad esperada). Se suben por la consola a `s3://proyecto-integrador-accidentes/models/gb_lluvia/v1/`.
- **Resultado:** modelo de 168 KB, guardado con Python 3.11.3, scikit-learn 1.8.0, numpy 2.3.5 y joblib 1.5.3. PR-AUC 0,3215 en 2019 (0,2365 en 2020 y 0,2523 en enero a junio de 2021) y umbral de decisión 0,203. En 2019: 25.781 alertas, precisión 0,311 y recall 0,4168. El script comprueba que el estimador solo da las mismas probabilidades que el pipeline completo.

![Modelo versionado en S3: models/gb_lluvia/v1/](docs/capturas/12_modelo_s3.png)

### Paso 13: publicar el modelo en una API (Lambda + API Gateway)

- **Qué:** el modelo detrás de una dirección web con dos rutas: `POST /predecir` (probabilidad de al menos un accidente con víctimas en una comuna y hora, a partir de la comuna, la fecha y hora, y la lluvia observada) y `GET /salud` (versión del modelo, umbral y métricas). Una tercera ruta, `GET /datos/victimas` (paso 16), entrega la tabla de víctimas del tablero.
- **Por qué:** así el tablero, o cualquier otro programa, usa el modelo sin tener scikit-learn ni el archivo del modelo. Con Lambda se paga solo cuando alguien lo consulta, y cambiar de versión es cambiar una variable de entorno (`MODEL_KEY`).
- **Cómo (consola y CloudShell):**
  1. **Capa de Lambda** `sklearn-1-8-0-py312` con scikit-learn 1.8.0, numpy 2.3.5, scipy 1.18.1 y joblib 1.5.3. Se construye en CloudShell con `pip install --target` usando las versiones para Linux x86_64 y Python 3.12 (`--platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 --python-version 3.12 --implementation cp --only-binary=:all:`): 169 MB descomprimida y 52 MB en zip (límite de Lambda: 250 MB descomprimida). Como el zip pasa de 50 MB, se sube a `lambda_layers/` en S3 y se publica con `aws lambda publish-layer-version`. Se usa Python 3.12 porque las versiones recientes de numpy y scipy no funcionan en el Linux del runtime de Python 3.11.
  2. **Función** `api-modelo-accidentes`: Python 3.12, x86_64, 1.024 MB de memoria, timeout de 30 s, con la capa anterior y el código de [`api/lambda_function.py`](api/lambda_function.py). Permiso mínimo: una política en línea `leer-modelo-s3` con `s3:GetObject` sobre `models/*` y, desde el paso 16, también sobre `gold/tablero_victimas/*`. La variable de entorno `API_TOKEN` guarda la clave que debe llegar en el encabezado `x-api-key`; la clave no se guarda en el repositorio. La función valida la entrada (campos obligatorios, comuna conocida, lluvia no negativa) y calcula las variables igual que el entrenamiento.
  3. **API** `api-accidentes`: API Gateway → HTTP API, integración con la función, rutas `POST /predecir` y `GET /salud` (el paso 16 suma `GET /datos/victimas`), etapa `$default` con despliegue automático.
  4. **Prueba funcional:** [`api/probar_api.py`](api/probar_api.py), que se ejecuta en CloudShell con las variables de entorno `API_URL` (dirección base de la API) y `API_TOKEN`.
- **Resultado:** la prueba funcional pasó completa con la API real: `GET /salud` con clave responde 200 (modelo v1, umbral 0,2035); sin clave responde 401; las 5 probabilidades de la API coinciden con las del modelo local (por ejemplo, comuna 10 el 2019-02-20 a las 12:00: 0,442570 en los dos); una comuna inválida responde 400 con un mensaje claro. Tiempos: la primera llamada tarda unos 8,9 s (arranque en frío: carga scikit-learn y el modelo) y las siguientes unos 0,04 s. Ejemplo de uso: la misma comuna y hora dan 0,443 sin lluvia y 0,541 con lluvia fuerte (una asociación observada, no una causa).

![Prueba funcional de la API](docs/capturas/12_api_prueba.png)

### Paso 14: predicciones del modelo en una tabla de Athena

- **Qué:** las predicciones del modelo v1 para 2019, 2020 y enero a junio de 2021, guardadas como Parquet en S3 y registradas en Athena.
- **Por qué:** los resultados del modelo quedan en el motor SQL: se pueden consultar, cruzar con la lluvia y usar desde el tablero. Solo están los periodos que el modelo no vio al entrenar; las de 2014 a 2018 no se guardan porque serían predicciones sobre los mismos datos de entrenamiento. La tabla se particiona por versión del modelo y por año: cuando se publique `v2`, sus predicciones entran como una partición más sin tocar las de `v1`.
- **Cómo:**
  1. En el computador: `python 02_modelo/generar_predicciones_lluvia.py --grilla data/procesado/grilla_con_lluvia.csv.gz --version v1` ([`02_modelo/generar_predicciones_lluvia.py`](../02_modelo/generar_predicciones_lluvia.py)). Carga el modelo ya guardado (no reentrena), comprueba que las probabilidades de los 5 ejemplos de la API coinciden y que las alertas y los aciertos coinciden con la ficha del modelo, y escribe un Parquet por año en `data/procesado/predicciones_lluvia/version_modelo=v1/anio=<año>/`.
  2. Se sube la carpeta `version_modelo=v1/` por la consola a `s3://proyecto-integrador-accidentes/gold/predicciones/`.
  3. En Athena, [`queries/06_gold_predicciones.sql`](queries/06_gold_predicciones.sql), una sentencia a la vez: crear la tabla externa `gold_predicciones` (columnas `comuna_cod`, `fecha`, `hora`, `probabilidad`, `alerta`, `y_real`, `periodo`), registrar las particiones, verificar y consultar.
- **Resultado:** 383.014 filas. Athena dio exactamente lo que calculó el computador (filas | alertas | y_real | aciertos | suma de probabilidad): 2019: 153.561 | 25.781 | 19.239 | 8.019 | 17.969,94; 2020: 153.302 | 25.856 | 15.062 | 6.066 | 17.978,26; 2021 (enero a junio): 76.151 | 13.259 | 7.906 | 3.313 | 9.081,64.
  Una consulta que une las predicciones con la lluvia de `gold_grilla_iceberg` (2019) muestra, según la lluvia de la hora, la probabilidad media del modelo y la tasa observada de horas con accidente:

  | Lluvia de la hora | Horas-comuna | Probabilidad media del modelo | Tasa observada |
  |---|---|---|---|
  | Sin lluvia | 139.321 | 0,1173 | 0,1254 |
  | 0,1 a 5 mm | 12.814 | 0,1130 | 0,1231 |
  | 5 mm o más | 1.426 | 0,1270 | 0,1360 |

  Los tres grupos suman 153.561, todas las filas de 2019. Lectura: la tasa observada es algo mayor con lluvia fuerte y el modelo sigue el mismo patrón, pero la diferencia es pequeña (el margen de error de la tasa del grupo de lluvia fuerte es de unos ±1,8 puntos y el 0,1254 de las horas secas cae dentro) y la tabla no separa por hora del día ni por comuna. Es una asociación observada, no una causa.

![Verificación de las predicciones en Athena](docs/capturas/13_predicciones_athena.png)
![Predicciones y lluvia en Athena](docs/capturas/14_predicciones_lluvia_athena.png)

### Paso 15: el tablero consume la API

- **Qué:** el tablero de Streamlit tiene una pestaña **Simulador** que le pregunta al modelo publicado en AWS cuánto cambia la probabilidad de un accidente con víctimas según la comuna, el día, la hora y la lluvia (sin lluvia, ligera, fuerte o personalizada).
- **Por qué:** es el consumo del modelo desde un dashboard: el modelo no corre en el tablero, se consulta por la API; cuando se publique una versión nueva (cambiando `MODEL_KEY` en la Lambda) el tablero la usa sin cambios.
- **Cómo:** carpeta [`04_dashboard`](../04_dashboard), el tablero del proyecto (seis pestañas: cuatro de accidentes, Lluvia y Simulador). [`api_modelo.py`](../04_dashboard/api_modelo.py) llama a `GET /salud` y `POST /predecir` con solo la librería estándar de Python y traduce los errores a mensajes claros; [`pestanas/simulador.py`](../04_dashboard/pestanas/simulador.py) arma la pantalla. Una sola llamada a la API trae los tres escenarios de lluvia para la misma comuna, día y hora, y el gráfico los compara con el umbral de alerta. La dirección de la API (`API_URL`, la dirección base sin la ruta) y la clave (`API_TOKEN`) están en `04_dashboard/.streamlit/secrets.toml`, que está en el repositorio privado; el formato está en `secrets.toml.ejemplo`. Para abrir el tablero, desde esa carpeta:
  ```
  pip install -r requirements.txt
  python -m streamlit run app.py
  ```
- **Resultado:** la pestaña Simulador funciona con la API real. Si falta la clave o la dirección, o la API no responde, la pestaña lo dice con un mensaje y las otras cinco pestañas siguen funcionando. La primera consulta tarda unos 9 s (arranque en frío de la Lambda); las siguientes, una fracción de segundo. Desde el paso 16, los datos de las cuatro primeras pestañas también se descargan de AWS al arrancar.

![El Simulador consultando la API en AWS: La Candelaria, 13 de septiembre de 2019, 18 h, lluvia fuerte](../04_dashboard/docs/capturas/06a_simulador.png)

### Paso 16: la tabla de víctimas del tablero sale de AWS

- **Qué:** un cuarto job de Glue, `tablero_victimas`, que construye desde `raw/` la tabla que alimenta las gráficas del tablero (una fila por víctima, con tipo de víctima, sexo, edad y gravedad) y la deja en `gold/tablero_victimas/`. La Lambda la entrega por la ruta `GET /datos/victimas` y el tablero la descarga una vez al arrancar.
- **Por qué:** para que los datos del tablero también salgan del pipeline de AWS y no de un archivo suelto. La tabla `silver_incidentes` no sirve para esto: tiene una fila por accidente (es la del modelo) y el tablero necesita una fila por víctima. El job es de tipo Python shell y no de Spark porque el CSV pesa 54 MB y no hace falta procesamiento distribuido; aplica la limpieza de [`04_dashboard/preparar_datos.py`](../04_dashboard/preparar_datos.py) con el mismo código de pandas, incluida la regla de descarte del job 2 (sin radicado o sin hora), así que el tablero y el modelo cuentan los mismos accidentes y víctimas.
- **Cómo:**
  1. **Job** `tablero_victimas` con el script [`glue/tablero_victimas.py`](glue/tablero_victimas.py): Glue → ETL jobs → *Script editor*, motor **Python shell**, rol `rol-glue-proyecto-lluvia`, Python 3.9, **1 DPU**, reintentos 0, timeout de 30 minutos y el parámetro `--BUCKET`. Lee `raw/accidentes/Mede_Victimas_inci.csv` y escribe `gold/tablero_victimas/victimas.csv.gz` y `meta.json`. Se usa 1 DPU y no la capacidad mínima (1/16 de DPU) porque el CSV completo se lee como texto y la memoria quedaría muy justa.
  2. **Permiso:** la política `leer-modelo-s3` del rol de la Lambda incluye `s3:GetObject` sobre `gold/tablero_victimas/*`.
  3. **Lambda:** se pega el código de [`api/lambda_function.py`](api/lambda_function.py), que incluye la ruta `GET /datos/victimas`. Responde con el archivo comprimido en base64 y su huella sha256, sin cargar el modelo, y exige la misma clave `x-api-key`.
  4. **API Gateway:** ruta `GET /datos/victimas` con la misma integración de la Lambda.
  5. **Step Functions:** el job entra como una rama más en paralelo (paso 11).
  6. **Tablero:** [`api_modelo.py`](../04_dashboard/api_modelo.py) descarga la tabla y comprueba la huella; [`datos.py`](../04_dashboard/datos.py) la pide primero a AWS y, si no hay clave, internet o la API no responde, lee `datos/victimas.csv.gz`, que es la misma tabla guardada en el repositorio. Las gráficas y los textos de la página son los mismos con cualquiera de las dos fuentes. La variable de entorno `TABLERO_DATOS=local` fuerza el uso del archivo local.
  7. **Verificación:** [`04_dashboard/verificar_datos_aws.py`](../04_dashboard/verificar_datos_aws.py) descarga la tabla por la API y la compara con la local.
- **Resultado:** el job terminó en *Succeeded* en 19 s con 1 DPU (0,005 DPU-horas). Su resumen dio 235.833 víctimas, 189.101 accidentes y 1.939 muertos, los mismos totales de `silver_incidentes`; de las 235.843 filas con datos del archivo original descarta 10, todas de víctimas fallecidas: 5 sin número de radicado y 5 sin hora. `verificar_datos_aws.py` dio **idénticas**: 235.833 filas en las dos tablas y el mismo sha256 del texto (`52f7113b6be6…`). El tablero arranca con el aviso «víctimas leídas desde AWS» en la terminal.

![Ejecución del job tablero_victimas](docs/capturas/16_glue_tablero_victimas.png)

---

## 6. Resultados verificados contra el computador

Cada capa se comparó con lo que calculan los scripts de Python del proyecto (`01_preparacion_datos/` y `02_modelo/`), que se conservan como referencia.

| Capa | Tabla o archivo | Totales (AWS = computador) |
|---|---|---|
| Lluvia por estación y hora | `silver_lluvia_estacion_hora` | 1.172.697 filas; 20 estaciones; 1.106.723 con dato de lluvia; 222.824,04 mm |
| Accidentes limpios | `silver_incidentes` | 189.101 accidentes; 235.833 víctimas; 1.939 muertos; 171.767 con comuna |
| Grilla comuna x hora | `gold_grilla_parquet` y `gold_grilla_iceberg` | 1.426.320 filas; 21 comunas; suma de `y` 148.241; 1.416.848 con dato de lluvia; 281.208,1 mm |
| Predicciones | `gold_predicciones` | 383.014 filas; 2019: 25.781 alertas y 8.019 aciertos |
| Tabla de víctimas del tablero | `gold/tablero_victimas/victimas.csv.gz` | 235.833 víctimas; 189.101 accidentes; 1.939 muertos; idéntica a la del tablero (mismo sha256) |

## 7. Tiempos y costo

| Job | Duración | Capacidad | DPU-horas |
|---|---|---|---|
| `lluvia_estacion_hora` (69,4 millones de lecturas, 2,3 GB) | 3 min 19 s | 5 workers G.1X | 0,276 |
| `accidentes_silver` | 1 min 47 s | 5 workers G.1X | 0,149 |
| `grilla_con_lluvia` | 1 min 52 s | 5 workers G.1X | 0,156 |
| `tablero_victimas` (Python shell; CSV de 54 MB) | 19 s | 1 DPU | 0,005 |

Los jobs `lluvia_estacion_hora`, `accidentes_silver` y `tablero_victimas` corren en paralelo, y la ejecución completa de Step Functions tarda unos 7 minutos (7 min 10 s en la última, con los cuatro jobs). A precio de lista, el job más pesado cuesta unos 0,12 dólares por ejecución; el costo real se ve en *Billing* (los datos aparecen con un día de retraso).

## 8. Cómo volver a correr el pipeline

1. Step Functions → `pipeline-lluvia-accidentes` → *Start execution*. Tarda unos 7 minutos y reconstruye `silver` y `gold` (incluida la tabla de víctimas del tablero) desde `raw/`.
2. Si se cambia `gold`, se vuelve a crear la tabla Iceberg con la sentencia 5 de [`queries/05_gold_grilla_iceberg.sql`](queries/05_gold_grilla_iceberg.sql) (borrando antes la anterior).
3. Se verifican los totales de la sección 6 con las consultas de cada paso.
4. Se comprueba la tabla del tablero con `python 04_dashboard/verificar_datos_aws.py` (debe decir IDENTICAS).

## 9. Cómo borrar todo al terminar

Para no dejar recursos cobrando. En este orden:

1. **API Gateway:** borrar la API `api-accidentes`.
2. **Lambda:** borrar la función `api-modelo-accidentes` y las versiones de la capa `sklearn-1-8-0-py312`.
3. **Step Functions:** borrar la máquina `pipeline-lluvia-accidentes`.
4. **Glue:** borrar los jobs `lluvia_estacion_hora`, `accidentes_silver`, `grilla_con_lluvia` y `tablero_victimas`.
5. **Athena:** borrar las tablas `gold_predicciones`, `gold_grilla_iceberg`, `gold_grilla_parquet`, `silver_incidentes`, `silver_lluvia_estacion_hora`, `bronze_accidentes` y `bronze_siata`; y después la base de datos `proyecto_lluvia`. El workgroup `primary` no se borra (viene por defecto en la cuenta). Los resultados de las consultas están en otro bucket de S3, aparte del del proyecto: si ya no se necesitan, se pueden vaciar desde S3.
6. **S3:** vaciar el bucket (*Empty*) y luego borrarlo.
7. **IAM:** borrar el rol `rol-glue-proyecto-lluvia` y los roles que la consola creó para la función Lambda y para Step Functions.
8. **CloudWatch Logs:** borrar los grupos de registros de los jobs de Glue y de la función Lambda.
9. **Billing:** al día siguiente, comprobar que no queden cargos.

Después de borrar la API, el tablero sigue funcionando con `04_dashboard/datos/victimas.csv.gz`; solo el Simulador deja de responder.

Estas instrucciones todavía no se han ejecutado.

## 10. Archivos de esta carpeta

```
03_aws/
  README.md                  este documento
  docs/BITACORA.md           registro detallado de decisiones y problemas
  docs/capturas/             capturas de pantalla de los pasos
  glue/                      los cuatro jobs de Glue (tres de PySpark y uno de Python shell)
  queries/                   SQL de Athena, en el orden de los pasos
  step_functions/            definición de la orquestación (JSON)
  api/                       función Lambda y su prueba funcional
```

Relacionados: `02_modelo/guardar_modelo_lluvia.py`, `02_modelo/generar_predicciones_lluvia.py` y `02_modelo/modelo_lluvia/` (modelo y predicciones); `04_dashboard/` (tablero con el Simulador) y `04_dashboard/verificar_datos_aws.py` (compara la tabla de víctimas de AWS con la local).

## 11. Alcance y límites

- El procesamiento de datos (`raw` → `silver` → `gold`) corre completo en AWS. El entrenamiento del modelo y la generación de las predicciones se hacen en el computador y sus archivos se suben a S3.
- El modelo usa la lluvia **observada**, no un pronóstico, y los resultados son asociaciones observadas en los datos, no causas.
- La API recibe la lluvia como dato; no está conectada al SIATA en tiempo real. La clave en el encabezado es una protección simple, no un sistema completo de autenticación.
- Los escenarios de lluvia del Simulador son ilustrativos.
