#!/usr/bin/env python3
"""
Curvas de aprendizaje y de validacion: diagnostico de SESGO contra VARIANZA (criterio 2 de la rubrica de ML).

Uso (desde la carpeta del proyecto; antes corra 02_busqueda_hiperparametros.py):
  python 02_modelo/rubrica_ml/03_curvas_aprendizaje.py --grilla data/procesado/grilla_con_lluvia.csv.gz \
         --salida 02_modelo/rubrica_ml/resultados_curvas

Como se lee (idea central):
  - Se entrena con 2014-2017 y se valida en 2018 (2019 no se toca). "Entrenamiento" es el puntaje sobre los mismos datos
    con que se entreno; "validacion" es el puntaje sobre datos que el modelo no vio.
  - SESGO ALTO (el modelo es demasiado simple o le faltan variables): los dos puntajes son bajos y parecidos, y mas datos
    no los mueven.
  - VARIANZA ALTA (sobreajuste): el puntaje de entrenamiento es mucho mejor que el de validacion; mas datos
    o mas regularizacion acercan las dos curvas.
  - Como el 2018 tiene otra frecuencia de accidentes que los anios de entrenamiento, ademas del PR-AUC se reporta
    "veces sobre el azar" = PR-AUC / frecuencia de accidentes, que si se puede comparar entre conjuntos.
Contenido: (1) curva por tamano del entrenamiento (5 % a 100 % de las filas de 2014-2017, 3 repeticiones al azar),
(2) curva por numero de arboles del gradient boosting, (3) curva por la regularizacion C de la logistica.
"""
import argparse
import os

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, log_loss, roc_auc_score

import comun as C

FRACCIONES = [0.05, 0.1, 0.25, 0.5, 0.75, 1.0]


def puntuar(y, p):
    ap = average_precision_score(y, p)
    return {"PR_AUC": ap, "veces_sobre_azar": ap / y.mean(), "ROC_AUC": roc_auc_score(y, p),
            "log_loss": log_loss(y, np.clip(p, 1e-6, 1 - 1e-6))}


def curva_tamano(g, hp, fam, reps, semilla):
    tr, va = g[g["anio"] <= 2017].reset_index(drop=True), g[g["anio"] == 2018]
    cols, rng, filas = C.columnas(fam), np.random.default_rng(semilla), []
    for f in FRACCIONES:
        for r in range(1 if f == 1.0 else reps):
            sub = tr if f == 1.0 else tr.iloc[rng.choice(len(tr), size=int(f * len(tr)), replace=False)]
            m = C.construir(fam, **C.hp_de(hp, fam)).fit(sub[cols], sub["y"].values)
            for conj, d in [("entrenamiento", sub), ("validacion 2018", va)]:
                filas.append({"familia": fam, "fraccion": f, "filas": len(sub), "rep": r, "conjunto": conj,
                              **puntuar(d["y"].values, m.predict_proba(d[cols])[:, 1])})
        print(f"  curva de tamano {fam}: {int(f * 100)} % listo", flush=True)
    return pd.DataFrame(filas)


def curva_arboles(g, hp, fam, max_iter=500, paso=10):
    tr, va = g[g["anio"] <= 2017], g[g["anio"] == 2018]
    cols = C.columnas(fam)
    par = {**C.hp_de(hp, fam), "max_iter": max_iter, "early_stopping": False}
    m = C.construir(fam, **par).fit(tr[cols], tr["y"].values)
    sub = tr.sample(150000, random_state=0)        # submuestra para puntuar el entrenamiento mas rapido
    pre, clf = m.named_steps["pre"], m.named_steps["m"]
    Xs, Xv = pre.transform(sub[cols]), pre.transform(va[cols])
    filas = []
    for i, (ps, pv) in enumerate(zip(clf.staged_predict_proba(Xs), clf.staged_predict_proba(Xv)), start=1):
        if i == 1 or i % paso == 0:
            for conj, y, p in [("entrenamiento", sub["y"].values, ps[:, 1]), ("validacion 2018", va["y"].values, pv[:, 1])]:
                filas.append({"familia": fam, "n_arboles": i, "conjunto": conj, **puntuar(y, p)})
    return pd.DataFrame(filas)


def curva_C(g, fam, valores):
    tr, va = g[g["anio"] <= 2017], g[g["anio"] == 2018]
    cols, filas = C.columnas(fam), []
    sub = tr.sample(150000, random_state=0)
    for c_ in valores:
        m = C.construir(fam, C=c_).fit(tr[cols], tr["y"].values)
        for conj, d in [("entrenamiento", sub), ("validacion 2018", va)]:
            filas.append({"familia": fam, "C": c_, "conjunto": conj, **puntuar(d["y"].values, m.predict_proba(d[cols])[:, 1])})
        print(f"  curva de C {fam}: C={c_} listo", flush=True)
    return pd.DataFrame(filas)


