"""
Job de AWS Glue (PySpark): lluvia por ESTACION y HORA con la regla de calidad C del SIATA.

Es la misma logica del paso 1 de 01_preparacion_datos/lluvia_horaria.py, pero en Spark:
  entrada : s3://<BUCKET>/raw/siata/<estacion>/Estacion_pluviometrica_<estacion>_<anio>_<mes>.csv
            columnas: codigo, fecha_hora, p1, p2, calidad   (mm por lectura; -999 = sin dato)
  salida  : s3://<BUCKET>/silver/lluvia_estacion_hora/anio=<anio>/*.parquet
            columnas: estacion, ts, lluvia_mm, n_sensores, p1_mm, p2_mm, p1_n, p2_n

Regla C (por sensor):
  - una lectura vale si el dato es >= 0, <= 5 mm y su codigo de calidad esta permitido PARA ESE SENSOR
      p1: 1, 2, 1512, 2512, 15120, 25120      p2: 1, 2, 1511, 2511, 15110, 25110
  - un sensor cuenta en una hora solo si tiene lecturas validas en >= 54 minutos distintos
  - lluvia de la hora = promedio de los dos sensores si ambos cuentan, o el que cuente si solo uno lo hace
  - se cuentan MINUTOS distintos (no filas), porque hay archivos con filas extra y segundos irregulares

Parametros del job: --BUCKET (nombre del bucket, sin s3://)
Los datos de SIATA no salen del bucket privado.
"""
import sys
from awsglue.utils import getResolvedOptions
from awsglue.context import GlueContext
from awsglue.job import Job
from pyspark.context import SparkContext
from pyspark.sql import functions as F

args = getResolvedOptions(sys.argv, ["JOB_NAME", "BUCKET"])
sc = SparkContext()
glue = GlueContext(sc)
spark = glue.spark_session
spark.conf.set("spark.sql.session.timeZone", "UTC")   # las horas se leen y se escriben sin cambio de zona
job = Job(glue)
job.init(args["JOB_NAME"], args)

ORIGEN = f"s3://{args['BUCKET']}/raw/siata/"
DESTINO = f"s3://{args['BUCKET']}/silver/lluvia_estacion_hora/"
MIN_VALIDOS = 54
MAX_MM = 5.0
CODIGOS_OK = {"p1": [1, 2, 1512, 2512, 15120, 25120], "p2": [1, 2, 1511, 2511, 15110, 25110]}

# 1) Lectura: todo llega como texto; se convierte aqui (los datos de raw/ no se tocan)
raw = (spark.read.option("header", True)
       .option("recursiveFileLookup", True)
       .option("pathGlobFilter", "Estacion_pluviometrica_*.csv")
       .csv(ORIGEN))

lect = (raw
        .withColumn("archivo", F.input_file_name())
        .withColumn("estacion", F.regexp_extract("archivo", r"Estacion_pluviometrica_(\d+)_", 1).cast("int"))
        .withColumn("t", F.to_timestamp("fecha_hora"))
        .withColumn("p1", F.col("p1").cast("double"))
        .withColumn("p2", F.col("p2").cast("double"))
        .withColumn("cal", F.col("calidad").cast("double"))
        .filter(F.col("estacion").isNotNull() & F.col("t").isNotNull())
        # igual que en pandas: se quitan lecturas repetidas dentro del mismo archivo
        .dropDuplicates(["archivo", "t", "p1", "p2", "cal"])
        .withColumn("hora", F.date_trunc("hour", "t"))
        .withColumn("minuto", F.date_trunc("minute", "t"))
        .select("estacion", "hora", "minuto", "p1", "p2", "cal"))
lect.cache()


# 2) Por sensor: suma de mm validos y minutos distintos con dato valido, por estacion y hora
def por_sensor(df, s):
    valido = (F.col(s).isNotNull() & (F.col(s) >= 0) & (F.col(s) <= MAX_MM)
              & F.col("cal").isin([float(c) for c in CODIGOS_OK[s]]))
    return (df.filter(valido)
            .groupBy("estacion", "hora")
            .agg(F.sum(s).alias(f"{s}_mm"), F.countDistinct("minuto").alias(f"{s}_n")))


h = por_sensor(lect, "p1").join(por_sensor(lect, "p2"), ["estacion", "hora"], "outer")
c1 = F.coalesce(F.col("p1_n"), F.lit(0)) >= MIN_VALIDOS
c2 = F.coalesce(F.col("p2_n"), F.lit(0)) >= MIN_VALIDOS

res = (h
       .withColumn("lluvia_mm",
                   F.when(c1 & c2, (F.col("p1_mm") + F.col("p2_mm")) / 2)
                    .when(c1, F.col("p1_mm"))
                    .when(c2, F.col("p2_mm")))
       .withColumn("n_sensores", c1.cast("int") + c2.cast("int"))
       .withColumnRenamed("hora", "ts")
       .dropDuplicates(["estacion", "ts"])
       .withColumn("anio", F.year("ts"))
       .select("estacion", "ts", "lluvia_mm", "n_sensores", "p1_mm", "p2_mm", "p1_n", "p2_n", "anio"))

# 3) Escritura en Parquet, particionado por anio
res.write.mode("overwrite").partitionBy("anio").parquet(DESTINO)

# 4) Resumen para el registro del job (CloudWatch); se compara con lo verificado en el computador
resumen = res.agg(F.count("*").alias("filas"),
                  F.countDistinct("estacion").alias("estaciones"),
                  F.count("lluvia_mm").alias("filas_con_lluvia_mm"),
                  F.round(F.sum("lluvia_mm"), 2).alias("suma_mm")).collect()[0]
print("RESUMEN glue:", resumen.asDict())
print("ESPERADO (computador): filas 1172697, estaciones 20, filas_con_lluvia_mm 1106723, suma_mm 222824.04")

job.commit()
