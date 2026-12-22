"""Configuracion del microservicio de Datos (12-factor: todo viene del entorno)."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    api_key: str
    pool_max: int = 8

    @staticmethod
    def desde_entorno() -> "Settings":
        api_key = os.environ.get("DATOS_API_KEY", "")
        if not api_key:
            # Fallar rapido: nunca arrancar sin credencial (seguridad por defecto)
            raise RuntimeError("Falta la variable de entorno DATOS_API_KEY")
        return Settings(
            database_url=os.environ.get(
                "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/ventas"
            ),
            api_key=api_key,
            pool_max=int(os.environ.get("DB_POOL_MAX", "8")),
        )
