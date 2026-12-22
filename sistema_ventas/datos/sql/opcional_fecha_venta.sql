-- OPCIONAL. No se aplica por defecto: el enunciado define Ventas solo con (id_producto, rut_cliente).
-- Sin una fecha no se puede distinguir "ultima semana" de "ultimo mes". Si el profesor autoriza agregarla,
-- ejecutar este script: el microservicio la detecta al arrancar y filtra de verdad por periodo.

ALTER TABLE ventas ADD COLUMN IF NOT EXISTS fecha_venta DATE NOT NULL DEFAULT CURRENT_DATE;
CREATE INDEX IF NOT EXISTS idx_ventas_fecha ON ventas (fecha_venta);

-- Reparto de ejemplo: algunas ventas de hace 2 a 3 semanas
UPDATE ventas SET fecha_venta = CURRENT_DATE - 12 WHERE id_producto IN (3, 7, 9, 12);
UPDATE ventas SET fecha_venta = CURRENT_DATE - 20 WHERE id_producto IN (1, 8, 11);
UPDATE ventas SET fecha_venta = CURRENT_DATE - 2  WHERE id_producto IN (2, 5);
