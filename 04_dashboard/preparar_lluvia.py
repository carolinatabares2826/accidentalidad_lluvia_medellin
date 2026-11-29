#!/usr/bin/env python3
"""
Prepara los numeros de la pestana Lluvia del tablero: escribe datos/lluvia.json.
Esta carpeta ya trae ese archivo generado: solo hay que correr este script si quieren rehacerlo.

Uso (desde la carpeta 04_dashboard, con el repositorio completo):
  python preparar_lluvia.py

Lee dos archivos que ya existen en el repositorio:
  - data/procesado/grilla_con_lluvia.csv.gz: una fila por comuna y hora, con la lluvia de la hora y si hubo accidente (y = 1).
    Es la misma tabla que produce el job de Glue grilla_con_lluvia en AWS (gold_grilla_iceberg).
  - 01_preparacion_datos/salidas_accidentes/incidentes_limpio.csv.gz: un accidente por fila, con su clase, victimas y muertos.

Que calcula (todo es una asociacion observada, no una causa):
  1. Cada comuna-hora se clasifica por la lluvia de ESA hora y de las 3 horas anteriores:
       llueve   = esta hora llovio (0,1 mm o mas, el mismo umbral del resto del proyecto)
       acaba    = no llueve ahora, pero llovio la hora anterior
       hace23   = no llueve ahora ni la hora anterior, pero llovio hace 2 o 3 horas
       seco     = no llovio en esta hora ni en las 3 anteriores   <- la referencia
  2. Comparacion justa: la lluvia no cae igual a todas horas (cae mas de noche), asi que no se compara contra TODAS las horas secas.
     Cada hora con lluvia se compara con las horas secas del mismo grupo: misma comuna, misma hora del dia, mismo tipo de dia
     (laboral, o fin de semana o festivo) y mismo anio. Para cada grupo se calcula el % de horas secas con accidente (p0) y se
     suma lo que se ESPERARIA en las horas con lluvia si hubieran sido secas (E = suma de n_lluvia x p0). La razon es observados / esperados
     (1,16 = 16 % mas de probabilidad de accidente). Se descartan los grupos con menos de 20 horas secas (no alcanzan para estimar p0).
  3. Margen de error al 95 %: se remuestrean DIAS completos dentro de cada anio (bootstrap por dias, 300 repeticiones, semilla fija), con todas
     sus comunas y horas, porque las horas de un mismo dia se parecen entre si; ese margen es entre 7 % y 54 % mas ancho que el que supone horas
     independientes en el total, las franjas, el tipo de dia, la cantidad de lluvia y los anios (en las comunas varia: de 18 % mas angosto a
     17 % mas ancho). El metodo con horas independientes (delta) tambien se guarda como lo_horas y hi_horas. La razon en si no cambia.
  4. Por cada subgrupo (franja de 4 horas, tipo de dia, intensidad, anio, comuna, clase de accidente) se repite lo mismo con la misma referencia.
  5. Cuanto pesa cada factor: la probabilidad de que haya accidente segun la hora del dia, la comuna y el tipo de dia (seccion «peso»).
  6. Gravedad (la pestana no la dibuja; el modelo no la predice): muertos por cada 1.000 victimas con lluvia y en horas secas, con el mismo bootstrap por dias. Tambien se calcula cuantos
     muertos habria con la mezcla de clases de las horas con lluvia pero con la gravedad de cada clase en horas secas.
  7. Comprobaciones (no se dibujan): la razon con el estimador de Mantel-Haenszel y con otras formas de agrupar las horas, sin las
     comunas rurales y solo 2014 a 2019. Quedan en el mismo archivo, en "comprobaciones".
Los accidentes sin comuna (17.334) no estan en la grilla y no entran. Las horas sin dato de lluvia (la hora o las 3 anteriores) tampoco.
"""
import argparse, json, os
import numpy as np, pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.normpath(os.path.join(AQUI, ".."))

