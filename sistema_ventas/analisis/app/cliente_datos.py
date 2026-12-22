from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any

import httpx


class DatosNoDisponible(Exception):
    pass


class FuenteDatos(ABC):
    """Interfaz: el pipeline depende de esto, no de HTTP (en pruebas se reemplaza por un doble)."""

    @abstractmethod
    def detalle(self, periodo: str, limit: int, offset: int) -> dict[str, Any]: ...


class ClienteDatosHttp(FuenteDatos):
    def __init__(self, base_url: str, api_key: str, timeout: float = 5.0, reintentos: int = 3):
        # httpx.Client es seguro entre hilos; una sola instancia reutiliza conexiones (keep-alive)
        self._cli = httpx.Client(base_url=base_url, headers={"X-API-Key": api_key}, timeout=timeout)
        self._reintentos = reintentos

    def detalle(self, periodo: str, limit: int, offset: int) -> dict[str, Any]:
        ultimo: Exception | None = None
        for intento in range(self._reintentos):
            try:
                r = self._cli.get("/ventas/detalle", params={"periodo": periodo, "limit": limit, "offset": offset})
                if r.status_code in (401, 403, 422):      # errores del cliente: reintentar no sirve
                    raise DatosNoDisponible(f"Datos rechazo la solicitud ({r.status_code}): {r.text[:200]}")
                r.raise_for_status()
                return r.json()
            except DatosNoDisponible:
                raise
            except (httpx.TransportError, httpx.HTTPStatusError) as e:
                ultimo = e
                time.sleep(0.2 * (2 ** intento))
        raise DatosNoDisponible(f"Microservicio de Datos no responde tras {self._reintentos} intentos: {ultimo}")

    def cerrar(self) -> None:
        self._cli.close()
