# Tablero del proyecto integrador

Esta carpeta es el tablero del proyecto integrador, **Lluvia y accidentalidad vial en Medellín**. Tiene seis pestañas: cuatro de accidentes (Cuándo, Quiénes, Cómo ocurren y Dónde), la pestaña **Lluvia** (`pestanas/lluvia.py`), que mide cuánto cambia el riesgo de accidente cuando llueve, y el **Simulador** (`pestanas/simulador.py`), que le pregunta al modelo con lluvia publicado en AWS (Lambda + API Gateway) cuánto cambia la probabilidad de un accidente con víctimas según la comuna, el día, la hora y la lluvia. El modelo no corre en el tablero: el tablero llama a la API (`api_modelo.py`, solo librería estándar).

Las cuatro pestañas de accidentes usan solo accidentes (MEData, 2014 a septiembre de 2021), sin lluvia, y comparten los filtros de años y comunas de la barra lateral. Lluvia y Simulador no usan esos filtros.

## Cómo ejecutarlo

Desde esta carpeta (`04_dashboard`), en una terminal (PowerShell o la terminal de VS Code):

```
pip install -r requirements.txt
python -m streamlit run app.py
```

Se abre en el navegador (`http://localhost:8501`). Requiere Python 3.9 o superior.

**Dirección y clave de la API.** Están en `.streamlit/secrets.toml`, con las llaves `API_URL` (la dirección base de la API, sin la ruta) y `API_TOKEN` (la clave); el formato está en `secrets.toml.ejemplo`. Ese archivo está en el repositorio privado, así que el Simulador y la descarga de datos funcionan sin configurar nada. La clave deja de servir cuando se eliminan los recursos de AWS.

**Datos de las pestañas de accidentes.** Son una fila por víctima. Se descargan de AWS al arrancar (la tabla `gold/tablero_victimas/` de S3, por la ruta `GET /datos/victimas` de la API, con la misma dirección y clave). Si no hay clave, internet o la API no responde, se leen de `datos/victimas.csv.gz`, que es la misma tabla. La terminal dice cuál se usó (`[datos] víctimas leídas desde AWS` o `del archivo local`). Con la variable de entorno `TABLERO_DATOS=local` se usa siempre el archivo local, y `python verificar_datos_aws.py` comprueba que las dos tablas son idénticas. El archivo local se regenera desde la base original con `python preparar_datos.py --entrada RUTA/Mede_Victimas_inci.csv`.

**Datos de Lluvia.** La pestaña lee `datos/lluvia.json` y `datos/comunas.json`, que ya están en el repositorio (ver «La pestaña Lluvia»).

**Simulador.** La primera consulta tarda unos 9 segundos (la función de AWS arranca en frío); las siguientes responden en una fracción de segundo. Si falta la clave o la dirección, o la API no responde, la pestaña lo dice con un mensaje; las otras cinco pestañas funcionan sin la API.

## Qué hay en cada pestaña

| Pestaña | Archivo | Pregunta | Gráficos (en las de accidentes, fila 1 = los principales; fila 2 = de apoyo) |
|---|---|---|---|
| Cuándo | `pestanas/cuando.py` | ¿Cuándo ocurren? | Barras de accidentes por año y mapa de calor día × hora. Apoyo: barras por día de la semana y por mes del año |
| Quiénes | `pestanas/quienes.py` | ¿A quiénes lesionan? | Barras por tipo de víctima y barras por edad, cada una con su gravedad al lado |
| Cómo ocurren | `pestanas/como.py` | ¿Qué clase de accidente es? | Barras por clase (cuántas víctimas y qué tan graves) y mapa de calor clase × tipo de víctima. Apoyo: líneas de cada clase, año por año |
| Dónde | `pestanas/donde.py` | ¿Dónde cambia el perfil y dónde se accidenta más de noche? | Mapa de calor comuna × tipo de víctima y barras con el porcentaje de accidentes de noche por comuna. Apoyo: barras de accidentes y de muertos por comuna |
| Lluvia | `pestanas/lluvia.py` | ¿Cambia el riesgo de accidente cuando llueve? | Dos barras, mapa de las comunas, franjas del día, tipo de día, cantidad de lluvia y cuánto pesa la lluvia frente a la hora y la comuna (ver «La pestaña Lluvia») |
| Simulador | `pestanas/simulador.py` | ¿Qué probabilidad de accidente estima el modelo? | Probabilidad por escenario de lluvia, con el umbral de alerta (ver «El Simulador») |

