@echo off
title Desinstalar o Gold TFM
rem Tira o Gold TFM deste computador. Pergunta antes de apagar os seus dados e antes de mexer no MetaTrader 5.
rem O trabalho roda em outra janela, fora desta pasta, para que a pasta possa ser apagada.
if not exist "%~dp0desinstalar.ps1" goto :falta
if not exist "%~dp0atalhos.ps1" goto :falta
start "Desinstalar o Gold TFM" /d "%TEMP%" powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0desinstalar.ps1"
exit /b

:falta
echo.
echo  Faltam arquivos nesta pasta. Abra o DESINSTALAR.bat da pasta GoldTFM, que fica na sua pasta de usuario.
echo.
pause
