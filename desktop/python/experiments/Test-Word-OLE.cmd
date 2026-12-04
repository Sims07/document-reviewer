@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=%~dp0..\.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
  echo Placez ce fichier et word_ole.py a cote de Start.cmd dans Document Reviewer.
  pause
  exit /b 1
)
"%PYTHON%" "%~dp0word_ole.py"
set "RESULT=%errorlevel%"
pause
exit /b %RESULT%
