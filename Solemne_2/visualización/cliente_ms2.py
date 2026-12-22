# -*- coding: utf-8 -*-
import httpx
import os

MS2_URL = os.getenv("MS2_URL", "http://ms2_procesamiento:8002")

async def obtener_analisis(periodo: str, tipo: str) -> dict:
    async with httpx.AsyncClient(timeout=60.0) as client:
        r = await client.post(f"{MS2_URL}/analizar", json={"periodo": periodo, "tipo": tipo})
        r.raise_for_status()
        return r.json()