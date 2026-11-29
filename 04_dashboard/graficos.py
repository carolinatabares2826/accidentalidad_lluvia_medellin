"""
Graficos que se repiten en varias pestanas (barras pareadas, barras simples, mapa de calor por filas, lineas con etiquetas directas).
Cada funcion devuelve bytes PNG. Los colores y estilos vienen de tema.py; aqui no se definen colores nuevos.
"""
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

import datos as D
import tema as T

CAJA = dict(boxstyle="square,pad=0.12", fc="white", ec="none")      # fondo blanco para que una linea no cruce el texto


def _limpio(ax):
    ax.set_facecolor("none")
    for lado in ("top", "right", "bottom", "left"):
        ax.spines[lado].set_visible(False)


# ---------------------------------------------------------------- dos paneles alineados (cuantas victimas | que tan graves)
def barras_pareadas(g, prom, resaltar, titulo_izq="Víctimas (% del total)", resaltar_der=None):
    """g: tabla con indice = categorias y columnas v (victimas), tasa (muertos por 1.000 victimas; NaN si hay pocos casos).
    `resaltar` = categorias en ambar a la izquierda (cuantas). A la derecha van en azul las que superan el promedio,
    o solo las de `resaltar_der` (conjunto de categorias) si se indica."""
    n = len(g)
    alto = 1.25 + 0.43 * n
    fig, (a1, a2) = plt.subplots(1, 2, figsize=T.fs(6.6, alto), sharey=True, gridspec_kw={"width_ratios": [1.2, 1], "wspace": 0.07})
    y = np.arange(n)
    total = float(g["v"].sum())
    h = 0.66                                            # barras con espacio de media barra entre ellas
    # --- izquierda: cuantas victimas
    cols = [T.AMBAR if i in resaltar else T.NEUTRO for i in g.index]
    a1.barh(y, g["v"], height=h, color=cols, zorder=3)
    vmax = max(float(g["v"].max()), 1.0)
    a1.set_xlim(0, vmax * 1.3)
    for yi, v in zip(y, g["v"]):
        s = v / total if total else 0
        a1.text(v + vmax * 0.025, yi, "menos de 1 %" if 0 < s < 0.005 else D.pct(s), va="center", ha="left", fontsize=10.5, color=T.TINTA)
    a1.set_title(titulo_izq, loc="left", fontsize=10.5, color=T.TINTA_2, pad=8)
    # --- derecha: que tan graves
    tasas = g["tasa"].values.astype(float)
    ok = ~np.isnan(tasas)
    tmax = max(float(np.nanmax(tasas)) if ok.any() else 1.0, prom, 1.0)
    a2.set_xlim(0, tmax * 1.3)
    if resaltar_der is None:
        cols2 = [T.AZUL if (o and t > prom) else T.NEUTRO for t, o in zip(np.nan_to_num(tasas), ok)]
    else:
        cols2 = [T.AZUL if (o and k in resaltar_der) else T.NEUTRO for k, o in zip(g.index, ok)]
    a2.barh(y[ok], tasas[ok], height=h, color=[c for c, o in zip(cols2, ok) if o], zorder=3)
    for yi, t, o in zip(y, tasas, ok):
        if o:
            a2.text(t + tmax * 0.025, yi, D.dec(t, 1), va="center", ha="left", fontsize=10.5, color=T.TINTA, bbox=CAJA, zorder=7)
        else:
            a2.text(tmax * 0.02, yi, "pocos casos", va="center", ha="left", fontsize=10, color=T.NEUTRO_OSC, style="italic", bbox=CAJA, zorder=7)
    a2.axvline(prom, color=T.TINTA_2, lw=1.1, ls=(0, (4, 3)), zorder=4)
    izq = prom > tmax * 0.45          # si la linea cae a la derecha, el rotulo va a su izquierda para no salirse del grafico
    a2.text(prom + tmax * (-0.03 if izq else 0.03), -0.72, f"Promedio {D.dec(prom, 1)}", va="bottom", ha="right" if izq else "left", fontsize=10, color=T.TINTA_2)
    a2.set_title("Muertos por 1.000 víctimas", loc="left", fontsize=10.5, color=T.TINTA_2, pad=8)
    for ax in (a1, a2):
        _limpio(ax)
        ax.spines["left"].set_visible(True); ax.spines["left"].set_color(T.NEUTRO)
        ax.set_xticks([]); ax.tick_params(axis="y", length=0, pad=6)
    a1.set_yticks(y); a1.set_yticklabels(list(g.index), fontsize=10.5, color=T.TINTA)
    a1.set_ylim(n - 0.45, -1.05)
    fig.subplots_adjust(left=0.3, right=0.985, top=1 - 0.45 / (T.ESCALA * alto), bottom=0.02)
    return T.png(fig)


