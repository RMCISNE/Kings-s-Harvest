@echo off
cd /d "%~dp0"
set PY=
where py >nul 2>nul && set PY=py
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY goto sempython
%PY% -c "import pygame" >nul 2>nul
if errorlevel 1 (
  echo Instalando o pygame-ce, so na primeira vez...
  %PY% -m pip install pygame-ce
)
%PY% sete_pecados.py
if errorlevel 1 pause
exit /b 0
:sempython
echo Python nao foi encontrado neste computador.
echo Instale em https://www.python.org/downloads/ marcando a opcao "Add Python to PATH" e abra este arquivo de novo.
pause
