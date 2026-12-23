@echo off
REM Double-click to open the Polymer Docker TUI on Windows 10/11.
setlocal
REM No "call": it would parse the arguments a second time and damage % and ^.
"%~dp0docker\launchers\Start-Polymer-Windows.bat" %*
