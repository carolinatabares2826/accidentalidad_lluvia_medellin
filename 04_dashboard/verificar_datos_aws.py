"""
Comprueba que la tabla de victimas que entrega AWS es IDENTICA a la que el tablero tenia guardada en datos/victimas.csv.gz.

La tabla de AWS la construye el job de Glue 03_aws/glue/tablero_victimas.py desde el CSV original de MEData que esta en S3 (capa raw)
y la entrega la ruta GET /datos/victimas de la API. Este script la descarga y la compara, fila por fila y columna por columna,
con la tabla local (la que produce preparar_datos.py). Si son identicas, los graficos del tablero salen igual con cualquiera de las dos.

Uso (desde esta carpeta, con API_URL y API_TOKEN definidos como para el simulador):
    python verificar_datos_aws.py
Termina con codigo 0 si son identicas y con codigo 1 si hay alguna diferencia o no se pudo descargar la tabla.
"""
import gzip
import hashlib
import io
import os
import sys

import pandas as pd

import api_modelo

AQUI = os.path.dirname(os.path.abspath(__file__))


def huella(texto):
    return hashlib.sha256(texto).hexdigest()


def main():
    ruta = os.path.join(AQUI, "datos", "victimas.csv.gz")
    with gzip.open(ruta, "rb") as f:
        local = f.read()
    try:
        aws = api_modelo.descargar_victimas()
    except api_modelo.ErrorAPI as e:
        print("No se pudo descargar la tabla de AWS:", e)
        return 1

    dl, da = pd.read_csv(io.BytesIO(local)), pd.read_csv(io.BytesIO(aws))
    print(f"{'':22}{'local':>14}{'AWS':>14}")
    print(f"{'filas':22}{len(dl):>14}{len(da):>14}")
    print(f"{'columnas':22}{len(dl.columns):>14}{len(da.columns):>14}")
    print(f"{'accidentes (radicados)':22}{dl['radicado'].nunique():>14}{da['radicado'].nunique():>14}")
    print(f"{'muertos':22}{int(dl['muerto'].sum()):>14}{int(da['muerto'].sum()):>14}")
    print(f"sha256 del texto, local: {huella(local)}")
    print(f"sha256 del texto, AWS  : {huella(aws)}")

    if local == aws:
        print("\nRESULTADO: IDENTICAS (mismo texto, byte por byte; las filas están en el mismo orden).")
        return 0

    print("\nRESULTADO: HAY DIFERENCIAS")
    if list(dl.columns) != list(da.columns):
        print("  - las columnas no coinciden:", list(dl.columns), "frente a", list(da.columns))
    elif len(dl) != len(da):
        print(f"  - el número de filas es distinto: {len(dl)} (local) frente a {len(da)} (AWS)")
    else:
        for c in dl.columns:
            distintas = (dl[c] != da[c]) & ~(dl[c].isna() & da[c].isna())
            if distintas.any():
                i = int(distintas.idxmax())
                print(f"  - columna {c}: {int(distintas.sum())} filas distintas; la primera es la fila {i} "
                      f"({dl.at[i, c]!r} local, {da.at[i, c]!r} AWS)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
