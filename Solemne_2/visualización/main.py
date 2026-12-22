# -*- coding: utf-8 -*-
from fastapi import FastAPI, HTTPException, Query
from typing import Literal
from cliente_ms2 import obtener_analisis

app = FastAPI(title="MS3 - Visualización y Reportes")

@app.get("/reporte/grafico")
async def reporte_grafico(
    periodo: Literal["semana", "mes"] = Query(...),
    tipo: Literal["por_producto"] = Query("por_producto")
):
    try:
        analisis = await obtener_analisis(periodo, tipo)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error MS2: {e}")
    
    productos = analisis.get("productos_consolidados", {})
    # Ordenar descendente por cantidad
    ordenados = sorted(productos.items(), key=lambda x: x[1], reverse=True)
    
    return {
        "titulo": f"Ventas por producto ({periodo})",
        "labels": [p[0] for p in ordenados],
        "values": [p[1] for p in ordenados],
        "tendencia": analisis.get("tendencia_general", "sin_datos"),
        "total_procesado": analisis.get("total_procesado", 0),
        "metadata": {
            "periodo": periodo,
            "procesos_utilizados": analisis.get("procesos_utilizados", 0),
            "nota": "El esquema Ventas no incluye fecha; el periodo es etiqueta de contrato."
        }
    }

@app.get("/health")
async def health():
    return {"status": "ok", "service": "ms3"}