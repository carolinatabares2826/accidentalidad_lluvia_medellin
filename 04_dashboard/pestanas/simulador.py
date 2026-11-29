"""
Pestana 6: SIMULADOR. Le pregunta al modelo con lluvia (publicado en AWS: Lambda + API Gateway) cuanto cambia la probabilidad
de un accidente con victimas segun la comuna, el dia, la hora y la lluvia. El tablero llama a la API; el modelo no corre aqui.

La direccion y la clave de la API estan en .streamlit/secrets.toml (ver api_modelo.py y el README de esta carpeta).
Esta pestana NO usa los filtros de la barra lateral (anios y comunas): tiene sus propios selectores.
Colores y estilos viven en tema.py; la conexion con la API, en api_modelo.py.
"""
import datetime as dt

import matplotlib.pyplot as plt
import streamlit as st

import api_modelo as A
import datos as D
import tema as T

NOMBRE_LLUVIA = {"Lluvia ligera": "lluvia ligera", "Lluvia fuerte": "lluvia fuerte", "Personalizada": "la lluvia elegida"}


# ---------------------------------------------------------------- llamadas a la API (con memoria para no repetirlas en cada clic)
@st.cache_data(ttl=600, show_spinner=False)
def _consultar(comuna_cod, fecha, hora, festivo, personalizado):
    return A.comparar_escenarios(comuna_cod, fecha, hora, festivo, dict(personalizado) if personalizado else None)


@st.cache_data(ttl=600, show_spinner=False)
def _salud():
    return A.salud()


# ---------------------------------------------------------------- titulo (la conclusion) y grafico
def titulo(comuna, etiqueta, p_sin, p_sel):
    sin, sel = D.dec(100 * p_sin, 1), D.dec(100 * p_sel, 1)
    if etiqueta == "Sin lluvia":
        return f"Sin lluvia, el modelo estima {sel} % de probabilidad de un accidente con víctimas en {D.corto(comuna)}"
    d = 100 * (p_sel - p_sin)
    lluvia = NOMBRE_LLUVIA.get(etiqueta, etiqueta.lower())
    if abs(d) < 1.0:
        return f"Con {lluvia} casi no cambia la probabilidad: {sin} % sin lluvia y {sel} % con ella"
    return f"Con {lluvia} la probabilidad estimada {'sube' if d > 0 else 'baja'} de {sin} % a {sel} %"


def grafico_escenarios(etiquetas, probs, elegido, umbral):
    """Barras desde cero con el valor escrito en cada una; en ambar el escenario elegido; linea punteada = umbral de alerta."""
    fig, ax = plt.subplots(figsize=T.fs(7.2, 4.0))
    x = list(range(len(etiquetas)))
    vals = [100 * p for p in probs]
    barras = ax.bar(x, vals, color=[T.AMBAR if e == elegido else T.NEUTRO for e in etiquetas], width=0.6)
    T.limpiar(ax, rejilla=None)
    ax.set_xticks(x)
    ax.set_xticklabels(etiquetas)
    ax.set_yticks([])
    techo = max(max(vals), 100 * umbral) * 1.3
    ax.set_ylim(0, techo)
    for b, v in zip(barras, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + techo * 0.02, f"{D.dec(v, 1)} %", ha="center", va="bottom",
                fontsize=12, fontweight="bold", color=T.TINTA)
    ax.axhline(100 * umbral, color=T.NEUTRO_OSC, lw=1.1, ls=(0, (4, 3)), zorder=0)
    ax.text(len(etiquetas) - 0.5, 100 * umbral + techo * 0.015, f"umbral de alerta: {D.dec(100 * umbral, 1)} %", ha="right",
            va="bottom", fontsize=10, color=T.TINTA_2)
    return T.png(fig)


