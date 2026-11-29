"""
Pestana 1: CUANDO ocurren los accidentes.
  Fila 1: barras de accidentes por anio y un mapa de calor (dia x hora).   Fila 2: barras por dia de la semana y barras por mes del anio.
Responsable: Estudiante A (editen solo este archivo; los colores y estilos viven en tema.py).
Cada grafico es una funcion que devuelve bytes PNG; render() arma la pagina de la pestana.
"""
import numpy as np
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

import datos as D
import graficos as G
import tema as T

MIN_ACC = 100          # con menos accidentes en la seleccion no se dibuja nada (seria puro azar)
MIN_ACC_PATRON = 4000  # para decir "tal mes es distinto" hacen falta unos 300 accidentes por mes (menos que eso es azar)
MIN_ACC_DIA = 1500     # lo mismo para decir "tal dia es distinto"
MESES_LARGO = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS_CORTO = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
MIN_ACC_ANIO = 1000    # para decir "subieron / cayeron" hacen falta al menos 1.000 accidentes en cada anio comparado (con menos, un cambio de 10 % puede ser azar)
CAMBIO_TITULO = 0.10   # un cambio de 10 % o mas frente al anio anterior es la noticia; menos se considera estable
ULTIMO_ANIO_COMPLETO = 2020   # 2021 llega solo hasta septiembre: no se compara con un anio entero


# ---------------------------------------------------------------- calculos
@st.cache_data(show_spinner=False)
def por_anio(anios, comunas):
    """Accidentes de cada anio del periodo elegido (2021 llega solo hasta septiembre)."""
    _, acc = D.cargar()
    a = D.filtrar(acc, anios, comunas)
    return a.groupby("anio").size().reindex(range(anios[0], anios[1] + 1), fill_value=0)


@st.cache_data(show_spinner=False)
def calor(anios, comunas):
    """Accidentes por dia de la semana (filas) y hora (columnas)."""
    _, acc = D.cargar()
    a = D.filtrar(acc, anios, comunas)
    a = a[a["hora"] >= 0]
    return a.groupby(["dow", "hora"]).size().unstack("hora").reindex(index=range(7), columns=range(24)).fillna(0)


@st.cache_data(show_spinner=False)
def por_dia(anios, comunas):
    """Accidentes de cada dia de la semana (lunes = 0) en todo el periodo elegido."""
    _, acc = D.cargar()
    a = D.filtrar(acc, anios, comunas)
    return a.groupby("dow").size().reindex(range(7), fill_value=0)


@st.cache_data(show_spinner=False)
def por_mes(anios, comunas):
    """Promedio de accidentes de cada mes del anio (enero a diciembre) en los anios elegidos hasta 2019.
    Se dejan fuera 2020 y 2021: la pandemia cambia el patron y 2021 termina en septiembre."""
    hasta = min(anios[1], 2019)
    if hasta - anios[0] < 1:                       # con un solo anio un promedio por mes no dice nada
        return None, 0
    _, acc = D.cargar()
    a = D.filtrar(acc, (anios[0], hasta), comunas)
    m = a.groupby(["anio", a["mes_idx"] % 12]).size().groupby(level=1).mean().reindex(range(12), fill_value=0.0)
    return m, len(a)


def _picos(tabla):
    """Hora pico de la manana y de la tarde en dias laborales (lunes a viernes)."""
    lab = tabla.loc[0:4].sum()
    return int(lab.loc[5:9].idxmax()), int(lab.loc[15:19].idxmax()), float(lab.sum())


def _cambio_anual(y):
    """{anio: cambio frente al anio anterior (0,10 = 10 % mas)}. Solo entre anios completos: 2021 no se compara con un anio entero."""
    return {a: y[a] / y[a - 1] - 1 for a in y.index[1:] if a <= ULTIMO_ANIO_COMPLETO and y[a - 1] > 0}


