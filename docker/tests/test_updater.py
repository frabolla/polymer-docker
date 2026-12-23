"""Unit and API tests for the Polymer-GUI update checker."""
import json
import time

import pytest

import updater

def test_semver_parsing_and_comparison():
    assert updater.parse_semver("0.2.0") == (0, 2, 0)
    assert updater.parse_semver("v1.10.3") == (1, 10, 3)
    assert updater.parse_semver("V2.4") == (2, 4, 0)
    assert updater.parse_semver("0.3.0-rc1") == (0, 3, 0)
    assert updater.parse_semver("dev") is None
    assert updater.parse_semver("") is None

    assert updater.is_newer_version("v0.10.0", "0.2.0") is True
    assert updater.is_newer_version("0.2.0", "0.2.0") is False
    assert updater.is_newer_version("0.1.9", "0.2.0") is False
    assert updater.is_newer_version("0.3.0", "dev") is False


def test_check_for_updates_caches_and_handles_offline(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "CONFIG_DIR", tmp_path)
    monkeypatch.delenv(updater.DISABLE_ENV_VAR, raising=False)

    calls = {"n": 0}

    def fake_fetch(cur: str):
        calls["n"] += 1
        return {
            "tag": "v0.3.0",
            "latest_version": "0.3.0",
            "release_url": "https://github.com/frabolla/polymer-docker/releases/tag/v0.3.0",
            "release_title": "v0.3.0",
            "published_at": "2026-12-04T10:00:00Z",
            "rebuild_tier": "fast",
        }

    monkeypatch.setattr(updater, "_fetch_latest_release", fake_fetch)

    res1 = updater.check_for_updates("0.2.0")
    assert calls["n"] == 1
    assert res1["update_available"] is True
    assert res1["latest_version"] == "0.3.0"
    assert res1["rebuild_tier"] == "fast"
    assert res1["status"] == "update_available"

    # Subsequent call within TTL uses cache without calling _fetch_latest_release.
    res2 = updater.check_for_updates("0.2.0")
    assert calls["n"] == 1
    assert res2["update_available"] is True

    # force=True bypasses TTL; if offline now, previous latest_version is preserved.
    def fail_fetch(cur: str):
        calls["n"] += 1
        raise OSError("network unreachable")

    monkeypatch.setattr(updater, "_fetch_latest_release", fail_fetch)
    res3 = updater.check_for_updates("0.2.0", force=True)
    assert calls["n"] == 2
    assert res3["latest_version"] == "0.3.0"
    assert res3["update_available"] is True
    assert "network unreachable" in res3["error"]

    # Up-to-date when current matches latest and error is cleared.
    monkeypatch.setattr(updater, "_fetch_latest_release", fake_fetch)
    res4 = updater.check_for_updates("0.3.0", force=True)
    assert res4["update_available"] is False
    assert res4["status"] == "up_to_date"
    assert res4["error"] == ""


def test_check_for_updates_respects_prefs_and_env(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "CONFIG_DIR", tmp_path)
    calls = {"n": 0}
    monkeypatch.setattr(
        updater,
        "_fetch_latest_release",
        lambda cur: (
            calls.__setitem__("n", calls["n"] + 1)
            or {
                "tag": "v0.3.0",
                "latest_version": "0.3.0",
                "release_url": updater.RELEASES_HTML_URL,
                "release_title": "v0.3.0",
                "published_at": "",
                "rebuild_tier": "unknown",
            }
        ),
    )

    updater.save_prefs(False)
    res = updater.check_for_updates("0.2.0")
    assert calls["n"] == 0
    assert res["auto_check"] is False
    assert res["status"] == "disabled"

    # Manual force check still works even when auto_check is False.
    res_force = updater.check_for_updates("0.2.0", force=True)
    assert calls["n"] == 1
    assert res_force["update_available"] is True

    # Environment variable disables background check cleanly.
    monkeypatch.setenv(updater.DISABLE_ENV_VAR, "1")
    cache_path = tmp_path / updater.CACHE_FILE_NAME
    cache_path.write_text(json.dumps({"checked_at": time.time() - 999999}))
    updater.save_prefs(True)
    res_env = updater.check_for_updates("0.2.0")
    assert calls["n"] == 1
    assert res_env["disabled_by_env"] is True
    assert res_env["status"] == "disabled"


