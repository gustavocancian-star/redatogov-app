@echo off
title Diagnostico Gold TFM + MetaTrader 5
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo O Gold TFM ainda nao foi instalado nesta pasta. De dois cliques em INSTALAR.bat primeiro.
  pause
  exit /b
)
echo Deixe o MetaTrader 5 aberto e logado enquanto o diagnostico roda.
echo.
".venv\Scripts\python.exe" diagnostico.py
echo.
echo O relatorio tambem ficou salvo em diagnostico.txt, nesta pasta.
pause
