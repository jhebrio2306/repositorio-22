"""Pruebas del microservicio de Datos. Las de API usan PostgreSQL real (TEST_DATABASE_URL)."""
import os

import pytest
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool

from app.config import Settings
from app.main import app
from app.repositories import (Periodo, PeriodoConFecha, PeriodoSinFecha, crear_repositorio)

URL = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5433/ventas")
KEY = "clave-de-prueba"
H = {"X-API-Key": KEY}


# ---- estrategias de periodo (sin base de datos) -------------------------------------------------
def test_sin_fecha_mes_es_exacto_y_sin_advertencia():
    f = PeriodoSinFecha().resolver(Periodo.MES)
    assert f.periodo_efectivo == "mes" and f.advertencia is None and f.sql == ""


def test_sin_fecha_semana_no_inventa_datos_y_lo_declara():
    f = PeriodoSinFecha().resolver(Periodo.SEMANA)
    assert f.periodo_efectivo == "mes"
    assert "no tiene fecha" in f.advertencia


def test_con_fecha_filtra_por_dias_con_parametros():
    f = PeriodoConFecha().resolver(Periodo.SEMANA)
    assert f.params == (7,) and "%s" in f.sql and "7" not in f.sql   # parametrizado, no concatenado


# ---- API con base real --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def cliente():
    try:
        pool = ConnectionPool(URL, min_size=1, max_size=3, open=False)
        pool.open(wait=True, timeout=3)
    except Exception:
        pytest.skip("PostgreSQL de pruebas no disponible")
    app.state.settings = Settings(database_url=URL, api_key=KEY)
    app.state.repo = crear_repositorio(pool)
    with TestClient(app) as c:
        yield c
    pool.close()


def test_minimo_10_filas_por_tabla(cliente):
    with app.state.repo._pool.connection() as con:
        for tabla in ("productos", "clientes", "ventas"):
            assert con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0] >= 10


def test_requiere_api_key(cliente):
    assert cliente.get("/reportes").status_code == 401
    assert cliente.get("/reportes", headers={"X-API-Key": "mala"}).status_code == 401


def test_salud_no_requiere_clave(cliente):
    assert cliente.get("/salud").json()["estado"] == "ok"


def test_total_coincide_con_suma_por_producto(cliente):
    total = cliente.get("/reportes?agrupacion=total", headers=H).json()["datos"]
    filas = cliente.get("/reportes?agrupacion=producto", headers=H).json()["datos"]
    assert total["ventas_totales"] == sum(f["unidades_vendidas"] for f in filas)
    assert total["monto_total"] == sum(f["monto_total"] for f in filas)


def test_por_producto_ordenado_por_monto_desc(cliente):
    montos = [f["monto_total"] for f in cliente.get("/reportes?agrupacion=producto", headers=H).json()["datos"]]
    assert montos == sorted(montos, reverse=True)


def test_seleccion_de_atributos(cliente):
    datos = cliente.get("/reportes?agrupacion=producto&campos=nombre_producto,monto_total", headers=H).json()["datos"]
    assert set(datos[0]) == {"nombre_producto", "monto_total"}


@pytest.mark.parametrize("campos", ["rut_cliente", "1; DROP TABLE ventas", "nombre_producto, monto_total --"])
def test_campos_invalidos_o_maliciosos_se_rechazan(cliente, campos):
    r = cliente.get("/reportes", params={"agrupacion": "producto", "campos": campos}, headers=H)
    assert r.status_code == 422


def test_periodo_invalido_422(cliente):
    assert cliente.get("/reportes?periodo=anio", headers=H).status_code == 422


def test_paginacion_cubre_todas_las_filas_sin_duplicados(cliente):
    vistos, offset = [], 0
    while True:
        r = cliente.get(f"/ventas/detalle?limit=3&offset={offset}", headers=H).json()
        if not r["filas"]:
            break
        vistos += [(f["id_producto"], f["rut_cliente"]) for f in r["filas"]]
        offset += 3
    assert len(vistos) == len(set(vistos)) == r["total_filas"]


def test_limit_fuera_de_rango_422(cliente):
    assert cliente.get("/ventas/detalle?limit=100000", headers=H).status_code == 422


def test_plan_de_ejecucion_disponible(cliente):
    r = cliente.get("/diagnostico/plan?consulta=producto", headers=H).json()
    assert any("Execution Time" in l for l in r["plan"])
