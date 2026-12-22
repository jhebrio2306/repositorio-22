# -*- coding: utf-8 -*-
import pytest
from procesamiento.procesador import procesar_en_paralelo, dividir_en_subconjuntos

def test_dividir_subconjuntos():
    datos = [{"nombre_producto": f"P{i}", "total_ventas": i} for i in range(10)]
    subs = dividir_en_subconjuntos(datos, 4)
    assert len(subs) == 4
    assert sum(len(s) for s in subs) >= 10

def test_procesar_en_paralelo():
    datos = [
        {"nombre_producto": "Laptop", "total_ventas": 3},
        {"nombre_producto": "Mouse", "total_ventas": 5},
        {"nombre_producto": "Laptop", "total_ventas": 2},
    ]
    resultado = procesar_en_paralelo(datos)
    assert resultado["total_procesado"] == 10
    assert resultado["productos_consolidados"]["Laptop"] == 5
    assert resultado["procesos_utilizados"] >= 1