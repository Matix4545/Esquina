"""Nombre de la colonia de cada manzana, para ubicarse en el plano.

El Censo no trae colonias. El DENUE sí: cada establecimiento dice su asentamiento
(colonia, fraccionamiento…) y su manzana. A cada manzana se le da el asentamiento más
frecuente entre sus establecimientos; a las que no tienen ninguno, el de la manzana con
nombre más cercana (hasta ``DISTANCIA_MAXIMA`` metros). Es una referencia aproximada.

Salida (datos/procesados):
  colonias_cajeme.parquet   cvegeo, colonia

Uso:  python -m etl.colonias
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from esquina import rutas
from esquina.mercado import manzanas
from etl.negocios import DENUE

DISTANCIA_MAXIMA = 400.0
SALIDA = rutas.PROCESADOS / "colonias_cajeme.parquet"
TIPOS = {"COLONIA": "Col.", "FRACCIONAMIENTO": "Fracc.", "RESIDENCIAL": "Res.",
         "UNIDAD HABITACIONAL": "U. H.", "CONJUNTO HABITACIONAL": "Conj. Hab."}
MENORES = {"de", "del", "la", "las", "los", "el", "y", "e", "en"}


def _bonito(tipo: str, nombre: str) -> str:
    palabras = re.sub(r"\s+", " ", nombre.strip()).lower().split(" ")
    nombre = " ".join(p if (p in MENORES and k) else p[:1].upper() + p[1:] for k, p in enumerate(palabras))
    t = TIPOS.get(tipo.strip().upper(), "")
    return f"{t} {nombre}".strip() if t and not nombre.lower().startswith(t.lower().rstrip(".")) else nombre


def colonias() -> pd.DataFrame:
    d = pd.read_csv(DENUE, encoding="latin1", dtype=str,
                    usecols=["CVE_ENT", "CVE_MUN", "CVE_LOC", "CVE_AGEB", "CVE_MZA", "TIPO_ASENT", "NOMB_ASENT"])
    d = d[(d.CVE_MUN == rutas.MUNICIPIO) & d.NOMB_ASENT.notna() & d.CVE_AGEB.notna() & d.CVE_MZA.notna()]
    d = d[~d.NOMB_ASENT.str.strip().str.upper().isin({"", "NINGUNO", "SIN NOMBRE", "N/A"})]
    d["cvegeo"] = (d.CVE_ENT.str.zfill(2) + d.CVE_MUN.str.zfill(3) + d.CVE_LOC.str.zfill(4)
                   + d.CVE_AGEB.str.zfill(4) + d.CVE_MZA.str.zfill(3))
    d["colonia"] = [_bonito(t or "", n) for t, n in zip(d.TIPO_ASENT.fillna(""), d.NOMB_ASENT)]
    moda = d.groupby("cvegeo").colonia.agg(lambda s: s.value_counts().index[0])
    mz = manzanas()[["cvegeo", "x", "y"]].copy()
    mz["colonia"] = mz.cvegeo.map(moda)
    con = mz.colonia.notna().to_numpy()
    if con.any() and (~con).any():
        arbol = cKDTree(mz.loc[con, ["x", "y"]].to_numpy())
        dist, k = arbol.query(mz.loc[~con, ["x", "y"]].to_numpy())
        cerca = np.where(dist <= DISTANCIA_MAXIMA, mz.colonia.to_numpy()[con][k], None)
        mz.loc[~con, "colonia"] = cerca
    return mz[["cvegeo", "colonia"]]


def main() -> None:
    c = colonias()
    c.to_parquet(SALIDA, index=False)
    print(f"{c.colonia.notna().sum()} de {len(c)} manzanas con colonia; {c.colonia.nunique()} colonias")
    print(c.colonia.value_counts().head(10).to_string())


if __name__ == "__main__":
    main()
