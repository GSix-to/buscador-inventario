@echo off
REM Doble clic en este archivo para levantar el Buscador de Inventario.
REM No cierra la ventana si hay un error, para que puedas leerlo.

cd /d "%~dp0backend"

echo Iniciando el Buscador de Inventario...
echo (No cierres esta ventana mientras lo estes usando)
echo.

python -m uvicorn main:app --host 0.0.0.0 --port 8000

echo.
echo El servidor se detuvo o hubo un error (ver mensaje arriba).
pause
