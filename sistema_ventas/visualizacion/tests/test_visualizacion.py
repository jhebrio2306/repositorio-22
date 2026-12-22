import httpx
import pytest
from fastapi.testclient import TestClient

from app.grafico import GraficoBuilder, construir_grafico
from app.main import app

ANALISIS = {
    "periodo_efectivo": "mes",
    "advertencia": None,
    "resumen": {"ventas_totales": 6, "ingresos_totales": 1000},
    "productos": [
        {"id_producto": 2, "nombre_producto": "B", "unidades": 1, "ingresos": 300, "participacion_ingresos_pct": 30.0, "ranking": 2},
        {"id_producto": 1, "nombre_producto": "A", "unidades": 5, "ingresos": 700, "participacion_ingresos_pct": 70.0, "ranking": 1},
    ],
}


class FuenteFalsa:
    def __init__(self, datos=None, error=False):
        self.datos, self.error = datos, error

    def tendencias(self, periodo):
        if self.error:
            raise httpx.ConnectError("caido")
        return self.datos


@pytest.fixture()
def cliente():
    app.state.api_key = "k"
    app.state.fuente = FuenteFalsa(ANALISIS)
    with TestClient(app) as c:
        yield c


H = {"X-API-Key": "k"}


def test_barras_ordenadas_por_ranking_con_dos_series():
    g = construir_grafico(ANALISIS, "barras", 10)
    assert g["etiquetas"] == ["A", "B"]
    assert [s["nombre"] for s in g["series"]] == ["Ingresos", "Unidades"]
    assert g["series"][0]["valores"] == [700, 300]


def test_torta_usa_participacion():
    g = construir_grafico(ANALISIS, "torta", 10)
    assert g["tipo"] == "torta" and g["series"][0]["valores"] == [70.0, 30.0]


def test_top_recorta_y_avisa():
    g = construir_grafico(ANALISIS, "barras", 1)
    assert g["etiquetas"] == ["A"] and any("1 de 2" in a for a in g["advertencias"])


def test_la_advertencia_del_analisis_llega_al_grafico():
    g = construir_grafico({**ANALISIS, "advertencia": "dato parcial"}, "barras", 5)
    assert "dato parcial" in g["advertencias"]


def test_builder_rechaza_serie_de_largo_incorrecto():
    with pytest.raises(ValueError):
        GraficoBuilder().etiquetas(["a", "b"]).serie("x", [1], "u")


def test_get_ok_y_requiere_clave(cliente):
    assert cliente.get("/reportes/grafico").status_code == 401
    r = cliente.get("/reportes/grafico?tipo=torta", headers=H)
    assert r.status_code == 200 and r.json()["grafico"]["tipo"] == "torta"


def test_get_con_analisis_caido_da_502(cliente):
    app.state.fuente = FuenteFalsa(error=True)
    assert cliente.get("/reportes/grafico", headers=H).status_code == 502


def test_post_recibe_resultados_procesados(cliente):
    r = cliente.post("/reportes/grafico", json=ANALISIS, headers=H)
    assert r.status_code == 200 and r.json()["grafico"]["etiquetas"] == ["A", "B"]


def test_post_rechaza_datos_invalidos(cliente):
    malo = {**ANALISIS, "productos": [{**ANALISIS["productos"][0], "ingresos": -5}]}
    assert cliente.post("/reportes/grafico", json=malo, headers=H).status_code == 422


def test_parametros_invalidos_422(cliente):
    assert cliente.get("/reportes/grafico?tipo=pastel", headers=H).status_code == 422
    assert cliente.get("/reportes/grafico?top=0", headers=H).status_code == 422
