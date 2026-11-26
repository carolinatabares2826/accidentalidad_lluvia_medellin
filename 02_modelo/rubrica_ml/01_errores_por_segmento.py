#!/usr/bin/env python3
"""
Analisis de errores por segmento (criterio 2 de la rubrica de ML): donde acierta y donde falla el modelo.

Uso (desde la carpeta del proyecto; antes corra 02_busqueda_hiperparametros.py):
  python 02_modelo/rubrica_ml/01_errores_por_segmento.py --grilla data/procesado/grilla_con_lluvia.csv.gz \
         --salida 02_modelo/rubrica_ml/resultados_errores

Que hace:
  - Toma el modelo final CON lluvia, su gemelo SIN lluvia y la tabla historica, entrenados con 2014-2018.
  - Los evalua en 2019 (anio de prueba) y parte las horas-comuna en segmentos: comuna, franja del dia, tipo de dia,
    hora y condicion de lluvia (seco, recien llovio, llovizna, moderada, fuerte).
  - Para cada segmento calcula: frecuencia real de accidentes, probabilidad promedio que predijo el modelo (si predice
    mucho mas o mucho menos que la realidad, esta mal calibrado ahi), PR-AUC, precision y recall con el umbral del proyecto,
    y que parte de los accidentes que el modelo no detecta cae en ese segmento.
Como leer "sesgo": probabilidad predicha promedio menos frecuencia real. Positivo = el modelo exagera el riesgo,
negativo = lo subestima.
"""
import argparse
import os

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

import comun as C

MIN_ACCIDENTES = 50     # por debajo de esto un PR-AUC por segmento es muy ruidoso


def pr(y, p):
    return average_precision_score(y, p) if 0 < y.sum() < len(y) else np.nan


def categoria_lluvia(d):
    return np.select([d["lluvia_mm"] > 5, d["lluvia_mm"] > 1, d["lluvia_mm"] > 0, d["lluvia_3h"] > 0],
                     ["4 fuerte (>5 mm)", "3 moderada (1-5 mm)", "2 llovizna (0-1 mm)", "1 recien llovio (esta hora seca)"],
                     default="0 seco (sin lluvia en 3 h)")


def resumen(df, col, umbral):
    fn_total = int(((df["y"] == 1) & (df["p_final"] < umbral)).sum())
    filas = []
    for s, d in df.groupby(col, observed=True):
        y = d["y"].values
        marca = d["p_final"].values >= umbral
        tp = int((marca & (y == 1)).sum()); fn = int((~marca & (y == 1)).sum())
        filas.append({"segmento": s, "horas": len(d), "horas_con_accidente": int(y.sum()),
                      "frecuencia_real": y.mean(), "prob_media_final": d["p_final"].mean(), "prob_media_base": d["p_base"].mean(),
                      "sesgo_final": d["p_final"].mean() - y.mean(), "sesgo_base": d["p_base"].mean() - y.mean(),
                      "PR_AUC_final": pr(y, d["p_final"].values), "PR_AUC_base": pr(y, d["p_base"].values),
                      "PR_AUC_tabla": pr(y, d["p_tabla"].values),
                      "precision": tp / marca.sum() if marca.sum() else np.nan, "recall": tp / y.sum() if y.sum() else np.nan,
                      "pct_horas_marcadas": marca.mean(), "pct_de_los_accidentes_perdidos": fn / fn_total if fn_total else np.nan,
                      "poca_muestra": bool(y.sum() < MIN_ACCIDENTES)})
    return pd.DataFrame(filas)