def test_dev_version_never_reports_update_available(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "CONFIG_DIR", tmp_path)
    monkeypatch.delenv(updater.DISABLE_ENV_VAR, raising=False)
    monkeypatch.setattr(
        updater,
        "_fetch_latest_release",
        lambda cur: {
            "tag": "v0.3.0",
            "latest_version": "0.3.0",
            "release_url": updater.RELEASES_HTML_URL,
            "release_title": "v0.3.0",
            "published_at": "",
            "rebuild_tier": "fast",
        },
    )
    res = updater.check_for_updates("dev")
    assert res["is_dev"] is True
    assert res["update_available"] is False
    assert res["status"] == "dev"


def test_update_api_endpoints(tmp_path, monkeypatch):
    # Only this test needs the web framework; the others run without it.
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    import aux_job
    import credentials as cred
    import i18n
    import job_runner
    import server
    import setup_status as status
    import uploads

    cfg_dir = tmp_path / "config"
    inp_dir = tmp_path / "input"
    out_dir = tmp_path / "output"
    aux_dir = tmp_path / "auxdata"
    for d in (cfg_dir, inp_dir, out_dir, aux_dir):
        d.mkdir()

    monkeypatch.setattr(server, "CONFIG_DIR", cfg_dir)
    monkeypatch.setattr(server, "LICENCE_FLAG", cfg_dir / ".polymer_licence_accepted")
    monkeypatch.setattr(server, "SKIP_CREDS_FLAG", cfg_dir / ".polymer_skip_creds")
    monkeypatch.setattr(server, "INPUT_DIR", inp_dir)
    monkeypatch.setattr(server, "OUTPUT_DIR", out_dir)
    monkeypatch.setattr(server, "MASKS_DIR", aux_dir / "masks")
    job_runner.configure(out_dir)
    monkeypatch.setattr(cred, "CONFIG_DIR", cfg_dir)
    monkeypatch.setattr(cred, "NETRC", cfg_dir / ".netrc")
    monkeypatch.setattr(cred, "CDSAPIRC", cfg_dir / ".cdsapirc")
    monkeypatch.setattr(cred, "EARTHDATA_ENC", cfg_dir / ".earthdata.enc")
    monkeypatch.setattr(cred, "SECRET_KEY_PATH", tmp_path / "secrets" / "cred.key")
    monkeypatch.setattr(status, "INPUT_DIR", inp_dir)
    monkeypatch.setattr(status, "OUTPUT_DIR", out_dir)
    monkeypatch.setattr(status, "CONFIG_DIR", cfg_dir)
    monkeypatch.setattr(status, "WORKDIRS_FILE", cfg_dir / "dirs.env")
    monkeypatch.setattr(status, "AUXDATA_DIR", aux_dir / "static")
    monkeypatch.setattr(uploads, "INPUT_DIR", inp_dir)
    monkeypatch.setattr(i18n, "_LANG_FILE", cfg_dir / ".polymer_lang")
    monkeypatch.setattr(updater, "CONFIG_DIR", cfg_dir)
    monkeypatch.setattr(status, "app_version", lambda: "0.2.0")
    monkeypatch.delenv(updater.DISABLE_ENV_VAR, raising=False)
    aux_job.configure(out_dir / "_run", aux_dir)

    monkeypatch.setattr(
        updater,
        "_fetch_latest_release",
        lambda cur: {
            "tag": "v0.4.0",
            "latest_version": "0.4.0",
            "release_url": updater.RELEASES_HTML_URL,
            "release_title": "v0.4.0",
            "published_at": "",
            "rebuild_tier": "full",
        },
    )

    with TestClient(server.app, base_url="http://localhost:8501") as c:
        boot = c.get("/api/bootstrap").json()
        assert "update" in boot
        assert boot["update"]["current_version"] == "0.2.0"

        upd = c.get("/api/update").json()
        assert upd["update_available"] is True
        assert upd["latest_version"] == "0.4.0"
        assert upd["rebuild_tier"] == "full"

        prefs = c.post("/api/update/prefs", json={"auto_check": False})
        assert prefs.status_code == 200
        assert prefs.json()["auto_check"] is False


