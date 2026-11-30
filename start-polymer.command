#!/usr/bin/env bash
# Interactive TUI & CLI launcher for Polymer Docker (macOS / Linux / Git Bash / WSL).
#
# Fork of the original Polymer algorithm by HYGEOS (https://github.com/hygeos/polymer).
# Docker packaging, Web UI & TUI by Francesco Tarini (@frabolla).
#
# Language detection: English by default; Italian automatically when the
# system locale is Italian. Language can be switched anytime inside the TUI.
#
# Usage:
#   ./start-polymer.command              Open interactive TUI (double-click friendly)
#   ./start-polymer.command start        Start Docker (if needed), container & browser
#   ./start-polymer.command stop         Stop container
#   ./start-polymer.command restart      Restart container & open browser
#   ./start-polymer.command rebuild      Rebuild Docker image & start
#   ./start-polymer.command status       Show live container status & RAM/CPU
#   ./start-polymer.command logs         Follow container logs
#   ./start-polymer.command folders      Pick Input/Output folders
#   ./start-polymer.command about        Show fork notice, credits & licence info
#   ./start-polymer.command help         Show help
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_ROOT"

URL="http://localhost:8501"
CONTAINER="polymer-gui"
SHUTDOWN_REQ_FILE="data/config/.polymer_shutdown_request"
BASE_IMAGE="mambaorg/micromamba:1.5-jammy@sha256:210b5453f73baf5dce1f72ec269564c11fa6bcc60fa7f4cc8b883e7e3272c6e4"
UPSTREAM_REPO="https://github.com/hygeos/polymer"
FORK_REPO="https://github.com/frabolla/polymer-docker"
VERSION="$(cat "$REPO_ROOT/VERSION" 2>/dev/null | tr -d '[:space:]' || echo "dev")"

# Detect a working UTF-8 locale for wc/awk character-length calculations.
detect_utf8_locale() {
  local loc
  for loc in "${LC_ALL:-}" "${LC_CTYPE:-}" "${LANG:-}" C.UTF-8 UTF-8 en_US.UTF-8 it_IT.UTF-8; do
    [ -n "$loc" ] || continue
    case "$loc" in
      *UTF-8*|*utf8*|*utf-8*)
        if [ "$(LC_ALL="$loc" printf '%s' '●' | LC_ALL="$loc" wc -m 2>/dev/null | tr -d ' ')" = "1" ]; then
          printf '%s' "$loc"
          return 0
        fi
        ;;
    esac
  done
  printf '%s' "C.UTF-8"
}
UTF8_LOCALE="$(detect_utf8_locale)"

# ------------------------------------------------------------------ OS helpers
detect_os() {
  case "$(uname -s)" in
    Darwin) echo "macos" ;;
    Linux)
      if grep -qiE '(microsoft|wsl)' /proc/version 2>/dev/null; then
        echo "wsl"
      else
        echo "linux"
      fi
      ;;
    MINGW*|MSYS*|CYGWIN*) echo "windows" ;;
    *) echo "other" ;;
  esac
}
HOST_OS="$(detect_os)"

# ------------------------------------------------------------------ Language detection
detect_system_lang() {
  local raw="${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}"
  local low
  low="$(printf '%s' "$raw" | tr '[:upper:]' '[:lower:]')"
  case "$low" in
    it|it_*|it-*) echo "it"; return ;;
  esac

  # On macOS (especially when double-clicked from Finder), LANG may be unset/C;
  # inspect macOS user language preferences before defaulting to English.
  if [ "$HOST_OS" = "macos" ] && command -v defaults >/dev/null 2>&1; then
    local primary=""
    primary="$(defaults read -g AppleLanguages 2>/dev/null | awk -F'"' '/"/{print $2; exit}' || true)"
    if [ -z "$primary" ]; then
      primary="$(defaults read -g AppleLocale 2>/dev/null || true)"
    fi
    low="$(printf '%s' "$primary" | tr '[:upper:]' '[:lower:]')"
    case "$low" in
      it|it_*|it-*) echo "it"; return ;;
    esac
  fi

  echo "en"
}

UI_LANG="${POLYMER_TUI_LANG:-$(detect_system_lang)}"
case "$UI_LANG" in
  it|IT) UI_LANG="it" ;;
  *)     UI_LANG="en" ;;
esac

msg() {
  local en="$1" it="$2"
  if [ "$UI_LANG" = "it" ]; then
    printf '%s' "$it"
  else
    printf '%s' "$en"
  fi
}

# ------------------------------------------------------------------ ANSI colors
if [ -t 1 ] && [ "${TERM:-dumb}" != "dumb" ]; then
  C_RESET=$'\033[0m'
  C_BOLD=$'\033[1m'
  C_DIM=$'\033[2m'
  C_TEAL=$'\033[36m'
  C_BTEAL=$'\033[1;36m'
  C_GREEN=$'\033[1;32m'
  C_YELLOW=$'\033[1;33m'
  C_RED=$'\033[1;31m'
  C_SEL=$'\033[1;97;46m'
else
  C_RESET="" C_BOLD="" C_DIM="" C_TEAL="" C_BTEAL=""
  C_GREEN="" C_YELLOW="" C_RED="" C_SEL=""
fi

cleanup_terminal() {
  tput cnorm 2>/dev/null || printf '\033[?25h'
  stty echo 2>/dev/null || true
}
trap cleanup_terminal EXIT INT TERM

print_help() {
  local me
  me="$(basename "$0")"
  if [ "$UI_LANG" = "it" ]; then
    cat <<EOF
${C_BTEAL}Polymer Docker Launcher${C_RESET} ${C_DIM}(v${VERSION})${C_RESET}
${C_YELLOW}[FORK]${C_RESET} Fork non ufficiale dell'originale ${C_BOLD}Polymer${C_RESET} di ${C_BOLD}HYGEOS${C_RESET}
  Repo originale : ${UPSTREAM_REPO}
  Pacchetto/UI   : Francesco Tarini (@frabolla) — ${FORK_REPO}

${C_BOLD}Uso:${C_RESET}
  ./${me} [comando]

${C_BOLD}Comandi:${C_RESET}
  ${C_TEAL}start${C_RESET}   | avvia    Avvia Docker (se chiuso), avvia Polymer e apre il browser
  ${C_TEAL}stop${C_RESET}    | ferma    Ferma il container Polymer
  ${C_TEAL}restart${C_RESET} | riavvia  Riavvia il container Polymer
  ${C_TEAL}rebuild${C_RESET}            Ricostruisce l'immagine Docker e riavvia
  ${C_TEAL}status${C_RESET}  | stato    Mostra stato del container e uso RAM/CPU
  ${C_TEAL}logs${C_RESET}               Mostra i log del container in tempo reale
  ${C_TEAL}folders${C_RESET} | cartelle Sceglie le cartelle Input/Output
  ${C_TEAL}about${C_RESET}   | crediti  Mostra info sul fork, crediti e licenza
  ${C_TEAL}tui${C_RESET}                Apre il pannello interattivo (predefinito senza argomenti)
  ${C_TEAL}help${C_RESET}    | -h       Mostra questo aiuto
EOF
  else
    cat <<EOF
${C_BTEAL}Polymer Docker Launcher${C_RESET} ${C_DIM}(v${VERSION})${C_RESET}
${C_YELLOW}[FORK]${C_RESET} Unofficial fork of the original ${C_BOLD}Polymer${C_RESET} by ${C_BOLD}HYGEOS${C_RESET}
  Original repo  : ${UPSTREAM_REPO}
  Packaging/UI   : Francesco Tarini (@frabolla) — ${FORK_REPO}

${C_BOLD}Usage:${C_RESET}
  ./${me} [command]

${C_BOLD}Commands:${C_RESET}
  ${C_TEAL}start${C_RESET}              Start Docker (if stopped), start Polymer & open browser
  ${C_TEAL}stop${C_RESET}               Stop the Polymer container
  ${C_TEAL}restart${C_RESET}            Restart the Polymer container
  ${C_TEAL}rebuild${C_RESET}            Rebuild the Docker image and restart
  ${C_TEAL}status${C_RESET}             Show container status and live RAM/CPU usage
  ${C_TEAL}logs${C_RESET}               Follow container logs in real time
  ${C_TEAL}folders${C_RESET}            Choose Input/Output folders
  ${C_TEAL}about${C_RESET}              Show fork notice, credits & licence info
  ${C_TEAL}tui${C_RESET}                Open interactive TUI (default with no arguments)
  ${C_TEAL}help${C_RESET}    | -h       Show this help
EOF
  fi
}

