# Informe técnico: Sistema distribuido de procesamiento de datos para análisis concurrente

Programación Avanzada · Integrantes: ____________________ · Fecha: ____ / ____ / 2026

## 1. Problema y alcance

Se pide una aplicación que procese datos de ventas de un mes almacenados en una base relacional, separada en microservicios que se comunican por APIs RESTful, con procesamiento paralelo y coordinación entre hilos. Se construyeron **tres microservicios** (la rúbrica los nombra: Datos, Procesamiento Paralelo y Análisis, Visualización y Reportes), aunque el enunciado habla de dos en un punto y describe tres en otro.

**Supuestos y limitaciones declaradas**

1. La tabla `Ventas` del enunciado no tiene fecha. Se mantuvo el esquema exacto. Por eso el reporte "última semana" **no puede calcularse**: la API devuelve el mes y lo declara en el campo `advertencia`. Existe un script opcional (`opcional_fecha_venta.sql`) que agrega la columna; con ella el filtro por semana funciona (probado: 9 ventas en la semana frente a 16 en el mes).
2. Por la misma razón no existe una serie temporal. El "análisis de tendencias" se entiende como **perfil de demanda**: ranking, participación en ingresos y clasificación de demanda por producto.
3. Con la clave primaria `(id_producto, rut_cliente)` un cliente solo puede comprar una vez cada producto. No hay cantidades.
4. Los datos de ejemplo (RUT y nombres) son ficticios.

## 2. Arquitectura

```mermaid
flowchart LR
  C[Cliente] -->|GET /reportes/grafico| V[Visualización :8003]
  V -->|GET /analisis/tendencias| A[Análisis :8002]
  A -->|GET /ventas/detalle paginado| D[Datos :8001]
  D --> P[(PostgreSQL)]
```

Cada servicio tiene su propio código, dependencias, `Dockerfile` y pruebas, y solo conoce a los demás por URL. **Solo Datos toca la base de datos.** Si cae Análisis, Datos sigue sirviendo reportes; si cae Datos, Análisis responde 502 con un mensaje claro y Visualización también.

Comunicación entre servicios: HTTP/JSON síncrono, con timeouts y reintentos con espera exponencial ante errores de red (no se reintentan los errores 401/422, porque reintentar no los arregla).

## 3. Microservicio 1: Datos

**Modelo.** `productos`, `clientes` y `ventas` exactamente como el enunciado, con 12, 12 y 16 filas de ejemplo (mínimo pedido: 10). `valor_producto` es entero (pesos chilenos) para evitar errores de redondeo con decimales.

**Endpoints**

| Ruta | Descripción |
|---|---|
| `GET /reportes?periodo=semana\|mes&agrupacion=total\|producto&campos=...` | Reporte de ventas totales o por producto |
| `GET /ventas/detalle?periodo&limit&offset` | Filas paginadas, las consume Análisis |
| `GET /diagnostico/plan?consulta=total\|producto` | `EXPLAIN ANALYZE` de las consultas |
| `GET /salud` | Estado del servicio y la base |

**Consultas optimizadas.** Una sola pasada con `JOIN` por clave primaria y agregación en la base (`COUNT`, `SUM`, `GROUP BY`), nunca en Python. `campos` permite pedir solo las columnas necesarias (selección de atributos); se valida contra una lista blanca. La paginación usa `ORDER BY` por la PK para que las páginas sean estables y no repitan ni pierdan filas.

### 3.1 Análisis de rendimiento (medido)

Se generó una base de prueba con **599.116 ventas**, 2.000 productos y ~100.000 clientes en PostgreSQL 16, y se midió con `EXPLAIN ANALYZE`:

| Medición | Resultado |
|---|---|
| Reporte por producto (JOIN + GROUP BY, 599 mil filas) | **~82 ms** (3 corridas: 83, 82, 81) |
| Reporte total con `COUNT(DISTINCT rut_cliente)` | **~395 ms** (la consulta más cara; el `DISTINCT` obliga a ordenar/deduplicar) |
| Compras de un cliente **sin** índice en `rut_cliente` | 16,9 ms (recorrido secuencial paralelo de toda la tabla) |
| Compras de un cliente **con** `idx_ventas_rut_cliente` | **0,11 ms** (≈150 veces más rápido, búsqueda por índice) |
| Agregar por producto **en Python** (traer 599 mil filas) | 236 ms |
| Agregar por producto **en SQL** (devuelve 2.000 filas) | **45 ms** (≈5 veces más rápido, y se transfieren 300 veces menos filas) |

**Lectura honesta de los resultados.** La PK compuesta ya indexa `(id_producto, rut_cliente)`, así que los reportes por producto no necesitan índices adicionales. El índice en `rut_cliente` se justifica por consultas por cliente y por las claves foráneas, **pero ninguno de los endpoints actuales lo usa**; se dejó como decisión de diseño razonable, no como mejora de los reportes. La consulta de 395 ms sería la candidata a optimizar (por ejemplo con una vista materializada) si el volumen real fuera grande; esa mejora **se propone pero no se implementó ni midió**. Con los 16 registros de ejemplo todas las consultas toman menos de 1 ms.

