# Formulación del problema: lluvia y accidentalidad vial en Medellín

Nov 23, 2026 · @Carolina

Predecimos, para cada comuna y cada hora, la probabilidad de que ocurra al menos un accidente con víctimas, para apoyar dónde y cuándo concentrar la vigilancia, y medimos si agregar la lluvia mejora esa predicción frente a un modelo que solo usa el calendario.

## Problema de negocio y decisión

La decisión es dónde y cuándo concentrar una vigilancia limitada, y el modelo sirve solo si ordena las horas de riesgo mejor que las alternativas sin modelo.

**Quién decide (escenario hipotético).** Un equipo de movilidad y seguridad vial, como una secretaría de movilidad o un centro de control de tránsito de Medellín. Planteamos este escenario para el trabajo: no hay un cliente real ni costos medidos.

**Qué decide.** Para cada día, ordenar las combinaciones comuna-hora de mayor a menor riesgo de accidente con víctimas y poner la presencia preventiva en las más altas. Con 18 unidades territoriales y 24 horas hay 432 combinaciones por día.

**Con qué recursos (supuesto).** La vigilancia alcanza para cubrir el 10 % de las combinaciones, unas 43 por día. También probamos 5, 20 y 30 %.

**Contra qué se compara.** Contra dos formas de decidir sin modelo: el azar, y la tabla histórica, que ordena las horas por la frecuencia de accidentes con víctimas que hubo antes en esa misma comuna, hora y tipo de día (laboral, sábado o domingo y festivo).

**Pregunta del proyecto.** ¿Agregar la lluvia al calendario ordena mejor las horas de riesgo? Si sí, la lluvia entra en la decisión diaria; si no, el calendario basta.

## Tarea de aprendizaje automático

Es una clasificación binaria: para cada comuna y hora, el modelo estima la probabilidad de que ocurra al menos un accidente con víctimas.

| Elemento | Definición |
| --- | --- |
| Tipo de tarea | Clasificación binaria con salida en probabilidad (0 a 1), usada para ordenar las comuna-hora de mayor a menor riesgo |
| Unidad de análisis | Una comuna en una hora: 18 unidades (comunas 1 a 16 y los códigos 60 y 80) × 24 horas × cada día de 2014 a septiembre de 2021. Se excluyen los códigos 50, 70 y 90, que casi no tienen accidentes (menos del 1 % de sus horas) |
| Variable objetivo | y = 1 si hubo al menos un accidente con víctimas en esa comuna y hora; y = 0 si no. Ocurre en cerca del 12,5 % de las filas de 2019 |
| Variables de calendario | Comuna, hora, día de la semana, mes, festivo y año |
| Variables de lluvia | Lluvia de la hora (mm), acumulados de 3, 6 y 24 horas, horas secas seguidas, indicador de lluvia y lluvia por franja del día |
| Métrica principal | PR-AUC, porque el evento es raro. Un modelo al azar obtiene la prevalencia (0,125) |
| Métricas de apoyo | ROC-AUC, log loss, Brier, precisión, recobrado y F1 con el umbral del proyecto, y captura del 10 % de mayor riesgo (fracción de las comuna-hora con accidente que quedan dentro de ese 10 %) |
| Validación en el tiempo | El umbral se escoge ajustando con datos hasta 2017 y probando en 2018. El modelo final se ajusta con 2014 a 2018 y se prueba en 2019. Robustez: 2020 y enero a junio de 2021 |
| Búsqueda de hiperparámetros | Validación cruzada temporal con tres pliegues que crecen: entrenar 2014–2015 y validar 2016; entrenar 2014–2016 y validar 2017; entrenar 2014–2017 y validar 2018 |
| Incertidumbre | Bootstrap por bloques de semanas (200 repeticiones) sobre la diferencia de PR-AUC entre el modelo con lluvia y el modelo sin lluvia |
| Modelos comparados | Azar (prevalencia), tabla histórica, regresión logística (aditiva, con interacciones, con lluvia y con lluvia × franja) y gradient boosting (sin y con lluvia) |

## Supuestos