Cada archivo de pestaña tiene una función por gráfico (devuelve la imagen), una función por título (la conclusión) y `render()`, que arma la pestaña.
Lo compartido está en `app.py` (página, filtros, cifras de arriba), `tema.py` (colores y estilos), `graficos.py` (los gráficos que se repiten: barras pareadas, barras simples, mapa de calor por filas, líneas con nombre al final) y `datos.py` (carga y cálculos comunes).

## Cómo está diseñado el tablero

Reglas de diseño que se repiten en los gráficos de las pestañas de accidentes y de Lluvia. Los colores y estilos están en `tema.py`.

- **El título es la conclusión.** Cada gráfico tiene como título lo que hay que ver (cambia con los filtros) y un subtítulo que dice qué se mide. Los títulos nombran lo más relevante (las comunas, la clase, el día o el mes que destacan).
- **Un acento, el resto en gris.** Ámbar = cuántos; azul = qué tan graves o cuántos muertos. Lo que no es el mensaje va en gris.
- **Sin leyendas, con etiquetas directas.** Los valores están escritos en las barras y en las celdas; los picos, la cuarentena y el nombre de cada línea se señalan en el gráfico.
- **Líneas de referencia.** Promedio de muertos por 1.000 víctimas, promedio de accidentes de noche de la ciudad y, en el gráfico por mes del año, el promedio de los 12 meses.
- **Sin ejes dobles ni tortas.** Cuando hay dos medidas se usan dos paneles alineados.
- **Barras desde cero**, con separación de media barra y con el valor escrito en cada una.
- **Un solo nivel de tiempo.** La tendencia está por año (barras desde cero, con el valor encima y el cambio frente al año anterior debajo). El año incompleto, 2021, va rayado.
- **Mapas de calor de un solo tono,** de claro a oscuro, con la misma escala en todas las celdas.
- **La incertidumbre se ve.** En las barras de noche por comuna solo se pinta de ámbar una comuna si su margen de error del 95 % queda por encima del promedio de la ciudad. Los grupos con pocos casos se rotulan «pocos casos» en vez de dibujarse. En Lluvia pasa lo mismo: el margen de error no se dibuja, decide el color (ámbar solo si queda entero por encima de cero) y lo que no se distingue se rotula «sin cambio claro».
- **Orden de lectura.** Cifras arriba, gráficos de apoyo abajo, filtros de contexto en la barra lateral y selectores propios en cada pestaña.
- **Una sola paleta**, definida en `tema.py`: si hay que cambiar un color, se cambia solo ahí.

## Cómo se calcula (pestañas de accidentes)

- **Accidente** = un `Radicado` distinto (un incidente con al menos una víctima). **Víctima** = una fila de la base (persona herida o muerta).
- **Muertos por 1.000 víctimas** = muertos / víctimas × 1.000. Se muestra solo si el grupo tiene al menos 100 víctimas y 5 muertos; un título solo afirma que un grupo es «el que más muere» con al menos 10 muertos.
- **Accidente de noche** = ocurre entre las 10 p. m. y las 6 a. m. (horas 22 a 5). El porcentaje de una comuna = accidentes de noche / accidentes de la comuna. El promedio de la ciudad incluye los accidentes que no traen comuna (13,7 %; sin ellos, 13,6 %).
- **Margen de error (95 %)** = intervalo de Wilson para una proporción. En Dónde (noche), ámbar = una de las tres comunas de mayor porcentaje, con al menos 1.000 accidentes y con el límite inferior del intervalo por encima del promedio de la ciudad (el intervalo no se dibuja, pero decide el color). Con menos de seis comunas elegidas se resalta solo una. En Quiénes y Cómo ocurren, azul = la tasa del grupo supera el promedio.
- **Tipo de víctima**: «En moto» suma motociclista y acompañante; «Pasajero o conductor» son los que no van en moto.
- **Clase de accidente** (`Clase_incidente`): choque, atropello, caída de ocupante, volcamiento y otro. La base no detalla qué hay en «otro»; los 24 incendios se suman ahí.
- **Gráfico por mes del año**: promedio de accidentes de cada mes en los años elegidos hasta 2019 (2020 se deja fuera porque la pandemia cambia el patrón, y 2021 porque está incompleto; la línea es el promedio de los 12 meses). Solo afirma algo en el título si hay al menos 4.000 accidentes (con menos, la diferencia sería azar). El gráfico por día de la semana exige 1.500.
- **Líneas por clase**: accidentes de cada año divididos entre los meses de ese año (12; en 2021, 9), para que 2021 se compare bien. Se resalta la clase más frecuente y su valor va escrito en cada año.
- **Accidentes por año**: accidentes (`Radicado` distintos) de cada año elegido. Cambio = accidentes del año / accidentes del año anterior − 1. El título solo afirma «cayeron» o «subieron» si el cambio es de 10 % o más y cada año comparado tiene al menos 1.000 accidentes; si ningún año cambia tanto, dice entre qué valores se mantuvo. 2021 (enero a septiembre) no se compara con un año entero.
- Las comunas con menos de 300 víctimas en la selección no se comparan en la pestaña Dónde (Palmitas tiene 27 en todo el periodo).