UMBRAL_LLUEVE = 0.1                      # mm en la hora; es el de 01_preparacion_datos/lluvia_horaria.py (llueve = 1 si lluvia_mm >= 0,1)
CORTE_LIGERA, CORTE_FUERTE = 2.5, 7.6    # mm en la hora: ligera < 2,5; moderada de 2,5 a 7,6; fuerte > 7,6 (clasificacion habitual de la intensidad de la lluvia)
MIN_SECAS = 20                           # horas secas minimas de un grupo para estimar su p0
ESTRATOS = ["comuna_cod", "hora", "finde", "anio"]
BLOQUES = [(0, 3), (4, 7), (8, 11), (12, 15), (16, 19), (20, 23)]     # franjas de 4 horas (hora de inicio y de fin, incluidas)
NOMBRES_COMUNA = {1: "Popular", 2: "Santa Cruz", 3: "Manrique", 4: "Aranjuez", 5: "Castilla", 6: "Doce de Octubre", 7: "Robledo",
                  8: "Villa Hermosa", 9: "Buenos Aires", 10: "La Candelaria", 11: "Laureles Estadio", 12: "La América", 13: "San Javier",
                  14: "El Poblado", 15: "Guayabal", 16: "Belén", 50: "Palmitas", 60: "San Cristóbal", 70: "Altavista",
                  80: "San Antonio de Prado", 90: "Santa Elena"}        # 1 a 16 = comunas; 50 a 90 = corregimientos (igual que el tablero)
MIN_ACCIDENTES_COMUNA = 1000    # con menos accidentes en todo el periodo la comuna se rotula «pocos casos» (igual que en la pestana Donde)
CLASES = ["Choque", "Atropello", "Caída de ocupante", "Volcamiento", "Otro"]
Z = 1.96


# ---------------------------------------------------------------- lectura
def leer_horas(ruta):
    """Una fila por comuna-hora con su grupo de lluvia (llueve / acaba / hace23 / seco) o None si falta algun dato de lluvia."""
    g = pd.read_csv(ruta, usecols=["comuna_cod", "ts", "n_accidentes", "y", "anio", "dia_semana", "hora", "festivo", "lluvia_mm", "llueve"])
    g["ts"] = pd.to_datetime(g["ts"])
    g = g.sort_values(["comuna_cod", "ts"]).reset_index(drop=True)
    pasos = g.groupby("comuna_cod")["ts"].diff().dropna()
    if not (pasos == pd.Timedelta(hours=1)).all():
        raise SystemExit("La grilla no tiene una fila por cada hora de cada comuna: no se pueden calcular las horas anteriores.")
    for k in (1, 2, 3):
        g[f"w{k}"] = g.groupby("comuna_cod")["llueve"].shift(k)
    g = g.rename(columns={"llueve": "w0"})
    g["finde"] = ((g["dia_semana"] >= 5) | (g["festivo"] == 1)).astype(int)
    completo = g[["w0", "w1", "w2", "w3"]].notna().all(axis=1)
    grupo = np.select([g.w0 == 1,
                       (g.w0 == 0) & (g.w1 == 1),
                       (g.w0 == 0) & (g.w1 == 0) & ((g.w2 == 1) | (g.w3 == 1)),
                       (g.w0 == 0) & (g.w1 == 0) & (g.w2 == 0) & (g.w3 == 0)],
                      ["llueve", "acaba", "hace23", "seco"], default="")
    g["grp"] = np.where(completo, grupo, "")
    g["intensidad"] = np.select([g.lluvia_mm < CORTE_LIGERA, g.lluvia_mm <= CORTE_FUERTE], ["ligera", "moderada"], default="fuerte")
    g.loc[g.grp != "llueve", "intensidad"] = ""
    return g


