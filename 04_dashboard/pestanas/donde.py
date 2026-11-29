"""
Pestana 4: DONDE cambia el perfil de las victimas y donde son mas graves los accidentes.
  Fila 1: mapa de calor comuna x tipo de victima, y barras con el porcentaje de accidentes de noche de cada comuna.
          Las dos graficas comparten el orden de las comunas (se elige arriba), asi que se leen fila por fila.
  Fila 2: barras simples con los accidentes y los muertos de cada comuna.
Responsable: Estudiante C (editen solo este archivo; los colores y estilos viven en tema.py).
"""
import numpy as np
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt

import datos as D
import graficos as G
import tema as T

MIN_FILA = 300          # comunas con menos victimas no se comparan (los porcentajes serian puro azar)
MIN_ACC_NOCHE = 1000    # en el grafico de accidentes de noche, una comuna con menos accidentes se rotula "pocos casos" (su porcentaje cambiaria mucho de un ano a otro)
NOCHE_DESDE, NOCHE_HASTA = 22, 5     # "de noche" = de las 10 p. m. (hora 22) hasta antes de las 6 a. m. (hora 5)
ORDENES = ["Más peatones", "Más víctimas", "Más de noche"]
ARRIBA_IN, ABAJO_IN = 0.85, 0.12     # margenes (en pulgadas) iguales en los dos graficos para que las filas queden alineadas


# ---------------------------------------------------------------- calculos
def _es_noche(df):
    return (df["hora"] >= NOCHE_DESDE) | (df["hora"] <= NOCHE_HASTA)


@st.cache_data(show_spinner=False)
def perfil(anios, comunas, orden):
    """Una fila por comuna: % de victimas de cada tipo, victimas (n), accidentes (acc) y % de accidentes de noche (con su intervalo de Wilson)."""
    vic, acc = D.cargar()
    v = D.filtrar(vic, anios, comunas)
    v = v[v["comuna"] != "Sin dato"]
    c = v["comuna"].astype(str)
    g = v["quien"].astype(str).map(D.GRUPO4)
    cuenta = pd.crosstab(c, g).reindex(columns=D.GRUPOS4, fill_value=0)
    n = cuenta.sum(axis=1)
    t = cuenta.div(n.where(n > 0, 1), axis=0) * 100
    t["n"] = n
    t = t[t["n"] >= MIN_FILA].copy()
    a = D.filtrar(acc, anios, comunas)
    a = a[a["comuna"] != "Sin dato"]
    c2 = a["comuna"].astype(str)
    g2 = pd.DataFrame({"acc": a.groupby(c2).size(), "noche_n": _es_noche(a).groupby(c2).sum()}).reindex(t.index).fillna(0)
    t["acc"], t["noche_n"] = g2["acc"], g2["noche_n"]
    t["noche"] = 100 * t["noche_n"] / t["acc"].where(t["acc"] > 0, 1)
    ic = [D.wilson(k, m) if m > 0 else (0.0, 1.0) for k, m in zip(t["noche_n"], t["acc"])]
    t["lo"] = [100 * x for x, _ in ic]
    t["hi"] = [100 * y for _, y in ic]
    t["clave_noche"] = t["noche"].where(t["acc"] >= MIN_ACC_NOCHE, -1)      # las de "pocos casos" van al final
    clave = {"Más peatones": "Peatón", "Más víctimas": "n", "Más de noche": "clave_noche"}[orden]
    return t.sort_values(clave, ascending=False)


@st.cache_data(show_spinner=False)
def noche_ciudad(anios):
    """% de accidentes de noche en toda la ciudad (la referencia; incluye los accidentes que no traen comuna)."""
    _, acc = D.cargar()
    a = D.filtrar(acc, anios, ())
    return 100 * float(_es_noche(a).mean()) if len(a) else 0.0


@st.cache_data(show_spinner=False)
def por_comuna(anios, comunas):
    """Accidentes y muertos de cada comuna (sin las victimas que no traen comuna)."""
    vic, acc = D.cargar()
    a = D.filtrar(acc, anios, comunas)
    a = a[a["comuna"] != "Sin dato"]
    v = D.filtrar(vic, anios, comunas)
    v = v[v["comuna"] != "Sin dato"]
    t = pd.DataFrame({"acc": a.groupby(a["comuna"].astype(str)).size(), "mu": v.groupby(v["comuna"].astype(str))["muerto"].sum()}).fillna(0)
    return t[t["acc"] > 0]


def _nombres(lista):
    lista = [D.corto(x) for x in lista]
    return lista[0] if len(lista) == 1 else ", ".join(lista[:-1]) + " y " + lista[-1]


