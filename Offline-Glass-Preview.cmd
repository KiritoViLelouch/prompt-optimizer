@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo The independent preview environment is missing.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "tools\visual_fidelity\preview.py"
