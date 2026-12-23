import os

import pytest

import setup_status as status


@pytest.fixture
def aux(tmp_path, monkeypatch):
    monkeypatch.setattr(status, "AUXDATA_DIR", tmp_path)
    monkeypatch.setattr(status, "AUXDATA_SENTINEL", tmp_path / "generic" / "LUT.hdf")
    for rel, min_size in status.AUXDATA_REQUIRED:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"0" * (min_size + 10))
    return tmp_path


def test_verify_ok_when_all_present(aux):
    ok, problems = status.verify_auxdata()
    assert ok and problems == []
    assert status.auxdata_present()


def test_verify_reports_missing(aux):
    (aux / "common" / "pope97.dat").unlink()
    ok, problems = status.verify_auxdata()
    assert not ok
    assert any("missing" in p and "pope97.dat" in p for p in problems)


def test_verify_reports_truncated(aux):
    (aux / "generic" / "LUT.hdf").write_bytes(b"tiny")
    ok, problems = status.verify_auxdata()
    assert not ok
    assert any("too small" in p for p in problems)


def test_free_space_positive(tmp_path):
    assert status.free_space_mb(tmp_path) > 0


def _flaky_stat(monkeypatch, doomed: str):
    """Make Path.stat raise FileNotFoundError for one file name (a mid-scan race)."""
    orig = status.Path.stat

    def stat(self, *a, **k):
        if self.name == doomed:
            raise FileNotFoundError
        return orig(self, *a, **k)

    monkeypatch.setattr(status.Path, "stat", stat)


def test_auxdata_size_tolerates_vanishing_files(aux, monkeypatch):
    """A concurrent download renaming temp files must not crash the size scan."""
    _flaky_stat(monkeypatch, "no2_climatology.hdf")
    assert status.auxdata_size_mb() > 0  # counted the rest, skipped the racer


def test_verify_auxdata_tolerates_stat_errors(aux, monkeypatch):
    _flaky_stat(monkeypatch, "LUT.hdf")
    ok, problems = status.verify_auxdata()
    assert not ok and any("LUT.hdf" in p for p in problems)  # "missing", no crash


def test_list_input_products_includes_granules(tmp_path, monkeypatch):
    monkeypatch.setattr(status, "INPUT_DIR", tmp_path)
    (tmp_path / "S3A_OL_1.SEN3").mkdir()
    (tmp_path / "scene.nc").write_text("x")
    (tmp_path / "S2A.SAFE" / "GRANULE" / "L1C_T31").mkdir(parents=True)
    (tmp_path / ".hidden").write_text("x")
    (tmp_path / "PRS_L1_STD_OFFL_x.he5").write_text("x")
    (tmp_path / "PRS_L2C_STD_x.he5").write_text("x")
    out = status.list_input_products()
    assert "S3A_OL_1.SEN3" in out
    assert "scene.nc" in out
    assert "S2A.SAFE/GRANULE/L1C_T31" in out
    assert ".hidden" not in out
    assert "PRS_L1_STD_OFFL_x.he5" in out
    assert "PRS_L2C_STD_x.he5" not in out  # companion, hidden from the list


def test_app_version_from_file(tmp_path, monkeypatch):
    monkeypatch.setenv("POLYMER_GUI_VERSION", "dev")
    monkeypatch.setattr(status, "__file__", str(tmp_path / "setup_status.py"))
    (tmp_path / "VERSION").write_text("1.2.3\n")
    assert status.app_version() == "1.2.3"


def test_polymer_version_reads_pyproject(monkeypatch):
    monkeypatch.delenv("POLYMER_VERSION", raising=False)
    assert status.polymer_version() == "5.0.0"


def test_polymer_version_shallow_container_path(tmp_path, monkeypatch):
    """When __file__ is at /app/setup_status.py (only 2 parents), it must not IndexError."""
    monkeypatch.delenv("POLYMER_VERSION", raising=False)
    monkeypatch.setattr(status, "__file__", "/setup_status.py")
    # In real container /opt/polymer/pyproject.toml exists; locally fallback returns '?' or metadata without crashing.
    res = status.polymer_version()
    assert isinstance(res, str) and len(res) > 0


def test_prisma_companion_detection(tmp_path):
    l1 = "PRS_L1_STD_OFFL_20210721102700_20210721102705_0001.he5"
    l2c = "PRS_L2C_STD_20210721102700_20210721102705_0001.he5"

    assert status.prisma_l2c_name(l1) == l2c
    assert status.prisma_l2c_name("S3A_OL_1_EFR.SEN3") is None

    (tmp_path / l1).write_bytes(b"x")
    assert status.missing_prisma_companion(tmp_path / l1) == l2c  # L2C absent

    (tmp_path / l2c).write_bytes(b"x")
    assert status.missing_prisma_companion(tmp_path / l1) is None  # both present

    (tmp_path / "scene.nc").write_bytes(b"x")
    assert status.missing_prisma_companion(tmp_path / "scene.nc") is None