## 4. Microservicio 2: Procesamiento paralelo y análisis

### 4.1 Pipeline productor-consumidor

```
 [productor] ──► cola acotada (queue.Queue) ──► [consumidor 1..N]
 pide páginas      de subconjuntos               procesar() fuera del lock
 a Datos           (backpressure)                combinar() dentro del lock
```

1. Un **hilo productor** pide páginas a Datos; cada página es un *subconjunto* de filas.
2. Los subconjuntos pasan por una **cola acotada**. Si los consumidores van más lentos, la cola se llena y el productor se bloquea (*backpressure*): la memoria no crece sin control.
3. **N hilos consumidores** analizan cada subconjunto de forma independiente (`procesar`) y fusionan su resultado parcial en un acumulador compartido (`combinar`).

### 4.2 Sincronización e IPC

| Mecanismo | Para qué |
|---|---|
| `queue.Queue` | IPC entre hilos. Es segura entre hilos y bloquea/despierta sin espera activa |
| `threading.Lock` | Protege el acumulador y las estadísticas. **Solo cubre la fusión**; el cálculo pesado se hace fuera para no serializar el trabajo |
| `threading.Event` | Cancelación cooperativa: si falla el productor o un consumidor, todos se detienen |
| Centinelas (`None`) | El productor avisa fin de trabajo a cada consumidor, incluso tras un error (evita *deadlock*) |
| `put(timeout)` | Ninguna espera es indefinida: se revisa el evento de cancelación |

**Corrección del paralelismo.** `combinar` es **asociativa y conmutativa**, así que el resultado no depende del orden en que terminen los hilos. Se verifica con pruebas: el resultado es idéntico al secuencial con 1, 2, 4, 8 y 16 consumidores y con subconjuntos de 1 a 5.000 filas, y no se pierde ni repite ninguna fila (60.000 filas × 5 repeticiones con 8 consumidores y cola de 2). También hay pruebas de que una caída de Datos a mitad del proceso, o un error en un consumidor, termina en menos de 5 s sin hilos colgados.

### 4.3 Benchmark: secuencial vs hilos vs procesos (datos sintéticos)

Medido en una máquina de **2 núcleos**, 4 workers, mismo resultado verificado en las tres variantes:

| Filas | Secuencial | Hilos | Procesos |
|---|---|---|---|
| 100.000 | 31 ms | 40 ms (0,77×) | 278 ms (0,11×) |
| 1.000.000 | 465 ms | 632 ms (0,74×) | 1.414 ms (0,33×) |
| 2.000.000 | 1.052 ms | 1.233 ms (0,85×) | 2.698 ms (0,39×) |

**Conclusión: aquí el paralelismo NO mejora el tiempo.** Es el resultado esperable y se explica:

* **Hilos:** CPython tiene el GIL, así que los hilos no ejecutan Python en paralelo; solo ayudan al esperar red. Añaden costo de coordinación sin ganancia.
* **Procesos:** sí hay paralelismo real, pero crear procesos y serializar (*pickle*) millones de filas cuesta más que el cálculo, que es muy liviano (una suma por fila).
* **Dónde sí vale la pena:** (a) cuando el trabajo por subconjunto es pesado en CPU, (b) cuando hay latencia de red por página, que es el caso del pipeline real, y (c) con más núcleos.

**La mejor optimización fue otra:** mover la agregación a SQL (sección 3.1: 5× más rápido que traer los datos y sumarlos en Python). Un diseño real combinaría ambas: agregar en la base y paralelizar solo el análisis posterior que sea costoso. No se midió el pipeline con latencia de red simulada; es una mejora pendiente.

## 5. Microservicio 3: Visualización y reportes

`GET /reportes/grafico?periodo&tipo=barras|torta&top` invoca a Análisis y devuelve JSON estructurado (etiquetas, series con unidad, advertencias y resumen), listo para Chart.js, Vega o Plotly. `POST /reportes/grafico` recibe resultados ya procesados (validados con Pydantic: no acepta ingresos negativos ni más de 500 productos). Las advertencias de Datos (por ejemplo, la de la semana) **se propagan hasta el gráfico**, de modo que el usuario final nunca ve datos del mes presentados como de la semana.

## 6. Patrones de diseño y POO

| Patrón | Dónde | Por qué |
|---|---|---|
| **Strategy** (comportamiento) | `EstrategiaPeriodo` (con/sin fecha), `EstrategiaAnalisis`, `EstrategiaGrafico` | Cambiar el algoritmo sin tocar a quien lo usa; agregar un análisis nuevo no modifica el pipeline |
| **Repository** (estructural) | `ReporteRepository` / `PostgresReporteRepository` | Solo el repositorio conoce SQL; facilita cambiar de motor |
| **Factory** (creacional) | `crear_repositorio` | Punto único donde se decide la implementación |
| **Builder** (creacional) | `GraficoBuilder` | Un gráfico tiene muchas partes opcionales; se arma paso a paso y se valida |
| **Adapter / Facade** (estructural) | `ClienteDatosHttp`, `FuenteAnalisis` | Aísla autenticación, timeouts y reintentos del resto del código |
| **Productor-consumidor** (concurrencia) | `PipelineProductorConsumidor` | Desacopla recuperar de procesar |
| **Inyección de dependencias** | `Depends(...)` de FastAPI | Las pruebas reemplazan Datos por un doble en memoria |

