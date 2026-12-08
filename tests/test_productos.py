"""Prueba de punta a punta con los datos procesados (se salta si no están)."""

import numpy as np
import pytest

from esquina import rutas

pytestmark = pytest.mark.skipif(not (rutas.PROCESADOS / "negocios_cajeme.parquet").exists(),
                                reason="faltan datos procesados (correr los ETL)")

CENTRO = (-109.9406, 27.4863)


def test_sondeo_y_reporte():
    from esquina.productos import sondeo
    from esquina.reporte import html_sondeo
    s = sondeo("tortilleria", *CENTRO)
    assert s.ventas > 0 and s.rango[0] <= s.rango[1]
    assert 0 <= s.percentil <= 100
    assert s.zona["hogares"] > 500
    assert s.captado.sum() == pytest.approx(s.ventas)
    texto = html_sondeo(s)
    assert texto.startswith("<!DOCTYPE html>") and "Percentil" in texto


def test_radar_cubre_todos_los_giros():
    from esquina.giros import GIROS
    from esquina.productos import radar
    r = radar(*CENTRO)
    assert len(r) == len(GIROS)
    assert r.percentil.is_monotonic_decreasing


def test_atlas_y_mejores_separados():
    from esquina.productos import a_metros, atlas, mejores
    a = atlas("farmacia", resolucion=8)
    assert len(a) > 50 and (a.ventas >= 0).all()
    top = mejores(a, 5, 1500)
    xy = a_metros(top.lon.to_numpy(), top.lat.to_numpy())
    d = np.hypot(xy[:, None, 0] - xy[None, :, 0], xy[:, None, 1] - xy[None, :, 1])
    assert (d[np.triu_indices(len(top), 1)] >= 1500).all()
