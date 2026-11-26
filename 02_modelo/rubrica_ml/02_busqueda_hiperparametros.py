#!/usr/bin/env python3
"""
Busqueda sistematica de hiperparametros con VALIDACION CRUZADA TEMPORAL (criterio 2 de la rubrica de ML).

Uso (desde la carpeta del proyecto):
  python 02_modelo/rubrica_ml/02_busqueda_hiperparametros.py --grilla data/procesado/grilla_con_lluvia.csv.gz \
         --salida 02_modelo/rubrica_ml/resultados_hiperparametros

Que hace, paso a paso:
  1. Validacion cruzada de ventana creciente (respeta el orden del tiempo, no mezcla el futuro con el pasado):
         entrena 2014-2015 -> valida 2016 | entrena 2014-2016 -> valida 2017 | entrena 2014-2017 -> valida 2018.
     Los anios 2019 (prueba), 2020 y 2021 NO se usan para elegir nada.
  2. Regresion logistica: prueba la fuerza de regularizacion C (cuanto menor C, mas se encogen los coeficientes).
  3. Gradient boosting: busqueda aleatoria sobre tasa de aprendizaje, hojas por arbol, minimo de filas por hoja y
     regularizacion L2; el numero de arboles tambien se elige con la validacion temporal (se mide cada tantos arboles).
  4. Se hace lo mismo con los modelos SIN lluvia y CON lluvia, con el mismo presupuesto, para que la comparacion sea justa.
  5. La mejor configuracion de cada familia es la de mayor PR-AUC promedio en los tres anios de validacion.
  6. Solo al final se entrena con 2014-2018 y se evalua UNA vez en 2019, 2020 y 2021, y se repite el intervalo de confianza
     (bootstrap por semanas) de la diferencia entre el modelo con lluvia y el base, ya con hiperparametros ajustados.
Si se interrumpe, al volver a correrlo continua donde quedo (guarda cada resultado en cv_gradient_boosting.csv / cv_logistica.csv).
"""
import argparse
import itertools
import json
import os
import time

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, log_loss

import comun as C

CHECKPOINTS = [25, 50, 100, 150, 200, 300]       # numero de arboles que se evalua en cada ajuste
ESPACIO_GB = {"learning_rate": [0.03, 0.06, 0.1, 0.2],
              "max_leaf_nodes": [8, 15, 31, 63],
              "min_samples_leaf": [20, 100, 400, 1000],
              "l2_regularization": [0.0, 1.0, 10.0]}
VALORES_C = [0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0]
FAMILIAS_LOGIT = ["logit_base", "logit_lluvia", "logit_lluvia_franja"]
FAMILIAS_GB = ["gb_base", "gb_lluvia"]


def configuraciones_gb(n, semilla):
    """n combinaciones distintas elegidas al azar del espacio (busqueda aleatoria), mas la configuracion actual del proyecto."""
    todas = [dict(zip(ESPACIO_GB, v)) for v in itertools.product(*ESPACIO_GB.values())]
    rng = np.random.default_rng(semilla)
    elegidas = [todas[i] for i in rng.choice(len(todas), size=n, replace=False)]
    actual = {"learning_rate": 0.08, "max_leaf_nodes": 31, "min_samples_leaf": 20, "l2_regularization": 0.0}
    return [("actual", actual)] + [(f"c{i + 1:02d}", p) for i, p in enumerate(elegidas)]


def leer(ruta, claves):
    if os.path.exists(ruta):
        d = pd.read_csv(ruta)
        return d, set(map(tuple, d[claves].astype(str).values))
    return pd.DataFrame(), set()


def agregar(ruta, filas):
    pd.DataFrame(filas).to_csv(ruta, mode="a", header=not os.path.exists(ruta), index=False)


def cv_logistica(g, salida):
    ruta = f"{salida}/cv_logistica.csv"
    _, hechas = leer(ruta, ["familia", "C", "fold"])
    for fam in FAMILIAS_LOGIT:
        for Cc in VALORES_C:
            for ult, val in C.FOLDS_CV:
                if (fam, str(Cc), str(val)) in hechas:
                    continue
                t0 = time.time()
                tr, va = g[g["anio"] <= ult], g[g["anio"] == val]
                m = C.construir(fam, C=Cc).fit(tr[C.columnas(fam)], tr["y"].values)
                p = m.predict_proba(va[C.columnas(fam)])[:, 1]
                agregar(ruta, [{"familia": fam, "C": Cc, "fold": val, "PR_AUC": average_precision_score(va["y"], p),
                                "log_loss": log_loss(va["y"], np.clip(p, 1e-6, 1 - 1e-6)), "prevalencia": va["y"].mean()}])
                print(f"  {fam} C={Cc} valida {val}: {time.time() - t0:.0f}s", flush=True)


