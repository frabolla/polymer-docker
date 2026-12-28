@echo off
REM One-shot installer & launcher for Polymer Docker on Windows 10/11.
REM Can be run from Command Prompt (cmd.exe), Windows Terminal, PowerShell, or Explorer.
setlocal

set "PS_EXE="
for /f "delims=" %%I in ('where powershell.exe 2^>nul') do if not defined PS_EXE set "PS_EXE=%%I"
if not defined PS_EXE if exist "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" set "PS_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not defined PS_EXE for /f "delims=" %%I in ('where pwsh.exe 2^>nul') do if not defined PS_EXE set "PS_EXE=%%I"

if not defined PS_EXE (
  echo PowerShell is required to run the Polymer installer.
  echo What to do: install PowerShell from https://aka.ms/powershell, then run this file again.
  if "%~1"=="" pause
  exit /b 1
)

set "LOCAL_PS1=%~dp0install-Windows.ps1"
if exist "%LOCAL_PS1%" (
  "%PS_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%LOCAL_PS1%" %*
) else (
  "%PS_EXE%" -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12; irm -UseBasicParsing https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-Windows.ps1 | iex"
)

set "RC=%ERRORLEVEL%"
if %RC% neq 0 (
  if "%~1"=="" (
    echo.
    pause
  )
)
exit /b %RC%
