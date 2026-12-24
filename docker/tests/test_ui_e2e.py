"""End-to-end tests of the web UI in a real (headless) browser.

The real FastAPI app runs in a background thread on a free localhost port, with
every /data path pointed at a temporary folder and Polymer jobs replaced by a
tiny fake script. Playwright then drives the single-page interface the way a
user would. Every test gets its own app, data folders and browser session, so
each one also runs alone and in any order.

Skipped automatically when Playwright (or its Chromium) is not installed, so
the plain unit-test job keeps working. To run locally:

    pip install playwright uvicorn && python -m playwright install chromium
    pytest docker/tests/test_ui_e2e.py -v
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
uvicorn = pytest.importorskip("uvicorn")
pytest.importorskip("fastapi")

import aux_job  # noqa: E402
import credentials as cred  # noqa: E402
import i18n  # noqa: E402
import job_runner  # noqa: E402
import server  # noqa: E402
import setup_status as status  # noqa: E402
import updater  # noqa: E402
import uploads  # noqa: E402

FAKE_JOB = '''
import json, sys, time
from pathlib import Path
args = sys.argv[1:]
cfg = json.loads(Path(args[args.index("--config") + 1]).read_text())
res = Path(args[args.index("--result") + 1])
name = Path(cfg["input"]).name
print("BLOCKS_TOTAL 4", flush=True)
for i in range(4):
    print(f"Processing block: {i}", flush=True)
    time.sleep(0.15)
if "FAIL" in name:
    res.write_text(json.dumps({"rc": 1, "error": "simulated failure"}))
    sys.exit(1)
out = Path(cfg["output_dir"]) / (Path(name).stem + "_polymer.nc")
out.write_bytes(b"\\0" * 4096)
res.write_text(json.dumps({"rc": 0, "output": str(out)}))
'''

OLCI = "S3A_OL_1_EFR____20240612T094512_20240612T094812_20240613T143210_0179_113_350_2160_PS1_O_NT_003.SEN3"
MSI = "S2B_MSIL1C_20240701T101559_N0510_R065_T32TQQ_20240701T121800.SAFE"
FAILING = "S3B_OL_1_EFR____FAIL_TEST.SEN3"
PRISMA = "PRS_L1_STD_OFFL_20210721102700_20210721102705_0001.he5"


def _listening_socket() -> socket.socket:
    """Bound here and handed to uvicorn, so no other program can take the port."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    return sock