def figura(salida, tam, arb, cc, fam_gb, fam_lg):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False})
    fig, ax = plt.subplots(2, 2, figsize=(12, 8.5))
    col = {"entrenamiento": "#1f5aa6", "validacion 2018": "#b3261e"}
    for k, (fam, titulo) in enumerate([(fam_lg, "Regresion logistica"), (fam_gb, "Gradient boosting")]):
        d = tam[tam["familia"] == fam]
        for conj in col:
            r = d[d["conjunto"] == conj].groupby("filas")["veces_sobre_azar"].agg(["mean", "std"]).fillna(0)
            ax[0, k].errorbar(r.index, r["mean"], yerr=r["std"], marker="o", capsize=3, color=col[conj], label=conj)
        ax[0, k].set_xscale("log"); ax[0, k].set_xlabel("filas de entrenamiento"); ax[0, k].set_ylabel("PR-AUC / frecuencia (veces sobre el azar)")
        ax[0, k].set_title(f"Curva de aprendizaje: {titulo} ({fam})", fontsize=10); ax[0, k].legend(frameon=False, fontsize=8)
    for conj in col:
        d = arb[arb["conjunto"] == conj]
        ax[1, 0].plot(d["n_arboles"], d["veces_sobre_azar"], color=col[conj], label=conj)
    ax[1, 0].set_xlabel("numero de arboles"); ax[1, 0].set_ylabel("veces sobre el azar")
    ax[1, 0].set_title(f"Curva de validacion del gradient boosting ({fam_gb})", fontsize=10); ax[1, 0].legend(frameon=False, fontsize=8)
    for conj in col:
        d = cc[cc["conjunto"] == conj]
        ax[1, 1].plot(d["C"], d["veces_sobre_azar"], "o-", color=col[conj], label=conj)
    ax[1, 1].set_xscale("log"); ax[1, 1].set_xlabel("C (menor = mas regularizacion)"); ax[1, 1].set_ylabel("veces sobre el azar")
    ax[1, 1].set_title(f"Curva de validacion de la logistica ({fam_lg})", fontsize=10); ax[1, 1].legend(frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(f"{salida}/fig_curvas_aprendizaje.png"); plt.close(fig)


def diagnostico(tam, fam):
    d = tam[tam["familia"] == fam].groupby(["fraccion", "conjunto"])["veces_sobre_azar"].mean().unstack()
    full, mid = d.loc[1.0], d.loc[0.5]
    brecha = full["entrenamiento"] - full["validacion 2018"]
    mejora = full["validacion 2018"] - mid["validacion 2018"]
    return (f"{fam}: con el 100 % de los datos el entrenamiento es {full['entrenamiento']:.3f} veces el azar y la validacion "
            f"{full['validacion 2018']:.3f} (brecha {brecha:+.3f}); pasar de 50 % a 100 % de los datos mueve la validacion {mejora:+.3f}.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grilla", required=True)
    ap.add_argument("--salida", default="resultados_curvas")
    ap.add_argument("--hp", default=os.path.join(C.AQUI, "resultados_hiperparametros"))
    ap.add_argument("--reps", type=int, default=3, help="repeticiones al azar por tamano de entrenamiento")
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    hp = C.cargar_hp(a.hp)
    g, _ = C.cargar(a.grilla)
    fam_gb, fam_lg = "gb_lluvia", hp.get("logit_final_lluvia", "logit_lluvia_franja")
    print(f"Prevalencia por anio: " + ", ".join(f"{k}: {v:.3f}" for k, v in g.groupby('anio')['y'].mean().items()))
    tam = pd.concat([curva_tamano(g, hp, fam, a.reps, 0) for fam in (fam_lg, fam_gb)], ignore_index=True)
    arb = curva_arboles(g, hp, fam_gb)
    cc = curva_C(g, fam_lg, [0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0])
    tam.round(5).to_csv(f"{a.salida}/curva_tamano.csv", index=False)
    arb.round(5).to_csv(f"{a.salida}/curva_arboles.csv", index=False)
    cc.round(5).to_csv(f"{a.salida}/curva_C_logistica.csv", index=False)
    figura(a.salida, tam, arb, cc, fam_gb, fam_lg)
    lineas = ["Diagnostico (validacion 2018; entrenamiento 2014-2017):", diagnostico(tam, fam_lg), diagnostico(tam, fam_gb)]
    v = arb[arb["conjunto"] == "validacion 2018"].sort_values("veces_sobre_azar", ascending=False).iloc[0]
    t = arb[(arb["conjunto"] == "entrenamiento") & (arb["n_arboles"] == v["n_arboles"])].iloc[0]
    lineas.append(f"{fam_gb}: la validacion es maxima con {int(v['n_arboles'])} arboles ({v['veces_sobre_azar']:.3f} veces el azar; "
                  f"entrenamiento en ese punto {t['veces_sobre_azar']:.3f}).")
    print("\n" + "\n".join(lineas))
    open(f"{a.salida}/diagnostico.txt", "w", encoding="utf-8").write("\n".join(lineas))
    print("Listo. Resultados en", a.salida)


if __name__ == "__main__":
    main()
