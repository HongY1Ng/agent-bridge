@echo off
python "%~dp0monitor.py" %*
exit /b %errorlevel%
