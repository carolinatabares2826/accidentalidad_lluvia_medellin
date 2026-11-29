#!/usr/bin/env python3
"""
Auditoria de los archivos de SIATA: que se encontro y que se descarto, por archivo y por estacion.
NO modifica ningun archivo crudo; solo cuenta. Sirve de evidencia para el informe.

Uso:
  python 01_preparacion_datos/auditoria_siata.py --raw data/raw/siata --salida data/procesado
Genera en --salida:
  auditoria_archivos_siata.csv         una fila por archivo mensual
  auditoria_estaciones.csv             resumen por estacion
  auditoria_lecturas_mayores_5mm.csv   cada lectura imposible (> 5 mm en una lectura)
  auditoria_codigos_calidad.csv        filas por codigo de calidad, su significado (Tabla 4 del SIATA) y que sensores usa la regla C
Requiere: pandas, numpy. Usa lluvia_horaria.py (misma carpeta) para contar horas con dato suficiente, con la regla C de calidad
(por sensor): columnas horas_con_dato y horas_sin_dato_suficiente.
"""
import argparse, glob, os, sys
import multiprocessing as mp
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lluvia_horaria as L   # noqa: E402

MAX_MM, MIN_VALIDOS = 5.0, 54

# Tabla 4 de "Generalidades - Repositorio de Datos" (SIATA, P-GAA-SIATA-107 v01)
SIGNIFICADO = {
    1: "Confiable, dato en tiempo real",
    2: "Confiable, dato no obtenido en tiempo real",
    151: "Dudosa en tiempo real, ambos pluviometros",
    1511: "Dudosa en tiempo real, pluviometro 1 (p1)",
    1512: "Dudosa en tiempo real, pluviometro 2 (p2)",
    251: "Dudosa, dato no obtenido en tiempo real, ambos pluviometros",
    2511: "Dudosa, dato no obtenido en tiempo real, p1",
    2512: "Dudosa, dato no obtenido en tiempo real, p2",
    15110: "Dudosa en tiempo real, p1, comparado con el radar",
    15120: "Dudosa en tiempo real, p2, comparado con el radar",
    1510: "Dudosa en tiempo real, ambos, comparado con el radar",
    25110: "Dudosa, no obtenido en tiempo real, p1, comparado con el radar",
    25120: "Dudosa, no obtenido en tiempo real, p2, comparado con el radar",
    2510: "Dudosa, no obtenido en tiempo real, ambos, comparado con el radar",
}


