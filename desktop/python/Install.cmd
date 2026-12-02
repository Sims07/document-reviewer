@echo off
setlocal
cd /d "%~dp0"
if defined DOCUMENT_REVIEWER_PYTHON (
  "%DOCUMENT_REVIEWER_PYTHON%" -m venv .venv
) else (
  py -3.11 -m venv .venv
)
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pip install --only-binary=:all: --require-hashes -r requirements.lock
exit /b %errorlevel%
