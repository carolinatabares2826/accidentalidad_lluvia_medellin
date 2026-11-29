"""
Tablero del proyecto integrador: lluvia y accidentalidad vial en Medellin (accidentes de MEData, 2014 a septiembre de 2021, y lluvia del SIATA).

Ejecutar desde esta carpeta:
    pip install -r requirements.txt
    python -m streamlit run app.py

Estructura: este archivo arma la pagina; cada pestana vive en su propio archivo (pestanas/) para que cada
integrante edite lo suyo sin pisar a los demas. Colores y estilos: tema.py. Datos y calculos compartidos: datos.py.
"""
import streamlit as st

import datos as D
import tema as T
from pestanas import cuando, quienes, como, donde, lluvia, simulador

st.set_page_config(page_title="Lluvia y accidentalidad vial en Medellín", layout="wide", initial_sidebar_state="expanded")
st.markdown(f"<style>{T.CSS}</style>", unsafe_allow_html=True)

D.cargar()          # carga los datos una sola vez (se guardan en memoria)

# ---------------- filtros de contexto: valen para las cuatro primeras pestanas (Lluvia y Simulador no los usan) ----------------
with st.sidebar:
    st.markdown(T.grafico("Filtros", "Valen para las cuatro primeras pestañas. Lluvia y Simulador no los usan."), unsafe_allow_html=True)
    anios = st.slider("Años", min_value=2014, max_value=2021, value=(2014, 2021))
    comunas = tuple(sorted(st.multiselect("Comunas", options=D.COMUNAS, placeholder="Toda la ciudad")))
    st.caption("Sin comunas elegidas se muestra toda la ciudad. Los datos de 2021 llegan hasta septiembre.")

st.markdown(T.encabezado("Lluvia y accidentalidad vial en Medellín",
                         "Cuándo, a quiénes y dónde ocurren los accidentes, cuánto cambia el riesgo cuando llueve y qué probabilidad estima el modelo. "
                         "Víctimas de incidentes viales de 2014 a septiembre de 2021 (MEData) y lluvia del SIATA."),
            unsafe_allow_html=True)

# ---------------- cifras clave (arriba) ----------------
r = D.resumen(anios, comunas)
if r["victimas"] == 0:
    st.info("No hay accidentes con esta selección.")
    st.stop()
st.markdown(T.kpis([
    (D.num(r["accidentes"]), "Accidentes", "con al menos una víctima"),
    (D.num(r["victimas"]), "Víctimas", "personas heridas o muertas"),
    (D.num(r["muertos"]), "Muertos", f"{D.dec(r['por_mil'], 1)} por cada 1.000 víctimas"),
    (D.pct(r["moto"]), "Víctimas en moto", "conductor o acompañante"),
]), unsafe_allow_html=True)

t1, t2, t3, t4, t5, t6 = st.tabs(["Cuándo", "Quiénes", "Cómo ocurren", "Dónde", "Lluvia", "Simulador"])
with t1:
    cuando.render(anios, comunas)
with t2:
    quienes.render(anios, comunas)
with t3:
    como.render(anios, comunas)
with t4:
    donde.render(anios, comunas)
with t5:
    lluvia.render()         # compara horas con y sin lluvia (datos/lluvia.json); usa todo el periodo, sin los filtros de la barra lateral
with t6:
    simulador.render()      # llama a la API del modelo con lluvia (AWS); no usa los filtros de la barra lateral

st.markdown(T.fuente(
    "Fuente: MEData, Alcaldía de Medellín, víctimas de incidentes viales (enero de 2014 a septiembre de 2021). "
    "Un accidente es un incidente con al menos una víctima; una víctima es una persona herida o muerta. «Otro» incluye 24 incendios. "
    "corr. = corregimiento. El 9 % de las víctimas no trae comuna: cuenta en los totales de la ciudad, pero no aparece en la pestaña Dónde. "
    "Los porcentajes y las tasas son asociaciones observadas en los datos; no consideran cuántas personas o vehículos circulan en cada lugar. "
    "La pestaña Lluvia usa además la lluvia medida por el SIATA."),
    unsafe_allow_html=True)