# ---------------------------------------------------------------- comparacion con horas secas iguales
def comparar(h, expuestas, y="y", estratos=ESTRATOS, min_secas=MIN_SECAS):
    """Observados / esperados de las horas `expuestas` (mascara) frente a las horas secas del mismo grupo. y = columna 0/1 del evento."""
    seca = h[h.grp == "seco"].groupby(estratos)[y].agg(c="sum", n0="size")
    exp = h[expuestas].groupby(estratos)[y].agg(a="sum", n1="size")
    t = exp.join(seca, how="inner")
    t = t[t.n0 >= min_secas]
    p0 = t.c / t.n0
    O, E, N1 = float(t.a.sum()), float((t.n1 * p0).sum()), int(t.n1.sum())
    var_o = float((t.a * (1 - t.a / t.n1)).sum())
    var_e = float((t.n1 ** 2 * p0 * (1 - p0) / t.n0).sum())
    r = O / E
    se = np.sqrt(var_o / O ** 2 + var_e / E ** 2)
    return {"horas": N1, "horas_sin_referencia": int(exp.n1.sum() - N1), "eventos": int(O), "tasa": O / N1, "tasa_esperada": E / N1,
            "razon": r, "lo": r * np.exp(-Z * se), "hi": r * np.exp(Z * se)}


def mantel_haenszel(h, estratos, min_secas=MIN_SECAS):
    """Razon de riesgos de Mantel-Haenszel (varianza de Greenland-Robins): comprobacion con otro estimador."""
    x = h[h.grp.isin(["llueve", "seco"])].assign(m=lambda d: (d.grp == "llueve").astype(int)).groupby(estratos + ["m"]).y.agg(["sum", "size"]).unstack("m", fill_value=0)
    a, c, n1, n0 = x[("sum", 1)], x[("sum", 0)], x[("size", 1)], x[("size", 0)]
    ok = (n1 > 0) & (n0 >= min_secas)
    a, c, n1, n0 = a[ok], c[ok], n1[ok], n0[ok]
    N = n1 + n0
    num, den = float((a * n0 / N).sum()), float((c * n1 / N).sum())
    r = num / den
    var = float(((n1 * n0 * (a + c) - a * c * N) / N ** 2).sum()) / (num * den)
    return {"razon": r, "lo": r * np.exp(-Z * np.sqrt(var)), "hi": r * np.exp(Z * np.sqrt(var))}


def wilson(k, n, z=Z):
    p = k / n
    centro = (p + z * z / (2 * n)) / (1 + z * z / n)
    mitad = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(centro - mitad, 0.0), centro + mitad



