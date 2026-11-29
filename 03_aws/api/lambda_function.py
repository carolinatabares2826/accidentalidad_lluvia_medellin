"""
API del modelo final con lluvia (Lambda + API Gateway HTTP).

Rutas:
  GET  /salud      -> version del modelo, umbral y metricas (sirve para comprobar que la API esta viva)
  POST /predecir   -> probabilidad de al menos un accidente con victimas por comuna y hora
  GET  /datos/victimas -> tabla de victimas del tablero (gold/tablero_victimas/victimas.csv.gz de S3), sin cargar el modelo

Cuerpo de POST /predecir (un registro o una lista):
  {"registros": [{"comuna_cod": 6, "ts": "2019-03-07T10:00:00", "lluvia_mm": 1.2, "lluvia_3h": 2.0,
                  "lluvia_6h": 3.1, "lluvia_24h": 10.0, "horas_secas": 0, "festivo": 0}]}
  (festivo es opcional y vale 0 por defecto; lluvia en mm; horas_secas = horas seguidas sin lluvia antes de esa hora)

Respuesta: {"version", "umbral", "resultados": [{"comuna_cod", "ts", "probabilidad", "alerta"}]}
  alerta = probabilidad >= umbral (el umbral que maximiza F1 en 2018, ver ficha del modelo).

Variables de entorno de la funcion:
  MODEL_BUCKET  bucket de S3 (por defecto proyecto-integrador-accidentes)
  MODEL_KEY     ruta del modelo en S3 (por defecto models/gb_lluvia/v1/modelo_gb_lluvia_v1.joblib)
  VICTIMAS_KEY  ruta de la tabla de victimas del tablero (por defecto gold/tablero_victimas/victimas.csv.gz)
  API_TOKEN     clave que debe llegar en el encabezado x-api-key (si esta vacia, no se exige)

Respuesta de GET /datos/victimas: {"formato": "csv.gz", "bytes", "sha256", "datos"}; "datos" es el archivo comprimido en base64 y
"sha256" es la huella de esos mismos bytes comprimidos, para que el tablero compruebe que llegaron completos.

Las variables del modelo se calculan igual que en modelo_con_lluvia.py: hora, dia de la semana (0 = lunes), mes,
festivo, anio - 2014, y log(1 + lluvia) de la hora y de 3, 6 y 24 horas, log(1 + horas secas) e indicador de lluvia (>= 0,1 mm).
"""
import json
import math
import os
from datetime import datetime

import joblib
import numpy as np

BUCKET = os.environ.get("MODEL_BUCKET", "proyecto-integrador-accidentes")
CLAVE = os.environ.get("MODEL_KEY", "models/gb_lluvia/v1/modelo_gb_lluvia_v1.joblib")
CLAVE_VICTIMAS = os.environ.get("VICTIMAS_KEY", "gold/tablero_victimas/victimas.csv.gz")
TOKEN = os.environ.get("API_TOKEN", "")
CAMPOS = ["comuna_cod", "ts", "lluvia_mm", "lluvia_3h", "lluvia_6h", "lluvia_24h", "horas_secas"]
MAX_REGISTROS = 5000
MAX_HORAS_SECAS = 72          # igual que en la grilla de entrenamiento

_paquete = None               # se carga una vez por contenedor (arranque en frio) y se reutiliza


def cargar_modelo():
    global _paquete
    if _paquete is None:
        ruta = "/tmp/modelo.joblib"
        if not os.path.exists(ruta):
            import boto3
            boto3.client("s3").download_file(BUCKET, CLAVE, ruta)
        _paquete = joblib.load(ruta)
    return _paquete


class ErrorEntrada(ValueError):
    pass


class ErrorNoEncontrado(Exception):
    pass


def datos_victimas():
    """La tabla de victimas del tablero, tal como la dejo el job tablero_victimas.py en S3 (comprimida, en base64)."""
    import base64
    import hashlib
    import boto3
    try:
        crudo = boto3.client("s3").get_object(Bucket=BUCKET, Key=CLAVE_VICTIMAS)["Body"].read()
    except Exception as e:
        if getattr(e, "response", {}).get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            raise ErrorNoEncontrado(f"no existe s3://{BUCKET}/{CLAVE_VICTIMAS}; falta correr el job tablero_victimas")
        raise
    return {"formato": "csv.gz", "bytes": len(crudo), "sha256": hashlib.sha256(crudo).hexdigest(),
            "datos": base64.b64encode(crudo).decode("ascii")}