def test_workdirs_default_and_override(tmp_path, monkeypatch):
    monkeypatch.setattr(status, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(status, "WORKDIRS_FILE", tmp_path / "dirs.env")
    monkeypatch.setenv("POLYMER_HOST_DIR", "/host/polymer/data")

    d = status.load_workdirs()
    assert d["input"] == "/host/polymer/data/input"
    assert d["output"] == "/host/polymer/data/output"
    assert d["custom"] is False

    status.save_workdirs("/mnt/ext/in", "  /mnt/ext/out  ")
    text = (tmp_path / "dirs.env").read_text()
    assert "POLYMER_INPUT_DIR=/mnt/ext/in" in text
    assert "POLYMER_OUTPUT_DIR=/mnt/ext/out" in text

    d = status.load_workdirs()
    assert d["input"] == "/mnt/ext/in" and d["output"] == "/mnt/ext/out"
    assert d["config"] == "/host/polymer/data/config"  # config never moves
    assert d["custom"] is True

    status.clear_workdirs()
    assert not (tmp_path / "dirs.env").exists()
    assert status.load_workdirs()["custom"] is False


def test_workdirs_no_host_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(status, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(status, "WORKDIRS_FILE", tmp_path / "dirs.env")
    monkeypatch.delenv("POLYMER_HOST_DIR", raising=False)
    d = status.load_workdirs()
    assert d["input"] == "" and d["custom"] is False


def test_workdirs_windows_host_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(status, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(status, "WORKDIRS_FILE", tmp_path / "dirs.env")
    monkeypatch.setenv("POLYMER_HOST_DIR", r"C:\Users\alice\polymer-docker\data")
    d = status.load_workdirs()
    assert d["input"] == r"C:\Users\alice\polymer-docker\data\input"
    assert d["output"] == r"C:\Users\alice\polymer-docker\data\output"
    assert d["config"] == r"C:\Users\alice\polymer-docker\data\config"


@pytest.mark.parametrize("path,reason", [
    ("", None),
    ("/Users/alice/satellite", None),
    ("/home/alice/in", None),
    ("/mnt/ext/in", None),
    ("D:\\satellite", None),
    ("C:\\Users\\alice\\sat", None),
    ("/", "root"),
    ("C:\\", "root"),
    ("/etc", "system"),
    ("/usr/local/x", "system"),
    ("/Users", "system"),
    ("C:\\Windows\\x", "system"),
    ("C:\\Users", "system"),
    ("data/in", "relative"),
    ("/home/a/../../etc", "parent"),
    ("/home/a/$HOME", "chars"),
    ('/home/a/"x', "chars"),
    ("/Users/alice/data:/etc/target:rw", "chars"),
    ("D:\\sat:ellite", "chars"),
    ("/ETC", "system"),
    ("/Etc/passwd", "system"),
    ("/users", "system"),
    ("//home", "system"),
    ("//attacker/share", "system"),
])
def test_validate_workdir(path, reason):
    assert status.validate_workdir(path) == reason


def test_save_workdirs_refuses_unsafe(tmp_path, monkeypatch):
    monkeypatch.setattr(status, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(status, "WORKDIRS_FILE", tmp_path / "dirs.env")
    with pytest.raises(ValueError, match="root"):
        status.save_workdirs("/", "")
    assert not (tmp_path / "dirs.env").exists()


def test_storage_summary_and_cleanup_preserves_protected_runs(tmp_path, monkeypatch):
    aux = tmp_path / "auxdata" / "static"
    gsw = tmp_path / "auxdata" / "gsw"
    anc = tmp_path / "ancillary"
    out = tmp_path / "output"
    run_dir = out / "_run"
    for d in (aux, gsw, anc / "METEO", anc / "ERA5", run_dir):
        d.mkdir(parents=True)

    (anc / "METEO" / "a.hdf").write_bytes(b"12345")
    (gsw / "tile.tif").write_bytes(b"123456")
    (run_dir / "old123.log").write_text("old log")
    (run_dir / "active99.log").write_text("running log")
    (run_dir / "settings.json").write_text('{"max_workers": 2}')

    monkeypatch.setattr(status, "AUXDATA_DIR", aux)
    monkeypatch.setattr(status, "ANCILLARY_DIR", anc)
    monkeypatch.setattr(status, "OUTPUT_DIR", out)

    s = status.storage_summary()
    assert s["ancillary"]["files"] == 1
    assert s["gsw_cache"]["files"] == 1
    assert s["run_logs"]["files"] == 2  # settings.json skipped

    # A job is queued or running: meteo and GSW files are left alone.
    busy = status.cleanup_storage(["ancillary"], protected_run_ids={"active99"})
    assert busy["deleted_files"] == 0 and busy["skipped"] == ["ancillary"]
    assert (anc / "METEO" / "a.hdf").is_file()

    idle = status.cleanup_storage(["ancillary"])
    res = status.cleanup_storage(["run_logs"], protected_run_ids={"active99"})
    assert idle["deleted_files"] + res["deleted_files"] == 2
    assert not (anc / "METEO" / "a.hdf").exists()
    assert (anc / "METEO").is_dir()
    assert not (run_dir / "old123.log").exists()
    assert (run_dir / "active99.log").is_file()
    assert (run_dir / "settings.json").is_file()
    assert (gsw / "tile.tif").is_file()


def test_cleanup_preserves_active_auxdata_and_protected_batches(tmp_path, monkeypatch):
    aux = tmp_path / "auxdata" / "static"
    anc = tmp_path / "ancillary"
    out = tmp_path / "output"
    run_dir = out / "_run"
    for d in (aux, anc, run_dir):
        d.mkdir(parents=True)

    (run_dir / "auxdata.json").write_text(f'{{"pid": {os.getpid()}}}')
    (run_dir / "auxdata.log").write_text("downloading...")
    (run_dir / "auxdata.lock").write_text("")
    (run_dir / "batch_live1.json").write_text("[]")
    (run_dir / "batch_done2.json").write_text("[]")

    monkeypatch.setattr(status, "AUXDATA_DIR", aux)
    monkeypatch.setattr(status, "ANCILLARY_DIR", anc)
    monkeypatch.setattr(status, "OUTPUT_DIR", out)

    res = status.cleanup_storage(
        ["run_logs"],
        protected_run_ids=set(),
        protected_batch_ids={"live1"},
    )
    assert res["deleted_files"] == 1
    assert (run_dir / "auxdata.json").is_file()
    assert (run_dir / "auxdata.log").is_file()
    assert (run_dir / "auxdata.lock").is_file()
    assert (run_dir / "batch_live1.json").is_file()
    assert not (run_dir / "batch_done2.json").exists()


def test_ram_tier_and_host_ram_env(monkeypatch):
    assert status.ram_tier(None) == "unknown"
    assert status.ram_tier(0) == "unknown"
    assert status.ram_tier(4096) == "low"
    assert status.ram_tier(8164) == "minimal"
    assert status.ram_tier(16384) == "optimal"

    monkeypatch.delenv("POLYMER_HOST_RAM_MB", raising=False)
    assert status.host_ram_mb() is None
    monkeypatch.setenv("POLYMER_HOST_RAM_MB", "16384")
    assert status.host_ram_mb() == 16384
    monkeypatch.setenv("POLYMER_HOST_RAM_MB", "invalid")
    assert status.host_ram_mb() is None


def test_product_size_bytes_and_disk_spaces(tmp_path, monkeypatch):
    inp = tmp_path / "input"
    out = tmp_path / "output"
    inp.mkdir()
    out.mkdir()
    monkeypatch.setattr(status, "INPUT_DIR", inp)
    monkeypatch.setattr(status, "OUTPUT_DIR", out)

    sen3 = inp / "S3A_OL_1.SEN3"
    sen3.mkdir()
    (sen3 / "a.nc").write_bytes(b"a" * 100)
    (sen3 / "b.nc").write_bytes(b"b" * 250)
    # Symlink loop inside directory must not cause infinite recursion or double-counting.
    (sen3 / "loop").symlink_to(sen3, target_is_directory=True)
    assert status.product_size_bytes(sen3) == 350

    l1 = inp / "PRS_L1_STD_OFFL_2024_0001.he5"
    l2c = inp / "PRS_L2C_STD_2024_0001.he5"
    l1.write_bytes(b"1" * 400)
    l2c.write_bytes(b"2" * 600)
    assert status.product_size_bytes(l1) == 1000

    assert status.same_filesystem(inp, out) is True
    ds = status.disk_spaces()
    assert ds["input_free_mb"] > 0
    assert ds["output_free_mb"] > 0
    assert ds["shared_output_data"] is True


def test_save_and_clear_workdirs_keep_other_settings(tmp_path, monkeypatch):
    env = tmp_path / "dirs.env"
    env.write_text("POLYMER_PORT=8600\nPOLYMER_DNS=9.9.9.9\nPOLYMER_INPUT_DIR=/old\n", encoding="utf-8")
    monkeypatch.setattr(status, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(status, "WORKDIRS_FILE", env)
    status.save_workdirs("/data/scenes", "")
    text = env.read_text(encoding="utf-8")
    assert "POLYMER_PORT=8600" in text and "POLYMER_DNS=9.9.9.9" in text
    assert "POLYMER_INPUT_DIR=/data/scenes" in text and "/old" not in text
    status.clear_workdirs()
    text = env.read_text(encoding="utf-8")
    assert "POLYMER_PORT=8600" in text and "POLYMER_INPUT_DIR" not in text
