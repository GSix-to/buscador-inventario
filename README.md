# Buscador de Inventario - Sucursales UNIT

Prototipo de mini servidor web local para buscar productos del inventario
(reemplazo ligero del buscador del SYS), con stock específico por sucursal,
precio y escalas de precio.

## Qué incluye

- `backend/build_db.py` — convierte el CSV exportado del Google Sheet en una
  base de datos SQLite con índice de búsqueda de texto completo (FTS5).
- `backend/main.py` — servidor FastAPI con el buscador (tolerante a errores
  de tecleo) y endpoints de API.
- `frontend/index.html` — página de búsqueda (selector de sucursal + caja
  de búsqueda tipo autocompletar).
- `backend/sync_sheets.py` — sincroniza directo desde Google Sheets usando
  una cuenta de servicio (sin exportar/importar CSV a mano).
- `backend/config.py` — lee la configuración (ID del Sheet, credenciales,
  cada cuánto refrescar) desde variables de entorno o `backend/.env`.
- `data/` — aquí vive `inventario.db` una vez generado. No se sube a git
  (trae precios/stock reales); cada quien lo genera localmente.

## Primera vez (clonar y preparar)

```bash
git clone https://github.com/GSix-to/buscador-inventario.git
cd buscador-inventario/backend
pip install -r requirements.txt
```

Necesitas también el CSV del inventario (exportado del Google Sheet) en
algún lugar de tu compu — no va en el repo por tener datos sensibles.

## Cómo correrlo

1. Genera la base de datos (una vez, y cada vez que cambie el inventario):

   ```bash
   cd backend
   python build_db.py "C:\ruta\a\tu\inventario.csv" ..\data\inventario.db
   ```

2. Levanta el servidor:

   ```bash
   python -m uvicorn main:app --host 0.0.0.0 --port 8000
   ```

3. Abre en el navegador: `http://localhost:8000`
   (o `http://IP-DE-LA-MAQUINA:8000` desde otra computadora de la misma red,
   para que varias cajas/sucursales lo usen a la vez).

## Cómo actualizar cuando yo suba cambios de código

Ya no hace falta reemplazar archivos a mano. En la carpeta del proyecto:

```bash
git pull
```

Si el cambio tocó el esquema de datos (columnas nuevas, etc.), regenera la
base de datos de nuevo con `build_db.py` como arriba. Si solo cambió el
frontend o lógica de búsqueda, con el `git pull` y reiniciar el servidor
(`Ctrl+C` y volver a correr `uvicorn`) es suficiente.

## Cómo actualizar el inventario — opción A: manual (CSV)

1. Exporta la hoja "Inventario" como CSV (Archivo → Descargar → Valores
   separados por comas).
2. Corre de nuevo `build_db.py` apuntando al nuevo CSV (paso 1 de "Cómo
   correrlo").
3. Reinicia el servidor.

## Cómo actualizar el inventario — opción B: automático (Google Sheets)

Esto hace que el servidor se mantenga al día solo, sin exportar/importar
nada nunca más.

### 1. Crear credenciales de Google (una sola vez)

1. Entra a [console.cloud.google.com](https://console.cloud.google.com),
   crea (o usa) un proyecto.
2. Habilita la **Google Sheets API** (buscador de la consola → "Google
   Sheets API" → Habilitar).
3. Ve a **APIs y servicios → Credenciales → Crear credenciales → Cuenta
   de servicio**. Dale cualquier nombre, no necesita roles especiales.
4. Dentro de la cuenta de servicio, pestaña **Claves → Agregar clave →
   Crear clave nueva → JSON**. Se descarga un archivo `.json`.
5. Copia ese archivo a `backend/credentials/service_account.json` (crea
   la carpeta `credentials` si no existe — está en `.gitignore`, nunca
   se sube a git).
6. Abre el `.json` y copia el valor de `client_email`.
7. En tu Google Sheet, botón **Compartir** → pega ese correo → dale rol
   **Lector**.

### 2. Configurar el proyecto

Copia `backend/.env.example` como `backend/.env` y llena:

```
GOOGLE_SHEET_ID=<el id que está en la URL del Sheet, entre /d/ y /edit>
GOOGLE_SHEET_TAB=Inventario   <- nombre exacto de la pestaña con los datos
SHEET_SYNC_INTERVAL_MINUTES=10
```

### 3. Probarlo

```bash
cd backend
python sync_sheets.py
```

Si todo está bien configurado, imprime `Productos cargados: ...`. Si da
error, el mensaje dice exactamente qué falta (archivo de credenciales,
GOOGLE_SHEET_ID, permisos del Sheet, etc).

### 4. Dejarlo automático

Con `GOOGLE_SHEET_ID` configurado, el servidor (`uvicorn main:app ...`)
sincroniza solo cada `SHEET_SYNC_INTERVAL_MINUTES` minutos al arrancar —
no hace falta correr nada más a mano. Para forzar un refresco inmediato
sin esperar, o para revisar cuándo fue el último:

```
POST http://localhost:8000/api/sync-ahora   (fuerza un refresco ya)
GET  http://localhost:8000/api/estado        (último éxito/error)
```

## Decisiones de diseño (para revisar)

- **Precio mostrado:** se usa la columna `PRECIO PW` como precio individual
  principal. Si en piso de venta debe ser otro (ej. `PRECIO ML`), es un
  cambio de una línea en `build_db.py` / `main.py`.
- **Sucursales incluidas:** CENTRO, ZACATENCO, WAREHOUSE, COPILCO, GDL.
  Se excluyó `FULL` (Mercado Libre) y `MTY` (aún no se usa).
- **Escalas B2B:** no se incluyeron, ya que son para el área de
  cotizaciones, no para el buscador de piso de venta.
- **Stock:** siempre se muestra el de la sucursal activa seleccionada en el
  selector de arriba, nunca sumado entre sucursales. Hay un botón "Ver
  stock en otras sucursales" por si se necesita ofrecer un traslado.
- **Ubicaciones:** el CSV compartido no trae ubicación física dentro de
  cada sucursal (pasillo/anaquel). Si existe esa información en otro lado,
  se puede agregar como columna extra fácilmente.

## Próximos pasos sugeridos

- Confirmar si `PRECIO PW` es el correcto a mostrar.
- Agregar ubicación física por sucursal si se tiene esa info en algún lado.
- Decidir cómo se sincroniza este sistema con el Google Sheet (manual vs.
  automático vía API de Google).
- Si se va a usar en red local entre varias cajas, correrlo en una
  máquina siempre encendida (mini PC / laptop vieja) y que las demás
  entren por IP.
