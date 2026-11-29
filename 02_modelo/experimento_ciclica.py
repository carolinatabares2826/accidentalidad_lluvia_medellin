"""
Experimento: ¿mejora el modelo si la hora y el dia de la semana se codifican de forma ciclica (seno y coseno)?

Uso (desde la carpeta del proyecto):
  python 02_modelo/experimento_ciclica.py --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/resultados_ciclica

Que hace:
  - Usa la grilla comuna x hora y el mismo corte temporal del proyecto: entrena con 2014-2018 y evalua en 2019 y 2020.
  - Prueba 10 variantes de la hora y el dia (one-hot actual, solo seno/coseno con 1 y con 3 armonicos,
    actual mas seno/coseno, y lo mismo con gradient boosting).
  - Mide PR-AUC (mas alto es mejor) en cada anio.
  - Es un experimento SIN lluvia: solo compara como se codifica la hora y el dia.

Resultado: resultado_ciclica.csv (una fila por variante). La lectura esta en el README de la raiz (seccion 4.3).
Conclusion con nuestros datos: la codificacion ciclica NO mejora; reemplazar one-hot por seno/coseno empeora la logistica
y en gradient boosting no hay diferencia. No se adopta. Se conserva para poder sustentarlo.
Nota: dia_semana va de 0 (lunes) a 6 (domingo); con /7 el ciclo es el mismo que con dias 1 a 7.
"""
import argparse
import os
import sys
import time

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modelo_base_sin_lluvia as B  # reutiliza preparar() y las listas de columnas del modelo base

COLUMNAS_FIJAS = ["festivo", "anio_c"]
RESTO = ["mes_c", "comuna", "tipo_dia", "comuna_x_franja", "comuna_x_tipo"]


def agregar_ciclicas(g):
    for k in (1, 2, 3):
        g[f"h_s{k}"] = np.sin(2 * np.pi * k * g["hora"] / 24)
        g[f"h_c{k}"] = np.cos(2 * np.pi * k * g["hora"] / 24)
        g[f"d_s{k}"] = np.sin(2 * np.pi * k * g["dia_semana"] / 7)
        g[f"d_c{k}"] = np.cos(2 * np.pi * k * g["dia_semana"] / 7)
    return g


def logit(cats, nums):
    pre = ColumnTransformer([("c", OneHotEncoder(handle_unknown="ignore"), cats), ("n", StandardScaler(), nums)])
    return Pipeline([("pre", pre), ("m", LogisticRegression(max_iter=400, C=1.0))]), cats + nums


def hgb(cat_cols, num_cols):
    m = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, max_leaf_nodes=31,
                                       categorical_features=list(range(len(cat_cols))) if cat_cols else None,
                                       random_state=0)
    return m, cat_cols + num_cols


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grilla", required=True)
    ap.add_argument("--salida", default="resultados_ciclica")
    ap.add_argument("--excluir", type=int, nargs="*", default=B.EXCLUIR_POR_DEFECTO)
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)

    g = pd.read_csv(a.grilla)
    g = g[~g["comuna_cod"].isin(a.excluir)]
    g = agregar_ciclicas(B.preparar(g))
    H1 = ["h_s1", "h_c1"]
    H3 = [f"h_{t}{k}" for k in (1, 2, 3) for t in "sc"]
    D1 = ["d_s1", "d_c1"]
    D3 = [f"d_{t}{k}" for k in (1, 2, 3) for t in "sc"]

    modelos = {
        "A logit_interacciones ACTUAL (hora y dia one-hot)": lambda: logit(B.INTER_C, B.ADIT_N),
        "B logit: hora y dia SOLO sin/cos (1 armonico)": lambda: logit(RESTO, COLUMNAS_FIJAS + H1 + D1),
        "C logit: hora 3 armonicos + dia 3 armonicos": lambda: logit(RESTO, COLUMNAS_FIJAS + H3 + D3),
        "D logit ACTUAL + sin/cos agregados": lambda: logit(B.INTER_C, B.ADIT_N + H1 + D1),
        "E logit aditiva ACTUAL (one-hot)": lambda: logit(B.ADIT_C, B.ADIT_N),
        "F logit aditiva con hora/dia sin/cos 1 armonico": lambda: logit(["mes_c", "comuna"], B.ADIT_N + H1 + D1),
        "G GB ACTUAL (hora, dia categoricas)": lambda: hgb(["comuna_cod", "hora", "dia_semana", "mes"], COLUMNAS_FIJAS),
        "H GB hora/dia como numeros (0-23, 0-6)": lambda: hgb(["comuna_cod", "mes"], ["hora", "dia_semana"] + COLUMNAS_FIJAS),
        "I GB con solo sin/cos": lambda: hgb(["comuna_cod", "mes"], H1 + D1 + COLUMNAS_FIJAS),
        "J GB categoricas + sin/cos agregados": lambda: hgb(["comuna_cod", "hora", "dia_semana", "mes"], COLUMNAS_FIJAS + H1 + D1),
    }
    tr = g[g["anio"] <= 2018]
    tests = {"2019": g[g["anio"] == 2019], "2020": g[g["anio"] == 2020]}
    filas = []
    for nombre, f in modelos.items():
        t0 = time.time()
        mod, cols = f()
        mod.fit(tr[cols], tr["y"])
        r = {"modelo": nombre}
        for anio, d in tests.items():
            r["PR_AUC_" + anio] = round(average_precision_score(d["y"], mod.predict_proba(d[cols])[:, 1]), 4)
        filas.append(r)
        print(r, f"{time.time() - t0:.0f} s", flush=True)
    pd.DataFrame(filas).to_csv(os.path.join(a.salida, "resultado_ciclica.csv"), index=False)


if __name__ == "__main__":
    main()
