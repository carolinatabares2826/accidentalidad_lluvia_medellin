#!/usr/bin/env python3
"""
Asigna a cada comuna una lista ordenada de estaciones pluviometricas (cadena de respaldo).

Regla (consistente en todo 2014-2021):
  - Solo estaciones con datos desde 2014 (cubre_desde_2014 = True) y de la lista basica descargada.
  - Orden: primero la estacion propia de la comuna (si cumple lo anterior); luego las demas
    por distancia al centro de los accidentes de esa comuna (mediana de lat/lon).
  - En el paso de lluvia por hora, la lluvia de una comuna es la de su primera estacion con dato valido
    en esa hora; si falta, se pasa a la siguiente.
Uso:
  python 01_preparacion_datos/mapa_comuna_estacion.py --estaciones 01_preparacion_datos/estaciones_a_descargar.csv \
     --incidentes 01_preparacion_datos/salidas_accidentes/incidentes_limpio.csv.gz --salida 01_preparacion_datos/comuna_estaciones.csv
Requiere: pandas, numpy.
"""
import argparse
import numpy as np, pandas as pd


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--estaciones", required=True)
    ap.add_argument("--incidentes", required=True)
    ap.add_argument("--salida", default="comuna_estaciones.csv")
    ap.add_argument("--max-respaldo", type=int, default=4, help="estaciones por comuna en la cadena (default 4)")
    a = ap.parse_args()

    e = pd.read_csv(a.estaciones, encoding="utf-8-sig")
    e = e[e["prioridad"].astype(str).str.startswith("1") & e["cubre_desde_2014"].astype(str).str.lower().eq("true")]
    inc = pd.read_csv(a.incidentes, usecols=["comuna_cod", "lat", "lon"]).dropna()
    cen = inc.groupby("comuna_cod")[["lat", "lon"]].median().reset_index()
    filas = []
    for _, c in cen.iterrows():
        d = e.assign(dist_km=haversine_km(c["lat"], c["lon"], e["Latitud"].values, e["Longitud"].values))
        d["propia"] = (d["comuna_cod"] == c["comuna_cod"]).astype(int)
        d = d.sort_values(["propia", "dist_km"], ascending=[False, True]).head(a.max_respaldo)
        for rank, (_, s) in enumerate(d.iterrows(), start=1):
            filas.append({"comuna_cod": int(c["comuna_cod"]), "rank": rank, "estacion": int(s["Código"]),
                          "nombre": s["Nombre"], "estacion_en_comuna": int(s["comuna_cod"]),
                          "propia": bool(s["propia"]), "dist_km": round(float(s["dist_km"]), 2)})
    out = pd.DataFrame(filas)
    out.to_csv(a.salida, index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 200)
    print(out[out["rank"] <= 2].to_string(index=False))
    print("\nGuardado en", a.salida)


if __name__ == "__main__":
    main()
