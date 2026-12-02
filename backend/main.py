"""
Backend del buscador de inventario para Sucursales UNIT.

Corre con:
    uvicorn main:app --host 0.0.0.0 --port 8000 --reload

Endpoints:
    GET /api/sucursales        -> lista de sucursales disponibles
    GET /api/search?q=...&sucursal=... -> resultados de búsqueda
"""
import asyncio
import datetime
import sqlite3
import traceback
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from rapidfuzz import fuzz, process

import config

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR.parent / "data" / "inventario.db"
FRONTEND_DIR = BASE_DIR.parent / "frontend"

SUCURSALES = ["CENTRO", "ZACATENCO", "WAREHOUSE", "COPILCO", "GDL"]

# Estado del último refresco automático desde Google Sheets (para /api/estado)
sync_status = {
    "habilitado": bool(config.GOOGLE_SHEET_ID),
    "ultimo_intento": None,
    "ultimo_exito": None,
    "ultimo_error": None,
    "productos": None,
}

app = FastAPI(title="Buscador de Inventario - Sucursales UNIT")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# Cache simple en memoria de (sku, descripcion) para el fallback fuzzy.
# Se invalida cada vez que se sincroniza con Google Sheets.
_catalog_cache = None


def invalidar_cache_catalogo():
    global _catalog_cache
    _catalog_cache = None


def sincronizar_desde_sheets():
    """Ejecuta sync_sheets.sync() y actualiza sync_status. Lanza si falla."""
    import sync_sheets  # import diferido: si gspread no está instalado,
    # el servidor sigue funcionando sin el refresco automático.

    sync_status["ultimo_intento"] = datetime.datetime.now().isoformat()
    resultado = sync_sheets.sync(str(DB_PATH))
    sync_status["ultimo_exito"] = sync_status["ultimo_intento"]
    sync_status["ultimo_error"] = None
    sync_status["productos"] = resultado["productos"]
    invalidar_cache_catalogo()
    return resultado


async def loop_refresco_automatico():
    intervalo = config.SHEET_SYNC_INTERVAL_MINUTES * 60
    while True:
        try:
            await asyncio.to_thread(sincronizar_desde_sheets)
            print(f"[sync_sheets] OK — productos: {sync_status['productos']}")
        except Exception as e:
            sync_status["ultimo_error"] = str(e)
            print(f"[sync_sheets] ERROR: {e}")
            traceback.print_exc()
        await asyncio.sleep(intervalo)


@app.on_event("startup")
async def iniciar_refresco_automatico():
    if config.GOOGLE_SHEET_ID:
        asyncio.create_task(loop_refresco_automatico())
        print(
            f"[sync_sheets] Refresco automático activado cada "
            f"{config.SHEET_SYNC_INTERVAL_MINUTES} min."
        )
    else:
        print(
            "[sync_sheets] GOOGLE_SHEET_ID no configurado — el servidor usa "
            "la base de datos local tal cual, sin sincronizar con Sheets."
        )


@app.get("/api/estado")
def estado_sincronizacion():
    return sync_status


@app.post("/api/sync-ahora")
async def sincronizar_ahora():
    try:
        resultado = await asyncio.to_thread(sincronizar_desde_sheets)
        return {"ok": True, "resultado": resultado}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_catalog():
    global _catalog_cache
    if _catalog_cache is None:
        conn = get_conn()
        rows = conn.execute("SELECT sku, descripcion FROM productos").fetchall()
        conn.close()
        _catalog_cache = [(r["sku"], r["descripcion"]) for r in rows]
    return _catalog_cache


def fts_search(conn, q: str, limit: int):
    # Búsqueda FTS5: separa en términos y arma un query "término*" por palabra
    # para que funcione como "empieza con" en cualquiera de las palabras.
    terms = [t for t in q.strip().split() if t]
    if not terms:
        return []
    match_query = " ".join(f'"{t}"*' for t in terms)
    try:
        rows = conn.execute(
            """
            SELECT p.sku, p.descripcion, p.categoria, p.estatus, p.precio_pw,
                   p.escala1_cant, p.escala1_precio,
                   p.escala2_cant, p.escala2_precio,
                   p.escala3_cant, p.escala3_precio,
                   p.oferta, p.link_info
            FROM productos_fts
            JOIN productos p ON p.rowid = productos_fts.rowid
            WHERE productos_fts MATCH ?
            ORDER BY rank
            LIMIT ?
            """,
            (match_query, limit),
        ).fetchall()
        return rows
    except sqlite3.OperationalError:
        return []


def fuzzy_search(q: str, limit: int):
    catalog = get_catalog()
    choices = {sku: desc for sku, desc in catalog}
    # Buscamos coincidencias por descripción Y por sku
    results = process.extract(
        q, choices, scorer=fuzz.WRatio, limit=limit
    )
    skus = [sku for _desc, _score, sku in results if _score >= 60]
    return skus


def search_by_ubicacion(conn, q: str, sucursal: str, limit: int):
    """Busca productos cuya ubicación física (en la sucursal activa)
    contenga el texto buscado — p.ej. escribir 'Pasillo 3' encuentra
    todo lo que esté ahí."""
    rows = conn.execute(
        """
        SELECT p.sku, p.descripcion, p.categoria, p.estatus, p.precio_pw,
               p.escala1_cant, p.escala1_precio,
               p.escala2_cant, p.escala2_precio,
               p.escala3_cant, p.escala3_precio,
               p.oferta, p.link_info
        FROM ubicaciones u
        JOIN productos p ON p.sku = u.sku
        WHERE u.sucursal = ? AND u.ubicacion LIKE ?
        LIMIT ?
        """,
        (sucursal, f"%{q}%", limit),
    ).fetchall()
    return rows


