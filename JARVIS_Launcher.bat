@echo off
cd /d "%~dp0"
start "" ".\.venv\Scripts\pythonw.exe" main.py --gui --app-window --mode always