def test_asset_urls_are_limited_to_github_over_https():
    assert updater._allowed_asset_url("https://github.com/frabolla/polymer-docker/releases/download/v1/x.json")
    for bad in ("http://github.com/x", "https://github.com.evil.test/x", "file:///etc/passwd", "https://127.0.0.1/x"):
        assert not updater._allowed_asset_url(bad)


def test_latest_release_reads_the_manifest_and_rejects_foreign_links(monkeypatch):
    manifest = "https://github.com/frabolla/polymer-docker/releases/download/v0.6.0/update-manifest.json"
    asked = []

    def fake_get(url, **kw):
        asked.append(url)
        if url == manifest:
            return {"rebuild_tier": "FAST"}
        return {
            "tag_name": "v0.6.0",
            "html_url": "https://evil.test/release",
            "assets": [{"name": "update-manifest.json", "browser_download_url": manifest}],
        }

    monkeypatch.setattr(updater, "_http_get_json", fake_get)
    release = updater._fetch_latest_release("0.5.0")
    assert release["latest_version"] == "0.6.0"
    assert release["release_url"] == updater.RELEASES_HTML_URL
    assert release["rebuild_tier"] == "fast"
    assert asked[-1] == manifest


def test_no_update_notice_when_checks_are_off(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "CONFIG_DIR", tmp_path)
    monkeypatch.delenv(updater.DISABLE_ENV_VAR, raising=False)
    monkeypatch.setattr(updater, "_fetch_latest_release", lambda cur: {"tag": "v9.0.0", "latest_version": "9.0.0"})
    assert updater.check_for_updates("0.5.0")["update_available"] is True
    updater.save_prefs(False)
    silent = updater.check_for_updates("0.5.0")
    assert silent["update_available"] is False and silent["status"] == "disabled"
    assert updater.check_for_updates("0.5.0", force=True)["update_available"] is True


def test_skipping_a_release_that_needed_a_full_rebuild_is_reported():
    cache = {"latest_version": "0.7.0", "rebuild_tier": "fast", "last_full_rebuild_version": "0.6.0"}
    prefs = {"auto_check": True}
    assert updater._build_response("0.5.0", cache, prefs=prefs)["rebuild_tier"] == "full"
    assert updater._build_response("0.6.0", cache, prefs=prefs)["rebuild_tier"] == "fast"


def test_redirects_are_followed_only_to_github(monkeypatch):
    handler = updater._CheckedRedirect()
    request = updater.urllib.request.Request("https://github.com/a")
    ok = handler.redirect_request(request, None, 302, "Found", {}, "https://objects.githubusercontent.com/x")
    assert ok.full_url == "https://objects.githubusercontent.com/x"
    for bad in ("http://github.com/x", "https://evil.test/x", "file:///etc/passwd"):
        with pytest.raises(updater.urllib.error.HTTPError):
            handler.redirect_request(request, None, 302, "Found", {}, bad)


def test_http_get_json_accepts_only_a_json_object(monkeypatch):
    class Response:
        status = 200

        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, limit=None):
            return self.body

    seen = {}

    class Opener:
        def __init__(self, body):
            self.body = body

        def open(self, request, timeout=None):
            seen["agent"] = request.get_header("User-agent")
            return Response(self.body)

    for body, ok in ((b'{"a": 1}', True), (b"[1, 2]", False), (b"not json", False)):
        monkeypatch.setattr(updater.urllib.request, "build_opener", lambda *h, _b=body: Opener(_b))
        if ok:
            assert updater._http_get_json("https://api.github.com/x", user_agent="t") == {"a": 1}
            assert seen["agent"] == "t"
        else:
            with pytest.raises(ValueError):
                updater._http_get_json("https://api.github.com/x", user_agent="t")
