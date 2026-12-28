#!/usr/bin/env bash
# One-shot cross-platform installer & launcher for Polymer Docker (macOS & Linux).
# Automatically detects OS (macOS / Linux) and CPU architecture (arm64 / amd64),
# downloads the repository, unlocks permissions, installs Docker Desktop if needed
# (or guides installation), and launches Polymer.
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-macOS-Linux.sh | bash
set -euo pipefail

REPO_URL="https://github.com/frabolla/polymer-docker.git"
ZIP_URL="https://github.com/frabolla/polymer-docker/archive/refs/heads/master.zip"
DEST="${POLYMER_INSTALL_DIR:-${HOME:-.}/polymer-docker}"
while [ "${#DEST}" -gt 1 ] && [ "${DEST%/}" != "$DEST" ]; do DEST="${DEST%/}"; done
TMP_WORK=""
STAGE=""
# Nothing half-downloaded stays behind, also after an error or Ctrl+C.
_cleanup() { rm -rf ${TMP_WORK:+"$TMP_WORK"} ${STAGE:+"$STAGE"} 2>/dev/null || true; }
trap _cleanup EXIT
if [ -e "$DEST" ] && [ ! -d "$DEST" ]; then
  echo "ERROR: $DEST exists and is not a folder. Set POLYMER_INSTALL_DIR to another path." >&2
  echo "       Or move that file elsewhere and run the installer again." >&2
  exit 1
fi

OS_NAME="$(uname -s)"
ARCH_RAW="$(uname -m)"
if [ "$OS_NAME" = "Darwin" ] && [ "$ARCH_RAW" = "x86_64" ]; then
  SYSCTL_BIN=""
  if command -v sysctl >/dev/null 2>&1; then
    SYSCTL_BIN="sysctl"
  elif [ -x /usr/sbin/sysctl ]; then
    SYSCTL_BIN="/usr/sbin/sysctl"
  fi
  if [ -n "$SYSCTL_BIN" ] && [ "$("$SYSCTL_BIN" -n hw.optional.arm64 2>/dev/null || echo 0)" = "1" ]; then
    ARCH_RAW="arm64"
  fi
fi
case "$ARCH_RAW" in
  arm64|aarch64) ARCH="arm64" ;;
  x86_64|amd64) ARCH="amd64" ;;
  *)
    echo "! Unrecognised processor type '$ARCH_RAW': assuming amd64 (x86_64)." >&2
    ARCH="amd64"
    ;;
esac

echo "======================================================"
echo "  Polymer Docker — Installer"
echo "  Fork of original Polymer by HYGEOS (github.com/hygeos/polymer)"
echo "  Detected: $OS_NAME / $ARCH"
echo "  Folder  : $DEST"
echo "======================================================"
echo

# Pre-flight disk space check before downloading repository / building Docker image (~8.5 GB needed on first install).
_check_install_disk_space() {
  local probe_dir="$DEST"
  while [ ! -e "$probe_dir" ] && [ "$probe_dir" != "/" ] && [ "$probe_dir" != "." ]; do
    probe_dir="$(dirname "$probe_dir")"
  done
  [ -e "$probe_dir" ] || return 0
  local free_kb=""
  free_kb="$(df -Pk "$probe_dir" 2>/dev/null | awk 'NR==2 {for (i = 2; i <= NF; i++) if ($i ~ /^[0-9]+%$/) {print $(i - 1); exit}}' || true)"
  case "$free_kb" in
    ''|*[!0-9]*) return 0 ;;
  esac
  local free_mb=$((free_kb / 1024))
  local req_mb=8704
  if [ -d "$DEST" ] && [ -f "$DEST/docker/docker-compose.yml" ]; then
    req_mb=2048
  fi
  local free_gb req_gb
  free_gb="$(awk -v m="$free_mb" 'BEGIN { printf "%.1f", m / 1024.0 }')"
  req_gb="$(awk -v m="$req_mb" 'BEGIN { printf "%.1f", m / 1024.0 }')"
  if [ "$free_mb" -lt "$req_mb" ]; then
    echo "ERROR: Insufficient free disk space on $probe_dir: ${free_gb} GB available, at least ${req_gb} GB required." >&2
    echo "       Free disk space before installing Polymer Docker (or set POLYMER_IGNORE_REQS=1 to bypass)." >&2
    if [ "${POLYMER_IGNORE_REQS:-0}" = "1" ]; then
      return 0
    fi
    if (: </dev/tty) 2>/dev/null; then
      printf "Continue installation anyway? [y/N]: "
      local ans=""
      IFS= read -r ans </dev/tty || true
      case "$ans" in
        y|Y|yes|YES|s|S|si|SI) return 0 ;;
      esac
    fi
    exit 1
  fi
  echo "==> Disk space check OK: ${free_gb} GB available (>= ${req_gb} GB required)"
}
_check_install_disk_space

