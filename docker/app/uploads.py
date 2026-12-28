"""
Save products uploaded through the web interface into /data/input.

Folder-based satellite products (`.SEN3`, `.SAFE`) must be uploaded as a `.zip`.
Single-file products (`.nc`, `.he5`, `.N1`, `.L1C`, ...) are saved as-is.

Supports streaming uploads directly to disk in fixed chunks so multi-GB files
never reside in RAM.
"""
from __future__ import annotations

import io
import secrets
import shutil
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


def _is_junk(name: str) -> bool:
    """macOS Finder metadata added to zips ("__MACOSX/", "._file", ".DS_Store")."""
    parts = Path(name).parts
    return (
        not parts
        or parts[0] == "__MACOSX"
        or parts[-1].startswith("._")
        or parts[-1] == ".DS_Store"
    )


def _members(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    return [m for m in zf.infolist() if m.filename.strip() and not _is_junk(m.filename)]


def _safe_extract(zf: zipfile.ZipFile, dest: Path, members: list[zipfile.ZipInfo]) -> None:
    dest = dest.resolve()
    for m in members:
        target = (dest / m.filename).resolve()
        if target != dest and not target.is_relative_to(dest):
            raise ValueError(i18n.t("err.up.unsafe_zip", name=m.filename))
    # Refuse archives that would not fit (also stops "zip bombs" filling the disk).
    need = sum(m.file_size for m in members)
    free = shutil.disk_usage(str(dest if dest.exists() else dest.parent)).free
    if need + _SPACE_MARGIN > free:
        raise ValueError(
            i18n.t("err.up.no_space", need=f"{need / 1e6:.0f}", free=f"{free / 1e6:.0f}")
        )
    zf.extractall(dest, members=members)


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
            out = INPUT_DIR / stem
            out.mkdir(exist_ok=True)
            _safe_extract(zf, out, members)
            return f"extracted: {stem}/"
    except zipfile.BadZipFile:
        return i18n.t("err.up.extract", name=orig_name, detail=i18n.t("err.up.bad_zip"))
    except Exception as exc:
        return i18n.t("err.up.extract", name=orig_name, detail=exc)
    finally:
        tmp_zip.unlink(missing_ok=True)


def _clean_filename(filename: str) -> str:
    return Path((filename or "").replace("\\", "/")).name


def save_upload_stream(filename: str, stream: BinaryIO) -> str:
    """Persist a single file-like stream into INPUT_DIR with bounded RAM."""
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    name = _clean_filename(filename)
    if not name or name in (".", ".."):
        return i18n.t("err.up.empty_name")
    if name.startswith("."):
        return i18n.t("err.up.hidden", name=name)
    ext = Path(name).suffix.lower()

    if ext == ".zip":
        tmp_zip = INPUT_DIR / f".{Path(name).stem}.{secrets.token_hex(6)}.upload.zip"
        try:
            _copy_stream_to_path(stream, tmp_zip)
        except Exception as exc:
            tmp_zip.unlink(missing_ok=True)
            return i18n.t("err.up.save", name=name, detail=exc)
        return _extract_zip_file(tmp_zip, name)

    if ext in SINGLE_FILE_EXT:
        try:
            _copy_stream_to_path(stream, INPUT_DIR / name)
            return f"saved: {name}"
        except Exception as exc:
            return i18n.t("err.up.save", name=name, detail=exc)

    return i18n.t("err.up.type", name=name, types=", ".join(sorted(SINGLE_FILE_EXT)))


def save_uploads(uploaded_files) -> list[str]:
    """Persist uploaded file objects (supporting `.file` stream or `.getbuffer()`)."""
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    messages: list[str] = []

    for uf in uploaded_files or []:
        raw_name = getattr(uf, "filename", None) or getattr(uf, "name", "")
        if hasattr(uf, "file") and uf.file is not None:
            messages.append(save_upload_stream(raw_name, uf.file))
            continue
        messages.append(save_upload_stream(raw_name, io.BytesIO(uf.getbuffer())))

    return messages
