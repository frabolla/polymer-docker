# CLAUDE.md — project context

Read this first. It is the handoff for continuing the project in a new session.

## 1. What this repository is

`frabolla/polymer-docker` is a **fork** of the open-source **Polymer** atmospheric
correction algorithm by HYGEOS (upstream remote `upstream` →
<https://github.com/hygeos/polymer>).

The fork adds **one thing**: a Docker container with a graphical web interface so
non-technical users can run Polymer without a Python/conda environment or the
command line. **`polymer/` is upstream and is NOT modified here** — the fork only
touches `docker/`, `.github/workflows/`, `CLAUDE.md`, `README.md`, `.gitignore`,
`VERSION`.

Author of the packaging: **Francesco Tarini (@frabolla)** — credited in the UI
(sidebar, Guide tab, licence page) and the README.

### Licence constraint (hard rule)

`LICENCE.TXT` §2: Polymer may not be transferred/redistributed to third parties
"in any form". Therefore:

- **Never publish a pre-built image** to any registry (GHCR, Docker Hub…). Only
  the build recipe is shipped; every user builds locally and accepts the terms
  on first run (shown in the app).
- CI builds the image to catch breakage but **must never push** it.

## 2. Current status (2026-09-24, `v0.2.0`)

**Released:** `v0.1.0` (2026-09-07, `4cf431f`) and **`v0.2.0`** (2026-09-24):
PRISMA real-data support, ERA5/CDS path, background auxdata download, first-run
setup page, land handling (mask/process/gsw), explicit meteo source, and the
2026-09-24 bug/security review (PR #1 — see §7 item 10b) plus the CI smoke-test
fix. Tagged on the owner's request before the testers re-ran the launchers (see
"NOT verified"). Created with the `release` workflow (below). `origin` has only
`master`.

**CI is green for the first time** (run #26, 2026-09-24): `test` + native
amd64/arm64 builds + smoke test, ~10 min. Every earlier run (#2–#24) was
cancelled: the smoke test ran the image without `--entrypoint`, so
`entrypoint.sh` started Streamlit and the job hung until the 90-min timeout.
Fixed with `--entrypoint micromamba` + `timeout-minutes: 10` on that step.

**Verified working:**
- Image builds natively on amd64 and arm64 (multi-stage, locally and in CI);
  84-test pytest suite passes (`test_quicklook.py` is skipped where
  xarray/netCDF4 are absent, e.g. the lean CI `test` job; it runs in the image).
- 2026-09-24 review fixes checked in a locally built amd64 image run as
  `POLYMER_UID=1000` (Playwright): Streamlit runs as uid 1000, no root-owned
  files left in `data/`, the CDS key is absent from the page HTML, the folders
  dialog refuses `/` and accepts a home folder, and with a (simulated) running
  job the History/Guide/Setup tabs render and the page leaves the running state
  by itself when the job ends. `wget` verified to read a quoted `.netrc` password.
- Container starts, `/_stcore/health` OK, UI loads in EN and IT, language
  persists, licence gate. First launch shows the focused one-time setup page
  (no tabs); once modules + auxdata + a credential are all present it switches
  to the 5-tab layout (Processing first and bold). Verified both states + the
  sidebar footer + the polymer-chain logo + the "change folders" dialog render.
- Credential files written `0600`, `/data/config` is `0700`.
- `from polymer.main import run_atm_corr` imports cleanly.
- **Full end-to-end run — SUCCEEDED** (2026-09-08, arm64, image `test-e2e`).
  Real PRISMA pair `PRS_L1_STD_OFFL_20260704102046…he5` + `PRS_L2C_STD_…`
  (~2.4 GB) in `data/input/`, **Copernicus CDS / ERA5** key in the Setup tab,
  `ancillary="ERA5"`, `fmt="netcdf4"`, `multiprocessing=1`. cdsapi fetched the
  two bracketing ERA5 hours into `data/ancillary/ERA5/`, Polymer processed 10
  blocks in ~1 min, wrote a **46.7 MB Level-2 NetCDF**
  (`…he5.polymer.nc`, 70 data vars, dims `height=1000 width=1000`, `Rw406…Rw977`
  band vars). `job_runner` history row `result: ok`, `duration_s ≈ 140`.
- **Results tab preview against that real Level-2**: `quicklook.list_2d_vars`
  returned all 70 maps; `make_png` auto-RGB matched PRISMA bands by nearest
  wavelength (665→Rw664, 560→Rw559, 443→Rw446) and produced a sensible water
  RGB; `make_png(var="logchl")` produced the map+histogram. Task B confirmed on
  real data (the old exact-name band lookup would have failed here).
- **Windows/amd64 confirmed working too** (Alice, 2026-09-08/12): built and ran a
  real PRISMA job end-to-end on Windows 11 + Docker Desktop/WSL2. Along the way,
  fixed on that platform: BuildKit's 10 s Docker Hub timeout during build (launcher
  now pre-pulls the base image with retries), container DNS breakage during the
  auxdata download (`docker-compose.yml` `dns: [8.8.8.8, 1.1.1.1]`), a stale
  `.lock` file aborting the auxdata download (`aux_job.clear_stale_locks()`), and
  a TOCTOU crash in `auxdata_size_mb()`/`verify_auxdata()` racing the download.
- `apply_land_mode()` verified to set `Params(...).BITMASK_INVALID == 550` for
  "process" (unit + in-image check); **not yet verified against a real run**
  whether land pixels in the output actually come out non-NaN (see §7 item 1 and
  the new item 11 TODO).
- Sidebar footer HTML bug (raw `**`/`[]()` shown instead of rendered markdown)
  fixed and confirmed on screen.

**NOT verified:**
- **The launchers after the 2026-09-24 review** on real machines: macOS/arm64
  (Francesco) and Windows/WSL2 (Alice). Docker Desktop paths should be unchanged
  (no POLYMER_UID is passed there, the app stays root), but nobody has run them.
  The Linux uid-drop path was only exercised in a cloud sandbox.
- A real Polymer run since the review (new preflight checks, output-name
  sanitising, fragment-based progress panel) — only unit tests + a simulated job.
- NASA Earthdata path end-to-end (only the CDS/ERA5 path has had a full run).
  `Ancillary_NASA` + `.netrc` still only seen failing on a bad login.
- `credentials.test_earthdata` / `test_cds` against real valid accounts (only the
  401/"bad" path was seen). They are best-effort and never block saving.
- The Streamlit theme colours (light theme is applied; the teal primaryColor was
  not pixel-checked).
- "Land handling = process" and "= gsw" have not been run end-to-end against a
  real product to confirm the output actually contains corrected land pixels
  (only the `Params.BITMASK_INVALID` wiring was checked, not a full Polymer run).

## 3. File map (`docker/`)

```
docker/
  Dockerfile                 TWO stages. builder: apt git+make+build-essential,
                             solve the env (TARGETARCH → env file), compile
                             Cython. final: apt only ca-certificates curl wget
                             tini, COPY --from=builder the env + /opt/polymer.
                             Image 4.04 GB (was 4.95). final ENV also caps BLAS
                             thread pools (OPENBLAS/MKL/NUMEXPR/NUMBA_NUM_THREADS
                             =1, matching the existing OMP=1) and sets
                             MALLOC_ARENA_MAX=2 — idle RSS ~150 MB vs ~300.
  docker-compose.yml         service "polymer"; port 127.0.0.1:8501; binds
                             ../data/{auxdata,ancillary,config} plus
                             ${POLYMER_INPUT_DIR:-../data/input} and
                             ${POLYMER_OUTPUT_DIR:-../data/output} (the UI's
                             "change folders" dialog writes config/dirs.env; the
                             launcher passes it via `docker compose --env-file`).
                             env POLYMER_HOST_DIR (host path of data/, set by the
                             launchers) → shown in "Working folders". dns:
                             [8.8.8.8, 1.1.1.1] (WSL2/VPN often breaks the
                             container's DNS → "Name or service not known"; all
                             hosts Polymer needs are public). shm_size 1gb (was
                             2gb); commented mem_limit; healthcheck on
                             /_stcore/health
  environment.yml (repo root)  exact conda linux-64 lock (amd64) — UPSTREAM file
  docker/environment.arm64.yml input spec for aarch64; keep in sync with
                             pyproject.toml [tool.pixi.deps] and environment.yml.
                             Used to generate docker/conda-linux-aarch64.lock
                             (@EXPLICIT lockfile consumed by Dockerfile). pyepr
                             is pip (no conda-forge aarch64 build).
  Dockerfile.dockerignore    trims the build context (excludes docker/tests/ etc.)
  entrypoint.sh              mkdir /data/* incl. /data/ancillary/METEO; chmod
                             0700 /data/config, 0600 the credential files;
                             if POLYMER_UID/GID are set (the macOS/Linux launcher
                             sets them on Linux only) chown root-owned files under
                             /data to them and drop privileges with `setpriv`;
                             otherwise (Docker Desktop macOS/Windows) stays root.
                             cd /app; exec `streamlit run`
  app/
    .streamlit/config.toml   light theme, toolbarMode=minimal, maxUploadSize=2048
    streamlit_app.py         the whole UI. is_configured() gates the layout:
                             NOT configured -> render_first_run() (focused
                             one-time setup page, no tabs); configured -> tabs in
                             priority order Processing / Results / Setup / History
                             / Guide, with Processing bold as the primary one.
                             Header: inline-SVG mark of a water drop drawn as a
                             polymer chain (no official Polymer logo ships).
                             render_sidebar() carries the fork note + the (small)
                             Francesco Tarini attribution at the sidebar bottom.
                             render_last_result() = success panel + chime +
                             download (bytes via the cached _file_bytes).
                             render_running() and _aux_running_panel() are
                             @st.fragment(run_every=2): only they refresh, so the
                             other tabs stay rendered during a job (a full-page
                             `time.sleep; st.rerun()` loop inside tab 1 used to
                             stop the later tabs from rendering). The CDS key
                             field is type=password and never pre-filled.
                             render_folders() shows the host paths with
                             copy buttons + a "change input/output folders"
                             st.dialog (_workdirs_dialog).
    i18n.py                  t() + EN/IT string table (_STRINGS); language saved
                             in /data/config/.polymer_lang
    sound.py                 chime_wav_bytes(): a short success WAV built in
                             memory for st.audio(autoplay=True) (no audio asset)
    params_schema.py         structural param data only. OUTPUT_FORMATS =
                             ["hdf4", "netcdf4"] (HDF default). ANCILLARY_SOURCES
                             = ["NASA","ERA5","none"] — no "auto" (the meteo
                             source is an explicit per-run choice; the UI
                             selectbox has index=None). LANDMASK_MODES =
                             ["mask","process","gsw"]; BITMASK_INVALID_PROCESS_LAND
                             = 2+4+32+512 (Polymer's 551 default minus LAND).
    polymer_job.py           subprocess: builds Level1/Level2, calls
                             polymer.main.run_atm_corr (v4 API). resolve_sensor(),
                             _auto_ancillary_kind() (kept for old cfgs; never
                             assumes NASA). Land handling (cfg["landmask"]):
                             _resolve_landmask() -> Level1 landmask kwarg (mask ->
                             _KEEP; process -> None; gsw -> GSW(directory=
                             /data/auxdata/gsw)) for _LANDMASK_SENSORS = olci/msi/
                             meris/prisma/hico/landsat8; apply_land_mode() adds
                             pk["BITMASK_INVALID"]=550 for "process" (PRISMA reads
                             LAND from its own LandCover_Mask, so dropping the
                             geographic mask alone is not enough — Polymer skips
                             any pixel where bitmask & BITMASK_INVALID). _KEEP
                             sentinel; _preflight() also checks the GSW dataset.
                             safe_output_name(): output_name is reduced to a
                             bare file name (no path traversal); _preflight()
                             refuses an output equal to the input and a chosen
                             NASA/ERA5 source without its saved credential.
                             NOTE: landmask is a Level1 constructor kwarg, NOT a
                             run_atm_corr kwarg — `landmask=...` in Advanced
                             params is silently ignored by Polymer.
    job_runner.py            one detached job at a time + queue; state in
                             /data/output/_run/; _Lock = fcntl.flock on
                             _run/.lock (kernel-released, no stale-lock logic);
                             cancel() never overwrites a result the job wrote;
                             poll() heartbeat; _prune(); failed_cfgs();
                             configure() for tests
    setup_status.py          verify_auxdata(), free_space_mb(),
                             list_input_products() (hides PRS_L2C_STD_*, adds
                             */GRANULE/*), prisma_l2c_name(),
                             missing_prisma_companion(), app_version(),
                             load_workdirs()/save_workdirs()/clear_workdirs()
                             (input/output host-path override -> config/dirs.env)
                             validate_workdir(): the override becomes a rw bind
                             mount, so relative paths, whole disks, system dirs,
                             `..` and `$ " ' ` #`/control chars are refused
                             (save_workdirs raises ValueError(reason code),
                             i18n "folders.invalid.<code>")
    credentials.py           read/write ~/.netrc (NASA) and ~/.cdsapirc (CDS);
                             files created 0600 atomically (_write_private);
                             netrc tokens with spaces/#/quotes are written quoted
                             (wget + Python netrc both accept it); line breaks /
                             control chars rejected (invalid_credential_chars);
                             test_earthdata()/test_cds() best-effort HTTP checks
    uploads.py               st.file_uploader handler: .zip → safe-extract,
                             single-file products saved as-is. macOS Finder junk
                             (__MACOSX/, ._*, .DS_Store) is skipped, so a Finder
                             zip is not nested one level too deep; extraction is
                             refused if it would not fit on disk (+500 MB margin)
    quicklook.py             list_2d_vars(), make_png(path, out, var=None);
                             nearest-wavelength band match (±20 nm). Used only
                             for the optional "quick visual check" in Results —
                             Polymer's deliverable is the corrected file, not a
                             map. The per-variable / histogram map-builder UI was
                             removed.
    aux_job.py               background download of the static auxdata: detached
                             `python -m polymer.get_auxdata`, state in
                             /data/output/_run/auxdata.*; start()/status()/
                             cancel()/clear(); worker mode `aux_job.py --run`.
                             clear_stale_locks() deletes orphaned *.lock / *.tmp
                             under /data/auxdata before each attempt (a killed
                             download leaves core's LockFile behind → the next
                             run otherwise dies with "Timeout on Lockfile"); the
                             worker also retries once. _dns_ok() checks
                             download.hygeos.com resolves before downloading;
                             result.json carries error="dns"|"incomplete"|"" and
                             the UI translates it (config.aux_dns).
  launchers/
    Start-Polymer-macOS-Linux.command / Start-Polymer-Windows.bat
       Pre-pull `mambaorg/micromamba:1.5-jammy@sha256:210b5453...` (retry ×3) before the build —
       BuildKit's `load metadata` step gives Docker Hub only ~10 s and fails the
       whole build on a slow/blocked network; `docker pull` retries and warns
       about VPN/proxy. The build itself is retried once. Also export
       POLYMER_HOST_DIR and, if data/config/dirs.env exists, add
       `--env-file data/config/dirs.env`.
  README_DOCKER.md / .it.md   reference docs (EN/IT)
  HOWTO.md / .it.md           click-by-click first-Docker-user guide (EN/IT)
  tests/                      pytest suite (no Docker needed) — CI `test` job
.github/workflows/docker-build.yml   test job → build on ubuntu-latest +
                             ubuntu-24.04-arm (native, both arches, every push);
                             concurrency group; NEVER pushes the image. Smoke test
                             MUST pass --entrypoint (the image entrypoint ignores
                             its args and starts Streamlit, which never exits)
.github/workflows/release.yml  manual (workflow_dispatch: version, title):
                             checks VERSION == tag, then `gh release create`
                             with .github/release-notes/<tag>.md + the HOWTO
                             guides attached. Source only, never an image.
                             To release: bump VERSION, add the notes file, push
                             to master, run the workflow (works from a cloud
                             session via the GitHub tools' run_workflow).
VERSION                     "0.2.0" — read by app_version() (COPYd to /app/VERSION)
```

## 4. Key technical decisions & gotchas

- **Polymer API**: v4 `run_atm_corr(Level1(...), Level2(...))` — `Level2` is the
  OUTPUT object. Covers OLCI, MSI, MERIS, MODIS, VIIRS, SeaWiFS, PRISMA,
  Landsat-8, HICO. v5 (`main_v5.run_polymer`) is OLCI/PACE/HYPSO only → not used.
- **`DIR_DATA=/data` is required at build & runtime**: `polymer/params.py` calls
  `core.env.getdir`, which *raises* if a fallback dir is missing. `DIR_DATA`,
  `DIR_POLYMER_AUXDATA`, `DIR_POLYMER_ANCILLARY`, `HOME` are all ENV in the
  Dockerfile; the dirs are created (Dockerfile + entrypoint).
- **Bind mounts shadow build-time dirs.** Anything the container needs under
  `/data/*` at runtime must be created by `entrypoint.sh` (runs after mounts),
  not just the Dockerfile. This is why `/data/ancillary/METEO` is in the
  entrypoint.
- **Auxiliary data (~1 GB, incl. `LUT.hdf` ≈ 97 MB) is NOT baked in** — the user
  downloads it from the Setup tab (`python -m polymer.get_auxdata`) into
  `data/auxdata/`. `verify_auxdata()` checks a manifest with minimum sizes.
- **Cython build**: `make` inside the env needs system `make` + `build-essential`
  (apt) plus `meson/ninja/cython` (conda).
- **PRISMA needs THREE things** (`polymer/level1_prisma.py`):
  1. the L1 `PRS_L1_STD_OFFL_*.he5` **and** its L2C companion `PRS_L2C_STD_*.he5`
     in the same folder (the reader `assert`s the L2C exists);
  2. a meteo source — there is **no climatology fallback** for PRISMA. The reader
     defaults to `Ancillary_NASA()` **only when `ancillary is None`**; pass an
     `Ancillary_ERA5()` object and it uses ERA5. So `polymer_job` must resolve a
     concrete source: `build_ancillary("auto")` → `_auto_ancillary_kind()` picks
     `nasa` from a `.netrc`, else `era5` from a `.cdsapirc` (never assume NASA).
  3. the source's folder + tooling:
     - NASA: `wget` (installed) + `/data/ancillary/METEO` (entrypoint mkdir);
     - ERA5: `cdsapi` (installed) + `/data/ancillary/ERA5` (entrypoint mkdir) —
       `ERA5.__init__` raises if that dir is absent. Older images that predate
       this mkdir fail with a misleading "could not download" message.
  `polymer_job._preflight()` + the Processing tab check the pair + that *some*
  credential exists (`.netrc` earthdata OR `.cdsapirc`) up-front (explicit
  message, Run disabled). `resolve_sensor()` maps `PRS_L1_*` / `PRS_L2C_*` →
  PRISMA even on "auto".
  Confirmed end-to-end on 2026-09-08 via the ERA5/CDS path (see §2).
- **Error messages**: `polymer_job._humanize_error(tb)` maps common failures
  (NASA auth, `polymer/ancillary.py` in the traceback, "Unable to detect sensor",
  missing `LUT.hdf`/auxdata, missing METEO dir, missing wget, MemoryError) to one
  plain actionable sentence stored in `<run_id>.result.json` `error` and shown in
  the batch summary + History (`error` column + per-row `st.error`). The full
  traceback stays in `_run/<id>.log`.
- **Streamlit chrome** hidden: `[client] toolbarMode="minimal"` in config.toml +
  CSS in `streamlit_app.py`. Favicon `:material/water_drop:` (no emoji anywhere).
- **`render_running`** (and `_aux_running_panel`) are `@st.fragment(run_every=2)`:
  only the panel refreshes every 2 s; when the job ends it calls `st.rerun()`
  (full page) once. Do NOT go back to `time.sleep(2); st.rerun()` inside a tab —
  the rerun exception aborts the script, so the tabs after it never render.
- **Persistent state** lives only in the bind-mounted `data/`:
  `data/config/{.netrc,.cdsapirc,.polymer_licence_accepted,.polymer_lang,
  dirs.env}`, `data/auxdata`, `data/ancillary`, `data/output/{_jobs.log,_run/}`.
  `dirs.env` (optional) holds `POLYMER_INPUT_DIR` / `POLYMER_OUTPUT_DIR` when the
  user moved those folders; the launcher feeds it to `docker compose --env-file`.

## 5. Localization rules

- English is primary; Italian selectable in the sidebar.
- **Every user-facing string goes through `i18n.t("key")`.** Add keys to
  `_STRINGS` with BOTH `en` and `it`, identical `{placeholder}` names.
  `docker/tests/test_i18n.py` enforces this + that `streamlit_app.py` only uses
  defined keys.
- **Code comments & docstrings in English.** No emoji in the UI (status uses `✓` /
  `–`).
- Doc files come in `*.md` / `*.it.md` pairs, cross-linked.

## 6. Build / run / test

```bash
# from repo root
docker compose -f docker/docker-compose.yml up -d --build   # UI: http://localhost:8501
docker compose -f docker/docker-compose.yml down

# app unit tests (also run in CI before the image build)
pytest docker/tests -q
docker run --rm --entrypoint micromamba -v "$PWD:/src:ro" -w /src polymer-gui:local \
  run -n polymer python -m pytest docker/tests -q

# run a job by hand inside the container (bypasses the UI)
docker exec polymer-gui sh -lc 'cd /app && micromamba run -n polymer python polymer_job.py \
  --config /tmp/job.json --run-id x --result /tmp/r.json'   # see polymer_job.py docstring for job.json

# quick import check
docker run --rm --entrypoint micromamba polymer-gui:local run -n polymer \
  python -c "import polymer.polymer_main, polymer.water; from polymer.main import run_atm_corr; print('ok')"
```

Real end-to-end test needs the auxdata (Setup tab → "Download auxiliary data",
~190 MB verified by the manifest) **and** a real Level-1 product in `data/input/`
**and**, for PRISMA, a NASA Earthdata *or* Copernicus CDS account.

## 7. Known issues / open items (from the code review — none block v0.1.0)

Priority order:

1. ~~No full end-to-end run has ever succeeded~~ — **done** 2026-09-08: PRISMA +
   CDS/ERA5 produced a 46.7 MB Level-2 NetCDF and the Results-tab preview
   rendered (see §2). Remaining gap: the **NASA Earthdata** path has never had a
   full run; and only `multiprocessing=1` was exercised (higher values on an
   8 GB Docker VM with a hyperspectral cube may OOM — untested).
2. **Browser upload of multi-GB products is impractical** — Streamlit holds the
   whole file in memory; `maxUploadSize` is 2 GB. Copying into `data/input/` is
   the real path (documented). Fine as-is; do not "fix" by raising the limit
   further.
3. `credentials.test_earthdata` / `test_cds` endpoints + auth scheme are
   unverified with real valid accounts — a valid account might show "bad".
   Best-effort, never blocks saving; revisit if users complain.
4. ~~`estimate_total_blocks` still opens non-PRISMA Level-1 products twice~~ — **done**:
   `polymer_job.run()` now instantiates `l1 = build_level1(cfg)` once for v4
   and passes it to `blocks_for_level1(l1)` and `custom_mask_regions` before
   `run_atm_corr`, while `effective_v4_sensor()` resolves concrete readers even
   when `sensor="auto"`.
5. PRISMA + `ancillary="none"` in the UI is effectively ignored (the reader
   forces `Ancillary_NASA` when no ancillary object is passed). The "none" option
   is still selectable for PRISMA in the Processing tab; could disable it there
   or document it more visibly (the Setup-config caption already flags it).
6. ~~Base image `mambaorg/micromamba:1.5-jammy` is pinned by minor tag, not digest~~ — **done**:
   pinned by multi-arch OCI index digest in `docker/Dockerfile` and launchers.
7. ~~`environment.arm64.yml` is solved fresh each build~~ — **done**:
   `docker/conda-linux-aarch64.lock` (`@EXPLICIT` conda-lock file) is used by
   `docker/Dockerfile` on `arm64`/`aarch64`, with `pyepr==1.2.0` and pinned
   FastAPI/Uvicorn/python-multipart versions.
7b. **Image size ~4.0 GB is expected and near-irreducible.** Breakdown: the conda
   env ~3.0 GB (gdal, numba/llvmlite, scipy/pandas/xarray/dask, netcdf4, h5py,
   pyhdf, rasterio, eccodes, matplotlib, glymur, shapely, pyproj …), Ubuntu base
   ~80 MB, runtime apt (curl/wget/tini) ~30 MB, Cython .so ~17 MB. gdal + the
   scientific stack is the floor. **RAM**: the container idles ~150 MB; the ~6 GB
   a Windows user sees is the WSL2/Docker-Desktop VM *reservation*, tunable in
   Docker Desktop → Resources → Memory or `%UserProfile%\.wslconfig`
   (`[wsl2]` / `memory=4GB`). Documented in HOWTO Part 8.
8. ~~auxdata download (Setup tab) is synchronous and uncancellable~~ — **done**:
   `aux_job.py` detached subprocess + Cancel; the Setup tab polls like
   `render_running`. Single-flight. Not resumable *inside* one run, but it skips
   files already on disk, `clear_stale_locks()` clears orphaned `.lock`/`.tmp`
   first, and the worker retries once — so a killed download (common on Windows)
   recovers on the next "Retry". If `verify_auxdata()` passes the section
   early-returns (no re-download). The static data is mandatory — no skip button
   (it is the atm-correction LUTs, unrelated to the meteo credentials).
9. macOS bind-mount directory perms may not honour `chmod 700` on `data/config`
   (the credential *files* get 0600, which is what matters).
10. `_finalize` `duration_s` is wall-clock; for a job orphaned by a container
    stop it can be huge (the row now carries a clear "did not finish" error).
10b. **Security/bug review (2026-09-24)** fixed: netrc quoting, Finder zips,
    other tabs blank during a run, 400 MB re-read on every rerun, broken job lock,
    cancel overwriting a real result, arbitrary host bind mounts via "change
    folders", output-name path traversal, CDS key shown in clear, root-owned
    files on Linux hosts, 0644 window on credential files, zip size. Not fixed
    (by design): Streamlit has no Host-header check, so a DNS-rebinding page could
    in theory drive the UI while it runs — the port is localhost-only and the
    worst primitives (host mounts, key display) are now closed.
11. ~~**TODO — more land-mask options.**~~ — **mostly done**: GSW `threshold`/`agg`
    (`gsw_threshold`, `gsw_agg`), `external_mask` (file upload/selection +
    `var_name` + `invert` + rectangular `custom_mask_regions`), and combining
    `process_land` with `mask`/`gsw` are all implemented in `polymer_job.py`,
    `server.py`, `params_schema.py`, and the FastAPI Masks Manager UI;
    `effective_v4_sensor()` also ensures `landmask` applies when `sensor="auto"`.
    Remaining gap: upstream `polymer/` has no GSHHS coastline mask class.

## 8. Git / workflow conventions

- **Work directly on `master`** (owner's instruction, 2026-09-24: the project
  is theirs — no feature branches / PRs unless asked).
- Default branch `master`. **Ask the user before every `git commit` or
  `git push`** unless they already asked for it in the current request
  (staging + showing diffs is fine without asking). Push with
  `git push origin master` (fast-forward); the user then `git pull`s in the
  main checkout `/Users/francesco/ClaudeCode/polymer-docker`.
- Local sessions: `gh` is authenticated as `frabolla` and wired as git's
  credential helper.
- **Cloud sessions (claude.ai/code)** get a `claude/...` working branch
  assigned; still push the work to `master` (`git push origin HEAD:master`).
  Known sandbox limits: the git proxy refuses remote **branch deletion and tag
  pushes** (tags/releases: use the `release` workflow; branch deletion: ask the
  user); `docker build` needs the sandbox CA injected
  via a local-only Dockerfile copy + `--network host` + proxy build-args (never
  commit that copy); `dockerd` must be started by hand.
- Do NOT open PRs against `upstream` (hygeos/polymer) — PRs #26/#27 there were
  closed on purpose.
- `data/` **contents** are git-ignored, but the folder skeleton is tracked:
  `data/README.md` + `data/{input,output,auxdata,ancillary,config}/.gitkeep` are
  committed so a plain ZIP download has the folders. `.gitignore` does this with
  `/data/**` + `!/data/**/` + `!/data/**/.gitkeep` + `!/data/README.md`. Never
  `git add` real data/credentials. `.DS_Store` is git-ignored too.
- No linked worktrees remain (the last one, `polymer-docker-container-2c853f`,
  was removed). Sessions work directly in the main checkout
  `/Users/francesco/ClaudeCode/polymer-docker`.
- Two testers, different OS/arch — see the `testers-platforms` memory: Francesco
  on **macOS/arm64**, Alice on **Windows 11 + WSL2/amd64**. A bug report says
  which; fixes for one platform's quirks (DNS, BuildKit timeouts, WSL memory)
  should not be assumed to reproduce on the other — verify both launchers/paths
  still work after touching `docker-compose.yml` or the launchers.

## 9. First steps for a new session

1. `docker compose -f docker/docker-compose.yml up -d --build`, open
   http://localhost:8501, accept the licence, Setup tab → download auxdata.
2. To exercise real processing: ask the user (Francesco or Alice) for their own
   NASA Earthdata / Copernicus CDS credentials and have *them* enter it in Setup
   — you cannot enter credentials yourself. Then Processing tab → pick a
   product → choose the meteo source explicitly (nothing is pre-selected) →
   Run Polymer.
3. Highest-value open item: verify "Land handling = process" (and "= gsw") on a
   real product — confirm the output actually has non-NaN values over land, not
   just that `Params.BITMASK_INVALID` is set correctly (§2 NOT verified, §7
   item 11).
4. Next after that: have Francesco (macOS) and Alice (Windows) run the launchers
   on `v0.2.0` and a real job; fix anything found in a `v0.2.x` patch release.
5. Any commit/push: ask first (unless the request already asks for it).
