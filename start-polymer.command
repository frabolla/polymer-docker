#!/usr/bin/env bash
# Interactive TUI & CLI launcher for Polymer Docker (macOS / Linux).
#
# Language detection: English by default; Italian automatically when the
# system locale is Italian. Language can be switched anytime inside the TUI.
#
# Usage:
#   ./start-polymer.command              Open interactive TUI (double-click friendly)
#   ./start-polymer.command start        Start Docker Desktop (if needed), container & browser
#   ./start-polymer.command stop         Stop container
#   ./start-polymer.command restart      Restart container & open browser
#   ./start-polymer.command rebuild      Rebuild Docker image & start
#   ./start-polymer.command status       Show live container status & RAM/CPU
#   ./start-polymer.command logs         Follow container logs
#   ./start-polymer.command folders      Pick Input/Output folders (macOS Finder)
#   ./start-polymer.command help         Show help
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_ROOT"

URL="http://localhost:8501"
CONTAINER="polymer-gui"
BASE_IMAGE="mambaorg/micromamba:1.5-jammy"
VERSION="$(cat "$REPO_ROOT/VERSION" 2>/dev/null | tr -d '[:space:]' || echo "dev")"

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
  if [ "$(uname -s)" = "Darwin" ] && command -v defaults >/dev/null 2>&1; then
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
${C_BTEAL}◈ Polymer Docker Launcher${C_RESET} ${C_DIM}(v${VERSION})${C_RESET}

${C_BOLD}Uso:${C_RESET}
  ./${me} [comando]

${C_BOLD}Comandi:${C_RESET}
  ${C_TEAL}start${C_RESET}   | avvia    Avvia Docker Desktop (se chiuso), avvia Polymer e apre il browser
  ${C_TEAL}stop${C_RESET}    | ferma    Ferma il container Polymer
  ${C_TEAL}restart${C_RESET} | riavvia  Riavvia il container Polymer
  ${C_TEAL}rebuild${C_RESET}            Ricostruisce l'immagine Docker e riavvia
  ${C_TEAL}status${C_RESET}  | stato    Mostra stato del container e uso RAM/CPU
  ${C_TEAL}logs${C_RESET}               Mostra i log del container in tempo reale
  ${C_TEAL}folders${C_RESET} | cartelle Sceglie le cartelle Input/Output con il Finder (macOS)
  ${C_TEAL}tui${C_RESET}                Apre il pannello interattivo (predefinito senza argomenti)
  ${C_TEAL}help${C_RESET}    | -h       Mostra questo aiuto
EOF
  else
    cat <<EOF
${C_BTEAL}◈ Polymer Docker Launcher${C_RESET} ${C_DIM}(v${VERSION})${C_RESET}

${C_BOLD}Usage:${C_RESET}
  ./${me} [command]

${C_BOLD}Commands:${C_RESET}
  ${C_TEAL}start${C_RESET}              Start Docker Desktop (if stopped), start Polymer & open browser
  ${C_TEAL}stop${C_RESET}               Stop the Polymer container
  ${C_TEAL}restart${C_RESET}            Restart the Polymer container
  ${C_TEAL}rebuild${C_RESET}            Rebuild the Docker image and restart
  ${C_TEAL}status${C_RESET}             Show container status and live RAM/CPU usage
  ${C_TEAL}logs${C_RESET}               Follow container logs in real time
  ${C_TEAL}folders${C_RESET}            Choose Input/Output folders via Finder (macOS)
  ${C_TEAL}tui${C_RESET}                Open interactive TUI (default with no arguments)
  ${C_TEAL}help${C_RESET}    | -h       Show this help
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
docker_installed() { command -v docker >/dev/null 2>&1; }
docker_ready()     { docker info >/dev/null 2>&1; }
container_running() {
  docker_ready && [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null || echo false)" = "true" ]
}

