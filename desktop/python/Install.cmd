@echo off
setlocal
cd /d "%~dp0"
echo Recherche de Python 3.11 x64...
if defined DOCUMENT_REVIEWER_PYTHON goto explicit
py -3.11 -c "import sys,struct; sys.exit(not (sys.version_info[:2]==(3,11) and struct.calcsize('P')==8))" >nul 2>&1
if not errorlevel 1 goto launcher
python -c "import sys,struct; sys.exit(not (sys.version_info[:2]==(3,11) and struct.calcsize('P')==8))" >nul 2>&1
if errorlevel 1 goto missing
echo Python trouve via python.
python -m venv .venv
goto checkvenv

:launcher
echo Python trouve via py.
py -3.11 -m venv .venv
goto checkvenv

:explicit
"%DOCUMENT_REVIEWER_PYTHON%" -c "import sys,struct; sys.exit(not (sys.version_info[:2]==(3,11) and struct.calcsize('P')==8))"
if errorlevel 1 goto missing
"%DOCUMENT_REVIEWER_PYTHON%" -m venv .venv

:checkvenv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import sys,struct; sys.exit(not (sys.version_info[:2]==(3,11) and struct.calcsize('P')==8))"
if errorlevel 1 goto failed
echo Installation des dependances...
".venv\Scripts\python.exe" -m pip install --only-binary=:all: --require-hashes -r requirements.lock
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "from PySide6 import QtWebEngineWidgets, QtPdfWidgets"
if errorlevel 1 goto failed
echo Installation verifiee. Lancez Start.cmd.
exit /b 0

:missing
echo Python 3.11 x64 introuvable. Verifiez python ou DOCUMENT_REVIEWER_PYTHON.
exit /b 1

:failed
echo Installation incomplete. Utilisez un dossier local court, par exemple %%LOCALAPPDATA%%\DR.
echo Consultez les erreurs ci-dessus, puis relancez Install.cmd.
exit /b 1
