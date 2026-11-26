# Orden sugerido en AWS (minimo viable)

Si su entorno no tiene AWS CLI, hagan lo mismo desde la consola web de S3 (Upload).

```bash
# 1. Bucket privado (nombre unico; sin acceso publico)
aws s3 mb s3://proyecto-lluvia-TUS-INICIALES

# 2. Bronze: los datos tal cual llegaron (no se modifican nunca)
aws s3 cp Mede_Victimas_inci.csv s3://proyecto-lluvia-TUS-INICIALES/bronze/medata/
aws s3 sync data/raw/siata        s3://proyecto-lluvia-TUS-INICIALES/bronze/siata/     # cuando existan

# 3. Staging de las salidas limpias (generadas por preparar_accidentes.py)
aws s3 cp 01_datos/salidas_accidentes/incidentes_limpio.csv.gz s3://proyecto-lluvia-TUS-INICIALES/silver_staging/incidentes/
aws s3 cp 01_datos/salidas_accidentes/grilla_comuna_hora.csv.gz s3://proyecto-lluvia-TUS-INICIALES/gold_staging/grilla/

# 4. En Athena: ejecutar 04_aws/athena_tablas.sql (cambiando TU-BUCKET) -> quedan Silver y Gold en Parquet
# 5. Subir el modelo
aws s3 cp 02_modelo/modelo_sin_lluvia.joblib s3://proyecto-lluvia-TUS-INICIALES/modelos/
```

Notas
- Los datos de SIATA no se publican ni se suben a GitHub (aviso de uso); en S3 solo con el bucket privado.
- Paso siguiente (completo): trabajo de Glue (PySpark) que pase la lluvia de minuto a hora por estacion y comuna, y una funcion Lambda detras de API Gateway que cargue el modelo y devuelva la probabilidad.
- El trabajo de Glue debe aplicar la misma regla de calidad de la lluvia que `01_datos/lluvia_horaria.py` (regla C: descartar cada sensor solo cuando su codigo de calidad lo marca como dudoso; ver README).
