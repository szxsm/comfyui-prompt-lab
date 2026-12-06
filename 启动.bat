@echo off
setlocal
cd /d "%~dp0"
if exist "..\python\python.exe" (
  "..\python\python.exe" -X utf8 portable.py --open %*
) else (
  where py >nul 2>nul
  if errorlevel 1 (
    python -X utf8 portable.py --open %*
  ) else (
    py -3 -X utf8 portable.py --open %*
  )
)
if errorlevel 1 pause