# ---------------------------------------------------------------- margen de error: bootstrap por dias
def bootstrap_por_dias(h, acc, repeticiones=300, semilla=1):
    """Margen de error (95 %, percentiles) remuestreando DIAS completos. Devuelve {nombre: (lo, hi)} para la razon global, cada franja,
    cada tipo de intensidad (y lo que pasa despues de la lluvia), cada anio, cada clase de accidente y cada tipo de dia, y para los muertos por mil victimas."""
    n_com = h.comuna_cod.nunique()
    n_horas = len(h) // n_com
    if n_horas % 24 or h.ts.iloc[0].hour != 0:
        raise SystemExit("La grilla debe empezar a las 00:00 y tener dias completos para poder remuestrear dias.")
    n_dias = n_horas // 24

    def tensor(x):                                   # (comuna, hora) -> (dia, comuna, hora del dia)
        return np.asarray(x, np.float32).reshape(n_com, n_dias, 24).transpose(1, 0, 2)

    grp = h.grp.to_numpy()
    y = h.y.to_numpy()
    seco, llueve = grp == "seco", grp == "llueve"
    caracteristicas = h.iloc[::n_horas].reset_index(drop=True)                # primera hora de cada comuna: solo para el calendario
    dia = h.iloc[:n_horas]
    finde_dia = dia.finde.to_numpy().reshape(n_dias, 24)[:, 0]
    anio_dia = dia.anio.to_numpy().reshape(n_dias, 24)[:, 0]
    n0, c0 = tensor(seco), tensor(seco & (y == 1))
    inten = {"ligera": llueve & (h.intensidad == "ligera").to_numpy(), "moderada": llueve & (h.intensidad == "moderada").to_numpy(),
             "fuerte": llueve & (h.intensidad == "fuerte").to_numpy(), "acaba": grp == "acaba", "hace23": grp == "hace23"}
    base = {"n1": tensor(llueve), "a1": tensor(llueve & (y == 1))}
    por_int = {k: (tensor(m), tensor(m & (y == 1))) for k, m in inten.items()}
    por_clase = {}
    for c in CLASES:
        ev = acc[acc.clase == c][["comuna_cod", "ts"]].drop_duplicates().assign(e=1)
        z = h[["comuna_cod", "ts"]].merge(ev, on=["comuna_cod", "ts"], how="left")["e"].fillna(0).to_numpy() == 1
        por_clase[c] = (tensor(llueve & z), tensor(seco & z))      # con lluvia / en horas secas: cada clase tiene su propia referencia
    grupos = [np.where((finde_dia == f) & (anio_dia == a))[0] for f in (0, 1) for a in sorted(set(anio_dia))]
    anios = {a: i for i, a in enumerate(sorted(set(anio_dia)))}

    # muertos por mil victimas: por dia, las victimas y los muertos de los accidentes en horas con lluvia y en horas secas
    codigo = np.zeros(len(h), int)
    codigo[llueve], codigo[seco] = 1, 2
    comuna_pos = {c: i for i, c in enumerate(sorted(h.comuna_cod.unique()))}
    cc = acc.comuna_cod.map(comuna_pos).to_numpy()
    hh = ((acc.ts - h.ts.iloc[0]) / pd.Timedelta(hours=1)).round().astype(int).to_numpy()
    cod_acc = codigo[cc * n_horas + hh]
    dia_acc = hh // 24
    vic = {k: np.bincount(dia_acc[cod_acc == k], weights=acc.n_victimas.to_numpy()[cod_acc == k], minlength=n_dias) for k in (1, 2)}
    mue = {k: np.bincount(dia_acc[cod_acc == k], weights=acc.n_muertos.to_numpy()[cod_acc == k], minlength=n_dias) for k in (1, 2)}

    nombres = ["global"] + [f"franja_{a}" for a, _ in BLOQUES] + [f"intensidad_{k}" for k in inten] + [f"anio_{a}" for a in anios] + [f"clase_{c}" for c in CLASES] + ["tipo_dia_0", "tipo_dia_1"]

    def una_vez(w):
        O, E = {k: 0.0 for k in nombres}, {k: 0.0 for k in nombres}
        Oc, Ec = np.zeros(n_com), np.zeros(n_com)                    # por comuna (en el orden de las comunas de la grilla)

        def suma(nombre, a1, n1, p0, ok):
            m = ok & (n1 > 0)
            O[nombre] += float(a1[m].sum()); E[nombre] += float((n1 * p0)[m].sum())
        for idx in grupos:
            if len(idx) == 0:
                continue
            wi = w[idx]
            N0, C0 = np.tensordot(wi, n0[idx], axes=(0, 0)), np.tensordot(wi, c0[idx], axes=(0, 0))
            ok = N0 >= MIN_SECAS
            p0 = np.where(ok, C0 / np.maximum(N0, 1), 0.0)
            n1, a1 = np.tensordot(wi, base["n1"][idx], axes=(0, 0)), np.tensordot(wi, base["a1"][idx], axes=(0, 0))
            suma("global", a1, n1, p0, ok)
            mc = ok & (n1 > 0)
            Oc += np.where(mc, a1, 0.0).sum(axis=1)
            Ec += np.where(mc, n1 * p0, 0.0).sum(axis=1)
            for a, b in BLOQUES:
                suma(f"franja_{a}", a1[:, a:b + 1], n1[:, a:b + 1], p0[:, a:b + 1], ok[:, a:b + 1])
            suma(f"anio_{int(anio_dia[idx[0]])}", a1, n1, p0, ok)
            suma(f"tipo_dia_{int(finde_dia[idx[0]])}", a1, n1, p0, ok)
            for k, (tn, ta) in por_int.items():
                suma(f"intensidad_{k}", np.tensordot(wi, ta[idx], axes=(0, 0)), np.tensordot(wi, tn[idx], axes=(0, 0)), p0, ok)
            for c, (ta, tc0) in por_clase.items():
                p0c = np.where(ok, np.tensordot(wi, tc0[idx], axes=(0, 0)) / np.maximum(N0, 1), 0.0)
                suma(f"clase_{c}", np.tensordot(wi, ta[idx], axes=(0, 0)), n1, p0c, ok)
        r = {k: O[k] / E[k] for k in nombres}
        with np.errstate(divide="ignore", invalid="ignore"):
            r["comunas"] = np.where(Ec > 0, Oc / Ec, np.nan)
        return r

    rng = np.random.default_rng(semilla)
    dias_de = [np.where(anio_dia == a)[0] for a in sorted(set(anio_dia))]
    punto = una_vez(np.ones(n_dias))                 # con todos los dias una vez cada uno debe salir la razon que ya calculamos
    razones = {k: [] for k in nombres + ["comunas"]}
    mil = {1: [], 2: []}
    for _ in range(repeticiones):
        w = np.zeros(n_dias)
        for d in dias_de:                            # se remuestrean dias dentro de cada anio (los anios no se mezclan)
            w[d] = np.bincount(rng.integers(0, len(d), len(d)), minlength=len(d))
        r = una_vez(w)
        for k in nombres + ["comunas"]:
            razones[k].append(r[k])
        for k in (1, 2):
            mil[k].append(1000 * float((w * mue[k]).sum()) / float((w * vic[k]).sum()))
    ic = {k: tuple(float(x) for x in np.percentile(v, [2.5, 97.5])) for k, v in razones.items() if k != "comunas"}
    ic["comunas"] = np.nanpercentile(np.array(razones["comunas"]), [2.5, 97.5], axis=0)       # (2, n_comunas)
    ic["muertos_por_mil_lluvia"] = tuple(float(x) for x in np.percentile(mil[1], [2.5, 97.5]))
    ic["muertos_por_mil_seca"] = tuple(float(x) for x in np.percentile(mil[2], [2.5, 97.5]))
    ic["_punto"] = punto
    return ic


