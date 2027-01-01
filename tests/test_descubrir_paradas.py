"""Tests de la selección de paradas (sin llamar a la API)."""
from descubrir_paradas import extraer_paradas, intermedias, repartir


def test_repartir_incluye_primera_y_ultima():
    assert repartir(list(range(10)), 3) == [0, 4, 9]   # round(4.5) = 4 en Python


def test_repartir_casos_limite():
    assert repartir([1, 2], 5) == [1, 2]
    assert repartir([1, 2, 3], 1) == [2]
    assert repartir([], 3) == []


def test_extraer_paradas_formato_con_stops():
    datos = {"code": "00", "data": [{"stops": [
        {"stop": "1234", "name": "Moncloa ", "geometry": {"coordinates": [-3.71, 40.43]}},
        {"stop": "72", "name": "Cibeles"},
    ]}]}
    paradas = extraer_paradas(datos)
    assert [p["parada"] for p in paradas] == [1234, 72]
    assert paradas[0]["nombre"] == "Moncloa"
    assert paradas[0]["lat"] == 40.43
    assert paradas[1]["lon"] is None


def test_extraer_paradas_con_otros_nombres_de_campo():
    datos = {"data": [{"node": "8_1001", "stopName": "A"}, {"node": "8_1002", "stopName": "B"}]}
    assert [p["parada"] for p in extraer_paradas(datos)] == [1001, 1002]


def test_extraer_paradas_sin_paradas():
    assert extraer_paradas({"data": [{"line": "27"}]}) == []


def test_intermedias_quita_cabeceras():
    assert intermedias([1, 2, 3, 4]) == [2, 3]
    assert intermedias([1, 2]) == [1, 2]
