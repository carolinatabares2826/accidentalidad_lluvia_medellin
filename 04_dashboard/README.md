# Tablero del proyecto integrador

Esta carpeta es el tablero del proyecto integrador.
Tiene cuatro pestañas de accidentes y la pestaña **Simulador** (`pestanas/simulador.py`), que le pregunta al modelo con lluvia publicado en AWS
(Lambda + API Gateway) cuánto cambia la probabilidad de un accidente con víctimas según la comuna, el día, la hora y la lluvia.
El modelo no corre en el tablero: el tablero llama a la API (`api_modelo.py`, solo librería estándar).

## Cómo ejecutarlo con el Simulador (PowerShell, desde esta carpeta)

El Simulador consulta la API publicada en AWS, que necesita una dirección y una clave. Hay dos formas de darlas. Primera, variables de entorno en la ventana de PowerShell antes de iniciar el tablero (valen solo para esa ventana):

```
$env:API_URL = "https://XXXXXXXX.execute-api.us-east-1.amazonaws.com"    # dirección base de la API, SIN la ruta
$env:API_TOKEN = Read-Host "Clave de la API"                              # escriba la clave cuando la pida
python -m streamlit run app.py
```

Segunda: el archivo `.streamlit/secrets.toml` (el modelo está en `secrets.toml.ejemplo`, con `API_URL` y `API_TOKEN`). El equipo decidió subirlo al repositorio privado para que se pueda probar el Simulador; como el `.gitignore` lo ignora, se sube con `git add -f 04_dashboard/.streamlit/secrets.toml`. Con ese archivo el tablero también se inicia desde la raíz del repositorio: `python -m streamlit run 04_dashboard/app.py`. La clave deja de servir cuando se eliminan los recursos de AWS.
La primera consulta del Simulador puede tardar unos 9 segundos (la función de AWS arranca en frío); las siguientes responden en una fracción de segundo.
Si falta la clave o la dirección, o la API no responde, la pestaña lo dice con un mensaje; las otras cuatro pestañas funcionan sin la API.

---

# Las cuatro pestañas de accidentes

Usan solo accidentes (MEData, 2014 a septiembre de 2021), sin lluvia.
Cuatro pestañas (Cuándo, Quiénes, Cómo ocurren, Dónde) con filtros comunes de años y comunas.

## Cómo ejecutarlo

Desde esta carpeta (`04_dashboard`), en una terminal o en la terminal de VS Code:

```
pip install -r requirements.txt
python -m streamlit run app.py
```

Se abre en el navegador (`http://localhost:8501`). Los datos ya vienen en `datos/victimas.csv.gz`; no hay que preparar nada.
Si quieren regenerarlos desde la base original: `python preparar_datos.py --entrada RUTA/Mede_Victimas_inci.csv`.
Python 3.9 o superior.

## Quién edita qué

| Pestaña | Archivo | Pregunta | Gráficos (fila 1 = los de la historia; fila 2 = de apoyo) | Responsable |
|---|---|---|---|---|
| Cuándo | `pestanas/cuando.py` | ¿Cuándo ocurren? | Barras de accidentes por año y mapa de calor día × hora. Apoyo: barras por día de la semana y por mes del año | Estudiante A |
| Quiénes | `pestanas/quienes.py` | ¿A quiénes lesionan? | Barras por tipo de víctima y barras por edad, cada una con su gravedad al lado | Estudiante B |
| Cómo ocurren | `pestanas/como.py` | ¿Qué clase de accidente es? | Barras por clase (cuántas víctimas y qué tan graves) y mapa de calor clase × tipo de víctima. Apoyo: líneas de cada clase, año por año | Estudiante B |
| Dónde | `pestanas/donde.py` | ¿Dónde cambia el perfil y dónde se accidenta más de noche? | Mapa de calor comuna × tipo de víctima y barras con el porcentaje de accidentes de noche por comuna. Apoyo: barras de accidentes y de muertos por comuna | Estudiante C |

Cada archivo de pestaña tiene una función por gráfico (devuelve la imagen), una función por título (la conclusión) y `render()`, que arma la pestaña.
Así pueden trabajar a la vez sin pisarse. Lo compartido: `app.py` (página, filtros, cifras de arriba), `tema.py` (colores y estilos; si cambian un color, que sea ahí),
`graficos.py` (los gráficos que se repiten: barras pareadas, barras simples, mapa de calor por filas, líneas con nombre al final) y `datos.py` (carga y cálculos comunes).

## Guion para presentar el tablero

Son cuatro pestañas para tres personas: B cuenta «Quiénes» y «Cómo ocurren» seguidas, porque se conectan (los atropellos son peatones). Las cuatro pestañas de accidentes están pensadas para unos 6 minutos (2 por persona): basta con los gráficos de la **fila 1** de cada pestaña; los de la fila 2 quedan para preguntas o si sobra tiempo. Al final va el Simulador (unos 2 minutos más), que une la lluvia, el modelo y AWS. Los tiempos son una propuesta: ajústenlos al tiempo real de la presentación.

