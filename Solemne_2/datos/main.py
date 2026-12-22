# -*- coding: utf-8 -*-
from fastapi import FastAPI, HTTPException, Query
from contextlib import asynccontextmanager
from typing import Literal
from db import get_pool, close_pool
from queries import build_query
from models import ReporteResponse, VentaReporte

@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_pool()
    yield
    await close_pool()

app = FastAPI(title="MS1 - Datos", lifespan=lifespan)

@app.get("/reportes", response_model=ReporteResponse)
async def get_reportes(
    periodo: Literal["semana", "mes"] = Query(...),
    tipo: Literal["total", "por_producto"] = Query(...)
):
    pool = await get_pool()
    query = build_query(periodo, tipo)
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(query)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error BD: {e}")
    
    if tipo == "total":
        total = rows[0]["total_general"] if rows else 0
        return ReporteResponse(periodo=periodo, tipo=tipo, datos=[], total_general=total)
    
    datos = [VentaReporte(**dict(r)) for r in rows]
    return ReporteResponse(
        periodo=periodo, tipo=tipo, datos=datos,
        total_general=sum(d.total_ventas for d in datos)
    )

@app.get("/health")
async def health():
    return {"status": "ok", "service": "ms1"}