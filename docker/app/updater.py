"""Passive update checker against GitHub Releases for Polymer-GUI.

Queries GitHub's latest release metadata, compares semantic versions against
the running VERSION, caches the result in CONFIG_DIR so the UI and host
launchers can display update availability without slowing down startup, and
never blocks or fails the app when offline.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

CONFIG_DIR = Path(os.environ.get("HOME", "/data/config"))
CACHE_FILE_NAME = ".polymer_update_cache.json"
PREFS_FILE_NAME = ".polymer_update_prefs.json"

GITHUB_REPO = "frabolla/polymer-docker"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_HTML_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"
_ALLOWED_ASSET_HOSTS = {
    "github.com",
    "api.github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}

CACHE_TTL_SECONDS = 12 * 3600
ERROR_CACHE_TTL_SECONDS = 15 * 60
REQUEST_TIMEOUT_SECONDS = 3.0
DISABLE_ENV_VAR = "POLYMER_DISABLE_UPDATE_CHECK"

_SEMVER_RE = re.compile(r"^[vV]?(\d+)\.(\d+)(?:\.(\d+))?(?:[-+].*)?$")


def parse_semver(raw: str | None) -> tuple[int, int, int] | None:
    """Parse 'v0.2.0' / '0.2.0' / '0.2' into a 3-int tuple, or None if non-numeric (e.g. 'dev')."""
    text = (raw or "").strip()
    if not text:
        return None
    m = _SEMVER_RE.match(text)
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))


def normalize_version(raw: str | None) -> str:
    """Strip an optional leading 'v' for display/comparison."""
    text = (raw or "").strip()
    if len(text) > 1 and text[0] in ("v", "V") and text[1].isdigit():
        return text[1:]
    return text


def is_newer_version(latest: str | None, current: str | None) -> bool:
    """Return True iff both parse as semver and latest > current."""
    cur_t = parse_semver(current)
    lat_t = parse_semver(latest)
    if cur_t is None or lat_t is None:
        return False
    return lat_t > cur_t


def env_disabled() -> bool:
    """True when automatic update checks are disabled via environment variable."""
    return os.environ.get(DISABLE_ENV_VAR, "").strip().lower() in ("1", "true", "yes", "on")


def _cache_path() -> Path:
    return CONFIG_DIR / CACHE_FILE_NAME


def _prefs_path() -> Path:
    return CONFIG_DIR / PREFS_FILE_NAME


def _read_json(path: Path) -> dict[str, Any]:
    try:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _write_json(path: Path, data: dict[str, Any]) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
    except Exception:
        pass


def load_prefs() -> dict[str, Any]:
    """Load persisted update preferences (currently only auto_check)."""
    raw = _read_json(_prefs_path())
    auto_check = raw.get("auto_check")
    if not isinstance(auto_check, bool):
        auto_check = True
    return {"auto_check": auto_check}


def save_prefs(auto_check: bool) -> dict[str, Any]:
    """Persist update preferences."""
    prefs = {"auto_check": bool(auto_check)}
    _write_json(_prefs_path(), prefs)
    return prefs


def _allowed_asset_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return parsed.scheme == "https" and (parsed.hostname or "").lower() in _ALLOWED_ASSET_HOSTS
    except Exception:
        return False


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    """Re-check every redirect target (HTTPS, known GitHub hosts)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed_asset_url(newurl):
            raise urllib.error.HTTPError(req.full_url, code, "redirect refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _http_get_json(url: str, *, user_agent: str, timeout: float = REQUEST_TIMEOUT_SECONDS) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": user_agent,
        },
    )
    with urllib.request.build_opener(_CheckedRedirect).open(req, timeout=timeout) as resp:
        raw = resp.read(256 * 1024).decode("utf-8", errors="replace")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Unexpected JSON payload from release API")
    return data


def _fetch_latest_release(current_version: str) -> dict[str, Any]:
    """Query GitHub Releases API (and optional update-manifest.json asset)."""
    ua = f"polymer-gui/{normalize_version(current_version) or 'dev'}"
    rel = _http_get_json(RELEASES_API_URL, user_agent=ua)
    tag = str(rel.get("tag_name") or "").strip()
    latest = normalize_version(tag)
    if not tag or parse_semver(latest) is None:
        raise ValueError(f"Invalid release tag: {tag!r}")
    html_url = str(rel.get("html_url") or "").strip()
    if not html_url.startswith("https://github.com/"):
        html_url = RELEASES_HTML_URL
    published_at = str(rel.get("published_at") or "").strip()
    title = str(rel.get("name") or tag).strip()
    rebuild_tier = "unknown"
    last_full = ""

    assets = rel.get("assets") or []
    if isinstance(assets, list):
        for asset in assets:
            if not isinstance(asset, dict):
                continue
            if asset.get("name") == "update-manifest.json":
                dl = str(asset.get("browser_download_url") or "")
                if _allowed_asset_url(dl):
                    try:
                        manifest = _http_get_json(dl, user_agent=ua, timeout=2.0)
                        tier = str(manifest.get("rebuild_tier") or "").strip().lower()
                        if tier in ("fast", "full"):
                            rebuild_tier = tier
                        last = normalize_version(str(manifest.get("last_full_rebuild_version") or ""))
                        if parse_semver(last) is not None:
                            last_full = last
                    except Exception:
                        pass
                break

    return {
        "tag": tag,
        "latest_version": latest,
        "release_url": html_url,
        "release_title": title[:160],
        "published_at": published_at,
        "rebuild_tier": rebuild_tier,
        "last_full_rebuild_version": last_full,
    }


