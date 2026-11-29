#!/usr/bin/env python3
"""
Guarda el MODELO FINAL CON LLUVIA (el que se evalua en evaluacion_modelo/) listo para publicarlo:
un archivo versionado con el modelo y una ficha con sus datos (version, metricas, umbral, librerias).

Uso (desde la carpeta del proyecto):
  python 02_modelo/guardar_modelo_lluvia.py --grilla data/procesado/grilla_con_lluvia.csv.gz --version v1

Que hace (mismo protocolo del proyecto, no se inventa nada nuevo):
  - lee la grilla con lluvia y aplica las mismas exclusiones y variables de modelo_con_lluvia.py (via evaluacion_modelo/comun.py);
  - toma el modelo y los hiperparametros que eligio la busqueda (evaluacion_modelo/resultados_hiperparametros/mejores_hiperparametros.json);
  - entrena con 2014-2018 (el modelo final del protocolo, probado en 2019) y calcula el umbral con 2014-2017 -> 2018;
  - guarda SOLO el estimador (gradient boosting) y la lista de columnas en el orden que espera, para poder usarlo
    sin pandas (asi cabe en una funcion Lambda); comprueba que da las mismas probabilidades que el pipeline completo;
  - guarda unos ejemplos reales de 2019 con la probabilidad esperada, para probar la API despues.

Salida (carpeta 02_modelo/modelo_lluvia/):
  modelo_gb_lluvia_<version>.joblib   el modelo y sus metadatos
  ficha_modelo_<version>.json         la ficha (legible, sin el modelo)
  ejemplos_prueba_<version>.json      entradas reales de 2019 y la probabilidad que debe devolver la API
Requiere: pandas, numpy, scikit-learn, joblib.
"""
import argparse
import hashlib
import json
import os
import platform
import sys
from datetime import datetime, timezone

import joblib
import numpy as np
import sklearn
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

AQUI = os.path.dirname(os.path.abspath(__file__))
EVALUACION = os.path.join(AQUI, "evaluacion_modelo")
sys.path.insert(0, EVALUACION)
import comun as C  # noqa: E402


