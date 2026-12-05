@echo off
setlocal
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0START-DEMO.ps1" %*
set "demo_exit=%ERRORLEVEL%"
if not "%demo_exit%"=="0" pause
exit /b %demo_exit%

