@echo off
cd /d "%~dp0"
if exist "..\flowenv\Scripts\python.exe" (
  set "PY=..\flowenv\Scripts\python.exe"
) else (
  set "PY=.venv\Scripts\python.exe"
)
"%PY%" manage.py migrate || goto fail
"%PY%" manage.py collectstatic --noinput || goto fail
start "" http://127.0.0.1:8000/
"%PY%" -m waitress --listen=127.0.0.1:8000 config.wsgi:application
:fail
pause
