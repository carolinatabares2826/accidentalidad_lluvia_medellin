"""
Cliente de la API en AWS (Lambda + API Gateway), para usarlo desde el tablero: el modelo con lluvia (/salud y /predecir)
y la tabla de victimas que alimenta los graficos (/datos/victimas).

La direccion de la API y la clave NO estan en el codigo: se leen de .streamlit/secrets.toml (llaves API_URL y API_TOKEN; el formato esta en
secrets.toml.ejemplo). Si existen las variables de entorno API_URL y API_TOKEN, tienen prioridad sobre el archivo.
API_URL es la direccion base, SIN la ruta (por ejemplo https://xxxx.execute-api.us-east-1.amazonaws.com).

Solo usa la libreria estandar: no hay nada nuevo que instalar. Esta parte no depende de Streamlit.
"""
import base64
import gzip
import hashlib
import json
import os
import socket
import urllib.error
import urllib.request
from datetime import datetime

TIMEOUT_S = 30        # la primera llamada puede tardar ~9 s (arranque en frio de la funcion Lambda)


class ErrorAPI(Exception):
    """Error con un mensaje listo para mostrarselo a quien usa el tablero."""


# Comuna del tablero -> codigo que usa el modelo. El modelo solo conoce estas 18 (no incluye Palmitas, Altavista ni Santa Elena).
COMUNAS_MODELO = {
    "Popular": 1, "Santa Cruz": 2, "Manrique": 3, "Aranjuez": 4, "Castilla": 5, "Doce de Octubre": 6, "Robledo": 7,
    "Villa Hermosa": 8, "Buenos Aires": 9, "La Candelaria": 10, "Laureles Estadio": 11, "La América": 12,
    "San Javier": 13, "El Poblado": 14, "Guayabal": 15, "Belén": 16, "San Cristóbal (corr.)": 60,
    "San Antonio de Prado (corr.)": 80,
}

# Escenarios de lluvia para el simulador (valores ilustrativos, en mm). La lluvia ligera cae en el grupo "0,1 a 5 mm"
# y la fuerte en el de "5 mm o mas" que se usan en el analisis; las horas secas son las horas seguidas sin lluvia antes.
ESCENARIOS = {
    "Sin lluvia":    dict(lluvia_mm=0.0, lluvia_3h=0.0, lluvia_6h=0.0, lluvia_24h=0.0, horas_secas=24),
    "Lluvia ligera": dict(lluvia_mm=0.5, lluvia_3h=1.0, lluvia_6h=1.5, lluvia_24h=3.0, horas_secas=0),
    "Lluvia fuerte": dict(lluvia_mm=8.0, lluvia_3h=15.0, lluvia_6h=20.0, lluvia_24h=30.0, horas_secas=0),
}

MENSAJE_CONFIG = ("El tablero no encontró la dirección o la clave de la API. Revise que .streamlit/secrets.toml tenga las llaves "
                  "API_URL y API_TOKEN (el formato está en secrets.toml.ejemplo).")


def _leer_secrets_junto_al_codigo():
    """Lee API_URL y API_TOKEN de .streamlit/secrets.toml que esta junto a este archivo (sin librerias extra)."""
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".streamlit", "secrets.toml")
    valores = {}
    try:
        with open(ruta, encoding="utf-8-sig") as f:
            for linea in f:
                linea = linea.strip()
                if not linea or linea.startswith("#") or "=" not in linea:
                    continue
                clave, valor = linea.split("=", 1)
                clave, valor = clave.strip(), valor.strip()
                if clave in ("API_URL", "API_TOKEN") and len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
                    valores[clave] = valor[1:-1].strip()
    except OSError:
        pass
    return valores


def _config():
    url = os.environ.get("API_URL", "").strip()
    token = os.environ.get("API_TOKEN", "").strip()
    if not (url and token):
        try:                                   # secrets.toml de Streamlit (si existe)
            import streamlit as st
            url = url or str(st.secrets.get("API_URL", "")).strip()
            token = token or str(st.secrets.get("API_TOKEN", "")).strip()
        except Exception:
            pass
    if not (url and token):
        # Si Streamlit se lanzo desde otra carpeta (por ejemplo la raiz del repo), no ve .streamlit/secrets.toml:
        # se busca tambien junto a este archivo.
        valores = _leer_secrets_junto_al_codigo()
        url = url or valores.get("API_URL", "")
        token = token or valores.get("API_TOKEN", "")
    if not (url and token):
        raise ErrorAPI(MENSAJE_CONFIG)
    return url.rstrip("/"), token


