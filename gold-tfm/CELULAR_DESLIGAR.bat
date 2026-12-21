@echo off
rem Gold TFM - desliga o acesso ao painel pelo celular. Detalhes no README.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0celular.ps1" -Desligar
echo.
pause
