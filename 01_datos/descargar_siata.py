#!/usr/bin/env python3
"""
Descarga masiva de la red pluviometrica del SIATA (repositorio Dataverse).

Uso (primero SIEMPRE en modo prueba):
  python descargar_siata.py --estaciones estaciones_a_descargar.csv --prioridad 1 --dry-run
  python descargar_siata.py --estaciones estaciones_a_descargar.csv --prioridad 1
  python descargar_siata.py --estaciones estaciones_a_descargar.csv --prioridad todas --anio-ini 2014 --anio-fin 2021

Solo usa la libreria estandar de Python (3.8+). Es respetuoso con el servidor:
una descarga a la vez, pausa entre peticiones, reintentos y reanudacion
(no vuelve a bajar lo que ya existe).

IMPORTANTE: los datos del SIATA son de uso restringido (solo para este trabajo academico, no se redistribuyen). Los CSV descargados
solo deben estar en repositorios privados; ver README de la raiz, seccion 7, punto 10.
"""
import argparse, csv, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

BASE = "https://datos.siata.gov.co"
DATAVERSE = "Geociencias"
UA = "Academic-student-project-EAFIT (contacto: ver correo del equipo)"
FILE_RE = re.compile(r"Estacion_pluviometrica_(\d+)_(\d{4})_(\d{2})\.(csv|tab)$", re.I)


TIMEOUT = 120


def get_json(url, retries=3, pausa=2.0):
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                raise
            err = e
        except Exception as e:  # red, timeout, etc.
            err = e
        time.sleep(pausa * (i + 1))
    raise RuntimeError(f"Fallo al consultar {url}: {err}")


def download(url, destino, retries=4, pausa=2.0):
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    tmp = destino + ".part"
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
                while True:
                    bloque = r.read(1 << 16)
                    if not bloque:
                        break
                    f.write(bloque)
            os.replace(tmp, destino)
            return True
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return False
            err = e
        except Exception as e:
            err = e
        time.sleep(pausa * (i + 1))
    print(f"   !! no se pudo descargar {url}: {err}", file=sys.stderr)
    return False


def mapa_codigo_doi(per_page=20):
    """Devuelve {codigo_estacion: doi} usando la API de busqueda de Dataverse."""
    mapa, start = {}, 0
    while True:
        q = urllib.parse.urlencode({"q": "*", "type": "dataset", "subtree": DATAVERSE,
                                    "start": start, "per_page": per_page})
        data = get_json(f"{BASE}/api/search?{q}")["data"]
        for it in data["items"]:
            m = re.match(r"\s*(\d+)\s*-\s*", it.get("name", ""))
            if m and it.get("global_id"):
                mapa[m.group(1)] = it["global_id"]
        start += per_page
        print(f"   ... {min(start, data['total_count'])}/{data['total_count']} datasets revisados", flush=True)
        if start >= data["total_count"]:
            return mapa
        time.sleep(0.5)


def listar_archivos(doi):
    """Lista de dicts {id, nombre, carpeta, tamano} de la ultima version publicada."""
    out, offset, limit = [], 0, 500
    while True:
        q = urllib.parse.urlencode({"persistentId": doi, "limit": limit, "offset": offset})
        try:
            data = get_json(f"{BASE}/api/datasets/:persistentId/versions/:latest-published/files?{q}")["data"]
            items = data
        except urllib.error.HTTPError:  # servidores antiguos: sin paginacion
            q = urllib.parse.urlencode({"persistentId": doi})
            d = get_json(f"{BASE}/api/datasets/:persistentId/?{q}")["data"]
            items = d["latestVersion"]["files"]
            offset = None
        for f in items:
            df = f.get("dataFile", {})
            out.append({"id": df.get("id"), "nombre": df.get("filename") or f.get("label"),
                        "carpeta": f.get("directoryLabel", ""), "tamano": df.get("filesize", 0)})
        if offset is None or len(items) < limit:
            return out
        offset += limit
        time.sleep(0.5)