def con_margen_por_dias(res, ic):
    """Reemplaza el margen de error (lo, hi) de cada fila por el del bootstrap por dias; el calculado con horas independientes queda en lo_horas y hi_horas."""
    punto = ic.pop("_punto")
    for i, f in enumerate(res["comunas"]):                                        # las comunas van en el mismo orden que en la grilla
        if abs(punto["comunas"][i] - f["razon"]) > 1e-9:
            raise SystemExit(f"El bootstrap no reproduce la razon de la comuna {f['comuna']}: {punto['comunas'][i]:.6f} contra {f['razon']:.6f}")
        f["lo_horas"], f["hi_horas"] = f["lo"], f["hi"]
        f["lo"], f["hi"] = float(ic["comunas"][0][i]), float(ic["comunas"][1][i])

    def poner(fila, clave):
        if abs(punto[clave] - fila["razon"]) > 1e-9:
            raise SystemExit(f"El bootstrap no reproduce la razon de {clave}: {punto[clave]:.6f} contra {fila['razon']:.6f}")
        lo, hi = ic[clave]
        if not lo <= fila["razon"] <= hi:
            raise SystemExit(f"La razon de {clave} ({fila['razon']:.3f}) queda fuera de su margen de error ({lo:.3f} a {hi:.3f})")
        fila["lo_horas"], fila["hi_horas"] = fila["lo"], fila["hi"]
        fila["lo"], fila["hi"] = lo, hi
    poner(res["global"], "global")
    for f in res["franjas"]:
        poner(f, f"franja_{f['desde']}")
    for f in res["intensidad"]:
        poner(f, f"intensidad_{f['clave']}")
    for f in res["anios"]:
        poner(f, f"anio_{f['anio']}")
    for f in res["clases"]:
        poner(f, f"clase_{f['clase']}")
    for f in res["tipo_dia"]:
        poner(f, f"tipo_dia_{f['finde']}")
    for nombre, clave in (("seca", "muertos_por_mil_seca"), ("lluvia", "muertos_por_mil_lluvia")):
        s = res["gravedad"][nombre]
        s["lo_wilson"], s["hi_wilson"] = s["lo"], s["hi"]
        s["lo"], s["hi"] = ic[clave]