def metricas_periodo(y, p, umbral):
    alerta = p >= umbral
    tp = int((alerta & (y == 1)).sum())
    return {"filas": int(len(y)), "prevalencia": round(float(y.mean()), 4),
            "PR_AUC": round(float(average_precision_score(y, p)), 4), "ROC_AUC": round(float(roc_auc_score(y, p)), 4),
            "Brier": round(float(brier_score_loss(y, p)), 4),
            "alertas": int(alerta.sum()), "aciertos": tp,
            "precision": round(tp / max(int(alerta.sum()), 1), 4), "recall": round(tp / max(int(y.sum()), 1), 4)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grilla", required=True, help="grilla_con_lluvia.csv.gz")
    ap.add_argument("--hp", default=os.path.join(EVALUACION, "resultados_hiperparametros"), help="carpeta con mejores_hiperparametros.json")
    ap.add_argument("--salida", default=os.path.join(AQUI, "modelo_lluvia"))
    ap.add_argument("--version", default="v1")
    ap.add_argument("--ejemplos", type=int, default=5, help="cuantas filas reales de 2019 guardar para probar la API")
    a = ap.parse_args()

    g, n0 = C.cargar(a.grilla)
    c = C.partir(g)
    hp = C.cargar_hp(a.hp)
    fam = hp["modelo_final_lluvia"]
    if C.FAMILIAS[fam]["tipo"] != "gb":
        sys.exit(f"El modelo final elegido es {fam}; este script guarda solo gradient boosting.")
    cols = C.columnas(fam)
    print(f"Modelo final: {fam}; hiperparametros: {C.hp_de(hp, fam)}; filas de modelado: {len(g)} (se quitaron {n0-len(g)} sin lluvia)")

    # el indicador llueve y la lluvia de la API se calculan igual que en la grilla: se comprueba aqui
    assert ((g["lluvia_mm"] >= 0.1).astype(float) == g["llueve"].astype(float)).all(), "llueve no es lluvia_mm >= 0.1"

    mod = C.ajustar(fam, c["tr"], hp)                       # entrenado con 2014-2018
    umbral = float(C.umbral(fam, hp, c))                    # umbral: modelo 2014-2017, validado en 2018
    est = mod.named_steps["m"]                              # solo el gradient boosting

    # el estimador solo (con numpy) debe dar lo mismo que el pipeline completo
    prueba = c["pruebas"]["2019 (prueba)"]
    p_pipe = mod.predict_proba(prueba[cols])[:, 1]
    p_est = est.predict_proba(prueba[cols].to_numpy(dtype=float))[:, 1]
    if not np.allclose(p_pipe, p_est, atol=1e-12):
        sys.exit("El estimador solo no coincide con el pipeline: no se guarda.")
    print("Comprobado: el estimador solo da las mismas probabilidades que el pipeline completo (2019).")

    metricas = {}
    for per, te in c["pruebas"].items():
        metricas[per] = metricas_periodo(te["y"].values, mod.predict_proba(te[cols])[:, 1], umbral)
        print(f"  {per}: PR-AUC {metricas[per]['PR_AUC']}, alertas {metricas[per]['alertas']}, "
              f"precision {metricas[per]['precision']}, recall {metricas[per]['recall']}")
    print(f"Umbral de decision: {umbral:.3f}")

    libs = {"python": platform.python_version(), "scikit-learn": sklearn.__version__,
            "numpy": np.__version__, "joblib": joblib.__version__}
    paquete = {"estimador": est, "columnas": cols, "umbral": umbral, "version": a.version, "entrenado_hasta": 2018,
               "comunas": sorted(int(x) for x in g["comuna_cod"].unique()), "hiperparametros": C.hp_de(hp, fam),
               "metricas": metricas, "librerias": libs,
               "nota": ("Probabilidad de que haya al menos un accidente con victimas en una comuna y hora, dado el calendario y la lluvia "
                        "observada (no pronosticada). anio_c = anio - 2014 se extrapola para anios posteriores a 2018. "
                        "Es una asociacion observada, no una causa.")}
    os.makedirs(a.salida, exist_ok=True)
    ruta = os.path.join(a.salida, f"modelo_gb_lluvia_{a.version}.joblib")
    joblib.dump(paquete, ruta, compress=3)
    sha = hashlib.sha256(open(ruta, "rb").read()).hexdigest()

    ficha = {k: v for k, v in paquete.items() if k != "estimador"}
    ficha.update({"modelo": fam, "archivo": os.path.basename(ruta), "sha256": sha, "tamano_bytes": os.path.getsize(ruta),
                  "creado_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                  "entrada_api": ["comuna_cod", "ts", "lluvia_mm", "lluvia_3h", "lluvia_6h", "lluvia_24h", "horas_secas", "festivo (opcional)"]})
    json.dump(ficha, open(os.path.join(a.salida, f"ficha_modelo_{a.version}.json"), "w", encoding="utf-8"), indent=2, ensure_ascii=False)

    # ejemplos reales de 2019 (elegidos al azar con semilla fija) para probar la API
    ej = prueba.sample(n=a.ejemplos, random_state=0)
    lista = []
    for (_, f), p in zip(ej.iterrows(), mod.predict_proba(ej[cols])[:, 1]):
        lista.append({"entrada": {"comuna_cod": int(f["comuna_cod"]), "ts": f["ts"].strftime("%Y-%m-%dT%H:%M:%S"),
                                  "lluvia_mm": round(float(f["lluvia_mm"]), 6), "lluvia_3h": round(float(f["lluvia_3h"]), 6),
                                  "lluvia_6h": round(float(f["lluvia_6h"]), 6), "lluvia_24h": round(float(f["lluvia_24h"]), 6),
                                  "horas_secas": int(f["horas_secas"]), "festivo": int(f["festivo"])},
                      "probabilidad_esperada": float(p), "y_real": int(f["y"])})
    json.dump(lista, open(os.path.join(a.salida, f"ejemplos_prueba_{a.version}.json"), "w", encoding="utf-8"), indent=2)
    print(f"\nListo. Archivos en {a.salida}\n  {os.path.basename(ruta)}  ({os.path.getsize(ruta)/1024:.0f} KB, sha256 {sha[:12]}...)")
    print(f"Versiones de las librerias con que se guardo: {libs}")
    print(f"Siguiente paso: subir los 3 archivos a s3://proyecto-integrador-accidentes/models/gb_lluvia/{a.version}/")


if __name__ == "__main__":
    main()
