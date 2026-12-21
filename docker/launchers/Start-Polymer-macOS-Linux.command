#!/usr/bin/env bash
# Double-click to open the Polymer Docker interactive TUI (macOS / Linux).
#
# macOS, one-time unlock for a launcher taken from a downloaded ZIP (Gatekeeper
# quarantines it and drops its +x flag). In Terminal, once:
#   xattr -dr com.apple.quarantine  <project folder>
#   chmod +x  <project folder>/start-polymer-macOS-Linux.command  <project folder>/docker/launchers/Start-Polymer-macOS-Linux.command
# Then double-click. If still blocked: right-click > Open > Open, or
# System Settings > Privacy & Security > Open Anyway. Not needed with `git clone`.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
exec "$REPO_ROOT/start-polymer-macOS-Linux.command" "$@"
