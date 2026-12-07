@echo off
setlocal
title DirTemplateStudio (source mode)
cd /d "%~dp0"

set "PYW="
for %%V in (314 313 312 311 310) do (
  if not defined PYW if exist "%LocalAppData%\Programs\Python\Python%%V\pythonw.exe" set "PYW=%LocalAppData%\Programs\Python\Python%%V\pythonw.exe"
)
if not defined PYW (
  where pythonw >nul 2>&1 && set "PYW=pythonw"
)
if not defined PYW (
  echo.
  echo   Python with tkinter not found.
  echo   Please install Python 3 from python.org first.
  echo.
  pause
  exit /b 1
)

if not exist "%~dp0src\new_project.py" (
  echo.
  echo   src\new_project.py not found.
  echo.
  pause
  exit /b 1
)

start "" "%PYW%" "%~dp0src\new_project.py"
exit /b 0
