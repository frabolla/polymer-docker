# Polymer in Docker, with a graphical interface

> 🇮🇹 Versione italiana: [README_DOCKER.it.md](README_DOCKER.it.md)
>
> 🐣 Never used Docker? Follow the fully step-by-step, click-by-click guide:
> **[HOWTO.md](HOWTO.md)** (🇮🇹 [HOWTO.it.md](HOWTO.it.md)).

This folder contains everything needed to use **Polymer** without installing
Python, without compiling anything and without the command line. Parameters are
set from a web page that opens in your browser. The interface is in English by
default; Italian can be selected on the Terms screen, with the **ENG / ITA** buttons at the bottom of the left menu, or in **Settings**.

> **Licence.** Polymer belongs to HYGEOS and **may not be redistributed** (see
> `LICENCE.TXT`, Section 2). That is why only the *build recipe* is provided here:
> the Docker image is built on your own computer, locally. On first run you must
> accept Polymer's Terms of use.

---

## System requirements

- **Memory (RAM):** at least **8 GB** on the computer **and** assigned to Docker Desktop / Docker Engine (**16 GB or more recommended**). Lower allocations risk out-of-memory failures on large scenes (MSI 10 m, PRISMA) or parallel batches.
  - The launcher and Web UI **Overview** check both host RAM and Docker RAM on startup.
  - Inside **New correction**, a **live predicted RAM indicator** shows the expected memory usage as you change sensor, resolution, crop, parallel workers, or CPU cores.
- **Disk space:** ~8–10 GB free for the Docker image build and auxiliary data (~1 GB), plus enough room for your Level-1 inputs and Level-2 outputs. Free disk space on input/output/cache folders is checked automatically before every run.
- **CPU core advisor:** in **Settings → System performance test & core advisor**, run the 3-second local benchmark (no scenes needed) to see your multi-core scaling curve and apply recommended single-scene / parallel worker settings in one click.

## 1. Install Docker Desktop (once)

| System | Link |
|---|---|
| Windows 10/11 | <https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe> |
| macOS (Apple Silicon: M1/M2/M3/M4) | <https://desktop.docker.com/mac/main/arm64/Docker.dmg> |
| macOS (Intel) | <https://desktop.docker.com/mac/main/amd64/Docker.dmg> |
| Linux | <https://docs.docker.com/desktop/setup/install/linux/> |

Install it, start **Docker Desktop** and wait until the whale icon is steady
("running").

## 2. Download this repository

- Green **Code → Download ZIP** button on GitHub, then extract the folder;
- or, if you have git: `git clone <repository-url>`.

## 3. Start Polymer (First run & subsequent starts)

### First launch (build & initial setup)

1. Run the launcher for your system (opens an interactive **TUI** to start, stop,
   restart, rebuild, inspect logs/RAM, pick folders, or view fork credits):
   - **Windows** → double-click `start-polymer-Windows.bat` in the project root (or
     `docker/launchers/Start-Polymer-Windows.bat`), or run `start-polymer-Windows.bat`
     from **Windows Terminal** / Command Prompt, or `.\start-polymer-Windows.ps1` / `.\start-polymer-Windows.bat`
     from **PowerShell** (if PowerShell blocks `.ps1` scripts via `ExecutionPolicy`, use `.\start-polymer-Windows.bat`).
     (First time: on the *"Windows protected your PC"* box, **More info → Run anyway**.)
   - **macOS** → double-click `start-polymer-macOS-Linux.command` in the project root (or
     `docker/launchers/Start-Polymer-macOS-Linux.command`), or run `./start-polymer-macOS-Linux.command` in **Terminal**.
   - **Linux** → in a terminal in the project folder run `./start-polymer-macOS-Linux.command`
     (or `bash start-polymer-macOS-Linux.command`). Works with both Docker Desktop and Docker
     Engine + `docker-compose-plugin`.