do_about() {
  echo "${C_BTEAL}Polymer Docker${C_RESET} ${C_DIM}(v${VERSION})${C_RESET}"
  echo
  if [ "$UI_LANG" = "it" ]; then
    cat <<EOF
${C_YELLOW}[FORK] Questo progetto e' un fork dell'originale Polymer di HYGEOS.${C_RESET}
L'algoritmo scientifico Polymer non viene modificato: questo fork aggiunge
solo il container Docker, l'interfaccia web e questo launcher TUI per
semplificare l'installazione su Windows, macOS e Linux.

${C_BOLD}Repository:${C_RESET}
  • Polymer originale (HYGEOS) : ${C_BTEAL}${UPSTREAM_REPO}${C_RESET}
  • Questo fork (Docker & UI)  : ${C_TEAL}${FORK_REPO}${C_RESET}

${C_BOLD}Crediti:${C_RESET}
  • Algoritmo originale Polymer: ${C_BOLD}HYGEOS${C_RESET} (François Steinmetz,
    Pierre-Yves Deschamps, Didier Ramon)
  • Packaging Docker, Web UI e TUI: ${C_BOLD}Francesco Tarini${C_RESET} (@frabolla)

${C_BOLD}Citazioni scientifiche:${C_RESET}
  • Steinmetz, Deschamps & Ramon (2011), Opt. Express 19, 9783-9800
    https://doi.org/10.1364/OE.19.009783
  • Steinmetz & Ramon (2018), Proc. SPIE 10778
    https://doi.org/10.1117/12.2500232

${C_BOLD}Licenza:${C_RESET}
  Polymer e' gratuito solo per uso scientifico/non commerciale e NON puo'
  essere ridistribuito (vedi ${C_BOLD}LICENCE.TXT${C_RESET}). Per questo motivo ogni
  utente costruisce l'immagine Docker in locale sul proprio computer.
EOF
  else
    cat <<EOF
${C_YELLOW}[FORK] This project is a fork of the original Polymer by HYGEOS.${C_RESET}
The Polymer scientific algorithm itself is unchanged: this fork adds only
the Docker packaging, web interface and this TUI launcher to simplify
installation on Windows, macOS and Linux.

${C_BOLD}Repositories:${C_RESET}
  • Original Polymer (HYGEOS)  : ${C_BTEAL}${UPSTREAM_REPO}${C_RESET}
  • This fork (Docker & UI)    : ${C_TEAL}${FORK_REPO}${C_RESET}

${C_BOLD}Credits:${C_RESET}
  • Original Polymer algorithm : ${C_BOLD}HYGEOS${C_RESET} (François Steinmetz,
    Pierre-Yves Deschamps, Didier Ramon)
  • Docker packaging, Web UI & TUI: ${C_BOLD}Francesco Tarini${C_RESET} (@frabolla)

${C_BOLD}Scientific citations:${C_RESET}
  • Steinmetz, Deschamps & Ramon (2011), Opt. Express 19, 9783-9800
    https://doi.org/10.1364/OE.19.009783
  • Steinmetz & Ramon (2018), Proc. SPIE 10778
    https://doi.org/10.1117/12.2500232

${C_BOLD}Licence:${C_RESET}
  Polymer is free for scientific/non-commercial use only and must NOT be
  redistributed (see ${C_BOLD}LICENCE.TXT${C_RESET}). For this reason each user builds
  the Docker image locally on their own computer.
EOF
  fi
}

pause_prompt() {
  if [ -t 0 ]; then
    echo
    printf "%s" "${C_DIM}$(msg "Press any key to continue..." "Premi un tasto per continuare...")${C_RESET}"
    read -r -n 1 -s _ || true
    echo
  fi
}

# ------------------------------------------------------------------ Docker helpers
_ensure_docker_in_path() {
  if command -v docker >/dev/null 2>&1; then
    return 0
  fi
  if [ "$HOST_OS" = "macos" ]; then
    local dbin
    for dbin in "/Applications/Docker.app/Contents/Resources/bin" "$HOME/Applications/Docker.app/Contents/Resources/bin"; do
      if [ -x "$dbin/docker" ]; then
        export PATH="$dbin:$PATH"
        return 0
      fi
    done
  fi
  return 1
}

docker_installed() { _ensure_docker_in_path; }
docker_compose_ok() { docker compose version >/dev/null 2>&1; }
docker_ready()     { docker info >/dev/null 2>&1; }

detect_arch() {
  local m
  m="$(uname -m)"
  if [ "$HOST_OS" = "macos" ] && [ "$m" = "x86_64" ] && command -v sysctl >/dev/null 2>&1; then
    if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" = "1" ]; then
      m="arm64"
    fi
  fi
  case "$m" in
    arm64|aarch64) echo "arm64" ;;
    *) echo "amd64" ;;
  esac
}
HOST_ARCH="$(detect_arch)"

install_docker_desktop_macos() {
  if ! command -v curl >/dev/null 2>&1 || ! command -v hdiutil >/dev/null 2>&1; then
    return 1
  fi
  local arch dmg_url tmp_dmg mnt_dir
  arch="$HOST_ARCH"
  if [ "$arch" = "arm64" ]; then
    dmg_url="https://desktop.docker.com/mac/main/arm64/Docker.dmg"
  else
    dmg_url="https://desktop.docker.com/mac/main/amd64/Docker.dmg"
  fi
  tmp_dmg="$(mktemp -t polymer-docker-desktop).dmg"
  mnt_dir="/Volumes/Docker"

  echo "${C_TEAL}▸ $(msg "Downloading Docker Desktop ($arch)..." "Download di Docker Desktop ($arch)...")${C_RESET}"
  if ! curl -fL --progress-bar "$dmg_url" -o "$tmp_dmg"; then
    rm -f "$tmp_dmg"
    return 1
  fi

  echo "${C_TEAL}▸ $(msg "Installing Docker.app into /Applications..." "Installazione di Docker.app in /Applications...")${C_RESET}"
  if ! hdiutil attach "$tmp_dmg" -nobrowse -quiet; then
    rm -f "$tmp_dmg"
    return 1
  fi
  if [ -d "/Volumes/Docker/Docker.app" ]; then
    rm -rf "/Applications/Docker.app" 2>/dev/null || true
    ditto "/Volumes/Docker/Docker.app" "/Applications/Docker.app"
  fi
  hdiutil detach "$mnt_dir" -quiet 2>/dev/null || true
  rm -f "$tmp_dmg"

  if [ ! -d "/Applications/Docker.app" ]; then
    return 1
  fi
  _ensure_docker_in_path || true
  echo "${C_GREEN}✓ $(msg "Docker Desktop installed." "Docker Desktop installato.")${C_RESET}"
  echo "${C_YELLOW}! $(msg "Accept the Docker terms and enter your Mac password in the Docker Desktop window if prompted." "Accetta i termini di Docker e inserisci la password del Mac nella finestra di Docker Desktop se richiesto.")${C_RESET}"
  return 0
}
container_running() {
  docker_ready && [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null || echo false)" = "true" ]
}

