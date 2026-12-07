@echo off
rem Abre o painel sem janela preta: o Python roda escondido (pythonw) e desliga
rem sozinho uns 2 minutos depois que voce fecha o app.
cd /d "%~dp0"
for %%P in (python.exe) do set "PYDIR=%%~dp$PATH:P"
if exist "%PYDIR%pythonw.exe" (
    start "" "%PYDIR%pythonw.exe" "%~dp0painel_mangas.py" --sozinho
) else (
    start "" python "%~dp0painel_mangas.py" --sozinho
)
exit