@pytest.fixture
def app(tmp_path_factory):
    root = tmp_path_factory.mktemp("polymer-e2e")
    cfg_dir, inp, out, aux = (root / n for n in ("config", "input", "output", "auxdata"))
    for d in (cfg_dir, inp, out, aux / "masks", aux / "static"):
        d.mkdir(parents=True)
    (inp / OLCI).mkdir()
    (inp / MSI).mkdir()
    (inp / FAILING).write_bytes(b"x")
    # Filename must contain "polymer_job" because job_runner._pid_alive checks
    # /proc/<pid>/cmdline on Linux to guard against PID reuse.
    fake_job = root / "fake_polymer_job.py"
    fake_job.write_text(FAKE_JOB)

    real_popen = subprocess.Popen

    def fake_popen(argv, **kw):
        if len(argv) > 1 and str(argv[1]).endswith("polymer_job.py"):
            argv = [sys.executable, str(fake_job), *argv[2:]]
        return real_popen(argv, **kw)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(server, "CONFIG_DIR", cfg_dir)
        mp.setattr(server, "LICENCE_FLAG", cfg_dir / ".polymer_licence_accepted")
        mp.setattr(server, "SKIP_CREDS_FLAG", cfg_dir / ".polymer_skip_creds")
        mp.setattr(server, "INPUT_DIR", inp)
        mp.setattr(server, "OUTPUT_DIR", out)
        mp.setattr(server, "MASKS_DIR", aux / "masks")
        # "Quit Polymer" must not SIGTERM the pytest process itself.
        mp.setattr(server, "_schedule_self_shutdown", lambda: None)
        mp.setattr(server, "_background_poll_interval", lambda: 0.3)
        mp.setattr(cred, "CONFIG_DIR", cfg_dir)
        mp.setattr(cred, "NETRC", cfg_dir / ".netrc")
        mp.setattr(cred, "CDSAPIRC", cfg_dir / ".cdsapirc")
        mp.setattr(cred, "EARTHDATA_ENC", cfg_dir / ".earthdata.enc")
        mp.setattr(cred, "SECRET_KEY_PATH", root / "secrets" / "cred.key")
        mp.setattr(status, "INPUT_DIR", inp)
        mp.setattr(status, "OUTPUT_DIR", out)
        mp.setattr(status, "CONFIG_DIR", cfg_dir)
        mp.setattr(status, "WORKDIRS_FILE", cfg_dir / "dirs.env")
        mp.setattr(status, "AUXDATA_DIR", aux / "static")
        mp.setattr(status, "cython_modules_ok", lambda: True)
        mp.setattr(status, "verify_auxdata", lambda: (True, []))
        mp.setattr(status, "auxdata_size_mb", lambda: 1024.0)
        mp.setattr(status, "free_space_mb", lambda path="/data": 50_000.0)
        mp.setattr(uploads, "INPUT_DIR", inp)
        mp.setattr(i18n, "_LANG_FILE", cfg_dir / ".polymer_lang")
        mp.setattr(updater, "CONFIG_DIR", cfg_dir)
        mp.delenv(updater.DISABLE_ENV_VAR, raising=False)
        mp.setattr(status, "app_version", lambda: "0.2.0")
        mp.setattr(
            updater,
            "_fetch_latest_release",
            lambda cur: {
                "tag": "v0.3.0",
                "latest_version": "0.3.0",
                "release_url": "https://github.com/frabolla/polymer-docker/releases/tag/v0.3.0",
                "release_title": "v0.3.0",
                "published_at": "",
                "rebuild_tier": "fast",
            },
        )
        mp.setattr(job_runner.subprocess, "Popen", fake_popen)
        job_runner.configure(out)
        aux_job.configure(out / "_run", aux)
        server._invalidate_stream_snapshot()  # nothing cached from another test
        (cfg_dir / ".polymer_licence_accepted").write_text("yes")

        sock = _listening_socket()
        port = sock.getsockname()[1]
        srv = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="warning"))
        thread = threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        deadline = time.time() + 15
        while not srv.started and time.time() < deadline:
            time.sleep(0.05)
        assert srv.started, "uvicorn did not start"
        try:
            yield {"url": f"http://127.0.0.1:{port}", "root": root}
        finally:
            job_runner.cancel(run_id=None)
            srv.should_exit = True
            thread.join(timeout=10)


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            chromium = p.chromium.launch()
        except Exception:
            try:
                chromium = p.chromium.launch(channel="chrome")
            except Exception as exc:  # no browser installed
                if os.environ.get("CI"):
                    pytest.fail(f"Chromium must be available in CI: {exc}")
                pytest.skip(f"no Chromium available for Playwright: {exc}")
        yield chromium
        chromium.close()


@pytest.fixture
def page(browser, app):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="en-US")
    pg = ctx.new_page()
    pg.set_default_timeout(10_000)
    errors = []
    pg.on("pageerror", lambda exc: errors.append(str(exc)))
    pg.goto(app["url"] + "/")
    pg.wait_for_selector(".nav-item.active")
    yield pg
    ctx.close()
    assert errors == [], "JavaScript errors in the page"


def _api(page, path, method="GET", body=None):
    return page.evaluate(
        """async ([p, m, b]) => {
            const r = await fetch(p, { method: m, headers: { "Content-Type": "application/json" },
                                       body: b === null ? undefined : JSON.stringify(b) });
            return r.json();
        }""",
        [path, method, body],
    )


def _settled(page):
    """Two animation frames: queued events (hashchange) and their re-render are done."""
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")


