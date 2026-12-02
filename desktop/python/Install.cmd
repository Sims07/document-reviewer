@echo off
setlocal
cd /d "%~dp0"
echo Recherche de Python 3.11 x64...
rem CALL is required when python or py is a corporate .cmd/.bat wrapper.
set "PYTHON_CHECK=import sys,struct; sys.exit(not (sys.version_info[:2]==(3,11) and struct.calcsize('P')==8))"
if defined DOCUMENT_REVIEWER_PYTHON goto explicit

echo Verification de la commande python...
call python -c "%PYTHON_CHECK%"
if not errorlevel 1 goto python_found
echo Verification du lanceur py...
call py -3.11 -c "%PYTHON_CHECK%"
if not errorlevel 1 goto launcher
goto missing

:python_found
echo Python trouve via python.
echo Creation ou mise a jour de l'environnement virtuel...
call python -m venv .venv
goto checkvenv

:launcher
echo Python trouve via py.
echo Creation ou mise a jour de l'environnement virtuel...
call py -3.11 -m venv .venv
goto checkvenv

:explicit
echo Verification du Python configure explicitement...
call "%DOCUMENT_REVIEWER_PYTHON%" -c "%PYTHON_CHECK%"
if errorlevel 1 goto missing
echo Creation ou mise a jour de l'environnement virtuel...
call "%DOCUMENT_REVIEWER_PYTHON%" -m venv .venv

:checkvenv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "%PYTHON_CHECK%"
if errorlevel 1 goto failed
echo Installation des dependances...
".venv\Scripts\python.exe" -m pip install --only-binary=:all: --require-hashes -r requirements.lock
if errorlevel 1 goto failed
echo Verification des dependances et du moteur graphique...
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "from PySide6 import QtWebEngineWidgets, QtPdfWidgets"
if errorlevel 1 goto failed
echo Installation verifiee. Lancez Start.cmd.
exit /b 0

:missing
echo ERREUR : Python 3.11 x64 introuvable. Verifiez python ou DOCUMENT_REVIEWER_PYTHON.
goto error

:failed
echo ERREUR : installation incomplete. Utilisez un dossier local court, par exemple Documents\DR.
echo Consultez les erreurs ci-dessus, puis relancez Install.cmd.

:error
if /i not "%~1"=="--non-interactive" pause
exit /b 1
