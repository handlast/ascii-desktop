@echo off
setlocal
cd /d "%~dp0"
set "GPU_PYTHONW=%~dp0tmp\vector-engine-research\venv\Scripts\pythonw.exe"
if exist "%GPU_PYTHONW%" (
  start "" "%GPU_PYTHONW%" "engine\vector_live_preview.py" --backend gpu
) else (
  start "" pythonw "engine\vector_live_preview.py" --backend cpu
)
