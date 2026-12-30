# CLAUDE.md — project context

Read this first. It is the handoff for continuing the project in a new session.

## 1. What this repository is

`frabolla/polymer-docker` is a **fork** of the open-source **Polymer** atmospheric
correction algorithm by HYGEOS (upstream remote `upstream` →
<https://github.com/hygeos/polymer>).

The fork adds **one thing**: a Docker container with a lightweight graphical web
interface and cross-platform launchers so non-technical users can run Polymer
without a Python/conda environment or the command line. **`polymer/` is upstream
and is NOT modified here** (byte-identical to upstream v5.0.0: check with
`git diff upstream/master -- polymer`, which must print nothing) — the fork only
touches `docker/`, `Install/`, `start-polymer-*`, `.github/`, `AGENTS.md`,
`CLAUDE.md`, `README.md`, `.gitignore`, `VERSION`, `CHANGELOG.TXT`/`pyproject.toml`
/`meson.build`/`makefile`/`example.py`/`pixi.lock` (these follow upstream v5.0.0).

Author of the packaging: **Francesco Tarini (@frabolla)** — credited in the UI
(sidebar, Guide tab, licence page), the TUI launchers, and the README.

### Licence constraint (hard rule)

`LICENCE.TXT` §2: Polymer may not be transferred/redistributed to third parties
"in any form". Therefore:

- **Never publish a pre-built image** to any registry (GHCR, Docker Hub…). Only
  the build recipe is shipped; every user builds locally and accepts the terms
  on first run (shown in the app).
- CI builds the image to catch breakage but **must never push** it.

## 2. Current status (2026-12-21, branch `upgrade/polymer-v5.0.0` → release 0.5.0)

**Released (git tags):** `v0.1.0`, `v0.2.0`, `v0.3.0`, `v0.3.1`, `v0.3.3`,
`v0.4.1` (latest GitHub release). `master` has `VERSION` `0.4.2` (release notes
written, no tag/release cut). Branch `upgrade/polymer-v5.0.0` (not merged, no PR
opened yet) has `VERSION` `0.5.1` (draft notes still in
`.github/release-notes/v0.5.0.md`, to rename to the released version): it
brings the fork to upstream Polymer **v5.0.0**. To finish 0.5.0: commit the
conda-lock files (see "Builds"), open the PR to `master` of the fork, merge, run
the `release` workflow.

**Main features (all on the branch; most predate it on `master`):**
- **Workflow-first Web UI** (`docker/app/server.py`,
  `docker/app/static/{index.html,app.js,js/,style.css}`), FastAPI + vanilla JS/CSS
  (replaced Streamlit, then a first tabbed UI): Overview → Setup → New
  correction (5-step wizard with live summary, automatic preflight, profiles,
  persistent draft) → Activity (SSE live queue, logs, failed-task log modal,
  cancel, re-run failed, history with "load into form") → Results (quicklook with
  optional North-up orientation, flags, GeoTIFF, North-up ENVI
  export, open output folder) → Settings (CPU core & physical RAM limits with
  PSS watchdog, default `multiprocessing=2`, light/dark/auto theme), ENG / ITA
  language buttons at the bottom of the left menu. Streaming uploads/downloads, serial/parallel batches with CPU
  balancing and batch ETA, **Quit Polymer** shutdown modal (with optional
  Docker Desktop & browser-tab close).
- **Polymer API v4 + v5 support** on upstream Polymer v5.0.0 (branch
  `upgrade/polymer-v5.0.0`): v4 = `polymer.v4.main.run_atm_corr`, v5 =
  `polymer.main.run_polymer`; v5 covers every GUI sensor (OLCI, MSI, MERIS,
  MODIS, VIIRS, SeaWiFS, PRISMA, Landsat-8/9, HICO, PACE_OCI, HYPSO, EnMAP, SGLI,
  VENUS, HawkEye) and is the default with API "auto". Plus v4 `Level1_NETCDF`, `Level1_ASCII` (`.csv`), `ECMWFT` ancillary for MSI,
  explicit `altitude` forwarding, all upstream `atm_model` / `metrics` /
  `absorption` / `bbopt` options, and configurable Level-2 `datasets` + `compress`.
- **Masks Manager**: land handling (`mask` / `process` / `gsw` with configurable
  `gsw_threshold` & `gsw_agg`, combinable with `process_land`), cloud mask toggle
  & thresholds, external mask upload/selection (`.nc`, `.hdf`, `.h5`, `.tif`,
  `.tiff`, `.npy`) with automatic crop to scene bounds, rectangular
  include/exclude regions, and interactive bitmask editor.
- **Workflow & inspection features**: saved configuration profiles (`/api/profiles`),
  interactive preflight (`POST /api/jobs/preflight`), History search + **Load into
  form** (`GET /api/jobs/{run_id}/config`), Quicklook quality-flag inspector,
  North-up preview resampler, GeoTIFF & North-up ENVI export
  (`/api/outputs/{filename}/flags-preview`, `/geotiff`, `/envi`), host folder
  opener (`/api/folders/open`), resource limits (`/api/settings/resources`),
  safe cache cleanup (`/api/storage/*`), and credential-free diagnostic bundle
  (`/api/diagnostics/bundle`).
- **Cross-platform TUI launchers & bootstrap installers**:
  `start-polymer-macOS-Linux.command`, `start-polymer-Windows.bat`, `start-polymer-Windows.ps1`,
  `docker/launchers/polymer-tui.ps1`,
  and `Install/{install-macOS-Linux.sh,install-Windows.ps1,install-Windows.bat}`. Both launchers
  also expose the official upstream Polymer CLI (`cli polymer|get_auxdata|
  ancillary_era5|postprocess_modis|shell|exec` and guided TUI submenu `c`),
  with safe host ↔ `/data/{input,output}` path mapping; Stage 2 of
  `docker/Dockerfile` also installs a `/usr/local/bin/polymer` wrapper.
- **Builds**: multi-arch OCI digest pinned on `mambaorg/micromamba:1.5-jammy`,
  conda envs from `docker/environment.{amd64,arm64}.yml`, pinned `pyepr==1.2.0` +
  FastAPI/Uvicorn/python-multipart versions. HYGEOS packages are pinned exactly
  in the Dockerfile (`hygeos-core[numba]==2.0.2`, `eoread==2.0.1`,
  `eotools==1.0.1`, `luts==1.0.6`; upstream's `pixi.lock` has eoread 2.0.0, but
  the v5 crop flips mirror eoread 2.0.1). Explicit conda locks + pip constraints
  in `docker/conda-lock/` (generated by the manual `conda-lock` workflow) are
  used when present (committed 2026-12-21, generated by the `conda-lock`
  workflow on the upgrade branch). Regenerate them after changing
  `docker/environment.*.yml` or the pinned PyPI packages (see
  `docker/conda-lock/README.md`); GitHub only dispatches a workflow that exists
  on the default branch, so after the merge use *Run workflow* on `master`.
- **Early credential warning (UPG-02)**: sensors that need meteo data from a
  NASA Earthdata account or a Copernicus CDS key (everything on v5 except
  OLCI/MERIS, PRISMA on both APIs) show a warning in the *Scenes* step as soon as
  such a scene is selected and no account is saved
  (`sensorsNeedingMeteoAccount()` in `js/schema.js`, i18n `ui.scenes.needs_account`);
  Essentials/Review show the stricter errors and `_preflight` blocks the job.

**Verified working:**
- CI `docker-build` workflow is green on the branch (last seen 2026-12-21): runs
  `pytest docker/tests`, the headless-browser UI suite (`e2e` job), native
  `linux/amd64` + `linux/arm64` image builds, and smoke tests importing Polymer
  v4+v5, `epr`, `netCDF4`, `osgeo.gdal`, `fastapi`, `uvicorn`.
- Local test suite (2026-12-24): `440 passed, 38 skipped` with Playwright
  (`422 passed` without it); skips are tests needing
  `xarray`/`netCDF4`/Cython modules outside the Docker image.
- Real PRISMA scene, v4, 60x60 crop with cached ERA5 data (2026-12-23, job runner
  only, no UI): the 5 bands compared match the 2026-12-04 output exactly.
- **PRISMA on Polymer v5.0.0** with the current fixes and a rebuilt image
  (2026-12-23, through the web API, cached ERA5): crop and full 1000x1000 scene
  (1 min). Against the v4 output of 2026-12-04: same geolocation (axis x
  flipped), same land mask, correlation 0.99-1.00 on 266k water pixels; v5 is
  about 9-16% lower between 446 and 664 nm and higher at 703 nm (medians). No in-situ reference.
- Full end-to-end PRISMA + Copernicus CDS/ERA5 run + Results preview verified
  earlier (`v0.2.0` era, arm64 and Windows/amd64).

**NOT yet verified on real machines / data:**
- End-to-end runs with the **new FastAPI UI, TUI launchers, and `Install/`
  scripts** on real **macOS (arm64)** and **Windows 11 + WSL2 (amd64)** hosts
  (including Quit Polymer shutdown, saved profiles, preflight, flag quicklook,
  GeoTIFF export, and diagnostic bundle).
- **Polymer v5.0.0 API** real processing of `PACE_OCI`, `HYPSO` and
  VENUS with the new eoread 2.0.x readers. Done once for OLCI: a full
  Sentinel-3B scene (2025-06-02) on 2026-12-23, plausible water values, no
  reference comparison, with the code before that day's fixes mounted on the
  2026-12-21 image; to be repeated. CI has no real v5 run on a (small)
  product (ALL-02), and the VENUS fix (UPG-06) lacks a test on a real image.
  Same for **parallel batch / `multiprocessing > 1`** on large cubes under
  ~8 GB Docker VM.
- **NASA Earthdata** path end-to-end against a real product, and
  `credentials.test_earthdata` / `test_cds` against real valid accounts.
- **"Land handling = process" and "= gsw"** against a real Level-1 product to
  confirm output land pixels are non-NaN (wiring is tested).

## 3. File map

```
start-polymer-macOS-Linux.command  macOS/Linux/Git-Bash interactive TUI + CLI launcher
start-polymer-Windows.bat          Windows CMD/Terminal/Explorer entry-point delegating to docker/launchers/
start-polymer-Windows.ps1          Windows PowerShell entry-point delegating to docker/launchers/polymer-tui.ps1
start-polymer.{command,bat,ps1}    Old names, forwarding to the above; remove after 0.5.0
Install/
  install-macOS-Linux.sh     One-line OS/arch bootstrap installer (macOS/Linux)
  install-Windows.ps1        One-line OS/arch bootstrap installer (Windows PowerShell)
  install-Windows.bat        Windows CMD/Terminal/PowerShell/Explorer bootstrap installer wrapper
  README.md / LEGGIMI.md     Installer guides (EN/IT)
docker/
  Dockerfile                 Two stages. builder: apt git+make+build-essential,
                             creates conda env (conda-lock/polymer-<arch>.lock,
                             else environment.<arch>.yml), installs pinned
                             HYGEOS PyPI packages + pyepr==1.2.0 on arm64 +
                             fastapi/uvicorn/python-multipart (pip -c
                             conda-lock/pip-constraints-<arch>.txt), compiles Cython
                             modules (meson).
                             final: runtime only (ca-certificates curl wget tini),
                             base image pinned by multi-arch OCI digest.
  conda-lock/                Explicit conda locks + pip constraints per arch
                             (README.md / LEGGIMI.md: how to regenerate)
  docker-compose.yml         service "polymer"; 127.0.0.1:8501; binds
                             ../data/{auxdata,ancillary,config} plus
                             ${POLYMER_INPUT_DIR:-../data/input} and
                             ${POLYMER_OUTPUT_DIR:-../data/output}. Optional
                             POLYMER_DNS override; shm_size 2gb; healthcheck on
                             /api/health.
  environment.amd64.yml / environment.arm64.yml
                             Conda env specs per architecture; keep in sync
                             with pyproject.toml.
  Dockerfile.dockerignore    Trims build context (excludes data/, Install/, tests/);
                             /.dockerignore is an identical copy (legacy builder).
  auxdata/common/            NASA k_no2.txt + k_o3_anderson.txt (eotools' URLs are
                             dead); seeded into /data/auxdata/static/common by
                             entrypoint.sh when missing (see auxdata/README.md).
  entrypoint.sh              mkdir /data/* incl. /data/ancillary/{METEO,ERA5}
                             and /data/auxdata/{gsw,masks}; chmod 0700 /data/config,
                             0600 credential files; auto-fallback DNS check
                             (configure_dns); drops privileges via setpriv
                             if POLYMER_UID/GID are set (Linux); launches
                             `uvicorn server:app --host 0.0.0.0 --port 8501`.
  app/
    server.py                FastAPI backend + Host-header localhost guard +
                             SSE /api/jobs/stream, profiles, preflight, masks,
                             outputs, quicklook/flags/GeoTIFF, cleanup, diagnostics,
                             and /api/shutdown.
    procgroup.py             Stop detached job process groups, ignore zombies and
                             reused PIDs, sum their memory (PSS).
    meteo_turn.py            One Copernicus ERA5 request at a time across parallel jobs
                             (flock in the container; job_runner does not treat a
                             waiting job as blocked). Timing only, same data.
    benchmark.py             System performance test and recommended CPU settings.
    static/                  Single web UI served at / (old /beta URL -> 308 to /):
      index.html             Shell; server.index injects ?v=<mtime> cache-bust on
                             app.js/style.css and an early theme script.
                             /static is served with Cache-Control: no-cache.
      app.js                 Entry point (native ES modules, no build step):
                             global listeners and boot.
      js/                    Vanilla-JS SPA with hash router. constants, store
                             (state), i18n, format, icons, http, schema (params,
                             v4/v5 choice), estimate (RAM/disk), form (profiles,
                             job payload), data (loading + SSE), router, ui,
                             shell, fields, actions, and views/{gate,overview,
                             setup,wizard,wizard-masks,wizard-review,activity,
                             results,guide,settings,modals}. Delegated events
                             (data-action / data-bind / data-ui), live SSE view
                             patched in place, form draft + theme + last batch in
                             localStorage (language: ENG / ITA in the left menu).
      package.json           Only {"type": "module"}, for `node --test`.
      style.css              Light/dark "ocean" theme (auto via prefers-color-
                             scheme or forced with html[data-theme]).
    i18n.py                  t() + EN/IT string table (_STRINGS); saved in
                             /data/config/.polymer_lang
    updater.py               Passive GitHub Releases checker + semver compare +
                             cache/prefs in /data/config/.polymer_update_*.json
    sound.py                 chime_wav_bytes(): short success WAV in memory
    params_schema.py         Sensors (v4+v5), APIs, formats, masks, L2_FLAGS,
                             PARAM_GROUPS exposed via /api/bootstrap.
    polymer_job.py           Subprocess runner (v4 polymer.v4.main.run_atm_corr +
                             v5 polymer.main.run_polymer). resolve_api(),
                             _V5_EXPLICIT_READERS / _v5_level1_input(),
                             prisma_l2c_companion(), _preflight().
                             effective_v4_sensor() + single-open Level1 lifecycle,
                             blocks_for_level1(), normalize_calib(), GSW/landmask,
                             load_external_mask() (.nc/.hdf/.h5/.tif/.npy) +
                             fit_external_mask_to_level1() auto-crop,
                             build_regions_mask(), inspect_job_preflight().
    job_runner.py            Serial/parallel detached queue in /data/output/_run/;
                             _Lock via fcntl.flock; CPU core balancing for
                             parallel runs; batch progress + ETA; get_job_config();
                             protected_run_ids() / protected_batch_ids().
    setup_status.py          verify_auxdata(), list_input_products(), PRISMA
                             companion check, workdirs (dirs.env), storage_summary(),
                             cleanup_storage().
    credentials.py           Encrypted NASA Earthdata store (.earthdata.enc via
                             PBKDF2-HMAC-SHA256 + HMAC-SHA256 CTR/MAC, password
                             or Bearer token, key in /etc/polymer-secrets/cred.key)
                             + encrypted CDS key (.cds.enc; a plain .cdsapirc is converted
                             at server start) + ephemeral runtime env + tests
    uploads.py               Streaming upload + safe zip extraction (skips macOS
                             __MACOSX/._* junk, checks free disk space)
    quicklook.py             list_2d_vars(), make_png() (nearest-wavelength RGB
                             or var+histogram, optional North-up), make_flags_png()
                             (bitmask/flags), export_geotiff() (EPSG:4326 LZW
                             GeoTIFF via GDAL/cKDTree), export_envi() (BSQ
                             .envi + .hdr, bands without wavelength in a second
                             *_extra.envi, North up: nearest-neighbour copy of
                             swath pixels onto a geographic grid).
    aux_job.py               Detached `python -m polymer.get_auxdata` + Cancel,
                             clear_stale_locks(), DNS check, retry once.
  launchers/
    polymer-tui.ps1          Windows PowerShell TUI + Docker Desktop auto-install
    Start-Polymer-Windows.bat / Start-Polymer-macOS-Linux.command
  README_DOCKER.md / .it.md  Reference docs (EN/IT)
  HOWTO.md / .it.md          Click-by-click beginner guide (EN/IT)
  tests/                     pytest suite (no Docker needed) — CI `test` job;
                             test_ui_e2e.py = Playwright/Chromium UI suite
                             (real FastAPI app in a thread, fake jobs; every test
                             has its own app and browser session) — CI `e2e`
                             js/ = `node --test`, eslint.config.mjs — CI `test`
.github/workflows/docker-build.yml   test + e2e jobs → native amd64 + arm64 builds +
                             smoke tests; NEVER pushes the image.
.github/workflows/release.yml        manual workflow_dispatch tag + GH release, only
                             after science-tests passes
.github/workflows/science-tests.yml  builds the image, downloads the auxiliary
                             tables, runs the processing tests; fails on a skip
.github/workflows/conda-lock.yml     manual: builds the builder stage per arch and uploads
                             docker/conda-lock/ files as artifacts (never pushes)
.github/workflows/upstream-check.yml  scheduled check of new upstream releases
                             (uses .github/scripts/check_upstream.py)
.github/release-notes/       one vX.Y.Z.md per release (used by release.yml)
BUG_REVIEW_TRACKER.md        bug review tracker of 2026-12-15 (Critical C1–C8 …); the UPG-/MST-/ALL-
                             IDs quoted in this file come from the v5.0.0 upgrade review, not from it
VERSION                      "0.5.1" on the branch — read by app_version() (COPYd to /app/VERSION)
```

## 4. Key technical decisions & gotchas

- **Polymer APIs**:
  - **v4** (`polymer.v4.main.run_atm_corr(Level1, Level2)`, readers in
    `polymer.v4.level1_*`): covers OLCI, MSI, MERIS, MODIS, VIIRS, SeaWiFS,
    PRISMA, Landsat-8, HICO. Supports HDF4/NetCDF4, external masks, rectangular
    regions, custom cloud thresholds, and GSW `threshold` + `agg`.
  - **v5** (`polymer.main.run_polymer`, eoread v2 readers): covers all the v4
    sensors plus PACE_OCI, HYPSO, EnMAP, SGLI, VENUS, HawkEye (L1C).
    NetCDF4 output only (`outputs="tags"|"created_modified"|"all"|"named"`);
    hyperspectral sensors default to `split_bands=False` (3D `rho_w(y, x,
    bands)` + `flags`, handled by quicklook/GeoTIFF/ENVI). External masks,
    rectangular regions, custom GSW threshold, and disabling cloud mask are
    v4-only (documented in UI and guarded in `_preflight`).
  - **API "auto"** (`resolve_api`, mirrored by `resolveEffectiveApi` /
    `v4OnlyReason` in `js/schema.js`: keep them in sync): v5 for every sensor,
    PRISMA included; v4 only for v4-only inputs/options (CSV, SNAP NetCDF,
    HDF4 output, ECMWFT, external mask, mask regions, v4 dataset presets or an
    explicit `datasets` list, or a crop that cannot be mapped onto the v5 grid —
    see below). Missing meteo credentials never switch the API:
    `_preflight` blocks the job instead. An explicit "v4"/"v5" always wins; the
    UI shows "PRISMA: v5 recommended; v4 available" under the API selector.
- **Single-open Level1 in `polymer_job.py`**: concrete `Level1_*` readers open
  files/ancillary/GSW in `__init__` and have no-op `__enter__`/`__exit__`.
  `run()` builds `l1` once (resolving `effective_v4_sensor` even when
  `sensor="auto"`) and passes the same `l1` to `blocks_for_level1()`,
  `fit_external_mask_to_level1()`, and `run_atm_corr()`. `blocks_for_level1()`
  treats 2-tuple `blocksize` (NASA/Landsat8) as 2D tiles and scalar `blocksize`
  (OLCI/MSI/MERIS/PRISMA/HICO) as full-width row strips.
- **`DIR_DATA=/data` is required at build & runtime**: `polymer/params.py` calls
  `core.env.getdir`, which *raises* if a fallback dir is missing. Bind mounts
  shadow build-time dirs, so `entrypoint.sh` creates `/data/{input,output,...}`
  and `/data/ancillary/{METEO,ERA5}` before launching Uvicorn.
- **v5 directories**: `eotools`/`eoread` use `DIR_STATIC` / `DIR_ANCILLARY`,
  not the `DIR_POLYMER_*` names. The Dockerfile sets them to the bind-mounted
  `/data/auxdata/static` and `/data/ancillary`; unset, `DIR_STATIC` would fall
  back to the unmounted `/data/static` and v5 downloads would be lost.
- **Opening Level-1 products in v5**: `polymer.main.read_level1` picks the
  eoread reader from the product name (`hygeos_core.geo.product_name`
  patterns), which has no pattern for PRISMA, HYPSO, SGLI, EnMAP or NASA L1C
  files, a PACE-OCI pattern without a reader, and a VENUS pattern that does not
  match the distributed names. `_v5_level1_input()` therefore opens those with
  the reader upstream uses in `tests/testcases.py` (`_V5_EXPLICIT_READERS`:
  `eoread.readers.prisma.Level1_PRISMA`, `pace.Level1B_PACE_OCI`,
  `hypso.Level1B_HYPSO`, `sgli.Level1B_SGLI`, `venus.Level1C_VENUS`,
  `polymer.sensors.enmap.Level1B_EnMAP`, `eoread.readers.nasa.Level1_NASA`),
  forwarding `chunks` and `level1_kwargs`, and hands the dataset to
  `run_polymer`; OLCI, MSI, MERIS, OLI and HICO are passed as a Path.
  `test_prisma_v5.py::test_read_level1_name_dispatch_regression` (run in CI
  with hygeos-core) fails when hygeos-core changes this. v5 has no built-in
  climatologies (only OLCI/MERIS embed meteo): `_preflight` rejects ancillary
  `none`. The old `_pace_v5_compat()` workarounds for the pre-2.0 eoread PACE
  reader were dropped; PACE end-to-end was verified on 2026-12-18 with that
  older stack only, not yet with eoread 2.0.x.
- **Crop (sline/eline/scol/ecol) in v5**: the GUI crop is defined on the native
  product grid, as v4 applies it, but eoread v2 readers re-orient the image to
  south-up / west-to-east. `build_v5_roi(l1_kwargs, flips)` mirrors the flipped
  axes with negative slices. Flips: always "y" for MSI, Landsat 8/9, VENUS,
  HYPSO and MERIS N1, none for PACE OCI and EnMAP (`_V5_STATIC_FLIPS`); PRISMA
  per file by `prisma_v5_flips()` (replicates `Level1_PRISMA._orient` on the
  L1 `Latitude_VNIR`/`Longitude_VNIR`). OLCI, MERIS SAFE, HICO, NASA L1C and
  SGLI readers decide per file from geolocation not probed here: a crop makes
  "auto" use v4 for them, and `_preflight` rejects it with v5 (SGLI/HawkEye
  have no v4). `V5_CROP_SENSORS` (params_schema) mirrors this for `js/schema.js`.
  If an eoread reader changes its orientation rule, update both places. The
  v5 output itself stays in the eoread orientation (flipped w.r.t. v4).
- **Auxiliary data (~1 GB, incl. `LUT.hdf`) is NOT baked in** — downloaded by
  the user via `aux_job.py` into `data/auxdata/`.
- **PRISMA needs THREE things** (v4 `polymer/v4/level1_prisma.py`, v5
  `eoread.readers.prisma`), checked by `_preflight` for both APIs:
  1. `PRS_L1_STD_OFFL_*.he5` + matching `PRS_L2C_STD_*.he5` in the same folder
     (v4: exact name only; v5: exact name, else a single `PRS_L2C_*` file with
     the same acquisition start time — see `prisma_l2c_companion()`);
  2. NASA Earthdata or Copernicus ERA5 credentials (no built-in climatologies);
  3. `/data/ancillary/METEO` + `wget` (NASA) or `/data/ancillary/ERA5` + `cdsapi`
     (ERA5).
- **Blocked jobs** (`_stall_error` in `job_runner.py`, run by the server's poll
  loop): a job is stopped with an error after 15 min without CPU use, file or swap
  traffic, or new log messages (the redrawn dask bar does not count); 30 min when
  the meteo server does not answer; 2 h when Copernicus has accepted the request,
  because its queue can take hours.
- **PRISMA radiance cubes in v5**: `_use_low_ram_prisma_cubes()` replaces eoread
  2.0.1's `_lazy_dset` for the `*_Cube` datasets only (band-by-band blocks over a
  cube decompressed once), because eoread scales both whole cubes in float64
  (~4 GB, whatever the crop). Values, bands (SWIR included) and order are
  eoread's: L1 data and Level-2 output are bit-identical (checked 2026-12-30).
  Never change the v5 block size to save RAM: it changes the results.
