"""
Job de AWS Glue (PySpark) 2: grilla comuna x hora CON lluvia (capa oro).

Es la misma logica de los pasos 2 a 4 de 01_preparacion_datos/lluvia_horaria.py:
  2. lluvia de cada comuna = la de la primera estacion de su lista (comuna_estaciones.csv, por 'rank') que tenga
     dato valido en esa hora; se guarda cual estacion se uso;
  3. variables por comuna y hora:
       lluvia_mm    mm de la hora t           lluvia_3h  suma de t-2..t       lluvia_6h  (t-5..t)    lluvia_24h  (t-23..t)
       horas_secas  horas seguidas sin lluvia (< 0.1 mm) justo antes de t, con tope 72
       llueve       1 si lluvia_mm >= 0.1
     las ventanas exigen todas sus horas con dato (si falta alguna queda vacia);
     una hora sin dato cuenta como seca para horas_secas;
  4. la grilla comuna x hora (accidentes y calendario) se CONSTRUYE aqui desde la plata de accidentes: una fila por
     comuna y hora entre 2014-01-01 y 2021-09-30, n_accidentes, y = 1 si hubo alguno, dia de la semana, mes, hora y festivo
     (festivos de Colombia, Ley Emiliani, calculados como en 01_preparacion_datos/preparar_accidentes.py).

Entradas (todas en el bucket privado):
  silver/lluvia_estacion_hora/                         salida del job lluvia_estacion_hora (Parquet)
  silver/incidentes/                                   plata de accidentes (Parquet, creada por el job accidentes_silver)
  reference/comuna_estaciones/comuna_estaciones.csv    estaciones por comuna (rank 1 = la principal)
Salida:
  gold/grilla_con_lluvia/anio=<anio>/*.parquet

Parametros del job: --BUCKET (nombre del bucket, sin s3://)
"""
import sys
from awsglue.utils import getResolvedOptions
from awsglue.context import GlueContext
from awsglue.job import Job
from datetime import date, timedelta
from pyspark.context import SparkContext
from pyspark.sql import functions as F
from pyspark.sql.window import Window

args = getResolvedOptions(sys.argv, ["JOB_NAME", "BUCKET"])
sc = SparkContext()
glue = GlueContext(sc)
spark = glue.spark_session
spark.conf.set("spark.sql.session.timeZone", "UTC")
job = Job(glue)
job.init(args["JOB_NAME"], args)

B = args["BUCKET"]
UMBRAL_LLUEVE = 0.1
TOPE_SECAS = 72

# ---- Entradas ----
est_h = (spark.read.parquet(f"s3://{B}/silver/lluvia_estacion_hora/")
         .select("estacion", "ts", "lluvia_mm")
         .filter(F.col("lluvia_mm").isNotNull()))                 # solo horas con dato valido

mapa = spark.read.option("header", True).csv(f"s3://{B}/reference/comuna_estaciones/comuna_estaciones.csv")
for c in mapa.columns:                                            # el archivo trae una marca (BOM) al inicio
    mapa = mapa.withColumnRenamed(c, c.replace("﻿", ""))
mapa = mapa.select(F.col("comuna_cod").cast("int").alias("comuna_cod"),
                   F.col("rank").cast("int").alias("rank"),
                   F.col("estacion").cast("int").alias("estacion"))

# ---- Grilla comuna x hora, construida desde la plata de accidentes ----
INI, FIN = "2014-01-01 00:00:00", "2021-09-30 23:00:00"