def _mensaje(anios, comunas):
    """(titulo, anio destacado): el titulo y la barra en ambar salen de la misma regla."""
    y = por_anio(anios, comunas)
    completos = y[y.index <= ULTIMO_ANIO_COMPLETO]
    if len(completos) < 2 or completos.min() < MIN_ACC_ANIO:
        return "Accidentes por año", None
    c = _cambio_anual(y)
    if 2020 in c and c[2020] <= -CAMBIO_TITULO:
        return f"En 2020, con la cuarentena, los accidentes cayeron {D.pct(-c[2020])} frente a 2019", 2020
    a, v = max(c.items(), key=lambda kv: abs(kv[1]))
    if abs(v) >= CAMBIO_TITULO:
        return f"En {a} los accidentes {'subieron' if v > 0 else 'bajaron'} {D.pct(abs(v))} frente a {a - 1}", a
    total = completos.iloc[-1] / completos.iloc[0] - 1                    # ningun anio cambia 10 %, pero puede haber una subida o bajada gradual
    if abs(total) >= CAMBIO_TITULO:
        return f"Entre {completos.index[0]} y {completos.index[-1]} los accidentes {'subieron' if total > 0 else 'bajaron'} {D.pct(abs(total))}", None
    return (f"Entre {completos.index[0]} y {completos.index[-1]} los accidentes se mantuvieron entre "
            f"{D.num(completos.min())} y {D.num(completos.max())} por año"), None


# ---------------------------------------------------------------- titulos (la conclusion de cada grafico)
def titulo_anual(anios, comunas):
    return _mensaje(anios, comunas)[0]


def titulo_calor(anios, comunas):
    t = calor(anios, comunas)
    hm, ht, total = _picos(t)
    if total < 100:
        return "Accidentes por día de la semana y hora"
    return f"Entre semana los accidentes se concentran a las {D.hora12(hm, True)} y a las {D.hora12(ht, True)}"


def _dia_destacado(v):
    """Posicion del dia a destacar: el sabado o domingo cuando esta 10 % o mas por debajo del promedio de lunes a viernes (si no, None)."""
    v = np.asarray(v, float)
    if v.sum() < MIN_ACC_DIA:
        return None
    bajo = int(v.argmin())
    return bajo if bajo >= 5 and v[bajo] < 0.90 * v[:5].mean() else None


def titulo_dia(anios, comunas):
    v = por_dia(anios, comunas).values
    if v.sum() < MIN_ACC_DIA:
        return "Accidentes por día de la semana"
    bajo = _dia_destacado(v)
    if bajo is not None:
        return f"El {D.DIAS[bajo].lower()} es el día con menos accidentes: {D.pct(1 - v[bajo] / v[:5].mean())} menos que un día entre semana"
    if v.max() / v.min() < 1.15:
        return "Los accidentes se reparten parecido todos los días de la semana"
    return "Accidentes por día de la semana"


def titulo_mes(anios, comunas):
    m, total = por_mes(anios, comunas)
    if m is None or total < MIN_ACC_PATRON:
        return "Accidentes por mes del año"
    hi, lo = int(m.idxmax()), int(m.idxmin())
    dif = m[hi] / m[lo] - 1
    if dif < 0.10:
        return "Los accidentes se reparten parejo durante el año"
    return f"{MESES_LARGO[hi].capitalize()} tiene {D.pct(dif)} más accidentes que {MESES_LARGO[lo]}"