## La pestaña Lluvia: qué muestra, cómo se calcula y sus límites

Responde una pregunta: **¿cambia el riesgo de accidente cuando llueve?** Es la única pestaña, además del Simulador, que usa la lluvia medida por el SIATA. No usa los filtros de la barra lateral (siempre muestra todo el periodo) y no necesita la API: lee `datos/lluvia.json`, un resumen de unos 17 KB que genera `preparar_lluvia.py`, y `datos/comunas.json`, los límites de las comunas para el mapa (los genera `preparar_mapa.py`). La pestaña no recalcula nada. Todo lo que dibuja sale de la grilla comuna × hora, la misma tabla que usa el modelo. Está pensada para entenderse sola: barras y un mapa, con la conclusión en cada título y sin márgenes de error dibujados (el color los resume).

| Gráfico | Qué muestra |
|---|---|
| Dos barras | De cada 100 horas en una comuna, en cuántas hubo al menos un accidente: 8,4 en horas secas iguales y 9,8 con lluvia, y la diferencia (+16 %) |
| Mapa de comunas | Cuánto más probable es un accidente con lluvia en cada comuna. Ámbar (más oscuro = más aumento): se distingue un aumento; gris: no se distingue un cambio. Cada nombre se escribe dentro de su comuna |
| Franjas del día | Lo mismo por franja de 4 horas |
| Tipo de día | Lo mismo en días laborales y en fines de semana y festivos |
| Cantidad de lluvia | Lo mismo según los milímetros caídos en la hora (ligera, moderada, fuerte) y en la hora siguiente a que para de llover |
| Qué pesa más | Cuántas veces más probable es un accidente entre la hora y la comuna más y menos riesgosas, entre días laborales y no laborales, y con lluvia frente a horas secas iguales |

**Cómo se calcula** (el cálculo está en `preparar_lluvia.py`):

