#!/usr/bin/env python3
"""
Entrena el modelo de referencia SIN lluvia (regresion logistica con interacciones)
y lo guarda para que lo use el tablero.

Uso (desde la carpeta del proyecto):
  python 02_modelo/guardar_modelo.py --grilla 01_preparacion_datos/salidas_accidentes/grilla_comuna_hora.csv.gz \
         --salida 02_modelo/modelo_sin_lluvia.joblib --hasta 2019

Entrena con 2014..--hasta (por defecto 2019) para que el tablero use toda la informacion
anterior a la pandemia. Las metricas oficiales siguen siendo las de modelo_base_sin_lluvia.py
(entrenar 2014-2018, probar 2019).
Requiere: pandas, numpy, scikit-learn, joblib.
"""
import argparse, os, sys
import joblib
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modelo_base_sin_lluvia import preparar, ajustar, INTER_C, ADIT_N, EXCLUIR_POR_DEFECTO  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grilla", required=True)
    ap.add_argument("--salida", default="modelo_sin_lluvia.joblib")
    ap.add_argument("--hasta", type=int, default=2019, help="ultimo anio incluido en el entrenamiento")
    a = ap.parse_args()
    g = pd.read_csv(a.grilla)
    g = g[~g["comuna_cod"].isin(EXCLUIR_POR_DEFECTO)]
    g = preparar(g)
    tr = g[g["anio"] <= a.hasta]
    mod = ajustar("logit_interacciones", tr)           # ("sk", pipeline, columnas)
    paquete = {
        "pipeline": mod[1],
        "columnas": mod[2],
        "comunas": sorted(g["comuna_cod"].unique().tolist()),
        "entrenado_hasta": a.hasta,
        "prevalencia_train": float(tr["y"].mean()),
        "nota": "Modelo sin lluvia. anio_c = anio - 2014 se extrapola linealmente para anios posteriores.",
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.salida)), exist_ok=True)
    joblib.dump(paquete, a.salida)
    print(f"Modelo guardado en {a.salida} (filas de entrenamiento: {len(tr)}, comunas: {len(paquete['comunas'])})")


if __name__ == "__main__":
    main()
