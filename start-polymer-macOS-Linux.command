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
#   ./start-polymer-macOS-Linux.command              Open interactive TUI (double-click friendly)
#   ./start-polymer-macOS-Linux.command start        Start Docker (if needed), container & browser
#   ./start-polymer-macOS-Linux.command stop         Stop container
#   ./start-polymer-macOS-Linux.command restart      Restart container & open browser
#   ./start-polymer-macOS-Linux.command rebuild      Rebuild Docker image (--no-cache) & start
#   ./start-polymer-macOS-Linux.command check        Verify RAM, disk space for build & Docker status
#   ./start-polymer-macOS-Linux.command status       Show live container status & RAM/CPU
#   ./start-polymer-macOS-Linux.command logs         Follow container logs
#   ./start-polymer-macOS-Linux.command folders      Pick Input/Output folders
#   ./start-polymer-macOS-Linux.command cli <cmd>    Run official Polymer CLI in container
#   ./start-polymer-macOS-Linux.command about        Show fork notice, credits & licence info
#   ./start-polymer-macOS-Linux.command help         Show help

set -euo pipefail

# Follow symbolic links, so that a shortcut to this file still finds the project.
_self="$0"
while [ -L "$_self" ]; do
  _self_dir="$(cd -P "$(dirname "$_self")" && pwd)"
  _self="$(readlink "$_self")"
  case "$_self" in /*) ;; *) _self="$_self_dir/$_self" ;; esac
done
REPO_ROOT="$(cd "$(dirname "$_self")" && pwd)"
cd "$REPO_ROOT"

_resolve_configured_port() {
  local p="${POLYMER_PORT:-}"
  if [ -z "$p" ] && [ -f "$REPO_ROOT/data/config/dirs.env" ]; then
    p="$(awk -F= '/^POLYMER_PORT=/{print $2; exit}' "$REPO_ROOT/data/config/dirs.env" 2>/dev/null | tr -d '\r"'\''[:space:]' || true)"
  fi
  case "$p" in
    ''|*[!0-9]*) p="8501" ;;
    *)
      if [ "$p" -lt 1024 ] || [ "$p" -gt 65535 ]; then
        p="8501"
      fi
      ;;
  esac
  printf '%s' "$p"
}
PORT="$(_resolve_configured_port)"
export POLYMER_PORT="$PORT"
URL="http://localhost:${PORT}"
CONTAINER="polymer-gui"
SHUTDOWN_REQ_FILE="data/config/.polymer_shutdown_request"
OPEN_FOLDER_REQ_FILE="data/config/.polymer_open_folder_request"
OPEN_FOLDER_ACK_FILE="data/config/.polymer_open_folder_ack"
BUILD_HASH_CACHE_FILE="data/config/.polymer_last_build_hash"
BASE_IMAGE="mambaorg/micromamba:1.5-jammy@sha256:210b5453f73baf5dce1f72ec269564c11fa6bcc60fa7f4cc8b883e7e3272c6e4"
UPSTREAM_REPO="https://github.com/hygeos/polymer"
FORK_REPO="https://github.com/frabolla/polymer-docker"
RELEASES_API_URL="https://api.github.com/repos/frabolla/polymer-docker/releases/latest"
UPDATE_CACHE_FILE="data/config/.polymer_update_cache.json"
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

TUI_ALT_SCREEN=0
ORIG_STTY=""
[ -t 0 ] && ORIG_STTY="$(stty -g 2>/dev/null || true)"
cleanup_terminal() {
  if [ "$TUI_ALT_SCREEN" -eq 1 ]; then
    printf '\033[?1049l' 2>/dev/null || true
    TUI_ALT_SCREEN=0
  fi
  if [ -t 1 ]; then
    tput cnorm 2>/dev/null || printf '\033[?25h'
  fi
  if [ -t 0 ]; then
    if [ -n "$ORIG_STTY" ]; then
      stty "$ORIG_STTY" 2>/dev/null || true
    else
      stty echo 2>/dev/null || true
    fi
  fi
}
# Signals must end the script: a handler that only tidies up would let the menu
# loop carry on drawing on the normal screen.
# Temporary folder of a Docker Desktop installation in progress.
_DD_TMP_DIR=""
_cleanup_docker_download() {
  [ -n "$_DD_TMP_DIR" ] || return 0
  if [ -d "$_DD_TMP_DIR/mnt" ]; then
    hdiutil detach "$_DD_TMP_DIR/mnt" -quiet >/dev/null 2>&1 || true
    rm -rf "/Applications/Docker.app.polymer-new" 2>/dev/null || true
  fi
  rm -rf "$_DD_TMP_DIR" 2>/dev/null || true
  _DD_TMP_DIR=""
}
_set_exit_traps() {
  trap 'cleanup_terminal; _cleanup_docker_download' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  trap 'exit 129' HUP
}
_set_exit_traps

# macOS ships /usr/bin/git and /usr/bin/python3 as placeholders that only open the
# "install developer tools" window: a command on PATH is not necessarily usable.
_is_xcode_stub() {
  [ "$(uname -s)" = "Darwin" ] || return 1
  case "$1" in /usr/bin/*) ! xcode-select -p >/dev/null 2>&1 ;; *) return 1 ;; esac
}
_PY3_STATE=""
_has_python3() {
  if [ -z "$_PY3_STATE" ]; then
    local bin=""
    _PY3_STATE=no
    bin="$(command -v python3 2>/dev/null || true)"
    if [ -n "$bin" ] && ! _is_xcode_stub "$bin" && python3 -c 'import sys' >/dev/null 2>&1; then
      _PY3_STATE=yes
    fi
  fi
  [ "$_PY3_STATE" = yes ]
}
_has_git() {
  local bin=""
  bin="$(command -v git 2>/dev/null || true)"
  [ -n "$bin" ] && ! _is_xcode_stub "$bin"
}

_tui_echo_off() {
  [ -t 0 ] && stty -echo 2>/dev/null || true
}

_tui_echo_on() {
  [ -t 0 ] && stty echo 2>/dev/null || true
}

TUI_KEY_TOKEN=""
_tui_read_key() {
  TUI_KEY_TOKEN=""
  local k="" rc=0
  IFS= read -r -s -n 1 -t 1 k || rc=$?
  if [ "$rc" -ne 0 ]; then
    return "$rc"
  fi
  if [ "$k" = "" ] || [ "$k" = $'\n' ] || [ "$k" = $'\r' ]; then
    TUI_KEY_TOKEN="ENTER"
    return 0
  fi
  if [ "$k" = $'\x1b' ]; then
    local c1="" c2="" seq="" ch=""
    IFS= read -r -s -n 1 -t 1 c1 || true
    if [ -z "$c1" ]; then
      TUI_KEY_TOKEN="ESC"
      return 0
    fi
    if [ "$c1" = "[" ] || [ "$c1" = "O" ]; then
      IFS= read -r -s -n 1 -t 1 c2 || true
      seq="${c1}${c2}"
      if [ "$c1" = "[" ]; then
        case "$c2" in
          M)
            local _m=""
            IFS= read -r -s -n 3 -t 1 _m || true
            TUI_KEY_TOKEN="IGNORE"
            return 0
            ;;
          [0-9]|';'|'<'|'?'|'=')
            local _n=0
            while [ "$_n" -lt 24 ]; do
              IFS= read -r -s -n 1 -t 1 ch || break
              [ -z "$ch" ] && break
              seq="${seq}${ch}"
              case "$ch" in
                [A-Za-z~]) break ;;
              esac
              _n=$((_n + 1))
            done
            ;;
        esac
      fi
      case "$seq" in
        "[A"|"OA"|"[1;"*A|"[5~"|"["*"A") TUI_KEY_TOKEN="UP" ;;
        "[B"|"OB"|"[1;"*B|"[6~"|"["*"B") TUI_KEY_TOKEN="DOWN" ;;
        "[H"|"OH"|"[1~"|"[7~") TUI_KEY_TOKEN="HOME" ;;
        "[F"|"OF"|"[4~"|"[8~") TUI_KEY_TOKEN="END" ;;
        "[<64;"*) TUI_KEY_TOKEN="UP" ;;
        "[<65;"*) TUI_KEY_TOKEN="DOWN" ;;
        *) TUI_KEY_TOKEN="IGNORE" ;;
      esac
      return 0
    fi
    TUI_KEY_TOKEN="IGNORE"
    return 0
  fi
  TUI_KEY_TOKEN="$k"
  return 0
}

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
  ${C_TEAL}rebuild${C_RESET}            Ricostruisce l'immagine Docker (--no-cache opzionale) e riavvia
  ${C_TEAL}check${C_RESET}   | verifica Verifica preventiva RAM, spazio disco per rebuild e Docker
  ${C_TEAL}status${C_RESET}  | stato    Mostra stato del container e uso RAM/CPU
  ${C_TEAL}logs${C_RESET}               Mostra i log del container in tempo reale
  ${C_TEAL}folders${C_RESET} | cartelle Sceglie le cartelle Input/Output
  ${C_TEAL}update${C_RESET}  | aggiorna Controlla e installa aggiornamenti di Polymer-GUI
  ${C_TEAL}cli${C_RESET} <comando>      Esegue i comandi CLI ufficiali di Polymer (cli help)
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
  ${C_TEAL}rebuild${C_RESET}            Rebuild the Docker image (optional --no-cache) and restart
  ${C_TEAL}check${C_RESET}              Pre-flight check of RAM, disk space for build & Docker
  ${C_TEAL}status${C_RESET}             Show container status and live RAM/CPU usage
  ${C_TEAL}logs${C_RESET}               Follow container logs in real time
  ${C_TEAL}folders${C_RESET}            Choose Input/Output folders
  ${C_TEAL}update${C_RESET}             Check and install Polymer-GUI updates (--check)
  ${C_TEAL}cli${C_RESET} <cmd>          Run official Polymer CLI in container (cli help for details)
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
    for dbin in "/Applications/Docker.app/Contents/Resources/bin" "${HOME:+$HOME/Applications/Docker.app/Contents/Resources/bin}"; do
      if [ -n "$dbin" ] && [ -x "$dbin/docker" ]; then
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

_macos_sysctl() {
  if command -v sysctl >/dev/null 2>&1; then
    sysctl "$@"
  elif [ -x /usr/sbin/sysctl ]; then
    /usr/sbin/sysctl "$@"
  else
    return 1
  fi
}

detect_arch() {
  local m
  m="$(uname -m)"
  if [ "$HOST_OS" = "macos" ] && [ "$m" = "x86_64" ]; then
    if [ "$(_macos_sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" = "1" ]; then
      m="arm64"
    fi
  fi
  case "$m" in
    arm64|aarch64) echo "arm64" ;;
    x86_64|amd64) echo "amd64" ;;
    *)
      echo "! Unrecognised processor type '$m': assuming amd64 (x86_64)." >&2
      echo "amd64"
      ;;
  esac
}
HOST_ARCH="$(detect_arch)"

install_docker_desktop_macos() {
  if ! command -v curl >/dev/null 2>&1 || ! command -v hdiutil >/dev/null 2>&1; then
    return 1
  fi
  local arch dmg_url tmp_dir tmp_dmg mnt_dir
  arch="$HOST_ARCH"
  if [ "$arch" = "arm64" ]; then
    dmg_url="https://desktop.docker.com/mac/main/arm64/Docker.dmg"
  else
    dmg_url="https://desktop.docker.com/mac/main/amd64/Docker.dmg"
  fi
  tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/polymer-docker-desktop.XXXXXX")"
  _DD_TMP_DIR="$tmp_dir"
  tmp_dmg="$tmp_dir/Docker.dmg"
  mnt_dir="$tmp_dir/mnt"
  mkdir -p "$mnt_dir"

  echo "${C_TEAL}▸ $(msg "Downloading Docker Desktop ($arch)..." "Download di Docker Desktop ($arch)...")${C_RESET}"
  if ! curl -fL --progress-bar "$dmg_url" -o "$tmp_dmg"; then
    rm -rf "$tmp_dir"
    return 1
  fi

  echo "${C_TEAL}▸ $(msg "Installing Docker.app into /Applications..." "Installazione di Docker.app in /Applications...")${C_RESET}"
  if ! hdiutil attach "$tmp_dmg" -nobrowse -quiet -mountpoint "$mnt_dir"; then
    rm -rf "$tmp_dir"
    return 1
  fi
  local copied=0
  if [ -d "$mnt_dir/Docker.app" ]; then
    # Copy next to the final place first: a failed copy leaves no half application.
    rm -rf "/Applications/Docker.app.polymer-new" 2>/dev/null || true
    if ditto "$mnt_dir/Docker.app" "/Applications/Docker.app.polymer-new"; then
      rm -rf "/Applications/Docker.app" 2>/dev/null || true
      if mv "/Applications/Docker.app.polymer-new" "/Applications/Docker.app"; then
        copied=1
      fi
    else
      rm -rf "/Applications/Docker.app.polymer-new" 2>/dev/null || true
    fi
  fi
  hdiutil detach "$mnt_dir" -quiet 2>/dev/null || true
  rm -rf "$tmp_dir" 2>/dev/null || true

  if [ "$copied" -ne 1 ] || [ ! -d "/Applications/Docker.app" ]; then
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
      [ -d "/Applications/Docker.app" ] || { [ -n "${HOME:-}" ] && [ -d "$HOME/Applications/Docker.app" ]; }
      ;;
    linux)
      command -v systemctl >/dev/null 2>&1 && systemctl --user cat docker-desktop.service >/dev/null 2>&1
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
  echo "  $(msg "What to do: open Docker Desktop yourself, wait until it shows 'Engine running' (accept any window it shows), then start Polymer again. If it stays stuck, quit Docker Desktop or restart the computer." "Cosa fare: apri tu Docker Desktop, attendi 'Engine running' (conferma eventuali finestre), poi riavvia Polymer. Se resta bloccato, chiudi Docker Desktop o riavvia il computer.")"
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
      # Derivatives (Mint, Pop!_OS, ...) use the repository of their parent.
      case "$distro_id" in
        ubuntu|debian) ;;
        *)
          local parent_codename=""
          parent_codename="$(. /etc/os-release && printf '%s' "${UBUNTU_CODENAME:-}")"
          if [ -n "$parent_codename" ]; then
            distro_id=ubuntu
            distro_codename="$parent_codename"
          elif (. /etc/os-release && case " ${ID_LIKE:-} " in *" debian "*) exit 0 ;; *) exit 1 ;; esac); then
            distro_id=debian
          fi
          ;;
      esac
    fi
    if [ -n "$distro_id" ] && [ -n "$distro_codename" ]; then
      local tmp_dir tmp_deb
      tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/polymer-docker-desktop.XXXXXX")"
      chmod 755 "$tmp_dir"  # apt reads the package as its own unprivileged user
      _DD_TMP_DIR="$tmp_dir"
      tmp_deb="$tmp_dir/docker-desktop-amd64.deb"
      echo "${C_TEAL}▸ $(msg "Configuring Docker repository and downloading Docker Desktop (amd64)..." "Configurazione repository Docker e download di Docker Desktop (amd64)...")${C_RESET}"
      sudo apt-get update && sudo apt-get install -y ca-certificates curl gnupg || { rm -rf "$tmp_dir"; return 1; }
      sudo install -m 0755 -d /etc/apt/keyrings
      curl -fsSL "https://download.docker.com/linux/${distro_id}/gpg" | sudo gpg --batch --yes --dearmor -o /etc/apt/keyrings/docker.gpg || { rm -rf "$tmp_dir"; return 1; }
      sudo chmod a+r /etc/apt/keyrings/docker.gpg
      echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/${distro_id} ${distro_codename} stable" | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
      sudo apt-get update || { rm -rf "$tmp_dir"; return 1; }
      if curl -fL --progress-bar "https://desktop.docker.com/linux/main/amd64/docker-desktop-amd64.deb" -o "$tmp_deb"; then
        chmod 644 "$tmp_deb"
        local rc=0
        sudo apt-get install -y "$tmp_deb" || rc=$?
        rm -rf "$tmp_dir"
        return "$rc"
      fi
      rm -rf "$tmp_dir"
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
      elif [ -n "${HOME:-}" ] && [ -d "$HOME/Applications/Docker.app" ]; then
        app_path="$HOME/Applications/Docker.app"
      fi
      if [ -n "$app_path" ]; then
        echo "${C_TEAL}▸ $(msg "Starting Docker Desktop automatically..." "Avvio automatico di Docker Desktop...")${C_RESET}"
        open -a "$app_path"
        wait_for_docker_daemon && return 0 || return 1
      fi
    elif [ "$HOST_OS" = "linux" ]; then
      if command -v systemctl >/dev/null 2>&1 && systemctl --user cat docker-desktop.service >/dev/null 2>&1; then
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

  PORT="$(_resolve_configured_port)"
  export POLYMER_PORT="$PORT"
  URL="http://localhost:${PORT}"
  export POLYMER_HOST_DIR="$REPO_ROOT/data"
  export POLYMER_GUI_VERSION="${VERSION:-dev}"
  compute_build_hashes
  export POLYMER_DEPS_HASH="${CURRENT_DEPS_HASH:-unknown}"
  export POLYMER_BUILD_HASH="${CURRENT_BUILD_HASH:-unknown}"
  local host_ram_mb=""
  host_ram_mb="$(detect_host_ram_mb 2>/dev/null || true)"
  if [ -n "$host_ram_mb" ]; then
    export POLYMER_HOST_RAM_MB="$host_ram_mb"
  fi
  if [ "$HOST_OS" = "linux" ]; then
    export POLYMER_UID="$(id -u)"
    export POLYMER_GID="$(id -g)"
  fi

  COMPOSE_ARGS=(-f docker/docker-compose.yml)
  if [ -f data/config/dirs.env ]; then
    COMPOSE_ARGS=(--env-file data/config/dirs.env "${COMPOSE_ARGS[@]}")
  fi
}

MIN_REQ_RAM_MB=7400
REC_REQ_RAM_MB=15000
MIN_BUILD_NOCACHE_MB=8704
MIN_BUILD_FULL_MB=8192
MIN_BUILD_CACHED_MB=6144
MIN_BUILD_LIGHT_MB=1536
MIN_RUNTIME_DATA_MB=512
WARN_RUNTIME_DATA_MB=2048

CURRENT_DEPS_HASH=""
CURRENT_BUILD_HASH=""

_sha256_16() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum | awk '{print substr($1,1,16)}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 | awk '{print substr($1,1,16)}'
  elif command -v openssl >/dev/null 2>&1; then
    openssl dgst -sha256 | awk '{print substr($NF,1,16)}'
  else
    cksum | awk '{printf "%016x", $1}'
  fi
}

_compute_build_hashes_shell() {
  local df="$REPO_ROOT/docker/Dockerfile"
  if [ ! -f "$df" ]; then
    CURRENT_DEPS_HASH="unknown"
    CURRENT_BUILD_HASH="unknown"
    return 0
  fi
  local f rel
  CURRENT_DEPS_HASH="$(
    {
      printf 'docker/Dockerfile:head\n'
      awk '/^ARG POLYMER_GUI_VERSION/{exit} {print}' "$df" | tr -d '\r'
      printf '\n'
      for rel in docker/environment.amd64.yml docker/environment.arm64.yml meson.build makefile pyproject.toml; do
        f="$REPO_ROOT/$rel"
        if [ -f "$f" ]; then
          printf '%s\n' "$rel"
          tr -d '\r' < "$f"
          printf '\n'
        fi
      done
      for d in polymer tools; do
        if [ -d "$REPO_ROOT/$d" ]; then
          (cd "$REPO_ROOT" && find "$d" -type f \
            ! -path '*/__pycache__/*' ! -path '*/.*' \
            ! -name '*.pyc' ! -name '*.pyo' ! -name '*.so' \
            ! -name '*.pyd' ! -name '*.o' ! -name '*.c.tmp' \
            | LC_ALL=C sort) | while IFS= read -r rel; do
              [ -n "$rel" ] || continue
              printf '%s\n' "$rel"
              tr -d '\r' < "$REPO_ROOT/$rel"
              printf '\n'
            done
        fi
      done
    } | _sha256_16
  )"

  CURRENT_BUILD_HASH="$(
    {
      printf 'deps:%s\n' "$CURRENT_DEPS_HASH"
      printf 'docker/Dockerfile:tail\n'
      awk '/^ARG POLYMER_GUI_VERSION/{flag=1} flag{print}' "$df" | tr -d '\r'
      printf '\n'
      for rel in VERSION LICENCE.TXT docker/entrypoint.sh; do
        f="$REPO_ROOT/$rel"
        if [ -f "$f" ]; then
          printf '%s\n' "$rel"
          tr -d '\r' < "$f"
          printf '\n'
        fi
      done
      if [ -d "$REPO_ROOT/docker/app" ]; then
        (cd "$REPO_ROOT" && find "docker/app" -type f \
          ! -path '*/__pycache__/*' ! -path '*/.*' \
          ! -name '*.pyc' ! -name '*.pyo' \
          | LC_ALL=C sort) | while IFS= read -r rel; do
            [ -n "$rel" ] || continue
            printf '%s\n' "$rel"
            tr -d '\r' < "$REPO_ROOT/$rel"
            printf '\n'
          done
      fi
    } | _sha256_16
  )"
}

compute_build_hashes() {
  if [ ! -f "$REPO_ROOT/docker/Dockerfile" ]; then
    CURRENT_DEPS_HASH="unknown"
    CURRENT_BUILD_HASH="unknown"
    return 0
  fi
  if _has_python3; then
    local out=""
    out="$(python3 - "$REPO_ROOT" 2>/dev/null <<'PYEOF' || true
import hashlib, pathlib, sys
root = pathlib.Path(sys.argv[1])
df_path = root / "docker/Dockerfile"
if not df_path.is_file():
    print("unknown unknown")
    raise SystemExit(0)
df_lines = df_path.read_bytes().replace(b"\r", b"").splitlines(keepends=True)
head_lines, tail_lines = [], []
state = "head"
for ln in df_lines:
    if ln.startswith(b"ARG POLYMER_GUI_VERSION"):
        state = "tail"
    if state == "head":
        head_lines.append(ln)
    else:
        tail_lines.append(ln)

def feed_file(h, rel_posix, path):
    h.update(rel_posix.encode("utf-8") + b"\n")
    h.update(path.read_bytes().replace(b"\r", b"") + b"\n")

def skip_file(rel_posix, is_deps):
    parts = rel_posix.split("/")
    if "__pycache__" in parts or any(p.startswith(".") for p in parts):
        return True
    if rel_posix.endswith((".pyc", ".pyo")):
        return True
    if is_deps and rel_posix.endswith((".so", ".pyd", ".o", ".c.tmp")):
        return True
    return False

hd = hashlib.sha256()
hd.update(b"docker/Dockerfile:head\n" + b"".join(head_lines) + b"\n")
for rel in ("docker/environment.amd64.yml", "docker/environment.arm64.yml", "meson.build", "makefile", "pyproject.toml"):
    p = root / rel
    if p.is_file():
        feed_file(hd, rel, p)
for d in ("polymer", "tools"):
    dp = root / d
    if dp.is_dir():
        rels = sorted(
            p.relative_to(root).as_posix()
            for p in dp.rglob("*")
            if p.is_file()
        )
        for rel in rels:
            if not skip_file(rel, True):
                feed_file(hd, rel, root / rel)
deps_hash = hd.hexdigest()[:16]

hb = hashlib.sha256()
hb.update(f"deps:{deps_hash}\n".encode("utf-8"))
hb.update(b"docker/Dockerfile:tail\n" + b"".join(tail_lines) + b"\n")
for rel in ("VERSION", "LICENCE.TXT", "docker/entrypoint.sh"):
    p = root / rel
    if p.is_file():
        feed_file(hb, rel, p)
app_dp = root / "docker/app"
if app_dp.is_dir():
    rels = sorted(
        p.relative_to(root).as_posix()
        for p in app_dp.rglob("*")
        if p.is_file()
    )
    for rel in rels:
        if not skip_file(rel, False):
            feed_file(hb, rel, root / rel)
build_hash = hb.hexdigest()[:16]
print(f"{deps_hash} {build_hash}")
PYEOF
    )"
    if [ -n "$out" ]; then
      CURRENT_DEPS_HASH="${out%% *}"
      CURRENT_BUILD_HASH="${out##* }"
      return 0
    fi
  fi
  _compute_build_hashes_shell
}

save_last_build_hash() {
  compute_build_hashes
  if [ -n "$CURRENT_BUILD_HASH" ] && [ "$CURRENT_BUILD_HASH" != "unknown" ]; then
    mkdir -p "$REPO_ROOT/data/config" 2>/dev/null || true
    printf 'DEPS_HASH=%s\nBUILD_HASH=%s\nVERSION=%s\n' \
      "$CURRENT_DEPS_HASH" "$CURRENT_BUILD_HASH" "$VERSION" \
      > "$REPO_ROOT/$BUILD_HASH_CACHE_FILE" 2>/dev/null || true
  fi
}