- **Unidad.** Cada comuna en cada hora, de enero de 2014 a septiembre de 2021 (21 comunas × 67.920 horas, la grilla `data/procesado/grilla_con_lluvia.csv.gz`). Una hora «tiene accidente» si hubo al menos uno con víctimas. La lluvia de cada comuna es la de su estación del SIATA asignada.
- **Hora con lluvia, hora seca.** Con lluvia: cayeron 0,1 mm o más en la hora (el pluviómetro mide de 0,127 en 0,127 mm). Seca: sin lluvia en esa hora ni en las 3 anteriores. Las horas intermedias (la hora siguiente a que para de llover y 2 o 3 horas después) se analizan aparte y no entran en la referencia seca. Quedan 138.919 horas con lluvia y 1.131.859 secas; se descartan 16.737 horas porque falta el dato de lluvia de alguna de las 4.
- **Por qué no se compara contra todas las horas secas.** Hacerlo engaña: con lluvia hay accidentes en el 9,8 % de las horas y en todas las secas en el 10,4 %, como si lloviendo hubiera menos. Pero la lluvia cae sobre todo de noche (el 50 % de las horas con lluvia está entre las 8 p. m. y las 4 a. m., frente al 33 % de todas las horas), y de noche hay menos accidentes. Por eso cada hora con lluvia se compara con horas secas de **la misma comuna, hora del día, tipo de día (laboral, o fin de semana o festivo) y año**: si esas horas hubieran estado secas, habrían tenido accidente el 8,4 % de las veces, no el 9,8 %. Esa es la comparación de las dos barras (la cifra de 10,4 % solo se menciona en la nota de la pestaña).
- **Aumento** = observado / esperado − 1. En total es **+16 %** (razón 1,16; margen de error de 1,14 a 1,19). Si las horas se agrupan de otras formas (sin año, con mes, con día de la semana y festivo en vez de tipo de día, sin comuna), el aumento queda entre 12 % y 17 %; con el método de Mantel–Haenszel da 17 %; con solo las 16 comunas urbanas, 17 %, y con solo 2014 a 2019, 17 %.
- **Margen de error (95 %) y colores.** Se remuestrean días completos dentro de cada año (*bootstrap* por días, 300 repeticiones, semilla fija), con todas sus comunas y horas, porque las horas de un mismo día se parecen entre sí. Ese margen es entre 7 % y 54 % más ancho que el que resulta de tratar cada hora como independiente en el total, las franjas, el tipo de día, la cantidad de lluvia y los años (en las comunas varía: de 18 % más angosto a 17 % más ancho). No se dibuja: una barra es ámbar si su margen queda entero por encima de cero, gris si baja, y si incluye el cero se rotula «sin cambio claro» (igual que «pocos casos» en la pestaña Dónde).
- **Mapa.** El mismo cálculo, hecho en cada comuna (las horas secas de referencia también son de esa comuna). Se distingue un aumento en 8 de las 16 comunas: La América (+36 %), Laureles Estadio (+35 %), Guayabal (+30 %), Belén (+28 %), Castilla (+27 %), El Poblado (+23 %), Robledo (+17 %) y La Candelaria (+12 %). En las otras 8 (Popular, Santa Cruz, Manrique, Aranjuez, Doce de Octubre, Villa Hermosa, Buenos Aires y San Javier) no se distingue un cambio: puede que no lo haya o que no alcancen los datos. Los corregimientos no se dibujan en el mapa: Palmitas, Altavista y Santa Elena tienen menos de 1.000 accidentes en todo el periodo y no se comparan, y en San Cristóbal y San Antonio de Prado no se distingue un cambio. Cada nombre se coloca por cálculo en el punto de la comuna donde cabe entero, y el tamaño de letra baja si hace falta. Los límites vienen de GeoMedellín (Alcaldía de Medellín), capa «Limite_Comuna_Corregimiento»; `preparar_mapa.py` los simplifica (unos 30 m) y los guarda en `datos/comunas.json`.
- **Franjas.** De 4 a. m. a 8 a. m. +46 %, de 8 a. m. a 12 p. m. +28 %, de 12 p. m. a 4 p. m. +22 %, de 4 p. m. a 8 p. m. +11 %, de 8 p. m. a 12 a. m. +5 % (el límite inferior queda apenas por encima de cero) y de 12 a. m. a 4 a. m. sin cambio claro (−5 %, margen de 0,89 a 1,03).
- **Tipo de día.** Laboral: de lunes a viernes sin festivos; no laboral: sábado, domingo y festivos (el mismo tipo de día con el que se arman las horas iguales). Con lluvia el aumento es de +21 % en días laborales (margen de 1,18 a 1,25) y de +6 % en fines de semana y festivos (de 1,02 a 1,11). Los márgenes no se cruzan, así que la diferencia es real en estos datos; por qué ocurre no se midió.
- **Cantidad de lluvia.** Ligera: menos de 2,5 mm en la hora; moderada: de 2,5 a 7,6 mm; fuerte: más de 7,6 mm (los cortes usuales de la meteorología). El aumento no crece con la cantidad de lluvia: +18 %, +12 % y +10 %, y los márgenes de moderada y fuerte se cruzan con el de ligera. La hora siguiente a que para de llover sigue en +20 %; a las 2 o 3 horas baja a +5 % (esa cifra está en `lluvia.json` y no se dibuja).
- **Años** (solo en la nota de la pestaña). +10 % (2014), +19 %, +18 %, +20 %, +17 %, +20 % (2019), +7 % (2020) y +17 % (2021, hasta septiembre). En 2020 el margen llega a cero (de 0,99 a 1,16), así que ese año no se distingue de «sin cambio»; fue el año de la cuarentena, pero no se midió si eso lo explica.
- **Qué pesa más.** Probabilidad de que haya al menos un accidente en una comuna y hora, en las 1.409.583 comunas-hora con dato de lluvia. Por hora del día va de 1,8 % (3 a. m.) a 16,0 % (5 p. m.): 9,0 veces. Entre las 16 comunas, de 4,3 % (Santa Cruz) a 32,5 % (La Candelaria): 7,6 veces. En días laborales es de 10,9 % y en no laborales de 9,3 %: 1,17 veces. Para la lluvia no se usa la diferencia cruda (que mezcla la hora del día) sino el aumento de 1,16 veces frente a horas secas iguales. Comparar el caso más y el menos riesgoso de un factor con muchos niveles (24 horas, 16 comunas) exagera frente a uno de dos niveles como la lluvia; por eso cada barra dice qué compara. Aun así la hora y la comuna pesan mucho más, y es coherente con el modelo: el calendario y la comuna ya explican casi todo y sumar la lluvia mejora el PR-AUC solo unas milésimas.
- **Clases de accidente y gravedad (calculadas, no dibujadas).** Salen del archivo de incidentes (`incidentes_limpio.csv.gz`), no de la grilla, y quedan en `lluvia.json`; la pestaña no las dibuja porque el modelo no las predice. Para cada clase se cuenta una hora como «con accidente de esa clase» si hubo al menos uno, y se compara con la probabilidad de esa misma clase en las horas secas iguales: con lluvia suben los volcamientos (+85 %), «otro» (+66 %) y las caídas de ocupante (+59 %), y bajan los atropellos (−16 %) y los choques (−5 %). En gravedad entran los 151.853 accidentes que tienen comuna y caen en una hora con lluvia o seca: 9,2 muertos por cada 1.000 víctimas en horas secas (1.561 muertos y 170.072 víctimas) y 7,1 con lluvia (141 muertos y 19.827 víctimas). La diferencia se explica por la mezcla de clases: con lluvia hay menos atropellos (12,5 % de las víctimas, contra 18,2 %), que son los que más matan (24,2 muertos por 1.000 víctimas en horas secas); con la mezcla de la lluvia y la gravedad de cada clase en horas secas el resultado es 7,1. Es decir, en estos datos no se ve que la lluvia haga más graves los accidentes de una misma clase.
**Límites.** Son asociaciones observadas, no causas: la lluvia también cambia cuánta gente sale y a qué velocidad se maneja, y eso no se mide. La lluvia de una estación se toma como la de toda la comuna (en las zonas rurales la estación puede estar a 5 u 8 km). Solo entran los accidentes con comuna y con dato de lluvia (169.453 de 189.101). La pestaña mide si hay un accidente, no qué tan graves son. El aumento es de probabilidad de que haya al menos un accidente en una comuna y hora, no de cuántos accidentes hay. Que el aumento se distinga en unas comunas y no en otras no está explicado: los datos no dicen por qué.

