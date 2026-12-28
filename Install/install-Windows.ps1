<#
One-shot installer & launcher for Polymer Docker on Windows 10/11 (x64 & ARM64).
Automatically detects CPU architecture, downloads the repository, unblocks files,
installs Docker Desktop if missing, builds/starts Polymer, and opens http://localhost:8501.

Usage (PowerShell):
  [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12; irm -UseBasicParsing https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-Windows.ps1 | iex

Usage (Command Prompt / Windows Terminal or PowerShell):
  powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12; irm -UseBasicParsing https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-Windows.ps1 | iex"
#>
$ErrorActionPreference = "Stop"

$RepoUrl = "https://github.com/frabolla/polymer-docker.git"
$ZipUrl  = "https://github.com/frabolla/polymer-docker/archive/refs/heads/master.zip"
$Dest    = if ($env:POLYMER_INSTALL_DIR) { $env:POLYMER_INSTALL_DIR } else { Join-Path $HOME "polymer-docker" }

$Arch = "amd64"
try {
    if ([System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString().ToLower() -eq "arm64") {
        $Arch = "arm64"
    }
} catch {
    if ("$($env:PROCESSOR_ARCHITEW6432) $($env:PROCESSOR_ARCHITECTURE)".ToLower() -match "arm64") {
        $Arch = "arm64"
    }
}

Write-Host "======================================================" -ForegroundColor Cyan
Write-Host "  Polymer Docker - Installer" -ForegroundColor Cyan
Write-Host "  Fork of original Polymer by HYGEOS (github.com/hygeos/polymer)"
Write-Host "  Detected: Windows / $Arch"
Write-Host "  Folder  : $Dest"
Write-Host "======================================================" -ForegroundColor Cyan
Write-Host ""

$ComposeCheck = Join-Path $Dest "docker\docker-compose.yml"
$ReqMb = if ((Test-Path -LiteralPath $Dest) -and (Test-Path -LiteralPath $ComposeCheck)) { 2048 } else { 8704 }
try {
    $Probe = $Dest
    while ($Probe -and -not (Test-Path -LiteralPath $Probe)) {
        $ParentProbe = Split-Path -Parent $Probe
        if (-not $ParentProbe -or $ParentProbe -eq $Probe) { break }
        $Probe = $ParentProbe
    }
    if ($Probe -and (Test-Path -LiteralPath $Probe)) {
        $DriveRoot = [System.IO.Path]::GetPathRoot((Resolve-Path -LiteralPath $Probe).Path)
        if ($DriveRoot) {
            $Di = New-Object System.IO.DriveInfo($DriveRoot)
            if ($Di.IsReady) {
                $FreeMb = [int64][math]::Floor($Di.AvailableFreeSpace / 1MB)
                $FreeGb = [math]::Round($FreeMb / 1024.0, 1)
                $ReqGb  = [math]::Round($ReqMb / 1024.0, 1)
                if ($FreeMb -lt $ReqMb) {
                    if ($env:POLYMER_IGNORE_REQS -eq "1") {
                        Write-Host "WARNING: Low free disk space on ${DriveRoot}: $FreeGb GB available (< $ReqGb GB required); continuing because POLYMER_IGNORE_REQS=1." -ForegroundColor Yellow
                    } else {
                        Write-Host "ERROR: Insufficient free disk space on ${DriveRoot}: $FreeGb GB available, at least $ReqGb GB required." -ForegroundColor Red
                        if (-not [Console]::IsInputRedirected) {
                            $Ans = Read-Host "Continue installation anyway? [y/N]"
                            if ($Ans -notmatch '^(y|yes|s|si)$') {
                                exit 1
                            }
                        } else {
                            throw "Insufficient disk space ($FreeGb GB free < $ReqGb GB required). Set POLYMER_IGNORE_REQS=1 to bypass."
                        }
                    }
                } else {
                    Write-Host "==> Disk space check OK: $FreeGb GB available (>= $ReqGb GB required)" -ForegroundColor Green
                }
            }
        }
    }
} catch {
    if ($_.Exception.Message -like "Insufficient disk space*") { throw }
}

if ((Test-Path -LiteralPath $Dest) -and (Test-Path -LiteralPath $ComposeCheck)) {
    Write-Host "==> Existing installation found in $Dest"
    if ((Test-Path -LiteralPath (Join-Path $Dest ".git")) -and (Get-Command git -ErrorAction SilentlyContinue)) {
        Write-Host "==> Updating via git pull..."
        $ErrorActionPreference = "Continue"
        & git -C $Dest pull --ff-only
        $ErrorActionPreference = "Stop"
        if ($LASTEXITCODE -ne 0) {
            Write-Host "WARNING: the update failed; continuing with the installed version." -ForegroundColor Yellow
            Write-Host "         What to do: check the internet connection. If git reports local changes, save or undo them, then run the installer again." -ForegroundColor Yellow
        }
    }
} else {
    if (Test-Path -LiteralPath $Dest) {
        $existingItems = @(Get-ChildItem -LiteralPath $Dest -Force -ErrorAction SilentlyContinue)
        if ($existingItems.Count -eq 0) {
            Remove-Item -LiteralPath $Dest -Force
        } else {
            throw "$Dest already exists and is not a Polymer Docker installation. Remove/rename it or set POLYMER_INSTALL_DIR."
        }
    }
    if (Get-Command git -ErrorAction SilentlyContinue) {
        Write-Host "==> Cloning repository..."
        # git writes progress to stderr: that must not count as a PowerShell error.
        $ErrorActionPreference = "Continue"
        & git clone $RepoUrl $Dest
        $ErrorActionPreference = "Stop"
        if ($LASTEXITCODE -ne 0) { throw "git clone failed (exit code $LASTEXITCODE). Check the internet connection (and any proxy, VPN or firewall), then run the installer again." }
    } else {
        Write-Host "==> Downloading repository archive..."
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        $TmpZip = Join-Path $env:TEMP "polymer-docker-master.zip"
        $TmpDir = Join-Path $env:TEMP ("polymer-extract-" + [Guid]::NewGuid().ToString("N"))
        $ProgressPreference = "SilentlyContinue"  # the progress bar makes PS 5.1 very slow
        try {
            Invoke-WebRequest -UseBasicParsing -Uri $ZipUrl -OutFile $TmpZip
        } catch {
            throw "The download from GitHub failed: $($_.Exception.Message) Check the internet connection (and any proxy, VPN or firewall), then run the installer again."
        }
        New-Item -ItemType Directory -Path $TmpDir -Force | Out-Null
        Expand-Archive -LiteralPath $TmpZip -DestinationPath $TmpDir -Force
        $Extracted = Get-ChildItem -LiteralPath $TmpDir -Directory | Where-Object {
            Test-Path -LiteralPath (Join-Path $_.FullName "docker\docker-compose.yml")
        } | Select-Object -First 1
        if (-not $Extracted) { throw "The downloaded archive is incomplete (Polymer folder not found). Check the internet connection and the free disk space, then run the installer again." }
        $Parent = Split-Path -Parent $Dest
        if ($Parent -and -not (Test-Path -LiteralPath $Parent)) { New-Item -ItemType Directory -Path $Parent -Force | Out-Null }
        # Move-Item cannot move a folder to another drive (TEMP on C:, Dest on D:).
        Copy-Item -LiteralPath $Extracted.FullName -Destination $Dest -Recurse -Force
        Remove-Item -LiteralPath $TmpZip, $TmpDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

try {
    Get-ChildItem -LiteralPath $Dest -Recurse -File | Unblock-File -ErrorAction SilentlyContinue
} catch {}

$TuiScript = Join-Path $Dest "docker\launchers\polymer-tui.ps1"
$PsExeCmd = Get-Command powershell.exe -ErrorAction SilentlyContinue
$PsExe = if ($PsExeCmd) { $PsExeCmd.Source } else { Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe" }
if (-not (Test-Path -LiteralPath $PsExe)) {
    $PwshCmd = Get-Command pwsh.exe -ErrorAction SilentlyContinue
    if ($PwshCmd) { $PsExe = $PwshCmd.Source }
}
if (-not (Test-Path -LiteralPath $PsExe)) { throw "PowerShell executable not found. Polymer is installed in $Dest : open that folder and double-click start-polymer-Windows.bat." }
& $PsExe -NoProfile -ExecutionPolicy Bypass -File $TuiScript start
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