required_build_space_mb() {
  local mode="${1:-none}"
  case "$mode" in
    forced_nocache) printf '%s' "$MIN_BUILD_NOCACHE_MB" ;;
    missing|full)   printf '%s' "$MIN_BUILD_FULL_MB" ;;
    forced)         printf '%s' "$MIN_BUILD_CACHED_MB" ;;
    light)          printf '%s' "$MIN_BUILD_LIGHT_MB" ;;
    *)              printf '0' ;;
  esac
}

_df_free_mb() {
  local target="${1:-$REPO_ROOT}"
  while [ ! -e "$target" ] && [ "$target" != "/" ] && [ "$target" != "." ]; do
    target="$(dirname "$target")"
  done
  [ -e "$target" ] || target="$REPO_ROOT"
  local kb=""
  kb="$(df -Pk "$target" 2>/dev/null | awk 'NR==2 {for (i = 2; i <= NF; i++) if ($i ~ /^[0-9]+%$/) {print $(i - 1); exit}}' || true)"
  case "$kb" in
    ''|*[!0-9]*) return 1 ;;
    *) printf '%s' "$((kb / 1024))" ;;
  esac
}

detect_docker_host_path() {
  if docker_installed && docker_ready; then
    local rtos="" rdir=""
    rtos="$(docker info --format '{{.OperatingSystem}}' 2>/dev/null || true)"
    case "$rtos" in
      *Docker\ Desktop*|*OrbStack*|*Colima*|*Rancher*) ;;
      *)
        rdir="$(docker info --format '{{.DockerRootDir}}' 2>/dev/null || true)"
        if [ -n "$rdir" ] && [ -e "$rdir" ]; then
          printf '%s' "$rdir"
          return 0
        fi
        ;;
    esac
  fi
  local home_dir="${HOME:-}"
  case "$HOST_OS" in
    macos)
      if [ -n "$home_dir" ]; then
        local p
        for p in \
          "$home_dir/Library/Containers/com.docker.docker/Data" \
          "$home_dir/.orbstack" \
          "$home_dir/.colima" \
          "$home_dir/Library/Application Support/rancher-desktop" \
          "$home_dir"; do
          if [ -e "$p" ]; then
            printf '%s' "$p"
            return 0
          fi
        done
      fi
      ;;
    linux)
      local p
      for p in \
        "${home_dir:+$home_dir/.docker/desktop}" \
        "${home_dir:+$home_dir/.local/share/docker}" \
        "/var/lib/docker" \
        "/var/lib"; do
        if [ -n "$p" ] && [ -e "$p" ]; then
          printf '%s' "$p"
          return 0
        fi
      done
      ;;
    wsl|windows)
      local p
      for p in "/mnt/c" "/c"; do
        if [ -d "$p" ]; then
          printf '%s' "$p"
          return 0
        fi
      done
      ;;
  esac
  printf '%s' "$REPO_ROOT"
}

detect_docker_host_free_mb() {
  _df_free_mb "$(detect_docker_host_path)"
}

# The data folder, or a custom output folder when that disk has less free space.
_data_disk_dir() {
  local dir="$REPO_ROOT/data" mb="" out_mb=""
  _resolve_host_dirs
  if [ -d "$HOST_OUTPUT_DIR" ]; then
    mb="$(_df_free_mb "$dir" || true)"
    out_mb="$(_df_free_mb "$HOST_OUTPUT_DIR" || true)"
    if [ -n "$mb" ] && [ -n "$out_mb" ] && [ "$out_mb" -lt "$mb" ]; then
      dir="$HOST_OUTPUT_DIR"
    fi
  fi
  printf '%s' "$dir"
}

detect_data_free_mb() {
  _df_free_mb "$(_data_disk_dir)"
}

detect_docker_vm_free_mb() {
  docker_ready || return 1
  local rtos="" rdir=""
  rtos="$(docker info --format '{{.OperatingSystem}}' 2>/dev/null || true)"
  case "$rtos" in
    *Docker\ Desktop*|*OrbStack*|*Colima*|*Rancher*) ;;
    *)
      rdir="$(docker info --format '{{.DockerRootDir}}' 2>/dev/null || true)"
      if [ -n "$rdir" ] && [ -d "$rdir" ]; then
        _df_free_mb "$rdir"
        return $?
      fi
      ;;
  esac
  local probe_img=""
  if docker image inspect polymer-gui:local >/dev/null 2>&1; then
    probe_img="polymer-gui:local"
  elif docker image inspect "$BASE_IMAGE" >/dev/null 2>&1; then
    probe_img="$BASE_IMAGE"
  else
    return 1
  fi
  local vm_kb=""
  vm_kb="$(MSYS_NO_PATHCONV=1 docker run --rm --entrypoint df "$probe_img" -Pk / 2>/dev/null | awk 'NR==2 {for (i = 2; i <= NF; i++) if ($i ~ /^[0-9]+%$/) {print $(i - 1); exit}}' || true)"
  case "$vm_kb" in
    ''|*[!0-9]*) return 1 ;;
    *) printf '%s' "$((vm_kb / 1024))" ;;
  esac
}

detect_anticipated_rebuild_before_docker() {
  local force_build="${1:-auto}"
  case "$force_build" in
    missing|full|light|forced|forced_nocache|none)
      printf '%s' "$force_build"
      return 0
      ;;
    nocache|clean)
      printf 'forced_nocache'
      return 0
      ;;
    always)
      compute_build_hashes
      if [ -f "$REPO_ROOT/$BUILD_HASH_CACHE_FILE" ]; then
        local saved_deps=""
        saved_deps="$(awk -F= '/^DEPS_HASH=/{print $2; exit}' "$REPO_ROOT/$BUILD_HASH_CACHE_FILE" 2>/dev/null || true)"
        if [ -n "$saved_deps" ] && [ "$saved_deps" != "unknown" ] && [ "$saved_deps" = "$CURRENT_DEPS_HASH" ]; then
          printf 'forced'
          return 0
        fi
      fi
      printf 'full'
      return 0
      ;;
  esac

  if docker_installed && docker_ready; then
    detect_rebuild_mode "$force_build"
    return 0
  fi

  compute_build_hashes
  if [ -f "$REPO_ROOT/$BUILD_HASH_CACHE_FILE" ]; then
    local saved_deps="" saved_build=""
    saved_deps="$(awk -F= '/^DEPS_HASH=/{print $2; exit}' "$REPO_ROOT/$BUILD_HASH_CACHE_FILE" 2>/dev/null || true)"
    saved_build="$(awk -F= '/^BUILD_HASH=/{print $2; exit}' "$REPO_ROOT/$BUILD_HASH_CACHE_FILE" 2>/dev/null || true)"
    if [ -n "$saved_build" ] && [ "$saved_build" != "unknown" ] && [ "$saved_build" = "$CURRENT_BUILD_HASH" ]; then
      printf 'none'
      return 0
    fi
    if [ -n "$saved_deps" ] && [ "$saved_deps" != "unknown" ] && [ "$saved_deps" = "$CURRENT_DEPS_HASH" ]; then
      printf 'light'
      return 0
    fi
    printf 'full'
    return 0
  fi

  # Fresh installation that has never completed first-run setup
  if [ ! -f "$REPO_ROOT/data/config/.polymer_licence_accepted" ]; then
    printf 'missing'
    return 0
  fi
  printf 'none'
}

detect_rebuild_mode() {
  local force_build="${1:-auto}"
  case "$force_build" in
    missing|full|light|forced|forced_nocache|none)
      printf '%s' "$force_build"
      return 0
      ;;
    nocache|clean)
      printf 'forced_nocache'
      return 0
      ;;
  esac

  if ! docker image inspect polymer-gui:local >/dev/null 2>&1; then
    printf 'missing'
    return 0
  fi

  compute_build_hashes
  local img_deps="" img_build=""
  img_deps="$(docker image inspect -f '{{index .Config.Labels "org.polymer.deps_hash"}}' polymer-gui:local 2>/dev/null | tr -d '[:space:]' || true)"
  img_build="$(docker image inspect -f '{{index .Config.Labels "org.polymer.build_hash"}}' polymer-gui:local 2>/dev/null | tr -d '[:space:]' || true)"
  case "$img_deps" in '<no'*|unknown) img_deps="" ;; esac
  case "$img_build" in '<no'*|unknown) img_build="" ;; esac

  if [ "$force_build" = "always" ]; then
    if [ -n "$img_deps" ] && [ -n "$CURRENT_DEPS_HASH" ] && [ "$CURRENT_DEPS_HASH" != "unknown" ] && [ "$img_deps" = "$CURRENT_DEPS_HASH" ]; then
      printf 'forced'
    else
      local img_created=""
      img_created="$(docker image inspect -f '{{.Created}}' polymer-gui:local 2>/dev/null | tr -d '[:space:]' || true)"
      if [ -z "$img_created" ]; then
        printf 'forced'
      else
        printf 'full'
      fi
    fi
    return 0
  fi

  if [ -n "$img_build" ] && [ -n "$CURRENT_BUILD_HASH" ] && [ "$CURRENT_BUILD_HASH" != "unknown" ]; then
    if [ "$img_build" = "$CURRENT_BUILD_HASH" ]; then
      printf 'none'
    elif [ -n "$img_deps" ] && [ "$img_deps" = "$CURRENT_DEPS_HASH" ]; then
      printf 'light'
    else
      printf 'full'
    fi
    return 0
  fi

  # Legacy image without hash labels (or mocked docker in tests): compare Created timestamp and version
  local img_created=""
  img_created="$(docker image inspect -f '{{.Created}}' polymer-gui:local 2>/dev/null | tr -d '[:space:]' || true)"
  if [ -z "$img_created" ]; then
    printf 'none'
    return 0
  fi

  if _has_python3; then
    local legacy_mode=""
    legacy_mode="$(python3 - "$REPO_ROOT" "$img_created" "$VERSION" \
      "$(docker image inspect -f '{{range .Config.Env}}{{println .}}{{end}}' polymer-gui:local 2>/dev/null || true)" 2>/dev/null <<'PYEOF' || true
import datetime, pathlib, sys
root = pathlib.Path(sys.argv[1])
raw_ts = sys.argv[2].strip()
cur_ver = sys.argv[3].strip()
env_lines = sys.argv[4].splitlines()

img_ver = ""
for ln in env_lines:
    if ln.startswith("POLYMER_GUI_VERSION="):
        img_ver = ln.split("=", 1)[1].strip()
        break

import re
# Date and time, optional fraction, optional zone ("Z" or +02:00 / +0200).
m = re.match(r"^(.*?)(?:\.(\d+))?(Z|[+-]\d\d:?\d\d)?$", raw_ts)
ts, frac, zone = m.group(1), m.group(2), m.group(3) or "Z"
if frac:
    ts += "." + (frac + "000000")[:6]
ts += "+00:00" if zone == "Z" else zone[:3] + ":" + zone[-2:]
try:
    dt = datetime.datetime.fromisoformat(ts)
    img_epoch = dt.timestamp()
except Exception:
    print("none")
    raise SystemExit(0)

def newest_mtime(paths):
    m = 0.0
    for p in paths:
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            if "__pycache__" in rel or rel.endswith((".pyc", ".pyo", ".so", ".pyd", ".o")):
                continue
            try:
                st = p.stat().st_mtime
                if st > m:
                    m = st
            except OSError:
                pass
    return m

deps_candidates = [root / r for r in ("docker/Dockerfile", "docker/environment.amd64.yml", "docker/environment.arm64.yml", "meson.build", "makefile", "pyproject.toml")]
for d in ("polymer", "tools"):
    if (root / d).is_dir():
        deps_candidates.extend((root / d).rglob("*"))
if newest_mtime(deps_candidates) > img_epoch + 2.0:
    print("full")
    raise SystemExit(0)

app_candidates = [root / r for r in ("VERSION", "LICENCE.TXT", "docker/entrypoint.sh")]
if (root / "docker/app").is_dir():
    app_candidates.extend((root / "docker/app").rglob("*"))
if (img_ver and cur_ver and img_ver != cur_ver) or newest_mtime(app_candidates) > img_epoch + 2.0:
    print("light")
    raise SystemExit(0)

print("none")
PYEOF
    )"
    if [ -n "$legacy_mode" ]; then
      printf '%s' "$legacy_mode"
      return 0
    fi
  fi
  printf 'none'
}

_describe_rebuild_reason() {
  local mode="$1"
  case "$mode" in
    missing)        msg "initial Docker image build" "prima costruzione dell'immagine Docker" ;;
    full)           msg "dependency / environment rebuild" "rebuild delle dipendenze / ambiente" ;;
    forced)         msg "requested image rebuild" "ricostruzione immagine richiesta" ;;
    forced_nocache) msg "clean rebuild (--no-cache)" "ricostruzione completa (--no-cache)" ;;
    light)          msg "Polymer-GUI app layer update" "aggiornamento layer applicazione Polymer-GUI" ;;
    *)              msg "startup" "avvio" ;;
  esac
}

_prune_docker_space_for_build() {
  local mode="${1:-full}"
  docker_ready || return 0
  docker image prune -f >/dev/null 2>&1 || true
  if [ "$mode" = "light" ]; then
    docker builder prune -f --filter "until=24h" >/dev/null 2>&1 || true
  else
    # Unused cache only (no -a): "docker builder prune -af" would also wipe the
    # build cache of every other Docker project on this computer.
    docker builder prune -f >/dev/null 2>&1 || true
  fi
}

purge_polymer_docker_builds() {
  docker_ready || return 0
  echo "${C_TEAL}▸ $(msg "Removing existing Polymer Docker builds to free disk space..." "Eliminazione build Docker esistenti di Polymer per liberare spazio...")${C_RESET}"

  local raw_img_ids="" id=""
  raw_img_ids="$(
    {
      docker image ls -a --format '{{.ID}} {{.Repository}}' 2>/dev/null | awk '$2 == "polymer-gui" || $2 ~ /\/polymer-gui$/ {print $1}' || true
      docker image ls -aq --filter "label=org.polymer.build_hash" 2>/dev/null || true
      docker image ls -aq --filter "label=org.polymer.deps_hash" 2>/dev/null || true
    } | awk 'NF && !seen[$0]++'
  )"

  # Tear down the Compose stack without -v so named volumes (polymer_secrets) are preserved.
  docker compose "${COMPOSE_ARGS[@]}" down --remove-orphans >/dev/null 2>&1 || true

  local raw_cont_ids=""
  raw_cont_ids="$(
    {
      docker ps -aq --filter "name=^/?${CONTAINER}$" 2>/dev/null || true
      docker ps -aq --filter "label=com.docker.compose.project=polymer" 2>/dev/null || true
      docker ps -aq --filter "ancestor=polymer-gui:local" 2>/dev/null || true
      if [ -n "$raw_img_ids" ]; then
        while IFS= read -r id; do
          [ -n "$id" ] || continue
          docker ps -aq --filter "ancestor=$id" 2>/dev/null || true
        done <<< "$raw_img_ids"
      fi
    } | awk 'NF && !seen[$0]++'
  )"

  local cont_arr=()
  if [ -n "$raw_cont_ids" ]; then
    while IFS= read -r id; do
      if [ -n "$id" ]; then
        cont_arr+=("$id")
      fi
    done <<< "$raw_cont_ids"
  fi
  if [ "${#cont_arr[@]}" -gt 0 ]; then
    docker rm -f "${cont_arr[@]}" >/dev/null 2>&1 || true
  fi

  if docker image inspect polymer-gui:local >/dev/null 2>&1; then
    docker image rm -f polymer-gui:local >/dev/null 2>&1 || true
  fi
  if [ -n "$raw_img_ids" ]; then
    while IFS= read -r id; do
      [ -n "$id" ] || continue
      if docker image inspect "$id" >/dev/null 2>&1; then
        docker image rm -f "$id" >/dev/null 2>&1 || true
      fi
    done <<< "$raw_img_ids"
  fi
  docker image prune -f >/dev/null 2>&1 || true

  local prune_out="" reclaimed=""
  # -a is needed to get the space back, but Docker cannot limit it to one project:
  # say so (the light/retry prune above never uses -a).
  echo "${C_YELLOW}! $(msg "This also empties Docker's build cache of other projects on this computer (they will just rebuild more slowly)." "Questo svuota anche la cache di compilazione Docker degli altri progetti su questo computer (le loro prossime build saranno solo piu' lente).")${C_RESET}"
  prune_out="$(docker builder prune -af 2>/dev/null || true)"
  reclaimed="$(printf '%s\n' "$prune_out" | awk -F: '/^Total([[:space:]]+reclaimed[[:space:]]+space)?:/{val=$2; gsub(/^[[:space:]]+|[[:space:]]+$/, "", val)} END{print val}' || true)"
  rm -f "$REPO_ROOT/$BUILD_HASH_CACHE_FILE" 2>/dev/null || true

  if [ -n "$reclaimed" ] && ! printf '%s' "$reclaimed" | grep -qiE '^0(\.0+)?[[:space:]]*B$'; then
    echo "${C_GREEN}✓ $(msg "Polymer Docker builds & cache removed (reclaimed ${reclaimed})." "Build e cache Docker di Polymer eliminate (liberati ${reclaimed}).")${C_RESET}"
  else
    echo "${C_GREEN}✓ $(msg "Polymer Docker builds & cache removed." "Build e cache Docker di Polymer eliminate.")${C_RESET}"
  fi
}

detect_host_ram_mb() {
  case "${POLYMER_HOST_RAM_MB:-}" in
    ''|0|*[!0-9]*) ;;
    *) printf '%s' "$POLYMER_HOST_RAM_MB"; return 0 ;;
  esac
  local mb=""
  case "$HOST_OS" in
    macos)
      local bytes=""
      bytes="$(_macos_sysctl -n hw.memsize 2>/dev/null || true)"
      if [ -n "$bytes" ] && [ "$bytes" -gt 0 ] 2>/dev/null; then
        mb=$((bytes / 1048576))
      fi
      ;;
    linux)
      if [ -r /proc/meminfo ]; then
        mb="$(awk '/^MemTotal:/ {print int($2/1024)}' /proc/meminfo 2>/dev/null || true)"
      fi
      ;;
    wsl|windows)
      if command -v powershell.exe >/dev/null 2>&1; then
        mb="$(powershell.exe -NoProfile -Command "[math]::Floor((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1MB)" 2>/dev/null | tr -d '\r[:space:]' || true)"
      fi
      if [ -z "$mb" ] && [ -r /proc/meminfo ]; then
        mb="$(awk '/^MemTotal:/ {print int($2/1024)}' /proc/meminfo 2>/dev/null || true)"
      fi
      ;;
  esac
  case "$mb" in
    ''|*[!0-9]*) return 1 ;;
    *) [ "$mb" -gt 0 ] && printf '%s' "$mb" ;;
  esac
}

detect_docker_ram_mb() {
  local raw_bytes=""
  raw_bytes="$(docker info --format '{{.MemTotal}}' 2>/dev/null | tr -d '[:space:]' || true)"
  case "$raw_bytes" in
    ''|*[!0-9]*) return 1 ;;
    0) return 1 ;;
    *) printf '%s' "$((raw_bytes / 1048576))" ;;
  esac
}

_fmt_gb_from_mb() {
  awk -v m="$1" 'BEGIN { printf "%.1f", m / 1024.0 }'
}

_confirm_low_requirement() {
  local prompt_en="$1" prompt_it="$2"
  if [ "${POLYMER_IGNORE_REQS:-0}" = "1" ]; then
    return 0
  fi
  if [ -t 0 ]; then
    printf "%s" "${C_BOLD}$(msg "$prompt_en [y/N]: " "$prompt_it [s/N]: ")${C_RESET}"
    local ans=""
    IFS= read -r ans || true
    case "$ans" in
      y|Y|yes|YES|s|S|si|SI) return 0 ;;
      *) return 1 ;;
    esac
  fi
  echo "  $(msg "Set POLYMER_IGNORE_REQS=1 to bypass this check in non-interactive mode." "Imposta POLYMER_IGNORE_REQS=1 per ignorare il controllo in modalita' non interattiva.")" >&2
  return 1
}

check_host_disk_space() {
  local mode="${1:-none}"
  local req_mb=""
  req_mb="$(required_build_space_mb "$mode")"

  local data_free_mb=""
  data_free_mb="$(detect_data_free_mb 2>/dev/null || true)"
  case "$data_free_mb" in
    ''|*[!0-9]*) ;;
    *)
      local data_free_gb=""
      data_free_gb="$(_fmt_gb_from_mb "$data_free_mb")"
      if [ "$data_free_mb" -lt "$MIN_RUNTIME_DATA_MB" ]; then
        echo "${C_RED}× $(msg "Critically low disk space in $(_data_disk_dir): only ${data_free_gb} GB free (>= 0.5 GB required)." "Spazio disco critico in $(_data_disk_dir): solo ${data_free_gb} GB liberi (richiesti >= 0.5 GB).")${C_RESET}"
        _confirm_low_requirement "Continue with critically low data disk space?" "Continuare con spazio disco dati insufficiente?" || return 1
      elif [ "$data_free_mb" -lt "$WARN_RUNTIME_DATA_MB" ]; then
        echo "${C_YELLOW}! $(msg "Low free disk space on host (${data_free_gb} GB in $(_data_disk_dir))." "Poco spazio libero su disco host (${data_free_gb} GB in $(_data_disk_dir)).")${C_RESET}"
      fi
      ;;
  esac

  if [ "$req_mb" -gt 0 ] 2>/dev/null; then
    local host_free_mb="" req_gb="" reason=""
    host_free_mb="$(detect_docker_host_free_mb 2>/dev/null || true)"
    case "$host_free_mb" in
      ''|*[!0-9]*) return 0 ;;
    esac
    req_gb="$(_fmt_gb_from_mb "$req_mb")"
    reason="$(_describe_rebuild_reason "$mode")"
    if [ "$host_free_mb" -lt "$req_mb" ]; then
      if docker_installed && docker_ready; then
        echo "${C_YELLOW}! $(msg "Host disk has $(_fmt_gb_from_mb "$host_free_mb") GB free (${req_gb} GB needed for ${reason}); pruning unused Docker cache..." "Il disco host ha $(_fmt_gb_from_mb "$host_free_mb") GB liberi (servono ${req_gb} GB per ${reason}); pulizia cache Docker inutilizzata...")${C_RESET}"
        _prune_docker_space_for_build "$mode"
        host_free_mb="$(detect_docker_host_free_mb 2>/dev/null || printf '%s' "$host_free_mb")"
      fi
    fi
    local host_free_gb=""
    host_free_gb="$(_fmt_gb_from_mb "$host_free_mb")"
    if [ "$host_free_mb" -lt "$req_mb" ]; then
      local host_path=""
      host_path="$(detect_docker_host_path)"
      echo "${C_RED}× $(msg "Insufficient host disk space for ${reason}: ${host_free_gb} GB free on ${host_path}, at least ${req_gb} GB required." "Spazio su disco insufficiente sul computer per ${reason}: ${host_free_gb} GB liberi su ${host_path}, richiesti almeno ${req_gb} GB.")${C_RESET}"
      echo "  $(msg "Free disk space on your computer before starting the build. 'docker system prune' also helps, but it deletes unused data of other Docker projects too." "Libera spazio sul disco del computer prima di avviare la build. Anche 'docker system prune' aiuta, ma cancella pure i dati non usati di altri progetti Docker.")"
      _confirm_low_requirement "Proceed with build anyway despite insufficient host disk space?" "Procedere comunque con la build nonostante lo spazio su disco insufficiente?" || return 1
    else
      echo "${C_GREEN}✓ $(msg "Host disk space for ${reason}: ${host_free_gb} GB free (>= ${req_gb} GB required)" "Spazio disco host per ${reason}: ${host_free_gb} GB liberi (>= ${req_gb} GB richiesti)")${C_RESET}"
    fi
  fi
  return 0
}

