# -*- coding: utf-8 -*-
from pydantic import BaseModel, Field
from typing import List

class Producto(BaseModel):
    id_producto: int
    nombre_producto: str
    descripcion_producto: str | None = None
    valor_producto: float = Field(gt=0)

class VentaReporte(BaseModel):
    id_producto: int
    nombre_producto: str
    total_ventas: int

class ReporteResponse(BaseModel):
    periodo: str
    tipo: str
    datos: List[VentaReporte]
    total_general: int
