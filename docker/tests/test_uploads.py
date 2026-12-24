import io
import zipfile

import uploads


class FakeUpload:
    def __init__(self, name, data: bytes):
        self.name = name
        self._data = data

    def getbuffer(self):
        return self._data


def save(name: str, data: bytes, chunk: int = 4) -> str:
    """Feed an upload the way the server does, in chunks."""
    incoming = uploads.IncomingFile(name)
    for start in range(0, len(data), chunk):
        incoming.write(data[start:start + chunk])
    return incoming.finish()


def save_all(uploaded) -> list[str]:
    return [save(u.name, u.getbuffer(), chunk=65536) for u in uploaded]


def _zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_single_file_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    msgs = save_all([FakeUpload("scene.nc", b"data")])
    assert (tmp_path / "scene.nc").read_bytes() == b"data"
    assert any("saved" in m for m in msgs)


def test_zip_with_single_top_folder_extracts(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    z = _zip({"S3A_X.SEN3/a.txt": b"1", "S3A_X.SEN3/b.txt": b"2"})
    msgs = save_all([FakeUpload("S3A_X.zip", z)])
    assert (tmp_path / "S3A_X.SEN3" / "a.txt").exists()
    assert any("extracted" in m for m in msgs)


def test_zip_path_traversal_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    z = _zip({"../evil.txt": b"x", "ok.txt": b"y"})
    msgs = save_all([FakeUpload("bad.zip", z)])
    assert any("failed to extract" in m for m in msgs)
    assert not (tmp_path.parent / "evil.txt").exists()


def test_unknown_extension_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    msgs = save_all([FakeUpload("notes.docx", b"x")])
    assert any("ignored" in m for m in msgs)
    assert not (tmp_path / "notes.docx").exists()


def test_zip_from_macos_finder_ignores_metadata(tmp_path, monkeypatch):
    # Finder's "Compress" adds __MACOSX/ and ._* entries next to the product.
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    z = _zip({
        "S3A_X.SEN3/xfdumanifest.xml": b"1",
        "__MACOSX/S3A_X.SEN3/._xfdumanifest.xml": b"meta",
        "S3A_X.SEN3/._junk": b"meta",
    })
    save_all([FakeUpload("S3A_X.SEN3.zip", z)])
    assert (tmp_path / "S3A_X.SEN3" / "xfdumanifest.xml").exists()
    assert not (tmp_path / "__MACOSX").exists()
    assert not (tmp_path / "S3A_X.SEN3" / "._junk").exists()
    assert not (tmp_path / "S3A_X.SEN3" / "S3A_X.SEN3").exists()  # not nested


def test_zip_larger_than_free_space_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    monkeypatch.setattr(uploads, "_SPACE_MARGIN", 10**18)
    msgs = save_all([FakeUpload("p.zip", _zip({"P/a.txt": b"1"}))])
    assert any("free space" in m for m in msgs)
    assert not (tmp_path / "P").exists()


def test_upload_single_file(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    msg = save("scene.nc", b"hello-stream-world")
    assert msg == "saved: scene.nc"
    assert (tmp_path / "scene.nc").read_bytes() == b"hello-stream-world"
    assert not (tmp_path / ".scene.nc.part").exists()


def test_upload_zip(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    z = _zip({"S3B_Y.SEN3/xfdumanifest.xml": b"xml"})
    msg = save("S3B_Y.zip", z)
    assert msg == "extracted: S3B_Y.SEN3"
    assert (tmp_path / "S3B_Y.SEN3" / "xfdumanifest.xml").read_bytes() == b"xml"
    assert not (tmp_path / ".S3B_Y.upload.zip").exists()


def test_upload_rejects_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    # Traversal inside a streamed zip archive is rejected.
    z = _zip({"../../evil.txt": b"nope", "ok.txt": b"ok"})
    msg = save("bad.zip", z)
    assert "failed to extract" in msg
    assert not (tmp_path.parent / "evil.txt").exists()
    assert not (tmp_path.parent.parent / "evil.txt").exists()

    # Path components on the uploaded filename itself cannot escape INPUT_DIR.
    msg2 = save("../../escaped.nc", b"data")
    assert msg2 == "saved: escaped.nc"
    assert (tmp_path / "escaped.nc").read_bytes() == b"data"
    assert not (tmp_path.parent / "escaped.nc").exists()


def test_upload_empty_filename(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    assert save("", b"x") == "ignored: empty filename"
    assert save(".", b"x") == "ignored: empty filename"
    assert save("..", b"x") == "ignored: empty filename"


def test_upload_normalizes_windows_paths_and_rejects_dotfiles(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    msg_win = save(r"C:\Users\alice\data\scene.nc", b"payload")
    assert msg_win == "saved: scene.nc"
    assert (tmp_path / "scene.nc").read_bytes() == b"payload"

    msg_dot = save(".hidden.nc", b"nope")
    assert "ignored" in msg_dot
    assert not (tmp_path / ".hidden.nc").exists()


def test_aborted_upload_leaves_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    incoming = uploads.IncomingFile("scene.nc")
    incoming.write(b"half a file")
    incoming.abort()
    assert list(tmp_path.iterdir()) == []


def test_upload_stops_writing_when_the_disk_is_full(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    monkeypatch.setattr(uploads, "_SPACE_MARGIN", 10**18)
    incoming = uploads.IncomingFile("scene.nc")
    incoming.write(b"data")
    incoming.write(b"more data")  # ignored: the failure was already recorded
    assert "free space" in incoming.finish()
    assert list(tmp_path.iterdir()) == []


def test_unfinished_uploads_are_removed_at_start(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "INPUT_DIR", tmp_path)
    for name in ("scene.nc", "S3B_Y.zip"):  # the app is killed: no abort()
        uploads.IncomingFile(name).write(b"half a file")
    (tmp_path / ".S3B_Z.0123456789ab.upload.zip").write_bytes(b"x")
    mine = {"scene.nc", ".notes.part", "data.0123456789ab.part", ".hidden"}
    for name in mine:
        (tmp_path / name).write_bytes(b"keep")
    uploads.remove_unfinished()
    assert {p.name for p in tmp_path.iterdir()} == mine