2. **macOS, one-time unlock (ZIP download only).** A launcher from a downloaded ZIP is quarantined by
   Gatekeeper and loses its runnable flag. In **Terminal**, run once (drag the files
   in so you don't type paths):

   ```bash
   xattr -dr com.apple.quarantine  <the unzipped project folder>
   chmod +x  <the unzipped project folder>/start-polymer-macOS-Linux.command  <the unzipped project folder>/docker/launchers/Start-Polymer-macOS-Linux.command
   ```

   Then double-click it. If macOS still blocks it, right-click → **Open** → **Open**,
   or **System Settings → Privacy & Security → Open Anyway**. (With `git clone`
   instead of a ZIP this is not needed.)

3. In the TUI, select **1 Start Polymer and open browser**. The **first run** takes
   **10–20 minutes** (it downloads ~4 GB of scientific libraries and compiles the
   compute modules).

4. When it is ready, the browser opens by itself at **<http://localhost:8501>**.

### Subsequent starts (daily use)

After the first build, starting Polymer takes only a few seconds (the launcher
automatically starts Docker Desktop if it is closed):

- **Windows (File Explorer / Windows Terminal / CMD):** double-click `start-polymer-Windows.bat` or run `start-polymer-Windows.bat` inside the project folder.
- **Windows (PowerShell / Windows Terminal PowerShell tab):** run `.\start-polymer-Windows.ps1` (or `.\start-polymer-Windows.bat`) inside the project folder.
- **macOS (Finder / Terminal):** double-click `start-polymer-macOS-Linux.command` or run `./start-polymer-macOS-Linux.command` inside the project folder.
- **Direct start (skip TUI menu):** add `start` (`start-polymer-Windows.bat start`, `.\start-polymer-Windows.ps1 start`, `./start-polymer-macOS-Linux.command start`).
- **Clean shutdown:** click **Quit Polymer** at the bottom of the Web UI sidebar, or press **`3`** (*Stop container*) in the TUI.

> Alternatively, from a terminal in the repository folder:
> ```bash
> docker compose -f docker/docker-compose.yml up --build
> ```
>
> **Official Polymer CLI (terminal):** press **`c`** in the TUI (*Official Polymer CLI*) or run `./start-polymer-macOS-Linux.command cli help` (`start-polymer-Windows.bat cli help` in Windows Terminal / Command Prompt, or `.\start-polymer-Windows.ps1 cli help` in PowerShell) to run `polymer` (v5), `polymer-v4` (legacy v4), `polymer.get_auxdata`, `polymer.v4.ancillary_era5`, `polymer.postprocess_olci`, `polymer.v4.postprocess_modis`, `polymer.v4.postprocess_viirs`, or open an interactive `polymer` conda shell inside the container (works whether the container is running or stopped; relative names map to `/data/input` and `/data/output`).

## 4. First-time setup (in the interface)

After accepting **Polymer's Terms of use**, the interface opens on the
**Overview** page: it shows the flow *Prepare → Correct → Review* and a
readiness checklist. Language (**English** / **Italiano**), theme
(automatic / light / dark), CPU/RAM limits and the **System performance test & core advisor** can be configured at any time in
**Settings** (bottom of the left menu, under the **ENG / ITA** language buttons; the top bar also has a quick theme button).
Everything you enter is saved in `data/config/` and reused on every later start.

On the **Setup** page (once):

1. **Reference data** — **Download / update auxiliary data** (about 1 GB).
2. **Meteo accounts** — your
   [NASA Earthdata](https://urs.earthdata.nasa.gov/users/new) username/password
   (or API Bearer token) and/or your [CDS API key](https://cds.climate.copernicus.eu/user/register)
   (each can be verified before saving). Without credentials Polymer still works
   for most sensors using built-in climatologies — **except PRISMA**.
3. **Folders** — shows the input/output/config folders on your computer (with
   **Open folder** buttons when started via the launcher) and lets you choose
   other ones (active after a restart from the launcher).
4. **Maintenance & diagnostics** — safe cache cleanup and a credential-free
   diagnostic bundle.

## 5. Process a product

1. Get your **Level-1** products into the input folder (`data/input/` by
   default: `.SEN3` folders for Sentinel-3 OLCI, `.SAFE` for Sentinel-2 MSI,
   `.he5` for PRISMA, `.N1` for MERIS, `.L1C` for MODIS/VIIRS/SeaWiFS, `.nc` for
   PACE OCI / HYPSO…) **or** upload them in step 1 of **New correction** (drop a
   `.zip` for folder products, or a single-file product).
2. Open **New correction** and follow the five steps; a summary on the side
   shows the effective settings and anything still to fix:
   1. **Scenes** — select one product, or several for a batch.
   2. **Sensor & meteo** — sensor and Polymer API (`auto` detects them, PRISMA included; pick
      **HICO** by hand), output format (`NetCDF4` default, `HDF4`
      in v4, plus optional lossless georeferenced **ENVI** cube), meteorological
      source, algorithm preset and output name.
   3. **Masks** — land handling (mask / correct land too / GSW with threshold &
      aggregation), cloud mask, external mask files (auto-cropped), rectangular
      regions and quality bitmasks.
   4. **Fine-tuning** (optional) — CPU cores (`multiprocessing`, default `2`;
      increasing parallel processes increases RAM usage), crop, all Polymer
      parameters (changed values are marked and can be reset one by one) and
      per-scene overrides.
   5. **Check & launch** — the list of jobs that will run, serial or parallel
      execution (with CPU balancing), automatic pre-run product, RAM & free disk space checks, then
      **Launch correction**.

   **Profiles** save and reload a whole configuration; the form is also kept as
   a draft if you reload the page.
3. **Activity → Live** shows progress bars, ETA and logs; **Cancel** stops a job
   or the whole batch. Jobs keep running if you close the browser. A finished
   batch shows which scenes succeeded and a button re-runs just the failed ones.
   **Activity → History** lists past runs and can load any configuration back
   into the wizard.
4. **Results**: pick an output file, preview an RGB/variable map or the
   **quality flags** (with optional **North-up** orientation), **Download** it,
   export a georeferenced **GeoTIFF** or lossless **ENVI** archive, open the
   output folder, or save the preview as PNG.

## 6. Stop / update

- Stop: click **Quit Polymer** at the bottom of the left menu (can also close the
  browser tab, quit Docker Desktop and exit the launcher), or run
  `docker compose -f docker/docker-compose.yml down`.
- Update automatically via the launcher: run `./start-polymer-macOS-Linux.command update`
  (macOS/Linux) or `start-polymer-Windows.bat update` (Windows), or press **`u`** in the
  launcher TUI (preserves `data/` and rebuilds cached layers).
- Update after a manual `git pull`: restart with the launcher (it rebuilds if needed) or
  `docker compose -f docker/docker-compose.yml up --build`.

## Where the data goes

A `data/` folder is created next to the repository:

| Folder | Content |
|---|---|
| `data/input` | Level-1 products to process (you put them here) |
| `data/output` | Level-2 results + `_jobs.log` (history) |
| `data/auxdata` | Polymer static tables (downloaded once) |
| `data/ancillary` | meteorological data downloaded automatically |
| `data/config` | encrypted credentials (`.earthdata.enc`, `.cds.enc`), language, settings and licence consent |

None of this data lives inside the image: you can delete and rebuild the image
without losing your setup and downloads.

On **Linux** the launcher runs the interface as your own user, so the files it
writes in `data/` belong to you (not `root`). If you start it by hand with
`docker compose`, export `POLYMER_UID=$(id -u) POLYMER_GID=$(id -g)` first to get
the same. On macOS / Windows Docker Desktop handles file ownership itself.

When you move the input / output folders, give a full path to one of **your own**
folders (e.g. `/Users/name/satellite`, `D:\satellite`): whole disks and system
folders (`/`, `/etc`, `C:\Windows`, …) are refused, because the folder is
mounted read-write into the container.

## Troubleshooting

| Problem | Fix |
|---|---|
| "port 8501 already in use" | Another program is using that number. Close it, or write the line `POLYMER_PORT=8502` in the file `data/config/dirs.env` (create it if missing), restart Polymer, and use <http://localhost:8502>. |
| Build failed halfway | `docker compose -f docker/docker-compose.yml build --no-cache` |
| Processing slower than expected on Apple Silicon | a native `arm64` image is built automatically. If your Docker is set to force `linux/amd64`, disable that so it builds native. |
| "out of memory" during processing | lower **Number of CPU cores** (`multiprocessing`, default `2`) to `0` or `1` in *Fine-tuning* (more parallel processes use more RAM), run **Settings → Run performance test** to calibrate safe cores, or raise Docker Desktop → *Settings → Resources* RAM (at least 8 GB, 16+ GB recommended) |
| Need more disk space | the image + auxiliary data take ~6–7 GB; pre-run check blocks launches if `data/output` lacks space for the result + 250 MB safety margin |

## Known limits

- The image builds natively for `linux/amd64` and `linux/arm64` from
  `docker/environment.amd64.yml` and `docker/environment.arm64.yml` (installing
  the official Polymer v5.0.0 HYGEOS PyPI packages).
- **PRISMA needs two files** (`PRS_L1_STD_OFFL_*.he5` **and** `PRS_L2C_STD_*.he5`,
  same name, both in `data/input/`; with v5 a single `PRS_L2C_*` file with the
  same acquisition time is also accepted) **and** a NASA Earthdata / Copernicus
  CDS account for the meteo data, with both v4 and v5. The interface checks
  both and refuses to start otherwise, with a message telling you what is
  missing (it never switches API to work around it).
- **PRISMA and the Polymer API:** with `auto` PRISMA runs on **v5** (recommended,
  shown under the API selector); choose **v4** explicitly to use the legacy
  chain. `auto` falls back to v4 only when a v4-only option is selected (HDF4
  output, external/custom masks, v4 dataset presets), and the interface says
  which one.
- MODIS/VIIRS/SeaWiFS/HawkEye need **Level-1C** files prepared beforehand with `l2gen`
  (NASA OBPG), which is not included here.
- The interface supports both Polymer's **v5.0.0 API** (`run_polymer`, default in
  `auto` mode — all 15 sensors including OLCI, MSI, MERIS, MODIS, VIIRS,
  SeaWiFS, PRISMA, Landsat 8/9 OLI, HICO, PACE OCI, HYPSO, EnMAP, SGLI, VENµS,
  and HawkEye; NetCDF4 output, NASA & ERA5 ancillary, custom cloud thresholds,
  optional OLCI `STREAK`/`CLOUD_EDGE` post-processing) and the legacy **v4 API**
  (`polymer.v4.main.run_atm_corr`, automatic fallback for ASCII CSV (the file
  needs a `DETECTOR` column, 0 if unknown; the `TOAR_xx` columns are
  reflectances, `pi*L/(F0*cos(SZA))` already corrected for polarisation, for
  MODIS, VIIRS and SeaWiFS, and radiances for MERIS and OLCI), SNAP
  NetCDF, HDF4 output, embedded Sentinel-2 `ECMWFT`, and external/custom masks).
- **Crop with Polymer v5:** the crop rows/columns always refer to the original
  product grid (as in v4). v5 re-orients the image (south up), and the
  interface converts the crop for PRISMA, MSI, Landsat 8/9, MERIS `.N1`, VENµS,
  HYPSO, PACE OCI and EnMAP. For OLCI, MERIS `.SEN3`, HICO, MODIS, VIIRS and
  SeaWiFS a crop makes `auto` use v4 (an explicit v5 is refused), and SGLI /
  HawkEye scenes must be processed whole. The v5 output image itself is
  stored in this south-up orientation; latitude/longitude stay exact.
- **Sensor validation status:** currently **PRISMA** is the only sensor
  validated end-to-end through this Docker GUI (at least two atmospheric
  corrections on real imagery verified with a remote-sensing expert), with
  the **v4** API; PRISMA on v5.0.0 has not been verified on real imagery yet. All other
  sensors remain available in the UI, but have not yet completed this
  verification (see the table in [`README.md`](../README.md#notes-and-limits)).
