# Comparación de reglas de calidad de la lluvia

Respaldo de las tres reglas que se probaron para los códigos de calidad del SIATA. **La regla que se usa en el proyecto es la C**
(sus resultados están en `data/procesado/` y `02_modelo/resultados_lluvia/`). Esta carpeta solo sirve para respaldar que el resultado
no depende de esa decisión. Todo se deriva de datos del SIATA (uso restringido): no se redistribuye y el repositorio es privado (README de la raíz, sección 7, punto 10).

| Subcarpeta | Regla | Contenido |
| --- | --- | --- |
| `regla_A_todos/` | A: todos los códigos (la versión anterior del proyecto) | Los 7 archivos que había en `data/procesado/` antes del cambio, `resultados_modelo/` (lo que había en `02_modelo/resultados_lluvia/`) y `scripts_antes/` (los dos scripts originales, sin cambios) |
| `regla_B_solo_1y2/` | B: solo filas con código 1 o 2 | Las tres tablas de lluvia, `reporte_lluvia.txt`, `regla_calidad.txt` y `resultados_modelo/` |

Cómo se generó cada una (desde la carpeta raíz del proyecto):

```bash
python 01_preparacion_datos/lluvia_horaria.py --raw data/raw/siata --mapa 01_preparacion_datos/comuna_estaciones.csv \
       --grilla 01_preparacion_datos/salidas_accidentes/grilla_comuna_hora.csv.gz \
       --calidad-modo estricta --salida data/comparacion_calidad/regla_B_solo_1y2          # B (A: --calidad-modo todas)
python 02_modelo/modelo_con_lluvia.py --grilla data/comparacion_calidad/regla_B_solo_1y2/grilla_con_lluvia.csv.gz \
       --salida data/comparacion_calidad/regla_B_solo_1y2/resultados_modelo
```

Comprobaciones hechas: el script actual con `--calidad-modo todas` reproduce exactamente las tablas de `regla_A_todos/`, y el modelo
con las mismas versiones de librerías reproduce exactamente su `resultados_modelo/`. `regla_calidad.txt` guarda con qué regla se hizo
cada caché; si pide otra regla sobre una carpeta con caché de otra, el script lo avisa y recalcula.
