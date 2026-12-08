@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Milliseconds 1400; Start-Process 'http://127.0.0.1:8765'"
where python >nul 2>nul
if errorlevel 1 (
  py -3 engine\web_bridge.py
) else (
  python engine\web_bridge.py
)
endlocal