# ---------------------------------------------------------------- graficos
@st.cache_data(show_spinner=False)
def grafico_anual(anios, comunas):
    """Barras desde cero: accidentes de cada anio, con el valor encima y, debajo del anio, el cambio frente al anio anterior.
    El anio de la noticia va en ambar; 2021 (incompleto) va rayado."""
    y = por_anio(anios, comunas)
    destacado = _mensaje(anios, comunas)[1]
    cambio = _cambio_anual(y)
    n = len(y)
    x = np.arange(n)
    vals = y.values.astype(float)
    top = max(float(vals.max()), 1.0)
    fig, ax = plt.subplots(figsize=T.fs(6.6, 4.3))
    ax.set_facecolor("none")
    for sp in ax.spines.values():
        sp.set_visible(False)
    v20 = float(y.get(2020, 0))
    ax.set_xlim(-0.6, n - 0.4); ax.set_ylim(0, max(top * 1.2, 1.5 * v20)); ax.set_yticks([])        # holgura arriba para el valor y la nota de 2020
    for xi, anio, v in zip(x, y.index, vals):
        color = T.AMBAR if anio == destacado else T.NEUTRO
        if anio > ULTIMO_ANIO_COMPLETO:                                   # anio incompleto: barra rayada
            ax.bar(xi, v, width=0.62, facecolor="white", edgecolor=color, hatch="////", linewidth=1.2, zorder=3)
        else:
            ax.bar(xi, v, width=0.62, color=color, zorder=3)
        ax.text(xi, v + top * 0.02, D.num(v), ha="center", va="bottom", fontsize=10.5 if n <= 8 else 10, color=T.TINTA,
                fontweight="bold" if anio == destacado else "normal", bbox=G.CAJA, zorder=7)
    ax.axhline(0, color=T.NEUTRO_OSC, lw=1.2, zorder=4)
    ax.set_xticks(x)
    ax.set_xticklabels([str(a) if a <= ULTIMO_ANIO_COMPLETO else f"{a}\n(ene–sep)" for a in y.index], fontsize=10.5, fontweight="bold", color=T.TINTA)
    ax.tick_params(axis="x", length=0, pad=6)
    for xi, anio in zip(x, y.index):                                      # fila con el cambio frente al anio anterior
        if anio in cambio:
            r = round(100 * cambio[anio])
            ax.annotate(f"{'+' if r > 0 else '−' if r < 0 else ''}{abs(r)} %", xy=(xi, 0), xycoords=("data", "axes fraction"), xytext=(0, -38),
                        textcoords="offset points", ha="center", va="top", fontsize=10.5, color=T.TINTA if anio == destacado else T.TINTA_2,
                        fontweight="bold" if anio == destacado else "normal", annotation_clip=False)
    ax.annotate("Cambio frente\nal año anterior", xy=(0, 0), xycoords="axes fraction", xytext=(-8, -38), textcoords="offset points",
                ha="right", va="top", fontsize=9.5, color=T.NEUTRO_OSC, linespacing=1.15, annotation_clip=False)
    fig.subplots_adjust(left=0.17, right=0.985, top=0.92, bottom=(38 + 26 + 6) / (T.fs(6.6, 4.3)[1] * 72))     # deja sitio a la fila del cambio (38 pt debajo del eje + el rotulo de dos lineas)
    if 2020 in y.index:                                                   # nota discreta sobre la barra de 2020, por encima de los valores de las barras vecinas
        i20 = list(y.index).index(2020)
        pt_por_accidente = ax.get_window_extent().height * 72 / fig.dpi / ax.get_ylim()[1]
        sobresale = max([vals[j] - v20 for j in (i20 - 1, i20 + 1) if 0 <= j < n] + [0.0]) * pt_por_accidente     # cuanto sube la vecina mas alta sobre 2020
        ax.annotate("Cuarentena", xy=(i20, v20), xytext=(0, max(30.0, sobresale + 23)), textcoords="offset points", ha="center", va="bottom",
                    fontsize=9, color=T.NEUTRO_OSC, annotation_clip=False, zorder=7,
                    arrowprops=dict(arrowstyle="-", color=T.NEUTRO, lw=0.9, shrinkA=2, shrinkB=18))
    return T.png(fig)