**Regenerar los archivos de la pestaña.** Desde esta carpeta: `python preparar_lluvia.py` (necesita pandas y numpy, y el repositorio completo, porque lee `../data/procesado/grilla_con_lluvia.csv.gz` y `../01_preparacion_datos/salidas_accidentes/incidentes_limpio.csv.gz`; tarda unos 30 segundos). El script se detiene si los accidentes de la grilla no coinciden con los del archivo de incidentes, o si el cálculo del margen de error no reproduce el aumento ya calculado. Para el mapa: `python preparar_mapa.py --entrada RUTA/limite_comunas.geojson`, con el GeoJSON descargado de GeoMedellín (necesita numpy; no hace falta para ejecutar el tablero).

## El Simulador: qué muestra y sus límites

- **Qué hace.** Se elige una comuna, un día, una hora y la lluvia, y el tablero le pregunta a la API en AWS (Lambda y API Gateway) la probabilidad estimada de que haya al menos un accidente con víctimas en esa comuna y hora. El modelo no corre en el tablero. No usa los filtros de la barra lateral; tiene sus propios selectores.
- **Escenarios de lluvia (ilustrativos).** *Sin lluvia* (0 mm y 24 horas secas antes), *lluvia ligera* (0,5 mm en esa hora y 3 mm en las últimas 24 h) y *lluvia fuerte* (8 mm en esa hora y 30 mm en las últimas 24 h). También se puede escribir una lluvia personalizada.
- **Cómo se lee.** Arriba van la probabilidad del escenario elegido, si se activa la alerta (desde 20,3 %) y la probabilidad sin lluvia en la misma comuna, día y hora. En el gráfico, las barras comparan los escenarios (en ámbar el elegido) y la línea punteada es el umbral de alerta. La pestaña arranca en La Candelaria, 13 de septiembre de 2019, 18 h, con lluvia fuerte.
- **Qué modelo es.** Gradient boosting entrenado con 2014 a 2018 y probado con 2019, que no vio al entrenar: PR-AUC 0,32, cuando un modelo al azar daría 0,13.
- **Qué comunas cubre.** 18 unidades: las 16 comunas y los corregimientos de San Cristóbal y San Antonio de Prado. No incluye Palmitas, Altavista ni Santa Elena, porque casi no tienen horas con accidentes.
- **Límites.** Usa la lluvia observada, no un pronóstico; para decidir con anticipación haría falta un pronóstico, y el beneficio sería menor o igual. Los escenarios son ilustrativos. Es una asociación observada en los datos, no una causa. La lluvia aporta poco al modelo en conjunto: en 2019 mejora el PR-AUC unas milésimas (+0,0051 con gradient boosting) y en 2020 y 2021 no aporta, así que el cambio que muestra el Simulador al llover puede ser pequeño.

