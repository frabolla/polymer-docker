"""
Save products uploaded through the web interface into /data/input.

Folder-based satellite products (`.SEN3`, `.SAFE`) must be uploaded as a `.zip`.
Single-file products (`.nc`, `.he5`, `.N1`, `.L1C`, ...) are saved as-is.

Supports streaming uploads directly to disk in fixed chunks so multi-GB files
never reside in RAM.
"""
from __future__ import annotations

import re
import secrets
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import BinaryIO

import i18n

INPUT_DIR = Path("/data/input")

# Extensions accepted directly (no unzip).
SINGLE_FILE_EXT = {".nc", ".he5", ".h5", ".hdf", ".n1", ".l1c", ".csv"}

# Free space kept in reserve after a save/extraction (bytes).
_SPACE_MARGIN = 500 * 1024 * 1024
_CHUNK_SIZE = 1024 * 1024  # 1 MB streaming chunks
_MAX_MEMBERS = 50_000
# The hidden names IncomingFile gives to a file while it arrives.
_UNFINISHED_RE = re.compile(r"\..+\.[0-9a-f]{12}\.(part|upload\.zip)")


def _is_junk(name: str) -> bool:
    """Hidden entries, including the macOS Finder metadata ("__MACOSX/", "._file")."""
    parts = Path(name).parts
    return (
        not parts
        or parts[0] == "__MACOSX"
        or any(p.startswith(".") and p != ".." for p in parts)
    )