# ---------------------------------------------------------------- barras verticales simples (dia de la semana, mes del anio)
def barras_v(etiquetas, valores, resaltar, fmt, alto=3.9, ancho=6.6):
    """Barras desde cero con el valor escrito sobre cada una. `resaltar` = posiciones en ambar; el resto, en gris."""
    vals = np.asarray(valores, float)
    fig, ax = plt.subplots(figsize=T.fs(ancho, alto))
    _limpio(ax)
    x = np.arange(len(vals))
    ax.bar(x, vals, width=0.66, color=[T.AMBAR if i in resaltar else T.NEUTRO for i in x], zorder=3)
    top = max(float(vals.max()), 1.0)
    ax.set_ylim(0, top * 1.14)
    for xi, v in zip(x, vals):
        ax.text(xi, v + top * 0.02, fmt(v), ha="center", va="bottom", fontsize=10.5 if len(vals) <= 7 else 10, color=T.TINTA,
                fontweight="bold" if xi in resaltar else "normal", bbox=CAJA, zorder=7)
    ax.axhline(0, color=T.NEUTRO_OSC, lw=1.2, zorder=4)
    ax.set_xticks(x); ax.set_xticklabels(etiquetas, fontsize=10.5, color=T.TINTA)
    ax.set_yticks([])
    ax.tick_params(axis="x", length=0, pad=6)
    fig.subplots_adjust(left=0.02, right=0.985, top=0.97, bottom=0.11)
    return T.png(fig)


# ---------------------------------------------------------------- barras horizontales simples (una por comuna, una por mes)
def barras_h(etiquetas, valores, resaltar, color, fmt, izq=0.35, ancho=0.5, referencia=None, rotulo_ref="Promedio"):
    """Una barra por fila con su valor escrito al final. `resaltar` = posiciones (filas) en el color de acento; el resto va en gris.
    referencia: valor de una linea vertical discontinua (por ejemplo el promedio), rotulada arriba."""
    n = len(valores)
    alto = max(1.6, 0.75 + 0.3 * n) + (0.2 if referencia is not None else 0)
    fig = plt.figure(figsize=T.fs(6.6, alto))
    h = T.ESCALA * alto
    arriba = (0.1 + (0.2 if referencia is not None else 0)) / h
    ax = fig.add_axes([izq, 0.12 / h, ancho, 1 - arriba - 0.12 / h])
    _limpio(ax)
    y = np.arange(n)
    vmax = max(float(max(valores)), 1.0)
    ax.barh(y, valores, height=0.66, color=[color if i in resaltar else T.NEUTRO for i in y], zorder=3)
    ax.set_xlim(0, vmax * 1.28); ax.set_ylim(n - 0.45, -0.55)
    for yi, v in zip(y, valores):
        ax.text(v + vmax * 0.02, yi, fmt(v), va="center", ha="left", fontsize=10.5, color=T.TINTA, fontweight="bold" if yi in resaltar else "normal", bbox=CAJA, zorder=7)
    if referencia is not None:
        ax.axvline(referencia, color=T.TINTA_2, lw=1.1, ls=(0, (4, 3)), zorder=4)
        ax.text(referencia, -0.75, f"{rotulo_ref} {fmt(referencia)}", ha="center", va="bottom", fontsize=10, color=T.TINTA_2, clip_on=False)
    ax.set_yticks(y); ax.set_yticklabels(list(etiquetas), fontsize=10.5, color=T.TINTA)
    ax.set_xticks([]); ax.tick_params(axis="y", length=0, pad=6)
    ax.spines["left"].set_visible(True); ax.spines["left"].set_color(T.NEUTRO)
    return T.png(fig)


