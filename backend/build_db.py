"""
Construye la base de datos SQLite (con índice de búsqueda FTS5) a partir
del CSV de inventario exportado del Google Sheet.

Uso:
    python3 build_db.py /ruta/al/inventario.csv /ruta/salida/inventario.db
"""
import csv
import sqlite3
import sys
from pathlib import Path

SUCURSALES = ["CENTRO", "ZACATENCO", "WAREHOUSE", "COPILCO", "GDL"]


def to_float(value):
    if value is None:
        return None
    value = value.strip().replace(",", "")
    if value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def to_int(value):
    f = to_float(value)
    return int(f) if f is not None else 0


def build(csv_path: str, db_path: str):
    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE productos (
            sku TEXT PRIMARY KEY,
            codigo_almacen TEXT,
            descripcion TEXT,
            categoria TEXT,
            estatus TEXT,
            precio_pw REAL,
            escala1_cant INTEGER,
            escala1_precio REAL,
            escala2_cant INTEGER,
            escala2_precio REAL,
            escala3_cant INTEGER,
            escala3_precio REAL,
            oferta INTEGER DEFAULT 0,
            link_info TEXT
        );

        CREATE TABLE stock (
            sku TEXT,
            sucursal TEXT,
            cantidad INTEGER,
            PRIMARY KEY (sku, sucursal)
        );

        CREATE VIRTUAL TABLE productos_fts USING fts5(
            sku,
            descripcion,
            categoria,
            content='productos',
            content_rowid='rowid'
        );
        """
    )

    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        n_productos = 0
        n_stock = 0
        for row in reader:
            sku = (row.get("SKU") or "").strip()
            if not sku:
                continue
            descripcion = (row.get("DESCRIPCIÓN") or "").strip()
            if not descripcion:
                continue

            estatus = (row.get("Estatus") or "").strip()
            categoria = (row.get("CATEGORIA") or "").strip()

            cur.execute(
                """INSERT OR REPLACE INTO productos
                   (sku, codigo_almacen, descripcion, categoria, estatus,
                    precio_pw,
                    escala1_cant, escala1_precio,
                    escala2_cant, escala2_precio,
                    escala3_cant, escala3_precio,
                    oferta, link_info)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    sku,
                    (row.get("Código Álmacen") or "").strip(),
                    descripcion,
                    categoria,
                    estatus,
                    to_float(row.get("PRECIO PW")),
                    to_int(row.get("ESCALA 1")), to_float(row.get("PRECIO UNI 1")),
                    to_int(row.get("ESCALA 2")), to_float(row.get("PRECIO UNI 2")),
                    to_int(row.get("ESCALA 3")), to_float(row.get("PRECIO UNI 3")),
                    1 if (row.get("Ofertas") or "").strip() else 0,
                    (row.get("Link UNIT") or "").strip(),
                ),
            )
            n_productos += 1

            for suc in SUCURSALES:
                cantidad = to_int(row.get(suc))
                cur.execute(
                    "INSERT OR REPLACE INTO stock (sku, sucursal, cantidad) VALUES (?,?,?)",
                    (sku, suc, cantidad),
                )
                n_stock += 1

    conn.commit()

    # Poblar el índice FTS a partir de la tabla productos
    cur.execute(
        "INSERT INTO productos_fts (rowid, sku, descripcion, categoria) "
        "SELECT rowid, sku, descripcion, categoria FROM productos"
    )
    conn.commit()
    conn.close()

    print(f"Productos cargados: {n_productos}")
    print(f"Filas de stock: {n_stock}")
    print(f"Base de datos creada en: {db_path}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Uso: python3 build_db.py <inventario.csv> <salida.db>")
        sys.exit(1)
    build(sys.argv[1], sys.argv[2])
