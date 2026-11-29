"""
Pestana 2: QUIENES son las victimas.   Graficos: barras por tipo de victima y barras por edad.
Cada grafico tiene dos paneles alineados (en vez de un eje doble): a la izquierda CUANTAS victimas, a la derecha QUE TAN GRAVES.
Responsable: Estudiante B (editen solo este archivo; los colores y estilos viven en tema.py).
"""
import streamlit as st

import datos as D
import graficos as G
import tema as T

MIN_CASOS, MIN_MUERTOS_TITULO = D.MIN_CASOS, D.MIN_MUERTOS_TITULO
ARTICULO = {"Motociclista": "el motociclista", "Acompañante de moto": "el acompañante de moto", "Peatón": "el peatón",
            "Pasajero": "el pasajero", "Conductor": "el conductor", "Ciclista": "el ciclista"}


# ---------------------------------------------------------------- calculos
@st.cache_data(show_spinner=False)
def por_quien(anios, comunas, sexo):
    vic, _ = D.cargar()
    v = D.filtrar(vic, anios, comunas)
    if sexo != "Todas":
        v = v[v["sexo"] == sexo]
    total = len(v)
    orden = v["quien"].value_counts().index.tolist()
    g = D.tabla_gravedad(v, "quien", [o for o in orden if o in set(v["quien"].astype(str))])
    prom = 1000 * float(v["muerto"].sum()) / max(total, 1)
    return g, prom, total


@st.cache_data(show_spinner=False)
def por_edad(anios, comunas, sexo):
    vic, _ = D.cargar()
    v = D.filtrar(vic, anios, comunas)
    if sexo != "Todas":
        v = v[v["sexo"] == sexo]
    v = v[v["edad"] != "Sin dato"]
    total = len(v)
    g = D.tabla_gravedad(v, "edad", D.EDADES)
    prom = 1000 * float(v["muerto"].sum()) / max(total, 1)
    return g, prom, total


# ---------------------------------------------------------------- titulos (la conclusion de cada grafico)
def titulo_quien(anios, comunas, sexo):
    g, _, total = por_quien(anios, comunas, sexo)
    if total < MIN_CASOS:
        return "Víctimas por tipo de víctima"
    moto = float(g.loc[[i for i in g.index if i in D.MOTO], "v"].sum()) / total
    frase = f"{int(round(10 * moto))} de cada 10 víctimas van en moto" if 0.15 < moto < 0.95 else f"{D.pct(moto)} de las víctimas van en moto"
    ok = g[(g["mu"] >= MIN_MUERTOS_TITULO)].dropna(subset=["tasa"])
    if ok.empty:
        return frase
    top = ok["tasa"].idxmax()
    return f"{frase}, {'y' if top in D.MOTO else 'pero'} {ARTICULO[top]} es quien más muere"


def _edad(g):
    return g if g.endswith("más") else f"{g} años"


def titulo_edad(anios, comunas, sexo):
    g, _, total = por_edad(anios, comunas, sexo)
    if total < MIN_CASOS:
        return "Víctimas por grupo de edad"
    a = g["v"].idxmax()
    ok = g[(g["mu"] >= MIN_MUERTOS_TITULO)].dropna(subset=["tasa"])
    if ok.empty:
        return f"Se lesionan más los de {_edad(a)}"
    b = ok["tasa"].idxmax()
    if a == b:
        return f"Los de {_edad(a)} son los que más se lesionan y los que más mueren"
    return f"Se lesionan más los de {_edad(a)}; mueren más los de {_edad(b)}"


# ---------------------------------------------------------------- graficos (dos paneles alineados, ver graficos.py)
@st.cache_data(show_spinner=False)
def grafico_quien(anios, comunas, sexo):
    g, prom, _ = por_quien(anios, comunas, sexo)
    return G.barras_pareadas(g, prom, set(D.MOTO))


@st.cache_data(show_spinner=False)
def grafico_edad(anios, comunas, sexo):
    g, prom, _ = por_edad(anios, comunas, sexo)
    return G.barras_pareadas(g, prom, set(g["v"].nlargest(2).index))


# ---------------------------------------------------------------- pagina
def render(anios, comunas):
    sexo = st.radio("Sexo de la víctima", ["Todas", "Hombres", "Mujeres"], horizontal=True)
    sub = "Izquierda: cuántas víctimas. Derecha: muertos por cada 1.000 víctimas; azul = sobre el promedio."
    if por_quien(anios, comunas, sexo)[2] < MIN_CASOS:
        st.info("Con esta selección hay muy pocas víctimas para dibujar los gráficos. Elijan más años o más comunas.")
        return
    a, b = st.columns(2, gap="large")
    for col, titulo, graf in ((a, titulo_quien, grafico_quien), (b, titulo_edad, grafico_edad)):
        with col:
            g, _, total = (por_quien if graf is grafico_quien else por_edad)(anios, comunas, sexo)
            st.markdown(T.grafico(titulo(anios, comunas, sexo), sub), unsafe_allow_html=True)
            if total < MIN_CASOS:
                st.info("Con esta selección hay muy pocas víctimas para dibujar el gráfico. Elijan más años o más comunas.")
            else:
                st.image(graf(anios, comunas, sexo))
