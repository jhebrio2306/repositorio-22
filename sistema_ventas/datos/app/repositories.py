"""Acceso a datos del microservicio de Datos.

Conceptos de POO / patrones usados aqui:
  * Abstraccion + polimorfismo: ``EstrategiaPeriodo`` y ``ReporteRepository`` son interfaces (ABC).
  * Strategy (comportamiento): como filtrar por periodo depende de si ``ventas`` tiene fecha o no.
  * Repository (estructural): el resto del servicio no conoce SQL.
  * Factory (creacional): ``crear_repositorio`` decide la implementacion concreta.
  * Encapsulamiento: el SQL y el pool son privados del repositorio.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


class Periodo(str, Enum):
    SEMANA = "semana"
    MES = "mes"


DIAS = {Periodo.SEMANA: 7, Periodo.MES: 30}


@dataclass(frozen=True)
class FiltroPeriodo:
    """Resultado de aplicar una estrategia: fragmento SQL (siempre de confianza) + parametros."""
    sql: str
    params: tuple
    periodo_efectivo: str
    advertencia: str | None = None


class EstrategiaPeriodo(ABC):
    @abstractmethod
    def resolver(self, periodo: Periodo) -> FiltroPeriodo: ...


class PeriodoConFecha(EstrategiaPeriodo):
    """Usada cuando la tabla ventas tiene ``fecha_venta`` (ver sql/opcional_fecha_venta.sql)."""

    def resolver(self, periodo: Periodo) -> FiltroPeriodo:
        return FiltroPeriodo(
            sql="WHERE v.fecha_venta >= CURRENT_DATE - %s::int",
            params=(DIAS[periodo],),
            periodo_efectivo=periodo.value,
        )


class PeriodoSinFecha(EstrategiaPeriodo):
    """Esquema original del enunciado: Ventas no tiene fecha.

    La base contiene por definicion las ventas del ultimo mes, asi que 'mes' es exacto.
    'semana' NO se puede calcular: en vez de inventar un resultado, se devuelve el mes
    y se declara explicitamente (principio de cultivo de la verdad).
    """

    def resolver(self, periodo: Periodo) -> FiltroPeriodo:
        advertencia = None
        if periodo is Periodo.SEMANA:
            advertencia = (
                "La tabla ventas no tiene fecha: no es posible aislar la ultima semana. "
                "Se entregan las ventas del mes completo (periodo_efectivo='mes')."
            )
        return FiltroPeriodo("", (), Periodo.MES.value, advertencia)


# Consultas: una sola pasada, JOIN por PK y agregacion en la base (no en Python).
_SQL_TOTAL = """
    SELECT COUNT(*)                          AS ventas_totales,
           COALESCE(SUM(p.valor_producto),0) AS monto_total,
           COUNT(DISTINCT v.rut_cliente)     AS clientes_distintos
    FROM ventas v
    JOIN productos p ON p.id_producto = v.id_producto
    {where}
"""
_SQL_PRODUCTO = """
    SELECT p.id_producto,
           p.nombre_producto,
           COUNT(*)              AS unidades_vendidas,
           SUM(p.valor_producto) AS monto_total
    FROM ventas v
    JOIN productos p ON p.id_producto = v.id_producto
    {where}
    GROUP BY p.id_producto, p.nombre_producto
    ORDER BY monto_total DESC, p.id_producto
"""
_SQL_DETALLE = """
    SELECT v.id_producto, p.nombre_producto, p.valor_producto, v.rut_cliente
    FROM ventas v
    JOIN productos p ON p.id_producto = v.id_producto
    {where}
    ORDER BY v.id_producto, v.rut_cliente        -- orden estable = paginacion correcta (usa la PK)
    LIMIT %s OFFSET %s
"""

COLUMNAS = {
    "total": ["ventas_totales", "monto_total", "clientes_distintos"],
    "producto": ["id_producto", "nombre_producto", "unidades_vendidas", "monto_total"],
    "detalle": ["id_producto", "nombre_producto", "valor_producto", "rut_cliente"],
}


class ReporteRepository(ABC):
    @abstractmethod
    def total(self, periodo: Periodo) -> tuple[dict[str, Any], FiltroPeriodo]: ...

    @abstractmethod
    def por_producto(self, periodo: Periodo) -> tuple[list[dict[str, Any]], FiltroPeriodo]: ...

    @abstractmethod
    def detalle(self, periodo: Periodo, limit: int, offset: int) -> tuple[list[dict[str, Any]], int, FiltroPeriodo]: ...

    @abstractmethod
    def explicar(self, consulta: str, periodo: Periodo) -> dict[str, Any]: ...

    @abstractmethod
    def verificar(self) -> bool: ...


class PostgresReporteRepository(ReporteRepository):
    def __init__(self, pool: ConnectionPool):
        self._pool = pool
        self._estrategia: EstrategiaPeriodo = self._detectar_estrategia()

    # -- esquema ----------------------------------------------------------------
    def _detectar_estrategia(self) -> EstrategiaPeriodo:
        with self._pool.connection() as con:
            fila = con.execute(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name='ventas' AND column_name='fecha_venta'"
            ).fetchone()
        return PeriodoConFecha() if fila else PeriodoSinFecha()

    # -- helpers ----------------------------------------------------------------
    def _filtro(self, periodo: Periodo) -> FiltroPeriodo:
        return self._estrategia.resolver(periodo)

    def _consultar(self, sql: str, params: tuple) -> list[dict[str, Any]]:
        with self._pool.connection() as con:
            with con.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, params)
                return cur.fetchall()

    # -- API del repositorio ----------------------------------------------------
    def total(self, periodo):
        f = self._filtro(periodo)
        fila = self._consultar(_SQL_TOTAL.format(where=f.sql), f.params)[0]
        return fila, f

    def por_producto(self, periodo):
        f = self._filtro(periodo)
        return self._consultar(_SQL_PRODUCTO.format(where=f.sql), f.params), f

    def detalle(self, periodo, limit, offset):
        f = self._filtro(periodo)
        filas = self._consultar(_SQL_DETALLE.format(where=f.sql), f.params + (limit, offset))
        total = self._consultar(_SQL_TOTAL.format(where=f.sql), f.params)[0]["ventas_totales"]
        return filas, total, f

    def explicar(self, consulta: str, periodo: Periodo) -> dict[str, Any]:
        """EXPLAIN ANALYZE de las consultas de reporte (analisis de rendimiento)."""
        plantillas = {"total": _SQL_TOTAL, "producto": _SQL_PRODUCTO}
        f = self._filtro(periodo)
        sql = "EXPLAIN (ANALYZE, BUFFERS) " + plantillas[consulta].format(where=f.sql)
        lineas = [r["QUERY PLAN"] for r in self._consultar(sql, f.params)]
        tiempo = next((l for l in lineas if l.startswith("Execution Time")), "")
        return {"consulta": consulta, "plan": lineas, "resumen": tiempo}

    def verificar(self) -> bool:
        try:
            self._consultar("SELECT 1 AS ok", ())
            return True
        except Exception:
            return False


def crear_repositorio(pool: ConnectionPool) -> ReporteRepository:
    """Factory: punto unico donde se decide la implementacion (hoy solo PostgreSQL)."""
    return PostgresReporteRepository(pool)
