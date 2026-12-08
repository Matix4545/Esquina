"""Exporta los datos que usa la app web (web/index.html).

La app hace en el navegador el mismo cálculo que ``esquina.productos.sondeo``: con estos
datos no necesita servidor. Genera:

  web/datos.json     giros, manzanas (centroide, hogares, NSE, gasto por giro), empleo y
                     negocios por giro. Montos en pesos de hoy por hogar al mes.
  web/manzanas.json  polígonos de las manzanas (para dibujar el plano), en enteros
                     delta-codificados: lon/lat × 1e5.
  web/leaflet.js, web/leaflet.css  copia de la biblioteca de mapas.

Uso:  python -m esquina web
"""

from __future__ import annotations

import json
import shutil

import numpy as np
import pandas as pd

from esquina import amai, rutas
from esquina.giros import GIROS
from esquina.mercado import ajuste_ce, empleo, manzanas, negocios
from esquina.reporte import VENDOR, _poligonos

WEB = rutas.RAIZ / "web"
ESCALA = 100_000  # lon/lat × 1e5 ≈ 1 m


def _r(x, nd=0):
    a = np.round(np.asarray(x, float), nd)
    return a.astype(int).tolist() if nd == 0 else a.tolist()


def datos() -> dict:
    mz = manzanas()
    n = negocios()
    e = empleo()
    r_ce = ajuste_ce()
    giros = []
    neg = {}
    for g in GIROS:
        c = n[n.giro == g.clave]
        den = c[c.fuente == "denue"]
        giros.append({
            "clave": g.clave, "nombre": g.nombre, "beta": g.beta, "alfa": g.alfa,
            "radio": g.radio_m, "dmax": 3.0 * g.radio_m, "trabajo": g.trabajo,
            "ajuste": r_ce.get(g.clave), "tipico": float(den.empleados.median()) if len(den) else 3.0,
            "nota": g.nota,
        })
        neg[g.clave] = {
            "x": _r(c.x), "y": _r(c.y), "lat": _r(c.lat, 5), "lon": _r(c.lon, 5),
            "nombre": c.nombre.fillna("").str.strip().tolist(), "emp": _r(c.empleados, 1),
            "peso": _r(c.peso, 2), "ov": c.fuente.eq("overture").astype(int).tolist(),
        }
    f = rutas.FACTOR_PRECIOS_ENIGH
    # Colonia de cada manzana (etl/colonias.py), como índice a una lista de nombres.
    archivo_col = rutas.PROCESADOS / "colonias_cajeme.parquet"
    col = mz.cvegeo.map(pd.read_parquet(archivo_col).set_index("cvegeo").colonia) if archivo_col.exists() \
        else pd.Series(None, index=mz.index, dtype=object)
    nombres_col = sorted(col.dropna().unique())
    indice_col = {c: k for k, c in enumerate(nombres_col)}
    loc = mz.groupby("localidad").agg(lat=("lat", "mean"), lon=("lon", "mean"), hog=("hogares_hoy", "sum"),
                                      cve=("cvegeo", lambda c: c.iloc[0][5:9]))
    locs = [{"n": nombre, "cve": r.cve, "lat": round(r.lat, 5), "lon": round(r.lon, 5), "hog": round(r.hog)}
            for nombre, r in loc.sort_values("hog", ascending=False).iterrows() if r.hog >= 200]
    return {
        "meta": {"precios": rutas.INPC_ACTUAL_FECHA, "denue": "11/2026", "d0": 100.0,
                 "crecimiento": rutas.CRECIMIENTO_HOGARES, "niveles": amai.NIVELES},
        "giros": giros,
        "locs": locs,
        "colonias": nombres_col,
        "mz": {
            "cvegeo": mz.cvegeo.tolist(), "x": _r(mz.x), "y": _r(mz.y),
            "lat": _r(mz.lat, 5), "lon": _r(mz.lon, 5),
            "col": [indice_col.get(c, -1) for c in col],
            "hog": _r(mz.hogares_hoy, 2), "pob": _r(mz.poblacion * rutas.CRECIMIENTO_HOGARES, 1),
            "ing": _r(mz.ingreso_mes * f),
            "nse": {nv: _r(100 * mz[f"nse_{nv}"], 1) for nv in amai.NIVELES},
            "g": {g.clave: _r(mz[f"g_{g.clave}"] * f, 2) for g in GIROS},
        },
        "emp": {"x": _r(e.x), "y": _r(e.y), "e": _r(e.empleo, 1)},
        "neg": neg,
    }


def poligonos(cvegeo: list[str]) -> dict:
    pol = _poligonos()
    indice = {c: i for i, c in enumerate(cvegeo)}
    anillos, ref = [], []
    for cve, geom in zip(pol.cvegeo, pol.geometry):
        partes = geom.geoms if geom.geom_type == "MultiPolygon" else [geom]
        for parte in partes:
            xy = np.round(np.asarray(parte.exterior.coords)[:-1] * ESCALA).astype(np.int64)
            d = np.vstack([xy[:1], np.diff(xy, axis=0)]).ravel()
            anillos.append(d.tolist())
            ref.append(indice.get(cve, -1))
    return {"escala": ESCALA, "anillos": anillos, "mz": ref}


def main() -> None:
    WEB.mkdir(exist_ok=True)
    d = datos()
    (WEB / "datos.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    p = poligonos(d["mz"]["cvegeo"])
    (WEB / "manzanas.json").write_text(json.dumps(p, separators=(",", ":")), encoding="utf-8")
    for nombre in ("leaflet.js", "leaflet.css"):
        shutil.copyfile(VENDOR / nombre, WEB / nombre)
    for nombre in ("datos.json", "manzanas.json"):
        print(f"{nombre}: {(WEB / nombre).stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