def _llamar(metodo, ruta, cuerpo=None):
    url, token = _config()
    datos = None if cuerpo is None else json.dumps(cuerpo).encode("utf-8")
    req = urllib.request.Request(url + ruta, data=datos, method=metodo,
                                 headers={"x-api-key": token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detalle = json.loads(e.read().decode("utf-8")).get("error", "")
        except Exception:
            detalle = ""
        if e.code in (401, 403):
            raise ErrorAPI("La API rechazó la clave (error %d). Revise que API_TOKEN sea la clave correcta." % e.code)
        if e.code == 404:
            raise ErrorAPI("La API no encontró la ruta %s (error 404). Revise que API_URL sea la dirección base, sin la ruta." % ruta)
        if e.code == 400:
            raise ErrorAPI("La API no aceptó los datos enviados: %s" % (detalle or "error 400"))
        raise ErrorAPI("La API respondió con un error (%d). %s" % (e.code, detalle))
    except (TimeoutError, socket.timeout):
        raise ErrorAPI("La API tardó más de %d segundos en responder. Intente de nuevo." % TIMEOUT_S)
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), (TimeoutError, socket.timeout)):
            raise ErrorAPI("La API tardó más de %d segundos en responder. Intente de nuevo." % TIMEOUT_S)
        raise ErrorAPI("No se pudo conectar con la API. ¿Hay internet y la dirección API_URL es correcta? (%s)" % getattr(e, "reason", e))
    except json.JSONDecodeError:
        raise ErrorAPI("La API respondió algo que no es JSON. Revise que API_URL sea la dirección correcta.")


def salud():
    """GET /salud: version del modelo, umbral y metricas. Sirve para comprobar que la API esta viva."""
    return _llamar("GET", "/salud")


def predecir(registros):
    """POST /predecir: lista de registros -> {'version', 'umbral', 'resultados': [{'comuna_cod','ts','probabilidad','alerta'}, ...]}."""
    return _llamar("POST", "/predecir", {"registros": registros})


def descargar_victimas():
    """GET /datos/victimas: la tabla de victimas del tablero que esta en S3. Devuelve el CSV ya descomprimido (bytes), listo para
    pandas.read_csv. Comprueba que el archivo llego completo (huella sha256); si algo falla, lanza ErrorAPI."""
    r = _llamar("GET", "/datos/victimas")
    try:
        crudo = base64.b64decode(r["datos"], validate=True)
        huella = r["sha256"]
    except (KeyError, TypeError, ValueError):
        raise ErrorAPI("La API respondió la tabla de víctimas en un formato inesperado.")
    if hashlib.sha256(crudo).hexdigest() != huella or len(crudo) != r.get("bytes"):
        raise ErrorAPI("La tabla de víctimas llegó incompleta o dañada; la huella sha256 no coincide.")
    try:
        return gzip.decompress(crudo)
    except (OSError, EOFError):
        raise ErrorAPI("La tabla de víctimas no se pudo descomprimir.")


def registro(comuna_cod, fecha, hora, lluvia, festivo=False):
    """Arma un registro para la API. `lluvia` es un dict con lluvia_mm, lluvia_3h, lluvia_6h, lluvia_24h y horas_secas."""
    ts = datetime(fecha.year, fecha.month, fecha.day, int(hora)).strftime("%Y-%m-%dT%H:%M:%S")
    r = {"comuna_cod": int(comuna_cod), "ts": ts, "festivo": 1 if festivo else 0}
    r.update({k: float(lluvia[k]) for k in ("lluvia_mm", "lluvia_3h", "lluvia_6h", "lluvia_24h")})
    r["horas_secas"] = int(lluvia["horas_secas"])
    return r


def comparar_escenarios(comuna_cod, fecha, hora, festivo=False, personalizado=None):
    """Una sola llamada a la API con los escenarios de lluvia (y el personalizado, si lo hay) para la misma comuna, dia y hora.
    Devuelve (etiquetas, probabilidades, alertas, umbral, version) en el mismo orden."""
    esc = dict(ESCENARIOS)
    if personalizado is not None:
        esc["Personalizada"] = personalizado
    etiquetas = list(esc)
    r = predecir([registro(comuna_cod, fecha, hora, esc[e], festivo) for e in etiquetas])
    res = r["resultados"]
    if len(res) != len(etiquetas):
        raise ErrorAPI("La API devolvió %d resultados y se esperaban %d." % (len(res), len(etiquetas)))
    return etiquetas, [x["probabilidad"] for x in res], [bool(x["alerta"]) for x in res], float(r["umbral"]), r["version"]
