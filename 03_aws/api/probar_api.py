#!/usr/bin/env python3
"""
Prueba funcional de la API del modelo (usa solo la biblioteca estandar de Python).

Que comprueba:
  1. GET /salud con la clave devuelve 200 y la version del modelo.
  2. Sin clave la API responde 401.
  3. POST /predecir con ejemplos REALES de 2019 devuelve las mismas probabilidades que el modelo local
     (el archivo ejemplos_prueba_<version>.json lo genero 02_modelo/guardar_modelo_lluvia.py).
  4. Una comuna que no esta en el modelo responde 400, con un mensaje claro.
  5. La lluvia mueve la prediccion: la misma comuna y hora, seca y con lluvia fuerte (solo se muestra, no se juzga).

Uso (en CloudShell, sin escribir la clave en pantalla):
  export API_URL=https://xxxx.execute-api.us-east-1.amazonaws.com
  read -s -p "API_TOKEN: " API_TOKEN; export API_TOKEN; echo
  aws s3 cp s3://proyecto-integrador-accidentes/models/gb_lluvia/v1/ejemplos_prueba_v1.json .
  python3 probar_api.py ejemplos_prueba_v1.json
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

URL = os.environ["API_URL"].rstrip("/")
TOKEN = os.environ.get("API_TOKEN", "")
ARCHIVO = sys.argv[1] if len(sys.argv) > 1 else "ejemplos_prueba_v1.json"
fallos = []


def llamar(metodo, ruta, cuerpo=None, clave=TOKEN):
    datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
    cab = {"Content-Type": "application/json"}
    if clave:
        cab["x-api-key"] = clave
    req = urllib.request.Request(URL + ruta, data=datos, method=metodo, headers=cab)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8")), time.time() - t0
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace")
        try:
            txt = json.loads(txt)
        except ValueError:
            pass
        return e.code, txt, time.time() - t0


def comprobar(nombre, ok, detalle=""):
    print(f"[{'OK' if ok else 'FALLO'}] {nombre} {detalle}")
    if not ok:
        fallos.append(nombre)


# 1) salud
st, js, dt = llamar("GET", "/salud")
comprobar("GET /salud con clave", st == 200 and isinstance(js, dict) and "version" in js, f"-> {st} en {dt:.2f}s")
if st == 200:
    m19 = js["metricas"]["2019 (prueba)"]
    print(f"      modelo {js['version']}, entrenado hasta {js['entrenado_hasta']}, umbral {js['umbral']}, PR-AUC 2019 {m19['PR_AUC']}")

# 2) sin clave
st, js, _ = llamar("GET", "/salud", clave="")
comprobar("sin clave responde 401", st == 401, f"-> {st}")

# 3) ejemplos reales de 2019 contra el modelo local
ej = json.load(open(ARCHIVO, encoding="utf-8"))
st, js, dt = llamar("POST", "/predecir", {"registros": [e["entrada"] for e in ej]})
comprobar("POST /predecir con ejemplos reales", st == 200 and isinstance(js, dict), f"-> {st} en {dt:.2f}s")
if st == 200:
    for e, r in zip(ej, js["resultados"]):
        d = abs(e["probabilidad_esperada"] - r["probabilidad"])
        comprobar(f"comuna {r['comuna_cod']} {r['ts']}", d < 1e-5,
                  f"esperada {e['probabilidad_esperada']:.6f}, API {r['probabilidad']:.6f}, alerta {r['alerta']}, y real {e['y_real']}")

# 4) entrada invalida
malo = dict(ej[0]["entrada"], comuna_cod=999)
st, js, _ = llamar("POST", "/predecir", {"registros": [malo]})
comprobar("comuna invalida responde 400", st == 400, f"-> {st}: {js.get('error') if isinstance(js, dict) else js}")

# 5) efecto de la lluvia (informativo)
base = {"comuna_cod": 10, "ts": "2019-02-20T12:00:00", "festivo": 0}
seca = dict(base, lluvia_mm=0, lluvia_3h=0, lluvia_6h=0, lluvia_24h=0, horas_secas=30)
lluvia = dict(base, lluvia_mm=4.0, lluvia_3h=9.0, lluvia_6h=12.0, lluvia_24h=20.0, horas_secas=0)
st, js, dt = llamar("POST", "/predecir", {"registros": [seca, lluvia]})
if st == 200:
    a, b = js["resultados"]
    print(f"[INFO] misma comuna y hora: seca {a['probabilidad']:.3f}, con lluvia fuerte {b['probabilidad']:.3f} (asociacion observada, no causa); llamada en {dt:.2f}s")

print("\n" + ("TODAS LAS PRUEBAS PASARON" if not fallos else f"FALLARON {len(fallos)}: {fallos}"))
sys.exit(1 if fallos else 0)
