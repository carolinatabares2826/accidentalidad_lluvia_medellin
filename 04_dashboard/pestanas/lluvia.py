"""
Pestana 5: LLUVIA. ¿Cambia el riesgo de accidente cuando llueve?
  Fila 1: cuanto aumenta con lluvia (dos barras) y en que comunas (mapa).
  Fila 2: el aumento segun la franja del dia y segun el tipo de dia (laboral o no).
  Fila 3: el aumento segun la cantidad de lluvia y cuanto pesa la lluvia frente a la hora, la comuna y el tipo de dia.
Todo sale de la grilla comuna x hora (la misma tabla que usa el modelo); la gravedad y las clases de accidente no se dibujan aqui.
Los numeros vienen de datos/lluvia.json (lo genera preparar_lluvia.py) y el mapa de datos/comunas.json (lo genera preparar_mapa.py);
esta pestana no recalcula nada y no usa los filtros de la barra lateral.
Todo se compara contra horas secas IGUALES (misma comuna, hora del dia, tipo de dia y anio): la lluvia cae sobre todo de noche y una
comparacion directa con todas las horas secas engana.
Los colores y estilos viven en tema.py: ambar = se distingue un aumento de cero; gris = baja o no se distingue; gris = contexto.
El margen de error (95 %) no se dibuja: decide el color, igual que en la pestana Donde.
"""
import textwrap

import numpy as np
import streamlit as st
import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch
from matplotlib.path import Path

import datos as D
import tema as T

CAJA = dict(boxstyle="square,pad=0.12", fc="white", ec="none")      # fondo blanco para que una linea no cruce el texto
GRIS_MAPA = "#E3E8EB"          # comuna donde no se distingue un cambio
GRIS_POCOS = "#F1F3F5"         # comuna con pocos casos
MAPA_CON_CORREGIMIENTOS = False   # True dibuja tambien los 5 corregimientos de fondo (el mapa queda con bordes cortados)


# ---------------------------------------------------------------- formatos
def _mas(r):
    """Razon (1,16) -> '+16 %'; (0,95) -> '−5 %'."""
    v = int(round(100 * (r - 1)))
    return "0 %" if v == 0 else f"{'+' if v > 0 else '−'}{D.num(abs(v))} %"


def _franja(a, b, nbsp=False):
    """Franja de 4 horas (hora de inicio y de fin, incluidas): 4 y 7 -> '4 a. m. a 8 a. m.'."""
    return f"{D.hora12(a, nbsp)} a {D.hora12((b + 1) % 24, nbsp)}"


