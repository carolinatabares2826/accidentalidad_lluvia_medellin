#!/usr/bin/env python3
"""
Prepara los datos del tablero: una fila por VICTIMA, limpia y liviana.

Lee la base original de MEData (Mede_Victimas_inci.csv) y escribe datos/victimas.csv.gz.
Esta carpeta ya trae ese archivo generado: solo hay que correr este script si quieren rehacerlo.

Uso (desde la carpeta 04_dashboard):
  python preparar_datos.py --entrada RUTA/Mede_Victimas_inci.csv

Que hace (y nada mas; no se inventan ni se corrigen valores):
  1. Quita las filas totalmente vacias (la exportacion trae unas 812.000 filas en blanco al final).
  2. Fechas dd/mm/aaaa -> anio, mes y dia de la semana (el dia de la semana del archivo coincide con la fecha en todas las filas).
  3. Unifica escritura: "Sin Inf" y "Sin inf" -> "Sin dato"; "Acompanante de Motocicleta" y "...motocicleta" -> uno solo.
  4. La hora sale de la columna Hora y, si dice "Sin Inf" (7 filas), de los dos primeros digitos de Hora_incidente.
  5. La comuna "Sin Inf" queda como "Sin dato": cuenta en los totales de la ciudad, pero no sale en la pestana Donde.
  6. Marca los corregimientos con "(corr.)".
  7. Un accidente (incidente) es un Radicado distinto (queda como un codigo interno).
  8. Se descartan los registros sin Radicado o sin hora en ninguna de las dos columnas: son los mismos que descarta el pipeline del
     modelo (03_aws/glue/accidentes_silver.py), asi el tablero y el modelo cuentan los mismos accidentes y victimas.
No se eliminan filas repetidas: dos personas con el mismo perfil en un mismo accidente son filas identicas y ambas son validas.
"""
import argparse, json, os
import numpy as np, pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))

QUIEN = {"Motociclista": "Motociclista", "Acompañante de Motocicleta": "Acompañante de moto",
         "Acompañante de motocicleta": "Acompañante de moto", "Peatón": "Peatón", "Pasajero": "Pasajero",
         "Conductor": "Conductor", "Ciclista": "Ciclista"}
CORREGIMIENTOS = {"Palmitas", "San Cristóbal", "Altavista", "San Antonio de Prado", "Santa Elena"}


def buscar_entrada():
    for ruta in (os.path.join(AQUI, "Mede_Victimas_inci.csv"), os.path.join(AQUI, "..", "Mede_Victimas_inci.csv"),
                 os.path.join(AQUI, "..", "data", "raw", "Mede_Victimas_inci.csv")):
        if os.path.exists(ruta):
            return ruta
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--entrada", default=buscar_entrada(), help="ruta de Mede_Victimas_inci.csv")
    ap.add_argument("--salida", default=os.path.join(AQUI, "datos"))
    a = ap.parse_args()
    if not a.entrada or not os.path.exists(a.entrada):
        raise SystemExit("No encuentro Mede_Victimas_inci.csv. Indiquen la ruta con --entrada RUTA/Mede_Victimas_inci.csv")
    os.makedirs(a.salida, exist_ok=True)

    crudo = pd.read_csv(a.entrada, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    d = crudo[crudo["Gravedad_victima"].str.strip() != ""].copy()
    n_vacias = len(crudo) - len(d)

    # Misma regla de descarte que el pipeline del modelo (accidentes_silver.py): la hora sale de la columna Hora y, si no esta, de los
    # dos primeros digitos de Hora_incidente; se descartan los registros sin Radicado o sin hora en ninguna de las dos columnas.
    hora = pd.to_numeric(d["Hora"], errors="coerce").fillna(pd.to_numeric(d["Hora_incidente"].str[:2], errors="coerce"))
    rad = d["Radicado"].str.strip()
    sin_rad, sin_hora = rad == "", hora.isna()
    incompleto = sin_rad | sin_hora
    descartes = {"registros_descartados": int(incompleto.sum()), "sin_radicado": int(sin_rad.sum()), "sin_hora": int(sin_hora.sum()),
                 "muertos_descartados": int((incompleto & (d["Gravedad_victima"] == "Muertos")).sum())}
    d, hora, rad = d[~incompleto].copy(), hora[~incompleto], rad[~incompleto]

    fecha = pd.to_datetime(d["Fecha_incidente"], format="%d/%m/%Y")
    # El Radicado se trata como texto (algunos son numeros de 20 digitos que un decimal no distingue) y se cambia por un codigo interno.
    radicado = pd.Series(pd.factorize(rad)[0], index=rad.index)

    comuna = d["Comuna"].str.replace(r"^\d+ - ", "", regex=True).str.replace("Corregimiento de ", "", regex=False)
    comuna = comuna.str.replace("San Sebastián de Palmitas", "Palmitas", regex=False)
    comuna = comuna.where(comuna != "Sin Inf", "Sin dato")
    comuna = np.where(comuna.isin(CORREGIMIENTOS), comuna + " (corr.)", comuna)

    edad = d["Grupo_edad"].str.replace(" - ", " a ", regex=False).replace({"Sin Inf": "Sin dato"})
    sexo = d["Sexo"].str.lower().map({"m": "Hombres", "f": "Mujeres"}).fillna("Sin dato")
    clase = d["Clase_incidente"].replace({"Caida Ocupante": "Caída de ocupante"})

    v = pd.DataFrame({
        "radicado": radicado.astype("int64").values, "anio": fecha.dt.year.astype("int16"), "mes": fecha.dt.month.astype("int8"),
        "dow": fecha.dt.weekday.astype("int8"), "hora": hora.astype("int8"), "comuna": comuna,
        "quien": d["Condicion"].map(QUIEN), "sexo": sexo.values, "edad": edad.values, "clase": clase.values,
        "muerto": (d["Gravedad_victima"] == "Muertos").astype("int8")})
    if v["quien"].isna().any():
        raise SystemExit("Hay condiciones de victima nuevas que no conozco: " + str(d.loc[v["quien"].isna(), "Condicion"].unique()))
    v = v.reset_index(drop=True)

    v.to_csv(os.path.join(a.salida, "victimas.csv.gz"), index=False)
    meta = {"victimas": int(len(v)), "accidentes": int(v["radicado"].nunique()), "muertos": int(v["muerto"].sum()),
            "filas_vacias_quitadas": int(n_vacias), **descartes,
            "comuna_sin_dato": int((v["comuna"] == "Sin dato").sum()),
            "desde": str(fecha.min().date()), "hasta": str(fecha.max().date())}
    with open(os.path.join(a.salida, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    print("listo ->", os.path.join(a.salida, "victimas.csv.gz"))


if __name__ == "__main__":
    main()
