"""
Credential handling for the auxiliary meteorological data.

- NASA Earthdata  -> encrypted at rest in ~/.earthdata.enc (PBKDF2-HMAC-SHA256 +
                     HMAC-SHA256 stream cipher with Encrypt-then-MAC), supporting
                     both username/password and Earthdata Bearer API tokens.
                     Decrypted only into an ephemeral 0700 temp dir during job execution.
- Copernicus CDS  -> encrypted the same way in ~/.cds.enc (url + key). The plain
                     ~/.cdsapirc that cdsapi reads is written only into the
                     temp dir. A ~/.cdsapirc found in the config dir (older
                     versions, or placed by hand) is converted at server start.

Credential files live in /data/config (host bind mount) while the encryption key
lives inside the Docker-only `polymer_secrets` volume (/etc/polymer-secrets/cred.key).
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import shutil
import shlex
import functools
import hmac
import json
import os
import secrets
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from urllib.parse import urlparse
from pathlib import Path

import i18n

_DEFAULT_CONFIG_DIR = Path(os.environ.get("HOME", "/data/config"))
_DEFAULT_SECRET_KEY_PATH = Path("/etc/polymer-secrets/cred.key")
_FALLBACK_KEY_WARNED = False

CONFIG_DIR = _DEFAULT_CONFIG_DIR
NETRC = CONFIG_DIR / ".netrc"
CDSAPIRC = CONFIG_DIR / ".cdsapirc"
EARTHDATA_ENC = CONFIG_DIR / ".earthdata.enc"
CDS_ENC = CONFIG_DIR / ".cds.enc"
SECRET_KEY_PATH = _DEFAULT_SECRET_KEY_PATH

EARTHDATA_MACHINE = "urs.earthdata.nasa.gov"
CDS_URL = "https://cds.climate.copernicus.eu/api"
_PBKDF2_ITERS = 100_000


def _effective_config_dir() -> Path:
    if CONFIG_DIR != _DEFAULT_CONFIG_DIR:
        return CONFIG_DIR
    orig = os.environ.get("POLYMER_ORIG_CONFIG_DIR", "").strip()
    if orig:
        return Path(orig)
    return Path(os.environ.get("HOME", str(CONFIG_DIR)))


def _netrc_path() -> Path:
    if NETRC != _DEFAULT_CONFIG_DIR / ".netrc":
        return NETRC
    return _effective_config_dir() / ".netrc"


def _cdsapirc_path() -> Path:
    if CDSAPIRC != _DEFAULT_CONFIG_DIR / ".cdsapirc":
        return CDSAPIRC
    return _effective_config_dir() / ".cdsapirc"


def _earthdata_enc_path() -> Path:
    if EARTHDATA_ENC != _DEFAULT_CONFIG_DIR / ".earthdata.enc":
        return EARTHDATA_ENC
    return _effective_config_dir() / ".earthdata.enc"


def _cds_enc_path() -> Path:
    if CDS_ENC != _DEFAULT_CONFIG_DIR / ".cds.enc":
        return CDS_ENC
    # Next to the plain file, wherever that one is.
    return _cdsapirc_path().with_name(".cds.enc")


def _write_private(path: Path, text: str) -> None:
    """Write `text` to `path` with mode 0600 from the start (no world-readable window)."""
    tmp = path.with_name(f"{path.name}.{secrets.token_hex(6)}.tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, 0o600)
        tmp.replace(path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _ensure_config_dir() -> None:
    cfg = _effective_config_dir()
    cfg.mkdir(parents=True, exist_ok=True)
    try:
        cfg.chmod(0o700)
    except OSError:
        pass


def _secret_key_file() -> Path:
    global _FALLBACK_KEY_WARNED
    # When running inside Docker with the polymer_secrets volume (and not in a
    # monkeypatched test CONFIG_DIR), keep the key inside /etc/polymer-secrets.
    if SECRET_KEY_PATH != _DEFAULT_SECRET_KEY_PATH:
        return SECRET_KEY_PATH
    if CONFIG_DIR == _DEFAULT_CONFIG_DIR and _DEFAULT_SECRET_KEY_PATH.parent.is_dir():
        if os.access(_DEFAULT_SECRET_KEY_PATH.parent, os.W_OK) or _DEFAULT_SECRET_KEY_PATH.is_file():
            return _DEFAULT_SECRET_KEY_PATH
    fallback = _effective_config_dir() / ".cred.key"
    if CONFIG_DIR == _DEFAULT_CONFIG_DIR and not _FALLBACK_KEY_WARNED:
        _FALLBACK_KEY_WARNED = True
        print(
            f"[credentials] WARNING: {_DEFAULT_SECRET_KEY_PATH.parent} is unavailable; "
            f"storing encryption key at {fallback}",
            file=sys.stderr,
            flush=True,
        )
    return fallback


_KEY_LOCK = threading.Lock()


def _get_or_create_secret_key(create: bool = True) -> str | None:
    env_key = os.environ.get("POLYMER_CRED_KEY", "").strip()
    if env_key:
        return env_key
    key_path = _secret_key_file()
    if key_path.is_file():
        try:
            val = key_path.read_text(encoding="utf-8").strip()
            if val:
                return val
        except OSError:
            return None
    if not create:
        return None
    key_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        key_path.parent.chmod(0o700)
    except OSError:
        pass
    val = secrets.token_hex(32)
    # Two concurrent first saves must not overwrite each other's key: only the
    # server process creates it, so a lock is enough, and O_EXCL guards the rest.
    with _KEY_LOCK:
        try:
            fd = os.open(str(key_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            existing = key_path.read_text(encoding="utf-8").strip()
            if existing:
                return existing
            _write_private(key_path, val + "\n")
            return val
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(val + "\n")
        return val


def _xor_keystream(enc_key: bytes, nonce: bytes, data: bytes) -> bytes:
    """Deterministic HMAC-SHA256 CTR keystream XORed with `data`."""
    out = bytearray(len(data))
    blk = 0
    for off in range(0, len(data), 32):
        ks = hmac.new(
            enc_key, nonce + blk.to_bytes(8, "big"), hashlib.sha256
        ).digest()
        chunk = data[off : off + 32]
        for i, b in enumerate(chunk):
            out[off + i] = b ^ ks[i]
        blk += 1
    return bytes(out)


@functools.lru_cache(maxsize=4)
def _derive_keys(master: str, salt: bytes) -> tuple[bytes, bytes]:
    km = master.encode("utf-8")
    enc_key = hashlib.pbkdf2_hmac("sha256", km, salt + b":enc", _PBKDF2_ITERS, dklen=32)
    mac_key = hashlib.pbkdf2_hmac("sha256", km, salt + b":mac", _PBKDF2_ITERS, dklen=32)
    return enc_key, mac_key


def _encrypt_payload(data: dict) -> str:
    key = _get_or_create_secret_key(create=True)
    if not key:
        raise RuntimeError("Could not obtain credential encryption key")
    raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(16)
    enc_key, mac_key = _derive_keys(key, salt)
    ct = _xor_keystream(enc_key, nonce, raw)
    tag = hmac.new(mac_key, b"v1:" + salt + nonce + ct, hashlib.sha256).hexdigest()
    return json.dumps(
        {
            "v": 1,
            "salt": base64.b64encode(salt).decode("ascii"),
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "mac": tag,
            "ct": base64.b64encode(ct).decode("ascii"),
        }
    ) + "\n"


def _decrypt_payload(blob: str) -> dict:
    key = _get_or_create_secret_key(create=False)
    if not key:
        return {}
    try:
        envelope = json.loads(blob)
        if not isinstance(envelope, dict) or envelope.get("v") != 1:
            return {}
        salt = base64.b64decode(envelope["salt"], validate=True)
        nonce = base64.b64decode(envelope["nonce"], validate=True)
        ct = base64.b64decode(envelope["ct"], validate=True)
        # Fixed lengths, so bytes cannot be moved between fields under the same MAC.
        if len(salt) != 16 or len(nonce) != 16 or not ct:
            return {}
        enc_key, mac_key = _derive_keys(key, salt)
        expected = hmac.new(mac_key, b"v1:" + salt + nonce + ct, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(str(envelope.get("mac", "")), expected):
            return {}
        raw = _xor_keystream(enc_key, nonce, ct)
        parsed = json.loads(raw.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


# --------------------------------------------------------------------------- NASA
def _netrc_tokens(text: str) -> list[str]:
    """Split .netrc text into tokens, honouring "double quotes" and backslash escapes."""
    tokens: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
            continue
        buf = []
        if c == '"':
            i += 1
            while i < n and text[i] != '"':
                if text[i] == "\\" and i + 1 < n:
                    i += 1
                buf.append(text[i])
                i += 1
            i += 1  # closing quote
        else:
            while i < n and not text[i].isspace():
                if text[i] == "\\" and i + 1 < n:
                    i += 1
                buf.append(text[i])
                i += 1
        tokens.append("".join(buf))
    return tokens


def _netrc_quote(value: str) -> str:
    """Quote a .netrc token when it holds whitespace, '#', quotes or backslashes."""
    if value and not any(c.isspace() or c in '"#\\' for c in value):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def invalid_credential_chars(*values: str) -> bool:
    """True if a value holds a line break / control character (cannot go in a file line)."""
    # U+0085 / U+2028 / U+2029 are line breaks for str.splitlines() and YAML too.
    return any(
        ord(c) < 32 or ord(c) == 127 or c in "\u0085\u2028\u2029"
        for v in values
        for c in (v or "")
    )


def _read_legacy_netrc(netrc_path: Path) -> dict:
    if not netrc_path.is_file():
        return {}
    tokens = _netrc_tokens(netrc_path.read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for i, tok in enumerate(tokens):
        if tok == "machine" and i + 1 < len(tokens) and tokens[i + 1] == EARTHDATA_MACHINE:
            rest = tokens[i + 2 :]
            j = 0
            while j < len(rest) and rest[j] not in ("machine", "default", "macdef"):
                if rest[j] in ("login", "password") and j + 1 < len(rest):
                    out[rest[j]] = rest[j + 1]
                    j += 2
                elif rest[j] == "account":
                    j += 2
                else:
                    j += 1
    if out.get("login") and out.get("password"):
        return {"mode": "password", "login": out["login"], "password": out["password"]}
    return {}


def _strip_earthdata_lines(text: str) -> list[str]:
    """Remove single-line or multi-line `machine urs.earthdata.nasa.gov` blocks."""
    kept: list[str] = []
    skipping = False
    for ln in text.splitlines():
        stripped = ln.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            if not skipping:
                kept.append(ln)
            continue
        toks = _netrc_tokens(stripped)
        if not toks:
            continue
        head = toks[0]
        if head == "machine":
            if len(toks) >= 2 and toks[1] == EARTHDATA_MACHINE:
                skipping = True
                # Preserve any trailing stanza on the same line (rare, e.g. `machine ... machine other ...`).
                rest_idx = None
                for i in range(2, len(toks)):
                    if toks[i] in ("machine", "default", "macdef"):
                        rest_idx = i
                        break
                if rest_idx is not None:
                    skipping = False
                    kept.append(" ".join(_netrc_quote(t) for t in toks[rest_idx:]))
                continue
            skipping = False
            kept.append(ln)
            continue
        if head in ("default", "macdef"):
            skipping = False
            kept.append(ln)
            continue
        if not skipping:
            kept.append(ln)
    return kept


def _strip_earthdata_from_netrc(netrc_path: Path) -> None:
    if not netrc_path.is_file():
        return
    lines = _strip_earthdata_lines(netrc_path.read_text(encoding="utf-8"))
    if lines:
        _write_private(netrc_path, "\n".join(lines) + "\n")
    else:
        netrc_path.unlink(missing_ok=True)


def read_earthdata(migrate: bool = True) -> dict:
    """
    Return saved Earthdata credentials from encrypted storage (or legacy .netrc).

    Shape:
      {'mode': 'password', 'login': ..., 'password': ...}
      or {'mode': 'token', 'token': ...}
      or {}
    """
    enc_path = _earthdata_enc_path()
    if enc_path.is_file():
        data = _decrypt_payload(enc_path.read_text(encoding="utf-8"))
        mode = data.get("mode")
        if mode == "token" and data.get("token"):
            return {"mode": "token", "token": str(data["token"])}
        if data.get("login") and data.get("password"):
            return {
                "mode": "password",
                "login": str(data["login"]),
                "password": str(data["password"]),
            }
        return {}

    netrc_path = _netrc_path()
    legacy = _read_legacy_netrc(netrc_path)
    if legacy and migrate:
        try:
            write_earthdata(legacy["login"], legacy["password"])
        except Exception:
            pass
    return legacy


def write_earthdata(login: str, password: str) -> None:
    """
    Encrypt and save NASA Earthdata username/password in ~/.earthdata.enc (0600),
    removing any plaintext Earthdata line from ~/.netrc while keeping other machines.
    """
    if invalid_credential_chars(login, password):
        raise ValueError("line break or control character in the credentials")
    if not (login or "").strip() or not password:
        raise ValueError("missing username or password")
    _ensure_config_dir()
    blob = _encrypt_payload(
        {"mode": "password", "login": login.strip(), "password": password}
    )
    _write_private(_earthdata_enc_path(), blob)
    _strip_earthdata_from_netrc(_netrc_path())


def write_earthdata_token(token: str) -> None:
    """
    Encrypt and save a NASA Earthdata API Bearer token in ~/.earthdata.enc (0600),
    removing any plaintext Earthdata line from ~/.netrc.
    """
    if invalid_credential_chars(token):
        raise ValueError("line break or control character in the API token")
    cleaned = (token or "").strip()
    if not cleaned:
        raise ValueError("missing API token")
    _ensure_config_dir()
    blob = _encrypt_payload({"mode": "token", "token": cleaned})
    _write_private(_earthdata_enc_path(), blob)
    _strip_earthdata_from_netrc(_netrc_path())


def clear_earthdata() -> None:
    _earthdata_enc_path().unlink(missing_ok=True)
    _strip_earthdata_from_netrc(_netrc_path())


def has_earthdata() -> bool:
    ed = read_earthdata(migrate=False)
    if ed.get("mode") == "token":
        return bool(ed.get("token"))
    return bool(ed.get("login") and ed.get("password"))


_TOKEN_WGET = """#!/bin/sh
# Send the Earthdata token only when every URL is an https://*.nasa.gov one.
use=0
for a in "$@"; do
  case "$a" in
    *://*)
      h=${{a#*://}}; h=${{h%%/*}}; h=${{h%%\\?*}}; h=${{h%%#*}}; h=${{h##*@}}; h=${{h%%:*}}
      case "$a" in https://*) ;; *) use=0; break ;; esac
      case "$h" in nasa.gov|*.nasa.gov) use=1 ;; *) use=0; break ;; esac
      ;;
  esac
