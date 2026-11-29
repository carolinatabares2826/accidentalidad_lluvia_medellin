#!/usr/bin/env python3
"""
Genera la tabla de PREDICCIONES del modelo con lluvia (el que ya esta en S3 y detras de la API) para
guardarla en S3 y consultarla con SQL en Athena.

Uso (desde la carpeta del proyecto):
  python 02_modelo/generar_predicciones_lluvia.py --grilla data/procesado/grilla_con_lluvia.csv.gz --version v1

Que hace:
  - NO entrena nada: carga el archivo del modelo ya guardado (02_modelo/modelo_lluvia/modelo_gb_lluvia_<version>.joblib),
    el mismo que esta en S3 y que usa la API;
  - lee la grilla con lluvia y aplica las mismas exclusiones y variables del protocolo (via evaluacion_modelo/comun.py);
  - predice SOLO los periodos que el modelo no vio al entrenar: 2019 (prueba), 2020 (pandemia) y 2021 enero a junio.
    No se guardan predicciones de 2014-2018 porque con esos anios se entreno y no serian una evaluacion honesta;
  - comprueba que sus probabilidades coinciden con las 5 filas de ejemplo que se usaron para probar la API
    (ejemplos_prueba_<version>.json) y que el numero de alertas coincide con la ficha del modelo;
  - escribe archivos Parquet, uno por anio, en carpetas al estilo Hive (version_modelo=v1/anio=2019/...), que es
    lo que Athena espera para tablas particionadas.

Salida (carpeta data/procesado/predicciones_lluvia/ por defecto):
  version_modelo=<version>/anio=<anio>/predicciones_<version>_<anio>.parquet
  resumen_predicciones_<version>.json     conteos por anio, para comparar despues con Athena

Columnas de la tabla: comuna_cod, fecha, hora, probabilidad, alerta (1 si probabilidad >= umbral), y_real (1 si hubo
al menos un accidente con victimas en esa comuna y hora), periodo. No lleva la lluvia (esa queda en la grilla de oro).
Requiere: pandas, numpy, scikit-learn, joblib, pyarrow.
"""
import argparse
import json
import os
import sys

