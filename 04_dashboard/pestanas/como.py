"""
Pestana 3: COMO ocurren los accidentes (clase de accidente: choque, atropello, caida de ocupante, volcamiento, otro).
  Fila 1: barras pareadas por clase (cuantas victimas | que tan graves) y mapa de calor clase x tipo de victima.
  Fila 2: lineas con el promedio de accidentes por mes de cada clase, anio por anio.
Responsable: Estudiante B (junto con Quienes; editen solo este archivo; los colores y estilos viven en tema.py).
"""
import numpy as np
import pandas as pd
import streamlit as st

import datos as D
import graficos as G
import tema as T

MIN_CASOS, MIN_MUERTOS_TITULO = D.MIN_CASOS, D.MIN_MUERTOS_TITULO
PLURAL = {"Choque": "Los choques", "Atropello": "Los atropellos", "Caída de ocupante": "Las caídas de ocupante",
          "Volcamiento": "Los volcamientos", "Otro": "Los de clase «otro»"}
EN = {"Choque": "choques", "Atropello": "atropellos", "Caída de ocupante": "caídas de ocupante", "Volcamiento": "volcamientos",
      "Otro": "accidentes de clase «otro»"}
MESES_DEL_ANIO = {a: 12 for a in range(2014, 2021)} | {2021: 9}      # 2021 llega hasta septiembre


# ---------------------------------------------------------------- calculos
@st.cache_data(show_spinner=False)
def por_clase(anios, comunas):
    vic, _ = D.cargar()
    v = D.filtrar(vic, anios, comunas)
    total = len(v)
    g = D.tabla_gravedad(v, "clase", D.CLASES)
    g = g[g["v"] > 0].sort_values("v", ascending=False)
    prom = 1000 * float(v["muerto"].sum()) / max(total, 1)
    return g, prom, total


@st.cache_data(show_spinner=False)
def clase_quien(anios, comunas):
    """De cada 100 victimas de una clase de accidente, cuantas son de cada tipo (filas con pocas victimas no se dibujan)."""
    vic, _ = D.cargar()
    v = D.filtrar(vic, anios, comunas)
    g = v["quien"].astype(str).map(D.GRUPO4)
    cuenta = pd.crosstab(v["clase"].astype(str), g).reindex(index=D.CLASES, columns=D.GRUPOS4, fill_value=0)
    n = cuenta.sum(axis=1)
    t = cuenta.div(n.where(n > 0, 1), axis=0) * 100
    t["n"] = n
    return t[t["n"] >= MIN_CASOS].sort_values("n", ascending=False)


@st.cache_data(show_spinner=False)
def por_anio(anios, comunas):
    """Promedio de accidentes por mes de cada clase, en cada anio elegido (asi 2021, que llega a septiembre, se compara bien)."""
    _, acc = D.cargar()
    a = D.filtrar(acc, anios, comunas)
    t = a.groupby(["anio", "clase"], observed=True).size().unstack(fill_value=0).reindex(columns=D.CLASES, fill_value=0)
    t = t.reindex(range(anios[0], anios[1] + 1), fill_value=0)
    return t.div(pd.Series({y: MESES_DEL_ANIO[y] for y in t.index}), axis=0)


def _clase_principal(anios, comunas):
    """La clase con mas accidentes por mes (promedio de los anios elegidos)."""
    return por_anio(anios, comunas).mean().idxmax()


# ---------------------------------------------------------------- titulos (la conclusion de cada grafico)
def _minus(texto):
    return texto[0].lower() + texto[1:]


def _frecuente_y_letal(anios, comunas):
    """(clase con mas victimas, clase que mas mata por victima). La segunda es None si ninguna tiene al menos 10 muertos."""
    g, _, _ = por_clase(anios, comunas)
    ok = g[g["mu"] >= MIN_MUERTOS_TITULO].dropna(subset=["tasa"])
    return g["v"].idxmax(), (ok["tasa"].idxmax() if not ok.empty else None)


def titulo_clase(anios, comunas):
    g, _, total = por_clase(anios, comunas)
    if total < MIN_CASOS:
        return "Víctimas por clase de accidente"
    frec, letal = _frecuente_y_letal(anios, comunas)
    mu = float(g["mu"].sum())
    if letal is None or mu == 0:
        return f"{PLURAL[frec]} son el {D.pct(g.loc[frec, 'v'] / total)} de las víctimas"
    if letal == frec:
        return f"{PLURAL[frec]} son el {D.pct(g.loc[frec, 'v'] / total)} de las víctimas y el {D.pct(g.loc[frec, 'mu'] / mu)} de los muertos"
    return f"Lo más frecuente son {_minus(PLURAL[frec])}; lo más mortal, {_minus(PLURAL[letal])}"


