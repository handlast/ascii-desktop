@echo off
setlocal
set "ROOT=%~dp0"
if exist "D:\Python\Python312\pythonw.exe" (
  start "" "D:\Python\Python312\pythonw.exe" "%ROOT%engine\monster_console.pyw"
) else (
  start "" pythonw "%ROOT%engine\monster_console.pyw"
)
endlocal