def _expect(locator):
    from playwright.sync_api import expect  # only when the browser tests run

    return expect(locator)


def _go(page, route):
    page.evaluate("(h) => { location.hash = h; }", route)
    _settled(page)


def _confirm(page):
    button = page.locator('[data-action="confirm-ok"]')
    button.click()
    button.wait_for(state="hidden")
    _settled(page)


def _add_prisma(page, app):
    """Put a PRISMA pair in the input folder and reload the page to list it."""
    inp = app["root"] / "input"
    (inp / PRISMA).write_bytes(b"x")
    (inp / PRISMA.replace("PRS_L1_STD_OFFL_", "PRS_L2C_STD_", 1)).write_bytes(b"x")
    page.reload()
    page.wait_for_selector(".nav-item.active")


def _launch_two_scenes(page):
    """One job that succeeds and one that fails, both finished."""
    _go(page, "#/run/scenes")
    page.locator(f'input[data-product="{OLCI}"]').check()
    page.locator(f'input[data-product="{FAILING}"]').check()
    _go(page, "#/run/essentials")
    page.locator('label.tile:has(input[data-bind="ancillary"][value="none"])').click()
    _go(page, "#/run/review")
    page.wait_for_function("document.querySelectorAll('.pf-item').length === 2")
    page.locator('[data-action="launch"]').click()
    page.wait_for_function("location.hash === '#/activity/live'")
    page.wait_for_selector("#live-mount .outcome", timeout=30_000)


def test_licence_gate_then_overview(page, app):
    (app["root"] / "config" / ".polymer_licence_accepted").unlink()
    page.reload()
    page.locator('[data-action="lang"][data-lang="en"]').click()
    page.locator("#licence-agree").check()
    page.locator("#licence-continue").click()
    page.wait_for_selector(".nav-item.active")
    assert page.locator(".nav-item.active .nav-label").inner_text() == "Overview"
    assert "BETA" not in page.content()
    assert page.locator(".flow-card").count() == 3
    # Versions must live in the sidebar footer, not under the brand subtitle.
    assert "Version" not in page.locator(".nav-brand .nav-sub").inner_text()
    nav_ver = page.locator(".nav-foot .nav-version").inner_text()
    assert "Polymer-GUI v0.2.0" in nav_ver
    assert "Polymer v5.0.0" in nav_ver
    page.wait_for_selector(".nav-foot .nav-update-pill")
    assert "Update v0.3.0" in page.locator(".nav-foot .nav-update-pill").inner_text()
    assert page.locator(".update-banner").count() == 1


def test_language_switch_in_sidebar_above_settings_with_flags(page):
    assert page.locator(".nav-foot .lang-switch [data-action='lang'] svg.flag").count() == 2
    assert page.locator(".nav-foot .lang-switch [data-lang='en']").inner_text().strip() == "ENG"
    assert page.locator(".nav-foot .lang-switch [data-lang='it']").inner_text().strip() == "ITA"
    assert page.locator('.nav-foot a[href="#/settings"]').count() == 1
    # Language selector sits immediately above the Settings link in .nav-foot.
    is_above = page.evaluate("""() => {
        const sw = document.querySelector('.nav-foot .nav-tools');
        const st = document.querySelector('.nav-foot a[href="#/settings"]');
        return Boolean(sw && st && sw.nextElementSibling === st);
    }""")
    assert is_above
    page.locator('.nav-foot .lang-switch [data-action="lang"][data-lang="it"]').click()
    page.wait_for_function("document.documentElement.lang === 'it'")
    assert page.locator('.nav-foot a[href="#/settings"] span').inner_text() == "Impostazioni"
    page.locator('.nav-foot .lang-switch [data-action="lang"][data-lang="en"]').click()
    page.wait_for_function("document.documentElement.lang === 'en'")
    assert page.locator('.nav-foot .lang-switch [data-action="lang"][data-lang="en"]').get_attribute("aria-pressed") == "true"


