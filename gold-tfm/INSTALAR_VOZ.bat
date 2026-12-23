@echo off
title Voz em portugues do Gold TFM
rem Baixa (cerca de 130 MB) e confere a voz em portugues do CANCIAN Voice Assistant. Depois ela funciona sem internet.
rem Para instalar tambem a segunda voz: INSTALAR_VOZ.bat cadu
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo O Gold TFM ainda nao foi instalado nesta pasta. De dois cliques em INSTALAR.bat primeiro.
  pause
  exit /b
)
".venv\Scripts\python.exe" instalar_voz.py %*
echo.
pause
