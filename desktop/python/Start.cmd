@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Executez Install.cmd avant de lancer Document Reviewer.
  exit /b 1
)
".venv\Scripts\python.exe" -m document_reviewer %*
exit /b %errorlevel%
