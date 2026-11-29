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
Para regenerarlos desde la base original: `python preparar_datos.py --entrada RUTA/Mede_Victimas_inci.csv`.
Python 3.9 o superior.

## Qué hay en cada pestaña

| Pestaña | Archivo | Pregunta | Gráficos (fila 1 = los principales; fila 2 = de apoyo) |
|---|---|---|---|
| Cuándo | `pestanas/cuando.py` | ¿Cuándo ocurren? | Barras de accidentes por año y mapa de calor día × hora. Apoyo: barras por día de la semana y por mes del año |
| Quiénes | `pestanas/quienes.py` | ¿A quiénes lesionan? | Barras por tipo de víctima y barras por edad, cada una con su gravedad al lado |
| Cómo ocurren | `pestanas/como.py` | ¿Qué clase de accidente es? | Barras por clase (cuántas víctimas y qué tan graves) y mapa de calor clase × tipo de víctima. Apoyo: líneas de cada clase, año por año |
| Dónde | `pestanas/donde.py` | ¿Dónde cambia el perfil y dónde se accidenta más de noche? | Mapa de calor comuna × tipo de víctima y barras con el porcentaje de accidentes de noche por comuna. Apoyo: barras de accidentes y de muertos por comuna |

Cada archivo de pestaña tiene una función por gráfico (devuelve la imagen), una función por título (la conclusión) y `render()`, que arma la pestaña.
Lo compartido está en `app.py` (página, filtros, cifras de arriba), `tema.py` (colores y estilos), `graficos.py` (los gráficos que se repiten: barras pareadas, barras simples, mapa de calor por filas, líneas con nombre al final) y `datos.py` (carga y cálculos comunes).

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
- **Clase de accidente** (`Clase_incidente`): choque, atropello, caída de ocupante, volcamiento y otro. La base no detalla qué hay en «otro»; los 24 incendios se suman ahí.
- **Gráfico por mes del año**: promedio de accidentes de cada mes en los años elegidos hasta 2019 (2020 se deja fuera porque la pandemia cambia el patrón, y 2021 porque está incompleto; la línea es el promedio de los 12 meses). Solo afirma algo en el título si hay al menos 4.000 accidentes (con menos, la diferencia sería azar). El gráfico por día de la semana exige 1.500.
- **Líneas por clase**: accidentes de cada año divididos entre los meses de ese año (12; en 2021, 9), para que 2021 se compare bien. Se resalta la clase más frecuente y su valor va escrito en cada año.
- **Accidentes por año**: accidentes (`Radicado` distintos) de cada año elegido. Cambio = accidentes del año / accidentes del año anterior − 1. El título solo afirma «cayeron» o «subieron» si el cambio es de 10 % o más y cada año comparado tiene al menos 1.000 accidentes; si ningún año cambia tanto, dice entre qué valores se mantuvo. 2021 (enero a septiembre) no se compara con un año entero.
- Las comunas con menos de 300 víctimas en la selección no se comparan en la pestaña Dónde (Palmitas tiene 27 en todo el periodo).

## El Simulador: qué muestra y sus límites

- **Qué hace.** Se elige una comuna, un día, una hora y la lluvia, y el tablero le pregunta a la API en AWS (Lambda y API Gateway) la probabilidad estimada de que haya al menos un accidente con víctimas en esa comuna y hora. El modelo no corre en el tablero. No usa los filtros de la barra lateral; tiene sus propios selectores.
- **Escenarios de lluvia (ilustrativos).** *Sin lluvia* (0 mm y 24 horas secas antes), *lluvia ligera* (0,5 mm en esa hora y 3 mm en las últimas 24 h) y *lluvia fuerte* (8 mm en esa hora y 30 mm en las últimas 24 h). También se puede escribir una lluvia personalizada.
- **Cómo se lee.** Arriba van la probabilidad del escenario elegido, si se activa la alerta (desde 20,3 %) y la probabilidad sin lluvia en la misma comuna, día y hora. En el gráfico, las barras comparan los escenarios (en ámbar el elegido) y la línea punteada es el umbral de alerta. La pestaña arranca en La Candelaria, 13 de septiembre de 2019, 18 h, con lluvia fuerte.
- **Qué modelo es.** Gradient boosting entrenado con 2014 a 2018 y probado con 2019, que no vio al entrenar: PR-AUC 0,32, cuando un modelo al azar daría 0,13.
- **Qué comunas cubre.** 18 unidades: las 16 comunas y los corregimientos de San Cristóbal y San Antonio de Prado. Palmitas, Altavista y Santa Elena quedaron fuera porque casi no tienen horas con accidentes.
- **Límites.** Usa la lluvia observada, no un pronóstico; para decidir con anticipación haría falta un pronóstico, y el beneficio sería menor o igual. Los escenarios son ilustrativos. Es una asociación observada en los datos, no una causa. La lluvia aporta poco al modelo en conjunto: en 2019 mejora el PR-AUC unas milésimas (+0,0051 con gradient boosting) y en 2020 y 2021 no aporta, así que el cambio que muestra el Simulador al llover puede ser pequeño.

## Cosas que conviene saber

- **Los gráficos son imágenes** (matplotlib), no gráficos interactivos: no muestran información al pasar el cursor. La interactividad está en los filtros y en los selectores. Se hizo así para controlar el diseño y que la letra no cambie de un computador a otro; los gráficos llevan su tipografía en `fuentes/` (TeX Gyre Heros Condensed, licencia GUST).
- **La fuente de la página (Overpass)** se descarga de Google Fonts. Sin internet se ve con la fuente del sistema; nada se rompe.
- **El 9 % de las víctimas no trae comuna** (en 2021 sube a 13 %). Cuentan en los totales de la ciudad y en las pestañas Cuándo, Quiénes y Cómo ocurren, pero no aparecen en Dónde.
- **2021 llega hasta septiembre.** Así llega la base. Por eso aparece rayado y no se compara con un año completo; en el gráfico de clases por año se usa el promedio por mes para que 2021 sea comparable.
- **Son asociaciones, no causas.** Los conteos por comuna no consideran cuántas personas o vehículos circulan (la base no trae la población por comuna, así que no hay tasas por habitante); La Candelaria es el centro de la ciudad. Los datos tampoco explican por qué hay más accidentes de noche en ciertas comunas: en la ciudad, 23 % de los accidentes del domingo y 17 % de los del sábado ocurren de noche, contra 10 % u 11 % de martes a jueves, pero no se evaluó por comuna.
- **Comunas con pocos casos.** Santa Elena (491 accidentes en todo el periodo) y Altavista (536) no llevan barra en el gráfico de noche y dicen «pocos casos»: con menos de 1.000 accidentes, el porcentaje cambia mucho de un año a otro.
- **2019 tuvo más accidentes que 2018.** 25.283 contra 23.199 (9 % más); la subida se concentra en el segundo semestre, sobre todo en volcamientos y en la clase «otro».
- **Limpieza de la base** (en `preparar_datos.py`, sin inventar valores): se quitan ~812.000 filas vacías de la exportación; «Sin Inf» y «Sin inf» se unifican como «Sin dato»; 7 filas sin hora no entran a los gráficos por hora; no se eliminan filas repetidas (pueden ser dos personas con el mismo perfil en el mismo accidente).
- **Publicar el tablero.** Los datos son solo de MEData (datos abiertos de Medellín), sin lluvia del SIATA; `datos/victimas.csv.gz` pesa unos 1,6 MB y puede subirse al repositorio. Antes de publicarlo conviene confirmar las condiciones de uso del portal.