def test_faq_page_from_sidebar(page):
    page.locator('.nav-foot a[href="#/faq"]').click()
    page.wait_for_selector(".page-faq")
    assert page.locator(".topbar-title h1").inner_text() == "FAQ"
    assert "v4 and v5" in page.locator(".page-faq h3").inner_text()
    assert "9-16%" in page.locator(".page-faq").inner_text()
    _go(page, "#/overview")


def test_theme_cycles_and_persists(page):
    seen = [page.evaluate("document.documentElement.dataset.theme")]
    for _ in range(3):
        page.locator('[data-action="theme"]').click()
        seen.append(page.evaluate("document.documentElement.dataset.theme"))
    assert seen == ["auto", "light", "dark", "auto"]
    assert page.evaluate("localStorage.getItem('polymer_theme')") == "auto"


def test_settings_page_theme_language_and_resources(page):
    page.wait_for_selector(".nav-foot .nav-update-pill")  # the update check is done
    page.locator('.nav-foot a[href="#/settings"]').click()
    page.wait_for_function("location.hash === '#/settings'")
    page.wait_for_selector(".page-settings")
    assert page.locator("#res-max-cores").count() == 1
    assert page.locator("#res-max-ram").count() == 1
    assert page.locator("#res-default-mp").count() == 1
    assert page.locator(".page-settings [data-action='set-theme']").count() == 3
    assert page.locator(".page-settings [data-action='update-check']").count() == 1
    assert page.locator(".page-settings [data-ui='update-auto-check']").count() == 1
    assert page.locator('.page-settings a[href="https://github.com/frabolla/polymer-docker"]').count() == 1
    assert page.locator(".page-settings [data-action='lang']").count() == 0
    assert "v0.3.0" in page.locator(".page-settings").inner_text()
    _go(page, "#/overview")
    page.locator(".nav-foot .nav-update-pill").click()
    page.wait_for_function("location.hash === '#/settings'")
    page.wait_for_selector(".page-settings")

    page.locator('.page-settings [data-action="set-theme"][data-theme="dark"]').click()
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    assert page.evaluate("localStorage.getItem('polymer_theme')") == "dark"

    page.locator('.page-settings [data-action="set-theme"][data-theme="light"]').click()
    assert page.evaluate("document.documentElement.dataset.theme") == "light"

    page.locator('.page-settings [data-action="set-theme"][data-theme="auto"]').click()
    assert page.evaluate("document.documentElement.dataset.theme") == "auto"

    page.locator('.nav-foot .lang-switch [data-action="lang"][data-lang="it"]').click()
    page.wait_for_function("document.documentElement.lang === 'it'")
    assert page.locator(".nav-foot .nav-settings").inner_text() == "Impostazioni"

    page.locator('.nav-foot .lang-switch [data-action="lang"][data-lang="en"]').click()
    page.wait_for_function("document.documentElement.lang === 'en'")
    assert page.locator(".nav-foot .nav-settings").inner_text() == "Settings"


def test_setup_credentials_survive_rerender_and_roundtrip(page):
    _go(page, "#/setup")
    page.fill("#nasa-user", "e2e_user")
    page.fill("#nasa-pass", "e2e-pass")
    # A cleanup checkbox re-renders the whole page: typed values must survive.
    page.locator('input[data-ui="cleanup"][data-key="run_logs"]').check()
    assert page.input_value("#nasa-pass") == "e2e-pass"
    page.locator('input[data-ui="cleanup"][data-key="run_logs"]').uncheck()
    page.locator('[data-action="nasa-save"]').click()
    page.wait_for_function("document.querySelector('#setup-sec-2').textContent.includes('e2e_user')")
    st = _api(page, "/api/status")
    assert st["credentials"]["earthdata"] is True
    assert page.input_value("#nasa-pass") == ""
    page.locator('[data-action="nasa-remove"]').click()
    _confirm(page)
    page.wait_for_function("document.querySelector('#setup-sec-2').textContent.includes('Nothing saved yet.')")
    assert _api(page, "/api/status")["credentials"]["earthdata"] is False

    # Switch to API token mode, save, and clear again.
    page.locator('[data-action="nasa-mode"][data-mode="token"]').click()
    page.fill("#nasa-token", "e2e-nasa-bearer-token")
    page.locator('[data-action="nasa-save"]').click()
    page.wait_for_function("document.querySelector('#setup-sec-2').textContent.includes('Currently saved: API token')")
    st_tok = _api(page, "/api/status")
    assert st_tok["credentials"]["earthdata"] is True
    assert st_tok["credentials"]["earthdata_mode"] == "token"
    page.locator('[data-action="nasa-remove"]').click()
    _confirm(page)
    page.wait_for_function("document.querySelector('#setup-sec-2').textContent.includes('Nothing saved yet.')")
    assert _api(page, "/api/status")["credentials"]["earthdata"] is False


