
import os
import sys
from pathlib import Path

import psycopg

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"


def main() -> None:
    url = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/ventas")
    archivos = ["schema.sql", "seed.sql"]
    if "--fecha" in sys.argv:
        archivos.append("opcional_fecha_venta.sql")
    with psycopg.connect(url, autocommit=True) as con:
        for nombre in archivos:
            con.execute((SQL_DIR / nombre).read_text(encoding="utf-8"))
            print(f"aplicado: {nombre}")
        for tabla in ("productos", "clientes", "ventas"):
            n = con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
            print(f"{tabla}: {n} filas")


if __name__ == "__main__":
    main()
