"""
Configuración del proyecto, leída de variables de entorno (o de un
archivo .env en esta misma carpeta, si existe python-dotenv instalado).

Nada de esto se sube a git con valores reales: SHEET_ID y las rutas del
service account son específicos de cada máquina.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

# ID de la hoja de cálculo (lo que va en la URL entre /d/ y /edit)
GOOGLE_SHEET_ID = os.environ.get("GOOGLE_SHEET_ID", "")

# Nombre exacto de la pestaña con los datos de inventario
GOOGLE_SHEET_TAB = os.environ.get("GOOGLE_SHEET_TAB", "Inventario")

# Nombre exacto de la pestaña con las ubicaciones físicas por sucursal
# (columnas: SKU, CENTRO, COPILCO, ZACATENCO, GUADALAJARA). Déjalo vacío
# si no existe esa pestaña — el buscador simplemente no mostrará ubicación.
GOOGLE_SHEET_UBICACIONES_TAB = os.environ.get(
    "GOOGLE_SHEET_UBICACIONES_TAB", "Ubicaciones Sucursales"
)

# Ruta al archivo JSON de la cuenta de servicio de Google
GOOGLE_SERVICE_ACCOUNT_FILE = os.environ.get(
    "GOOGLE_SERVICE_ACCOUNT_FILE",
    str(Path(__file__).resolve().parent / "credentials" / "service_account.json"),
)

# Cada cuántos minutos se vuelve a sincronizar automáticamente con el Sheet
SHEET_SYNC_INTERVAL_MINUTES = int(os.environ.get("SHEET_SYNC_INTERVAL_MINUTES", "10"))