@st.cache_data(show_spinner=False)
def grafico_calor(anios, comunas):
    t = calor(anios, comunas)
    M = t.values.astype(float)
    fig = plt.figure(figsize=T.fs(6.6, 4.6))
    ax = fig.add_axes([0.2, 0.27, 0.78, 0.64])
    ax.imshow(M, aspect="auto", cmap=T.CALOR, vmin=0, vmax=max(M.max(), 1), interpolation="nearest")
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_xticks(np.arange(-0.5, 24, 1), minor=True); ax.set_yticks(np.arange(-0.5, 7, 1), minor=True)
    ax.grid(which="minor", color=T.BLANCO, lw=1.4); ax.grid(which="major", visible=False)
    ax.tick_params(which="both", length=0)
    ax.set_yticks(range(7)); ax.set_yticklabels(D.DIAS)
    ax.set_xticks(range(0, 24, 3)); ax.set_xticklabels([D.hora12(h) for h in range(0, 24, 3)])
    ax.tick_params(axis="x", pad=6)

    # los dos picos de los dias laborales, senalados directamente
    hm, ht, total = _picos(t)
    ymin_lim = -1.5
    if total >= 100:
        for h in (hm, ht):
            ax.add_patch(Rectangle((h - 0.5, -0.5), 1, 5, fill=False, ec=T.TINTA, lw=1.8, zorder=5))
            ax.text(h, -0.78, D.hora12(h), ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=T.TINTA)
    ax.set_ylim(6.5, ymin_lim)

    # leyenda del color (una barra con sus dos extremos nombrados)
    cax = fig.add_axes([0.2, 0.085, 0.3, 0.035])
    cax.imshow(np.linspace(0, 1, 256)[None, :], aspect="auto", cmap=T.CALOR)
    cax.set_xticks([]); cax.set_yticks([])
    for sp in cax.spines.values():
        sp.set_visible(False)
    fig.text(0.2, 0.03, "Menos accidentes", fontsize=10, color=T.TINTA_2, ha="left", va="center")
    fig.text(0.5, 0.03, "Más", fontsize=10, color=T.TINTA_2, ha="right", va="center")
    return T.png(fig)


@st.cache_data(show_spinner=False)
def grafico_dia(anios, comunas):
    v = por_dia(anios, comunas).values
    bajo = _dia_destacado(v)
    return G.barras_v(DIAS_CORTO, v, {bajo} if bajo is not None else set(), D.num)


@st.cache_data(show_spinner=False)
def grafico_mes(anios, comunas):
    m, total = por_mes(anios, comunas)
    pon = {int(m.idxmax()), int(m.idxmin())} if total >= MIN_ACC_PATRON else set()
    return G.barras_h([x.capitalize() for x in MESES_LARGO], m.values, pon, T.AMBAR, D.num, izq=0.2, ancho=0.62, referencia=float(m.mean()))


# ---------------------------------------------------------------- pagina
def render(anios, comunas):
    if por_anio(anios, comunas).sum() < MIN_ACC:
        st.info("Con esta selección hay muy pocos accidentes para ver un patrón. Elijan más años o más comunas.")
        return
    a, b = st.columns(2, gap="large")
    sub = ("Accidentes por año" + (" en las comunas elegidas" if comunas else "") + ", con el cambio frente al año anterior debajo de cada año."
           + (" 2021 llega hasta septiembre." if anios[1] == 2021 else ""))
    with a:
        st.markdown(T.grafico(titulo_anual(anios, comunas), sub), unsafe_allow_html=True)
        if anios[1] - anios[0] < 1:
            st.info("Para ver cómo cambian los accidentes de un año a otro elijan al menos dos años.")
        else:
            st.image(grafico_anual(anios, comunas))
    with b:
        st.markdown(T.grafico(titulo_calor(anios, comunas), "Accidentes por día de la semana y hora. Más oscuro = más accidentes."),
                    unsafe_allow_html=True)
        st.image(grafico_calor(anios, comunas))
    c, d = st.columns(2, gap="large")
    with c:
        st.markdown(T.grafico(titulo_dia(anios, comunas), "Accidentes en cada día de la semana, sumando todo el periodo."), unsafe_allow_html=True)
        st.image(grafico_dia(anios, comunas))
    with d:
        st.markdown(T.grafico(titulo_mes(anios, comunas), f"Accidentes en promedio en cada mes del año, de {anios[0]} a {min(anios[1], 2019)} (sin 2020 ni 2021, por la pandemia). La línea es el promedio."),
                    unsafe_allow_html=True)
        if por_mes(anios, comunas)[0] is None:
            st.info("Este gráfico usa los años de 2014 a 2019. Elijan un rango con al menos dos de esos años.")
        else:
            st.image(grafico_mes(anios, comunas))
