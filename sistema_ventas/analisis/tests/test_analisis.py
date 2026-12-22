import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.benchmark import ejecutar_benchmark, generar_filas
from app.cliente_datos import DatosNoDisponible, FuenteDatos
from app.estrategias import DemandaPorProducto, EstrategiaAnalisis
from app.main import app
from app.pipeline import ErrorDePipeline, PipelineProductorConsumidor


class FuenteEnMemoria(FuenteDatos):
    """Doble de prueba: pagina una lista como lo haria el microservicio de Datos."""

    def __init__(self, filas, falla_en_offset=None, advertencia=None):
        self.filas, self.falla_en_offset, self.advertencia = filas, falla_en_offset, advertencia

    def detalle(self, periodo, limit, offset):
        if self.falla_en_offset is not None and offset >= self.falla_en_offset:
            raise DatosNoDisponible("caido")
        return {"periodo_efectivo": "mes", "advertencia": self.advertencia, "total_filas": len(self.filas),
                "filas": self.filas[offset:offset + limit]}


FILAS = generar_filas(5000)


def secuencial(filas):
    e = DemandaPorProducto()
    return e.finalizar(e.procesar(filas))


@pytest.mark.parametrize("consumidores,tam", [(1, 5000), (1, 7), (2, 100), (4, 33), (8, 1), (16, 250)])
def test_resultado_independiente_del_numero_de_hilos_y_del_tamano(consumidores, tam):
    r = PipelineProductorConsumidor(FuenteEnMemoria(FILAS), DemandaPorProducto(), consumidores, tam).ejecutar("mes")
    assert r.analisis == secuencial(FILAS)
    assert sum(r.metricas["filas_por_hilo"].values()) == len(FILAS)     # ninguna fila perdida ni repetida


def test_sin_condicion_de_carrera_bajo_estres():
    filas = generar_filas(60000, semilla=7)
    esperado = secuencial(filas)
    for _ in range(5):
        r = PipelineProductorConsumidor(FuenteEnMemoria(filas), DemandaPorProducto(), 8, 50, capacidad_cola=2).ejecutar("mes")
        assert r.analisis == esperado


def test_fuente_vacia():
    r = PipelineProductorConsumidor(FuenteEnMemoria([]), DemandaPorProducto(), 3, 5).ejecutar("mes")
    assert r.analisis["productos"] == [] and r.analisis["resumen"]["ventas_totales"] == 0


def test_propaga_advertencia_de_datos():
    r = PipelineProductorConsumidor(FuenteEnMemoria(FILAS[:10], advertencia="ojo"), DemandaPorProducto()).ejecutar("semana")
    assert r.advertencia == "ojo"


def test_falla_de_la_fuente_a_mitad_no_deja_hilos_colgados():
    antes = threading.active_count()
    t0 = time.time()
    with pytest.raises(DatosNoDisponible):
        PipelineProductorConsumidor(FuenteEnMemoria(FILAS, falla_en_offset=100), DemandaPorProducto(), 4, 10).ejecutar("mes")
    assert time.time() - t0 < 5
    time.sleep(0.3)
    assert threading.active_count() <= antes


class EstrategiaRota(DemandaPorProducto):
    def procesar(self, filas):
        raise ZeroDivisionError("bug en el analisis")


def test_error_en_un_consumidor_cancela_todo_sin_deadlock():
    t0 = time.time()
    with pytest.raises(ErrorDePipeline, match="ZeroDivisionError"):
        PipelineProductorConsumidor(FuenteEnMemoria(FILAS), EstrategiaRota(), 4, 10, capacidad_cola=1).ejecutar("mes")
    assert time.time() - t0 < 5


def test_parametros_invalidos():
    with pytest.raises(ValueError):
        PipelineProductorConsumidor(FuenteEnMemoria([]), DemandaPorProducto(), consumidores=0)


def test_combinar_es_asociativa_y_conmutativa():
    e = DemandaPorProducto()
    a, b, c = (e.procesar(FILAS[i::3]) for i in range(3))
    izq = e.finalizar(e.combinar(e.combinar(a, b), c))
    der = e.finalizar(e.combinar(a, e.combinar(c, b)))
    assert izq == der == secuencial(FILAS)


def test_clasificacion_de_demanda_y_ranking():
    filas = [{"id_producto": 1, "nombre_producto": "A", "valor_producto": 100, "rut_cliente": str(i)} for i in range(3)]
    filas += [{"id_producto": 2, "nombre_producto": "B", "valor_producto": 900, "rut_cliente": "x"}]
    p = {x["nombre_producto"]: x for x in secuencial(filas)["productos"]}
    assert p["A"]["demanda"] == "alta" and p["B"]["demanda"] == "baja"
    assert p["B"]["ranking"] == 1 and p["A"]["participacion_ingresos_pct"] == 25.0


def test_benchmark_variantes_dan_el_mismo_resultado():
    r = ejecutar_benchmark(DemandaPorProducto(), 3000, 2)
    assert r["resultados_identicos"] is True


# ---- API ----------------------------------------------------------------------------------------
@pytest.fixture()
def cliente():
    app.state.api_key = "k"
    app.state.fuente = FuenteEnMemoria(FILAS[:40])
    with TestClient(app) as c:
        yield c


def test_api_requiere_clave(cliente):
    assert cliente.get("/analisis/tendencias").status_code == 401


def test_api_tendencias_ok(cliente):
    r = cliente.get("/analisis/tendencias?consumidores=3&tam_subconjunto=7", headers={"X-API-Key": "k"})
    assert r.status_code == 200 and r.json()["resumen"]["ventas_totales"] == 40


def test_api_datos_caido_devuelve_502(cliente):
    app.state.fuente = FuenteEnMemoria(FILAS, falla_en_offset=0)
    assert cliente.get("/analisis/tendencias", headers={"X-API-Key": "k"}).status_code == 502


def test_api_valida_parametros(cliente):
    h = {"X-API-Key": "k"}
    assert cliente.get("/analisis/tendencias?consumidores=0", headers=h).status_code == 422
    assert cliente.get("/analisis/tendencias?periodo=anio", headers=h).status_code == 422
    assert cliente.get("/analisis/benchmark?filas=99999999", headers=h).status_code == 422
