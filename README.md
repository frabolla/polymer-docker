# Polymer — Docker container with a graphical interface

Run **Polymer** (atmospheric correction of sun-glint contaminated ocean colour
observations) from a web page in your browser, with no Python environment and no
command line.

> ### This repository is a fork
>
> This is a **fork** of the open-source Polymer algorithm by HYGEOS.
> Original software and full scientific/algorithm documentation:
> **<https://github.com/hygeos/polymer>**.
>
> This fork adds only the packaging in [`docker/`](docker/) — a Docker image plus
> a graphical interface, by **Francesco Tarini**
> ([@frabolla](https://github.com/frabolla)). The Polymer algorithm itself is
> unchanged.
>
> Polymer is **free for non-commercial use** and **must not be redistributed**
> (see [`LICENCE.TXT`](LICENCE.TXT)). For that reason no ready-made image is
> published: you build it locally from this repository, and accept the terms on
> first run.

---

## System requirements

- **RAM:** at least **8 GB** on the host computer **and** allocated to Docker Desktop / Docker Engine (**16 GB or higher recommended**, especially for Sentinel-2 MSI at 10 m, PRISMA, or parallel jobs).
  - The launcher and **Overview** page automatically verify host and Docker RAM at startup.
  - Before starting a correction, **New correction** shows a **live predicted RAM indicator** that updates as you change sensor, resolution, crop, `multiprocessing`, or parallel workers.
- **Disk space:** at least **8–10 GB free** for the Docker image and auxiliary tables (~1 GB), plus enough space in your input/output folders for Level-1 and Level-2 products. Polymer GUI automatically checks available space on `data/output/` and `data/ancillary/` before any job starts.
- **Performance test & core advisor:** open **Settings → System performance test & core advisor** and click **Run performance test** (~3 s, no satellite files required) to benchmark single-core throughput, multi-core scaling efficiency, worker RAM, and disk I/O speed, and apply the recommended core/worker counts with one click.

## Launch guide — First run & subsequent starts

### First run (once)

> **Engine version:** aligned with **Polymer v5.0.0** (xarray/dask v5 pipeline powered by `hygeos-core`, `eoread` v2, and `eotools` v1, with the legacy `polymer.v4` chain still available for CSV, SNAP NetCDF, HDF4, embedded Sentinel-2 `ECMWFT`, and external masks).

#### Option A — One-line automatic setup (recommended)

Automatically detects your OS and CPU architecture (`arm64` / `amd64`), downloads
this repository (into `~/polymer-docker` on macOS/Linux, `%USERPROFILE%\polymer-docker`
on Windows), installs Docker Desktop if missing, builds the container (**10–20 minutes**
the first time), and opens the interface at **<http://localhost:8501>**
(see [`Install/README.md`](Install/README.md) · 🇮🇹 [`Install/LEGGIMI.md`](Install/LEGGIMI.md)):

- **Windows (PowerShell):**
  ```powershell
  irm https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-Windows.ps1 | iex
  ```
- **Windows (Windows Terminal / Command Prompt `cmd.exe` — also works in PowerShell):**
  ```bat
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-Windows.ps1 | iex"
  ```
- **macOS / Linux (Terminal):**
  ```bash
  curl -fsSL https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-macOS-Linux.sh | bash
  ```

> **Note (Windows first-time WSL 2 / macOS password):** If Windows enables WSL 2
> for the first time while installing Docker Desktop, restart your PC once and
> re-run the command (or launch `start-polymer-Windows.bat`). On macOS, accept Docker's
> terms and enter your Mac password once when Docker Desktop opens.

#### Option B — Manual download

1. Install **Docker Desktop** and wait until it shows *Engine running*.
   - Windows: <https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe>
   - macOS (Apple Silicon): <https://desktop.docker.com/mac/main/arm64/Docker.dmg>
   - macOS (Intel): <https://desktop.docker.com/mac/main/amd64/Docker.dmg>
   - Linux: <https://docs.docker.com/desktop/setup/install/linux/>
2. Download this repository: green **Code → Download ZIP** (then unzip it) or `git clone https://github.com/frabolla/polymer-docker.git`.
3. Launch the interactive **TUI** for your system:
   - **Windows** → double-click `start-polymer-Windows.bat` (or run `start-polymer-Windows.bat` in
     **Windows Terminal** / Command Prompt, or `.\start-polymer-Windows.ps1` / `.\start-polymer-Windows.bat` in
     **PowerShell**; first time: *"Windows protected your PC"* → **More info → Run anyway**).
   - **macOS** → double-click `start-polymer-macOS-Linux.command` (or `docker/launchers/Start-Polymer-macOS-Linux.command`).
     **macOS from a ZIP** needs a one-time unlock in Terminal:
     `xattr -dr com.apple.quarantine <folder>` then
     `chmod +x <folder>/start-polymer-macOS-Linux.command <folder>/docker/launchers/Start-Polymer-macOS-Linux.command`;
     if still blocked, right-click → **Open**, or **System Settings → Privacy &
     Security → Open Anyway**. See [`docker/HOWTO.md`](docker/HOWTO.md) for the
     click-by-click version. (`git clone` avoids this.)
   - **Linux** → run `./start-polymer-macOS-Linux.command` (or `bash start-polymer-macOS-Linux.command`) in a terminal.
     Works with both Docker Desktop and Docker Engine + `docker-compose-plugin`.

   From the TUI menu, choose **1 Start Polymer and open browser** (it automatically
   starts Docker Desktop when supported, builds/starts the container, and opens the Web UI).
   The first build takes **10–20 minutes** (it downloads ~4 GB of scientific
   libraries and compiles the modules). This happens only once.
4. The browser opens at **<http://localhost:8501>**. Accept the **Terms of
   use** once; the interface then opens on the **Overview** page, which shows
   the three-step flow (*Prepare → Correct → Review*) and what is still missing.
   The language is switched with the **ENG** / **ITA** buttons at the bottom of the
   left menu, just above **Settings**. Theme (auto / light / dark), CPU/RAM limits,
   and the built-in **System performance test & core advisor** are in **Settings**
   (the top-bar icon also cycles the theme).
5. **Setup** page (once): **Download auxiliary data** (~1 GB) and save a
   **NASA Earthdata** or **Copernicus CDS** account so Polymer can fetch weather
   data (built-in climatologies cover most sensors, but **not PRISMA**). The
   page also shows the working folders and offers safe cache cleanup and a
   credential-free **diagnostic bundle**.
6. Put your **Level-1** products in the input folder (`data/input/` by default:
   `.SEN3` for Sentinel-3 OLCI, `.SAFE` for Sentinel-2 MSI, `.he5` for PRISMA,
   `.N1` for MERIS, `.L1C` for MODIS/VIIRS/SeaWiFS, `.nc` for PACE OCI / HYPSO)
   — or upload them in the app. Then open **New correction**, a five-step
   wizard with a live summary on the side:
   1. **Scenes** — pick one or more products (batch);
   2. **Sensor & meteo** — sensor and API (`auto` detects them), output format
      (`NetCDF4` default, or `HDF4` in v4, plus optional lossless georeferenced
      **ENVI** export), meteorological source (NASA / ERA5 / ECMWF / none — no
      climatologies for PRISMA), algorithm preset, output name;
   3. **Masks** — land handling (`mask` / `process` / `GSW` with threshold &
      aggregation), cloud mask, external mask files (auto-cropped),
      rectangular regions, quality bitmasks;
   4. **Fine-tuning** (optional) — CPU cores, crop, every Polymer parameter
      (modified values are marked and resettable), per-scene overrides (live predicted RAM updates as you tune settings);
   5. **Check & launch** — what will run, serial or parallel execution with
      CPU balancing, automatic pre-run product, RAM & disk-space checks, then **Launch**.

   Settings can be saved as **profiles**; the form is kept as a draft if you
   reload the page.
7. **Activity** shows live progress, per-task & batch ETA, logs and Cancel
   buttons; finished batches get a summary with **re-run failed**. **History**
   lets you filter past runs and load any configuration back into the wizard.
   **Results** lets you preview an RGB/variable map or the **quality flags**
   (with optional **North-up** orientation), download the Level-2 file
   (`NetCDF4` by default, or `HDF4` in v4), export a georeferenced **GeoTIFF**
   or lossless **ENVI** cube, open the output folder, or save the preview as PNG.
   A chime confirms finished runs.

### Subsequent starts (daily use)

After the first build, you do **not** need the install script again and startup
takes only a few seconds (Docker Desktop is started automatically if closed).

#### Windows (10 / 11)
- **File Explorer:** open the `polymer-docker` folder (default: `%USERPROFILE%\polymer-docker`) and **double-click `start-polymer-Windows.bat`**.
- **Windows Terminal (Command Prompt tab):**
  ```bat
  cd %USERPROFILE%\polymer-docker
  start-polymer-Windows.bat
  ```
- **PowerShell (or Windows Terminal PowerShell tab):**
  ```powershell
  cd $HOME\polymer-docker
  .\start-polymer-Windows.ps1
  ```
  *(If Windows blocks `.ps1` scripts due to `ExecutionPolicy`, run `.\start-polymer-Windows.bat` instead — it invokes PowerShell with `-ExecutionPolicy Bypass` automatically.)*

#### macOS
- **Finder:** open the `polymer-docker` folder (default: `~/polymer-docker`) and **double-click `start-polymer-macOS-Linux.command`**.
- **Terminal:**
  ```bash
  cd ~/polymer-docker
  ./start-polymer-macOS-Linux.command
  ```

#### Inside the TUI (or direct start)
- In the TUI menu, press **`1`** (*Start Polymer and open browser*) to start the container and open **<http://localhost:8501>** (or skip the menu completely by passing `start`: `start-polymer-Windows.bat start`, `.\start-polymer-Windows.ps1 start`, or `./start-polymer-macOS-Linux.command start`).
- To **stop** cleanly when finished: click **Quit Polymer** at the bottom of the Web UI sidebar, or press **`3`** (*Stop container*) in the TUI.

## After an update (no full rebuild)

When a new version of this project is released, the web interface notifies you in
the sidebar footer and **Settings** (with a periodic GitHub Releases check). You
do **not** rebuild from scratch:

1. Run **`./start-polymer-macOS-Linux.command update`** (macOS / Linux) or **`start-polymer-Windows.bat update`**
   (Windows), or open the launcher TUI and choose **Check / update Polymer-GUI** (`u`).
   It checks for active jobs, stops the container, updates the repository or ZIP
   files while **preserving `data/`**, and rebuilds using Docker's cached layers
   (usually under a minute for UI/app updates).
2. Or update manually: stop the container, run `git pull` (or unzip the new
   archive over the folder keeping `data/`), and restart with the launcher.

Your auxiliary data, credentials, language and history all live in `data/` and
are kept across updates. Re-download the auxiliary data only if the app says it
is missing.

## Where your files are

A `data/` folder is created next to the project:

| Folder | Content |
|---|---|
| `data/input` | Level-1 products to process (you put them here) |
| `data/output` | Level-2 results + `_jobs.log` (history) |
| `data/auxdata` | Polymer static tables (downloaded once) |
| `data/ancillary` | weather data downloaded automatically |
| `data/config` | encrypted NASA and Copernicus credentials (`.earthdata.enc`, `.cds.enc`), language, resource settings, licence acceptance |

Nothing is stored inside the container — you can delete and rebuild it without
losing your setup. `data/input` and `data/output` can be moved elsewhere (e.g. an
external drive) from **Working folders → Change the input / output folders** in
the app; restart with the launcher to apply.

## Documentation

- **Never used Docker?** Click-by-click guide: [`docker/HOWTO.md`](docker/HOWTO.md)
  · 🇮🇹 [`docker/HOWTO.it.md`](docker/HOWTO.it.md)
- **Reference:** [`docker/README_DOCKER.md`](docker/README_DOCKER.md)
  · 🇮🇹 [`docker/README_DOCKER.it.md`](docker/README_DOCKER.it.md)
- The in-app **Guide** page repeats the workflow, the first-run and the update steps.

## Command line (optional)

Instead of the web interface, you can run the official Polymer CLI tools inside
the container from the launcher (TUI option **`c`** → *Official Polymer CLI*,
or directly via `cli`):

```bash
./start-polymer-macOS-Linux.command cli polymer <input> <output.nc> [-j -1] [--roi y=0:500,x=0:500]
./start-polymer-macOS-Linux.command cli polymer-v4 <input> <output> [-fmt hdf4|netcdf4|autodetect]
./start-polymer-macOS-Linux.command cli get_auxdata
./start-polymer-macOS-Linux.command cli ancillary_era5 <YYYY-MM-DD> <YYYY-MM-DD> [--time_resolution N]
./start-polymer-macOS-Linux.command cli postprocess_olci <file.nc> <dir_out> [options]
./start-polymer-macOS-Linux.command cli postprocess_modis <file.nc> <dir_out> [options]
./start-polymer-macOS-Linux.command cli postprocess_viirs <file.nc> <dir_out> [options]
./start-polymer-macOS-Linux.command cli shell          # interactive bash in the 'polymer' conda env
./start-polymer-macOS-Linux.command cli exec <command...>  # any command in the 'polymer' conda env
./start-polymer-macOS-Linux.command cli help           # full CLI help & path mapping
```

(On Windows, use `start-polymer-Windows.bat cli ...` in Command Prompt / Terminal, or `.\start-polymer-Windows.ps1 cli ...` / `.\start-polymer-Windows.bat cli ...` in PowerShell.)

Or control Docker Compose directly from the repository root:

```bash
docker compose -f docker/docker-compose.yml up --build   # first time / after update
docker compose -f docker/docker-compose.yml up           # normal start
docker compose -f docker/docker-compose.yml down          # stop
```

## Notes and limits

- The image builds natively for **linux/amd64** and **linux/arm64** from
  `docker/environment.amd64.yml` and `docker/environment.arm64.yml`, installing
  the official Polymer v5.0.0 HYGEOS PyPI packages (`hygeos-core`, `eoread`,
  `eotools`, `luts`).
- **Supported sensors & Docker GUI validation status:**

  | Sensor | Polymer API | Docker GUI status | Input / Notes |
  |---|---|---|---|
  | **PRISMA** | v5 / v4 | ✅ Validated (v4) | `PRS_L1_STD_OFFL_*.he5` (+ `PRS_L2C_STD_*.he5` for v4) |
  | **Sentinel-3 OLCI** | v5 / v4 | 🧪 Not yet validated | `.SEN3` (optional OLCI post-processing adds `STREAK` + `CLOUD_EDGE`) |
  | **Sentinel-2 MSI** | v5 / v4 | 🧪 Not yet validated | `.SAFE` |
  | **ENVISAT MERIS** | v5 / v4 | 🧪 Not yet validated | `.N1` or `.SEN3` |
  | **MODIS Aqua** | v5 / v4 | 🧪 Not yet validated | `.L1C` (requires NASA OBPG `l2gen`) |
  | **VIIRS (SNPP / JPSS-1 / JPSS-2)** | v5 / v4 | 🧪 Not yet validated | `.L1C` (requires NASA OBPG `l2gen`) |
  | **SeaWiFS** | v5 / v4 | 🧪 Not yet validated | `.L1C` (requires NASA OBPG `l2gen`) |
  | **Landsat 8/9 OLI** | v5 / v4 | 🧪 Not yet validated | Collection 2 |
  | **ISS HICO** | v5 / v4 | 🧪 Not yet validated | Level-1B |
  | **PACE OCI** | v5 | 🧪 Not yet validated | `.nc` (NetCDF4 output only) |
  | **HYPSO HSI** | v5 | 🧪 Not yet validated | `.nc` (NetCDF4 output only) |
  | **EnMAP** | v5 | 🧪 Not yet validated | Level-1B (NetCDF4 output only) |
  | **GCOM-C SGLI** | v5 | 🧪 Not yet validated | Level-1B (NetCDF4 output only) |
  | **VENµS** | v5 | 🧪 Not yet validated | Level-1C (NetCDF4 output only) |
  | **SeaHawk HawkEye** | v5 | 🧪 Not yet validated | `.L1C` (requires NASA OBPG `l2gen`; NetCDF4 output only) |

  - **✅ Validated:** at least two atmospheric corrections run on real satellite imagery through this Docker GUI, with results verified alongside a remote-sensing expert.
  - **🧪 Not yet validated:** supported by the upstream Polymer engine, but not yet verified end-to-end through this Docker GUI (review Level-2 outputs carefully).
  - With `API = auto`, Polymer GUI uses **v5** by default and automatically falls back to **v4** when v4-only options are selected (ASCII `.csv`, SNAP `.nc`, `HDF4` output, embedded Sentinel-2 `ECMWFT`, or external/custom masks).
- **PRISMA** in v4 needs the Level-1 (`PRS_L1_STD_OFFL_*.he5`) **and** its Level-2C
  companion (`PRS_L2C_STD_*.he5`) together in `data/input/`; the interface checks
  this before starting.
- MODIS / VIIRS / SeaWiFS / HawkEye need **Level-1C** files prepared beforehand with NASA
  OBPG `l2gen` (not included here).

## Licence and citation

Polymer is distributed under the Polymer licence v2.0 — see
[`LICENCE.TXT`](LICENCE.TXT). Free for scientific/non-commercial use;
redistribution is not permitted.

When acknowledging Polymer in scientific work, cite:

> François Steinmetz, Pierre-Yves Deschamps, and Didier Ramon,
> "Atmospheric correction in presence of sun glint: application to MERIS",
> Opt. Express 19, 9783–9800 (2011). <http://dx.doi.org/10.1364/OE.19.009783>

> François Steinmetz and Didier Ramon, "Sentinel-2 MSI and Sentinel-3 OLCI
> consistent ocean colour products using POLYMER", Proc. SPIE 10778 (2018).
> <https://doi.org/10.1117/12.2500232>