# ---------------------------------------------------------------- mapa de calor por filas (comuna x tipo de victima, clase x tipo de victima)
def calor_filas(M, filas, columnas, alto, top, bottom, resaltar=None, lateral=None, rotulo_lateral="Víctimas", izq=0.35, ancho=0.49, vmax=100.0):
    """M: porcentajes (filas x columnas, 0 a 100), una sola escala de color para todas las celdas.
    resaltar: ('col', j) enmarca una columna; ('celda', i, j) enmarca una celda. lateral: cifras de apoyo a la derecha (una por fila)."""
    n, m = M.shape
    fig = plt.figure(figsize=T.fs(6.6, alto))
    ax = fig.add_axes([izq, bottom, ancho, top - bottom])
    ax.imshow(M, aspect="auto", cmap=T.CALOR, vmin=0, vmax=vmax, interpolation="nearest")
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_xticks(np.arange(-0.5, m, 1), minor=True); ax.set_yticks(np.arange(-0.5, n, 1), minor=True)
    ax.grid(which="minor", color=T.BLANCO, lw=1.6); ax.grid(which="major", visible=False)
    ax.tick_params(which="both", length=0)
    ax.set_yticks(range(n)); ax.set_yticklabels(list(filas), fontsize=10.5, color=T.TINTA)
    ax.xaxis.tick_top()
    ax.set_xticks(range(m)); ax.set_xticklabels(columnas, fontsize=10.5, color=T.TINTA, linespacing=1.1)
    ax.tick_params(axis="x", pad=5)
    for i in range(n):
        for j in range(m):
            ax.text(j, i, f"{M[i, j]:.0f}", ha="center", va="center", fontsize=10.5, color=T.color_texto_sobre(T.CALOR(M[i, j] / vmax)))
    if resaltar:
        if resaltar[0] == "col":
            ax.add_patch(Rectangle((resaltar[1] - 0.5, -0.5), 1, n, fill=False, ec=T.TINTA, lw=1.8, zorder=5, clip_on=False))
        else:
            ax.add_patch(Rectangle((resaltar[2] - 0.5, resaltar[1] - 0.5), 1, 1, fill=False, ec=T.TINTA, lw=2.0, zorder=5, clip_on=False))
    if lateral is not None:             # cuantas victimas hay en cada fila (para saber cuanto pesa cada porcentaje)
        fig.text(0.975, top + 0.012, rotulo_lateral, ha="right", va="bottom", fontsize=10.5, color=T.TINTA_2)
        for i, v in enumerate(lateral):
            yfig = bottom + (top - bottom) * (1 - (i + 0.5) / n)
            fig.text(0.975, yfig, D.num(v), ha="right", va="center", fontsize=10.5, color=T.TINTA_2)
    return T.png(fig)


# ---------------------------------------------------------------- lineas con el nombre escrito al final de cada una
def _separar(ys, hueco, lo, hi):
    """Separa etiquetas que quedarian encimadas: devuelve posiciones con al menos `hueco` entre una y otra."""
    orden = sorted(range(len(ys)), key=lambda i: ys[i])
    pos = [ys[i] for i in orden]
    for k in range(1, len(pos)):
        pos[k] = max(pos[k], pos[k - 1] + hueco)
    if pos and pos[-1] > hi:
        pos[-1] = hi
        for k in range(len(pos) - 2, -1, -1):
            pos[k] = min(pos[k], pos[k + 1] - hueco)
    out = [0.0] * len(ys)
    for k, i in enumerate(orden):
        out[i] = max(pos[k], lo)
    return out


def lineas_directas(x, series, acento, ancho=13.4, alto=3.9):
    """series: {nombre: valores}. Una linea de acento (ambar) con el valor escrito en cada punto, y el resto en gris;
    sin leyenda: el nombre de cada linea va al final (en las grises, con su ultimo valor)."""
    fig = plt.figure(figsize=T.fs(ancho, alto))
    ax = fig.add_axes([0.045, 0.13, 0.76, 0.84])
    T.limpiar(ax, "y")
    ymax = max(max(v) for v in series.values()) * 1.18
    ax.set_ylim(0, ymax)
    ax.set_xlim(x[0] - 0.25, x[-1] + 0.25)
    for nombre, v in series.items():
        es = nombre == acento
        ax.plot(x, v, color=T.AMBAR if es else T.NEUTRO_OSC, lw=3.0 if es else 1.9, alpha=1.0 if es else 0.85, solid_capstyle="round", zorder=5 if es else 3)
        ax.scatter(x, v, s=34 if es else 18, color=T.AMBAR if es else T.NEUTRO_OSC, edgecolor=T.BLANCO, linewidth=1.0, zorder=6 if es else 4)
        if es:                                                          # el valor de cada anio, sobre su punto
            for xi, vi in zip(x, v):
                ax.annotate(D.num(vi), (xi, vi), xytext=(0, 9), textcoords="offset points", ha="center", va="bottom", fontsize=10.5, fontweight="bold",
                            color=T.TINTA, bbox=CAJA, zorder=8)
    ys = [v[-1] for v in series.values()]
    pos = _separar(ys, ymax * 0.075, ymax * 0.02, ymax * 0.97)
    for (nombre, v), yy in zip(series.items(), pos):
        es = nombre == acento
        ax.annotate(nombre if es else f"{nombre}  {D.num(v[-1])}", xy=(x[-1], v[-1]), xytext=(x[-1] + 0.33, yy), textcoords="data", va="center", ha="left", fontsize=10.5,
                    color=T.TINTA, fontweight="bold" if es else "normal", annotation_clip=False,
                    arrowprops=dict(arrowstyle="-", color=T.NEUTRO, lw=0.8, shrinkA=1, shrinkB=3) if abs(yy - v[-1]) > ymax * 0.02 else None)
    ax.set_xticks(x); ax.set_xticklabels([str(int(a)) for a in x], fontsize=10.5, color=T.TINTA)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: D.num(v)))
    ax.yaxis.set_major_locator(plt.MaxNLocator(nbins=5, integer=True, steps=[1, 2, 5, 10]))
    return T.png(fig)
