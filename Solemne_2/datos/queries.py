# -*- coding: utf-8 -*-
from typing import Literal

def build_query(periodo: Literal["semana", "mes"], tipo: Literal["total", "por_producto"]) -> str:
    """
    Consulta optimizada sobre el esquema obligatorio.
    Nota: Ventas no tiene columna fecha, por lo que 'periodo' no filtra registros.
    """
    if tipo == "total":
        return """
            SELECT COUNT(*)::int AS total_general
            FROM Ventas
        """
    return """
        SELECT p.id_producto,
               p.nombre_producto,
               COUNT(v.rut_cliente)::int AS total_ventas
        FROM Ventas v
        INNER JOIN Productos p ON v.id_producto = p.id_producto
        GROUP BY p.id_producto, p.nombre_producto
        ORDER BY total_ventas DESC
    """