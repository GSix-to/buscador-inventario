"""
Sincroniza la base de datos local directo desde el Google Sheet, usando
una cuenta de servicio (sin exponer el Sheet públicamente).

Requiere:
  - pip install gspread google-auth
  - Un archivo JSON de cuenta de servicio (ver README) en la ruta que
    diga GOOGLE_SERVICE_ACCOUNT_FILE (config.py / variable de entorno).
  - El Sheet compartido como "Lector" con el client_email de esa cuenta.
  - GOOGLE_SHEET_ID configurado (variable de entorno o archivo .env).

Uso manual (sin esperar al refresco automático del servidor):
    python sync_sheets.py
"""
import sys
from pathlib import Path

import gspread
from google.oauth2.service_account import Credentials

from inventario_db import build_from_rows
import config

SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]


def fetch_rows():
    if not config.GOOGLE_SHEET_ID:
        raise RuntimeError(
            "Falta GOOGLE_SHEET_ID. Define la variable de entorno o ponla en "
            "backend/.env (ver README para cómo sacarla de la URL del Sheet)."
        )

    cred_path = Path(config.GOOGLE_SERVICE_ACCOUNT_FILE)
    if not cred_path.exists():
        raise RuntimeError(
            f"No encuentro el archivo de credenciales en: {cred_path}\n"
            "Revisa GOOGLE_SERVICE_ACCOUNT_FILE en config.py / .env"
        )

    creds = Credentials.from_service_account_file(str(cred_path), scopes=SCOPES)
    client = gspread.authorize(creds)

    sheet = client.open_by_key(config.GOOGLE_SHEET_ID)
    worksheet = sheet.worksheet(config.GOOGLE_SHEET_TAB)

    # get_all_records usa la primera fila como encabezados, igual que
    # csv.DictReader — así reutilizamos la misma lógica de build_from_rows.
    rows = worksheet.get_all_records()

    ubicaciones_rows = None
    if config.GOOGLE_SHEET_UBICACIONES_TAB:
        try:
            ubicaciones_ws = sheet.worksheet(config.GOOGLE_SHEET_UBICACIONES_TAB)
            ubicaciones_rows = ubicaciones_ws.get_all_records()
        except gspread.exceptions.WorksheetNotFound:
            print(
                f"Aviso: no encontré la pestaña '{config.GOOGLE_SHEET_UBICACIONES_TAB}' "
                "— sigo sin datos de ubicación."
            )

    return rows, ubicaciones_rows


def sync(db_path: str = None):
    db_path = db_path or str(Path(__file__).resolve().parent.parent / "data" / "inventario.db")
    rows, ubicaciones_rows = fetch_rows()
    resultado = build_from_rows(rows, db_path, ubicaciones_rows=ubicaciones_rows)
    return resultado


if __name__ == "__main__":
    try:
        resultado = sync()
    except Exception as e:
        print(f"Error sincronizando con Google Sheets: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"Productos cargados: {resultado['productos']}")
    print(f"Filas de stock: {resultado['filas_stock']}")
    print(f"Base de datos actualizada en: {resultado['db_path']}")