docker_can_autostart() {
  case "$HOST_OS" in
    macos)
      [ -d "/Applications/Docker.app" ] || [ -d "$HOME/Applications/Docker.app" ]
      ;;
    linux)
      command -v systemctl >/dev/null 2>&1 && systemctl --user list-unit-files docker-desktop.service >/dev/null 2>&1
      ;;
    windows|wsl)
      [ -x "/c/Program Files/Docker/Docker/Docker Desktop.exe" ] || \
      [ -x "/mnt/c/Program Files/Docker/Docker/Docker Desktop.exe" ]
      ;;
    *) return 1 ;;
  esac
}

wait_for_docker_daemon() {
  local spin=('⠋' '⠙' '⠹' '⠸' '⠼' '⠴' '⠦' '⠧' '⠇' '⠏')
  local i=0
  local wait_txt
  wait_txt="$(msg "Waiting for Docker engine..." "Attesa avvio motore Docker...")"
  for _ in $(seq 1 90); do
    if docker_ready; then
      printf "\r${C_GREEN}✓ %s              ${C_RESET}\n" "$(msg "Docker is ready." "Docker pronto.")"
      return 0
    fi
    printf "\r${C_TEAL}%s${C_RESET} %s" "${spin[$((i % 10))]}" "$wait_txt"
    i=$((i + 1))
    sleep 1
  done
  echo
  echo "${C_RED}× $(msg "Docker did not start in time." "Docker non si e' avviato in tempo.")${C_RESET}"
  return 1
}

install_docker_desktop_linux() {
  if [ "$HOST_ARCH" != "amd64" ]; then
    echo "${C_YELLOW}! $(msg "Docker Desktop for Linux requires x86_64/amd64. On arm64, install Docker Engine:" "Docker Desktop per Linux richiede x86_64/amd64. Su arm64 installa Docker Engine:") https://docs.docker.com/engine/install/${C_RESET}"
    return 1
  fi
  if command -v apt-get >/dev/null 2>&1 && command -v curl >/dev/null 2>&1; then
    local distro_id="" distro_codename=""
    if [ -f /etc/os-release ]; then
      distro_id="$(. /etc/os-release && printf '%s' "${ID:-}")"
      distro_codename="$(. /etc/os-release && printf '%s' "${VERSION_CODENAME:-}")"
    fi
    if [ -n "$distro_id" ] && [ -n "$distro_codename" ]; then
      local tmp_deb
      tmp_deb="$(mktemp -t polymer-docker-desktop).deb"
      echo "${C_TEAL}▸ $(msg "Configuring Docker repository and downloading Docker Desktop (amd64)..." "Configurazione repository Docker e download di Docker Desktop (amd64)...")${C_RESET}"
      sudo apt-get update && sudo apt-get install -y ca-certificates curl gnupg || { rm -f "$tmp_deb"; return 1; }
      sudo install -m 0755 -d /etc/apt/keyrings
      curl -fsSL "https://download.docker.com/linux/${distro_id}/gpg" | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg || { rm -f "$tmp_deb"; return 1; }
      sudo chmod a+r /etc/apt/keyrings/docker.gpg
      echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/${distro_id} ${distro_codename} stable" | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
      sudo apt-get update || { rm -f "$tmp_deb"; return 1; }
      if curl -fL --progress-bar "https://desktop.docker.com/linux/main/amd64/docker-desktop-amd64.deb" -o "$tmp_deb"; then
        sudo apt-get install -y "$tmp_deb"
        local rc=$?
        rm -f "$tmp_deb"
        return "$rc"
      fi
      rm -f "$tmp_deb"
    fi
  fi
  return 1
}