- **ERA5 in v5**: `_era5_v5_provider()` subclasses eoread 2.0.1's `ERA5`, which
  raises `FileExistsError` when the hourly file is already cached and expects a
  `time` dimension that Copernicus now calls `valid_time`. Drop it when eoread
  fixes both.
- **Security invariants**:
  - `server.py` enforces `_localhost_guard` (`Host` header check) against DNS
    rebinding.
  - `polymer/` is byte-identical to upstream v5.0.0 (review MST-01). Upstream
    v4 `safemove` runs `mv` via `os.system`, so `safe_output_name()` keeps only
    `[A-Za-z0-9._-]` and `v4_auto_output_name()` does the same for automatic
    names of inputs with unsafe characters; `validate_weights()` rejects string
    `weights_*` before upstream `Params.finalize` can `eval` them.
  - **Credentials** (`.earthdata.enc`, `.cds.enc`, legacy `.netrc`, `.cdsapirc`) are written `0600` (NASA Earthdata and the Copernicus key encrypted via PBKDF2-HMAC-SHA256 + HMAC-SHA256 with key in Docker volume `/etc/polymer-secrets/cred.key`, decrypted only into an ephemeral `0700` temp dir during job execution), never returned by API responses, and never included in `/api/diagnostics/bundle` (which also scrubs secret patterns from logs and redacts `earthdata_login`).
  - `upload_masks`, `_resolve_external_mask_path`, `_safe_existing_output`,
    `_safe_profile_path`, `_resolve_browse_dir`, and `validate_workdir` all
    enforce strict path containment.