import joblib
import numpy as np
import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "evaluacion_modelo"))
import comun as C  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grilla", required=True, help="grilla_con_lluvia.csv.gz")
    ap.add_argument("--version", default="v1")
    ap.add_argument("--modelo", default=None, help="por defecto 02_modelo/modelo_lluvia/modelo_gb_lluvia_<version>.joblib")
    ap.add_argument("--ejemplos", default=None, help="por defecto 02_modelo/modelo_lluvia/ejemplos_prueba_<version>.json")
    ap.add_argument("--salida", default=os.path.join(AQUI, "..", "data", "procesado", "predicciones_lluvia"))
    a = ap.parse_args()

    try:
        import pyarrow  # noqa: F401  (pandas lo usa para escribir Parquet)
    except ImportError:
        sys.exit("Falta pyarrow para escribir Parquet. Instalelo con:  pip install pyarrow   y vuelva a correr este script.")

    carpeta_modelo = os.path.join(AQUI, "modelo_lluvia")
    ruta_modelo = a.modelo or os.path.join(carpeta_modelo, f"modelo_gb_lluvia_{a.version}.joblib")
    ruta_ej = a.ejemplos or os.path.join(carpeta_modelo, f"ejemplos_prueba_{a.version}.json")

    paquete = joblib.load(ruta_modelo)
    est, cols, umbral = paquete["estimador"], paquete["columnas"], float(paquete["umbral"])
    if paquete.get("version") != a.version:
        sys.exit(f"El archivo del modelo dice version {paquete.get('version')} y se pidio {a.version}.")
    print(f"Modelo {paquete['version']} cargado de {ruta_modelo}; umbral {umbral:.4f}; columnas: {cols}")

    g, n0 = C.cargar(a.grilla)
    pruebas = C.partir(g)["pruebas"]            # 2019, 2020 y 2021 enero-junio: periodos que el modelo no vio
    partes = []
    for periodo, te in pruebas.items():
        p = est.predict_proba(te[cols].to_numpy(dtype=float))[:, 1]
        d = pd.DataFrame({"comuna_cod": te["comuna_cod"].astype(int).values, "ts": te["ts"].values,
                          "hora": te["hora"].astype(int).values, "probabilidad": p,
                          "y_real": te["y"].astype(int).values, "periodo": periodo})
        d["alerta"] = (d["probabilidad"] >= umbral).astype(int)
        partes.append(d)
    pred = pd.concat(partes, ignore_index=True)
    pred["ts"] = pd.to_datetime(pred["ts"])

    # 1) coincide con las filas de ejemplo con que se probo la API
    ej = json.load(open(ruta_ej, encoding="utf-8"))
    peor = 0.0
    for e in ej:
        x = e["entrada"]
        f = pred[(pred["comuna_cod"] == x["comuna_cod"]) & (pred["ts"] == pd.Timestamp(x["ts"]))]
        if len(f) != 1:
            sys.exit(f"No encuentro (una sola vez) el ejemplo comuna {x['comuna_cod']} {x['ts']} en las predicciones.")
        peor = max(peor, abs(float(f["probabilidad"].iloc[0]) - e["probabilidad_esperada"]))
    print(f"Ejemplos de la API: {len(ej)} filas, diferencia maxima {peor:.2e} (debe ser ~0).")
    if peor > 1e-6:
        sys.exit("Las probabilidades no coinciden con las de la API: no se escribe nada.")

    # 2) coincide con la ficha del modelo (alertas y aciertos por periodo)
    for periodo, m in paquete["metricas"].items():
        s = pred[pred["periodo"] == periodo]
        alertas, aciertos = int(s["alerta"].sum()), int(((s["alerta"] == 1) & (s["y_real"] == 1)).sum())
        ok = (len(s) == m["filas"]) and (alertas == m["alertas"]) and (aciertos == m["aciertos"])
        print(f"  {periodo}: filas {len(s)} (ficha {m['filas']}), alertas {alertas} (ficha {m['alertas']}), "
              f"aciertos {aciertos} (ficha {m['aciertos']})  {'OK' if ok else 'DIFERENTE'}")
        if not ok:
            sys.exit("Los conteos no coinciden con la ficha del modelo: no se escribe nada.")

    # 3) escribir un Parquet por anio, en carpetas estilo Hive
    pred["fecha"] = pred["ts"].dt.date
    pred["anio"] = pred["ts"].dt.year
    pred["probabilidad"] = pred["probabilidad"].round(6)
    # Athena es estricto con los tipos: una columna declarada "int" debe ser INT32 en el Parquet (no INT64)
    for c in ["comuna_cod", "hora", "alerta", "y_real"]:
        pred[c] = pred[c].astype("int32")
    resumen = {"version_modelo": a.version, "umbral": umbral, "anios": {}}
    for anio, s in pred.groupby("anio"):
        carpeta = os.path.join(a.salida, f"version_modelo={a.version}", f"anio={anio}")
        os.makedirs(carpeta, exist_ok=True)
        ruta = os.path.join(carpeta, f"predicciones_{a.version}_{anio}.parquet")
        s[["comuna_cod", "fecha", "hora", "probabilidad", "alerta", "y_real", "periodo"]].to_parquet(
            ruta, engine="pyarrow", index=False, compression="snappy")
        resumen["anios"][int(anio)] = {"filas": int(len(s)), "alertas": int(s["alerta"].sum()), "y_real": int(s["y_real"].sum()),
                                       "aciertos": int(((s["alerta"] == 1) & (s["y_real"] == 1)).sum()),
                                       "suma_probabilidad": round(float(s["probabilidad"].sum()), 2)}
        print(f"  escrito {ruta}  ({os.path.getsize(ruta)/1024:.0f} KB, {len(s)} filas)")
    resumen["total_filas"] = int(len(pred))
    json.dump(resumen, open(os.path.join(a.salida, f"resumen_predicciones_{a.version}.json"), "w", encoding="utf-8"), indent=2)
    print(f"\nListo: {len(pred)} predicciones. Resumen para comparar con Athena:")
    for anio, r in resumen["anios"].items():
        print(f"  {anio}: filas {r['filas']} | alertas {r['alertas']} | y_real {r['y_real']} | aciertos {r['aciertos']} | suma_probabilidad {r['suma_probabilidad']}")
    print(f"\nSiguiente paso: subir la carpeta version_modelo={a.version}/ a s3://proyecto-integrador-accidentes/gold/predicciones/")


if __name__ == "__main__":
    main()