def test_setup_open_folder_buttons_and_modal(page):
    _go(page, "#/setup")
    assert page.locator('#setup-sec-3 [data-action="open-folder"]').count() == 3
    page.route("**/api/folders/open", lambda route: route.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"ok": True, "opened": True, "host_path": "/host/data/input"}),
    ))
    page.locator('#setup-sec-3 [data-action="open-folder"][data-kind="input"]').click()
    page.wait_for_function(
        "Array.from(document.querySelectorAll('.toast')).some(el => el.textContent.includes('/host/data/input'))"
    )
    page.locator('#setup-sec-3 [data-action="folders-open"][data-root="input"]').click()
    page.wait_for_selector('.modal [data-action="open-folder"]')
    page.keyboard.press("Escape")
    page.unroute("**/api/folders/open")


def test_wizard_masks_preflight_launch_and_outcome(page, app):
    _go(page, "#/run/scenes")
    assert page.locator("#product-filter").count() == 1  # filter always offered with >1 scene
    page.locator(f'input[data-product="{OLCI}"]').check()
    page.locator(f'input[data-product="{FAILING}"]').check()
    _go(page, "#/run/essentials")
    page.locator('label.tile:has(input[data-bind="ancillary"][value="none"])').click()
    _go(page, "#/run/masks")
    page.locator('label.tile:has(input[data-bind="landmask"][value="process"])').click()
    page.locator('details[data-ui="bitmask"] > summary').click()
    assert page.input_value("#p-BITMASK_INVALID") == "550"
    page.locator('label.tile:has(input[data-bind="landmask"][value="mask"])').click()
    assert page.input_value("#p-BITMASK_INVALID") == "551"

    _go(page, "#/run/review")
    page.wait_for_function("document.querySelectorAll('.pf-item').length === 2")
    page.locator('[data-action="launch"]').click()
    page.wait_for_function("location.hash === '#/activity/live'")
    page.wait_for_selector("#live-mount .outcome", timeout=30_000)
    text = page.locator("#live-mount .outcome").inner_text()
    assert "1 ok, 1 failed" in text
    assert page.locator('[data-action="rerun-failed"]').count() == 1
    assert page.locator('#live-mount .outcome [data-action="job-log-open"]').count() == 1
    page.locator('#live-mount .outcome [data-action="job-log-open"]').click()
    page.wait_for_selector(".job-log-modal-pre")
    page.wait_for_function("document.querySelector('.job-log-modal-pre').textContent.includes('Processing block')")
    page.keyboard.press("Escape")
    page.locator(".job-log-modal-pre").wait_for(state="hidden")
    cfgs = [_api(page, f"/api/jobs/{r['run_id']}/config")["cfg"] for r in _api(page, "/api/history")["rows"]]
    assert {Path(c["input"]).name for c in cfgs} == {OLCI, FAILING}
    assert all(c["ancillary"] == "none" and c["landmask"] == "mask" for c in cfgs)