ensure_docker() {
  if ! docker_installed; then
    echo "${C_RED}× $(msg "Docker is not installed." "Docker non e' installato.")${C_RESET}"
    echo "  $(msg "Download Docker Desktop:" "Scarica Docker Desktop:") https://www.docker.com/products/docker-desktop/"
    return 1
  fi

  if ! docker_ready; then
    if [ "$(uname -s)" = "Darwin" ] && [ -d "/Applications/Docker.app" ]; then
      echo "${C_TEAL}▸ $(msg "Starting Docker Desktop automatically..." "Avvio automatico di Docker Desktop...")${C_RESET}"
      open -a "Docker"
      local spin=('⠋' '⠙' '⠹' '⠸' '⠼' '⠴' '⠦' '⠧' '⠇' '⠏')
      local i=0
      local wait_txt
      wait_txt="$(msg "Waiting for Docker engine..." "Attesa avvio motore Docker...")"
      for _ in $(seq 1 90); do
        if docker_ready; then
          printf "\r${C_GREEN}✓ %s              ${C_RESET}\n" "$(msg "Docker Desktop is ready." "Docker Desktop pronto.")"
          return 0
        fi
        printf "\r${C_TEAL}%s${C_RESET} %s" "${spin[$((i % 10))]}" "$wait_txt"
        i=$((i + 1))
        sleep 1
      done
      echo
      echo "${C_RED}× $(msg "Docker Desktop did not start in time." "Docker Desktop non si e' avviato in tempo.")${C_RESET}"
      return 1
    else
      echo "${C_RED}× $(msg "Docker daemon is not running. Start Docker Desktop and retry." "Il demone Docker non e' attivo. Avvia Docker Desktop e riprova.")${C_RESET}"
      return 1
    fi
  fi
  return 0
}

setup_compose_env() {
  mkdir -p data/input data/output data/auxdata/static data/auxdata/gsw \
           data/auxdata/masks data/ancillary/METEO data/ancillary/ERA5 data/config

  export POLYMER_HOST_DIR="$REPO_ROOT/data"
  if [ "$(uname -s)" = "Linux" ]; then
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
  if command -v open >/dev/null 2>&1; then
    open "$URL"
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL" >/dev/null 2>&1 &
  fi
}

