# Sistema distribuido de procesamiento de datos de ventas

Tres microservicios en **Python 3 + FastAPI** que se comunican por APIs RESTful, sobre **PostgreSQL**.

```
 cliente ──► Visualización (8003) ──HTTP──► Análisis (8002) ──HTTP──► Datos (8001) ──► PostgreSQL
              gráfico en JSON               hilos productor-consumidor    reportes SQL
```

| Servicio | Puerto | Responsabilidad |
|---|---|---|
| `datos/` | 8001 | Base de datos, reportes de ventas (`GET /reportes`), detalle paginado, plan de ejecución |
| `analisis/` | 8002 | Recupera datos de Datos, los divide en subconjuntos y los analiza en paralelo |
| `visualizacion/` | 8003 | Devuelve la especificación de un gráfico en JSON (no dibuja nada) |

El análisis completo, las decisiones de diseño y las mediciones están en [`docs/INFORME_TECNICO.md`](docs/INFORME_TECNICO.md).

## Ejecutar con Docker (recomendado)

```bash
docker compose up --build
```

Las claves por defecto son de ejemplo. Para cambiarlas: `DATOS_API_KEY=... ANALISIS_API_KEY=... VISUALIZACION_API_KEY=... docker compose up`.

## Ejecutar sin Docker

Requiere Python 3.11+ y un PostgreSQL con una base `ventas`.

```bash
pip install -r datos/requirements.txt -r analisis/requirements.txt -r visualizacion/requirements.txt
export DATABASE_URL=postgresql://postgres:postgres@localhost:5432/ventas
export DATOS_API_KEY=k-datos ANALISIS_API_KEY=k-analisis VISUALIZACION_API_KEY=k-viz
(cd datos && python -m app.init_db)        # crea tablas y carga 12 productos, 12 clientes, 16 ventas
./scripts/run_local.sh                     # levanta los 3 servicios
```

## Probar

Todas las rutas (salvo `/salud`) exigen la cabecera `X-API-Key` del servicio que se invoca.

```bash
# Microservicio 1: reportes (periodo = semana|mes, agrupacion = total|producto)
curl -H "X-API-Key: k-datos" "localhost:8001/reportes?periodo=mes&agrupacion=producto"
curl -H "X-API-Key: k-datos" "localhost:8001/reportes?periodo=mes&agrupacion=producto&campos=nombre_producto,monto_total"
curl -H "X-API-Key: k-datos" "localhost:8001/diagnostico/plan?consulta=producto"

# Microservicio 2: análisis paralelo
curl -H "X-API-Key: k-analisis" "localhost:8002/analisis/tendencias?consumidores=4&tam_subconjunto=5"
curl -H "X-API-Key: k-analisis" "localhost:8002/analisis/benchmark?filas=200000&workers=4"

# Microservicio 3: gráfico (barras|torta)
curl -H "X-API-Key: k-viz" "localhost:8003/reportes/grafico?periodo=mes&tipo=barras&top=5"
```

La documentación interactiva de cada API (Swagger) está en `http://localhost:800X/docs`.

## Pruebas

```bash
cd datos && python -m pytest          # 16 pruebas; usan PostgreSQL real (TEST_DATABASE_URL)
cd analisis && python -m pytest       # 19 pruebas: concurrencia, fallos, benchmark
cd visualizacion && python -m pytest  # 10 pruebas
```

## Decisión importante sobre la tabla `Ventas`

El enunciado define `Ventas(id_producto, rut_cliente)` **sin fecha**, pero pide reportes de la última semana y del último mes. Se respetó el esquema tal cual:

* `periodo=mes` es exacto, porque la base contiene por definición las ventas del último mes.
* `periodo=semana` **no se puede calcular**. En lugar de inventar un resultado, la API devuelve el mes completo, marca `periodo_efectivo: "mes"` y explica el motivo en `advertencia`.
* Si el profesor autoriza agregar la columna, ejecutar `python -m app.init_db --fecha`: el servicio la detecta al arrancar y filtra de verdad por semana y mes.

Consulte esto con su profesor antes de entregar.

## Estructura

```
datos/           app/ (main, repositories, config, init_db)  sql/ (schema, seed, opcional_fecha_venta)  tests/
analisis/        app/ (main, pipeline, estrategias, cliente_datos, benchmark)  tests/
visualizacion/   app/ (main, grafico)  tests/
docs/INFORME_TECNICO.md
docker-compose.yml   scripts/run_local.sh
```