ensure_docker() {
  if ! docker_installed; then
    echo "${C_YELLOW}! $(msg "Docker Desktop is not installed." "Docker Desktop non e' installato.")${C_RESET}"
    if [ "$HOST_OS" = "macos" ] && [ -t 0 ]; then
      printf "%s" "${C_BOLD}$(msg "Download and install Docker Desktop automatically now? [Y/n]: " "Scaricare e installare Docker Desktop automaticamente ora? [S/n]: ")${C_RESET}"
      local ans=""
      IFS= read -r ans || true
      case "$ans" in
        ""|y|Y|yes|YES|s|S|si|SI)
          if install_docker_desktop_macos && docker_installed; then
            :
          else
            echo "${C_RED}× $(msg "Automatic installation failed." "Installazione automatica fallita.")${C_RESET}"
            echo "  $(msg "Download Docker Desktop manually:" "Scarica Docker Desktop manualmente:") https://www.docker.com/products/docker-desktop/"
            return 1
          fi
          ;;
        *)
          echo "  $(msg "Download Docker Desktop:" "Scarica Docker Desktop:") https://www.docker.com/products/docker-desktop/"
          return 1
          ;;
      esac
    elif [ "$HOST_OS" = "linux" ] && [ -t 0 ]; then
      if [ "$HOST_ARCH" = "amd64" ] && command -v apt-get >/dev/null 2>&1; then
        printf "%s" "${C_BOLD}$(msg "Download and install Docker Desktop automatically now (requires sudo)? [Y/n]: " "Scaricare e installare Docker Desktop automaticamente ora (richiede sudo)? [S/n]: ")${C_RESET}"
        local ans=""
        IFS= read -r ans || true
        case "$ans" in
          ""|y|Y|yes|YES|s|S|si|SI)
            if install_docker_desktop_linux && docker_installed; then
              :
            else
              echo "  $(msg "Install Docker Desktop for Linux:" "Installa Docker Desktop per Linux:") https://docs.docker.com/desktop/setup/install/linux/"
              return 1
            fi
            ;;
          *)
            echo "  $(msg "Install Docker Desktop for Linux:" "Installa Docker Desktop per Linux:") https://docs.docker.com/desktop/setup/install/linux/"
            return 1
            ;;
        esac
      else
        echo "  $(msg "Install Docker Desktop for Linux:" "Installa Docker Desktop per Linux:") https://docs.docker.com/desktop/setup/install/linux/"
        return 1
      fi
    else
      if [ "$HOST_OS" = "linux" ]; then
        echo "  $(msg "Install Docker Desktop for Linux:" "Installa Docker Desktop per Linux:") https://docs.docker.com/desktop/setup/install/linux/"
      else
        echo "  $(msg "Download Docker Desktop:" "Scarica Docker Desktop:") https://www.docker.com/products/docker-desktop/"
      fi
      return 1
    fi
  fi

  if ! docker_compose_ok; then
    echo "${C_RED}× $(msg "'docker compose' plugin is missing." "Il plugin 'docker compose' non e' installato.")${C_RESET}"
    echo "  $(msg "Install Docker Desktop or the 'docker-compose-plugin' package." "Installa Docker Desktop oppure il pacchetto 'docker-compose-plugin'.")"
    return 1
  fi

  if ! docker_ready; then
    if [ "$HOST_OS" = "macos" ]; then
      local app_path=""
      if [ -d "/Applications/Docker.app" ]; then
        app_path="/Applications/Docker.app"
      elif [ -d "$HOME/Applications/Docker.app" ]; then
        app_path="$HOME/Applications/Docker.app"
      fi
      if [ -n "$app_path" ]; then
        echo "${C_TEAL}▸ $(msg "Starting Docker Desktop automatically..." "Avvio automatico di Docker Desktop...")${C_RESET}"
        open -a "$app_path"
        wait_for_docker_daemon && return 0 || return 1
      fi
    elif [ "$HOST_OS" = "linux" ]; then
      if command -v systemctl >/dev/null 2>&1 && systemctl --user list-unit-files docker-desktop.service >/dev/null 2>&1; then
        echo "${C_TEAL}▸ $(msg "Starting Docker Desktop for Linux..." "Avvio di Docker Desktop per Linux...")${C_RESET}"
        systemctl --user start docker-desktop >/dev/null 2>&1 || true
        wait_for_docker_daemon && return 0 || return 1
      fi
    elif [ "$HOST_OS" = "windows" ] || [ "$HOST_OS" = "wsl" ]; then
      local win_exe=""
      if [ -f "/c/Program Files/Docker/Docker/Docker Desktop.exe" ]; then
        win_exe='C:\Program Files\Docker\Docker\Docker Desktop.exe'
      elif [ -f "/mnt/c/Program Files/Docker/Docker/Docker Desktop.exe" ]; then
        win_exe='C:\Program Files\Docker\Docker\Docker Desktop.exe'
      fi
      if [ -n "$win_exe" ] && command -v powershell.exe >/dev/null 2>&1; then
        echo "${C_TEAL}▸ $(msg "Starting Docker Desktop automatically..." "Avvio automatico di Docker Desktop...")${C_RESET}"
        powershell.exe -NoProfile -Command "Start-Process '$win_exe'" >/dev/null 2>&1 || true
        wait_for_docker_daemon && return 0 || return 1
      fi
    fi

    echo "${C_RED}× $(msg "Docker daemon is not running or not accessible." "Il demone Docker non e' attivo o non accessibile.")${C_RESET}"
    if [ "$HOST_OS" = "linux" ]; then
      local info_err=""
      info_err="$(docker info 2>&1 || true)"
      if printf '%s' "$info_err" | grep -qi "permission denied"; then
        echo "  $(msg "Permission denied on Docker socket. Run once then log out/in:" "Permesso negato sul socket Docker. Esegui una volta e poi rifai il login:")"
        echo "    sudo usermod -aG docker \$USER"
      else
        echo "  $(msg "Start Docker Desktop or run:" "Avvia Docker Desktop oppure esegui:") sudo systemctl start docker"
      fi
    else
      echo "  $(msg "Open Docker Desktop, wait until it shows 'Engine running', and retry." "Apri Docker Desktop, attendi 'Engine running' e riprova.")"
    fi
    return 1
  fi
  return 0
}

setup_compose_env() {
  mkdir -p data/input data/output data/auxdata/static data/auxdata/gsw \
           data/auxdata/masks data/ancillary/METEO data/ancillary/ERA5 data/config

  export POLYMER_HOST_DIR="$REPO_ROOT/data"
  if [ "$HOST_OS" = "linux" ]; then
    export POLYMER_UID="$(id -u)"
    export POLYMER_GID="$(id -g)"
  fi

  COMPOSE_ARGS=(-f docker/docker-compose.yml)
  if [ -f data/config/dirs.env ]; then
    COMPOSE_ARGS=(--env-file data/config/dirs.env "${COMPOSE_ARGS[@]}")
  fi
}

prepull_base() {
  if ! docker image inspect "$BASE_IMAGE" >/dev/null 2>&1; then
    echo "${C_TEAL}▸ $(msg "Pulling base image" "Download immagine base") ($BASE_IMAGE)...${C_RESET}"
    local ok=0
    for attempt in 1 2 3; do
      if docker pull "$BASE_IMAGE"; then ok=1; break; fi
      echo "${C_YELLOW}! $(msg "Attempt $attempt failed, retrying in 10 s..." "Tentativo $attempt fallito, riprovo tra 10 s...")${C_RESET}"
      sleep 10
    done
    if [ "$ok" -ne 1 ]; then
      echo "${C_RED}× $(msg "Could not pull $BASE_IMAGE. Check internet / VPN." "Impossibile scaricare $BASE_IMAGE. Controlla rete / VPN.")${C_RESET}"
      return 1
    fi
  fi
  return 0
}

open_browser() {
  case "$HOST_OS" in
    macos)
      command -v open >/dev/null 2>&1 && open "$URL"
      ;;
    linux)
      if command -v xdg-open >/dev/null 2>&1; then
        xdg-open "$URL" >/dev/null 2>&1 &
      fi
      ;;
    wsl)
      if command -v wslview >/dev/null 2>&1; then
        wslview "$URL" >/dev/null 2>&1 &
      elif command -v cmd.exe >/dev/null 2>&1; then
        cmd.exe /c start "" "$URL" >/dev/null 2>&1 || true
      fi
      ;;
    windows)
      if command -v cmd.exe >/dev/null 2>&1; then
        cmd.exe /c start "" "$URL" >/dev/null 2>&1 || true
      fi
      ;;
  esac
}

wait_healthy() {
  local spin=('⠋' '⠙' '⠹' '⠸' '⠼' '⠴' '⠦' '⠧' '⠇' '⠏')
  local i=0
  local wait_txt
  wait_txt="$(msg "Waiting for web interface..." "Attesa interfaccia web...")"
  for _ in $(seq 1 90); do
    local hs running
    hs="$(docker inspect -f '{{.State.Health.Status}}' "$CONTAINER" 2>/dev/null || echo "")"
    if [ "$hs" = "healthy" ]; then
      printf "\r${C_GREEN}✓ %s %s          ${C_RESET}\n" "$(msg "Web interface ready at" "Interfaccia web pronta su")" "$URL"
      return 0
    fi
    if command -v curl >/dev/null 2>&1 && curl -sf "$URL/api/health" >/dev/null 2>&1; then
      printf "\r${C_GREEN}✓ %s %s          ${C_RESET}\n" "$(msg "Web interface ready at" "Interfaccia web pronta su")" "$URL"
      return 0
    fi
    running="$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null || echo "")"
    if [ "$running" = "false" ]; then
      echo
      echo "${C_RED}× $(msg "Container exited unexpectedly. Last logs:" "Il container si e' arrestato inaspettatamente. Ultimi log:")${C_RESET}"
      docker logs --tail 25 "$CONTAINER" 2>&1 || true
      return 1
    fi
    printf "\r${C_TEAL}%s${C_RESET} %s" "${spin[$((i % 10))]}" "$wait_txt"
    i=$((i + 1))
    sleep 1
  done
  echo
  echo "${C_YELLOW}! $(msg "Healthcheck timed out, opening $URL anyway." "Timeout attesa healthcheck, apro comunque $URL.")${C_RESET}"
  return 0
}

