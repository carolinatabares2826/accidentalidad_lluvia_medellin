#!/usr/bin/env python3
"""
Limpieza, tabla modelo (comuna x hora) y EDA de accidentes viales de Medellin (MEData).

Uso:
  python preparar_accidentes.py --entrada Mede_Victimas_inci.csv --salida salidas

Genera en la carpeta de salida:
  incidentes_limpio.csv.gz     una fila por accidente (deduplicado por Radicado), UTF-8 estandar (para codigo)
  incidentes_limpio_excel.csv  la misma tabla para abrir en Excel (tildes bien; separador ';' y decimal ',')
  grilla_comuna_hora.csv.gz    una fila por comuna x hora (2014-01-01 a 2021-09-30) con n_accidentes
  reporte_calidad.txt          conteos de filas descartadas y corregidas
  fig_*.png                    graficos del EDA
Requiere: pandas, numpy, matplotlib.
"""
import argparse, os, re
from datetime import date, timedelta
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from dateutil.easter import easter

FIN = pd.Timestamp("2021-09-30 23:00")     # ultimo dato de MEData
INI = pd.Timestamp("2014-01-01 00:00")
DIAS = ["lun", "mar", "mie", "jue", "vie", "sab", "dom"]


def festivos_colombia(anios):
    """Festivos de Colombia (Ley Emiliani). Revisar contra el calendario oficial si se usa para algo critico."""
    def lunes(d):  # siguiente lunes (o el mismo dia si ya es lunes)
        return d + timedelta(days=(7 - d.weekday()) % 7)
    fs = set()
    for y in anios:
        fs |= {date(y, 1, 1), date(y, 5, 1), date(y, 7, 20), date(y, 8, 7), date(y, 12, 8), date(y, 12, 25)}
        fs |= {lunes(date(y, *md)) for md in [(1, 6), (3, 19), (6, 29), (8, 15), (10, 12), (11, 1), (11, 11)]}
        e = easter(y)
        fs |= {e - timedelta(days=3), e - timedelta(days=2)}                      # jueves y viernes santo
        fs |= {lunes(e + timedelta(days=39)), lunes(e + timedelta(days=60)), lunes(e + timedelta(days=68))}
    return fs


def num(s):
    return pd.to_numeric(s.astype(str).str.replace(",", ".", regex=False), errors="coerce")


def limpiar(ruta, rep):
    df = pd.read_csv(ruta, dtype=str)
    rep.append(f"Filas leidas: {len(df)}")
    df = df.dropna(how="all")
    rep.append(f"Filas con datos (sin filas vacias): {len(df)}")
    df["fecha"] = pd.to_datetime(df["Fecha_incidente"], format="%d/%m/%Y", errors="coerce")
    h = pd.to_numeric(df["Hora"], errors="coerce")
    h2 = pd.to_numeric(df["Hora_incidente"].str[:2], errors="coerce")
    df["hora"] = h.fillna(h2)
    malas = df["fecha"].isna() | df["hora"].isna()
    rep.append(f"Filas sin fecha u hora validas (descartadas): {int(malas.sum())}")
    df = df[~malas].copy()
    df["hora"] = df["hora"].astype(int)

    lat, lon = num(df["Latitud"]), num(df["Longitud"])
    inv = (lat < -70) & (lon > 0)
    lat[inv], lon[inv] = lon[inv], lat[inv]
    rep.append(f"Coordenadas con latitud/longitud invertidas (corregidas): {int(inv.sum())}")
    ok = lat.between(6.0, 6.5) & lon.between(-75.8, -75.3)
    rep.append(f"Filas sin coordenadas validas: {int((~ok).sum())}")
    df["lat"], df["lon"] = lat.where(ok), lon.where(ok)

    c = df["Comuna"].str.extract(r"^\s*(\d+)\s*-\s*(.*)$")
    df["comuna_cod"] = pd.to_numeric(c[0], errors="coerce")
    df["comuna"] = c[1]
    rep.append(f"Filas con comuna 'Sin Inf': {int(df['comuna_cod'].isna().sum())}")

    df["muerto"] = df["Gravedad_victima"].str.lower().str.startswith("muert")
    # agregar victimas -> accidente (un Radicado)
    df = df.sort_values(["Radicado", "fecha", "hora"])
    inc = df.groupby("Radicado", sort=False).agg(
        fecha=("fecha", "first"), hora=("hora", "first"), clase=("Clase_incidente", "first"),
        comuna_cod=("comuna_cod", "first"), comuna=("comuna", "first"), barrio=("Barrio", "first"),
        lat=("lat", "first"), lon=("lon", "first"),
        n_victimas=("Radicado", "size"), n_muertos=("muerto", "sum")).reset_index()
    inc["comuna_cod"] = inc["comuna_cod"].astype("Int64")
    inc["n_muertos"] = inc["n_muertos"].astype(int)
    r = inc["Radicado"].astype(str)
    # La serie del Radicado solo se cuenta para el reporte de calidad; ya no se guarda como columna.
    serie = pd.Series(np.where(r.str.fullmatch(r"\d{7}"), "7 digitos",
                      np.where(r.str.fullmatch(r"\d{1,5}"), "hasta 5 digitos", "otro")), index=inc.index)
    rep.append(f"Victimas: {len(df)} -> Accidentes unicos (por Radicado): {len(inc)}")
    rep.append("Series de Radicado: " + ", ".join(f"{k}: {v}" for k, v in serie.value_counts().items()))
    k = df.groupby(["fecha", "hora", "Direccion_incidente"])["Radicado"].nunique()
    rep.append(f"Grupos fecha-hora-direccion con mas de un Radicado (posibles accidentes repetidos o distintos en el mismo sitio): {int((k > 1).sum())} de {len(k)}")
    inc["ts"] = inc["fecha"] + pd.to_timedelta(inc["hora"], unit="h")
    inc["anio"] = inc["fecha"].dt.year
    return inc


