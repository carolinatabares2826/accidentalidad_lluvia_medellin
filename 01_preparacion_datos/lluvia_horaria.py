#!/usr/bin/env python3
"""
Lluvia por comuna y hora a partir de los CSV del SIATA, unida a la grilla comuna x hora.

Formato de entrada (cada CSV mensual):  codigo,fecha_hora,p1,p2,calidad   (mm por lectura; -999 = sin dato)
Lo que se vio en los datos reales (1.697 archivos, 69 millones de filas):
  - son lecturas de pluviometro de balancin: cada valor es un multiplo de 0.254 mm (con calidad 1 o 2 no hay excepciones;
    con calidad 151 el 8 % de las lecturas con lluvia no lo es);
  - la mayoria de los meses tiene una fila por minuto, pero en 687 archivos hay filas extra, con segundos irregulares
    (hasta 130 filas en una hora) y huecos; por eso NO se cuenta filas, se suman los mm y se cuentan MINUTOS distintos con dato;
  - hay codigos de calidad distintos de 1 y 2 (en los datos: 151, 251, 1510, 1511, 1512, 2510, 2511, 2512) y valores
    imposibles (hasta 92.100 mm). Su significado esta en la Tabla 4 de "Generalidades - Repositorio de Datos" del SIATA
    (P-GAA-SIATA-107, version 01): 1 y 2 = confiable; todos los demas = dudoso (ver --calidad-modo).

Que hace
  1. Por estacion y hora, cada sensor (p1 y p2) por separado: suma los mm de sus lecturas validas.
       - una lectura vale si el dato es >= 0 (se quita -999), <= --max-mm-lectura (default 5) y su calidad esta permitida
         PARA ESE SENSOR;
       - --calidad-modo (regla de calidad):
           sensor    (default; regla C) cada sensor se usa solo si el codigo no lo marca como dudoso:
                     p1 con 1, 2, 1512, 2512, 15120, 25120; p2 con 1, 2, 1511, 2511, 15110, 25110;
                     con 151, 251, 1510 y 2510 no se usa ninguno de los dos; un codigo que no este en la tabla se trata como dudoso;
           todas     (regla A) cualquier codigo, siempre que el dato sea plausible;
           estricta  (regla B) solo filas con codigo 1 o 2 (tambien se pierde el sensor bueno);
         --calidad-ok (p. ej. "1,2" o "todas") sigue funcionando y manda sobre --calidad-modo;
       - el sensor cuenta en esa hora solo si tiene lecturas validas en >= --min-validos minutos distintos (default 54 de 60).
     La lluvia de la hora es el promedio de los dos sensores si ambos cuentan, o el que cuente si solo uno lo hace.
  2. Por comuna: toma la lluvia de la primera estacion de su lista (comuna_estaciones.csv) con dato valido en esa hora;
     si falta, pasa a la siguiente. Guarda cual estacion uso.
  3. Variables por comuna y hora:
       lluvia_mm     mm caidos en la hora t
       lluvia_3h     mm acumulados en las horas t-2..t        lluvia_6h  (t-5..t)     lluvia_24h  (t-23..t)
       horas_secas   horas consecutivas sin lluvia (< --umbral-llueve mm) justo antes de t, con tope --tope-secas
       llueve        1 si lluvia_mm >= --umbral-llueve
     Las ventanas exigen todas sus horas con dato; si falta alguna queda NaN.
     Una hora sin dato cuenta como seca para horas_secas (el reporte dice cuantas horas-comuna quedaron sin dato).
  4. Une todo a la grilla (grilla_con_lluvia.csv.gz) y escribe reporte_lluvia.txt para revisar la calidad.

Uso:
  python 01_preparacion_datos/lluvia_horaria.py --raw data/raw/siata --mapa 01_preparacion_datos/comuna_estaciones.csv \
      --grilla 01_preparacion_datos/salidas_accidentes/grilla_comuna_hora.csv.gz --salida data/procesado
Para comparar reglas de calidad use otra carpeta de salida, p. ej.:  --calidad-modo todas --salida data/comparacion_calidad/regla_A_todos
(el cache por estacion guarda la regla con la que se hizo; si no coincide con la pedida, se recalcula)
Requiere: pandas, numpy.
Los CSV por estacion son datos del SIATA (uso restringido, no se redistribuyen): solo en repositorios privados; antes de publicar
datos derivados hay que revisar las condiciones de uso (README de la raiz, seccion 7, punto 10).
"""
import argparse, glob, os, re, sys, time
import numpy as np, pandas as pd

