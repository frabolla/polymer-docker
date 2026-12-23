#!/usr/bin/env bash
# Old launcher name, kept for one release so that updates from 0.4.x and existing
# shortcuts keep working. Use start-polymer-macOS-Linux.command.
exec bash "$(cd "$(dirname "$0")" && pwd)/start-polymer-macOS-Linux.command" "$@"
