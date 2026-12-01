# Evaluación del modelo con lluvia (`02_modelo/evaluacion_modelo/`)

Esta carpeta evalúa a fondo el modelo con lluvia, **sin modificar** los scripts que ya existían
(`modelo_base_sin_lluvia.py`, `modelo_con_lluvia.py`) ni `01_preparacion_datos/salidas_accidentes`. Todo usa el mismo protocolo del proyecto.

- Problema: dado una comuna y una hora, estimar la probabilidad de que haya al menos un accidente con víctimas (clasificación binaria).
- Unidades: 18 (comunas 1 a 16 y los códigos 60 y 80). Datos: MEData 2014 a septiembre de 2021 y lluvia SIATA con la regla de calidad C.
- Protocolo: el umbral se escoge con un modelo ajustado hasta 2017 y probado en 2018; el modelo final se ajusta con 2014 a 2018 y se prueba
  en 2019. Robustez: 2020 y enero a junio de 2021. Métrica principal: PR-AUC. Las filas sin dato de lluvia (3,8 %) se descartan para todos los modelos.

## 1. Qué hay y para qué sirve

| Análisis | Script | Resultados | Tiempo medido* |
| --- | --- | --- | --- |
| Marco común (datos, modelos, cortes de tiempo) | `comun.py` | no se ejecuta solo | |
| Búsqueda sistemática de hiperparámetros con validación cruzada temporal | `02_busqueda_hiperparametros.py` | `resultados_hiperparametros/` | unos 25 min |
| Análisis de errores por segmento (comuna, franja, tipo de día, hora, lluvia) | `01_errores_por_segmento.py` | `resultados_errores/` | 25 s |
| Curvas de aprendizaje y diagnóstico de sesgo y varianza | `03_curvas_aprendizaje.py` | `resultados_curvas/` | 3 min |
| Impacto de negocio con supuestos y comparación con la tabla histórica | `04_impacto_negocio.py` | `resultados_negocio/` | 30 s |
| Casos concretos con predicción y explicación | `05_casos_concretos.py` | `resultados_casos/` | 35 s |
| Modelos solo con calendario sobre las mismas filas que los modelos con lluvia | `06_calendario_mismas_filas.py` | `resultados_calendario/` | 15 s |

\* En el entorno de Claude (Linux, 2 CPU, scikit-learn 1.9.1). Los tiempos de 01, 03, 04 y 05 se midieron con nada más corriendo; el 02 tardó unos 25 min,
y una parte de ese tiempo corrió con otros procesos al tiempo. Si dos scripts de gradient boosting corren a la vez, cada uno se vuelve varias veces más lento.

## 2. Cómo correrlo

Desde la raíz del proyecto, con `data/procesado/grilla_con_lluvia.csv.gz` ya generada por `01_preparacion_datos/lluvia_horaria.py` (regla C).
Se necesita pandas, numpy, scikit-learn y matplotlib. **Corra primero el 02**: deja `mejores_hiperparametros.json`, que leen los demás.
Sin ese archivo, los demás scripts avisan y usan los hiperparámetros de referencia del proyecto (100 árboles, 31 hojas, tasa 0,08).

```
python 02_modelo/evaluacion_modelo/02_busqueda_hiperparametros.py --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_hiperparametros
python 02_modelo/evaluacion_modelo/01_errores_por_segmento.py     --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_errores
python 02_modelo/evaluacion_modelo/04_impacto_negocio.py          --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_negocio
python 02_modelo/evaluacion_modelo/05_casos_concretos.py          --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_casos
python 02_modelo/evaluacion_modelo/03_curvas_aprendizaje.py       --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_curvas
python 02_modelo/evaluacion_modelo/06_calendario_mismas_filas.py  --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/evaluacion_modelo/resultados_calendario
```

Si el 02 se interrumpe, se puede volver a lanzar el mismo comando: continúa donde quedó. Las opciones están en `--help` de cada script.

**Qué se verificó y qué no.** Todo se ejecutó de principio a fin en el entorno de Claude con la grilla real del proyecto. Los cinco scripts también se ejecutaron
en el computador del equipo (23 de noviembre de 2026). Los resultados coinciden con los del entorno de Claude en lo esencial; las diferencias visibles son el umbral
(0,203 contra 0,194), con el que cambian las cifras que dependen de él (alertas, precisión, recobrado), y el cuarto decimal del gradient boosting de referencia,
que usa parada temprana y depende de la versión de scikit-learn. Las cifras de este documento son las de los archivos de resultados de esta carpeta
(corridos en el computador del equipo, con scikit-learn 1.8.0).