# ---------------------------------------------------------------- calculos por seccion
def seccion_global(h):
    seca = h[h.grp == "seco"]
    r = comparar(h, h.grp == "llueve")
    todas = h[h.grp != ""]
    noche = lambda d: float(((d.hora >= 20) | (d.hora <= 3)).mean())
    r.update({"horas_secas": int(len(seca)), "tasa_seca_cruda": float(seca.y.mean()),
              "pct_lluvia_8pm_a_4am": noche(h[h.grp == "llueve"]), "pct_todas_8pm_a_4am": noche(todas),
              "horas_acaba": int((h.grp == "acaba").sum()), "horas_hace23": int((h.grp == "hace23").sum()),
              "horas_sin_dato": int((h.grp == "").sum()), "horas_total": int(len(h))})
    return r


def seccion_franjas(h):
    out = []
    for a, b in BLOQUES:
        r = comparar(h, (h.grp == "llueve") & h.hora.between(a, b))
        out.append({"desde": a, "hasta": b, **r})
    return out


def seccion_intensidad(h):
    filas = []
    for clave in ("ligera", "moderada", "fuerte"):
        filas.append({"clave": clave, **comparar(h, (h.grp == "llueve") & (h.intensidad == clave))})
    filas.append({"clave": "acaba", **comparar(h, h.grp == "acaba")})
    filas.append({"clave": "hace23", **comparar(h, h.grp == "hace23")})
    return filas


def seccion_anios(h):
    return [{"anio": int(a), **comparar(h, (h.grp == "llueve") & (h.anio == a))} for a in sorted(h.anio.unique())]


def seccion_tipo_dia(h):
    """Aumento con lluvia en dias laborales (finde = 0) y en fines de semana y festivos (finde = 1)."""
    return [{"finde": f, **comparar(h, (h.grp == "llueve") & (h.finde == f))} for f in (0, 1)]


def seccion_peso(h):
    """Cuanto cambia la probabilidad de que haya un accidente en una comuna y hora segun la hora del dia, la comuna, el tipo de dia y la lluvia.
    Para hora, comuna y tipo de dia: la probabilidad en el caso mas y menos riesgoso, de TODAS las horas con dato de lluvia.
    Para la lluvia: el aumento ya calculado contra horas secas iguales (no la diferencia cruda, que mezcla la hora del dia)."""
    u = h[h.grp != ""]
    por_hora = u.groupby("hora").y.mean()
    por_comuna = u[u.comuna_cod <= 16].groupby("comuna_cod").y.mean()
    por_tipo = u.groupby("finde").y.mean()
    hmax, hmin = int(por_hora.idxmax()), int(por_hora.idxmin())
    cmax, cmin = int(por_comuna.idxmax()), int(por_comuna.idxmin())
    return {"hora": {"mas": hmax, "menos": hmin, "p_mas": float(por_hora.max()), "p_menos": float(por_hora.min()),
                     "veces": float(por_hora.max() / por_hora.min())},
            "comuna": {"mas": NOMBRES_COMUNA[cmax], "menos": NOMBRES_COMUNA[cmin], "p_mas": float(por_comuna.max()),
                       "p_menos": float(por_comuna.min()), "veces": float(por_comuna.max() / por_comuna.min())},
            "tipo_dia": {"p_laboral": float(por_tipo[0]), "p_finde": float(por_tipo[1]), "veces": float(por_tipo.max() / por_tipo.min())},
            "horas_usadas": int(len(u))}


def seccion_comunas(h):
    """Aumento con lluvia en cada comuna (las horas se comparan con horas secas de la misma comuna, hora, tipo de dia y anio)."""
    out = []
    for c in sorted(h.comuna_cod.unique()):
        d = h[h.comuna_cod == c]
        r = comparar(d, d.grp == "llueve")
        out.append({"cod": int(c), "comuna": NOMBRES_COMUNA[int(c)], "accidentes": int(d.n_accidentes.sum()),
                    "pocos_casos": bool(d.n_accidentes.sum() < MIN_ACCIDENTES_COMUNA), **r})
    return out


