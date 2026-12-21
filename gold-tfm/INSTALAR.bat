@echo off
title Instalador Gold TFM
cd /d "%~dp0"
if not exist "%~dp0instalar.ps1" goto :semzip
if not exist "%~dp0app.py" goto :semzip
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
echo.
echo Pode fechar esta janela.
pause >nul
exit /b

:semzip
echo.
echo  O instalador parece ter sido aberto de dentro do arquivo .zip.
echo  Feche esta janela, clique com o botao direito no arquivo .zip,
echo  escolha "Extrair tudo" e de dois cliques no INSTALAR.bat da pasta extraida.
echo.
pause
