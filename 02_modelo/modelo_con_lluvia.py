#!/usr/bin/env python3
"""
Modelo CON lluvia frente al modelo base SIN lluvia (misma validacion temporal, mismas filas).

Uso:
  python 02_modelo/modelo_con_lluvia.py --grilla data/procesado/grilla_con_lluvia.csv.gz --salida 02_modelo/resultados_lluvia

Diseno (igual al del modelo base, para que la comparacion sea justa):
  - entrena 2014-2018 y prueba en 2019; robustez en 2020 y 2021 (ene-jun);
  - se quitan de TODOS los modelos las horas-comuna sin dato de lluvia, asi se comparan sobre las mismas filas
    (con la regla de calidad A: 1,1 % de las filas; con la regla C: 3,8 %, porque la lluvia de 24 horas necesita 24 horas completas
    y un hueco de una hora tambien anula las ventanas de 3, 6 y 24 horas que lo incluyen);
  - la regla de calidad de la lluvia (A, B o C) se fija al generar la grilla (01_preparacion_datos/lluvia_horaria.py --calidad-modo);
    este script no la cambia: usa la que traiga la grilla que se le pase;
  - modelos: base (calendario) vs calendario + lluvia, con regresion logistica y con gradient boosting;
  - variables de lluvia: log(1+mm) de la hora, de 3, 6 y 24 horas, horas secas previas, indicador de lluvia, y
    lluvia de la hora y de 3 horas por franja horaria (la lluvia puede pesar distinto en hora pico que de madrugada);
  - intervalo de confianza de la diferencia de PR-AUC (2019) remuestreando SEMANAS completas (bootstrap por bloques),
    porque las horas de una misma semana no son independientes.
Requiere: pandas, numpy, scikit-learn, matplotlib.
"""
import argparse, os, sys, time
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score, log_loss, brier_score_loss
from sklearn.pipeline import Pipeline

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modelo_base_sin_lluvia import preparar, pipe_logit, INTER_C, ADIT_N, EXCLUIR_POR_DEFECTO, top_decil  # noqa: E402

FRANJAS = ["madrugada", "pico_am", "dia", "pico_pm", "noche"]
LLUVIA = ["ll", "ll3", "ll6", "ll24", "secas", "llueve"]
LLUVIA_X = [f"{v}_{f}" for v in ("ll", "ll3") for f in FRANJAS]
CAL_GB = ["comuna_cod", "hora", "dia_semana", "mes", "festivo", "anio_c"]


def agregar_lluvia(g):
    g = g.copy()
    g["ll"], g["ll3"] = np.log1p(g["lluvia_mm"]), np.log1p(g["lluvia_3h"])
    g["ll6"], g["ll24"] = np.log1p(g["lluvia_6h"]), np.log1p(g["lluvia_24h"])
    g["secas"] = np.log1p(g["horas_secas"])
    for f in FRANJAS:
        m = (g["franja"] == f).astype(float)
        g[f"ll_{f}"], g[f"ll3_{f}"] = g["ll"] * m, g["ll3"] * m
    return g


def pipe_gb(extra):
    pre = ColumnTransformer([("c", "passthrough", CAL_GB + extra)])
    m = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, max_leaf_nodes=31,
                                       categorical_features=[0, 1, 2, 3], random_state=0)
    return Pipeline([("pre", pre), ("m", m)])


MODELOS = {   # nombre: (constructor, columnas)
    "base_logit": (lambda: pipe_logit(INTER_C, ADIT_N), INTER_C + ADIT_N),
    "lluvia_logit": (lambda: pipe_logit(INTER_C, ADIT_N + LLUVIA), INTER_C + ADIT_N + LLUVIA),
    "lluvia_x_franja_logit": (lambda: pipe_logit(INTER_C, ADIT_N + LLUVIA + LLUVIA_X), INTER_C + ADIT_N + LLUVIA + LLUVIA_X),
    "base_gb": (lambda: pipe_gb([]), CAL_GB),
    "lluvia_gb": (lambda: pipe_gb(LLUVIA), CAL_GB + LLUVIA),
}


def metricas(y, p):
    return {"PR_AUC": average_precision_score(y, p), "ROC_AUC": roc_auc_score(y, p),
            "log_loss": log_loss(y, np.clip(p, 1e-6, 1 - 1e-6)), "Brier": brier_score_loss(y, p),
            "captura_top10%": top_decil(y, p), "prevalencia": y.mean()}