**Estudiante A, Cuándo (2 min).** Presenta la pregunta y las cifras de arriba (189.111 accidentes, 235.843 víctimas, 1.949 muertos).
- Calor: entre semana hay dos picos, a las 7 a. m. y a las 5 p. m., la entrada y la salida del trabajo. El sábado y el domingo no tienen esos picos.
- Tendencia por año: de 2014 a 2019 hubo entre 23.199 y 26.859 accidentes por año (2019: 25.283, 9 % más que 2018). En 2020, con la cuarentena, bajaron a 18.988: 25 % menos que en 2019. 2021 va rayado porque solo llega a septiembre: 17.443 accidentes, casi el nivel de 2019 en los mismos meses (18.057). Debajo de cada año está el cambio frente al año anterior.
- Apoyo: el domingo hay 23 % menos accidentes que un día entre semana; agosto es el mes con más accidentes (2.326 en promedio) y enero el que menos (1.878): 24 % de diferencia.
- Demostración: mover el filtro de años a 2014–2019 para sacar la pandemia: el título cambia a «Entre 2014 y 2019 los accidentes se mantuvieron entre 23.199 y 26.859 por año». Con un solo año la gráfica pide elegir al menos dos.

**Estudiante B, Quiénes y Cómo ocurren (2 min).**
- Quiénes: a la izquierda cuántas víctimas, a la derecha qué tan graves. 8 de cada 10 víctimas van en moto, pero el peatón es 14 % de las víctimas y 46 % de los muertos (27,5 muertos por cada 1.000 víctimas frente a un promedio de 8,3). Apoyo: los de 20 a 29 años son el grupo con más víctimas (40 %) y la gravedad sube con la edad: en los de 80 o más es unas 12 veces el promedio.
- Cómo ocurren: lo más frecuente son los choques (44 % de las víctimas, en ámbar) y lo más mortal, los atropellos (azul): son 17 % de las víctimas y 46 % de los muertos (22,8 por 1.000, casi el triple del promedio). Es la misma historia del peatón: 78 % de las víctimas de atropello son peatones; en las demás clases, 9 de cada 10 van en moto. Apoyo: los choques son la clase más frecuente, entre 640 y 918 accidentes por mes según el año (el valor está escrito sobre cada punto); el mínimo es 2020, por la cuarentena.
- Demostración: cambiar el sexo en Quiénes (los hombres son 69 % de las víctimas y mueren más: 9,6 frente a 5,4 por 1.000).

**Estudiante C, Dónde (2 min).** Compara comunas fila por fila.
- Calor: Robledo y Castilla tienen más víctimas en moto (81 %); Popular (31 %) y Santa Cruz (28 %) tienen más peatones. El norte de la ciudad tiene muchos más peatones heridos; en El Poblado son 8 %.
- Accidentes de noche (de 10 p. m. a 6 a. m.): en la ciudad son 13,7 % de los accidentes (línea punteada). Manrique (18,5 %), Santa Cruz (16,5 %) y Buenos Aires (16,4 %) son las de mayor porcentaje, en ámbar; El Poblado (11,2 %) y La Candelaria (11,7 %) son las de menor. Las comunas con menos de 1.000 accidentes (Santa Elena y Altavista) dicen «pocos casos»: con tan pocos, el porcentaje cambiaría mucho de un año a otro. Ojo: es una asociación; los datos no explican por qué.
- Dato de apoyo que **no está en el tablero** (calculado aparte, con las 235.843 víctimas): de noche mueren 15,9 por cada 1.000 víctimas y de día 7,0, unas 2,3 veces más. Si quieren mostrarlo, puede ir en la pestaña Cuándo.
- Apoyo: La Candelaria, Castilla y Laureles Estadio suman 37 % de los accidentes y 42 % de los muertos (son conteos, no tasas).
- Demostración: cambiar «Ordenar los gráficos de arriba por» o elegir tres comunas en el filtro.

