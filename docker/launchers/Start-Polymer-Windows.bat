@echo off
REM Double-click or run from Command Prompt / PowerShell to open Polymer Docker on Windows 10/11.
setlocal
REM Full paths first: a bare "where" would also pick a file planted in this folder.
set "PS_EXE="
if exist "%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe" set "PS_EXE=%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe"
if not defined PS_EXE if exist "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" set "PS_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not defined PS_EXE for /f "delims=" %%I in ('where $PATH:pwsh.exe 2^>nul') do if not defined PS_EXE set "PS_EXE=%%I"

REM Looked at once, without expanding the argument inside a quoted comparison.
set "NOARGS=1"
if not [%1]==[] set "NOARGS="

if not defined PS_EXE (
  echo PowerShell is required to run the Polymer launcher.
  if defined NOARGS pause
  exit /b 1
)

"%PS_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0polymer-tui.ps1" %*
set "RC=%ERRORLEVEL%"
if %RC% neq 0 (
  if defined NOARGS (
    echo.
    pause
  )
)
exit /b %RC%
