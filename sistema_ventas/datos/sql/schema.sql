
CREATE TABLE IF NOT EXISTS productos (
    id_producto          INTEGER      PRIMARY KEY,
    nombre_producto      VARCHAR(80)  NOT NULL,
    descripcion_producto VARCHAR(200) NOT NULL,
    valor_producto       INTEGER      NOT NULL CHECK (valor_producto > 0)  -- en pesos chilenos
);

CREATE TABLE IF NOT EXISTS clientes (
    rut_cliente    VARCHAR(12) PRIMARY KEY,   -- uso formato 12345678-5
    nombre_cliente VARCHAR(80) NOT NULL,
    fecha_registro DATE        NOT NULL
);

CREATE TABLE IF NOT EXISTS ventas (
    id_producto INTEGER     NOT NULL REFERENCES productos (id_producto),
    rut_cliente VARCHAR(12) NOT NULL REFERENCES clientes (rut_cliente),
    PRIMARY KEY (id_producto, rut_cliente)
);

CREATE INDEX IF NOT EXISTS idx_ventas_rut_cliente ON ventas (rut_cliente);