## 3. Resultados en una página (2019 es el año de prueba)

**Modelos solo con calendario** (mismas filas que los modelos con lluvia; frecuencia de 2019: 0,1253). PR-AUC en 2019: tabla histórica 0,3143, logística aditiva 0,3062, logística con interacciones 0,3160 y gradient boosting 0,3154. El modelo final con lluvia llega a 0,3215. Detalle: `resultados_calendario/calendario_mismas_filas.csv`.

**Búsqueda de hiperparámetros** (3 pliegues que respetan el tiempo: entrenar 2014–2015 y validar 2016, hasta 2016 y validar 2017, hasta 2017 y validar 2018).
- Regresión logística: se probaron 7 valores de C por familia. Dentro de cada familia, todos quedan a menos de 0,0011 de PR-AUC entre sí.
- Gradient boosting: 14 configuraciones al azar más la de referencia, cada una con 25, 50, 100, 150, 200 y 300 árboles. La mejor y la peor quedan a menos de 0,002.
  Para comparar: de un año de validación a otro, el PR-AUC cambia ±0,016.
- La mejor configuración con lluvia coincide con la de referencia (100 árboles, 31 hojas, tasa 0,08): el proyecto ya estaba en la meseta.
  En 2019 el PR-AUC pasa de 0,3202 a 0,3215 (con lluvia) y de 0,3156 a 0,3154 (sin lluvia): afinar no cambia nada apreciable.
- Efecto de la lluvia con los hiperparámetros elegidos (diferencia de PR-AUC en 2019, IC 95 % por semanas): regresión logística +0,0023 [+0,0013, +0,0033];
  logística con lluvia por franja +0,0032 [+0,0017, +0,0048]; gradient boosting +0,0061 [+0,0039, +0,0082].
- Modelo final con lluvia: gradient boosting (mejor promedio en validación cruzada: 0,3206 contra 0,3189 de la logística; esa diferencia es chica frente al ruido entre años).

**Errores por segmento** (modelo final, umbral del proyecto 0,203).
- Dentro de cada comuna el modelo ordena las horas entre 1,4 y 1,7 veces mejor que la frecuencia de esa comuna (mediana 1,6). Eso es parejo.
- Con un umbral único, las alertas se concentran en 4 comunas (Castilla, La Candelaria, Laureles Estadio y Robledo, recobrado de 50 % o más).
  En 10 de las 18 comunas el recobrado es menor de 2 %, y ahí ocurrieron el 30,8 % de las horas con accidente de 2019.
- Por franja: mejor en las horas pico (recobrado 0,57 por la mañana y 0,55 por la tarde); peor en la madrugada (0,12) y en la noche (0,25). Domingos y festivos se ordenan peor (PR-AUC 0,179 contra 0,351 en días laborales).
- Sesgo: en 2019 el modelo predice 0,117 en promedio y la frecuencia real fue 0,125. Subestima más en La Candelaria (−0,034).
- Con lluvia: el modelo sin lluvia subestima las horas lluviosas entre 1,6 y 3,2 puntos porcentuales; el modelo con lluvia, entre 0,3 y 1,5. La lluvia ayuda más a **calibrar** que a **ordenar**.

**Curvas de aprendizaje** (entrenar 2014–2017, validar 2018; se mide en "veces sobre el azar" = PR-AUC / frecuencia, porque cada conjunto tiene frecuencia distinta).
- Gradient boosting: con 5 % de los datos entrena en 3,9 veces el azar y valida en 2,44 (brecha enorme: sobreajuste). Con 100 % de los datos: 2,63 y 2,62 (brecha +0,010).
- Árboles: la validación llega al máximo con unos 140 árboles (2,623; casi plano entre 80 y 140) y después baja despacio (2,604 con 500) mientras el entrenamiento sigue subiendo (2,94). Con 100 árboles estamos en el punto bueno.
- Regresión logística: entrenamiento 2,55 y validación 2,59, planas desde 25 % de los datos. No hay sobreajuste y más datos no ayudan.
- Diagnóstico: el modelo final no sobreajusta. Está limitado por la información de las variables (calendario y lluvia) y por el azar propio de los accidentes. Ni más datos, ni más árboles, ni otro C lo mueven mucho.

