# Arquitectura en AWS: lluvia y accidentalidad vial en Medellín

Este documento se va completando a medida que se construye. Cada paso dice **qué se hace, por qué, cómo y qué resultado debe salir**.
Los resultados marcados con `[PENDIENTE]` todavía no se han verificado; se llenan con lo que salga en AWS.

> Regla del proyecto: los datos de SIATA **no** se suben a GitHub ni se redistribuyen. Viven solo en el bucket privado de S3.

---

## 1. Resumen

| Elemento | Valor |
|---|---|
| Región | us-east-1 (N. Virginia) |
| Bucket (lago de datos) | `proyecto-integrador-accidentes` (privado) |
| Base de datos (catálogo Glue / Athena) | `proyecto_lluvia` |
| Workgroup de Athena | `[PENDIENTE: nombre]`, tope de 5 GB escaneados por consulta |
| Volumen de entrada | SIATA: 1,697 archivos CSV, 2,289,256,810 bytes, 69,399,485 lecturas, 20 estaciones. MEData: 1 CSV de incidentes |
| Tipo de procesamiento | Por lotes (los datos llegan en archivos, no en flujo continuo) |

**Por qué por lotes y sin cluster grande:** 2.2 GB y 69 M de filas caben en un job de Glue de pocos workers. No hay datos en tiempo real, así que no se necesita streaming.

## 2. Diagrama de la arquitectura

`[PENDIENTE]` Se agrega en `docs/` cuando el pipeline esté completo, para que coincida con lo que realmente se construyó.

## 3. Organización del bucket (zonas)

```
s3://proyecto-integrador-accidentes/
  raw/siata/<estacion>/...csv     bronze: datos de SIATA tal como llegaron (no se modifican)
  raw/accidentes/                 bronze: CSV original de MEData
  silver/                         [PENDIENTE] datos limpios, Parquet, con tipos
  gold/                           [PENDIENTE] grilla comuna x hora lista para el modelo
  models/                         [PENDIENTE] modelo versionado
  athena-results/                 resultados de las consultas de Athena
```

---

## 4. Pasos

### Paso 1: bucket de S3

- **Qué:** un bucket privado, que es el "disco" donde viven los datos.
- **Cómo:** consola de S3, Create bucket, nombre `proyecto-integrador-accidentes`, región us-east-1, Block all public access activado.
- **Esperado:** el bucket aparece en la lista de S3.
- **Resultado:** creado. Captura: `docs/capturas/01_bucket.png` `[PENDIENTE: agregar]`

### Paso 2: workgroup de Athena y base de datos

- **Qué:** el workgroup separa las consultas del proyecto y limita el costo; la base de datos es el catálogo donde se registran las tablas.
- **Cómo:** Athena, Workgroups, Create workgroup. Resultados en `s3://proyecto-integrador-accidentes/athena-results/`, límite de 5 GB por consulta. Luego en el editor:
  ```sql
  CREATE DATABASE proyecto_lluvia;
  ```
- **Esperado:** `proyecto_lluvia` aparece en la lista de bases de datos.
- **Resultado:** `[PENDIENTE]`. Captura: `docs/capturas/02_athena.png`

### Paso 3: subir los datos originales a `raw/`

- **Qué:** SIATA y MEData tal como se descargaron, sin modificar. De aquí se puede reconstruir todo lo demás.
- **Cómo:** consola de S3, entrar a `raw/`, Upload, Add folder (`siata`) y el CSV de accidentes en `raw/accidentes/`.
- **Verificación (CloudShell):**
  ```bash
  aws s3 ls s3://proyecto-integrador-accidentes/raw/siata/ --recursive --summarize | tail -2
  ```
- **Esperado:** `Total Objects: 1697` y `Total Size: 2289256810`.
- **Resultado:** `[PENDIENTE: pegar la salida]`. Captura: `docs/capturas/03_raw.png`

### Paso 4: tabla bronze de SIATA

- **Qué:** una tabla de Athena sobre `raw/siata/`, con todas las columnas como texto, para ver los datos exactamente como llegaron. No copia nada.
- **Cómo:** ejecutar una sentencia a la vez de [`queries/01_bronze_siata.sql`](queries/01_bronze_siata.sql).
- **Esperado:**

  | Sentencia | Esperado |
  |---|---|
  | 2 (conteo de lecturas) | 69,399,485 |
  | 4 (archivos y estaciones) | 1,697 archivos y 20 estaciones |
  | 5 (lecturas con -999 en p1) | menor o igual a 423,812 |

- **Resultado:** `[PENDIENTE]`. Captura: `docs/capturas/04_bronze_siata.png`

### Paso 5: tabla bronze de accidentes (MEData)

`[PENDIENTE]` Falta el encabezado del CSV original para declarar las columnas.

### Pasos siguientes (por escribir)

6. Job de Glue (PySpark): lluvia de minuto a hora con la regla de calidad C, y verificación contra `lluvia_comuna_hora.csv.gz`.
7. Silver y gold en Athena (Parquet, particionado por año) y comparación de bytes escaneados.
8. Orquestación con Step Functions (y Scheduler).
9. Modelo versionado en S3 y API.
10. Diagrama final y evidencia de escalabilidad (tiempos y volumen procesado).

---

## 5. Bitácora de decisiones

| Fecha | Decisión | Por qué |
|---|---|---|
| 2026-11-22 | Crear los recursos a mano desde la consola, no con Serverless/Docker | Es como se hicieron los talleres del curso; se documenta cada paso aquí |
| 2026-11-22 | Mantener la lógica de la grilla fuera de AWS hasta definirla | Silver y gold se reconstruyen desde `raw/`; raw no cambia |
| 2026-11-22 | Mantener one-hot de hora y día (no codificación cíclica) | Probado: seno/coseno no mejora (ver `02_modelo/resultados_ciclica/`) |

## 6. Cómo borrar todo al terminar

`[PENDIENTE]` Se completa al final, recurso por recurso (tablas y base de datos de Athena, job de Glue, Step Functions, API, bucket).
No borrar nada antes de la sustentación del 30 de noviembre.
