"""Los tres productos: Sondeo (1 punto, 1 giro), Radar (1 punto, varios giros) y
Atlas (rejilla H3, 1 giro). Más la prueba de equilibrio sobre los negocios existentes.

Todas las ventas son pesos de hoy por mes. Se dan en rango:

* bajo/alto = gasto de los hogares según la ENIGH (sólo el canal del giro) y ese mismo gasto
  multiplicado por el cociente ventas reales / gasto de hogares de los Censos Económicos
  2024 para Cajeme (lo que la ENIGH no capta: subdeclaración, ventas a negocios, a gente
  de fuera).

El dato más sólido es el **percentil**: cómo quedaría el punto frente a los negocios del
mismo giro que ya existen, medidos con el mismo modelo. No depende del nivel absoluto.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import h3
import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.stats import spearmanr

from esquina import amai, rutas
from esquina.giros import GIROS
from esquina.mercado import Mercado, manzanas, mercado, referencia_ce

_A_METROS = Transformer.from_crs(rutas.CRS_GRADOS, rutas.CRS_METROS, always_xy=True)


def a_metros(lon: float | np.ndarray, lat: float | np.ndarray) -> np.ndarray:
    x, y = _A_METROS.transform(lon, lat)
    return np.column_stack([np.atleast_1d(x), np.atleast_1d(y)])


def _percentil(valor: float | np.ndarray, referencia: np.ndarray) -> np.ndarray:
    ref = np.sort(referencia)
    return 100.0 * np.searchsorted(ref, valor, side="right") / max(len(ref), 1)


# ----------------------------------------------------------------------------- Sondeo
@dataclass
class Sondeo:
    mercado: Mercado
    lon: float
    lat: float
    radio_m: float
    empleados: float
    ventas: float                 # ENIGH, pesos/mes
    rango: tuple[float, float]
    percentil: float
    ventas_existentes: np.ndarray
    zona: dict
    competidores: pd.DataFrame    # los del giro a menos de 2 × radio, con distancia e impacto
    captado: np.ndarray           # por punto de demanda
    notas: list[str] = field(default_factory=list)

    @property
    def giro(self):
        return self.mercado.giro


def _zona(m: Mercado, xy: np.ndarray, radio: float) -> dict:
    mz = manzanas()
    d = np.hypot(mz.x - xy[0, 0], mz.y - xy[0, 1])
    dentro = mz[d <= radio]
    hog = dentro.hogares_hoy
    nse = {n: float((dentro[f"nse_{n}"] * hog).sum() / hog.sum()) if hog.sum() else 0.0 for n in amai.NIVELES}
    p = m.puntos
    dp = np.hypot(p.x - xy[0, 0], p.y - xy[0, 1]) <= radio
    c = m.competidores
    dc = np.hypot(c.x - xy[0, 0], c.y - xy[0, 1]) <= radio
    peso_total = c.peso.sum()
    demanda_total = p.demanda.sum()
    demanda_radio = float(p.demanda[dp].sum())
    peso_radio = float(c.peso[dc].sum())
    saturacion = None
    if peso_total > 0 and demanda_total > 0:
        saturacion = (demanda_radio / max(peso_radio, 0.5)) / (demanda_total / peso_total)
    return {
        "hogares": float(hog.sum()),
        "poblacion": float(dentro.poblacion.sum() * rutas.CRECIMIENTO_HOGARES),
        "manzanas": int(len(dentro)),
        "nse": nse,
        "ingreso_hogar_mes": float((dentro.ingreso_mes * hog).sum() / hog.sum() * rutas.FACTOR_PRECIOS_ENIGH) if hog.sum() else 0.0,
        "demanda_canal_mes": demanda_radio,
        "demanda_trabajo_mes": float(p.demanda[dp & (p.origen == "trabajo")].sum()),
        "competidores_denue": int((dc & (c.fuente == "denue")).sum()),
        "competidores_overture": int((dc & (c.fuente == "overture")).sum()),
        "demanda_por_competidor_vs_ciudad": saturacion,
    }


def sondeo(clave: str, lon: float, lat: float, empleados: float | None = None,
           radio_m: float | None = None, beta: float | None = None, overture: bool = True) -> Sondeo:
    m = mercado(clave, beta=beta, overture=overture)
    xy = a_metros(lon, lat)
    radio = radio_m or m.giro.radio_m
    emp = empleados or m.tamano_tipico
    antes = m.huff.ventas_existentes()
    despues, captado = m.huff.impacto(xy, m.atractivo(emp))
    ventas = float(captado.sum())

    c = m.competidores.copy()
    c["distancia_m"] = np.hypot(c.x - xy[0, 0], c.y - xy[0, 1])
    c["ventas_antes"] = antes
    c["ventas_despues"] = despues
    c["perdida"] = antes - despues
    cerca = c[c.distancia_m <= 2 * radio].sort_values("distancia_m").reset_index(drop=True)

    notas = []
    if m.ajuste_ce is None:
        notas.append("Sin dato confiable de Censos Económicos para este giro: el rango alto no se ajustó.")
    elif m.ajuste_ce > 8:
        notas.append(f"Los negocios de este giro venden {m.ajuste_ce:.0f} veces lo que los hogares reportan "
                     "en la ENIGH: el monto absoluto es poco confiable, usa el percentil para comparar puntos.")
    if m.giro.trabajo > 0:
        notas.append(f"{100 * m.giro.trabajo:.0f} % del gasto se asignó a la zona de trabajo (empleo del DENUE), "
                     "no al domicilio.")
    if m.giro.nota:
        notas.append(m.giro.nota)
    return Sondeo(m, lon, lat, radio, emp, ventas, m.rango(ventas), float(_percentil(ventas, antes)),
                  antes, _zona(m, xy, radio), cerca, captado, notas)


# ----------------------------------------------------------------------------- Radar
def radar(lon: float, lat: float, claves: list[str] | None = None, overture: bool = True) -> pd.DataFrame:
    filas = []
    for g in GIROS if not claves else [x for x in GIROS if x.clave in claves]:
        s = sondeo(g.clave, lon, lat, overture=overture)
        cerca = s.competidores
        filas.append({
            "giro": g.clave,
            "nombre": g.nombre,
            "percentil": s.percentil,
            "ventas_bajo": s.rango[0],
            "ventas_alto": s.rango[1],
            "radio_m": s.radio_m,
            "competidores_radio": s.zona["competidores_denue"] + s.zona["competidores_overture"],
            "mas_cercano_m": float(cerca.distancia_m.min()) if len(cerca) else np.nan,
            "demanda_por_competidor_vs_ciudad": s.zona["demanda_por_competidor_vs_ciudad"],
            "ajuste_ce": s.mercado.ajuste_ce,
        })
    return pd.DataFrame(filas).sort_values("percentil", ascending=False).reset_index(drop=True)


# ----------------------------------------------------------------------------- Atlas
def celdas_urbanas(resolucion: int) -> list[str]:
    import geopandas as gpd
    loc = gpd.read_file(rutas.PROCESADOS / "cajeme_localidades.geojson").to_crs(rutas.CRS_GRADOS)
    celdas: set[str] = set()
    for geom in loc.geometry:
        celdas.update(h3.geo_to_cells(geom.__geo_interface__, resolucion))
    return sorted(celdas)


def atlas(clave: str, resolucion: int = 9, empleados: float | None = None,
          overture: bool = True, beta: float | None = None) -> pd.DataFrame:
    m = mercado(clave, beta=beta, overture=overture)
    celdas = celdas_urbanas(resolucion)
    centros = np.array([h3.cell_to_latlng(c) for c in celdas])   # (lat, lon)
    xy = a_metros(centros[:, 1], centros[:, 0])
    emp = empleados or m.tamano_tipico
    ventas = m.huff.ventas_nuevo(xy, m.atractivo(emp))
    antes = m.huff.ventas_existentes()
    bajo, alto = m.rango(ventas)
    from scipy.spatial import cKDTree
    c = m.competidores
    if len(c):
        arbol = cKDTree(c[["x", "y"]].to_numpy())
        n_radio = np.array([len(v) for v in arbol.query_ball_point(xy, m.giro.radio_m)])
        mas_cercano, _ = arbol.query(xy)
    else:
        n_radio = np.zeros(len(xy), int)
        mas_cercano = np.full(len(xy), np.inf)
    mz = manzanas()
    hog = np.zeros(len(xy))
    if len(mz):
        arbol_mz = cKDTree(mz[["x", "y"]].to_numpy())
        h = mz.hogares_hoy.to_numpy()
        hog = np.array([h[v].sum() for v in arbol_mz.query_ball_point(xy, m.giro.radio_m)])
    return pd.DataFrame({
        "h3": celdas, "lat": centros[:, 0], "lon": centros[:, 1],
        "ventas": ventas, "ventas_bajo": bajo, "ventas_alto": alto,
        "percentil": _percentil(ventas, antes),
        "hogares_radio": hog, "competidores_radio": n_radio, "mas_cercano_m": mas_cercano,
    }).sort_values("ventas", ascending=False).reset_index(drop=True)


# ----------------------------------------------------------------------------- Equilibrio
def equilibrio(betas=(0.5, 1.0, 1.5, 2.0, 2.5, 3.0)) -> pd.DataFrame:
    """¿La demanda cercana explica el tamaño de los negocios que ya existen?

    Si los negocios se ponen y crecen donde hay clientes, los que el modelo (sin usar su
    tamaño, α = 0) ve con más ventas deberían ser los más grandes en el DENUE. Se mide con
    la correlación de rangos de Spearman para varios β. Además compara la venta media por
    negocio del modelo contra la de los Censos Económicos.
    """
    ref = referencia_ce()
    filas = []
    for g in GIROS:
        fila: dict = {"giro": g.clave, "beta_supuesto": g.beta}
        for b in betas:
            m = mercado(g.clave, beta=b, alfa=0.0)
            den = (m.competidores.fuente == "denue").to_numpy()
            tam = m.competidores.empleados.to_numpy()[den]
            v = m.huff.ventas_existentes()[den]
            fila[f"rho_beta_{b:g}"] = spearmanr(v, tam).statistic if np.ptp(tam) > 0 else np.nan
        m = mercado(g.clave)
        v = m.huff.ventas_existentes()
        fila["negocios"] = len(v)
        fila["venta_mes_mediana_modelo"] = float(np.median(v)) if len(v) else np.nan
        fila["venta_mes_promedio_modelo"] = float(v.mean()) if len(v) else np.nan
        fila["venta_mes_promedio_ce"] = float(ref.venta_mes_ce.get(g.clave, np.nan)) if g.clave in ref.index else np.nan
        fila["negocios_bajo_25pct_mediana"] = float((v < 0.25 * np.median(v)).mean()) if len(v) else np.nan
        fila["demanda_sin_atender_pct"] = 100 * m.huff.demanda_sin_atender() / m.huff.demanda.sum()
        filas.append(fila)
    return pd.DataFrame(filas)


def mejores(a: pd.DataFrame, n: int = 15, separacion_m: float = 800.0) -> pd.DataFrame:
    """Los ``n`` mejores hexágonos del Atlas, separados al menos ``separacion_m`` entre sí
    (los vecinos comparten clientes: no tiene caso listar cinco pegados)."""
    xy = a_metros(a.lon.to_numpy(), a.lat.to_numpy())
    elegidos: list[int] = []
    for i in np.argsort(-a.ventas.to_numpy()):
        if all(np.hypot(*(xy[i] - xy[j])) >= separacion_m for j in elegidos):
            elegidos.append(i)
            if len(elegidos) == n:
                break
    return a.iloc[elegidos].reset_index(drop=True)
