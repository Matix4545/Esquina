import numpy as np
import pytest

from esquina.huff import Huff, decaimiento


def _base(**kw):
    demanda_xy = np.array([[0, 0], [1000, 0], [5000, 0]], float)
    demanda = np.array([100.0, 100.0, 50.0])
    tiendas_xy = np.array([[0, 0], [1000, 0]], float)
    atractivo = np.array([1.0, 1.0])
    args = dict(beta=2.0, dmax=2000.0) | kw
    return Huff(demanda_xy, demanda, tiendas_xy, atractivo, **args)


def test_decaimiento_tiene_piso_en_d0():
    assert decaimiento(np.array([0.0]), 2.0)[0] == decaimiento(np.array([100.0]), 2.0)[0]
    assert decaimiento(np.array([1000.0]), 2.0)[0] == pytest.approx(1.0)


def test_simetria_y_demanda_sin_atender():
    h = _base()
    v = h.ventas_existentes()
    assert v[0] == pytest.approx(v[1])
    assert v.sum() == pytest.approx(200.0)          # el punto a 5 km no llega a ninguna
    assert h.demanda_sin_atender() == pytest.approx(50.0)


def test_negocio_nuevo_se_lleva_lo_no_atendido():
    h = _base()
    ventas = h.ventas_nuevo(np.array([[5000, 0]]), 1.0)
    assert ventas[0] == pytest.approx(50.0)


def test_impacto_conserva_la_demanda():
    h = _base()
    xy = np.array([[500, 0]])
    despues, captado = h.impacto(xy, 2.0)
    assert despues.sum() + captado.sum() == pytest.approx(200.0)
    assert captado.sum() == pytest.approx(h.ventas_nuevo(xy, 2.0)[0])
    assert (despues <= h.ventas_existentes() + 1e-9).all()


def test_mayor_atractivo_vende_mas():
    h = _base()
    xy = np.array([[500, 0], [500, 0]])
    chico, grande = h.ventas_nuevo(xy, np.array([1.0, 4.0]))
    assert grande > chico


def test_sin_competidores():
    h = Huff(np.array([[0, 0]]), np.array([10.0]), np.empty((0, 2)), np.empty(0), 2.0, 1000.0)
    assert h.ventas_existentes().size == 0
    assert h.ventas_nuevo(np.array([[100, 0]]), 1.0)[0] == pytest.approx(10.0)