def cv_gb(g, salida, n_config, semilla):
    ruta = f"{salida}/cv_gradient_boosting.csv"
    _, hechas = leer(ruta, ["familia", "config", "fold", "n_arboles"])
    configs = configuraciones_gb(n_config, semilla)
    for fam in FAMILIAS_GB:
        cols = C.columnas(fam)
        for nombre, par in configs:
            for ult, val in C.FOLDS_CV:
                if (fam, nombre, str(val), str(CHECKPOINTS[0])) in hechas:
                    continue
                t0 = time.time()
                tr, va = g[g["anio"] <= ult], g[g["anio"] == val]
                mod = C.construir(fam, max_iter=max(CHECKPOINTS), early_stopping=False, **par)
                mod.fit(tr[cols], tr["y"].values)
                Xva = mod.named_steps["pre"].transform(va[cols])
                filas = []
                for i, p in enumerate(mod.named_steps["m"].staged_predict_proba(Xva), start=1):
                    if i in CHECKPOINTS:
                        p1 = p[:, 1]
                        filas.append({"familia": fam, "config": nombre, **par, "fold": val, "n_arboles": i,
                                      "PR_AUC": average_precision_score(va["y"], p1),
                                      "log_loss": log_loss(va["y"], np.clip(p1, 1e-6, 1 - 1e-6)),
                                      "prevalencia": va["y"].mean()})
                agregar(ruta, filas)
                print(f"  {fam} {nombre} {par} valida {val}: {time.time() - t0:.0f}s", flush=True)


def elegir(salida):
    """Mejor configuracion de cada familia: mayor PR-AUC promedio en los tres anios de validacion."""
    lg = pd.read_csv(f"{salida}/cv_logistica.csv")
    gb = pd.read_csv(f"{salida}/cv_gradient_boosting.csv")
    r_lg = lg.groupby(["familia", "C"]).agg(PR_AUC_medio=("PR_AUC", "mean"), PR_AUC_desv=("PR_AUC", "std"),
                                            log_loss_medio=("log_loss", "mean")).reset_index()
    llaves = ["familia", "config", "n_arboles", "learning_rate", "max_leaf_nodes", "min_samples_leaf", "l2_regularization"]
    r_gb = gb.groupby(llaves).agg(PR_AUC_medio=("PR_AUC", "mean"), PR_AUC_desv=("PR_AUC", "std"),
                                  log_loss_medio=("log_loss", "mean")).reset_index()
    r_lg.sort_values(["familia", "PR_AUC_medio"], ascending=[True, False]).round(5).to_csv(f"{salida}/resumen_cv_logistica.csv", index=False)
    r_gb.sort_values(["familia", "PR_AUC_medio"], ascending=[True, False]).round(5).to_csv(f"{salida}/resumen_cv_gradient_boosting.csv", index=False)
    mejores = {}
    for fam in FAMILIAS_LOGIT:
        f = r_lg[r_lg["familia"] == fam].sort_values("PR_AUC_medio", ascending=False).iloc[0]
        mejores[fam] = {"C": float(f["C"]), "cv_pr_auc": round(float(f["PR_AUC_medio"]), 5), "cv_std": round(float(f["PR_AUC_desv"]), 5)}
    for fam in FAMILIAS_GB:
        f = r_gb[r_gb["familia"] == fam].sort_values("PR_AUC_medio", ascending=False).iloc[0]
        mejores[fam] = {"learning_rate": float(f["learning_rate"]), "max_leaf_nodes": int(f["max_leaf_nodes"]),
                        "min_samples_leaf": int(f["min_samples_leaf"]), "l2_regularization": float(f["l2_regularization"]),
                        "max_iter": int(f["n_arboles"]), "early_stopping": False,
                        "cv_pr_auc": round(float(f["PR_AUC_medio"]), 5), "cv_std": round(float(f["PR_AUC_desv"]), 5)}
    # modelo final CON lluvia: el de mayor PR-AUC en la validacion cruzada (NO en la prueba 2019)
    cand = {k: mejores[k]["cv_pr_auc"] for k in ["logit_lluvia", "logit_lluvia_franja", "gb_lluvia"]}
    fin = max(cand, key=cand.get)
    mejores["modelo_final_lluvia"] = fin
    mejores["modelo_final_base"] = "gb_base" if fin.startswith("gb") else "logit_base"
    json.dump(mejores, open(f"{salida}/mejores_hiperparametros.json", "w", encoding="utf-8"), indent=2)
    return mejores, r_lg, r_gb