def auditar(ruta):
    est, anio, mes = (int(x) for x in L.FILE_RE.search(os.path.basename(ruta)).groups())
    base = {"estacion": est, "anio": anio, "mes": mes, "archivo": os.path.basename(ruta)}
    try:
        df = pd.read_csv(ruta, usecols=L.COLS)
    except Exception as e:
        return {**base, "error": repr(e)}, [], {}
    t = pd.to_datetime(df["fecha_hora"], errors="coerce")
    p1, p2 = pd.to_numeric(df["p1"], errors="coerce"), pd.to_numeric(df["p2"], errors="coerce")
    cal = pd.to_numeric(df["calidad"], errors="coerce")
    minutos = t.dt.floor("min").nunique()
    dias = pd.Period(f"{anio}-{mes:02d}").days_in_month
    h, _ = L.horario_archivo(ruta, L.CODIGOS_OK, MIN_VALIDOS, MAX_MM)   # regla C (por sensor)
    con_dato = int(h["lluvia_mm"].notna().sum())
    mayores = (p1 > MAX_MM) | (p2 > MAX_MM)
    r = {**base, "filas": len(df), "minutos_con_fila": int(minutos), "minutos_esperados": dias * 1440,
         "filas_extra_en_mismo_minuto": len(df) - int(minutos),
         "p1_sin_dato_menos999": int((p1 == -999).sum()), "p2_sin_dato_menos999": int((p2 == -999).sum()),
         "otros_negativos": int(((p1 < 0) & (p1 != -999)).sum() + ((p2 < 0) & (p2 != -999)).sum()),
         "lecturas_mayores_5mm": int((p1 > MAX_MM).sum() + (p2 > MAX_MM).sum()),
         "valor_maximo": float(np.nanmax([p1.max(), p2.max()])),
         "filas_calidad_1_o_2": int(cal.isin([1, 2]).sum()), "filas_calidad_151": int((cal == 151).sum()),
         "filas_otros_codigos": int((~cal.isin([1, 2, 151])).sum()),
         "horas_esperadas": dias * 24, "horas_con_dato": con_dato, "horas_sin_dato_suficiente": dias * 24 - con_dato}
    det = df.loc[mayores, ["fecha_hora", "p1", "p2", "calidad"]].assign(estacion=est, archivo=base["archivo"]).to_dict("records")
    cods = {("(vacio)" if pd.isna(k) else int(k)): int(v) for k, v in cal.value_counts(dropna=False).items()}
    return r, det, cods


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", required=True)
    ap.add_argument("--salida", default="data/procesado")
    ap.add_argument("--procesos", type=int, default=2)
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    archivos = sorted(f for f in glob.glob(os.path.join(a.raw, "*", "Estacion_pluviometrica_*.csv")) if L.FILE_RE.search(os.path.basename(f)))
    with mp.Pool(a.procesos) as pool:
        res = pool.map(auditar, archivos, chunksize=8)
    filas = pd.DataFrame([r for r, _, _ in res])
    det = pd.DataFrame([d for _, ds, _ in res for d in ds])
    cont = {}
    for _, _, cods in res:
        for k, v in cods.items():
            cont[k] = cont.get(k, 0) + v
    tot_filas = sum(cont.values())
    cod = pd.DataFrame([{"codigo": k, "significado_siata": SIGNIFICADO.get(k, "NO esta en la Tabla 4 del SIATA"), "filas": cont.get(k, 0),
                         "pct_filas": round(cont.get(k, 0) / tot_filas * 100, 4),
                         "regla_C_usa_p1": "si" if k in L.CODIGOS_OK["p1"] else "no",
                         "regla_C_usa_p2": "si" if k in L.CODIGOS_OK["p2"] else "no"}
                        for k in sorted(set(SIGNIFICADO) | set(cont), key=lambda x: (-cont.get(x, 0), str(x)))])
    cod.to_csv(os.path.join(a.salida, "auditoria_codigos_calidad.csv"), index=False, encoding="utf-8-sig")
    filas.to_csv(os.path.join(a.salida, "auditoria_archivos_siata.csv"), index=False, encoding="utf-8-sig")
    det.to_csv(os.path.join(a.salida, "auditoria_lecturas_mayores_5mm.csv"), index=False, encoding="utf-8-sig")
    f = filas
    est = f.groupby("estacion").agg(
        archivos=("archivo", "size"), filas=("filas", "sum"), filas_extra=("filas_extra_en_mismo_minuto", "sum"),
        archivos_con_filas_extra=("filas_extra_en_mismo_minuto", lambda s: int((s > 0).sum())),
        lecturas_menos999=("p1_sin_dato_menos999", "sum"), lecturas_mayores_5mm=("lecturas_mayores_5mm", "sum"),
        filas_calidad_no_1_2=("filas_calidad_151", "sum"), horas_esperadas=("horas_esperadas", "sum"), horas_con_dato=("horas_con_dato", "sum"))
    est["lecturas_menos999"] += f.groupby("estacion")["p2_sin_dato_menos999"].sum()
    est["filas_calidad_no_1_2"] += f.groupby("estacion")["filas_otros_codigos"].sum()
    est["%_horas_con_dato"] = (est["horas_con_dato"] / est["horas_esperadas"] * 100).round(1)
    est.to_csv(os.path.join(a.salida, "auditoria_estaciones.csv"), encoding="utf-8-sig")
    pd.set_option("display.width", 220)
    print(f"Archivos auditados: {len(f)}")
    print(f"Lecturas sin dato (-999): {int(f.p1_sin_dato_menos999.sum() + f.p2_sin_dato_menos999.sum()):,} en {int(((f.p1_sin_dato_menos999 + f.p2_sin_dato_menos999) > 0).sum())} archivos")
    print(f"Otros negativos: {int(f.otros_negativos.sum()):,}")
    print(f"Lecturas mayores a {MAX_MM} mm: {int(f.lecturas_mayores_5mm.sum()):,} en {int((f.lecturas_mayores_5mm > 0).sum())} archivos; maximo {f.valor_maximo.max():,.1f} mm")
    print(f"Archivos con filas extra en el mismo minuto: {int((f.filas_extra_en_mismo_minuto > 0).sum())}; filas extra: {int(f.filas_extra_en_mismo_minuto.sum()):,}")
    print(f"Filas con calidad 1 o 2: {int(f.filas_calidad_1_o_2.sum()):,}; calidad 151: {int(f.filas_calidad_151.sum()):,}; otros codigos: {int(f.filas_otros_codigos.sum()):,}")
    print(f"Horas esperadas: {int(f.horas_esperadas.sum()):,}; con dato suficiente (regla C): {int(f.horas_con_dato.sum()):,} ({f.horas_con_dato.sum()/f.horas_esperadas.sum():.1%})")
    print("\nCodigos de calidad (Tabla 4 del SIATA):\n" + cod.to_string(index=False))
    print("\nPor estacion:\n" + est.to_string())
    print("\nLos 10 archivos con mas lecturas mayores a 5 mm:\n" + f.nlargest(10, "lecturas_mayores_5mm")[["archivo", "lecturas_mayores_5mm", "valor_maximo"]].to_string(index=False))
    print("\nLos 10 archivos con mas lecturas -999:\n" + f.assign(m999=f.p1_sin_dato_menos999 + f.p2_sin_dato_menos999).nlargest(10, "m999")[["archivo", "m999"]].to_string(index=False))


if __name__ == "__main__":
    main()