def test_results_and_history_load_into_form(page):
    _launch_two_scenes(page)
    # The fake outputs hold no real datasets: serve a realistic variable list.
    page.route("**/api/outputs/*/vars", lambda route: route.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"vars": ["Rw443", "Rw560", "bitmask", "latitude", "logchl", "longitude"]}),
    ))
    _go(page, "#/results")
    page.wait_for_selector('[data-action="select-output"]')
    assert page.locator('[data-action="select-output"]').count() == 1
    assert page.locator('.results-view [data-action="open-folder"][data-kind="output"]').count() == 1
    page.wait_for_function("document.querySelectorAll('#res-var option').length > 1")
    options = page.locator("#res-var option").evaluate_all("els => els.map(e => e.value)")
    # Geolocation grids are never offered as preview variables.
    assert {"Rw443", "logchl", "bitmask"} <= set(options)
    assert not {"latitude", "longitude"} & set(options)

    # Preview generation supports the optional North-up toggle in both modes.
    preview_urls = []
    tiny_png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
        b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    def _fulfill_preview(route):
        preview_urls.append(route.request.url)
        route.fulfill(
            status=200,
            content_type="image/png",
            headers={"X-Preview-Caption": "Mock%20preview"},
            body=tiny_png,
        )

    page.route("**/api/outputs/*/preview*", _fulfill_preview)
    page.route("**/api/outputs/*/flags-preview*", _fulfill_preview)
    assert not page.is_checked("#res-north-up")
    page.locator('[data-action="preview"]').click()
    page.wait_for_selector(".viewer.has-img img")
    assert "north_up=" not in preview_urls[-1]

    page.locator("#res-north-up").check()
    page.locator('[data-action="preview"]').click()
    page.wait_for_function(
        "() => (document.querySelector('.viewer-tools a[download]')?.getAttribute('download') || '').includes('_north_up.png')"
    )
    assert "north_up=true" in preview_urls[-1]

    page.locator('[data-action="preview-mode"][data-mode="flags"]').click()
    page.locator('[data-action="preview"]').click()
    page.wait_for_selector(".viewer.has-img img")
    assert "flags-preview" in preview_urls[-1] and "north_up=true" in preview_urls[-1]

    page.unroute("**/api/outputs/*/preview*")
    page.unroute("**/api/outputs/*/flags-preview*")
    page.unroute("**/api/outputs/*/vars")

    # Both exports are clickable; a failure shows a message, not a downloaded error file.
    page.route("**/api/outputs/*/envi", lambda route: route.fulfill(
        status=200, content_type="application/zip", body=b"PK",
        headers={"Content-Disposition": 'attachment; filename="scene_envi.zip"'},
    ))
    page.route("**/api/outputs/*/geotiff*", lambda route: route.fulfill(
        status=500, content_type="application/json", body=json.dumps({"detail": "no geolocation here"}),
    ))
    with page.expect_download() as download:
        page.locator('[data-action="export"][data-kind="envi"]').click()
    assert download.value.suggested_filename == "scene_envi.zip"
    page.locator('[data-action="export"][data-kind="geotiff"]').click()
    page.wait_for_selector("text=no geolocation here")
    # A big export is streamed to disk by the browser, never fetched into the page.
    kinds = []
    page.on("request", lambda req: kinds.append(req.resource_type) if req.url.endswith("/envi") else None)

    def big_outputs(route):
        data = route.fetch().json()
        data["files"] = [{**f, "size_mb": 900} for f in data["files"]]
        route.fulfill(json=data)

    page.route("**/api/outputs", big_outputs)
    page.reload()
    page.wait_for_selector('[data-action="export"][data-kind="envi"]')
    with page.expect_download() as download:
        page.locator('[data-action="export"][data-kind="envi"]').click()
    assert download.value.url.endswith("/envi") and "fetch" not in kinds
    page.unroute("**/api/outputs")
    page.unroute("**/api/outputs/*/envi")
    page.unroute("**/api/outputs/*/geotiff*")

    _go(page, "#/activity/history")
    rows = page.locator("#hist-rows tbody tr")
    assert rows.count() == 2
    page.fill("#hist-filter", "FAIL")
    assert rows.count() == 1
    page.locator('#hist-rows [data-action="history-load"]').click()
    page.wait_for_function("location.hash === '#/run/review'")
    assert page.locator(".table tbody tr").count() == 1


