@echo off
setlocal
set "ROOT=%~dp0"
if exist "%ROOT%.venv\Scripts\pythonw.exe" (
  start "" "%ROOT%.venv\Scripts\pythonw.exe" "%ROOT%engine\ascii_modeler.pyw"
) else if exist "D:\Python\Python312\pythonw.exe" (
  start "" "D:\Python\Python312\pythonw.exe" "%ROOT%engine\ascii_modeler.pyw"
) else (
  start "" pythonw "%ROOT%engine\ascii_modeler.pyw"
)
endlocal
