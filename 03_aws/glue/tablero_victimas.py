#!/usr/bin/env python3
"""
Job de AWS Glue (Python shell): tabla de victimas del tablero, construida desde el bronce (el CSV original de MEData en raw/).

El tablero (04_dashboard) no usa la plata de accidentes (una fila por accidente, hecha para el modelo): necesita una fila por
VICTIMA, con el tipo de victima, el sexo y la edad. Este job repite, con el mismo codigo de pandas, la limpieza de
04_dashboard/preparar_datos.py, para que la tabla que sale de AWS sea identica a la que el tablero tenia en un archivo local:
  1. se quitan las filas totalmente vacias (la exportacion trae unas 812.000 filas en blanco al final);
  2. fechas dd/mm/aaaa -> anio, mes y dia de la semana;
  3. se unifica la escritura ("Sin Inf" y "Sin inf" -> "Sin dato"; las dos formas de "Acompanante de motocicleta");
  4. la hora sale de la columna Hora y, si dice "Sin Inf" (7 filas), de los dos primeros digitos de Hora_incidente;
  5. la comuna "Sin Inf" queda como "Sin dato"; los corregimientos se marcan con "(corr.)";
  6. un accidente es un Radicado distinto (queda como un codigo interno);
  7. se descartan los registros sin Radicado o sin hora en ninguna de las dos columnas: son los mismos que descarta el pipeline del
     modelo (accidentes_silver.py), asi el tablero y el modelo cuentan los mismos accidentes y victimas.
No se eliminan filas repetidas y no se inventa ningun valor. El orden de las filas es el del archivo original.

Entrada : s3://<BUCKET>/raw/accidentes/Mede_Victimas_inci.csv   (no se modifica)
Salida  : s3://<BUCKET>/gold/tablero_victimas/victimas.csv.gz y meta.json

Parametros del job: --BUCKET (nombre del bucket, sin s3://)
Tipo de job: Python shell (Python 3.9), capacidad de 1 DPU. El CSV completo (1.048.317 filas) se lee como texto y necesita
bastante memoria; con la capacidad minima (0,0625 DPU, 1 GB) quedaria muy justa.
Valores esperados en el resumen: victimas 235833, accidentes 189101, muertos 1939 (los mismos de accidentes_silver.py),
filas_vacias_quitadas 812474, registros_descartados 10 (sin_radicado 5, sin_hora 5, todos muertos), comuna_sin_dato 21724,
desde 2014-01-01, hasta 2021-09-30.

Prueba en el computador (sin AWS):
  python 03_aws/glue/tablero_victimas.py --entrada data/raw/accidentes/Mede_Victimas_inci.csv --salida CARPETA
"""
import json
import os
import sys

import numpy as np
import pandas as pd

ENTRADA = "raw/accidentes/Mede_Victimas_inci.csv"
SALIDA = "gold/tablero_victimas/"

QUIEN = {"Motociclista": "Motociclista", "Acompañante de Motocicleta": "Acompañante de moto",
         "Acompañante de motocicleta": "Acompañante de moto", "Peatón": "Peatón", "Pasajero": "Pasajero",
         "Conductor": "Conductor", "Ciclista": "Ciclista"}
CORREGIMIENTOS = {"Palmitas", "San Cristóbal", "Altavista", "San Antonio de Prado", "Santa Elena"}


def construir(crudo):
    """CSV original (todo como texto) -> (tabla de victimas, resumen). Mismo codigo que 04_dashboard/preparar_datos.py."""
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

    meta = {"victimas": int(len(v)), "accidentes": int(v["radicado"].nunique()), "muertos": int(v["muerto"].sum()),
            "filas_vacias_quitadas": int(n_vacias), **descartes,
            "comuna_sin_dato": int((v["comuna"] == "Sin dato").sum()),
            "desde": str(fecha.min().date()), "hasta": str(fecha.max().date())}
    return v, meta


def leer(ruta):
    return pd.read_csv(ruta, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def escribir(v, meta, carpeta):
    os.makedirs(carpeta, exist_ok=True)
    v.to_csv(os.path.join(carpeta, "victimas.csv.gz"), index=False)
    with open(os.path.join(carpeta, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)


def en_aws(bucket):
    import boto3
    s3 = boto3.client("s3")
    s3.download_file(bucket, ENTRADA, "/tmp/Mede_Victimas_inci.csv")
    v, meta = construir(leer("/tmp/Mede_Victimas_inci.csv"))
    escribir(v, meta, "/tmp/tablero_victimas")
    for nombre in ("victimas.csv.gz", "meta.json"):
        s3.upload_file(os.path.join("/tmp/tablero_victimas", nombre), bucket, SALIDA + nombre)
    print("RESUMEN tablero_victimas", json.dumps(meta, ensure_ascii=False))
    print("listo ->", f"s3://{bucket}/{SALIDA}victimas.csv.gz")


def valor(argumentos, nombre):
    """Valor que sigue a --nombre en la linea de comandos (Glue entrega los parametros como --CLAVE valor)."""
    if nombre in argumentos:
        i = argumentos.index(nombre)
        if i + 1 < len(argumentos):
            return argumentos[i + 1]
    return None


def main(argumentos):
    bucket = valor(argumentos, "--BUCKET")
    if bucket:
        return en_aws(bucket)
    entrada, salida = valor(argumentos, "--entrada"), valor(argumentos, "--salida")
    if not (entrada and salida):
        raise SystemExit("Uso: en Glue, el parametro --BUCKET; en el computador, --entrada RUTA/Mede_Victimas_inci.csv --salida CARPETA")
    v, meta = construir(leer(entrada))
    escribir(v, meta, salida)
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    print("listo ->", os.path.join(salida, "victimas.csv.gz"))


if __name__ == "__main__":
    main(sys.argv[1:])
