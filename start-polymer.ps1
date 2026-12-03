<#
Start Polymer Docker TUI or CLI from PowerShell on Windows 10/11.

Usage:
  .\start-polymer.ps1            Open interactive TUI
  .\start-polymer.ps1 start      Start Docker Desktop, container & browser
  .\start-polymer.ps1 cli help   Show official Polymer CLI help
#>
$TuiScript = Join-Path $PSScriptRoot "docker\launchers\polymer-tui.ps1"
& $TuiScript @args
if ($null -ne $LASTEXITCODE) { exit $LASTEXITCODE }
exit 0