def figura(salida, tab):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False})
    fig, ax = plt.subplots(2, 2, figsize=(13, 8.5))
    d = tab["comuna"].sort_values("frecuencia_real", ascending=False)
    x = np.arange(len(d))
    ax[0, 0].bar(x - 0.2, d["frecuencia_real"], 0.4, label="real", color="#999")
    ax[0, 0].bar(x + 0.2, d["prob_media_final"], 0.4, label="predicha (modelo final)", color="#b3261e")
    ax[0, 0].set_xticks(x); ax[0, 0].set_xticklabels(d["segmento"], rotation=75, ha="right", fontsize=8)
    ax[0, 0].set_ylabel("probabilidad de accidente en una hora"); ax[0, 0].set_title("Por comuna: frecuencia real contra predicha (2019)")
    ax[0, 0].legend(frameon=False, fontsize=8)
    d = tab["comuna"].sort_values("PR_AUC_final", ascending=False)
    x = np.arange(len(d))
    ax[0, 1].bar(x - 0.2, d["PR_AUC_tabla"], 0.4, label="tabla historica", color="#e69f00")
    ax[0, 1].bar(x + 0.2, d["PR_AUC_final"], 0.4, label="modelo final", color="#b3261e")
    ax[0, 1].plot(x, d["frecuencia_real"], "k_", markersize=14, label="piso: frecuencia real")
    ax[0, 1].set_xticks(x); ax[0, 1].set_xticklabels(d["segmento"], rotation=75, ha="right", fontsize=8)
    ax[0, 1].set_ylabel("PR-AUC dentro de la comuna"); ax[0, 1].set_title("Por comuna: que tan bien ordena el riesgo")
    ax[0, 1].legend(frameon=False, fontsize=8)
    d = tab["franja"]
    x = np.arange(len(d))
    ax[1, 0].bar(x - 0.2, d["precision"], 0.4, label="precision", color="#1f5aa6")
    ax[1, 0].bar(x + 0.2, d["recall"], 0.4, label="recall", color="#0b7a3b")
    ax[1, 0].set_xticks(x); ax[1, 0].set_xticklabels(d["segmento"], fontsize=9)
    ax[1, 0].set_title("Por franja del dia: precision y recall con el umbral del proyecto"); ax[1, 0].legend(frameon=False, fontsize=8)
    d = tab["lluvia"]
    x = np.arange(len(d))
    ax[1, 1].bar(x - 0.27, d["frecuencia_real"], 0.27, label="real", color="#999")
    ax[1, 1].bar(x, d["prob_media_base"], 0.27, label="modelo base (sin lluvia)", color="#1f5aa6")
    ax[1, 1].bar(x + 0.27, d["prob_media_final"], 0.27, label="modelo final (con lluvia)", color="#b3261e")
    ax[1, 1].set_xticks(x); ax[1, 1].set_xticklabels([s[2:] for s in d["segmento"]], rotation=20, ha="right", fontsize=8)
    ax[1, 1].set_title("Por condicion de lluvia: real contra predicho")
    ax[1, 1].set_ylim(0, ax[1, 1].get_ylim()[1] * 1.15); ax[1, 1].legend(frameon=False, fontsize=8, loc="upper center", ncol=3)
    fig.tight_layout(); fig.savefig(f"{salida}/fig_errores_segmentos.png"); plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grilla", required=True)
    ap.add_argument("--salida", default="resultados_errores")
    ap.add_argument("--hp", default=os.path.join(C.AQUI, "resultados_hiperparametros"), help="carpeta con mejores_hiperparametros.json")
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    hp = C.cargar_hp(a.hp)
    g, _ = C.cargar(a.grilla)
    c = C.partir(g)
    fin, base = hp["modelo_final_lluvia"], hp["modelo_final_base"]
    print(f"Modelo final con lluvia: {fin} | gemelo sin lluvia: {base}", flush=True)
    m_fin, m_base = C.ajustar(fin, c["tr"], hp), C.ajustar(base, c["tr"], hp)
    umbral = C.umbral(fin, hp, c)
    tabla = C.B.ajustar("tabla_historica", c["tr"])
    te = c["pruebas"]["2019 (prueba)"].copy().reset_index(drop=True)
    te["p_final"], te["p_base"] = C.predecir(m_fin, fin, te), C.predecir(m_base, base, te)
    te["p_tabla"] = C.B.predecir(tabla, te)
    te["lluvia_cat"] = categoria_lluvia(te)
    te["comuna_nombre"] = te["comuna_cod"].map(C.NOMBRES_COMUNA).fillna(te["comuna_cod"].astype(str))
    te["hora_dia"] = te["hora"].astype(int)
    y = te["y"].values
    print(f"2019: {len(te)} horas-comuna, {int(y.sum())} con accidente ({y.mean():.1%}); umbral {umbral:.3f}")
    glob = {"PR_AUC_final": pr(y, te["p_final"].values), "PR_AUC_base": pr(y, te["p_base"].values), "PR_AUC_tabla": pr(y, te["p_tabla"].values),
            "ROC_AUC_final": roc_auc_score(y, te["p_final"].values)}
    print("Global:", {k: round(v, 4) for k, v in glob.items()})
    tab = {"comuna": resumen(te, "comuna_nombre", umbral), "franja": resumen(te, "franja", umbral),
           "tipo_dia": resumen(te, "tipo_dia", umbral), "hora": resumen(te, "hora_dia", umbral),
           "lluvia": resumen(te, "lluvia_cat", umbral)}
    tab["franja"] = tab["franja"].set_index("segmento").loc[[f for f in C.L.FRANJAS if f in set(te["franja"])]].reset_index()
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    for nombre, d in tab.items():
        d.round(4).to_csv(f"{a.salida}/por_{nombre}.csv", index=False)
        print(f"\n=== Por {nombre} ===")
        print(d[["segmento", "horas", "horas_con_accidente", "frecuencia_real", "prob_media_final", "sesgo_final", "sesgo_base",
                 "PR_AUC_final", "PR_AUC_base", "PR_AUC_tabla", "precision", "recall", "pct_de_los_accidentes_perdidos"]].round(3).to_string(index=False))
    figura(a.salida, tab)
    open(f"{a.salida}/umbral_y_global.txt", "w", encoding="utf-8").write(
        f"modelo final con lluvia: {fin}; gemelo sin lluvia: {base}\numbral (maximiza F1 en 2018): {umbral:.4f}\n" +
        "\n".join(f"{k}: {v:.4f}" for k, v in glob.items()))
    print("\nListo. Resultados en", a.salida)


if __name__ == "__main__":
    main()
