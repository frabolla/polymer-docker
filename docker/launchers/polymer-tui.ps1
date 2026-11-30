<#
Interactive TUI & CLI launcher for Polymer Docker on Windows 10/11.

Fork of the original Polymer algorithm by HYGEOS (https://github.com/hygeos/polymer).
Docker packaging, Web UI & TUI by Francesco Tarini (@frabolla).

Usage:
  Start-Polymer-Windows.bat            Open interactive TUI
  Start-Polymer-Windows.bat start      Start Docker Desktop, container & browser
  Start-Polymer-Windows.bat stop       Stop container
  Start-Polymer-Windows.bat restart    Restart container & open browser
  Start-Polymer-Windows.bat rebuild    Rebuild Docker image & start
  Start-Polymer-Windows.bat status     Show live container status & RAM/CPU
  Start-Polymer-Windows.bat logs       Follow container logs
  Start-Polymer-Windows.bat folders    Pick Input/Output folders
  Start-Polymer-Windows.bat about      Show fork notice, credits & licence info
  Start-Polymer-Windows.bat help       Show help
#>
param(
    [string]$Command = ""
)

$ErrorActionPreference = "Continue"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = (Resolve-Path (Join-Path $ScriptDir "..\..")).Path
Set-Location $RepoRoot

$Url = "http://localhost:8501"
$Container = "polymer-gui"
$ShutdownReqFile = Join-Path $RepoRoot "data\config\.polymer_shutdown_request"
$BaseImage = "mambaorg/micromamba:1.5-jammy@sha256:210b5453f73baf5dce1f72ec269564c11fa6bcc60fa7f4cc8b883e7e3272c6e4"
$UpstreamRepo = "https://github.com/hygeos/polymer"
$ForkRepo = "https://github.com/frabolla/polymer-docker"
$VersionFile = Join-Path $RepoRoot "VERSION"
$Version = if (Test-Path $VersionFile) { (Get-Content -Path $VersionFile -Raw).Trim() } else { "dev" }
if (-not $Version) { $Version = "dev" }

# ------------------------------------------------------------------ UTF-8 & VT100 setup
try {
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    [Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
} catch {}

$Script:UseAnsi = $false
try {
    if (-not [Console]::IsOutputRedirected) {
        $vtType = Add-Type -MemberDefinition @"
[DllImport("kernel32.dll", SetLastError = true)]
public static extern IntPtr GetStdHandle(int nStdHandle);
[DllImport("kernel32.dll", SetLastError = true)]
public static extern bool GetConsoleMode(IntPtr hConsoleHandle, out uint lpMode);
[DllImport("kernel32.dll", SetLastError = true)]
public static extern bool SetConsoleMode(IntPtr hConsoleHandle, uint dwMode);
"@ -Name "PolymerWinConsole" -Namespace "PolymerTui" -PassThru -ErrorAction Stop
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

function Pause-Prompt {
    if (-not [Console]::IsInputRedirected) {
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
        Write-Host "${C_BOLD}Uso:${C_RESET} Start-Polymer-Windows.bat [comando]"
        Write-Host ""
        Write-Host "${C_BOLD}Comandi:${C_RESET}"
        Write-Host "  ${C_TEAL}start${C_RESET}   | avvia    Avvia Docker Desktop (se chiuso), Polymer e browser"
        Write-Host "  ${C_TEAL}stop${C_RESET}    | ferma    Ferma il container Polymer"
        Write-Host "  ${C_TEAL}restart${C_RESET} | riavvia  Riavvia il container Polymer"
        Write-Host "  ${C_TEAL}rebuild${C_RESET}            Ricostruisce l'immagine Docker e riavvia"
        Write-Host "  ${C_TEAL}status${C_RESET}  | stato    Mostra stato del container e uso RAM/CPU"
        Write-Host "  ${C_TEAL}logs${C_RESET}               Mostra i log del container in tempo reale"
        Write-Host "  ${C_TEAL}folders${C_RESET} | cartelle Sceglie le cartelle Input/Output"
        Write-Host "  ${C_TEAL}about${C_RESET}   | crediti  Mostra info sul fork, crediti e licenza"
        Write-Host "  ${C_TEAL}tui${C_RESET}                Apre il pannello interattivo (predefinito)"
        Write-Host "  ${C_TEAL}help${C_RESET}    | -h       Mostra questo aiuto"
    } else {
        Write-Host "${C_BTEAL}Polymer Docker Launcher${C_RESET} ${C_DIM}(v$Version)${C_RESET}"
        Write-Host "${C_YELLOW}[FORK]${C_RESET} Unofficial fork of the original ${C_BOLD}Polymer${C_RESET} by ${C_BOLD}HYGEOS${C_RESET}"
        Write-Host "  Original repo  : $UpstreamRepo"
        Write-Host "  Packaging/UI   : Francesco Tarini (@frabolla) - $ForkRepo"
        Write-Host ""
        Write-Host "${C_BOLD}Usage:${C_RESET} Start-Polymer-Windows.bat [command]"
        Write-Host ""
        Write-Host "${C_BOLD}Commands:${C_RESET}"
        Write-Host "  ${C_TEAL}start${C_RESET}              Start Docker Desktop (if stopped), Polymer & browser"
        Write-Host "  ${C_TEAL}stop${C_RESET}               Stop the Polymer container"
        Write-Host "  ${C_TEAL}restart${C_RESET}            Restart the Polymer container"
        Write-Host "  ${C_TEAL}rebuild${C_RESET}            Rebuild the Docker image and restart"
        Write-Host "  ${C_TEAL}status${C_RESET}             Show container status and live RAM/CPU usage"
        Write-Host "  ${C_TEAL}logs${C_RESET}               Follow container logs in real time"
        Write-Host "  ${C_TEAL}folders${C_RESET}            Choose Input/Output folders"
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
    if (Test-Path $bin) {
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
        & winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements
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
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing -Uri $dlUrl -OutFile $tmpExe -ErrorAction Stop
    } catch {
        Write-Host "${C_RED}x $(Msg 'Download failed:' 'Download fallito:') $_${C_RESET}"
        return $false
    }

    Write-Host "${C_TEAL}> $(Msg 'Running Docker Desktop installer (approve the Windows UAC prompt)...' 'Avvio installer Docker Desktop (conferma il prompt UAC di Windows)...')${C_RESET}"
    $p = Start-Process -FilePath $tmpExe -ArgumentList "install", "--accept-license" -Wait -PassThru
    Remove-Item $tmpExe -Force -ErrorAction SilentlyContinue
    Refresh-SessionPath
    if ($p.ExitCode -eq 3010) {
        Write-Host "${C_YELLOW}! $(Msg 'Windows restart is required to finish WSL 2 / Docker setup. Restart your PC and launch Polymer again.' 'Riavvio di Windows necessario per completare WSL 2 / Docker. Riavvia il PC e riapri Polymer.')${C_RESET}"
        return $false
    }
    return ($p.ExitCode -eq 0 -and (Test-DockerInstalled -or (Find-DockerDesktopExe)))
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
        if ($p -and (Test-Path $p)) { return $p }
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
            return $false
        }
        Write-Host "${C_RED}x $(Msg 'Docker daemon is not running. Open Docker Desktop, wait for Engine running, and retry.' 'Il demone Docker non e'' attivo. Apri Docker Desktop, attendi Engine running e riprova.')${C_RESET}"
        return $false
    }
    return $true
}

function Get-ComposeArgs {
    $dirs = @(
        "data\input", "data\output", "data\auxdata\static", "data\auxdata\gsw",
        "data\auxdata\masks", "data\ancillary\METEO", "data\ancillary\ERA5", "data\config"
    )
    foreach ($d in $dirs) {
        $full = Join-Path $RepoRoot $d
        if (-not (Test-Path $full)) {
            New-Item -ItemType Directory -Path $full -Force | Out-Null
        }
    }
    $env:POLYMER_HOST_DIR = Join-Path $RepoRoot "data"

    $argsList = @()
    $dirsEnv = Join-Path $RepoRoot "data\config\dirs.env"
    if (Test-Path $dirsEnv) {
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
        & docker pull $BaseImage
        if ($LASTEXITCODE -eq 0) { return $true }
        Write-Host "${C_YELLOW}! $(Msg "Attempt $attempt failed, retrying in 15 s..." "Tentativo $attempt fallito, riprovo tra 15 s...")${C_RESET}"
        Start-Sleep -Seconds 15
    }
    Write-Host "${C_RED}x $(Msg "Could not pull $BaseImage. Check internet / VPN / Docker Desktop." "Impossibile scaricare $BaseImage. Controlla rete / VPN / Docker Desktop.")${C_RESET}"
    return $false
}

function Open-Browser {
    try { Start-Process $Url | Out-Null } catch {}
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
            & docker logs --tail 25 $Container
            return $false
        }
        Write-Host "`r${C_TEAL}$($spin[$i % 4])${C_RESET} $waitTxt" -NoNewline
        Start-Sleep -Seconds 1
    }
    Write-Host ""
    Write-Host "${C_YELLOW}! $(Msg "Healthcheck timed out, opening $Url anyway." "Timeout attesa healthcheck, apro comunque $Url.")${C_RESET}"
    return $true
}

# ------------------------------------------------------------------ Actions
function Do-Start {
    param([string]$ForceBuild = "auto")
    if (Test-Path $ShutdownReqFile) { Remove-Item -Path $ShutdownReqFile -Force -ErrorAction SilentlyContinue }
    if (-not (Ensure-Docker)) { return $false }
    $cArgs = Get-ComposeArgs
    if (-not (Prepull-Base)) { return $false }

    $null = & docker image inspect "polymer-gui:local" 2>$null
    $imgExists = ($LASTEXITCODE -eq 0)
    if ($ForceBuild -eq "always" -or -not $imgExists) {
        Write-Host "${C_TEAL}> $(Msg 'Building & starting container (first run 10-20 min, later runs a few seconds)...' 'Build e avvio container (primo avvio 10-20 min, successivi pochi secondi)...')${C_RESET}"
    } else {
        Write-Host "${C_TEAL}> $(Msg 'Starting Polymer container...' 'Avvio container Polymer...')${C_RESET}"
    }

    $ok = $false
    for ($attempt = 1; $attempt -le 2; $attempt++) {
        & docker compose @cArgs up -d --build
        if ($LASTEXITCODE -eq 0) { $ok = $true; break }
        Write-Host "${C_YELLOW}! $(Msg "Attempt $attempt failed, retrying in 15 s..." "Tentativo $attempt fallito, riprovo tra 15 s...")${C_RESET}"
        Start-Sleep -Seconds 15
    }
    if (-not $ok) {
        Write-Host "${C_RED}x $(Msg 'docker compose up failed.' 'docker compose up fallito.')${C_RESET}"
        return $false
    }

    if (-not (Wait-Healthy)) { return $false }
    Open-Browser
    return $true
}

function Do-Stop {
    if (-not (Ensure-Docker)) { return $false }
    $cArgs = Get-ComposeArgs
    Write-Host "${C_TEAL}> $(Msg 'Stopping Polymer container...' 'Arresto container Polymer...')${C_RESET}"
    & docker compose @cArgs down
    if ($LASTEXITCODE -ne 0) { return $false }
    Write-Host "${C_GREEN}v $(Msg 'Polymer stopped.' 'Polymer fermato.')${C_RESET}"
    return $true
}

function Do-Restart {
    if (-not (Ensure-Docker)) { return $false }
    $cArgs = Get-ComposeArgs
    Write-Host "${C_TEAL}> $(Msg 'Restarting Polymer container...' 'Riavvio container Polymer...')${C_RESET}"
    if (Test-ContainerRunning) {
        & docker compose @cArgs restart
    } else {
        & docker compose @cArgs up -d
    }
    if ($LASTEXITCODE -ne 0) { return $false }
    if (-not (Wait-Healthy)) { return $false }
    Open-Browser
    return $true
}

function Do-Status {
    if (-not (Ensure-Docker)) { return $false }
    if (Test-ContainerRunning) {
        Write-Host "${C_GREEN}* $(Msg 'Polymer RUNNING' 'Polymer ATTIVO')${C_RESET} - $Url"
        & docker stats --no-stream --format "  RAM: {{.MemUsage}} ({{.MemPerc}})  |  CPU: {{.CPUPerc}}" $Container 2>$null
    } else {
        Write-Host "${C_DIM}o $(Msg 'Polymer STOPPED' 'Polymer FERMO')${C_RESET}"
    }
    return $true
}

function Do-Logs {
    param([switch]$InteractiveTui)
    if (-not (Ensure-Docker)) { return }
    $cArgs = Get-ComposeArgs
    if (-not $InteractiveTui) {
        Write-Host "${C_DIM}$(Msg 'Live container logs (press Ctrl+C to exit)...' 'Log in tempo reale (premi Ctrl+C per uscire)...')${C_RESET}"
        Write-Host ""
        & docker compose @cArgs logs -f --tail=100
        return
    }

    Write-Host "${C_DIM}$(Msg 'Live container logs (press q or Esc to return to TUI)...' 'Log in tempo reale (premi q o Esc per tornare alla TUI)...')${C_RESET}"
    Write-Host ""

    $queue = [System.Collections.Concurrent.ConcurrentQueue[string]]::new()
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = "docker"
    # Build proper argument string: docker compose <cArgs> logs -f --tail=100
    $argTokens = @("compose") + $cArgs + @("logs", "-f", "--tail=100")
    $psi.Arguments = ($argTokens | ForEach-Object { if ($_ -match '\s') { "`"$_`"" } else { $_ } }) -join " "
    $psi.WorkingDirectory = $RepoRoot
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true

    $proc = [System.Diagnostics.Process]::new()
    $proc.StartInfo = $psi
    $outHandler = [System.Diagnostics.DataReceivedEventHandler]{
        param($sender, $e)
        if ($null -ne $e.Data) { $queue.Enqueue($e.Data) }
    }
    $proc.add_OutputDataReceived($outHandler)
    $proc.add_ErrorDataReceived($outHandler)
    $null = $proc.Start()
    $proc.BeginOutputReadLine()
    $proc.BeginErrorReadLine()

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
    if ($Val -notmatch '^[A-Za-z]:[\\/]' -and -not $Val.StartsWith("/")) {
        Write-Host "${C_RED}x $(Msg 'Enter a full absolute path (e.g. D:\satellite).' 'Inserisci un percorso assoluto completo (es. D:\satellite).')${C_RESET}"
        return $false
    }
    return $true
}

function Pick-FolderDialog {
    param([string]$Description)
    try {
        Add-Type -AssemblyName System.Windows.Forms -ErrorAction Stop
        $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
        $dlg.Description = $Description
        $dlg.ShowNewFolderButton = $true
        $res = $dlg.ShowDialog()
        if ($res -eq [System.Windows.Forms.DialogResult]::OK -and $dlg.SelectedPath) {
            return $dlg.SelectedPath.TrimEnd("\")
        }
        return ""
    } catch {
        return $null
    }
}

function Do-PickFolders {
    $inPrompt = Msg "Choose Polymer INPUT folder (Level-1 products)" "Scegli la cartella di INPUT per Polymer (prodotti Level-1)"
    $outPrompt = Msg "Choose Polymer OUTPUT folder (Level-2 results)" "Scegli la cartella di OUTPUT per Polymer (risultati Level-2)"

    $dirsEnv = Join-Path $RepoRoot "data\config\dirs.env"
    if (Test-Path $dirsEnv) {
        Write-Host "${C_DIM}$(Msg 'Current custom folders (data\config\dirs.env):' 'Cartelle personalizzate attuali (data\config\dirs.env):')${C_RESET}"
        Get-Content $dirsEnv | Where-Object { $_ -match '^POLYMER_(INPUT|OUTPUT)_DIR=' } | ForEach-Object { Write-Host "  $_" }
        Write-Host ""
    }

    $inDir = Pick-FolderDialog $inPrompt
    if ($null -eq $inDir) {
        Write-Host "${C_BOLD}$(Msg 'Configure Input / Output folders' 'Configura cartelle Input / Output')${C_RESET}"
        Write-Host "${C_DIM}$(Msg "Enter full paths, type 'reset' for defaults, or leave empty to cancel." "Inserisci percorsi completi, scrivi 'reset' per i predefiniti, o lascia vuoto per annullare.")${C_RESET}"
        $inDir = Read-Host (Msg "Input folder (Level-1)" "Cartella Input (Level-1)")
        if (-not $inDir) { return $false }
        if ($inDir -eq "reset" -or $inDir -eq "default") {
            if (Test-Path $dirsEnv) { Remove-Item $dirsEnv -Force }
            Write-Host "${C_GREEN}v $(Msg 'Restored default folders (.\data\input, .\data\output).' 'Ripristinate le cartelle predefinite (.\data\input, .\data\output).')${C_RESET}"
            if (Test-ContainerRunning) {
                $cArgs = Get-ComposeArgs
                & docker compose @cArgs up -d --force-recreate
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
    if (-not (Test-Path $cfgDir)) { New-Item -ItemType Directory -Path $cfgDir -Force | Out-Null }
    $content = @(
        "# Written by Start-Polymer-Windows.bat. Delete to restore defaults.",
        "POLYMER_INPUT_DIR=$inDir",
        "POLYMER_OUTPUT_DIR=$outDir"
    ) -join "`n"
    [System.IO.File]::WriteAllText($dirsEnv, $content + "`n", [System.Text.UTF8Encoding]::new($false))
    Write-Host "${C_GREEN}v $(Msg 'Folders saved to data\config\dirs.env' 'Cartelle salvate in data\config\dirs.env')${C_RESET}"

    if (Test-ContainerRunning) {
        Write-Host "${C_TEAL}> $(Msg 'Recreating container to apply new folders...' 'Riavvio container per applicare le nuove cartelle...')${C_RESET}"
        $cArgs = Get-ComposeArgs
        & docker compose @cArgs up -d --force-recreate
        $null = Wait-Healthy
    }
    return $true
}

# ------------------------------------------------------------------ Interactive TUI
$Script:TuiMsg = ""
$Script:TuiMsgKind = "info"
$Script:TuiDockerInstalled = $true
$Script:TuiDockerOk = $false
$Script:TuiRunning = $false
$Script:TuiStats = ""

function Update-TuiStatus {
    $Script:TuiDockerInstalled = (Test-DockerInstalled) -and (Test-DockerCompose)
    $Script:TuiDockerOk = $false
    $Script:TuiRunning = $false
    $Script:TuiStats = ""
    if ($Script:TuiDockerInstalled -and (Test-DockerReady)) {
        $Script:TuiDockerOk = $true
        if (Test-ContainerRunning) {
            $Script:TuiRunning = $true
            $st = (& docker stats --no-stream --format "{{.MemUsage}} ({{.MemPerc}}) | CPU {{.CPUPerc}}" $Container 2>$null)
            if ($LASTEXITCODE -eq 0 -and $st) {
                $Script:TuiStats = ($st -join "").Trim()
            }
        }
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

    $subtitle = Msg "v$Version - Atmospheric corrector" "v$Version - Correttore atmosferico"
    $forkLine = Msg "Fork of original Polymer by HYGEOS (unofficial)" "Fork di Polymer originale di HYGEOS (non ufficiale)"
    $creditsLine = "HYGEOS (Polymer) - Francesco Tarini (@frabolla)"

    $lblDocker = Msg "Docker        " "Docker        "
    $lblCont   = Msg "Container     " "Container     "
    $lblUi     = Msg "Web UI        " "Web UI        "
    $lblRes    = Msg "Resources     " "Risorse       "
    $lblDirs   = Msg "Folders       " "Cartelle      "

    $lines = [System.Collections.Generic.List[string]]::new()
    $lines.Add("$C_TEAL$tl$bar$tr$C_RESET$clr")
    $lines.Add("$C_TEAL$vt$C_RESET  ${C_BTEAL}POLYMER DOCKER${C_RESET}  ${C_DIM}$(Pad-RightExact $subtitle 50)$C_RESET$C_TEAL$vt$C_RESET$clr")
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

    $dirsEnv = Join-Path $RepoRoot "data\config\dirs.env"
    $dirsTxt = if (Test-Path $dirsEnv) {
        Msg "custom (data\config\dirs.env)" "personalizzate (data\config\dirs.env)"
    } else {
        Msg "default (.\data)" "predefinite (.\data)"
    }
    $lines.Add("$C_TEAL$vt$C_RESET  $lblDirs : $C_DIM$(Pad-RightExact $dirsTxt 49)$C_RESET$C_TEAL$vt$C_RESET$clr")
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
        "4  $(Msg 'Rebuild image and start' 'Ricostruisci immagine e avvia')",
        "5  $(Msg 'Live container logs' 'Log in tempo reale')",
        "6  $(Msg 'Refresh status / RAM' 'Aggiorna stato / RAM')",
        "7  $(Msg 'Select Input/Output folders' 'Scegli cartelle Input/Output')",
        "8  $(Msg 'About, credits & original repo' 'Informazioni, crediti e repo originale')",
        "9  $langLabel",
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
    $hint = Msg "Up/Down Move  |  Enter Run  |  1-9 Shortcut  |  q Quit" "Su/Giu Muovi  |  Invio Esegui  |  1-9 Tasto rapido  |  q Esci"
    $lines.Add("  $C_DIM$hint$C_RESET$clr")

    $tail = if ($Script:UseAnsi) { "$ESC[J" } else { "" }
    [Console]::Write(($lines -join "`n") + "`n" + $tail)
}

function Invoke-TuiAction {
    param([int]$Idx)
    if ($Idx -eq 8) {
        if ($Script:UiLang -eq "en") {
            $Script:UiLang = "it"
            $Script:TuiMsg = "v Lingua impostata su Italiano"
        } else {
            $Script:UiLang = "en"
            $Script:TuiMsg = "v Language set to English"
        }
        $Script:TuiMsgKind = "ok"
        return $true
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
                    $Script:TuiMsg = "x $(Msg 'Startup failed' 'Errore durante l''avvio')"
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
                $Script:TuiMsg = "x $(Msg 'Restart failed' 'Errore durante il riavvio')"
                $Script:TuiMsgKind = "err"
                Pause-Prompt
            }
        }
        2 {
            if (Do-Stop) {
                $Script:TuiMsg = "v $(Msg 'Container stopped' 'Container fermato')"
                $Script:TuiMsgKind = "ok"
            } else {
                $Script:TuiMsg = "x $(Msg 'Stop failed' 'Errore durante l''arresto')"
                $Script:TuiMsgKind = "err"
                Pause-Prompt
            }
        }
        3 {
            if (Do-Start "always") {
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
            $Script:TuiMsg = "v $(Msg 'Status refreshed' 'Stato aggiornato')"
            $Script:TuiMsgKind = "ok"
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
            return $false
        }
    }

    Hide-Cursor
    if ($Script:UseAnsi) { [Console]::Write("$ESC[2J$ESC[H") } else { try { [Console]::Clear() } catch {} }
    return $true
}

function Stop-DockerDesktop {
    try {
        Get-Process -Name "Docker Desktop" -ErrorAction SilentlyContinue | Stop-Process -ErrorAction SilentlyContinue
    } catch {}
}

function Invoke-WebShutdown {
    $quitDesktop = $false
    if (Test-Path $ShutdownReqFile) {
        try {
            $raw = Get-Content -Path $ShutdownReqFile -Raw -ErrorAction SilentlyContinue
            if ($raw) {
                $obj = $raw | ConvertFrom-Json -ErrorAction SilentlyContinue
                if ($obj -and $obj.quit_docker_desktop) { $quitDesktop = $true }
            }
        } catch {}
        Remove-Item -Path $ShutdownReqFile -Force -ErrorAction SilentlyContinue
    }
    Restore-Cursor
    if ($Script:UseAnsi) { [Console]::Write("$ESC[2J$ESC[H") } else { try { [Console]::Clear() } catch {} }
    $null = Do-Stop
    if ($quitDesktop) {
        Write-Host "${C_TEAL}> $(Msg 'Quitting Docker Desktop...' 'Chiusura di Docker Desktop...')${C_RESET}"
        Stop-DockerDesktop
        Write-Host "${C_GREEN}v $(Msg 'Docker Desktop closed.' 'Docker Desktop chiuso.')${C_RESET}"
    }
}

function Do-Tui {
    if ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected) {
        $null = Do-Start "auto"
        return
    }

    $selected = 0
    $count = 10
    $needDraw = $true
    Hide-Cursor
    if ($Script:UseAnsi) { [Console]::Write("$ESC[2J$ESC[H") } else { try { [Console]::Clear() } catch {} }

    try {
        Update-TuiStatus
        while ($true) {
            if ($needDraw) {
                Draw-Tui $selected
                $needDraw = $false
            }
            if (Test-Path $ShutdownReqFile) {
                Invoke-WebShutdown
                break
            }
            if (-not [Console]::KeyAvailable) {
                Start-Sleep -Milliseconds 300
                continue
            }
            $needDraw = $true
            $keyInfo = [Console]::ReadKey($true)
            $k = $keyInfo.Key
            $ch = $keyInfo.KeyChar

            if ($k -eq [ConsoleKey]::UpArrow -or $ch -eq 'k' -or $ch -eq 'K') {
                $selected = ($selected - 1 + $count) % $count
            } elseif ($k -eq [ConsoleKey]::DownArrow -or $ch -eq 'j' -or $ch -eq 'J') {
                $selected = ($selected + 1) % $count
            } elseif ($k -eq [ConsoleKey]::Enter) {
                $cont = Invoke-TuiAction $selected
                if (-not $cont) { break }
                if ($selected -ne 8) { Update-TuiStatus }
            } elseif ($ch -ge '1' -and $ch -le '9') {
                $idx = [int][string]$ch - 1
                $selected = $idx
                $cont = Invoke-TuiAction $idx
                if (-not $cont) { break }
                if ($idx -ne 8) { Update-TuiStatus }
            } elseif ($ch -eq 'q' -or $ch -eq 'Q' -or $k -eq [ConsoleKey]::Escape) {
                break
            }
        }
    } finally {
        Restore-Cursor
        Write-Host ""
    }
}

# ------------------------------------------------------------------ Dispatch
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
    "rebuild" { if (-not (Do-Start "always")) { Pause-Prompt; exit 1 } }
    "--rebuild" { if (-not (Do-Start "always")) { Pause-Prompt; exit 1 } }
    "status"  { $null = Do-Status }
    "--status" { $null = Do-Status }
    "stato"   { $null = Do-Status }
    "logs"    { Do-Logs }
    "--logs"  { Do-Logs }
    "folders" { $null = Do-PickFolders }
    "--folders" { $null = Do-PickFolders }
    "cartelle" { $null = Do-PickFolders }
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