wait_healthy() {
  local spin=('⠋' '⠙' '⠹' '⠸' '⠼' '⠴' '⠦' '⠧' '⠇' '⠏')
  local i=0
  local wait_txt
  wait_txt="$(msg "Waiting for web interface..." "Attesa interfaccia web...")"
  for _ in $(seq 1 60); do
    if curl -sf "$URL/api/health" >/dev/null 2>&1; then
      printf "\r${C_GREEN}✓ %s %s          ${C_RESET}\n" "$(msg "Web interface ready at" "Interfaccia web pronta su")" "$URL"
      return 0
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

  wait_healthy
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

do_restart() {
  ensure_docker || return 1
  setup_compose_env
  echo "${C_TEAL}▸ $(msg "Restarting Polymer container..." "Riavvio container Polymer...")${C_RESET}"
  if container_running; then
    docker compose "${COMPOSE_ARGS[@]}" restart
  else
    docker compose "${COMPOSE_ARGS[@]}" up -d
  fi
  wait_healthy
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

do_pick_folders() {
  if [ "$(uname -s)" != "Darwin" ] || ! command -v osascript >/dev/null 2>&1; then
    echo "${C_YELLOW}! $(msg "Native Finder picker is available on macOS only." "Il selettore Finder e' disponibile solo su macOS.")${C_RESET}"
    echo "  $(msg "Use 'Select folder' in the web UI or edit data/config/dirs.env." "Usa 'Seleziona cartella' nella web UI o modifica data/config/dirs.env.")"
    return 1
  fi

  local in_prompt out_prompt
  in_prompt="$(msg "Choose Polymer INPUT folder (Level-1 products)" "Scegli la cartella di INPUT per Polymer (prodotti Level-1)")"
  out_prompt="$(msg "Choose Polymer OUTPUT folder (Level-2 results)" "Scegli la cartella di OUTPUT per Polymer (risultati Level-2)")"

  echo "${C_TEAL}▸ ${in_prompt}...${C_RESET}"
  local in_dir=""
  in_dir="$(osascript -e "POSIX path of (choose folder with prompt \"${in_prompt}\")" 2>/dev/null || true)"
  in_dir="${in_dir%/}"
  if [ -z "$in_dir" ]; then
    echo "${C_DIM}$(msg "Cancelled." "Selezione annullata.")${C_RESET}"
    return 1
  fi

  echo "${C_TEAL}▸ ${out_prompt}...${C_RESET}"
  local out_dir=""
  out_dir="$(osascript -e "POSIX path of (choose folder with prompt \"${out_prompt}\")" 2>/dev/null || true)"
  out_dir="${out_dir%/}"
  if [ -z "$out_dir" ]; then
    echo "${C_DIM}$(msg "Cancelled." "Selezione annullata.")${C_RESET}"
    return 1
  fi

  mkdir -p data/config
  cat > data/config/dirs.env <<EOF
# Written by start-polymer.command (Finder picker). Delete to restore defaults.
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
    wait_healthy
  fi
  return 0
}

# ------------------------------------------------------------------ Interactive TUI
TUI_MSG=""
TUI_MSG_KIND="info"

tui_collect_status() {
  TUI_DOCKER_OK=0
  TUI_RUNNING=0
  TUI_STATS=""
  if docker_installed && docker_ready; then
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
  len="$(printf '%s' "$text" | LC_ALL=en_US.UTF-8 wc -m | tr -d ' ')"
  if [ "$len" -gt "$width" ]; then
    text="${text:0:$width}"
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
  local w=58
  local bar
  bar="$(printf '─%.0s' $(seq 1 "$w"))"

  clear 2>/dev/null || printf '\033[2J\033[H'

  local subtitle
  subtitle="$(msg "v${VERSION} · Atmospheric corrector" "v${VERSION} · Correttore atmosferico")"
  local lbl_res
  lbl_res="$(msg "Resources     " "Risorse       ")"

  printf "%s╭%s╮%s\n" "$C_TEAL" "$bar" "$C_RESET"
  printf "%s│%s  %sPOLYMER%s  %s%s%s%s│%s\n" \
    "$C_TEAL" "$C_RESET" "$C_BTEAL" "$C_RESET" "$C_DIM" \
    "$(_pad_right "$subtitle" 47)" "$C_RESET" "$C_TEAL" "$C_RESET"
  printf "%s├%s┤%s\n" "$C_TEAL" "$bar" "$C_RESET"

  if [ "$TUI_DOCKER_OK" -eq 1 ]; then
    printf "%s│%s  Docker Desktop : %s%s%s%s│%s\n" \
      "$C_TEAL" "$C_RESET" "$C_GREEN" "$(_pad_right "$(msg "● Running" "● Attivo")" 39)" "$C_RESET" "$C_TEAL" "$C_RESET"
  else
    printf "%s│%s  Docker Desktop : %s%s%s%s│%s\n" \
      "$C_TEAL" "$C_RESET" "$C_YELLOW" "$(_pad_right "$(msg "○ Stopped (auto-starts on Start)" "○ Fermo (avvio auto su Start)")" 39)" "$C_RESET" "$C_TEAL" "$C_RESET"
  fi

  if [ "$TUI_RUNNING" -eq 1 ]; then
    printf "%s│%s  Container      : %s%s%s%s│%s\n" \
      "$C_TEAL" "$C_RESET" "$C_GREEN" "$(_pad_right "$(msg "● RUNNING" "● IN ESECUZIONE")" 39)" "$C_RESET" "$C_TEAL" "$C_RESET"
    printf "%s│%s  Web UI         : %s%s%s%s│%s\n" \
      "$C_TEAL" "$C_RESET" "$C_BTEAL" "$(_pad_right "$URL" 39)" "$C_RESET" "$C_TEAL" "$C_RESET"
    if [ -n "$TUI_STATS" ]; then
      printf "%s│%s  %s : %s%s%s%s│%s\n" \
        "$C_TEAL" "$C_RESET" "$lbl_res" "$C_DIM" "$(_pad_right "${TUI_STATS:0:39}" 39)" "$C_RESET" "$C_TEAL" "$C_RESET"
    fi
  else
    printf "%s│%s  Container      : %s%s%s%s│%s\n" \
      "$C_TEAL" "$C_RESET" "$C_DIM" "$(_pad_right "$(msg "○ STOPPED" "○ FERMO")" 39)" "$C_RESET" "$C_TEAL" "$C_RESET"
    printf "%s│%s  Web UI         : %s%s%s%s│%s\n" \
      "$C_TEAL" "$C_RESET" "$C_DIM" "$(_pad_right "$URL (offline)" 39)" "$C_RESET" "$C_TEAL" "$C_RESET"
  fi

  printf "%s├%s┤%s\n" "$C_TEAL" "$bar" "$C_RESET"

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
    "4  $(msg "Rebuild image and start" "Rebuild immagine e avvia")"
    "5  $(msg "Live container logs" "Log in tempo reale")"
    "6  $(msg "Refresh status / RAM" "Aggiorna stato / RAM")"
    "7  $(msg "Select Input/Output folders (Finder)" "Scegli cartelle Input/Output (Finder)")"
    "8  $lang_label"
    "q  $(msg "Quit" "Esci")"
  )

  local idx=0
  for item in "${items[@]}"; do
    if [ "$idx" -eq "$selected" ]; then
      printf "%s│%s %s ▸ %s %s%s│%s\n" \
        "$C_TEAL" "$C_RESET" "$C_SEL" "$(_pad_right "$item" 53)" "$C_RESET" "$C_TEAL" "$C_RESET"
    else
      printf "%s│%s    %s%s│%s\n" \
        "$C_TEAL" "$C_RESET" "$(_pad_right "$item" 54)" "$C_TEAL" "$C_RESET"
    fi
    idx=$((idx + 1))
  done

  printf "%s╰%s╯%s\n" "$C_TEAL" "$bar" "$C_RESET"

  if [ -n "$TUI_MSG" ]; then
    local mc="$C_TEAL"
    [ "$TUI_MSG_KIND" = "ok" ] && mc="$C_GREEN"
    [ "$TUI_MSG_KIND" = "err" ] && mc="$C_RED"
    printf "  %s%s%s\n" "$mc" "$TUI_MSG" "$C_RESET"
  else
    echo
  fi
  printf "  %s%s%s\n" "$C_DIM" \
    "$(msg "↑/↓ Move  •  Enter Run  •  1-8 Shortcut  •  q Quit" "↑/↓ Muovi  •  Invio Esegui  •  1-8 Tasto rapido  •  q Esci")" \
    "$C_RESET"
}

tui_run_action() {
  local idx="$1"
  # Fast toggle language without clearing/exiting raw UI flow
  if [ "$idx" -eq 7 ]; then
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
  echo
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
      (trap 'exit 0' INT; do_logs) || true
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
      fi
      ;;
    8)
      exit 0
      ;;
  esac
  tput civis 2>/dev/null || printf '\033[?25l'
}

