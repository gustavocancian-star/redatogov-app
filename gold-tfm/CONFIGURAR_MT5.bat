@echo off
title Gold TFM no MetaTrader 5
rem Atalho para o instalador do MetaTrader 5, que fica na pasta mt5: graficos do ouro no padrao, marcacoes da IA e
rem o robo de stop e alvo. Nao envia ordens. Para voltar atras: mt5\DESFAZER_NO_MT5.bat.
if not exist "%~dp0mt5\INSTALAR_NO_MT5.bat" goto :semzip
call "%~dp0mt5\INSTALAR_NO_MT5.bat"
exit /b

:semzip
echo.
echo  Faltam arquivos nesta pasta. Clique com o botao direito no arquivo .zip, escolha "Extrair tudo"
echo  e de dois cliques no CONFIGURAR_MT5.bat da pasta extraida.
echo.
pause