check_host_requirements() {
  local build_mode="${1:-none}"
  local host_mb="" host_gb=""
  host_mb="$(detect_host_ram_mb 2>/dev/null || true)"
  if [ -n "$host_mb" ]; then
    export POLYMER_HOST_RAM_MB="$host_mb"
    host_gb="$(_fmt_gb_from_mb "$host_mb")"
    if [ "$host_mb" -lt "$MIN_REQ_RAM_MB" ]; then
      echo "${C_RED}× $(msg "Host RAM is ${host_gb} GB — Polymer requires at least 8 GB of RAM (16+ GB recommended)." "La RAM del computer e' ${host_gb} GB — Polymer richiede almeno 8 GB di RAM (16+ GB consigliati).")${C_RESET}"
      _confirm_low_requirement "Continue anyway (processing will likely fail)?" "Continuare comunque (l'elaborazione potrebbe fallire)?" || return 1
    elif [ "$host_mb" -lt "$REC_REQ_RAM_MB" ]; then
      echo "${C_YELLOW}• $(msg "Host RAM: ${host_gb} GB (8 GB minimum met; 16+ GB recommended for large scenes)." "RAM del computer: ${host_gb} GB (minimo 8 GB soddisfatto; 16+ GB consigliati per scene grandi).")${C_RESET}"
    else
      echo "${C_GREEN}✓ $(msg "Host RAM: ${host_gb} GB" "RAM del computer: ${host_gb} GB")${C_RESET}"
    fi
  fi

  if [ "$build_mode" != "none" ]; then
    check_host_disk_space "$build_mode" || return 1
  fi
  return 0
}

check_docker_build_space() {
  local mode="${1:-none}"
  local skip_host_disk="${2:-0}"
  local req_mb=""
  req_mb="$(required_build_space_mb "$mode")"
  [ "$req_mb" -gt 0 ] 2>/dev/null || return 0

  # Verify host drive unless Phase 1 already checked it at >= this build tier.
  if [ "$skip_host_disk" != "1" ]; then
    check_host_disk_space "$mode" || return 1
  fi

  local vm_free_mb=""
  vm_free_mb="$(detect_docker_vm_free_mb 2>/dev/null || true)"
  case "$vm_free_mb" in
    ''|*[!0-9]*) return 0 ;;
  esac

  local prune_thresh=$(( req_mb + 1024 ))
  local req_gb="" reason=""
  req_gb="$(_fmt_gb_from_mb "$req_mb")"
  reason="$(_describe_rebuild_reason "$mode")"

  if [ "$vm_free_mb" -lt "$prune_thresh" ]; then
    echo "${C_YELLOW}! $(msg "Low free space inside Docker storage ($(_fmt_gb_from_mb "$vm_free_mb") GB); pruning unused build cache before building..." "Poco spazio libero nello storage Docker ($(_fmt_gb_from_mb "$vm_free_mb") GB); pulizia cache di build inutilizzata prima di iniziare...")${C_RESET}"
    _prune_docker_space_for_build "$mode"
    vm_free_mb="$(detect_docker_vm_free_mb 2>/dev/null || printf '%s' "$vm_free_mb")"
  fi

  local vm_free_gb=""
  vm_free_gb="$(_fmt_gb_from_mb "$vm_free_mb")"
  if [ "$vm_free_mb" -lt "$req_mb" ]; then
    echo "${C_RED}× $(msg "Docker storage has only ${vm_free_gb} GB free (${req_gb} GB required for ${reason})." "Lo storage Docker ha solo ${vm_free_gb} GB liberi (servono ${req_gb} GB per ${reason}).")${C_RESET}"
    echo "  $(msg "Increase Virtual disk limit in Docker Desktop -> Settings -> Resources, or free Docker disk space ('docker system prune' also deletes unused data of other projects)." "Aumenta il Virtual disk limit in Docker Desktop -> Settings -> Resources, oppure libera spazio Docker ('docker system prune' cancella anche i dati non usati di altri progetti).")"
    _confirm_low_requirement "Attempt build anyway?" "Provare comunque la build?" || return 1
  else
    echo "${C_GREEN}✓ $(msg "Docker build storage: ${vm_free_gb} GB free (>= ${req_gb} GB required)" "Storage Docker per la build: ${vm_free_gb} GB liberi (>= ${req_gb} GB richiesti)")${C_RESET}"
  fi
  return 0
}

check_docker_requirements() {
  local force_build="${1:-auto}"
  local skip_host_disk="${2:-0}"
  local docker_mb="" docker_gb="" runtime_os=""
  docker_mb="$(detect_docker_ram_mb 2>/dev/null || true)"
  if [ -n "$docker_mb" ]; then
    docker_gb="$(_fmt_gb_from_mb "$docker_mb")"
    runtime_os="$(docker info --format '{{.OperatingSystem}}' 2>/dev/null || true)"
    if [ "$docker_mb" -lt "$MIN_REQ_RAM_MB" ]; then
      echo "${C_RED}× $(msg "Docker can only allocate ${docker_gb} GB of RAM to Polymer (at least 8 GB required, 16+ GB recommended)." "Docker puo' assegnare solo ${docker_gb} GB di RAM a Polymer (servono almeno 8 GB, meglio 16+ GB).")${C_RESET}"
      case "$runtime_os" in
        *Docker\ Desktop*|*OrbStack*|*Colima*|*Rancher*)
          if [ "$HOST_OS" = "windows" ] || [ "$HOST_OS" = "wsl" ]; then
            echo "  $(msg "Increase RAM in Docker Desktop -> Settings -> Resources (or %USERPROFILE%\\.wslconfig) to >= 8 GB." "Aumenta la RAM in Docker Desktop -> Settings -> Resources (o %USERPROFILE%\\.wslconfig) ad almeno 8 GB.")"
          else
            echo "  $(msg "Increase the Memory limit to at least 8 GB in Docker Desktop -> Settings -> Resources." "Aumenta il limite di memoria ad almeno 8 GB in Docker Desktop -> Settings -> Resources.")"
          fi
          ;;
        *)
          echo "  $(msg "Docker Engine reports ${docker_gb} GB available. Ensure >= 8 GB host/cgroup RAM is available to Docker." "Docker Engine segnala ${docker_gb} GB disponibili. Assicurati che Docker abbia almeno 8 GB di RAM (host/cgroup).")"
          ;;
      esac
      _confirm_low_requirement "Start Polymer anyway with < 8 GB Docker RAM?" "Avviare comunque Polymer con meno di 8 GB di RAM in Docker?" || return 1
    elif [ "$docker_mb" -lt "$REC_REQ_RAM_MB" ]; then
      echo "${C_YELLOW}• $(msg "Docker RAM: ${docker_gb} GB (8 GB minimum met; 16+ GB recommended)." "RAM Docker: ${docker_gb} GB (minimo 8 GB soddisfatto; 16+ GB consigliati).")${C_RESET}"
    else
      echo "${C_GREEN}✓ $(msg "Docker RAM: ${docker_gb} GB" "RAM Docker: ${docker_gb} GB")${C_RESET}"
    fi
  fi

  local mode=""
  mode="$(detect_rebuild_mode "$force_build")"
  if [ "$mode" = "none" ]; then
    if [ "$skip_host_disk" != "1" ]; then
      check_host_disk_space "none" || return 1
    fi
  else
    check_docker_build_space "$mode" "$skip_host_disk" || return 1
  fi
  return 0
}

_is_port_bound_on_host() {
  local p="${1:-$PORT}"
  if _has_python3; then
    python3 - "$p" 2>/dev/null <<'PYEOF'
import socket, sys
port = int(sys.argv[1])
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(0.25)
try:
    rc = s.connect_ex(("127.0.0.1", port))
finally:
    s.close()
raise SystemExit(0 if rc == 0 else 1)
PYEOF
    return $?
  fi
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"$p" -sTCP:LISTEN >/dev/null 2>&1
    return $?
  fi
  return 1
}

check_port_and_mounts() {
  if [ -f "$REPO_ROOT/data/config/dirs.env" ]; then
    _resolve_host_dirs
    local role dir_val parent_dir
    for role in input output; do
      [ "$role" = "input" ] && dir_val="$HOST_INPUT_DIR" || dir_val="$HOST_OUTPUT_DIR"
      if [ ! -d "$dir_val" ]; then
        parent_dir="$(dirname "$dir_val")"
        if [ ! -d "$parent_dir" ]; then
          echo "${C_RED}× $(msg "Configured ${role} folder parent does not exist (disconnected drive?): ${dir_val}" "La cartella superiore di ${role} configurata non esiste (disco esterno scollegato?): ${dir_val}")${C_RESET}"
          echo "  $(msg "Reconnect the drive or run './start-polymer-macOS-Linux.command folders' to update/reset folders." "Ricollega il disco oppure esegui './start-polymer-macOS-Linux.command folders' per aggiornare o ripristinare le cartelle.")"
          _confirm_low_requirement "Continue anyway?" "Continuare comunque?" || return 1
        else
          mkdir -p "$dir_val" 2>/dev/null || true
        fi
      fi
    done
  fi

  if ! container_running && _is_port_bound_on_host "$PORT"; then
    echo "${C_RED}× $(msg "Local port 127.0.0.1:${PORT} is already in use by another application." "La porta locale 127.0.0.1:${PORT} e' gia' occupata da un'altra applicazione.")${C_RESET}"
    echo "  $(msg "Close the application using port ${PORT}, or start with POLYMER_PORT=8502 ./start-polymer-macOS-Linux.command start" "Chiudi l'applicazione che usa la porta ${PORT}, oppure avvia con POLYMER_PORT=8502 ./start-polymer-macOS-Linux.command start")"
    _confirm_low_requirement "Try starting container on port ${PORT} anyway?" "Provare comunque ad avviare il container sulla porta ${PORT}?" || return 1
  fi
  return 0
}

_confirm_interrupt_active_jobs() {
  local action_en="$1" action_it="$2"
  if _active_jobs_running; then
    echo "${C_YELLOW}! $(msg "Active or queued Polymer jobs are currently running in the container." "Ci sono elaborazioni Polymer attive o in coda nel container.")${C_RESET}"
    if [ -t 0 ]; then
      printf "%s" "${C_BOLD}$(msg "${action_en} and interrupt running jobs? [y/N]: " "${action_it} interrompendo i job in corso? [s/N]: ")${C_RESET}"
      local ans=""
      IFS= read -r ans || true
      case "$ans" in
        y|Y|yes|YES|s|S|si|SI) return 0 ;;
        *)
          echo "${C_DIM}$(msg "Operation cancelled." "Operazione annullata.")${C_RESET}"
          return 1
          ;;
      esac
    fi
  fi
  return 0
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
      echo "${C_RED}× $(msg "Could not download the base image $BASE_IMAGE (3 attempts)." "Impossibile scaricare l'immagine di base $BASE_IMAGE (3 tentativi).")${C_RESET}"
      echo "  $(msg "What to do: check the internet connection, disconnect any VPN or proxy, restart Docker Desktop, then start again. The lines above give the exact cause." "Cosa fare: controlla la connessione, disattiva eventuali VPN o proxy, riavvia Docker Desktop, poi riprova. Le righe sopra indicano la causa esatta.")"
      return 1
    fi
  fi
  return 0
}

open_browser() {
  # A browser that cannot be opened (SSH, no desktop) is not an error.
  case "$HOST_OS" in
    macos)
      command -v open >/dev/null 2>&1 && { open "$URL" 2>/dev/null || true; }
      ;;
    linux)
      if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v xdg-open >/dev/null 2>&1; then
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
        MSYS_NO_PATHCONV=1 cmd.exe /c start "" "$URL" >/dev/null 2>&1 || true
      fi
      ;;
  esac
  return 0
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
    if command -v curl >/dev/null 2>&1 && curl -sf --noproxy '*' --max-time 2 "$URL/api/health" >/dev/null 2>&1; then
      printf "\r${C_GREEN}✓ %s %s          ${C_RESET}\n" "$(msg "Web interface ready at" "Interfaccia web pronta su")" "$URL"
      return 0
    fi
    running="$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null || echo "")"
    if [ "$running" = "false" ]; then
      echo
      echo "${C_RED}× $(msg "Container exited unexpectedly. Last logs:" "Il container si e' arrestato inaspettatamente. Ultimi log:")${C_RESET}"
      docker logs --tail 25 "$CONTAINER" 2>&1 || true
      echo "  $(msg "What to do: read the ERROR lines above. Then try 'restart'; if it happens again, use 'rebuild' (your data folder is kept)." "Cosa fare: leggi le righe ERROR qui sopra. Poi prova 'restart'; se succede ancora usa 'rebuild' (la cartella data resta intatta).")"
      return 1
    fi
    printf "\r${C_TEAL}%s${C_RESET} %s" "${spin[$((i % 10))]}" "$wait_txt"
    i=$((i + 1))
    sleep 1
  done
  echo
  echo "${C_YELLOW}! $(msg "The web interface has not answered after 90 s; opening $URL anyway." "L'interfaccia web non ha risposto dopo 90 s; apro comunque $URL.")${C_RESET}"
  echo "  $(msg "If the page does not load, wait a minute and reload it; then check 'logs' for errors, or use 'restart'." "Se la pagina non si apre, attendi un minuto e ricaricala; poi guarda 'logs' per gli errori, oppure usa 'restart'.")"
  return 0
}

# What to do when "docker compose up" fails.
_hint_container_start() {
  echo "  $(msg "Read the message above. 'port is already allocated': another program uses port ${PORT}; close it or start with POLYMER_PORT=8502." "Leggi il messaggio qui sopra. 'port is already allocated': un altro programma usa la porta ${PORT}; chiudilo o avvia con POLYMER_PORT=8502.")"
  echo "  $(msg "'mounts denied' or 'file sharing': add your folders in Docker Desktop -> Settings -> Resources -> File sharing." "'mounts denied' o 'file sharing': aggiungi le tue cartelle in Docker Desktop -> Settings -> Resources -> File sharing.")"
  echo "  $(msg "Otherwise restart Docker Desktop and try again." "Altrimenti riavvia Docker Desktop e riprova.")"
}

# ------------------------------------------------------------------ Actions
do_start() {
  local force_build="${1:-auto}"
  rm -f "$SHUTDOWN_REQ_FILE" "$OPEN_FOLDER_REQ_FILE" "$OPEN_FOLDER_ACK_FILE"

  # Phase 1: check host RAM and host disk space BEFORE launching Docker Desktop or downloading anything.
  # For "clean" rebuilds when Docker is installed, postpone the build-disk check until after old
  # Polymer Docker builds are purged so stale images/cache do not trigger false low-space errors.
  local anticipated_mode=""
  if [ "$force_build" = "clean" ]; then
    if docker_installed; then
      check_host_requirements "none" || return 1
    else
      anticipated_mode="forced_nocache"
      check_host_requirements "$anticipated_mode" || return 1
    fi
  else
    anticipated_mode="$(detect_anticipated_rebuild_before_docker "$force_build")"
    check_host_requirements "$anticipated_mode" || return 1
  fi

  ensure_docker || return 1
  setup_compose_env

  # Phase 2: inspect local image state now that Docker is ready.
  local rebuild_mode=""
  if [ "$force_build" = "clean" ]; then
    if container_running; then
      _confirm_interrupt_active_jobs "Rebuild image" "Ricostruire l'immagine" || return 1
    fi
    # Everything that can refuse the rebuild runs before the old image is removed.
    check_port_and_mounts || return 1
    prepull_base || return 1
    purge_polymer_docker_builds
    rebuild_mode="forced_nocache"
  else
    rebuild_mode="$(detect_rebuild_mode "$force_build")"

    if [ "$rebuild_mode" != "none" ] && container_running; then
      if [ "$force_build" = "always" ] || [ "$force_build" = "nocache" ]; then
        _confirm_interrupt_active_jobs "Rebuild image" "Ricostruire l'immagine" || return 1
      elif _active_jobs_running; then
        echo "${C_RED}× $(msg "Active or queued Polymer jobs are running. Wait for completion before rebuilding." "Ci sono job Polymer attivi o in coda. Attendi il completamento prima del rebuild.")${C_RESET}" >&2
        return 1
      fi
    fi
  fi

  local had_probe_before_pull=0
  if docker image inspect polymer-gui:local >/dev/null 2>&1 || docker image inspect "$BASE_IMAGE" >/dev/null 2>&1; then
    had_probe_before_pull=1
  fi

  local skip_host_disk=0
  if [ -n "$anticipated_mode" ] && [ "$anticipated_mode" != "none" ]; then
    local ant_req_mb="" reb_req_mb=""
    ant_req_mb="$(required_build_space_mb "$anticipated_mode")"
    reb_req_mb="$(required_build_space_mb "$rebuild_mode")"
    if [ "$reb_req_mb" -le "$ant_req_mb" ] 2>/dev/null; then
      skip_host_disk=1
    fi
  fi

  check_docker_requirements "$rebuild_mode" "$skip_host_disk" || return 1
  check_port_and_mounts || return 1

  if [ "$rebuild_mode" != "none" ]; then
    prepull_base || return 1
    # If neither polymer-gui:local nor BASE_IMAGE was cached before prepull_base, check Docker VM storage now before building.
    if [ "$had_probe_before_pull" -eq 0 ]; then
      check_docker_build_space "$rebuild_mode" 1 || return 1
    fi

    case "$rebuild_mode" in
      missing)
        echo "${C_TEAL}▸ $(msg "Building Polymer Docker image for the first time (10-20 min)..." "Costruzione iniziale dell'immagine Docker di Polymer (10-20 min)...")${C_RESET}"
        ;;
      light)
        echo "${C_TEAL}▸ $(msg "Updating Polymer web interface layer (conda cache reused, a few seconds)..." "Aggiornamento layer interfaccia web Polymer (cache conda riutilizzata, pochi secondi)...")${C_RESET}"
        ;;
      forced_nocache)
        echo "${C_TEAL}▸ $(msg "Rebuilding Polymer Docker image from scratch (--no-cache, 10-20 min)..." "Ricostruzione completa da zero dell'immagine Docker (--no-cache, 10-20 min)...")${C_RESET}"
        ;;
      *)
        echo "${C_TEAL}▸ $(msg "Rebuilding Polymer Docker image..." "Ricostruzione immagine Docker di Polymer...")${C_RESET}"
        ;;
    esac

    local build_flags=()
    if [ "$rebuild_mode" = "forced_nocache" ]; then
      build_flags+=(--no-cache)
    fi

    local build_ok=0
    for attempt in 1 2; do
      if docker compose "${COMPOSE_ARGS[@]}" build ${build_flags[@]+"${build_flags[@]}"}; then
        build_ok=1
        break
      fi
      if [ "$attempt" -eq 1 ]; then
        echo "${C_YELLOW}! $(msg "Build attempt 1 failed; freeing unused Docker build cache and retrying in 5 s..." "Tentativo di build 1 fallito; pulizia cache di build Docker inutilizzata e nuovo tentativo tra 5 s...")${C_RESET}"
        _prune_docker_space_for_build "$rebuild_mode"
        sleep 5
      fi
    done
    if [ "$build_ok" -ne 1 ]; then
      echo "${C_RED}× $(msg "Docker image build failed (2 attempts). The first line with 'ERROR' above says why." "Build dell'immagine Docker fallita (2 tentativi). La prima riga con 'ERROR' qui sopra dice il motivo.")${C_RESET}"
      echo "  $(msg "'No space left on device': free disk space or raise the Virtual disk limit (Docker Desktop -> Settings -> Resources)." "'No space left on device': libera spazio o aumenta il Virtual disk limit (Docker Desktop -> Settings -> Resources).")"
      echo "  $(msg "'Could not resolve', 'timed out', 'connection': check the internet, disconnect VPN or proxy, restart Docker Desktop." "'Could not resolve', 'timed out', 'connection': controlla internet, disattiva VPN o proxy, riavvia Docker Desktop.")"
      echo "  $(msg "'Killed' or 'exit code: 137': not enough memory, give Docker Desktop at least 8 GB." "'Killed' o 'exit code: 137': memoria insufficiente, assegna a Docker Desktop almeno 8 GB.")"
      return 1
    fi

    save_last_build_hash
    docker image prune -f >/dev/null 2>&1 || true

    echo "${C_TEAL}▸ $(msg "Starting Polymer container..." "Avvio container Polymer...")${C_RESET}"
    if ! docker compose "${COMPOSE_ARGS[@]}" up -d --force-recreate; then
      echo "${C_RED}× $(msg "Failed to start Polymer container." "Impossibile avviare il container Polymer.")${C_RESET}"
      _hint_container_start
      return 1
    fi
  else
    save_last_build_hash
    if container_running; then
      echo "${C_GREEN}✓ $(msg "Polymer container is already running and up to date." "Il container Polymer e' gia' attivo e aggiornato.")${C_RESET}"
    else
      echo "${C_TEAL}▸ $(msg "Starting Polymer container (image up to date)..." "Avvio container Polymer (immagine aggiornata)...")${C_RESET}"
      if ! docker compose "${COMPOSE_ARGS[@]}" up -d; then
        echo "${C_RED}× $(msg "Failed to start Polymer container." "Impossibile avviare il container Polymer.")${C_RESET}"
        _hint_container_start
        return 1
      fi
    fi
  fi

  wait_healthy || return 1
  open_browser
  return 0
}

do_stop() {
  local skip_confirm=0
  [ "${1:-}" = "--force" ] && skip_confirm=1
  if ! docker_installed || ! docker_ready; then
    echo "${C_DIM}○ $(msg "Docker is not running: Polymer is already stopped." "Docker non e' in esecuzione: Polymer e' gia' fermo.")${C_RESET}"
    return 0
  fi
  setup_compose_env
  if [ "$skip_confirm" -eq 0 ]; then
    _confirm_interrupt_active_jobs "Stop container" "Fermare il container" || return 1
  fi
  echo "${C_TEAL}▸ $(msg "Stopping Polymer container..." "Arresto container Polymer...")${C_RESET}"
  docker compose "${COMPOSE_ARGS[@]}" down
  echo "${C_GREEN}✓ $(msg "Polymer stopped." "Polymer fermato.")${C_RESET}"
}

quit_docker_desktop() {
  case "$HOST_OS" in
    macos)
      # Wait briefly for compose teardown before shutting down Docker Desktop / core.
      sleep 1
      if command -v docker >/dev/null 2>&1 && docker desktop status >/dev/null 2>&1; then
        docker desktop stop --timeout 20 >/dev/null 2>&1 || true
      fi
      if command -v osascript >/dev/null 2>&1; then
        if pgrep -f "Docker\.app" >/dev/null 2>&1 || pgrep -x "Docker Desktop" >/dev/null 2>&1 || pgrep -x "Docker" >/dev/null 2>&1; then
          osascript -e 'tell application id "com.docker.docker" to quit' >/dev/null 2>&1 || true
        fi
        if pgrep -x "OrbStack" >/dev/null 2>&1; then
          command -v orb >/dev/null 2>&1 && orb stop >/dev/null 2>&1 || true
          osascript -e 'tell application "OrbStack" to quit' >/dev/null 2>&1 || true
        fi
        if pgrep -f "Rancher Desktop" >/dev/null 2>&1; then
          osascript -e 'tell application "Rancher Desktop" to quit' >/dev/null 2>&1 || true
        fi
      fi
      if command -v colima >/dev/null 2>&1 && colima status >/dev/null 2>&1; then
        colima stop >/dev/null 2>&1 || true
      fi
      # Wait up to 20s for the VM / backend to shut down cleanly.
      local w=0
      while [ "$w" -lt 20 ]; do
        if ! pgrep -x "com.docker.backend" >/dev/null 2>&1 \
           && ! pgrep -x "com.docker.virtualization" >/dev/null 2>&1 \
           && ! pgrep -x "Docker Desktop" >/dev/null 2>&1 \
           && ! pgrep -x "Docker" >/dev/null 2>&1; then
          break
        fi
        sleep 1
        w=$((w + 1))
      done
      if pgrep -x "com.docker.backend" >/dev/null 2>&1; then
        command -v docker >/dev/null 2>&1 && docker desktop stop --force >/dev/null 2>&1 || true
        pkill -TERM -x "com.docker.backend" >/dev/null 2>&1 || true
      fi
      ;;
    linux)
      if command -v docker >/dev/null 2>&1; then
        docker desktop stop --timeout 20 >/dev/null 2>&1 || true
      fi
      if command -v systemctl >/dev/null 2>&1; then
        systemctl --user stop docker-desktop >/dev/null 2>&1 || true
      fi
      pkill -f '^/opt/docker-desktop/' >/dev/null 2>&1 || true
      ;;
    wsl|windows)
      if command -v docker.exe >/dev/null 2>&1; then
        docker.exe desktop stop --timeout 20 >/dev/null 2>&1 || true
      elif command -v docker >/dev/null 2>&1; then
        docker desktop stop --timeout 20 >/dev/null 2>&1 || true
      fi
      if command -v powershell.exe >/dev/null 2>&1; then
        powershell.exe -NoProfile -Command "foreach (\$p in @('Docker Desktop','com.docker.backend','com.docker.build','com.docker.proxy','vpnkit')) { Get-Process -Name \$p -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue }" >/dev/null 2>&1 || true
      fi
      if command -v wsl.exe >/dev/null 2>&1; then
        wsl.exe --terminate docker-desktop >/dev/null 2>&1 || true
      fi
      ;;
  esac
}

