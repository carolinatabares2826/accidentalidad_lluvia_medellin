#!/usr/bin/env python3
"""
Casos concretos: el modelo final sobre horas reales de 2019, explicado (criterio 3 de la rubrica de ML).

Uso (desde la carpeta del proyecto; antes corra 02_busqueda_hiperparametros.py):
  python 02_modelo/rubrica_ml/05_casos_concretos.py --grilla data/procesado/grilla_con_lluvia.csv.gz \
         --salida 02_modelo/rubrica_ml/resultados_casos

Que produce:
  - 4 casos reales elegidos por REGLA (no a dedo), todos de 2019, el anio de prueba:
      A. acierto: hubo accidente y el modelo lo habia marcado (y estaba lloviendo);
      B. falsa alarma: el modelo dio una probabilidad muy alta y no hubo accidente;
      C. accidente no previsto: hubo accidente en una hora que el modelo veia de bajo riesgo;
      D. la hora en que la lluvia mas cambio la prediccion.
  - Para cada caso: la probabilidad del modelo sin lluvia, del modelo final y de la regresion logistica con lluvia, y una
    DESCOMPOSICION de la logistica: cuanto sube o baja cada grupo de variables las probabilidades frente a una hora
    tipica (se expresa como "veces las probabilidades de una hora tipica", o razon de odds).
  - La lista de riesgo de un dia: las 10 horas-comuna que el modelo pondria primero ese dia y que paso en realidad.
La explicacion usa la regresion logistica porque se puede descomponer exactamente; sus predicciones y las del modelo
final estan muy correlacionadas (se imprime la correlacion).
"""
import argparse
import os

import numpy as np
import pandas as pd

import comun as C

GRUPOS = {"Hora del dia": ["hora_c", "hora_x_tipo"], "Dia de la semana": ["dia"], "Comuna": ["comuna", "comuna_x_franja", "comuna_x_tipo"],
          "Mes": ["mes_c"], "Festivo": ["festivo"], "Tendencia por anio": ["anio_c"],
          "Lluvia": C.L.LLUVIA + C.L.LLUVIA_X}
DIAS = {0: "lunes", 1: "martes", 2: "miercoles", 3: "jueves", 4: "viernes", 5: "sabado", 6: "domingo"}


def grupo_de(nombre, cats):
    if nombre.startswith("n__"):
        v = nombre[3:]
    else:
        base = nombre[3:]
        v = next((c for c in sorted(cats, key=len, reverse=True) if base.startswith(c + "_")), base)
    for g, vs in GRUPOS.items():
        if v in vs:
            return g
    return "otro"


def descomponer(pipe, fam, X_ref, X_cas):
    """Contribucion de cada grupo de variables al log-odds, frente al promedio de la hora tipica (X_ref)."""
    pre, lr = pipe.named_steps["pre"], pipe.named_steps["m"]
    nombres = pre.get_feature_names_out()
    cats = C.FAMILIAS[fam]["cats"]
    grupos = np.array([grupo_de(n, cats) for n in nombres])
    coef = lr.coef_[0]
    Mr, Mc = pre.transform(X_ref), pre.transform(X_cas)
    base_logit = float(lr.intercept_[0])
    desv, tot_ref = {}, 0.0
    for g in GRUPOS:
        idx = np.where(grupos == g)[0]
        media = float(np.asarray(Mr[:, idx].mean(axis=0)).ravel() @ coef[idx])
        cas = np.asarray(Mc[:, idx] @ coef[idx]).ravel()
        desv[g] = cas - media
        tot_ref += media
    return base_logit + tot_ref, pd.DataFrame(desv)      # (log-odds de la hora tipica, desviaciones por caso)


def sig(x):
    return 1 / (1 + np.exp(-x))


