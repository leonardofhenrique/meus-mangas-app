@echo off
chcp 65001 >nul
cd /d "%~dp0"
python testes\rodar.py %*
echo.
pause