# ---------------------------------------------------------------- pagina
def render():
    st.markdown(T.grafico("¿Cuánto cambia el riesgo cuando llueve?",
                          "Elija una comuna, un día, una hora y la lluvia. El tablero le pregunta al modelo, que está publicado en AWS."),
                unsafe_allow_html=True)
    comunas = list(A.COMUNAS_MODELO)
    c1, c2, c3, c4 = st.columns([2, 1.9, 2, 1.5], gap="large")
    with c1:
        comuna = st.selectbox("Comuna", comunas, index=comunas.index("La Candelaria"))
    with c2:
        fecha = st.date_input("Día", value=dt.date(2019, 9, 13), min_value=dt.date(2014, 1, 1), max_value=dt.date(2030, 12, 31))
    with c3:
        hora = st.slider("Hora del día", 0, 23, 18, format="%d h")
    with c4:
        festivo = st.checkbox("Día festivo")
    opciones = list(A.ESCENARIOS) + ["Personalizada"]
    escenario = st.radio("Lluvia en esa hora", opciones, horizontal=True, index=2)

    personalizado = None
    if escenario == "Personalizada":
        with st.expander("Lluvia personalizada (milímetros)", expanded=True):
            a, b, c, d, e = st.columns(5)
            mm = a.number_input("Esa hora", min_value=0.0, max_value=200.0, value=2.0, step=0.5)
            mm3 = b.number_input("Últimas 3 h", min_value=0.0, max_value=400.0, value=4.0, step=0.5)
            mm6 = c.number_input("Últimas 6 h", min_value=0.0, max_value=600.0, value=6.0, step=0.5)
            mm24 = d.number_input("Últimas 24 h", min_value=0.0, max_value=1000.0, value=10.0, step=0.5)
            secas = e.number_input("Horas secas antes", min_value=0, max_value=72, value=0, step=1)
            if not (mm <= mm3 <= mm6 <= mm24):
                st.warning("La lluvia acumulada debería crecer: la de las últimas 3 h es igual o mayor que la de esa hora, y así hasta las 24 h.")
            personalizado = (("lluvia_mm", mm), ("lluvia_3h", mm3), ("lluvia_6h", mm6), ("lluvia_24h", mm24), ("horas_secas", secas))

    if fecha.year <= 2018:
        st.info("Esos años se usaron para entrenar el modelo; para evaluarlo se usan 2019 en adelante.")
    elif fecha > dt.date(2021, 6, 30):
        st.info("El modelo se probó hasta junio de 2021. Para fechas posteriores el resultado es una extrapolación.")

    try:
        with st.spinner("Consultando el modelo en AWS... (la primera vez puede tardar unos segundos)"):
            etiquetas, probs, alertas, umbral, version = _consultar(A.COMUNAS_MODELO[comuna], fecha, int(hora), bool(festivo), personalizado)
    except A.ErrorAPI as err:
        st.error(str(err))
        return

    i = etiquetas.index(escenario)
    p_sel, p_sin = probs[i], probs[0]
    st.markdown(T.kpis([
        (f"{D.dec(100 * p_sel, 1)} %", "Probabilidad estimada", "de al menos un accidente con víctimas en esa comuna y hora"),
        ("Sí" if alertas[i] else "No", "Alerta", f"se activa desde {D.dec(100 * umbral, 1)} %"),
        (f"{D.dec(100 * p_sin, 1)} %", "Sin lluvia", "misma comuna, día y hora"),
    ]), unsafe_allow_html=True)

    izq, der = st.columns([3, 2], gap="large")
    with izq:
        st.markdown(T.grafico(titulo(comuna, escenario, p_sin, p_sel),
                              "Probabilidad estimada de al menos un accidente con víctimas en esa comuna y hora, según la lluvia. En ámbar, el escenario elegido."),
                    unsafe_allow_html=True)
        st.image(grafico_escenarios(etiquetas, probs, escenario, umbral))
    with der:
        st.markdown(T.grafico("Cómo leerlo"), unsafe_allow_html=True)
        st.markdown(
            f"- De cada 100 horas como esta, el modelo espera que en unas **{D.dec(100 * p_sel, 0)}** haya al menos un accidente con víctimas en {D.corto(comuna)}.\n"
            f"- La alerta se activa cuando la probabilidad llega a **{D.dec(100 * umbral, 1)} %**, el umbral que el proyecto eligió para equilibrar aciertos y falsas alarmas.\n"
            "- Para ver cuánto pesa cada cosa, cambie solo la lluvia y luego solo la hora.")

    nota = ""
    try:
        m = _salud().get("metricas", {}).get("2019 (prueba)", {})
        if m:
            nota = (f" Probado con 2019, que no vio al entrenar: PR-AUC {D.dec(m['PR_AUC'], 2)} "
                    f"(un modelo al azar daría {D.dec(m['prevalencia'], 2)}).")
    except Exception:
        pass
    st.markdown(T.fuente(
        f"Modelo {version}: gradient boosting con lluvia observada del SIATA, entrenado con 2014 a 2018, publicado en AWS (Lambda y API Gateway).{nota} "
        "Usa la lluvia observada, no un pronóstico. Los escenarios de lluvia son ilustrativos. Es una asociación observada en los datos, no una causa. "
        "Esta pestaña no usa los filtros de la barra lateral."), unsafe_allow_html=True)
