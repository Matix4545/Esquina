"""Censo 2020 por manzana + Marco Geoestadístico 2020 → manzanas de Cajeme.

Para cada manzana: hogares, población, centroide y las proporciones con equivalente en la
ENIGH (internet, auto, computadora, dormitorios…). Los valores protegidos por
confidencialidad ("*", manzanas con 1 o 2 viviendas) se completan con los de su AGEB.

Salidas (datos/procesados):
  manzanas_cajeme.parquet        atributos + centroide (x, y en UTM 12N; lon, lat)
  manzanas_cajeme_poligonos.parquet  GeoParquet simplificado, para mapas
  cajeme_municipio.geojson       límite municipal
  cajeme_localidades.geojson     polígonos de localidades urbanas (para el Atlas)

Uso:  python -m etl.censo
"""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd

from esquina import rutas

CSV = rutas.EXTRAIDOS / "censo_26/ageb_mza_urbana_26_cpv2020/conjunto_de_datos/conjunto_de_datos_ageb_urbana_26_cpv2020.csv"
MARCO = rutas.EXTRAIDOS / "mg_26/conjunto_de_datos"

# Variable del modelo → (numerador, denominador) en el Censo.  Denominador None = ya es promedio.
VARIABLES_CENSO = {
    "x_internet": ("VPH_INTER", "VIVPARH_CV"),
    "x_auto": ("VPH_AUTOM", "VIVPARH_CV"),
    "x_pc": ("VPH_PC", "VIVPARH_CV"),
    "x_tvpaga": ("VPH_STVP", "VIVPARH_CV"),
    "x_streaming": ("VPH_SPMVPI", "VIVPARH_CV"),
    "x_lavadora": ("VPH_LAVAD", "VIVPARH_CV"),
    "x_micro": ("VPH_HMICRO", "VIVPARH_CV"),
    "x_dorm2": ("VPH_2YMASD", "VIVPARH_CV"),
    "x_cuartos3": ("VPH_3YMASC", "VIVPARH_CV"),
    "ocupantes": ("PROM_OCUP", None),
    "ocupados": ("POCUPADA", "TVIVPARHAB"),
    "escolaridad": ("GRAPROES", None),
    "posbasica": ("P18YM_PB", "P_18YMAS"),
    "imss": ("PDER_IMSS", "POBTOT"),
}


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.replace({"*": np.nan, "N/D": np.nan}), errors="coerce")


def _indicadores(t: pd.DataFrame) -> pd.DataFrame:
    salida = pd.DataFrame(index=t.index)
    for var, (n, d) in VARIABLES_CENSO.items():
        if d is None:
            salida[var] = _num(t[n])
        else:
            den = _num(t[d])
            numerador = _num(t[n])
            # INEGI muestra "*" cuando el conteo es 1 o 2: si el denominador sí se publicó,
            # el valor más probable es 1.5 (mejor que suponer el promedio del AGEB).
            numerador = numerador.mask((t[n] == "*") & (den >= 3), 1.5)
            salida[var] = (numerador / den).where(den > 0)
    for c in [c for c in salida.columns if c.startswith("x_")] + ["posbasica", "imss"]:
        salida[c] = salida[c].clip(0, 1)
    return salida


def tabla_censo() -> pd.DataFrame:
    t = pd.read_csv(CSV, dtype=str)
    t = t[(t.ENTIDAD == rutas.ENTIDAD) & (t.MUN == rutas.MUNICIPIO)]
    t["CVEGEO"] = t.ENTIDAD + t.MUN + t.LOC + t.AGEB + t.MZA
    mz = t[(t.MZA != "000") & (t.AGEB != "0000")].copy()
    ageb = t[(t.MZA == "000") & (t.AGEB != "0000")].copy()
    loc = t[(t.MZA == "000") & (t.AGEB == "0000") & (t.LOC != "0000")].copy()

    ind_mz = _indicadores(mz)
    ind_ageb = _indicadores(ageb).set_index(ageb.LOC + ageb.AGEB)
    ind_loc = _indicadores(loc).set_index(loc.LOC)
    clave_ageb = mz.LOC + mz.AGEB
    completado = pd.Series(False, index=mz.index)
    for c in ind_mz.columns:
        falta = ind_mz[c].isna()
        completado |= falta
        ind_mz.loc[falta, c] = clave_ageb[falta].map(ind_ageb[c])
        falta = ind_mz[c].isna()
        ind_mz.loc[falta, c] = mz.LOC[falta].map(ind_loc[c])

    pob = _num(mz.POBTOT).fillna(0)
    hog = _num(mz.TOTHOG)
    # Manzanas protegidas: hogares = población / ocupantes promedio del AGEB
    hog = hog.fillna((pob / ind_mz.ocupantes).round())
    out = pd.DataFrame({
        "cvegeo": mz.CVEGEO, "loc": mz.LOC, "localidad": mz.NOM_LOC.str.strip(), "ageb": mz.AGEB,
        "mza": mz.MZA, "poblacion": pob.astype(int), "hogares": hog.fillna(0).astype(int),
        "datos_completados": completado,
    })
    return pd.concat([out, ind_mz], axis=1).reset_index(drop=True)


