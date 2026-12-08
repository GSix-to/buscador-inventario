@echo off
REM Doble clic en este archivo para levantar el Buscador de Inventario.
REM No cierra la ventana si hay un error, para que puedas leerlo.

cd /d "%~dp0backend"

echo Iniciando el Buscador de Inventario...
echo (No cierres esta ventana mientras lo estes usando)
echo.
echo En esta misma computadora entra en:   http://localhost:8000
echo Desde otro celular/tablet en tu misma red WiFi, usa tu IP:
echo.
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do (
    echo    http://%%a:8000  ^(quita los espacios al inicio si los copias^)
)
echo.

python -m uvicorn main:app --host 0.0.0.0 --port 8000

echo.
echo El servidor se detuvo o hubo un error (ver mensaje arriba).
pause