do_tui() {
  if [ ! -t 0 ] || [ ! -t 1 ]; then
    do_start auto
    return
  fi

  local selected=0
  local count=9
  tput civis 2>/dev/null || printf '\033[?25l'
  tui_collect_status

  while true; do
    tui_draw "$selected"

    local key=""
    IFS= read -r -s -n 1 key || break

    if [ "$key" = $'\x1b' ]; then
      local seq=""
      IFS= read -r -s -n 2 -t 1 seq || true
      case "$seq" in
        "[A") selected=$(( (selected - 1 + count) % count )) ;;
        "[B") selected=$(( (selected + 1) % count )) ;;
      esac
    elif [ "$key" = "" ] || [ "$key" = $'\n' ] || [ "$key" = $'\r' ]; then
      tui_run_action "$selected"
      [ "$selected" -ne 7 ] && tui_collect_status
    else
      case "$key" in
        1) selected=0; tui_run_action 0; tui_collect_status ;;
        2) selected=1; tui_run_action 1; tui_collect_status ;;
        3) selected=2; tui_run_action 2; tui_collect_status ;;
        4) selected=3; tui_run_action 3; tui_collect_status ;;
        5) selected=4; tui_run_action 4; tui_collect_status ;;
        6) selected=5; tui_run_action 5; tui_collect_status ;;
        7) selected=6; tui_run_action 6; tui_collect_status ;;
        8) selected=7; tui_run_action 7 ;;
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
  help|-h|--help)               print_help ;;
  *)
    echo "${C_RED}$(msg "Unknown command:" "Comando sconosciuto:")${C_RESET} $CMD"
    echo
    print_help
    exit 1
    ;;
esac
