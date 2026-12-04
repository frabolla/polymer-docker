@echo off
REM Double-click to open the Polymer Docker TUI on Windows 10/11.
setlocal
call "%~dp0docker\launchers\Start-Polymer-Windows.bat" %*
exit /b %ERRORLEVEL%
