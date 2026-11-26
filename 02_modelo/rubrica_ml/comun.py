"""
Funciones comunes de los analisis de la rubrica de aprendizaje automatico (carpeta 02_modelo/rubrica_ml).

No modifica modelo_base_sin_lluvia.py ni modelo_con_lluvia.py: los importa y reutiliza sus funciones, para que
estos analisis usen exactamente los mismos datos, filas y protocolo temporal que los resultados ya reportados.

Protocolo (igual al de los modelos del proyecto):
  - se excluyen las comunas 50, 70 y 90 y las filas sin dato de lluvia (las mismas para todos los modelos);
  - umbral de decision: se entrena con 2014-2017 y se elige en 2018 el umbral que maximiza F1;
  - modelo final: se entrena con 2014-2018 y se prueba en 2019; robustez en 2020 y en 2021 (enero a junio).
"""
import json
import os
import sys
import warnings

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))   # carpeta 02_modelo, para importar los scripts existentes
import modelo_base_sin_lluvia as B          # noqa: E402
import modelo_con_lluvia as L               # noqa: E402

warnings.filterwarnings("ignore", category=ConvergenceWarning)

NOMBRES_COMUNA = {1: "Popular", 2: "Santa Cruz", 3: "Manrique", 4: "Aranjuez", 5: "Castilla", 6: "Doce de Octubre",
                  7: "Robledo", 8: "Villa Hermosa", 9: "Buenos Aires", 10: "La Candelaria", 11: "Laureles Estadio",
                  12: "La America", 13: "San Javier", 14: "El Poblado", 15: "Guayabal", 16: "Belen",
                  60: "San Cristobal", 80: "San Antonio de Prado"}

# Validacion cruzada temporal de ventana creciente: (ultimo anio de entrenamiento, anio de validacion).
# 2019 (prueba), 2020 y 2021 no se tocan durante la busqueda.
FOLDS_CV = [(2015, 2016), (2016, 2017), (2017, 2018)]

FAMILIAS = {
    "logit_base":          dict(tipo="logit", cats=B.INTER_C, nums=B.ADIT_N),
    "logit_lluvia":        dict(tipo="logit", cats=B.INTER_C, nums=B.ADIT_N + L.LLUVIA),
    "logit_lluvia_franja": dict(tipo="logit", cats=B.INTER_C, nums=B.ADIT_N + L.LLUVIA + L.LLUVIA_X),
    "gb_base":             dict(tipo="gb", extra=[]),
    "gb_lluvia":           dict(tipo="gb", extra=L.LLUVIA),
}
# hiperparametros que usaban los modelos ya reportados (referencia)
HP_ACTUAL = {"logit": {"C": 1.0}, "gb": {"max_iter": 300, "learning_rate": 0.08, "max_leaf_nodes": 31}}


def columnas(fam):
    f = FAMILIAS[fam]
    return f["cats"] + f["nums"] if f["tipo"] == "logit" else L.CAL_GB + f["extra"]


def construir(fam, **hp):
    """Pipeline de scikit-learn de una familia, con los hiperparametros pedidos (los demas, los del proyecto)."""
    f = FAMILIAS[fam]
    if f["tipo"] == "logit":
        pre = ColumnTransformer([("c", OneHotEncoder(handle_unknown="ignore"), f["cats"]), ("n", StandardScaler(), f["nums"])])
        return Pipeline([("pre", pre), ("m", LogisticRegression(max_iter=400, C=hp.get("C", 1.0)))])
    pre = ColumnTransformer([("c", "passthrough", L.CAL_GB + f["extra"])])
    par = dict(max_iter=300, learning_rate=0.08, max_leaf_nodes=31, random_state=0)
    par.update(hp)
    m = HistGradientBoostingClassifier(categorical_features=[0, 1, 2, 3], **par)
    return Pipeline([("pre", pre), ("m", m)])


def cargar(grilla, excluir=None):
    """Grilla lista para modelar: mismas exclusiones, mismas filas y mismas variables que modelo_con_lluvia.py."""
    g = pd.read_csv(grilla)
    g = g[~g["comuna_cod"].isin(B.EXCLUIR_POR_DEFECTO if excluir is None else excluir)]
    g = B.preparar(g)
    n0 = len(g)
    g = g.dropna(subset=["lluvia_mm", "lluvia_3h", "lluvia_6h", "lluvia_24h"])
    g = L.agregar_lluvia(g).reset_index(drop=True)
    return g, n0


def partir(g, fin_robustez="2021-06-30"):
    """Cortes del protocolo: entrenamiento 2014-2017 / validacion 2018, entrenamiento 2014-2018 y pruebas 2019, 2020, 2021."""
    return {"tr0": g[g["anio"] <= 2017], "va": g[g["anio"] == 2018], "tr": g[g["anio"] <= 2018],
            "pruebas": {"2019 (prueba)": g[g["anio"] == 2019], "2020 (pandemia)": g[g["anio"] == 2020],
                        "2021 ene-jun": g[(g["anio"] == 2021) & (g["ts"] <= pd.Timestamp(fin_robustez + " 23:00"))]}}


def cargar_hp(carpeta):
    """Hiperparametros elegidos por la busqueda (02_busqueda_hiperparametros.py). Si no existen, usa los del proyecto."""
    ruta = os.path.join(carpeta, "mejores_hiperparametros.json")
    if os.path.exists(ruta):
        return json.load(open(ruta, encoding="utf-8"))
    print(f"AVISO: no existe {ruta}; se usan los hiperparametros del proyecto. Corra primero 02_busqueda_hiperparametros.py.")
    return {"logit_base": {"C": 1.0}, "logit_lluvia": {"C": 1.0}, "logit_lluvia_franja": {"C": 1.0},
            "gb_base": dict(HP_ACTUAL["gb"]), "gb_lluvia": dict(HP_ACTUAL["gb"]),
            "modelo_final_lluvia": "gb_lluvia", "modelo_final_base": "gb_base"}


def hp_de(hp, fam):
    """Hiperparametros de una familia sin las llaves que no son de scikit-learn."""
    return {k: v for k, v in hp[fam].items() if k not in ("cv_pr_auc", "cv_std")}


def ajustar(fam, tr, hp):
    mod = construir(fam, **hp_de(hp, fam))
    return mod.fit(tr[columnas(fam)], tr["y"].values)


def predecir(mod, fam, te):
    return mod.predict_proba(te[columnas(fam)])[:, 1]


def umbral(fam, hp, c):
    """Umbral que maximiza F1 en 2018 con el modelo entrenado en 2014-2017 (el mismo protocolo del proyecto)."""
    mod = ajustar(fam, c["tr0"], hp)
    return B.mejor_umbral(c["va"]["y"].values, predecir(mod, fam, c["va"]))
