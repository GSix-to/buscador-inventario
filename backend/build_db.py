"""
Construye la base de datos SQLite a partir de un CSV local (exportado a
mano del Google Sheet). Útil para pruebas o como respaldo manual.

Para la sincronización automática desde Google Sheets, usa sync_sheets.py
en su lugar.

Uso:
    python build_db.py <inventario.csv> <salida.db>
"""
import csv
import sys

from inventario_db import build_from_rows


def build(csv_path: str, db_path: str):
    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        resultado = build_from_rows(reader, db_path)

    print(f"Productos cargados: {resultado['productos']}")
    print(f"Filas de stock: {resultado['filas_stock']}")
    print(f"Base de datos creada en: {resultado['db_path']}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Uso: python build_db.py <inventario.csv> <salida.db>")
        sys.exit(1)
    build(sys.argv[1], sys.argv[2])
