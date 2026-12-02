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
DEST="${POLYMER_INSTALL_DIR:-$HOME/polymer-docker}"

OS_NAME="$(uname -s)"
ARCH_RAW="$(uname -m)"
if [ "$OS_NAME" = "Darwin" ] && [ "$ARCH_RAW" = "x86_64" ] && command -v sysctl >/dev/null 2>&1; then
  if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" = "1" ]; then
    ARCH_RAW="arm64"
  fi
fi
case "$ARCH_RAW" in
  arm64|aarch64) ARCH="arm64" ;;
  *) ARCH="amd64" ;;
esac

echo "======================================================"
echo "  Polymer Docker — Installer"
echo "  Fork of original Polymer by HYGEOS (github.com/hygeos/polymer)"
echo "  Detected: $OS_NAME / $ARCH"
echo "  Folder  : $DEST"
echo "======================================================"
echo

if [ -d "$DEST" ] && [ -f "$DEST/docker/docker-compose.yml" ]; then
  echo "==> Existing installation found in $DEST"
  if [ -d "$DEST/.git" ] && command -v git >/dev/null 2>&1; then
    echo "==> Updating via git pull..."
    git -C "$DEST" pull --ff-only || true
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
    git clone "$REPO_URL" "$DEST"
  else
    echo "==> Downloading repository archive..."
    TMP_WORK="$(mktemp -d "${TMPDIR:-/tmp}/polymer-install.XXXXXX")"
    TMP_ZIP="$TMP_WORK/polymer-repo.zip"
    TMP_DIR="$TMP_WORK/extract"
    mkdir -p "$TMP_DIR"
    if command -v curl >/dev/null 2>&1; then
      curl -fL --progress-bar "$ZIP_URL" -o "$TMP_ZIP"
    elif command -v wget >/dev/null 2>&1; then
      wget -O "$TMP_ZIP" "$ZIP_URL"
    else
      echo "ERROR: curl or wget is required." >&2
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
      rm -rf "$TMP_WORK"
      exit 1
    fi

    mkdir -p "$(dirname "$DEST")"
    mv "$TMP_DIR"/polymer-docker-* "$DEST"
    rm -rf "$TMP_WORK"
  fi
fi

if [ "$OS_NAME" = "Darwin" ] && command -v xattr >/dev/null 2>&1; then
  xattr -dr com.apple.quarantine "$DEST" 2>/dev/null || true
fi
chmod +x "$DEST/start-polymer.command" "$DEST/docker/launchers/Start-Polymer-macOS-Linux.command" "$DEST/docker/entrypoint.sh"

cd "$DEST"
if [ -r /dev/tty ]; then
  exec ./start-polymer.command start </dev/tty
else
  exec ./start-polymer.command start
fi