def test_profiles_roundtrip_after_reset(page):
    _go(page, "#/run/scenes")
    page.locator(f'input[data-product="{OLCI}"]').check()
    _go(page, "#/run/essentials")
    page.locator('label.tile:has(input[data-bind="ancillary"][value="none"])').click()
    page.locator('[data-action="profiles-open"]').click()
    page.fill("#profile-name", "e2e profile")
    page.locator('[data-action="profile-save"]').click()
    page.wait_for_selector('[data-action="profile-load"][data-name="e2e profile"]')
    page.keyboard.press("Escape")
    page.locator('[data-action="form-reset"]').click()
    _confirm(page)
    page.wait_for_function("location.hash === '#/run/scenes'")
    assert "not chosen" in page.locator("#summary-mount").inner_text()
    page.locator('[data-action="profiles-open"]').click()
    page.locator('[data-action="profile-load"][data-name="e2e profile"]').click()
    _expect(page.locator("#summary-mount")).not_to_contain_text("not chosen")
    page.locator('[data-action="profiles-open"]').click()
    page.locator('[data-action="profile-delete"][data-name="e2e profile"]').click()
    _confirm(page)
    page.wait_for_selector('[data-action="profile-load"][data-name="e2e profile"]', state="detached")
    assert _api(page, "/api/profiles")["profiles"] == []
    page.keyboard.press("Escape")


def test_prisma_api_note_and_v4_fallback_reason(page, app):
    _add_prisma(page, app)
    _go(page, "#/run/scenes")
    page.locator(f'input[data-product="{PRISMA}"]').check()
    _go(page, "#/run/essentials")
    note = "PRISMA: Polymer v5 recommended"
    page.wait_for_selector("#f-api")
    field = page.locator(".field:has(#f-api)")
    assert note in field.inner_text()
    assert "auto → v5" in page.locator("#summary-mount").inner_text()

    # A v4-only option under Auto: the note explains why PRISMA goes to v4.
    page.select_option("#f-fmt", "hdf4")
    _expect(field).to_contain_text("will run with Polymer v4")
    assert "will run with Polymer v4" in field.inner_text()
    assert "HDF4 output" in field.inner_text()

    # Explicit v4 stays available for PRISMA (no fallback message then).
    page.select_option("#f-fmt", "netcdf4")
    page.select_option("#f-api", "v4")
    field = page.locator(".field:has(#f-api)")
    _expect(field).not_to_contain_text("will run with Polymer v4")
    assert note in field.inner_text()
    assert "will run with Polymer v4" not in field.inner_text()
    page.select_option("#f-api", "auto")
    _expect(page.locator(".field:has(#f-api)")).to_contain_text(note)
    assert note in page.locator(".field:has(#f-api)").inner_text()


def test_crop_keeps_prisma_on_v5_and_sends_olci_to_v4(page, app):
    _add_prisma(page, app)
    _go(page, "#/run/scenes")
    page.locator(f'input[data-product="{PRISMA}"]').check()
    _go(page, "#/run/tuning")
    page.fill("#p-eline", "200")
    page.locator("#p-eline").dispatch_event("change")
    _settled(page)
    _go(page, "#/run/essentials")
    assert "auto → v5" in page.locator("#summary-mount").inner_text()
    assert "will run with Polymer v4" not in page.locator(".field:has(#f-api)").inner_text()

    _go(page, "#/run/scenes")
    page.locator(f'input[data-product="{PRISMA}"]').uncheck()
    page.locator(f'input[data-product="{OLCI}"]').check()
    _go(page, "#/run/essentials")
    assert "auto → v4" in page.locator("#summary-mount").inner_text()


