INSERT INTO productos (id_producto, nombre_producto, descripcion_producto, valor_producto) VALUES
 (1,  'Notebook 14"',        'Notebook liviano 8 GB RAM, 256 GB SSD',      389990),
 (2,  'Mouse inalambrico',   'Mouse optico 2.4 GHz, 1600 DPI',               9990),
 (3,  'Teclado mecanico',    'Teclado mecanico retroiluminado, switch azul', 39990),
 (4,  'Monitor 24"',         'Monitor Full HD IPS 75 Hz',                   109990),
 (5,  'Audifonos bluetooth', 'Audifonos con cancelacion de ruido',           49990),
 (6,  'Webcam HD',           'Camara 1080p con microfono integrado',         24990),
 (7,  'Disco SSD 1 TB',      'Unidad de estado solido SATA 1 TB',            64990),
 (8,  'Impresora laser',     'Impresora laser monocromo con WiFi',          129990),
 (9,  'Router WiFi 6',       'Router doble banda AX1800',                    59990),
 (10, 'Parlante portatil',   'Parlante resistente al agua, 12 h de bateria', 34990),
 (11, 'Silla ergonomica',    'Silla de oficina con soporte lumbar',         149990),
 (12, 'Hub USB-C',           'Adaptador USB-C 7 en 1 con HDMI',              27990)
ON CONFLICT DO NOTHING;

INSERT INTO clientes (rut_cliente, nombre_cliente, fecha_registro) VALUES
 ('11111111-1', 'Camila Rojas',      '2025-03-14'),
 ('12222222-2', 'Matias Fuentes',    '2025-06-02'),
 ('13333333-3', 'Valentina Soto',    '2025-07-21'),
 ('14444444-4', 'Joaquin Munoz',     '2025-09-09'),
 ('15555555-5', 'Francisca Araya',   '2025-10-30'),
 ('16666666-6', 'Benjamin Tapia',    '2025-12-05'),
 ('17777777-7', 'Antonia Vargas',    '2026-01-18'),
 ('18888888-8', 'Sebastian Pino',    '2026-02-27'),
 ('19999999-9', 'Javiera Contreras', '2026-04-11'),
 ('20000000-0', 'Diego Navarro',     '2026-06-23'),
 ('21111111-1', 'Constanza Molina',  '2026-09-08'),
 ('22222222-2', 'Nicolas Herrera',   '2026-11-02')
ON CONFLICT DO NOTHING;

-- 16 ventas del ultimo mes
INSERT INTO ventas (id_producto, rut_cliente) VALUES
 (1,  '11111111-1'), (2,  '11111111-1'), (2,  '12222222-2'), (3,  '12222222-2'),
 (4,  '13333333-3'), (5,  '13333333-3'), (2,  '14444444-4'), (7,  '14444444-4'),
 (1,  '15555555-5'), (6,  '16666666-6'), (9,  '17777777-7'), (2,  '18888888-8'),
 (10, '19999999-9'), (11, '20000000-0'), (12, '21111111-1'), (5,  '22222222-2')
ON CONFLICT DO NOTHING;