FILE_RE = re.compile(r"Estacion_pluviometrica_(\d+)_(\d{4})_(\d{2})\.csv$", re.I)
COLS = ["fecha_hora", "p1", "p2", "calidad"]

# Tabla 4 de "Generalidades - Repositorio de Datos" (SIATA, P-GAA-SIATA-107 v01): codigos que NO marcan como dudoso a cada sensor.
# 1, 2 = confiable; 151, 251, 1510, 2510 = dudoso en ambos; 1511/2511/15110/25110 = dudoso solo p1; 1512/2512/15120/25120 = dudoso solo p2.
CODIGOS_OK = {"p1": [1, 2, 1512, 2512, 15120, 25120], "p2": [1, 2, 1511, 2511, 15110, 25110]}
DESCRIPCION_REGLA = {
    "sensor": "C (por sensor, Tabla 4 del SIATA): p1 con codigos 1, 2, 1512, 2512, 15120, 25120; p2 con 1, 2, 1511, 2511, 15110, 25110; "
              "no se usan 151, 251, 1510 ni 2510 (ni codigos fuera de la tabla)",
    "todas": "A (todos los codigos, con dato plausible)",
    "estricta": "B (solo filas con codigo 1 o 2)",
}


def horario_archivo(ruta, calidad_ok, min_validos, max_mm):
    """Un CSV mensual -> (DataFrame por hora, dict de conteos).
    calidad_ok: None = acepta todos los codigos; lista = codigos permitidos en los dos sensores;
    dict {"p1": [...], "p2": [...]} = codigos permitidos en cada sensor (regla C, ver CODIGOS_OK)."""
    df = pd.read_csv(ruta, usecols=COLS)
    df["t"] = pd.to_datetime(df["fecha_hora"], errors="coerce")
    df = df.dropna(subset=["t"]).drop_duplicates(["t", "p1", "p2", "calidad"])
    cal = pd.to_numeric(df["calidad"], errors="coerce")
    ok_sen = {}
    for s in ("p1", "p2"):
        permitidos = calidad_ok.get(s) if isinstance(calidad_ok, dict) else calidad_ok
        ok_sen[s] = pd.Series(True, index=df.index) if permitidos is None else cal.isin(permitidos)
    hora, minuto = df["t"].dt.floor("60min"), df["t"].dt.floor("min")
    st = {"filas": len(df), "negativos": 0, "picos": 0, "calidad_excluida": 0}
    por_sensor = {}
    for sen in ("p1", "p2"):
        v = pd.to_numeric(df[sen], errors="coerce")
        neg, pico = v < 0, v > max_mm
        st["negativos"] += int(neg.sum()); st["picos"] += int(pico.sum())
        plausible = v.notna() & ~neg & ~pico
        st["calidad_excluida"] += int((plausible & ~ok_sen[sen]).sum())
        valido = plausible & ok_sen[sen]
        d = pd.DataFrame({"hora": hora[valido], "minuto": minuto[valido], "v": v[valido]})
        g = d.groupby("hora").agg(mm=("v", "sum"), n=("minuto", "nunique"))
        por_sensor[sen] = g.add_prefix(sen + "_")
    h = por_sensor["p1"].join(por_sensor["p2"], how="outer")
    c1 = h["p1_n"].fillna(0) >= min_validos
    c2 = h["p2_n"].fillna(0) >= min_validos
    h["lluvia_mm"] = np.where(c1 & c2, (h["p1_mm"] + h["p2_mm"]) / 2, np.where(c1, h["p1_mm"], np.where(c2, h["p2_mm"], np.nan)))
    h["n_sensores"] = c1.astype(int) + c2.astype(int)
    h.index.name = "ts"
    return h, st