done
if [ "$use" = 1 ]; then
  WGETRC={rc}
  export WGETRC
fi
exec {wget} "$@"
"""


def _install_token_wget(tmp: Path, token: str) -> None:
    """Put a `wget` wrapper first on PATH that adds the Bearer token for NASA hosts only.

    A global `.wgetrc` header would be sent to every host Polymer downloads from.
    """
    real = shutil.which("wget")
    if not real:
        return
    rc = tmp / ".wgetrc-token"
    _write_private(rc, f"header = Authorization: Bearer {token}\n")
    bindir = tmp / "bin"
    bindir.mkdir(mode=0o700, exist_ok=True)
    wrapper = bindir / "wget"
    wrapper.write_text(
        _TOKEN_WGET.format(rc=shlex.quote(str(rc)), wget=shlex.quote(real)),
        encoding="utf-8",
    )
    wrapper.chmod(0o700)
    os.environ["PATH"] = f"{bindir}{os.pathsep}{os.environ.get('PATH', os.defpath)}"


@contextlib.contextmanager
def earthdata_runtime_env():
    """
    Decrypt the saved NASA Earthdata and Copernicus CDS credentials into an
    ephemeral 0700 temp directory for wget/cdsapi/Polymer, then wipe it on exit.
    """
    ed = read_earthdata(migrate=False)
    cds = read_cds()
    if not ed and not cds.get("key"):
        yield
        return

    old_home = os.environ.get("HOME")
    old_orig_cfg = os.environ.get("POLYMER_ORIG_CONFIG_DIR")
    old_wgetrc = os.environ.get("WGETRC")
    old_cdsrc = os.environ.get("CDSAPI_RC")
    old_path = os.environ.get("PATH")
    orig_cfg = _effective_config_dir()
    netrc_src = _netrc_path()

    with tempfile.TemporaryDirectory(prefix="polymer_edl_") as tmp_dir:
        tmp = Path(tmp_dir)
        try:
            tmp.chmod(0o700)
        except OSError:
            pass
        if cds.get("key") and not old_cdsrc:
            rc = tmp / ".cdsapirc"
            _write_private(rc, f"url: {cds.get('url') or CDS_URL}\nkey: {cds['key']}\n")
            os.environ["CDSAPI_RC"] = str(rc)
        os.environ["POLYMER_ORIG_CONFIG_DIR"] = str(orig_cfg)
        if ed:
            os.environ["HOME"] = str(tmp)

        if not ed:
            pass
        elif ed.get("mode") == "token":
            _install_token_wget(tmp, ed["token"])
        else:
            lines: list[str] = []
            if netrc_src.is_file():
                lines = _strip_earthdata_lines(netrc_src.read_text(encoding="utf-8"))
            lines.append(
                f"machine {EARTHDATA_MACHINE} login {_netrc_quote(ed['login'])} "
                f"password {_netrc_quote(ed['password'])}"
            )
            _write_private(tmp / ".netrc", "\n".join(lines) + "\n")

        try:
            yield
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home
            if old_orig_cfg is None:
                os.environ.pop("POLYMER_ORIG_CONFIG_DIR", None)
            else:
                os.environ["POLYMER_ORIG_CONFIG_DIR"] = old_orig_cfg
            if old_wgetrc is None:
                os.environ.pop("WGETRC", None)
            else:
                os.environ["WGETRC"] = old_wgetrc
            if old_cdsrc is None:
                os.environ.pop("CDSAPI_RC", None)
            else:
                os.environ["CDSAPI_RC"] = old_cdsrc
            if old_path is None:
                os.environ.pop("PATH", None)
            else:
                os.environ["PATH"] = old_path


def run_with_earthdata(fn, *args, **kwargs):
    """Run `fn(*args, **kwargs)` inside `earthdata_runtime_env()`."""
    with earthdata_runtime_env():
        return fn(*args, **kwargs)


# ---------------------------------------------------------------------------- CDS
def _read_plain_cds() -> dict:
    p = _cdsapirc_path()
    if not p.is_file():
        return {}
    out: dict[str, str] = {}
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if ":" in ln:
            k, _, v = ln.partition(":")
            out[k.strip()] = v.strip()
    return out


def read_cds() -> dict:
    """
    Saved CDS access as {'url': ..., 'key': ...}, or {}.

    A plain .cdsapirc wins over the encrypted store: it is only there when it was
    put there after the last save, or when it has not been converted yet.
    """
    plain = _read_plain_cds()
    if plain.get("key"):
        return plain
    enc = _cds_enc_path()
    if not enc.is_file():
        return {}
    data = _decrypt_payload(enc.read_text(encoding="utf-8"))
    if not data.get("key"):
        return {}
    return {"url": str(data.get("url") or CDS_URL), "key": str(data["key"])}


def write_cds(key: str, url: str = CDS_URL) -> None:
    """Encrypt and save the CDS key in ~/.cds.enc (0600) and drop the plain file."""
    if invalid_credential_chars(key, url):
        raise ValueError("line break or control character in the CDS key")
    _ensure_config_dir()
    _write_private(_cds_enc_path(), _encrypt_payload({"url": url, "key": key}))
    _cdsapirc_path().unlink(missing_ok=True)


def migrate_cds() -> None:
    """Encrypt a plain .cdsapirc; on any failure it stays as it is and keeps working."""
    try:
        plain = _read_plain_cds()
        if plain.get("key"):
            write_cds(plain["key"], plain.get("url") or CDS_URL)
    except Exception as exc:
        print(f"[credentials] WARNING: .cdsapirc not encrypted: {exc}", file=sys.stderr, flush=True)


def clear_cds() -> None:
    _cds_enc_path().unlink(missing_ok=True)
    _cdsapirc_path().unlink(missing_ok=True)


# --------------------------------------------------------------- lightweight tests
# Return values: ("ok", "") | ("bad", detail) | ("skip", detail)
_TIMEOUT = 12


class _SameHostHttpsRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects that leave the host or drop HTTPS: they would carry credentials."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new, old = urlparse(newurl), urlparse(req.full_url)
        if new.scheme != "https" or (new.hostname or "") != (old.hostname or ""):
            raise urllib.error.HTTPError(req.full_url, code, "redirect refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_authenticated(req: urllib.request.Request, timeout: float):
    return urllib.request.build_opener(_SameHostHttpsRedirect).open(req, timeout=timeout)


def test_earthdata(
    login: str = "", password: str = "", token: str = ""
) -> tuple[str, str]:
    """Check NASA Earthdata credentials (HTTP Basic or API Bearer token) against /api/users/tokens."""
    url = "https://urs.earthdata.nasa.gov/api/users/tokens"
    tok = (token or "").strip()
    if tok:
        req = urllib.request.Request(url)
        req.add_unredirected_header("Authorization", f"Bearer {tok}")
        try:
            with _open_authenticated(req, _TIMEOUT) as resp:
                return ("ok", "") if resp.status == 200 else ("bad", i18n.t("err.cred.server", code=resp.status))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return ("bad", i18n.t("err.cred.token"))
            return ("skip", i18n.t("err.cred.server", code=e.code))
        except Exception as e:  # network/DNS/timeout
            return ("skip", i18n.t("err.cred.network", detail=e))

    mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    mgr.add_password(None, "https://urs.earthdata.nasa.gov/", login, password)
    opener = urllib.request.build_opener(
        _SameHostHttpsRedirect, urllib.request.HTTPBasicAuthHandler(mgr)
    )
    try:
        with opener.open(url, timeout=_TIMEOUT) as resp:
            return ("ok", "") if resp.status == 200 else ("bad", i18n.t("err.cred.server", code=resp.status))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return ("bad", i18n.t("err.cred.password"))
        return ("skip", i18n.t("err.cred.server", code=e.code))
    except Exception as e:  # network/DNS/timeout
        return ("skip", i18n.t("err.cred.network", detail=e))


def test_cds(key: str, url: str = CDS_URL) -> tuple[str, str]:
    """Check a Copernicus CDS API key against the account profile endpoint."""
    endpoint = url.rstrip("/") + "/profiles/v1/account"
    if urlparse(endpoint).scheme != "https":
        return ("skip", i18n.t("err.cred.cds_https"))
    req = urllib.request.Request(endpoint)
    req.add_unredirected_header("PRIVATE-TOKEN", key)
    try:
        with _open_authenticated(req, _TIMEOUT) as resp:
            return ("ok", "") if resp.status == 200 else ("bad", i18n.t("err.cred.server", code=resp.status))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return ("bad", i18n.t("err.cred.cds_key"))
        return ("skip", i18n.t("err.cred.server", code=e.code))
    except Exception as e:
        return ("skip", i18n.t("err.cred.network", detail=e))


# ------------------------------------------------------------------------- status
def status() -> dict:
    """Boolean summary for the 'Setup status' sidebar."""
    ed = read_earthdata(migrate=False)
    cds = read_cds()
    mode = ed.get("mode", "")
    has_ed = bool(
        (mode == "token" and ed.get("token"))
        or (mode == "password" and ed.get("login") and ed.get("password"))
    )
    return {
        "earthdata": has_ed,
        "earthdata_mode": mode if has_ed else "",
        "earthdata_login": ed.get("login", "") if (has_ed and mode == "password") else "",
        "cds": bool(cds.get("key")),
    }
