from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

Fila = dict[str, Any]
Parcial = dict[int, dict[str, Any]]


class EstrategiaAnalisis(ABC):
    @abstractmethod
    def vacio(self) -> Any: ...

    @abstractmethod
    def procesar(self, filas: list[Fila]) -> Any: ...

    @abstractmethod
    def combinar(self, a: Any, b: Any) -> Any: ...

    @abstractmethod
    def finalizar(self, acumulado: Any) -> dict[str, Any]: ...


class DemandaPorProducto(EstrategiaAnalisis):
    # Unidades, ingresos, clientes distintos y participacion por producto

    def vacio(self) -> Parcial:
        return {}

    def procesar(self, filas: list[Fila]) -> Parcial:
        parcial: Parcial = {}
        for f in filas:
            reg = parcial.setdefault(
                f["id_producto"],
                {"nombre": f["nombre_producto"], "unidades": 0, "ingresos": 0, "clientes": set()},
            )
            reg["unidades"] += 1
            reg["ingresos"] += f["valor_producto"]
            reg["clientes"].add(f["rut_cliente"])
        return parcial

    def combinar(self, a: Parcial, b: Parcial) -> Parcial:
        resultado = {k: {**v, "clientes": set(v["clientes"])} for k, v in a.items()}
        for k, v in b.items():
            if k in resultado:
                resultado[k]["unidades"] += v["unidades"]
                resultado[k]["ingresos"] += v["ingresos"]
                resultado[k]["clientes"] |= v["clientes"]
            else:
                resultado[k] = {**v, "clientes": set(v["clientes"])}
        return resultado

    def finalizar(self, acumulado: Parcial) -> dict[str, Any]:
        total_ingresos = sum(v["ingresos"] for v in acumulado.values())
        total_unidades = sum(v["unidades"] for v in acumulado.values())
        promedio = total_unidades / len(acumulado) if acumulado else 0
        productos = []
        for id_producto, v in acumulado.items():
            if v["unidades"] > promedio:
                demanda = "alta"
            elif v["unidades"] < promedio:
                demanda = "baja"
            else:
                demanda = "media"
            productos.append({
                "id_producto": id_producto,
                "nombre_producto": v["nombre"],
                "unidades": v["unidades"],
                "ingresos": v["ingresos"],
                "clientes_distintos": len(v["clientes"]),
                "participacion_ingresos_pct": round(100 * v["ingresos"] / total_ingresos, 2) if total_ingresos else 0.0,
                "demanda": demanda,
            })
        # desempate por id: salida determinista (importa para comparar ejecuciones paralelas)
        productos.sort(key=lambda p: (-p["ingresos"], p["id_producto"]))
        for pos, p in enumerate(productos, start=1):
            p["ranking"] = pos
        return {
            "resumen": {
                "ventas_totales": total_unidades,
                "ingresos_totales": total_ingresos,
                "productos_distintos": len(productos),
                "unidades_promedio_por_producto": round(promedio, 2),
            },
            "productos": productos,
        }


def procesar_en_proceso(estrategia: EstrategiaAnalisis, filas: list[Fila]) -> Any:
    return estrategia.procesar(filas)