**Impacto de negocio** (supuestos escritos en el encabezado de `04_impacto_negocio.py`).
- Vigilando el 10 % de las comuna-hora de cada día se cubre el 29,5 % de las horas con accidente con el modelo final, 29,5 % con el modelo sin lluvia (igual al final al redondear), 29,1 % con la tabla histórica y 10,0 % al azar.
- Para cubrir el 30 % de las horas con accidente hay que vigilar el 10,3 % de las horas con el modelo final (10,4 % con la tabla; 29,5 % al azar).
- Por día (421 comuna-hora, 52,7 con accidente): vigilando 42 horas se cubren 15,6 horas con accidente con el modelo final, 15,4 con la tabla y 5,3 al azar.
- La lluvia suma unas 0,2 horas con accidente cubiertas por día frente a la tabla histórica. En 2020 y 2021 la diferencia es cercana a cero.
- Con el umbral del proyecto: 71 alertas por día, 22 aciertos y 49 falsas alarmas (precisión 0,31; recobrado 0,42).
- Los escenarios de "accidentes evitados" (efecto de la vigilancia de 5, 10 y 20 %) son **hipotéticos**: no medimos ese efecto. No se inventaron costos; si el equipo consigue
  costos reales, `04_impacto_negocio.py` acepta `--costo-accidente` y `--costo-hora-vigilancia`.

**Casos concretos** (elegidos por regla, no a dedo, todos de 2019): un acierto con lluvia, una falsa alarma, un accidente no previsto y la hora en que más cambió la predicción por la lluvia,
más la lista de riesgo de un día. Cada caso trae su explicación (cuánto sube o baja cada grupo de variables frente a una hora típica). El caso D es el extremo: en las horas con lluvia, la lluvia
cambia las probabilidades en una mediana de ×1,15 (el 90 % entre ×0,99 y ×1,34).

## 4. Límites del análisis

- Son asociaciones, no causas. La lluvia ayuda poco a anticipar y no demostramos que "cause" accidentes.
- La tabla histórica (comuna, hora y tipo de día) logra casi lo mismo que el modelo. El valor del modelo está en medir el efecto de la lluvia y en dar un orden reproducible.
- Usamos lluvia observada, no pronosticada. Para decidir con anticipación haría falta un pronóstico, y el beneficio sería menor o igual.
- Con un umbral único, 10 comunas casi no reciben alertas. Una versión mejor usaría un umbral o un cupo por comuna (no se probó).
- En 2020 (pandemia) y 2021 la lluvia no aporta; el modelo se ajustó con 2014 a 2018.
- Dos archivos de resultados (`resultados_casos/casos_concretos.csv` y `resultados_casos/lista_de_riesgo_del_dia.csv`) traen unos pocos valores de lluvia derivados de SIATA
  (4 y 10 filas). El repositorio es privado; si alguna vez se hiciera público, habría que revisar las condiciones de uso del SIATA o quitar la columna de lluvia.

## 5. Lectura de los resultados

- **Hiperparámetros.** La búsqueda no mejoró el modelo porque la configuración de referencia ya estaba en la meseta: las 15 configuraciones quedan a menos de 0,002 entre sí, y el PR-AUC cambia ±0,016 entre años.
- **Sobreajuste.** Con todos los datos no hay: entrenamiento 2,63 y validación 2,62 veces el azar. Sí aparece si se usa muy poco dato (5 %) o más de unos 100 árboles; las curvas de aprendizaje lo muestran.
- **Sesgo o varianza.** Con todos los datos, el límite es el sesgo (información): la logística plana desde 25 % de los datos lo muestra. Es lo esperable cuando solo hay calendario y lluvia.
- **Dónde falla.** En comunas de baja frecuencia con un umbral único, en madrugada y domingos, y subestima 2019 en conjunto (0,117 contra 0,125).
- **Cuánto vale.** Triplica al azar (29,5 % contra 10,0 % de cobertura con el 10 % de horas), pero casi no supera a la tabla histórica (29,1 %).
- **Aporte de la lluvia.** Un poco en 2019 (+0,002 a +0,006 de PR-AUC, con intervalo que excluye 0), sobre todo calibrando las horas lluviosas; en 2020 y 2021 no.
