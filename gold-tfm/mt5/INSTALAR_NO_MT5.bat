@echo off
rem Gold TFM - instala no MetaTrader 5 o robo de stop e alvo automaticos e tira as marcacoes dos graficos.
rem Nao envia ordens e nao mexe nas suas posicoes. Detalhes no LEIA-ME-MT5.txt.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar_mt5.ps1"
echo.
pause
