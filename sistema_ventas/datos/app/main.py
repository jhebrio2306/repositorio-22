"""Microservicio 1: Datos. API RESTful de reportes de ventas.

Endpoints
  GET /salud                      -> estado del servicio (sin autenticacion)
  GET /reportes                   -> ventas totales o por producto, semana o mes
  GET /ventas/detalle             -> filas paginadas (las consume el microservicio de Analisis)
  GET /diagnostico/plan           -> EXPLAIN ANALYZE de las consultas (analisis de rendimiento)

Seguridad: cabecera X-API-Key, consultas 100% parametrizadas, parametros validados con enums
y listas blancas (los nombres de columna nunca vienen crudos del cliente).
"""
from __future__ import annotations

import hmac
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from psycopg_pool import ConnectionPool

from .config import Settings
from .repositories import COLUMNAS, Periodo, ReporteRepository, crear_repositorio


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not hasattr(app.state, "repo"):            # los tests inyectan su propio repositorio
        settings = Settings.desde_entorno()
        pool = ConnectionPool(settings.database_url, min_size=1, max_size=settings.pool_max, open=False)
        pool.open(wait=True, timeout=15)
        app.state.settings = settings
        app.state.repo = crear_repositorio(pool)
        app.state.pool = pool
    yield
    pool = getattr(app.state, "pool", None)
    if pool:
        pool.close()


app = FastAPI(title="Microservicio de Datos", version="1.0.0", lifespan=lifespan)


# --- dependencias (inyeccion de dependencias: facilita pruebas y desacopla) -----------------------
def repo(request: Request) -> ReporteRepository:
    return request.app.state.repo


def autenticar(request: Request, x_api_key: str | None = Header(default=None)) -> None:
    esperada = request.app.state.settings.api_key
    # compare_digest evita ataques de temporizacion
    if not x_api_key or not hmac.compare_digest(x_api_key, esperada):
        raise HTTPException(status_code=401, detail="API key invalida o ausente")


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _proyectar(filas: list[dict[str, Any]], campos: str | None, clave: str) -> list[dict[str, Any]]:
    """Seleccion de atributos: el cliente pide solo las columnas que necesita (menos datos en la red)."""
    if not campos:
        return filas
    pedidos = [c.strip() for c in campos.split(",") if c.strip()]
    invalidos = [c for c in pedidos if c not in COLUMNAS[clave]]
    if invalidos:
        raise HTTPException(422, f"Campos no validos {invalidos}. Disponibles: {COLUMNAS[clave]}")
    return [{c: f[c] for c in pedidos} for f in filas]


# --- endpoints ---------------------------------------------------------------------------------
@app.get("/salud")
def salud(r: ReporteRepository = Depends(repo)):
    ok = r.verificar()
    if not ok:
        raise HTTPException(503, "Base de datos no disponible")
    return {"estado": "ok", "servicio": "datos"}


@app.get("/reportes", dependencies=[Depends(autenticar)])
def reportes(
    periodo: Periodo = Periodo.MES,
    agrupacion: Literal["total", "producto"] = "total",
    campos: str | None = Query(default=None, description="Columnas separadas por coma"),
    r: ReporteRepository = Depends(repo),
):
    if agrupacion == "total":
        fila, f = r.total(periodo)
        datos: Any = _proyectar([fila], campos, "total")[0]
    else:
        filas, f = r.por_producto(periodo)
        datos = _proyectar(filas, campos, "producto")
    return {
        "periodo_solicitado": periodo.value,
        "periodo_efectivo": f.periodo_efectivo,
        "agrupacion": agrupacion,
        "advertencia": f.advertencia,
        "generado_en": _ahora(),
        "datos": datos,
    }


@app.get("/ventas/detalle", dependencies=[Depends(autenticar)])
def detalle(
    periodo: Periodo = Periodo.MES,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    r: ReporteRepository = Depends(repo),
):
    filas, total, f = r.detalle(periodo, limit, offset)
    return {
        "periodo_solicitado": periodo.value,
        "periodo_efectivo": f.periodo_efectivo,
        "advertencia": f.advertencia,
        "total_filas": total,
        "limit": limit,
        "offset": offset,
        "filas": filas,
    }


@app.get("/diagnostico/plan", dependencies=[Depends(autenticar)])
def plan(
    consulta: Literal["total", "producto"] = "producto",
    periodo: Periodo = Periodo.MES,
    r: ReporteRepository = Depends(repo),
):
    return r.explicar(consulta, periodo)