# ------------------------------------------------------------------ Actions
do_start() {
  local force_build="${1:-auto}"
  rm -f "$SHUTDOWN_REQ_FILE"
  ensure_docker || return 1
  setup_compose_env
  prepull_base || return 1

  local up_flags=(-d --build)
  if [ "$force_build" = "always" ] || ! docker image inspect polymer-gui:local >/dev/null 2>&1; then
    echo "${C_TEAL}▸ $(msg "Building & starting container (first run 10-20 min, later runs a few seconds)..." "Build e avvio container (primo avvio 10-20 min, successivi pochi secondi)...")${C_RESET}"
  else
    echo "${C_TEAL}▸ $(msg "Starting Polymer container..." "Avvio container Polymer...")${C_RESET}"
  fi

  local ok=0
  for attempt in 1 2; do
    if docker compose "${COMPOSE_ARGS[@]}" up "${up_flags[@]}"; then ok=1; break; fi
    echo "${C_YELLOW}! $(msg "Attempt $attempt failed, retrying in 10 s..." "Tentativo $attempt fallito, riprovo tra 10 s...")${C_RESET}"
    sleep 10
  done
  if [ "$ok" -ne 1 ]; then
    echo "${C_RED}× $(msg "docker compose up failed." "docker compose up fallito.")${C_RESET}"
    return 1
  fi

  wait_healthy || return 1
  open_browser
  return 0
}

do_stop() {
  ensure_docker || return 1
  setup_compose_env
  echo "${C_TEAL}▸ $(msg "Stopping Polymer container..." "Arresto container Polymer...")${C_RESET}"
  docker compose "${COMPOSE_ARGS[@]}" down
  echo "${C_GREEN}✓ $(msg "Polymer stopped." "Polymer fermato.")${C_RESET}"
}

quit_docker_desktop() {
  case "$HOST_OS" in
    macos)
      # Wait briefly for compose teardown before asking Docker Desktop's menu-bar app to quit.
      sleep 1
      if command -v osascript >/dev/null 2>&1; then
        if pgrep -x "Docker Desktop" >/dev/null 2>&1; then
          osascript -e 'tell application "Docker Desktop" to quit' >/dev/null 2>&1 || true
        else
          osascript -e 'tell application "Docker" to quit' >/dev/null 2>&1 || true
        fi
        # Wait up to 20s for the VM / backend to shut down cleanly.
        local w=0
        while [ "$w" -lt 20 ]; do
          if ! pgrep -x "com.docker.virtualization" >/dev/null 2>&1 && ! pgrep -x "Docker" >/dev/null 2>&1; then
            break
          fi
          sleep 1
          w=$((w + 1))
        done
      fi
      ;;
    linux)
      if command -v systemctl >/dev/null 2>&1; then
        systemctl --user stop docker-desktop >/dev/null 2>&1 || true
      fi
      pkill -f docker-desktop >/dev/null 2>&1 || true
      ;;
    wsl|windows)
      if command -v powershell.exe >/dev/null 2>&1; then
        powershell.exe -NoProfile -Command "Get-Process 'Docker Desktop' -ErrorAction SilentlyContinue | Stop-Process" >/dev/null 2>&1 || true
      fi
      ;;
  esac
}

handle_web_shutdown() {
  local raw=""
  local quit_desktop=0
  if [ -f "$SHUTDOWN_REQ_FILE" ]; then
    raw="$(cat "$SHUTDOWN_REQ_FILE" 2>/dev/null || true)"
    rm -f "$SHUTDOWN_REQ_FILE"
    case "$raw" in
      *'"quit_docker_desktop": true'*|*'"quit_docker_desktop":true'*) quit_desktop=1 ;;
    esac
  fi

  tput cnorm 2>/dev/null || printf '\033[?25h'
  printf '\033[2J\033[H'
  do_stop || true
  if [ "$quit_desktop" -eq 1 ]; then
    echo "${C_TEAL}▸ $(msg "Quitting Docker Desktop..." "Chiusura di Docker Desktop...")${C_RESET}"
    quit_docker_desktop
    echo "${C_GREEN}✓ $(msg "Docker Desktop closed." "Docker Desktop chiuso.")${C_RESET}"
  fi
  exit 0
}

do_restart() {
  ensure_docker || return 1
  setup_compose_env
  echo "${C_TEAL}▸ $(msg "Restarting Polymer container..." "Riavvio container Polymer...")${C_RESET}"
  if container_running; then
    docker compose "${COMPOSE_ARGS[@]}" restart
  else
    docker compose "${COMPOSE_ARGS[@]}" up -d
  fi
  wait_healthy || return 1
  open_browser
}

do_status() {
  ensure_docker || return 1
  if container_running; then
    echo "${C_GREEN}● $(msg "Polymer RUNNING" "Polymer ATTIVO")${C_RESET} — $URL"
    docker stats --no-stream --format "  RAM: {{.MemUsage}} ({{.MemPerc}})  |  CPU: {{.CPUPerc}}" "$CONTAINER" 2>/dev/null || true
  else
    echo "${C_DIM}○ $(msg "Polymer STOPPED" "Polymer FERMO")${C_RESET}"
  fi
}

do_logs() {
  ensure_docker || return 1
  setup_compose_env
  echo "${C_DIM}$(msg "Live container logs (press Ctrl+C to return)..." "Log in tempo reale (premi Ctrl+C per uscire)...")${C_RESET}"
  echo
  docker compose "${COMPOSE_ARGS[@]}" logs -f --tail=100 || true
}