**Simulador (unos 2 min).** Es la pestaña que junta todo el proyecto: la lluvia del SIATA, el modelo y AWS. No usa los filtros de la barra lateral; tiene sus propios selectores.
- Qué hace: se elige una comuna, un día, una hora y la lluvia, y el tablero le pregunta a la API en AWS (Lambda y API Gateway) la probabilidad estimada de que haya al menos un accidente con víctimas en esa comuna y hora. El modelo no corre en el tablero.
- Escenarios de lluvia (ilustrativos): *sin lluvia* (0 mm y 24 horas secas antes), *lluvia ligera* (0,5 mm en esa hora y 3 mm en las últimas 24 h) y *lluvia fuerte* (8 mm en esa hora y 30 mm en las últimas 24 h). También se puede escribir una lluvia personalizada.
- Cómo leerlo: arriba van la probabilidad del escenario elegido, si se activa la alerta (desde 20,3 %) y la probabilidad sin lluvia en la misma comuna, día y hora. En el gráfico, las barras comparan los escenarios (en ámbar el elegido) y la línea punteada es el umbral de alerta.
- Qué tan confiable es: gradient boosting entrenado con 2014 a 2018 y probado con 2019, que no vio al entrenar: PR-AUC 0,32, cuando un modelo al azar daría 0,13.
- Demostración: dejar la comuna, el día y la hora y cambiar solo la lluvia; luego dejar la lluvia y cambiar solo la hora, para ver cuánto pesa cada cosa. La pestaña arranca en La Candelaria, 13 de septiembre de 2019, 18 h, con lluvia fuerte.
- Para decir en voz alta: usa la lluvia observada, no un pronóstico; los escenarios son ilustrativos; es una asociación observada en los datos, no una causa; y la lluvia aporta poco al modelo en conjunto: en 2019 mejora el PR-AUC unas milésimas (+0,0051 con gradient boosting) y en 2020 y 2021 no aporta, así que el cambio que muestra el Simulador al llover puede ser pequeño.
- Antes de presentar: hacer una consulta de prueba, porque la primera llamada a AWS puede tardar unos segundos (arranque de la función). Si sale un error, revisar `API_URL` y `API_TOKEN` (ver «Cómo ejecutarlo con el Simulador»).
- Preguntas probables: *¿Por qué no están todas las comunas?* El modelo tiene 18 unidades (las 16 comunas y los corregimientos de San Cristóbal y San Antonio de Prado); Palmitas, Altavista y Santa Elena quedaron fuera porque casi no tienen horas con accidentes. *¿Se puede usar para decidir con anticipación?* Hoy usa la lluvia observada; para anticiparse haría falta un pronóstico, y el beneficio sería menor o igual.

**Preguntas probables.** *¿Por qué no hay tasas por habitante?* No hay población por comuna en la base; son conteos y porcentajes.
*¿Qué pasó en 2019?* Hubo 9 % más accidentes que en 2018 (25.283 contra 23.199); la subida se concentra en el segundo semestre, sobre todo en volcamientos y en la clase «otro». *¿Por qué 2021 está rayado?* Solo llega a septiembre; no se compara con un año completo.
*¿Por qué 2021 termina en septiembre?* Así llega la base.
*¿Por qué el gráfico por mes del año no usa 2020 y 2021?* La pandemia cambia el patrón y 2021 está incompleto.
*¿Por qué Santa Elena no tiene barra en la gráfica de noche?* Tiene 491 accidentes en todo el periodo (Altavista, 536); con menos de 1.000 el porcentaje cambia mucho de un año a otro, así que dice «pocos casos». *¿Por qué Aranjuez (15,9 %) o Villa Hermosa (15,6 %) no están en ámbar si superan el promedio?* En ámbar van solo las tres de mayor porcentaje, y solo si su margen de error (95 %) queda por encima del promedio de la ciudad. *¿Por qué de noche?* Los datos no lo dicen. Se sabe que en la ciudad 23 % de los accidentes del domingo y 17 % de los del sábado son de noche, contra 10 % o 11 % de martes a jueves, pero no se probó por comuna.
*¿Qué es «otro»?* La base no lo detalla; además trae 24 incendios, que se sumaron ahí.

## Cómo está diseñado el tablero

Las decisiones de diseño que se repiten en los gráficos de las cuatro pestañas de accidentes. Los colores y estilos están en `tema.py`.

- **El título es la conclusión.** Cada gráfico tiene como título lo que hay que ver (cambia con los filtros) y un subtítulo que dice qué se mide. Los títulos nombran lo más relevante (las comunas, la clase, el día o el mes que destacan).
- **Un acento, el resto en gris.** Ámbar = cuántos; azul = qué tan graves o cuántos muertos. Lo que no es el mensaje va en gris.
- **Sin leyendas, con etiquetas directas.** Los valores están escritos en las barras y en las celdas; los picos, la cuarentena y el nombre de cada línea se señalan en el gráfico.
- **Líneas de referencia.** Promedio de muertos por 1.000 víctimas, promedio de accidentes de noche de la ciudad y, en el gráfico por mes del año, el promedio de los 12 meses.
- **Sin ejes dobles ni tortas.** Cuando hay dos medidas se usan dos paneles alineados.
- **Barras desde cero**, con separación de media barra y con el valor escrito en cada una.
- **Un solo nivel de tiempo.** La tendencia está por año (barras desde cero, con el valor encima y el cambio frente al año anterior debajo). El año incompleto, 2021, va rayado.
- **Mapas de calor de un solo tono,** de claro a oscuro, con la misma escala en todas las celdas.
- **La incertidumbre se ve.** En las barras de noche por comuna solo se pinta de ámbar una comuna si su margen de error del 95 % queda por encima del promedio de la ciudad. Los grupos con pocos casos se rotulan «pocos casos» en vez de dibujarse.
- **Orden de lectura.** Cifras arriba, gráficos de apoyo abajo, filtros de contexto en la barra lateral y selectores propios en cada pestaña.
- **Una sola paleta**, definida en `tema.py`: si hay que cambiar un color, se cambia solo ahí.

