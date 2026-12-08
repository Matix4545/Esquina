import pytest

from esquina.giros import GIROS, LUGARES, ORDEN_NOMBRE, POR_CLAVE, giro, giro_overture, giro_por_scian


def test_claves_unicas_y_orden_completo():
    assert len(POR_CLAVE) == len(GIROS)
    assert sorted(ORDEN_NOMBRE) == sorted(POR_CLAVE)


def test_scian_no_se_repite_entre_giros():
    vistos = {}
    for g in GIROS:
        for c in g.scian:
            assert c not in vistos, f"{c} está en {vistos.get(c)} y {g.clave}"
            vistos[c] = g.clave


def test_lugares_validos():
    for g in GIROS:
        assert g.lugares is None or set(g.lugares) <= set(LUGARES)


def test_gasto_con_exclusiones():
    ropa = giro("ropa")
    assert ropa.es_gasto("031211")
    assert not ropa.es_gasto("031241")


@pytest.mark.parametrize("nombre,categoria,esperado", [
    ("Tortillería La Esperanza", "restaurant", "tortilleria"),
    ("Farmacias Similares", None, "farmacia"),
    ("Abarrotes Doña Lupe", "grocery_store", "abarrotes"),
    ("Mi Negocio", "hardware_store", "ferreteria"),
    ("Mi Negocio", "bank", None),
])
def test_giro_overture(nombre, categoria, esperado):
    assert giro_overture(nombre, categoria) == esperado


def test_giro_por_scian():
    assert giro_por_scian("311830") == "tortilleria"
    assert giro_por_scian("999999") is None
    with pytest.raises(KeyError):
        giro("no_existe")
