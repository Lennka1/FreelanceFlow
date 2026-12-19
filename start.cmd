@echo off
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
"%PY%" manage.py migrate || goto fail
"%PY%" manage.py collectstatic --noinput || goto fail
"%PY%" -c "from config.wsgi import application; from waitress import create_server; import webbrowser; server=create_server(application,host='127.0.0.1',port=8000); webbrowser.open('http://127.0.0.1:8000/'); server.run()"
:fail
pause