def festivos_colombia(anios):
    """Festivos de Colombia (Ley Emiliani), igual que en preparar_accidentes.py; la Pascua se calcula sin librerias."""
    def pascua(y):                                   # algoritmo gregoriano anonimo
        a, b, c = y % 19, y // 100, y % 100
        d, e = b // 4, b % 4
        f = (b + 8) // 25
        g = (b - f + 1) // 3
        h = (19 * a + b - d - g + 15) % 30
        i, k = c // 4, c % 4
        l = (32 + 2 * e + 2 * i - h - k) % 7
        m = (a + 11 * h + 22 * l) // 451
        mes, dia = divmod(h + l - 7 * m + 114, 31)
        return date(y, mes, dia + 1)

    def lunes(d):                                    # el lunes siguiente (o el mismo dia si ya es lunes)
        return d + timedelta(days=(7 - d.weekday()) % 7)
    fs = set()
    for y in anios:
        fs |= {date(y, 1, 1), date(y, 5, 1), date(y, 7, 20), date(y, 8, 7), date(y, 12, 8), date(y, 12, 25)}
        fs |= {lunes(date(y, *md)) for md in [(1, 6), (3, 19), (6, 29), (8, 15), (10, 12), (11, 1), (11, 11)]}
        e = pascua(y)
        fs |= {e - timedelta(days=3), e - timedelta(days=2)}
        fs |= {lunes(e + timedelta(days=39)), lunes(e + timedelta(days=60)), lunes(e + timedelta(days=68))}
    return fs


festivos = (spark.createDataFrame([(d.isoformat(),) for d in sorted(festivos_colombia(range(2014, 2022)))], ["f"])
            .select(F.to_date("f").alias("fecha"), F.lit(1).alias("festivo")))

inc = (spark.read.parquet(f"s3://{B}/silver/incidentes/")
       .filter(F.col("comuna_cod").isNotNull()
               & (F.col("ts") >= F.lit(INI).cast("timestamp")) & (F.col("ts") <= F.lit(FIN).cast("timestamp")))
       .select(F.col("comuna_cod").cast("int").alias("comuna_cod"), "ts"))
cnt = inc.groupBy("comuna_cod", "ts").agg(F.count("*").alias("n_accidentes"))
comunas = inc.select("comuna_cod").distinct()
horas = spark.sql(f"SELECT explode(sequence(timestamp'{INI}', timestamp'{FIN}', interval 1 hour)) AS ts")

grilla = (comunas.crossJoin(horas)                                    # todas las comunas x todas las horas
          .join(cnt, ["comuna_cod", "ts"], "left")
          .withColumn("n_accidentes", F.coalesce(F.col("n_accidentes"), F.lit(0)).cast("int"))
          .withColumn("y", (F.col("n_accidentes") > 0).cast("int"))
          .withColumn("anio", F.year("ts"))
          .withColumn("mes", F.month("ts"))
          .withColumn("dia_semana", ((F.dayofweek("ts") + 5) % 7).cast("int"))   # lunes = 0, como en pandas
          .withColumn("hora", F.hour("ts"))
          .withColumn("fecha", F.to_date("ts"))
          .join(festivos, "fecha", "left")
          .withColumn("festivo", F.coalesce(F.col("festivo"), F.lit(0)))
          .select("comuna_cod", "ts", "n_accidentes", "y", "anio", "mes", "dia_semana", "hora", "festivo"))

# ---- Paso 2: lluvia por comuna = primera estacion de la lista con dato ----
cand = mapa.join(est_h, "estacion")                               # (comuna, rank, estacion, ts, lluvia_mm) con dato
elegida = (cand.groupBy("comuna_cod", "ts")
           .agg(F.min(F.struct("rank", "estacion", "lluvia_mm")).alias("e"))   # menor rank = la mas prioritaria
           .select("comuna_cod", "ts",
                   F.col("e.lluvia_mm").alias("lluvia_mm"),
                   F.col("e.estacion").alias("estacion_usada")))
principal = (mapa.groupBy("comuna_cod").agg(F.min(F.struct("rank", "estacion")).alias("p"))
             .select("comuna_cod", F.col("p.estacion").alias("estacion_principal")))

g = (grilla.join(elegida, ["comuna_cod", "ts"], "left")
           .join(principal, "comuna_cod", "left"))

