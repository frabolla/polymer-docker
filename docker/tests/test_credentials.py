import netrc
import os
import stat
import subprocess
from pathlib import Path

import pytest

import credentials as cred


@pytest.fixture
def cfgdir(tmp_path, monkeypatch):
    sec_dir = tmp_path / "secrets"
    monkeypatch.setattr(cred, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(cred, "NETRC", tmp_path / ".netrc")
    monkeypatch.setattr(cred, "CDSAPIRC", tmp_path / ".cdsapirc")
    monkeypatch.setattr(cred, "EARTHDATA_ENC", tmp_path / ".earthdata.enc")
    monkeypatch.setattr(cred, "SECRET_KEY_PATH", sec_dir / "cred.key")
    return tmp_path


def test_earthdata_roundtrip_encrypted_and_perms(cfgdir):
    cred.write_earthdata("alice", "s3cret")
    assert cred.read_earthdata() == {"mode": "password", "login": "alice", "password": "s3cret"}

    enc_path = cfgdir / ".earthdata.enc"
    assert enc_path.is_file()
    assert stat.S_IMODE(enc_path.stat().st_mode) == 0o600
    raw = enc_path.read_text(encoding="utf-8")
    assert "alice" not in raw and "s3cret" not in raw
    assert not (cfgdir / ".netrc").exists()

    key_path = cfgdir / "secrets" / "cred.key"
    assert key_path.is_file()
    assert stat.S_IMODE(key_path.stat().st_mode) == 0o600

    cred.clear_earthdata()
    assert not enc_path.exists()
    assert cred.read_earthdata() == {}


def test_earthdata_token_roundtrip_and_runtime_env(cfgdir, monkeypatch):
    tok = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.mock-token-value"
    cred.write_earthdata_token(tok)
    assert cred.read_earthdata() == {"mode": "token", "token": tok}
    raw = (cfgdir / ".earthdata.enc").read_text(encoding="utf-8")
    assert tok not in raw

    st = cred.status()
    assert st == {"earthdata": True, "earthdata_mode": "token", "earthdata_login": "", "cds": False}

    cred.write_cds("CDS123")
    old_home = os.environ.get("HOME")
    old_path = os.environ.get("PATH")
    fake = cfgdir / "fake-wget"
    fake.write_text('#!/bin/sh\nprintf %s "${WGETRC:-none}"\n')
    fake.chmod(0o755)
    monkeypatch.setattr(cred.shutil, "which", lambda _name: str(fake))
    with cred.earthdata_runtime_env():
        wrapper = Path(os.environ["PATH"].split(os.pathsep)[0]) / "wget"
        wgetrc = wrapper.parent.parent / ".wgetrc-token"
        assert stat.S_IMODE(wgetrc.stat().st_mode) == 0o600
        assert f"header = Authorization: Bearer {tok}" in wgetrc.read_text(encoding="utf-8")
        assert os.environ["CDSAPI_RC"] == str(cfgdir / ".cdsapirc")

        def seen(*urls):
            return subprocess.check_output([str(wrapper), "-q", *urls], text=True)

        assert seen("https://oceandata.sci.gsfc.nasa.gov/ob/getfile/x") == str(wgetrc)
        for url in (
            "http://oceandata.sci.gsfc.nasa.gov/x",
            "https://example.com/x",
            "https://evil.example/?u=.nasa.gov",
            "https://nasa.gov.evil.example/x",
            "https://urs.earthdata.nasa.gov@evil.example/x",
        ):
            assert seen(url) == "none", url
    assert os.environ.get("HOME") == old_home
    assert os.environ.get("PATH") == old_path
    assert not wgetrc.exists()


def test_earthdata_preserves_other_machines_and_migrates_legacy(cfgdir):
    (cfgdir / ".netrc").write_text(
        "machine example.com login x password y\n"
        "machine urs.earthdata.nasa.gov login legacy_user password legacy_pw\n"
    )
    migrated = cred.read_earthdata(migrate=True)
    assert migrated == {"mode": "password", "login": "legacy_user", "password": "legacy_pw"}
    text = (cfgdir / ".netrc").read_text(encoding="utf-8")
    assert "example.com" in text and "urs.earthdata.nasa.gov" not in text

    cred.write_earthdata("alice", "pw")
    text2 = (cfgdir / ".netrc").read_text(encoding="utf-8")
    assert "example.com" in text2 and "urs.earthdata.nasa.gov" not in text2


def test_cds_roundtrip(cfgdir):
    cred.write_cds("KEY123")
    assert cred.read_cds()["key"] == "KEY123"
    assert cred.read_cds()["url"].startswith("http")
    cred.clear_cds()
    assert cred.read_cds() == {}


def test_status_summary(cfgdir):
    assert cred.status() == {
        "earthdata": False,
        "earthdata_mode": "",
        "earthdata_login": "",
        "cds": False,
    }
    cred.write_earthdata("bob", "pw")
    cred.write_cds("k")
    s = cred.status()
    assert s == {"earthdata": True, "earthdata_mode": "password", "earthdata_login": "bob", "cds": True}


@pytest.mark.parametrize("pw", ["my pass#1", 'q"uo\\te', "back\\slash end"])
def test_earthdata_special_chars_roundtrip(cfgdir, pw):
    cred.write_earthdata("alice", pw)
    assert cred.read_earthdata() == {"mode": "password", "login": "alice", "password": pw}
    with cred.earthdata_runtime_env():
        tmp_netrc = Path(os.environ["HOME"]) / ".netrc"
        entry = netrc.netrc(str(tmp_netrc)).authenticators(cred.EARTHDATA_MACHINE)
        assert entry[0] == "alice" and entry[2] == pw
    assert not tmp_netrc.exists()


def test_tampered_ciphertext_returns_empty(cfgdir):
    cred.write_earthdata("alice", "s3cret")
    enc = cfgdir / ".earthdata.enc"
    enc.write_text('{"v": 1, "mac": "0000", "ct": "AAAA"}', encoding="utf-8")
    assert cred.read_earthdata() == {}


def test_line_breaks_are_rejected(cfgdir):
    with pytest.raises(ValueError):
        cred.write_earthdata("alice", "pw\nmachine evil.example login x password y")
    with pytest.raises(ValueError):
        cred.write_earthdata_token("tok\nheader = X-Evil: 1")
    with pytest.raises(ValueError):
        cred.write_cds("KEY\nurl: https://evil.example")
    assert not (cfgdir / ".earthdata.enc").exists()
    assert not (cfgdir / ".netrc").exists()
    assert not (cfgdir / ".cdsapirc").exists()


def test_test_earthdata_bearer_token(monkeypatch):
    seen = {}

    class _Resp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): pass

    def fake_urlopen(req, timeout=None):
        seen["url"] = req.full_url
        seen["auth"] = req.get_header("Authorization")
        return _Resp()

    monkeypatch.setattr(cred, "_open_authenticated", fake_urlopen)
    assert cred.test_earthdata(token="my-jwt-token") == ("ok", "")
    assert seen["url"] == "https://urs.earthdata.nasa.gov/api/users/tokens"
    assert seen["auth"] == "Bearer my-jwt-token"


