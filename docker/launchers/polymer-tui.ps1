<#
Interactive TUI & CLI launcher for Polymer Docker on Windows 10/11.

Fork of the original Polymer algorithm by HYGEOS (https://github.com/hygeos/polymer).
Docker packaging, Web UI & TUI by Francesco Tarini (@frabolla).

Usage:
  start-polymer-Windows.bat / .\start-polymer-Windows.ps1            Open interactive TUI
  start-polymer-Windows.bat / .\start-polymer-Windows.ps1 start      Start Docker Desktop, container & browser
  start-polymer-Windows.bat / .\start-polymer-Windows.ps1 stop       Stop container
  start-polymer-Windows.bat / .\start-polymer-Windows.ps1 restart    Restart container & open browser
  start-polymer-Windows.bat / .\start-polymer-Windows.ps1 rebuild    Rebuild Docker image (--no-cache) & start
  start-polymer-Windows.bat / .\start-polymer-Windows.ps1 check      Verify RAM, disk space for build & Docker status
  start-polymer-Windows.bat / .\start-polymer-Windows.ps1 status     Show live container status & RAM/CPU
  start-polymer-Windows.bat / .\start-polymer-Windows.ps1 logs       Follow container logs
  start-polymer-Windows.bat / .\start-polymer-Windows.ps1 folders    Pick Input/Output folders
  start-polymer-Windows.bat / .\start-polymer-Windows.ps1 cli <cmd>  Run official Polymer CLI in container
  start-polymer-Windows.bat / .\start-polymer-Windows.ps1 about      Show fork notice, credits & licence info
  start-polymer-Windows.bat / .\start-polymer-Windows.ps1 help       Show help
#>
# PowerShell turns "1,2,3" into an array: put the commas back.
$CliArgs = @($args | ForEach-Object { if ($_ -is [System.Array]) { $_ -join "," } else { [string]$_ } })

$ErrorActionPreference = "Continue"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = (Resolve-Path (Join-Path $ScriptDir "..\..")).Path
Set-Location -LiteralPath $RepoRoot

function Get-ConfiguredPort {
    $p = "$($env:POLYMER_PORT)".Trim()
    if (-not $p) {
        $dirsEnv = Join-Path $RepoRoot "data\config\dirs.env"
        if (Test-Path -LiteralPath $dirsEnv) {
            foreach ($ln in (Get-Content -LiteralPath $dirsEnv -Encoding UTF8 -ErrorAction SilentlyContinue)) {
                if ($ln -match '^POLYMER_PORT=(.+)$') {
                    $p = $Matches[1].Trim().Trim('"').Trim("'")
                    break
                }
            }
        }
    }
    if ($p -match '^\d{1,5}$') {
        $num = [int]$p
        if ($num -ge 1024 -and $num -le 65535) { return $num }
    }
    return 8501
}

$Script:Port = Get-ConfiguredPort
$env:POLYMER_PORT = "$($Script:Port)"
$Url = "http://localhost:$($Script:Port)"
$Container = "polymer-gui"
$ShutdownReqFile = Join-Path $RepoRoot "data\config\.polymer_shutdown_request"
$OpenFolderReqFile = Join-Path $RepoRoot "data\config\.polymer_open_folder_request"
$OpenFolderAckFile = Join-Path $RepoRoot "data\config\.polymer_open_folder_ack"
$BuildHashCacheFile = Join-Path $RepoRoot "data\config\.polymer_last_build_hash"
# The ERA5 downloader needs the saved CDS key, which only exists inside this wrapper.
$Script:Era5PyCmd = "import sys, runpy; sys.path.insert(0, '/app'); import credentials as _c; _c.run_with_earthdata(runpy.run_module, 'polymer.v4.ancillary_era5', run_name='__main__', alter_sys=True)"
$BaseImage = "mambaorg/micromamba:1.5-jammy@sha256:210b5453f73baf5dce1f72ec269564c11fa6bcc60fa7f4cc8b883e7e3272c6e4"
$UpstreamRepo = "https://github.com/hygeos/polymer"
$ForkRepo = "https://github.com/frabolla/polymer-docker"
$ReleasesApiUrl = "https://api.github.com/repos/frabolla/polymer-docker/releases/latest"
$UpdateCacheFile = Join-Path $RepoRoot "data\config\.polymer_update_cache.json"
$VersionFile = Join-Path $RepoRoot "VERSION"
$Version = if (Test-Path -LiteralPath $VersionFile) { ([string](Get-Content -LiteralPath $VersionFile -Raw)).Trim() } else { "dev" }
if (-not $Version) { $Version = "dev" }

$Command = ""
$Script:RebuildModeArg = "always"
$Script:SubCliArgs = @()
$Script:LastCliExitCode = 0
$Script:WebShutdownTriggered = $false
$Script:UnknownOption = ""
for ($i = 0; $i -lt $CliArgs.Count; $i++) {
    $tok = [string]$CliArgs[$i]
    $low = $tok.ToLower()
    if (-not $Command) {
        $Command = $tok
        if ($low -eq "cli" -or $low -eq "--cli" -or $low -eq "update" -or $low -eq "--update" -or $low -eq "aggiorna") {
            if ($i + 1 -lt $CliArgs.Count) {
                for ($j = $i + 1; $j -lt $CliArgs.Count; $j++) {
                    $Script:SubCliArgs += [string]$CliArgs[$j]
                }
            }
            break
        }
    } elseif ($low -eq "--no-cache" -and ($Command.ToLower() -eq "rebuild" -or $Command.ToLower() -eq "--rebuild")) {
        $Script:RebuildModeArg = "nocache"
    } elseif (-not $Script:UnknownOption) {
        $Script:UnknownOption = $tok
    }
}

# ------------------------------------------------------------------ UTF-8 & VT100 setup
try {
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    [Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
} catch {}

$Script:UseAnsi = $false
try {
    if (-not [Console]::IsOutputRedirected) {
        $vtType = "PolymerTui.PolymerWinConsole" -as [type]
        if (-not $vtType) {
            $vtType = Add-Type -MemberDefinition @"
[DllImport("kernel32.dll", SetLastError = true)]
public static extern IntPtr GetStdHandle(int nStdHandle);
[DllImport("kernel32.dll", SetLastError = true)]
public static extern bool GetConsoleMode(IntPtr hConsoleHandle, out uint lpMode);
[DllImport("kernel32.dll", SetLastError = true)]
public static extern bool SetConsoleMode(IntPtr hConsoleHandle, uint dwMode);
"@ -Name "PolymerWinConsole" -Namespace "PolymerTui" -PassThru -ErrorAction Stop
        }
        $handle = $vtType::GetStdHandle(-11)
        [uint32]$mode = 0
        if ($vtType::GetConsoleMode($handle, [ref]$mode)) {
            if ($vtType::SetConsoleMode($handle, $mode -bor 0x0004)) {
                $Script:UseAnsi = $true
            }
        }
    }
} catch {
    $Script:UseAnsi = $false
}

$ESC = [char]27
if ($Script:UseAnsi) {
    $C_RESET  = "$ESC[0m"
    $C_BOLD   = "$ESC[1m"
    $C_DIM    = "$ESC[2m"
    $C_TEAL   = "$ESC[36m"
    $C_BTEAL  = "$ESC[1;36m"
    $C_GREEN  = "$ESC[1;32m"
    $C_YELLOW = "$ESC[1;33m"
    $C_RED    = "$ESC[1;31m"
    $C_SEL    = "$ESC[1;97;46m"
} else {
    $C_RESET = "" ; $C_BOLD = "" ; $C_DIM = "" ; $C_TEAL = "" ; $C_BTEAL = ""
    $C_GREEN = "" ; $C_YELLOW = "" ; $C_RED = "" ; $C_SEL = ""
}

# ------------------------------------------------------------------ Language detection
function Detect-SystemLang {
    $raw = $env:POLYMER_TUI_LANG
    if ($raw) {
        if ($raw.ToLower().StartsWith("it")) { return "it" }
        return "en"
    }
    try {
        $two = [System.Globalization.CultureInfo]::CurrentUICulture.TwoLetterISOLanguageName.ToLower()
        if ($two -eq "it") { return "it" }
    } catch {}
    return "en"
}

$Script:UiLang = Detect-SystemLang

function Msg {
    param([string]$En, [string]$It)
    if ($Script:UiLang -eq "it") { return $It }
    return $En
}


function Restore-Cursor {
    if ($Script:UseAnsi) {
        [Console]::Write("$ESC[?25h")
    } else {
        try { [Console]::CursorVisible = $true } catch {}
    }
}

function Hide-Cursor {
    if ($Script:UseAnsi) {
        [Console]::Write("$ESC[?25l")
    } else {
        try { [Console]::CursorVisible = $false } catch {}
    }
}

# False in PowerShell ISE and similar hosts, where reading single keys fails.
function Test-InteractiveConsole {
    if ($Host.Name -eq "Windows PowerShell ISE Host") { return $false }
    try { $null = [Console]::KeyAvailable; return $true } catch { return $false }
}

function Pause-Prompt {
    if ((Test-InteractiveConsole) -and -not [Console]::IsInputRedirected) {
        Write-Host ""
        Write-Host "$C_DIM$(Msg 'Press any key to continue...' 'Premi un tasto per continuare...')$C_RESET" -NoNewline
        $null = [Console]::ReadKey($true)
        Write-Host ""
    }
}

# ------------------------------------------------------------------ Help & About
function Show-Help {
    if ($Script:UiLang -eq "it") {
        Write-Host "${C_BTEAL}Polymer Docker Launcher${C_RESET} ${C_DIM}(v$Version)${C_RESET}"
        Write-Host "${C_YELLOW}[FORK]${C_RESET} Fork non ufficiale dell'originale ${C_BOLD}Polymer${C_RESET} di ${C_BOLD}HYGEOS${C_RESET}"
        Write-Host "  Repo originale : $UpstreamRepo"
        Write-Host "  Pacchetto/UI   : Francesco Tarini (@frabolla) - $ForkRepo"
        Write-Host ""
        Write-Host "${C_BOLD}Uso:${C_RESET} start-polymer-Windows.bat [comando]   (oppure .\start-polymer-Windows.ps1 [comando])"
        Write-Host ""
        Write-Host "${C_BOLD}Comandi:${C_RESET}"
        Write-Host "  ${C_TEAL}start${C_RESET}   | avvia    Avvia Docker Desktop (se chiuso), Polymer e browser"
        Write-Host "  ${C_TEAL}stop${C_RESET}    | ferma    Ferma il container Polymer"
        Write-Host "  ${C_TEAL}restart${C_RESET} | riavvia  Riavvia il container Polymer"
        Write-Host "  ${C_TEAL}rebuild${C_RESET}            Ricostruisce l'immagine Docker (--no-cache opzionale) e riavvia"
        Write-Host "  ${C_TEAL}check${C_RESET}   | verifica Verifica preventiva RAM, spazio disco per rebuild e Docker"
        Write-Host "  ${C_TEAL}status${C_RESET}  | stato    Mostra stato del container e uso RAM/CPU"
        Write-Host "  ${C_TEAL}logs${C_RESET}               Mostra i log del container in tempo reale"
        Write-Host "  ${C_TEAL}folders${C_RESET} | cartelle Sceglie le cartelle Input/Output"
        Write-Host "  ${C_TEAL}update${C_RESET}  | aggiorna Controlla e installa aggiornamenti di Polymer-GUI"
        Write-Host "  ${C_TEAL}cli${C_RESET} <comando>      Esegue i comandi CLI ufficiali di Polymer (cli help)"
        Write-Host "  ${C_TEAL}about${C_RESET}   | crediti  Mostra info sul fork, crediti e licenza"
        Write-Host "  ${C_TEAL}tui${C_RESET}                Apre il pannello interattivo (predefinito)"
        Write-Host "  ${C_TEAL}help${C_RESET}    | -h       Mostra questo aiuto"
    } else {
        Write-Host "${C_BTEAL}Polymer Docker Launcher${C_RESET} ${C_DIM}(v$Version)${C_RESET}"
        Write-Host "${C_YELLOW}[FORK]${C_RESET} Unofficial fork of the original ${C_BOLD}Polymer${C_RESET} by ${C_BOLD}HYGEOS${C_RESET}"
        Write-Host "  Original repo  : $UpstreamRepo"
        Write-Host "  Packaging/UI   : Francesco Tarini (@frabolla) - $ForkRepo"
        Write-Host ""
        Write-Host "${C_BOLD}Usage:${C_RESET} start-polymer-Windows.bat [command]   (or .\start-polymer-Windows.ps1 [command])"
        Write-Host ""
        Write-Host "${C_BOLD}Commands:${C_RESET}"
        Write-Host "  ${C_TEAL}start${C_RESET}              Start Docker Desktop (if stopped), Polymer & browser"
        Write-Host "  ${C_TEAL}stop${C_RESET}               Stop the Polymer container"
        Write-Host "  ${C_TEAL}restart${C_RESET}            Restart the Polymer container"
        Write-Host "  ${C_TEAL}rebuild${C_RESET}            Rebuild the Docker image (optional --no-cache) and restart"
        Write-Host "  ${C_TEAL}check${C_RESET}              Pre-flight check of RAM, disk space for build & Docker"
        Write-Host "  ${C_TEAL}status${C_RESET}             Show container status and live RAM/CPU usage"
        Write-Host "  ${C_TEAL}logs${C_RESET}               Follow container logs in real time"
        Write-Host "  ${C_TEAL}folders${C_RESET}            Choose Input/Output folders"
        Write-Host "  ${C_TEAL}update${C_RESET}             Check and install Polymer-GUI updates (--check)"
        Write-Host "  ${C_TEAL}cli${C_RESET} <cmd>          Run official Polymer CLI in container (cli help for details)"
        Write-Host "  ${C_TEAL}about${C_RESET}              Show fork notice, credits & licence info"
        Write-Host "  ${C_TEAL}tui${C_RESET}                Open interactive TUI (default)"
        Write-Host "  ${C_TEAL}help${C_RESET}    | -h       Show this help"
    }
}

function Do-About {
    Write-Host "${C_BTEAL}Polymer Docker${C_RESET} ${C_DIM}(v$Version)${C_RESET}"
    Write-Host ""
    if ($Script:UiLang -eq "it") {
        Write-Host "${C_YELLOW}[FORK] Questo progetto e' un fork dell'originale Polymer di HYGEOS.${C_RESET}"
        Write-Host "L'algoritmo scientifico Polymer non viene modificato: questo fork aggiunge"
        Write-Host "solo il container Docker, l'interfaccia web e questo launcher TUI per"
        Write-Host "semplificare l'installazione su Windows, macOS e Linux."
        Write-Host ""
        Write-Host "${C_BOLD}Repository:${C_RESET}"
        Write-Host "  * Polymer originale (HYGEOS) : ${C_BTEAL}$UpstreamRepo${C_RESET}"
        Write-Host "  * Questo fork (Docker & UI)  : ${C_TEAL}$ForkRepo${C_RESET}"
        Write-Host ""
        Write-Host "${C_BOLD}Crediti:${C_RESET}"
        Write-Host "  * Algoritmo originale Polymer: ${C_BOLD}HYGEOS${C_RESET} (Francois Steinmetz,"
        Write-Host "    Pierre-Yves Deschamps, Didier Ramon)"
        Write-Host "  * Packaging Docker, Web UI e TUI: ${C_BOLD}Francesco Tarini${C_RESET} (@frabolla)"
        Write-Host ""
        Write-Host "${C_BOLD}Citazioni scientifiche:${C_RESET}"
        Write-Host "  * Steinmetz, Deschamps & Ramon (2011), Opt. Express 19, 9783-9800"
        Write-Host "    https://doi.org/10.1364/OE.19.009783"
        Write-Host "  * Steinmetz & Ramon (2018), Proc. SPIE 10778"
        Write-Host "    https://doi.org/10.1117/12.2500232"
        Write-Host ""
        Write-Host "${C_BOLD}Licenza:${C_RESET}"
        Write-Host "  Polymer e' gratuito solo per uso scientifico/non commerciale e NON puo'"
        Write-Host "  essere ridistribuito (vedi ${C_BOLD}LICENCE.TXT${C_RESET}). Per questo motivo ogni"
        Write-Host "  utente costruisce l'immagine Docker in locale sul proprio computer."
    } else {
        Write-Host "${C_YELLOW}[FORK] This project is a fork of the original Polymer by HYGEOS.${C_RESET}"
        Write-Host "The Polymer scientific algorithm itself is unchanged: this fork adds only"
        Write-Host "the Docker packaging, web interface and this TUI launcher to simplify"
        Write-Host "installation on Windows, macOS and Linux."
        Write-Host ""
        Write-Host "${C_BOLD}Repositories:${C_RESET}"
        Write-Host "  * Original Polymer (HYGEOS)  : ${C_BTEAL}$UpstreamRepo${C_RESET}"
        Write-Host "  * This fork (Docker & UI)    : ${C_TEAL}$ForkRepo${C_RESET}"
        Write-Host ""
        Write-Host "${C_BOLD}Credits:${C_RESET}"
        Write-Host "  * Original Polymer algorithm : ${C_BOLD}HYGEOS${C_RESET} (Francois Steinmetz,"
        Write-Host "    Pierre-Yves Deschamps, Didier Ramon)"
        Write-Host "  * Docker packaging, Web UI & TUI: ${C_BOLD}Francesco Tarini${C_RESET} (@frabolla)"
        Write-Host ""
        Write-Host "${C_BOLD}Scientific citations:${C_RESET}"
        Write-Host "  * Steinmetz, Deschamps & Ramon (2011), Opt. Express 19, 9783-9800"
        Write-Host "    https://doi.org/10.1364/OE.19.009783"
        Write-Host "  * Steinmetz & Ramon (2018), Proc. SPIE 10778"
        Write-Host "    https://doi.org/10.1117/12.2500232"
        Write-Host ""
        Write-Host "${C_BOLD}Licence:${C_RESET}"
        Write-Host "  Polymer is free for scientific/non-commercial use only and must NOT be"
        Write-Host "  redistributed (see ${C_BOLD}LICENCE.TXT${C_RESET}). For this reason each user builds"
        Write-Host "  the Docker image locally on their own computer."
    }
}

# ------------------------------------------------------------------ Docker helpers
function Refresh-SessionPath {
    $machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $user = [Environment]::GetEnvironmentVariable("Path", "User")
    $extra = Join-Path $env:ProgramFiles "Docker\Docker\resources\bin"
    $parts = @($machine, $user, $extra) | Where-Object { $_ }
    $env:Path = ($parts -join ";")
}

function Test-DockerInstalled {
    if (Get-Command docker -ErrorAction SilentlyContinue) { return $true }
    $bin = Join-Path $env:ProgramFiles "Docker\Docker\resources\bin\docker.exe"
    if (Test-Path -LiteralPath $bin) {
        Refresh-SessionPath
        return [bool](Get-Command docker -ErrorAction SilentlyContinue)
    }
    return $false
}

function Get-WindowsArch {
    try {
        $arch = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString().ToLower()
        if ($arch -eq "arm64") { return "arm64" }
        if ($arch -eq "x64") { return "amd64" }
    } catch {}
    $raw = "$($env:PROCESSOR_ARCHITEW6432) $($env:PROCESSOR_ARCHITECTURE)".ToLower()
    if ($raw -match "arm64") { return "arm64" }
    return "amd64"
}

function Get-DockerDesktopUrl {
    $arch = Get-WindowsArch
    return "https://desktop.docker.com/win/main/$arch/Docker%20Desktop%20Installer.exe"
}

function Install-DockerDesktopWindows {
    $arch = Get-WindowsArch
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        Write-Host "${C_TEAL}> $(Msg "Installing Docker Desktop ($arch) via winget..." "Installazione di Docker Desktop ($arch) tramite winget...")${C_RESET}"
        & winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements | Out-Host
        Refresh-SessionPath
        if (Test-DockerInstalled -or (Find-DockerDesktopExe)) {
            Write-Host "${C_GREEN}v $(Msg 'Docker Desktop installed.' 'Docker Desktop installato.')${C_RESET}"
            return $true
        }
    }

    $dlUrl = Get-DockerDesktopUrl
    $tmpExe = Join-Path $env:TEMP "DockerDesktopInstaller.exe"
    Write-Host "${C_TEAL}> $(Msg "Downloading Docker Desktop installer ($arch)..." "Download installer di Docker Desktop ($arch)...")${C_RESET}"
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        $oldProgress = $ProgressPreference
        $ProgressPreference = "SilentlyContinue"  # the progress bar makes PS 5.1 very slow
        try {
            Invoke-WebRequest -UseBasicParsing -Uri $dlUrl -OutFile $tmpExe -ErrorAction Stop
        } finally {
            $ProgressPreference = $oldProgress
        }
    } catch {
        Write-Host "${C_RED}x $(Msg 'Download failed:' 'Download fallito:') $_${C_RESET}"
        return $false
    }

    Write-Host "${C_TEAL}> $(Msg 'Running Docker Desktop installer (approve the Windows UAC prompt)...' 'Avvio installer Docker Desktop (conferma il prompt UAC di Windows)...')${C_RESET}"
    if ((Get-AuthenticodeSignature -LiteralPath $tmpExe).Status -ne "Valid") {
        Write-Host "${C_RED}x $(Msg 'The downloaded installer has no valid signature: not started.' 'L''installer scaricato non ha una firma valida: non viene avviato.')${C_RESET}"
        Remove-Item -LiteralPath $tmpExe -Force -ErrorAction SilentlyContinue
        return $false
    }
    $p = $null
    try {
        $p = Start-Process -FilePath $tmpExe -ArgumentList "install", "--accept-license" -Wait -PassThru -ErrorAction Stop
    } catch {
        Write-Host "${C_RED}x $($_.Exception.Message)${C_RESET}"
    }
    Remove-Item -LiteralPath $tmpExe -Force -ErrorAction SilentlyContinue
    if ($null -eq $p) { return $false }
    Refresh-SessionPath
    if ($p.ExitCode -eq 3010) {
        Write-Host "${C_YELLOW}! $(Msg 'Windows restart is required to finish WSL 2 / Docker setup. Restart your PC and launch Polymer again.' 'Riavvio di Windows necessario per completare WSL 2 / Docker. Riavvia il PC e riapri Polymer.')${C_RESET}"
        return $false
    }
    return ($p.ExitCode -eq 0 -and ((Test-DockerInstalled) -or (Find-DockerDesktopExe)))
}

function Test-DockerCompose {
    $null = & docker compose version 2>$null
    return ($LASTEXITCODE -eq 0)
}

function Test-DockerReady {
    $null = & docker info 2>$null
    return ($LASTEXITCODE -eq 0)
}

function Test-ContainerRunning {
    if (-not (Test-DockerReady)) { return $false }
    $st = (& docker inspect -f "{{.State.Running}}" $Container 2>$null)
    return ($LASTEXITCODE -eq 0 -and ($st -join "").Trim() -eq "true")
}