# ---------------------------------------------------------------- titulos (la conclusion de cada grafico)
def titulo_perfil(anios, comunas, orden):
    t = perfil(anios, comunas, orden)
    if len(t) < 2:
        return "Quiénes son las víctimas en cada comuna"
    k = 2 if len(t) >= 6 else 1                       # con pocas comunas se nombra solo la primera
    moto = list(t["En moto"].nlargest(k).index)
    peat = list(t["Peatón"].nlargest(k).index)
    if set(moto) & set(peat):
        return f"{_nombres(peat)} {'tiene' if len(peat) == 1 else 'tienen'} más víctimas que son peatones"
    return (f"{_nombres(moto)} {'tiene' if k == 1 else 'tienen'} más víctimas en moto; "
            f"{_nombres(peat)}, más peatones")


def _resaltadas(t, prom):
    """Comunas en ambar: tienen accidentes suficientes, su margen de error queda entero sobre el promedio de la ciudad y son las de mayor porcentaje."""
    ok = t[(t["acc"] >= MIN_ACC_NOCHE) & (t["lo"] > prom)].sort_values("noche", ascending=False)
    return list(ok.index[: 3 if len(t) >= 6 else 1])


def titulo_noche(anios, comunas, orden):
    t = perfil(anios, comunas, orden)
    ok = t[t["acc"] >= MIN_ACC_NOCHE]
    if len(ok) < 2:
        return "Dónde ocurren más accidentes de noche"
    if len(ok) < 0.6 * len(t):                       # la mayoria quedaria sin comparar: no se afirma nada
        return f"Solo {len(ok)} de {len(t)} comunas tienen accidentes suficientes para comparar"
    top = _resaltadas(t, noche_ciudad(anios))
    if not top:
        return "Ninguna comuna supera con claridad el promedio de accidentes de noche de la ciudad"
    if len(top) == 1:
        return f"Hay más accidentes nocturnos en {D.corto(top[0])}: {D.dec(t.loc[top[0], 'noche'], 1)} % de los suyos"
    return f"Hay más accidentes nocturnos en {_nombres(top)}"


def _tres(t, col):
    return list(t[col].sort_values(ascending=False).index[:3])


def titulo_acc_comuna(anios, comunas):
    t = por_comuna(anios, comunas)
    if len(t) < 2:
        return "Accidentes por comuna"
    if len(t) < 6:
        top = t["acc"].idxmax()
        return f"{D.corto(top)} tiene el {D.pct(t.loc[top, 'acc'] / t['acc'].sum())} de los accidentes"
    tres = _tres(t, "acc")
    return f"{_nombres(tres)} suman el {D.pct(t.loc[tres, 'acc'].sum() / t['acc'].sum())} de los accidentes"


def titulo_mu_comuna(anios, comunas):
    t = por_comuna(anios, comunas)
    if len(t) < 2 or t["mu"].sum() < 20:
        return "Muertos por comuna"
    if len(t) < 6:
        top = t["mu"].idxmax()
        return f"{D.corto(top)} tiene el {D.pct(t.loc[top, 'mu'] / t['mu'].sum())} de los muertos"
    tres = _tres(t, "mu")
    parte = D.pct(t.loc[tres, "mu"].sum() / t["mu"].sum())
    if set(tres) == set(_tres(t, "acc")):
        return f"{_nombres(tres)} también suman el {parte} de los muertos"
    return f"{_nombres(tres)} suman el {parte} de los muertos"


# ---------------------------------------------------------------- graficos
def _geom(n):
    alto = max(2.4, 1.0 + 0.3 * n)                      # pulgadas antes de la escala
    h = T.ESCALA * alto
    return alto, 1 - ARRIBA_IN / h, ABAJO_IN / h


@st.cache_data(show_spinner=False)
def grafico_perfil(anios, comunas, orden):
    t = perfil(anios, comunas, orden)
    alto, top, bottom = _geom(len(t))
    return G.calor_filas(t[D.GRUPOS4].values.astype(float), list(t.index), ["En moto", "Peatón", "Pasajero o\nconductor", "Ciclista"],
                         alto, top, bottom, resaltar=("col", 1), lateral=t["n"].values)


