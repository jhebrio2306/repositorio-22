"""Microservicio 2: Procesamiento Paralelo y Analisis.

  GET /salud
  GET /analisis/tendencias  -> recupera datos del ms. Datos (HTTP), los divide en subconjuntos y los
                               analiza en paralelo con un pipeline productor-consumidor.
  GET /analisis/benchmark   -> compara secuencial / hilos / procesos con datos sinteticos.
"""
from __future__ import annotations

import hmac
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request

from .benchmark import ejecutar_benchmark
from .cliente_datos import ClienteDatosHttp, DatosNoDisponible, FuenteDatos
from .estrategias import DemandaPorProducto
from .pipeline import ErrorDePipeline, PipelineProductorConsumidor


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not hasattr(app.state, "fuente"):
        app.state.api_key = os.environ["ANALISIS_API_KEY"]
        app.state.fuente = ClienteDatosHttp(
            os.environ.get("DATOS_URL", "http://localhost:8001"), os.environ["DATOS_API_KEY"]
        )
    yield
    cerrar = getattr(app.state.fuente, "cerrar", None)
    if cerrar:
        cerrar()


app = FastAPI(title="Microservicio de Procesamiento Paralelo y Analisis", version="1.0.0", lifespan=lifespan)


def autenticar(request: Request, x_api_key: str | None = Header(default=None)) -> None:
    if not x_api_key or not hmac.compare_digest(x_api_key, request.app.state.api_key):
        raise HTTPException(status_code=401, detail="API key invalida o ausente")


def fuente(request: Request) -> FuenteDatos:
    return request.app.state.fuente


@app.get("/salud")
def salud():
    return {"estado": "ok", "servicio": "analisis"}


@app.get("/analisis/tendencias", dependencies=[Depends(autenticar)])
def tendencias(
    periodo: Literal["semana", "mes"] = "mes",
    consumidores: int = Query(default=4, ge=1, le=16, description="hilos consumidores"),
    tam_subconjunto: int = Query(default=5, ge=1, le=1000, description="filas por subconjunto"),
    f: FuenteDatos = Depends(fuente),
):
    pipeline = PipelineProductorConsumidor(f, DemandaPorProducto(), consumidores, tam_subconjunto)
    try:
        r = pipeline.ejecutar(periodo)
    except DatosNoDisponible as e:
        raise HTTPException(502, f"No se pudo obtener datos: {e}")
    except ErrorDePipeline:
        raise HTTPException(500, "Error interno procesando el analisis")   # sin filtrar detalles internos
    return {
        "periodo_solicitado": periodo,
        "periodo_efectivo": r.periodo_efectivo,
        "advertencia": r.advertencia,
        "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metricas_ejecucion": r.metricas,
        **r.analisis,
    }


@app.get("/analisis/benchmark", dependencies=[Depends(autenticar)])
def benchmark(
    filas: int = Query(default=200_000, ge=1_000, le=2_000_000),
    workers: int = Query(default=4, ge=1, le=16),
):
    return ejecutar_benchmark(DemandaPorProducto(), filas, workers)
