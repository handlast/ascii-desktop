@echo off
setlocal
set "ROOT=%~dp0"
if exist "D:\Python\Python312\python.exe" (
  "D:\Python\Python312\python.exe" "%ROOT%engine\world_game.py" --renderer pixel --scene shibuya_crossing --duel shinjuku
) else (
  python "%ROOT%engine\world_game.py" --renderer pixel --scene shibuya_crossing --duel shinjuku
)
if errorlevel 1 pause
endlocal
