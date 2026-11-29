"""
Job de AWS Glue (PySpark): plata de accidentes, construida desde el bronce (el CSV original de MEData en raw/).

Mismos pasos que 01_preparacion_datos/preparar_accidentes.py (funcion limpiar):
  1. se descartan las filas vacias y las sin fecha u hora validas;
  2. latitud y longitud: coma decimal a punto; se corrigen las invertidas (lat < -70 y lon > 0); las que caen fuera de
     Medellin (lat 6.0 a 6.5, lon -75.8 a -75.3) quedan vacias;
  3. comuna: "04 - Aranjuez" -> codigo 4 y nombre Aranjuez;
  4. una fila por Radicado (las victimas sin Radicado se descartan), con n_victimas y n_muertos; los datos del accidente
     salen de la victima mas temprana (fecha y hora) y, si empatan, de la que aparece primero en el archivo.

Entrada : s3://<BUCKET>/raw/accidentes/Mede_Victimas_inci.csv   (no se modifica)
Salida  : s3://<BUCKET>/silver/incidentes/anio=<anio>/*.parquet
Lectura del CSV con la regla estandar de comillas (una comilla dentro de un texto se escribe doble): asi la fila 158,585
del archivo, que el lector de Athena parte mal, se lee bien (igual que en Python).

Parametros del job: --BUCKET (nombre del bucket, sin s3://)
"""
import sys
from awsglue.utils import getResolvedOptions
from awsglue.context import GlueContext
from awsglue.job import Job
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
# Las 19 columnas del CSV original, en su orden (se renombran para evitar problemas con "Año"):
COLS = ["gravedad_victima", "fecha_incidente", "hora_incidente", "clase_incidente", "direccion", "sexo", "edad",
        "condicion", "mes", "dia", "num_dia", "hora", "grupo_edad", "anio_txt", "radicado", "latitud", "longitud",
        "comuna", "barrio"]

raw = (spark.read.option("header", True)
       .option("quote", '"').option("escape", '"')
       .option("pathGlobFilter", "*.csv")
       .csv(f"s3://{B}/raw/accidentes/")
       .toDF(*COLS)
       .coalesce(1)                                                     # 54 MB: una particion, el orden del archivo se conserva
       .withColumn("orden", F.monotonically_increasing_id()))           # lugar de la fila en el archivo (para desempatar)
n_leidas = raw.count()

# 1) filas con datos, fecha y hora validas, y Radicado
x = (raw
     .filter(F.col("radicado").isNotNull() & (F.trim("radicado") != ""))
     .withColumn("fecha", F.to_date(F.trim("fecha_incidente"), "d/M/yyyy"))
     .withColumn("hora_n", F.coalesce(F.col("hora").cast("int"), F.substring(F.trim("hora_incidente"), 1, 2).cast("int")))
     .filter(F.col("fecha").isNotNull() & F.col("hora_n").isNotNull()))

# 2) coordenadas: coma decimal, invertidas y fuera de Medellin
lat0 = F.regexp_replace("latitud", ",", ".").cast("double")
lon0 = F.regexp_replace("longitud", ",", ".").cast("double")
x = (x.withColumn("lat0", lat0).withColumn("lon0", lon0)
      .withColumn("lat1", F.when((F.col("lat0") < -70) & (F.col("lon0") > 0), F.col("lon0")).otherwise(F.col("lat0")))
      .withColumn("lon1", F.when((F.col("lat0") < -70) & (F.col("lon0") > 0), F.col("lat0")).otherwise(F.col("lon0")))
      .withColumn("en_medellin", F.col("lat1").between(6.0, 6.5) & F.col("lon1").between(-75.8, -75.3))
      .withColumn("lat", F.when(F.col("en_medellin"), F.col("lat1")))
      .withColumn("lon", F.when(F.col("en_medellin"), F.col("lon1"))))

# 3) comuna: codigo y nombre
patron = r"^\s*(\d+)\s*-\s*(.*)$"
x = (x.withColumn("comuna_cod", F.regexp_extract("comuna", patron, 1).cast("int"))
      .withColumn("comuna_nombre", F.when(F.col("comuna_cod").isNotNull(), F.regexp_extract("comuna", patron, 2)))
      .withColumn("muerto", F.coalesce(F.lower("gravedad_victima").startswith("muert"), F.lit(False))))

# 4) una fila por accidente (Radicado)
w_orden = Window.partitionBy("radicado").orderBy("fecha", "hora_n", "orden")
w_todo = Window.partitionBy("radicado")
x = (x.withColumn("rn", F.row_number().over(w_orden))
      .withColumn("n_victimas", F.count(F.lit(1)).over(w_todo).cast("int"))
      .withColumn("n_muertos", F.sum(F.col("muerto").cast("int")).over(w_todo).cast("int")))

# Igual que pandas (groupby(...).agg("first") en preparar_accidentes.py): "first" salta los vacios, o sea que cada columna
# toma el primer valor NO vacio entre las victimas del accidente (ordenadas por fecha, hora y lugar en el archivo).
# Ejemplo: radicados 1644292 y 1662846 tienen una victima con comuna "Sin Inf" y otra con la comuna real.
w_primero = (Window.partitionBy("radicado").orderBy("fecha", "hora_n", "orden")
             .rowsBetween(Window.unboundedPreceding, Window.unboundedFollowing))
for c in ["clase_incidente", "comuna_cod", "comuna_nombre", "barrio", "lat", "lon"]:
    x = x.withColumn(c, F.first(c, ignorenulls=True).over(w_primero))

res = (x.filter(F.col("rn") == 1)
        .select("radicado", "fecha",
                F.col("hora_n").alias("hora"),
                F.col("clase_incidente").alias("clase"),
                "comuna_cod",
                F.col("comuna_nombre").alias("comuna"),
                "barrio", "lat", "lon", "n_victimas", "n_muertos",
                (F.col("fecha").cast("timestamp").cast("long") + F.col("hora_n") * 3600).cast("timestamp").alias("ts"),
                F.year("fecha").alias("anio")))

res.write.mode("overwrite").partitionBy("anio").parquet(f"s3://{B}/silver/incidentes/")

# Resumen para el registro del job; se compara con el computador
r = res.agg(F.count("*").alias("accidentes"), F.sum("n_victimas").alias("victimas"), F.sum("n_muertos").alias("muertos"),
            F.count("comuna_cod").alias("con_comuna")).collect()[0]
print("FILAS LEIDAS del CSV (incluye vacias):", n_leidas)
print("RESUMEN glue:", r.asDict())
print("ESPERADO (computador): accidentes 189101, victimas 235833, muertos 1939, con_comuna 171767")
por_anio = {int(a["anio"]): a["n"] for a in res.groupBy("anio").agg(F.count("*").alias("n")).collect()}
print("POR ANIO:", dict(sorted(por_anio.items())))
print("ESPERADO por anio: 2014 25926, 2015 26145, 2016 26858, 2017 25262, 2018 23196, 2019 25283, 2020 18988, 2021 17443")

job.commit()