Estos supuestos sostienen los resultados; si alguno falla, las conclusiones cambian.

**Sobre los datos**

- **Accidentes.** MEData registra con la comuna y la hora correctas los accidentes con víctimas de 2014 a septiembre de 2021, con el mismo criterio todos los años.
- **Lluvia de la comuna.** Se toma de la primera estación SIATA de su lista con dato válido en esa hora, y esa estación representa a toda la comuna.
- **Calidad de la lluvia (regla C).** Cada sensor del pluviómetro se usa solo si su código de calidad no lo marca como dudoso; un código desconocido se trata como dudoso. Un sensor cuenta en una hora si tiene lecturas válidas en al menos 54 de 60 minutos.
- **Lluvia de la hora.** Es el promedio de los dos sensores si ambos cuentan, o el valor del que cuente si solo uno lo hace.
- **Filas sin lluvia.** Se descartan las filas sin los datos de lluvia que usa el modelo (3,8 % del total), también para los modelos sin lluvia, para compararlos sobre las mismas filas.

**Sobre el método y la decisión**

- **El pasado sirve para el futuro.** La relación entre calendario, lluvia y accidentes aprendida con 2014 a 2018 sigue valiendo en 2019.
- **Prueba intacta.** Los hiperparámetros se eligen solo con los pliegues de 2016 a 2018 y el umbral solo con 2018. El 2019 se usa únicamente para reportar.
- **Comparación justa.** Los modelos con y sin lluvia usan las mismas filas, los mismos años y el mismo procedimiento; solo cambian las variables de lluvia.
- **Semanas como bloques.** Las semanas son casi independientes entre sí, así que el bootstrap remuestrea semanas completas y no horas sueltas.
- **Capacidad de vigilancia.** Cubrir el 10 % de las comuna-hora de cada día es un supuesto, no un dato; se prueban también 5, 20 y 30 %.
- **Efecto de la vigilancia.** Si se hiciera, cada comuna-hora cubierta evitaría una fracción de sus accidentes; en los escenarios usamos 5, 10 y 20 %, que son hipótesis y no una medición.

## Restricciones y límites

Los resultados describen asociaciones entre lluvia y accidentes en datos de 2014 a 2021; no demuestran que la lluvia cause accidentes ni prueban un beneficio en la calle.

- **Asociación, no causa.** El modelo mide si la lluvia ayuda a anticipar accidentes, no cuántos se evitarían. Los escenarios de accidentes evitados suponen un efecto de la vigilancia que no medimos.
- **Mejora pequeña frente al calendario.** Al agregar lluvia, la PR-AUC de 2019 sube unas pocas milésimas, y en 2020 y 2021 esa diferencia es cercana a cero.
- **Poca ventaja sobre la tabla histórica.** Esa tabla ya logra casi todo lo que logra el modelo. El valor del modelo está en medir el efecto de la lluvia y en dar un orden reproducible, no en superar de lejos a la tabla.
- **Lluvia observada, no pronosticada.** El modelo usa la lluvia medida en la hora y en las anteriores. Para decidir con anticipación haría falta un pronóstico, que tiene errores, y el beneficio sería menor o igual.
- **Una estación describe toda la comuna.** Puede llover distinto en otros barrios de la misma comuna.
- **Datos que faltan.** Se descartan las filas sin dato de lluvia (3,8 %) para todos los modelos. No hay datos de tráfico, de número de vehículos ni de infraestructura, que pueden explicar más que la lluvia.
- **Registro de accidentes.** Solo cuentan los accidentes que quedaron en MEData; un subregistro que cambie con la lluvia sesgaría la asociación.
- **Cambios en el tiempo.** El modelo se ajusta con 2014 a 2018 y puede no servir en años distintos, como 2020 (pandemia). 2021 llega solo hasta junio.
- **Sin costos reales.** No conocemos el costo de una hora de vigilancia ni de un accidente, así que el impacto se expresa como cobertura de accidentes y no en pesos.
- **Uso de los datos.** Los datos de SIATA no se suben a GitHub ni se redistribuyen, y los datos originales no se modifican.