def leer_accidentes(ruta):
    i = pd.read_csv(ruta, low_memory=False, usecols=["clase", "comuna_cod", "ts", "n_victimas", "n_muertos"])
    n_total = len(i)
    i = i.dropna(subset=["comuna_cod"]).copy()
    i["comuna_cod"] = i["comuna_cod"].astype(int)
    i["ts"] = pd.to_datetime(i["ts"])
    i["clase"] = i["clase"].replace({"Incendio": "Otro", "Caida Ocupante": "Caída de ocupante"})     # 24 incendios se suman a «Otro» (igual que el tablero)
    if not set(i["clase"]) <= set(CLASES):
        raise SystemExit("Hay clases de accidente nuevas: " + str(sorted(set(i["clase"]) - set(CLASES))))
    return i, n_total


def seccion_clases(h, acc):
    out = []
    for c in CLASES:
        n = acc[acc.clase == c].groupby(["comuna_cod", "ts"]).size().rename("nc")
        d = h.join(n, on=["comuna_cod", "ts"])
        d["yc"] = (d["nc"].fillna(0) > 0).astype(int)
        out.append({"clase": c, **comparar(d, d.grp == "llueve", y="yc")})
    return out


def seccion_gravedad(h, acc):
    m = acc.merge(h[["comuna_cod", "ts", "grp"]], on=["comuna_cod", "ts"], how="inner")
    m = m[m.grp.isin(["llueve", "seco"])]
    sec, llu = m[m.grp == "seco"], m[m.grp == "llueve"]

    def tasa(d):
        v, mu = int(d.n_victimas.sum()), int(d.n_muertos.sum())
        lo, hi = wilson(mu, v)
        return {"accidentes": int(len(d)), "victimas": v, "muertos": mu, "por_mil": 1000 * mu / v, "lo": 1000 * lo, "hi": 1000 * hi}

    letal = sec.groupby("clase").n_muertos.sum() / sec.groupby("clase").n_victimas.sum()                    # gravedad de cada clase en horas secas
    mezcla = llu.groupby("clase").n_victimas.sum() / llu.n_victimas.sum()                                  # mezcla de victimas con lluvia
    return {"seca": tasa(sec), "lluvia": tasa(llu),
            "lluvia_con_gravedad_seca": float(1000 * (letal.reindex(CLASES).fillna(0) * mezcla.reindex(CLASES).fillna(0)).sum()),
            "letalidad_seca_por_mil": {c: float(1000 * letal.get(c, 0)) for c in CLASES},
            "mezcla_victimas_lluvia": {c: float(mezcla.get(c, 0)) for c in CLASES},
            "mezcla_victimas_seca": {c: float(sec[sec.clase == c].n_victimas.sum() / sec.n_victimas.sum()) for c in CLASES},
            "accidentes_usados": int(len(m)), "accidentes_otras_horas": int(len(acc.merge(h[["comuna_cod", "ts", "grp"]], on=["comuna_cod", "ts"])) - len(m))}


