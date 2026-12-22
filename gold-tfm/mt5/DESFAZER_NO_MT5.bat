@echo off
title Desfazer - Gold TFM no MetaTrader 5
rem Volta os graficos e modelos do MetaTrader 5 ao que eram antes do instalador (usa a copia de seguranca que ele fez).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar_mt5.ps1" -Restaurar
echo.
pause