def test_scenes_warn_when_sensor_needs_meteo_account(page):
    # No NASA / CDS credentials are saved here: MSI (v5) needs one, OLCI does not.
    st = _api(page, "/api/status")
    assert not st["credentials"]["earthdata"] and not st["credentials"]["cds"]
    _go(page, "#/run/scenes")
    page.locator(f'input[data-product="{OLCI}"]').check()
    _settled(page)
    assert page.locator(".callout-warn:has-text('needs meteorological data')").count() == 0
    page.locator(f'input[data-product="{MSI}"]').check()
    warn = page.locator(".callout-warn:has-text('needs meteorological data')")
    _expect(warn).to_have_count(1)
    assert warn.count() == 1 and "MSI" in warn.inner_text()
    assert warn.locator('a[href="#/setup"]').count() == 1


def test_dialog_holds_the_keyboard_focus_and_gives_it_back(page):
    _go(page, "#/setup")
    page.locator('#setup-sec-3 [data-action="folders-open"][data-root="input"]').click()
    page.wait_for_selector("#wd-newfolder")
    assert page.evaluate("document.getElementById('app-root').inert") is True
    page.keyboard.press("Escape")
    assert page.evaluate("document.getElementById('app-root').inert") is False
    assert page.evaluate("[document.activeElement.dataset.action, document.activeElement.dataset.root]") == [
        "folders-open", "input",
    ]


def test_benchmark_results_and_verified_sensor_are_shown(page):
    result = {
        "engine": "numpy", "duration_s": 3, "compute": {"peak_speedup": 1.8, "peak_workers": 2}, "disk": {},
        "recommendation": {
            "single_scene": {"standard_mp": 2, "heavy_mp": 0},
            "parallel_batch": {"max_workers": 2, "multiprocessing_per_job": 1},
            "notes": [{"code": "optimal", "severity": "ok", "params": {}}],
        },
    }
    page.route("**/api/settings/benchmark/run", lambda route: route.fulfill(json={"benchmark": result}))
    _go(page, "#/settings")
    page.locator('[data-action="benchmark-run"]').click()
    page.wait_for_selector("#bench-card .bench-metrics")
    assert "1.8x" in page.locator("#bench-card").inner_text()
    assert page.locator('[data-action="benchmark-apply"]').count() == 1
    page.unroute("**/api/settings/benchmark/run")
    assert _api(page, "/api/bootstrap")["schema"]["VALIDATED_SENSORS"] == ["PRISMA"]


def test_preset_fills_the_form_with_the_values_from_the_server(page):
    _go(page, "#/run/essentials")
    page.select_option("#f-preset", "minabs2_OLCI")
    _go(page, "#/run/tuning")
    assert page.input_value("#p-min_abs") == "-2"
    assert page.input_value("#p-bands_corr") == "[443,490,510,560,620,665,754,779,865,1020]"


def test_upload_a_scene_from_the_browser(page, app):
    _go(page, "#/run/scenes")
    uploader = page.locator('details[data-ui="uploader"]')
    if uploader.get_attribute("open") is None:
        uploader.locator("summary").click()
    name = "UPLOADED_scene.nc"
    page.locator("#upload-input").set_input_files(
        files=[{"name": name, "mimeType": "application/octet-stream", "buffer": b"data"}]
    )
    page.locator('[data-action="upload-start"]').click()
    page.wait_for_selector(f'input[data-product="{name}"]')
    assert (app["root"] / "input" / name).read_bytes() == b"data"


def test_quit_writes_shutdown_request(page, app):
    page.locator('[data-action="shutdown-open"]').click()
    assert page.locator('[data-ui="shutdown-desktop"]').count() == 1
    assert page.locator('[data-ui="shutdown-close-tab"]').count() == 1
    page.locator('[data-action="shutdown-confirm"]').click()
    page.wait_for_selector(".shutdown-card")
    flag = app["root"] / "config" / ".polymer_shutdown_request"
    data = json.loads(flag.read_text())
    assert data["quit_docker_desktop"] is False
    assert data["close_browser_tab"] is False
