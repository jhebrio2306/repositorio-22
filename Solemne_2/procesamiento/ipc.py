# -*- coding: utf-8 -*-
from multiprocessing import Queue
from typing import Any

class CanalIPC:  # Canal de comunicación en cola de mensajes.
    
    
    def __init__(self):
        self.queue: Queue = Queue()
        self.mensajes_enviados = 0
    
    def enviar(self, mensaje: dict[str, Any]) -> None:
        self.queue.put(mensaje)
        self.mensajes_enviados += 1
    
    #Recibe un mensaje con timeout para evitar bloqueos.
    def recibir(self, timeout: float = 30.0) -> dict[str, Any]:
        return self.queue.get(timeout=timeout)
    
    #Recolecta exactamente n mensajes
    def recolectar(self, n: int) -> list[dict[str, Any]]:
        resultados = []
        for _ in range(n):
            resultados.append(self.recibir())
        return resultados