def referencia_actual(g, salida):
    """PR-AUC en la validacion cruzada de la configuracion que ya usaba el proyecto (gradient boosting con parada temprana)."""
    ruta = f"{salida}/cv_referencia_actual.csv"
    if os.path.exists(ruta):
        return pd.read_csv(ruta)
    filas = []
    for fam in ["gb_base", "gb_lluvia", "logit_base", "logit_lluvia", "logit_lluvia_franja"]:
        for ult, val in C.FOLDS_CV:
            tr, va = g[g["anio"] <= ult], g[g["anio"] == val]
            m = C.construir(fam).fit(tr[C.columnas(fam)], tr["y"].values)
            p = m.predict_proba(va[C.columnas(fam)])[:, 1]
            filas.append({"familia": fam, "fold": val, "PR_AUC": average_precision_score(va["y"], p)})
    d = pd.DataFrame(filas)
    d.to_csv(ruta, index=False)
    return d


def evaluar_final(g, hp, salida, reps):
    """Entrena con 2014-2018 y evalua una sola vez: configuracion del proyecto contra configuracion ajustada."""
    c = C.partir(g)
    filas, p19 = [], {}
    hp_actual = {"logit_base": {"C": 1.0}, "logit_lluvia": {"C": 1.0}, "logit_lluvia_franja": {"C": 1.0},
                 "gb_base": dict(C.HP_ACTUAL["gb"]), "gb_lluvia": dict(C.HP_ACTUAL["gb"])}
    for etiqueta, hps in [("actual", hp_actual), ("ajustado", hp)]:
        for fam in FAMILIAS_LOGIT + FAMILIAS_GB:
            t0 = time.time()
            mod = C.ajustar(fam, c["tr"], hps)
            for per, te in c["pruebas"].items():
                p = C.predecir(mod, fam, te)
                r = C.L.metricas(te["y"].values, p)
                r.update({"configuracion": etiqueta, "modelo": fam, "periodo": per})
                filas.append(r)
                if per.startswith("2019"):
                    p19[(etiqueta, fam)] = p
            print(f"  final {etiqueta} {fam}: {time.time() - t0:.0f}s", flush=True)
    R = pd.DataFrame(filas)[["configuracion", "modelo", "periodo", "PR_AUC", "ROC_AUC", "log_loss", "Brier", "captura_top10%", "prevalencia"]]
    R.round(4).to_csv(f"{salida}/resultado_final_actual_vs_ajustado.csv", index=False)
    te = c["pruebas"]["2019 (prueba)"].reset_index(drop=True)
    lineas = ["Diferencia de PR-AUC en 2019 (modelo con lluvia menos modelo base), IC 95 % por semanas (bootstrap):"]
    for etiqueta in ["actual", "ajustado"]:
        for llu, base in [("logit_lluvia", "logit_base"), ("logit_lluvia_franja", "logit_base"), ("gb_lluvia", "gb_base")]:
            pl, pb = p19[(etiqueta, llu)], p19[(etiqueta, base)]
            d = C.L.bootstrap_semanas(te, pb, pl, reps)
            obs = average_precision_score(te["y"], pl) - average_precision_score(te["y"], pb)
            lo, hi = np.percentile(d, [2.5, 97.5])
            lineas.append(f"  [{etiqueta}] {llu} vs {base}: {obs:+.4f}  IC95 [{lo:+.4f}, {hi:+.4f}]  -> "
                          f"{'la lluvia aporta' if lo > 0 else 'no se distingue de cero'}")
    open(f"{salida}/diferencias_bootstrap_ajustado.txt", "w", encoding="utf-8").write("\n".join(lineas))
    print("\n".join(lineas))
    return R


