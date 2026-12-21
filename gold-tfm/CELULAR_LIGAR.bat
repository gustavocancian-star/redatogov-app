@echo off
rem Gold TFM - abre o painel no celular pelo Tailscale (so os seus aparelhos acessam). Detalhes no README.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0celular.ps1"
echo.
pause
