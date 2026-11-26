#!/usr/bin/env python3
"""
Impacto de negocio con supuestos explicitos y comparacion contra la situacion sin modelo (criterio 3 de la rubrica de ML).

Uso (desde la carpeta del proyecto; antes corra 02_busqueda_hiperparametros.py):
  python 02_modelo/rubrica_ml/04_impacto_negocio.py --grilla data/procesado/grilla_con_lluvia.csv.gz \
         --salida 02_modelo/rubrica_ml/resultados_negocio
  (opcional) --costo-accidente 15000000 --costo-hora-vigilancia 80000   <- SOLO si el equipo tiene cifras con fuente

La decision que se apoya:
  Una autoridad de transito tiene recursos para vigilar o intervenir solo una parte de las horas-comuna (agentes,
  retenes, campañas). El modelo ordena las horas-comuna de mayor a menor riesgo y se vigilan las primeras.

SUPUESTOS (escribalos en el informe):
  S1. Hay recursos para vigilar una fraccion K de las horas-comuna de cada periodo (K = 5, 10, 20 o 30 %).
  S2. Una hora-comuna queda "cubierta" si fue elegida de antemano; el accidente se "captura" si ocurre en una hora cubierta.
  S3. Los modelos se entrenan solo con anios anteriores (hasta 2018) y se miden en 2019 (y 2020-2021 como robustez):
      el modelo no ve el futuro.
  S4. La alternativa actual se aproxima con la TABLA HISTORICA (riesgo promedio por comuna, hora y tipo de dia), que es lo
      que haria un funcionario con experiencia usando su historial. El AZAR es el piso (vigilar al azar).
  S5. Este proyecto NO mide cuantos accidentes evita la vigilancia. Los escenarios de "accidentes evitados" usan un efecto
      HIPOTETICO e (por ejemplo 5 %, 10 %, 20 % de los accidentes de las horas cubiertas) que es un SUPUESTO, no un resultado.
  S6. No se asignan costos en dinero salvo que se pasen por linea de comandos con su fuente.
"""
import argparse
import os

import numpy as np
import pandas as pd

import comun as C

KS = [0.05, 0.10, 0.20, 0.30]
OBJETIVOS = [0.30, 0.50]
EFECTOS = [0.05, 0.10, 0.20]


def orden_por_riesgo(score, rng):
    """Orden de mayor a menor riesgo; los empates (la tabla historica tiene muchos) se rompen al azar."""
    return np.lexsort((rng.random(len(score)), -score))


def acumulado(orden, valor):
    return np.cumsum(valor[orden]) / valor.sum()


def cobertura_en(cum, k):
    return float(cum[max(int(round(k * len(cum))) - 1, 0)])


