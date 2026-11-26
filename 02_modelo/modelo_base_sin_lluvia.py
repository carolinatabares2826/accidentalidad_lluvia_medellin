#!/usr/bin/env python3
"""
Modelo base SIN lluvia para accidentes por comuna x hora.

Uso:
  python modelo_base_sin_lluvia.py --grilla grilla_comuna_hora.csv.gz --salida resultados_base

Diseno de validacion (temporal, sin mezclar epocas):
  - Seleccion de umbral: entrena 2014-2017, predice 2018.
  - Evaluacion final : entrena 2014-2018, prueba 2019.
  - Robustez (cambio de contexto): el mismo modelo en 2020 y 2021 (hasta --fin-robustez).
Modelos comparados:
  0. Prevalencia (siempre la misma probabilidad)       -> piso
  1. Tabla historica comuna x hora x tipo de dia        -> referencia ingenua fuerte
  2. Regresion logistica ADITIVA (hora, dia, mes, festivo, comuna, anio)   <- la pedida
  3. Regresion logistica con INTERACCIONES (hora x tipo de dia, comuna x franja, comuna x tipo de dia)
  4. Gradient boosting con las mismas variables (referencia de techo sin lluvia)
Requiere: pandas, numpy, scikit-learn, matplotlib.
"""
import argparse, os, time
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, roc_auc_score, log_loss, brier_score_loss,
                             precision_recall_curve, f1_score, precision_score, recall_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

EXCLUIR_POR_DEFECTO = [50, 70, 90]   # corregimientos con casi ningun accidente


def preparar(g):
    g = g.copy()
    g["ts"] = pd.to_datetime(g["ts"])
    g["tipo_dia"] = np.where((g["dia_semana"] == 6) | (g["festivo"] == 1), "dom_fest",
                      np.where(g["dia_semana"] == 5, "sab", "laboral"))
    bins = [-1, 5, 8, 15, 19, 23]
    g["franja"] = pd.cut(g["hora"], bins=bins, labels=["madrugada", "pico_am", "dia", "pico_pm", "noche"]).astype(str)
    g["anio_c"] = g["anio"] - 2014
    g["comuna"] = g["comuna_cod"].astype(str)
    g["hora_c"] = g["hora"].astype(str)
    g["dia"] = g["dia_semana"].astype(str)
    g["mes_c"] = g["mes"].astype(str)
    g["hora_x_tipo"] = g["hora_c"] + "_" + g["tipo_dia"]
    g["comuna_x_franja"] = g["comuna"] + "_" + g["franja"]
    g["comuna_x_tipo"] = g["comuna"] + "_" + g["tipo_dia"]
    return g


def pipe_logit(cats, nums):
    pre = ColumnTransformer([("c", OneHotEncoder(handle_unknown="ignore"), cats),
                             ("n", StandardScaler(), nums)])
    return Pipeline([("pre", pre), ("m", LogisticRegression(max_iter=400, C=1.0))])


def pipe_hgb():
    cats = ["comuna_cod", "hora", "dia_semana", "mes"]
    pre = ColumnTransformer([("c", "passthrough", cats + ["festivo", "anio_c"])])
    m = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, max_leaf_nodes=31,
                                       categorical_features=[0, 1, 2, 3], random_state=0)
    return Pipeline([("pre", pre), ("m", m)])


ADIT_C, ADIT_N = ["hora_c", "dia", "mes_c", "comuna"], ["festivo", "anio_c"]
INTER_C = ADIT_C + ["hora_x_tipo", "comuna_x_franja", "comuna_x_tipo"]


def ajustar(nombre, tr):
    y = tr["y"].values
    if nombre == "prevalencia":
        return ("const", float(y.mean()))
    if nombre == "tabla_historica":
        t = tr.groupby(["comuna", "hora", "tipo_dia"])["y"].mean().rename("p").reset_index()
        return ("tabla", t, float(y.mean()))
    if nombre == "logit_aditiva":
        return ("sk", pipe_logit(ADIT_C, ADIT_N).fit(tr[ADIT_C + ADIT_N], y), ADIT_C + ADIT_N)
    if nombre == "logit_interacciones":
        return ("sk", pipe_logit(INTER_C, ADIT_N).fit(tr[INTER_C + ADIT_N], y), INTER_C + ADIT_N)
    if nombre == "gradient_boosting":
        cols = ["comuna_cod", "hora", "dia_semana", "mes", "festivo", "anio_c"]
        return ("sk", pipe_hgb().fit(tr[cols], y), cols)


def predecir(mod, te):
    if mod[0] == "const":
        return np.full(len(te), mod[1])
    if mod[0] == "tabla":
        m = te[["comuna", "hora", "tipo_dia"]].merge(mod[1], on=["comuna", "hora", "tipo_dia"], how="left")["p"]
        return m.fillna(mod[2]).values
    return mod[1].predict_proba(te[mod[2]])[:, 1]


def top_decil(y, p, frac=0.10):
    k = int(len(y) * frac)
    idx = np.argsort(-p)[:k]
    return y[idx].sum() / y.sum()


def metricas(y, p, umbral):
    pred = (p >= umbral).astype(int)
    return {"PR_AUC": average_precision_score(y, p), "ROC_AUC": roc_auc_score(y, p),
            "log_loss": log_loss(y, np.clip(p, 1e-6, 1 - 1e-6)), "Brier": brier_score_loss(y, p),
            "precision": precision_score(y, pred, zero_division=0), "recall": recall_score(y, pred),
            "F1": f1_score(y, pred), "captura_top10%": top_decil(y, p), "prevalencia": y.mean()}