def comprobaciones(h):
    llueve = h.grp == "llueve"
    variantes = {"comuna, hora, tipo de dia y anio (la que se usa)": ESTRATOS,
                 "comuna, hora y tipo de dia (sin anio)": ["comuna_cod", "hora", "finde"],
                 "comuna, hora, dia de la semana, festivo y anio": ["comuna_cod", "hora", "dia_semana", "festivo", "anio"],
                 "comuna, hora, tipo de dia y mes (sin anio)": ["comuna_cod", "hora", "finde", "mes_"],
                 "hora, tipo de dia, anio y mes (sin comuna)": ["hora", "finde", "anio", "mes_"]}
    h = h.assign(mes_=h.ts.dt.month)
    out = {"variantes": {}}
    for nombre, est in variantes.items():
        r = comparar(h, llueve, estratos=est)
        m = mantel_haenszel(h, est)
        out["variantes"][nombre] = {"razon": r["razon"], "lo": r["lo"], "hi": r["hi"], "razon_mantel_haenszel": m["razon"],
                                    "lo_mh": m["lo"], "hi_mh": m["hi"], "grupos_sin_referencia_horas": r["horas_sin_referencia"]}
    sin_rurales = h[h.comuna_cod <= 16]
    out["solo_16_comunas_urbanas"] = {k: v for k, v in comparar(sin_rurales, sin_rurales.grp == "llueve").items() if k in ("razon", "lo", "hi", "horas")}
    antes = h[h.anio <= 2019]
    out["solo_2014_a_2019"] = {k: v for k, v in comparar(antes, antes.grp == "llueve").items() if k in ("razon", "lo", "hi", "horas")}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grilla", default=os.path.join(RAIZ, "data", "procesado", "grilla_con_lluvia.csv.gz"))
    ap.add_argument("--accidentes", default=os.path.join(RAIZ, "01_preparacion_datos", "salidas_accidentes", "incidentes_limpio.csv.gz"))
    ap.add_argument("--salida", default=os.path.join(AQUI, "datos"))
    ap.add_argument("--repeticiones", type=int, default=300, help="repeticiones del bootstrap por dias (el margen de error del tablero usa 300)")
    a = ap.parse_args()
    for ruta in (a.grilla, a.accidentes):
        if not os.path.exists(ruta):
            raise SystemExit(f"No encuentro {ruta}. Corran este script con el repositorio completo (o indiquen --grilla y --accidentes).")

    h = leer_horas(a.grilla)
    acc, n_acc_total = leer_accidentes(a.accidentes)
    usadas = h[h.grp != ""]

    # el mismo conteo por dos caminos: accidentes de la grilla en horas con dato de lluvia = accidentes con comuna que caen en esas horas
    n_grilla = int(usadas.n_accidentes.sum())
    n_unidos = int(len(acc.merge(usadas[["comuna_cod", "ts"]], on=["comuna_cod", "ts"])))
    if n_grilla != n_unidos:
        raise SystemExit(f"Los accidentes de la grilla ({n_grilla}) y los del archivo de accidentes ({n_unidos}) no coinciden.")

    res = {"global": seccion_global(h), "franjas": seccion_franjas(h), "intensidad": seccion_intensidad(h), "anios": seccion_anios(h),
           "tipo_dia": seccion_tipo_dia(h), "peso": seccion_peso(h),
           "clases": seccion_clases(h, acc), "gravedad": seccion_gravedad(h, acc), "comunas": seccion_comunas(h),
           "cobertura": {"accidentes_en_el_archivo": int(n_acc_total), "accidentes_con_comuna": int(len(acc)),
                         "accidentes_sin_comuna": int(n_acc_total - len(acc)), "accidentes_con_dato_de_lluvia": n_grilla,
                         "comunas": int(h.comuna_cod.nunique()), "desde": str(h.ts.min().date()), "hasta": str(h.ts.max().date())},
           "comprobaciones": comprobaciones(h)}
    res["cobertura"]["repeticiones_bootstrap_por_dias"] = a.repeticiones
    con_margen_por_dias(res, bootstrap_por_dias(h, acc, a.repeticiones))

    def limpio(x):
        if isinstance(x, dict):
            return {k: limpio(v) for k, v in x.items()}
        if isinstance(x, list):
            return [limpio(v) for v in x]
        if isinstance(x, (np.integer,)):
            return int(x)
        if isinstance(x, (np.floating, float)):
            return round(float(x), 6)
        return x

    os.makedirs(a.salida, exist_ok=True)
    ruta = os.path.join(a.salida, "lluvia.json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(limpio(res), f, ensure_ascii=False, indent=1)
    g = res["global"]
    print(f"horas con lluvia: {g['horas']:,} | secas (referencia): {g['horas_secas']:,} | razon {g['razon']:.3f} ({g['lo']:.3f} a {g['hi']:.3f})")
    print("listo ->", ruta)


if __name__ == "__main__":
    main()