- **Web UI**: a single interface at `/`; UI-only strings use i18n keys
  `ui.*`, parameter labels `param.*`, options by prefix (see `PARAM_PREFIX` in
  `js/constants.js`). `buildJobsPayload()` in `js/form.js` must stay in sync with
  `server._build_job_cfg()`. Profiles store `exportFormProfile()`.
- **RAM estimate** exists in `js/estimate.js` (live) and
  `polymer_job.estimate_batch_ram_mb` (preflight): both are tested against
  `docker/tests/ram_cases.json`, change them together. PRISMA (v4 and v5) is
  fitted on measured peaks (`measured_mb`); HICO, HYPSO, EnMAP and PACE on v5
  are scaled by their number of bands, not measured. Preset values shown in the
  form come from `params_schema.PRESET_VALUES` (checked against
  `polymer/params.py`).
- **Persistent state** lives only in bind-mounted `data/` (plus the `polymer_secrets` Docker volume for `cred.key`):
  `data/config/{.earthdata.enc,.cds.enc,.polymer_licence_accepted,.polymer_lang,dirs.env,profiles/}`,
  `data/auxdata/{static,gsw,masks}`, `data/ancillary`, `data/output/{_jobs.log,_run/}`.

## 5. Localization rules

- English is primary; Italian selectable on the first-run Terms screen and with the
  ENG / ITA buttons at the bottom of the left menu.