if [ -d "$DEST" ] && [ -f "$DEST/docker/docker-compose.yml" ]; then
  echo "==> Existing installation found in $DEST"
  if [ -d "$DEST/.git" ] && command -v git >/dev/null 2>&1; then
    echo "==> Updating via git pull..."
    if ! git -C "$DEST" pull --ff-only; then
      echo "WARNING: the update failed; continuing with the installed version." >&2
      echo "         What to do: check the internet connection. If git reports local changes, save or undo them, then run the installer again." >&2
    fi
  fi
else
  if [ -d "$DEST" ]; then
    if [ -z "$(ls -A "$DEST" 2>/dev/null)" ]; then
      rmdir "$DEST"
    else
      echo "ERROR: $DEST already exists and is not a Polymer Docker installation." >&2
      echo "       Remove/rename it or set POLYMER_INSTALL_DIR to another path." >&2
      exit 1
    fi
  fi
  if command -v git >/dev/null 2>&1; then
    echo "==> Cloning repository..."
    mkdir -p "$(dirname "$DEST")"
    STAGE="${DEST}.tmp.$$"
    if ! git clone "$REPO_URL" "$STAGE"; then
      echo "ERROR: the download from GitHub failed (git clone)." >&2
      echo "       Check the internet connection (and any proxy, VPN or firewall), then run the installer again." >&2
      exit 1
    fi
    mv "$STAGE" "$DEST"
  else
    echo "==> Downloading repository archive..."
    _download_failed() {
      echo "ERROR: the download from GitHub failed." >&2
      echo "       Check the internet connection (and any proxy, VPN or firewall), then run the installer again." >&2
      exit 1
    }
    TMP_WORK="$(mktemp -d "${TMPDIR:-/tmp}/polymer-install.XXXXXX")"
    TMP_ZIP="$TMP_WORK/polymer-repo.zip"
    TMP_DIR="$TMP_WORK/extract"
    mkdir -p "$TMP_DIR"
    if command -v curl >/dev/null 2>&1; then
      curl -fL --progress-bar "$ZIP_URL" -o "$TMP_ZIP" || _download_failed
    elif command -v wget >/dev/null 2>&1; then
      wget -O "$TMP_ZIP" "$ZIP_URL" || _download_failed
    else
      echo "ERROR: curl or wget is required." >&2
      echo "       Install one of them (or git) with your package manager, then run the installer again." >&2
      rm -rf "$TMP_WORK"
      exit 1
    fi

    if command -v unzip >/dev/null 2>&1; then
      unzip -q "$TMP_ZIP" -d "$TMP_DIR"
    elif command -v ditto >/dev/null 2>&1; then
      ditto -xk "$TMP_ZIP" "$TMP_DIR"
    elif command -v python3 >/dev/null 2>&1; then
      python3 -m zipfile -e "$TMP_ZIP" "$TMP_DIR"
    else
      echo "ERROR: unzip, ditto, or python3 is required to extract the archive." >&2
      echo "       Install unzip (or git) with your package manager, then run the installer again." >&2
      rm -rf "$TMP_WORK"
      exit 1
    fi

    mkdir -p "$(dirname "$DEST")"
    # Move next to the destination first, so that a partial copy is never used.
    SRC=""
    for candidate in "$TMP_DIR"/*; do
      if [ -f "$candidate/docker/docker-compose.yml" ]; then SRC="$candidate"; break; fi
    done
    if [ -z "$SRC" ]; then
      echo "ERROR: the downloaded archive is incomplete." >&2
      echo "       Check the internet connection and the free disk space, then run the installer again." >&2
      exit 1
    fi
    STAGE="${DEST}.tmp.$$"
    mv "$SRC" "$STAGE"
    mv "$STAGE" "$DEST"
  fi
fi

if [ "$OS_NAME" = "Darwin" ] && command -v xattr >/dev/null 2>&1; then
  xattr -dr com.apple.quarantine "$DEST" 2>/dev/null || true
fi
chmod +x "$DEST/start-polymer-macOS-Linux.command" "$DEST/docker/launchers/Start-Polymer-macOS-Linux.command" "$DEST/docker/entrypoint.sh"

_cleanup  # "exec" below does not run the exit trap
cd "$DEST"
if (: </dev/tty) 2>/dev/null; then
  exec ./start-polymer-macOS-Linux.command start </dev/tty
else
  exec ./start-polymer-macOS-Linux.command start
fi
