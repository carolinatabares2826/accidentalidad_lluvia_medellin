# Lluvia y accidentalidad vial en Medellín

Proyecto integrador de la Maestría en Ciencia de Datos y Analítica (EAFIT), que une tres cursos: **aprendizaje automático**, **almacenamiento y procesamiento de grandes datos** y **visualización de datos**.

**Integrantes:** Juan Pablo Bran, Pedro Cano y Anlly Carolina Tabares · **Entrega:** 30 de noviembre de 2026

Este README es el mapa del repositorio. Para cada carpeta dice **qué hay, para qué sirve, por qué lo hicimos así y cómo se ejecuta**.

**Contenido**

1. [Contexto del proyecto](#1-contexto-del-proyecto)
2. [Mapa del repositorio](#2-mapa-del-repositorio)
3. [Cómo ejecutar el tablero](#3-cómo-ejecutar-el-tablero)
4. [Carpeta por carpeta](#4-carpeta-por-carpeta)
   - [4.1 `01_preparacion_datos/`: de los archivos originales a la tabla del modelo](#41-01_preparacion_datos-de-los-archivos-originales-a-la-tabla-del-modelo)
   - [4.2 `data/`: los datos, separados en "original" y "calculado"](#42-data-los-datos-separados-en-original-y-calculado)
   - [4.3 `02_modelo/`: entrenar, comparar y evaluar](#43-02_modelo-entrenar-comparar-y-evaluar)
   - [4.4 `03_aws/`: almacenamiento y procesamiento de grandes datos](#44-03_aws-almacenamiento-y-procesamiento-de-grandes-datos)
   - [4.5 `04_dashboard/`: el tablero](#45-04_dashboard-el-tablero)
5. [Parámetros y supuestos del proyecto](#5-parámetros-y-supuestos-del-proyecto)
6. [Reproducir todo de principio a fin](#6-reproducir-todo-de-principio-a-fin)
7. [Resultados principales](#7-resultados-principales)
8. [Glosario](#8-glosario)

---

## 1. Contexto del proyecto

**Pregunta de negocio.** Entre 2014 y 2021, ¿agregar la lluvia al calendario mejora la predicción del riesgo de accidente con víctimas por comuna y hora, lo suficiente como para orientar la vigilancia de movilidad?

**Datos que usamos**

| Fuente | Qué es | Tamaño |
|---|---|---|
| MEData (Alcaldía de Medellín) | Víctimas de incidentes viales, de enero de 2014 a septiembre de 2021. Una fila por víctima | 1.048.317 filas en el archivo; solo 235.843 traen datos (el resto es relleno vacío de la exportación) |
| SIATA | Lluvia medida por pluviómetros, más o menos una lectura por minuto, en 20 estaciones | 1.697 archivos mensuales, 69.399.485 lecturas, 2,3 GB |

**Qué hicimos**

1. Limpiamos los accidentes y armamos una tabla con una fila por **comuna y hora** que dice si hubo al menos un accidente con víctimas (`y` = 1) o no (`y` = 0).
2. Convertimos la lluvia de "una lectura por minuto" a "lluvia de cada comuna en cada hora" (con acumulados de 3, 6 y 24 horas y horas secas) y la pegamos a esa tabla.
3. Entrenamos un modelo **base** que solo conoce el calendario (hora, día, mes, festivo, comuna y año) y un modelo **con lluvia**, y los comparamos en años que no vieron al entrenar: 2019, 2020 y enero a junio de 2021.
4. Montamos en **AWS** el procesamiento de los datos, el modelo publicado como API y las predicciones consultables con SQL.
5. Hicimos un **tablero** (Streamlit) con los accidentes, una pestaña que mide cuánto cambia el riesgo cuando llueve y un Simulador que le pregunta al modelo publicado en AWS.

**Lo que encontramos**

- El **calendario explica casi todo.** Una tabla histórica sencilla (el promedio de accidentes por comuna, hora y tipo de día) llega a un PR-AUC de 0,3143 en 2019, y los modelos más complejos que usan solo el calendario, a 0,315-0,316. Un modelo al azar daría 0,125.
- La **lluvia mejora la predicción, pero poco.** En 2019 suma entre +0,002 y +0,006 de PR-AUC, con un intervalo de confianza que no incluye el cero: la mejora es real y no es suerte, pero es pequeña. En 2020 y 2021 no se nota.
- Si cada día se vigilara el 10 % de las combinaciones comuna-hora, el modelo cubre cerca del 29,5 % de las horas con accidente (el azar cubriría 10 % y la tabla histórica 29,1 %).
- Son **asociaciones observadas, no causas**, y los datos terminan en septiembre de 2021: los resultados describen ese periodo y no se pueden extrapolar a las condiciones de hoy.

---

## 2. Mapa del repositorio

| Carpeta | Qué hay | Para qué sirve | Se ejecuta con |
|---|---|---|---|
| [`01_preparacion_datos/`](01_preparacion_datos) | Scripts que preparan los datos, la lista de estaciones de lluvia, la asignación de estaciones por comuna y `salidas_accidentes/` (accidentes limpios y la grilla comuna × hora) | Pasar de los archivos originales a la tabla con la que se entrena el modelo | Scripts de Python (sección 4.1) |
| [`data/`](data) | `raw/` (datos originales, no se tocan), `procesado/` (resultados con la regla de calidad C, la que usa el proyecto) y `comparacion_calidad/` (resultados con las reglas A y B) | Guardar los datos separados en "original" y "calculado" | No se ejecuta; la llenan los scripts (sección 4.2) |
| [`02_modelo/`](02_modelo) | Modelo base, modelo con lluvia, un experimento, el modelo final guardado, las predicciones y `evaluacion_modelo/` | Entrenar, comparar y evaluar los modelos | Scripts de Python (sección 4.3) |
| [`03_aws/`](03_aws) | Jobs de Glue (Spark y Python shell), consultas de Athena, orquestación con Step Functions, la API del modelo, capturas y un README paso a paso | Todo lo de la parte de almacenamiento y procesamiento de grandes datos | Consola de AWS; ver [`03_aws/README.md`](03_aws/README.md) (sección 4.4) |
| [`04_dashboard/`](04_dashboard) | El tablero del proyecto: cuatro pestañas de accidentes, la pestaña **Lluvia** y el **Simulador** conectado a AWS | Mostrar los accidentes y consultar el modelo | Sección 3 |
| `.streamlit/` (en la raíz) | Los colores del tablero | Que el tablero se vea igual si se ejecuta desde la raíz | Se lee solo |
| `README.md`, `.gitignore`, `.gitattributes` | Este mapa y la configuración de git | | |

**Cómo se conecta todo**

```
MEData: Mede_Victimas_inci.csv                  SIATA: 1.697 CSV de lluvia (una lectura por minuto)
  data/raw/accidentes/                            data/raw/siata/        (originales: no se tocan)
        |                                                 |
        | preparar_accidentes.py                          | auditoria_siata.py     -> data/procesado/auditoria_*
        v                                                 | mapa_comuna_estacion.py -> comuna_estaciones.csv
  01_preparacion_datos/salidas_accidentes/                |
    incidentes_limpio + grilla_comuna_hora ---------------+
                                                          v  lluvia_horaria.py
                                     data/procesado/grilla_con_lluvia.csv.gz   <- la tabla del modelo
                                                          |
                         02_modelo/: modelo base (sin lluvia) vs modelo con lluvia, y evaluacion_modelo/
                                                          |
   guardar_modelo_lluvia.py -> 02_modelo/modelo_lluvia/ (v1) --> S3 --> Lambda --> API --> Simulador
   generar_predicciones_lluvia.py -> data/procesado/predicciones_lluvia/ --> S3 --> Athena (SQL)

03_aws/ repite la parte de datos (raw -> silver -> gold) en la nube con Spark y Step Functions,
y su resultado coincide con el que calculamos en el computador. El tablero lee de ahí su tabla de víctimas
(job de Glue -> S3 -> API), con el archivo local como respaldo.
```

Las carpetas siguen una línea clara entre lo **original** (`data/raw/`, que nunca se modifica) y lo **calculado** (todo lo demás, que se puede borrar y volver a generar con los scripts).

---

## 3. Cómo ejecutar el tablero

**Qué necesitas.** Python 3.9 o superior (nosotros usamos 3.11) y las librerías del tablero:

```
pip install -r 04_dashboard/requirements.txt
```

**Para abrirlo**, desde la raíz del repositorio y en la terminal:

```
python -m streamlit run 04_dashboard/app.py
```

Se abre en el navegador en `http://localhost:8501`. Las cinco primeras pestañas no necesitan internet ni clave. Las cuatro de accidentes, si hay clave e internet, descargan de AWS la tabla de víctimas que alimenta sus gráficas; si no, leen `04_dashboard/datos/victimas.csv.gz`, que es la misma tabla, y todo funciona igual (sin internet solo cambia la letra de la página, por la descarga de Google Fonts). La terminal avisa cuál de las dos se usó, y con la variable de entorno `TABLERO_DATOS=local` se usa siempre el archivo local.

**Qué vas a ver.** Seis pestañas: **Cuándo**, **Quiénes**, **Cómo ocurren**, **Dónde**, **Lluvia** y **Simulador**. A la izquierda hay filtros de años y comunas que valen para las cuatro primeras (Lluvia siempre muestra todo el periodo y el Simulador tiene sus propios selectores). Arriba están las cifras generales (accidentes, víctimas, muertos y porcentaje de víctimas en moto).

**El Simulador** es la pestaña conectada a AWS. Eliges una comuna, un día, una hora, si es festivo y un escenario de lluvia (sin lluvia, ligera, fuerte o personalizada), y el tablero le pregunta la probabilidad de accidente al modelo que está publicado en AWS. Para que funcione hace falta:

- **Internet y que la API siga activa.** La API existe mientras existan los recursos de AWS del proyecto.
- **La dirección y la clave de la API**, que están en `04_dashboard/.streamlit/secrets.toml`. No hay que hacer nada más: el tablero las lee solo, ejecutes desde donde ejecutes.
- **Paciencia en la primera consulta:** tarda unos 9 segundos porque la función de AWS arranca en frío. Las siguientes responden casi al instante.

**Si algo falla**

- Si el Simulador dice que no encontró la dirección o la clave, falta el archivo `secrets.toml` o está incompleto. Las otras cinco pestañas funcionan igual sin él.
- Si dice que la API rechazó la clave (error 401), la clave quedó mal copiada en `secrets.toml`.
- Si dice que la API no responde, los recursos de AWS ya no están activos.

**Las mismas cifras en el tablero y en el modelo.** El tablero, el pipeline de AWS y los modelos cuentan lo mismo: 189.101 accidentes, 235.833 víctimas y 1.939 muertos. Del archivo original, 235.843 filas traen datos; se descartan 10 (todas de víctimas fallecidas) porque están incompletas: 5 no traen número de radicado, así que no se pueden agrupar en un accidente, y 5 no traen hora en ninguna de las dos columnas, así que no se pueden ubicar en la grilla por hora. De otras 2 filas con la hora en «Sin Inf» se toma la hora de `Hora_incidente`.

---

## 4. Carpeta por carpeta

### 4.1 `01_preparacion_datos/`: de los archivos originales a la tabla del modelo

**Qué hay aquí**

| Archivo | Tipo | En una línea |
|---|---|---|
| `preparar_accidentes.py` | script | Pasa MEData (una fila por víctima) a accidentes únicos y a la tabla comuna × hora con `y` (hubo accidente: sí o no) |
| `estaciones_a_descargar.csv` | lista | Las 71 estaciones de lluvia del SIATA, con su prioridad y si tienen datos desde 2014 |
| `descargar_siata.py` | script | Baja los archivos mensuales de lluvia de cada estación |
| `auditoria_siata.py` | script | Cuenta los problemas de los datos crudos; no cambia nada |
| `mapa_comuna_estacion.py` | script | Decide qué estaciones de lluvia le corresponden a cada comuna |
| `comuna_estaciones.csv` | resultado | La lista que produjo el script anterior (21 zonas × 4 estaciones = 84 filas) |
| `lluvia_horaria.py` | script | El corazón de la parte de lluvia: de lectura por minuto a lluvia por comuna y hora, pegada a la grilla |
| `salidas_accidentes/` | resultados | Lo que genera `preparar_accidentes.py`. No se edita a mano |

**Regla de oro del proyecto:** los archivos originales (`data/raw/`) nunca se modifican. La limpieza se hace en memoria cada vez que corre un script y solo se guarda el resultado ya procesado. Si algo sale raro, se corrige en el script y no en el archivo original.

#### `preparar_accidentes.py`

**Qué hace.** Convierte "una fila por víctima" en "una fila por comuna y hora, con `y` = 1 si hubo accidente y 0 si no".

**Cómo se ejecuta** (desde la raíz; vuelve a escribir `salidas_accidentes/`, así que para solo probar usa otra carpeta en `--salida`):

```
python 01_preparacion_datos/preparar_accidentes.py --entrada data/raw/accidentes/Mede_Victimas_inci.csv --salida 01_preparacion_datos/salidas_accidentes
```

**Qué hace paso a paso**

1. Quita las filas vacías y las que no tienen fecha u hora válidas (las cuenta en el reporte).
2. Corrige las coordenadas con latitud y longitud invertidas y descarta las que caen fuera de Medellín.
3. Separa el código y el nombre de la comuna (por ejemplo `10 - La Candelaria` pasa a ser `10`).
4. Agrupa por **Radicado** (el número único del accidente): cada accidente queda una sola vez, con su número de víctimas y de muertos.
5. Crea una fila por cada comuna y cada hora entre 2014-01-01 y 2021-09-30, cuenta los accidentes de cada celda (`n_accidentes`) y define `y = 1` si `n_accidentes > 0`.
6. Agrega día de la semana, mes, hora y si fue festivo (los festivos de Colombia se calculan dentro del script).
7. Dibuja 5 gráficos exploratorios y escribe `reporte_calidad.txt` con lo que descartó y corrigió.

Ejemplo de cómo queda una fila de la grilla: comuna 10, 2019-03-04 a las 8:00. Si en esa hora hubo 2 accidentes, `n_accidentes` = 2 y `y` = 1; si no hubo ninguno, `n_accidentes` = 0 y `y` = 0.

**Por qué lo hicimos así**

- **Una fila por comuna y hora:** la pregunta del modelo es "¿habrá un accidente en esta comuna en esta hora?", así que la tabla tiene que tener exactamente esa forma.
- **Agrupar por Radicado:** MEData trae una fila por víctima. Si un choque deja 3 heridos, saldría 3 veces y parecería que hubo 3 accidentes. Con el radicado contamos 1 accidente con 3 víctimas.
- **Incluir las horas con 0 accidentes:** si la tabla solo tuviera horas con accidente, el modelo nunca vería un "no" y no podría aprender a distinguir. Esas horas son la clase negativa. Por eso la clase positiva es rara y usamos PR-AUC.
- **Festivo y día de la semana:** el tráfico y los accidentes cambian mucho entre un lunes laboral y un domingo festivo.
- **Registrar lo descartado:** los problemas de calidad de los datos se tratan y se justifican. El reporte es esa evidencia.

**Qué dejó** (`salidas_accidentes/`):

| Archivo | Qué es |
|---|---|
| `incidentes_limpio.csv.gz` y `incidentes_limpio.csv` | Una fila por accidente, deduplicado por Radicado (la misma tabla, comprimida y sin comprimir). Los scripts leen la versión `.gz`. Ojo: la versión actual de `preparar_accidentes.py` escribe la copia sin comprimir con otro nombre, `incidentes_limpio_excel.csv` (separador `;` y coma decimal, para abrirla en Excel con las tildes bien); si se vuelve a correr, aparece ese archivo en vez de `incidentes_limpio.csv` |
| `grilla_comuna_hora.csv.gz` | Una fila por comuna y hora, con `n_accidentes` y `y` |
| `reporte_calidad.txt` | Lo que se descartó y se corrigió |
| `fig_1` a `fig_5` (`.png`) | Los 5 gráficos exploratorios: accidentes por mes, hora por día, por comuna, desbalance por hora y clase |

Cifras del reporte: 1.048.317 filas leídas, 235.843 con datos, 5 sin fecha u hora válidas, 2.112 coordenadas invertidas corregidas, 20.846 filas sin coordenadas válidas, **189.101 accidentes únicos**, 17.334 sin comuna (quedan fuera de la grilla). La grilla tiene 21 comunas × 67.920 horas = 1.426.320 filas, y el 10,4 % de las celdas tiene un accidente (en las 18 unidades que usa el modelo y solo en 2019 es 12,6 %; 12,5 % si se quitan las horas sin dato de lluvia, que son las filas con las que se evalúa el modelo).

**Límites.** Solo hay accidentes registrados en MEData, y los datos terminan en septiembre de 2021. Los accidentes sin comuna válida quedan fuera de la grilla. Se mantienen las comunas 1 a 16 y los corregimientos 50, 60, 70, 80 y 90; el modelo luego excluye 50, 70 y 90 porque casi no tienen accidentes.

#### `estaciones_a_descargar.csv`

**Qué es.** La "lista de compras" de la lluvia: las 71 estaciones pluviométricas del SIATA. Sus columnas son `Código`, `Nombre`, `comuna_cod`, `Latitud`, `Longitud`, `Fecha Instalación`, `cubre_desde_2014` (`True` o `False`) y `prioridad` (`1 (basica)` o `2 (complemento)`).

**Por qué.** El proyecto analiza 2014 a septiembre de 2021. Una estación instalada en 2019 no tiene datos de 2014 a 2018 y no sirve para toda la serie. La prioridad separa lo necesario de lo opcional para no bajar gigas que no se van a usar. De las 71 estaciones, solo 18 son básicas y con datos desde 2014: esas son las que usa el proyecto. Se descargaron 20 (las 18 más la 274 y la 558, que empiezan después de 2014 y no entran en ninguna cadena de comuna).

#### `descargar_siata.py`

**Qué hace.** Es el "robot" que baja los archivos de lluvia del repositorio de datos del SIATA. Deja en `data/raw/siata/<estación>/` un CSV por estación y mes (`Estacion_pluviometrica_<estación>_<año>_<mes>.csv`).

**Cómo se ejecuta** (usa solo la librería estándar de Python; primero siempre en modo prueba):

```
python 01_preparacion_datos/descargar_siata.py --estaciones 01_preparacion_datos/estaciones_a_descargar.csv --prioridad 1 --dry-run
python 01_preparacion_datos/descargar_siata.py --estaciones 01_preparacion_datos/estaciones_a_descargar.csv --prioridad 1
```

`--dry-run` solo lista lo que bajaría, sin bajar nada. `--diagnostico` prueba si la API del SIATA responde y cuánto tarda; es lo primero que hay que correr si la descarga falla, porque el SIATA puede cambiar o limitar el acceso automático.

**Paso a paso**

1. Lee `estaciones_a_descargar.csv` y se queda con las de prioridad 1 (por defecto).
2. Le pregunta al SIATA (repositorio de datos Dataverse) qué conjunto de datos corresponde a cada código de estación.
3. Lista los archivos de cada conjunto y se queda con los de enero de 2014 a septiembre de 2021 (`--anio-ini`, `--anio-fin` y `--mes-fin` cambian ese rango).
4. Baja un archivo a la vez y salta los que ya existen.

**Por qué así**

- **Reproducible:** son 1.697 archivos; a mano no se podría repetir ni documentar.
- **Un archivo a la vez, con 0,5 segundos de pausa y hasta 4 reintentos:** respeto al servidor del SIATA.
- **Archivo `.part` mientras baja:** si la conexión se corta, no queda un CSV incompleto que parezca bueno.
- **Saltar lo que ya existe:** permite reanudar después de un corte.
- **Hasta septiembre de 2021:** coincide con el último dato de accidentes.

#### `auditoria_siata.py`

**Qué hace.** Es el "inspector": revisa los archivos crudos y cuenta qué problemas tienen. **No cambia nada.**

**Cómo se ejecuta** (unos 2 minutos, en 2 procesos):

```
python 01_preparacion_datos/auditoria_siata.py --raw data/raw/siata --salida data/procesado
```

**Por qué así.** Separamos **medir** de **decidir**: aquí solo se mide y las decisiones (qué se descarta) están en `lluvia_horaria.py`. Es la evidencia de "esto encontramos en los datos y por eso limpiamos de esta forma". Deja 4 tablas en `data/procesado/`.

**Qué encontró** (1.697 archivos, 69.399.485 filas):

- **-999** (el "sin dato" del SIATA): 423.812 lecturas (211.471 en p1 y 212.341 en p2), en 1.510 archivos. Lo faltante siempre llega como -999: no hay celdas vacías, fechas inválidas ni filas duplicadas exactas.
- **Filas extra dentro del mismo minuto:** 511.150 (en 1.506 archivos). Vienen con segundos irregulares; por eso `lluvia_horaria.py` no cuenta filas: suma los milímetros y cuenta **minutos distintos** con dato.
- **Otros valores negativos:** 76. **Lecturas mayores a 5 mm:** 393 (máximo 92.100 mm), repartidas en 375 filas. El valor 8,568 mm aparece en 262 de esas 375 filas (en 208 de ellas con código de calidad 151, "dudoso en ambos pluviómetros"): parece una falla repetida del sensor, no lluvia real.
- **Calidad:** el 94 % de las filas trae código 1 o 2 (confiable); hay 10 códigos distintos en los datos.
- **Horas con dato suficiente (con la regla C):** 1.106.723 de 1.239.624 (89,3 %).

**Límite.** Los umbrales de 5 mm y 54 minutos están escritos dos veces (aquí y en `lluvia_horaria.py`). Si cambia uno, hay que cambiar el otro.

#### `mapa_comuna_estacion.py` y `comuna_estaciones.csv`

**Qué hace.** La lluvia se mide en **puntos** (estaciones) pero los accidentes se cuentan por **comuna**, así que hay que decidir qué estación "representa" a cada comuna. Para cada comuna arma una lista ordenada de hasta 4 estaciones.

**Cómo se ejecuta:**

```
python 01_preparacion_datos/mapa_comuna_estacion.py --estaciones 01_preparacion_datos/estaciones_a_descargar.csv --incidentes 01_preparacion_datos/salidas_accidentes/incidentes_limpio.csv.gz --salida 01_preparacion_datos/comuna_estaciones.csv
```

**Paso a paso**

1. Se queda con las estaciones básicas y con datos desde 2014 (18).
2. Calcula el "centro" de cada comuna: la **mediana** de la latitud y la longitud de sus accidentes.
3. Mide la distancia del centro a cada estación con la fórmula de **haversine** (kilómetros reales sobre la Tierra).
4. Ordena: primero la estación **propia** de la comuna (si la tiene) y luego las demás, de la más cercana a la más lejana. Se queda con las 4 primeras (`--max-respaldo`).

`comuna_estaciones.csv` tiene una fila por comuna y por posición en la lista, con las columnas `comuna_cod`, `rank` (1 = la primera que se intenta), `estacion`, `nombre`, `estacion_en_comuna` (a qué comuna pertenece esa estación), `propia` (si es de la misma comuna) y `dist_km`.

Ejemplo, comuna 1 (no tiene estación propia): estación 40 (1,08 km), 16 (2,34), 24 (3,49) y 35 (3,96).

**Por qué así**

- **Solo estaciones con datos desde 2014:** la regla es la misma en todo el periodo. Si una comuna usara una estación nueva desde 2019, la lluvia podría cambiar por el cambio de estación y no por el clima, y el modelo lo confundiría con un efecto real.
- **Primero la propia y luego las cercanas:** la estación de la misma comuna es la mejor aproximación disponible.
- **Lista de respaldo de 4:** si la primera no tiene dato válido en una hora (falla, -999, código dudoso), se pasa a la siguiente y se pierden menos horas.
- **Mediana y no promedio:** no se deja arrastrar por unos pocos accidentes muy lejanos. **Centro de los accidentes** y no del mapa de la comuna: mide la cercanía a donde ocurre el tráfico.
- **`comuna_estaciones.csv` como archivo:** se puede abrir en Excel, auditar y corregir a mano sin tocar el código. Separa dos decisiones: qué estación le toca a cada comuna (este archivo) y cómo se calcula la lluvia (`lluvia_horaria.py`).

**Límite.** Suponemos que la lluvia de la estación elegida es la de **toda** la comuna. En las zonas rurales la estación más cercana está lejos (corregimiento 80: 8,4 km; 90: 5,8 km; 60: 5,4 km) y ahí la suposición es más débil. De las 21 zonas, 18 tienen estación propia y 3 no (las comunas 1, 4 y 7).

#### `lluvia_horaria.py` (el corazón de la parte de lluvia)

**Qué hace.** Convierte la lluvia cruda (una lectura por minuto) en lluvia por comuna y hora, y la pega a la grilla de accidentes. Produce `grilla_con_lluvia.csv.gz` (la tabla del modelo), `lluvia_comuna_hora.csv.gz`, `lluvia_horaria_estacion.csv.gz`, `reporte_lluvia.txt` y `regla_calidad.txt`, todos en `data/procesado/`.

**Cómo se ejecuta** (es la parte lenta, porque lee los 2,3 GB de archivos crudos; usa 4 procesos en paralelo y guarda un caché para no repetir esa lectura):

```
python 01_preparacion_datos/lluvia_horaria.py --raw data/raw/siata --mapa 01_preparacion_datos/comuna_estaciones.csv --grilla 01_preparacion_datos/salidas_accidentes/grilla_comuna_hora.csv.gz --salida data/procesado
```

Opciones útiles: `--calidad-modo todas` (regla A) o `estricta` (regla B), `--rehacer` (recalcular aunque exista el caché), `--procesos` (cuántos procesos en paralelo; 1 = sin paralelo) y los umbrales: `--min-validos` (54), `--max-mm-lectura` (5), `--umbral-llueve` (0,1) y `--tope-secas` (72).

**Paso a paso**

1. **Por archivo mensual, en memoria, sin tocar el original.** Por cada sensor (p1 y p2, por separado) descarta una lectura si es -999 o negativa, si es mayor a 5 mm o si su código de calidad no permite usar ese sensor (regla C). Suma los milímetros de las lecturas válidas de cada hora.
2. **Un sensor "cuenta" en una hora** solo si tiene al menos **54 minutos distintos** con lectura válida.
3. **Lluvia de la estación en esa hora** = el promedio de p1 y p2 si los dos cuentan; la del que cuenta si solo cuenta uno; si ninguno cuenta, la hora queda **sin dato** (vacía, nunca cero).
4. **Lluvia de la comuna** = la de la primera estación de su lista que tenga dato válido en esa hora.
5. **Variables nuevas por comuna y hora:** `lluvia_mm`, `lluvia_3h`, `lluvia_6h`, `lluvia_24h`, `horas_secas`, `llueve`, `estacion_usada` y `estacion_principal`.
6. **Unión:** pega todo a la grilla de accidentes por comuna y hora.

**La regla de calidad C.** Cada estación tiene dos pluviómetros (p1 y p2) que miden lo mismo, y el SIATA marca cada fila con un código de calidad (Tabla 4 de su documento P-GAA-SIATA-107):

- p1 se usa con los códigos 1, 2, 1512, 2512 (y 15120, 25120).
- p2 se usa con los códigos 1, 2, 1511, 2511 (y 15110, 25110).
- Con 151, 251, 1510 y 2510 no se usa ninguno de los dos. Un código que no esté en la tabla se trata como dudoso.

La lógica: el código 1512 significa "dudoso el p2", así que p1 sigue siendo bueno y se aprovecha. Descartar la fila entera (regla B) tira un sensor bueno; aceptar todo (regla A) usa datos que el SIATA marca como dudosos. La C es el punto medio, y el resultado del modelo es el mismo con las tres (sección 4.2).

**Por qué 54 minutos.** Una hora tiene 60 minutos y 54 es el 90 %. Ejemplo (inventado para ilustrar): a las 7:00 el p1 tiene 58 minutos válidos y el p2 solo 40; entonces p1 cuenta, p2 no, y la lluvia de esa hora es la suma de p1. Si faltan muchos minutos, la suma de la hora subestima la lluvia real, porque los minutos que faltan podrían haber tenido lluvia. Exigir el 90 % evita horas "falsamente secas".

**Los acumulados de 3, 6 y 24 horas.** Responden "¿cuánto llovió en las horas anteriores, no solo en esta?":

| Hora | 5:00 | 6:00 | 7:00 | 8:00 |
|---|---|---|---|---|
| mm de lluvia | 4 | 3 | 0 | 0 |

A las 8:00 no está lloviendo, pero `lluvia_3h` = 3 + 0 + 0 = 3 mm y la calle sigue mojada. Con solo la lluvia de la hora, el modelo vería "seco" y perdería esa información. Es una **hipótesis** que el modelo pone a prueba, no algo que ya sepamos: después de llover el pavimento queda resbaloso, un aguacero reciente deja charcos y poca visibilidad, y con 24 horas se capta si el suelo ya venía saturado. Un detalle técnico: las ventanas exigen que **todas** las horas tengan dato, así que a la hora individual le falta el 0,66 % pero a `lluvia_24h` el 3,67 %.

**Horas secas.** Cuenta cuántas horas seguidas lleva sin llover justo antes de esa hora, con tope de 72. Por ejemplo, si llovió a las 3 p. m. y a las 4, 5 y 6 p. m. estuvo seco, a las 6 p. m. lleva unas 3 horas secas. Complementa a los acumulados: una calle que lleva 2 horas seca no se comporta igual que una que lleva 3 días seca (hipótesis: al empezar a llover, el agua se mezcla con el aceite y el polvo acumulados y la calle es especialmente resbalosa). El tope de 72 horas es decisión nuestra: pensamos que más allá de 3 días "más seco" ya no aporta información distinta. Una hora sin dato de lluvia cuenta como seca para este conteo (el reporte dice cuántas horas-comuna quedaron sin dato).

**El umbral de 0,1 mm para "llueve".** Es una convención nuestra: cualquier lluvia medible cuenta como "llueve". Como el pluviómetro es de balancín y se vuelca cada 0,254 mm (se ve en los datos: con calidad 1 o 2 todas las lecturas son múltiplos de 0,254), un valor de 0,1 mm o más significa que hubo al menos una vuelta del balancín en esa hora.

**Qué pasa con una lectura imposible** (ejemplo real): una fila con p1 = 8,568, p2 = 0,921 y código 151. El 8,568 de p1 es mayor a 5 mm y se descarta. El 0,921 de p2 es normal, pero el código 151 marca ambos sensores como dudosos y con la regla C tampoco se usa. El descarte es por lectura y por sensor, no por fila ni por archivo, y la evidencia queda en `auditoria_lecturas_mayores_5mm.csv` y en `reporte_lluvia.txt`.

**Por qué así, en general**

- La grilla de accidentes es horaria, así que la lluvia tiene que estar en la misma unidad.
- Las lecturas inválidas se **ignoran**, no se corrigen ni se reemplazan: inventar un valor sería mezclar datos medidos con datos supuestos.
- Es reproducible: si queremos otro umbral, cambiamos un parámetro y recalculamos desde los originales.
- Con la regla C, la lluvia está disponible en el 99,34 % de las horas por comuna.

**Límites.** La lluvia de una estación se toma como la de toda la comuna. Los umbrales (5 mm, 54 minutos, 0,1 mm, 72 horas, 4 estaciones) y la regla de calidad C son supuestos del proyecto: la regla C aplica la Tabla 4 del SIATA, pero cuál regla usar (A, B o C) no la define el SIATA. El documento del SIATA no define qué significa "tiempo real" ni en qué dirección discrepa el radar cuando marca un dato como dudoso. Resultados = asociaciones, no causas.

---

### 4.2 `data/`: los datos, separados en "original" y "calculado"

**Qué hay aquí**

```
data/
  raw/
    accidentes/Mede_Victimas_inci.csv   MEData tal como llegó (19 columnas, 1.048.317 filas)
    siata/<estación>/                   2,3 GB. Un CSV por estación y mes. NO se tocan
  procesado/                            Resultados de los scripts con la regla C (la que usa el proyecto)
  comparacion_calidad/                  Los resultados con las reglas A y B
```

Los datos del SIATA son de uso restringido: se usan solo para este trabajo académico y no se redistribuyen. Por eso el repositorio es privado, y `data/raw/siata/` y lo derivado de esos datos (`data/procesado/`, `data/comparacion_calidad/` y los valores de lluvia de `casos_concretos.csv` y `lista_de_riesgo_del_dia.csv`, en `02_modelo/evaluacion_modelo/resultados_casos/`) no deben salir de él.

Todo lo de `procesado/` y `comparacion_calidad/` se puede borrar y volver a generar con los scripts. Lo que está en `raw/` no se puede volver a generar (habría que descargarlo de nuevo), por eso no se modifica nunca. Es la misma idea de las zonas de un data lake: `raw` = "bronze" (sin cambios) y `procesado` = "silver" y "gold" (limpio y agregado).

#### `data/raw/siata/<estación>/`

Hay una subcarpeta por estación (3, 4, 5, 8, 9, 10, 12, 14, 15, 16, 17, 23, 24, 35, 40, 45, 46, 81, 274 y 558) y dentro un CSV por mes (por ejemplo `Estacion_pluviometrica_10_2014_07.csv`). En total: **20 estaciones, 1.697 archivos, 69.399.485 filas**. Cada fila es una lectura, más o menos una por minuto:

| Columna | Qué es |
|---|---|
| `codigo` | Código de la estación |
| `fecha_hora` | Fecha y hora de la lectura, con segundos |
| `p1`, `p2` | Lo medido por los dos pluviómetros, en milímetros por lectura; -999 significa "sin dato" |
| `calidad` | Código de calidad del SIATA (1 y 2 = confiable; los demás = dudoso) |

#### `data/procesado/`

Los resultados se organizan en tres "niveles" de lluvia, uno dentro de otro, más la auditoría:

```
lluvia_horaria_estacion  ->  lluvia_comuna_hora  ->  grilla_con_lluvia
lluvia por ESTACIÓN y hora   lluvia por COMUNA y hora   lluvia + accidentes por comuna y hora
```

| Archivo | Qué es | Lo produce |
|---|---|---|
| `auditoria_archivos_siata.csv` | Una fila por archivo mensual (1.697): filas, minutos con dato, -999, lecturas mayores a 5 mm y horas con dato suficiente. Sirve para encontrar *dónde* (qué estación y mes) está un problema | `auditoria_siata.py` |
| `auditoria_estaciones.csv` | Lo anterior sumado por estación (20 filas) | `auditoria_siata.py` |
| `auditoria_lecturas_mayores_5mm.csv` | Lista, una por una, de las filas con lecturas imposibles (375 filas con 393 lecturas). Es el **registro de lo que ignoramos**, porque los originales no se modifican | `auditoria_siata.py` |
| `auditoria_codigos_calidad.csv` | Filas por código de calidad (14 filas), con su significado oficial y si la regla C usa p1 y/o p2 con ese código | `auditoria_siata.py` |
| `lluvia_horaria_estacion.csv.gz` | La lluvia de cada estación hora por hora (1.172.697 filas). Es el **caché**: con esta tabla guardada, la asignación a las comunas se rehace sin leer de nuevo los 2,3 GB | `lluvia_horaria.py` |
| `lluvia_comuna_hora.csv.gz` | La lluvia de cada comuna hora por hora (1.426.320 filas = 21 zonas × 67.920 horas) | `lluvia_horaria.py` |
| **`grilla_con_lluvia.csv.gz`** | **La tabla del modelo** (1.426.320 filas, 18 columnas): la grilla de accidentes con la lluvia pegada | `lluvia_horaria.py` |
| `reporte_lluvia.txt` | La "hoja de vida" de la corrida: regla usada, lecturas leídas y descartadas (423.888 negativas o -999, 393 mayores a 5 mm, 4.817.110 por código no permitido) y disponibilidad por comuna | `lluvia_horaria.py` |
| `regla_calidad.txt` | Una línea con la regla con la que se calculó el caché. Si alguien vuelve a correr el script con otra regla, el script lo compara, avisa y recalcula en vez de reutilizar el caché equivocado | `lluvia_horaria.py` |
| `predicciones_lluvia/` | Las predicciones del modelo final en Parquet (sección 4.3) | `generar_predicciones_lluvia.py` |

**Columnas de `grilla_con_lluvia.csv.gz`**

- *De los accidentes:* `comuna_cod`, `ts`, `n_accidentes`, `y`, `anio`, `mes`, `dia_semana`, `hora`, `festivo`.
- *De la lluvia:* `lluvia_mm`, `lluvia_3h`, `lluvia_6h`, `lluvia_24h`, `horas_secas`, `llueve`, `estacion_usada` y `estacion_principal`.
- *Nueva:* `lluvia_disponible` (1 si hay dato de lluvia en esa fila, 0 si no).

Ejemplo del respaldo de estaciones: en la comuna 1, el 2014-02-11 a las 16:00, la estación ideal es la 40, pero ese día no tenía dato válido y se usó la siguiente de la cadena (la 16); por eso `estacion_usada` = 16 y `estacion_principal` = 40. La tabla sin lluvia (`01_preparacion_datos/salidas_accidentes`) no se tocó: esta es una copia ampliada, no un reemplazo.

#### `data/comparacion_calidad/`

Aquí están las otras dos reglas de calidad que se probaron, para mostrar que el resultado no depende de la regla que se use. Están aparte de `procesado/` para no mezclar la regla que usa el proyecto con las que solo se probaron.

- **A:** todos los códigos (con dato plausible).
- **B:** solo filas con código 1 o 2. Si un sensor falla, también se pierde el bueno.
- **C:** por sensor. Es la que usa el proyecto.

| | A | B | C |
|---|---|---|---|
| Horas-comuna con dato de lluvia | 99,47 % | 99,03 % | 99,34 % |
| Horas-comuna con lluvia (≥ 0,1 mm) | 11,55 % | 9,80 % | 9,89 % |
| Filas que el modelo quita por falta de lluvia | 1,08 % | 4,91 % | 3,80 % |
| Mejora de PR-AUC en 2019: logística + lluvia | +0,0020 | +0,0023 | +0,0023 |
| Mejora de PR-AUC en 2019: logística + lluvia × franja | +0,0030 | +0,0034 | +0,0032 |
| Mejora de PR-AUC en 2019: gradient boosting + lluvia (hiperparámetros de referencia) | +0,0048 | +0,0044 | +0,0051 |

La regla sí cambia cuántas horas se consideran lluviosas (11,55 % de las horas-comuna con la A contra 9,80 % con la B), pero la mejora que aporta la lluvia al modelo es casi la misma en las tres, y en las tres el intervalo de confianza no incluye el cero. Por eso la elección de la regla no cambia la conclusión. Esta tabla es de la primera corrida, con los hiperparámetros de referencia; con los que eligió la búsqueda (el modelo final, regla C) la mejora del gradient boosting es +0,0061 [+0,0039; +0,0082]. Con la regla A el modelo quitaba 13.228 filas por falta de lluvia (1,08 %); con la C quita 46.475 (3,8 %), y con la B, 59.995 (4,91 %). La diferencia viene de que los acumulados de 3, 6 y 24 horas necesitan todas sus horas: una sola hora sin dato deja sin valor a todas las ventanas que la incluyen.

Contiene `regla_A_todos/` (las tablas de la regla A, sus resultados del modelo y los dos scripts con los que se generaron, en `scripts_antes/`), `regla_B_solo_1y2/` y un `README.md` con los comandos para regenerar cada regla. El script actual con `--calidad-modo todas` reproduce exactamente las tablas de la regla A.

---

### 4.3 `02_modelo/`: entrenar, comparar y evaluar

**La idea general.** Dada una comuna y una hora, ¿cuál es la probabilidad de que haya al menos un accidente con víctimas? Es una **clasificación binaria** (`y` = 1 si hubo accidente, 0 si no) y cada fila de la tabla es una comuna en una hora. El plan:

1. Un modelo **base** que solo conoce el calendario. Es "el techo sin lluvia".
2. Un modelo **con lluvia**: lo mismo más las variables de lluvia.
3. Compararlos **en las mismas filas** y ver si la lluvia mejora la predicción.

**Conceptos para entender los números**

- **Entrenar y probar.** Se entrena con datos pasados y se prueba con datos que el modelo nunca vio; si se probara con los mismos datos del entrenamiento sería como un examen con las preguntas ya vistas.
- **Validación temporal.** Entrenamos con 2014 a 2018 y probamos en 2019, sin mezclar años al azar: el modelo real siempre predice el futuro con datos del pasado, y mezclar años lo dejaría "espiar" el futuro. Además lo probamos en 2020 (pandemia) y en enero a junio de 2021 como prueba de robustez. Usamos 2021 solo hasta junio porque el último trimestre tiene más accidentes sin comuna asignada.
- **Prevalencia.** Solo cerca del 12,5 % de las celdas comuna-hora (en 2019, con las 18 unidades del modelo) tiene un accidente. Un modelo que dijera siempre "no habrá accidente" acertaría el 87,5 % y sería inútil, por eso la exactitud (*accuracy*) no sirve aquí.
- **PR-AUC (la métrica principal).** Mide qué tan bien el modelo pone los casos con accidente por encima de los que no lo tienen, y se concentra en la clase rara. Un modelo al azar da la prevalencia (~0,125 en 2019); 0,3215, el PR-AUC del modelo final, es unas 2,6 veces mejor.
- **ROC-AUC.** Probabilidad de que el modelo ponga un caso "con accidente" por encima de uno "sin accidente" (0,5 = azar; 1 = perfecto). **Log loss y Brier** miden qué tan buenas son las probabilidades (más bajo es mejor).
- **Captura del 10 % superior.** Se ordenan las celdas de más a menos riesgosas y se toma el 10 % de arriba. La métrica es qué fracción de las celdas con accidente cae ahí (al azar sería 10 %). Es la más fácil de traducir a una decisión: "si solo pudiéramos vigilar el 10 %, cubriríamos cerca del 29 % de los accidentes".
- **Umbral, precisión y recall.** Para convertir una probabilidad en un "sí o no" (una alerta) hace falta un umbral. La **precisión** es qué fracción de las alertas que damos acierta (hubo accidente); el **recall** (o recobrado) es qué fracción de las horas con accidente alcanzamos a alertar; el **F1** balancea las dos. El umbral se elige con 2018 maximizando F1 y no se toca al probar en 2019.
- **Baseline.** Un modelo muy simple contra el cual comparar. Usamos dos: la prevalencia (siempre la misma probabilidad) y la **tabla histórica** (promedio de accidentes por comuna, hora y tipo de día).
- **Regresión logística** (aditiva: cada variable suma su efecto; con interacciones: el efecto de una depende de otra, como la hora según sea día laboral o domingo) y **gradient boosting** (muchos árboles pequeños, cada uno corrige los errores del anterior; captura relaciones complicadas pero es menos legible).
- **Bootstrap por semanas.** Para saber si la mejora de la lluvia es real o suerte, se recalcula la diferencia 200 veces con muestras armadas de semanas completas (las horas de una misma semana no son independientes). Si el intervalo de confianza al 95 % no incluye el cero, la mejora se distingue de cero. No significa que sea grande: puede ser pequeña y real.

**Qué hay aquí**

| Archivo o carpeta | Qué es |
|---|---|
| `modelo_base_sin_lluvia.py` → `resultados_base/` | Cinco modelos solo con calendario (el piso, la tabla histórica, dos logísticas y gradient boosting) |
| `modelo_con_lluvia.py` → `resultados_lluvia/` | La comparación central: cada modelo con y sin lluvia, y el intervalo de confianza de la diferencia |
| `experimento_ciclica.py` → `resultados_ciclica/` | Experimento (sin lluvia, 10 variantes, probadas en 2019 y 2020): ¿mejora codificar la hora y el día con seno y coseno? |
| `guardar_modelo_lluvia.py` → `modelo_lluvia/` | Guarda el **modelo final** con lluvia, versionado (`v1`), listo para publicar |
| `generar_predicciones_lluvia.py` → `data/procesado/predicciones_lluvia/` | Genera la tabla de predicciones que se sube a S3 y se consulta con Athena |
| `guardar_modelo.py` → `modelo_sin_lluvia.joblib` | Guarda el modelo de referencia sin lluvia (logística con interacciones, entrenado hasta 2019). **Ningún script lee este archivo**: el Simulador usa el modelo con lluvia publicado en AWS. Queda como referencia |
| `evaluacion_modelo/` | Los análisis de evaluación del modelo con lluvia (errores por segmento, hiperparámetros, curvas de aprendizaje, impacto de negocio y casos concretos) y los modelos de calendario sobre las mismas filas que los modelos con lluvia |

**Cómo se ejecutan** (desde la raíz):

```
python 02_modelo/modelo_base_sin_lluvia.py --grilla 01_preparacion_datos/salidas_accidentes/grilla_comuna_hora.csv.gz --salida 02_modelo/resultados_base
python 02_modelo/modelo_con_lluvia.py --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/resultados_lluvia
python 02_modelo/experimento_ciclica.py --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/resultados_ciclica
python 02_modelo/guardar_modelo_lluvia.py --grilla data/procesado/grilla_con_lluvia.csv.gz --version v1
python 02_modelo/generar_predicciones_lluvia.py --grilla data/procesado/grilla_con_lluvia.csv.gz --version v1
```

Dos avisos: `generar_predicciones_lluvia.py` necesita además `pyarrow`, y `guardar_modelo_lluvia.py` toma los hiperparámetros de `evaluacion_modelo/resultados_hiperparametros/mejores_hiperparametros.json`, así que antes hay que haber corrido `evaluacion_modelo/02_busqueda_hiperparametros.py` (el archivo ya está en el repositorio; si no, ese script lo vuelve a generar en unos 25 minutos).

#### Modelo base: solo calendario

Lee la grilla sin lluvia y **excluye** los corregimientos 50, 70 y 90 (casi no tienen accidentes; en esas celdas no hay nada que aprender). Prepara estas variables: `tipo_dia` (domingo o festivo, sábado, laboral), `franja` (madrugada de 0 a 5 h, pico de la mañana de 6 a 8, día de 9 a 15, pico de la tarde de 16 a 19, noche de 20 a 23), `anio_c` (año menos 2014) y tres cruces (hora × tipo de día, comuna × franja, comuna × tipo de día). Elige el umbral entrenando con 2014 a 2017 y probando en 2018; el modelo final entrena con 2014 a 2018 y se evalúa en 2019 (una sola vez), 2020 y 2021.

**Por qué primero sin lluvia:** para saber cuánto puede predecir el calendario solo. La lluvia solo vale si mejora sobre eso. **Por qué varias familias de modelos:** simple (tabla), lineal (logística) y ensamble (gradient boosting), para no depender de uno solo y ver si la complejidad aporta.

Resultados en 2019 (año de prueba), sobre las mismas filas que los modelos con lluvia (sin las horas sin dato de lluvia; el gradient boosting usa los hiperparámetros que eligió la búsqueda):

| Modelo (solo calendario) | PR-AUC | ROC-AUC | Captura del 10 % |
|---|---|---|---|
| Azar (prevalencia) | 0,1253 | 0,500 | 0,10 (por definición)* |
| Tabla histórica | 0,3143 | 0,751 | 0,291 |
| Logística aditiva | 0,3062 | 0,745 | 0,286 |
| Logística con interacciones | 0,3160 | 0,753 | 0,293 |
| Gradient boosting | 0,3154 | 0,752 | 0,295 |

\* En los archivos de resultados el modelo de prevalencia aparece con 0,037 en esa columna. Es un artefacto de los empates: como todas sus probabilidades son iguales, el "10 % de arriba" sale arbitrario. Un modelo al azar captura, en promedio, el 10 %.

Esta tabla sale de `evaluacion_modelo/06_calendario_mismas_filas.py` (`evaluacion_modelo/resultados_calendario/calendario_mismas_filas.csv`). `resultados_base/` es la primera corrida, hecha antes de tener la lluvia y con todas las filas de la grilla (prevalencia 2019 = 0,1258): sus cifras son casi iguales (por ejemplo, tabla histórica 0,3145 y gradient boosting de referencia 0,3151).

Lectura honesta: los cuatro modelos reales quedan entre 0,306 y 0,316 y **la tabla histórica simple casi empata con los complicados.** El calendario tiene una estructura fuerte (hora, día, comuna) y una tabla de promedios ya la captura casi toda. En 2020 el PR-AUC baja a 0,23-0,24 y en enero a junio de 2021 queda en 0,25. La caída es real, pero esos años también tuvieron menos accidentes por hora (la prevalencia bajó a 0,098 en 2020 y a 0,104 en 2021), así que, medido contra el azar, el modelo sigue siendo entre 2,4 y 2,5 veces mejor en los tres años: lo que cambió fue el contexto de la pandemia, no que el modelo dejara de funcionar. En `resultados_base/` también están las curvas precisión-recall, la calibración ("cuando el modelo dice X %, ¿pasa X %?"), el efecto de cada hora en la logística aditiva (`fig_coef_hora.png`) y todos sus coeficientes (`coeficientes_logit_aditiva.csv`).

**Cómo leer esos coeficientes.** Están en la escala de la regresión logística: no son probabilidades, solo importan el signo (positivo sube el riesgo, negativo lo baja) y el tamaño relativo. Por ejemplo, la comuna 10 (La Candelaria) es la que más lo sube (+1,42), seguida de la 5 (Castilla, +0,89) y la 11 (Laureles Estadio, +0,73); las que más lo bajan son la 60 (San Cristóbal, −1,37), la 2 (Santa Cruz, −1,08) y la 80 (San Antonio de Prado, −1,05). Entre las horas, las 17, 18 y 7 h lo suben (+0,67, +0,63 y +0,62) y las 3 y 2 de la madrugada lo bajan mucho (−1,78 y −1,62). El domingo es el día que más lo baja (−0,50; los demás días van entre −0,19 y −0,23).

#### Modelo con lluvia: la comparación central

Lee `grilla_con_lluvia.csv.gz`, excluye 50, 70 y 90 y quita las filas **sin dato de lluvia en todos los modelos** (46.475 filas, 3,8 %), para que todas las comparaciones sean sobre exactamente las mismas filas. Las variables de lluvia van en escala `log(1 + mm)` (un aguacero enorme no pesa desproporcionadamente frente a una lluvia moderada, y el cero queda en cero): lluvia de la hora, acumulados de 3, 6 y 24 horas, horas secas, indicador de lluvia, y la lluvia de la hora y de 3 horas separada por franja (para que pueda pesar distinto en hora pico que de madrugada).

Cinco modelos, en pares de la **misma familia** (la única diferencia entre los dos del par es la lluvia): logística sin lluvia, logística con lluvia, logística con lluvia por franja, gradient boosting sin lluvia y gradient boosting con lluvia. Las cifras son las de la configuración «ajustado» de `evaluacion_modelo/resultados_hiperparametros/` (hiperparámetros elegidos por la búsqueda con validación cruzada temporal, corrida en el computador del equipo con scikit-learn 1.8.0): es el mismo modelo final que se guarda en `modelo_lluvia/`. `modelo_con_lluvia.py` (`resultados_lluvia/`) es la primera corrida, con los hiperparámetros de referencia: da casi lo mismo (gradient boosting con lluvia 0,3207 y +0,0051 [+0,0030; +0,0073]); como la parada temprana automática del gradient boosting depende de la versión de scikit-learn, esa configuración da 0,3202 en el computador del equipo.

| Modelo | PR-AUC 2019 | ROC-AUC | Captura del 10 % |
|---|---|---|---|
| `logit_base` (C = 1) | 0,3160 | 0,7528 | 0,2931 |
| `logit_lluvia` (C = 0,1) | 0,3183 | 0,7533 | 0,2949 |
| `logit_lluvia_franja` (C = 0,3) | 0,3192 | 0,7535 | 0,2951 |
| `gb_base` | 0,3154 | 0,7521 | 0,2945 |
| `gb_lluvia` | 0,3215 | 0,7531 | 0,2952 |

Diferencia de PR-AUC en 2019 (con lluvia menos base), con intervalo de confianza del 95 % por semanas:

- logística: **+0,0023** [+0,0013; +0,0033]
- logística con lluvia por franja: **+0,0032** [+0,0017; +0,0048]
- gradient boosting: **+0,0061** [+0,0039; +0,0082]

**Cómo interpretarlo sin exagerar:** "la lluvia aporta" significa que la mejora es real, porque el intervalo no incluye el cero. Pero es **pequeña**: de 0,3154 a 0,3215 como máximo (gradient boosting), y en la captura del 10 % superior pasa de 0,2945 a 0,2952 (29,5 % en los dos casos al redondear). En 2020 y 2021 la diferencia es prácticamente nula (entre −0,0014 y +0,0011; en 2020 el boosting con lluvia queda incluso por debajo de su base: 0,2365 contra 0,2379), y para esos dos años el script no calcula intervalos de confianza, solo las diferencias puntuales. Con las tres reglas de calidad la conclusión es la misma. Los coeficientes de lluvia de la logística no se leen uno a uno como "efecto de X": las variables de lluvia están muy relacionadas entre sí y un coeficiente aislado puede engañar. Por ejemplo, en `coeficientes_lluvia.csv` (logística con lluvia por franja, variables estandarizadas) `llueve` sale con +0,052 y la lluvia de 3 horas en la hora pico de la mañana con +0,048, pero las horas secas, la lluvia de 24 horas y la de la madrugada salen negativas (−0,026, −0,021 y −0,020): son valores pequeños y algunos de signo poco intuitivo, algo esperable cuando las variables se parecen entre sí.

#### El modelo final (`modelo_lluvia/`, versión `v1`)

- **Qué es:** gradient boosting con lluvia (100 iteraciones, 31 hojas, tasa de aprendizaje 0,08, mínimo 20 muestras por hoja), entrenado con 2014 a 2018. Usa 12 variables (`comuna_cod`, `hora`, `dia_semana`, `mes`, `festivo`, `anio_c`, `ll`, `ll3`, `ll6`, `ll24`, `secas`, `llueve`) y las 18 unidades (comunas 1 a 16 y los códigos 60 y 80).
- **Umbral de alerta:** 0,2035 (en la ficha, 0,2034757885), elegido entrenando hasta 2017 y probando en 2018, con el valor que maximiza F1.
- **Resultados:** PR-AUC de 0,3215 en 2019, 0,2365 en 2020 y 0,2523 en enero a junio de 2021. En 2019 genera 25.781 alertas con 8.019 aciertos (precisión 0,311 y recall 0,4168). Es el `gb_lluvia` de la tabla de arriba; su gemelo sin lluvia, `gb_base`, da 0,3154 en 2019. Con los hiperparámetros de referencia (hasta 300 iteraciones con parada automática) daba 0,3202 en el computador del equipo; el modelo final fija 100 iteraciones sin parada temprana, y por eso es reproducible.
- **Archivos:** `modelo_gb_lluvia_v1.joblib` (168 KB; guarda solo el estimador y la lista de columnas en su orden, sin pandas, para que quepa en una función Lambda), `ficha_modelo_v1.json` (versión, umbral, métricas, librerías) y `ejemplos_prueba_v1.json` (5 horas reales de 2019 con la probabilidad esperada, para probar la API).
- **Versiones:** se guardó con Python 3.11.3, scikit-learn 1.8.0, numpy 2.3.5 y joblib 1.5.3. Esas tres librerías son las mismas de la capa de la función Lambda (que corre en Python 3.12). Si el archivo se abre con otra versión de scikit-learn, la librería avisa.
- **Ojo con el año:** según la ficha del modelo, `anio_c` (el año menos 2014) se extrapola para años posteriores a 2018. Sirve para el ejercicio, no para predecir años lejanos.

**Las predicciones** (`data/procesado/predicciones_lluvia/version_modelo=v1/anio=<año>/`): 383.014 filas en Parquet (2019: 153.561; 2020: 153.302; enero a junio de 2021: 76.151), con las columnas `comuna_cod`, `fecha`, `hora`, `probabilidad`, `alerta` (1 si la probabilidad supera el umbral), `y_real` y `periodo`. El script no entrena nada: carga el modelo ya guardado, comprueba que reproduce los 5 ejemplos de la API y las alertas de la ficha, y **solo predice los periodos que el modelo no vio al entrenar** (no se guardan las de 2014 a 2018 porque no serían una evaluación honesta).

#### Experimento: codificación cíclica de la hora y el día

Probamos si la hora (0 a 23) y el día (0 a 6) mejoran el modelo al codificarlos con seno y coseno. **No mejoran:** reemplazar la codificación por categorías empeora la logística (la accidentalidad tiene dos picos al día, mañana y tarde, y un solo ciclo es una onda suave; la semana tampoco es una curva suave); agregarlos encima no cambia nada; y en gradient boosting no hay diferencia (los árboles ya parten la hora donde conviene). Se mantiene el modelo actual. Resultados en `resultados_ciclica/`.

#### `evaluacion_modelo/`: evaluar el modelo con lluvia

Evalúa el modelo con lluvia más a fondo, sin modificar los scripts anteriores. Usa el mismo protocolo del proyecto (umbral con 2018; modelo final con 2014 a 2018 probado en 2019; robustez en 2020 y 2021) y las mismas 18 unidades.

| Script | Qué hace | Resultados | Tiempo |
|---|---|---|---|
| `comun.py` | Marco común (datos, modelos y cortes de tiempo); no se ejecuta solo | | |
| `02_busqueda_hiperparametros.py` | Búsqueda sistemática de hiperparámetros con validación cruzada temporal | `resultados_hiperparametros/` | unos 25 min |
| `01_errores_por_segmento.py` | Errores por comuna, franja, tipo de día, hora y lluvia | `resultados_errores/` | 25 s |
| `04_impacto_negocio.py` | Impacto de negocio con supuestos escritos y comparación con la tabla histórica | `resultados_negocio/` | 30 s |
| `05_casos_concretos.py` | Casos concretos con su explicación | `resultados_casos/` | 35 s |
| `03_curvas_aprendizaje.py` | Curvas de aprendizaje y diagnóstico de sesgo y varianza | `resultados_curvas/` | 3 min |

**Cómo se ejecutan.** Se necesita `data/procesado/grilla_con_lluvia.csv.gz` ya generada. **Se corre primero el 02**, porque deja `mejores_hiperparametros.json`, que leen los demás (si falta, los demás avisan y usan los hiperparámetros originales). Si el 02 se interrumpe, se vuelve a lanzar el mismo comando y continúa donde quedó.

```
python 02_modelo/evaluacion_modelo/02_busqueda_hiperparametros.py --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_hiperparametros
python 02_modelo/evaluacion_modelo/01_errores_por_segmento.py     --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_errores
python 02_modelo/evaluacion_modelo/04_impacto_negocio.py          --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_negocio
python 02_modelo/evaluacion_modelo/05_casos_concretos.py          --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_casos
python 02_modelo/evaluacion_modelo/03_curvas_aprendizaje.py       --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_curvas
python 02_modelo/evaluacion_modelo/06_calendario_mismas_filas.py  --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_calendario
```

**Qué encontramos en cada uno** (2019 es el año de prueba):

- **Hiperparámetros** (3 pliegues que respetan el tiempo: entrenar 2014-2015 y validar 2016, hasta 2016 y validar 2017, hasta 2017 y validar 2018). En la logística se probaron 7 valores de C por familia y todos quedan a menos de 0,0011 de PR-AUC entre sí. En gradient boosting, 14 configuraciones al azar más la original, cada una con 25 a 300 árboles: la mejor y la peor quedan a menos de 0,002, mientras que de un año de validación a otro el PR-AUC cambia ±0,016. La mejor configuración del gradient boosting con lluvia es casi la original: misma tasa de aprendizaje (0,08) y mismas 31 hojas, y solo cambia el número de árboles (100 fijos; la original permitía hasta 300 con la parada automática de scikit-learn). En 2019 el PR-AUC pasa de 0,3202 a 0,3215 (+0,0013, según `resultado_final_actual_vs_ajustado.csv`): el proyecto ya estaba en la meseta y afinar no cambia nada apreciable. Con los hiperparámetros elegidos, la lluvia suma en 2019: logística +0,0023, logística con franja +0,0032, gradient boosting +0,0061 [+0,0039; +0,0082].
- **Errores por segmento** (umbral 0,2035). Dentro de cada comuna, el modelo ordena las horas entre 1,4 y 1,7 veces mejor que la frecuencia de esa comuna (mediana 1,6): es parejo. Con un umbral único, las alertas se concentran en 4 comunas (Castilla, La Candelaria, Laureles Estadio y Robledo); en 10 de las 18 comunas el recall es menor del 2 % y ahí ocurrió el 30,8 % de las horas con accidente de 2019. Por franja, funciona mejor en las horas pico (recall de 0,57 por la mañana y 0,55 por la tarde) y peor en la madrugada (0,12) y la noche (0,25); domingos y festivos se ordenan peor (PR-AUC 0,179 contra 0,351 en días laborales). En 2019 el modelo predice 0,117 en promedio y la frecuencia real fue 0,125 (subestima más en La Candelaria). El modelo sin lluvia subestima las horas lluviosas entre 1,6 y 3,2 puntos porcentuales y el modelo con lluvia entre 0,3 y 1,5: **la lluvia ayuda más a calibrar que a ordenar.**
- **Curvas de aprendizaje** (se mide en "veces sobre el azar" = PR-AUC / frecuencia). Con todos los datos (se entrena con 2014 a 2017 y se valida en 2018), gradient boosting entrena en 2,63 y valida en 2,62: **no sobreajusta**. Con solo el 5 % de los datos sí (3,9 contra 2,44). La validación llega al máximo con unos 140 árboles y después baja despacio mientras el entrenamiento sigue subiendo; con 100 árboles estamos en el punto bueno. La logística está plana desde el 25 % de los datos. Diagnóstico: el modelo está limitado por la información de las variables (calendario y lluvia) y por el azar propio de los accidentes; ni más datos, ni más árboles, ni otro C lo mueven mucho.
- **Impacto de negocio** (supuestos en el encabezado de `04_impacto_negocio.py`). Vigilando el 10 % de las comuna-hora de cada día se cubre el 29,5 % de las horas con accidente con el modelo final, 29,1 % con la tabla histórica y 10,0 % al azar. Para cubrir el 30 % hay que vigilar el 10,3 % de las horas con el modelo (10,4 % con la tabla). Por día (421 comuna-hora, 52,7 con accidente): vigilando 42 se cubren 15,6 con el modelo, 15,4 con la tabla y 5,3 al azar. Con el umbral del proyecto salen 71 alertas por día: 22 aciertos y 49 falsas alarmas. La lluvia suma unas 0,2 horas con accidente cubiertas por día frente a la tabla histórica. Los escenarios de "accidentes evitados" (vigilancia del 5, 10 y 20 %) son **hipotéticos**: no medimos ese efecto ni inventamos costos. Si el equipo consigue costos reales, el script acepta `--costo-accidente` y `--costo-hora-vigilancia`.
- **Casos concretos** (elegidos por regla y no a dedo, todos de 2019): un acierto con lluvia, una falsa alarma, un accidente no previsto y la hora en que más cambió la predicción por la lluvia, más la lista de riesgo de un día. Cada caso trae su explicación (cuánto sube o baja cada grupo de variables frente a una hora típica). En las horas con lluvia, la lluvia cambia las probabilidades en una mediana de ×1,15.

---

### 4.4 `03_aws/`: almacenamiento y procesamiento de grandes datos

**Qué hay aquí**

```
03_aws/
  README.md              El paso a paso de todo lo que se construyó en AWS (16 pasos: qué, por qué, cómo y resultado)
  docs/BITACORA.md       El registro cronológico del trabajo en AWS: pasos, problemas y soluciones
  docs/capturas/         Capturas de pantalla de los pasos
  glue/                  Los 4 jobs de Glue (3 de PySpark y 1 de Python shell)
  queries/               Las consultas SQL de Athena, en orden (01 a 06)
  step_functions/        La definición de la orquestación (JSON)
  api/                   La función Lambda del modelo y su prueba funcional
```

**Para qué sirve.** Reconstruir en la nube, con procesamiento distribuido, lo que hacemos en el computador con `01_preparacion_datos/`, y publicar el modelo.

**Cómo está armado**

- **S3** guarda todo en zonas: `raw/` (originales, sin tocar), `silver/` (limpio, en Parquet particionado por año), `gold/` (listo para modelar, en Parquet e Iceberg), `reference/` (datos de apoyo, como la lista de estaciones de cada comuna), `models/` (el modelo versionado), `gold/predicciones/` y `gold/tablero_victimas/` (la tabla de víctimas del tablero). Hay además una carpeta de apoyo, `lambda_layers/` (la capa con scikit-learn). Los resultados de las consultas de Athena se guardan en un bucket de S3 aparte de la cuenta.
- **Cuatro jobs de Glue.** Tres de PySpark, que repiten en Spark los pasos de `01_preparacion_datos/`: `lluvia_estacion_hora` (los 1.697 archivos del SIATA a lluvia por estación y hora), `accidentes_silver` (accidentes limpios) y `grilla_con_lluvia` (la grilla comuna × hora con lluvia). Y uno de Python shell, `tablero_victimas`, que construye la tabla de víctimas del tablero (una fila por víctima).
- **Step Functions** encadena los cuatro jobs: `lluvia_estacion_hora`, `accidentes_silver` y `tablero_victimas` corren en paralelo y, cuando terminan, corre `grilla_con_lluvia`. Una ejecución completa tarda unos 7 minutos y reconstruye `silver` y `gold` desde `raw/`.
- **Athena** consulta todo con SQL (tablas `bronze_*`, `silver_*`, `gold_grilla_parquet`, `gold_grilla_iceberg` y `gold_predicciones`). La tabla Iceberg guarda versiones: permite corregir un dato con `UPDATE` y consultar cómo era antes.
- **Lambda + API Gateway** publican el modelo: `POST /predecir` (probabilidad para una comuna, fecha, hora y lluvia) `GET /salud` (versión, umbral y métricas) y `GET /datos/victimas` (la tabla de víctimas del tablero), con clave en el encabezado `x-api-key`.

**Resultados.** Las tablas de AWS dieron **exactamente** los mismos totales que el computador (por ejemplo, 1.172.697 filas de lluvia por estación y hora, 189.101 accidentes y 1.426.320 filas en la grilla), y las predicciones consultadas en Athena coinciden con las del script local. Los jobs de Spark duran entre 1 min 47 s y 3 min 19 s con 5 workers, el de Python shell 19 s con 1 DPU, y la orquestación completa unos 7 minutos. La tabla de víctimas de AWS es idéntica, byte por byte, a la que usa el tablero en el repositorio.

**Cómo se repite.** En una cuenta de AWS, siguiendo [`03_aws/README.md`](03_aws/README.md), que también explica cómo borrar todo al terminar. Cuando se eliminen los recursos, esa guía permite volver a crearlos.

**Límite.** El procesamiento de datos corre completo en AWS, pero el **entrenamiento del modelo y la generación de las predicciones se hacen en el computador** y sus archivos se suben a S3. La API recibe la lluvia como dato; no está conectada al SIATA en tiempo real.

---

### 4.5 `04_dashboard/`: el tablero

**`04_dashboard/`** es el tablero del proyecto. Tiene seis pestañas: las cuatro primeras muestran solo accidentes (MEData, 2014 a septiembre de 2021, sin lluvia), la quinta, **Lluvia**, mide cuánto cambia el riesgo de accidente cuando llueve (con la lluvia del SIATA) y la sexta, el **Simulador**, está conectada al modelo publicado en AWS. Se ejecuta como se explica en la sección 3.

| Archivo o carpeta | Para qué sirve |
|---|---|
| `app.py` | La página: filtros, cifras de arriba y las pestañas |
| `pestanas/` | Un archivo por pestaña (`cuando.py`, `quienes.py`, `como.py`, `donde.py`, `lluvia.py`, `simulador.py`), cada uno con una función por gráfico, una por título y `render()` |
| `tema.py` | Colores y estilos (si cambia un color, es aquí) |
| `graficos.py` | Los gráficos que se repiten (barras, mapas de calor, líneas) |
| `datos.py` | Carga de los datos (de AWS, con el archivo local de respaldo) y cálculos comunes |
| `api_modelo.py` | El cliente de la API (el modelo y la tabla de víctimas); traduce los errores a mensajes claros |
| `preparar_datos.py` | Genera `datos/victimas.csv.gz` desde la base original de MEData |
| `preparar_lluvia.py` | Calcula las cifras de la pestaña Lluvia (comparación con horas secas iguales y márgenes de error por días) y las guarda en `datos/lluvia.json` |
| `preparar_mapa.py` | Convierte el GeoJSON de comunas y corregimientos de GeoMedellín en `datos/comunas.json`, el mapa de la pestaña Lluvia (solo hace falta para regenerarlo) |
| `verificar_datos_aws.py` | Compara la tabla de víctimas de AWS con la local y dice si son idénticas |
| `datos/` | `victimas.csv.gz` (1,6 MB; la misma tabla que entrega AWS, sirve de respaldo), `lluvia.json` (resultados de la pestaña Lluvia) y `comunas.json` (límites de las comunas para su mapa) y `meta.json` |
| `fuentes/` | La tipografía de los gráficos (TeX Gyre Heros Condensed, licencia GUST) |
| `.streamlit/` | `config.toml` (colores), `secrets.toml` (dirección y clave de la API) y `secrets.toml.ejemplo` (la plantilla) |
| `requirements.txt` | Las librerías que necesita |
| `README.md` | Cómo ejecutar el tablero, qué hay en cada pestaña y los detalles de cálculo |

**Qué responde cada pestaña**

| Pestaña | Pregunta | Gráficos | Selector propio |
|---|---|---|---|
| Cuándo | ¿Cuándo ocurren? | Accidentes por año (con el cambio frente al año anterior), mapa de calor día de la semana × hora, accidentes por día de la semana y promedio por mes (solo 2014 a 2019, sin los años de pandemia) | Ninguno |
| Quiénes | ¿A quiénes lesionan? | Víctimas por tipo de víctima y por edad; cada gráfico muestra a la izquierda cuántas víctimas y a la derecha cuántos muertos por cada 1.000 víctimas | Sexo de la víctima: Todas, Hombres o Mujeres |
| Cómo ocurren | ¿Qué clase de accidente es? | Víctimas y gravedad por clase de accidente, clase × tipo de víctima, y el promedio mensual de accidentes de cada clase año por año (hay que elegir al menos tres años) | Ninguno |
| Dónde | ¿Dónde cambia el perfil y dónde se accidenta más de noche? | Comuna × tipo de víctima y porcentaje de accidentes de noche por comuna (en la misma fila, con el mismo orden de comunas), y abajo los accidentes y los muertos de cada comuna | "Ordenar por": Más peatones, Más víctimas o Más de noche |
| Lluvia | ¿Cambia el riesgo de accidente cuando llueve? | Probabilidad de accidente con lluvia frente a horas secas iguales (dos barras), mapa del aumento por comuna, aumento por franja del día, por tipo de día (laboral o no) y por cantidad de lluvia, y cuánto pesa la lluvia frente a la hora, la comuna y el tipo de día | Ninguno (muestra todo el periodo) |
| Simulador | ¿Cuánto cambia el riesgo cuando llueve en una comuna, día y hora concretos? | Probabilidad del modelo en tres escenarios de lluvia (sin lluvia, ligera y fuerte), comparada con el umbral de alerta | Comuna, día, hora, festivo y tipo de lluvia |

**Cómo se calcula** (el detalle está en `04_dashboard/README.md`)

- **Accidente** = un `Radicado` distinto (un incidente con al menos una víctima). **Víctima** = una fila de la base (persona herida o muerta).
- **Muertos por 1.000 víctimas** = muertos / víctimas × 1.000; solo se muestra si el grupo tiene al menos 100 víctimas y 5 muertos.
- **Accidente de noche** = ocurre entre las 10 p. m. y las 6 a. m. (de la hora 22 a la 5). El **margen de error** de las proporciones es el intervalo de Wilson al 95 %. En el gráfico de noche por comuna se pinta de ámbar una comuna solo si es una de las tres de mayor porcentaje (una sola si se eligieron menos de seis comunas), tiene al menos 1.000 accidentes y el límite inferior de su margen de error queda por encima del promedio de la ciudad; el margen no se dibuja, pero decide el color. Las comunas con menos de 1.000 accidentes se rotulan "pocos casos" en vez de dibujarse. En Quiénes y Cómo ocurren, azul = los muertos por 1.000 víctimas del grupo superan el promedio.
- **Los gráficos son imágenes** (matplotlib): no muestran información al pasar el cursor; la interactividad está en los filtros y selectores.

**Cómo funciona la pestaña Lluvia.** Compara cada hora con lluvia (0,1 mm o más en la estación del SIATA de la comuna) con horas secas **de la misma comuna, hora del día, tipo de día y año**; no se compara con todas las horas secas porque la lluvia cae sobre todo de noche, cuando hay menos accidentes, y esa comparación hace parecer que con lluvia hay menos. Resultado: con lluvia la probabilidad de que haya un accidente en una comuna y hora es **16 % mayor** (entre 12 % y 17 % según cómo se agrupen las horas; margen de error de 14 % a 19 %, calculado remuestreando días completos). El mapa muestra que el aumento se distingue en 8 de las 16 comunas (sobre todo La América, Laureles Estadio y Guayabal) y en las otras no se distingue. Por franja del día es mayor de 4 a. m. a 8 a. m. (+46 %); en días laborales es de +21 % y en fines de semana y festivos de +6 %; y no crece con la cantidad de lluvia (la ligera ya lo produce). Frente a la hora del día (un accidente es 9 veces más probable a las 5 p. m. que a las 3 a. m.) y la comuna (7,6 veces entre La Candelaria y Santa Cruz), la lluvia pesa poco (1,16 veces), lo que es coherente con que al modelo le sume solo unas milésimas de PR-AUC. La pestaña mide si hay un accidente, no qué tan graves son (la gravedad y las clases quedan calculadas en `lluvia.json`, sin dibujarse). El aumento se distingue en siete de los ocho años (en 2020 no). Son asociaciones, no causas. El detalle de cálculo está en `04_dashboard/README.md`.

**Cómo funciona el Simulador.** Muestra el modelo final con lluvia (`v1`, gradient boosting; sus variables, hiperparámetros, umbral y resultados están en «El modelo final», sección 4.3). Con un solo llamado a la API trae los tres escenarios para la misma comuna, día y hora: **sin lluvia**, **ligera** (0,5 mm en la hora, 1 mm en 3 h, 1,5 mm en 6 h y 3 mm en 24 h) y **fuerte** (8, 15, 20 y 30 mm), más una opción personalizada. Avisa si la fecha elegida es una que el modelo vio al entrenar (hasta 2018) o posterior a junio de 2021. Los escenarios son ilustrativos: muestran una asociación observada, no una causa.

**Límites del tablero.** El 9 % de las víctimas no trae comuna (en 2021 sube a 13 %): cuenta en los totales de la ciudad y en las pestañas que no son por comuna, pero no aparece en Dónde. 2021 llega hasta septiembre, por eso se muestra rayado y no se compara con un año completo. Los conteos por comuna no consideran cuántas personas o vehículos circulan.

---

## 5. Parámetros y supuestos del proyecto

Estos valores son propios del proyecto; no vienen del SIATA ni de MEData. Cada uno lleva su justificación y ninguno se presenta como una verdad externa.

| Parámetro | Valor | Por qué |
|---|---|---|
| Unidad de análisis | Una comuna en una hora | La pregunta es "¿habrá un accidente en esta comuna en esta hora?" |
| Variable objetivo `y` | 1 si hubo al menos un accidente con víctimas | Define un problema de clasificación binaria |
| Unidades del modelo | 18: comunas 1 a 16 y los corregimientos 60 (San Cristóbal) y 80 (San Antonio de Prado) | Se excluyen 50 (Palmitas), 70 (Altavista) y 90 (Santa Elena), que casi no tienen accidentes (menos del 1 % de sus horas, contra más del 3 % en cualquiera de las 18 unidades) |
| Estaciones candidatas | Solo las básicas y con datos desde 2014 (18) | Misma regla en todo el periodo |
| Estaciones por comuna | Hasta 4: la propia primero y luego las más cercanas | Respaldo si falla la primera |
| Lectura válida | Mayor o igual a 0 y menor o igual a 5 mm | El -999 es "sin dato"; más de 5 mm en una lectura es falla del sensor |
| Un sensor cuenta en una hora | Al menos 54 de 60 minutos con lectura válida (90 %) | Evita horas "falsamente secas" |
| Regla de calidad | C: por sensor | Pierde menos datos buenos sin aceptar datos dudosos |
| Lluvia de la estación | Promedio de p1 y p2 si ambos cuentan | Son pluviómetros redundantes |
| "Llueve" | 0,1 mm o más en la hora | Convención nuestra: cualquier lluvia medible cuenta. Como el pluviómetro es de balancín y se vuelca cada 0,254 mm, 0,1 mm o más significa que hubo al menos una vuelta |
| Horas secas | Con tope de 72 horas | Supuesto nuestro: pensamos que pasados 3 días "más seco" ya no aporta información distinta |
| Acumulados | 3, 6 y 24 horas | Hipótesis: el agua de horas anteriores deja el pavimento mojado |
| Transformación de la lluvia | `log(1 + mm)` | Un aguacero enorme no pesa desproporcionadamente |
| Validación | Entrenar 2014 a 2018, probar 2019; robustez en 2020 y enero a junio de 2021 | El modelo real predice el futuro con datos del pasado |
| Métrica principal | PR-AUC | La clase positiva es rara (cerca del 12,5 %) |
| Umbral de alerta | 0,2035 | Maximiza F1 entrenando hasta 2017 y probando en 2018, sin tocar 2019 |
| Intervalo de confianza | Bootstrap por semanas, 200 repeticiones | Las horas de una misma semana no son independientes |
| Vigilancia del 10 % (supuesto de negocio) | Vigilar el 10 % de las comuna-hora de cada día; los escenarios hipotéticos de "accidentes evitados" usan 5, 10 y 20 % | Sin costos reales, es un supuesto y así se dice |

---

## 6. Reproducir todo de principio a fin

**Antes de empezar.** Python 3.11 y estas librerías:

```
pip install pandas numpy scikit-learn matplotlib joblib pyarrow streamlit
```

Los comandos se escriben desde la raíz del repositorio. Los resultados de `modelo_base_sin_lluvia.py` y `modelo_con_lluvia.py` (`resultados_base/`, `resultados_lluvia/`) se obtuvieron con pandas 3.0.5, scikit-learn 1.9.1, numpy 2.5.3 y matplotlib 3.11.2. Los de `evaluacion_modelo/` y el modelo final `v1` se corrieron en el computador del equipo con scikit-learn 1.8.0 (la versión de la capa de Lambda): son las cifras que se citan en este documento. Con otras versiones los números pueden variar en la tercera o cuarta cifra decimal, y si el archivo del modelo se abre con otra versión scikit-learn avisa.

```
# 1. Datos de accidentes (MEData ya está en data/raw/accidentes)
python 01_preparacion_datos/preparar_accidentes.py --entrada data/raw/accidentes/Mede_Victimas_inci.csv --salida 01_preparacion_datos/salidas_accidentes

# 2. Lluvia del SIATA (primero --dry-run para ver cuánto pesa)
python 01_preparacion_datos/descargar_siata.py --estaciones 01_preparacion_datos/estaciones_a_descargar.csv --prioridad 1
python 01_preparacion_datos/auditoria_siata.py --raw data/raw/siata --salida data/procesado
python 01_preparacion_datos/mapa_comuna_estacion.py --estaciones 01_preparacion_datos/estaciones_a_descargar.csv --incidentes 01_preparacion_datos/salidas_accidentes/incidentes_limpio.csv.gz --salida 01_preparacion_datos/comuna_estaciones.csv
python 01_preparacion_datos/lluvia_horaria.py --raw data/raw/siata --mapa 01_preparacion_datos/comuna_estaciones.csv --grilla 01_preparacion_datos/salidas_accidentes/grilla_comuna_hora.csv.gz --salida data/procesado

# 3. Modelos
python 02_modelo/modelo_base_sin_lluvia.py --grilla 01_preparacion_datos/salidas_accidentes/grilla_comuna_hora.csv.gz --salida 02_modelo/resultados_base
python 02_modelo/modelo_con_lluvia.py --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/resultados_lluvia
python 02_modelo/evaluacion_modelo/02_busqueda_hiperparametros.py --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_hiperparametros
#    (después los otros cuatro scripts de evaluacion_modelo; los comandos están en la sección 4.3)

# 4. Modelo final y predicciones
python 02_modelo/guardar_modelo_lluvia.py --grilla data/procesado/grilla_con_lluvia.csv.gz --version v1
python 02_modelo/generar_predicciones_lluvia.py --grilla data/procesado/grilla_con_lluvia.csv.gz --version v1

# 5. Tablero
python -m streamlit run 04_dashboard/app.py
```

La parte de AWS (Glue, Athena, Step Functions, API) se reproduce con [`03_aws/README.md`](03_aws/README.md).

---

## 7. Resultados principales

Los resultados del trabajo, con los números que verificamos en este repositorio. El detalle del modelo con lluvia está en [`02_modelo/evaluacion_modelo/README.md`](02_modelo/evaluacion_modelo/README.md), y cada paso de AWS (qué, por qué, cómo y resultado) está en [`03_aws/README.md`](03_aws/README.md).

- **Problema.** Es una clasificación binaria: dada una comuna y una hora, ¿hay al menos un accidente con víctimas?
- **Validación.** Validamos en el tiempo: entrenamos con 2014 a 2018 y probamos en 2019, sin mezclar años; 2020 y enero a junio de 2021 son pruebas de robustez.
- **Métrica.** Usamos PR-AUC porque solo cerca del 12,5 % de las comuna-hora tiene accidente; la exactitud no sirve con una clase tan rara.
- **El calendario ya predice casi todo.** Una tabla histórica simple (PR-AUC 0,3143) casi empata con los modelos más complejos que usan solo calendario (0,315-0,316).
- **Aporte de la lluvia.** Agregar la lluvia mejora el PR-AUC entre +0,002 y +0,006 en 2019 y esa mejora se distingue de cero, pero es pequeña. Ayuda más a calibrar las probabilidades que a ordenar el riesgo. La pestaña Lluvia del tablero lo mide de otra forma: con lluvia es un 16 % más probable que haya un accidente en una comuna y hora que en horas secas iguales; es un aumento moderado frente a las diferencias entre comunas y horas, lo que es coherente con que el modelo mejore poco.
- **Calidad de los datos del SIATA.** Con las tres reglas de calidad la conclusión es la misma.
- **Hiperparámetros y sobreajuste.** Afinamos los hiperparámetros con validación cruzada temporal y no cambió nada apreciable; las curvas de aprendizaje muestran que el modelo no sobreajusta y que más datos o más árboles no lo mueven.
- **Utilidad.** Si cada día se vigilara el 10 % de las comuna-hora, el modelo cubriría cerca del 29,5 % de las horas con accidente; la tabla histórica, 29,1 %, y el azar, 10 %. Los accidentes evitados son escenarios hipotéticos: no medimos ese efecto.
- **Alcance.** Son asociaciones observadas, no causas, y los datos terminan en septiembre de 2021: no los extrapolamos a las condiciones de hoy.
- **AWS.** El procesamiento de los datos corre completo en AWS (Glue, Step Functions y Athena) y da exactamente los mismos totales que el computador; el modelo está publicado como API (Lambda y API Gateway) y el Simulador del tablero lo consulta. La tabla de víctimas que alimenta las gráficas del tablero también sale de AWS (job de Glue, S3 y la API) y es idéntica a la del repositorio. El entrenamiento y las predicciones los hicimos en el computador.

---

## 8. Glosario

| Término | Qué significa |
|---|---|
| **Radicado** | El número único de un accidente en MEData |
| **Grilla** | Una tabla con una fila por cada combinación de comuna × hora |
| **`y`** | La variable objetivo: 1 si hubo al menos un accidente en esa comuna y hora, 0 si no |
| **p1, p2** | Los dos pluviómetros de cada estación (miden lo mismo; son redundantes) |
| **-999** | El código del SIATA para "sin dato". Nunca se trata como 0 mm |
| **Calidad** | El código del SIATA por fila (1 y 2 = confiable; los demás = dudoso) |
| **Regla A, B y C** | Las tres formas de tratar los códigos de calidad (todos; solo 1 y 2; por sensor) |
| **Haversine** | Fórmula para calcular la distancia en kilómetros entre dos puntos de latitud y longitud |
| **Mediana** | El valor central de una lista; no se deja arrastrar por valores extremos |
| **Acumulado** | La suma de la lluvia de las últimas N horas (aquí 3, 6 y 24) |
| **Prevalencia** | La proporción de celdas con accidente (cerca del 12,5 %) |
| **PR-AUC** | Métrica de aprendizaje automático que sirve cuando la clase positiva es rara |
| **Validación temporal** | Entrenar con el pasado y probar con el futuro, sin mezclar años |
| **Bootstrap por semanas** | Recalcular una diferencia muchas veces con semanas completas remuestreadas, para obtener un intervalo de confianza |
| **Bronze, silver, gold** | Las zonas del data lake: datos originales, limpios y listos para modelar |
| **Parquet** | Formato de archivo por columnas, comprimido, que Spark y Athena leen rápido |
| **Iceberg** | Formato de tabla que guarda versiones y permite corregir datos y consultar el pasado |

Fuente de los códigos de calidad: SIATA, "Generalidades - Repositorio de Datos", P-GAA-SIATA-107, versión 01, 2024.