def a_fila(r, paquete):
    """Un registro de la API -> una fila de variables del modelo, en el orden de paquete['columnas']."""
    faltan = [c for c in CAMPOS if c not in r or r[c] is None]
    if faltan:
        raise ErrorEntrada(f"faltan campos: {', '.join(faltan)}")
    try:
        comuna = int(r["comuna_cod"])
        ts = datetime.fromisoformat(str(r["ts"]).replace("Z", ""))
        ll, ll3, ll6, ll24 = (float(r[k]) for k in ("lluvia_mm", "lluvia_3h", "lluvia_6h", "lluvia_24h"))
        secas = min(float(r["horas_secas"]), MAX_HORAS_SECAS)
        festivo = int(r.get("festivo") or 0)
    except (TypeError, ValueError) as e:
        raise ErrorEntrada(f"valor no valido: {e}")
    if comuna not in paquete["comunas"]:
        raise ErrorEntrada(f"comuna_cod {comuna} no esta en el modelo; validas: {paquete['comunas']}")
    if min(ll, ll3, ll6, ll24, secas) < 0:
        raise ErrorEntrada("la lluvia y las horas secas no pueden ser negativas")
    if festivo not in (0, 1):
        raise ErrorEntrada("festivo debe ser 0 o 1")
    valores = {"comuna_cod": comuna, "hora": ts.hour, "dia_semana": ts.weekday(), "mes": ts.month, "festivo": festivo,
               "anio_c": ts.year - 2014, "ll": math.log1p(ll), "ll3": math.log1p(ll3), "ll6": math.log1p(ll6),
               "ll24": math.log1p(ll24), "secas": math.log1p(secas), "llueve": 1.0 if ll >= 0.1 else 0.0}
    return [float(valores[c]) for c in paquete["columnas"]], ts


def predecir(cuerpo, paquete):
    registros = cuerpo.get("registros", cuerpo if isinstance(cuerpo, list) else None)
    if registros is None and isinstance(cuerpo, dict) and all(c in cuerpo for c in CAMPOS):
        registros = [cuerpo]
    if not isinstance(registros, list) or not registros:
        raise ErrorEntrada('envie {"registros": [ {...}, ... ]} con al menos un registro')
    if len(registros) > MAX_REGISTROS:
        raise ErrorEntrada(f"maximo {MAX_REGISTROS} registros por llamada")
    filas, marcas = [], []
    for i, r in enumerate(registros):
        try:
            f, ts = a_fila(r, paquete)
        except ErrorEntrada as e:
            raise ErrorEntrada(f"registro {i}: {e}")
        filas.append(f)
        marcas.append((int(r["comuna_cod"]), ts.strftime("%Y-%m-%dT%H:%M:%S")))
    p = paquete["estimador"].predict_proba(np.array(filas, dtype=float))[:, 1]
    return {"version": paquete["version"], "umbral": round(paquete["umbral"], 4),
            "resultados": [{"comuna_cod": c, "ts": t, "probabilidad": round(float(x), 6), "alerta": bool(x >= paquete["umbral"])}
                           for (c, t), x in zip(marcas, p)]}


def salud(paquete):
    return {"estado": "ok", "version": paquete["version"], "entrenado_hasta": paquete["entrenado_hasta"],
            "umbral": round(paquete["umbral"], 4), "comunas": paquete["comunas"], "columnas": paquete["columnas"],
            "metricas": paquete["metricas"], "librerias": paquete["librerias"], "nota": paquete["nota"]}


def respuesta(codigo, cuerpo):
    return {"statusCode": codigo, "headers": {"Content-Type": "application/json"}, "body": json.dumps(cuerpo, ensure_ascii=False)}


def lambda_handler(event, context=None):
    http = isinstance(event, dict) and "requestContext" in event          # llamada por API Gateway (no desde la consola de Lambda)
    try:
        if http and TOKEN:
            cabeceras = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
            if cabeceras.get("x-api-key") != TOKEN:
                return respuesta(401, {"error": "falta o es incorrecta la clave x-api-key"})
        ruta = (event.get("rawPath") or "") if http else "/predecir"
        if http and ruta.rstrip("/").endswith("/datos/victimas"):         # no necesita el modelo
            return respuesta(200, datos_victimas())
        paquete = cargar_modelo()
        if http and ruta.rstrip("/").endswith("/salud"):
            return respuesta(200, salud(paquete))
        crudo = event.get("body") if http else event
        if http and event.get("isBase64Encoded") and crudo:
            import base64
            crudo = base64.b64decode(crudo).decode("utf-8")
        cuerpo = json.loads(crudo) if isinstance(crudo, str) else (crudo or {})
        resultado = predecir(cuerpo, paquete)
        return respuesta(200, resultado) if http else resultado
    except ErrorEntrada as e:
        return respuesta(400, {"error": str(e)}) if http else {"error": str(e)}
    except ErrorNoEncontrado as e:
        return respuesta(404, {"error": str(e)})
    except json.JSONDecodeError:
        return respuesta(400, {"error": "el cuerpo no es JSON valido"})
    except Exception as e:                                    # error inesperado: queda en los registros de CloudWatch
        print("ERROR", repr(e))
        return respuesta(500, {"error": "error interno"})
