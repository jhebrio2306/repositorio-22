from __future__ import annotations

import multiprocessing as mp
import random
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import reduce
from typing import Any

from .estrategias import EstrategiaAnalisis, Fila, procesar_en_proceso


def generar_filas(n: int, semilla: int = 42) -> list[Fila]:
    rnd = random.Random(semilla)          # semilla fija: resultados reproducibles
    precios = {i: 5000 + i * 3700 for i in range(1, 41)}
    filas = []
    for _ in range(n):
        p = rnd.randint(1, 40)
        filas.append({"id_producto": p, "nombre_producto": f"Producto {p}",
                      "valor_producto": precios[p], "rut_cliente": f"{rnd.randint(1, 50000)}-k"})
    return filas


def _trocear(filas: list[Fila], partes: int) -> list[list[Fila]]:
    tam = -(-len(filas) // partes)  # division techo
    return [filas[i:i + tam] for i in range(0, len(filas), tam)]


def _reducir(estrategia: EstrategiaAnalisis, parciales: list[Any]) -> Any:
    return reduce(estrategia.combinar, parciales, estrategia.vacio())


def ejecutar_benchmark(estrategia: EstrategiaAnalisis, n_filas: int, workers: int) -> dict[str, Any]:
    filas = generar_filas(n_filas)
    trozos = _trocear(filas, workers)
    resultados: dict[str, Any] = {}
    finales: dict[str, dict] = {}

    t = time.perf_counter()
    acum = estrategia.procesar(filas)
    resultados["secuencial"] = time.perf_counter() - t
    finales["secuencial"] = estrategia.finalizar(acum)

    t = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        parciales = list(ex.map(estrategia.procesar, trozos))
    finales["hilos"] = estrategia.finalizar(_reducir(estrategia, parciales))
    resultados["hilos"] = time.perf_counter() - t

    t = time.perf_counter()
    # 'spawn' es mas seguro que 'fork' dentro de un servidor con hilos
    with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn")) as ex:
        parciales = list(ex.map(procesar_en_proceso, [estrategia] * len(trozos), trozos))
    finales["procesos"] = estrategia.finalizar(_reducir(estrategia, parciales))
    resultados["procesos"] = time.perf_counter() - t

    base = resultados["secuencial"]
    identicos = finales["hilos"] == finales["secuencial"] == finales["procesos"]
    return {
        "origen_datos": "sintetico (semilla fija); no proviene de la base de ventas",
        "filas": n_filas,
        "workers": workers,
        "tiempos_ms": {k: round(v * 1000, 2) for k, v in resultados.items()},
        "speedup_vs_secuencial": {k: round(base / v, 2) for k, v in resultados.items()},
        "resultados_identicos": identicos,
        "nota": "El tiempo de 'procesos' incluye crear los procesos y serializar los datos; "
                "con pocas filas el paralelismo NO conviene.",
    }
