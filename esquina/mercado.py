"""Arma el mercado de un giro: puntos de demanda, competidores y modelo de Huff.

La demanda está en pesos de hoy por mes (INPC) y con los hogares de 2020 crecidos al ritmo
de Cajeme. Para los giros de comida fuera (``Giro.trabajo`` > 0) una parte del gasto de los
hogares se mueve a donde está el empleo del DENUE: la gente come cerca del trabajo.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from esquina import rutas
from esquina.giros import Giro, giro
from esquina.huff import Huff

REJILLA_EMPLEO = 100.0   # m: el empleo se agrupa en celdas de este tamaño
DMAX_RADIOS = 3.0        # alcance máximo de un negocio = 3 × radio de reporte del giro


@lru_cache(maxsize=1)
def manzanas() -> pd.DataFrame:
    m = pd.read_parquet(rutas.PROCESADOS / "manzanas_cajeme.parquet")
    d = pd.read_parquet(rutas.PROCESADOS / "demanda_manzanas.parquet")
    m = m.merge(d, on="cvegeo", how="inner")
    m["hogares_hoy"] = m.hogares * rutas.CRECIMIENTO_HOGARES
    return m.reset_index(drop=True)


@lru_cache(maxsize=1)
def negocios() -> pd.DataFrame:
    return pd.read_parquet(rutas.PROCESADOS / "negocios_cajeme.parquet")


@lru_cache(maxsize=1)
def empleo() -> pd.DataFrame:
    e = pd.read_parquet(rutas.PROCESADOS / "empleo_cajeme.parquet")
    e["cx"] = (np.floor(e.x / REJILLA_EMPLEO) + 0.5) * REJILLA_EMPLEO
    e["cy"] = (np.floor(e.y / REJILLA_EMPLEO) + 0.5) * REJILLA_EMPLEO
    return e.groupby(["cx", "cy"], as_index=False).empleo.sum().rename(columns={"cx": "x", "cy": "y"})


@lru_cache(maxsize=1)
def ajuste_ce() -> dict[str, float]:
    p = rutas.PROCESADOS / "ajuste_ce2024.json"
    return json.loads(p.read_text()) if p.exists() else {}


@lru_cache(maxsize=1)
def referencia_ce() -> pd.DataFrame:
    """Ingreso anual promedio por negocio según los Censos Económicos 2024, en pesos de hoy."""
    p = rutas.PROCESADOS / "validacion_ce2024.csv"
    if not p.exists():
        return pd.DataFrame(columns=["venta_mes_ce"])
    v = pd.read_csv(p, index_col=0)
    factor = rutas.INPC_ACTUAL / rutas.INPC_PROM_2023
    v["venta_mes_ce"] = v.ingresos_ce_mdp * 1e6 / v.negocios_ce / 12 * factor
    v.loc[v.ce_incompleto, "venta_mes_ce"] = np.nan
    return v


@dataclass
class Mercado:
    giro: Giro
    beta: float
    alfa: float
    dmax: float
    puntos: pd.DataFrame       # x, y, demanda, origen ("hogar" | "trabajo"), fila de manzana
    competidores: pd.DataFrame
    huff: Huff
    tamano_tipico: float       # empleados del negocio mediano del giro

    def atractivo(self, empleados: float, peso: float = 1.0) -> float:
        return peso * empleados ** self.alfa

    @property
    def ajuste_ce(self) -> float | None:
        r = ajuste_ce().get(self.giro.clave)
        return None if r is None or not np.isfinite(r) else float(r)

    def rango(self, ventas: float | np.ndarray) -> tuple:
        """(bajo, alto): ENIGH y ENIGH × (ventas reales / gasto de hogares) del Censo Económico."""
        r = self.ajuste_ce
        if r is None:
            return ventas, ventas
        return np.minimum(ventas, ventas * r), np.maximum(ventas, ventas * r)


def puntos_demanda(g: Giro) -> pd.DataFrame:
    m = manzanas()
    total = m.hogares_hoy * m[f"g_{g.clave}"] * rutas.FACTOR_PRECIOS_ENIGH
    hogar = pd.DataFrame({"x": m.x, "y": m.y, "demanda": total * (1 - g.trabajo),
                          "origen": "hogar", "manzana": m.index})
    if g.trabajo <= 0:
        return hogar[hogar.demanda > 0].reset_index(drop=True)
    e = empleo()
    trabajo = pd.DataFrame({"x": e.x, "y": e.y,
                            "demanda": total.sum() * g.trabajo * e.empleo / e.empleo.sum(),
                            "origen": "trabajo", "manzana": -1})
    p = pd.concat([hogar, trabajo], ignore_index=True)
    return p[p.demanda > 0].reset_index(drop=True)


def mercado(clave: str, beta: float | None = None, alfa: float | None = None,
            overture: bool = True, excluir: tuple[str, ...] = ()) -> Mercado:
    g = giro(clave)
    beta = g.beta if beta is None else beta
    alfa = g.alfa if alfa is None else alfa
    dmax = DMAX_RADIOS * g.radio_m
    n = negocios()
    c = n[(n.giro == clave) & (overture | (n.fuente == "denue")) & ~n.id.isin(excluir)].reset_index(drop=True)
    p = puntos_demanda(g)
    a = c.peso.to_numpy() * c.empleados.to_numpy() ** alfa
    h = Huff(p[["x", "y"]].to_numpy(), p.demanda.to_numpy(), c[["x", "y"]].to_numpy(), a, beta, dmax)
    tipico = float(c.loc[c.fuente == "denue", "empleados"].median()) if (c.fuente == "denue").any() else 3.0
    return Mercado(g, beta, alfa, dmax, p, c, h, tipico)
