#!/usr/bin/env python3
"""
Modelos que solo usan calendario, evaluados sobre EXACTAMENTE las mismas filas que el modelo con lluvia.

Por que existe: la primera corrida de los modelos de calendario (02_modelo/resultados_base) se hizo antes de tener la lluvia,
con todas las filas de la grilla (prevalencia 2019 = 0,1258). Los modelos con lluvia se comparan sobre las filas que tienen
dato de lluvia (prevalencia 2019 = 0,1253). Para que la tabla "solo calendario" y la comparacion "con y sin lluvia" salgan de las
mismas filas, este script repite los modelos de calendario con el mismo protocolo de evaluacion_modelo/comun.py.

Uso (desde la carpeta del proyecto):
  python 02_modelo/evaluacion_modelo/06_calendario_mismas_filas.py --grilla data/procesado/grilla_con_lluvia.csv.gz

Protocolo (igual al de comun.py): se excluyen las comunas 50, 70 y 90 y las filas sin dato de lluvia; entrena 2014-2018 y prueba en 2019;
robustez en 2020 y enero a junio de 2021. Logistica con C = 1; gradient boosting con los hiperparametros que eligio la busqueda
(mejores_hiperparametros.json, familia gb_base).
Salida: resultados_calendario/calendario_mismas_filas.csv
"""
import argparse
import os

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

import comun as C

B = C.B
MODELOS = ["prevalencia", "tabla_historica", "logit_aditiva", "logit_interacciones", "gradient_boosting"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grilla", required=True)
    ap.add_argument("--salida", default=os.path.join(C.AQUI, "resultados_calendario"))
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)

    g, n0 = C.cargar(a.grilla)
    c = C.partir(g)
    hp = C.cargar_hp(os.path.join(C.AQUI, "resultados_hiperparametros"))
    print(f"Filas del modelo: {len(g)} (de {n0}; se quitan las filas sin dato de lluvia)")

    filas = []
    for m in MODELOS:
        if m == "gradient_boosting":
            mod = C.ajustar("gb_base", c["tr"], hp)
            pred = lambda te: C.predecir(mod, "gb_base", te)
        else:
            mod = B.ajustar(m, c["tr"])
            pred = lambda te, mod=mod: B.predecir(mod, te)
        for per, te in c["pruebas"].items():
            y, p = te["y"].values, pred(te)
            filas.append({"modelo": m, "periodo": per, "PR_AUC": round(average_precision_score(y, p), 4),
                          "ROC_AUC": round(roc_auc_score(y, p), 4) if m != "prevalencia" else 0.5,
                          "captura_top10%": round(B.top_decil(y, p), 4), "prevalencia": round(float(y.mean()), 4)})
    R = pd.DataFrame(filas)
    R.to_csv(os.path.join(a.salida, "calendario_mismas_filas.csv"), index=False)
    print(R.to_string(index=False))


if __name__ == "__main__":
    main()
