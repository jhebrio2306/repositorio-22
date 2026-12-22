"""Construccion de la especificacion de grafico (patrones Builder + Strategy).

El servicio NO dibuja: devuelve JSON estructurado (compatible con Chart.js / Vega / Plotly)
para que cualquier cliente lo grafique.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class GraficoBuilder:
    """Builder (creacional): arma paso a paso un objeto con muchas partes opcionales."""

    def __init__(self) -> None:
        self._g: dict[str, Any] = {"tipo": "barras", "titulo": "", "etiquetas": [], "series": [], "advertencias": []}

    def tipo(self, tipo: str) -> "GraficoBuilder":
        self._g["tipo"] = tipo
        return self

    def titulo(self, titulo: str) -> "GraficoBuilder":
        self._g["titulo"] = titulo
        return self

    def etiquetas(self, etiquetas: list[str]) -> "GraficoBuilder":
        self._g["etiquetas"] = etiquetas
        return self

    def serie(self, nombre: str, valores: list[float | int], unidad: str) -> "GraficoBuilder":
        if len(valores) != len(self._g["etiquetas"]):
            raise ValueError("cada serie debe tener un valor por etiqueta")
        self._g["series"].append({"nombre": nombre, "unidad": unidad, "valores": valores})
        return self

    def advertencia(self, texto: str | None) -> "GraficoBuilder":
        if texto:
            self._g["advertencias"].append(texto)
        return self

    def construir(self) -> dict[str, Any]:
        return self._g


class EstrategiaGrafico(ABC):
    @abstractmethod
    def aplicar(self, b: GraficoBuilder, productos: list[dict[str, Any]]) -> GraficoBuilder: ...


class GraficoBarras(EstrategiaGrafico):
    """Ingresos y unidades por producto (dos series)."""

    def aplicar(self, b, productos):
        return (b.tipo("barras")
                 .etiquetas([p["nombre_producto"] for p in productos])
                 .serie("Ingresos", [p["ingresos"] for p in productos], "CLP")
                 .serie("Unidades", [p["unidades"] for p in productos], "unidades"))


class GraficoTorta(EstrategiaGrafico):
    """Participacion porcentual de cada producto en los ingresos (una serie)."""

    def aplicar(self, b, productos):
        return (b.tipo("torta")
                 .etiquetas([p["nombre_producto"] for p in productos])
                 .serie("Participacion en ingresos", [p["participacion_ingresos_pct"] for p in productos], "%"))


ESTRATEGIAS: dict[str, EstrategiaGrafico] = {"barras": GraficoBarras(), "torta": GraficoTorta()}


def construir_grafico(analisis: dict[str, Any], tipo: str, top: int) -> dict[str, Any]:
    productos = sorted(analisis["productos"], key=lambda p: p["ranking"])[:top]
    b = GraficoBuilder().titulo(f"Ventas por producto - {analisis['periodo_efectivo']} (top {len(productos)})")
    ESTRATEGIAS[tipo].aplicar(b, productos)
    b.advertencia(analisis.get("advertencia"))
    if len(analisis["productos"]) > len(productos):
        b.advertencia(f"Se muestran {len(productos)} de {len(analisis['productos'])} productos.")
    grafico = b.construir()
    grafico["resumen"] = analisis["resumen"]
    return grafico
