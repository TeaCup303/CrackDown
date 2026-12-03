@echo off
REM Launcher bajak.py - bisa dipanggil dari folder mana pun.
setlocal
set "BAJAK_DIR=%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo [!] Python tidak ditemukan di PATH.
  exit /b 1
)
python "%BAJAK_DIR%bajak.py" %*
