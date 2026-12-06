@echo off
setlocal
cd /d "%~dp0"
if exist "..\python\python.exe" (
  "..\python\python.exe" -X utf8 install.py %*
) else (
  where py >nul 2>nul
  if errorlevel 1 (
    python -X utf8 install.py %*
  ) else (
    py -3 -X utf8 install.py %*
  )
)
if errorlevel 1 pause
