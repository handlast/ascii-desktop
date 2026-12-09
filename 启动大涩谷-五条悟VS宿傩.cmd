@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" "engine\world_game.py" --backend auto --scene shibuya_crossing --duel shinjuku --fps-limit 60
) else if exist "%VIRTUAL_ENV%\Scripts\pythonw.exe" (
  start "" "%VIRTUAL_ENV%\Scripts\pythonw.exe" "engine\world_game.py" --backend auto --scene shibuya_crossing --duel shinjuku --fps-limit 60
) else if exist "D:\Python\Python312\pythonw.exe" (
  start "" "D:\Python\Python312\pythonw.exe" "engine\world_game.py" --backend auto --scene shibuya_crossing --duel shinjuku --fps-limit 60
) else (
  where pythonw.exe >nul 2>&1
  if errorlevel 1 (
    echo Python not found. Install Python 3.12 for Windows and add it to PATH.
    pause
    exit /b 1
  )
  start "" pythonw.exe "engine\world_game.py" --backend auto --scene shibuya_crossing --duel shinjuku --fps-limit 60
)
endlocal
