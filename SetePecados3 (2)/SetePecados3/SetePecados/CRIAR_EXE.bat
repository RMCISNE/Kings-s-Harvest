@echo off
cd /d "%~dp0"
set PY=
where py >nul 2>nul && set PY=py
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY goto sempython
echo Instalando as ferramentas (so na primeira vez)...
%PY% -m pip install pygame-ce pyinstaller
echo Criando o aplicativo, pode demorar um pouco...
%PY% -m PyInstaller --onefile --windowed --name SetePecados sete_pecados.py
if errorlevel 1 goto erro
echo.
echo Pronto! Seu aplicativo esta em: dist\SetePecados.exe
echo Pode copiar esse arquivo para onde quiser e abrir com dois cliques.
pause
exit /b 0
:erro
echo Algo deu errado ao criar o aplicativo.
pause
exit /b 1
:sempython
echo Python nao foi encontrado. Instale em https://www.python.org/downloads/ marcando "Add Python to PATH".
pause