def grilla(inc, rep):
    g = inc.dropna(subset=["comuna_cod"]).copy()
    g["comuna_cod"] = g["comuna_cod"].astype(int)
    rep.append(f"Accidentes sin comuna (fuera de la grilla): {int(inc['comuna_cod'].isna().sum())} de {len(inc)}")
    g = g[(g["ts"] >= INI) & (g["ts"] <= FIN)]
    cnt = g.groupby(["comuna_cod", "ts"]).size().rename("n_accidentes")
    horas = pd.date_range(INI, FIN, freq="h")
    comunas = sorted(g["comuna_cod"].unique())
    idx = pd.MultiIndex.from_product([comunas, horas], names=["comuna_cod", "ts"])
    G = cnt.reindex(idx, fill_value=0).reset_index()
    G["y"] = (G["n_accidentes"] > 0).astype(int)
    G["anio"], G["mes"] = G["ts"].dt.year, G["ts"].dt.month
    G["dia_semana"], G["hora"] = G["ts"].dt.dayofweek, G["ts"].dt.hour
    fest = festivos_colombia(range(2014, 2022))
    G["festivo"] = G["ts"].dt.date.isin(fest).astype(int)
    rep.append(f"Grilla comuna x hora: {len(comunas)} comunas x {len(horas)} horas = {len(G)} filas; "
               f"fraccion de celdas con accidente: {G['y'].mean():.3f}")
    return G


def figuras(inc, G, out):
    plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False})
    # 1 accidentes por anio y por mes
    a = inc[inc["fecha"] <= FIN]
    m = a.set_index("fecha").resample("MS").size()
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.plot(m.index, m.values, color="#1f5aa6", lw=1.6)
    ax.axvspan(pd.Timestamp("2020-03-20"), pd.Timestamp("2020-08-31"), color="#999", alpha=.2, label="Cuarentena (aprox.)")
    ax.set_title("Accidentes viales por mes en Medellin (2014 - sep 2021)")
    ax.set_ylabel("Accidentes"); ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(f"{out}/fig_1_accidentes_por_mes.png"); plt.close(fig)
    # 2 hora x dia de la semana
    p = a.assign(dow=a["fecha"].dt.dayofweek).pivot_table(index="dow", columns="hora", values="Radicado", aggfunc="count", fill_value=0)
    fig, ax = plt.subplots(figsize=(9, 3.6))
    im = ax.imshow(p.values, aspect="auto", cmap="Blues")
    ax.set_yticks(range(7)); ax.set_yticklabels(DIAS); ax.set_xticks(range(0, 24, 2)); ax.set_xticklabels(range(0, 24, 2))
    ax.set_xlabel("Hora del dia"); ax.set_title("Accidentes por dia de la semana y hora")
    fig.colorbar(im, ax=ax, label="Accidentes"); fig.tight_layout(); fig.savefig(f"{out}/fig_2_hora_por_dia.png"); plt.close(fig)
    # 3 por comuna
    c = a.dropna(subset=["comuna"]).groupby("comuna").size().sort_values()
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.barh(c.index.str.replace("Corregimiento de ", "Corr. "), c.values, color="#1f5aa6")
    ax.set_title("Accidentes por comuna / corregimiento (2014 - sep 2021)"); ax.set_xlabel("Accidentes")
    fig.tight_layout(); fig.savefig(f"{out}/fig_3_por_comuna.png"); plt.close(fig)
    # 4 fraccion de celdas con accidente por hora (el desbalance de clases)
    r = G.groupby("hora")["y"].mean()
    fig, ax = plt.subplots(figsize=(9, 3.4))
    ax.bar(r.index, r.values * 100, color="#1f5aa6")
    ax.set_xlabel("Hora del dia"); ax.set_ylabel("% de celdas comuna-hora con accidente")
    ax.set_title(f"Desbalance de clases: {G['y'].mean()*100:.1f}% de las celdas comuna-hora tiene un accidente")
    fig.tight_layout(); fig.savefig(f"{out}/fig_4_desbalance_por_hora.png"); plt.close(fig)
    # 5 clase de incidente
    k = a["clase"].value_counts()
    fig, ax = plt.subplots(figsize=(7, 3.4))
    ax.bar(k.index, k.values, color="#1f5aa6"); ax.set_title("Accidentes por clase"); plt.setp(ax.get_xticklabels(), rotation=20)
    fig.tight_layout(); fig.savefig(f"{out}/fig_5_clase.png"); plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--entrada", required=True)
    ap.add_argument("--salida", default="salidas")
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    rep = []
    inc = limpiar(a.entrada, rep)
    inc.to_csv(f"{a.salida}/incidentes_limpio.csv.gz", index=False)
    # Copia para abrir en Excel en espanol: UTF-8 con BOM (tildes), separador ';' y coma decimal
    inc.to_csv(f"{a.salida}/incidentes_limpio_excel.csv", index=False, encoding="utf-8-sig", sep=";", decimal=",")
    G = grilla(inc, rep)
    G.to_csv(f"{a.salida}/grilla_comuna_hora.csv.gz", index=False)
    figuras(inc, G, a.salida)
    open(f"{a.salida}/reporte_calidad.txt", "w", encoding="utf-8").write("\n".join(rep) + "\n")
    print("\n".join(rep))


if __name__ == "__main__":
    main()