def fetch_products_by_sku(conn, skus):
    if not skus:
        return []
    placeholders = ",".join("?" for _ in skus)
    rows = conn.execute(
        f"""
        SELECT sku, descripcion, categoria, estatus, precio_pw,
               escala1_cant, escala1_precio,
               escala2_cant, escala2_precio,
               escala3_cant, escala3_precio,
               oferta, link_info
        FROM productos
        WHERE sku IN ({placeholders})
        """,
        skus,
    ).fetchall()
    by_sku = {r["sku"]: r for r in rows}
    # conservar el orden de relevancia del fuzzy match
    return [by_sku[s] for s in skus if s in by_sku]


def row_to_dict(row, conn, sucursal: str):
    stock_row = conn.execute(
        "SELECT cantidad FROM stock WHERE sku = ? AND sucursal = ?",
        (row["sku"], sucursal),
    ).fetchone()
    stock = stock_row["cantidad"] if stock_row else 0

    ubicacion_row = conn.execute(
        "SELECT ubicacion FROM ubicaciones WHERE sku = ? AND sucursal = ?",
        (row["sku"], sucursal),
    ).fetchone()
    ubicacion = ubicacion_row["ubicacion"] if ubicacion_row else None

    escalas = []
    for cant, precio in (
        (row["escala1_cant"], row["escala1_precio"]),
        (row["escala2_cant"], row["escala2_precio"]),
        (row["escala3_cant"], row["escala3_precio"]),
    ):
        if cant and precio:
            escalas.append({"desde": cant, "precio": precio})

    return {
        "sku": row["sku"],
        "descripcion": row["descripcion"],
        "categoria": row["categoria"],
        "estatus": row["estatus"],
        "precio": row["precio_pw"],
        "escalas": escalas,
        "oferta": bool(row["oferta"]),
        "stock_sucursal": stock,
        "sucursal": sucursal,
        "link_info": row["link_info"] or None,
        "ubicacion": ubicacion,
    }


def row_to_dict_all_sucursales(row, conn):
    stocks = conn.execute(
        "SELECT sucursal, cantidad FROM stock WHERE sku = ?", (row["sku"],)
    ).fetchall()
    stock_por_sucursal = {s["sucursal"]: s["cantidad"] for s in stocks}

    ubicaciones = conn.execute(
        "SELECT sucursal, ubicacion FROM ubicaciones WHERE sku = ?", (row["sku"],)
    ).fetchall()
    ubicacion_por_sucursal = {u["sucursal"]: u["ubicacion"] for u in ubicaciones}

    escalas = []
    for cant, precio in (
        (row["escala1_cant"], row["escala1_precio"]),
        (row["escala2_cant"], row["escala2_precio"]),
        (row["escala3_cant"], row["escala3_precio"]),
    ):
        if cant and precio:
            escalas.append({"desde": cant, "precio": precio})

    return {
        "sku": row["sku"],
        "descripcion": row["descripcion"],
        "categoria": row["categoria"],
        "estatus": row["estatus"],
        "precio": row["precio_pw"],
        "escalas": escalas,
        "oferta": bool(row["oferta"]),
        "stock_por_sucursal": stock_por_sucursal,
        "ubicacion_por_sucursal": ubicacion_por_sucursal,
        "link_info": row["link_info"] or None,
    }


@app.get("/api/sucursales")
def listar_sucursales():
    return {"sucursales": SUCURSALES}


@app.get("/api/search")
def buscar(
    q: str = Query(..., min_length=1),
    sucursal: str = Query(..., description="Sucursal activa para mostrar stock"),
    limit: int = 25,
):
    sucursal = sucursal.strip().upper()
    if sucursal not in SUCURSALES:
        return {"error": f"Sucursal inválida. Opciones: {SUCURSALES}"}

    conn = get_conn()
    try:
        # Primero busca por nombre/código (FTS) y por ubicación física
        # (ej. "Pasillo 3"), y combina ambos resultados.
        rows = fts_search(conn, q, limit)
        skus_ya_incluidos = {r["sku"] for r in rows}
        for r in search_by_ubicacion(conn, q, sucursal, limit):
            if r["sku"] not in skus_ya_incluidos:
                rows.append(r)
                skus_ya_incluidos.add(r["sku"])

        # Solo si lo anterior no encontró NADA, cae al modo tolerante a
        # errores (fuzzy) — así una búsqueda de ubicación no se ahoga con
        # coincidencias flojas de texto o números sueltos en la descripción.
        if not rows:
            skus = fuzzy_search(q, limit)
            rows = fetch_products_by_sku(conn, skus)

        resultados = [row_to_dict(r, conn, sucursal) for r in rows[:limit]]
        return {"query": q, "sucursal": sucursal, "resultados": resultados}
    finally:
        conn.close()


@app.get("/api/producto/{sku}")
def detalle_producto(sku: str):
    conn = get_conn()
    try:
        row = conn.execute(
            """SELECT sku, descripcion, categoria, estatus, precio_pw,
                      escala1_cant, escala1_precio,
                      escala2_cant, escala2_precio,
                      escala3_cant, escala3_precio,
                      oferta, link_info
               FROM productos WHERE sku = ?""",
            (sku,),
        ).fetchone()
        if not row:
            return {"error": "No encontrado"}
        return row_to_dict_all_sucursales(row, conn)
    finally:
        conn.close()


# Sirve el frontend estático (index.html, etc.)
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