def horas_secas(lluvia, umbral, tope):
    wet = lluvia.fillna(0).to_numpy() >= umbral
    idx = np.arange(len(wet))
    ultimo = np.maximum.accumulate(np.where(wet, idx, -1))   # ultima hora mojada <= t
    prev = np.concatenate([[-1], ultimo[:-1]])               # ultima hora mojada <= t-1
    return np.minimum(idx - 1 - prev, tope)


def _procesar(args):
    """Trabajo de un proceso: un archivo -> (estacion, DataFrame por hora, conteos) o (ruta, error)."""
    ruta, calidad_ok, min_validos, max_mm = args
    m = FILE_RE.search(os.path.basename(ruta))
    try:
        h, st = horario_archivo(ruta, calidad_ok, min_validos, max_mm)
        return int(m.group(1)), h.reset_index(), st, None
    except Exception as e:                                   # columnas distintas, archivo danado, etc.
        return None, None, None, (ruta, repr(e))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", required=True, help="carpeta con una subcarpeta por estacion (data/raw/siata)")
    ap.add_argument("--mapa", required=True, help="comuna_estaciones.csv")
    ap.add_argument("--grilla", required=True)
    ap.add_argument("--salida", default="data/procesado")
    ap.add_argument("--calidad-modo", choices=["sensor", "todas", "estricta"], default="sensor",
                    help="regla de calidad: sensor = C (default), todas = A, estricta = B (solo codigos 1 y 2)")
    ap.add_argument("--calidad-ok", default=None, help='opcional: "todas" o lista, p. ej. 1,2 (manda sobre --calidad-modo)')
    ap.add_argument("--min-validos", type=int, default=54, help="minutos distintos con dato por sensor y hora")
    ap.add_argument("--max-mm-lectura", type=float, default=5.0, help="una lectura mayor se considera error del sensor")
    ap.add_argument("--umbral-llueve", type=float, default=0.1)
    ap.add_argument("--tope-secas", type=int, default=72)
    ap.add_argument("--procesos", type=int, default=4, help="procesos en paralelo (1 = sin paralelo)")
    ap.add_argument("--rehacer", action="store_true", help="recalcular la lluvia por estacion aunque exista el cache")
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    if a.calidad_ok is not None:
        calidad_ok = None if a.calidad_ok.strip().lower() == "todas" else [int(x) for x in a.calidad_ok.split(",")]
        regla_desc = "manual (--calidad-ok): " + ("todos los codigos (con dato plausible)" if calidad_ok is None
                                                  else f"solo codigos {calidad_ok} en los dos sensores")
    else:
        calidad_ok = {"sensor": CODIGOS_OK, "todas": None, "estricta": [1, 2]}[a.calidad_modo]
        regla_desc = DESCRIPCION_REGLA[a.calidad_modo]
    regla_txt = f"{regla_desc} | min_validos={a.min_validos} | max_mm_lectura={a.max_mm_lectura}"
    cache = os.path.join(a.salida, "lluvia_horaria_estacion.csv.gz")
    cache_regla = os.path.join(a.salida, "regla_calidad.txt")
    rep = []

    g = pd.read_csv(a.grilla, parse_dates=["ts"])
    horas = pd.date_range(g["ts"].min(), g["ts"].max(), freq="60min")

    # ---- 1) lluvia por estacion y hora ----
    stats_tot, problemas = {}, []
    cache_vale = (os.path.exists(cache) and not a.rehacer and os.path.exists(cache_regla)
                  and open(cache_regla, encoding="utf-8").read() == regla_txt)
    if os.path.exists(cache) and not a.rehacer and not cache_vale:
        print("AVISO: el cache existente no declara esta misma regla de calidad (o se hizo antes de guardarla); se recalcula.")
    if cache_vale:
        est_h = pd.read_csv(cache, parse_dates=["ts"])
        print(f"Usando cache {cache} (misma regla de calidad; use --rehacer para recalcular)")
    else:
        archivos = sorted(glob.glob(os.path.join(a.raw, "*", "Estacion_pluviometrica_*.csv")))
        archivos = [f for f in archivos if FILE_RE.search(os.path.basename(f))]
        if not archivos:
            sys.exit(f"No hay archivos en {a.raw}")
        trabajos = [(f, calidad_ok, a.min_validos, a.max_mm_lectura) for f in archivos]
        piezas, t0 = [], time.time()
        if a.procesos > 1:
            import multiprocessing as mp
            with mp.Pool(a.procesos) as pool:
                it = pool.imap(_procesar, trabajos, chunksize=8)
                resultados = []
                for i, r in enumerate(it, 1):
                    resultados.append(r)
                    if i % 200 == 0:
                        print(f"  {i}/{len(archivos)} archivos ({time.time()-t0:.0f}s)", flush=True)
        else:
            resultados = []
            for i, t in enumerate(trabajos, 1):
                resultados.append(_procesar(t))
                if i % 100 == 0:
                    print(f"  {i}/{len(archivos)} archivos ({time.time()-t0:.0f}s)", flush=True)
        for est, h, st, err in resultados:
            if err:
                problemas.append(err); continue
            h["estacion"] = est
            piezas.append(h)
            for k, v in st.items():
                stats_tot[k] = stats_tot.get(k, 0) + v
        est_h = pd.concat(piezas, ignore_index=True).drop_duplicates(["estacion", "ts"])
        est_h = est_h[["estacion", "ts", "lluvia_mm", "n_sensores", "p1_mm", "p2_mm", "p1_n", "p2_n"]]
        est_h.to_csv(cache, index=False)
        open(cache_regla, "w", encoding="utf-8").write(regla_txt)
        print(f"Archivos leidos: {len(piezas)}; con problemas: {len(problemas)} ({time.time()-t0:.0f}s)")

    series = {int(e): d.set_index("ts")["lluvia_mm"].reindex(horas) for e, d in est_h.groupby("estacion")}

    # ---- 2) y 3) lluvia por comuna ----
    mapa = pd.read_csv(a.mapa)
    piezas = []
    for comuna, grp in mapa.groupby("comuna_cod"):
        cadena = grp.sort_values("rank")["estacion"].astype(int).tolist()
        lluvia = pd.Series(np.nan, index=horas)
        usada = pd.Series(np.nan, index=horas)
        for est in cadena:
            s = series.get(est)
            if s is None:
                continue
            falta = lluvia.isna() & s.notna()
            lluvia[falta] = s[falta]
            usada[falta] = est
        d = pd.DataFrame({"comuna_cod": comuna, "ts": horas, "lluvia_mm": lluvia.values})
        d["lluvia_3h"] = lluvia.rolling(3, min_periods=3).sum().values
        d["lluvia_6h"] = lluvia.rolling(6, min_periods=6).sum().values
        d["lluvia_24h"] = lluvia.rolling(24, min_periods=24).sum().values
        d["horas_secas"] = horas_secas(lluvia, a.umbral_llueve, a.tope_secas)
        d["llueve"] = np.where(lluvia.isna(), np.nan, (lluvia >= a.umbral_llueve).astype(float))
        d["estacion_usada"] = usada.values
        d["estacion_principal"] = cadena[0]
        piezas.append(d)
    ll = pd.concat(piezas, ignore_index=True)
    ll.to_csv(os.path.join(a.salida, "lluvia_comuna_hora.csv.gz"), index=False)

    # ---- 4) union con la grilla ----
    gl = g.merge(ll, on=["comuna_cod", "ts"], how="left")
    gl["lluvia_disponible"] = gl["lluvia_mm"].notna().astype(int)
    ruta_g = os.path.join(a.salida, "grilla_con_lluvia.csv.gz")
    gl.to_csv(ruta_g, index=False)

    # ---- reporte ----
    rep.append("REPORTE DE LLUVIA\n")
    rep.append(f"Periodo de la grilla: {horas[0]} a {horas[-1]} ({len(horas)} horas)")
    rep.append(f"Regla de calidad: {regla_desc}; "
               f"minimo {a.min_validos} minutos distintos por sensor y hora; lectura maxima {a.max_mm_lectura} mm")
    if stats_tot:
        rep.append(f"Lecturas leidas (filas): {stats_tot['filas']:,}. Por sensor, descartadas: negativas/-999 {stats_tot['negativos']:,}; "
                   f"mayores a {a.max_mm_lectura} mm {stats_tot['picos']:,}; por codigo de calidad no permitido {stats_tot['calidad_excluida']:,}")
    if problemas:
        rep.append(f"\nArchivos con problemas ({len(problemas)}): se omitieron")
        rep += [f"  {r}: {e}" for r, e in problemas[:20]]
    rep.append("\nPor estacion: horas con dato | mm por ano | % de horas con lluvia | horas con un solo sensor | total p1/p2 (deberia rondar 1)")
    for e, s in sorted(series.items()):
        v = s.dropna()
        eh = est_h[est_h["estacion"] == e]
        ambos = eh[eh["n_sensores"] == 2]
        ratio = ambos["p1_mm"].sum() / ambos["p2_mm"].sum() if ambos["p2_mm"].sum() > 0 else float("nan")
        solo1 = (eh["n_sensores"] == 1).sum() / max(len(v), 1)
        rep.append(f"  {e:>4}: {len(v)/len(horas):6.1%} | {v.mean()*8766:7.0f} mm/ano | llueve {(v>=a.umbral_llueve).mean():5.1%} | un sensor {solo1:5.1%} | p1/p2 {ratio:5.2f}")
    allv = est_h.dropna(subset=["lluvia_mm"])
    perfil = allv.groupby(allv["ts"].dt.hour)["lluvia_mm"].mean()
    rep.append("\nLluvia media por hora del dia (mm). En Medellin el maximo suele estar en la tarde (14 a 18 h, hora local).")
    rep.append("Si cae entre las 19 y las 23 h, los datos probablemente estan en UTC (habria que restar 5 horas):")
    rep.append("  " + " ".join(f"{h:02d}:{perfil.get(h, np.nan):.3f}" for h in range(24)))
    rep.append(f"  hora del maximo: {int(perfil.idxmax())}")
    anual = allv.assign(anio=allv["ts"].dt.year).groupby("anio")["lluvia_mm"].agg(["mean", "size"])
    rep.append("\nPor ano (todas las estaciones): lluvia media por hora con dato (mm) y horas-estacion con dato")
    rep += [f"  {int(y)}: {r['mean']:.3f} mm/h | {int(r['size']):,} horas" for y, r in anual.iterrows()]
    rep.append("\nPor comuna: % de horas con lluvia disponible y % que uso la estacion principal")
    for c, d in ll.groupby("comuna_cod"):
        disp = d["lluvia_mm"].notna().mean()
        prin = (d["estacion_usada"] == d["estacion_principal"]).mean()
        rep.append(f"  comuna {int(c):>2}: disponible {disp:6.1%} | estacion principal {prin:6.1%}")
    rep.append(f"\nGrilla con lluvia: {len(gl)} filas; con lluvia disponible: {gl['lluvia_disponible'].mean():.1%}")
    txt = "\n".join(rep)
    open(os.path.join(a.salida, "reporte_lluvia.txt"), "w", encoding="utf-8").write(txt)
    print("\n" + txt)
    print("\nListo. Grilla con lluvia en", ruta_g)


if __name__ == "__main__":
    main()