def _lista(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " y " + xs[-1]


def _estado(x):
    """'sube' = el margen de error queda entero por encima de cero; 'baja' = entero por debajo; 'igual' = incluye el cero."""
    return "sube" if x["lo"] > 1 else ("baja" if x["hi"] < 1 else "igual")


def _d():
    return D.cargar_lluvia()


# ---------------------------------------------------------------- titulos (la conclusion de cada grafico) y subtitulos
def titulo_global():
    g = _d()["global"]
    if g["lo"] > 1:
        return f"Con lluvia, un accidente es un {D.pct(g['razon'] - 1)} más probable"
    if g["hi"] < 1:
        return f"Con lluvia, un accidente es un {D.pct(1 - g['razon'])} menos probable"
    return "Con lluvia no se distingue un cambio en la probabilidad de un accidente"


SUB_GLOBAL = ("De cada 100 horas en una comuna, en cuántas hubo al menos un accidente. Cada hora con lluvia se compara con horas secas "
              "iguales: de la misma comuna, hora del día, tipo de día y año.")


def titulo_mapa():
    c = [x for x in _d()["comunas"] if x["cod"] <= 16 and not x["pocos_casos"]]
    sube = sorted((x for x in c if _estado(x) == "sube"), key=lambda x: -x["razon"])
    if not sube:
        return "Con lluvia no se distingue un aumento claro en ninguna comuna"
    if len(sube) == len(c):
        return f"Con lluvia los accidentes suben en las {len(c)} comunas, sobre todo en {_lista([x['comuna'] for x in sube[:3]])}"
    return f"Con lluvia los accidentes suben en {len(sube)} de las {len(c)} comunas, sobre todo en {_lista([x['comuna'] for x in sube[:3]])}"


SUB_MAPA = "Cuánto más probable es un accidente con lluvia que en horas secas iguales. En gris, donde no se distingue un cambio."


def titulo_franjas():
    f = _d()["franjas"]
    firmes = [x for x in f if _estado(x) == "sube"]
    if not firmes:
        return "En ninguna franja del día se distingue un aumento claro con la lluvia"
    top = max(firmes, key=lambda x: x["razon"])
    t = f"El aumento es mayor de {_franja(top['desde'], top['hasta'], True)} ({D.pct(top['razon'] - 1)} más)"
    sin = [x for x in f if _estado(x) != "sube"]
    if len(sin) == 1:
        s = sin[0]
        t += f" y de {_franja(s['desde'], s['hasta'], True)} no se nota"
    return t


SUB_FRANJAS = "Cuánto más probable es un accidente con lluvia que en horas secas iguales, por franja de 4 horas."


def titulo_intensidad():
    r = {x["clave"]: x for x in _d()["intensidad"]}
    ligera, fuerte = r["ligera"], r["fuerte"]
    if _estado(fuerte) == "sube" and fuerte["razon"] > ligera["razon"] and fuerte["lo"] > ligera["hi"]:
        return "Cuanta más lluvia cae, más suben los accidentes"
    if _estado(ligera) == "sube":
        if _estado(fuerte) == "sube":
            return f"Ya con lluvia ligera suben los accidentes ({_mas(ligera['razon'])}); con lluvia más fuerte no suben más ({_mas(fuerte['razon'])})"
        return f"Ya con lluvia ligera suben los accidentes ({_mas(ligera['razon'])}); con lluvia fuerte no se distingue un aumento"
    return "Con lluvia ligera no se distingue un aumento de los accidentes"


SUB_INTENSIDAD = ("Cuánto más probable es un accidente que en horas secas iguales, según los milímetros caídos en la hora. "
                  "La última barra es la hora siguiente a una hora con lluvia.")


def titulo_dia():
    lab, fin = _d()["tipo_dia"]
    a, b = _mas(lab["razon"]), _mas(fin["razon"])
    if _estado(lab) == "sube" and _estado(fin) == "sube":
        if lab["lo"] > fin["hi"]:
            return f"Con lluvia los accidentes suben más en días laborales ({a}) que en fines de semana y festivos ({b})"
        if fin["lo"] > lab["hi"]:
            return f"Con lluvia los accidentes suben más en fines de semana y festivos ({b}) que en días laborales ({a})"
        return f"Con lluvia los accidentes suben parecido en días laborales ({a}) y en fines de semana y festivos ({b})"
    if _estado(lab) == "sube":
        return f"Con lluvia los accidentes suben en días laborales ({a}); en fines de semana y festivos no se distingue un aumento"
    if _estado(fin) == "sube":
        return f"Con lluvia los accidentes suben en fines de semana y festivos ({b}); en días laborales no se distingue un aumento"
    return "Con lluvia no se distingue un aumento ni en días laborales ni en fines de semana y festivos"


SUB_DIA = "Cuánto más probable es un accidente con lluvia que en horas secas iguales, según el tipo de día."


def titulo_peso():
    p, r = _d()["peso"], _d()["global"]["razon"]
    h, c = p["hora"]["veces"], p["comuna"]["veces"]
    if min(h, c) - 1 > 3 * (r - 1):
        return (f"El riesgo de accidente cambia mucho más con la hora ({D.dec(h, 1)} veces) y la comuna ({D.dec(c, 1)} veces) "
                f"que con la lluvia ({D.dec(r, 2)} veces)")
    return "El riesgo de accidente cambia con la hora, la comuna, el tipo de día y la lluvia"


SUB_PESO = ("Cuántas veces más probable es que haya un accidente en una comuna y hora, entre el caso más y el menos riesgoso de cada factor. "
            "Para la lluvia, frente a horas secas iguales.")


# ---------------------------------------------------------------- graficos
def _limpio(ax):
    ax.set_facecolor("none")
    for lado in ("top", "right", "bottom", "left"):
        ax.spines[lado].set_visible(False)


def _barras_v(etiquetas, razones, estados, alto=3.9, ancho=6.6):
    """Barras verticales del % de aumento (razon - 1). Ambar = sube; gris = baja; sin barra = no se distingue un cambio."""
    r = np.asarray(razones, float)
    v = 100 * (r - 1)
    dib = np.array([e != "igual" for e in estados])
    fig, ax = plt.subplots(figsize=T.fs(ancho, alto))
    _limpio(ax)
    x = np.arange(len(v))
    for xi, vi, e in zip(x, v, estados):
        if e != "igual":
            ax.bar(xi, vi, width=0.62, color=T.AMBAR if e == "sube" else T.NEUTRO, zorder=3)
    arriba = max(float(v[dib].max()) if dib.any() else 0.0, 0.0)
    abajo = min(float(v[dib].min()) if dib.any() else 0.0, 0.0)
    rango = (arriba - abajo) or 1.0
    ax.set_ylim(abajo - rango * (0.18 if abajo < 0 else 0.0), arriba + rango * 0.16)
    ax.set_xlim(-0.55, len(v) - 0.45)
    for xi, vi, ri, e in zip(x, v, r, estados):
        if e == "sube":
            ax.text(xi, vi + rango * 0.025, _mas(ri), ha="center", va="bottom", fontsize=11, color=T.TINTA, fontweight="bold", bbox=CAJA, zorder=7)
        elif e == "baja":
            ax.text(xi, vi - rango * 0.025, _mas(ri), ha="center", va="top", fontsize=11, color=T.TINTA, bbox=CAJA, zorder=7)
        else:
            ax.text(xi, rango * 0.03, "sin cambio\nclaro", ha="center", va="bottom", fontsize=10, color=T.NEUTRO_OSC, linespacing=1.1, zorder=7)
    ax.axhline(0, color=T.NEUTRO_OSC, lw=1.2, zorder=4)
    ax.set_xticks(x); ax.set_xticklabels(etiquetas, fontsize=10.5, color=T.TINTA, linespacing=1.15)
    ax.set_yticks([]); ax.tick_params(axis="x", length=0, pad=6)
    fig.subplots_adjust(left=0.02, right=0.985, top=0.97, bottom=0.2)
    return T.png(fig)


def _barras_h(etiquetas, valores, textos, colores, negritas, sin_barra=None, alto=3.9, izq=0.37, ancho=0.58, grosor=0.6):
    """Barras horizontales con el valor al final. Admite valores negativos (cero marcado con una linea). Sin barra = «sin cambio claro»."""
    n = len(valores)
    v = np.asarray(valores, float)
    sin = np.zeros(n, bool) if sin_barra is None else np.asarray(sin_barra, bool)
    fig = plt.figure(figsize=T.fs(6.6, alto))
    ax = fig.add_axes([izq, 0.03, ancho, 0.94])
    _limpio(ax)
    y = np.arange(n)
    if (~sin).any():
        ax.barh(y[~sin], v[~sin], height=grosor, color=[c for c, s in zip(colores, sin) if not s], zorder=3)
    tope = max(float(v[~sin].max()) if (~sin).any() else 0.0, 0.0)
    piso = min(float(v[~sin].min()) if (~sin).any() else 0.0, 0.0)
    rango = (tope - piso) or 1.0
    ax.set_xlim(piso - (rango * 0.22 if piso < 0 else 0), tope + rango * 0.24)
    ax.set_ylim(n - 0.45, -0.55)
    for yi, vi, tx, negrita, s in zip(y, v, textos, negritas, sin):
        if s:
            ax.text(rango * 0.02, yi, "sin cambio claro", va="center", ha="left", fontsize=10, color=T.NEUTRO_OSC)
        elif vi >= 0:
            ax.text(vi + rango * 0.02, yi, tx, va="center", ha="left", fontsize=10.5, color=T.TINTA, fontweight="bold" if negrita else "normal", bbox=CAJA, zorder=7)
        else:
            ax.text(vi - rango * 0.02, yi, tx, va="center", ha="right", fontsize=10.5, color=T.TINTA, bbox=CAJA, zorder=7)
    ax.axvline(0, color=T.NEUTRO_OSC, lw=1.2, zorder=4)
    ax.set_yticks(y); ax.set_yticklabels(etiquetas, fontsize=10.5, color=T.TINTA, linespacing=1.15)
    ax.set_xticks([]); ax.tick_params(axis="y", length=0, pad=6)
    return T.png(fig)


def _colores(estados):
    return [T.AMBAR if e == "sube" else T.NEUTRO for e in estados]


@st.cache_data(show_spinner=False)
def grafico_global():
    """Dos barras: en horas secas iguales y con lluvia, de cada 100 horas en cuantas hubo accidente; la flecha marca la diferencia."""
    g = _d()["global"]
    seca, lluvia = 100 * g["tasa_esperada"], 100 * g["tasa"]
    fig, ax = plt.subplots(figsize=T.fs(6.6, 4.6))
    _limpio(ax)
    ax.bar([0, 1], [seca, lluvia], width=0.55, color=[T.NEUTRO, T.AMBAR], zorder=3)
    ax.set_xlim(-0.55, 2.1)
    ax.set_ylim(0, lluvia * 1.25)
    for xi, vi, negrita in ((0, seca, False), (1, lluvia, True)):
        ax.text(xi, vi + lluvia * 0.025, D.dec(vi, 1), ha="center", va="bottom", fontsize=14, color=T.TINTA, fontweight="bold" if negrita else "normal")
    ax.plot([0.275, 1.5], [seca, seca], color=T.NEUTRO_OSC, lw=1.1, ls=(0, (3, 3)), zorder=4)
    ax.plot([1.275, 1.5], [lluvia, lluvia], color=T.NEUTRO_OSC, lw=1.1, ls=(0, (3, 3)), zorder=4)
    ax.annotate("", xy=(1.42, lluvia), xytext=(1.42, seca), arrowprops=dict(arrowstyle="<->", color=T.AMBAR, lw=1.8, shrinkA=0, shrinkB=0), zorder=6)
    ax.text(1.5, (seca + lluvia) / 2, _mas(g["razon"]), ha="left", va="center", fontsize=18, fontweight="bold", color=T.AMBAR)
    ax.axhline(0, color=T.NEUTRO_OSC, lw=1.2, zorder=4)
    ax.set_xticks([0, 1]); ax.set_xticklabels(["Horas secas\niguales", "Horas con\nlluvia"], fontsize=11, color=T.TINTA, linespacing=1.15)
    ax.set_yticks([]); ax.tick_params(axis="x", length=0, pad=6)
    fig.subplots_adjust(left=0.02, right=0.985, top=0.97, bottom=0.17)
    return T.png(fig)


def _area(anillo):
    a = np.asarray(anillo, float)
    return 0.5 * abs(float(np.dot(a[:, 0], np.roll(a[:, 1], -1)) - np.dot(a[:, 1], np.roll(a[:, 0], -1))))


def _punto_interior(anillo):
    """Un punto bien adentro del poligono (para escribir su nombre): el de una cuadricula que queda mas lejos de los bordes."""
    a = np.asarray(anillo, float)
    x0, y0 = a.min(axis=0)
    x1, y1 = a.max(axis=0)
    gx, gy = np.meshgrid(np.linspace(x0, x1, 40), np.linspace(y0, y1, 40))
    pts = np.c_[gx.ravel(), gy.ravel()]
    dentro = Path(a).contains_points(pts)
    if not dentro.any():
        return a.mean(axis=0)
    pts = pts[dentro]
    d = np.sqrt(((pts[:, None, :] - a[None, :, :]) ** 2).sum(axis=2)).min(axis=1)
    return pts[d.argmax()]


def _parche(poligono, **kw):
    """Poligono con huecos: el primer anillo es el borde y los demas son huecos (vienen con el giro contrario)."""
    verts, codigos = [], []
    for anillo in poligono:
        a = np.asarray(anillo, float)
        verts.extend(a.tolist() + [a[0].tolist()])
        codigos.extend([Path.MOVETO] + [Path.LINETO] * (len(a) - 1) + [Path.CLOSEPOLY])
    return PathPatch(Path(verts, codigos), **kw)


def _distancia_a_bordes(puntos, anillo):
    """Distancia de cada punto al borde del poligono (al tramo de borde mas cercano, no solo al vertice mas cercano)."""
    a = np.asarray(anillo, float)
    ab = np.roll(a, -1, axis=0) - a
    largo2 = np.maximum((ab ** 2).sum(axis=1), 1e-18)
    ap = puntos[:, None, :] - a[None, :, :]
    t = np.clip((ap * ab[None, :, :]).sum(axis=2) / largo2[None, :], 0.0, 1.0)
    cerca = a[None, :, :] + t[:, :, None] * ab[None, :, :]
    return np.sqrt(((puntos[:, None, :] - cerca) ** 2).sum(axis=2)).min(axis=1)


def _colocar_etiqueta(fig, ax, anillo, variantes, coseno):
    """Busca donde escribir el nombre: la primera variante (de la mas grande a la mas pequena) cuyo texto cabe ENTERO dentro de la comuna,
    en el punto con mas holgura respecto a los bordes. Devuelve (longitud, latitud, variante)."""
    renderer = fig.canvas.get_renderer()
    esc = np.array([coseno, 1.0])              # a kilometros aproximados: un grado de longitud mide menos que uno de latitud
    A = np.asarray(anillo, float) * esc
    camino = Path(A)
    x0, y0 = A.min(axis=0)
    x1, y1 = A.max(axis=0)
    gx, gy = np.meshgrid(np.linspace(x0, x1, 70), np.linspace(y0, y1, 70))
    cand = np.c_[gx.ravel(), gy.ravel()]
    cand = cand[camino.contains_points(cand)]
    if len(cand) == 0:
        c = A.mean(axis=0)
        return c[0] / coseno, c[1], variantes[-1]
    holgura = _distancia_a_bordes(cand, A)
    cand = cand[np.argsort(-holgura)[:900]]    # los puntos mas alejados de los bordes, primero
    for v in variantes:
        t = ax.text(0, 0, v["texto"], ha="center", va="center", **v["estilo"])
        bb = t.get_window_extent(renderer)
        t.remove()
        (xa, ya), (xb, yb) = ax.transData.inverted().transform([(bb.x0, bb.y0), (bb.x1, bb.y1)])
        w, h = abs(xb - xa) * coseno * 1.12, abs(yb - ya) * 1.18
        rejilla = np.array([(dx, dy) for dx in np.linspace(-w / 2, w / 2, 9) for dy in np.linspace(-h / 2, h / 2, 5)])
        pts = (cand[:, None, :] + rejilla[None, :, :]).reshape(-1, 2)
        cabe = camino.contains_points(pts).reshape(len(cand), -1).all(axis=1)
        if cabe.any():
            c = cand[np.flatnonzero(cabe)[0]]
            return c[0] / coseno, c[1], v
    return cand[0][0] / coseno, cand[0][1], variantes[-1]


@st.cache_data(show_spinner=False)
def grafico_mapa():
    """Mapa de las 16 comunas: ambar mas oscuro = mas aumento con lluvia; gris = no se distingue un cambio. Devuelve None si falta el mapa."""
    mapa = D.cargar_mapa()
    if mapa is None:
        return None
    filas = {x["cod"]: x for x in _d()["comunas"]}
    urbanas = [p for cod, polis in mapa.items() if int(cod) <= 16 for p in polis]
    pts = np.vstack([np.asarray(anillo, float) for p in urbanas for anillo in p[:1]])
    x0, y0 = pts.min(axis=0)
    x1, y1 = pts.max(axis=0)
    mx, my = (x1 - x0) * 0.03, (y1 - y0) * 0.02
    coseno = np.cos(np.radians((y0 + y1) / 2))
    alto_fig = 4.9
    ancho_fig = alto_fig * ((x1 - x0 + 2 * mx) * coseno) / (y1 - y0 + 2 * my)
    fig, ax = plt.subplots(figsize=T.fs(ancho_fig, alto_fig))
    fig.subplots_adjust(left=0.0, right=1.0, top=1.0, bottom=0.0)
    ax.set_axis_off()
    ax.set_xlim(x0 - mx, x1 + mx)
    ax.set_ylim(y0 - my, y1 + my)
    ax.set_aspect(1 / coseno)
    ax.apply_aspect()
    etiquetas = []
    for cod_txt, polis in mapa.items():
        cod = int(cod_txt)
        f = filas.get(cod)
        if f is None or (cod > 16 and not MAPA_CON_CORREGIMIENTOS):
            continue
        e = _estado(f)
        if f["pocos_casos"]:
            color = GRIS_POCOS
        elif e == "sube":
            color = T.CALOR(0.28 + 0.51 * min(1.0, (f["razon"] - 1) / 0.40))      # el tono mas oscuro es el ambar de las barras: asi el texto oscuro se lee en todas
        else:
            color = GRIS_MAPA
        for p in polis:
            ax.add_patch(_parche(p, fc=color, ec="white", lw=1.0, zorder=2))
        if cod <= 16:
            mayor = max(polis, key=lambda p: _area(p[0]))
            etiquetas.append((f, e, color, mayor[0]))
    for f, e, color, anillo in etiquetas:
        nombre = "\n".join(textwrap.wrap(f["comuna"], 9, break_long_words=False))
        if e == "sube":
            variantes = [dict(texto=f"{nombre}\n{_mas(f['razon'])}",
                              estilo=dict(fontsize=fs, fontweight="bold", linespacing=1.05, color=T.TINTA, zorder=5))
                         for fs in (6.6, 6.0, 5.6, 5.2)]
        else:
            variantes = [dict(texto=nombre, estilo=dict(fontsize=fs, linespacing=1.05, color=T.NEUTRO_OSC, zorder=5))
                         for fs in (6.0, 5.6, 5.2)]
        px, py, v = _colocar_etiqueta(fig, ax, anillo, variantes, coseno)
        ax.text(px, py, v["texto"], ha="center", va="center", **v["estilo"])
    return T.png(fig)


@st.cache_data(show_spinner=False)
def grafico_franjas():
    f = _d()["franjas"]
    etq = [f"{D.hora12(x['desde'])}\na {D.hora12((x['hasta'] + 1) % 24)}" for x in f]
    return _barras_v(etq, [x["razon"] for x in f], [_estado(x) for x in f], alto=4.6)


ETIQUETAS_INTENSIDAD = {"ligera": "Lluvia ligera\n(menos de 2,5 mm)", "moderada": "Lluvia moderada\n(2,5 a 7,6 mm)", "fuerte": "Lluvia fuerte\n(más de 7,6 mm)",
                        "acaba": "Acaba de parar\n(llovió la hora anterior)"}


@st.cache_data(show_spinner=False)
def grafico_intensidad():
    f = [x for x in _d()["intensidad"] if x["clave"] in ETIQUETAS_INTENSIDAD]
    r = np.array([x["razon"] for x in f])
    est = [_estado(x) for x in f]
    return _barras_h([ETIQUETAS_INTENSIDAD[x["clave"]] for x in f], 100 * (r - 1), [_mas(v) for v in r], _colores(est),
                     [e == "sube" for e in est], sin_barra=[e == "igual" for e in est], alto=4.6)


@st.cache_data(show_spinner=False)
def grafico_dia():
    f = _d()["tipo_dia"]
    return _barras_v(["Días laborales", "Fines de semana\ny festivos"], [x["razon"] for x in f], [_estado(x) for x in f], alto=4.6)


@st.cache_data(show_spinner=False)
def grafico_peso():
    p, r = _d()["peso"], _d()["global"]
    etq = [f"Hora del día\n({D.hora12(p['hora']['mas'])} frente a {D.hora12(p['hora']['menos'])})",
           f"Comuna\n({p['comuna']['mas']} frente a {p['comuna']['menos']})",
           "Tipo de día\n(laboral frente a no laboral)",
           "Lluvia\n(frente a horas secas iguales)"]
    v = [p["hora"]["veces"], p["comuna"]["veces"], p["tipo_dia"]["veces"], r["razon"]]
    txt = [f"{D.dec(x, 1 if x >= 2 else 2)} veces" for x in v]
    return _barras_h(etq, v, txt, [T.NEUTRO, T.NEUTRO, T.NEUTRO, T.AMBAR], [False, False, False, True], alto=4.6, izq=0.47, ancho=0.43)


# ---------------------------------------------------------------- nota (como leer la pestana)
def nota():
    j = _d()
    g, c, comp = j["global"], j["cobertura"], j["comprobaciones"]["variantes"]
    rs = [v["razon"] for v in comp.values()]
    anios = j["anios"]
    sin_anio = [str(x["anio"]) for x in anios if _estado(x) != "sube"]
    n_anios = len(anios) - len(sin_anio)
    frase_anios = (f"El aumento se distingue en {n_anios} de los {len(anios)} años (2021 llega hasta septiembre)"
                   + (f"; en {_lista(sin_anio)} no se distingue." if sin_anio else "."))
    corr = [x for x in j["comunas"] if x["cod"] > 16]
    pocos = [x["comuna"] for x in corr if x["pocos_casos"]]
    sin_cambio = [x["comuna"] for x in corr if not x["pocos_casos"] and _estado(x) != "sube"]
    con_aumento = [x["comuna"] for x in corr if not x["pocos_casos"] and _estado(x) == "sube"]
    frase_mapa = "El mapa muestra solo las 16 comunas; los corregimientos no se dibujan."
    if pocos:
        frase_mapa += f" {_lista(pocos)} tienen menos de 1.000 accidentes en todo el periodo y no se comparan."
    if sin_cambio:
        frase_mapa += f" En {_lista(sin_cambio)} no se distingue un cambio."
    if con_aumento:
        frase_mapa += f" En {_lista(con_aumento)} se distingue un aumento."
    return T.fuente(
        "Cómo leer esta pestaña. Una hora con lluvia es una hora en que cayeron 0,1 mm o más en la estación del SIATA asignada a la comuna; "
        "una hora seca es una sin lluvia en esa hora ni en las 3 anteriores. La lluvia cae sobre todo de noche (el "
        f"{D.pct(g['pct_lluvia_8pm_a_4am'])} de las horas con lluvia está entre las 8 p. m. y las 4 a. m., frente al {D.pct(g['pct_todas_8pm_a_4am'])} de todas las horas), "
        "cuando hay menos accidentes. Por eso no se compara con todas las horas secas (así parecería que con lluvia hay menos accidentes: "
        f"{D.dec(100 * g['tasa'], 1)} de cada 100 horas, contra {D.dec(100 * g['tasa_seca_cruda'], 1)}), sino con horas secas de la misma comuna, "
        "hora del día, tipo de día (laboral, o fin de semana o festivo) y año. Si las horas se agrupan de otras formas, el aumento global queda entre "
        f"{D.pct(min(rs) - 1)} y {D.pct(max(rs) - 1)}. En ámbar, lo que se distingue de cero con un margen de error del 95 %, calculado remuestreando "
        "días completos (las horas de un mismo día se parecen); en gris, lo que baja o no se distingue. "
        f"{frase_anios} "
        f"{frase_mapa} "
        "Aquí se mide si hay un accidente, no qué tan graves son. En el último gráfico, la hora, la comuna y el tipo de día muestran la probabilidad de que haya un accidente en todas las horas con dato de lluvia (el caso más frente al menos riesgoso); la lluvia muestra el aumento ya descontando todo lo demás. "
        f"Solo entran los accidentes con comuna y con dato de lluvia ({D.num(c['accidentes_con_dato_de_lluvia'])} "
        f"de {D.num(c['accidentes_en_el_archivo'])}) y todo el periodo, sin los filtros de la barra lateral. "
        "Son asociaciones observadas, no causas: la lluvia también cambia cuánta gente sale y a qué velocidad se maneja, y eso no se mide aquí. "
        "La lluvia de una estación se toma como la de toda la comuna (en zonas rurales la estación puede estar a 5 u 8 km).")


# ---------------------------------------------------------------- pagina
def render():
    a, b = st.columns(2, gap="large")
    with a:
        st.markdown(T.grafico(titulo_global(), SUB_GLOBAL), unsafe_allow_html=True)
        st.image(grafico_global())
    with b:
        st.markdown(T.grafico(titulo_mapa(), SUB_MAPA), unsafe_allow_html=True)
        mapa = grafico_mapa()
        if mapa is None:
            st.info("Falta el mapa de las comunas (datos/comunas.json). Se genera con: python preparar_mapa.py")
        else:
            st.image(mapa)
    c, d = st.columns(2, gap="large")
    with c:
        st.markdown(T.grafico(titulo_franjas(), SUB_FRANJAS), unsafe_allow_html=True)
        st.image(grafico_franjas())
    with d:
        st.markdown(T.grafico(titulo_dia(), SUB_DIA), unsafe_allow_html=True)
        st.image(grafico_dia())
    e, f = st.columns(2, gap="large")
    with e:
        st.markdown(T.grafico(titulo_intensidad(), SUB_INTENSIDAD), unsafe_allow_html=True)
        st.image(grafico_intensidad())
    with f:
        st.markdown(T.grafico(titulo_peso(), SUB_PESO), unsafe_allow_html=True)
        st.image(grafico_peso())
    st.markdown(nota(), unsafe_allow_html=True)
