@echo off
setlocal enabledelayedexpansion
REM ============================================================
REM  Consolidacao Cambial - Abrir Dashboard (a prova de leigo)
REM
REM  Dois cliques neste arquivo:
REM   - Se NAO existir o ambiente 'venv', ele e criado e as
REM     dependencias sao instaladas automaticamente (so na 1a vez).
REM   - Depois, abre o dashboard em janela nativa (sem navegador).
REM ============================================================

REM Vai para a pasta onde este .bat esta (funciona de qualquer lugar).
cd /d "%~dp0"

REM Se o venv ja existe e esta OK, pula direto para abrir o app.
if exist "venv\Scripts\python.exe" goto :run


REM ------------------------------------------------------------
REM  Primeira execucao: preparar o ambiente automaticamente
REM ------------------------------------------------------------
echo ============================================================
echo  Primeira execucao: preparando o ambiente...
echo  Isso acontece SO UMA VEZ e pode levar alguns minutos.
echo  Nao feche esta janela ate terminar.
echo ============================================================
echo.

REM Descobre um Python do sistema: tenta o launcher 'py', depois 'python'.
set "PYEXE="
where py >nul 2>&1 && set "PYEXE=py -3"
if not defined PYEXE (
    where python >nul 2>&1 && set "PYEXE=python"
)
if not defined PYEXE (
    echo [ERRO] Python nao encontrado no sistema.
    echo.
    echo   Instale o Python 3.11 ou superior em:
    echo   https://www.python.org/downloads/
    echo   Marque a opcao "Add Python to PATH" durante a instalacao.
    echo.
    pause
    exit /b 1
)

echo Usando o Python do sistema: !PYEXE!
echo.
echo [1/3] Criando ambiente virtual (venv)...
!PYEXE! -m venv venv
if not exist "venv\Scripts\python.exe" (
    echo [ERRO] Falha ao criar o ambiente virtual.
    pause
    exit /b 1
)

echo [2/3] Atualizando o pip...
venv\Scripts\python.exe -m pip install --upgrade pip

echo [3/3] Instalando dependencias (requirements.txt)...
venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo [ERRO] Falha ao instalar as dependencias.
    echo Verifique sua conexao com a internet e tente novamente.
    pause
    exit /b 1
)

echo.
echo Ambiente pronto! Abrindo o dashboard...
echo.


REM ------------------------------------------------------------
REM  Abrir o app em janela nativa (console minimizado)
REM ------------------------------------------------------------
:run
start "Dashboard Tesouraria" /min venv\Scripts\python.exe desktop.py
endlocal