## Cosas que conviene saber

- **Los gráficos son imágenes** (matplotlib), no gráficos interactivos: no muestran información al pasar el cursor. La interactividad está en los filtros y en los selectores. Se hizo así para controlar el diseño y que la letra no cambie de un computador a otro; los gráficos llevan su tipografía en `fuentes/` (TeX Gyre Heros Condensed, licencia GUST).
- **La fuente de la página (Overpass)** se descarga de Google Fonts. Sin internet se ve con la fuente del sistema; nada se rompe.
- **El 9 % de las víctimas no trae comuna** (en 2021 sube a 13 %). Cuentan en los totales de la ciudad y en las pestañas Cuándo, Quiénes y Cómo ocurren, pero no aparecen en Dónde.
- **2021 llega hasta septiembre.** Así llega la base. Por eso aparece rayado y no se compara con un año completo; en el gráfico de clases por año se usa el promedio por mes para que 2021 sea comparable.
- **Son asociaciones, no causas.** Los conteos por comuna no consideran cuántas personas o vehículos circulan (la base no trae la población por comuna, así que no hay tasas por habitante); La Candelaria es el centro de la ciudad. Los datos tampoco explican por qué hay más accidentes de noche en ciertas comunas: en la ciudad, 23 % de los accidentes del domingo y 17 % de los del sábado ocurren de noche, contra 10 % u 11 % de martes a jueves, pero no se evaluó por comuna.
- **Comunas con pocos casos.** Santa Elena (491 accidentes en todo el periodo) y Altavista (536) no llevan barra en el gráfico de noche y dicen «pocos casos»: con menos de 1.000 accidentes, el porcentaje cambia mucho de un año a otro.
- **2019 tuvo más accidentes que 2018.** 25.283 contra 23.196 (9 % más); la subida se concentra en el segundo semestre, sobre todo en volcamientos y en la clase «otro».
- **Limpieza de la base** (en `preparar_datos.py`, sin inventar valores): se quitan ~812.000 filas vacías de la exportación; «Sin Inf» y «Sin inf» se unifican como «Sin dato»; se descartan 10 registros incompletos (5 sin número de radicado y 5 sin hora, todos de víctimas fallecidas), los mismos que descarta el pipeline del modelo, así que el tablero y el modelo cuentan los mismos accidentes (189.101) y víctimas (235.833); de las 7 filas con hora «Sin Inf», 2 toman la hora de `Hora_incidente`; no se eliminan filas repetidas (pueden ser dos personas con el mismo perfil en el mismo accidente).
- **Origen de los datos del tablero.** Las cuatro primeras pestañas usan solo MEData (datos abiertos de Medellín). La pestaña Lluvia usa un resumen de la lluvia del SIATA (`datos/lluvia.json`, solo resultados agregados, sin datos por estación) y los límites de las comunas de GeoMedellín (`datos/comunas.json`). `datos/victimas.csv.gz` pesa unos 1,6 MB y está en el repositorio.
