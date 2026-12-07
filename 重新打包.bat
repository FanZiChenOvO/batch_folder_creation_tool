@echo off
setlocal
title Rebuild EXE

set "PY="
for %%V in (314 313 312 311 310) do (
  if not defined PY if exist "%LocalAppData%\Programs\Python\Python%%V\python.exe" set "PY=%LocalAppData%\Programs\Python\Python%%V\python.exe"
)
if not defined PY (
  where python >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo.
  echo   Python not found. Install Python 3 from python.org first.
  echo.
  pause
  exit /b 1
)

if not exist "%~dp0src\DirTemplateStudio.spec" (
  echo.
  echo   src folder not found. Keep this file next to src.
  echo.
  pause
  exit /b 1
)
pushd "%~dp0src"

"%PY%" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
  echo Installing PyInstaller ...
  "%PY%" -m pip install pyinstaller
)

echo Building ...
"%PY%" -m PyInstaller --noconfirm --clean DirTemplateStudio.spec
if not exist "dist\*.exe" goto fail

copy /y "dist\*.exe" ".." >nul
if errorlevel 1 (
  echo.
  echo   Cannot replace the exe. Close the app and run this again.
  pause
  popd
  exit /b 1
)
rmdir /s /q build dist
popd
echo.
echo   Done. The exe has been updated.
echo.
pause
exit /b 0

:fail
echo.
echo   Build FAILED. Check the log above.
popd
pause
exit /b 1