def diagnostico():
    """Prueba corta: ¿responde la API? ¿cuanto tarda? Pegue la salida completa al equipo."""
    pruebas = [
        ("version de Dataverse", f"{BASE}/api/info/version"),
        ("busqueda minima (1 resultado)", f"{BASE}/api/search?q=*&type=dataset&per_page=1"),
        ("busqueda en Geociencias (1 resultado)", f"{BASE}/api/search?q=*&type=dataset&subtree={DATAVERSE}&per_page=1"),
    ]
    for nombre, url in pruebas:
        t0 = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                cuerpo = r.read(300).decode("utf-8", "replace")
            print(f"OK  {nombre}: {time.time()-t0:.1f}s -> {cuerpo[:150]!r}")
        except Exception as e:
            print(f"ERR {nombre}: {time.time()-t0:.1f}s -> {type(e).__name__}: {e}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--estaciones", required=False, help="CSV estaciones_a_descargar.csv")
    ap.add_argument("--prioridad", default="1", help="1, 2 o todas (default 1)")
    ap.add_argument("--anio-ini", type=int, default=2014)
    ap.add_argument("--anio-fin", type=int, default=2021)
    ap.add_argument("--mes-fin", type=int, default=9, help="ultimo mes del ultimo anio (default 9: los accidentes terminan en sep-2021)")
    ap.add_argument("--salida", default="data/raw/siata")
    ap.add_argument("--pausa", type=float, default=0.5, help="segundos entre descargas")
    ap.add_argument("--timeout", type=int, default=120, help="segundos de espera por consulta (default 120)")
    ap.add_argument("--por-pagina", type=int, default=20, help="resultados por consulta de busqueda (default 20)")
    ap.add_argument("--diagnostico", action="store_true", help="solo prueba si la API responde")
    ap.add_argument("--dry-run", action="store_true", help="solo lista, no descarga")
    a = ap.parse_args()
    global TIMEOUT
    TIMEOUT = a.timeout
    if a.diagnostico:
        return diagnostico()
    if not a.estaciones:
        ap.error("falta --estaciones")

    with open(a.estaciones, encoding="utf-8-sig", newline="") as f:
        filas = list(csv.DictReader(f))
    if a.prioridad != "todas":
        filas = [r for r in filas if r["prioridad"].startswith(a.prioridad)]
    codigos = [str(r["Código"]).strip() for r in filas]
    print(f"Estaciones seleccionadas: {len(codigos)}")

    print("Consultando indice de datasets del SIATA...")
    doi_por_codigo = mapa_codigo_doi(a.por_pagina)
    faltan = [c for c in codigos if c not in doi_por_codigo]
    if faltan:
        print(f"AVISO: sin dataset encontrado para estaciones {faltan}", file=sys.stderr)

    total_n = total_b = bajados = 0
    for c in codigos:
        doi = doi_por_codigo.get(c)
        if not doi:
            continue
        archivos = []
        for a_ in listar_archivos(doi):
            m = FILE_RE.search(a_["nombre"] or "")
            if m and m.group(1) == c and (a.anio_ini, 1) <= (int(m.group(2)), int(m.group(3))) <= (a.anio_fin, a.mes_fin):
                archivos.append((a_, int(m.group(2)), int(m.group(3))))
        n, b = len(archivos), sum(x[0]["tamano"] for x in archivos)
        total_n += n; total_b += b
        print(f"- Estacion {c}: {n} archivos mensuales ({a.anio_ini}-{a.anio_fin}), {b/1e6:.1f} MB")
        if a.dry_run:
            continue
        for info, anio, mes in sorted(archivos, key=lambda x: (x[1], x[2])):
            destino = os.path.join(a.salida, c, f"Estacion_pluviometrica_{c}_{anio}_{mes:02d}.csv")
            if os.path.exists(destino):
                continue
            url = f"{BASE}/api/access/datafile/{info['id']}?format=original"
            ok = download(url, destino) or download(f"{BASE}/api/access/datafile/{info['id']}", destino)
            bajados += ok
            time.sleep(a.pausa)
    print(f"\nTotal listado: {total_n} archivos, {total_b/1e9:.2f} GB. Descargados ahora: {bajados}.")
    if a.dry_run:
        print("(dry-run: no se descargo nada)")


if __name__ == "__main__":
    main()