_close_browser_tabs() {
  # With the final slash, port 8501 does not also match 85010.
  local tab_url="${URL%/}/"
  local alt_url="${tab_url/localhost/127.0.0.1}"
  case "$HOST_OS" in
    macos)
      command -v osascript >/dev/null 2>&1 || return 0
      if pgrep -x "Safari" >/dev/null 2>&1; then
        osascript - "$tab_url" "$alt_url" >/dev/null 2>&1 <<'EOF' || true
on run argv
  set u1 to item 1 of argv
  set u2 to item 2 of argv
  tell application "Safari"
    repeat with w in windows
      close (every tab of w whose URL starts with u1 or URL starts with u2)
    end repeat
  end tell
end run
EOF
      fi
      local app
      for app in "Google Chrome" "Microsoft Edge" "Brave Browser" "Arc" "Vivaldi" "Chromium" "Opera"; do
        if pgrep -x "$app" >/dev/null 2>&1; then
          osascript - "$tab_url" "$alt_url" >/dev/null 2>&1 <<EOF || true
on run argv
  set u1 to item 1 of argv
  set u2 to item 2 of argv
  tell application "$app"
    repeat with w in windows
      close (every tab of w whose URL starts with u1 or URL starts with u2)
    end repeat
  end tell
end run
EOF
        fi
      done
      ;;
  esac
}

handle_web_shutdown() {
  local raw=""
  local quit_desktop=0
  local close_tab=0
  if [ -f "$SHUTDOWN_REQ_FILE" ]; then
    raw="$(cat "$SHUTDOWN_REQ_FILE" 2>/dev/null || true)"
    rm -f "$SHUTDOWN_REQ_FILE"
    case "$raw" in
      *'"quit_docker_desktop": true'*|*'"quit_docker_desktop":true'*) quit_desktop=1 ;;
    esac
    case "$raw" in
      *'"close_browser_tab": true'*|*'"close_browser_tab":true'*) close_tab=1 ;;
    esac
  fi

  tput cnorm 2>/dev/null || printf '\033[?25h'
  printf '\033[2J\033[H'
  if [ "$close_tab" -eq 1 ]; then
    _close_browser_tabs
  fi
  do_stop --force || true
  if [ "$quit_desktop" -eq 1 ]; then
    echo "${C_TEAL}▸ $(msg "Quitting Docker Desktop..." "Chiusura di Docker Desktop...")${C_RESET}"
    quit_docker_desktop
    echo "${C_GREEN}✓ $(msg "Docker Desktop closed." "Docker Desktop chiuso.")${C_RESET}"
  fi
  exit 0
}

_is_macos_bundle() {
  local low
  low="$(printf '%s' "${1%/}" | tr '[:upper:]' '[:lower:]')"
  case "$low" in
    *.app|*.pkg|*.mpkg|*.workflow|*.action|*.prefpane|*.saver|*.bundle|*.plugin) return 0 ;;
  esac
  [ -e "$1/Contents/Info.plist" ]
}

# True when $1, with symlinks resolved, is $2 or a folder below it.
_is_within_dir() {
  local real root
  real="$(cd -P "$1" 2>/dev/null && pwd -P)" || return 1
  root="$(cd -P "$2" 2>/dev/null && pwd -P)" || return 1
  [ "$real" = "$root" ] && return 0
  case "$real" in "${root%/}"/*) return 0 ;; esac
  return 1
}

_write_open_folder_ack() {
  printf '%s\n' "$1" > "${OPEN_FOLDER_ACK_FILE}.tmp"
  mv -f "${OPEN_FOLDER_ACK_FILE}.tmp" "$OPEN_FOLDER_ACK_FILE" 2>/dev/null || true
}

_open_host_folder() {
  local target="$1"
  case "$HOST_OS" in
    macos)
      command -v open >/dev/null 2>&1 || return 1
      # "open" would start a folder that is an application: only reveal those.
      if _is_macos_bundle "$target"; then
        open -R "$target" >/dev/null 2>&1 || return 1
      else
        open -a Finder "$target" >/dev/null 2>&1 || return 1
      fi
      ;;
    linux)
      command -v xdg-open >/dev/null 2>&1 || return 1
      xdg-open "$target" >/dev/null 2>&1 &
      ;;
    wsl)
      if command -v wslview >/dev/null 2>&1; then
        wslview "$target" >/dev/null 2>&1 &
      elif command -v explorer.exe >/dev/null 2>&1 && command -v wslpath >/dev/null 2>&1; then
        explorer.exe "$(wslpath -w "$target")" >/dev/null 2>&1 || true
      else
        return 1
      fi
      ;;
    windows)
      if command -v explorer.exe >/dev/null 2>&1; then
        local win_target="$target"
        if command -v cygpath >/dev/null 2>&1; then
          win_target="$(cygpath -w "$target" 2>/dev/null || printf '%s' "$target")"
        fi
        explorer.exe "$win_target" >/dev/null 2>&1 || true
      else
        return 1
      fi
      ;;
    *)
      return 1
      ;;
  esac
  return 0
}

_json_field() {
  local raw="$1" key="$2"
  if _has_python3; then
    python3 -c 'import json,sys; d=json.loads(sys.argv[1]); v=d.get(sys.argv[2],""); print("" if v is None else v)' "$raw" "$key" 2>/dev/null || true
    return
  fi
  printf '%s' "$raw" | sed -n "s/.*\"${key}\"[[:space:]]*:[[:space:]]*\"\([^\"]*\)\".*/\1/p" | head -n 1
}

