#!/usr/bin/env python3
"""
Prepara el mapa de la pestana Lluvia: lee el GeoJSON oficial de comunas y corregimientos de Medellin y escribe datos/comunas.json,
una version liviana (bordes simplificados) con un poligono por comuna.

Fuente: GeoMedellin, Alcaldia de Medellin (capa «Limite_Comuna_Corregimiento»: limites de las comunas y los corregimientos),
descargada como GeoJSON del portal de datos abiertos de GeoMedellin (coordenadas en grados, WGS84).
Es un archivo de apoyo para dibujar el mapa: no cambia ninguna cifra.

Que hace:
  1. Identifica cada comuna por su codigo (1 a 16 son las comunas; 50 Palmitas, 60 San Cristobal, 70 Altavista, 80 San Antonio de Prado
     y 90 Santa Elena son los corregimientos, los mismos codigos de la grilla) y comprueba que su nombre coincida con el esperado.
  2. Simplifica los bordes (Douglas-Peucker, 0,0003 grados = unos 30 m; en un mapa de la ciudad no se nota) y redondea a 5 decimales.
  3. Deja el borde exterior de cada poligono con giro antihorario y los huecos con giro horario (como lo espera la pestana).
El archivo original no hace falta para ejecutar el tablero; solo para regenerar datos/comunas.json.

Uso (desde 04_dashboard):
  python preparar_mapa.py --entrada RUTA/limite_comunas.geojson
Requiere: numpy.
"""
import argparse
import json
import os
import re
import unicodedata

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
NOMBRES_COMUNA = {1: "Popular", 2: "Santa Cruz", 3: "Manrique", 4: "Aranjuez", 5: "Castilla", 6: "Doce de Octubre", 7: "Robledo",
                  8: "Villa Hermosa", 9: "Buenos Aires", 10: "La Candelaria", 11: "Laureles Estadio", 12: "La América", 13: "San Javier",
                  14: "El Poblado", 15: "Guayabal", 16: "Belén", 50: "Palmitas", 60: "San Cristóbal", 70: "Altavista",
                  80: "San Antonio de Prado", 90: "Santa Elena"}
TOLERANCIA = 0.0003        # grados (unos 30 m)
DECIMALES = 5
AREA_MINIMA = 2e-7         # grados cuadrados (unos 2.500 m2): se descartan manchitas