## Cómo se calcula

- **Accidente** = un `Radicado` distinto (un incidente con al menos una víctima). **Víctima** = una fila de la base (persona herida o muerta).
- **Muertos por 1.000 víctimas** = muertos / víctimas × 1.000. Se muestra solo si el grupo tiene al menos 100 víctimas y 5 muertos; un título solo afirma que un grupo es «el que más muere» con al menos 10 muertos.
- **Accidente de noche** = ocurre entre las 10 p. m. y las 6 a. m. (horas 22 a 5). El porcentaje de una comuna = accidentes de noche / accidentes de la comuna. El promedio de la ciudad incluye los accidentes que no traen comuna (13,7 %; sin ellos, 13,6 %).
- **Margen de error (95 %)** = intervalo de Wilson para una proporción. En Dónde (noche), ámbar = una de las tres comunas de mayor porcentaje, con al menos 1.000 accidentes y con el límite inferior del intervalo por encima del promedio de la ciudad (el intervalo no se dibuja, pero decide el color). Con menos de seis comunas elegidas se resalta solo una. En Quiénes y Cómo ocurren, azul = la tasa del grupo supera el promedio.
- **Tipo de víctima**: «En moto» suma motociclista y acompañante; «Pasajero o conductor» son los que no van en moto.
- **Clase de accidente** (`Clase_incidente`): choque, atropello, caída de ocupante, volcamiento y otro. Los 24 incendios se suman a «otro».
- **Gráfico por mes del año**: promedio de accidentes de cada mes en los años elegidos hasta 2019 (la línea es el promedio de los 12 meses). Solo afirma algo en el título si hay al menos 4.000 accidentes (con menos, la diferencia sería azar). El gráfico por día de la semana exige 1.500.
- **Líneas por clase**: accidentes de cada año divididos entre los meses de ese año (12; en 2021, 9), para que 2021 se compare bien. Se resalta la clase más frecuente y su valor va escrito en cada año.
- **Accidentes por año**: accidentes (`Radicado` distintos) de cada año elegido. Cambio = accidentes del año / accidentes del año anterior − 1. El título solo afirma «cayeron» o «subieron» si el cambio es de 10 % o más y cada año comparado tiene al menos 1.000 accidentes; si ningún año cambia tanto, dice entre qué valores se mantuvo. 2021 (enero a septiembre) no se compara con un año entero.
- Las comunas con menos de 300 víctimas en la selección no se comparan en la pestaña Dónde (Palmitas tiene 27 en todo el periodo).

## Cosas que conviene saber

- **Los gráficos son imágenes** (matplotlib), no gráficos interactivos: no muestran información al pasar el cursor. La interactividad está en los filtros y en los selectores. Se hizo así para controlar el diseño y que la letra no cambie de un computador a otro; los gráficos llevan su tipografía en `fuentes/` (TeX Gyre Heros Condensed, licencia GUST).
- **La fuente de la página (Overpass)** se descarga de Google Fonts. Sin internet se ve con la fuente del sistema; nada se rompe.
- **El 9 % de las víctimas no trae comuna** (en 2021 sube a 13 %). Cuentan en los totales de la ciudad y en las pestañas Cuándo, Quiénes y Cómo ocurren, pero no aparecen en Dónde.
- **2021 llega hasta septiembre.** Por eso aparece rayado y no se compara con un año completo; en el gráfico de clases por año se usa el promedio por mes para que 2021 sea comparable.
- **Son asociaciones, no causas.** Los conteos por comuna no consideran cuántas personas o vehículos circulan; La Candelaria es el centro de la ciudad.
- **Limpieza de la base** (en `preparar_datos.py`, sin inventar valores): se quitan ~812.000 filas vacías de la exportación; «Sin Inf» y «Sin inf» se unifican como «Sin dato»; 7 filas sin hora no entran a los gráficos por hora; no se eliminan filas repetidas (pueden ser dos personas con el mismo perfil en el mismo accidente).
- **Publicar el tablero.** Los datos son solo de MEData (datos abiertos de Medellín), sin lluvia del SIATA; `datos/victimas.csv.gz` pesa unos 1,6 MB y puede subirse al repositorio. Confirmen las condiciones de uso del portal si van a publicarlo.