def mejor_umbral(y, p):
    pr, rc, th = precision_recall_curve(y, p)
    f1 = 2 * pr[:-1] * rc[:-1] / np.clip(pr[:-1] + rc[:-1], 1e-9, None)
    return float(th[np.argmax(f1)])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grilla", required=True)
    ap.add_argument("--salida", default="resultados_base")
    ap.add_argument("--excluir", type=int, nargs="*", default=EXCLUIR_POR_DEFECTO)
    ap.add_argument("--fin-robustez", default="2021-06-30", help="ultimo dia para evaluar 2021 (el ultimo trimestre tiene mas datos sin comuna)")
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    g = pd.read_csv(a.grilla)
    g = g[~g["comuna_cod"].isin(a.excluir)]
    g = preparar(g)
    print(f"Filas: {len(g)}; comunas: {g['comuna_cod'].nunique()}; excluidas: {a.excluir}; prevalencia: {g['y'].mean():.3f}")
    modelos = ["prevalencia", "tabla_historica", "logit_aditiva", "logit_interacciones", "gradient_boosting"]

    # 1) umbral por modelo con 2014-2017 -> 2018
    tr0, va = g[g["anio"] <= 2017], g[g["anio"] == 2018]
    umbrales = {}
    for m in modelos:
        mod = ajustar(m, tr0)
        umbrales[m] = mejor_umbral(va["y"].values, predecir(mod, va)) if m != "prevalencia" else 0.5
    # 2) modelo final 2014-2018 -> evaluar
    tr = g[g["anio"] <= 2018]
    filas, preds = [], {}
    cortes = {"2019 (prueba)": g[g["anio"] == 2019], "2020 (pandemia)": g[g["anio"] == 2020],
              "2021 ene-jun": g[(g["anio"] == 2021) & (g["ts"] <= pd.Timestamp(a.fin_robustez + " 23:00"))]}
    coef_info = None
    for m in modelos:
        t0 = time.time()
        mod = ajustar(m, tr)
        for nombre, te in cortes.items():
            p = predecir(mod, te)
            r = metricas(te["y"].values, p, umbrales[m])
            r.update({"modelo": m, "periodo": nombre, "umbral": umbrales[m]})
            filas.append(r)
            if nombre.startswith("2019"):
                preds[m] = (te["y"].values, p)
        if m == "logit_aditiva":
            coef_info = mod
        print(f"  {m}: listo en {time.time()-t0:.0f}s")
    R = pd.DataFrame(filas)[["modelo", "periodo", "PR_AUC", "ROC_AUC", "log_loss", "Brier", "precision", "recall", "F1", "captura_top10%", "prevalencia", "umbral"]]
    R.round(4).to_csv(f"{a.salida}/metricas.csv", index=False)
    pd.set_option("display.width", 200)
    print(R.round(3).to_string(index=False))

    # figuras
    plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False})
    col = {"prevalencia": "#999", "tabla_historica": "#e69f00", "logit_aditiva": "#1f5aa6", "logit_interacciones": "#0b7a3b", "gradient_boosting": "#b3261e"}
    fig, ax = plt.subplots(figsize=(6.5, 5))
    for m, (y, p) in preds.items():
        pr, rc, _ = precision_recall_curve(y, p)
        ax.plot(rc, pr, color=col[m], label=f"{m} (AP={average_precision_score(y, p):.3f})")
    ax.set_xlabel("Recall"); ax.set_ylabel("Precision"); ax.set_title("Curva precision-recall, prueba 2019 (sin lluvia)")
    ax.legend(frameon=False, fontsize=8); fig.tight_layout(); fig.savefig(f"{a.salida}/fig_pr_2019.png"); plt.close(fig)
    fig, ax = plt.subplots(figsize=(5.2, 5))
    for m in ["logit_aditiva", "logit_interacciones", "gradient_boosting"]:
        y, p = preds[m]
        q = pd.qcut(p, 10, duplicates="drop")
        d = pd.DataFrame({"p": p, "y": y}).groupby(q, observed=True).mean()
        ax.plot(d["p"], d["y"], "o-", color=col[m], label=m)
    ax.plot([0, .6], [0, .6], "--", color="#999"); ax.set_xlabel("Probabilidad predicha (media por decil)"); ax.set_ylabel("Frecuencia observada")
    ax.set_title("Calibracion en 2019"); ax.legend(frameon=False, fontsize=8); fig.tight_layout(); fig.savefig(f"{a.salida}/fig_calibracion_2019.png"); plt.close(fig)
    # coeficientes del modelo aditivo (hora y tipo de dia)
    pre, lr = coef_info[1].named_steps["pre"], coef_info[1].named_steps["m"]
    nombres = pre.get_feature_names_out()
    co = pd.Series(lr.coef_[0], index=nombres)
    horas = co[[n for n in nombres if n.startswith("c__hora_c_")]]
    horas.index = [int(n.split("_")[-1]) for n in horas.index]; horas = horas.sort_index()
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.bar(horas.index, horas.values, color="#1f5aa6"); ax.set_xlabel("Hora del dia"); ax.set_ylabel("Coeficiente (log-odds)")
    ax.set_title("Regresion logistica aditiva: efecto de la hora (referencia: hora 0)".replace("referencia: hora 0", "valor relativo"))
    fig.tight_layout(); fig.savefig(f"{a.salida}/fig_coef_hora.png"); plt.close(fig)
    co.sort_values().to_csv(f"{a.salida}/coeficientes_logit_aditiva.csv", header=["coef"])
    print("Listo. Resultados en", a.salida)


if __name__ == "__main__":
    main()
