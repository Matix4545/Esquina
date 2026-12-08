"""Alberca de hogares de la ENIGH con las mismas variables que el Censo por manzana."""

from __future__ import annotations

import numpy as np
import pandas as pd

from esquina import amai, rutas
from esquina.giros import GIROS

# Mismo orden que etl.censo.VARIABLES_CENSO: (numerador, denominador) en la ENIGH
VARIABLES_ENIGH = {
    "x_internet": ("x_internet", None),
    "x_auto": ("x_auto", None),
    "x_pc": ("x_pc", None),
    "x_tvpaga": ("x_tvpaga", None),
    "x_streaming": ("x_streaming", None),
    "x_lavadora": ("x_lavadora", None),
    "x_micro": ("x_micro", None),
    "x_dorm2": ("x_dorm2", None),
    "x_cuartos3": ("x_cuartos3", None),
    "ocupantes": ("tot_integ", None),
    "ocupados": ("ocupados", None),
    "escolaridad": ("esc_num", "esc_den"),
    "posbasica": ("pb_num", "pb_den"),
    "imss": ("imss_num", "tot_integ"),
}
VARIABLES = list(VARIABLES_ENIGH)

SALIDAS_NSE = [f"nse_{n}" for n in amai.NIVELES]
SALIDAS = SALIDAS_NSE + ["ingreso_mes", "gasto_mes"] + [f"g_{g.clave}" for g in GIROS] + [f"t_{g.clave}" for g in GIROS]


def cargar(entidades=rutas.ENTIDADES_REGION, tam_loc=rutas.TAM_LOC_URBANO) -> pd.DataFrame:
    d = pd.read_parquet(rutas.PROCESADOS / "enigh_hogares.parquet")
    d = d[d.entidad.isin(entidades) & d.tam_loc.isin(tam_loc) & d.nse.notna()].reset_index(drop=True)
    for n in amai.NIVELES:
        d[f"nse_{n}"] = (d.nse == n).astype(float)
    d["ingreso_mes"] = d.ing_cor_mes
    d["gasto_mes"] = d.gasto_mon_mes
    return d


def matrices(d: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    num = np.column_stack([d[n].to_numpy(float) for n, _ in VARIABLES_ENIGH.values()])
    den = np.column_stack([d[m].to_numpy(float) if m else np.ones(len(d)) for _, m in VARIABLES_ENIGH.values()])
    return num, den