@st.cache_data(show_spinner=False)
def grafico_noche(anios, comunas, orden):
    """Barras (desde cero) con el % de accidentes de noche de cada comuna, en el mismo orden de filas que el mapa de calor.
    Ambar = las de mayor porcentaje, con su margen de error (Wilson 95 %) entero sobre el promedio de la ciudad.
    Pocos accidentes = se rotula "pocos casos" en vez de dibujar una barra."""
    t = perfil(anios, comunas, orden)
    n = len(t)
    prom = noche_ciudad(anios)
    alto, top, bottom = _geom(n)
    fig = plt.figure(figsize=T.fs(6.6, alto))
    ax = fig.add_axes([0.35, bottom, 0.55, top - bottom])
    ok = t[t["acc"] >= MIN_ACC_NOCHE]
    xmax = max(float(ok["noche"].max()) if len(ok) else 0.0, prom) * 1.3
    ax.set_xlim(0, xmax); ax.set_ylim(n - 0.5, -0.5)
    y = np.arange(n)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_xticks([]); ax.set_yticks(y); ax.set_yticklabels(list(t.index), fontsize=10.5, color=T.TINTA)
    ax.tick_params(axis="y", length=0, pad=6)
    ax.set_facecolor("none")
    ax.axvline(0, color=T.NEUTRO_OSC, lw=1.0, zorder=2)
    ax.axvline(prom, color=T.TINTA_2, lw=1.2, ls=(0, (4, 3)), zorder=6)
    a_la_izq = prom > xmax * 0.5
    ax.text(prom + xmax * (-0.02 if a_la_izq else 0.02), -0.62, f"Promedio de la ciudad: {D.dec(prom, 1)} %", ha="right" if a_la_izq else "left",
            va="bottom", fontsize=10.5, color=T.TINTA_2, clip_on=False)
    resaltar = set(_resaltadas(t, prom))
    caja = dict(boxstyle="square,pad=0.12", fc="white", ec="none")
    for yi, (nombre, r) in zip(y, t.iterrows()):
        if r["acc"] < MIN_ACC_NOCHE:                                          # pocos accidentes: no se dibuja una barra que cambiaria mucho de un ano a otro
            ax.text(xmax * 0.02, yi, f"pocos casos ({D.num(r['acc'])} accidentes)", va="center", ha="left", fontsize=10, color=T.NEUTRO_OSC,
                    style="italic", bbox=caja, zorder=7)
            continue
        sig = nombre in resaltar
        ax.barh(yi, r["noche"], height=0.62, color=T.AMBAR if sig else T.NEUTRO, zorder=3)
        ax.text(r["noche"] + xmax * 0.02, yi, f"{D.dec(r['noche'], 1)} %", va="center", ha="left", fontsize=10.5, color=T.TINTA,
                fontweight="bold" if sig else "normal", bbox=caja, zorder=7)
    return T.png(fig)


@st.cache_data(show_spinner=False)
def grafico_acc_comuna(anios, comunas):
    t = por_comuna(anios, comunas).sort_values("acc", ascending=False)
    return G.barras_h(list(t.index), list(t["acc"].values), set(range(3 if len(t) >= 6 else 1)), T.AMBAR, D.num)


@st.cache_data(show_spinner=False)
def grafico_mu_comuna(anios, comunas):
    t = por_comuna(anios, comunas).sort_values("mu", ascending=False)
    return G.barras_h(list(t.index), list(t["mu"].values), set(range(3 if len(t) >= 6 else 1)), T.AZUL, D.num)


# ---------------------------------------------------------------- pagina
def render(anios, comunas):
    orden = st.radio("Ordenar los gráficos de arriba por", ORDENES, horizontal=True)
    t = perfil(anios, comunas, orden)
    if len(t) < 2:
        st.info("Esta pestaña compara comunas: elijan dos o más, o dejen la selección vacía para ver toda la ciudad. "
                "Las comunas con muy pocas víctimas no se comparan.")
        return
    a, b = st.columns(2, gap="large")
    with a:
        st.markdown(T.grafico(titulo_perfil(anios, comunas, orden), "De cada 100 víctimas de la comuna, cuántas son de cada tipo. Más oscuro = mayor porcentaje."),
                    unsafe_allow_html=True)
        st.image(grafico_perfil(anios, comunas, orden))
    with b:
        st.markdown(T.grafico(titulo_noche(anios, comunas, orden),
                              "De cada 100 accidentes de la comuna, cuántos ocurren entre las 10\u00a0p.\u00a0m. y las 6\u00a0a.\u00a0m. En ámbar, las de mayor porcentaje."),
                    unsafe_allow_html=True)
        st.image(grafico_noche(anios, comunas, orden))
    c, d = st.columns(2, gap="large")
    with c:
        st.markdown(T.grafico(titulo_acc_comuna(anios, comunas), "Accidentes de cada comuna en todo el periodo (conteos, no tasas)."), unsafe_allow_html=True)
        st.image(grafico_acc_comuna(anios, comunas))
    with d:
        st.markdown(T.grafico(titulo_mu_comuna(anios, comunas), "Muertos de cada comuna en todo el periodo (conteos, no tasas)."), unsafe_allow_html=True)
        st.image(grafico_mu_comuna(anios, comunas))
