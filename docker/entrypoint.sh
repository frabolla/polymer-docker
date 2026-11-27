#!/usr/bin/env bash
# Container startup: prepare the data folders, link the credentials and launch
# the lightweight Polymer web interface (FastAPI + Uvicorn).
set -euo pipefail

echo "==> Preparing data folders in /data ..."
# METEO holds NASA GEOS-5 files (Ancillary_NASA); ERA5 holds Copernicus files
# (Ancillary_ERA5); gsw holds Global Surface Water tiles.
mkdir -p /data/input /data/output /data/auxdata/static /data/auxdata/gsw \
         /data/auxdata/masks /data/config /data/ancillary \
         /data/ancillary/METEO /data/ancillary/ERA5 || true
chmod 700 /data/config 2>/dev/null || true

# Credentials (.netrc for NASA Earthdata, .cdsapirc for Copernicus CDS) are saved
# by the interface into /data/config and must be visible from $HOME.
export HOME=/data/config
for f in .netrc .cdsapirc; do
    if [ -f "/data/config/$f" ]; then
        chmod 600 "/data/config/$f" || true
        echo "==> Found credentials: $f"
    fi
done

# Make sure the Cython modules were compiled into the image.
if ! micromamba run -n polymer python -c "import polymer.polymer_main" 2>/dev/null; then
    echo "ERROR: Polymer's compiled modules are not available." >&2
    echo "       Rebuild the image with:  docker compose build --no-cache" >&2
    exit 1
fi

# On Linux hosts the launcher passes the host user's ids (POLYMER_UID/GID): the
# interface and the jobs then run as that user, so the files they create in
# data/ belong to it (not root) and a compromised app cannot act as root.
# Docker Desktop (macOS / Windows) maps file ownership itself; nothing is passed
# there and the app keeps running as root, as before.
RUN_AS=()
if [ "$(id -u)" = "0" ] && [ -n "${POLYMER_UID:-}" ] && [ "${POLYMER_UID}" != "0" ]; then
    uid="$POLYMER_UID"
    gid="${POLYMER_GID:-$POLYMER_UID}"
    case "$uid:$gid" in
        *[!0-9:]*)
            echo "WARNING: ignoring non-numeric POLYMER_UID/POLYMER_GID ($uid:$gid)" >&2
            ;;
        *)
            # Hand over what the folders above or older (root) versions created.
            find /data -uid 0 -exec chown -h "$uid:$gid" {} + 2>/dev/null || true
            RUN_AS=(setpriv --reuid="$uid" --regid="$gid" --clear-groups --)
            echo "==> Running as host user $uid:$gid"
            ;;
    esac
fi

cd /app

echo "==> Interface available at http://localhost:8501"
exec "${RUN_AS[@]}" micromamba run -n polymer uvicorn server:app \
    --host 0.0.0.0 \
    --port 8501 \
    --workers 1 \
    --log-level warning
