# -*- coding: utf-8 -*-
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Literal
from cliente_ms1 import obtener_reportes
from procesador import procesar_en_paralelo

app = FastAPI(title="MS2 - Procesamiento Paralelo")

class AnalisisRequest(BaseModel):
    periodo: Literal["semana", "mes"]
    tipo: Literal["total", "por_producto"] = "por_producto"

@app.post("/analizar")
async def analizar(req: AnalisisRequest):
    try:
        datos_ms1 = await obtener_reportes(req.periodo, req.tipo)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error MS1: {e}")
    
    datos = datos_ms1.get("datos", [])
    if not datos:
        return {
            "periodo": req.periodo, "tipo": req.tipo,
            "tendencia_general": "sin_datos",
            "productos_consolidados": {},
            "total_procesado": 0
        }
    
    resultado = procesar_en_paralelo(datos)
    return {
        "periodo": req.periodo,
        "tipo": req.tipo,
        **resultado
    }

@app.get("/health")
async def health():
    return {"status": "ok", "service": "ms2"}