def bootstrap_semanas(te, p_base, p_llu, reps=200, seed=0):
    """Diferencia de PR-AUC (lluvia - base) remuestreando semanas completas."""
    sem = te["ts"].dt.to_period("W").astype(str).values
    idx_por_sem = [np.where(sem == s)[0] for s in np.unique(sem)]
    y = te["y"].values
    rng = np.random.default_rng(seed)
    dif = []
    for _ in range(reps):
        ix = np.concatenate([idx_por_sem[i] for i in rng.integers(0, len(idx_por_sem), len(idx_por_sem))])
        dif.append(average_precision_score(y[ix], p_llu[ix]) - average_precision_score(y[ix], p_base[ix]))
    return np.array(dif)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grilla", required=True, help="grilla_con_lluvia.csv.gz")
    ap.add_argument("--salida", default="resultados_lluvia")
    ap.add_argument("--excluir", type=int, nargs="*", default=EXCLUIR_POR_DEFECTO)
    ap.add_argument("--fin-robustez", default="2021-06-30")
    ap.add_argument("--reps", type=int, default=200, help="remuestreos del bootstrap por semanas")
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    g = pd.read_csv(a.grilla)
    g = g[~g["comuna_cod"].isin(a.excluir)]
    g = preparar(g)
    n0 = len(g)
    g = g.dropna(subset=["lluvia_mm", "lluvia_3h", "lluvia_6h", "lluvia_24h"])
    g = agregar_lluvia(g)
    print(f"Filas: {len(g)} (se quitaron {n0-len(g)} sin dato de lluvia, {1-len(g)/n0:.2%}); prevalencia: {g['y'].mean():.3f}")
    tr = g[g["anio"] <= 2018]
    cortes = {"2019 (prueba)": g[g["anio"] == 2019], "2020 (pandemia)": g[g["anio"] == 2020],
              "2021 ene-jun": g[(g["anio"] == 2021) & (g["ts"] <= pd.Timestamp(a.fin_robustez + " 23:00"))]}
    filas, pred19, ajustados = [], {}, {}
    for nombre, (mk, cols) in MODELOS.items():
        t0 = time.time()
        mod = mk().fit(tr[cols], tr["y"].values)
        ajustados[nombre] = mod
        for per, te in cortes.items():
            p = mod.predict_proba(te[cols])[:, 1]
            r = metricas(te["y"].values, p); r.update({"modelo": nombre, "periodo": per}); filas.append(r)
            if per.startswith("2019"):
                pred19[nombre] = p
        print(f"  {nombre}: listo en {time.time()-t0:.0f}s", flush=True)
    R = pd.DataFrame(filas)[["modelo", "periodo", "PR_AUC", "ROC_AUC", "log_loss", "Brier", "captura_top10%", "prevalencia"]]
    R.round(4).to_csv(f"{a.salida}/metricas.csv", index=False)
    pd.set_option("display.width", 200)
    print(R.round(4).to_string(index=False))

    # diferencia contra el base, con intervalo de confianza (2019)
    te = cortes["2019 (prueba)"].reset_index(drop=True)
    lineas = ["Diferencia de PR-AUC en 2019 (modelo con lluvia menos modelo base) e intervalo de confianza al 95 % por semanas:"]
    for llu, base in [("lluvia_logit", "base_logit"), ("lluvia_x_franja_logit", "base_logit"), ("lluvia_gb", "base_gb")]:
        d = bootstrap_semanas(te, pred19[base], pred19[llu], a.reps)
        obs = average_precision_score(te["y"], pred19[llu]) - average_precision_score(te["y"], pred19[base])
        lo, hi = np.percentile(d, [2.5, 97.5])
        lineas.append(f"  {llu} vs {base}: {obs:+.4f}  IC95 [{lo:+.4f}, {hi:+.4f}]  -> {'la lluvia aporta' if lo > 0 else 'no se distingue de cero'}")
    print("\n" + "\n".join(lineas))
    open(f"{a.salida}/diferencias_bootstrap.txt", "w", encoding="utf-8").write("\n".join(lineas))

    # coeficientes de las variables de lluvia (logistica, variables estandarizadas)
    pipe = ajustados["lluvia_x_franja_logit"]
    nombres = pipe.named_steps["pre"].get_feature_names_out()
    co = pd.Series(pipe.named_steps["m"].coef_[0], index=nombres)
    co = co[[n for n in nombres if n.startswith("n__") and n[3:] in LLUVIA + LLUVIA_X]]
    co.index = [i[3:] for i in co.index]
    co.sort_values().to_csv(f"{a.salida}/coeficientes_lluvia.csv", header=["coef_estandarizado"])
    print("\nCoeficientes de lluvia (logistica con franjas):\n" + co.round(3).to_string())

    # figura: PR-AUC por periodo
    pv = R.pivot(index="periodo", columns="modelo", values="PR_AUC")[list(MODELOS)]
    ax = pv.plot(kind="bar", figsize=(8, 4), rot=0, width=0.8)
    ax.set_ylabel("PR-AUC"); ax.set_title("Modelo base contra modelo con lluvia"); ax.legend(frameon=False, fontsize=7)
    ax.spines[["top", "right"]].set_visible(False); ax.figure.tight_layout(); ax.figure.savefig(f"{a.salida}/fig_pr_auc.png", dpi=130)
    print("\nListo. Resultados en", a.salida)


if __name__ == "__main__":
    main()