- **Every user-facing string goes through `i18n.t("key")`.** Add keys to
  `_STRINGS` with BOTH `en` and `it`, identical `{placeholder}` names.
  `docker/tests/test_i18n.py` enforces this + that `static/app.js` and
  `static/js/` only use defined keys.
- Only exception: `BOOT_RELOAD_LABEL` in `static/js/constants.js`, shown when
  `/api/bootstrap` fails and no translation bundle is available.
- **Code comments & docstrings in English.** No emoji in the UI (status uses `✓`
  / `×` / `–`).
- Doc files come in `*.md` / `*.it.md` pairs, cross-linked.

## 6. Build / run / test

```bash
# from repo root
docker compose -f docker/docker-compose.yml up -d --build   # UI: http://localhost:8501
docker compose -f docker/docker-compose.yml down

# app unit tests locally (via uv offline cache) or inside container
uv run --no-project --offline -p 3.12 --with pytest --with numpy --with fastapi --with httpx --with python-multipart pytest docker/tests -v
npx --yes eslint@9.39.5 --config docker/tests/eslint.config.mjs docker/app/static
node --test docker/tests/js/*.test.mjs

# browser end-to-end UI tests (needs network once for Playwright + Chromium)
uv run --no-project -p 3.12 --with playwright python -m playwright install chromium
uv run --no-project -p 3.12 --with pytest --with numpy --with fastapi --with httpx --with python-multipart --with uvicorn --with playwright pytest docker/tests/test_ui_e2e.py -v
docker run --rm --entrypoint micromamba -v "$PWD:/src:ro" -w /src polymer-gui:local \
  run -n polymer python -m pytest docker/tests -q

# run a job by hand inside the container (bypasses the UI)
docker exec polymer-gui sh -lc 'cd /app && micromamba run -n polymer python polymer_job.py \
  --config /tmp/job.json --run-id x --result /tmp/r.json'
```

