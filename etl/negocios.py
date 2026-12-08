"""Negocios de Cajeme: competidores por giro y empleo (población flotante).

Fuentes:

* DENUE (INEGI, corte 11/2026): todos los establecimientos del municipio, con su clase
  SCIAN y su rango de personal ocupado. Es la fuente principal de competidores y la
  única del empleo por ubicación.
* Overture Maps Places (sobre todo páginas de Meta): sirve para encontrar negocios que
  el DENUE todavía no tiene (los que abrieron después del levantamiento o que son
  informales). Se usa sólo si su confianza es al menos ``CONFIANZA_MINIMA``, si cae
  dentro del municipio y si no hay un negocio del mismo giro en el DENUE a menos de
  ``DISTANCIA_DUPLICADO`` metros. A esos negocios se les da el tamaño mediano del giro
  y el peso ``PESO_OVERTURE``: muchas páginas son de negocios cerrados o caseros.

Salidas (datos/procesados):
  negocios_cajeme.parquet   un renglón por negocio: fuente, giro (o vacío), empleados, peso,
                            x, y (UTM 12N), lon, lat, nombre, scian
  empleo_cajeme.parquet     empleo del DENUE (todos los giros) por punto, para la demanda
                            que ocurre cerca del trabajo

Uso:  python -m etl.negocios
"""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from esquina import giros, rutas

DENUE = rutas.EXTRAIDOS / "denue_26/conjunto_de_datos/denue_inegi_26_.csv"
OVERTURE = rutas.CRUDOS / "overture/places_cajeme_bbox.parquet"

CONFIANZA_MINIMA = 0.5
DISTANCIA_DUPLICADO = 100.0   # m: mismo giro más cerca que esto = el mismo negocio
DISTANCIA_DUPLICADO_OVERTURE = 40.0  # m: dos páginas del mismo giro tan juntas = una
PESO_OVERTURE = 0.5


def _a_metros(lon: pd.Series, lat: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    pts = gpd.GeoSeries(gpd.points_from_xy(lon, lat), crs=rutas.CRS_GRADOS).to_crs(rutas.CRS_METROS)
    return pts.x.to_numpy(), pts.y.to_numpy()


def denue() -> pd.DataFrame:
    columnas = ["ID", "NOM_ESTAB", "CODIGO_ACT", "PER_OCU", "CVE_MUN", "CVE_LOC", "CVE_AGEB",
                "CVE_MZA", "TIPOUNIECO", "LATITUD", "LONGITUD", "FECHA_ALTA"]
    d = pd.read_csv(DENUE, encoding="latin1", usecols=columnas, dtype=str)
    d = d[d.CVE_MUN == rutas.MUNICIPIO].copy()
    d["lat"] = pd.to_numeric(d.LATITUD, errors="coerce")
    d["lon"] = pd.to_numeric(d.LONGITUD, errors="coerce")
    d = d.dropna(subset=["lat", "lon"])
    d["empleados"] = d.PER_OCU.map(giros.PERSONAL_DENUE).fillna(3).astype(float)
    d["giro"] = d.CODIGO_ACT.map(giros.giro_por_scian)
    d["x"], d["y"] = _a_metros(d.lon, d.lat)
    return pd.DataFrame({
        "id": "denue-" + d.ID,
        "fuente": "denue",
        "nombre": d.NOM_ESTAB.str.strip(),
        "scian": d.CODIGO_ACT,
        "giro": d.giro,
        "empleados": d.empleados,
        "peso": 1.0,
        "fijo": d.TIPOUNIECO.eq("Fijo"),
        "alta": d.FECHA_ALTA,
        "x": d.x, "y": d.y, "lon": d.lon, "lat": d.lat,
    }).reset_index(drop=True)


def overture(municipio: gpd.GeoDataFrame) -> pd.DataFrame:
    o = pd.read_parquet(OVERTURE)
    o = o[(o.confidence >= CONFIANZA_MINIMA) & (o.operating_status.fillna("open") == "open")].copy()
    o["giro"] = [giros.giro_overture(n, c) for n, c in zip(o.nombre, o.categoria)]
    o = o[o.giro.notna()]
    pts = gpd.GeoDataFrame(o, geometry=gpd.points_from_xy(o.lon, o.lat), crs=rutas.CRS_GRADOS)
    o = o[pts.within(municipio.to_crs(rutas.CRS_GRADOS).union_all()).to_numpy()].copy()
    o["x"], o["y"] = _a_metros(o.lon, o.lat)
    return pd.DataFrame({
        "id": "overture-" + o.id,
        "fuente": "overture",
        "nombre": o.nombre,
        "scian": None,
        "giro": o.giro,
        "empleados": np.nan,
        "peso": PESO_OVERTURE,
        "fijo": True,
        "alta": None,
        "confianza": o.confidence,
        "x": o.x, "y": o.y, "lon": o.lon, "lat": o.lat,
    }).reset_index(drop=True)


def quitar_duplicados(o: pd.DataFrame, d: pd.DataFrame) -> pd.DataFrame:
    """Deja sólo los negocios de Overture que no tienen pareja del mismo giro en el DENUE."""
    nuevos = []
    for clave, grupo in o.groupby("giro"):
        ref = d[d.giro == clave]
        if len(ref):
            dist, _ = cKDTree(ref[["x", "y"]].to_numpy()).query(grupo[["x", "y"]].to_numpy())
            grupo = grupo[dist > DISTANCIA_DUPLICADO]
        # Entre páginas de Overture: la de más confianza se queda.
        grupo = grupo.sort_values("confianza", ascending=False)
        xy = grupo[["x", "y"]].to_numpy()
        quedan = np.ones(len(grupo), bool)
        arbol = cKDTree(xy) if len(xy) else None
        for i in range(len(grupo)):
            if not quedan[i]:
                continue
            for j in arbol.query_ball_point(xy[i], DISTANCIA_DUPLICADO_OVERTURE):
                if j > i:
                    quedan[j] = False
        nuevos.append(grupo[quedan])
    return pd.concat(nuevos, ignore_index=True) if nuevos else o.iloc[:0]


def main() -> None:
    municipio = gpd.read_file(rutas.PROCESADOS / "cajeme_municipio.geojson")
    d = denue()
    o = overture(municipio)
    o_nuevos = quitar_duplicados(o, d)

    # Tamaño de los negocios de Overture = mediana de su giro en el DENUE.
    mediana = d.dropna(subset=["giro"]).groupby("giro").empleados.median()
    o_nuevos["empleados"] = o_nuevos.giro.map(mediana).fillna(3.0)

    negocios = pd.concat([d, o_nuevos], ignore_index=True)
    negocios.to_parquet(rutas.PROCESADOS / "negocios_cajeme.parquet", index=False)

    empleo = d[["x", "y", "empleados", "scian"]].rename(columns={"empleados": "empleo"})
    empleo.to_parquet(rutas.PROCESADOS / "empleo_cajeme.parquet", index=False)

    print(f"DENUE Cajeme: {len(d):,} establecimientos, {d.empleados.sum():,.0f} empleos (punto medio del rango)")
    resumen = pd.DataFrame({
        "denue": d.groupby("giro").size(),
        "overture_candidatos": o.groupby("giro").size(),
        "overture_nuevos": o_nuevos.groupby("giro").size(),
    }).fillna(0).astype(int)
    resumen["overture_ya_en_denue_%"] = (100 * (1 - resumen.overture_nuevos / resumen.overture_candidatos)).round(0)
    resumen.index = [giros.giro(c).nombre for c in resumen.index]
    print(resumen.to_string())


if __name__ == "__main__":
    main()
