@echo off
title Gold TFM
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente do Gold TFM nao encontrado. Rodando o instalador...
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
  pause
  exit /b
)
".venv\Scripts\python.exe" app.py
if errorlevel 1 pause
