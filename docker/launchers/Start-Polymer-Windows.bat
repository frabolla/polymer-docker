@echo off
REM Double-click to open the Polymer Docker TUI on Windows 10/11.
setlocal
set "PS_EXE=powershell.exe"
where powershell.exe >nul 2>&1
if errorlevel 1 set "PS_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"

if not exist "%PS_EXE%" (
  echo PowerShell is required to run the Polymer launcher.
  pause
  exit /b 1
)

"%PS_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0polymer-tui.ps1" %*
set "RC=%ERRORLEVEL%"
if %RC% neq 0 (
  echo.
  pause
)
exit /b %RC%