def _palabras(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return set(re.findall(r"[a-z]+", s))


def _buscar(props, candidatos):
    claves = {k.lower(): k for k in props}
    for c in candidatos:
        if c in claves:
            return props[claves[c]]
    return None


def _codigo(props):
    """Codigo numerico de la comuna o corregimiento (en el archivo suele venir como «01», «10», «50»...)."""
    v = _buscar(props, ["codigo", "codigo_comuna", "cod_comuna", "codigo_com", "comuna", "cod", "identificacion", "id"])
    if v is None:
        return None
    m = re.fullmatch(r"\s*(\d+)\s*", str(v))              # solo codigos numericos: «SN01» («sin nombre») no es la comuna 1
    return int(m.group(1)) if m else None


def _nombre(props):
    v = _buscar(props, ["nombre", "nombre_com", "nombre_comuna", "nom_comuna", "name", "comuna_nombre"])
    return "" if v is None else str(v)


def _area_firmada(a):
    return 0.5 * float(np.dot(a[:, 0], np.roll(a[:, 1], -1)) - np.dot(a[:, 1], np.roll(a[:, 0], -1)))


def _simplificar(a, tol):
    """Douglas-Peucker sin recursion. a = arreglo (n, 2) de un anillo cerrado (primer punto = ultimo)."""
    n = len(a)
    if n <= 4:
        return a
    mantener = np.zeros(n, bool)
    mantener[[0, n - 1]] = True
    pila = [(0, n - 1)]
    while pila:
        i, j = pila.pop()
        if j <= i + 1:
            continue
        p, q = a[i], a[j]
        seg = q - p
        largo = np.hypot(*seg)
        pts = a[i + 1:j]
        if largo == 0:
            d = np.hypot(pts[:, 0] - p[0], pts[:, 1] - p[1])
        else:
            d = np.abs(seg[0] * (pts[:, 1] - p[1]) - seg[1] * (pts[:, 0] - p[0])) / largo
        k = int(d.argmax())
        if d[k] > tol:
            m = i + 1 + k
            mantener[m] = True
            pila.extend([(i, m), (m, j)])
    return a[mantener]


def _anillo(coords, exterior):
    a = np.asarray(coords, float)[:, :2]
    if not np.allclose(a[0], a[-1]):
        a = np.vstack([a, a[0]])
    if abs(a).max() > 1000:
        raise SystemExit("Las coordenadas no estan en longitud y latitud (WGS84). Descarguen el GeoJSON del portal (viene en grados).")
    a = _simplificar(a, TOLERANCIA)
    if len(a) < 4:
        return None
    if (_area_firmada(a) > 0) != exterior:          # exterior antihorario (area > 0); huecos horarios (area < 0)
        a = a[::-1]
    return np.round(a[:-1], DECIMALES).tolist()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--entrada", required=True, help="GeoJSON de comunas y corregimientos de Medellin")
    ap.add_argument("--salida", default=os.path.join(AQUI, "datos", "comunas.json"))
    a = ap.parse_args()
    with open(a.entrada, encoding="utf-8") as f:
        gj = json.load(f)
    if gj.get("type") != "FeatureCollection":
        raise SystemExit("El archivo no es un GeoJSON de tipo FeatureCollection.")

    comunas, vistos = {}, []
    for ft in gj["features"]:
        props, geom = ft.get("properties") or {}, ft.get("geometry")
        cod, nombre = _codigo(props), _nombre(props)
        if geom is None or cod not in NOMBRES_COMUNA or cod in comunas:
            vistos.append((cod, nombre, "se descarta"))
            continue
        esperado = NOMBRES_COMUNA[cod]
        coincide = _palabras(esperado) <= _palabras(nombre) if nombre else None
        vistos.append((cod, nombre, esperado + ("" if coincide else "  <-- REVISAR: el nombre no coincide")))
        polis = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        salida = []
        for poli in polis:
            anillos = [_anillo(r, exterior=(i == 0)) for i, r in enumerate(poli)]
            if anillos[0] is None or abs(_area_firmada(np.asarray(anillos[0] + [anillos[0][0]]))) < AREA_MINIMA:
                continue
            salida.append([r for r in anillos if r is not None])
        comunas[str(cod)] = salida

    print("codigo | nombre en el archivo | nombre esperado")
    for cod, nombre, esperado in vistos:
        print(f"  {cod} | {nombre} | {esperado}")
    faltan = sorted(set(NOMBRES_COMUNA) - {int(k) for k in comunas})
    if faltan:
        raise SystemExit(f"Faltan comunas o corregimientos en el archivo (codigos {faltan}). Revisen que sea la capa de comunas y corregimientos.")
    if any("REVISAR" in e for _, _, e in vistos):
        raise SystemExit("Hay nombres que no coinciden con los codigos: revisen la tabla de arriba antes de usar el mapa.")

    os.makedirs(os.path.dirname(a.salida), exist_ok=True)
    with open(a.salida, "w", encoding="utf-8") as f:
        json.dump({"fuente": "GeoMedellin, Alcaldia de Medellin: capa Limite_Comuna_Corregimiento, limites de comunas y corregimientos (bordes simplificados)",
                   "comunas": comunas}, f, ensure_ascii=False, separators=(",", ":"))
    n = sum(len(r) for p in comunas.values() for poli in p for r in poli)
    print(f"listo -> {a.salida} ({os.path.getsize(a.salida) / 1024:.0f} KB, {len(comunas)} comunas, {n} puntos)")


if __name__ == "__main__":
    main()