def main() -> None:
    rutas.PROCESADOS.mkdir(parents=True, exist_ok=True)
    tabla = tabla_censo()

    mz = gpd.read_file(MARCO / "26m.shp", columns=["CVEGEO", "CVE_MUN"], where=f"CVE_MUN = '{rutas.MUNICIPIO}'")[["CVEGEO", "geometry"]]
    mz = mz.to_crs(rutas.CRS_METROS)
    geo = mz.merge(tabla, left_on="CVEGEO", right_on="cvegeo", how="inner").drop(columns="CVEGEO")
    sin_geo = len(tabla) - len(geo)
    cen = geo.geometry.representative_point()
    geo["x"], geo["y"] = cen.x, cen.y
    cen_ll = gpd.GeoSeries(cen, crs=rutas.CRS_METROS).to_crs(rutas.CRS_GRADOS)
    geo["lon"], geo["lat"] = cen_ll.x.round(6), cen_ll.y.round(6)
    geo["area_m2"] = geo.geometry.area.round(0)

    pd.DataFrame(geo.drop(columns="geometry")).to_parquet(rutas.PROCESADOS / "manzanas_cajeme.parquet", index=False)
    pol = geo[["cvegeo", "geometry"]].copy()
    pol["geometry"] = pol.geometry.simplify(2.0)
    pol.to_crs(rutas.CRS_GRADOS).to_parquet(rutas.PROCESADOS / "manzanas_cajeme_poligonos.parquet", index=False)

    mun = gpd.read_file(MARCO / "26mun.shp", where=f"CVE_MUN = '{rutas.MUNICIPIO}'").to_crs(rutas.CRS_GRADOS)
    mun[["CVEGEO", "NOMGEO", "geometry"]].to_file(rutas.PROCESADOS / "cajeme_municipio.geojson", driver="GeoJSON")
    locs = gpd.read_file(MARCO / "26l.shp", where=f"CVE_MUN = '{rutas.MUNICIPIO}' AND AMBITO = 'Urbana'")
    locs = locs.to_crs(rutas.CRS_GRADOS)
    locs[["CVEGEO", "NOMGEO", "geometry"]].to_file(rutas.PROCESADOS / "cajeme_localidades.geojson", driver="GeoJSON")

    print(f"Manzanas con datos: {len(tabla):,} · con polígono: {len(geo):,} · sin polígono: {sin_geo}")
    print(f"Población: {geo.poblacion.sum():,} · hogares: {geo.hogares.sum():,}")
    print(f"Manzanas con algún dato completado desde su AGEB o localidad: {int(geo.datos_completados.sum()):,}")
    print(geo.groupby("localidad")[["poblacion", "hogares"]].sum().sort_values("poblacion", ascending=False).head(10))


if __name__ == "__main__":
    main()


def promedios_estatales_urbanos() -> dict[str, float]:
    """Promedio de cada variable en todas las localidades urbanas del estado (Censo 2020)."""
    t = pd.read_csv(CSV, dtype=str)
    loc = t[(t.MZA == "000") & (t.AGEB == "0000") & (t.LOC != "0000") & (t.MUN != "000")]
    salida = {}
    for var, (n, d) in VARIABLES_CENSO.items():
        x = _num(loc[n])
        if d is None:  # promedio: se pondera por su base (viviendas o población de 15+)
            w = _num(loc["TVIVPARHAB" if var == "ocupantes" else "P_15YMAS"])
            ok = x.notna() & w.notna()
            salida[var] = float((x[ok] * w[ok]).sum() / w[ok].sum())
        else:
            den = _num(loc[d])
            ok = x.notna() & den.notna()
            salida[var] = float(x[ok].sum() / den[ok].sum())
    return salida
