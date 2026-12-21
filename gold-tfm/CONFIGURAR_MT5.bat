@echo off
title Configurar o MetaTrader 5 - Gold TFM
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto :rodar
if not exist "%USERPROFILE%\GoldTFM\.venv\Scripts\python.exe" goto :instalar

rem Esta e a pasta extraida do .zip: atualiza o programa ja instalado e roda de la
echo Atualizando o Gold TFM instalado em %USERPROFILE%\GoldTFM ...
robocopy "%~dp0." "%USERPROFILE%\GoldTFM" /E /XD .venv __pycache__ /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto :semcopia
cd /d "%USERPROFILE%\GoldTFM"
goto :rodar

:semcopia
echo Nao consegui atualizar os arquivos do Gold TFM. Feche o Gold TFM, se estiver aberto, e tente de novo.
pause
exit /b 1

:instalar
echo.
echo  O Gold TFM ainda nao esta instalado neste computador.
echo  O instalador leva de 10 a 15 minutos na primeira vez: ele baixa o Python e o modelo de previsao.
echo.
if not exist "%~dp0instalar.ps1" goto :semzip
choice /C SN /M "Instalar agora e, em seguida, configurar o MetaTrader 5"
if errorlevel 2 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
if errorlevel 1 goto :falhou
if not exist "%USERPROFILE%\GoldTFM\.venv\Scripts\python.exe" goto :falhou
cd /d "%USERPROFILE%\GoldTFM"
goto :rodar

:semzip
echo  Os arquivos do instalador nao estao nesta pasta. Clique com o botao direito no arquivo .zip,
echo  escolha "Extrair tudo" e de dois cliques no CONFIGURAR_MT5.bat da pasta extraida.
pause
exit /b 1

:falhou
echo.
echo  A instalacao nao terminou. Resolva o aviso acima e de dois cliques de novo neste arquivo.
pause
exit /b 1

:rodar
echo.
".venv\Scripts\python.exe" configurar_mt5.py
echo.
pause