## 7. Known issues / open items

1. **NASA Earthdata path** has not had a full end-to-end run against a real
   product; `credentials.test_earthdata` / `test_cds` have not been tested
   against valid real accounts.
2. **"Land handling = process" and "= gsw"** have not been verified end-to-end on
   a real Level-1 product to confirm output land pixels are non-NaN.
3. **API v5 & parallel / `multiprocessing > 1`** on large cubes under ~8 GB Docker
   VM have not been stress-tested end-to-end.
4. **PRISMA + `ancillary="none"`**: disabled/rejected in UI and `_preflight`,
   since upstream `Level1_PRISMA` falls back to `Ancillary_NASA` when `None`.
5. **GSHHS coastline mask** (old §7.11a): no GSHHS class exists in upstream
   `polymer/`. (GSW threshold/agg, `external_mask`, rectangular regions, and
   combining `process_land` with `mask`/`gsw` are all implemented.)
6. **macOS bind-mount perms**: bind mounts on macOS may not honour `chmod 700` on
   `data/config` (credential files still get `0600`).
7. **PACE OCI / HYPSO / SGLI / VENUS on Polymer v5.0.0** (eoread 2.0.x
   readers opened by `_v5_level1_input`): wiring is unit- and UI-tested, but no
   real product has been processed yet with this stack. Upstream itself skips
   its HYPSO v5 test (the eoread reader fails on its L1C sample).

## 8. Git / workflow conventions

- The 0.5.0 work lives on branch `upgrade/polymer-v5.0.0`; it goes to `master`
  through a PR in the fork. Otherwise work on `master` (no other feature
  branches / PRs unless asked).
- `gh` defaults to the **upstream** repo here: always pass `-R frabolla/polymer-docker`.
- **Ask the user before every `git commit` or `git push`** (`AGENTS.md` rule)
  unless already explicitly authorized in the current request.
- **Ask the user to bump `VERSION` after significant changes** (`AGENTS.md` rule)
  so end users can detect the new release via the in-app/launcher update checker.
- Do NOT open PRs against `upstream` (`hygeos/polymer`).
- `data/` contents are git-ignored while the folder skeleton (`data/README.md`
  + `.gitkeep`s) is tracked. Never `git add` real data or credentials.
- Two target platforms: **macOS/arm64** and **Windows 11 + WSL2/amd64** (plus
  **Linux** host uid-drop via `POLYMER_UID`/`POLYMER_GID`). Verify launchers and
  path handling stay cross-platform.