def subtitulo_clase(anios, comunas):
    g, _, total = por_clase(anios, comunas)
    frec, letal = _frecuente_y_letal(anios, comunas)
    mu = float(g["mu"].sum())
    if total < MIN_CASOS or letal is None or letal == frec or mu == 0:
        return "Izquierda: cuántas víctimas. Derecha: muertos por cada 1.000 víctimas; la línea es el promedio."
    return (f"{PLURAL[letal]} son el {D.pct(g.loc[letal, 'v'] / total)} de las víctimas y el {D.pct(g.loc[letal, 'mu'] / mu)} de los muertos. "
            "Derecha: muertos por cada 1.000 víctimas.")


def titulo_clase_quien(anios, comunas):
    t = clase_quien(anios, comunas)
    if len(t) < 2:
        return "Quiénes son las víctimas en cada clase de accidente"
    top = t["Peatón"].idxmax()
    if t.loc[top, "Peatón"] < 40:
        return "Quiénes son las víctimas en cada clase de accidente"
    return f"En {EN[top]}, el {D.pct(t.loc[top, 'Peatón'] / 100)} son peatones"


def titulo_anio(anios, comunas):
    if anios[1] - anios[0] < 2:
        return "Accidentes por mes de cada clase, año por año"
    t = por_anio(anios, comunas)
    k = _clase_principal(anios, comunas)
    return f"{PLURAL[k]} son la clase más frecuente: entre {D.num(t[k].min())} y {D.num(t[k].max())} accidentes por mes"


# ---------------------------------------------------------------- graficos
@st.cache_data(show_spinner=False)
def grafico_clase(anios, comunas):
    g, prom, total = por_clase(anios, comunas)
    frec, letal = _frecuente_y_letal(anios, comunas)
    return G.barras_pareadas(g, prom, {frec}, resaltar_der={letal} if letal else set())      # ambar: la que mas victimas; azul: la que mas mata


@st.cache_data(show_spinner=False)
def grafico_clase_quien(anios, comunas):
    t = clase_quien(anios, comunas)
    n = len(t)
    alto = 1.5 + 0.55 * n                                    # pocas filas: se hacen mas altas para que se lean bien
    h = T.ESCALA * alto
    top, bottom = 1 - 0.85 / h, 0.12 / h
    resaltar = ("celda", list(t.index).index(t["Peatón"].idxmax()), 1)
    return G.calor_filas(t[D.GRUPOS4].values.astype(float), list(t.index), ["En moto", "Peatón", "Pasajero o\nconductor", "Ciclista"],
                         alto, top, bottom, resaltar=resaltar, lateral=t["n"].values)


@st.cache_data(show_spinner=False)
def grafico_anio(anios, comunas):
    t = por_anio(anios, comunas)
    return G.lineas_directas(list(t.index), {k: list(t[k].values) for k in D.CLASES}, acento=_clase_principal(anios, comunas))


# ---------------------------------------------------------------- pagina
def render(anios, comunas):
    if por_clase(anios, comunas)[2] < MIN_CASOS:
        st.info("Con esta selección hay muy pocas víctimas para dibujar los gráficos. Elijan más años o más comunas.")
        return
    a, b = st.columns(2, gap="large")
    with a:
        st.markdown(T.grafico(titulo_clase(anios, comunas), subtitulo_clase(anios, comunas)), unsafe_allow_html=True)
        st.image(grafico_clase(anios, comunas))
    with b:
        st.markdown(T.grafico(titulo_clase_quien(anios, comunas),
                              "De cada 100 víctimas de una clase de accidente, cuántas son de cada tipo. Más oscuro = mayor porcentaje."), unsafe_allow_html=True)
        if len(clase_quien(anios, comunas)) < 2:
            st.info("Con esta selección hay muy pocas víctimas por clase para comparar. Elijan más años o más comunas.")
        else:
            st.image(grafico_clase_quien(anios, comunas))
    sub = "Promedio de accidentes por mes de cada clase, año por año" + (" (2021: enero a septiembre)." if anios[1] == 2021 else ".")
    st.markdown(T.grafico(titulo_anio(anios, comunas), sub), unsafe_allow_html=True)
    if anios[1] - anios[0] < 2:
        st.info("Para ver cómo cambia cada clase elijan al menos tres años.")
    else:
        st.image(grafico_anio(anios, comunas))
