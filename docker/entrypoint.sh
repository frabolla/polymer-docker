#!/usr/bin/env bash
# Container startup: prepare the data folders, link the credentials and launch
# the lightweight Polymer web interface (FastAPI + Uvicorn).
set -euo pipefail

# "--exec <command...>": prepare folders, DNS and user exactly as for the web
# interface, then run one command (used by the launcher's "cli"). The setup
# messages go to stderr so that the command's own output stays clean.
EXEC_MODE=0
if [ "${1:-}" = "--exec" ]; then
    shift
    EXEC_MODE=1
    exec 3>&1 1>&2
fi

# Plain Python of the environment, for the small start-up helpers: activating the
# environment each time (micromamba run) would slow the start down.
PY="${MAMBA_ROOT_PREFIX:-/opt/conda}/envs/polymer/bin/python"

echo "==> Preparing data folders in /data ..."
# METEO holds NASA GEOS-5 files (Ancillary_NASA); ERA5 holds Copernicus files
# (Ancillary_ERA5); gsw holds Global Surface Water tiles.
mkdir -p /data/input /data/output /data/auxdata/static /data/auxdata/gsw \
         /data/auxdata/masks /data/config /data/ancillary \
         /data/ancillary/METEO /data/ancillary/ERA5 || true
chmod 700 /data/config 2>/dev/null || true

