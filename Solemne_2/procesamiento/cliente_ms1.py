# -*- coding: utf-8 -*-
import httpx
import os

MS1_URL = os.getenv("MS1_URL", "http://ms1_datos:8001")

async def obtener_reportes(periodo: str, tipo: str) -> dict:
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(f"{MS1_URL}/reportes", params={"periodo": periodo, "tipo": tipo})
        r.raise_for_status()
        return r.json()