def describir(fila, desv, p_tipica):
    d = desv.sort_values(key=abs, ascending=False)
    sube = [f"{g} (x{np.exp(v):.2f})" for g, v in d.items() if v > 0.03][:3]
    baja = [f"{g} (x{np.exp(v):.2f})" for g, v in d.items() if v < -0.03][:3]
    t = (f"Probabilidad del modelo final: {fila['p_final']:.1%}; del modelo sin lluvia: {fila['p_base']:.1%}; "
         f"de una hora-comuna tipica del anio: {p_tipica:.1%}. ")
    t += ("Lo que mas sube el riesgo: " + ", ".join(sube) + ". ") if sube else ""
    t += ("Lo que mas lo baja: " + ", ".join(baja) + ". ") if baja else ""
    return t


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grilla", required=True)
    ap.add_argument("--salida", default="resultados_casos")
    ap.add_argument("--hp", default=os.path.join(C.AQUI, "resultados_hiperparametros"))
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    hp = C.cargar_hp(a.hp)
    g, _ = C.cargar(a.grilla)
    c = C.partir(g)
    fin, base = hp["modelo_final_lluvia"], hp["modelo_final_base"]
    fam_lg, fam_lb = "logit_lluvia_franja", "logit_base"
    m_fin, m_base = C.ajustar(fin, c["tr"], hp), C.ajustar(base, c["tr"], hp)
    m_lg, m_lb = C.ajustar(fam_lg, c["tr"], hp), C.ajustar(fam_lb, c["tr"], hp)
    umbral = C.umbral(fin, hp, c)
    te = c["pruebas"]["2019 (prueba)"].copy().reset_index(drop=True)
    te["p_final"], te["p_base"] = C.predecir(m_fin, fin, te), C.predecir(m_base, base, te)
    te["p_logit"], te["p_logit_base"] = C.predecir(m_lg, fam_lg, te), C.predecir(m_lb, fam_lb, te)
    te["comuna_nombre"] = te["comuna_cod"].map(C.NOMBRES_COMUNA)
    print(f"Modelo final: {fin}; explicacion con {fam_lg}. Correlacion de las probabilidades (final vs logistica con lluvia): "
          f"{np.corrcoef(te['p_final'], te['p_logit'])[0, 1]:.3f}")
    print(f"Umbral del proyecto: {umbral:.3f}; probabilidad promedio 2019: {te['p_final'].mean():.3f}")

    y, p = te["y"].values, te["p_final"].values
    q90 = np.quantile(p, 0.90)
    # A. acierto con lluvia, representativo: mediana de la probabilidad entre los accidentes marcados (top 10 %) con lluvia
    A = te[(y == 1) & (te["p_final"] >= q90) & (te["lluvia_mm"] > 0)]
    A = A.iloc[[int((A["p_final"].rank(method="first") - 0.5 * len(A)).abs().values.argmin())]]
    # B. falsa alarma representativa: mediana de la probabilidad entre las horas sin accidente del 1 % de mayor riesgo
    top1 = te[(y == 0) & (te["p_final"] >= np.quantile(p, 0.99))]
    B_ = top1.iloc[[int((top1["p_final"].rank(method="first") - 0.5 * len(top1)).abs().values.argmin())]]
    # C. accidente no previsto: mediana entre los accidentes cuya probabilidad esta en el 25 % mas bajo de los accidentes
    acc = te[y == 1]
    baja = acc[acc["p_final"] <= acc["p_final"].quantile(0.25)]
    C_ = baja.iloc[[int((baja["p_final"].rank(method="first") - 0.5 * len(baja)).abs().values.argmin())]]
    # D. mayor cambio por la lluvia (logistica con lluvia contra logistica sin lluvia)
    D = te.iloc[[int((te["p_logit"] - te["p_logit_base"]).abs().values.argmax())]]
    casos = {"A. Acierto (accidente que el modelo habia marcado, con lluvia)": A, "B. Falsa alarma (riesgo muy alto y no paso nada)": B_,
             "C. Accidente no previsto (hora que parecia de bajo riesgo)": C_, "D. La hora en que la lluvia mas cambio la prediccion": D}
    X_cas = pd.concat(list(casos.values()))
    log_tip, desv = descomponer(m_lg, fam_lg, te[C.columnas(fam_lg)], X_cas[C.columnas(fam_lg)])
    p_tip = float(sig(log_tip))
    print(f"Probabilidad de la hora-comuna tipica segun la logistica (promedio de log-odds): {p_tip:.3f}")

    filas, textos = [], []
    for i, (etiqueta, d) in enumerate(casos.items()):
        f = d.iloc[0]
        dv = desv.iloc[i]
        dv.index = list(GRUPOS)
        r = {"caso": etiqueta, "fecha": f["ts"].strftime("%Y-%m-%d"), "dia": DIAS[int(f["dia_semana"])], "hora": f"{int(f['hora']):02d}:00",
             "comuna": f["comuna_nombre"], "tipo_dia": f["tipo_dia"], "festivo": int(f["festivo"]), "lluvia_mm_hora": f["lluvia_mm"],
             "lluvia_3h": f["lluvia_3h"], "lluvia_24h": f["lluvia_24h"], "horas_secas_previas": f["horas_secas"],
             "paso_accidente": int(f["y"]), "n_accidentes": int(f["n_accidentes"]), "p_modelo_final": f["p_final"], "p_modelo_sin_lluvia": f["p_base"],
             "p_logistica_con_lluvia": f["p_logit"], "p_logistica_sin_lluvia": f["p_logit_base"], "marcada_con_umbral": bool(f["p_final"] >= umbral)}
        for gname, v in dv.items():
            r[f"efecto_{gname}_veces_odds"] = float(np.exp(v))
        filas.append(r)
        txt = (f"{etiqueta}\n  {r['dia']} {r['fecha']} a las {r['hora']}, comuna {r['comuna']} ({r['tipo_dia']}). Lluvia: {f['lluvia_mm']:.2f} mm esta hora, "
               f"{f['lluvia_3h']:.2f} mm en 3 h, {f['lluvia_24h']:.2f} mm en 24 h, {int(f['horas_secas'])} horas secas antes. "
               f"{'Hubo accidente.' if f['y'] == 1 else 'No hubo accidente.'}\n  " + describir(f, dv, p_tip) +
               f"\n  Efecto de la lluvia sobre las probabilidades (logistica): x{np.exp(dv['Lluvia']):.2f}")
        textos.append(txt)
    pd.DataFrame(filas).round(4).to_csv(f"{a.salida}/casos_concretos.csv", index=False)

    # contexto: que tan tipico es el efecto de la lluvia (el caso D es el extremo por construccion)
    def logit_(q):
        q = np.clip(np.asarray(q, dtype=float), 1e-9, 1 - 1e-9)
        return np.log(q / (1 - q))
    con = te[te["lluvia_mm"] > 0]
    razon = np.exp(logit_(con["p_logit"].values) - logit_(con["p_logit_base"].values))
    textos.append("CONTEXTO DEL CASO D\n  El caso D es el extremo por construccion. En las "
                  f"{len(con):,} horas-comuna de 2019 con lluvia en la hora, la lluvia cambia las probabilidades de la logistica "
                  f"(frente a la logistica sin lluvia) en una mediana de x{np.median(razon):.2f}; el 90 % de esas horas queda entre "
                  f"x{np.quantile(razon, 0.05):.2f} y x{np.quantile(razon, 0.95):.2f}; el maximo es x{razon.max():.2f}.")

    # lista de riesgo de un dia: el dia laboral de 2019 con mas horas-comuna con lluvia
    lab = te[(te["tipo_dia"] == "laboral")]
    dia = lab.groupby(lab["ts"].dt.normalize())["llueve"].sum().idxmax()
    dd = te[te["ts"].dt.normalize() == dia].sort_values("p_final", ascending=False).reset_index(drop=True)
    k = int(round(0.10 * len(dd)))
    top = dd.head(10)[["hora", "comuna_nombre", "lluvia_mm", "p_base", "p_final", "y", "n_accidentes"]].copy()
    top["hora"] = top["hora"].astype(int).map(lambda h: f"{h:02d}:00")
    top.columns = ["hora", "comuna", "lluvia_mm", "prob_sin_lluvia", "prob_modelo_final", "hubo_accidente", "n_accidentes"]
    top.round(3).to_csv(f"{a.salida}/lista_de_riesgo_del_dia.csv", index=False)
    cap = int(dd.head(k)["y"].sum())
    resumen_dia = (f"Dia elegido por regla (el dia laboral de 2019 con mas horas-comuna con lluvia): {DIAS[dia.dayofweek]} {dia.date()}. "
                   f"Ese dia hubo {len(dd)} horas-comuna, {int(dd['y'].sum())} con accidente. Se marcan las {k} de mayor riesgo (10 %): "
                   f"{cap} tuvieron accidente ({cap / max(dd['y'].sum(), 1):.0%} de las horas con accidente del dia; al azar se esperaria 10 %).")
    textos.append("\nLISTA DE RIESGO DE UN DIA\n  " + resumen_dia + "\n" + top.round(3).to_string(index=False))
    print("\n\n".join(textos))
    open(f"{a.salida}/casos_concretos.txt", "w", encoding="utf-8").write("\n\n".join(textos))

    figura(a.salida, casos, desv, filas)
    print("\nListo. Resultados en", a.salida)


def figura(salida, casos, desv, filas):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False})
    fig, ax = plt.subplots(2, 2, figsize=(12.5, 7.5))
    for i, (etiqueta, d) in enumerate(casos.items()):
        a_ = ax.ravel()[i]
        v = desv.iloc[i]
        v.index = list(GRUPOS)
        v = v.sort_values()
        a_.barh(v.index, np.exp(v.values), left=0, color=["#0b7a3b" if x < 0 else "#b3261e" for x in v.values])
        a_.axvline(1, color="k", lw=0.8)
        r = filas[i]
        a_.set_title(f"{etiqueta}\n{r['dia']} {r['fecha']} {r['hora']}, {r['comuna']}: {r['p_modelo_final']:.0%}", fontsize=8.5)
        a_.set_xlabel("efecto sobre las probabilidades (1 = una hora tipica)", fontsize=8)
    fig.tight_layout(); fig.savefig(f"{salida}/fig_casos.png"); plt.close(fig)


if __name__ == "__main__":
    main()