def figura(salida, r_lg, r_gb, mejores=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False})
    fig, ax = plt.subplots(1, 2, figsize=(12.5, 4.8))
    ruido = float(r_lg["PR_AUC_desv"].mean())  # cuanto cambia el PR-AUC de un anio de validacion a otro
    rango_lg = 0.0
    for fam, col in zip(FAMILIAS_LOGIT, ["#999", "#1f5aa6", "#0b7a3b"]):
        d = r_lg[r_lg["familia"] == fam].sort_values("C")
        ax[0].plot(d["C"], d["PR_AUC_medio"], marker="o", color=col, label=fam)
        mejor = d.loc[d["PR_AUC_medio"].idxmax()]
        if mejores and fam in mejores:
            mejor = d.iloc[(d["C"] - mejores[fam]["C"]).abs().values.argmin()]
        ax[0].scatter([mejor["C"]], [mejor["PR_AUC_medio"]], s=170, facecolors="none", edgecolors="black", zorder=5)
        rango_lg = max(rango_lg, float(d["PR_AUC_medio"].max() - d["PR_AUC_medio"].min()))
    ax[0].scatter([], [], s=110, facecolors="none", edgecolors="black", label="C elegido")
    ax[0].set_xscale("log"); ax[0].set_xlabel("C (regularizacion; menor = mas encogimiento)"); ax[0].set_ylabel("PR-AUC promedio de validacion")
    ax[0].set_title("Regresion logistica: efecto de C", fontsize=11); ax[0].legend(frameon=False, fontsize=8, loc="center right")
    ax[0].text(0.02, 0.03, f"Dentro de cada familia, todas las C quedan a menos de {rango_lg:.4f}\n"
               f"entre si; de un anio de validacion a otro el PR-AUC cambia +-{ruido:.3f}.", transform=ax[0].transAxes, fontsize=8, va="bottom")
    rango_gb = 0.0
    for fam, col in zip(FAMILIAS_GB, ["#999", "#b3261e"]):
        d = (r_gb[r_gb["familia"] == fam].sort_values("PR_AUC_medio", ascending=False)
             .drop_duplicates("config").reset_index(drop=True))
        ax[1].plot(range(1, len(d) + 1), d["PR_AUC_medio"].values, "o-", color=col, label=fam)
        orig = d.index[d["config"] == "actual"]
        if len(orig):
            ax[1].scatter([orig[0] + 1], [d.loc[orig[0], "PR_AUC_medio"]], s=170, facecolors="none", edgecolors="black", zorder=5)
        rango_gb = max(rango_gb, float(d["PR_AUC_medio"].max() - d["PR_AUC_medio"].min()))
    ax[1].scatter([], [], s=110, facecolors="none", edgecolors="black", label="configuracion original del proyecto")
    ax[1].set_xlabel("configuraciones probadas (de mejor a peor)"); ax[1].set_ylabel("PR-AUC promedio de validacion")
    ax[1].set_title("Gradient boosting: 15 configuraciones", fontsize=11); ax[1].legend(frameon=False, fontsize=8, loc="center right")
    ax[1].text(0.02, 0.03, f"Entre la mejor y la peor configuracion hay menos de {rango_gb + 0.0005:.3f};\n"
               f"de un anio de validacion a otro el PR-AUC cambia +-{ruido:.3f}.", transform=ax[1].transAxes, fontsize=8, va="bottom")
    fig.tight_layout(); fig.savefig(f"{salida}/fig_busqueda_hiperparametros.png"); plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grilla", required=True)
    ap.add_argument("--salida", default="resultados_hiperparametros")
    ap.add_argument("--n-config", type=int, default=14, help="configuraciones aleatorias de gradient boosting (ademas de la actual)")
    ap.add_argument("--semilla", type=int, default=0)
    ap.add_argument("--reps", type=int, default=200, help="remuestreos del bootstrap por semanas")
    ap.add_argument("--solo-busqueda", action="store_true", help="no entrena el modelo final ni hace el bootstrap")
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    g, n0 = C.cargar(a.grilla)
    print(f"Filas: {len(g)} (se quitaron {n0 - len(g)} sin dato de lluvia); prevalencia {g['y'].mean():.3f}", flush=True)
    print("Regresion logistica (validacion cruzada temporal)...", flush=True)
    cv_logistica(g, a.salida)
    print("Gradient boosting (busqueda aleatoria, validacion cruzada temporal)...", flush=True)
    cv_gb(g, a.salida, a.n_config, a.semilla)
    mejores, r_lg, r_gb = elegir(a.salida)
    ref = referencia_actual(g, a.salida)
    print("\nMejores hiperparametros por familia (promedio de validacion):")
    for k, v in mejores.items():
        print(" ", k, v)
    print("\nReferencia: PR-AUC promedio de validacion con la configuracion actual del proyecto:")
    print(ref.groupby("familia")["PR_AUC"].mean().round(5).to_string())
    figura(a.salida, r_lg, r_gb, mejores)
    if not a.solo_busqueda:
        print("\nEvaluacion final (entrena 2014-2018, prueba 2019/2020/2021)...", flush=True)
        R = evaluar_final(g, {k: v for k, v in mejores.items()}, a.salida, a.reps)
        pd.set_option("display.width", 220)
        print(R[R["periodo"].str.startswith("2019")].round(4).to_string(index=False))
    print("\nListo. Resultados en", a.salida)


if __name__ == "__main__":
    main()
