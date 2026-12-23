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
import tempfile
import zipfile
from pathlib import Path
from typing import BinaryIO

INPUT_DIR = Path("/data/input")

# Extensions accepted directly (no unzip).
SINGLE_FILE_EXT = {".nc", ".he5", ".h5", ".hdf", ".n1", ".l1c", ".csv"}

# Free space kept in reserve after a save/extraction (bytes).
_SPACE_MARGIN = 500 * 1024 * 1024
_CHUNK_SIZE = 1024 * 1024  # 1 MB streaming chunks
_MAX_MEMBERS = 50_000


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
        raise ValueError(f"too many files in the archive ({len(members)})")
    for m in members:
        target = (dest / m.filename).resolve()
        if target != dest and not target.is_relative_to(dest):
            raise ValueError(f"unsafe path in zip: {m.filename}")
    # Refuse archives that would not fit (also stops "zip bombs" filling the disk;
    # zipfile never writes more than the declared size of a member).
    need = sum(m.file_size for m in members)
    free = shutil.disk_usage(str(dest if dest.exists() else dest.parent)).free
    if need + _SPACE_MARGIN > free:
        raise ValueError(
            f"not enough free space: needs {need / 1e6:.0f} MB, "
            f"{free / 1e6:.0f} MB available"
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
            raise ValueError(f"refusing to write through a link: {item.name}")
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
                    raise ValueError(
                        f"not enough free space ({free / 1e6:.0f} MB available)"
                    )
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
                raise ValueError("the archive is empty")
            tops = {Path(m.filename).parts[0] for m in members}
            if len(tops) == 1:
                _safe_extract(zf, INPUT_DIR, members)
                return f"extracted: {next(iter(tops))}"
            if stem.startswith(".") or not stem.strip():
                raise ValueError("invalid archive name")
            out = INPUT_DIR / stem
            _safe_extract(zf, out, members)
            return f"extracted: {stem}/"
    except Exception as exc:
        return f"failed to extract {orig_name}: {exc}"
    finally:
        tmp_zip.unlink(missing_ok=True)


def _clean_filename(filename: str) -> str:
    return Path((filename or "").replace("\\", "/")).name


def save_upload_stream(filename: str, stream: BinaryIO) -> str:
    """Persist a single file-like stream into INPUT_DIR with bounded RAM."""
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    name = _clean_filename(filename)
    if not name or name in (".", ".."):
        return "ignored: empty filename"
    if name.startswith("."):
        return f"ignored {name}: hidden files are not allowed"
    ext = Path(name).suffix.lower()

    if ext == ".zip":
        tmp_zip = INPUT_DIR / f".{Path(name).stem}.{secrets.token_hex(6)}.upload.zip"
        try:
            _copy_stream_to_path(stream, tmp_zip)
        except Exception as exc:
            tmp_zip.unlink(missing_ok=True)
            return f"failed to save {name}: {exc}"
        return _extract_zip_file(tmp_zip, name)

    if ext in SINGLE_FILE_EXT:
        try:
            _copy_stream_to_path(stream, INPUT_DIR / name)
            return f"saved: {name}"
        except Exception as exc:
            return f"failed to save {name}: {exc}"

    return (
        f"ignored {name}: use a .zip for folder products, or one of "
        + ", ".join(sorted(SINGLE_FILE_EXT))
    )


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