handle_web_open_folder() {
  [ -f "$OPEN_FOLDER_REQ_FILE" ] || return 0
  local raw="" req_id="" kind="" sub=""
  raw="$(cat "$OPEN_FOLDER_REQ_FILE" 2>/dev/null || true)"
  rm -f "$OPEN_FOLDER_REQ_FILE"

  req_id="$(_json_field "$raw" "id")"
  kind="$(_json_field "$raw" "kind")"
  sub="$(_json_field "$raw" "sub")"
  [ -n "$req_id" ] || return 0

  case "$req_id" in
    *[!A-Za-z0-9_-]*) return 0 ;;
  esac

  _resolve_host_dirs
  local base=""
  case "$kind" in
    input)  base="$HOST_INPUT_DIR" ;;
    output) base="$HOST_OUTPUT_DIR" ;;
    config) base="$REPO_ROOT/data/config"; sub="" ;;
    *)
      _write_open_folder_ack "{\"id\":\"$req_id\",\"ok\":false,\"error\":\"invalid_kind\"}"
      return 0
      ;;
  esac

  if [ -n "$sub" ]; then
    case "$sub" in
      /*|*/..|../*|..|*/../*|*\\*|*\$*|*\`*|*\"*|*\'*)
        _write_open_folder_ack "{\"id\":\"$req_id\",\"ok\":false,\"error\":\"invalid_sub\"}"
        return 0
        ;;
    esac
    local root_dir="$base"
    base="${base%/}/${sub#/}"
    # A link inside the folder must not lead outside it.
    if [ -d "$base" ] && ! _is_within_dir "$base" "$root_dir"; then
      _write_open_folder_ack "{\"id\":\"$req_id\",\"ok\":false,\"error\":\"invalid_sub\"}"
      return 0
    fi
  fi

  if [ ! -d "$base" ]; then
    case "$base" in
      "$REPO_ROOT/data/input"|"$REPO_ROOT/data/output"|"$REPO_ROOT/data/config")
        mkdir -p "$base" 2>/dev/null || true
        ;;
    esac
  fi

  local tmp_ack="${OPEN_FOLDER_ACK_FILE}.tmp"
  if [ -d "$base" ] && _open_host_folder "$base"; then
    printf '{"id":"%s","ok":true}\n' "$req_id" > "$tmp_ack"
  elif [ ! -d "$base" ]; then
    printf '{"id":"%s","ok":false,"error":"not_found"}\n' "$req_id" > "$tmp_ack"
  else
    printf '{"id":"%s","ok":false,"error":"open_failed"}\n' "$req_id" > "$tmp_ack"
  fi
  mv -f "$tmp_ack" "$OPEN_FOLDER_ACK_FILE" 2>/dev/null || true
}

_poll_web_requests() {
  if [ -f "$SHUTDOWN_REQ_FILE" ]; then
    handle_web_shutdown
  fi
  if [ -f "$OPEN_FOLDER_REQ_FILE" ]; then
    handle_web_open_folder
  fi
}

do_restart() {
  ensure_docker || return 1
  setup_compose_env
  _confirm_interrupt_active_jobs "Restart container" "Riavviare il container" || return 1
  check_port_and_mounts || return 1
  echo "${C_TEAL}▸ $(msg "Restarting Polymer container..." "Riavvio container Polymer...")${C_RESET}"
  if container_running; then
    docker compose "${COMPOSE_ARGS[@]}" restart
  else
    if ! docker image inspect polymer-gui:local >/dev/null 2>&1; then
      do_start auto
      return $?
    fi
    docker compose "${COMPOSE_ARGS[@]}" up -d
  fi
  wait_healthy || return 1
  open_browser
}

_normalize_semver() {
  local v="${1:-}"
  v="${v#v}"; v="${v#V}"
  # Only the leading numbers count: "1.2.3rc1" and "1.2.3.4" compare as 1.2.3.
  [[ "$v" =~ ^([0-9]+)\.([0-9]+)(\.([0-9]+))? ]] || return 1
  printf '%s.%s.%s' "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}" "${BASH_REMATCH[4]:-0}"
}

_semver_gt() {
  local lat cur
  lat="$(_normalize_semver "$1" 2>/dev/null)" || return 1
  cur="$(_normalize_semver "$2" 2>/dev/null)" || return 1
  local l1 l2 l3 c1 c2 c3
  IFS='.' read -r l1 l2 l3 <<< "$lat"
  IFS='.' read -r c1 c2 c3 <<< "$cur"
  if [ "$l1" -ne "$c1" ]; then [ "$l1" -gt "$c1" ]; return $?; fi
  if [ "$l2" -ne "$c2" ]; then [ "$l2" -gt "$c2" ]; return $?; fi
  [ "$l3" -gt "$c3" ]
}

_refresh_cached_update() {
  TUI_UPDATE_AVAIL=""
  [ -f "$UPDATE_CACHE_FILE" ] || return 0
  local raw="" latest=""
  raw="$(cat "$UPDATE_CACHE_FILE" 2>/dev/null || true)"
  latest="$(_json_field "$raw" "latest_version")"
  if [ -n "$latest" ] && _semver_gt "$latest" "$VERSION"; then
    TUI_UPDATE_AVAIL="$latest"
  fi
}

_fetch_latest_release_tag() {
  local json=""
  if command -v curl >/dev/null 2>&1; then
    json="$(curl -fsSL --max-time 8 -H "Accept: application/vnd.github+json" -H "User-Agent: polymer-launcher/${VERSION:-dev}" "$RELEASES_API_URL" 2>/dev/null || true)"
  elif command -v wget >/dev/null 2>&1; then
    json="$(wget -qO- --timeout=8 --header="Accept: application/vnd.github+json" "$RELEASES_API_URL" 2>/dev/null || true)"
  fi
  [ -n "$json" ] || return 1
  local tag=""
  tag="$(_json_field "$json" "tag_name")"
  [ -n "$tag" ] || return 1
  printf '%s' "$tag"
}

_active_jobs_running() {
  container_running || return 1
  local state_json="" status_json=""
  if command -v curl >/dev/null 2>&1; then
    state_json="$(curl -sf --noproxy '*' --max-time 2 "$URL/api/jobs/state" 2>/dev/null || true)"
    status_json="$(curl -sf --noproxy '*' --max-time 2 "$URL/api/status" 2>/dev/null || true)"
  fi
  if _has_python3 && [ -n "$state_json" ]; then
    if python3 -c 'import json,sys; d=json.loads(sys.argv[1]); s=json.loads(sys.argv[2]) if sys.argv[2] else {}; busy=bool(d.get("active") or d.get("queue") or (s.get("aux_job") or {}).get("running")); sys.exit(0 if busy else 1)' "$state_json" "$status_json" 2>/dev/null; then
      return 0
    fi
    return 1
  fi
  case "$state_json" in
    *'"active":['*'{'*|*'"queue":['*'{'*) return 0 ;;
  esac
  case "$status_json" in
    *'"aux_job":{'*'"running":true'*) return 0 ;;
  esac
  return 1
}

_apply_git_update() {
  local tag="$1"
  if [ -n "$(git -C "$REPO_ROOT" status --porcelain --untracked-files=no 2>/dev/null || true)" ]; then
    echo "${C_RED}× $(msg "Local tracked changes found in $REPO_ROOT. Commit or stash them before updating." "Trovate modifiche locali ai file tracciati in $REPO_ROOT. Esegui commit o stash prima di aggiornare.")${C_RESET}" >&2
    return 1
  fi

  local prev_head prev_branch
  prev_head="$(git -C "$REPO_ROOT" rev-parse HEAD)"
  prev_branch="$(git -C "$REPO_ROOT" symbolic-ref --short -q HEAD 2>/dev/null || true)"

  echo "${C_TEAL}▸ $(msg "Fetching release $tag from GitHub..." "Download release $tag da GitHub...")${C_RESET}"
  if ! git -C "$REPO_ROOT" fetch origin --tags; then
    echo "${C_RED}× $(msg "git fetch failed." "git fetch fallito.")${C_RESET}" >&2
    echo "  $(msg "Polymer is unchanged. Check the internet connection (or VPN) and run the update again; the git lines above give the cause." "Polymer e' rimasto com'era. Controlla la connessione (o la VPN) e rilancia l'aggiornamento; le righe di git qui sopra indicano la causa.")" >&2
    return 1
  fi
  if ! git -C "$REPO_ROOT" rev-parse -q --verify "refs/tags/$tag" >/dev/null 2>&1; then
    echo "${C_RED}× $(msg "Tag $tag not found after fetch." "Tag $tag non trovato dopo fetch.")${C_RESET}" >&2
    echo "  $(msg "Polymer is unchanged. Check that 'origin' is the Polymer-GUI repository (git remote -v), or download the release from GitHub." "Polymer e' rimasto com'era. Controlla che 'origin' sia la repository di Polymer-GUI (git remote -v), oppure scarica la versione da GitHub.")" >&2
    return 1
  fi

  if container_running; then
    do_stop --force || true
  fi

  local updated_ok=0
  if [ -n "$prev_branch" ]; then
    if git -C "$REPO_ROOT" merge --ff-only "refs/tags/$tag" >/dev/null 2>&1; then
      updated_ok=1
    elif git -C "$REPO_ROOT" checkout -q "refs/tags/$tag"; then
      updated_ok=1
    fi
  else
    if git -C "$REPO_ROOT" checkout -q "refs/tags/$tag"; then
      updated_ok=1
    fi
  fi

  if [ "$updated_ok" -ne 1 ]; then
    echo "${C_RED}× $(msg "Could not switch repository to $tag. Restoring previous revision..." "Impossibile portare il repository a $tag. Ripristino revisione precedente...")${C_RESET}" >&2
    _git_restore "$prev_branch" "$prev_head"
    return 1
  fi

  VERSION="$(cat "$REPO_ROOT/VERSION" 2>/dev/null | tr -d '[:space:]' || echo "dev")"
  export POLYMER_GUI_VERSION="$VERSION"

  echo "${C_TEAL}▸ $(msg "Rebuilding and starting Polymer v$VERSION (data/ is preserved)..." "Ricostruzione e avvio di Polymer v$VERSION (data/ rimane intatta)...")${C_RESET}"
  # Start with the launcher just downloaded, not with the old one still in memory.
  if POLYMER_TUI_LANG="$UI_LANG" bash "$REPO_ROOT/start-polymer-macOS-Linux.command" start; then
    docker image prune -f >/dev/null 2>&1 || true
    echo "${C_GREEN}✓ $(msg "Updated to Polymer-GUI v$VERSION." "Aggiornato a Polymer-GUI v$VERSION.")${C_RESET}"
    return 0
  fi

  echo "${C_YELLOW}! $(msg "Rebuild failed, rolling back to previous revision..." "Rebuild fallito, ripristino della versione precedente...")${C_RESET}" >&2
  _git_restore "$prev_branch" "$prev_head"
  VERSION="$(cat "$REPO_ROOT/VERSION" 2>/dev/null | tr -d '[:space:]' || echo "dev")"
  export POLYMER_GUI_VERSION="$VERSION"
  return 1
}

# Back to the revision in use before an update. "reset --hard" runs only when the
# checkout worked, so it can never rewrite another branch.
_git_restore() {
  local branch="$1" head="$2"
  if [ -n "$branch" ]; then
    if git -C "$REPO_ROOT" checkout -q "$branch" 2>/dev/null; then
      git -C "$REPO_ROOT" reset --hard "$head" >/dev/null 2>&1 || true
      return 0
    fi
  elif git -C "$REPO_ROOT" checkout -q "$head" 2>/dev/null; then
    return 0
  fi
  echo "${C_RED}× $(msg "Could not restore the previous revision ($head)." "Impossibile ripristinare la revisione precedente ($head).")${C_RESET}" >&2
  echo "  $(msg "Your data folder is safe. Run 'git checkout $head' in $REPO_ROOT, or download Polymer-GUI again and copy the data folder into it." "La cartella data e' al sicuro. Esegui 'git checkout $head' in $REPO_ROOT, oppure riscarica Polymer-GUI e copiaci la cartella data.")" >&2
  return 1
}

_apply_zip_update() {
  local tag="$1" from_tui="${2:-0}"
  local zip_url="https://github.com/frabolla/polymer-docker/archive/refs/tags/${tag}.zip"
  local tmp_work tmp_zip tmp_extract src_dir helper
  tmp_work="$(mktemp -d "${TMPDIR:-/tmp}/polymer-update.XXXXXX")"
  tmp_zip="$tmp_work/release.zip"
  tmp_extract="$tmp_work/extract"
  mkdir -p "$tmp_extract"

  echo "${C_TEAL}▸ $(msg "Downloading $tag archive..." "Download archivio $tag...")${C_RESET}"
  if command -v curl >/dev/null 2>&1; then
    if ! curl -fL --progress-bar "$zip_url" -o "$tmp_zip"; then
      rm -rf "$tmp_work"
      return 1
    fi
  elif command -v wget >/dev/null 2>&1; then
    if ! wget -O "$tmp_zip" "$zip_url"; then
      rm -rf "$tmp_work"
      return 1
    fi
  else
    echo "${C_RED}× $(msg "curl or wget is required." "Sono richiesti curl o wget.")${C_RESET}" >&2
    rm -rf "$tmp_work"
    return 1
  fi

  if command -v unzip >/dev/null 2>&1; then
    unzip -q "$tmp_zip" -d "$tmp_extract"
  elif command -v ditto >/dev/null 2>&1; then
    ditto -xk "$tmp_zip" "$tmp_extract"
  elif _has_python3; then
    python3 -m zipfile -e "$tmp_zip" "$tmp_extract"
  else
    echo "${C_RED}× $(msg "unzip, ditto, or python3 is required." "Sono richiesti unzip, ditto o python3.")${C_RESET}" >&2
    rm -rf "$tmp_work"
    return 1
  fi

  # The archive may hold other top-level folders (__MACOSX): take the right one.
  src_dir=""
  local candidate=""
  for candidate in "$tmp_extract"/*; do
    if [ -f "$candidate/docker/docker-compose.yml" ] && [ -f "$candidate/VERSION" ]; then
      src_dir="$candidate"
      break
    fi
  done
  if [ -z "$src_dir" ]; then
    echo "${C_RED}× $(msg "Downloaded archive is incomplete or invalid." "Archivio scaricato incompleto o non valido.")${C_RESET}" >&2
    echo "  $(msg "Polymer is unchanged. Run the update again; if it repeats, check the free disk space or download the release from GitHub." "Polymer e' rimasto com'era. Rilancia l'aggiornamento; se si ripete controlla lo spazio libero o scarica la versione da GitHub.")" >&2
    rm -rf "$tmp_work"
    return 1
  fi
  rm -rf "$src_dir/data"

  if container_running; then
    do_stop --force || true
  fi

  helper="$tmp_work/apply-update.sh"
  cat > "$helper" <<'APPLY_EOF'
#!/usr/bin/env bash
set -euo pipefail
REPO_ROOT="$1"
SRC_DIR="$2"
TMP_WORK="$3"
HOST_OS="$4"
FROM_TUI="$5"
UI_LANG="$6"

BACKUP="$TMP_WORK/backup"
mkdir -p "$BACKUP"
for entry in "$REPO_ROOT"/* "$REPO_ROOT"/.[!.]* "$REPO_ROOT"/..?*; do
  [ -e "$entry" ] || continue
  base="$(basename "$entry")"
  case "$base" in
    .|..|data|.git|.DS_Store) continue ;;
  esac
  if ! cp -R "$entry" "$BACKUP/"; then
    echo "Could not back up $entry: nothing was changed." >&2
    rm -rf "$TMP_WORK"
    exit 1
  fi
done
trap 'echo "Update interrupted. A copy of the previous files is in: $BACKUP" >&2; exit 130' INT TERM

for dir_name in docker Install polymer tools tests .github .claude; do
  rm -rf "$REPO_ROOT/$dir_name"
done
cp -R "$SRC_DIR"/. "$REPO_ROOT"/

if [ "$HOST_OS" = "macos" ] && command -v xattr >/dev/null 2>&1; then
  xattr -dr com.apple.quarantine "$REPO_ROOT" 2>/dev/null || true
fi
chmod +x "$REPO_ROOT/start-polymer-macOS-Linux.command" "$REPO_ROOT/docker/launchers/Start-Polymer-macOS-Linux.command" "$REPO_ROOT/docker/entrypoint.sh" 2>/dev/null || true

set +e
POLYMER_TUI_LANG="$UI_LANG" "$REPO_ROOT/start-polymer-macOS-Linux.command" start
rc=$?
set -e

if [ "$rc" -ne 0 ]; then
  echo "Rebuild failed (exit $rc). Restoring previous files..." >&2
  for dir_name in docker Install polymer tools tests .github .claude; do
    rm -rf "$REPO_ROOT/$dir_name"
  done
  cp -R "$BACKUP"/. "$REPO_ROOT"/
  rm -rf "$TMP_WORK"
  if [ "$FROM_TUI" = "1" ] && [ -t 0 ]; then
    read -r -n 1 -s -p "Press any key to continue..." || true
    echo
    exec "$REPO_ROOT/start-polymer-macOS-Linux.command" tui
  fi
  exit "$rc"
fi

docker image prune -f >/dev/null 2>&1 || true
rm -rf "$TMP_WORK"
if [ "$FROM_TUI" = "1" ]; then
  exec "$REPO_ROOT/start-polymer-macOS-Linux.command" tui
fi
exit 0
APPLY_EOF
  chmod +x "$helper"
  cleanup_terminal  # "exec" skips the exit trap: leave the full-screen menu first
  exec bash "$helper" "$REPO_ROOT" "$src_dir" "$tmp_work" "$HOST_OS" "$from_tui" "$UI_LANG"
}

do_update() {
  local check_only=0 auto_yes=0 force_update=0 from_tui=0
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --check) check_only=1 ;;
      --yes|-y) auto_yes=1 ;;
      --force) force_update=1 ;;
      --from-tui) from_tui=1 ;;
    esac
    shift
  done

  if [ "$check_only" -eq 0 ] && _active_jobs_running; then
    echo "${C_RED}× $(msg "Active or queued Polymer jobs are running. Wait for them to finish or cancel them in Activity before updating." "Ci sono job Polymer attivi o in coda. Attendi il completamento o annullali in Attivita prima di aggiornare.")${C_RESET}" >&2
    return 1
  fi

  echo "${C_TEAL}▸ $(msg "Checking GitHub Releases for updates..." "Controllo aggiornamenti su GitHub Releases...")${C_RESET}"
  local tag latest
  if ! tag="$(_fetch_latest_release_tag)"; then
    echo "${C_RED}× $(msg "Could not check GitHub Releases (check internet connection)." "Impossibile contattare GitHub Releases (controlla la connessione).")${C_RESET}" >&2
    return 1
  fi
  # The tag ends up in a download address and in git commands.
  if ! [[ "$tag" =~ ^[vV]?[0-9]+(\.[0-9]+)*([-+][0-9A-Za-z.-]+)?$ ]]; then
    echo "${C_RED}× $(msg "Unexpected release tag from GitHub: $tag" "Nome di release inatteso da GitHub: $tag")${C_RESET}" >&2
    return 1
  fi
  latest="${tag#v}"; latest="${latest#V}"

  if [ "$force_update" -eq 0 ] && ! _semver_gt "$latest" "$VERSION"; then
    if [ "$(_normalize_semver "$VERSION" 2>/dev/null || echo "")" = "" ]; then
      echo "${C_YELLOW}! $(msg "Running development version ($VERSION); latest release is $tag." "Versione di sviluppo in uso ($VERSION); ultima release $tag.")${C_RESET}"
      return 0
    fi
    echo "${C_GREEN}✓ $(msg "Polymer-GUI is already up to date (v$VERSION)." "Polymer-GUI e' gia' aggiornato (v$VERSION).")${C_RESET}"
    return 0
  fi

  echo "${C_BTEAL}• $(msg "Update available:" "Aggiornamento disponibile:") v${VERSION} -> ${tag}${C_RESET}"
  if [ "$check_only" -eq 1 ]; then
    return 0
  fi

  if [ "$auto_yes" -eq 0 ]; then
    if [ ! -t 0 ]; then
      echo "$(msg "Not an interactive terminal: run 'update --yes' to install it." "Terminale non interattivo: esegui 'update --yes' per installarlo.")"
      return 0
    fi
    local ans=""
    printf "%s" "$(msg "Proceed with update? Your data/ folder will be preserved [Y/n]: " "Procedere con l'aggiornamento? La cartella data/ restera' intatta [S/n]: ")"
    IFS= read -r ans || ans=n
    case "$ans" in
      ""|y|Y|yes|YES|s|S|si|SI) ;;
      *)
        echo "$(msg "Update cancelled." "Aggiornamento annullato.")"
        return 0
        ;;
    esac
  fi

  # Verify host RAM & disk space BEFORE starting Docker, downloading files, or stopping the running container.
  check_host_requirements "forced" || return 1
  ensure_docker || return 1
  check_docker_build_space "forced" 1 || return 1

  if [ -d "$REPO_ROOT/.git" ] && _has_git; then
    _apply_git_update "$tag"
  else
    _apply_zip_update "$tag" "$from_tui"
  fi
}

do_status() {
  if ! docker_installed || ! docker_ready; then
    echo "${C_DIM}○ $(msg "Polymer STOPPED (Docker is not running)" "Polymer FERMO (Docker non e' in esecuzione)")${C_RESET}"
    return 0
  fi
  if container_running; then
    echo "${C_GREEN}● $(msg "Polymer RUNNING" "Polymer ATTIVO")${C_RESET} — $URL"
    docker stats --no-stream --format "  RAM: {{.MemUsage}} ({{.MemPerc}})  |  CPU: {{.CPUPerc}}" "$CONTAINER" 2>/dev/null || true
  else
    echo "${C_DIM}○ $(msg "Polymer STOPPED" "Polymer FERMO")${C_RESET}"
  fi
  local mode="" req_mb="" free_mb=""
  mode="$(detect_rebuild_mode "auto")"
  free_mb="$(detect_docker_vm_free_mb 2>/dev/null || detect_docker_host_free_mb 2>/dev/null || true)"
  case "$mode" in
    none)
      echo "  $(msg "Image :" "Immagine :") ${C_GREEN}✓ $(msg "up to date (v$VERSION)" "aggiornata (v$VERSION)")${C_RESET}"
      ;;
    light)
      req_mb="$(required_build_space_mb "light")"
      echo "  $(msg "Image :" "Immagine :") ${C_YELLOW}• $(msg "app layer rebuild pending (~$(_fmt_gb_from_mb "$req_mb") GB required)" "aggiornamento layer app in attesa (~$(_fmt_gb_from_mb "$req_mb") GB richiesti)")${C_RESET}"
      ;;
    *)
      req_mb="$(required_build_space_mb "full")"
      echo "  $(msg "Image :" "Immagine :") ${C_YELLOW}○ $(msg "build/rebuild pending (~$(_fmt_gb_from_mb "$req_mb") GB required)" "build/rebuild necessaria (~$(_fmt_gb_from_mb "$req_mb") GB richiesti)")${C_RESET}"
      ;;
  esac
  if [ -n "$free_mb" ]; then
    echo "  $(msg "Disk  :" "Disco    :") $(_fmt_gb_from_mb "$free_mb") GB $(msg "free for Docker builds" "liberi per build Docker")"
  fi
}

do_check() {
  echo "${C_BTEAL}Polymer Docker — $(msg "Pre-flight System & Disk Space Check" "Verifica preventiva Sistema e Spazio Disco")${C_RESET} ${C_DIM}(v${VERSION})${C_RESET}"
  echo "${C_DIM}$(printf '─%.0s' $(seq 1 64))${C_RESET}"
  echo "  $(msg "Platform     " "Piattaforma  ") : ${HOST_OS} / ${HOST_ARCH}"

  local ok_all=1
  local host_mb=""
  host_mb="$(detect_host_ram_mb 2>/dev/null || true)"
  if [ -n "$host_mb" ]; then
    local host_gb=""
    host_gb="$(_fmt_gb_from_mb "$host_mb")"
    if [ "$host_mb" -lt "$MIN_REQ_RAM_MB" ]; then
      echo "  $(msg "Host RAM     " "RAM computer ") : ${C_RED}× ${host_gb} GB (< 8.0 GB $(msg "minimum" "minimi"))${C_RESET}"
      ok_all=0
    elif [ "$host_mb" -lt "$REC_REQ_RAM_MB" ]; then
      echo "  $(msg "Host RAM     " "RAM computer ") : ${C_YELLOW}• ${host_gb} GB (8 GB OK; 16+ GB $(msg "recommended" "consigliati"))${C_RESET}"
    else
      echo "  $(msg "Host RAM     " "RAM computer ") : ${C_GREEN}✓ ${host_gb} GB${C_RESET}"
    fi
  fi

  local host_disk_mb="" data_disk_mb=""
  host_disk_mb="$(detect_docker_host_free_mb 2>/dev/null || true)"
  data_disk_mb="$(detect_data_free_mb 2>/dev/null || true)"
  if [ -n "$host_disk_mb" ]; then
    local hd_gb=""
    hd_gb="$(_fmt_gb_from_mb "$host_disk_mb")"
    if [ "$host_disk_mb" -lt "$MIN_BUILD_FULL_MB" ]; then
      echo "  $(msg "Host Disk    " "Disco host   ") : ${C_YELLOW}! ${hd_gb} GB $(msg "free on" "liberi su") $(detect_docker_host_path) (< 8.0 GB $(msg "for full rebuild" "per rebuild completo"))${C_RESET}"
    else
      echo "  $(msg "Host Disk    " "Disco host   ") : ${C_GREEN}✓ ${hd_gb} GB $(msg "free on" "liberi su") $(detect_docker_host_path)${C_RESET}"
    fi
  fi
  if [ -n "$data_disk_mb" ]; then
    local dd_gb=""
    dd_gb="$(_fmt_gb_from_mb "$data_disk_mb")"
    if [ "$data_disk_mb" -lt "$MIN_RUNTIME_DATA_MB" ]; then
      echo "  $(msg "Data Folder  " "Disco dati   ") : ${C_RED}× ${dd_gb} GB $(msg "free in" "liberi in") $(_data_disk_dir)${C_RESET}"
      ok_all=0
    else
      echo "  $(msg "Data Folder  " "Disco dati   ") : ${C_GREEN}✓ ${dd_gb} GB $(msg "free in" "liberi in") $(_data_disk_dir)${C_RESET}"
    fi
  fi

  local mode="" vm_mb=""
  if ! docker_installed || ! docker_compose_ok; then
    echo "  Docker        : ${C_RED}× $(msg "Docker / Compose not installed" "Docker / Compose non installato")${C_RESET}"
    mode="$(detect_anticipated_rebuild_before_docker "auto")"
    ok_all=0
  elif ! docker_ready; then
    echo "  Docker        : ${C_YELLOW}○ $(msg "Daemon stopped (start Polymer to launch Docker)" "Demone fermo (avvia Polymer per lanciare Docker)")${C_RESET}"
    mode="$(detect_anticipated_rebuild_before_docker "auto")"
  else
    echo "  Docker        : ${C_GREEN}✓ $(msg "Running" "Attivo")${C_RESET}"
    local d_mb=""
    d_mb="$(detect_docker_ram_mb 2>/dev/null || true)"
    if [ -n "$d_mb" ]; then
      local d_gb=""
      d_gb="$(_fmt_gb_from_mb "$d_mb")"
      if [ "$d_mb" -lt "$MIN_REQ_RAM_MB" ]; then
        echo "  Docker RAM    : ${C_RED}× ${d_gb} GB (< 8.0 GB $(msg "minimum" "minimi"))${C_RESET}"
        ok_all=0
      elif [ "$d_mb" -lt "$REC_REQ_RAM_MB" ]; then
        echo "  Docker RAM    : ${C_YELLOW}• ${d_gb} GB (8 GB OK; 16+ GB $(msg "recommended" "consigliati"))${C_RESET}"
      else
        echo "  Docker RAM    : ${C_GREEN}✓ ${d_gb} GB${C_RESET}"
      fi
    fi

    vm_mb="$(detect_docker_vm_free_mb 2>/dev/null || true)"
    if [ -n "$vm_mb" ]; then
      local vm_gb=""
      vm_gb="$(_fmt_gb_from_mb "$vm_mb")"
      if [ "$vm_mb" -lt "$MIN_BUILD_FULL_MB" ]; then
        echo "  Docker Disk   : ${C_YELLOW}! ${vm_gb} GB $(msg "free inside Docker storage" "liberi nello storage Docker")${C_RESET}"
      else
        echo "  Docker Disk   : ${C_GREEN}✓ ${vm_gb} GB $(msg "free inside Docker storage" "liberi nello storage Docker")${C_RESET}"
      fi
    fi
    mode="$(detect_rebuild_mode "auto")"
  fi

  local req_mb="" eff_free_mb=""
  req_mb="$(required_build_space_mb "$mode")"
  eff_free_mb="${host_disk_mb:-}"
  if [ -n "$vm_mb" ]; then
    if [ -z "$eff_free_mb" ] || [ "$vm_mb" -lt "$eff_free_mb" ]; then
      eff_free_mb="$vm_mb"
    fi
  fi

  case "$mode" in
    none)
      if ! docker_ready && [ ! -f "$REPO_ROOT/$BUILD_HASH_CACHE_FILE" ]; then
        if [ -n "$eff_free_mb" ] && [ "$eff_free_mb" -lt "$MIN_BUILD_FULL_MB" ]; then
          echo "  $(msg "Build Status " "Stato build  ") : ${C_YELLOW}! $(msg "Docker stopped (if a full rebuild is needed: $(_fmt_gb_from_mb "$eff_free_mb") GB free < 8.0 GB)" "Docker fermo (se servisse rebuild completo: $(_fmt_gb_from_mb "$eff_free_mb") GB liberi < 8.0 GB)")${C_RESET}"
        else
          echo "  $(msg "Build Status " "Stato build  ") : ${C_GREEN}✓ $(msg "Verified when Docker starts (disk space ready even for full 8.0 GB rebuild)" "Verificato all'avvio di Docker (spazio sufficiente anche per rebuild da 8.0 GB)")${C_RESET}"
        fi
      else
        echo "  $(msg "Build Status " "Stato build  ") : ${C_GREEN}✓ $(msg "No rebuild needed (image polymer-gui:local is current)" "Nessun rebuild necessario (immagine polymer-gui:local aggiornata)")${C_RESET}"
      fi
      ;;
    *)
      local req_gb="" reason=""
      req_gb="$(_fmt_gb_from_mb "$req_mb")"
      reason="$(_describe_rebuild_reason "$mode")"
      if [ -n "$eff_free_mb" ] && [ "$eff_free_mb" -lt "$req_mb" ]; then
        echo "  $(msg "Build Status " "Stato build  ") : ${C_RED}× $(msg "Rebuild needed (${reason}) — insufficient space ($(_fmt_gb_from_mb "$eff_free_mb") GB free < ${req_gb} GB required)" "Rebuild necessario (${reason}) — spazio insufficiente ($(_fmt_gb_from_mb "$eff_free_mb") GB liberi < ${req_gb} GB richiesti)")${C_RESET}"
        ok_all=0
      else
        echo "  $(msg "Build Status " "Stato build  ") : ${C_GREEN}✓ $(msg "Rebuild needed (${reason}, ~${req_gb} GB) — sufficient space available" "Rebuild necessario (${reason}, ~${req_gb} GB) — spazio sufficiente disponibile")${C_RESET}"
      fi
      ;;
  esac

  if docker_installed && container_running; then
    echo "  $(msg "Port         " "Porta        ") : ${C_GREEN}✓ 127.0.0.1:${PORT} ($(msg "active Polymer container" "container Polymer attivo"))${C_RESET}"
  elif _is_port_bound_on_host "$PORT"; then
    echo "  $(msg "Port         " "Porta        ") : ${C_RED}× 127.0.0.1:${PORT} ($(msg "occupied by another process" "occupata da un altro processo"))${C_RESET}"
    ok_all=0
  else
    echo "  $(msg "Port         " "Porta        ") : ${C_GREEN}✓ 127.0.0.1:${PORT} ($(msg "available" "disponibile"))${C_RESET}"
  fi

  echo "${C_DIM}$(printf '─%.0s' $(seq 1 64))${C_RESET}"
  if [ "$ok_all" -eq 1 ]; then
    echo "${C_GREEN}✓ $(msg "System passes all pre-flight checks." "Il sistema supera tutti i controlli preventivi.")${C_RESET}"
    return 0
  else
    echo "${C_RED}× $(msg "One or more pre-flight checks need attention before building/running." "Uno o piu' controlli preventivi richiedono attenzione prima di build/avvio.")${C_RESET}"
    return 1
  fi
}

_LIVE_JOB_LOG_PY="import os, pathlib, select, sys, time
d = pathlib.Path('/data/output/_run')
pos = {}
now = time.time()
entries = []
if d.is_dir():
    for p in d.glob('*.log'):
        try:
            entries.append((p.stat().st_mtime, p))
        except OSError:
            pass
files = [p for _, p in sorted(entries, key=lambda x: x[0])]
for i, p in enumerate(files):
    try:
        st = p.stat()
        if i == len(files) - 1 or (now - st.st_mtime) < 300:
            for ln in p.read_text(errors='replace').splitlines()[-30:]:
                if ln.strip():
                    print(f'[{p.stem}] {ln}', flush=True)
        pos[p] = st.st_size
    except OSError:
        pass
stdin_fd = sys.stdin.fileno()
while True:
    if d.is_dir():
        for p in sorted(d.glob('*.log')):
            try:
                sz = p.stat().st_size
            except OSError:
                continue
            off = pos.get(p, 0)
            if sz < off:
                off = 0
            if sz > off:
                try:
                    with p.open('rb') as fh:
                        fh.seek(off)
                        chunk = fh.read(sz - off)
                    pos[p] = sz
                    for ln in chunk.decode('utf-8', errors='replace').splitlines():
                        if ln.strip():
                            print(f'[{p.stem}] {ln}', flush=True)
                except OSError:
                    pass
    try:
        r, _, _ = select.select([stdin_fd], [], [], 0.4)
        if r and not os.read(stdin_fd, 64):
            break
    except (OSError, ValueError):
        break"

do_logs() {
  ensure_docker || return 1
  setup_compose_env
  echo "${C_DIM}$(msg "Live container + execution logs (press Ctrl+C to return)..." "Log live del container ed esecuzione (premi Ctrl+C per uscire)...")${C_RESET}"
  echo
  local tail_pid="" tail_dir="" tail_fifo=""
  _cleanup_logs_tail() {
    exec 3>&- 2>/dev/null || true
    if [ -n "$tail_pid" ]; then
      kill "$tail_pid" 2>/dev/null || true
      wait "$tail_pid" 2>/dev/null || true
      tail_pid=""
    fi
    if [ -n "$tail_dir" ]; then
      rm -rf "$tail_dir" 2>/dev/null || true
      tail_dir=""
    fi
  }
  if container_running; then
    tail_dir="$(mktemp -d "${TMPDIR:-/tmp}/polymer-logs.XXXXXX")"
    tail_fifo="$tail_dir/in"
    if mkfifo "$tail_fifo" 2>/dev/null; then
      exec 3<>"$tail_fifo"
      MSYS_NO_PATHCONV=1 docker exec -i "$CONTAINER" python -u -c "$_LIVE_JOB_LOG_PY" <&3 2>/dev/null &
      tail_pid=$!
      trap '_cleanup_logs_tail' EXIT
      trap ':' INT  # Ctrl+C only stops the log view
    fi
  fi
  docker compose "${COMPOSE_ARGS[@]}" logs -f --tail=50 || true
  _cleanup_logs_tail
  _set_exit_traps
}

_path_error_chars() {
  echo "${C_RED}× $(msg "Path contains disallowed characters (\$, quotes, #, backtick, ':')." "Il percorso contiene caratteri non ammessi (\$, virgolette, #, apici, ':').")${C_RESET}"
}
_path_error_system() {
  echo "${C_RED}× $(msg "System or top-level folder is not allowed. Pick your own folder." "Cartella di sistema o di primo livello non consentita. Scegli una tua cartella.")${C_RESET}"
}

_validate_folder_path() {
  # Same rules as validate_workdir() in docker/app/setup_status.py.
  local val="$1" low rest=""
  if [ -z "$val" ]; then
    return 0
  fi
  case "$val" in
    *\$*|*\"*|*\'*|*\#*|*\`*|*[[:cntrl:]]*)
      _path_error_chars; return 1 ;;
    *..*)
      echo "${C_RED}× $(msg "Path must not contain '..'." "Il percorso non deve contenere '..'.")${C_RESET}"
      return 1 ;;
  esac
  low="$(printf '%s' "$val" | tr '\\' '/' | tr '[:upper:]' '[:lower:]')"
  case "$low" in
    [a-z]:/*)  # Windows drive (Git Bash, WSL)
      rest="${low#??}"
      while [ "${rest#/}" != "$rest" ]; do rest="${rest#/}"; done
      while [ "${rest%/}" != "$rest" ]; do rest="${rest%/}"; done
      case "$rest" in
        *:*) _path_error_chars; return 1 ;;
        ""|users|windows|windows/*|programdata|programdata/*|"program files"|"program files/"*|"program files (x86)"|"program files (x86)/"*)
          _path_error_system; return 1 ;;
      esac
      return 0 ;;
    /*)
      case "$val" in *:*) _path_error_chars; return 1 ;; esac
      case "$low" in //*) _path_error_system; return 1 ;; esac
      while [ "${#low}" -gt 1 ] && [ "${low%/}" != "$low" ]; do low="${low%/}"; done
      case "$low" in
        /|/bin|/bin/*|/boot|/boot/*|/dev|/dev/*|/etc|/etc/*|/lib|/lib/*|/lib32|/lib32/*|\
        /lib64|/lib64/*|/libx32|/libx32/*|/proc|/proc/*|/root|/root/*|/run|/run/*|/sbin|/sbin/*|\
        /srv|/srv/*|/sys|/sys/*|/usr|/usr/*|/var|/var/*|/private|/private/*|/system|/system/*|\
        /library|/library/*|/applications|/applications/*|/cores|/cores/*|\
        /home|/users|/volumes|/mnt|/media|/opt|/tmp)
          _path_error_system; return 1 ;;
      esac
      return 0 ;;
    *)
      echo "${C_RED}× $(msg "Enter a full absolute path (starting with / or C:\\)." "Inserisci un percorso assoluto completo (es. /home/nome/dati).")${C_RESET}"
      return 1 ;;
  esac
}

_pick_one_folder_gui() {
  local prompt="$1"
  local picked=""
  if [ "$HOST_OS" = "macos" ] && command -v osascript >/dev/null 2>&1; then
    # The prompt is passed as an argument, never pasted into the script text.
    picked="$(osascript -e 'on run argv' \
      -e 'POSIX path of (choose folder with prompt (item 1 of argv))' \
      -e 'end run' "$prompt" 2>/dev/null || true)"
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

# Rewrite the two folder lines of dirs.env, keeping anything else (port, DNS).
# Empty arguments go back to the default folders.
_write_dirs_env() {
  local in_dir="$1" out_dir="$2" keep=""
  if [ -f data/config/dirs.env ]; then
    keep="$(grep -vE '^[[:space:]]*(#|POLYMER_(INPUT|OUTPUT)_DIR=|$)' data/config/dirs.env || true)"
  fi
  if [ -z "$in_dir$out_dir$keep" ]; then
    rm -f data/config/dirs.env
    return 0
  fi
  mkdir -p data/config
  {
    echo "# Written by start-polymer-macOS-Linux.command. Delete to restore defaults."
    if [ -n "$in_dir" ]; then printf 'POLYMER_INPUT_DIR=%s\n' "$in_dir"; fi
    if [ -n "$out_dir" ]; then printf 'POLYMER_OUTPUT_DIR=%s\n' "$out_dir"; fi
    if [ -n "$keep" ]; then printf '%s\n' "$keep"; fi
  } > data/config/dirs.env.tmp
  mv -f data/config/dirs.env.tmp data/config/dirs.env
}

_restore_default_folders() {
  if container_running; then
    _confirm_interrupt_active_jobs "Change folders" "Cambiare le cartelle" || return 1
  fi
  _write_dirs_env "" ""
  echo "${C_GREEN}✓ $(msg "Restored default folders (./data/input, ./data/output)." "Ripristinate le cartelle predefinite (./data/input, ./data/output).")${C_RESET}"
  if container_running; then
    setup_compose_env
    docker compose "${COMPOSE_ARGS[@]}" up -d --force-recreate
    wait_healthy || true
  fi
  return 0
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
    if [ -t 0 ] && grep -qE '^POLYMER_(INPUT|OUTPUT)_DIR=.' data/config/dirs.env 2>/dev/null; then
      local ans=""
      printf "%s" "$(msg "Press Enter to choose new folders, or type 'reset' to restore ./data: " "Premi Invio per scegliere nuove cartelle, oppure scrivi 'reset' per tornare a ./data: ")"
      IFS= read -r ans || true
      if [ "$ans" = "reset" ] || [ "$ans" = "default" ]; then
        _restore_default_folders
        return $?
      fi
    fi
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
      _restore_default_folders
      return $?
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

  if container_running; then
    _confirm_interrupt_active_jobs "Change folders" "Cambiare le cartelle" || return 1
  fi
  # Created by the user now, so that Docker does not create them as root.
  mkdir -p "$in_dir" "$out_dir" 2>/dev/null || true
  _write_dirs_env "$in_dir" "$out_dir"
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

# ------------------------------------------------------------------ Official Polymer CLI helpers
_resolve_host_dirs() {
  HOST_INPUT_DIR="$REPO_ROOT/data/input"
  HOST_OUTPUT_DIR="$REPO_ROOT/data/output"
  if [ -f "$REPO_ROOT/data/config/dirs.env" ]; then
    local line val
    while IFS= read -r line || [ -n "$line" ]; do
      line="${line%$'\r'}"
      case "$line" in
        ""|\#*) continue ;;
        POLYMER_INPUT_DIR=*)
          val="${line#POLYMER_INPUT_DIR=}"
          val="${val%\"}"; val="${val#\"}"
          val="${val%\'}"; val="${val#\'}"
          val="$(printf '%s' "$val" | tr '\\' '/')"
          while [ "${#val}" -gt 1 ] && [ "${val%/}" != "$val" ]; do val="${val%/}"; done
          if [ -n "$val" ]; then HOST_INPUT_DIR="$val"; fi
          ;;
        POLYMER_OUTPUT_DIR=*)
          val="${line#POLYMER_OUTPUT_DIR=}"
          val="${val%\"}"; val="${val#\"}"
          val="${val%\'}"; val="${val#\'}"
          val="$(printf '%s' "$val" | tr '\\' '/')"
          while [ "${#val}" -gt 1 ] && [ "${val%/}" != "$val" ]; do val="${val%/}"; done
          if [ -n "$val" ]; then HOST_OUTPUT_DIR="$val"; fi
          ;;
      esac
    done < "$REPO_ROOT/data/config/dirs.env"
  fi
  return 0
}

_strip_path_prefix() {
  local path="$1" prefix="$2"
  [ -n "$prefix" ] || return 1
  local cmp_path="$path" cmp_prefix="$prefix"
  if [ "$HOST_OS" = "windows" ]; then
    cmp_path="$(printf '%s' "$path" | tr '[:upper:]' '[:lower:]')"
    cmp_prefix="$(printf '%s' "$prefix" | tr '[:upper:]' '[:lower:]')"
  fi
  if [ "$cmp_path" = "$cmp_prefix" ]; then
    printf '%s' ""
    return 0
  fi
  case "$cmp_path" in
    "$cmp_prefix"/*)
      printf '%s' "${path:${#prefix}+1}"
      return 0
      ;;
  esac
  return 1
}

# One spelling per Windows drive path: "C:/x" in Git Bash, "/mnt/c/x" in WSL.
_canon_host_path() {
  local p="$1" drive="" linux=""
  case "$HOST_OS" in
    windows)
      case "$p" in
        /[A-Za-z]|/[A-Za-z]/*) p="${p:1:1}:${p:2}" ;;
      esac
      ;;
    wsl)
      case "$p" in
        [A-Za-z]:|[A-Za-z]:/*)
          if command -v wslpath >/dev/null 2>&1 && linux="$(wslpath -u "$p" 2>/dev/null)" && [ -n "$linux" ]; then
            p="${linux%/}"
          else
            drive="$(printf '%s' "${p:0:1}" | tr '[:upper:]' '[:lower:]')"
            p="/mnt/$drive${p:2}"
          fi
          ;;
      esac
      ;;
  esac
  printf '%s' "$p"
}

_map_container_path() {
  local role="$1" raw="${2:-}"
  if [ -z "$raw" ]; then
    echo "${C_RED}× $(msg "Empty path is not allowed." "Il percorso non puo' essere vuoto.")${C_RESET}" >&2
    return 1
  fi

  local norm
  norm="$(printf '%s' "$raw" | tr '\\' '/')"
  case "$norm" in
    ..|../*|*/..|*/../*)
      echo "${C_RED}× $(msg "Path traversal ('..') is not allowed:" "Attraversamento percorso ('..') non consentito:") $raw${C_RESET}" >&2
      return 1
      ;;
  esac

  while [ "${#norm}" -gt 1 ] && [ "${norm%/}" != "$norm" ]; do
    norm="${norm%/}"
  done
  while :; do
    case "$norm" in
      ./*) norm="${norm#./}" ;;
      *) break ;;
    esac
  done

  if [ -z "$norm" ] || [ "$norm" = "." ]; then
    printf '/data/%s' "$role"
    return 0
  fi

  case "$norm" in
    /data|/data/*)
      printf '%s' "$norm"
      return 0
      ;;
  esac

  _resolve_host_dirs
  local repo_norm rel=""
  repo_norm="$(printf '%s' "$REPO_ROOT" | tr '\\' '/')"
  while [ "${#repo_norm}" -gt 1 ] && [ "${repo_norm%/}" != "$repo_norm" ]; do
    repo_norm="${repo_norm%/}"
  done
  norm="$(_canon_host_path "$norm")"

  # Folders can be nested (output inside input): the most specific one wins.
  local pair dest prefix best_dest="" best_rel="" best_len=0
  for pair in \
    "input|$HOST_INPUT_DIR" "output|$HOST_OUTPUT_DIR" \
    "input|$repo_norm/data/input" "input|data/input" \
    "output|$repo_norm/data/output" "output|data/output" \
    "auxdata|$repo_norm/data/auxdata" "auxdata|data/auxdata" \
    "ancillary|$repo_norm/data/ancillary" "ancillary|data/ancillary" \
    "config|$repo_norm/data/config" "config|data/config"; do
    dest="${pair%%|*}"
    prefix="$(_canon_host_path "${pair#*|}")"
    rel="$(_strip_path_prefix "$norm" "$prefix")" || continue
    if [ "${#prefix}" -gt "$best_len" ] || { [ "${#prefix}" -eq "$best_len" ] && [ "$dest" = "$role" ]; }; then
      best_dest="$dest"; best_rel="$rel"; best_len="${#prefix}"
    fi
  done
  if [ -n "$best_dest" ]; then
    [ -n "$best_rel" ] && printf '/data/%s/%s' "$best_dest" "$best_rel" || printf '/data/%s' "$best_dest"
    return 0
  fi

  case "$norm" in
    /*|[A-Za-z]:|[A-Za-z]:/*)
      echo "${C_RED}× $(msg "Path is outside mounted Polymer data folders (use a relative name, data/input/..., data/output/..., or /data/...):" "Il percorso e' fuori dalle cartelle Polymer montate (usa un nome relativo, data/input/..., data/output/..., oppure /data/...):") $raw${C_RESET}" >&2
      return 1
      ;;
  esac

  printf '/data/%s/%s' "$role" "$norm"
}

_run_in_container() {
  ensure_docker || return 1
  setup_compose_env

  if container_running; then
    local tty_flags=() user_flags=()
    if [ -t 0 ] && [ -t 1 ]; then
      tty_flags=(-it)
    fi
    if [ "$HOST_OS" = "linux" ]; then
      user_flags=(-u "$(id -u):$(id -g)")
    fi
    MSYS_NO_PATHCONV=1 docker exec \
      ${tty_flags[@]+"${tty_flags[@]}"} \
      ${user_flags[@]+"${user_flags[@]}"} \
      -e HOME=/data/config \
      "$CONTAINER" \
      "$@"
    return $?
  fi

  if ! docker image inspect polymer-gui:local >/dev/null 2>&1; then
    echo "${C_YELLOW}! $(msg "Docker image 'polymer-gui:local' is not built yet." "L'immagine Docker 'polymer-gui:local' non e' ancora stata costruita.")${C_RESET}"
    if [ -t 0 ] && [ -t 1 ]; then
      printf "%s" "${C_BOLD}$(msg "Build the Docker image now (first run 10-20 min)? [Y/n]: " "Costruire l'immagine Docker ora (primo avvio 10-20 min)? [S/n]: ")${C_RESET}"
      local ans=""
      IFS= read -r ans || true
      case "$ans" in
        ""|y|Y|yes|YES|s|S|si|SI)
          local had_base_before_pull=0
          docker image inspect "$BASE_IMAGE" >/dev/null 2>&1 && had_base_before_pull=1
          check_host_requirements "missing" || return 1
          check_docker_requirements "missing" 1 || return 1
          prepull_base || return 1
          if [ "$had_base_before_pull" -eq 0 ]; then
            check_docker_build_space "missing" 1 || return 1
          fi
          docker compose "${COMPOSE_ARGS[@]}" build || return 1
          save_last_build_hash
          ;;
        *)
          echo "${C_RED}× $(msg "Image 'polymer-gui:local' is required. Run './start-polymer-macOS-Linux.command start' first." "Immagine 'polymer-gui:local' necessaria. Esegui prima './start-polymer-macOS-Linux.command start'.")${C_RESET}"
          return 1
          ;;
      esac
    else
      echo "${C_RED}× $(msg "Image 'polymer-gui:local' not found. Run './start-polymer-macOS-Linux.command start' or 'rebuild' first." "Immagine 'polymer-gui:local' non trovata. Esegui prima './start-polymer-macOS-Linux.command start' o 'rebuild'.")${C_RESET}"
      return 1
    fi
  fi

  local run_flags=(--rm --no-deps --entrypoint "" -e HOME=/data/config)
  if [ ! -t 0 ] || [ ! -t 1 ]; then
    run_flags+=(-T)
  fi
  # The container's start-up script prepares folders, DNS and the host user, then
  # runs the command. An image built before it had "--exec" runs it directly.
  local wrapper='if grep -q -e --exec /entrypoint.sh; then exec /entrypoint.sh --exec "$@"; fi; '
  wrapper+='if [ -n "${POLYMER_UID:-}" ] && [ "$POLYMER_UID" != 0 ]; then '
  wrapper+='exec setpriv --reuid="$POLYMER_UID" --regid="${POLYMER_GID:-$POLYMER_UID}" --clear-groups -- "$@"; fi; '
  wrapper+='exec "$@"'
  MSYS_NO_PATHCONV=1 docker compose "${COMPOSE_ARGS[@]}" run \
    "${run_flags[@]}" \
    polymer \
    sh -c "$wrapper" polymer-cli "$@"
}

print_cli_help() {
  local me
  me="$(basename "$0")"
  if [ "$UI_LANG" = "it" ]; then
    cat <<EOF
${C_BTEAL}Polymer CLI ufficiale (nel container Docker)${C_RESET}

${C_BOLD}Uso:${C_RESET}
  ./${me} cli <sottocomando> [opzioni...]

${C_BOLD}Sottocomandi:${C_RESET}
  ${C_TEAL}polymer${C_RESET} <input> [<output.nc> | -o <dir_out>] [-j N] [--roi y=...,x=...] [-p k=v]
      Esegue la CLI ufficiale v5 (polymer.cli:main -> run_polymer)
  ${C_TEAL}polymer-v4${C_RESET} <input> <output> [-fmt hdf4|netcdf4|autodetect]
      Esegue la CLI legacy v4 (polymer.v4.cli:main -> run_atm_corr)
  ${C_TEAL}get_auxdata${C_RESET} | auxdata
      Scarica le tabelle ausiliarie statiche in /data/auxdata/static
  ${C_TEAL}ancillary_era5${C_RESET} | era5 <YYYY-MM-DD> <YYYY-MM-DD> [--time_resolution N]
      Scarica i dati meteo Copernicus ERA5 (polymer.v4.ancillary_era5)
  ${C_TEAL}postprocess_olci${C_RESET} | olci <file.nc> <dir_out> [opzioni]
      Applica i flag OLCI STREAK e CLOUD_EDGE (polymer.postprocess_olci)
  ${C_TEAL}postprocess_modis${C_RESET} | modis <file.nc> <dir_out> [opzioni]
      Applica la maschera nuvole MODIS (polymer.v4.postprocess_modis)
  ${C_TEAL}postprocess_viirs${C_RESET} | viirs <file.nc> <dir_out> [opzioni]
      Applica la maschera nuvole VIIRS (polymer.v4.postprocess_viirs)
  ${C_TEAL}shell${C_RESET}
      Apre una shell bash interattiva nell'ambiente conda 'polymer'
  ${C_TEAL}exec${C_RESET} <comando...>
      Esegue un comando libero nell'ambiente conda 'polymer'
  ${C_TEAL}help${C_RESET}
      Mostra questo aiuto

${C_BOLD}Mappatura percorsi:${C_RESET}
  • I nomi relativi per input/output puntano a /data/input/ e /data/output/
  • I percorsi sotto data/input/... o data/output/... (o dirs.env) sono tradotti
  • I percorsi che iniziano gia' con /data/... restano invariati
EOF
  else
    cat <<EOF
${C_BTEAL}Official Polymer CLI (inside Docker container)${C_RESET}

${C_BOLD}Usage:${C_RESET}
  ./${me} cli <subcommand> [options...]

${C_BOLD}Subcommands:${C_RESET}
  ${C_TEAL}polymer${C_RESET} <input> [<output.nc> | -o <dir_out>] [-j N] [--roi y=...,x=...] [-p k=v]
      Run official v5 CLI (polymer.cli:main -> run_polymer)
  ${C_TEAL}polymer-v4${C_RESET} <input> <output> [-fmt hdf4|netcdf4|autodetect]
      Run legacy v4 CLI (polymer.v4.cli:main -> run_atm_corr)
  ${C_TEAL}get_auxdata${C_RESET} | auxdata
      Download static auxiliary data into /data/auxdata/static
  ${C_TEAL}ancillary_era5${C_RESET} | era5 <YYYY-MM-DD> <YYYY-MM-DD> [--time_resolution N]
      Download Copernicus ERA5 ancillary data (polymer.v4.ancillary_era5)
  ${C_TEAL}postprocess_olci${C_RESET} | olci <file.nc> <dir_out> [options]
      Add OLCI STREAK and CLOUD_EDGE flags (polymer.postprocess_olci)
  ${C_TEAL}postprocess_modis${C_RESET} | modis <file.nc> <dir_out> [options]
      Add MODIS CLOUD_EDGE and POSTFILTER mask (polymer.v4.postprocess_modis)
  ${C_TEAL}postprocess_viirs${C_RESET} | viirs <file.nc> <dir_out> [options]
      Add VIIRS CLOUD_EDGE cloud mask (polymer.v4.postprocess_viirs)
  ${C_TEAL}shell${C_RESET}
      Open an interactive bash shell inside the 'polymer' conda environment
  ${C_TEAL}exec${C_RESET} <command...>
      Run an arbitrary command inside the 'polymer' conda environment
  ${C_TEAL}help${C_RESET}
      Show this help

${C_BOLD}Path mapping:${C_RESET}
  • Relative names for input/output map to /data/input/ and /data/output/
  • Paths under data/input/... or data/output/... (or dirs.env) are translated
  • Paths already starting with /data/... are kept unchanged
EOF
  fi
}

_cli_run_polymer() {
  local mapped_args=()
  local pos_idx=0 expect_val=0 expect_dir_out=0 arg mapped
  for arg in "$@"; do
    if [ "$expect_dir_out" -eq 1 ]; then
      mapped="$(_map_container_path output "$arg")" || return 1
      mapped_args+=("$mapped")
      expect_dir_out=0
      continue
    fi
    if [ "$expect_val" -eq 1 ]; then
      mapped_args+=("$arg")
      expect_val=0
      continue
    fi
    case "$arg" in
      -o|--dir-out)
        mapped_args+=("$arg")
        expect_dir_out=1
        ;;
      --dir-out=*)
        mapped="$(_map_container_path output "${arg#--dir-out=}")" || return 1
        mapped_args+=("--dir-out=$mapped")
        ;;
      --ext|-j|--multiprocessing|--roi|--chunks|--if-exists|-p|--param)
        mapped_args+=("$arg")
        expect_val=1
        ;;
      -*)
        mapped_args+=("$arg")
        ;;
      *)
        if [ "$pos_idx" -eq 0 ]; then
          mapped="$(_map_container_path input "$arg")" || return 1
          mapped_args+=("$mapped")
        elif [ "$pos_idx" -eq 1 ]; then
          mapped="$(_map_container_path output "$arg")" || return 1
          mapped_args+=("$mapped")
        else
          mapped_args+=("$arg")
        fi
        pos_idx=$((pos_idx + 1))
        ;;
    esac
  done

  _run_in_container micromamba run -n polymer python -c "import sys; sys.path.insert(0, '/app'); import credentials as _c; from polymer.cli import main; _c.run_with_earthdata(main, sys.argv[1:])" ${mapped_args[@]+"${mapped_args[@]}"}
}

_cli_run_polymer_v4() {
  local mapped_args=()
  local pos_idx=0 expect_fmt=0 arg mapped
  for arg in "$@"; do
    if [ "$expect_fmt" -eq 1 ]; then
      mapped_args+=("$arg")
      expect_fmt=0
      continue
    fi
    case "$arg" in
      -fmt)
        mapped_args+=("$arg")
        expect_fmt=1
        ;;
      -fmt=*|-h|--help)
        mapped_args+=("$arg")
        ;;
      -*)
        mapped_args+=("$arg")
        ;;
      *)
        if [ "$pos_idx" -eq 0 ]; then
          mapped="$(_map_container_path input "$arg")" || return 1
          mapped_args+=("$mapped")
        elif [ "$pos_idx" -eq 1 ]; then
          mapped="$(_map_container_path output "$arg")" || return 1
          mapped_args+=("$mapped")
        else
          mapped_args+=("$arg")
        fi
        pos_idx=$((pos_idx + 1))
        ;;
    esac
  done

  _run_in_container micromamba run -n polymer python -c "import sys; sys.path.insert(0, '/app'); import credentials as _c; from polymer.v4.cli import main; _c.run_with_earthdata(main, sys.argv[1:])" ${mapped_args[@]+"${mapped_args[@]}"}
}

_cli_run_postprocess() {
  local module="$1" val_flags="$2"
  shift 2
  local mapped_args=()
  local pos_idx=0 expect_val=0 arg mapped out_dir=""
  for arg in "$@"; do
    if [ "$expect_val" -eq 1 ]; then
      mapped_args+=("$arg")
      expect_val=0
      continue
    fi
    case "$val_flags" in
      *"|$arg|"*)
        mapped_args+=("$arg")
        expect_val=1
        continue
        ;;
    esac
    case "$arg" in
      -*)
        mapped_args+=("$arg")
        ;;
      *)
        if [ "$pos_idx" -eq 0 ]; then
          mapped="$(_map_container_path output "$arg")" || return 1
          mapped_args+=("$mapped")
        elif [ "$pos_idx" -eq 1 ]; then
          mapped="$(_map_container_path output "$arg")" || return 1
          out_dir="$mapped"
          mapped_args+=("$mapped")
        else
          mapped_args+=("$arg")
        fi
        pos_idx=$((pos_idx + 1))
        ;;
    esac
  done

  if [ -n "$out_dir" ]; then
    _resolve_host_dirs
    case "$out_dir" in
      /data/output) mkdir -p "$HOST_OUTPUT_DIR" 2>/dev/null || true ;;
      /data/output/*) mkdir -p "$HOST_OUTPUT_DIR/${out_dir#/data/output/}" 2>/dev/null || true ;;
    esac
  fi

  _run_in_container micromamba run -n polymer python -m "$module" ${mapped_args[@]+"${mapped_args[@]}"}
}

_cli_run_postprocess_olci() {
  _cli_run_postprocess "polymer.postprocess_olci" \
    "|--size|--kernel|--datasets|" \
    "$@"
}

_cli_run_postprocess_modis() {
  _cli_run_postprocess "polymer.v4.postprocess_modis" \
    "|--thres_Rcloud|--thres_Rcloud_std|--kernel|--dilate_l1_invalid|--thres_postfilter_std|--postfilter_kernel|--datasets|" \
    "$@"
}

_cli_run_postprocess_viirs() {
  _cli_run_postprocess "polymer.v4.postprocess_viirs" \
    "|--thres_Rcloud|--thres_Rnir|--thres_Rgli|--thres_Rcloud_std|--datasets|" \
    "$@"
}

do_cli() {
  local sub="${1:-help}"
  if [ "$#" -gt 0 ]; then
    shift
  fi
  local sub_low
  sub_low="$(printf '%s' "$sub" | tr '[:upper:]' '[:lower:]')"
  case "$sub_low" in
    ""|help|-h|--help)
      print_cli_help
      return 0
      ;;
    polymer)
      _cli_run_polymer "$@"
      ;;
    polymer-v4|polymer_v4|v4)
      _cli_run_polymer_v4 "$@"
      ;;
    get_auxdata|auxdata)
      _run_in_container micromamba run -n polymer python -m polymer.get_auxdata "$@"
      ;;
    ancillary_era5|era5)
      _run_in_container micromamba run -n polymer python -c "import sys, runpy; sys.path.insert(0, '/app'); import credentials as _c; _c.run_with_earthdata(runpy.run_module, 'polymer.v4.ancillary_era5', run_name='__main__', alter_sys=True)" "$@"
      ;;
    postprocess_olci|olci)
      _cli_run_postprocess_olci "$@"
      ;;
    postprocess_modis|modis)
      _cli_run_postprocess_modis "$@"
      ;;
    postprocess_viirs|viirs)
      _cli_run_postprocess_viirs "$@"
      ;;
    shell)
      _run_in_container micromamba run -n polymer bash "$@"
      ;;
    exec)
      if [ "$#" -eq 0 ]; then
        echo "${C_RED}× $(msg "Missing command for 'cli exec'." "Comando mancante per 'cli exec'.")${C_RESET}" >&2
        print_cli_help
        return 1
      fi
      _run_in_container micromamba run -n polymer "$@"
      ;;
    *)
      echo "${C_RED}× $(msg "Unknown Polymer CLI subcommand:" "Sottocomando Polymer CLI sconosciuto:") $sub${C_RESET}" >&2
      echo
      print_cli_help
      return 1
      ;;
  esac
}

# ------------------------------------------------------------------ Interactive TUI
TUI_MSG=""
TUI_MSG_KIND="info"
TUI_DOCKER_OK=0
TUI_DOCKER_INSTALLED=1
TUI_RUNNING=0
TUI_STATS=""
TUI_UPDATE_AVAIL=""
TUI_REBUILD_MODE="none"
TUI_FREE_DISK_MB=""
TUI_RESIZED=0

tui_collect_status() {
  local probe_vm="${1:-0}"
  TUI_DOCKER_OK=0
  TUI_DOCKER_INSTALLED=1
  TUI_RUNNING=0
  TUI_STATS=""
  TUI_REBUILD_MODE="none"
  TUI_FREE_DISK_MB="$(detect_docker_host_free_mb 2>/dev/null || true)"
  _refresh_cached_update
  if ! docker_installed || ! docker_compose_ok; then
    TUI_DOCKER_INSTALLED=0
    TUI_REBUILD_MODE="$(detect_anticipated_rebuild_before_docker "auto")"
    return
  fi
  if docker_ready; then
    TUI_DOCKER_OK=1
    TUI_REBUILD_MODE="$(detect_rebuild_mode "auto")"
    if [ "$probe_vm" = "1" ]; then
      local vm_mb=""
      vm_mb="$(detect_docker_vm_free_mb 2>/dev/null || true)"
      if [ -n "$vm_mb" ]; then
        if [ -z "$TUI_FREE_DISK_MB" ] || [ "$vm_mb" -lt "$TUI_FREE_DISK_MB" ]; then
          TUI_FREE_DISK_MB="$vm_mb"
        fi
      fi
    fi
    if [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null || echo false)" = "true" ]; then
      TUI_RUNNING=1
      TUI_STATS="$(docker stats --no-stream --format '{{.MemUsage}} ({{.MemPerc}}) · CPU {{.CPUPerc}}' "$CONTAINER" 2>/dev/null || true)"
    fi
  else
    TUI_REBUILD_MODE="$(detect_anticipated_rebuild_before_docker "auto")"
  fi
}

_pad_right() {
  local text="$1" width="$2"
  local len
  len="$(printf '%s' "$text" | LC_ALL="$UTF8_LOCALE" wc -m | tr -d ' ')"
  if [ "$len" -gt "$width" ]; then
    # Bash counts characters; some awk versions cut UTF-8 symbols in half.
    text="$(LC_ALL="$UTF8_LOCALE"; printf '%s' "${text:0:width}")"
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

  local subtitle fork_line credits_line
  subtitle="$(msg "Atmospheric corrector" "Correttore atmosferico")"
  fork_line="$(msg "Fork of original Polymer by HYGEOS (unofficial)" "Fork di Polymer originale di HYGEOS (non ufficiale)")"
  credits_line="HYGEOS (Polymer) · Francesco Tarini (@frabolla)"

  local art1 art2 art3 art4
  art1=' ___   ___  _    __   ____  __ ___ ___ '
  art2='| _ \ / _ \| |   \ \ / /  \/  | __| _ \'
  art3='|  _/| (_) | |__  \ V /| |\/| | _||   /'
  art4='|_|   \___/|____|  |_| |_|  |_|___|_|_\'

  local lbl_docker lbl_cont lbl_ui lbl_res lbl_img lbl_dirs
  lbl_docker="$(msg "Docker        " "Docker        ")"
  lbl_cont="$(msg   "Container     " "Container     ")"
  lbl_ui="$(msg     "Web UI        " "Web UI        ")"
  lbl_res="$(msg    "Resources     " "Risorse       ")"
  lbl_img="$(msg    "Image / Disk  " "Immagine/Disco")"
  lbl_dirs="$(msg   "Folders       " "Cartelle      ")"

  local buf=""
  buf+=$'\033[?2026h\033[H'
  buf+="$(printf "%s╭%s╮%s\033[K" "$C_TEAL" "$bar" "$C_RESET")"$'\n'
  buf+="$(printf "%s│%s  %s%s%s%s%s%s  %s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$C_BTEAL" "$(_pad_right "$art1" 42)" "$C_RESET" "$C_BOLD" "$(_pad_right "DOCKER" 22)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  buf+="$(printf "%s│%s  %s%s%s%s%s%s  %s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$C_BTEAL" "$(_pad_right "$art2" 42)" "$C_RESET" "$C_TEAL" "$(_pad_right "v${VERSION}" 22)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  buf+="$(printf "%s│%s  %s%s%s%s%s%s  %s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$C_BTEAL" "$(_pad_right "$art3" 42)" "$C_RESET" "$C_DIM" "$(_pad_right "$subtitle" 22)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  buf+="$(printf "%s│%s  %s%s%s%s  %s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$C_BTEAL" "$(_pad_right "$art4" 42)" "$C_RESET" "$(_pad_right "" 22)" "$C_TEAL" "$C_RESET")"$'\n'
  buf+="$(printf "%s├%s┤%s\033[K" "$C_TEAL" "$bar" "$C_RESET")"$'\n'
  buf+="$(printf "%s│%s  %s[FORK]%s %s%s%s%s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$C_YELLOW" "$C_RESET" "$C_BOLD" \
    "$(_pad_right "$fork_line" 59)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  buf+="$(printf "%s│%s  Original repo  : %s%s%s%s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$C_BTEAL" "$(_pad_right "$UPSTREAM_REPO" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  buf+="$(printf "%s│%s  $(msg "Credits       " "Crediti       ") : %s%s%s%s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$C_DIM" "$(_pad_right "$credits_line" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  buf+="$(printf "%s├%s┤%s\033[K" "$C_TEAL" "$bar" "$C_RESET")"$'\n'

  if [ "$TUI_DOCKER_INSTALLED" -eq 0 ]; then
    buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
      "$C_TEAL" "$C_RESET" "$lbl_docker" "$C_RED" \
      "$(_pad_right "$(msg "× Docker / Compose not installed" "× Docker / Compose non installato")" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  elif [ "$TUI_DOCKER_OK" -eq 1 ]; then
    buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
      "$C_TEAL" "$C_RESET" "$lbl_docker" "$C_GREEN" \
      "$(_pad_right "$(msg "● Running" "● Attivo")" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  else
    local stopped_txt
    if docker_can_autostart; then
      stopped_txt="$(msg "○ Stopped (auto-starts on Start)" "○ Fermo (avvio auto su Avvia)")"
    else
      stopped_txt="$(msg "○ Stopped (start Docker first)" "○ Fermo (avvia prima Docker)")"
    fi
    buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
      "$C_TEAL" "$C_RESET" "$lbl_docker" "$C_YELLOW" \
      "$(_pad_right "$stopped_txt" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  fi

  if [ "$TUI_RUNNING" -eq 1 ]; then
    buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
      "$C_TEAL" "$C_RESET" "$lbl_cont" "$C_GREEN" \
      "$(_pad_right "$(msg "● RUNNING" "● IN ESECUZIONE")" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
    buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
      "$C_TEAL" "$C_RESET" "$lbl_ui" "$C_BTEAL" \
      "$(_pad_right "$URL" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
    if [ -n "$TUI_STATS" ]; then
      buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
        "$C_TEAL" "$C_RESET" "$lbl_res" "$C_DIM" \
        "$(_pad_right "$TUI_STATS" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
    fi
  else
    buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
      "$C_TEAL" "$C_RESET" "$lbl_cont" "$C_DIM" \
      "$(_pad_right "$(msg "○ STOPPED" "○ FERMO")" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
    buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
      "$C_TEAL" "$C_RESET" "$lbl_ui" "$C_DIM" \
      "$(_pad_right "$URL (offline)" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  fi

  local img_txt="" img_col="$C_GREEN" free_sfx="" free_gb=""
  if [ -n "${TUI_FREE_DISK_MB:-}" ]; then
    free_gb="$(_fmt_gb_from_mb "$TUI_FREE_DISK_MB")"
    free_sfx=" · $(msg "${free_gb} GB free" "${free_gb} GB liberi")"
  fi
  case "${TUI_REBUILD_MODE:-none}" in
    none)
      if [ -n "${TUI_FREE_DISK_MB:-}" ] && [ "$TUI_FREE_DISK_MB" -lt "$WARN_RUNTIME_DATA_MB" ] 2>/dev/null; then
        img_col="$C_YELLOW"
        img_txt="$(msg "! Ready · low disk (${free_gb} GB free)" "! Pronta · poco spazio (${free_gb} GB liberi)")"
      else
        img_col="$C_GREEN"
        img_txt="$(msg "✓ Ready" "✓ Pronta")${free_sfx}"
      fi
      ;;
    light)
      if [ -n "${TUI_FREE_DISK_MB:-}" ] && [ "$TUI_FREE_DISK_MB" -lt "$MIN_BUILD_LIGHT_MB" ] 2>/dev/null; then
        img_col="$C_RED"
        img_txt="$(msg "× Rebuild needs 1.5 GB (${free_gb} GB free)" "× Rebuild: servono 1.5 GB (${free_gb} GB)")"
      else
        img_col="$C_YELLOW"
        img_txt="$(msg "• App update (~1.5 GB)" "• Rebuild app (~1.5 GB)")${free_sfx}"
      fi
      ;;
    *)
      if [ -n "${TUI_FREE_DISK_MB:-}" ] && [ "$TUI_FREE_DISK_MB" -lt "$MIN_BUILD_FULL_MB" ] 2>/dev/null; then
        img_col="$C_RED"
        img_txt="$(msg "× Build needs ~8 GB · only ${free_gb} GB!" "× Build richiede ~8 GB · solo ${free_gb} GB!")"
      else
        img_col="$C_YELLOW"
        img_txt="$(msg "○ Build needed (~8 GB)" "○ Build richiesta (~8 GB)")${free_sfx}"
      fi
      ;;
  esac
  buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$lbl_img" "$img_col" \
    "$(_pad_right "$img_txt" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'

  local dirs_txt
  if [ -f data/config/dirs.env ]; then
    dirs_txt="$(msg "custom (data/config/dirs.env)" "personalizzate (data/config/dirs.env)")"
  else
    dirs_txt="$(msg "default (./data)" "predefinite (./data)")"
  fi
  buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$lbl_dirs" "$C_DIM" \
    "$(_pad_right "$dirs_txt" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  if [ -n "$TUI_UPDATE_AVAIL" ]; then
    local lbl_upd upd_txt
    lbl_upd="$(msg "Update        " "Aggiornamento ")"
    upd_txt="$(msg "v${TUI_UPDATE_AVAIL} available (press u)" "v${TUI_UPDATE_AVAIL} disponibile (premi u)")"
    buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
      "$C_TEAL" "$C_RESET" "$lbl_upd" "$C_YELLOW" \
      "$(_pad_right "$upd_txt" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  fi

  buf+="$(printf "%s├%s┤%s\033[K" "$C_TEAL" "$bar" "$C_RESET")"$'\n'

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
    "4  $(msg "Clean rebuild image and start" "Ricostruisci immagine da zero e avvia")"
    "5  $(msg "Live container logs" "Log in tempo reale")"
    "6  $(msg "System, RAM & disk space check" "Verifica sistema, RAM e spazio disco")"
    "7  $(msg "Select Input/Output folders" "Scegli cartelle Input/Output")"
    "8  $(msg "About, credits & original repo" "Informazioni, crediti e repo originale")"
    "9  $lang_label"
    "c  $(msg "Official Polymer CLI (terminal)" "Polymer CLI ufficiale (terminale)")"
    "u  $(msg "Check / update Polymer-GUI" "Controlla / aggiorna Polymer-GUI")"
    "q  $(msg "Quit" "Esci")"
  )

  local idx=0
  for item in "${items[@]}"; do
    if [ "$idx" -eq "$selected" ]; then
      buf+="$(printf "%s│%s %s▸ %s %s%s│%s\033[K" \
        "$C_TEAL" "$C_RESET" "$C_SEL" "$(_pad_right "$item" 64)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
    else
      buf+="$(printf "%s│%s    %s%s│%s\033[K" \
        "$C_TEAL" "$C_RESET" "$(_pad_right "$item" 64)" "$C_TEAL" "$C_RESET")"$'\n'
    fi
    idx=$((idx + 1))
  done

  buf+="$(printf "%s╰%s╯%s\033[K" "$C_TEAL" "$bar" "$C_RESET")"$'\n'

  if [ -n "$TUI_MSG" ]; then
    local mc="$C_TEAL"
    [ "$TUI_MSG_KIND" = "ok" ] && mc="$C_GREEN"
    [ "$TUI_MSG_KIND" = "err" ] && mc="$C_RED"
    buf+="$(printf "  %s%s%s\033[K" "$mc" "$TUI_MSG" "$C_RESET")"$'\n'
  else
    buf+="$(printf "\033[K")"$'\n'
  fi
  buf+="$(printf "  %s%s%s\033[K" "$C_DIM" \
    "$(msg "↑/↓ Move  •  Enter Run  •  1-9,c,u Shortcut  •  q Quit" "↑/↓ Muovi  •  Invio Esegui  •  1-9,c,u Tasto rapido  •  q Esci")" \
    "$C_RESET")"$'\n'
  buf+=$'\033[J\033[?2026l'
  printf '%s' "$buf"
}

TUI_CLI_MSG=""
TUI_CLI_MSG_KIND="info"

tui_cli_draw() {
  local selected="$1"
  local w=68
  local bar
  bar="$(printf '─%.0s' $(seq 1 "$w"))"

  local subtitle lbl_cont lbl_dirs
  subtitle="$(msg "Official Polymer CLI" "CLI ufficiale Polymer")"
  lbl_cont="$(msg "Container     " "Container     ")"
  lbl_dirs="$(msg "Input / Output" "Input / Output")"

  local art1 art2 art3 art4
  art1=' ___   ___  _    __   ____  __ ___ ___ '
  art2='| _ \ / _ \| |   \ \ / /  \/  | __| _ \'
  art3='|  _/| (_) | |__  \ V /| |\/| | _||   /'
  art4='|_|   \___/|____|  |_| |_|  |_|___|_|_\'

  local buf=""
  buf+=$'\033[?2026h\033[H'
  buf+="$(printf "%s╭%s╮%s\033[K" "$C_TEAL" "$bar" "$C_RESET")"$'\n'
  buf+="$(printf "%s│%s  %s%s%s%s%s%s  %s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$C_BTEAL" "$(_pad_right "$art1" 42)" "$C_RESET" "$C_BOLD" "$(_pad_right "TERMINAL CLI" 22)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  buf+="$(printf "%s│%s  %s%s%s%s%s%s  %s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$C_BTEAL" "$(_pad_right "$art2" 42)" "$C_RESET" "$C_TEAL" "$(_pad_right "v${VERSION}" 22)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  buf+="$(printf "%s│%s  %s%s%s%s%s%s  %s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$C_BTEAL" "$(_pad_right "$art3" 42)" "$C_RESET" "$C_DIM" "$(_pad_right "$subtitle" 22)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  buf+="$(printf "%s│%s  %s%s%s%s  %s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$C_BTEAL" "$(_pad_right "$art4" 42)" "$C_RESET" "$(_pad_right "" 22)" "$C_TEAL" "$C_RESET")"$'\n'
  buf+="$(printf "%s├%s┤%s\033[K" "$C_TEAL" "$bar" "$C_RESET")"$'\n'

  if [ "$TUI_RUNNING" -eq 1 ]; then
    buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
      "$C_TEAL" "$C_RESET" "$lbl_cont" "$C_GREEN" \
      "$(_pad_right "$(msg "● RUNNING (uses docker exec)" "● IN ESECUZIONE (usa docker exec)")" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  else
    buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
      "$C_TEAL" "$C_RESET" "$lbl_cont" "$C_DIM" \
      "$(_pad_right "$(msg "○ STOPPED (uses ephemeral run)" "○ FERMO (usa container temporaneo)")" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  fi

  local dirs_txt
  if [ -f data/config/dirs.env ]; then
    dirs_txt="$(msg "custom (data/config/dirs.env)" "personalizzate (data/config/dirs.env)")"
  else
    dirs_txt="$(msg "default (./data/input, ./data/output)" "predefinite (./data/input, ./data/output)")"
  fi
  buf+="$(printf "%s│%s  %s : %s%s%s%s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$lbl_dirs" "$C_DIM" \
    "$(_pad_right "$dirs_txt" 49)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'

  buf+="$(printf "%s├%s┤%s\033[K" "$C_TEAL" "$bar" "$C_RESET")"$'\n'
  buf+="$(printf "%s│%s  %s%s%s  %s│%s\033[K" \
    "$C_TEAL" "$C_RESET" "$C_DIM" \
    "$(_pad_right "$(msg "Relative names map to /data/input and /data/output" "Nomi relativi mappati su /data/input e /data/output")" 64)" \
    "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
  buf+="$(printf "%s├%s┤%s\033[K" "$C_TEAL" "$bar" "$C_RESET")"$'\n'

  local items=(
    "1  $(msg "polymer (run L1 -> L2, v5 CLI)" "polymer (elabora L1 -> L2, CLI v5)")"
    "2  $(msg "polymer-v4 (run L1 -> L2, legacy v4 CLI)" "polymer-v4 (elabora L1 -> L2, CLI v4)")"
    "3  $(msg "polymer.get_auxdata (download auxdata)" "polymer.get_auxdata (scarica dati aux)")"
    "4  $(msg "polymer.v4.ancillary_era5 (download ERA5)" "polymer.v4.ancillary_era5 (scarica ERA5)")"
    "5  $(msg "polymer.postprocess_olci (OLCI streak)" "polymer.postprocess_olci (streak OLCI)")"
    "6  $(msg "polymer.v4.postprocess_modis (MODIS)" "polymer.v4.postprocess_modis (MODIS)")"
    "7  $(msg "polymer.v4.postprocess_viirs (VIIRS)" "polymer.v4.postprocess_viirs (VIIRS)")"
    "8  $(msg "Interactive shell (polymer env)" "Shell interattiva (ambiente polymer)")"
    "b  $(msg "Back to main menu" "Torna al menu principale")"
  )

  local idx=0
  for item in "${items[@]}"; do
    if [ "$idx" -eq "$selected" ]; then
      buf+="$(printf "%s│%s %s▸ %s %s%s│%s\033[K" \
        "$C_TEAL" "$C_RESET" "$C_SEL" "$(_pad_right "$item" 64)" "$C_RESET" "$C_TEAL" "$C_RESET")"$'\n'
    else
      buf+="$(printf "%s│%s    %s%s│%s\033[K" \
        "$C_TEAL" "$C_RESET" "$(_pad_right "$item" 64)" "$C_TEAL" "$C_RESET")"$'\n'
    fi
    idx=$((idx + 1))
  done

  buf+="$(printf "%s╰%s╯%s\033[K" "$C_TEAL" "$bar" "$C_RESET")"$'\n'

  if [ -n "$TUI_CLI_MSG" ]; then
    local mc="$C_TEAL"
    [ "$TUI_CLI_MSG_KIND" = "ok" ] && mc="$C_GREEN"
    [ "$TUI_CLI_MSG_KIND" = "err" ] && mc="$C_RED"
    buf+="$(printf "  %s%s%s\033[K" "$mc" "$TUI_CLI_MSG" "$C_RESET")"$'\n'
  else
    buf+="$(printf "\033[K")"$'\n'
  fi
  buf+="$(printf "  %s%s%s\033[K" "$C_DIM" \
    "$(msg "↑/↓ Move  •  Enter Run  •  1-8 Shortcut  •  b/Esc Back" "↑/↓ Muovi  •  Invio Esegui  •  1-8 Tasto rapido  •  b/Esc Indietro")" \
    "$C_RESET")"$'\n'
  buf+=$'\033[J\033[?2026l'
  printf '%s' "$buf"
}

_cli_tui_wizard_polymer() {
  _resolve_host_dirs
  echo "${C_BTEAL}$(msg "Official Polymer CLI (v5: run_polymer)" "Polymer CLI ufficiale (v5: run_polymer)")${C_RESET}"
  echo "${C_DIM}$(msg "Input folder:" "Cartella Input:") $HOST_INPUT_DIR${C_RESET}"
  echo

  local products=()
  if [ -d "$HOST_INPUT_DIR" ]; then
    local entry base
    for entry in "$HOST_INPUT_DIR"/*; do
      [ -e "$entry" ] || continue
      base="$(basename "$entry")"
      case "$base" in
        .*|README.md) continue ;;
      esac
      products+=("$base")
    done
  fi

  if [ "${#products[@]}" -gt 0 ]; then
    echo "${C_BOLD}$(msg "Available products in Input:" "Prodotti disponibili in Input:")${C_RESET}"
    local i=1
    for p in "${products[@]}"; do
      printf "  [%d] %s\n" "$i" "$p"
      i=$((i + 1))
    done
    echo
  else
    echo "${C_YELLOW}! $(msg "No products found in $HOST_INPUT_DIR (you can still enter a /data/... path)." "Nessun prodotto trovato in $HOST_INPUT_DIR (puoi comunque inserire un percorso /data/...).")${C_RESET}"
    echo
  fi

  local raw_in=""
  printf "%s" "$(msg "Input product (number, name, or path; empty to cancel): " "Prodotto Input (numero, nome o percorso; vuoto per annullare): ")"
  IFS= read -r raw_in || true
  if [ -z "$raw_in" ]; then
    TUI_CLI_MSG="$(msg "Cancelled" "Operazione annullata")"
    TUI_CLI_MSG_KIND="info"
    return 0
  fi

  if [ "${#products[@]}" -gt 0 ]; then
    case "$raw_in" in
      *[!0-9]*|"") ;;
      *)
        if [ "$raw_in" -ge 1 ] && [ "$raw_in" -le "${#products[@]}" ]; then
          raw_in="${products[$((raw_in - 1))]}"
        fi
        ;;
    esac
  fi

  local mapped_in=""
  mapped_in="$(_map_container_path input "$raw_in")" || {
    pause_prompt
    TUI_CLI_MSG="× $(msg "Invalid input path" "Percorso input non valido")"
    TUI_CLI_MSG_KIND="err"
    return 0
  }

  local base_in stem def_out
  base_in="$(basename "${mapped_in%/}")"
  stem="$base_in"
  case "$stem" in
    *.SEN3) stem="${stem%.SEN3}" ;;
    *.SAFE) stem="${stem%.SAFE}" ;;
    *.he5)  stem="${stem%.he5}" ;;
    *.hdf)  stem="${stem%.hdf}" ;;
    *.h5)   stem="${stem%.h5}" ;;
    *.N1)   stem="${stem%.N1}" ;;
    *.nc)   stem="${stem%.nc}" ;;
    *.L1C)  stem="${stem%.L1C}" ;;
    *.zip)  stem="${stem%.zip}" ;;
  esac
  def_out="${stem}_polymer.nc"

  local raw_out=""
  printf "%s" "$(msg "Output file in /data/output/ [$def_out]: " "File output in /data/output/ [$def_out]: ")"
  IFS= read -r raw_out || true
  [ -z "$raw_out" ] && raw_out="$def_out"

  local mapped_out=""
  mapped_out="$(_map_container_path output "$raw_out")" || {
    pause_prompt
    TUI_CLI_MSG="× $(msg "Invalid output path" "Percorso output non valido")"
    TUI_CLI_MSG_KIND="err"
    return 0
  }

  local jobs_opt=""
  printf "%s" "$(msg "Threads -j (0=single, -1=all cores, N=threads) [-1]: " "Thread -j (0=singolo, -1=tutti i core, N=thread) [-1]: ")"
  IFS= read -r jobs_opt || true
  [ -z "$jobs_opt" ] && jobs_opt="-1"

  echo
  echo "${C_TEAL}▸ polymer \"$mapped_in\" \"$mapped_out\" -j $jobs_opt --if-exists overwrite${C_RESET}"
  echo
  if _cli_run_polymer "$mapped_in" "$mapped_out" -j "$jobs_opt" --if-exists overwrite; then
    TUI_CLI_MSG="✓ $(msg "polymer completed:" "polymer completato:") $mapped_out"
    TUI_CLI_MSG_KIND="ok"
  else
    TUI_CLI_MSG="× $(msg "polymer failed" "polymer fallito")"
    TUI_CLI_MSG_KIND="err"
  fi
  pause_prompt
}

_cli_tui_wizard_polymer_v4() {
  _resolve_host_dirs
  echo "${C_BTEAL}$(msg "Legacy Polymer v4 CLI (polymer.v4.cli: run_atm_corr)" "Polymer CLI legacy v4 (polymer.v4.cli: run_atm_corr)")${C_RESET}"
  echo "${C_DIM}$(msg "Input folder:" "Cartella Input:") $HOST_INPUT_DIR${C_RESET}"
  echo

  local products=()
  if [ -d "$HOST_INPUT_DIR" ]; then
    local entry base
    for entry in "$HOST_INPUT_DIR"/*; do
      [ -e "$entry" ] || continue
      base="$(basename "$entry")"
      case "$base" in
        .*|README.md) continue ;;
      esac
      products+=("$base")
    done
  fi

  if [ "${#products[@]}" -gt 0 ]; then
    echo "${C_BOLD}$(msg "Available products in Input:" "Prodotti disponibili in Input:")${C_RESET}"
    local i=1
    for p in "${products[@]}"; do
      printf "  [%d] %s\n" "$i" "$p"
      i=$((i + 1))
    done
    echo
  fi

  local raw_in=""
  printf "%s" "$(msg "Input product (number, name, or path; empty to cancel): " "Prodotto Input (numero, nome o percorso; vuoto per annullare): ")"
  IFS= read -r raw_in || true
  if [ -z "$raw_in" ]; then
    TUI_CLI_MSG="$(msg "Cancelled" "Operazione annullata")"
    TUI_CLI_MSG_KIND="info"
    return 0
  fi
  if [ "${#products[@]}" -gt 0 ]; then
    case "$raw_in" in
      *[!0-9]*|"") ;;
      *)
        if [ "$raw_in" -ge 1 ] && [ "$raw_in" -le "${#products[@]}" ]; then
          raw_in="${products[$((raw_in - 1))]}"
        fi
        ;;
    esac
  fi

  local mapped_in=""
  mapped_in="$(_map_container_path input "$raw_in")" || {
    pause_prompt
    TUI_CLI_MSG="× $(msg "Invalid input path" "Percorso input non valido")"
    TUI_CLI_MSG_KIND="err"
    return 0
  }

  local base_in stem def_out
  base_in="$(basename "${mapped_in%/}")"
  stem="$base_in"
  case "$stem" in
    *.SEN3) stem="${stem%.SEN3}" ;;
    *.SAFE) stem="${stem%.SAFE}" ;;
    *.he5)  stem="${stem%.he5}" ;;
    *.hdf)  stem="${stem%.hdf}" ;;
    *.h5)   stem="${stem%.h5}" ;;
    *.N1)   stem="${stem%.N1}" ;;
    *.nc)   stem="${stem%.nc}" ;;
    *.L1C)  stem="${stem%.L1C}" ;;
    *.zip)  stem="${stem%.zip}" ;;
  esac
  def_out="${stem}_polymer.nc"

  local raw_out=""
  printf "%s" "$(msg "Output file in /data/output/ [$def_out]: " "File output in /data/output/ [$def_out]: ")"
  IFS= read -r raw_out || true
  [ -z "$raw_out" ] && raw_out="$def_out"

  local mapped_out=""
  mapped_out="$(_map_container_path output "$raw_out")" || {
    pause_prompt
    TUI_CLI_MSG="× $(msg "Invalid output path" "Percorso output non valido")"
    TUI_CLI_MSG_KIND="err"
    return 0
  }

  local fmt=""
  printf "%s" "$(msg "Format [autodetect/hdf4/netcdf4] (autodetect): " "Formato [autodetect/hdf4/netcdf4] (autodetect): ")"
  IFS= read -r fmt || true
  [ -z "$fmt" ] && fmt="autodetect"
  case "$fmt" in
    autodetect|hdf4|netcdf4) ;;
    *)
      echo "${C_RED}× $(msg "Invalid format:" "Formato non valido:") $fmt${C_RESET}"
      pause_prompt
      TUI_CLI_MSG="× $(msg "Invalid format" "Formato non valido")"
      TUI_CLI_MSG_KIND="err"
      return 0
      ;;
  esac

  echo
  echo "${C_TEAL}▸ polymer-v4 \"$mapped_in\" \"$mapped_out\" -fmt $fmt${C_RESET}"
  echo
  if _cli_run_polymer_v4 "$mapped_in" "$mapped_out" -fmt "$fmt"; then
    TUI_CLI_MSG="✓ $(msg "polymer-v4 completed:" "polymer-v4 completato:") $mapped_out"
    TUI_CLI_MSG_KIND="ok"
  else
    TUI_CLI_MSG="× $(msg "polymer-v4 failed" "polymer-v4 fallito")"
    TUI_CLI_MSG_KIND="err"
  fi
  pause_prompt
}

_cli_tui_wizard_auxdata() {
  echo "${C_BTEAL}polymer.get_auxdata${C_RESET}"
  echo "${C_DIM}$(msg "Downloads Polymer static auxiliary data (~1 GB) into /data/auxdata/static." "Scarica i dati ausiliari statici di Polymer (~1 GB) in /data/auxdata/static.")${C_RESET}"
  echo
  local ans=""
  printf "%s" "${C_BOLD}$(msg "Start download now? [Y/n]: " "Avviare il download ora? [S/n]: ")${C_RESET}"
  IFS= read -r ans || true
  case "$ans" in
    ""|y|Y|yes|YES|s|S|si|SI)
      echo
      if _run_in_container micromamba run -n polymer python -m polymer.get_auxdata; then
        TUI_CLI_MSG="✓ $(msg "get_auxdata completed" "get_auxdata completato")"
        TUI_CLI_MSG_KIND="ok"
      else
        TUI_CLI_MSG="× $(msg "get_auxdata failed" "get_auxdata fallito")"
        TUI_CLI_MSG_KIND="err"
      fi
      pause_prompt
      ;;
    *)
      TUI_CLI_MSG="$(msg "Cancelled" "Operazione annullata")"
      TUI_CLI_MSG_KIND="info"
      ;;
  esac
}

_cli_tui_wizard_era5() {
  echo "${C_BTEAL}polymer.v4.ancillary_era5${C_RESET}"
  echo "${C_DIM}$(msg "Downloads Copernicus ERA5 files into /data/ancillary/ERA5." "Scarica i file Copernicus ERA5 in /data/ancillary/ERA5.")${C_RESET}"
  if [ ! -f "$REPO_ROOT/data/config/.cds.enc" ] && [ ! -f "$REPO_ROOT/data/config/.cdsapirc" ]; then
    echo "${C_YELLOW}! $(msg "Warning: no Copernicus CDS key saved (configure Copernicus CDS in the Web UI Setup tab)." "Attenzione: nessuna chiave Copernicus CDS salvata (configura Copernicus CDS nella scheda Setup della Web UI).")${C_RESET}"
  fi
  echo

  local d0="" d1="" res=""
  printf "%s" "$(msg "Start date (YYYY-MM-DD, empty to cancel): " "Data inizio (YYYY-MM-DD, vuoto per annullare): ")"
  IFS= read -r d0 || true
  if [ -z "$d0" ]; then
    TUI_CLI_MSG="$(msg "Cancelled" "Operazione annullata")"
    TUI_CLI_MSG_KIND="info"
    return 0
  fi
  if ! printf '%s' "$d0" | grep -qE '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'; then
    echo "${C_RED}× $(msg "Invalid date format (expected YYYY-MM-DD)." "Formato data non valido (atteso YYYY-MM-DD).")${C_RESET}"
    pause_prompt
    TUI_CLI_MSG="× $(msg "Invalid start date" "Data inizio non valida")"
    TUI_CLI_MSG_KIND="err"
    return 0
  fi

  printf "%s" "$(msg "End date (YYYY-MM-DD) [$d0]: " "Data fine (YYYY-MM-DD) [$d0]: ")"
  IFS= read -r d1 || true
  [ -z "$d1" ] && d1="$d0"
  if ! printf '%s' "$d1" | grep -qE '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'; then
    echo "${C_RED}× $(msg "Invalid date format (expected YYYY-MM-DD)." "Formato data non valido (atteso YYYY-MM-DD).")${C_RESET}"
    pause_prompt
    TUI_CLI_MSG="× $(msg "Invalid end date" "Data fine non valida")"
    TUI_CLI_MSG_KIND="err"
    return 0
  fi

  printf "%s" "$(msg "Time resolution in hours [1]: " "Risoluzione temporale in ore [1]: ")"
  IFS= read -r res || true
  [ -z "$res" ] && res="1"
  if ! printf '%s' "$res" | grep -qE '^[1-9][0-9]*$'; then
    echo "${C_RED}× $(msg "Time resolution must be a positive integer." "La risoluzione temporale deve essere un intero positivo.")${C_RESET}"
    pause_prompt
    TUI_CLI_MSG="× $(msg "Invalid time resolution" "Risoluzione non valida")"
    TUI_CLI_MSG_KIND="err"
    return 0
  fi

  echo
  echo "${C_TEAL}▸ python -m polymer.v4.ancillary_era5 $d0 $d1 --time_resolution $res${C_RESET}"
  echo
  if _run_in_container micromamba run -n polymer python -c "import sys, runpy; sys.path.insert(0, '/app'); import credentials as _c; _c.run_with_earthdata(runpy.run_module, 'polymer.v4.ancillary_era5', run_name='__main__', alter_sys=True)" "$d0" "$d1" --time_resolution "$res"; then
    TUI_CLI_MSG="✓ $(msg "ancillary_era5 completed" "ancillary_era5 completato")"
    TUI_CLI_MSG_KIND="ok"
  else
    TUI_CLI_MSG="× $(msg "ancillary_era5 failed" "ancillary_era5 fallito")"
    TUI_CLI_MSG_KIND="err"
  fi
  pause_prompt
}

_cli_tui_pick_output_nc() {
  local module_title="$1"
  _TUI_PICKED_NC=""
  _resolve_host_dirs
  echo "${C_BTEAL}${module_title}${C_RESET}"
  echo "${C_DIM}$(msg "Output folder:" "Cartella Output:") $HOST_OUTPUT_DIR${C_RESET}"
  echo

  local nc_files=()
  if [ -d "$HOST_OUTPUT_DIR" ]; then
    local entry base
    for entry in "$HOST_OUTPUT_DIR"/*.nc; do
      [ -f "$entry" ] || continue
      base="$(basename "$entry")"
      case "$base" in
        .*) continue ;;
      esac
      nc_files+=("$base")
    done
  fi

  if [ "${#nc_files[@]}" -gt 0 ]; then
    echo "${C_BOLD}$(msg "NetCDF files in Output:" "File NetCDF in Output:")${C_RESET}"
    local i=1
    for f in "${nc_files[@]}"; do
      printf "  [%d] %s\n" "$i" "$f"
      i=$((i + 1))
    done
    echo
  else
    echo "${C_YELLOW}! $(msg "No .nc files found in $HOST_OUTPUT_DIR (you can enter a /data/... path)." "Nessun file .nc trovato in $HOST_OUTPUT_DIR (puoi inserire un percorso /data/...).")${C_RESET}"
    echo
  fi

  local raw_file=""
  printf "%s" "$(msg "Polymer L2 .nc file (number, name, or path; empty to cancel): " "File L2 .nc Polymer (numero, nome o percorso; vuoto per annullare): ")"
  IFS= read -r raw_file || true
  if [ -z "$raw_file" ]; then
    TUI_CLI_MSG="$(msg "Cancelled" "Operazione annullata")"
    TUI_CLI_MSG_KIND="info"
    return 1
  fi
  if [ "${#nc_files[@]}" -gt 0 ]; then
    case "$raw_file" in
      *[!0-9]*|"") ;;
      *)
        if [ "$raw_file" -ge 1 ] && [ "$raw_file" -le "${#nc_files[@]}" ]; then
          raw_file="${nc_files[$((raw_file - 1))]}"
        fi
        ;;
    esac
  fi
  _TUI_PICKED_NC="$raw_file"
  return 0
}

_cli_tui_wizard_olci() {
  _cli_tui_pick_output_nc "polymer.postprocess_olci" || return 0
  local raw_file="$_TUI_PICKED_NC"

  local raw_dir=""
  printf "%s" "$(msg "Output directory in /data/output/ [olci_post]: " "Cartella output in /data/output/ [olci_post]: ")"
  IFS= read -r raw_dir || true
  [ -z "$raw_dir" ] && raw_dir="olci_post"

  local extra_args=() val=""
  printf "%s" "$(msg "Optional --size [50 or none]: " "Opzionale --size [50 o none]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--size "$val")

  printf "%s" "$(msg "Optional --kernel [auto, HxW, or none]: " "Opzionale --kernel [auto, HxW o none]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--kernel "$val")

  printf "%s" "$(msg "Optional --datasets [comma-separated, Enter for all]: " "Opzionale --datasets [separati da virgola, Invio per tutti]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--datasets "$val")

  printf "%s" "$(msg "Disable compression (--no-compress)? [y/N]: " "Disabilitare compressione (--no-compress)? [s/N]: ")"
  IFS= read -r val || true
  case "$val" in
    y|Y|yes|YES|s|S|si|SI) extra_args+=(--no-compress) ;;
  esac

  echo
  if _cli_run_postprocess_olci "$raw_file" "$raw_dir" ${extra_args[@]+"${extra_args[@]}"}; then
    TUI_CLI_MSG="✓ $(msg "postprocess_olci completed" "postprocess_olci completato")"
    TUI_CLI_MSG_KIND="ok"
  else
    TUI_CLI_MSG="× $(msg "postprocess_olci failed" "postprocess_olci fallito")"
    TUI_CLI_MSG_KIND="err"
  fi
  pause_prompt
}

_cli_tui_wizard_modis() {
  _cli_tui_pick_output_nc "polymer.v4.postprocess_modis" || return 0
  local raw_file="$_TUI_PICKED_NC"

  local raw_dir=""
  printf "%s" "$(msg "Output directory in /data/output/ [modis_post]: " "Cartella output in /data/output/ [modis_post]: ")"
  IFS= read -r raw_dir || true
  [ -z "$raw_dir" ] && raw_dir="modis_post"

  local extra_args=() val=""
  printf "%s" "$(msg "Optional --thres_Rcloud [0.027]: " "Opzionale --thres_Rcloud [0.027]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--thres_Rcloud "$val")

  printf "%s" "$(msg "Optional --thres_Rcloud_std [0.004 or none]: " "Opzionale --thres_Rcloud_std [0.004 o none]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--thres_Rcloud_std "$val")

  printf "%s" "$(msg "Optional --kernel [HxW or none, default none]: " "Opzionale --kernel [HxW o none, default none]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--kernel "$val")

  printf "%s" "$(msg "Optional --dilate_l1_invalid [HxW or none, default 3x3]: " "Opzionale --dilate_l1_invalid [HxW o none, default 3x3]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--dilate_l1_invalid "$val")

  printf "%s" "$(msg "Optional --thres_postfilter_std [0.004 or none]: " "Opzionale --thres_postfilter_std [0.004 o none]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--thres_postfilter_std "$val")

  printf "%s" "$(msg "Optional --postfilter_kernel [HxW or none, default 3x5]: " "Opzionale --postfilter_kernel [HxW o none, default 3x5]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--postfilter_kernel "$val")

  printf "%s" "$(msg "Optional --datasets [comma-separated, Enter for all]: " "Opzionale --datasets [separati da virgola, Invio per tutti]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--datasets "$val")

  printf "%s" "$(msg "Disable compression (--no-compress)? [y/N]: " "Disabilitare compressione (--no-compress)? [s/N]: ")"
  IFS= read -r val || true
  case "$val" in
    y|Y|yes|YES|s|S|si|SI) extra_args+=(--no-compress) ;;
  esac

  echo
  if _cli_run_postprocess_modis "$raw_file" "$raw_dir" ${extra_args[@]+"${extra_args[@]}"}; then
    TUI_CLI_MSG="✓ $(msg "postprocess_modis completed" "postprocess_modis completato")"
    TUI_CLI_MSG_KIND="ok"
  else
    TUI_CLI_MSG="× $(msg "postprocess_modis failed" "postprocess_modis fallito")"
    TUI_CLI_MSG_KIND="err"
  fi
  pause_prompt
}

_cli_tui_wizard_viirs() {
  _cli_tui_pick_output_nc "polymer.v4.postprocess_viirs" || return 0
  local raw_file="$_TUI_PICKED_NC"

  local raw_dir=""
  printf "%s" "$(msg "Output directory in /data/output/ [viirs_post]: " "Cartella output in /data/output/ [viirs_post]: ")"
  IFS= read -r raw_dir || true
  [ -z "$raw_dir" ] && raw_dir="viirs_post"

  local extra_args=() val=""
  printf "%s" "$(msg "Optional --thres_Rcloud [Enter to keep disabled]: " "Opzionale --thres_Rcloud [Invio per disabilitato]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--thres_Rcloud "$val")

  printf "%s" "$(msg "Optional --thres_Rnir [0.05]: " "Opzionale --thres_Rnir [0.05]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--thres_Rnir "$val")

  printf "%s" "$(msg "Optional --thres_Rgli [0.05]: " "Opzionale --thres_Rgli [0.05]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--thres_Rgli "$val")

  printf "%s" "$(msg "Optional --thres_Rcloud_std [0.012 or none]: " "Opzionale --thres_Rcloud_std [0.012 o none]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--thres_Rcloud_std "$val")

  printf "%s" "$(msg "Optional --datasets [comma-separated, Enter for all]: " "Opzionale --datasets [separati da virgola, Invio per tutti]: ")"
  IFS= read -r val || true
  [ -n "$val" ] && extra_args+=(--datasets "$val")

  printf "%s" "$(msg "Disable compression (--no-compress)? [y/N]: " "Disabilitare compressione (--no-compress)? [s/N]: ")"
  IFS= read -r val || true
  case "$val" in
    y|Y|yes|YES|s|S|si|SI) extra_args+=(--no-compress) ;;
  esac

  echo
  if _cli_run_postprocess_viirs "$raw_file" "$raw_dir" ${extra_args[@]+"${extra_args[@]}"}; then
    TUI_CLI_MSG="✓ $(msg "postprocess_viirs completed" "postprocess_viirs completato")"
    TUI_CLI_MSG_KIND="ok"
  else
    TUI_CLI_MSG="× $(msg "postprocess_viirs failed" "postprocess_viirs fallito")"
    TUI_CLI_MSG_KIND="err"
  fi
  pause_prompt
}

_cli_tui_wizard_shell() {
  echo "${C_BTEAL}$(msg "Interactive Polymer conda shell" "Shell interattiva ambiente conda Polymer")${C_RESET}"
  echo "${C_DIM}$(msg "Data mounts: /data/input, /data/output, /data/auxdata, /data/ancillary, /data/config" "Cartelle montate: /data/input, /data/output, /data/auxdata, /data/ancillary, /data/config")${C_RESET}"
  echo "${C_DIM}$(msg "Type 'exit' to return to the TUI." "Scrivi 'exit' per tornare alla TUI.")${C_RESET}"
  echo
  if _run_in_container micromamba run -n polymer bash; then
    TUI_CLI_MSG="$(msg "Returned from container shell" "Ritornato dalla shell del container")"
    TUI_CLI_MSG_KIND="info"
  else
    TUI_CLI_MSG="× $(msg "Container shell exited with error" "La shell del container e' terminata con errore")"
    TUI_CLI_MSG_KIND="err"
    pause_prompt
  fi
}

tui_cli_run_action() {
  local idx="$1"
  _tui_echo_on
  tput cnorm 2>/dev/null || printf '\033[?25h'
  printf '\033[2J\033[H'
  case "$idx" in
    0) _cli_tui_wizard_polymer ;;
    1) _cli_tui_wizard_polymer_v4 ;;
    2) _cli_tui_wizard_auxdata ;;
    3) _cli_tui_wizard_era5 ;;
    4) _cli_tui_wizard_olci ;;
    5) _cli_tui_wizard_modis ;;
    6) _cli_tui_wizard_viirs ;;
    7) _cli_tui_wizard_shell ;;
    8) return 1 ;;
  esac
  _tui_echo_off
  tput civis 2>/dev/null || printf '\033[?25l'
  printf '\033[2J\033[H'
  return 0
}

do_cli_tui() {
  local selected=0
  local count=9
  local need_draw=1
  TUI_CLI_MSG=""
  TUI_CLI_MSG_KIND="info"
  _tui_echo_off
  tput civis 2>/dev/null || printf '\033[?25l'
  printf '\033[2J\033[H'
  tui_collect_status

  while true; do
    if [ "$TUI_RESIZED" -eq 1 ]; then
      TUI_RESIZED=0
      printf '\033[2J\033[H'
      need_draw=1
    fi
    if [ "$need_draw" -eq 1 ]; then
      tui_cli_draw "$selected"
      need_draw=0
    fi

    _poll_web_requests

    local rc=0
    _tui_read_key || rc=$?
    if [ "$rc" -ne 0 ]; then
      if [ ! -t 0 ]; then
        break
      fi
      continue
    fi
    if [ "$TUI_KEY_TOKEN" = "IGNORE" ]; then
      continue
    fi
    need_draw=1

    case "$TUI_KEY_TOKEN" in
      UP|k|K) selected=$(( (selected - 1 + count) % count )) ;;
      DOWN|j|J) selected=$(( (selected + 1) % count )) ;;
      HOME) selected=0 ;;
      END) selected=$((count - 1)) ;;
      ENTER)
        if ! tui_cli_run_action "$selected"; then
          break
        fi
        tui_collect_status
        ;;
      1) selected=0; tui_cli_run_action 0 || true; tui_collect_status ;;
      2) selected=1; tui_cli_run_action 1 || true; tui_collect_status ;;
      3) selected=2; tui_cli_run_action 2 || true; tui_collect_status ;;
      4) selected=3; tui_cli_run_action 3 || true; tui_collect_status ;;
      5) selected=4; tui_cli_run_action 4 || true; tui_collect_status ;;
      6) selected=5; tui_cli_run_action 5 || true; tui_collect_status ;;
      7) selected=6; tui_cli_run_action 6 || true; tui_collect_status ;;
      8) selected=7; tui_cli_run_action 7 || true; tui_collect_status ;;
      ESC|b|B|q|Q) break ;;
      *) need_draw=0 ;;
    esac
  done
  _tui_echo_on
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

  _tui_echo_on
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
          TUI_MSG="× $(msg "Startup failed: option 6 (system check) helps find why" "Avvio fallito: la voce 6 (verifica sistema) aiuta a capire")"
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
        TUI_MSG="× $(msg "Restart failed: check that Docker Desktop is running" "Riavvio fallito: controlla che Docker Desktop sia acceso")"
        TUI_MSG_KIND="err"
        pause_prompt
      fi
      ;;
    2)
      if do_stop; then
        TUI_MSG="✓ $(msg "Container stopped" "Container fermato")"
        TUI_MSG_KIND="ok"
      else
        TUI_MSG="× $(msg "Stop failed: stop the polymer-gui container from Docker Desktop" "Arresto fallito: ferma il container polymer-gui da Docker Desktop")"
        TUI_MSG_KIND="err"
        pause_prompt
      fi
      ;;
    3)
      if do_start clean; then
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
      (trap - INT; TUI_ALT_SCREEN=0; do_logs) || true
      trap 'exit 130' INT
      TUI_MSG="$(msg "Returned from logs" "Ritornato dai log")"
      TUI_MSG_KIND="info"
      ;;
    5)
      if do_check; then
        TUI_MSG="✓ $(msg "Pre-flight system & disk check passed" "Verifica sistema e spazio disco superata")"
        TUI_MSG_KIND="ok"
      else
        TUI_MSG="! $(msg "System check reported items needing attention" "La verifica ha segnalato elementi da controllare")"
        TUI_MSG_KIND="err"
      fi
      pause_prompt
      tui_collect_status 1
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
      do_cli_tui
      TUI_MSG=""
      ;;
    10)
      if do_update --from-tui; then
        TUI_MSG="✓ $(msg "Update check finished" "Controllo aggiornamenti completato")"
        TUI_MSG_KIND="ok"
      else
        TUI_MSG="× $(msg "Update failed" "Aggiornamento fallito")"
        TUI_MSG_KIND="err"
      fi
      pause_prompt
      ;;
    11)
      exit 0
      ;;
  esac
  _tui_echo_off
  tput civis 2>/dev/null || printf '\033[?25l'
  printf '\033[2J\033[H'
}

do_tui() {
  if [ ! -t 0 ] || [ ! -t 1 ]; then
    do_start auto
    return
  fi

  local selected=0
  local count=12
  local need_draw=1
  local idle_ticks=0
  trap 'TUI_RESIZED=1' WINCH 2>/dev/null || true
  printf '\033]0;Polymer Docker v%s\007' "$VERSION" 2>/dev/null || true
  if [ "${TERM:-dumb}" != "dumb" ]; then
    local cur_lines=0 cur_cols=0
    cur_lines="$(tput lines 2>/dev/null || echo 0)"
    cur_cols="$(tput cols 2>/dev/null || echo 0)"
    if [ "$cur_lines" -gt 0 ] && [ "$cur_cols" -gt 0 ] 2>/dev/null; then
      local target_lines="$cur_lines" target_cols="$cur_cols"
      [ "$target_lines" -lt 35 ] && target_lines=35
      [ "$target_cols" -lt 76 ] && target_cols=76
      if [ "$target_lines" -ne "$cur_lines" ] || [ "$target_cols" -ne "$cur_cols" ]; then
        printf '\033[8;%d;%dt' "$target_lines" "$target_cols" 2>/dev/null || true
      fi
    fi
  fi
  printf '\033[?1049h' 2>/dev/null || true
  TUI_ALT_SCREEN=1
  _tui_echo_off
  tput civis 2>/dev/null || printf '\033[?25l'
  printf '\033[2J\033[H'
  tui_collect_status

  while true; do
    if [ "$TUI_RESIZED" -eq 1 ]; then
      TUI_RESIZED=0
      printf '\033[2J\033[H'
      need_draw=1
    fi
    if [ "$need_draw" -eq 1 ]; then
      tui_draw "$selected"
      need_draw=0
    fi

    _poll_web_requests

    local rc=0
    _tui_read_key || rc=$?
    if [ "$rc" -ne 0 ]; then
      # In Bash 3.2 (macOS), read -t timeout returns 1 (same as EOF); only break if stdin is closed.
      if [ ! -t 0 ]; then
        break
      fi
      idle_ticks=$((idle_ticks + 1))
      if [ "$idle_ticks" -ge 15 ]; then
        idle_ticks=0
        local prev_snap="${TUI_DOCKER_INSTALLED}:${TUI_DOCKER_OK}:${TUI_RUNNING}:${TUI_STATS}:${TUI_REBUILD_MODE}:${TUI_FREE_DISK_MB}:${TUI_UPDATE_AVAIL}"
        tui_collect_status
        local cur_snap="${TUI_DOCKER_INSTALLED}:${TUI_DOCKER_OK}:${TUI_RUNNING}:${TUI_STATS}:${TUI_REBUILD_MODE}:${TUI_FREE_DISK_MB}:${TUI_UPDATE_AVAIL}"
        if [ "$cur_snap" != "$prev_snap" ]; then
          need_draw=1
        fi
      fi
      continue
    fi
    idle_ticks=0
    if [ "$TUI_KEY_TOKEN" = "IGNORE" ] || [ "$TUI_KEY_TOKEN" = "ESC" ]; then
      continue
    fi
    need_draw=1

    case "$TUI_KEY_TOKEN" in
      UP|k|K) selected=$(( (selected - 1 + count) % count )) ;;
      DOWN|j|J) selected=$(( (selected + 1) % count )) ;;
      HOME) selected=0 ;;
      END) selected=$((count - 1)) ;;
      ENTER)
        tui_run_action "$selected"
        [ "$selected" -ne 8 ] && [ "$selected" -ne 5 ] && tui_collect_status
        ;;
      1) selected=0; tui_run_action 0; tui_collect_status ;;
      2) selected=1; tui_run_action 1; tui_collect_status ;;
      3) selected=2; tui_run_action 2; tui_collect_status ;;
      4) selected=3; tui_run_action 3; tui_collect_status ;;
      5) selected=4; tui_run_action 4; tui_collect_status ;;
      6) selected=5; tui_run_action 5 ;;
      7) selected=6; tui_run_action 6; tui_collect_status ;;
      8) selected=7; tui_run_action 7; tui_collect_status ;;
      9) selected=8; tui_run_action 8 ;;
      c|C) selected=9; tui_run_action 9; tui_collect_status ;;
      u|U) selected=10; tui_run_action 10; tui_collect_status ;;
      q|Q) exit 0 ;;
      *) need_draw=0 ;;
    esac
  done
}

# ------------------------------------------------------------------ Dispatch
CMD=""
CLI_SUB_ARGS=()
REBUILD_MODE_ARG="always"
while [ "$#" -gt 0 ]; do
  case "$1" in
    cli|--cli|update|--update|aggiorna)
      CMD="$1"
      shift
      CLI_SUB_ARGS=("$@")
      break
      ;;
    --no-cache)
      if [ "$CMD" = "rebuild" ] || [ "$CMD" = "--rebuild" ]; then
        REBUILD_MODE_ARG="nocache"
      else
        echo "${C_RED}$(msg "Unexpected argument:" "Argomento inatteso:") $1${C_RESET}"
        print_help
        exit 1
      fi
      ;;
    *)
      if [ -z "$CMD" ]; then
        CMD="$1"
      else
        echo "${C_RED}$(msg "Unexpected argument:" "Argomento inatteso:") $1${C_RESET}"
        print_help
        exit 1
      fi
      ;;
  esac
  shift
done

case "$CMD" in
  ""|tui|--tui)                 do_tui ;;
  start|--start|avvia)          do_start auto || { pause_prompt; exit 1; } ;;
  stop|--stop|ferma)            do_stop || { pause_prompt; exit 1; } ;;
  restart|--restart|riavvia)    do_restart || { pause_prompt; exit 1; } ;;
  rebuild|--rebuild)            do_start "$REBUILD_MODE_ARG" || { pause_prompt; exit 1; } ;;
  check|--check|doctor|verifica) do_check || exit 1 ;;
  status|--status|stato)        do_status ;;
  logs|--logs)                  do_logs ;;
  folders|--folders|cartelle)   do_pick_folders ;;
  update|--update|aggiorna)     do_update ${CLI_SUB_ARGS[@]+"${CLI_SUB_ARGS[@]}"} || { pause_prompt; exit 1; } ;;
  cli|--cli)                    do_cli ${CLI_SUB_ARGS[@]+"${CLI_SUB_ARGS[@]}"} || exit 1 ;;
  about|--about|crediti)        do_about ;;
  help|-h|--help)               print_help ;;
  *)
    echo "${C_RED}$(msg "Unknown command:" "Comando sconosciuto:")${C_RESET} $CMD"
    echo
    print_help
    exit 1
    ;;
esac
