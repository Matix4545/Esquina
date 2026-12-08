"""Los datos de la app web son coherentes con el modelo de Python."""

import numpy as np
import pytest

from esquina import rutas

pytestmark = pytest.mark.skipif(not (rutas.PROCESADOS / "negocios_cajeme.parquet").exists(),
                                reason="faltan datos procesados (correr los ETL)")


def test_datos_y_poligonos():
    from esquina import web
    from esquina.giros import GIROS
    from esquina.mercado import mercado
    d = web.datos()
    n = len(d["mz"]["cvegeo"])
    assert n > 1000
    for k in ("x", "y", "hog", "pob", "ing"):
        assert len(d["mz"][k]) == n
    assert {g["clave"] for g in d["giros"]} == {g.clave for g in GIROS}
    for g in d["giros"]:
        assert len(d["mz"]["g"][g["clave"]]) == n
        neg = d["neg"][g["clave"]]
        assert len({len(v) for v in neg.values()}) == 1
    # El gasto total del giro coincide con el que usa el modelo de Python (pesos de hoy).
    m = mercado("tortilleria")
    hog = np.array(d["mz"]["hog"])
    gasto = (hog * np.array(d["mz"]["g"]["tortilleria"])).sum()
    assert gasto == pytest.approx(m.puntos.demanda.sum(), rel=1e-3)
    p = web.poligonos(d["mz"]["cvegeo"])
    assert len(p["anillos"]) == len(p["mz"]) and max(p["mz"]) < n
