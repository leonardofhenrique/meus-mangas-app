@echo off
title Painel dos mangas
cd /d "%~dp0"
echo Abrindo o painel no navegador... (feche esta janela para parar)
python painel_mangas.py --navegador
pause
