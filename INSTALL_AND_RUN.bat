@echo off
cd /d "%~dp0"
py -3 -m venv .venv
call .venv\Scripts\activate
py -m pip install --upgrade pip
py -m pip install -r requirements.txt
py app\main.py
pause
