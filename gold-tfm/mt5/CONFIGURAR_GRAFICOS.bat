@echo off
title Configurar os graficos do ouro no MetaTrader 5
cd /d "%~dp0"
if not exist "%~dp0configurar_graficos.ps1" goto :semzip
if not exist "%~dp0OURO_Configurar.mq5" goto :semzip
if not exist "%~dp0OURO_Medias.mq5" goto :semzip
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0configurar_graficos.ps1"
echo.
pause
exit /b

:semzip
echo.
echo  Este arquivo foi aberto de dentro do .zip, ou faltam arquivos ao lado dele.
echo  Feche esta janela, clique com o botao direito no arquivo .zip, escolha "Extrair tudo"
echo  e de dois cliques no CONFIGURAR_GRAFICOS.bat da pasta extraida.
echo.
pause