_validate_folder_path() {
  local val="$1"
  if [ -z "$val" ]; then
    return 0
  fi
  case "$val" in
    *\$*|*\"*|*\'*|*\#*|*\`*)
      echo "${C_RED}× $(msg "Path contains disallowed characters (\$, quotes, #, backtick)." "Il percorso contiene caratteri non ammessi (\$, virgolette, #, apici).")${C_RESET}"
      return 1 ;;
    *..*)
      echo "${C_RED}× $(msg "Path must not contain '..'." "Il percorso non deve contenere '..'.")${C_RESET}"
      return 1 ;;
  esac
  case "$val" in
    /|/bin|/bin/*|/boot|/boot/*|/dev|/dev/*|/etc|/etc/*|/lib|/lib/*|/lib64|/lib64/*|\
    /proc|/proc/*|/root|/root/*|/run|/run/*|/sbin|/sbin/*|/sys|/sys/*|/usr|/usr/*|\
    /var|/var/*|/System|/System/*|/Library|/Library/*|/Applications|/Applications/*|\
    /home|/Users|/Volumes|/mnt|/media|/opt|/tmp)
      echo "${C_RED}× $(msg "System or top-level folder is not allowed. Pick your own folder." "Cartella di sistema o di primo livello non consentita. Scegli una tua cartella.")${C_RESET}"
      return 1 ;;
  esac
  case "$val" in
    /*|[A-Za-z]:[\\/]*) return 0 ;;
    *)
      echo "${C_RED}× $(msg "Enter a full absolute path (starting with / or C:\\)." "Inserisci un percorso assoluto completo (es. /home/nome/dati).")${C_RESET}"
      return 1 ;;
  esac
}

_pick_one_folder_gui() {
  local prompt="$1"
  local picked=""
  if [ "$HOST_OS" = "macos" ] && command -v osascript >/dev/null 2>&1; then
    picked="$(osascript -e "POSIX path of (choose folder with prompt \"${prompt}\")" 2>/dev/null || true)"
    picked="${picked%/}"
    printf '%s' "$picked"
    return 0
  fi
  if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
    if command -v zenity >/dev/null 2>&1; then
      picked="$(zenity --file-selection --directory --title="$prompt" 2>/dev/null || true)"
      picked="${picked%/}"
      printf '%s' "$picked"
      return 0
    elif command -v kdialog >/dev/null 2>&1; then
      picked="$(kdialog --getexistingdirectory "$REPO_ROOT" --title "$prompt" 2>/dev/null || true)"
      picked="${picked%/}"
      printf '%s' "$picked"
      return 0
    fi
  fi
  return 1
}

do_pick_folders() {
  local in_prompt out_prompt
  in_prompt="$(msg "Choose Polymer INPUT folder (Level-1 products)" "Scegli la cartella di INPUT per Polymer (prodotti Level-1)")"
  out_prompt="$(msg "Choose Polymer OUTPUT folder (Level-2 results)" "Scegli la cartella di OUTPUT per Polymer (risultati Level-2)")"

  local in_dir="" out_dir=""
  local gui_ok=0
  if [ "$HOST_OS" = "macos" ] && command -v osascript >/dev/null 2>&1; then
    gui_ok=1
  elif [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && { command -v zenity >/dev/null 2>&1 || command -v kdialog >/dev/null 2>&1; }; then
    gui_ok=1
  fi

  if [ -f data/config/dirs.env ]; then
    echo "${C_DIM}$(msg "Current custom folders (data/config/dirs.env):" "Cartelle personalizzate attuali (data/config/dirs.env):")${C_RESET}"
    grep -E '^POLYMER_(INPUT|OUTPUT)_DIR=' data/config/dirs.env || true
    echo
  fi

  if [ "$gui_ok" -eq 1 ]; then
    echo "${C_TEAL}▸ ${in_prompt}...${C_RESET}"
    in_dir="$(_pick_one_folder_gui "$in_prompt" || true)"
    if [ -z "$in_dir" ]; then
      echo "${C_DIM}$(msg "Cancelled." "Selezione annullata.")${C_RESET}"
      return 1
    fi
    _validate_folder_path "$in_dir" || return 1

    echo "${C_TEAL}▸ ${out_prompt}...${C_RESET}"
    out_dir="$(_pick_one_folder_gui "$out_prompt" || true)"
    if [ -z "$out_dir" ]; then
      echo "${C_DIM}$(msg "Cancelled." "Selezione annullata.")${C_RESET}"
      return 1
    fi
    _validate_folder_path "$out_dir" || return 1
  else
    echo "${C_BOLD}$(msg "Configure Input / Output folders" "Configura cartelle Input / Output")${C_RESET}"
    echo "${C_DIM}$(msg "Enter absolute paths, type 'reset' to restore ./data defaults, or leave empty to cancel." "Inserisci percorsi assoluti, scrivi 'reset' per ripristinare ./data, o lascia vuoto per annullare.")${C_RESET}"
    echo
    printf "%s: " "$(msg "Input folder (Level-1)" "Cartella Input (Level-1)")"
    IFS= read -r in_dir || true
    if [ -z "$in_dir" ]; then
      echo "${C_DIM}$(msg "Cancelled." "Operazione annullata.")${C_RESET}"
      return 1
    fi
    if [ "$in_dir" = "reset" ] || [ "$in_dir" = "default" ]; then
      rm -f data/config/dirs.env
      echo "${C_GREEN}✓ $(msg "Restored default folders (./data/input, ./data/output)." "Ripristinate le cartelle predefinite (./data/input, ./data/output).")${C_RESET}"
      if container_running; then
        setup_compose_env
        docker compose "${COMPOSE_ARGS[@]}" up -d --force-recreate
        wait_healthy || true
      fi
      return 0
    fi
    in_dir="${in_dir%/}"
    _validate_folder_path "$in_dir" || return 1

    printf "%s: " "$(msg "Output folder (Level-2)" "Cartella Output (Level-2)")"
    IFS= read -r out_dir || true
    if [ -z "$out_dir" ]; then
      echo "${C_DIM}$(msg "Cancelled." "Operazione annullata.")${C_RESET}"
      return 1
    fi
    out_dir="${out_dir%/}"
    _validate_folder_path "$out_dir" || return 1
  fi

  mkdir -p data/config
  cat > data/config/dirs.env <<EOF
# Written by start-polymer.command. Delete to restore defaults.
POLYMER_INPUT_DIR=${in_dir}
POLYMER_OUTPUT_DIR=${out_dir}
EOF
  echo "${C_GREEN}✓ $(msg "Folders saved to data/config/dirs.env:" "Cartelle salvate in data/config/dirs.env:")${C_RESET}"
  echo "  Input  : $in_dir"
  echo "  Output : $out_dir"

  if container_running; then
    echo "${C_TEAL}▸ $(msg "Recreating container to apply new folders..." "Riavvio container per applicare le nuove cartelle...")${C_RESET}"
    setup_compose_env
    docker compose "${COMPOSE_ARGS[@]}" up -d --force-recreate
    wait_healthy || true
  fi
  return 0
}

# ------------------------------------------------------------------ Interactive TUI
TUI_MSG=""
TUI_MSG_KIND="info"
TUI_DOCKER_OK=0
TUI_DOCKER_INSTALLED=1
TUI_RUNNING=0
TUI_STATS=""

tui_collect_status() {
  TUI_DOCKER_OK=0
  TUI_DOCKER_INSTALLED=1
  TUI_RUNNING=0
  TUI_STATS=""
  if ! docker_installed || ! docker_compose_ok; then
    TUI_DOCKER_INSTALLED=0
    return
  fi
  if docker_ready; then
    TUI_DOCKER_OK=1
    if [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null || echo false)" = "true" ]; then
      TUI_RUNNING=1
      TUI_STATS="$(docker stats --no-stream --format '{{.MemUsage}} ({{.MemPerc}}) · CPU {{.CPUPerc}}' "$CONTAINER" 2>/dev/null || true)"
    fi
  fi
}

_pad_right() {
  local text="$1" width="$2"
  local len
  len="$(printf '%s' "$text" | LC_ALL="$UTF8_LOCALE" wc -m | tr -d ' ')"
  if [ "$len" -gt "$width" ]; then
    text="$(printf '%s' "$text" | LC_ALL="$UTF8_LOCALE" awk -v w="$width" '{printf "%s", substr($0, 1, w)}')"
    len="$width"
  fi
  local pad=$(( width - len ))
  printf "%s" "$text"
  if [ "$pad" -gt 0 ]; then
    printf "%*s" "$pad" ""
  fi
}

tui_draw() {
  local selected="$1"
  local w=68
  local bar
  bar="$(printf '─%.0s' $(seq 1 "$w"))"

  printf '\033[H'

  local subtitle fork_line credits_line
  subtitle="$(msg "v${VERSION} · Atmospheric corrector" "v${VERSION} · Correttore atmosferico")"
  fork_line="$(msg "Fork of original Polymer by HYGEOS (unofficial)" "Fork di Polymer originale di HYGEOS (non ufficiale)")"
  credits_line="HYGEOS (Polymer) · Francesco Tarini (@frabolla)"

  local lbl_docker lbl_cont lbl_ui lbl_res lbl_dirs
  lbl_docker="$(msg "Docker        " "Docker        ")"
  lbl_cont="$(msg   "Container     " "Container     ")"
  lbl_ui="$(msg     "Web UI        " "Web UI        ")"
  lbl_res="$(msg    "Resources     " "Risorse       ")"
  lbl_dirs="$(msg   "Folders       " "Cartelle      ")"

  printf "%s╭%s╮%s\033[K\n" "$C_TEAL" "$bar" "$C_RESET"
  printf "%s│%s  %sPOLYMER DOCKER%s  %s%s%s%s│%s\033[K\n" \
    "$C_TEAL" "$C_RESET" "$C_BTEAL" "$C_RESET" "$C_DIM" \
    "$(_pad_right "$subtitle" 50)" "$C_RESET" "$C_TEAL" "$C_RESET"
  printf "%s├%s┤%s\033[K\n" "$C_TEAL" "$bar" "$C_RESET"
  printf "%s│%s  %s[FORK]%s %s%s%s%s│%s\033[K\n" \
    "$C_TEAL" "$C_RESET" "$C_YELLOW" "$C_RESET" "$C_BOLD" \
    "$(_pad_right "$fork_line" 59)" "$C_RESET" "$C_TEAL" "$C_RESET"
  printf "%s│%s  Original repo  : %s%s%s%s│%s\033[K\n" \
    "$C_TEAL" "$C_RESET" "$C_BTEAL" "$(_pad_right "$UPSTREAM_REPO" 49)" "$C_RESET" "$C_TEAL" "$C_RESET"
  printf "%s│%s  $(msg "Credits       " "Crediti       ") : %s%s%s%s│%s\033[K\n" \
    "$C_TEAL" "$C_RESET" "$C_DIM" "$(_pad_right "$credits_line" 49)" "$C_RESET" "$C_TEAL" "$C_RESET"
  printf "%s├%s┤%s\033[K\n" "$C_TEAL" "$bar" "$C_RESET"

  if [ "$TUI_DOCKER_INSTALLED" -eq 0 ]; then
    printf "%s│%s  %s : %s%s%s%s│%s\033[K\n" \
      "$C_TEAL" "$C_RESET" "$lbl_docker" "$C_RED" \
      "$(_pad_right "$(msg "× Docker / Compose not installed" "× Docker / Compose non installato")" 49)" "$C_RESET" "$C_TEAL" "$C_RESET"
  elif [ "$TUI_DOCKER_OK" -eq 1 ]; then
    printf "%s│%s  %s : %s%s%s%s│%s\033[K\n" \
      "$C_TEAL" "$C_RESET" "$lbl_docker" "$C_GREEN" \
      "$(_pad_right "$(msg "● Running" "● Attivo")" 49)" "$C_RESET" "$C_TEAL" "$C_RESET"
  else
    local stopped_txt
    if docker_can_autostart; then
      stopped_txt="$(msg "○ Stopped (auto-starts on Start)" "○ Fermo (avvio auto su Avvia)")"
    else
      stopped_txt="$(msg "○ Stopped (start Docker first)" "○ Fermo (avvia prima Docker)")"
    fi
    printf "%s│%s  %s : %s%s%s%s│%s\033[K\n" \
      "$C_TEAL" "$C_RESET" "$lbl_docker" "$C_YELLOW" \
      "$(_pad_right "$stopped_txt" 49)" "$C_RESET" "$C_TEAL" "$C_RESET"
  fi

  if [ "$TUI_RUNNING" -eq 1 ]; then
    printf "%s│%s  %s : %s%s%s%s│%s\033[K\n" \
      "$C_TEAL" "$C_RESET" "$lbl_cont" "$C_GREEN" \
      "$(_pad_right "$(msg "● RUNNING" "● IN ESECUZIONE")" 49)" "$C_RESET" "$C_TEAL" "$C_RESET"
    printf "%s│%s  %s : %s%s%s%s│%s\033[K\n" \
      "$C_TEAL" "$C_RESET" "$lbl_ui" "$C_BTEAL" \
      "$(_pad_right "$URL" 49)" "$C_RESET" "$C_TEAL" "$C_RESET"
    if [ -n "$TUI_STATS" ]; then
      printf "%s│%s  %s : %s%s%s%s│%s\033[K\n" \
        "$C_TEAL" "$C_RESET" "$lbl_res" "$C_DIM" \
        "$(_pad_right "$TUI_STATS" 49)" "$C_RESET" "$C_TEAL" "$C_RESET"
    fi
  else
    printf "%s│%s  %s : %s%s%s%s│%s\033[K\n" \
      "$C_TEAL" "$C_RESET" "$lbl_cont" "$C_DIM" \
      "$(_pad_right "$(msg "○ STOPPED" "○ FERMO")" 49)" "$C_RESET" "$C_TEAL" "$C_RESET"
    printf "%s│%s  %s : %s%s%s%s│%s\033[K\n" \
      "$C_TEAL" "$C_RESET" "$lbl_ui" "$C_DIM" \
      "$(_pad_right "$URL (offline)" 49)" "$C_RESET" "$C_TEAL" "$C_RESET"
  fi

  local dirs_txt
  if [ -f data/config/dirs.env ]; then
    dirs_txt="$(msg "custom (data/config/dirs.env)" "personalizzate (data/config/dirs.env)")"
  else
    dirs_txt="$(msg "default (./data)" "predefinite (./data)")"
  fi
  printf "%s│%s  %s : %s%s%s%s│%s\033[K\n" \
    "$C_TEAL" "$C_RESET" "$lbl_dirs" "$C_DIM" \
    "$(_pad_right "$dirs_txt" 49)" "$C_RESET" "$C_TEAL" "$C_RESET"

  printf "%s├%s┤%s\033[K\n" "$C_TEAL" "$bar" "$C_RESET"

  local first_label
  if [ "$TUI_RUNNING" -eq 1 ]; then
    first_label="$(msg "Open Polymer in browser" "Apri Polymer nel browser")"
  else
    first_label="$(msg "Start Polymer and open browser" "Avvia Polymer e apri browser")"
  fi

  # Language toggle label is ALWAYS written in English by design.
  local lang_label="Change language (English -> Italiano)"
  if [ "$UI_LANG" = "it" ]; then
    lang_label="Change language (Italiano -> English)"
  fi

  local items=(
    "1  $first_label"
    "2  $(msg "Restart container" "Riavvia container")"
    "3  $(msg "Stop container" "Ferma container")"
    "4  $(msg "Rebuild image and start" "Ricostruisci immagine e avvia")"
    "5  $(msg "Live container logs" "Log in tempo reale")"
    "6  $(msg "Refresh status / RAM" "Aggiorna stato / RAM")"
    "7  $(msg "Select Input/Output folders" "Scegli cartelle Input/Output")"
    "8  $(msg "About, credits & original repo" "Informazioni, crediti e repo originale")"
    "9  $lang_label"
    "q  $(msg "Quit" "Esci")"
  )

  local idx=0
  for item in "${items[@]}"; do
    if [ "$idx" -eq "$selected" ]; then
      printf "%s│%s %s▸ %s %s%s│%s\033[K\n" \
        "$C_TEAL" "$C_RESET" "$C_SEL" "$(_pad_right "$item" 64)" "$C_RESET" "$C_TEAL" "$C_RESET"
    else
      printf "%s│%s    %s%s│%s\033[K\n" \
        "$C_TEAL" "$C_RESET" "$(_pad_right "$item" 64)" "$C_TEAL" "$C_RESET"
    fi
    idx=$((idx + 1))
  done

  printf "%s╰%s╯%s\033[K\n" "$C_TEAL" "$bar" "$C_RESET"

  if [ -n "$TUI_MSG" ]; then
    local mc="$C_TEAL"
    [ "$TUI_MSG_KIND" = "ok" ] && mc="$C_GREEN"
    [ "$TUI_MSG_KIND" = "err" ] && mc="$C_RED"
    printf "  %s%s%s\033[K\n" "$mc" "$TUI_MSG" "$C_RESET"
  else
    printf "\033[K\n"
  fi
  printf "  %s%s%s\033[K\n" "$C_DIM" \
    "$(msg "↑/↓ Move  •  Enter Run  •  1-9 Shortcut  •  q Quit" "↑/↓ Muovi  •  Invio Esegui  •  1-9 Tasto rapido  •  q Esci")" \
    "$C_RESET"
  printf '\033[J'
}

tui_run_action() {
  local idx="$1"
  # Fast toggle language without clearing/exiting raw UI flow
  if [ "$idx" -eq 8 ]; then
    if [ "$UI_LANG" = "en" ]; then
      UI_LANG="it"
      TUI_MSG="✓ Lingua impostata su Italiano"
    else
      UI_LANG="en"
      TUI_MSG="✓ Language set to English"
    fi
    TUI_MSG_KIND="ok"
    return
  fi

  tput cnorm 2>/dev/null || printf '\033[?25h'
  printf '\033[2J\033[H'
  case "$idx" in
    0)
      if [ "$TUI_RUNNING" -eq 1 ]; then
        open_browser
        TUI_MSG="✓ $(msg "Browser opened at" "Browser aperto su") $URL"
        TUI_MSG_KIND="ok"
      else
        if do_start auto; then
          TUI_MSG="✓ $(msg "Polymer started at" "Polymer avviato su") $URL"
          TUI_MSG_KIND="ok"
        else
          TUI_MSG="× $(msg "Startup failed" "Errore durante l'avvio")"
          TUI_MSG_KIND="err"
          pause_prompt
        fi
      fi
      ;;
    1)
      if do_restart; then
        TUI_MSG="✓ $(msg "Container restarted" "Container riavviato")"
        TUI_MSG_KIND="ok"
      else
        TUI_MSG="× $(msg "Restart failed" "Errore durante il riavvio")"
        TUI_MSG_KIND="err"
        pause_prompt
      fi
      ;;
    2)
      if do_stop; then
        TUI_MSG="✓ $(msg "Container stopped" "Container fermato")"
        TUI_MSG_KIND="ok"
      else
        TUI_MSG="× $(msg "Stop failed" "Errore durante l'arresto")"
        TUI_MSG_KIND="err"
        pause_prompt
      fi
      ;;
    3)
      if do_start always; then
        TUI_MSG="✓ $(msg "Image rebuilt and started" "Immagine ricostruita e container avviato")"
        TUI_MSG_KIND="ok"
      else
        TUI_MSG="× $(msg "Rebuild failed" "Rebuild fallito")"
        TUI_MSG_KIND="err"
        pause_prompt
      fi
      ;;
    4)
      trap '' INT
      (trap - INT; do_logs) || true
      trap cleanup_terminal EXIT INT TERM
      TUI_MSG="$(msg "Returned from logs" "Ritornato dai log")"
      TUI_MSG_KIND="info"
      ;;
    5)
      TUI_MSG="✓ $(msg "Status refreshed" "Stato aggiornato")"
      TUI_MSG_KIND="ok"
      ;;
    6)
      if do_pick_folders; then
        TUI_MSG="✓ $(msg "Input/Output folders updated" "Cartelle Input/Output aggiornate")"
        TUI_MSG_KIND="ok"
      else
        TUI_MSG="$(msg "Folder selection unchanged" "Selezione cartelle non modificata")"
        TUI_MSG_KIND="info"
        pause_prompt
      fi
      ;;
    7)
      do_about
      pause_prompt
      TUI_MSG=""
      ;;
    9)
      exit 0
      ;;
  esac
  tput civis 2>/dev/null || printf '\033[?25l'
  printf '\033[2J\033[H'
}

do_tui() {
  if [ ! -t 0 ] || [ ! -t 1 ]; then
    do_start auto
    return
  fi

  local selected=0
  local count=10
  local need_draw=1
  tput civis 2>/dev/null || printf '\033[?25l'
  printf '\033[2J\033[H'
  tui_collect_status

  while true; do
    if [ "$need_draw" -eq 1 ]; then
      tui_draw "$selected"
      need_draw=0
    fi

    if [ -f "$SHUTDOWN_REQ_FILE" ]; then
      handle_web_shutdown
    fi

    local key=""
    local rc=0
    IFS= read -r -s -n 1 -t 1 key || rc=$?
    if [ "$rc" -ne 0 ]; then
      # In Bash 3.2 (macOS), read -t timeout returns 1 (same as EOF); only break if stdin is closed.
      if [ ! -t 0 ]; then
        break
      fi
      continue
    fi
    need_draw=1

    if [ "$key" = $'\x1b' ]; then
      local seq=""
      IFS= read -r -s -n 2 -t 1 seq || true
      case "$seq" in
        "[A"|"OA") selected=$(( (selected - 1 + count) % count )) ;;
        "[B"|"OB") selected=$(( (selected + 1) % count )) ;;
      esac
    elif [ "$key" = "" ] || [ "$key" = $'\n' ] || [ "$key" = $'\r' ]; then
      tui_run_action "$selected"
      [ "$selected" -ne 8 ] && tui_collect_status
    else
      case "$key" in
        1) selected=0; tui_run_action 0; tui_collect_status ;;
        2) selected=1; tui_run_action 1; tui_collect_status ;;
        3) selected=2; tui_run_action 2; tui_collect_status ;;
        4) selected=3; tui_run_action 3; tui_collect_status ;;
        5) selected=4; tui_run_action 4; tui_collect_status ;;
        6) selected=5; tui_run_action 5; tui_collect_status ;;
        7) selected=6; tui_run_action 6; tui_collect_status ;;
        8) selected=7; tui_run_action 7; tui_collect_status ;;
        9) selected=8; tui_run_action 8 ;;
        q|Q) exit 0 ;;
        k|K) selected=$(( (selected - 1 + count) % count )) ;;
        j|J) selected=$(( (selected + 1) % count )) ;;
      esac
    fi
  done
}

# ------------------------------------------------------------------ Dispatch
CMD="${1:-}"
case "$CMD" in
  ""|tui|--tui)                 do_tui ;;
  start|--start|avvia)          do_start auto || { pause_prompt; exit 1; } ;;
  stop|--stop|ferma)            do_stop || { pause_prompt; exit 1; } ;;
  restart|--restart|riavvia)    do_restart || { pause_prompt; exit 1; } ;;
  rebuild|--rebuild)            do_start always || { pause_prompt; exit 1; } ;;
  status|--status|stato)        do_status ;;
  logs|--logs)                  do_logs ;;
  folders|--folders|cartelle)   do_pick_folders ;;
  about|--about|crediti)        do_about ;;
  help|-h|--help)               print_help ;;
  *)
    echo "${C_RED}$(msg "Unknown command:" "Comando sconosciuto:")${C_RESET} $CMD"
    echo
    print_help
    exit 1
    ;;
esac
