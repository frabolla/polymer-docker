"""Bundled auxiliary tables (docker/auxdata) that eotools can no longer download."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "docker" / "auxdata"

# file -> (rows eotools' absorption_MTL.csv skips, first wavelength, last wavelength)
TABLES = {
    "common/k_no2.txt": (17, 200.0, 2450.0),
    "common/k_o3_anderson.txt": (19, None, 2551.0),
}


def _data_rows(path: Path) -> list[tuple[float, float]]:
    lines = path.read_text(encoding="ascii").splitlines()
    end = next(i for i, line in enumerate(lines) if line.strip() == "/end_header")
    rows = []
    for line in lines[end + 1:]:
        if line.strip():
            wav, value = line.split()
            rows.append((float(wav), float(value)))
    return rows


def test_seed_tables_are_complete_seabass_tables():
    for rel, (_skip, first, last) in TABLES.items():
        path = SEED / rel
        assert path.is_file(), rel
        text = path.read_text(encoding="ascii")
        # k_no2.txt starts with an empty line, as served by NASA: keep it, since
        # eotools' fixed skiprows value counts it.
        assert text.lstrip("\n").startswith("/begin_header"), rel
        assert "\r" not in text, f"{rel} must keep LF line endings"
        rows = _data_rows(path)
        assert len(rows) > 2000, rel
        wavs = [w for w, _ in rows]
        assert wavs == sorted(wavs), rel
        if first is not None:
            assert wavs[0] == first, rel
        assert wavs[-1] == last, rel
        assert all(v >= 0 for _, v in rows), rel


def test_seed_tables_match_pinned_eotools_skiprows():
    """The pinned eotools reads these with pandas and a fixed skiprows value."""
    import pytest

    pd = pytest.importorskip("pandas")
    for rel, (skip, _first, last) in TABLES.items():
        df = pd.read_csv(
            SEED / rel, skiprows=skip, engine="python", dtype=float,
            index_col=False, sep=" ", names=["Wavelength", "Value"],
        )
        assert len(df) == len(_data_rows(SEED / rel)), rel
        assert df["Wavelength"].iloc[-1] == last, rel


def test_seed_tables_installed_by_image_and_entrypoint():
    dockerfile = (ROOT / "docker" / "Dockerfile").read_text(encoding="utf-8")
    entrypoint = (ROOT / "docker" / "entrypoint.sh").read_text(encoding="utf-8")
    assert "COPY docker/auxdata/ /opt/polymer-seed/auxdata/" in dockerfile
    assert "/opt/polymer-seed/auxdata" in entrypoint
    assert "/data/auxdata/static/" in entrypoint
    # never overwrite a table the user already has
    assert '[ ! -e "$dest" ]' in entrypoint
