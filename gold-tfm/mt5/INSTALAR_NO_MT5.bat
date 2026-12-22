@echo off
title Gold TFM no MetaTrader 5
rem Instala e configura o Gold TFM no MetaTrader 5: graficos do ouro no padrao, marcacoes da IA e o robo de stop e alvo.
rem Nao envia ordens e nao mexe nas suas posicoes. Detalhes no LEIA-ME-MT5.txt.
cd /d "%~dp0"
if not exist "%~dp0instalar_mt5.ps1" goto :semzip
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar_mt5.ps1"
echo.
pause
exit /b

:semzip
echo.
echo  Este arquivo foi aberto de dentro do .zip, ou faltam arquivos ao lado dele.
echo  Feche esta janela, clique com o botao direito no arquivo .zip, escolha "Extrair tudo"
echo  e de dois cliques no INSTALAR_NO_MT5.bat da pasta extraida.
echo.
pause
