@echo off
setlocal
set "ROOT=%~dp0"
if exist "D:\Python\Python312\pythonw.exe" (
  start "" "D:\Python\Python312\pythonw.exe" "%ROOT%engine\world_game.py" --backend raster
) else (
  start "" pythonw "%ROOT%engine\world_game.py" --backend raster
)