def pct_para_cubrir(cum, objetivo):
    return float((np.searchsorted(cum, objetivo) + 1) / len(cum))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grilla", required=True)
    ap.add_argument("--salida", default="resultados_negocio")
    ap.add_argument("--hp", default=os.path.join(C.AQUI, "resultados_hiperparametros"))
    ap.add_argument("--costo-accidente", type=float, default=None, help="costo medio de un accidente (solo si tiene fuente)")
    ap.add_argument("--costo-hora-vigilancia", type=float, default=None, help="costo de vigilar una hora-comuna (solo si tiene fuente)")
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
    rng = np.random.default_rng(0)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)

    metodos = {"azar": None, "tabla historica (alternativa actual)": "p_tabla", "modelo base (sin lluvia)": "p_base",
               "modelo final (con lluvia)": "p_final"}
    filas_k, filas_obj, curvas = [], [], {}
    pruebas = {}
    for per, te in c["pruebas"].items():
        te = te.copy().reset_index(drop=True)
        te["p_final"], te["p_base"] = C.predecir(m_fin, fin, te), C.predecir(m_base, base, te)
        te["p_tabla"] = C.B.predecir(tabla, te)
        pruebas[per] = te
        y, n_acc = te["y"].values.astype(float), te["n_accidentes"].values.astype(float)
        for nombre, col in metodos.items():
            orden = rng.permutation(len(te)) if col is None else orden_por_riesgo(te[col].values, rng)
            cy, ca = acumulado(orden, y), acumulado(orden, n_acc)
            if per.startswith("2019"):
                curvas[nombre] = (cy, ca)
            for k in KS:
                filas_k.append({"periodo": per, "metodo": nombre, "pct_horas_vigiladas": k, "cobertura_horas_con_accidente": cobertura_en(cy, k),
                                "cobertura_accidentes": cobertura_en(ca, k), "veces_mejor_que_azar": cobertura_en(cy, k) / k})
            for ob in OBJETIVOS:
                filas_obj.append({"periodo": per, "metodo": nombre, "objetivo_cobertura": ob, "pct_horas_a_vigilar": pct_para_cubrir(cy, ob)})
    T = pd.DataFrame(filas_k)
    O = pd.DataFrame(filas_obj)
    T.round(4).to_csv(f"{a.salida}/cobertura_por_pct_vigilado.csv", index=False)
    O.round(4).to_csv(f"{a.salida}/horas_a_vigilar_para_cubrir.csv", index=False)
    print("\n=== Cobertura de las horas con accidente segun el % de horas vigiladas ===")
    print(T.pivot_table(index=["periodo", "pct_horas_vigiladas"], columns="metodo", values="cobertura_horas_con_accidente").round(3).to_string())
    print("\n=== % de horas que hay que vigilar para cubrir 30 % y 50 % de las horas con accidente ===")
    print(O.pivot_table(index=["periodo", "objetivo_cobertura"], columns="metodo", values="pct_horas_a_vigilar").round(3).to_string())

    # traduccion a "por dia" (2019)
    te = pruebas["2019 (prueba)"]
    dias = te["ts"].dt.normalize().nunique()
    filas_dia = te.shape[0] / dias
    acc_dia = te["y"].sum() / dias
    print(f"\n2019: {filas_dia:.0f} horas-comuna por dia, {acc_dia:.1f} de ellas con accidente (promedio diario)")
    por_dia = []
    for nombre, (cy, ca) in curvas.items():
        for k in KS:
            por_dia.append({"metodo": nombre, "pct_horas_vigiladas": k, "horas_vigiladas_por_dia": k * filas_dia,
                            "horas_con_accidente_cubiertas_por_dia": cobertura_en(cy, k) * acc_dia})
    D = pd.DataFrame(por_dia)
    D.round(2).to_csv(f"{a.salida}/traduccion_por_dia_2019.csv", index=False)
    print(D[D["pct_horas_vigiladas"] == 0.10].round(2).to_string(index=False))

    # que tan estable es el resultado dia a dia (2019): del 10 % de horas elegidas por dia, que % de las horas con accidente de ese dia cae ahi
    diarios = {n: [] for n in ["tabla historica (alternativa actual)", "modelo base (sin lluvia)", "modelo final (con lluvia)", "azar"]}
    for fecha, d in te.groupby(te["ts"].dt.normalize()):
        if d["y"].sum() == 0:
            continue
        k = max(int(round(0.10 * len(d))), 1)
        for nombre in diarios:
            col = metodos[nombre]
            o = rng.permutation(len(d)) if col is None else orden_por_riesgo(d[col].values, rng)
            diarios[nombre].append(d["y"].values[o[:k]].sum() / d["y"].sum())
    ED = pd.DataFrame({n: pd.Series(v).describe(percentiles=[.25, .5, .75]) for n, v in diarios.items()}).T
    ED.round(3).to_csv(f"{a.salida}/estabilidad_diaria_2019_top10.csv")
    print("\n=== Por dia (2019): % de las horas con accidente del dia que caen en el 10 % de horas elegidas ese dia ===")
    print(ED[["mean", "25%", "50%", "75%", "min", "max"]].round(3).to_string())

    # umbrales: cuantas alertas, cuantas aciertan
    y, p = te["y"].values, te["p_final"].values
    umbrales = sorted(set([round(umbral, 3), 0.10, 0.15, 0.20, 0.25, 0.30, 0.40]))
    U = []
    for u in umbrales:
        marca = p >= u
        tp = int((marca & (y == 1)).sum())
        U.append({"umbral": u, "es_el_del_proyecto": u == round(umbral, 3), "alertas_por_dia": marca.sum() / dias,
                  "aciertos_por_dia": tp / dias, "falsas_alarmas_por_dia": (marca.sum() - tp) / dias,
                  "precision": tp / marca.sum() if marca.sum() else np.nan, "recall": tp / y.sum(),
                  "horas_con_accidente_no_detectadas_por_dia": (y.sum() - tp) / dias})
    U = pd.DataFrame(U)
    U.round(3).to_csv(f"{a.salida}/umbral_de_decision_2019.csv", index=False)
    print("\n=== Umbral de decision (modelo final, 2019) ===")
    print(U.round(3).to_string(index=False))

    # solo horas con lluvia: el modelo con lluvia, ayuda donde importa?
    L_ = []
    for per, t in pruebas.items():
        for etiqueta, d in [("horas con lluvia (llueve = 1)", t[t["llueve"] == 1]), ("horas secas", t[t["llueve"] == 0])]:
            for nombre in ["tabla historica (alternativa actual)", "modelo base (sin lluvia)", "modelo final (con lluvia)"]:
                o = orden_por_riesgo(d[metodos[nombre]].values, rng)
                L_.append({"periodo": per, "subconjunto": etiqueta, "metodo": nombre, "horas": len(d), "frecuencia_real": d["y"].mean(),
                           "cobertura_top10": cobertura_en(acumulado(o, d["y"].values.astype(float)), 0.10)})
    L_ = pd.DataFrame(L_)
    L_.round(4).to_csv(f"{a.salida}/cobertura_con_lluvia_y_seco.csv", index=False)
    print("\n=== Cobertura con el 10 % de horas elegidas DENTRO de cada subconjunto ===")
    print(L_.pivot_table(index=["periodo", "subconjunto"], columns="metodo", values="cobertura_top10").round(3).to_string())

    # escenarios hipoteticos de accidentes evitados (2019, K = 10 %)
    acc_tot = float(te["n_accidentes"].sum())
    E = []
    for nombre, (cy, ca) in curvas.items():
        cub = cobertura_en(ca, 0.10) * acc_tot
        for e in EFECTOS:
            E.append({"metodo": nombre, "accidentes_en_horas_vigiladas_2019": cub, "efecto_hipotetico_pct": int(round(e * 100)), "accidentes_evitados_hipoteticos": cub * e})
    E = pd.DataFrame(E)
    if a.costo_accidente is not None and a.costo_hora_vigilancia is not None:
        horas_vig = 0.10 * len(te)
        E["beneficio_neto"] = E["accidentes_evitados_hipoteticos"] * a.costo_accidente - horas_vig * a.costo_hora_vigilancia
    E.round(2).to_csv(f"{a.salida}/escenarios_hipoteticos_2019.csv", index=False)
    print(f"\n=== Escenarios HIPOTETICOS (2019, 10 % de horas vigiladas; {acc_tot:.0f} accidentes en el anio en las 18 comunas) ===")
    print(E.round(1).to_string(index=False))

    figura(a.salida, curvas)
    print("\nListo. Resultados en", a.salida)