def _build_response(
    current_version: str,
    cache: dict[str, Any],
    *,
    prefs: dict[str, Any] | None = None,
    asked: bool = False,
) -> dict[str, Any]:
    p = prefs if prefs is not None else load_prefs()
    env_off = env_disabled()
    cur = normalize_version(current_version) or "dev"
    is_dev = parse_semver(cur) is None
    latest = normalize_version(str(cache.get("latest_version") or ""))
    tag = str(cache.get("tag") or (f"v{latest}" if latest else ""))
    release_url = str(cache.get("release_url") or RELEASES_HTML_URL)
    if not release_url.startswith("https://github.com/"):  # the cache file is not trusted
        release_url = RELEASES_HTML_URL
    release_title = str(cache.get("release_title") or "")
    published_at = str(cache.get("published_at") or "")
    rebuild_tier = str(cache.get("rebuild_tier") or "unknown")
    checked_at = cache.get("checked_at")
    err = str(cache.get("error") or "")
    # Skipping releases: the latest may be light while one in between was not.
    last_full = normalize_version(str(cache.get("last_full_rebuild_version") or ""))
    if not is_dev and parse_semver(last_full) is not None and is_newer_version(last_full, cur):
        rebuild_tier = "full"

    avail = False if is_dev else is_newer_version(latest, cur)
    if (env_off or not p["auto_check"]) and not asked:
        avail = False  # checks are off: no notice unless the user asks
    if avail:
        st = "update_available"
    elif is_dev:
        st = "dev"
    elif latest and not err and not is_newer_version(latest, cur):
        st = "up_to_date"
    elif env_off or not p["auto_check"]:
        st = "disabled"
    elif err:
        st = "offline"
    else:
        st = "unchecked"

    return {
        "current_version": cur,
        "latest_version": latest,
        "tag": tag,
        "update_available": avail,
        "is_dev": is_dev,
        "auto_check": p["auto_check"],
        "disabled_by_env": env_off,
        "checked_at": checked_at,
        "release_url": release_url,
        "release_title": release_title,
        "published_at": published_at,
        "rebuild_tier": rebuild_tier,
        "status": st,
        "error": err,
    }


def get_cached_status(current_version: str) -> dict[str, Any]:
    """Return the last cached update status without performing network I/O."""
    cache = _read_json(_cache_path())
    return _build_response(current_version, cache)


_fetch_lock = threading.Lock()


def check_for_updates(current_version: str, *, force: bool = False) -> dict[str, Any]:
    """Return update status, refreshing from GitHub Releases when cache is stale or force=True."""
    with _fetch_lock:  # tabs opened together share one request
        return _check_for_updates(current_version, force=force)


def _check_for_updates(current_version: str, *, force: bool) -> dict[str, Any]:
    prefs = load_prefs()
    cache = _read_json(_cache_path())
    now = time.time()

    if not force:
        if env_disabled() or not prefs["auto_check"]:
            return _build_response(current_version, cache, prefs=prefs)
        checked_at = cache.get("checked_at")
        if isinstance(checked_at, (int, float)):
            ttl = ERROR_CACHE_TTL_SECONDS if cache.get("error") else CACHE_TTL_SECONDS
            if (now - float(checked_at)) < ttl:
                return _build_response(current_version, cache, prefs=prefs)

    try:
        info = _fetch_latest_release(current_version)
        new_cache = {
            **info,
            "checked_at": now,
            "error": "",
        }
        _write_json(_cache_path(), new_cache)
        return _build_response(current_version, new_cache, prefs=prefs, asked=force)
    except Exception as exc:
        err_msg = str(exc).strip()[:200] or exc.__class__.__name__
        # Keep any previously known latest_version so UI doesn't lose context on transient offline.
        fallback_cache = {
            "tag": cache.get("tag", ""),
            "latest_version": cache.get("latest_version", ""),
            "release_url": cache.get("release_url", RELEASES_HTML_URL),
            "release_title": cache.get("release_title", ""),
            "published_at": cache.get("published_at", ""),
            "rebuild_tier": cache.get("rebuild_tier", "unknown"),
            "last_full_rebuild_version": cache.get("last_full_rebuild_version", ""),
            "checked_at": now,
            "error": err_msg,
        }
        _write_json(_cache_path(), fallback_cache)
        return _build_response(current_version, fallback_cache, prefs=prefs, asked=force)
