"""Microservicio 3: Visualizacion y Reportes (respuesta RESTful, no visual).

  GET  /reportes/grafico  -> invoca al ms. de Analisis y devuelve la especificacion del grafico.
  POST /reportes/grafico  -> recibe resultados ya procesados por el ms. de Analisis y los convierte.
"""
from __future__ import annotations

import hmac
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from .grafico import construir_grafico


class ProductoAnalizado(BaseModel):
    id_producto: int
    nombre_producto: str
    unidades: int = Field(ge=0)
    ingresos: int = Field(ge=0)
    participacion_ingresos_pct: float = Field(ge=0, le=100)
    ranking: int = Field(ge=1)


class ResultadoAnalisis(BaseModel):
    periodo_efectivo: str
    advertencia: str | None = None
    resumen: dict[str, Any]
    productos: list[ProductoAnalizado] = Field(max_length=500)


class FuenteAnalisis:
    """Adapter hacia el ms. de Analisis (con timeout y un reintento)."""

    def __init__(self, base_url: str, api_key: str):
        self._cli = httpx.Client(base_url=base_url, headers={"X-API-Key": api_key}, timeout=10.0)

    def tendencias(self, periodo: str) -> dict[str, Any]:
        for intento in range(2):
            try:
                r = self._cli.get("/analisis/tendencias", params={"periodo": periodo})
                r.raise_for_status()
                return r.json()
            except (httpx.TransportError, httpx.HTTPStatusError):
                if intento == 1:
                    raise
        raise RuntimeError("inalcanzable")

    def cerrar(self) -> None:
        self._cli.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not hasattr(app.state, "fuente"):
        app.state.api_key = os.environ["VISUALIZACION_API_KEY"]
        app.state.fuente = FuenteAnalisis(
            os.environ.get("ANALISIS_URL", "http://localhost:8002"), os.environ["ANALISIS_API_KEY"]
        )
    yield
    cerrar = getattr(app.state.fuente, "cerrar", None)
    if cerrar:
        cerrar()


app = FastAPI(title="Microservicio de Visualizacion y Reportes", version="1.0.0", lifespan=lifespan)


def autenticar(request: Request, x_api_key: str | None = Header(default=None)) -> None:
    if not x_api_key or not hmac.compare_digest(x_api_key, request.app.state.api_key):
        raise HTTPException(status_code=401, detail="API key invalida o ausente")


def _envolver(grafico: dict[str, Any], periodo_solicitado: str | None) -> dict[str, Any]:
    return {"generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "periodo_solicitado": periodo_solicitado, "grafico": grafico}


@app.get("/salud")
def salud():
    return {"estado": "ok", "servicio": "visualizacion"}


@app.get("/reportes/grafico", dependencies=[Depends(autenticar)])
def grafico(
    request: Request,
    periodo: Literal["semana", "mes"] = "mes",
    tipo: Literal["barras", "torta"] = "barras",
    top: int = Query(default=10, ge=1, le=50),
):
    try:
        analisis = request.app.state.fuente.tendencias(periodo)
    except (httpx.HTTPError, RuntimeError):
        raise HTTPException(502, "Microservicio de Analisis no disponible")
    return _envolver(construir_grafico(analisis, tipo, top), periodo)


@app.post("/reportes/grafico", dependencies=[Depends(autenticar)])
def grafico_desde_resultados(
    resultado: ResultadoAnalisis,
    tipo: Literal["barras", "torta"] = "barras",
    top: int = Query(default=10, ge=1, le=50),
):
    return _envolver(construir_grafico(resultado.model_dump(), tipo, top), None)
