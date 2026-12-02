"""
Lógica compartida para construir la base de datos SQLite (con índice FTS5)
a partir de una lista de filas con el mismo formato de columnas que el
inventario (vengan de un CSV o directo de Google Sheets).

No se ejecuta directamente — lo usan build_db.py (CSV local) y
sync_sheets.py (Google Sheets).
"""
import sqlite3
from pathlib import Path

SUCURSALES = ["CENTRO", "ZACATENCO", "WAREHOUSE", "COPILCO", "GDL"]

# La pestaña "Ubicaciones Sucursales" usa "GUADALAJARA" como nombre de
# columna, pero el resto del sistema usa "GDL" — se traduce aquí.
COLUMNA_UBICACION_A_SUCURSAL = {
    "CENTRO": "CENTRO",
    "COPILCO": "COPILCO",
    "ZACATENCO": "ZACATENCO",
    "GUADALAJARA": "GDL",
}

SCHEMA = """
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

CREATE TABLE ubicaciones (
    sku TEXT,
    sucursal TEXT,
    ubicacion TEXT,
    PRIMARY KEY (sku, sucursal)
);
"""


def to_str(value):
    """Convierte a texto de forma segura. Google Sheets devuelve números
    como int/float (no como texto, a diferencia de un CSV), así que no
    podemos asumir que todo trae .strip() de fábrica."""
    if value is None:
        return ""
    return str(value).strip()


def to_float(value):
    if value is None:
        return None
    value = str(value).strip().replace(",", "")
    if value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def to_int(value):
    f = to_float(value)
    return int(f) if f is not None else 0


def build_from_rows(rows, db_path: str, ubicaciones_rows=None):
    """
    rows: iterable de dicts con las mismas llaves que las columnas del
    inventario (SKU, DESCRIPCIÓN, CATEGORIA, PRECIO PW, ESCALA 1, ...,
    CENTRO, ZACATENCO, WAREHOUSE, COPILCO, GDL, Link UNIT, etc).

    ubicaciones_rows: opcional, iterable de dicts de la pestaña
    "Ubicaciones Sucursales" (SKU, CENTRO, COPILCO, ZACATENCO,
    GUADALAJARA). Si se omite, la tabla de ubicaciones queda vacía.

    Reconstruye la base de datos completa desde cero (reemplaza el
    archivo si ya existía).
    """
    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.executescript(SCHEMA)

    n_productos = 0
    n_stock = 0

    for row in rows:
        sku = to_str(row.get("SKU"))
        if not sku:
            continue
        descripcion = to_str(row.get("DESCRIPCIÓN"))
        if not descripcion:
            continue

        estatus = to_str(row.get("Estatus"))
        categoria = to_str(row.get("CATEGORIA"))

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
                to_str(row.get("Código Álmacen")),
                descripcion,
                categoria,
                estatus,
                to_float(row.get("PRECIO PW")),
                to_int(row.get("ESCALA 1")), to_float(row.get("PRECIO UNI 1")),
                to_int(row.get("ESCALA 2")), to_float(row.get("PRECIO UNI 2")),
                to_int(row.get("ESCALA 3")), to_float(row.get("PRECIO UNI 3")),
                1 if to_str(row.get("Ofertas")) else 0,
                to_str(row.get("Link UNIT")),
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

    n_ubicaciones = 0
    if ubicaciones_rows:
        for row in ubicaciones_rows:
            sku = to_str(row.get("SKU"))
            if not sku:
                continue
            for columna, sucursal in COLUMNA_UBICACION_A_SUCURSAL.items():
                valor = to_str(row.get(columna))
                if not valor:
                    continue
                cur.execute(
                    "INSERT OR REPLACE INTO ubicaciones (sku, sucursal, ubicacion) "
                    "VALUES (?,?,?)",
                    (sku, sucursal, valor),
                )
                n_ubicaciones += 1
        conn.commit()

    cur.execute(
        "INSERT INTO productos_fts (rowid, sku, descripcion, categoria) "
        "SELECT rowid, sku, descripcion, categoria FROM productos"
    )
    conn.commit()
    conn.close()

    return {
        "productos": n_productos,
        "filas_stock": n_stock,
        "filas_ubicaciones": n_ubicaciones,
        "db_path": str(db_path),
    }