# Bundled tables that eotools would otherwise try to download from dead URLs
# (docker/auxdata/README.md). Never overwrite a file the user already has.
if [ -d /opt/polymer-seed/auxdata ]; then
    for src in /opt/polymer-seed/auxdata/*/*; do
        [ -f "$src" ] || continue
        case "$src" in *.md) continue ;; esac
        sub="$(basename "$(dirname "$src")")"
        dest="/data/auxdata/static/$sub/$(basename "$src")"
        if [ ! -e "$dest" ]; then
            mkdir -p "$(dirname "$dest")" && cp "$src" "$dest" \
                && echo "==> Installed bundled auxiliary table: $sub/$(basename "$src")" || true
        fi
    done
fi

# Credentials (.earthdata.enc / legacy .netrc for NASA Earthdata, .cds.enc / legacy
# .cdsapirc for Copernicus CDS) live in /data/config; the encryption key lives
# inside the Docker-only polymer_secrets volume at /etc/polymer-secrets.
export HOME=/data/config
mkdir -p /etc/polymer-secrets || true
chmod 700 /etc/polymer-secrets 2>/dev/null || true
if [ ! -f /etc/polymer-secrets/cred.key ]; then
    "$PY" -c "import os, secrets; fd=os.open('/etc/polymer-secrets/cred.key', os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600); os.write(fd, secrets.token_hex(32).encode()); os.close(fd)" 2>/dev/null || true
fi
chmod 600 /etc/polymer-secrets/cred.key 2>/dev/null || true

# Temporary plain-text credential folders left behind by a killed job.
rm -rf /tmp/polymer_edl_* 2>/dev/null || true

for f in .earthdata.enc .netrc .cds.enc .cdsapirc; do
    if [ -f "/data/config/$f" ]; then
        chmod 600 "/data/config/$f" || true
        echo "==> Found credentials: $f"
    fi
done

# Make sure the Cython modules were compiled into the image.
if [ "$EXEC_MODE" = "0" ] && ! "$PY" -c "import polymer.polymer_main" 2>/dev/null; then
    echo "ERROR: Polymer's compiled modules are not available." >&2
    echo "       Rebuild the image with:  docker compose build --no-cache" >&2
    exit 1
fi

# Check container/Docker RAM and /data free space at startup so users see
# clear diagnostics in container logs even when starting without the TUI.
_mem_total_mb="$(awk '/^MemTotal:/ {print int($2/1024)}' /proc/meminfo 2>/dev/null || echo 0)"
for _cg_max in /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory/memory.limit_in_bytes; do
    if [ -r "$_cg_max" ]; then
        _raw_max="$(tr -d '[:space:]' < "$_cg_max" 2>/dev/null || true)"
        case "$_raw_max" in
            ''|*[!0-9]*) ;;
            *)
                _lim_mb=$((_raw_max / 1048576))
                if [ "$_lim_mb" -ge 64 ] && { [ "$_mem_total_mb" -eq 0 ] || [ "$_lim_mb" -lt "$_mem_total_mb" ]; }; then
                    _mem_total_mb="$_lim_mb"
                fi
                break
                ;;
        esac
    fi
done
_data_free_mb="$(df -Pm /data/output 2>/dev/null | awk 'NR==2 {print $4}' || echo 0)"
_cpus="$(getconf _NPROCESSORS_ONLN 2>/dev/null || nproc --all 2>/dev/null || echo 1)"
_mem_gb="$(awk -v m="$_mem_total_mb" 'BEGIN { printf "%.1f", m/1024 }')"
_free_gb="$(awk -v m="$_data_free_mb" 'BEGIN { printf "%.1f", m/1024 }')"
echo "==> System resources: ${_cpus} CPU, ${_mem_gb} GB container RAM, ${_free_gb} GB free in /data/output"
if [ "$_mem_total_mb" -gt 0 ] && [ "$_mem_total_mb" -lt 7400 ]; then
    echo "WARNING: Docker container RAM is ${_mem_gb} GB (< 8 GB minimum; 16+ GB recommended)." >&2
    echo "         Polymer may fail with out-of-memory errors on real satellite scenes." >&2
    echo "         Increase memory in Docker Desktop -> Settings -> Resources (or .wslconfig / Docker Engine host)." >&2
fi

# Use host/Docker default DNS when it works (required on public Wi-Fi and VPNs
# that block direct UDP/53 to 8.8.8.8/1.1.1.1); fall back to public DNS only if
# default resolution fails (e.g. broken WSL2 resolver), or honor POLYMER_DNS.
configure_dns() {
    local dns_list=""
    local -a ips=()
    if [ -n "${POLYMER_DNS:-}" ]; then
        dns_list="$(printf '%s' "$POLYMER_DNS" | tr ',' ' ')"
    else
        dns_list="$("$PY" -c '
import socket, threading
ok = []
def probe():
    try:
        socket.getaddrinfo("cds.climate.copernicus.eu", 443)
        ok.append(True)
    except OSError:
        pass
t = threading.Thread(target=probe, daemon=True)
t.start()
t.join(3.0)
if ok:
    raise SystemExit(0)
pkt = b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x08download\x06hygeos\x03com\x00\x00\x01\x00\x01"
found = []
for ip in ("8.8.8.8", "1.1.1.1"):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(2.0)
            s.sendto(pkt, (ip, 53))
            resp = s.recvfrom(512)[0]
        # Only a real answer counts: same id, a response, no error, >= 1 record.
        if (len(resp) > 12 and resp[:2] == pkt[:2] and resp[2] & 0x80
                and resp[3] & 0x0F == 0 and int.from_bytes(resp[6:8], "big") > 0):
            found.append(ip)
    except OSError:
        pass
if found:
    print(" ".join(found))
' 2>/dev/null || true)"
    fi
    [ -n "$dns_list" ] || return 0
    local tmp_resolv="" ip="" count=0
    # Without a temporary file the current resolv.conf must stay as it is.
    tmp_resolv="$(mktemp)" || return 0
    [ -n "$tmp_resolv" ] || return 0
    read -r -d '' -a ips <<< "$dns_list" || true  # split without globbing
    for ip in ${ips[@]+"${ips[@]}"}; do
        if [[ "$ip" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || [[ "$ip" == *:*:* && "$ip" =~ ^[0-9a-fA-F:.]+$ ]]; then
            printf 'nameserver %s\n' "$ip" >> "$tmp_resolv"
            count=$((count + 1))
        else
            echo "WARNING: ignoring invalid DNS address: $ip" >&2
        fi
    done
    if [ "$count" -gt 0 ]; then
        # Keep the search domains and options of the original file.
        grep -E '^(search|domain|options)[[:space:]]' /etc/resolv.conf >> "$tmp_resolv" 2>/dev/null || true
        if cat "$tmp_resolv" > /etc/resolv.conf 2>/dev/null; then
            echo "==> Configured DNS resolvers: ${ips[*]}"
        else
            echo "WARNING: could not write /etc/resolv.conf; keeping the current DNS." >&2
        fi
    fi
    rm -f "$tmp_resolv"
}
configure_dns || true

# On Linux hosts the launcher passes the host user's ids (POLYMER_UID/GID): the
# interface and the jobs then run as that user, so the files they create in
# data/ belong to it (not root) and a compromised app cannot act as root.
# Docker Desktop (macOS / Windows) maps file ownership itself; nothing is passed
# there and the app keeps running as root, as before.
RUN_AS=()
if [ "$(id -u)" = "0" ] && [ -n "${POLYMER_UID:-}" ] && [ "${POLYMER_UID}" != "0" ]; then
    uid="$POLYMER_UID"
    gid="${POLYMER_GID:-$POLYMER_UID}"
    case "${uid:-x}/${gid:-x}" in
        *[!0-9/]*)
            echo "WARNING: ignoring non-numeric POLYMER_UID/POLYMER_GID ($uid:$gid)" >&2
            ;;
        *)
            # Hand over what the folders above or older (root) versions created.
            # Never walk into /data/input: those are the user's own images.
            chown -h "$uid:$gid" /data /data/input 2>/dev/null || true
            find /data/config /data/output /data/auxdata /data/ancillary -uid 0 \
                -exec chown -h "$uid:$gid" {} + 2>/dev/null || true
            chown -hR "$uid:$gid" /etc/polymer-secrets 2>/dev/null || true
            RUN_AS=(setpriv --reuid="$uid" --regid="$gid" --clear-groups --no-new-privs --)
            echo "==> Running as host user $uid:$gid"
            ;;
    esac
fi

if [ "$EXEC_MODE" = "1" ]; then
    exec 1>&3 3>&-
    exec "${RUN_AS[@]}" "$@"
fi

cd /app

echo "==> Interface available at http://localhost:8501"
exec "${RUN_AS[@]}" micromamba run -n polymer uvicorn server:app \
    --host 0.0.0.0 \
    --port 8501 \
    --workers 1 \
    --log-level warning