def _members(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    return [m for m in zf.infolist() if m.filename.strip() and not _is_junk(m.filename)]


def _safe_extract(zf: zipfile.ZipFile, dest: Path, members: list[zipfile.ZipInfo]) -> None:
    """Extract `members` into `dest` through a staging folder, so a failure leaves nothing."""
    dest = dest.resolve()
    if len(members) > _MAX_MEMBERS:
        raise ValueError(i18n.t("err.up.too_many", n=len(members)))
    for m in members:
        target = (dest / m.filename).resolve()
        if target != dest and not target.is_relative_to(dest):
            raise ValueError(i18n.t("err.up.unsafe_zip", name=m.filename))
    # Refuse archives that would not fit (also stops "zip bombs" filling the disk;
    # zipfile never writes more than the declared size of a member).
    need = sum(m.file_size for m in members)
    free = shutil.disk_usage(str(dest if dest.exists() else dest.parent)).free
    if need + _SPACE_MARGIN > free:
        raise ValueError(
            i18n.t("err.up.no_space", need=f"{need / 1e6:.0f}", free=f"{free / 1e6:.0f}")
        )
    staging = Path(tempfile.mkdtemp(prefix=".unzip-", dir=str(dest.parent if not dest.exists() else dest)))
    try:
        zf.extractall(staging, members=members)
        _merge_tree(staging, dest)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _merge_tree(src: Path, dest: Path) -> None:
    """Move everything in `src` into `dest`, merging folders that already exist."""
    dest.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        target = dest / item.name
        if target.is_symlink():
            raise ValueError(i18n.t("err.up.link", name=item.name))
        if item.is_dir() and target.is_dir():
            _merge_tree(item, target)
        else:
            item.replace(target)


def _copy_stream_to_path(stream: BinaryIO, target: Path) -> None:
    """Stream chunks to `target` without loading the file into RAM."""
    free = shutil.disk_usage(str(target.parent)).free
    written = 0
    tmp = target.with_name(f".{target.name}.{secrets.token_hex(6)}.part")
    try:
        with tmp.open("wb") as out:
            while True:
                chunk = stream.read(_CHUNK_SIZE)
                if not chunk:
                    break
                written += len(chunk)
                if written + _SPACE_MARGIN > free:
                    raise ValueError(i18n.t("err.up.no_space_stream", free=f"{free / 1e6:.0f}"))
                out.write(chunk)
        tmp.replace(target)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _extract_zip_file(tmp_zip: Path, orig_name: str) -> str:
    stem = Path(orig_name).stem
    try:
        with zipfile.ZipFile(tmp_zip) as zf:
            members = _members(zf)
            if not members:
                raise ValueError(i18n.t("err.up.empty_zip"))
            tops = {Path(m.filename).parts[0] for m in members}
            if len(tops) == 1:
                _safe_extract(zf, INPUT_DIR, members)
                return f"extracted: {next(iter(tops))}"
            if stem.startswith(".") or not stem.strip():
                raise ValueError(i18n.t("err.up.zip_name"))
            out = INPUT_DIR / stem
            _safe_extract(zf, out, members)
            return f"extracted: {stem}/"
    except zipfile.BadZipFile:
        return i18n.t("err.up.extract", name=orig_name, detail=i18n.t("err.up.bad_zip"))
    except Exception as exc:
        return i18n.t("err.up.extract", name=orig_name, detail=exc)
    finally:
        tmp_zip.unlink(missing_ok=True)


def remove_unfinished() -> None:
    """Delete uploads cut off when the app was stopped: hidden, so nobody would find them."""
    try:
        entries = list(INPUT_DIR.iterdir())
    except OSError:
        return
    for p in entries:
        try:
            if _UNFINISHED_RE.fullmatch(p.name) and p.is_file() and not p.is_symlink():
                p.unlink()
        except OSError:
            continue


def _clean_filename(filename: str) -> str:
    return Path((filename or "").replace("\\", "/")).name


def _refusal(name: str) -> str:
    """Why `name` is not accepted, or "" when it is."""
    if not name or name in (".", ".."):
        return i18n.t("err.up.empty_name")
    if name.startswith("."):
        return i18n.t("err.up.hidden", name=name)
    ext = Path(name).suffix.lower()
    if ext != ".zip" and ext not in SINGLE_FILE_EXT:
        return i18n.t("err.up.type", name=name, types=", ".join(sorted(SINGLE_FILE_EXT)))
    return ""


class IncomingFile:
    """One uploaded file, written chunk by chunk straight into INPUT_DIR.

    Feed it with write(), then call finish() for the message to show. abort()
    removes what was written and does nothing after finish().
    """

    def __init__(self, filename: str) -> None:
        INPUT_DIR.mkdir(parents=True, exist_ok=True)
        self.name = _clean_filename(filename)
        self._refused = _refusal(self.name)
        self._error = ""
        self._out: BinaryIO | None = None
        self._tmp: Path | None = None
        self._written = 0
        if self._refused:
            return
        self._zip = Path(self.name).suffix.lower() == ".zip"
        self._target = INPUT_DIR / (
            f".{Path(self.name).stem}.{secrets.token_hex(6)}.upload.zip" if self._zip else self.name
        )
        try:
            self._free = shutil.disk_usage(str(INPUT_DIR)).free
            self._tmp = self._target.with_name(f".{self._target.name}.{secrets.token_hex(6)}.part")
            self._out = self._tmp.open("wb")
        except OSError as exc:
            self._fail(exc)

    def _fail(self, error: Exception | str) -> None:
        self._error = str(error)
        self.abort()

    def write(self, chunk: bytes) -> None:
        """Append a chunk. After a failure the rest is ignored: finish() reports it."""
        if self._out is None:
            return
        self._written += len(chunk)
        if self._written + _SPACE_MARGIN > self._free:
            self._fail(i18n.t("err.up.no_space_stream", free=f"{self._free / 1e6:.0f}"))
            return
        try:
            self._out.write(chunk)
        except OSError as exc:
            self._fail(exc)

    def finish(self) -> str:
        if self._refused:
            return self._refused
        if self._out is not None:
            try:
                self._out.close()
                self._out = None
                self._tmp.replace(self._target)
                self._tmp = None
            except OSError as exc:
                self._fail(exc)
        if self._error:
            return i18n.t("err.up.save", name=self.name, detail=self._error)
        if self._zip:
            return _extract_zip_file(self._target, self.name)
        return f"saved: {self.name}"

    def abort(self) -> None:
        if self._out is not None:
            try:
                self._out.close()
            except OSError:
                pass
            self._out = None
        if self._tmp is not None:
            self._tmp.unlink(missing_ok=True)
            self._tmp = None
