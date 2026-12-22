# -*- coding: utf-8 -*-
import os
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import Queue
from typing import List, Dict

def _procesar_subconjunto(args: tuple) -> dict: #Recibe (subconjunto, cola) y envía resultado por IPC.
    subconjunto, cola = args
    if not subconjunto:
        cola.put({"parcial": 0, "productos": {}})
        return {"parcial": 0}
    
    parcial = 0
    productos: Dict[str, int] = {}
    for item in subconjunto:
        nombre = item["nombre_producto"]
        cantidad = item["total_ventas"]
        parcial += cantidad
        productos[nombre] = productos.get(nombre, 0) + cantidad
    
    # IPC: envía resultado parcial al proceso principal
    cola.put({"parcial": parcial, "productos": productos})
    return {"parcial": parcial}

# Divide los datos en n subconjuntos balanceados.
def dividir_en_subconjuntos(datos: List[dict], n: int) -> List[List[dict]]:
    if not datos:
        return [[] for _ in range(n)]
    tam = max(1, len(datos) // n)
    return [datos[i:i+tam] for i in range(0, len(datos), tam)] or [[]]

# Procesamos los datos en paralelo usando ProcessPoolExecutor + IPC Queue.
def procesar_en_paralelo(datos: List[dict]) -> dict:
    n_procesos = min(os.cpu_count() or 2, 4, max(1, len(datos)))
    subconjuntos = dividir_en_subconjuntos(datos, n_procesos)
    
    cola: Queue = Queue()
    args = [(sub, cola) for sub in subconjuntos]
    
    with ProcessPoolExecutor(max_workers=n_procesos) as executor:
        list(executor.map(_procesar_subconjunto, args))
    
    # Recolecta exactamente n_procesos mensajes
    resultados_parciales = []
    for _ in range(n_procesos):
        try:
            resultados_parciales.append(cola.get(timeout=30))
        except Exception:
            break
    
    # Consolidamos resultados
    total = sum(r.get("parcial", 0) for r in resultados_parciales)
    productos_consolidados: Dict[str, int] = {}
    for r in resultados_parciales:
        for nombre, cant in r.get("productos", {}).items():
            productos_consolidados[nombre] = productos_consolidados.get(nombre, 0) + cant
    
    tendencia = "alcista" if total > 0 else "sin_datos"
    
    return {
        "total_procesado": total,
        "productos_consolidados": productos_consolidados,
        "tendencia_general": tendencia,
        "procesos_utilizados": n_procesos,
        "resultados_parciales": resultados_parciales
    }