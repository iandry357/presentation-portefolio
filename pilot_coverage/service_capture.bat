@echo off
rem Service local de capture (127.0.0.1:8765), a laisser ouvert pendant la consultation du Top du jour.
setlocal
set PYTHONUNBUFFERED=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python service_capture.py