def figura(salida, curvas):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False})
    col = {"azar": "#999", "tabla historica (alternativa actual)": "#e69f00", "modelo base (sin lluvia)": "#1f5aa6", "modelo final (con lluvia)": "#b3261e"}
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.8))
    for nombre, (cy, ca) in curvas.items():
        x = np.arange(1, len(cy) + 1) / len(cy)
        ax[0].plot(x, cy, color=col[nombre], label=nombre, lw=2 if "final" in nombre else 1.3)
    ax[0].set_xlabel("fraccion de las horas-comuna vigiladas (de mayor a menor riesgo)"); ax[0].set_ylabel("fraccion de las horas con accidente cubiertas")
    ax[0].set_title("Curva de cobertura, 2019"); ax[0].legend(frameon=False, fontsize=8)
    # panel 2: la diferencia frente a la tabla historica (las curvas del panel 1 casi se superponen; aqui se ve el hueco real)
    ref_n = "tabla historica (alternativa actual)"
    ref = curvas[ref_n][0]
    xx = np.arange(1, len(ref) + 1) / len(ref)
    n30 = int(0.3 * len(ref))
    ax[1].axhline(0, color=col[ref_n], lw=2, label="tabla historica (referencia = 0)")
    for nombre in ("modelo base (sin lluvia)", "modelo final (con lluvia)"):
        ax[1].plot(xx[:n30], 100 * (curvas[nombre][0][:n30] - ref[:n30]), color=col[nombre], label=nombre, lw=2 if "final" in nombre else 1.3)
    ax[1].set_xlabel("fraccion vigilada (hasta 30 %)")
    ax[1].set_ylabel("puntos porcentuales de cobertura\nfrente a la tabla historica")
    ax[1].set_title("Diferencia frente a la tabla historica (2019)"); ax[1].legend(frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(f"{salida}/fig_cobertura.png"); plt.close(fig)


if __name__ == "__main__":
    main()