function Find-DockerDesktopExe {
    $candidates = @()
    if ($env:ProgramFiles) {
        $candidates += (Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe")
    }
    if (${env:ProgramFiles(x86)}) {
        $candidates += (Join-Path ${env:ProgramFiles(x86)} "Docker\Docker\Docker Desktop.exe")
    }
    if ($env:LOCALAPPDATA) {
        $candidates += (Join-Path $env:LOCALAPPDATA "Programs\Docker\Docker\Docker Desktop.exe")
    }
    foreach ($p in $candidates) {
        if ($p -and (Test-Path -LiteralPath $p)) { return $p }
    }
    return $null
}

function Ensure-Docker {
    if (-not (Test-DockerInstalled)) {
        Write-Host "${C_YELLOW}! $(Msg 'Docker Desktop is not installed.' 'Docker Desktop non e'' installato.')${C_RESET}"
        if (-not [Console]::IsInputRedirected) {
            $promptTxt = Msg "Download and install Docker Desktop automatically now? [Y/n]" "Scaricare e installare Docker Desktop automaticamente ora? [S/n]"
            $ans = Read-Host $promptTxt
            if ($ans -eq "" -or $ans -match "^(y|yes|s|si)$") {
                if (Install-DockerDesktopWindows) {
                    if (-not (Test-DockerInstalled)) {
                        Write-Host "${C_YELLOW}! $(Msg 'If Windows enabled WSL 2 for the first time, restart your PC and run Start-Polymer-Windows.bat again.' 'Se Windows ha appena abilitato WSL 2, riavvia il PC e riapri Start-Polymer-Windows.bat.')${C_RESET}"
                        return $false
                    }
                } else {
                    Write-Host "  $(Msg 'Download Docker Desktop:' 'Scarica Docker Desktop:') $(Get-DockerDesktopUrl)"
                    return $false
                }
            } else {
                Write-Host "  $(Msg 'Download Docker Desktop:' 'Scarica Docker Desktop:') $(Get-DockerDesktopUrl)"
                return $false
            }
        } else {
            Write-Host "  $(Msg 'Download Docker Desktop:' 'Scarica Docker Desktop:') $(Get-DockerDesktopUrl)"
            return $false
        }
    }
    if (-not (Test-DockerCompose)) {
        Write-Host "${C_RED}x $(Msg "'docker compose' is not available. Update Docker Desktop." "'docker compose' non disponibile. Aggiorna Docker Desktop.")${C_RESET}"
        return $false
    }
    if (-not (Test-DockerReady)) {
        $exe = Find-DockerDesktopExe
        if ($exe) {
            Write-Host "${C_TEAL}> $(Msg 'Starting Docker Desktop automatically...' 'Avvio automatico di Docker Desktop...')${C_RESET}"
            Start-Process -FilePath $exe | Out-Null
            $spin = @("|", "/", "-", "\")
            $waitTxt = Msg "Waiting for Docker engine..." "Attesa avvio motore Docker..."
            for ($i = 0; $i -lt 90; $i++) {
                if (Test-DockerReady) {
                    Write-Host "`r${C_GREEN}v $(Msg 'Docker Desktop is ready.' 'Docker Desktop pronto.')                    ${C_RESET}"
                    return $true
                }
                Write-Host "`r${C_TEAL}$($spin[$i % 4])${C_RESET} $waitTxt" -NoNewline
                Start-Sleep -Seconds 1
            }
            Write-Host ""
            Write-Host "${C_RED}x $(Msg 'Docker Desktop did not start in time.' 'Docker Desktop non si e'' avviato in tempo.')${C_RESET}"
            Write-Host "  $(Msg 'What to do: open Docker Desktop yourself, wait until it shows ''Engine running'' (accept any window it shows), then start Polymer again. If it stays stuck, restart the computer.' 'Cosa fare: apri tu Docker Desktop, attendi ''Engine running'' (conferma eventuali finestre), poi riavvia Polymer. Se resta bloccato, riavvia il computer.')"
            return $false
        }
        Write-Host "${C_RED}x $(Msg 'Docker daemon is not running. Open Docker Desktop, wait for Engine running, and retry.' 'Il demone Docker non e'' attivo. Apri Docker Desktop, attendi Engine running e riprova.')${C_RESET}"
        return $false
    }
    return $true
}

$Script:ComposeSupportsProgress = $null

function Test-ComposeSupportsProgress {
    if ($null -ne $Script:ComposeSupportsProgress) {
        return $Script:ComposeSupportsProgress
    }
    $null = & docker compose --progress=plain version 2>$null
    if ($LASTEXITCODE -eq 0) {
        $Script:ComposeSupportsProgress = $true
        return $true
    }
    $helpOut = (& docker compose --help 2>$null) -join "`n"
    $Script:ComposeSupportsProgress = ($helpOut -match '(^|\s)--progress(\s|=)')
    return $Script:ComposeSupportsProgress
}

function Get-ComposeArgs {
    $dirs = @(
        "data\input", "data\output", "data\auxdata\static", "data\auxdata\gsw",
        "data\auxdata\masks", "data\ancillary\METEO", "data\ancillary\ERA5", "data\config"
    )
    foreach ($d in $dirs) {
        $full = Join-Path $RepoRoot $d
        if (-not (Test-Path -LiteralPath $full)) {
            New-Item -ItemType Directory -Path $full -Force | Out-Null
        }
    }
    $Script:Port = Get-ConfiguredPort
    $env:POLYMER_PORT = "$($Script:Port)"
    $Script:Url = "http://localhost:$($Script:Port)"
    $Url = $Script:Url
    $env:POLYMER_HOST_DIR = Join-Path $RepoRoot "data"
    $env:POLYMER_GUI_VERSION = if ($Version) { $Version } else { "dev" }
    $hashes = Get-BuildHashes
    $env:POLYMER_DEPS_HASH = $hashes.Deps
    $env:POLYMER_BUILD_HASH = $hashes.Build
    $hostRamMb = Get-HostRamMb
    if ($hostRamMb -gt 0) {
        $env:POLYMER_HOST_RAM_MB = "$hostRamMb"
    }
    # Avoid Docker Compose / BuildKit TTY console probing failures on Windows Terminal / ConPTY
    if (-not $env:BUILDKIT_PROGRESS) { $env:BUILDKIT_PROGRESS = "plain" }
    if (-not $env:COMPOSE_PROGRESS) { $env:COMPOSE_PROGRESS = "plain" }

    $argsList = @()
    if (Test-ComposeSupportsProgress) {
        $argsList += "--progress=$($env:COMPOSE_PROGRESS)"
    }
    $dirsEnv = Join-Path $RepoRoot "data\config\dirs.env"
    if (Test-Path -LiteralPath $dirsEnv) {
        $argsList += @("--env-file", "data/config/dirs.env")
    }
    $argsList += @("-f", "docker/docker-compose.yml")
    return ,$argsList
}

function Prepull-Base {
    $null = & docker image inspect $BaseImage 2>$null
    if ($LASTEXITCODE -eq 0) { return $true }

    Write-Host "${C_TEAL}> $(Msg 'Pulling base image' 'Download immagine base') ($BaseImage)...${C_RESET}"
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        & docker pull $BaseImage | Out-Host
        if ($LASTEXITCODE -eq 0) { return $true }
        Write-Host "${C_YELLOW}! $(Msg "Attempt $attempt failed, retrying in 15 s..." "Tentativo $attempt fallito, riprovo tra 15 s...")${C_RESET}"
        Start-Sleep -Seconds 15
    }
    Write-Host "${C_RED}x $(Msg "Could not download the base image $BaseImage (all attempts failed)." "Impossibile scaricare l'immagine di base $BaseImage (tutti i tentativi falliti).")${C_RESET}"
    Write-Host "  $(Msg 'What to do: check the internet connection, disconnect any VPN or proxy, restart Docker Desktop, then start again. The lines above give the exact cause.' 'Cosa fare: controlla la connessione, disattiva eventuali VPN o proxy, riavvia Docker Desktop, poi riprova. Le righe sopra indicano la causa esatta.')"
    return $false
}

function Open-Browser {
    try { Start-Process $Url | Out-Null } catch {}
}

# What to do when "docker compose up" fails.
function Show-ContainerStartHint {
    Write-Host "  $(Msg "Read the message above. 'port is already allocated': another program uses that port; close it or set POLYMER_PORT=8502." "Leggi il messaggio qui sopra. 'port is already allocated': un altro programma usa quella porta; chiudilo o imposta POLYMER_PORT=8502.")"
    Write-Host "  $(Msg "'mounts denied' or 'file sharing': add your folders in Docker Desktop -> Settings -> Resources -> File sharing." "'mounts denied' o 'file sharing': aggiungi le tue cartelle in Docker Desktop -> Settings -> Resources -> File sharing.")"
    Write-Host "  $(Msg 'Otherwise restart Docker Desktop and try again.' 'Altrimenti riavvia Docker Desktop e riprova.')"
}

function Wait-Healthy {
    $spin = @("|", "/", "-", "\")
    $waitTxt = Msg "Waiting for web interface..." "Attesa interfaccia web..."
    for ($i = 0; $i -lt 90; $i++) {
        $hs = (& docker inspect -f "{{.State.Health.Status}}" $Container 2>$null)
        if ($LASTEXITCODE -eq 0 -and ($hs -join "").Trim() -eq "healthy") {
            Write-Host "`r${C_GREEN}v $(Msg 'Web interface ready at' 'Interfaccia web pronta su') $Url          ${C_RESET}"
            return $true
        }
        try {
            $resp = Invoke-WebRequest -UseBasicParsing -Uri "$Url/api/health" -TimeoutSec 2 -ErrorAction Stop
            if ($resp.StatusCode -eq 200) {
                Write-Host "`r${C_GREEN}v $(Msg 'Web interface ready at' 'Interfaccia web pronta su') $Url          ${C_RESET}"
                return $true
            }
        } catch {}
        $running = (& docker inspect -f "{{.State.Running}}" $Container 2>$null)
        if ($LASTEXITCODE -eq 0 -and ($running -join "").Trim() -eq "false") {
            Write-Host ""
            Write-Host "${C_RED}x $(Msg 'Container exited unexpectedly. Last logs:' 'Il container si e'' arrestato inaspettatamente. Ultimi log:')${C_RESET}"
            & docker logs --tail 25 $Container | Out-Host
            Write-Host "  $(Msg 'What to do: read the ERROR lines above. Then try ''restart''; if it happens again, use ''rebuild'' (your data folder is kept).' 'Cosa fare: leggi le righe ERROR qui sopra. Poi prova ''restart''; se succede ancora usa ''rebuild'' (la cartella data resta intatta).')"
            return $false
        }
        Write-Host "`r${C_TEAL}$($spin[$i % 4])${C_RESET} $waitTxt" -NoNewline
        Start-Sleep -Seconds 1
    }
    Write-Host ""
    Write-Host "${C_YELLOW}! $(Msg "The web interface did not answer in time; opening $Url anyway." "L'interfaccia web non ha risposto in tempo; apro comunque $Url.")${C_RESET}"
    Write-Host "  $(Msg 'If the page does not load, wait a minute and reload it; then check ''logs'' for errors, or use ''restart''.' 'Se la pagina non si apre, attendi un minuto e ricaricala; poi guarda ''logs'' per gli errori, oppure usa ''restart''.')"
    return $true
}

$Script:MinReqRamMb = 7400
$Script:RecReqRamMb = 15000
$Script:MinBuildNocacheMb = 8704
$Script:MinBuildFullMb = 8192
$Script:MinBuildCachedMb = 6144
$Script:MinBuildLightMb = 1536
$Script:MinRuntimeDataMb = 512
$Script:WarnRuntimeDataMb = 2048

function Remove-CarriageReturnBytes {
    param([byte[]]$Bytes)
    # The leading comma keeps PowerShell from unrolling the array into the pipeline.
    if (-not $Bytes -or $Bytes.Length -eq 0) { return ,([byte[]]@()) }
    # Latin-1 maps every byte to one character: a fast way to drop the CR bytes.
    $latin1 = [System.Text.Encoding]::GetEncoding(28591)
    return ,($latin1.GetBytes($latin1.GetString($Bytes).Replace("`r", "")))
}

function Add-FileToHashStream {
    param(
        [System.IO.MemoryStream]$Stream,
        [string]$RelPosix,
        [string]$FullPath
    )
    $hdr = [System.Text.Encoding]::UTF8.GetBytes("$RelPosix`n")
    $Stream.Write($hdr, 0, $hdr.Length)
    $raw = [System.IO.File]::ReadAllBytes($FullPath)
    $clean = Remove-CarriageReturnBytes $raw
    if ($clean.Length -gt 0) {
        $Stream.Write($clean, 0, $clean.Length)
    }
    $Stream.WriteByte(10)
}

function Test-SkipBuildHashFile {
    param([string]$RelPosix, [bool]$IsDeps)
    $parts = $RelPosix -split '/'
    foreach ($pt in $parts) {
        if ($pt -eq "__pycache__" -or $pt.StartsWith(".")) { return $true }
    }
    if ($RelPosix.EndsWith(".pyc") -or $RelPosix.EndsWith(".pyo")) { return $true }
    if ($IsDeps -and ($RelPosix.EndsWith(".so") -or $RelPosix.EndsWith(".pyd") -or $RelPosix.EndsWith(".o") -or $RelPosix.EndsWith(".c.tmp"))) {
        return $true
    }
    return $false
}

function Get-Sha256Hex16 {
    param([byte[]]$Data)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $hash = $sha.ComputeHash($Data)
        $sb = New-Object System.Text.StringBuilder 16
        for ($i = 0; $i -lt 8; $i++) {
            $null = $sb.Append($hash[$i].ToString("x2"))
        }
        return $sb.ToString()
    } finally {
        $sha.Dispose()
    }
}

function Get-BuildHashes {
    $dfPath = Join-Path $RepoRoot "docker\Dockerfile"
    if (-not (Test-Path -LiteralPath $dfPath)) {
        return @{ Deps = "unknown"; Build = "unknown" }
    }
    try {
        $dfClean = Remove-CarriageReturnBytes ([System.IO.File]::ReadAllBytes($dfPath))
        $dfText = [System.Text.Encoding]::UTF8.GetString($dfClean)
        $rawLines = $dfText -split "`n"
        $headSb = New-Object System.Text.StringBuilder
        $tailSb = New-Object System.Text.StringBuilder
        $state = "head"
        for ($idx = 0; $idx -lt $rawLines.Count; $idx++) {
            $isLastEmpty = ($idx -eq ($rawLines.Count - 1) -and $rawLines[$idx] -eq "" -and $dfText.EndsWith("`n"))
            if ($isLastEmpty) { break }
            $ln = $rawLines[$idx]
            $suffix = if ($idx -lt ($rawLines.Count - 1) -or $dfText.EndsWith("`n")) { "`n" } else { "" }
            if ($ln.StartsWith("ARG POLYMER_GUI_VERSION")) {
                $state = "tail"
            }
            if ($state -eq "head") {
                $null = $headSb.Append($ln).Append($suffix)
            } else {
                $null = $tailSb.Append($ln).Append($suffix)
            }
        }

        $repoPrefix = $RepoRoot.Replace("\", "/").TrimEnd("/") + "/"
        $msDeps = New-Object System.IO.MemoryStream
        $hHdr = [System.Text.Encoding]::UTF8.GetBytes("docker/Dockerfile:head`n" + $headSb.ToString() + "`n")
        $msDeps.Write($hHdr, 0, $hHdr.Length)
        foreach ($rel in @("docker/environment.amd64.yml", "docker/environment.arm64.yml", "meson.build", "makefile", "pyproject.toml")) {
            $fp = Join-Path $RepoRoot ($rel.Replace("/", "\"))
            if (Test-Path -LiteralPath $fp -PathType Leaf) {
                Add-FileToHashStream $msDeps $rel $fp
            }
        }
        foreach ($dirName in @("polymer", "tools")) {
            $dp = Join-Path $RepoRoot $dirName
            if (Test-Path -LiteralPath $dp -PathType Container) {
                $rels = New-Object System.Collections.Generic.List[string]
                Get-ChildItem -LiteralPath $dp -Recurse -File -Force -ErrorAction SilentlyContinue | ForEach-Object {
                    $normFull = $_.FullName.Replace("\", "/")
                    if ($normFull.StartsWith($repoPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
                        $rels.Add($normFull.Substring($repoPrefix.Length))
                    }
                }
                $rels.Sort([System.StringComparer]::Ordinal)
                foreach ($rel in $rels) {
                    if (-not (Test-SkipBuildHashFile $rel $true)) {
                        Add-FileToHashStream $msDeps $rel (Join-Path $RepoRoot ($rel.Replace("/", "\")))
                    }
                }
            }
        }
        $depsHash = Get-Sha256Hex16 ($msDeps.ToArray())
        $msDeps.Dispose()

        $msBuild = New-Object System.IO.MemoryStream
        $bHdr = [System.Text.Encoding]::UTF8.GetBytes("deps:$depsHash`ndocker/Dockerfile:tail`n" + $tailSb.ToString() + "`n")
        $msBuild.Write($bHdr, 0, $bHdr.Length)
        foreach ($rel in @("VERSION", "LICENCE.TXT", "docker/entrypoint.sh")) {
            $fp = Join-Path $RepoRoot ($rel.Replace("/", "\"))
            if (Test-Path -LiteralPath $fp -PathType Leaf) {
                Add-FileToHashStream $msBuild $rel $fp
            }
        }
        $appDp = Join-Path $RepoRoot "docker\app"
        if (Test-Path -LiteralPath $appDp -PathType Container) {
            $rels = New-Object System.Collections.Generic.List[string]
            Get-ChildItem -LiteralPath $appDp -Recurse -File -Force -ErrorAction SilentlyContinue | ForEach-Object {
                $normFull = $_.FullName.Replace("\", "/")
                if ($normFull.StartsWith($repoPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
                    $rels.Add($normFull.Substring($repoPrefix.Length))
                }
            }
            $rels.Sort([System.StringComparer]::Ordinal)
            foreach ($rel in $rels) {
                if (-not (Test-SkipBuildHashFile $rel $false)) {
                    Add-FileToHashStream $msBuild $rel (Join-Path $RepoRoot ($rel.Replace("/", "\")))
                }
            }
        }
        $buildHash = Get-Sha256Hex16 ($msBuild.ToArray())
        $msBuild.Dispose()
        return @{ Deps = $depsHash; Build = $buildHash }
    } catch {
        return @{ Deps = "unknown"; Build = "unknown" }
    }
}

function Save-LastBuildHash {
    $hashes = Get-BuildHashes
    if ($hashes.Build -and $hashes.Build -ne "unknown") {
        $cfgDir = Join-Path $RepoRoot "data\config"
        if (-not (Test-Path -LiteralPath $cfgDir)) { New-Item -ItemType Directory -Path $cfgDir -Force | Out-Null }
        $txt = "DEPS_HASH=$($hashes.Deps)`nBUILD_HASH=$($hashes.Build)`nVERSION=$Version`n"
        try {
            [System.IO.File]::WriteAllText($BuildHashCacheFile, $txt, [System.Text.UTF8Encoding]::new($false))
        } catch {}
    }
}

function Get-RequiredBuildSpaceMb {
    param([string]$Mode = "none")
    switch ($Mode) {
        "forced_nocache" { return $Script:MinBuildNocacheMb }
        "missing"        { return $Script:MinBuildFullMb }
        "full"           { return $Script:MinBuildFullMb }
        "forced"         { return $Script:MinBuildCachedMb }
        "light"          { return $Script:MinBuildLightMb }
        default          { return 0 }
    }
}

function Get-RebuildReasonText {
    param([string]$Mode)
    switch ($Mode) {
        "missing"        { return (Msg "initial Docker image build" "prima costruzione dell'immagine Docker") }
        "full"           { return (Msg "dependency / environment rebuild" "rebuild delle dipendenze / ambiente") }
        "forced"         { return (Msg "requested image rebuild" "ricostruzione immagine richiesta") }
        "forced_nocache" { return (Msg "clean rebuild (--no-cache)" "ricostruzione completa (--no-cache)") }
        "light"          { return (Msg "Polymer-GUI app layer update" "aggiornamento layer applicazione Polymer-GUI") }
        default          { return (Msg "startup" "avvio") }
    }
}

function Get-PathFreeSpaceMb {
    param([string]$TargetPath)
    if (-not $TargetPath) { $TargetPath = $RepoRoot }
    try {
        $full = $TargetPath
        while ($full -and -not (Test-Path -LiteralPath $full)) {
            $parent = Split-Path -Parent $full
            if (-not $parent -or $parent -eq $full) { break }
            $full = $parent
        }
        if (-not $full -or -not (Test-Path -LiteralPath $full)) { $full = $RepoRoot }
        $driveRoot = [System.IO.Path]::GetPathRoot((Resolve-Path -LiteralPath $full).Path)
        if ($driveRoot) {
            $di = New-Object System.IO.DriveInfo($driveRoot)
            if ($di.IsReady) {
                return [int64][math]::Floor($di.AvailableFreeSpace / 1MB)
            }
        }
    } catch {}
    return -1
}

function Get-DockerHostStoragePath {
    if ($env:LOCALAPPDATA) {
        $wslDocker = Join-Path $env:LOCALAPPDATA "Docker"
        if (Test-Path -LiteralPath $wslDocker) { return $wslDocker }
        return $env:LOCALAPPDATA
    }
    if ($env:ProgramData) {
        $pdDocker = Join-Path $env:ProgramData "Docker"
        if (Test-Path -LiteralPath $pdDocker) { return $pdDocker }
    }
    return $RepoRoot
}

function Get-DockerHostFreeMb {
    return (Get-PathFreeSpaceMb (Get-DockerHostStoragePath))
}

function Get-DataFreeMb {
    return (Get-PathFreeSpaceMb (Join-Path $RepoRoot "data"))
}

function Get-DockerVmFreeMb {
    if (-not (Test-DockerReady)) { return -1 }
    $probeImg = ""
    $null = & docker image inspect "polymer-gui:local" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $probeImg = "polymer-gui:local"
    } else {
        $null = & docker image inspect $BaseImage 2>$null
        if ($LASTEXITCODE -eq 0) {
            $probeImg = $BaseImage
        }
    }
    if (-not $probeImg) { return -1 }
    try {
        $dfOut = (& docker run --rm --entrypoint df $probeImg -Pk / 2>$null)
        if ($LASTEXITCODE -eq 0 -and $dfOut.Count -ge 2) {
            $cols = ($dfOut[1].Trim() -split '\s+')
            if ($cols.Count -ge 4 -and $cols[3] -match '^\d+$') {
                return [int64][math]::Floor(([int64]$cols[3]) / 1024)
            }
        }
    } catch {}
    return -1
}

function Invoke-DockerBuildSpacePrune {
    param([string]$Mode = "full")
    if (-not (Test-DockerReady)) { return }
    & docker image prune -f 2>$null | Out-Null
    if ($Mode -eq "light") {
        & docker builder prune -f --filter "until=24h" 2>$null | Out-Null
    } else {
        # Unused cache only (no -a): "-af" would also wipe the build cache of every
        # other Docker project on this computer.
        & docker builder prune -f 2>$null | Out-Null
    }
}

function Remove-PolymerDockerBuilds {
    param([string[]]$ComposeArgs)
    if (-not (Test-DockerReady)) { return }

    Write-Host "${C_TEAL}> $(Msg 'Removing existing Polymer Docker builds to free disk space...' 'Eliminazione build Docker esistenti di Polymer per liberare spazio...')${C_RESET}"

    $imgIds = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    $rawImgs = (& docker image ls -a --format "{{.ID}}|{{.Repository}}" 2>$null)
    if ($LASTEXITCODE -eq 0 -and $rawImgs) {
        foreach ($line in $rawImgs) {
            $parts = "$line" -split '\|', 2
            if ($parts.Count -eq 2) {
                $repo = $parts[1].Trim()
                if ($repo -eq "polymer-gui" -or $repo -like "*/polymer-gui") {
                    $iid = $parts[0].Trim()
                    if ($iid) { $null = $imgIds.Add($iid) }
                }
            }
        }
    }
    foreach ($lbl in @("org.polymer.build_hash", "org.polymer.deps_hash")) {
        $lblImgs = (& docker image ls -aq --filter "label=$lbl" 2>$null)
        if ($LASTEXITCODE -eq 0 -and $lblImgs) {
            foreach ($iid in $lblImgs) {
                $t = "$iid".Trim()
                if ($t) { $null = $imgIds.Add($t) }
            }
        }
    }

    # Tear down Compose stack without -v so named volumes (polymer_secrets) are preserved.
    & docker compose @ComposeArgs down --remove-orphans 2>$null | Out-Null

    $contIds = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($flt in @("name=^/?$Container$", "label=com.docker.compose.project=polymer", "ancestor=polymer-gui:local")) {
        $cOut = (& docker ps -aq --filter $flt 2>$null)
        if ($LASTEXITCODE -eq 0 -and $cOut) {
            foreach ($cid in $cOut) {
                $t = "$cid".Trim()
                if ($t) { $null = $contIds.Add($t) }
            }
        }
    }
    foreach ($iid in $imgIds) {
        $cOut = (& docker ps -aq --filter "ancestor=$iid" 2>$null)
        if ($LASTEXITCODE -eq 0 -and $cOut) {
            foreach ($cid in $cOut) {
                $t = "$cid".Trim()
                if ($t) { $null = $contIds.Add($t) }
            }
        }
    }
    if ($contIds.Count -gt 0) {
        $cArr = @($contIds)
        & docker rm -f @cArr 2>$null | Out-Null
    }

    $null = & docker image inspect "polymer-gui:local" 2>$null
    if ($LASTEXITCODE -eq 0) {
        & docker image rm -f "polymer-gui:local" 2>$null | Out-Null
    }
    foreach ($iid in $imgIds) {
        $null = & docker image inspect $iid 2>$null
        if ($LASTEXITCODE -eq 0) {
            & docker image rm -f $iid 2>$null | Out-Null
        }
    }
    & docker image prune -f 2>$null | Out-Null

    # -a is needed to get the space back, but Docker cannot limit it to one project.
    Write-Host "${C_YELLOW}! $(Msg 'This also empties the Docker build cache of other projects on this computer (they will just rebuild more slowly).' 'Questo svuota anche la cache di compilazione Docker degli altri progetti su questo computer (le loro prossime build saranno solo piu lente).')${C_RESET}"
    $pruneOut = (& docker builder prune -af 2>$null)
    $reclaimed = ""
    if ($LASTEXITCODE -eq 0 -and $pruneOut) {
        foreach ($ln in $pruneOut) {
            if ("$ln" -match '^Total(?:\s+reclaimed\s+space)?:\s*(.+)$') {
                $reclaimed = $Matches[1].Trim()
            }
        }
    }

    if (Test-Path -LiteralPath $BuildHashCacheFile) {
        Remove-Item -LiteralPath $BuildHashCacheFile -Force -ErrorAction SilentlyContinue
    }

    if ($reclaimed -and $reclaimed -notmatch '^0(\.0+)?\s*B$') {
        Write-Host "${C_GREEN}v $(Msg "Polymer Docker builds & cache removed (reclaimed $reclaimed)." "Build e cache Docker di Polymer eliminate (liberati $reclaimed).")${C_RESET}"
    } else {
        Write-Host "${C_GREEN}v $(Msg 'Polymer Docker builds & cache removed.' 'Build e cache Docker di Polymer eliminate.')${C_RESET}"
    }
}

function Get-AnticipatedRebuildBeforeDocker {
    param([string]$ForceBuild = "auto")
    if ($ForceBuild -in @("missing", "full", "light", "forced", "forced_nocache", "none")) {
        return $ForceBuild
    }
    if ($ForceBuild -in @("nocache", "clean")) { return "forced_nocache" }
    $hashes = Get-BuildHashes
    if ($ForceBuild -eq "always") {
        if (Test-Path -LiteralPath $BuildHashCacheFile) {
            foreach ($ln in (Get-Content -LiteralPath $BuildHashCacheFile -ErrorAction SilentlyContinue)) {
                if ($ln -match '^DEPS_HASH=(.+)$') {
                    $sd = $Matches[1].Trim()
                    if ($sd -and $sd -ne "unknown" -and $sd -eq $hashes.Deps) { return "forced" }
                }
            }
        }
        return "full"
    }

    if ((Test-DockerInstalled) -and (Test-DockerReady)) {
        return (Get-RebuildMode $ForceBuild)
    }

    if (Test-Path -LiteralPath $BuildHashCacheFile) {
        $savedDeps = ""
        $savedBuild = ""
        foreach ($ln in (Get-Content -LiteralPath $BuildHashCacheFile -ErrorAction SilentlyContinue)) {
            if ($ln -match '^DEPS_HASH=(.+)$') { $savedDeps = $Matches[1].Trim() }
            elseif ($ln -match '^BUILD_HASH=(.+)$') { $savedBuild = $Matches[1].Trim() }
        }
        if ($savedBuild -and $savedBuild -ne "unknown" -and $savedBuild -eq $hashes.Build) { return "none" }
        if ($savedDeps -and $savedDeps -ne "unknown" -and $savedDeps -eq $hashes.Deps) { return "light" }
        return "full"
    }

    $licFile = Join-Path $RepoRoot "data\config\.polymer_licence_accepted"
    if (-not (Test-Path -LiteralPath $licFile)) { return "missing" }
    return "none"
}

function Get-RebuildMode {
    param([string]$ForceBuild = "auto")
    if ($ForceBuild -in @("missing", "full", "light", "forced", "forced_nocache", "none")) {
        return $ForceBuild
    }
    if ($ForceBuild -in @("nocache", "clean")) { return "forced_nocache" }

    $null = & docker image inspect "polymer-gui:local" 2>$null
    if ($LASTEXITCODE -ne 0) { return "missing" }

    $hashes = Get-BuildHashes
    $imgDeps = ""
    $imgBuild = ""
    $labelsJson = ((& docker image inspect -f '{{json .Config.Labels}}' "polymer-gui:local" 2>$null) -join "").Trim()
    if ($LASTEXITCODE -eq 0 -and $labelsJson -and $labelsJson -ne "null") {
        try {
            $lblObj = $labelsJson | ConvertFrom-Json
            if ($null -ne $lblObj) {
                if ($lblObj.PSObject.Properties.Name -contains "org.polymer.deps_hash") {
                    $imgDeps = ([string]$lblObj.'org.polymer.deps_hash').Trim()
                }
                if ($lblObj.PSObject.Properties.Name -contains "org.polymer.build_hash") {
                    $imgBuild = ([string]$lblObj.'org.polymer.build_hash').Trim()
                }
            }
        } catch {}
    }
    if ($imgDeps -like "<no*" -or $imgDeps -eq "unknown") { $imgDeps = "" }
    if ($imgBuild -like "<no*" -or $imgBuild -eq "unknown") { $imgBuild = "" }

    if ($ForceBuild -eq "always") {
        if ($imgDeps -and $hashes.Deps -ne "unknown" -and $imgDeps -eq $hashes.Deps) {
            return "forced"
        }
        $imgCreated = ((& docker image inspect -f "{{.Created}}" "polymer-gui:local" 2>$null) -join "").Trim()
        if (-not $imgCreated) { return "forced" }
        return "full"
    }

    if ($imgBuild -and $hashes.Build -ne "unknown") {
        if ($imgBuild -eq $hashes.Build) { return "none" }
        if ($imgDeps -and $imgDeps -eq $hashes.Deps) { return "light" }
        return "full"
    }

    # Legacy image without hash labels: compare Created timestamp and POLYMER_GUI_VERSION
    $imgCreated = ((& docker image inspect -f "{{.Created}}" "polymer-gui:local" 2>$null) -join "").Trim()
    if (-not $imgCreated) { return "none" }
    try {
        $createdUtc = [DateTime]::Parse($imgCreated, [System.Globalization.CultureInfo]::InvariantCulture, [System.Globalization.DateTimeStyles]::AdjustToUniversal)
        $envRaw = (& docker image inspect -f "{{range .Config.Env}}{{println .}}{{end}}" "polymer-gui:local" 2>$null)
        $imgVer = ""
        foreach ($el in $envRaw) {
            if ($el -match '^POLYMER_GUI_VERSION=(.*)$') {
                $imgVer = $Matches[1].Trim()
                break
            }
        }
        $depsPaths = @(
            (Join-Path $RepoRoot "docker\Dockerfile"),
            (Join-Path $RepoRoot "docker\environment.amd64.yml"),
            (Join-Path $RepoRoot "docker\environment.arm64.yml"),
            (Join-Path $RepoRoot "meson.build"),
            (Join-Path $RepoRoot "makefile"),
            (Join-Path $RepoRoot "pyproject.toml")
        )
        foreach ($d in @("polymer", "tools")) {
            $dp = Join-Path $RepoRoot $d
            if (Test-Path -LiteralPath $dp) {
                Get-ChildItem -LiteralPath $dp -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object {
                    if ($_.FullName -notmatch '__pycache__|\.(pyc|pyo|so|pyd|o)$') {
                        $depsPaths += $_.FullName
                    }
                }
            }
        }
        foreach ($p in $depsPaths) {
            if (Test-Path -LiteralPath $p -PathType Leaf) {
                if ((Get-Item -LiteralPath $p).LastWriteTimeUtc -gt $createdUtc.AddSeconds(2)) {
                    return "full"
                }
            }
        }
        if ($imgVer -and $Version -and $imgVer -ne $Version) { return "light" }
        $appPaths = @(
            (Join-Path $RepoRoot "VERSION"),
            (Join-Path $RepoRoot "LICENCE.TXT"),
            (Join-Path $RepoRoot "docker\entrypoint.sh")
        )
        $appDp = Join-Path $RepoRoot "docker\app"
        if (Test-Path -LiteralPath $appDp) {
            Get-ChildItem -LiteralPath $appDp -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object {
                if ($_.FullName -notmatch '__pycache__|\.(pyc|pyo)$') {
                    $appPaths += $_.FullName
                }
            }
        }
        foreach ($p in $appPaths) {
            if (Test-Path -LiteralPath $p -PathType Leaf) {
                if ((Get-Item -LiteralPath $p).LastWriteTimeUtc -gt $createdUtc.AddSeconds(2)) {
                    return "light"
                }
            }
        }
    } catch {}
    return "none"
}

function Get-HostRamMb {
    if ("$($env:POLYMER_HOST_RAM_MB)" -match '^[1-9]\d{0,8}$') {
        return [int]$env:POLYMER_HOST_RAM_MB
    }
    try {
        $cs = Get-CimInstance -ClassName Win32_ComputerSystem -ErrorAction Stop
        if ($cs -and $cs.TotalPhysicalMemory -gt 0) {
            return [int][math]::Floor($cs.TotalPhysicalMemory / 1MB)
        }
    } catch {}
    try {
        Add-Type -AssemblyName Microsoft.VisualBasic -ErrorAction Stop
        $ci = New-Object Microsoft.VisualBasic.Devices.ComputerInfo
        if ($ci.TotalPhysicalMemory -gt 0) {
            return [int][math]::Floor($ci.TotalPhysicalMemory / 1MB)
        }
    } catch {}
    return 0
}

function Get-DockerRamMb {
    try {
        $raw = ((& docker info --format "{{.MemTotal}}" 2>$null) -join "").Trim()
        if ($LASTEXITCODE -eq 0 -and $raw -match '^\d+$') {
            $bytes = [int64]$raw
            if ($bytes -gt 0) { return [int][math]::Floor($bytes / 1MB) }
        }
    } catch {}
    return 0
}

function Confirm-LowRequirement {
    param([string]$PromptEn, [string]$PromptIt)
    if ($env:POLYMER_IGNORE_REQS -eq "1") { return $true }
    if (-not [Console]::IsInputRedirected) {
        $ans = Read-Host (Msg "$PromptEn [y/N]" "$PromptIt [s/N]")
        return ($ans -match '^(y|yes|s|si)$')
    }
    Write-Host "  $(Msg 'Set POLYMER_IGNORE_REQS=1 to bypass this check in non-interactive mode.' 'Imposta POLYMER_IGNORE_REQS=1 per ignorare il controllo in modalita non interattiva.')" -ForegroundColor Yellow
    return $false
}

function Test-HostDiskSpace {
    param([string]$Mode = "none")
    $reqMb = Get-RequiredBuildSpaceMb $Mode

    $dataFreeMb = Get-DataFreeMb
    if ($dataFreeMb -ge 0) {
        $dataFreeGb = [math]::Round($dataFreeMb / 1024.0, 1)
        $dataDir = Join-Path $RepoRoot "data"
        if ($dataFreeMb -lt $Script:MinRuntimeDataMb) {
            Write-Host "${C_RED}x $(Msg "Critically low disk space in ${dataDir}: only $dataFreeGb GB free (>= 0.5 GB required)." "Spazio disco critico in ${dataDir}: solo $dataFreeGb GB liberi (richiesti >= 0.5 GB).")${C_RESET}"
            if (-not (Confirm-LowRequirement "Continue with critically low data disk space?" "Continuare con spazio disco dati insufficiente?")) {
                return $false
            }
        } elseif ($dataFreeMb -lt $Script:WarnRuntimeDataMb) {
            Write-Host "${C_YELLOW}! $(Msg "Low free disk space on host ($dataFreeGb GB in $dataDir)." "Poco spazio libero su disco host ($dataFreeGb GB in $dataDir).")${C_RESET}"
        }
    }

    if ($reqMb -gt 0) {
        $hostFreeMb = Get-DockerHostFreeMb
        if ($hostFreeMb -ge 0) {
            $reqGb = [math]::Round($reqMb / 1024.0, 1)
            $reason = Get-RebuildReasonText $Mode
            if ($hostFreeMb -lt $reqMb -and (Test-DockerInstalled) -and (Test-DockerReady)) {
                $curGb = [math]::Round($hostFreeMb / 1024.0, 1)
                Write-Host "${C_YELLOW}! $(Msg "Host disk has $curGb GB free ($reqGb GB needed for $reason); pruning unused Docker cache..." "Il disco host ha $curGb GB liberi (servono $reqGb GB per $reason); pulizia cache Docker inutilizzata...")${C_RESET}"
                Invoke-DockerBuildSpacePrune $Mode
                $hostFreeMb = Get-DockerHostFreeMb
            }
            $hostFreeGb = [math]::Round($hostFreeMb / 1024.0, 1)
            $hostPath = Get-DockerHostStoragePath
            if ($hostFreeMb -lt $reqMb) {
                Write-Host "${C_RED}x $(Msg "Insufficient host disk space for ${reason}: $hostFreeGb GB free on $hostPath, at least $reqGb GB required." "Spazio su disco insufficiente sul computer per ${reason}: $hostFreeGb GB liberi su $hostPath, richiesti almeno $reqGb GB.")${C_RESET}"
                Write-Host "  $(Msg "Free disk space on your computer before starting the build. 'docker system prune' also helps, but it deletes unused data of other Docker projects too." "Libera spazio sul disco del computer prima di avviare la build. Anche 'docker system prune' aiuta, ma cancella pure i dati non usati di altri progetti Docker.")"
                if (-not (Confirm-LowRequirement "Proceed with build anyway despite insufficient host disk space?" "Procedere comunque con la build nonostante lo spazio su disco insufficiente?")) {
                    return $false
                }
            } else {
                Write-Host "${C_GREEN}v $(Msg "Host disk space for ${reason}: $hostFreeGb GB free (>= $reqGb GB required)" "Spazio disco host per ${reason}: $hostFreeGb GB liberi (>= $reqGb GB richiesti)")${C_RESET}"
            }
        }
    }
    return $true
}

function Test-HostRequirements {
    param([string]$BuildMode = "none")
    $hostMb = Get-HostRamMb
    if ($hostMb -gt 0) {
        $hostGb = [math]::Round($hostMb / 1024.0, 1)
        if ($hostMb -lt $Script:MinReqRamMb) {
            Write-Host "${C_RED}x $(Msg "Host RAM is $hostGb GB -- Polymer requires at least 8 GB of RAM (16+ GB recommended)." "La RAM del computer e'' $hostGb GB -- Polymer richiede almeno 8 GB di RAM (16+ GB consigliati).")${C_RESET}"
            if (-not (Confirm-LowRequirement "Continue anyway (processing will likely fail)?" "Continuare comunque (l'elaborazione potrebbe fallire)?")) {
                return $false
            }
        } elseif ($hostMb -lt $Script:RecReqRamMb) {
            Write-Host "${C_YELLOW}* $(Msg "Host RAM: $hostGb GB (8 GB minimum met; 16+ GB recommended for large scenes)." "RAM del computer: $hostGb GB (minimo 8 GB soddisfatto; 16+ GB consigliati per scene grandi).")${C_RESET}"
        } else {
            Write-Host "${C_GREEN}v $(Msg "Host RAM: $hostGb GB" "RAM del computer: $hostGb GB")${C_RESET}"
        }
    }
    if ($BuildMode -ne "none") {
        if (-not (Test-HostDiskSpace $BuildMode)) { return $false }
    }
    return $true
}

function Test-DockerBuildSpace {
    param(
        [string]$Mode = "none",
        [switch]$SkipHostDisk
    )
    $reqMb = Get-RequiredBuildSpaceMb $Mode
    if ($reqMb -le 0) { return $true }

    if (-not $SkipHostDisk) {
        if (-not (Test-HostDiskSpace $Mode)) { return $false }
    }

    $vmFreeMb = Get-DockerVmFreeMb
    if ($vmFreeMb -lt 0) { return $true }

    $pruneThresh = $reqMb + 1024
    $reqGb = [math]::Round($reqMb / 1024.0, 1)
    $reason = Get-RebuildReasonText $Mode

    if ($vmFreeMb -lt $pruneThresh) {
        $curVmGb = [math]::Round($vmFreeMb / 1024.0, 1)
        Write-Host "${C_YELLOW}! $(Msg "Low free space inside Docker storage ($curVmGb GB); pruning unused build cache before building..." "Poco spazio libero nello storage Docker ($curVmGb GB); pulizia cache di build inutilizzata prima di iniziare...")${C_RESET}"
        Invoke-DockerBuildSpacePrune $Mode
        $recheck = Get-DockerVmFreeMb
        if ($recheck -ge 0) { $vmFreeMb = $recheck }
    }

    $vmFreeGb = [math]::Round($vmFreeMb / 1024.0, 1)
    if ($vmFreeMb -lt $reqMb) {
        Write-Host "${C_RED}x $(Msg "Docker storage has only $vmFreeGb GB free ($reqGb GB required for $reason)." "Lo storage Docker ha solo $vmFreeGb GB liberi (servono $reqGb GB per $reason).")${C_RESET}"
        Write-Host "  $(Msg 'Increase Virtual disk limit in Docker Desktop -> Settings -> Resources, or free Docker disk space (''docker system prune'' also deletes unused data of other projects).' 'Aumenta il Virtual disk limit in Docker Desktop -> Settings -> Resources, oppure libera spazio Docker (''docker system prune'' cancella anche i dati non usati di altri progetti).')"
        if (-not (Confirm-LowRequirement "Attempt build anyway?" "Provare comunque la build?")) {
            return $false
        }
    } else {
        Write-Host "${C_GREEN}v $(Msg "Docker build storage: $vmFreeGb GB free (>= $reqGb GB required)" "Storage Docker per la build: $vmFreeGb GB liberi (>= $reqGb GB richiesti)")${C_RESET}"
    }
    return $true
}

function Test-DockerRequirements {
    param(
        [string]$ForceBuild = "auto",
        [switch]$SkipHostDisk
    )
    $dockerMb = Get-DockerRamMb
    if ($dockerMb -gt 0) {
        $dockerGb = [math]::Round($dockerMb / 1024.0, 1)
        $rtOs = ((& docker info --format "{{.OperatingSystem}}" 2>$null) -join "").Trim()
        if ($dockerMb -lt $Script:MinReqRamMb) {
            Write-Host "${C_RED}x $(Msg "Docker can only allocate $dockerGb GB of RAM to Polymer (at least 8 GB required, 16+ GB recommended)." "Docker puo'' assegnare solo $dockerGb GB di RAM a Polymer (servono almeno 8 GB, meglio 16+ GB).")${C_RESET}"
            if ($rtOs -match 'Docker Desktop|OrbStack|Colima|Rancher') {
                Write-Host "  $(Msg 'Increase memory to at least 8 GB in Docker Desktop -> Settings -> Resources (or %USERPROFILE%\.wslconfig).' 'Aumenta la memoria ad almeno 8 GB in Docker Desktop -> Settings -> Resources (o %USERPROFILE%\.wslconfig).')"
            } else {
                Write-Host "  $(Msg "Docker Engine reports $dockerGb GB available. Ensure >= 8 GB host/cgroup RAM is available." "Docker Engine segnala $dockerGb GB disponibili. Assicurati che Docker abbia almeno 8 GB di RAM.")"
            }
            if (-not (Confirm-LowRequirement "Start Polymer anyway with < 8 GB Docker RAM?" "Avviare comunque Polymer con meno di 8 GB di RAM in Docker?")) {
                return $false
            }
        } elseif ($dockerMb -lt $Script:RecReqRamMb) {
            Write-Host "${C_YELLOW}* $(Msg "Docker RAM: $dockerGb GB (8 GB minimum met; 16+ GB recommended)." "RAM Docker: $dockerGb GB (minimo 8 GB soddisfatto; 16+ GB consigliati).")${C_RESET}"
        } else {
            Write-Host "${C_GREEN}v $(Msg "Docker RAM: $dockerGb GB" "RAM Docker: $dockerGb GB")${C_RESET}"
        }
    }

    $mode = Get-RebuildMode $ForceBuild
    if ($mode -eq "none") {
        if (-not $SkipHostDisk) {
            if (-not (Test-HostDiskSpace "none")) { return $false }
        }
    } else {
        if (-not (Test-DockerBuildSpace -Mode $mode -SkipHostDisk:$SkipHostDisk)) { return $false }
    }
    return $true
}

function Test-PortBoundOnHost {
    param([int]$PortNum = $Script:Port)
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        try {
            $iar = $client.BeginConnect("127.0.0.1", $PortNum, $null, $null)
            if ($iar.AsyncWaitHandle.WaitOne(250, $false) -and $client.Connected) {
                $client.EndConnect($iar)
                return $true
            }
        } finally {
            $client.Close()
        }
    } catch {}
    return $false
}

function Test-PortAndMounts {
    $dirsEnv = Join-Path $RepoRoot "data\config\dirs.env"
    if (Test-Path -LiteralPath $dirsEnv) {
        $hostDirs = Resolve-HostDirs
        foreach ($role in @("Input", "Output")) {
            $dirVal = ($hostDirs[$role]).Replace("/", "\")
            if (-not (Test-Path -LiteralPath $dirVal -PathType Container)) {
                $parentDir = Split-Path -Parent $dirVal
                if (-not $parentDir -or -not (Test-Path -LiteralPath $parentDir -PathType Container)) {
                    Write-Host "${C_RED}x $(Msg "Configured $($role.ToLower()) folder parent does not exist (disconnected drive?): $dirVal" "La cartella superiore di $($role.ToLower()) configurata non esiste (disco esterno scollegato?): $dirVal")${C_RESET}"
                    Write-Host "  $(Msg "Reconnect the drive or run 'start-polymer-Windows.bat folders' to update/reset folders." "Ricollega il disco oppure esegui 'start-polymer-Windows.bat folders' per aggiornare o ripristinare le cartelle.")"
                    if (-not (Confirm-LowRequirement "Continue anyway?" "Continuare comunque?")) {
                        return $false
                    }
                } else {
                    try { New-Item -ItemType Directory -Path $dirVal -Force | Out-Null } catch {}
                }
            }
        }
    }

    if (-not (Test-ContainerRunning) -and (Test-PortBoundOnHost $Script:Port)) {
        Write-Host "${C_RED}x $(Msg "Local port 127.0.0.1:$($Script:Port) is already in use by another application." "La porta locale 127.0.0.1:$($Script:Port) e' gia' occupata da un'altra applicazione.")${C_RESET}"
        Write-Host "  $(Msg "Close the application using port $($Script:Port), or set POLYMER_PORT=8502 before starting." "Chiudi l'applicazione che usa la porta $($Script:Port), oppure imposta POLYMER_PORT=8502 prima di avviare.")"
        if (-not (Confirm-LowRequirement "Try starting container on port $($Script:Port) anyway?" "Provare comunque ad avviare il container sulla porta $($Script:Port)?")) {
            return $false
        }
    }
    return $true
}

function Confirm-InterruptActiveJobs {
    param([string]$ActionEn, [string]$ActionIt)
    if (Test-ActiveJobsRunning) {
        Write-Host "${C_YELLOW}! $(Msg 'Active or queued Polymer jobs are currently running in the container.' 'Ci sono elaborazioni Polymer attive o in coda nel container.')${C_RESET}"
        if (-not [Console]::IsInputRedirected) {
            $ans = Read-Host (Msg "$ActionEn and interrupt running jobs? [y/N]" "$ActionIt interrompendo i job in corso? [s/N]")
            if ($ans -notmatch '^(y|yes|s|si)$') {
                Write-Host "${C_DIM}$(Msg 'Operation cancelled.' 'Operazione annullata.')${C_RESET}"
                return $false
            }
        }
    }
    return $true
}

# ------------------------------------------------------------------ Actions
function Do-Start {
    param([string]$ForceBuild = "auto")
    if (Test-Path -LiteralPath $ShutdownReqFile) { Remove-Item -LiteralPath $ShutdownReqFile -Force -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $OpenFolderReqFile) { Remove-Item -LiteralPath $OpenFolderReqFile -Force -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $OpenFolderAckFile) { Remove-Item -LiteralPath $OpenFolderAckFile -Force -ErrorAction SilentlyContinue }

    # Phase 1: verify host RAM and host disk space BEFORE starting Docker Desktop or downloading anything.
    # For "clean" rebuilds when Docker is installed, postpone the build-disk check until after old
    # Polymer Docker builds are purged so stale images/cache do not trigger false low-space errors.
    $anticipatedMode = ""
    if ($ForceBuild -eq "clean") {
        if (Test-DockerInstalled) {
            if (-not (Test-HostRequirements "none")) { return $false }
        } else {
            $anticipatedMode = "forced_nocache"
            if (-not (Test-HostRequirements $anticipatedMode)) { return $false }
        }
    } else {
        $anticipatedMode = Get-AnticipatedRebuildBeforeDocker $ForceBuild
        if (-not (Test-HostRequirements $anticipatedMode)) { return $false }
    }

    if (-not (Ensure-Docker)) { return $false }
    $cArgs = Get-ComposeArgs

    # Phase 2: inspect actual local Docker image state.
    $rebuildMode = ""
    if ($ForceBuild -eq "clean") {
        if (Test-ContainerRunning) {
            if (-not (Confirm-InterruptActiveJobs "Rebuild image" "Ricostruire l'immagine")) { return $false }
        }
        Remove-PolymerDockerBuilds -ComposeArgs $cArgs
        $rebuildMode = "forced_nocache"
    } else {
        $rebuildMode = Get-RebuildMode $ForceBuild

        if ($rebuildMode -ne "none" -and (Test-ContainerRunning)) {
            if ($ForceBuild -eq "always" -or $ForceBuild -eq "nocache") {
                if (-not (Confirm-InterruptActiveJobs "Rebuild image" "Ricostruire l'immagine")) { return $false }
            } elseif (Test-ActiveJobsRunning) {
                Write-Host "${C_RED}x $(Msg 'Active or queued Polymer jobs are running. Wait for completion before rebuilding.' 'Ci sono job Polymer attivi o in coda. Attendi il completamento prima del rebuild.')${C_RESET}"
                return $false
            }
        }
    }

    $hadProbeBeforePull = $false
    $null = & docker image inspect "polymer-gui:local" 2>$null
    if ($LASTEXITCODE -eq 0) { $hadProbeBeforePull = $true }
    else {
        $null = & docker image inspect $BaseImage 2>$null
        if ($LASTEXITCODE -eq 0) { $hadProbeBeforePull = $true }
    }

    $skipHostDisk = $false
    if ($anticipatedMode -and $anticipatedMode -ne "none") {
        if ((Get-RequiredBuildSpaceMb $rebuildMode) -le (Get-RequiredBuildSpaceMb $anticipatedMode)) {
            $skipHostDisk = $true
        }
    }

    if (-not (Test-DockerRequirements -ForceBuild $rebuildMode -SkipHostDisk:$skipHostDisk)) { return $false }
    if (-not (Test-PortAndMounts)) { return $false }

    if ($rebuildMode -ne "none") {
        if (-not (Prepull-Base)) { return $false }
        if (-not $hadProbeBeforePull) {
            if (-not (Test-DockerBuildSpace -Mode $rebuildMode -SkipHostDisk)) { return $false }
        }

        switch ($rebuildMode) {
            "missing" {
                Write-Host "${C_TEAL}> $(Msg 'Building Polymer Docker image for the first time (10-20 min)...' 'Costruzione iniziale dell''immagine Docker di Polymer (10-20 min)...')${C_RESET}"
            }
            "light" {
                Write-Host "${C_TEAL}> $(Msg 'Updating Polymer web interface layer (conda cache reused, a few seconds)...' 'Aggiornamento layer interfaccia web Polymer (cache conda riutilizzata, pochi secondi)...')${C_RESET}"
            }
            "forced_nocache" {
                Write-Host "${C_TEAL}> $(Msg 'Rebuilding Polymer Docker image from scratch (--no-cache, 10-20 min)...' 'Ricostruzione completa da zero dell''immagine Docker (--no-cache, 10-20 min)...')${C_RESET}"
            }
            default {
                Write-Host "${C_TEAL}> $(Msg 'Rebuilding Polymer Docker image...' 'Ricostruzione immagine Docker di Polymer...')${C_RESET}"
            }
        }

        $buildFlags = @()
        if ($rebuildMode -eq "forced_nocache") { $buildFlags += "--no-cache" }

        $buildOk = $false
        for ($attempt = 1; $attempt -le 2; $attempt++) {
            & docker compose @cArgs build @buildFlags | Out-Host
            if ($LASTEXITCODE -eq 0) { $buildOk = $true; break }
            if ($attempt -eq 1) {
                Write-Host "${C_YELLOW}! $(Msg 'Build attempt 1 failed; freeing unused Docker build cache and retrying in 5 s...' 'Tentativo di build 1 fallito; pulizia cache di build Docker inutilizzata e nuovo tentativo tra 5 s...')${C_RESET}"
                Invoke-DockerBuildSpacePrune $rebuildMode
                Start-Sleep -Seconds 5
            }
        }
        if (-not $buildOk) {
            Write-Host "${C_RED}x $(Msg "Docker image build failed. The first line with 'ERROR' above says why." "Build dell'immagine Docker fallita. La prima riga con 'ERROR' qui sopra dice il motivo.")${C_RESET}"
            Write-Host "  $(Msg '''No space left on device'': free disk space or raise the Virtual disk limit (Docker Desktop -> Settings -> Resources).' '''No space left on device'': libera spazio o aumenta il Virtual disk limit (Docker Desktop -> Settings -> Resources).')"
            Write-Host "  $(Msg '''Could not resolve'', ''timed out'', ''connection'': check the internet, disconnect VPN or proxy, restart Docker Desktop.' '''Could not resolve'', ''timed out'', ''connection'': controlla internet, disattiva VPN o proxy, riavvia Docker Desktop.')"
            Write-Host "  $(Msg '''Killed'' or ''exit code: 137'': not enough memory, give Docker Desktop at least 8 GB.' '''Killed'' o ''exit code: 137'': memoria insufficiente, assegna a Docker Desktop almeno 8 GB.')"
            return $false
        }

        Save-LastBuildHash
        & docker image prune -f 2>$null | Out-Null

        Write-Host "${C_TEAL}> $(Msg 'Starting Polymer container...' 'Avvio container Polymer...')${C_RESET}"
        & docker compose @cArgs up -d --force-recreate | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Write-Host "${C_RED}x $(Msg 'Failed to start Polymer container.' 'Impossibile avviare il container Polymer.')${C_RESET}"
            Show-ContainerStartHint
            return $false
        }
    } else {
        Save-LastBuildHash
        if (Test-ContainerRunning) {
            Write-Host "${C_GREEN}v $(Msg 'Polymer container is already running and up to date.' 'Il container Polymer e'' gia'' attivo e aggiornato.')${C_RESET}"
        } else {
            Write-Host "${C_TEAL}> $(Msg 'Starting Polymer container (image up to date)...' 'Avvio container Polymer (immagine aggiornata)...')${C_RESET}"
            & docker compose @cArgs up -d | Out-Host
            if ($LASTEXITCODE -ne 0) {
                Write-Host "${C_RED}x $(Msg 'Failed to start Polymer container.' 'Impossibile avviare il container Polymer.')${C_RESET}"
                Show-ContainerStartHint
                return $false
            }
        }
    }

    if (-not (Wait-Healthy)) { return $false }
    Open-Browser
    return $true
}

function Do-Stop {
    param([switch]$Force)
    # Never start Docker Desktop just to say that Polymer is stopped.
    if (-not (Test-DockerInstalled) -or -not (Test-DockerReady)) {
        Write-Host "${C_DIM}o $(Msg 'Docker is not running: Polymer is already stopped.' 'Docker non e'' in esecuzione: Polymer e'' gia'' fermo.')${C_RESET}"
        return $true
    }
    $cArgs = Get-ComposeArgs
    if (-not $Force) {
        if (-not (Confirm-InterruptActiveJobs "Stop container" "Fermare il container")) { return $false }
    }
    Write-Host "${C_TEAL}> $(Msg 'Stopping Polymer container...' 'Arresto container Polymer...')${C_RESET}"
    & docker compose @cArgs down | Out-Host
    if ($LASTEXITCODE -ne 0) { return $false }
    Write-Host "${C_GREEN}v $(Msg 'Polymer stopped.' 'Polymer fermato.')${C_RESET}"
    return $true
}

function Do-Restart {
    if (-not (Ensure-Docker)) { return $false }
    $cArgs = Get-ComposeArgs
    if (-not (Confirm-InterruptActiveJobs "Restart container" "Riavviare il container")) { return $false }
    if (-not (Test-PortAndMounts)) { return $false }
    Write-Host "${C_TEAL}> $(Msg 'Restarting Polymer container...' 'Riavvio container Polymer...')${C_RESET}"
    if (Test-ContainerRunning) {
        & docker compose @cArgs restart | Out-Host
    } else {
        $null = & docker image inspect "polymer-gui:local" 2>$null
        if ($LASTEXITCODE -ne 0) {
            return (Do-Start "auto")
        }
        & docker compose @cArgs up -d | Out-Host
    }
    if ($LASTEXITCODE -ne 0) { return $false }
    if (-not (Wait-Healthy)) { return $false }
    Open-Browser
    return $true
}

function ConvertTo-SemverTuple {
    param([string]$Raw)
    if (-not $Raw) { return $null }
    $v = $Raw.Trim() -replace '^[vV]', ''
    $v = ($v -split '[-+]', 2)[0]
    if ($v -match '^(\d+)\.(\d+)(?:\.(\d+))?$') {
        $p3 = if ($Matches[3]) { [int]$Matches[3] } else { 0 }
        return @([int]$Matches[1], [int]$Matches[2], $p3)
    }
    return $null
}

function Test-SemverGreater {
    param([string]$Latest, [string]$Current)
    $l = ConvertTo-SemverTuple $Latest
    $c = ConvertTo-SemverTuple $Current
    if ($null -eq $l -or $null -eq $c) { return $false }
    for ($i = 0; $i -lt 3; $i++) {
        if ($l[$i] -ne $c[$i]) { return ($l[$i] -gt $c[$i]) }
    }
    return $false
}

function Update-CachedUpdateStatus {
    $Script:TuiUpdateAvail = ""
    if (-not (Test-Path -LiteralPath $UpdateCacheFile)) { return }
    try {
        $raw = Get-Content -LiteralPath $UpdateCacheFile -Raw -ErrorAction Stop | ConvertFrom-Json
        $lat = [string]$raw.latest_version
        if ($lat -and (Test-SemverGreater $lat $Version)) {
            $Script:TuiUpdateAvail = $lat
        }
    } catch {}
}

function Get-LatestReleaseTag {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $headers = @{
        "Accept"     = "application/vnd.github+json"
        "User-Agent" = "polymer-launcher/$Version"
    }
    $resp = Invoke-RestMethod -UseBasicParsing -Uri $ReleasesApiUrl -Headers $headers -TimeoutSec 8 -ErrorAction Stop
    $tag = [string]$resp.tag_name
    if (-not $tag) { throw "Empty tag_name from GitHub Releases" }
    return $tag.Trim()
}

function Test-ActiveJobsRunning {
    if (-not (Test-ContainerRunning)) { return $false }
    try {
        $st = Invoke-RestMethod -UseBasicParsing -Uri "$Url/api/jobs/state" -TimeoutSec 2 -ErrorAction Stop
        if (($st.active -and $st.active.Count -gt 0) -or ($st.queue -and $st.queue.Count -gt 0)) {
            return $true
        }
    } catch {}
    try {
        $sys = Invoke-RestMethod -UseBasicParsing -Uri "$Url/api/status" -TimeoutSec 2 -ErrorAction Stop
        if ($sys.aux_job -and $sys.aux_job.running) {
            return $true
        }
    } catch {}
    return $false
}

# Back to the revision in use before an update. "reset --hard" runs only when the
# checkout worked, so it can never rewrite another branch.
function Restore-GitRevision {
    param([string]$Branch, [string]$Head)
    $target = if ($Branch) { $Branch } else { $Head }
    & git -C $RepoRoot checkout -q $target 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "${C_RED}x $(Msg "Could not restore the previous revision ($Head)." "Impossibile ripristinare la revisione precedente ($Head).")${C_RESET}"
        Write-Host "  $(Msg "Your data folder is safe. Run 'git checkout $Head' in $RepoRoot, or download Polymer-GUI again and copy the data folder into it." "La cartella data e' al sicuro. Esegui 'git checkout $Head' in $RepoRoot, oppure riscarica Polymer-GUI e copiaci la cartella data.")"
        return
    }
    if ($Branch) { & git -C $RepoRoot reset --hard $Head 2>$null | Out-Null }
}

# Start with the launcher just downloaded, not with the old one still in memory.
function Start-UpdatedLauncher {
    $psCmd = Get-Command powershell.exe -ErrorAction SilentlyContinue
    $psExe = if ($psCmd) { $psCmd.Source } else { Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe" }
    $newTui = Join-Path $RepoRoot "docker\launchers\polymer-tui.ps1"
    & $psExe -NoProfile -ExecutionPolicy Bypass -File $newTui start | Out-Host
    return ($LASTEXITCODE -eq 0)
}

function Invoke-GitUpdate {
    param([string]$Tag)
    $dirty = (& git -C $RepoRoot status --porcelain --untracked-files=no 2>$null)
    if ($LASTEXITCODE -ne 0) {
        Write-Host "${C_RED}x $(Msg "git cannot read $RepoRoot; update not started." "git non riesce a leggere $RepoRoot; aggiornamento non avviato.")${C_RESET}"
        return $false
    }
    if ($dirty) {
        Write-Host "${C_RED}x $(Msg "Local tracked changes found in $RepoRoot. Commit or stash them before updating." "Trovate modifiche locali ai file tracciati in $RepoRoot. Esegui commit o stash prima di aggiornare.")${C_RESET}"
        return $false
    }
    $prevHead = (& git -C $RepoRoot rev-parse HEAD 2>$null | Out-String).Trim()
    $prevBranch = (& git -C $RepoRoot symbolic-ref --short -q HEAD 2>$null | Out-String).Trim()

    Write-Host "${C_TEAL}> $(Msg "Fetching release $Tag from GitHub..." "Download release $Tag da GitHub...")${C_RESET}"
    & git -C $RepoRoot fetch origin --tags | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Write-Host "${C_RED}x $(Msg 'git fetch failed.' 'git fetch fallito.')${C_RESET}"
        Write-Host "  $(Msg 'Polymer is unchanged. Check the internet connection (or VPN) and run the update again; the git lines above give the cause.' 'Polymer e'' rimasto com''era. Controlla la connessione (o la VPN) e rilancia l''aggiornamento; le righe di git qui sopra indicano la causa.')"
        return $false
    }
    $null = & git -C $RepoRoot rev-parse -q --verify "refs/tags/$Tag" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "${C_RED}x $(Msg "Tag $Tag not found after fetch." "Tag $Tag non trovato dopo fetch.")${C_RESET}"
        Write-Host "  $(Msg 'Polymer is unchanged. Check that ''origin'' is the Polymer-GUI repository (git remote -v), or download the release from GitHub.' 'Polymer e'' rimasto com''era. Controlla che ''origin'' sia la repository di Polymer-GUI (git remote -v), oppure scarica la versione da GitHub.')"
        return $false
    }

    if (Test-ContainerRunning) {
        $null = Do-Stop -Force
    }

    $switched = $false
    if ($prevBranch) {
        & git -C $RepoRoot merge --ff-only "refs/tags/$Tag" 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { $switched = $true }
        else {
            & git -C $RepoRoot checkout -q "refs/tags/$Tag" | Out-Host
            if ($LASTEXITCODE -eq 0) { $switched = $true }
        }
    } else {
        & git -C $RepoRoot checkout -q "refs/tags/$Tag" | Out-Host
        if ($LASTEXITCODE -eq 0) { $switched = $true }
    }

    if (-not $switched) {
        Write-Host "${C_RED}x $(Msg "Could not switch repository to $Tag. Restoring previous revision..." "Impossibile portare il repository a $Tag. Ripristino revisione precedente...")${C_RESET}"
        Restore-GitRevision $prevBranch $prevHead
        return $false
    }

    if (Test-Path -LiteralPath $VersionFile) {
        $newVer = ([string](Get-Content -LiteralPath $VersionFile -Raw)).Trim()
        if ($newVer) { $Script:Version = $newVer; $Version = $newVer }
    }
    $env:POLYMER_GUI_VERSION = $Version

    Write-Host "${C_TEAL}> $(Msg "Rebuilding and starting Polymer v$Version (data\ is preserved)..." "Ricostruzione e avvio di Polymer v$Version (data\ rimane intatta)...")${C_RESET}"
    if (Start-UpdatedLauncher) {
        & docker image prune -f 2>$null | Out-Null
        Write-Host "${C_GREEN}v $(Msg "Updated to Polymer-GUI v$Version." "Aggiornato a Polymer-GUI v$Version.")${C_RESET}"
        return $true
    }

    Write-Host "${C_YELLOW}! $(Msg 'Rebuild failed, rolling back to previous revision...' 'Rebuild fallito, ripristino della versione precedente...')${C_RESET}"
    Restore-GitRevision $prevBranch $prevHead
    if (Test-Path -LiteralPath $VersionFile) {
        $oldVer = ([string](Get-Content -LiteralPath $VersionFile -Raw)).Trim()
        if ($oldVer) { $Script:Version = $oldVer; $env:POLYMER_GUI_VERSION = $oldVer }
    }
    return $false
}

# Copy a file or folder over an existing one. A plain Copy-Item of a folder onto
# an existing folder would nest it (docker\docker).
function Copy-TreeOver {
    param([string]$Source, [string]$Target)
    if ((Test-Path -LiteralPath $Source -PathType Container) -and (Test-Path -LiteralPath $Target -PathType Container)) {
        foreach ($child in (Get-ChildItem -LiteralPath $Source -Force)) {
            Copy-TreeOver $child.FullName (Join-Path $Target $child.Name)
        }
    } else {
        Copy-Item -LiteralPath $Source -Destination $Target -Recurse -Force -ErrorAction Stop
    }
}

# Put back the files saved in $BackupDir before a ZIP update.
function Restore-UpdateBackup {
    param([string]$BackupDir)
    try {
        foreach ($dirName in @("docker", "Install", "polymer", "tools", "tests", ".github", ".claude")) {
            $curDir = Join-Path $RepoRoot $dirName
            if (Test-Path -LiteralPath $curDir) { Remove-Item -LiteralPath $curDir -Recurse -Force -ErrorAction SilentlyContinue }
        }
        foreach ($item in (Get-ChildItem -LiteralPath $BackupDir -Force)) {
            Copy-TreeOver $item.FullName (Join-Path $RepoRoot $item.Name)
        }
        return $true
    } catch {
        Write-Host "${C_RED}x $(Msg "Could not restore the previous files. A copy is kept in: $BackupDir" "Impossibile ripristinare i file precedenti. Una copia resta in: $BackupDir")${C_RESET}"
        return $false
    }
}

function Invoke-ZipUpdate {
    param([string]$Tag)
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $zipUrl = "https://github.com/frabolla/polymer-docker/archive/refs/tags/$Tag.zip"
    $tmpWork = Join-Path $env:TEMP ("polymer-update-" + [Guid]::NewGuid().ToString("N"))
    $tmpZip = Join-Path $tmpWork "release.zip"
    $tmpExtract = Join-Path $tmpWork "extract"
    $backupDir = Join-Path $tmpWork "backup"
    New-Item -ItemType Directory -Path $tmpExtract, $backupDir -Force | Out-Null
    $replacing = $false
    $keepBackup = $false

    try {
        Write-Host "${C_TEAL}> $(Msg "Downloading $Tag archive..." "Download archivio $Tag...")${C_RESET}"
        Invoke-WebRequest -UseBasicParsing -Uri $zipUrl -OutFile $tmpZip -ErrorAction Stop
        Expand-Archive -LiteralPath $tmpZip -DestinationPath $tmpExtract -Force
        $srcDir = Get-ChildItem -LiteralPath $tmpExtract -Directory | Where-Object {
            (Test-Path -LiteralPath (Join-Path $_.FullName "docker\docker-compose.yml")) -and
            (Test-Path -LiteralPath (Join-Path $_.FullName "VERSION"))
        } | Select-Object -First 1
        if (-not $srcDir) {
            throw (Msg "Downloaded archive is incomplete or invalid." "Archivio scaricato incompleto o non valido.")
        }
        $srcData = Join-Path $srcDir.FullName "data"
        if (Test-Path -LiteralPath $srcData) { Remove-Item -LiteralPath $srcData -Recurse -Force }

        if (Test-ContainerRunning) {
            $null = Do-Stop -Force
        }

        Get-ChildItem -LiteralPath $RepoRoot -Force | ForEach-Object {
            if ($_.Name -notin @("data", ".git")) {
                Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $backupDir $_.Name) -Recurse -Force -ErrorAction Stop
            }
        }

        $replacing = $true
        foreach ($dirName in @("docker", "Install", "polymer", "tools", "tests", ".github", ".claude")) {
            $oldDir = Join-Path $RepoRoot $dirName
            if (Test-Path -LiteralPath $oldDir) { Remove-Item -LiteralPath $oldDir -Recurse -Force -ErrorAction SilentlyContinue }
        }
        Get-ChildItem -LiteralPath $srcDir.FullName -Force | ForEach-Object {
            if ($_.Name -ne "data") {
                Copy-TreeOver $_.FullName (Join-Path $RepoRoot $_.Name)
            }
        }
        try { Get-ChildItem -LiteralPath $RepoRoot -Recurse -File | Unblock-File -ErrorAction SilentlyContinue } catch {}

        if (-not (Start-UpdatedLauncher)) {
            Write-Host "${C_YELLOW}! $(Msg 'Rebuild failed, restoring previous files...' 'Rebuild fallito, ripristino file precedenti...')${C_RESET}"
            $replacing = $false
            $keepBackup = -not (Restore-UpdateBackup $backupDir)
            return $false
        }
        & docker image prune -f 2>$null | Out-Null
        return $true
    } catch {
        Write-Host "${C_RED}x $($_.Exception.Message)${C_RESET}"
        if ($replacing) {
            Write-Host "${C_YELLOW}! $(Msg 'Update interrupted, restoring previous files...' 'Aggiornamento interrotto, ripristino file precedenti...')${C_RESET}"
            $keepBackup = -not (Restore-UpdateBackup $backupDir)
        }
        return $false
    } finally {
        if (-not $keepBackup) { Remove-Item -LiteralPath $tmpWork -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

function Do-Update {
    param([string[]]$ExtraArgs = @())
    $checkOnly = $false
    $autoYes = $false
    $forceUpdate = $false
    foreach ($a in $ExtraArgs) {
        switch ($a) {
            "--check" { $checkOnly = $true }
            "--yes"   { $autoYes = $true }
            "-y"      { $autoYes = $true }
            "--force" { $forceUpdate = $true }
        }
    }

    if (-not $checkOnly -and (Test-ActiveJobsRunning)) {
        Write-Host "${C_RED}x $(Msg 'Active or queued Polymer jobs are running. Wait for them to finish or cancel them in Activity before updating.' 'Ci sono job Polymer attivi o in coda. Attendi il completamento o annullali in Attivita prima di aggiornare.')${C_RESET}"
        return $false
    }

    Write-Host "${C_TEAL}> $(Msg 'Checking GitHub Releases for updates...' 'Controllo aggiornamenti su GitHub Releases...')${C_RESET}"
    $tag = ""
    try {
        $tag = Get-LatestReleaseTag
    } catch {
        Write-Host "${C_RED}x $(Msg 'Could not check GitHub Releases (check internet connection).' 'Impossibile contattare GitHub Releases (controlla la connessione).')${C_RESET}"
        return $false
    }
    # The tag ends up in a download address and in git commands.
    if ($tag -notmatch '^[vV]?[0-9]+(\.[0-9]+)*([-+][0-9A-Za-z.-]+)?$') {
        Write-Host "${C_RED}x $(Msg "Unexpected release tag from GitHub: $tag" "Nome di release inatteso da GitHub: $tag")${C_RESET}"
        return $false
    }
    $latest = ($tag -replace '^[vV]', '')

    if (-not $forceUpdate -and -not (Test-SemverGreater $latest $Version)) {
        if ($null -eq (ConvertTo-SemverTuple $Version)) {
            Write-Host "${C_YELLOW}! $(Msg "Running development version ($Version); latest release is $tag." "Versione di sviluppo in uso ($Version); ultima release $tag.")${C_RESET}"
            return $true
        }
        Write-Host "${C_GREEN}v $(Msg "Polymer-GUI is already up to date (v$Version)." "Polymer-GUI e' gia' aggiornato (v$Version).")${C_RESET}"
        return $true
    }

    Write-Host "${C_BTEAL}* $(Msg 'Update available:' 'Aggiornamento disponibile:') v$Version -> $tag${C_RESET}"
    if ($checkOnly) { return $true }

    if (-not $autoYes -and -not [Console]::IsInputRedirected) {
        $ans = Read-Host (Msg "Proceed with update? Your data\ folder will be preserved [Y/n]" "Procedere con l'aggiornamento? La cartella data\ restera' intatta [S/n]")
        if ($ans -match '^(n|no)$') {
            Write-Host (Msg "Update cancelled." "Aggiornamento annullato.")
            return $true
        }
    }

    # Verify host RAM & disk space BEFORE starting Docker, downloading files, or stopping the running container.
    if (-not (Test-HostRequirements "forced")) { return $false }
    if (-not (Ensure-Docker)) { return $false }
    if (-not (Test-DockerBuildSpace -Mode "forced" -SkipHostDisk)) { return $false }

    if ((Test-Path -LiteralPath (Join-Path $RepoRoot ".git")) -and (Get-Command git -ErrorAction SilentlyContinue)) {
        return (Invoke-GitUpdate $tag)
    }
    return (Invoke-ZipUpdate $tag)
}

function Do-Status {
    if (-not (Test-DockerInstalled) -or -not (Test-DockerReady)) {
        Write-Host "${C_DIM}o $(Msg 'Polymer STOPPED (Docker is not running)' 'Polymer FERMO (Docker non e'' in esecuzione)')${C_RESET}"
        return $true
    }
    if (Test-ContainerRunning) {
        Write-Host "${C_GREEN}* $(Msg 'Polymer RUNNING' 'Polymer ATTIVO')${C_RESET} - $Url"
        & docker stats --no-stream --format "  RAM: {{.MemUsage}} ({{.MemPerc}})  |  CPU: {{.CPUPerc}}" $Container 2>$null | Out-Host
    } else {
        Write-Host "${C_DIM}o $(Msg 'Polymer STOPPED' 'Polymer FERMO')${C_RESET}"
    }
    $mode = Get-RebuildMode "auto"
    $freeMb = Get-DockerVmFreeMb
    if ($freeMb -lt 0) { $freeMb = Get-DockerHostFreeMb }
    switch ($mode) {
        "none" {
            Write-Host "  $(Msg 'Image :' 'Immagine :') ${C_GREEN}v $(Msg "up to date (v$Version)" "aggiornata (v$Version)")${C_RESET}"
        }
        "light" {
            $reqGb = [math]::Round((Get-RequiredBuildSpaceMb "light") / 1024.0, 1)
            Write-Host "  $(Msg 'Image :' 'Immagine :') ${C_YELLOW}* $(Msg "app layer rebuild pending (~$reqGb GB required)" "aggiornamento layer app in attesa (~$reqGb GB richiesti)")${C_RESET}"
        }
        default {
            $reqGb = [math]::Round((Get-RequiredBuildSpaceMb "full") / 1024.0, 1)
            Write-Host "  $(Msg 'Image :' 'Immagine :') ${C_YELLOW}o $(Msg "build/rebuild pending (~$reqGb GB required)" "build/rebuild necessaria (~$reqGb GB richiesti)")${C_RESET}"
        }
    }
    if ($freeMb -ge 0) {
        $freeGb = [math]::Round($freeMb / 1024.0, 1)
        Write-Host "  $(Msg 'Disk  :' 'Disco    :') $freeGb GB $(Msg 'free for Docker builds' 'liberi per build Docker')"
    }
    return $true
}

function Do-Check {
    $arch = Get-WindowsArch
    $lineBar = "-" * 64
    Write-Host "${C_BTEAL}Polymer Docker - $(Msg 'Pre-flight System & Disk Space Check' 'Verifica preventiva Sistema e Spazio Disco')${C_RESET} ${C_DIM}(v$Version)${C_RESET}"
    Write-Host "${C_DIM}$lineBar${C_RESET}"
    Write-Host "  $(Msg 'Platform     ' 'Piattaforma  ') : windows / $arch"

    $okAll = $true
    $hostMb = Get-HostRamMb
    if ($hostMb -gt 0) {
        $hostGb = [math]::Round($hostMb / 1024.0, 1)
        if ($hostMb -lt $Script:MinReqRamMb) {
            Write-Host "  $(Msg 'Host RAM     ' 'RAM computer ') : ${C_RED}x $hostGb GB (< 8.0 GB $(Msg 'minimum' 'minimi'))${C_RESET}"
            $okAll = $false
        } elseif ($hostMb -lt $Script:RecReqRamMb) {
            Write-Host "  $(Msg 'Host RAM     ' 'RAM computer ') : ${C_YELLOW}* $hostGb GB (8 GB OK; 16+ GB $(Msg 'recommended' 'consigliati'))${C_RESET}"
        } else {
            Write-Host "  $(Msg 'Host RAM     ' 'RAM computer ') : ${C_GREEN}v $hostGb GB${C_RESET}"
        }
    }

    $hostDiskMb = Get-DockerHostFreeMb
    $dataDiskMb = Get-DataFreeMb
    if ($hostDiskMb -ge 0) {
        $hdGb = [math]::Round($hostDiskMb / 1024.0, 1)
        $hdPath = Get-DockerHostStoragePath
        if ($hostDiskMb -lt $Script:MinBuildFullMb) {
            Write-Host "  $(Msg 'Host Disk    ' 'Disco host   ') : ${C_YELLOW}! $hdGb GB $(Msg 'free on' 'liberi su') $hdPath (< 8.0 GB $(Msg 'for full rebuild' 'per rebuild completo'))${C_RESET}"
        } else {
            Write-Host "  $(Msg 'Host Disk    ' 'Disco host   ') : ${C_GREEN}v $hdGb GB $(Msg 'free on' 'liberi su') $hdPath${C_RESET}"
        }
    }
    if ($dataDiskMb -ge 0) {
        $ddGb = [math]::Round($dataDiskMb / 1024.0, 1)
        $dataPath = Join-Path $RepoRoot "data"
        if ($dataDiskMb -lt $Script:MinRuntimeDataMb) {
            Write-Host "  $(Msg 'Data Folder  ' 'Disco dati   ') : ${C_RED}x $ddGb GB $(Msg 'free in' 'liberi in') $dataPath${C_RESET}"
            $okAll = $false
        } else {
            Write-Host "  $(Msg 'Data Folder  ' 'Disco dati   ') : ${C_GREEN}v $ddGb GB $(Msg 'free in' 'liberi in') $dataPath${C_RESET}"
        }
    }

    $dockerInstalled = (Test-DockerInstalled) -and (Test-DockerCompose)
    $dockerRunning = $false
    $mode = "none"
    $effFreeMb = $hostDiskMb

    if (-not $dockerInstalled) {
        Write-Host "  Docker        : ${C_RED}x $(Msg 'Docker Desktop / Compose not installed' 'Docker Desktop / Compose non installato')${C_RESET}"
        $mode = Get-AnticipatedRebuildBeforeDocker "auto"
        $okAll = $false
    } elseif (-not (Test-DockerReady)) {
        Write-Host "  Docker        : ${C_YELLOW}o $(Msg 'Daemon stopped (start Polymer to launch Docker Desktop)' 'Demone fermo (avvia Polymer per lanciare Docker Desktop)')${C_RESET}"
        $mode = Get-AnticipatedRebuildBeforeDocker "auto"
    } else {
        $dockerRunning = $true
        Write-Host "  Docker        : ${C_GREEN}v $(Msg 'Running' 'Attivo')${C_RESET}"
        $dMb = Get-DockerRamMb
        if ($dMb -gt 0) {
            $dGb = [math]::Round($dMb / 1024.0, 1)
            if ($dMb -lt $Script:MinReqRamMb) {
                Write-Host "  Docker RAM    : ${C_RED}x $dGb GB (< 8.0 GB $(Msg 'minimum' 'minimi'))${C_RESET}"
                $okAll = $false
            } elseif ($dMb -lt $Script:RecReqRamMb) {
                Write-Host "  Docker RAM    : ${C_YELLOW}* $dGb GB (8 GB OK; 16+ GB $(Msg 'recommended' 'consigliati'))${C_RESET}"
            } else {
                Write-Host "  Docker RAM    : ${C_GREEN}v $dGb GB${C_RESET}"
            }
        }
        $vmMb = Get-DockerVmFreeMb
        if ($vmMb -ge 0) {
            $vmGb = [math]::Round($vmMb / 1024.0, 1)
            if ($vmMb -lt $Script:MinBuildFullMb) {
                Write-Host "  Docker Disk   : ${C_YELLOW}! $vmGb GB $(Msg 'free inside Docker storage' 'liberi nello storage Docker')${C_RESET}"
            } else {
                Write-Host "  Docker Disk   : ${C_GREEN}v $vmGb GB $(Msg 'free inside Docker storage' 'liberi nello storage Docker')${C_RESET}"
            }
            if ($effFreeMb -lt 0 -or $vmMb -lt $effFreeMb) { $effFreeMb = $vmMb }
        }
        $mode = Get-RebuildMode "auto"
    }

    if ($mode -eq "none") {
        if (-not $dockerRunning -and -not (Test-Path -LiteralPath $BuildHashCacheFile)) {
            if ($effFreeMb -ge 0 -and $effFreeMb -lt $Script:MinBuildFullMb) {
                $efGb = [math]::Round($effFreeMb / 1024.0, 1)
                Write-Host "  $(Msg 'Build Status ' 'Stato build  ') : ${C_YELLOW}! $(Msg "Docker stopped (if a full rebuild is needed: $efGb GB free < 8.0 GB)" "Docker fermo (se servisse rebuild completo: $efGb GB liberi < 8.0 GB)")${C_RESET}"
            } else {
                Write-Host "  $(Msg 'Build Status ' 'Stato build  ') : ${C_GREEN}v $(Msg 'Verified when Docker starts (disk space ready even for full 8.0 GB rebuild)' 'Verificato all''avvio di Docker (spazio sufficiente anche per rebuild da 8.0 GB)')${C_RESET}"
            }
        } else {
            Write-Host "  $(Msg 'Build Status ' 'Stato build  ') : ${C_GREEN}v $(Msg 'No rebuild needed (image polymer-gui:local is current)' 'Nessun rebuild necessario (immagine polymer-gui:local aggiornata)')${C_RESET}"
        }
    } else {
        $reqMb = Get-RequiredBuildSpaceMb $mode
        $reqGb = [math]::Round($reqMb / 1024.0, 1)
        $reason = Get-RebuildReasonText $mode
        if ($effFreeMb -ge 0 -and $effFreeMb -lt $reqMb) {
            $efGb = [math]::Round($effFreeMb / 1024.0, 1)
            Write-Host "  $(Msg 'Build Status ' 'Stato build  ') : ${C_RED}x $(Msg "Rebuild needed ($reason) -- insufficient space ($efGb GB free < $reqGb GB required)" "Rebuild necessario ($reason) -- spazio insufficiente ($efGb GB liberi < $reqGb GB richiesti)")${C_RESET}"
            $okAll = $false
        } else {
            Write-Host "  $(Msg 'Build Status ' 'Stato build  ') : ${C_GREEN}v $(Msg "Rebuild needed ($reason, ~$reqGb GB) -- sufficient space available" "Rebuild necessario ($reason, ~$reqGb GB) -- spazio sufficiente disponibile")${C_RESET}"
        }
    }

    if ($dockerRunning -and (Test-ContainerRunning)) {
        Write-Host "  $(Msg 'Port         ' 'Porta        ') : ${C_GREEN}v 127.0.0.1:$($Script:Port) ($(Msg 'active Polymer container' 'container Polymer attivo'))${C_RESET}"
    } elseif (Test-PortBoundOnHost $Script:Port) {
        Write-Host "  $(Msg 'Port         ' 'Porta        ') : ${C_RED}x 127.0.0.1:$($Script:Port) ($(Msg 'occupied by another process' 'occupata da un altro processo'))${C_RESET}"
        $okAll = $false
    } else {
        Write-Host "  $(Msg 'Port         ' 'Porta        ') : ${C_GREEN}v 127.0.0.1:$($Script:Port) ($(Msg 'available' 'disponibile'))${C_RESET}"
    }

    Write-Host "${C_DIM}$lineBar${C_RESET}"
    if ($okAll) {
        Write-Host "${C_GREEN}v $(Msg 'System passes all pre-flight checks.' 'Il sistema supera tutti i controlli preventivi.')${C_RESET}"
        return $true
    }
    Write-Host "${C_RED}x $(Msg 'One or more pre-flight checks need attention before building/running.' 'Uno o piu'' controlli preventivi richiedono attenzione prima di build/avvio.')${C_RESET}"
    return $false
}

function Do-Logs {
    param([switch]$InteractiveTui)
    if (-not (Ensure-Docker)) { return }
    $cArgs = Get-ComposeArgs
    $liveJobPy = "import os, pathlib, select, sys, time; d = pathlib.Path('/data/output/_run'); pos = {}; now = time.time(); entries = [];`nfor p in (d.glob('*.log') if d.is_dir() else []):`n  try: entries.append((p.stat().st_mtime, p))`n  except OSError: pass`nfiles = [p for _, p in sorted(entries, key=lambda x: x[0])]`nfor i, p in enumerate(files):`n  try:`n    st = p.stat()`n    if i == len(files) - 1 or (now - st.st_mtime) < 300:`n      for ln in p.read_text(errors='replace').splitlines()[-30:]:`n        if ln.strip(): print(f'[{p.stem}] {ln}', flush=True)`n    pos[p] = st.st_size`n  except OSError: pass`nstdin_fd = sys.stdin.fileno()`nwhile True:`n  for p in (sorted(d.glob('*.log')) if d.is_dir() else []):`n    try:`n      sz = p.stat().st_size`n      off = 0 if sz < pos.get(p, 0) else pos.get(p, 0)`n      if sz > off:`n        with p.open('rb') as fh: fh.seek(off); chunk = fh.read(sz - off)`n        pos[p] = sz`n        for ln in chunk.decode('utf-8', errors='replace').splitlines():`n          if ln.strip(): print(f'[{p.stem}] {ln}', flush=True)`n    except OSError: pass`n  try:`n    r, _, _ = select.select([stdin_fd], [], [], 0.4)`n    if r and not os.read(stdin_fd, 64): break`n  except (OSError, ValueError): break"
    $running = Test-ContainerRunning

    if (-not $InteractiveTui) {
        Write-Host "${C_DIM}$(Msg 'Live container + execution logs (press Ctrl+C to exit)...' 'Log live del container ed esecuzione (premi Ctrl+C per uscire)...')${C_RESET}"
        Write-Host ""
        $jobProc = $null
        if ($running) {
            try {
                $psiJob = [System.Diagnostics.ProcessStartInfo]::new()
                $psiJob.FileName = "docker"
                $psiJob.Arguments = "exec -i $Container python -u -c `"$liveJobPy`""
                $psiJob.UseShellExecute = $false
                $psiJob.RedirectStandardInput = $true
                $psiJob.CreateNoWindow = $true
                $jobProc = [System.Diagnostics.Process]::Start($psiJob)
            } catch { $jobProc = $null }
        }
        try {
            & docker compose @cArgs logs -f --tail=50
        } finally {
            if ($jobProc) {
                try { $jobProc.StandardInput.Close() } catch {}
                if (-not $jobProc.HasExited) { try { $jobProc.Kill() } catch {} }
                $jobProc.Dispose()
            }
        }
        return
    }

    Write-Host "${C_DIM}$(Msg 'Live container + execution logs (press q or Esc to return to TUI)...' 'Log live del container ed esecuzione (premi q o Esc per tornare alla TUI)...')${C_RESET}"
    Write-Host ""

    if (-not ("PolymerLogPump" -as [type])) {
        Add-Type -TypeDefinition @"
using System;
using System.Collections.Concurrent;
using System.Diagnostics;

public sealed class PolymerLogPump {
    public readonly ConcurrentQueue<string> Queue = new ConcurrentQueue<string>();

    private void OnData(object sender, DataReceivedEventArgs e) {
        if (e != null && e.Data != null) {
            this.Queue.Enqueue(e.Data);
        }
    }

    public void Attach(Process proc) {
        proc.OutputDataReceived += this.OnData;
        proc.ErrorDataReceived += this.OnData;
    }
}
"@
    }

    $pump = New-Object PolymerLogPump
    $queue = $pump.Queue
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = "docker"
    # Build proper argument string: docker compose <cArgs> logs -f --tail=50
    $argTokens = @("compose") + $cArgs + @("logs", "-f", "--tail=50")
    $psi.Arguments = ($argTokens | ForEach-Object { if ($_ -match '\s') { "`"$_`"" } else { $_ } }) -join " "
    $psi.WorkingDirectory = $RepoRoot
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.CreateNoWindow = $true

    $proc = [System.Diagnostics.Process]::new()
    $proc.StartInfo = $psi
    $pump.Attach($proc)
    $null = $proc.Start()
    $proc.BeginOutputReadLine()
    $proc.BeginErrorReadLine()

    $jobProc = $null
    if ($running) {
        try {
            $psiJob = [System.Diagnostics.ProcessStartInfo]::new()
            $psiJob.FileName = "docker"
            $psiJob.Arguments = "exec -i $Container python -u -c `"$liveJobPy`""
            $psiJob.WorkingDirectory = $RepoRoot
            $psiJob.UseShellExecute = $false
            $psiJob.RedirectStandardInput = $true
            $psiJob.RedirectStandardOutput = $true
            $psiJob.RedirectStandardError = $true
            $psiJob.StandardOutputEncoding = [System.Text.Encoding]::UTF8
            $psiJob.StandardErrorEncoding = [System.Text.Encoding]::UTF8
            $psiJob.CreateNoWindow = $true
            $jobProc = [System.Diagnostics.Process]::new()
            $jobProc.StartInfo = $psiJob
            $pump.Attach($jobProc)
            $null = $jobProc.Start()
            $jobProc.BeginOutputReadLine()
            $jobProc.BeginErrorReadLine()
        } catch {
            if ($jobProc) { $jobProc.Dispose(); $jobProc = $null }
        }
    }

    try {
        while (-not $proc.HasExited) {
            $line = $null
            while ($queue.TryDequeue([ref]$line)) {
                Write-Host $line
            }
            if ([Console]::KeyAvailable) {
                $k = [Console]::ReadKey($true)
                if ($k.Key -eq [ConsoleKey]::Q -or $k.Key -eq [ConsoleKey]::Escape) {
                    try { $proc.Kill() } catch {}
                    if ($jobProc) {
                        try { $jobProc.StandardInput.Close() } catch {}
                        try { $jobProc.Kill() } catch {}
                    }
                    break
                }
            }
            Start-Sleep -Milliseconds 60
        }
        $line = $null
        while ($queue.TryDequeue([ref]$line)) {
            Write-Host $line
        }
    } finally {
        if (-not $proc.HasExited) {
            try { $proc.Kill() } catch {}
        }
        $proc.Dispose()
        if ($jobProc) {
            try { $jobProc.StandardInput.Close() } catch {}
            if (-not $jobProc.HasExited) { try { $jobProc.Kill() } catch {} }
            $jobProc.Dispose()
        }
    }
}

function Test-ValidFolderPath {
    param([string]$Val)
    if (-not $Val) { return $true }
    if ($Val -match '[\x00-\x1f\x7f$"\''`#]') {
        Write-Host "${C_RED}x $(Msg 'Path contains disallowed characters ($, quotes, #, backtick).' 'Il percorso contiene caratteri non ammessi ($, virgolette, #, apici).')${C_RESET}"
        return $false
    }
    if ($Val -match '\.\.') {
        Write-Host "${C_RED}x $(Msg "Path must not contain '..'." "Il percorso non deve contenere '..'.")${C_RESET}"
        return $false
    }
    if ($Val -match '^[A-Za-z]:[\\/]?$') {
        Write-Host "${C_RED}x $(Msg 'A whole drive cannot be used. Pick a subfolder.' 'Non si puo'' usare un intero disco. Scegli una sottocartella.')${C_RESET}"
        return $false
    }
    if ($Val -match '^[A-Za-z]:[\\/](windows|program files|program files \(x86\)|programdata)([\\/]|$)' -or
        $Val -match '^[A-Za-z]:[\\/]users[\\/]?$') {
        Write-Host "${C_RED}x $(Msg 'System folder is not allowed. Pick your own folder.' 'Cartella di sistema non consentita. Scegli una tua cartella.')${C_RESET}"
        return $false
    }
    if ($Val -match '^[A-Za-z]:[\\/].*:') {
        Write-Host "${C_RED}x $(Msg 'Path contains disallowed characters (:).' 'Il percorso contiene caratteri non ammessi (:).')${C_RESET}"
        return $false
    }
    if ($Val.StartsWith("/") -and ($Val.Contains(":") -or $Val -match '^/(/|(bin|boot|dev|etc|lib|lib32|lib64|libx32|proc|root|run|sbin|srv|sys|usr|var|private|system|library|applications|cores)(/|$)|((home|users|volumes|mnt|media|opt|tmp)/?)?$)')) {
        Write-Host "${C_RED}x $(Msg 'System folder is not allowed. Pick your own folder.' 'Cartella di sistema non consentita. Scegli una tua cartella.')${C_RESET}"
        return $false
    }
    if ($Val -notmatch '^[A-Za-z]:[\\/]' -and -not $Val.StartsWith("/")) {
        Write-Host "${C_RED}x $(Msg 'Enter a full absolute path (e.g. D:\satellite).' 'Inserisci un percorso assoluto completo (es. D:\satellite).')${C_RESET}"
        return $false
    }
    return $true
}

function Pick-FolderDialog {
    param([string]$Description)
    # The folder window needs a single-threaded apartment; without it, type the path.
    if ([System.Threading.Thread]::CurrentThread.GetApartmentState() -ne [System.Threading.ApartmentState]::STA) {
        return $null
    }
    $owner = $null
    $dlg = $null
    try {
        Add-Type -AssemblyName System.Windows.Forms -ErrorAction Stop
        # An always-on-top owner keeps the window from opening behind the others.
        $owner = New-Object System.Windows.Forms.Form
        $owner.TopMost = $true
        $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
        $dlg.Description = $Description
        $dlg.ShowNewFolderButton = $true
        $res = $dlg.ShowDialog($owner)
        if ($res -eq [System.Windows.Forms.DialogResult]::OK -and $dlg.SelectedPath) {
            return $dlg.SelectedPath.TrimEnd("\")
        }
        return ""
    } catch {
        return $null
    } finally {
        if ($dlg) { $dlg.Dispose() }
        if ($owner) { $owner.Dispose() }
    }
}

# Rewrite the two folder lines of dirs.env, keeping anything else (port, DNS).
# Empty values go back to the default folders.
function Write-DirsEnv {
    param([string]$DirsEnv, [string]$InDir, [string]$OutDir)
    $keep = @()
    if (Test-Path -LiteralPath $DirsEnv) {
        $keep = @(Get-Content -LiteralPath $DirsEnv -Encoding UTF8 | Where-Object { $_.Trim() -and $_ -notmatch '^\s*(#|POLYMER_(INPUT|OUTPUT)_DIR=)' })
    }
    if (-not $InDir -and -not $OutDir -and $keep.Count -eq 0) {
        if (Test-Path -LiteralPath $DirsEnv) { Remove-Item -LiteralPath $DirsEnv -Force }
        return
    }
    $lines = @("# Written by Start-Polymer-Windows.bat. Delete to restore defaults.")
    if ($InDir) { $lines += "POLYMER_INPUT_DIR=$InDir" }
    if ($OutDir) { $lines += "POLYMER_OUTPUT_DIR=$OutDir" }
    $lines += $keep
    [System.IO.File]::WriteAllText($DirsEnv, ($lines -join "`n") + "`n", [System.Text.UTF8Encoding]::new($false))
}

function Do-PickFolders {
    $inPrompt = Msg "Choose Polymer INPUT folder (Level-1 products)" "Scegli la cartella di INPUT per Polymer (prodotti Level-1)"
    $outPrompt = Msg "Choose Polymer OUTPUT folder (Level-2 results)" "Scegli la cartella di OUTPUT per Polymer (risultati Level-2)"

    $dirsEnv = Join-Path $RepoRoot "data\config\dirs.env"
    if (Test-Path -LiteralPath $dirsEnv) {
        Write-Host "${C_DIM}$(Msg 'Current custom folders (data\config\dirs.env):' 'Cartelle personalizzate attuali (data\config\dirs.env):')${C_RESET}"
        Get-Content -LiteralPath $dirsEnv -Encoding UTF8 | Where-Object { $_ -match '^POLYMER_(INPUT|OUTPUT)_DIR=' } | ForEach-Object { Write-Host "  $_" }
        Write-Host ""
    }

    $inDir = Pick-FolderDialog $inPrompt
    if ($null -eq $inDir) {
        Write-Host "${C_BOLD}$(Msg 'Configure Input / Output folders' 'Configura cartelle Input / Output')${C_RESET}"
        Write-Host "${C_DIM}$(Msg "Enter full paths, type 'reset' for defaults, or leave empty to cancel." "Inserisci percorsi completi, scrivi 'reset' per i predefiniti, o lascia vuoto per annullare.")${C_RESET}"
        $inDir = Read-Host (Msg "Input folder (Level-1)" "Cartella Input (Level-1)")
        if (-not $inDir) { return $false }
        if ($inDir -eq "reset" -or $inDir -eq "default") {
            if ((Test-ContainerRunning) -and -not (Confirm-InterruptActiveJobs "Change folders" "Cambiare le cartelle")) { return $false }
            Write-DirsEnv $dirsEnv "" ""
            Write-Host "${C_GREEN}v $(Msg 'Restored default folders (.\data\input, .\data\output).' 'Ripristinate le cartelle predefinite (.\data\input, .\data\output).')${C_RESET}"
            if (Test-ContainerRunning) {
                $cArgs = Get-ComposeArgs
                & docker compose @cArgs up -d --force-recreate | Out-Host
                $null = Wait-Healthy
            }
            return $true
        }
        $outDir = Read-Host (Msg "Output folder (Level-2)" "Cartella Output (Level-2)")
        if (-not $outDir) { return $false }
    } else {
        if (-not $inDir) {
            Write-Host "${C_DIM}$(Msg 'Cancelled.' 'Selezione annullata.')${C_RESET}"
            return $false
        }
        Write-Host "${C_TEAL}>${C_RESET} Input  : $inDir"
        $outDir = Pick-FolderDialog $outPrompt
        if (-not $outDir) {
            Write-Host "${C_DIM}$(Msg 'Cancelled.' 'Selezione annullata.')${C_RESET}"
            return $false
        }
        Write-Host "${C_TEAL}>${C_RESET} Output : $outDir"
    }

    $inDir = $inDir.Trim().TrimEnd("\")
    $outDir = $outDir.Trim().TrimEnd("\")
    if (-not (Test-ValidFolderPath $inDir)) { return $false }
    if (-not (Test-ValidFolderPath $outDir)) { return $false }

    $cfgDir = Join-Path $RepoRoot "data\config"
    if (-not (Test-Path -LiteralPath $cfgDir)) { New-Item -ItemType Directory -Path $cfgDir -Force | Out-Null }
    if ((Test-ContainerRunning) -and -not (Confirm-InterruptActiveJobs "Change folders" "Cambiare le cartelle")) { return $false }
    Write-DirsEnv $dirsEnv $inDir $outDir
    Write-Host "${C_GREEN}v $(Msg 'Folders saved to data\config\dirs.env' 'Cartelle salvate in data\config\dirs.env')${C_RESET}"

    if (Test-ContainerRunning) {
        Write-Host "${C_TEAL}> $(Msg 'Recreating container to apply new folders...' 'Riavvio container per applicare le nuove cartelle...')${C_RESET}"
        $cArgs = Get-ComposeArgs
        & docker compose @cArgs up -d --force-recreate | Out-Host
        $null = Wait-Healthy
    }
    return $true
}

# ------------------------------------------------------------------ Official Polymer CLI helpers
function Resolve-HostDirs {
    $inDir = (Join-Path $RepoRoot "data\input").Replace("\", "/").TrimEnd("/")
    $outDir = (Join-Path $RepoRoot "data\output").Replace("\", "/").TrimEnd("/")
    $dirsEnv = Join-Path $RepoRoot "data\config\dirs.env"
    if (Test-Path -LiteralPath $dirsEnv) {
        foreach ($rawLine in (Get-Content -LiteralPath $dirsEnv -Encoding UTF8 -ErrorAction SilentlyContinue)) {
            $line = ([string]$rawLine).Trim()
            if (-not $line -or $line.StartsWith("#")) { continue }
            if ($line.StartsWith("POLYMER_INPUT_DIR=")) {
                $v = $line.Substring(18).Trim().Trim('"').Trim("'").Replace("\", "/").TrimEnd("/")
                if ($v) { $inDir = $v }
            } elseif ($line.StartsWith("POLYMER_OUTPUT_DIR=")) {
                $v = $line.Substring(19).Trim().Trim('"').Trim("'").Replace("\", "/").TrimEnd("/")
                if ($v) { $outDir = $v }
            }
        }
    }
    return @{ Input = $inDir; Output = $outDir }
}

function Strip-PathPrefix {
    param([string]$PathValue, [string]$Prefix)
    if (-not $Prefix) { return $null }
    if ([string]::Equals($PathValue, $Prefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        return ""
    }
    $withSlash = "$Prefix/"
    if ($PathValue.StartsWith($withSlash, [System.StringComparison]::OrdinalIgnoreCase)) {
        return $PathValue.Substring($withSlash.Length)
    }
    return $null
}

function Resolve-ContainerPath {
    param([string]$Role, [string]$RawPath)
    if (-not $RawPath) {
        [Console]::Error.WriteLine((Msg "Empty path is not allowed." "Il percorso non puo' essere vuoto."))
        return $null
    }

    $norm = $RawPath.Replace("\", "/")
    if ($norm -match '(^|/)\.\.(/|$)') {
        [Console]::Error.WriteLine((Msg "Path traversal ('..') is not allowed: $RawPath" "Attraversamento percorso ('..') non consentito: $RawPath"))
        return $null
    }

    if ($norm -match '^[A-Za-z]:[^/]') {
        [Console]::Error.WriteLine((Msg "Give the full path (C:\folder\file), not '$RawPath'." "Indica il percorso completo (C:\cartella\file), non '$RawPath'."))
        return $null
    }

    while ($norm.Length -gt 1 -and $norm.EndsWith("/")) {
        $norm = $norm.Substring(0, $norm.Length - 1)
    }
    while ($norm.StartsWith("./")) {
        $norm = $norm.Substring(2)
    }

    if (-not $norm -or $norm -eq ".") {
        return "/data/$Role"
    }

    if ($norm -eq "/data" -or $norm.StartsWith("/data/")) {
        return $norm
    }

    $hostDirs = Resolve-HostDirs
    $repoNorm = $RepoRoot.Replace("\", "/").TrimEnd("/")

    # Folders can be nested (output inside input): the most specific one wins.
    $candidates = @(
        @{ Role = "input"; Prefix = $hostDirs.Input },
        @{ Role = "output"; Prefix = $hostDirs.Output }
    )
    foreach ($sub in @("input", "output", "auxdata", "ancillary", "config")) {
        $candidates += @{ Role = $sub; Prefix = "$repoNorm/data/$sub" }
        $candidates += @{ Role = $sub; Prefix = "data/$sub" }
    }
    $bestRole = ""
    $bestRel = ""
    $bestLen = 0
    foreach ($c in $candidates) {
        $rel = Strip-PathPrefix $norm $c.Prefix
        if ($null -eq $rel) { continue }
        $len = $c.Prefix.Length
        if ($len -gt $bestLen -or ($len -eq $bestLen -and $c.Role -eq $Role)) {
            $bestRole = $c.Role
            $bestRel = $rel
            $bestLen = $len
        }
    }
    if ($bestRole) {
        if ($bestRel) { return "/data/$bestRole/$bestRel" }
        return "/data/$bestRole"
    }

    if ($norm.StartsWith("/") -or $norm -match '^[A-Za-z]:($|/)') {
        [Console]::Error.WriteLine((Msg "Path is outside mounted Polymer data folders (use a relative name, data/input/..., data/output/..., or /data/...): $RawPath" "Il percorso e' fuori dalle cartelle Polymer montate (usa un nome relativo, data/input/..., data/output/..., oppure /data/...): $RawPath"))
        return $null
    }

    return "/data/$Role/$norm"
}

function Invoke-InContainer {
    param([string[]]$CmdArgs)
    $Script:LastCliExitCode = 1
    if (-not (Ensure-Docker)) { return }
    $cArgs = Get-ComposeArgs
    $isInteractive = (-not [Console]::IsInputRedirected) -and (-not [Console]::IsOutputRedirected)

    if (Test-ContainerRunning) {
        $execFlags = @()
        if ($isInteractive) { $execFlags += "-it" }
        & docker exec @execFlags -e "HOME=/data/config" $Container @CmdArgs
        $Script:LastCliExitCode = $LASTEXITCODE
        return
    }

    $null = & docker image inspect "polymer-gui:local" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "${C_YELLOW}! $(Msg "Docker image 'polymer-gui:local' is not built yet." "L'immagine Docker 'polymer-gui:local' non e' ancora stata costruita.")${C_RESET}"
        if ($isInteractive) {
            $ans = Read-Host (Msg "Build the Docker image now (first run 10-20 min)? [Y/n]" "Costruire l'immagine Docker ora (primo avvio 10-20 min)? [S/n]")
            if ($ans -eq "" -or $ans -match "^(y|yes|s|si)$") {
                $null = & docker image inspect $BaseImage 2>$null
                $hadBaseBeforePull = ($LASTEXITCODE -eq 0)
                if (-not (Test-HostRequirements "missing")) { return }
                if (-not (Test-DockerRequirements -ForceBuild "missing" -SkipHostDisk)) { return }
                if (-not (Prepull-Base)) { return }
                if (-not $hadBaseBeforePull) {
                    if (-not (Test-DockerBuildSpace -Mode "missing" -SkipHostDisk)) { return }
                }
                & docker compose @cArgs build | Out-Host
                if ($LASTEXITCODE -ne 0) { $Script:LastCliExitCode = $LASTEXITCODE; return }
                Save-LastBuildHash
            } else {
                Write-Host "${C_RED}x $(Msg "Image 'polymer-gui:local' is required. Run 'Start-Polymer-Windows.bat start' first." "Immagine 'polymer-gui:local' necessaria. Esegui prima 'Start-Polymer-Windows.bat start'.")${C_RESET}"
                return
            }
        } else {
            Write-Host "${C_RED}x $(Msg "Image 'polymer-gui:local' not found. Run 'Start-Polymer-Windows.bat start' or 'rebuild' first." "Immagine 'polymer-gui:local' non trovata. Esegui prima 'Start-Polymer-Windows.bat start' o 'rebuild'.")${C_RESET}"
            return
        }
    }

    $runFlags = @("--rm", "--no-deps", "--entrypoint=", "-e", "HOME=/data/config")
    if (-not $isInteractive) {
        $runFlags += "-T"
    }
    & docker compose @cArgs run @runFlags polymer @CmdArgs
    $Script:LastCliExitCode = $LASTEXITCODE
}

function Show-CliHelp {
    if ($Script:UiLang -eq "it") {
        Write-Host "${C_BTEAL}Polymer CLI ufficiale (nel container Docker)${C_RESET}"
        Write-Host ""
        Write-Host "${C_BOLD}Uso:${C_RESET} start-polymer-Windows.bat cli <sottocomando> [opzioni...]"
        Write-Host "     (o in PowerShell: .\start-polymer-Windows.ps1 cli <sottocomando> [opzioni...])"
        Write-Host ""
        Write-Host "${C_BOLD}Sottocomandi:${C_RESET}"
        Write-Host "  ${C_TEAL}polymer${C_RESET} <input> [<output.nc> | -o <dir_out>] [-j N] [--roi y=...,x=...] [-p k=v]"
        Write-Host "      Esegue la CLI ufficiale v5 (polymer.cli:main -> run_polymer)"
        Write-Host "  ${C_TEAL}polymer-v4${C_RESET} <input> <output> [-fmt hdf4|netcdf4|autodetect]"
        Write-Host "      Esegue la CLI legacy v4 (polymer.v4.cli:main -> run_atm_corr)"
        Write-Host "  ${C_TEAL}get_auxdata${C_RESET} | auxdata"
        Write-Host "      Scarica le tabelle ausiliarie statiche in /data/auxdata/static"
        Write-Host "  ${C_TEAL}ancillary_era5${C_RESET} | era5 <YYYY-MM-DD> <YYYY-MM-DD> [--time_resolution N]"
        Write-Host "      Scarica i dati meteo Copernicus ERA5 (polymer.v4.ancillary_era5)"
        Write-Host "  ${C_TEAL}postprocess_olci${C_RESET} | olci <file.nc> <dir_out> [opzioni]"
        Write-Host "      Applica i flag OLCI STREAK e CLOUD_EDGE (polymer.postprocess_olci)"
        Write-Host "  ${C_TEAL}postprocess_modis${C_RESET} | modis <file.nc> <dir_out> [opzioni]"
        Write-Host "      Applica la maschera nuvole MODIS (polymer.v4.postprocess_modis)"
        Write-Host "  ${C_TEAL}postprocess_viirs${C_RESET} | viirs <file.nc> <dir_out> [opzioni]"
        Write-Host "      Applica la maschera nuvole VIIRS (polymer.v4.postprocess_viirs)"
        Write-Host "  ${C_TEAL}shell${C_RESET}"
        Write-Host "      Apre una shell bash interattiva nell'ambiente conda 'polymer'"
        Write-Host "  ${C_TEAL}exec${C_RESET} <comando...>"
        Write-Host "      Esegue un comando libero nell'ambiente conda 'polymer'"
        Write-Host "  ${C_TEAL}help${C_RESET}"
        Write-Host "      Mostra questo aiuto"
        Write-Host ""
        Write-Host "${C_BOLD}Mappatura percorsi:${C_RESET}"
        Write-Host "  * I nomi relativi per input/output puntano a /data/input/ e /data/output/"
        Write-Host "  * I percorsi sotto data\input\... o data\output\... (o dirs.env) sono tradotti"
        Write-Host "  * I percorsi che iniziano gia' con /data/... restano invariati"
    } else {
        Write-Host "${C_BTEAL}Official Polymer CLI (inside Docker container)${C_RESET}"
        Write-Host ""
        Write-Host "${C_BOLD}Usage:${C_RESET} start-polymer-Windows.bat cli <subcommand> [options...]"
        Write-Host "       (or in PowerShell: .\start-polymer-Windows.ps1 cli <subcommand> [options...])"
        Write-Host ""
        Write-Host "${C_BOLD}Subcommands:${C_RESET}"
        Write-Host "  ${C_TEAL}polymer${C_RESET} <input> [<output.nc> | -o <dir_out>] [-j N] [--roi y=...,x=...] [-p k=v]"
        Write-Host "      Run official v5 CLI (polymer.cli:main -> run_polymer)"
        Write-Host "  ${C_TEAL}polymer-v4${C_RESET} <input> <output> [-fmt hdf4|netcdf4|autodetect]"
        Write-Host "      Run legacy v4 CLI (polymer.v4.cli:main -> run_atm_corr)"
        Write-Host "  ${C_TEAL}get_auxdata${C_RESET} | auxdata"
        Write-Host "      Download static auxiliary data into /data/auxdata/static"
        Write-Host "  ${C_TEAL}ancillary_era5${C_RESET} | era5 <YYYY-MM-DD> <YYYY-MM-DD> [--time_resolution N]"
        Write-Host "      Download Copernicus ERA5 ancillary data (polymer.v4.ancillary_era5)"
        Write-Host "  ${C_TEAL}postprocess_olci${C_RESET} | olci <file.nc> <dir_out> [options]"
        Write-Host "      Add OLCI STREAK and CLOUD_EDGE flags (polymer.postprocess_olci)"
        Write-Host "  ${C_TEAL}postprocess_modis${C_RESET} | modis <file.nc> <dir_out> [options]"
        Write-Host "      Add MODIS CLOUD_EDGE and POSTFILTER mask (polymer.v4.postprocess_modis)"
        Write-Host "  ${C_TEAL}postprocess_viirs${C_RESET} | viirs <file.nc> <dir_out> [options]"
        Write-Host "      Add VIIRS CLOUD_EDGE cloud mask (polymer.v4.postprocess_viirs)"
        Write-Host "  ${C_TEAL}shell${C_RESET}"
        Write-Host "      Open an interactive bash shell inside the 'polymer' conda environment"
        Write-Host "  ${C_TEAL}exec${C_RESET} <command...>"
        Write-Host "      Run an arbitrary command inside the 'polymer' conda environment"
        Write-Host "  ${C_TEAL}help${C_RESET}"
        Write-Host "      Show this help"
        Write-Host ""
        Write-Host "${C_BOLD}Path mapping:${C_RESET}"
        Write-Host "  * Relative names for input/output map to /data/input/ and /data/output/"
        Write-Host "  * Paths under data\input\... or data\output\... (or dirs.env) are translated"
        Write-Host "  * Paths already starting with /data/... are kept unchanged"
    }
}

function Invoke-CliPolymer {
    param([string[]]$SubArgs = @())
    $mappedArgs = @()
    $posIdx = 0
    $expectVal = $false
    $expectDirOut = $false
    $valFlags = @("--ext", "-j", "--multiprocessing", "--roi", "--chunks", "--if-exists", "-p", "--param")
    foreach ($arg in $SubArgs) {
        if ($expectDirOut) {
            $m = Resolve-ContainerPath "output" $arg
            if (-not $m) { $Script:LastCliExitCode = 1; return }
            $mappedArgs += $m
            $expectDirOut = $false
            continue
        }
        if ($expectVal) {
            $mappedArgs += $arg
            $expectVal = $false
            continue
        }
        if ($arg -eq "-o" -or $arg -eq "--dir-out") {
            $mappedArgs += $arg
            $expectDirOut = $true
        } elseif ($arg.StartsWith("--dir-out=")) {
            $rawDir = $arg.Substring("--dir-out=".Length)
            $m = Resolve-ContainerPath "output" $rawDir
            if (-not $m) { $Script:LastCliExitCode = 1; return }
            $mappedArgs += "--dir-out=$m"
        } elseif ($valFlags -contains $arg) {
            $mappedArgs += $arg
            $expectVal = $true
        } elseif ($arg.StartsWith("-")) {
            $mappedArgs += $arg
        } else {
            if ($posIdx -eq 0) {
                $m = Resolve-ContainerPath "input" $arg
                if (-not $m) { $Script:LastCliExitCode = 1; return }
                $mappedArgs += $m
            } elseif ($posIdx -eq 1) {
                $m = Resolve-ContainerPath "output" $arg
                if (-not $m) { $Script:LastCliExitCode = 1; return }
                $mappedArgs += $m
            } else {
                $mappedArgs += $arg
            }
            $posIdx++
        }
    }
    $pyCmd = "import sys; sys.path.insert(0, '/app'); import credentials as _c; from polymer.cli import main; _c.run_with_earthdata(main, sys.argv[1:])"
    $cmd = @("micromamba", "run", "-n", "polymer", "python", "-c", $pyCmd) + $mappedArgs
    Invoke-InContainer $cmd
}

function Invoke-CliPolymerV4 {
    param([string[]]$SubArgs = @())
    $mappedArgs = @()
    $posIdx = 0
    $expectFmt = $false
    foreach ($arg in $SubArgs) {
        if ($expectFmt) {
            $mappedArgs += $arg
            $expectFmt = $false
            continue
        }
        if ($arg -eq "-fmt") {
            $mappedArgs += $arg
            $expectFmt = $true
        } elseif ($arg.StartsWith("-")) {
            $mappedArgs += $arg
        } else {
            if ($posIdx -eq 0) {
                $m = Resolve-ContainerPath "input" $arg
                if (-not $m) { $Script:LastCliExitCode = 1; return }
                $mappedArgs += $m
            } elseif ($posIdx -eq 1) {
                $m = Resolve-ContainerPath "output" $arg
                if (-not $m) { $Script:LastCliExitCode = 1; return }
                $mappedArgs += $m
            } else {
                $mappedArgs += $arg
            }
            $posIdx++
        }
    }
    $pyCmd = "import sys; sys.path.insert(0, '/app'); import credentials as _c; from polymer.v4.cli import main; _c.run_with_earthdata(main, sys.argv[1:])"
    $cmd = @("micromamba", "run", "-n", "polymer", "python", "-c", $pyCmd) + $mappedArgs
    Invoke-InContainer $cmd
}

function Invoke-CliPostprocess {
    param(
        [string]$ModuleName,
        [string[]]$ValFlags,
        [string[]]$SubArgs = @()
    )
    $mappedArgs = @()
    $posIdx = 0
    $expectVal = $false
    $outDir = ""
    foreach ($arg in $SubArgs) {
        if ($expectVal) {
            $mappedArgs += $arg
            $expectVal = $false
            continue
        }
        if ($ValFlags -contains $arg) {
            $mappedArgs += $arg
            $expectVal = $true
        } elseif ($arg.StartsWith("-")) {
            $mappedArgs += $arg
        } else {
            if ($posIdx -eq 0) {
                $m = Resolve-ContainerPath "output" $arg
                if (-not $m) { $Script:LastCliExitCode = 1; return }
                $mappedArgs += $m
            } elseif ($posIdx -eq 1) {
                $m = Resolve-ContainerPath "output" $arg
                if (-not $m) { $Script:LastCliExitCode = 1; return }
                $outDir = $m
                $mappedArgs += $m
            } else {
                $mappedArgs += $arg
            }
            $posIdx++
        }
    }

    if ($outDir) {
        $hostDirs = Resolve-HostDirs
        $hostOut = $hostDirs.Output.Replace("/", "\")
        if ($outDir -eq "/data/output") {
            if (-not (Test-Path -LiteralPath $hostOut)) { New-Item -ItemType Directory -Path $hostOut -Force | Out-Null }
        } elseif ($outDir.StartsWith("/data/output/")) {
            $relSub = $outDir.Substring("/data/output/".Length).Replace("/", "\")
            $targetHost = Join-Path $hostOut $relSub
            if (-not (Test-Path -LiteralPath $targetHost)) { New-Item -ItemType Directory -Path $targetHost -Force | Out-Null }
        }
    }

    $cmd = @("micromamba", "run", "-n", "polymer", "python", "-m", $ModuleName) + $mappedArgs
    Invoke-InContainer $cmd
}

function Invoke-CliPostprocessOlci {
    param([string[]]$SubArgs = @())
    $valFlags = @("--size", "--kernel", "--datasets")
    Invoke-CliPostprocess "polymer.postprocess_olci" $valFlags $SubArgs
}

function Invoke-CliPostprocessModis {
    param([string[]]$SubArgs = @())
    $valFlags = @("--thres_Rcloud", "--thres_Rcloud_std", "--kernel", "--dilate_l1_invalid", "--thres_postfilter_std", "--postfilter_kernel", "--datasets")
    Invoke-CliPostprocess "polymer.v4.postprocess_modis" $valFlags $SubArgs
}

function Invoke-CliPostprocessViirs {
    param([string[]]$SubArgs = @())
    $valFlags = @("--thres_Rcloud", "--thres_Rnir", "--thres_Rgli", "--thres_Rcloud_std", "--datasets")
    Invoke-CliPostprocess "polymer.v4.postprocess_viirs" $valFlags $SubArgs
}

function Do-Cli {
    param([string[]]$SubArgs = @())
    $Script:LastCliExitCode = 0
    if ($SubArgs.Count -eq 0) {
        Show-CliHelp
        return
    }
    $sub = [string]$SubArgs[0]
    $rest = @()
    if ($SubArgs.Count -gt 1) {
        for ($k = 1; $k -lt $SubArgs.Count; $k++) {
            $rest += [string]$SubArgs[$k]
        }
    }
    switch ($sub.ToLower()) {
        ""          { Show-CliHelp }
        "help"      { Show-CliHelp }
        "-h"        { Show-CliHelp }
        "--help"    { Show-CliHelp }
        "polymer"   { Invoke-CliPolymer $rest }
        "polymer-v4" { Invoke-CliPolymerV4 $rest }
        "polymer_v4" { Invoke-CliPolymerV4 $rest }
        "v4"         { Invoke-CliPolymerV4 $rest }
        "get_auxdata" { Invoke-InContainer (@("micromamba", "run", "-n", "polymer", "python", "-m", "polymer.get_auxdata") + $rest) }
        "auxdata"     { Invoke-InContainer (@("micromamba", "run", "-n", "polymer", "python", "-m", "polymer.get_auxdata") + $rest) }
        "ancillary_era5" { Invoke-InContainer (@("micromamba", "run", "-n", "polymer", "python", "-c", $Script:Era5PyCmd) + $rest) }
        "era5"           { Invoke-InContainer (@("micromamba", "run", "-n", "polymer", "python", "-c", $Script:Era5PyCmd) + $rest) }
        "postprocess_olci"  { Invoke-CliPostprocessOlci $rest }
        "olci"              { Invoke-CliPostprocessOlci $rest }
        "postprocess_modis" { Invoke-CliPostprocessModis $rest }
        "modis"             { Invoke-CliPostprocessModis $rest }
        "postprocess_viirs" { Invoke-CliPostprocessViirs $rest }
        "viirs"             { Invoke-CliPostprocessViirs $rest }
        "shell"     { Invoke-InContainer (@("micromamba", "run", "-n", "polymer", "bash") + $rest) }
        "exec" {
            if ($rest.Count -eq 0) {
                Write-Host "${C_RED}x $(Msg "Missing command for 'cli exec'." "Comando mancante per 'cli exec'.")${C_RESET}"
                Show-CliHelp
                $Script:LastCliExitCode = 1
                return
            }
            Invoke-InContainer (@("micromamba", "run", "-n", "polymer") + $rest)
        }
        default {
            Write-Host "${C_RED}x $(Msg 'Unknown Polymer CLI subcommand:' 'Sottocomando Polymer CLI sconosciuto:') $sub${C_RESET}"
            Write-Host ""
            Show-CliHelp
            $Script:LastCliExitCode = 1
        }
    }
}

# ------------------------------------------------------------------ Interactive TUI
$Script:TuiMsg = ""
$Script:TuiMsgKind = "info"
$Script:TuiDockerInstalled = $true
$Script:TuiDockerOk = $false
$Script:TuiRunning = $false
$Script:TuiStats = ""
$Script:TuiUpdateAvail = ""
$Script:TuiRebuildMode = "none"
$Script:TuiFreeDiskMb = -1

function Update-TuiStatus {
    param([bool]$ProbeVm = $false)
    $Script:TuiDockerInstalled = (Test-DockerInstalled) -and (Test-DockerCompose)
    $Script:TuiDockerOk = $false
    $Script:TuiRunning = $false
    $Script:TuiStats = ""
    $Script:TuiRebuildMode = "none"
    $Script:TuiFreeDiskMb = Get-DockerHostFreeMb
    Update-CachedUpdateStatus
    if ($Script:TuiDockerInstalled -and (Test-DockerReady)) {
        $Script:TuiDockerOk = $true
        $Script:TuiRebuildMode = Get-RebuildMode "auto"
        if ($ProbeVm) {
            $vmMb = Get-DockerVmFreeMb
            if ($vmMb -ge 0 -and ($Script:TuiFreeDiskMb -lt 0 -or $vmMb -lt $Script:TuiFreeDiskMb)) {
                $Script:TuiFreeDiskMb = $vmMb
            }
        }
        if (Test-ContainerRunning) {
            $Script:TuiRunning = $true
            $st = (& docker stats --no-stream --format "{{.MemUsage}} ({{.MemPerc}}) | CPU {{.CPUPerc}}" $Container 2>$null)
            if ($LASTEXITCODE -eq 0 -and $st) {
                $Script:TuiStats = ($st -join "").Trim()
            }
        }
    } else {
        $Script:TuiRebuildMode = Get-AnticipatedRebuildBeforeDocker "auto"
    }
}

function Pad-RightExact {
    param([string]$Text, [int]$Width)
    if ($null -eq $Text) { $Text = "" }
    if ($Text.Length -gt $Width) {
        $Text = $Text.Substring(0, $Width)
    }
    return $Text.PadRight($Width)
}

function Draw-Tui {
    param([int]$Selected)
    $w = 68
    $bar = ([string][char]0x2500) * $w
    $tl = [char]0x250C; $tr = [char]0x2510
    $bl = [char]0x2514; $br = [char]0x2518
    $vt = [char]0x2502
    $ml = [char]0x251C; $mr = [char]0x2524
    $clr = if ($Script:UseAnsi) { "$ESC[K" } else { "" }

    if ($Script:UseAnsi) {
        [Console]::Write("$ESC[H")
    } else {
        try { [Console]::Clear() } catch {}
    }

    $subtitle = Msg "Atmospheric corrector" "Correttore atmosferico"
    $forkLine = Msg "Fork of original Polymer by HYGEOS (unofficial)" "Fork di Polymer originale di HYGEOS (non ufficiale)"
    $creditsLine = "HYGEOS (Polymer) - Francesco Tarini (@frabolla)"

    $art1 = ' ___   ___  _    __   ____  __ ___ ___ '
    $art2 = '| _ \ / _ \| |   \ \ / /  \/  | __| _ \'
    $art3 = '|  _/| (_) | |__  \ V /| |\/| | _||   /'
    $art4 = '|_|   \___/|____|  |_| |_|  |_|___|_|_\'

    $lblDocker = Msg "Docker        " "Docker        "
    $lblCont   = Msg "Container     " "Container     "
    $lblUi     = Msg "Web UI        " "Web UI        "
    $lblRes    = Msg "Resources     " "Risorse       "
    $lblImg    = Msg "Image / Disk  " "Immagine/Disco"
    $lblDirs   = Msg "Folders       " "Cartelle      "

    $lines = [System.Collections.Generic.List[string]]::new()
    $lines.Add("$C_TEAL$tl$bar$tr$C_RESET$clr")
    $lines.Add("$C_TEAL$vt$C_RESET  ${C_BTEAL}$(Pad-RightExact $art1 42)${C_RESET}${C_BOLD}$(Pad-RightExact 'DOCKER' 22)${C_RESET}  $C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$vt$C_RESET  ${C_BTEAL}$(Pad-RightExact $art2 42)${C_RESET}${C_TEAL}$(Pad-RightExact "v$Version" 22)${C_RESET}  $C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$vt$C_RESET  ${C_BTEAL}$(Pad-RightExact $art3 42)${C_RESET}${C_DIM}$(Pad-RightExact $subtitle 22)${C_RESET}  $C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$vt$C_RESET  ${C_BTEAL}$(Pad-RightExact $art4 42)${C_RESET}$(Pad-RightExact '' 22)  $C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$ml$bar$mr$C_RESET$clr")
    $lines.Add("$C_TEAL$vt$C_RESET  ${C_YELLOW}[FORK]${C_RESET} ${C_BOLD}$(Pad-RightExact $forkLine 59)$C_RESET$C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$vt$C_RESET  Original repo  : ${C_BTEAL}$(Pad-RightExact $UpstreamRepo 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$vt$C_RESET  $(Msg 'Credits       ' 'Crediti       ') : ${C_DIM}$(Pad-RightExact $creditsLine 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$ml$bar$mr$C_RESET$clr")

    if (-not $Script:TuiDockerInstalled) {
        $dTxt = Msg "x Docker Desktop not installed" "x Docker Desktop non installato"
        $lines.Add("$C_TEAL$vt$C_RESET  $lblDocker : $C_RED$(Pad-RightExact $dTxt 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
    } elseif ($Script:TuiDockerOk) {
        $dTxt = Msg "* Running" "* Attivo"
        $lines.Add("$C_TEAL$vt$C_RESET  $lblDocker : $C_GREEN$(Pad-RightExact $dTxt 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
    } else {
        $dTxt = if (Find-DockerDesktopExe) {
            Msg "o Stopped (auto-starts on Start)" "o Fermo (avvio auto su Avvia)"
        } else {
            Msg "o Stopped (open Docker Desktop)" "o Fermo (apri Docker Desktop)"
        }
        $lines.Add("$C_TEAL$vt$C_RESET  $lblDocker : $C_YELLOW$(Pad-RightExact $dTxt 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
    }

    if ($Script:TuiRunning) {
        $cTxt = Msg "* RUNNING" "* IN ESECUZIONE"
        $lines.Add("$C_TEAL$vt$C_RESET  $lblCont : $C_GREEN$(Pad-RightExact $cTxt 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
        $lines.Add("$C_TEAL$vt$C_RESET  $lblUi : $C_BTEAL$(Pad-RightExact $Url 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
        if ($Script:TuiStats) {
            $lines.Add("$C_TEAL$vt$C_RESET  $lblRes : $C_DIM$(Pad-RightExact $Script:TuiStats 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
        }
    } else {
        $cTxt = Msg "o STOPPED" "o FERMO"
        $lines.Add("$C_TEAL$vt$C_RESET  $lblCont : $C_DIM$(Pad-RightExact $cTxt 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
        $lines.Add("$C_TEAL$vt$C_RESET  $lblUi : $C_DIM$(Pad-RightExact "$Url (offline)" 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
    }

    $imgCol = $C_GREEN
    $imgTxt = ""
    $freeSfx = ""
    $freeGb = 0.0
    if ($Script:TuiFreeDiskMb -ge 0) {
        $freeGb = [math]::Round($Script:TuiFreeDiskMb / 1024.0, 1)
        $freeSfx = " | $(Msg "$freeGb GB free" "$freeGb GB liberi")"
    }
    switch ($Script:TuiRebuildMode) {
        "none" {
            if ($Script:TuiFreeDiskMb -ge 0 -and $Script:TuiFreeDiskMb -lt $Script:WarnRuntimeDataMb) {
                $imgCol = $C_YELLOW
                $imgTxt = Msg "! Ready | low disk ($freeGb GB free)" "! Pronta | poco spazio ($freeGb GB liberi)"
            } else {
                $imgCol = $C_GREEN
                $imgTxt = "$(Msg 'v Ready' 'v Pronta')$freeSfx"
            }
        }
        "light" {
            if ($Script:TuiFreeDiskMb -ge 0 -and $Script:TuiFreeDiskMb -lt $Script:MinBuildLightMb) {
                $imgCol = $C_RED
                $imgTxt = Msg "x Rebuild needs 1.5 GB ($freeGb GB free)" "x Rebuild: servono 1.5 GB ($freeGb GB)"
            } else {
                $imgCol = $C_YELLOW
                $imgTxt = "$(Msg '* App update (~1.5 GB)' '* Rebuild app (~1.5 GB)')$freeSfx"
            }
        }
        default {
            if ($Script:TuiFreeDiskMb -ge 0 -and $Script:TuiFreeDiskMb -lt $Script:MinBuildFullMb) {
                $imgCol = $C_RED
                $imgTxt = Msg "x Build needs ~8 GB | only $freeGb GB!" "x Build richiede ~8 GB | solo $freeGb GB!"
            } else {
                $imgCol = $C_YELLOW
                $imgTxt = "$(Msg 'o Build needed (~8 GB)' 'o Build richiesta (~8 GB)')$freeSfx"
            }
        }
    }
    $lines.Add("$C_TEAL$vt$C_RESET  $lblImg : $imgCol$(Pad-RightExact $imgTxt 49)$C_RESET$C_TEAL$vt$C_RESET$clr")

    $dirsEnv = Join-Path $RepoRoot "data\config\dirs.env"
    $dirsTxt = if (Test-Path -LiteralPath $dirsEnv) {
        Msg "custom (data\config\dirs.env)" "personalizzate (data\config\dirs.env)"
    } else {
        Msg "default (.\data)" "predefinite (.\data)"
    }
    $lines.Add("$C_TEAL$vt$C_RESET  $lblDirs : $C_DIM$(Pad-RightExact $dirsTxt 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
    if ($Script:TuiUpdateAvail) {
        $lblUpd = Msg "Update        " "Aggiornamento "
        $updTxt = Msg "v$($Script:TuiUpdateAvail) available (press u)" "v$($Script:TuiUpdateAvail) disponibile (premi u)"
        $lines.Add("$C_TEAL$vt$C_RESET  $lblUpd : $C_YELLOW$(Pad-RightExact $updTxt 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
    }
    $lines.Add("$C_TEAL$ml$bar$mr$C_RESET$clr")

    $firstLabel = if ($Script:TuiRunning) {
        Msg "Open Polymer in browser" "Apri Polymer nel browser"
    } else {
        Msg "Start Polymer and open browser" "Avvia Polymer e apri browser"
    }
    $langLabel = if ($Script:UiLang -eq "it") {
        "Change language (Italiano -> English)"
    } else {
        "Change language (English -> Italiano)"
    }

    $items = @(
        "1  $firstLabel",
        "2  $(Msg 'Restart container' 'Riavvia container')",
        "3  $(Msg 'Stop container' 'Ferma container')",
        "4  $(Msg 'Clean rebuild image and start' 'Ricostruisci immagine da zero e avvia')",
        "5  $(Msg 'Live container logs' 'Log in tempo reale')",
        "6  $(Msg 'System, RAM & disk space check' 'Verifica sistema, RAM e spazio disco')",
        "7  $(Msg 'Select Input/Output folders' 'Scegli cartelle Input/Output')",
        "8  $(Msg 'About, credits & original repo' 'Informazioni, crediti e repo originale')",
        "9  $langLabel",
        "c  $(Msg 'Official Polymer CLI (terminal)' 'Polymer CLI ufficiale (terminale)')",
        "u  $(Msg 'Check / update Polymer-GUI' 'Controlla / aggiorna Polymer-GUI')",
        "q  $(Msg 'Quit' 'Esci')"
    )

    for ($i = 0; $i -lt $items.Count; $i++) {
        $padded = Pad-RightExact $items[$i] 64
        if ($i -eq $Selected) {
            $lines.Add("$C_TEAL$vt$C_RESET $C_SEL> $padded $C_RESET$C_TEAL$vt$C_RESET$clr")
        } else {
            $lines.Add("$C_TEAL$vt$C_RESET    $padded$C_TEAL$vt$C_RESET$clr")
        }
    }

    $lines.Add("$C_TEAL$bl$bar$br$C_RESET$clr")

    if ($Script:TuiMsg) {
        $mc = $C_TEAL
        if ($Script:TuiMsgKind -eq "ok") { $mc = $C_GREEN }
        elseif ($Script:TuiMsgKind -eq "err") { $mc = $C_RED }
        $lines.Add("  $mc$($Script:TuiMsg)$C_RESET$clr")
    } else {
        $lines.Add($clr)
    }
    $hint = Msg "Up/Down Move  |  Enter Run  |  1-9,c,u Shortcut  |  q Quit" "Su/Giu Muovi  |  Invio Esegui  |  1-9,c,u Tasto rapido  |  q Esci"
    $lines.Add("  $C_DIM$hint$C_RESET$clr")

    $tail = if ($Script:UseAnsi) { "$ESC[J$ESC[?2026l" } else { "" }
    $head = if ($Script:UseAnsi) { "$ESC[?2026h" } else { "" }
    [Console]::Write($head + ($lines -join "`n") + "`n" + $tail)
}

$Script:TuiCliMsg = ""
$Script:TuiCliMsgKind = "info"

function Draw-CliTui {
    param([int]$Selected)
    $w = 68
    $bar = ([string][char]0x2500) * $w
    $tl = [char]0x250C; $tr = [char]0x2510
    $bl = [char]0x2514; $br = [char]0x2518
    $vt = [char]0x2502
    $ml = [char]0x251C; $mr = [char]0x2524
    $clr = if ($Script:UseAnsi) { "$ESC[K" } else { "" }

    if ($Script:UseAnsi) {
        [Console]::Write("$ESC[H")
    } else {
        try { [Console]::Clear() } catch {}
    }

    $subtitle = Msg "Official Polymer CLI" "CLI ufficiale Polymer"
    $lblCont = Msg "Container     " "Container     "
    $lblDirs = Msg "Input / Output" "Input / Output"

    $art1 = ' ___   ___  _    __   ____  __ ___ ___ '
    $art2 = '| _ \ / _ \| |   \ \ / /  \/  | __| _ \'
    $art3 = '|  _/| (_) | |__  \ V /| |\/| | _||   /'
    $art4 = '|_|   \___/|____|  |_| |_|  |_|___|_|_\'

    $lines = [System.Collections.Generic.List[string]]::new()
    $lines.Add("$C_TEAL$tl$bar$tr$C_RESET$clr")
    $lines.Add("$C_TEAL$vt$C_RESET  ${C_BTEAL}$(Pad-RightExact $art1 42)${C_RESET}${C_BOLD}$(Pad-RightExact 'TERMINAL CLI' 22)${C_RESET}  $C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$vt$C_RESET  ${C_BTEAL}$(Pad-RightExact $art2 42)${C_RESET}${C_TEAL}$(Pad-RightExact "v$Version" 22)${C_RESET}  $C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$vt$C_RESET  ${C_BTEAL}$(Pad-RightExact $art3 42)${C_RESET}${C_DIM}$(Pad-RightExact $subtitle 22)${C_RESET}  $C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$vt$C_RESET  ${C_BTEAL}$(Pad-RightExact $art4 42)${C_RESET}$(Pad-RightExact '' 22)  $C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$ml$bar$mr$C_RESET$clr")

    if ($Script:TuiRunning) {
        $cTxt = Msg "* RUNNING (uses docker exec)" "* IN ESECUZIONE (usa docker exec)"
        $lines.Add("$C_TEAL$vt$C_RESET  $lblCont : $C_GREEN$(Pad-RightExact $cTxt 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
    } else {
        $cTxt = Msg "o STOPPED (uses ephemeral run)" "o FERMO (usa container temporaneo)"
        $lines.Add("$C_TEAL$vt$C_RESET  $lblCont : $C_DIM$(Pad-RightExact $cTxt 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
    }

    $dirsEnv = Join-Path $RepoRoot "data\config\dirs.env"
    $dirsTxt = if (Test-Path -LiteralPath $dirsEnv) {
        Msg "custom (data\config\dirs.env)" "personalizzate (data\config\dirs.env)"
    } else {
        Msg "default (.\data\input, .\data\output)" "predefinite (.\data\input, .\data\output)"
    }
    $lines.Add("$C_TEAL$vt$C_RESET  $lblDirs : $C_DIM$(Pad-RightExact $dirsTxt 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$ml$bar$mr$C_RESET$clr")

    $mapNote = Msg "Relative names map to /data/input and /data/output" "Nomi relativi mappati su /data/input e /data/output"
    $lines.Add("$C_TEAL$vt$C_RESET  $C_DIM$(Pad-RightExact $mapNote 64)$C_RESET  $C_TEAL$vt$C_RESET$clr")
    $lines.Add("$C_TEAL$ml$bar$mr$C_RESET$clr")

    $items = @(
        "1  $(Msg 'polymer (run L1 -> L2, v5 CLI)' 'polymer (elabora L1 -> L2, CLI v5)')",
        "2  $(Msg 'polymer-v4 (run L1 -> L2, legacy v4 CLI)' 'polymer-v4 (elabora L1 -> L2, CLI v4)')",
        "3  $(Msg 'polymer.get_auxdata (download auxdata)' 'polymer.get_auxdata (scarica dati aux)')",
        "4  $(Msg 'polymer.v4.ancillary_era5 (download ERA5)' 'polymer.v4.ancillary_era5 (scarica ERA5)')",
        "5  $(Msg 'polymer.postprocess_olci (OLCI streak)' 'polymer.postprocess_olci (streak OLCI)')",
        "6  $(Msg 'polymer.v4.postprocess_modis (MODIS)' 'polymer.v4.postprocess_modis (MODIS)')",
        "7  $(Msg 'polymer.v4.postprocess_viirs (VIIRS)' 'polymer.v4.postprocess_viirs (VIIRS)')",
        "8  $(Msg 'Interactive shell (polymer env)' 'Shell interattiva (ambiente polymer)')",
        "b  $(Msg 'Back to main menu' 'Torna al menu principale')"
    )

    for ($i = 0; $i -lt $items.Count; $i++) {
        $padded = Pad-RightExact $items[$i] 64
        if ($i -eq $Selected) {
            $lines.Add("$C_TEAL$vt$C_RESET $C_SEL> $padded $C_RESET$C_TEAL$vt$C_RESET$clr")
        } else {
            $lines.Add("$C_TEAL$vt$C_RESET    $padded$C_TEAL$vt$C_RESET$clr")
        }
    }

    $lines.Add("$C_TEAL$bl$bar$br$C_RESET$clr")

    if ($Script:TuiCliMsg) {
        $mc = $C_TEAL
        if ($Script:TuiCliMsgKind -eq "ok") { $mc = $C_GREEN }
        elseif ($Script:TuiCliMsgKind -eq "err") { $mc = $C_RED }
        $lines.Add("  $mc$($Script:TuiCliMsg)$C_RESET$clr")
    } else {
        $lines.Add($clr)
    }
    $hint = Msg "Up/Down Move  |  Enter Run  |  1-8 Shortcut  |  b/Esc Back" "Su/Giu Muovi  |  Invio Esegui  |  1-8 Tasto rapido  |  b/Esc Indietro"
    $lines.Add("  $C_DIM$hint$C_RESET$clr")

    $tail = if ($Script:UseAnsi) { "$ESC[J$ESC[?2026l" } else { "" }
    $head = if ($Script:UseAnsi) { "$ESC[?2026h" } else { "" }
    [Console]::Write($head + ($lines -join "`n") + "`n" + $tail)
}

function Invoke-CliWizardPolymer {
    $hostDirs = Resolve-HostDirs
    $hostIn = $hostDirs.Input.Replace("/", "\")
    Write-Host "${C_BTEAL}$(Msg 'Official Polymer CLI (v5: run_polymer)' 'Polymer CLI ufficiale (v5: run_polymer)')${C_RESET}"
    Write-Host "${C_DIM}$(Msg 'Input folder:' 'Cartella Input:') $hostIn${C_RESET}"
    Write-Host ""

    $products = @()
    if (Test-Path -LiteralPath $hostIn) {
        Get-ChildItem -LiteralPath $hostIn -Force -ErrorAction SilentlyContinue | ForEach-Object {
            if (-not $_.Name.StartsWith(".") -and $_.Name -ne "README.md") {
                $products += $_.Name
            }
        }
    }

    if ($products.Count -gt 0) {
        Write-Host "${C_BOLD}$(Msg 'Available products in Input:' 'Prodotti disponibili in Input:')${C_RESET}"
        for ($i = 0; $i -lt $products.Count; $i++) {
            Write-Host ("  [{0}] {1}" -f ($i + 1), $products[$i])
        }
        Write-Host ""
    } else {
        Write-Host "${C_YELLOW}! $(Msg "No products found in $hostIn (you can still enter a /data/... path)." "Nessun prodotto trovato in $hostIn (puoi comunque inserire un percorso /data/...).")${C_RESET}"
        Write-Host ""
    }

    $rawIn = Read-Host (Msg "Input product (number, name, or path; empty to cancel)" "Prodotto Input (numero, nome o percorso; vuoto per annullare)")
    if (-not $rawIn) {
        $Script:TuiCliMsg = Msg "Cancelled" "Operazione annullata"
        $Script:TuiCliMsgKind = "info"
        return
    }
    if ($products.Count -gt 0 -and $rawIn -match '^\d{1,9}$') {
        $num = [int]$rawIn
        if ($num -ge 1 -and $num -le $products.Count) {
            $rawIn = $products[$num - 1]
        }
    }

    $mappedIn = Resolve-ContainerPath "input" $rawIn
    if (-not $mappedIn) {
        Pause-Prompt
        $Script:TuiCliMsg = "x $(Msg 'Invalid input path' 'Percorso input non valido')"
        $Script:TuiCliMsgKind = "err"
        return
    }

    $baseName = ($mappedIn.TrimEnd("/") -split "/")[-1]
    $stem = $baseName -replace '\.(SEN3|SAFE|he5|hdf|h5|N1|nc|L1C|zip)$', ''
    $defOut = "${stem}_polymer.nc"

    $rawOut = Read-Host (Msg "Output file in /data/output/ [$defOut]" "File output in /data/output/ [$defOut]")
    if (-not $rawOut) { $rawOut = $defOut }
    $mappedOut = Resolve-ContainerPath "output" $rawOut
    if (-not $mappedOut) {
        Pause-Prompt
        $Script:TuiCliMsg = "x $(Msg 'Invalid output path' 'Percorso output non valido')"
        $Script:TuiCliMsgKind = "err"
        return
    }

    $jobsOpt = Read-Host (Msg "Threads -j (0=single, -1=all cores, N=threads) [-1]" "Thread -j (0=singolo, -1=tutti i core, N=thread) [-1]")
    if (-not $jobsOpt) { $jobsOpt = "-1" }

    Write-Host ""
    Write-Host "${C_TEAL}> polymer `"$mappedIn`" `"$mappedOut`" -j $jobsOpt --if-exists overwrite${C_RESET}"
    Write-Host ""
    Invoke-CliPolymer @($mappedIn, $mappedOut, "-j", $jobsOpt, "--if-exists", "overwrite")
    if ($Script:LastCliExitCode -eq 0) {
        $Script:TuiCliMsg = "v $(Msg 'polymer completed:' 'polymer completato:') $mappedOut"
        $Script:TuiCliMsgKind = "ok"
    } else {
        $Script:TuiCliMsg = "x $(Msg 'polymer failed' 'polymer fallito')"
        $Script:TuiCliMsgKind = "err"
    }
    Pause-Prompt
}

function Invoke-CliWizardPolymerV4 {
    $hostDirs = Resolve-HostDirs
    $hostIn = $hostDirs.Input.Replace("/", "\")
    Write-Host "${C_BTEAL}$(Msg 'Legacy Polymer v4 CLI (polymer.v4.cli: run_atm_corr)' 'Polymer CLI legacy v4 (polymer.v4.cli: run_atm_corr)')${C_RESET}"
    Write-Host "${C_DIM}$(Msg 'Input folder:' 'Cartella Input:') $hostIn${C_RESET}"
    Write-Host ""

    $products = @()
    if (Test-Path -LiteralPath $hostIn) {
        Get-ChildItem -LiteralPath $hostIn -Force -ErrorAction SilentlyContinue | ForEach-Object {
            if (-not $_.Name.StartsWith(".") -and $_.Name -ne "README.md") {
                $products += $_.Name
            }
        }
    }

    if ($products.Count -gt 0) {
        Write-Host "${C_BOLD}$(Msg 'Available products in Input:' 'Prodotti disponibili in Input:')${C_RESET}"
        for ($i = 0; $i -lt $products.Count; $i++) {
            Write-Host ("  [{0}] {1}" -f ($i + 1), $products[$i])
        }
        Write-Host ""
    }

    $rawIn = Read-Host (Msg "Input product (number, name, or path; empty to cancel)" "Prodotto Input (numero, nome o percorso; vuoto per annullare)")
    if (-not $rawIn) {
        $Script:TuiCliMsg = Msg "Cancelled" "Operazione annullata"
        $Script:TuiCliMsgKind = "info"
        return
    }
    if ($products.Count -gt 0 -and $rawIn -match '^\d{1,9}$') {
        $num = [int]$rawIn
        if ($num -ge 1 -and $num -le $products.Count) {
            $rawIn = $products[$num - 1]
        }
    }

    $mappedIn = Resolve-ContainerPath "input" $rawIn
    if (-not $mappedIn) {
        Pause-Prompt
        $Script:TuiCliMsg = "x $(Msg 'Invalid input path' 'Percorso input non valido')"
        $Script:TuiCliMsgKind = "err"
        return
    }

    $baseName = ($mappedIn.TrimEnd("/") -split "/")[-1]
    $stem = $baseName -replace '\.(SEN3|SAFE|he5|hdf|h5|N1|nc|L1C|zip)$', ''
    $defOut = "${stem}_polymer.nc"

    $rawOut = Read-Host (Msg "Output file in /data/output/ [$defOut]" "File output in /data/output/ [$defOut]")
    if (-not $rawOut) { $rawOut = $defOut }
    $mappedOut = Resolve-ContainerPath "output" $rawOut
    if (-not $mappedOut) {
        Pause-Prompt
        $Script:TuiCliMsg = "x $(Msg 'Invalid output path' 'Percorso output non valido')"
        $Script:TuiCliMsgKind = "err"
        return
    }

    $fmt = Read-Host (Msg "Format [autodetect/hdf4/netcdf4] (autodetect)" "Formato [autodetect/hdf4/netcdf4] (autodetect)")
    if (-not $fmt) { $fmt = "autodetect" }
    if (@("autodetect", "hdf4", "netcdf4") -notcontains $fmt) {
        Write-Host "${C_RED}x $(Msg 'Invalid format:' 'Formato non valido:') $fmt${C_RESET}"
        Pause-Prompt
        $Script:TuiCliMsg = "x $(Msg 'Invalid format' 'Formato non valido')"
        $Script:TuiCliMsgKind = "err"
        return
    }

    Write-Host ""
    Write-Host "${C_TEAL}> polymer-v4 `"$mappedIn`" `"$mappedOut`" -fmt $fmt${C_RESET}"
    Write-Host ""
    Invoke-CliPolymerV4 @($mappedIn, $mappedOut, "-fmt", $fmt)
    if ($Script:LastCliExitCode -eq 0) {
        $Script:TuiCliMsg = "v $(Msg 'polymer-v4 completed:' 'polymer-v4 completato:') $mappedOut"
        $Script:TuiCliMsgKind = "ok"
    } else {
        $Script:TuiCliMsg = "x $(Msg 'polymer-v4 failed' 'polymer-v4 fallito')"
        $Script:TuiCliMsgKind = "err"
    }
    Pause-Prompt
}

function Invoke-CliWizardAuxdata {
    Write-Host "${C_BTEAL}polymer.get_auxdata${C_RESET}"
    Write-Host "${C_DIM}$(Msg 'Downloads Polymer static auxiliary data (~1 GB) into /data/auxdata/static.' 'Scarica i dati ausiliari statici di Polymer (~1 GB) in /data/auxdata/static.')${C_RESET}"
    Write-Host ""
    $ans = Read-Host (Msg "Start download now? [Y/n]" "Avviare il download ora? [S/n]")
    if ($ans -eq "" -or $ans -match "^(y|yes|s|si)$") {
        Write-Host ""
        Invoke-InContainer @("micromamba", "run", "-n", "polymer", "python", "-m", "polymer.get_auxdata")
        if ($Script:LastCliExitCode -eq 0) {
            $Script:TuiCliMsg = "v $(Msg 'get_auxdata completed' 'get_auxdata completato')"
            $Script:TuiCliMsgKind = "ok"
        } else {
            $Script:TuiCliMsg = "x $(Msg 'get_auxdata failed' 'get_auxdata fallito')"
            $Script:TuiCliMsgKind = "err"
        }
        Pause-Prompt
    } else {
        $Script:TuiCliMsg = Msg "Cancelled" "Operazione annullata"
        $Script:TuiCliMsgKind = "info"
    }
}

function Invoke-CliWizardEra5 {
    Write-Host "${C_BTEAL}polymer.v4.ancillary_era5${C_RESET}"
    Write-Host "${C_DIM}$(Msg 'Downloads Copernicus ERA5 files into /data/ancillary/ERA5.' 'Scarica i file Copernicus ERA5 in /data/ancillary/ERA5.')${C_RESET}"
    $cdsEnc = Join-Path $RepoRoot "data\config\.cds.enc"
    $cdsapirc = Join-Path $RepoRoot "data\config\.cdsapirc"
    if (-not ((Test-Path -LiteralPath $cdsEnc) -or (Test-Path -LiteralPath $cdsapirc))) {
        Write-Host "${C_YELLOW}! $(Msg 'Warning: no Copernicus CDS key saved (configure Copernicus CDS in the Web UI Setup tab).' 'Attenzione: nessuna chiave Copernicus CDS salvata (configura Copernicus CDS nella scheda Setup della Web UI).')${C_RESET}"
    }
    Write-Host ""

    $d0 = Read-Host (Msg "Start date (YYYY-MM-DD, empty to cancel)" "Data inizio (YYYY-MM-DD, vuoto per annullare)")
    if (-not $d0) {
        $Script:TuiCliMsg = Msg "Cancelled" "Operazione annullata"
        $Script:TuiCliMsgKind = "info"
        return
    }
    if ($d0 -notmatch '^\d{4}-\d{2}-\d{2}$') {
        Write-Host "${C_RED}x $(Msg 'Invalid date format (expected YYYY-MM-DD).' 'Formato data non valido (atteso YYYY-MM-DD).')${C_RESET}"
        Pause-Prompt
        $Script:TuiCliMsg = "x $(Msg 'Invalid start date' 'Data inizio non valida')"
        $Script:TuiCliMsgKind = "err"
        return
    }

    $d1 = Read-Host (Msg "End date (YYYY-MM-DD) [$d0]" "Data fine (YYYY-MM-DD) [$d0]")
    if (-not $d1) { $d1 = $d0 }
    if ($d1 -notmatch '^\d{4}-\d{2}-\d{2}$') {
        Write-Host "${C_RED}x $(Msg 'Invalid date format (expected YYYY-MM-DD).' 'Formato data non valido (atteso YYYY-MM-DD).')${C_RESET}"
        Pause-Prompt
        $Script:TuiCliMsg = "x $(Msg 'Invalid end date' 'Data fine non valida')"
        $Script:TuiCliMsgKind = "err"
        return
    }

    $res = Read-Host (Msg "Time resolution in hours [1]" "Risoluzione temporale in ore [1]")
    if (-not $res) { $res = "1" }
    if ($res -notmatch '^[1-9]\d*$') {
        Write-Host "${C_RED}x $(Msg 'Time resolution must be a positive integer.' 'La risoluzione temporale deve essere un intero positivo.')${C_RESET}"
        Pause-Prompt
        $Script:TuiCliMsg = "x $(Msg 'Invalid time resolution' 'Risoluzione non valida')"
        $Script:TuiCliMsgKind = "err"
        return
    }

    Write-Host ""
    Write-Host "${C_TEAL}> python -m polymer.v4.ancillary_era5 $d0 $d1 --time_resolution $res${C_RESET}"
    Write-Host ""
    Invoke-InContainer (@("micromamba", "run", "-n", "polymer", "python", "-c", $Script:Era5PyCmd) + @($d0, $d1, "--time_resolution", $res))
    if ($Script:LastCliExitCode -eq 0) {
        $Script:TuiCliMsg = "v $(Msg 'ancillary_era5 completed' 'ancillary_era5 completato')"
        $Script:TuiCliMsgKind = "ok"
    } else {
        $Script:TuiCliMsg = "x $(Msg 'ancillary_era5 failed' 'ancillary_era5 fallito')"
        $Script:TuiCliMsgKind = "err"
    }
    Pause-Prompt
}

function Select-CliOutputNcFile {
    param([string]$ModuleTitle)
    $hostDirs = Resolve-HostDirs
    $hostOut = $hostDirs.Output.Replace("/", "\")
    Write-Host "${C_BTEAL}$ModuleTitle${C_RESET}"
    Write-Host "${C_DIM}$(Msg 'Output folder:' 'Cartella Output:') $hostOut${C_RESET}"
    Write-Host ""

    $ncFiles = @()
    if (Test-Path -LiteralPath $hostOut) {
        Get-ChildItem -LiteralPath $hostOut -Filter "*.nc" -File -ErrorAction SilentlyContinue | ForEach-Object {
            if (-not $_.Name.StartsWith(".")) { $ncFiles += $_.Name }
        }
    }

    if ($ncFiles.Count -gt 0) {
        Write-Host "${C_BOLD}$(Msg 'NetCDF files in Output:' 'File NetCDF in Output:')${C_RESET}"
        for ($i = 0; $i -lt $ncFiles.Count; $i++) {
            Write-Host ("  [{0}] {1}" -f ($i + 1), $ncFiles[$i])
        }
        Write-Host ""
    } else {
        Write-Host "${C_YELLOW}! $(Msg "No .nc files found in $hostOut (you can enter a /data/... path)." "Nessun file .nc trovato in $hostOut (puoi inserire un percorso /data/...).")${C_RESET}"
        Write-Host ""
    }

    $rawFile = Read-Host (Msg "Polymer L2 .nc file (number, name, or path; empty to cancel)" "File L2 .nc Polymer (numero, nome o percorso; vuoto per annullare)")
    if (-not $rawFile) {
        $Script:TuiCliMsg = Msg "Cancelled" "Operazione annullata"
        $Script:TuiCliMsgKind = "info"
        return $null
    }
    if ($ncFiles.Count -gt 0 -and $rawFile -match '^\d{1,9}$') {
        $num = [int]$rawFile
        if ($num -ge 1 -and $num -le $ncFiles.Count) {
            $rawFile = $ncFiles[$num - 1]
        }
    }
    return $rawFile
}

function Invoke-CliWizardOlci {
    $rawFile = Select-CliOutputNcFile "polymer.postprocess_olci"
    if (-not $rawFile) { return }

    $rawDir = Read-Host (Msg "Output directory in /data/output/ [olci_post]" "Cartella output in /data/output/ [olci_post]")
    if (-not $rawDir) { $rawDir = "olci_post" }

    $extra = @()
    $v = Read-Host (Msg "Optional --size [50 or none]" "Opzionale --size [50 o none]")
    if ($v) { $extra += @("--size", $v) }
    $v = Read-Host (Msg "Optional --kernel [auto, HxW, or none]" "Opzionale --kernel [auto, HxW o none]")
    if ($v) { $extra += @("--kernel", $v) }
    $v = Read-Host (Msg "Optional --datasets [comma-separated, Enter for all]" "Opzionale --datasets [separati da virgola, Invio per tutti]")
    if ($v) { $extra += @("--datasets", $v) }
    $v = Read-Host (Msg "Disable compression (--no-compress)? [y/N]" "Disabilitare compressione (--no-compress)? [s/N]")
    if ($v -match "^(y|yes|s|si)$") { $extra += "--no-compress" }

    Write-Host ""
    Invoke-CliPostprocessOlci (@($rawFile, $rawDir) + $extra)
    if ($Script:LastCliExitCode -eq 0) {
        $Script:TuiCliMsg = "v $(Msg 'postprocess_olci completed' 'postprocess_olci completato')"
        $Script:TuiCliMsgKind = "ok"
    } else {
        $Script:TuiCliMsg = "x $(Msg 'postprocess_olci failed' 'postprocess_olci fallito')"
        $Script:TuiCliMsgKind = "err"
    }
    Pause-Prompt
}

function Invoke-CliWizardModis {
    $rawFile = Select-CliOutputNcFile "polymer.v4.postprocess_modis"
    if (-not $rawFile) { return }

    $rawDir = Read-Host (Msg "Output directory in /data/output/ [modis_post]" "Cartella output in /data/output/ [modis_post]")
    if (-not $rawDir) { $rawDir = "modis_post" }

    $extra = @()
    $v = Read-Host (Msg "Optional --thres_Rcloud [0.027]" "Opzionale --thres_Rcloud [0.027]")
    if ($v) { $extra += @("--thres_Rcloud", $v) }
    $v = Read-Host (Msg "Optional --thres_Rcloud_std [0.004 or none]" "Opzionale --thres_Rcloud_std [0.004 o none]")
    if ($v) { $extra += @("--thres_Rcloud_std", $v) }
    $v = Read-Host (Msg "Optional --kernel [HxW or none, default none]" "Opzionale --kernel [HxW o none, default none]")
    if ($v) { $extra += @("--kernel", $v) }
    $v = Read-Host (Msg "Optional --dilate_l1_invalid [HxW or none, default 3x3]" "Opzionale --dilate_l1_invalid [HxW o none, default 3x3]")
    if ($v) { $extra += @("--dilate_l1_invalid", $v) }
    $v = Read-Host (Msg "Optional --thres_postfilter_std [0.004 or none]" "Opzionale --thres_postfilter_std [0.004 o none]")
    if ($v) { $extra += @("--thres_postfilter_std", $v) }
    $v = Read-Host (Msg "Optional --postfilter_kernel [HxW or none, default 3x5]" "Opzionale --postfilter_kernel [HxW o none, default 3x5]")
    if ($v) { $extra += @("--postfilter_kernel", $v) }
    $v = Read-Host (Msg "Optional --datasets [comma-separated, Enter for all]" "Opzionale --datasets [separati da virgola, Invio per tutti]")
    if ($v) { $extra += @("--datasets", $v) }
    $v = Read-Host (Msg "Disable compression (--no-compress)? [y/N]" "Disabilitare compressione (--no-compress)? [s/N]")
    if ($v -match "^(y|yes|s|si)$") { $extra += "--no-compress" }

    Write-Host ""
    Invoke-CliPostprocessModis (@($rawFile, $rawDir) + $extra)
    if ($Script:LastCliExitCode -eq 0) {
        $Script:TuiCliMsg = "v $(Msg 'postprocess_modis completed' 'postprocess_modis completato')"
        $Script:TuiCliMsgKind = "ok"
    } else {
        $Script:TuiCliMsg = "x $(Msg 'postprocess_modis failed' 'postprocess_modis fallito')"
        $Script:TuiCliMsgKind = "err"
    }
    Pause-Prompt
}

function Invoke-CliWizardViirs {
    $rawFile = Select-CliOutputNcFile "polymer.v4.postprocess_viirs"
    if (-not $rawFile) { return }

    $rawDir = Read-Host (Msg "Output directory in /data/output/ [viirs_post]" "Cartella output in /data/output/ [viirs_post]")
    if (-not $rawDir) { $rawDir = "viirs_post" }

    $extra = @()
    $v = Read-Host (Msg "Optional --thres_Rcloud [Enter to keep disabled]" "Opzionale --thres_Rcloud [Invio per disabilitato]")
    if ($v) { $extra += @("--thres_Rcloud", $v) }
    $v = Read-Host (Msg "Optional --thres_Rnir [0.05]" "Opzionale --thres_Rnir [0.05]")
    if ($v) { $extra += @("--thres_Rnir", $v) }
    $v = Read-Host (Msg "Optional --thres_Rgli [0.05]" "Opzionale --thres_Rgli [0.05]")
    if ($v) { $extra += @("--thres_Rgli", $v) }
    $v = Read-Host (Msg "Optional --thres_Rcloud_std [0.012 or none]" "Opzionale --thres_Rcloud_std [0.012 o none]")
    if ($v) { $extra += @("--thres_Rcloud_std", $v) }
    $v = Read-Host (Msg "Optional --datasets [comma-separated, Enter for all]" "Opzionale --datasets [separati da virgola, Invio per tutti]")
    if ($v) { $extra += @("--datasets", $v) }
    $v = Read-Host (Msg "Disable compression (--no-compress)? [y/N]" "Disabilitare compressione (--no-compress)? [s/N]")
    if ($v -match "^(y|yes|s|si)$") { $extra += "--no-compress" }

    Write-Host ""
    Invoke-CliPostprocessViirs (@($rawFile, $rawDir) + $extra)
    if ($Script:LastCliExitCode -eq 0) {
        $Script:TuiCliMsg = "v $(Msg 'postprocess_viirs completed' 'postprocess_viirs completato')"
        $Script:TuiCliMsgKind = "ok"
    } else {
        $Script:TuiCliMsg = "x $(Msg 'postprocess_viirs failed' 'postprocess_viirs fallito')"
        $Script:TuiCliMsgKind = "err"
    }
    Pause-Prompt
}

function Invoke-CliWizardShell {
    Write-Host "${C_BTEAL}$(Msg 'Interactive Polymer conda shell' 'Shell interattiva ambiente conda Polymer')${C_RESET}"
    Write-Host "${C_DIM}$(Msg 'Data mounts: /data/input, /data/output, /data/auxdata, /data/ancillary, /data/config' 'Cartelle montate: /data/input, /data/output, /data/auxdata, /data/ancillary, /data/config')${C_RESET}"
    Write-Host "${C_DIM}$(Msg "Type 'exit' to return to the TUI." "Scrivi 'exit' per tornare alla TUI.")${C_RESET}"
    Write-Host ""
    Invoke-InContainer @("micromamba", "run", "-n", "polymer", "bash")
    if ($Script:LastCliExitCode -eq 0) {
        $Script:TuiCliMsg = Msg "Returned from container shell" "Ritornato dalla shell del container"
        $Script:TuiCliMsgKind = "info"
    } else {
        $Script:TuiCliMsg = "x $(Msg 'Container shell exited with error' 'La shell del container e'' terminata con errore')"
        $Script:TuiCliMsgKind = "err"
        Pause-Prompt
    }
}

function Invoke-CliTuiAction {
    param([int]$Idx)
    $Script:CliTuiShouldExit = $false
    Restore-Cursor
    if ($Script:UseAnsi) { [Console]::Write("$ESC[2J$ESC[H") } else { try { [Console]::Clear() } catch {} }
    switch ($Idx) {
        0 { Invoke-CliWizardPolymer }
        1 { Invoke-CliWizardPolymerV4 }
        2 { Invoke-CliWizardAuxdata }
        3 { Invoke-CliWizardEra5 }
        4 { Invoke-CliWizardOlci }
        5 { Invoke-CliWizardModis }
        6 { Invoke-CliWizardViirs }
        7 { Invoke-CliWizardShell }
        8 {
            $Script:CliTuiShouldExit = $true
            return
        }
    }
    Hide-Cursor
    if ($Script:UseAnsi) { [Console]::Write("$ESC[2J$ESC[H") } else { try { [Console]::Clear() } catch {} }
}

function Do-CliTui {
    if (-not (Test-InteractiveConsole)) {
        Write-Host (Msg "The CLI menu needs a normal PowerShell or Command Prompt window." "Il menu CLI richiede una normale finestra di PowerShell o del Prompt dei comandi.")
        return
    }
    $selected = 0
    $count = 9
    $needDraw = $true
    $Script:TuiCliMsg = ""
    $Script:TuiCliMsgKind = "info"
    Hide-Cursor
    if ($Script:UseAnsi) { [Console]::Write("$ESC[2J$ESC[H") } else { try { [Console]::Clear() } catch {} }
    Update-TuiStatus

    while ($true) {
        if ($needDraw) {
            Draw-CliTui $selected
            $needDraw = $false
        }
        if (Test-Path -LiteralPath $ShutdownReqFile) {
            Invoke-WebShutdown
            break
        }
        if (Test-Path -LiteralPath $OpenFolderReqFile) {
            Invoke-WebOpenFolder
        }
        if (-not [Console]::KeyAvailable) {
            Start-Sleep -Milliseconds 200
            continue
        }
        $keyInfo = [Console]::ReadKey($true)
        $k = $keyInfo.Key
        $ch = $keyInfo.KeyChar
        if (($keyInfo.Modifiers -band [ConsoleModifiers]::Alt) -ne 0 -and ($keyInfo.Modifiers -band [ConsoleModifiers]::Control) -eq 0) {
            continue
        }
        $needDraw = $true

        if ($k -eq [ConsoleKey]::UpArrow -or $k -eq [ConsoleKey]::PageUp -or $ch -eq 'k' -or $ch -eq 'K') {
            $selected = ($selected - 1 + $count) % $count
        } elseif ($k -eq [ConsoleKey]::DownArrow -or $k -eq [ConsoleKey]::PageDown -or $ch -eq 'j' -or $ch -eq 'J') {
            $selected = ($selected + 1) % $count
        } elseif ($k -eq [ConsoleKey]::Home) {
            $selected = 0
        } elseif ($k -eq [ConsoleKey]::End) {
            $selected = $count - 1
        } elseif ($k -eq [ConsoleKey]::Enter) {
            Invoke-CliTuiAction $selected
            if ($Script:CliTuiShouldExit) { break }
            Update-TuiStatus
        } elseif ($ch -ge '1' -and $ch -le '8') {
            $idx = [int][string]$ch - 1
            $selected = $idx
            Invoke-CliTuiAction $idx
            Update-TuiStatus
        } elseif ($ch -eq 'b' -or $ch -eq 'B' -or $ch -eq 'q' -or $ch -eq 'Q' -or $k -eq [ConsoleKey]::Escape) {
            break
        } else {
            $needDraw = $false
        }
    }
}

function Invoke-TuiAction {
    param([int]$Idx)
    $Script:TuiShouldExit = $false
    if ($Idx -eq 8) {
        if ($Script:UiLang -eq "en") {
            $Script:UiLang = "it"
            $Script:TuiMsg = "v Lingua impostata su Italiano"
        } else {
            $Script:UiLang = "en"
            $Script:TuiMsg = "v Language set to English"
        }
        $Script:TuiMsgKind = "ok"
        return
    }

    Restore-Cursor
    if ($Script:UseAnsi) { [Console]::Write("$ESC[2J$ESC[H") } else { try { [Console]::Clear() } catch {} }

    switch ($Idx) {
        0 {
            if ($Script:TuiRunning) {
                Open-Browser
                $Script:TuiMsg = "v $(Msg 'Browser opened at' 'Browser aperto su') $Url"
                $Script:TuiMsgKind = "ok"
            } else {
                if (Do-Start "auto") {
                    $Script:TuiMsg = "v $(Msg 'Polymer started at' 'Polymer avviato su') $Url"
                    $Script:TuiMsgKind = "ok"
                } else {
                    $Script:TuiMsg = "x $(Msg 'Startup failed: option 6 (system check) helps find why' 'Avvio fallito: la voce 6 (verifica sistema) aiuta a capire')"
                    $Script:TuiMsgKind = "err"
                    Pause-Prompt
                }
            }
        }
        1 {
            if (Do-Restart) {
                $Script:TuiMsg = "v $(Msg 'Container restarted' 'Container riavviato')"
                $Script:TuiMsgKind = "ok"
            } else {
                $Script:TuiMsg = "x $(Msg 'Restart failed: check that Docker Desktop is running' 'Riavvio fallito: controlla che Docker Desktop sia acceso')"
                $Script:TuiMsgKind = "err"
                Pause-Prompt
            }
        }
        2 {
            if (Do-Stop) {
                $Script:TuiMsg = "v $(Msg 'Container stopped' 'Container fermato')"
                $Script:TuiMsgKind = "ok"
            } else {
                $Script:TuiMsg = "x $(Msg 'Stop failed: stop the polymer-gui container from Docker Desktop' 'Arresto fallito: ferma il container polymer-gui da Docker Desktop')"
                $Script:TuiMsgKind = "err"
                Pause-Prompt
            }
        }
        3 {
            if (Do-Start "clean") {
                $Script:TuiMsg = "v $(Msg 'Image rebuilt and started' 'Immagine ricostruita e container avviato')"
                $Script:TuiMsgKind = "ok"
            } else {
                $Script:TuiMsg = "x $(Msg 'Rebuild failed' 'Rebuild fallito')"
                $Script:TuiMsgKind = "err"
                Pause-Prompt
            }
        }
        4 {
            Do-Logs -InteractiveTui
            $Script:TuiMsg = Msg "Returned from logs" "Ritornato dai log"
            $Script:TuiMsgKind = "info"
        }
        5 {
            if (Do-Check) {
                $Script:TuiMsg = "v $(Msg 'Pre-flight system & disk check passed' 'Verifica sistema e spazio disco superata')"
                $Script:TuiMsgKind = "ok"
            } else {
                $Script:TuiMsg = "! $(Msg 'System check reported items needing attention' 'La verifica ha segnalato elementi da controllare')"
                $Script:TuiMsgKind = "err"
            }
            Pause-Prompt
            Update-TuiStatus $true
        }
        6 {
            if (Do-PickFolders) {
                $Script:TuiMsg = "v $(Msg 'Input/Output folders updated' 'Cartelle Input/Output aggiornate')"
                $Script:TuiMsgKind = "ok"
            } else {
                $Script:TuiMsg = Msg "Folder selection unchanged" "Selezione cartelle non modificata"
                $Script:TuiMsgKind = "info"
                Pause-Prompt
            }
        }
        7 {
            Do-About
            Pause-Prompt
            $Script:TuiMsg = ""
        }
        9 {
            Do-CliTui
            $Script:TuiMsg = ""
        }
        10 {
            if (Do-Update @()) {
                $Script:TuiMsg = "v $(Msg 'Update check finished' 'Controllo aggiornamenti completato')"
                $Script:TuiMsgKind = "ok"
            } else {
                $Script:TuiMsg = "x $(Msg 'Update failed' 'Aggiornamento fallito')"
                $Script:TuiMsgKind = "err"
            }
            Pause-Prompt
        }
        11 {
            $Script:TuiShouldExit = $true
            return
        }
    }

    Hide-Cursor
    if ($Script:UseAnsi) { [Console]::Write("$ESC[2J$ESC[H") } else { try { [Console]::Clear() } catch {} }
}

function Stop-DockerDesktop {
    $dockerCli = Get-Command docker -ErrorAction SilentlyContinue
    if ($dockerCli) {
        try {
            & docker desktop stop --timeout 20 2>$null | Out-Null
        } catch {}
    }
    # Give Docker Desktop time to close by itself before forcing it.
    for ($i = 0; $i -lt 15; $i++) {
        if (-not (Get-Process -Name "Docker Desktop" -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Seconds 1
    }
    foreach ($pname in @("Docker Desktop", "com.docker.backend", "com.docker.build", "com.docker.proxy", "vpnkit")) {
        try {
            Get-Process -Name $pname -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        } catch {}
    }
    $wslCli = Get-Command wsl.exe -ErrorAction SilentlyContinue
    if ($wslCli) {
        try {
            & wsl.exe --terminate docker-desktop 2>$null | Out-Null
        } catch {}
    }
}

function Invoke-WebShutdown {
    $quitDesktop = $false
    if (Test-Path -LiteralPath $ShutdownReqFile) {
        try {
            $raw = Get-Content -LiteralPath $ShutdownReqFile -Raw -ErrorAction SilentlyContinue
            if ($raw) {
                $obj = $raw | ConvertFrom-Json -ErrorAction SilentlyContinue
                if ($obj -and $obj.quit_docker_desktop) { $quitDesktop = $true }
            }
        } catch {}
        Remove-Item -LiteralPath $ShutdownReqFile -Force -ErrorAction SilentlyContinue
    }
    $Script:WebShutdownTriggered = $true
    Restore-Cursor
    if ($Script:UseAnsi) { [Console]::Write("$ESC[2J$ESC[H") } else { try { [Console]::Clear() } catch {} }
    # Do-Stop on a stopped Docker would start Docker Desktop just to close it.
    if (Test-DockerReady) { $null = Do-Stop -Force }
    if ($quitDesktop) {
        Write-Host "${C_TEAL}> $(Msg 'Quitting Docker Desktop...' 'Chiusura di Docker Desktop...')${C_RESET}"
        Stop-DockerDesktop
        Write-Host "${C_GREEN}v $(Msg 'Docker Desktop closed.' 'Docker Desktop chiuso.')${C_RESET}"
    }
}

function Invoke-WebOpenFolder {
    if (-not (Test-Path -LiteralPath $OpenFolderReqFile)) { return }
    $reqId = ""
    $kind = ""
    $sub = ""
    try {
        $raw = Get-Content -LiteralPath $OpenFolderReqFile -Raw -ErrorAction SilentlyContinue
        if ($raw) {
            $obj = $raw | ConvertFrom-Json -ErrorAction SilentlyContinue
            if ($obj) {
                $reqId = [string]$obj.id
                $kind = [string]$obj.kind
                $sub = [string]$obj.sub
            }
        }
    } catch {}
    Remove-Item -LiteralPath $OpenFolderReqFile -Force -ErrorAction SilentlyContinue
    if (-not $reqId -or $reqId -match '[^A-Za-z0-9_-]') { return }

    $dirs = Resolve-HostDirs
    $target = ""
    if ($kind -eq "input") {
        $target = $dirs.Input
    } elseif ($kind -eq "output") {
        $target = $dirs.Output
    } elseif ($kind -eq "config") {
        $target = (Join-Path $RepoRoot "data\config")
        $sub = ""
    } else {
        $ackJson = @{ id = $reqId; ok = $false; error = "invalid_kind" } | ConvertTo-Json -Compress
        [System.IO.File]::WriteAllText($OpenFolderAckFile, $ackJson + "`n", [System.Text.UTF8Encoding]::new($false))
        return
    }

    $target = $target.Replace("/", "\").TrimEnd("\")
    if ($sub) {
        if ($sub -match '(^|[\\/])\.\.([\\/]|$)' -or $sub.StartsWith("/") -or $sub.StartsWith("\") -or $sub.Contains(":")) {
            $ackJson = @{ id = $reqId; ok = $false; error = "invalid_sub" } | ConvertTo-Json -Compress
            [System.IO.File]::WriteAllText($OpenFolderAckFile, $ackJson + "`n", [System.Text.UTF8Encoding]::new($false))
            return
        }
        $target = Join-Path $target ($sub.Replace("/", "\").TrimStart("\"))
    }

    if (-not (Test-Path -LiteralPath $target -PathType Container)) {
        $defaultDirs = @(
            (Join-Path $RepoRoot "data\input"),
            (Join-Path $RepoRoot "data\output"),
            (Join-Path $RepoRoot "data\config")
        )
        if ($defaultDirs -contains $target) {
            New-Item -ItemType Directory -Path $target -Force | Out-Null
        }
    }

    $tmpAck = "$OpenFolderAckFile.tmp"
    $ok = $false
    $err = "not_found"
    if (Test-Path -LiteralPath $target -PathType Container) {
        try {
            Invoke-Item -LiteralPath $target -ErrorAction Stop
            $ok = $true
            $err = ""
        } catch {
            $ok = $false
            $err = "open_failed"
        }
    }
    $ackObj = if ($ok) { @{ id = $reqId; ok = $true } } else { @{ id = $reqId; ok = $false; error = $err } }
    $ackJson = $ackObj | ConvertTo-Json -Compress
    [System.IO.File]::WriteAllText($tmpAck, $ackJson + "`n", [System.Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $tmpAck -Destination $OpenFolderAckFile -Force -ErrorAction SilentlyContinue
}

function Do-Tui {
    if (-not (Test-InteractiveConsole) -or [Console]::IsInputRedirected -or [Console]::IsOutputRedirected) {
        Write-Host (Msg "No interactive console: starting Polymer directly. For the menu, use a normal PowerShell or Command Prompt window." "Nessuna console interattiva: avvio direttamente Polymer. Per il menu usa una normale finestra di PowerShell o del Prompt dei comandi.")
        $null = Do-Start "auto"
        return
    }

    try { $Host.UI.RawUI.WindowTitle = "Polymer Docker v$Version" } catch {}
    try {
        $ws = $Host.UI.RawUI.WindowSize
        $bs = $Host.UI.RawUI.BufferSize
        $newW = if ($ws.Width -lt 76) { 76 } else { $ws.Width }
        $newH = if ($ws.Height -lt 35) { 35 } else { $ws.Height }
        if ($bs.Width -lt $newW -or $bs.Height -lt $newH) {
            $Host.UI.RawUI.BufferSize = New-Object System.Management.Automation.Host.Size(
                ([math]::Max($bs.Width, $newW)),
                ([math]::Max($bs.Height, $newH))
            )
        }
        if ($newW -ne $ws.Width -or $newH -ne $ws.Height) {
            $Host.UI.RawUI.WindowSize = New-Object System.Management.Automation.Host.Size($newW, $newH)
        }
    } catch {}

    $selected = 0
    $count = 12
    $needDraw = $true
    $idleTicks = 0
    $lastW = 0; $lastH = 0
    try { $lastW = [Console]::WindowWidth; $lastH = [Console]::WindowHeight } catch {}

    if ($Script:UseAnsi) { [Console]::Write("$ESC[?1049h") }
    Hide-Cursor
    if ($Script:UseAnsi) { [Console]::Write("$ESC[2J$ESC[H") } else { try { [Console]::Clear() } catch {} }

    try {
        Update-TuiStatus
        while ($true) {
            try {
                $cw = [Console]::WindowWidth
                $chgt = [Console]::WindowHeight
                if ($cw -ne $lastW -or $chgt -ne $lastH) {
                    $lastW = $cw; $lastH = $chgt
                    if ($Script:UseAnsi) { [Console]::Write("$ESC[2J$ESC[H") } else { [Console]::Clear() }
                    $needDraw = $true
                }
            } catch {}

            if ($needDraw) {
                Draw-Tui $selected
                $needDraw = $false
            }
            if (Test-Path -LiteralPath $ShutdownReqFile) {
                Invoke-WebShutdown
                break
            }
            if (Test-Path -LiteralPath $OpenFolderReqFile) {
                Invoke-WebOpenFolder
            }
            if (-not [Console]::KeyAvailable) {
                Start-Sleep -Milliseconds 300
                $idleTicks++
                if ($idleTicks -ge 50) {
                    $idleTicks = 0
                    $prevSnap = "$($Script:TuiDockerInstalled):$($Script:TuiDockerOk):$($Script:TuiRunning):$($Script:TuiStats):$($Script:TuiRebuildMode):$($Script:TuiFreeDiskMb):$($Script:TuiUpdateAvail)"
                    Update-TuiStatus
                    $curSnap = "$($Script:TuiDockerInstalled):$($Script:TuiDockerOk):$($Script:TuiRunning):$($Script:TuiStats):$($Script:TuiRebuildMode):$($Script:TuiFreeDiskMb):$($Script:TuiUpdateAvail)"
                    if ($curSnap -ne $prevSnap) { $needDraw = $true }
                }
                continue
            }
            $idleTicks = 0
            $keyInfo = [Console]::ReadKey($true)
            $k = $keyInfo.Key
            $ch = $keyInfo.KeyChar
            if (($keyInfo.Modifiers -band [ConsoleModifiers]::Alt) -ne 0 -and ($keyInfo.Modifiers -band [ConsoleModifiers]::Control) -eq 0) {
                continue
            }
            $needDraw = $true

            if ($k -eq [ConsoleKey]::UpArrow -or $k -eq [ConsoleKey]::PageUp -or $ch -eq 'k' -or $ch -eq 'K') {
                $selected = ($selected - 1 + $count) % $count
            } elseif ($k -eq [ConsoleKey]::DownArrow -or $k -eq [ConsoleKey]::PageDown -or $ch -eq 'j' -or $ch -eq 'J') {
                $selected = ($selected + 1) % $count
            } elseif ($k -eq [ConsoleKey]::Home) {
                $selected = 0
            } elseif ($k -eq [ConsoleKey]::End) {
                $selected = $count - 1
            } elseif ($k -eq [ConsoleKey]::Enter) {
                Invoke-TuiAction $selected
                if ($Script:WebShutdownTriggered -or $Script:TuiShouldExit) { break }
                if ($selected -ne 8 -and $selected -ne 5) { Update-TuiStatus }
            } elseif ($ch -ge '1' -and $ch -le '9') {
                $idx = [int][string]$ch - 1
                $selected = $idx
                Invoke-TuiAction $idx
                if ($Script:WebShutdownTriggered -or $Script:TuiShouldExit) { break }
                if ($idx -ne 8 -and $idx -ne 5) { Update-TuiStatus }
            } elseif ($ch -eq 'c' -or $ch -eq 'C') {
                $selected = 9
                Invoke-TuiAction 9
                if ($Script:WebShutdownTriggered) { break }
                Update-TuiStatus
            } elseif ($ch -eq 'u' -or $ch -eq 'U') {
                $selected = 10
                Invoke-TuiAction 10
                if ($Script:WebShutdownTriggered) { break }
                Update-TuiStatus
            } elseif ($ch -eq 'q' -or $ch -eq 'Q' -or $k -eq [ConsoleKey]::Escape) {
                break
            } else {
                $needDraw = $false
            }
        }
    } finally {
        if ($Script:UseAnsi) { [Console]::Write("$ESC[?1049l") }
        Restore-Cursor
        Write-Host ""
    }
}

# ------------------------------------------------------------------ Dispatch
if ($Script:UnknownOption) {
    Write-Host "${C_RED}$(Msg 'Unknown option:' 'Opzione sconosciuta:')${C_RESET} $($Script:UnknownOption)"
    Write-Host ""
    Show-Help
    exit 1
}
switch ($Command.ToLower()) {
    ""        { Do-Tui }
    "tui"     { Do-Tui }
    "--tui"   { Do-Tui }
    "start"   { if (-not (Do-Start "auto"))   { Pause-Prompt; exit 1 } }
    "--start" { if (-not (Do-Start "auto"))   { Pause-Prompt; exit 1 } }
    "avvia"   { if (-not (Do-Start "auto"))   { Pause-Prompt; exit 1 } }
    "stop"    { if (-not (Do-Stop))           { Pause-Prompt; exit 1 } }
    "--stop"  { if (-not (Do-Stop))           { Pause-Prompt; exit 1 } }
    "ferma"   { if (-not (Do-Stop))           { Pause-Prompt; exit 1 } }
    "restart" { if (-not (Do-Restart))        { Pause-Prompt; exit 1 } }
    "--restart" { if (-not (Do-Restart))      { Pause-Prompt; exit 1 } }
    "riavvia" { if (-not (Do-Restart))        { Pause-Prompt; exit 1 } }
    "rebuild" { if (-not (Do-Start $Script:RebuildModeArg)) { Pause-Prompt; exit 1 } }
    "--rebuild" { if (-not (Do-Start $Script:RebuildModeArg)) { Pause-Prompt; exit 1 } }
    "check"   { if (-not (Do-Check))          { exit 1 } }
    "--check" { if (-not (Do-Check))          { exit 1 } }
    "doctor"  { if (-not (Do-Check))          { exit 1 } }
    "verifica" { if (-not (Do-Check))         { exit 1 } }
    "status"  { if (-not (Do-Status))         { exit 1 } }
    "--status" { if (-not (Do-Status))        { exit 1 } }
    "stato"   { if (-not (Do-Status))         { exit 1 } }
    "logs"    { Do-Logs }
    "--logs"  { Do-Logs }
    "folders" { $null = Do-PickFolders }
    "--folders" { $null = Do-PickFolders }
    "cartelle" { $null = Do-PickFolders }
    "update"  { if (-not (Do-Update $Script:SubCliArgs)) { Pause-Prompt; exit 1 } }
    "--update" { if (-not (Do-Update $Script:SubCliArgs)) { Pause-Prompt; exit 1 } }
    "aggiorna" { if (-not (Do-Update $Script:SubCliArgs)) { Pause-Prompt; exit 1 } }
    "cli"     { Do-Cli $Script:SubCliArgs; exit $Script:LastCliExitCode }
    "--cli"   { Do-Cli $Script:SubCliArgs; exit $Script:LastCliExitCode }
    "about"   { Do-About }
    "--about" { Do-About }
    "crediti" { Do-About }
    "help"    { Show-Help }
    "-h"      { Show-Help }
    "--help"  { Show-Help }
    default {
        Write-Host "${C_RED}$(Msg 'Unknown command:' 'Comando sconosciuto:')${C_RESET} $Command"
        Write-Host ""
        Show-Help
        exit 1
    }
}
exit 0