# ---- Paso 3: ventanas por comuna, en orden de hora (la grilla tiene TODAS las horas de cada comuna) ----
w = Window.partitionBy("comuna_cod").orderBy("ts")


def acumulada(n):
    v = Window.partitionBy("comuna_cod").orderBy("ts").rowsBetween(-(n - 1), 0)
    return F.when(F.count("lluvia_mm").over(v) == n, F.sum("lluvia_mm").over(v))   # exige las n horas con dato


g = (g.withColumn("lluvia_3h", acumulada(3))
      .withColumn("lluvia_6h", acumulada(6))
      .withColumn("lluvia_24h", acumulada(24)))

# horas secas: horas seguidas sin lluvia justo ANTES de la hora t (una hora sin dato cuenta como seca)
g = g.withColumn("idx", F.row_number().over(w) - 1)
g = g.withColumn("mojada", F.coalesce(F.col("lluvia_mm"), F.lit(0.0)) >= UMBRAL_LLUEVE)
previo = Window.partitionBy("comuna_cod").orderBy("ts").rowsBetween(Window.unboundedPreceding, -1)
g = g.withColumn("ultima_mojada_antes", F.coalesce(F.max(F.when(F.col("mojada"), F.col("idx"))).over(previo), F.lit(-1)))
g = g.withColumn("horas_secas", F.least(F.col("idx") - 1 - F.col("ultima_mojada_antes"), F.lit(TOPE_SECAS)).cast("int"))

g = g.withColumn("llueve", F.when(F.col("lluvia_mm").isNull(), F.lit(None).cast("double"))
                            .otherwise((F.col("lluvia_mm") >= UMBRAL_LLUEVE).cast("double")))
g = g.withColumn("lluvia_disponible", F.col("lluvia_mm").isNotNull().cast("int"))

res = g.select("comuna_cod", "ts", "n_accidentes", "y", "mes", "dia_semana", "hora", "festivo",
               "lluvia_mm", "lluvia_3h", "lluvia_6h", "lluvia_24h", "horas_secas", "llueve",
               "estacion_usada", "estacion_principal", "lluvia_disponible", "anio")

# ---- Paso 4: escritura (Parquet, particionado por anio) ----
res.write.mode("overwrite").partitionBy("anio").parquet(f"s3://{B}/gold/grilla_con_lluvia/")

# ---- Resumen para el registro del job; se compara con el computador (data/procesado/grilla_con_lluvia.csv.gz) ----
r = res.agg(F.count("*").alias("filas"),
            F.countDistinct("comuna_cod").alias("comunas"),
            F.sum("y").alias("suma_y"),
            F.sum("lluvia_disponible").alias("lluvia_disponible"),
            F.round(F.sum("lluvia_mm"), 2).alias("suma_lluvia_mm"),
            F.count("lluvia_3h").alias("n_3h"), F.round(F.sum("lluvia_3h"), 2).alias("suma_3h"),
            F.count("lluvia_6h").alias("n_6h"), F.round(F.sum("lluvia_6h"), 2).alias("suma_6h"),
            F.count("lluvia_24h").alias("n_24h"), F.round(F.sum("lluvia_24h"), 2).alias("suma_24h"),
            F.sum("horas_secas").alias("suma_horas_secas"),
            F.sum("llueve").alias("suma_llueve")).collect()[0]
print("RESUMEN glue:", r.asDict())
print("ESPERADO (computador; puede diferir en unas pocas filas por la fila 158585 del CSV y por el orden de victimas de un mismo accidente): filas 1426320, comunas 21, suma_y 148241, lluvia_disponible 1416848, suma_lluvia_mm 281208.1, "
      "n_3h 1411793 suma_3h 840670.78, n_6h 1405481 suma_6h 1672687.15, n_24h 1373996 suma_24h 6528856.13, "
      "suma_horas_secas 42480473, suma_llueve 140185.0")

job.commit()