def test_cds_file_is_private(cfgdir):
    cred.write_cds("KEY123")
    assert stat.S_IMODE((cfgdir / ".cdsapirc").stat().st_mode) == 0o600


def test_multiline_netrc_migration_strips_plaintext_credentials(cfgdir):
    (cfgdir / ".netrc").write_text(
        "machine other.example.org\n"
        "  login other_user\n"
        "  password other_secret\n"
        "machine urs.earthdata.nasa.gov\n"
        "  login nasa_user\n"
        "  password nasa_super_secret\n"
        "machine third.example.org login u3 password p3\n",
        encoding="utf-8",
    )
    migrated = cred.read_earthdata(migrate=True)
    assert migrated == {"mode": "password", "login": "nasa_user", "password": "nasa_super_secret"}
    remaining = (cfgdir / ".netrc").read_text(encoding="utf-8")
    assert "urs.earthdata.nasa.gov" not in remaining
    assert "nasa_user" not in remaining
    assert "nasa_super_secret" not in remaining
    assert "other.example.org" in remaining and "other_secret" in remaining
    assert "third.example.org" in remaining and "p3" in remaining


def test_token_credentials_still_detected_inside_runtime_env(tmp_path, monkeypatch):
    """When HOME is redirected inside earthdata_runtime_env(), has_earthdata() still works."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(cred, "CONFIG_DIR", cred._DEFAULT_CONFIG_DIR)
    monkeypatch.setattr(cred, "NETRC", cred._DEFAULT_CONFIG_DIR / ".netrc")
    monkeypatch.setattr(cred, "CDSAPIRC", cred._DEFAULT_CONFIG_DIR / ".cdsapirc")
    monkeypatch.setattr(cred, "EARTHDATA_ENC", cred._DEFAULT_CONFIG_DIR / ".earthdata.enc")
    monkeypatch.setattr(cred, "SECRET_KEY_PATH", tmp_path / "sec" / "cred.key")

    monkeypatch.setattr(cred.shutil, "which", lambda _name: "/usr/bin/wget")
    cred.write_earthdata_token("tok-abc-123")
    inside = {}

    def probe():
        inside["has"] = cred.has_earthdata()
        inside["ed"] = cred.read_earthdata(migrate=False)
        inside["token_file"] = (Path(os.environ["HOME"]) / ".wgetrc-token").is_file()
        return "done"

    assert cred.run_with_earthdata(probe) == "done"
    assert inside["has"] is True
    assert inside["ed"] == {"mode": "token", "token": "tok-abc-123"}
    assert inside["token_file"] is True