**POO.** *Abstracción y polimorfismo:* las clases abstractas (`ABC`) definen contratos y hay implementaciones intercambiables. *Herencia:* `EstrategiaRota` en las pruebas hereda de `DemandaPorProducto` para inyectar un fallo. *Encapsulamiento:* el pool de conexiones, el SQL y la estrategia vigente son atributos privados del repositorio.

## 7. Seguridad

* **Autenticación** por `X-API-Key` en cada servicio, con `hmac.compare_digest` (evita ataques de temporización). El servicio **no arranca** si falta la clave. Las claves vienen del entorno, no del código.
* **Inyección SQL:** todos los valores van como parámetros; los nombres de columnas (`campos`) se validan contra listas blancas. Hay pruebas con `1; DROP TABLE ventas` y similares: responden 422.
* **Validación de entradas:** enumeraciones para `periodo`, `agrupacion`, `tipo`; límites en `limit`, `top`, `consumidores`, `filas`.
* **Errores:** los fallos internos devuelven mensajes genéricos (500/502), sin trazas ni detalles.
* **Minimización de datos:** Análisis y Visualización nunca exponen el RUT de los clientes; solo conteos.
* **Pendiente para producción (no implementado):** TLS entre servicios, rotación de claves, límites de tasa (*rate limiting*) y una red privada para la base de datos.

## 8. Reflexión ética

* **Cultivo de la verdad.** La decisión más importante del proyecto: cuando el dato no existe (reporte semanal), el sistema **lo dice** en lugar de devolver el mes con la etiqueta "semana". El benchmark también informa que el paralelismo no ayudó, en vez de forzar un resultado favorable. Las cifras de rendimiento de este informe son mediciones reales; lo propuesto y no medido está marcado como tal.
* **Responsabilidad.** Los datos personales (RUT, nombre) se protegen con autenticación y no salen de Datos más allá de lo necesario. Los datos de ejemplo son ficticios.
* **Prudencia.** Se optimizó donde se midió (agregación en SQL), no donde se sospechaba. Se descartó añadir complejidad (caché, vistas materializadas) sin evidencia de que se necesite.

## 9. Uso de IA generativa

> **Complete esta sección con lo que realmente hizo su equipo.** La rúbrica evalúa honestidad en este punto.

Esta solución fue desarrollada con ayuda de un asistente de IA generativa (Claude), que se usó para: proponer la arquitectura y los patrones, escribir el código y las pruebas, diseñar el cierre del pipeline para evitar *deadlocks* y planificar las mediciones de rendimiento. Todo el código se ejecutó y se probó (45 pruebas automáticas) y las cifras de las secciones 3.1 y 4.3 salen de ejecuciones reales. El equipo debe poder explicar cada decisión de este informe.

## 10. Verificación realizada

| Qué | Resultado |
|---|---|
| Pruebas automáticas | 45 de 45 pasan (Datos 16, Análisis 19, Visualización 10) |
| Flujo completo con los 3 servicios en ejecución | Visualización → Análisis → Datos → PostgreSQL responde correctamente |
| Modo con fecha (`--fecha`) | Semana: 9 ventas; mes: 16 |
| **No verificado** | Los `Dockerfile` y `docker-compose.yml` no se pudieron construir en este entorno (sin Docker); la ejecución sin Docker sí está probada |

## 11. Cobertura de la rúbrica

| Ítem | Dónde se cumple |
|---|---|
| 1.1 POO | Sección 6; `repositories.py`, `estrategias.py`, `grafico.py` |
| 1.2 Manejo de datos y rendimiento | Secciones 3 y 3.1; `schema.sql`, `seed.sql` (≥10 filas por tabla) |
| 2.1 Patrones de diseño | Sección 6 |
| 2.2 APIs REST seguras | Secciones 3 y 7; sección 9 para IA generativa |
| 2.3 Microservicios autónomos | Sección 2; un `Dockerfile` y pruebas por servicio |
| 2.4 Selección de atributos y visualización | `campos` en Datos; JSON de gráfico en Visualización |
| 3.1 Hilos y paralelismo | Sección 4.1 y 4.3 |
| 3.2 Sincronización e IPC | Sección 4.2; `pipeline.py` |
| 3.3 Optimización y rendimiento | Secciones 3.1, 4.3 y pruebas de concurrencia |
| 4.1 Integración | Sección 10 |
| 4.2 Calidad, documentación y ética | `README.md`, este informe, secciones 7 y 8, repositorio Git |
