"""
Datos y calculos compartidos por las tres pestanas.

La base es una fila por VICTIMA (persona herida o muerta). Un ACCIDENTE es un Radicado distinto.
  - Accidentes: se cuentan sin repetir el Radicado (tabla `acc`).
  - Victimas, muertos, tipo de victima, edad y sexo: se cuentan por persona (tabla `vic`).
"""
import os
import numpy as np
import pandas as pd
import streamlit as st

AQUI = os.path.dirname(os.path.abspath(__file__))
ANIOS = list(range(2014, 2022))
ULTIMO_MES = (2021 - 2014) * 12 + 8          # los datos llegan hasta septiembre de 2021
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
MOTO = ("Motociclista", "Acompañante de moto")
GRUPO4 = {"Motociclista": "En moto", "Acompañante de moto": "En moto", "Peatón": "Peatón",
          "Pasajero": "Pasajero o conductor", "Conductor": "Pasajero o conductor", "Ciclista": "Ciclista"}
GRUPOS4 = ["En moto", "Peatón", "Pasajero o conductor", "Ciclista"]
CLASES = ["Choque", "Atropello", "Caída de ocupante", "Volcamiento", "Otro"]     # «Otro» incluye 24 incendios
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
EDADES = ["0 a 9", "10 a 19", "20 a 29", "30 a 39", "40 a 49", "50 a 59", "60 a 69", "70 a 79", "80 o más"]
COMUNAS = ["Popular", "Santa Cruz", "Manrique", "Aranjuez", "Castilla", "Doce de Octubre", "Robledo", "Villa Hermosa",
           "Buenos Aires", "La Candelaria", "Laureles Estadio", "La América", "San Javier", "El Poblado", "Guayabal", "Belén",
           "Palmitas (corr.)", "San Cristóbal (corr.)", "Altavista (corr.)", "San Antonio de Prado (corr.)", "Santa Elena (corr.)"]


# ---------------- formatos en espanol (punto para miles, coma para decimales) ----------------
def num(x):
    return f"{x:,.0f}".replace(",", ".")


def dec(x, k=1):
    return f"{x:,.{k}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def pct(x, k=0):
    """x es una proporcion (0,25 -> '25 %')."""
    return f"{dec(100 * x, k)} %"


def hora12(h, nbsp=False):
    sep = " " if nbsp else " "
    if h == 0:
        return f"12{sep}a.{sep}m."
    if h < 12:
        return f"{h}{sep}a.{sep}m."
    return f"{12 if h == 12 else h - 12}{sep}p.{sep}m."


def corto(nombre):
    """'San Cristóbal (corr.)' -> 'San Cristóbal' (para frases)."""
    return nombre.replace(" (corr.)", "")


def wilson(k, n, z=1.96):
    """Intervalo de confianza del 95 % para una proporcion k/n (formula de Wilson)."""
    p = k / n
    centro = (p + z * z / (2 * n)) / (1 + z * z / n)
    mitad = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(centro - mitad, 0.0), centro + mitad


# ---------------- carga (una sola vez; se guarda en memoria) ----------------
@st.cache_resource(show_spinner="Cargando los datos...")
def cargar():
    ruta = os.path.join(AQUI, "datos", "victimas.csv.gz")
    if not os.path.exists(ruta):
        raise FileNotFoundError("No encuentro datos/victimas.csv.gz. Corran: python preparar_datos.py --entrada RUTA/Mede_Victimas_inci.csv")
    vic = pd.read_csv(ruta)
    for c in ("quien", "sexo", "edad", "comuna", "clase"):
        vic[c] = vic[c].astype("category")
    vic["clase"] = vic["clase"].astype(str).replace({"Incendio": "Otro"}).astype("category")      # 24 incendios se suman a «Otro»
    vic["mes_idx"] = ((vic["anio"] - 2014) * 12 + vic["mes"] - 1).astype("int16")
    acc = vic.groupby("radicado", sort=False).agg(
        anio=("anio", "first"), mes_idx=("mes_idx", "first"), dow=("dow", "first"), hora=("hora", "first"),
        comuna=("comuna", "first"), clase=("clase", "first"), victimas=("muerto", "size"), muertos=("muerto", "sum")).reset_index()
    return vic, acc


def filtrar(df, anios, comunas):
    m = (df["anio"] >= anios[0]) & (df["anio"] <= anios[1])
    if comunas:
        m &= df["comuna"].isin(comunas)
    return df[m]


@st.cache_data(show_spinner=False)
def resumen(anios, comunas):
    """Cifras de la franja superior (valen para las tres pestanas)."""
    vic, acc = cargar()
    v, a = filtrar(vic, anios, comunas), filtrar(acc, anios, comunas)
    n, mu = len(v), int(v["muerto"].sum())
    return {"accidentes": len(a), "victimas": n, "muertos": mu,
            "por_mil": (1000 * mu / n) if n else np.nan,
            "moto": float(v["quien"].isin(MOTO).mean()) if n else np.nan}


MIN_CASOS = 100        # con menos victimas en un grupo no se calcula la gravedad (seria puro azar)
MIN_MUERTOS = 5        # ni con menos muertos (una tasa con 3 muertos cambia mucho si ocurre 1 mas)
MIN_MUERTOS_TITULO = 10  # para afirmar en un titulo que un grupo es "el que mas muere"


def tabla_gravedad(v, columna, orden):
    """Victimas, muertos y muertos por 1.000 victimas de cada grupo de `columna` (NaN si el grupo tiene muy pocos casos)."""
    g = v.groupby(columna, observed=True).agg(v=("muerto", "size"), mu=("muerto", "sum")).reindex(orden).fillna(0)
    g.index = g.index.astype(str)
    g["tasa"] = np.where((g["v"] >= MIN_CASOS) & (g["mu"] >= MIN_MUERTOS), 1000 * g["mu"] / g["v"].where(g["v"] > 0, 1), np.nan)
    return g


def tasa_ciudad(anios):
    """Muertos por cada 1.000 victimas en toda la ciudad (referencia para comparar zonas)."""
    vic, _ = cargar()
    v = filtrar(vic, anios, ())
    return 1000 * float(v["muerto"].sum()) / max(len(v), 1)
