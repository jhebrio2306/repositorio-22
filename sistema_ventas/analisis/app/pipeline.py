from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from .cliente_datos import DatosNoDisponible, FuenteDatos
from .estrategias import EstrategiaAnalisis

_FIN = None  # centinela


class ErrorDePipeline(Exception):
    pass


@dataclass
class ResultadoPipeline:
    analisis: dict[str, Any]
    periodo_efectivo: str
    advertencia: str | None
    metricas: dict[str, Any] = field(default_factory=dict)


class PipelineProductorConsumidor:
    def __init__(self, fuente: FuenteDatos, estrategia: EstrategiaAnalisis,
                 consumidores: int = 4, tam_subconjunto: int = 5, capacidad_cola: int = 4):
        if consumidores < 1 or tam_subconjunto < 1 or capacidad_cola < 1:
            raise ValueError("consumidores, tam_subconjunto y capacidad_cola deben ser >= 1")
        self._fuente = fuente
        self._estrategia = estrategia
        self._n = consumidores
        self._tam = tam_subconjunto
        self._cap = capacidad_cola

    def ejecutar(self, periodo: str) -> ResultadoPipeline:
        t0 = time.perf_counter()
        cola: queue.Queue = queue.Queue(maxsize=self._cap)
        cancelar = threading.Event()
        lock = threading.Lock()
        errores: list[BaseException] = []
        estado: dict[str, Any] = {"acumulado": self._estrategia.vacio(), "meta": {}, "subconjuntos": 0}
        por_hilo: dict[str, int] = {}

        def registrar_error(e: BaseException) -> None:
            with lock:
                errores.append(e)
            cancelar.set()

        def poner(item: Any) -> bool:
            """put con espera acotada: nunca se bloquea para siempre si se cancela."""
            while not cancelar.is_set():
                try:
                    cola.put(item, timeout=0.2)
                    return True
                except queue.Full:
                    continue
            return False

        def productor() -> None:
            try:
                offset, total = 0, None
                while total is None or offset < total:
                    if cancelar.is_set():
                        return
                    pagina = self._fuente.detalle(periodo, self._tam, offset)
                    if total is None:
                        total = pagina["total_filas"]
                        estado["meta"] = {"periodo_efectivo": pagina["periodo_efectivo"],
                                          "advertencia": pagina["advertencia"], "total_filas": total}
                    if not pagina["filas"]:
                        break
                    if not poner(pagina["filas"]):
                        return
                    offset += self._tam
            except BaseException as e:      # noqa: BLE001 - se re-lanza como ErrorDePipeline
                registrar_error(e)
            finally:
                for _ in range(self._n):    # un centinela por consumidor, SIEMPRE
                    while True:
                        try:
                            cola.put(_FIN, timeout=0.2)
                            break
                        except queue.Full:
                            if cancelar.is_set():
                                try:        # hay que hacer lugar: descartar trabajo pendiente
                                    cola.get_nowait()
                                except queue.Empty:
                                    pass

        def consumidor() -> None:
            nombre = threading.current_thread().name
            while True:
                item = cola.get()
                if item is _FIN:
                    return
                if cancelar.is_set():
                    continue                # drenar sin procesar
                try:
                    parcial = self._estrategia.procesar(item)           # trabajo pesado FUERA del lock
                    with lock:                                          # seccion critica minima
                        estado["acumulado"] = self._estrategia.combinar(estado["acumulado"], parcial)
                        estado["subconjuntos"] += 1
                        por_hilo[nombre] = por_hilo.get(nombre, 0) + len(item)
                except BaseException as e:   # noqa: BLE001
                    registrar_error(e)

        hilo_prod = threading.Thread(target=productor, name="productor", daemon=True)
        hilos = [threading.Thread(target=consumidor, name=f"consumidor-{i+1}", daemon=True) for i in range(self._n)]
        hilo_prod.start()
        for h in hilos:
            h.start()
        hilo_prod.join()
        for h in hilos:
            h.join()

        if errores:
            if isinstance(errores[0], DatosNoDisponible):
                raise errores[0]            # se propaga tal cual: la capa HTTP lo traduce a 502
            raise ErrorDePipeline(f"{type(errores[0]).__name__}: {errores[0]}") from errores[0]

        meta = estado["meta"]
        return ResultadoPipeline(
            analisis=self._estrategia.finalizar(estado["acumulado"]),
            periodo_efectivo=meta.get("periodo_efectivo", periodo),
            advertencia=meta.get("advertencia"),
            metricas={
                "consumidores": self._n,
                "tam_subconjunto": self._tam,
                "subconjuntos_procesados": estado["subconjuntos"],
                "filas_por_hilo": dict(sorted(por_hilo.items())),
                "tiempo_ms": round((time.perf_counter() - t0) * 1000, 2),
            },
        )
