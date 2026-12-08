import numpy as np

from esquina.calibracion import Calibrador


def _alberca(n=400, semilla=3):
    r = np.random.default_rng(semilla)
    internet = (r.random(n) < 0.6).astype(float)
    ocupantes = r.integers(1, 7, n).astype(float)
    num = np.column_stack([internet, ocupantes])
    den = np.ones_like(num)
    return num, den, r.uniform(0.5, 2.0, n)


def test_reproduce_metas_alcanzables():
    num, den, w = _alberca()
    cal = Calibrador(num, den, w)
    T = np.array([[0.30, 2.5], [0.85, 4.0]])
    p = cal.resolver(T, tau=1e6)
    assert np.allclose(p.sum(0), 1)
    assert np.allclose(cal.ajuste(T, p), T, atol=1e-3)


def test_tau_chico_se_queda_cerca_de_la_alberca():
    num, den, w = _alberca()
    cal = Calibrador(num, den, w)
    T = np.array([[0.30, 2.5]])
    suelto = cal.ajuste(T, cal.resolver(T, tau=1e-4))[0]
    media = (w @ num) / w.sum()
    assert np.allclose(suelto, media, atol=0.01)


def test_excluir_hogares():
    num, den, w = _alberca()
    cal = Calibrador(num, den, w)
    T = np.array([[0.5, 3.0]])
    fuera = np.zeros((len(w), 1), bool)
    fuera[:50] = True
    p = cal.resolver(T, tau=100.0, excluir=fuera)
    assert p[:50].sum() == 0


def test_estimar_en_lotes_igual_que_de_una_vez():
    num, den, w = _alberca()
    cal = Calibrador(num, den, w)
    T = np.array([[0.3, 2.5], [0.5, 3.0], [0.7, 3.5]])
    salidas = num[:, :1] * 10
    a = cal.estimar(T, np.full(3, 50.0), salidas, lote=2)
    b = cal.resolver(T, np.full(3, 50.0)).T @ salidas
    assert np.allclose(a, b)
