@echo off
REM Double-click or run from Command Prompt / PowerShell to open Polymer Docker on Windows 10/11.
setlocal
set "PS_EXE="
for /f "delims=" %%I in ('where powershell.exe 2^>nul') do if not defined PS_EXE set "PS_EXE=%%I"
if not defined PS_EXE if exist "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" set "PS_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not defined PS_EXE for /f "delims=" %%I in ('where pwsh.exe 2^>nul') do if not defined PS_EXE set "PS_EXE=%%I"

if not defined PS_EXE (
  echo PowerShell is required to run the Polymer launcher.
  if "%~1"=="" pause
  exit /b 1
)

"%PS_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0polymer-tui.ps1" %*
set "RC=%ERRORLEVEL%"
if %RC% neq 0 (
  if "%~1"=="" (
    echo.
    pause
  )
)
exit /b %RC%
