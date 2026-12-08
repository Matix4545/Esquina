import numpy as np

from esquina.amai import CORTES, NIVELES, nivel_amai, puntos_amai


def test_puntos_de_un_hogar_conocido():
    # Profesional completa (59) + 1 baño (24) + 1 auto (22) + internet (32)
    # + 2 ocupados (31) + 3 dormitorios (24) = 192 → C+
    p = puntos_amai(["10"], [1], [1], [1], [2], [3])
    assert p[0] == 192
    assert nivel_amai(p)[0] == "C+"


def test_topes_de_las_escalas():
    # 5 baños, 4 autos, 9 ocupados y 8 dormitorios valen lo mismo que el último escalón
    alto = puntos_amai(["11"], [5], [4], [1], [9], [8])
    tope = puntos_amai(["11"], [2], [2], [1], [4], [4])
    assert alto[0] == tope[0] == 85 + 47 + 43 + 32 + 61 + 32


def test_cortes_incluyen_el_limite_superior():
    assert list(nivel_amai(CORTES)) == NIVELES[:-1]
    assert list(nivel_amai([c + 1 for c in CORTES])) == NIVELES[1:]
    assert nivel_amai([0])[0] == "E"


def test_dato_faltante_da_nan():
    p = puntos_amai(["10"], [np.nan], [1], [1], [2], [3])
    assert np.isnan(p[0])
    assert nivel_amai(p)[0] is None
