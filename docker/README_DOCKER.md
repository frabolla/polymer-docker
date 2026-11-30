# Polymer in Docker, with a graphical interface

> 🇮🇹 Versione italiana: [README_DOCKER.it.md](README_DOCKER.it.md)
>
> 🐣 Never used Docker? Follow the fully step-by-step, click-by-click guide:
> **[HOWTO.md](HOWTO.md)** (🇮🇹 [HOWTO.it.md](HOWTO.it.md)).

This folder contains everything needed to use **Polymer** without installing
Python, without compiling anything and without the command line. Parameters are
set from a web page that opens in your browser. The interface is in English by
default; Italian can be selected from the sidebar.

> **Licence.** Polymer belongs to HYGEOS and **may not be redistributed** (see
> `LICENCE.TXT`, Section 2). That is why only the *build recipe* is provided here:
> the Docker image is built on your own computer, locally. On first run you must
> accept Polymer's Terms of use.

---

## 1. Install Docker Desktop (once)

| System | Link |
|---|---|
| Windows 10/11 | <https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe> |
| macOS (Apple Silicon: M1/M2/M3/M4) | <https://desktop.docker.com/mac/main/arm64/Docker.dmg> |
| macOS (Intel) | <https://desktop.docker.com/mac/main/amd64/Docker.dmg> |
| Linux | <https://docs.docker.com/desktop/install/linux/> |

Install it, start **Docker Desktop** and wait until the whale icon is steady
("running").

## 2. Download this repository

- Green **Code → Download ZIP** button on GitHub, then extract the folder;
- or, if you have git: `git clone <repository-url>`.

## 3. Start Polymer (Interactive TUI)

Run the launcher for your system (opens an interactive **TUI** to start, stop,
restart, rebuild, inspect logs/RAM, pick folders, or view fork credits):

- **Windows** → double-click `start-polymer.bat` in the project root (or
  `docker/launchers/Start-Polymer-Windows.bat`).
  (First time: on the *"Windows protected your PC"* box, **More info → Run anyway**)
- **macOS** → double-click `start-polymer.command` in the project root (or
  `docker/launchers/Start-Polymer-macOS-Linux.command`).
- **Linux** → in a terminal in the project folder run `./start-polymer.command`
  (or `bash start-polymer.command`). Works with both Docker Desktop and Docker
  Engine + `docker-compose-plugin`.

**macOS, one-time unlock.** A launcher from a downloaded ZIP is quarantined by
Gatekeeper and loses its runnable flag. In **Terminal**, run once (drag the files
in so you don't type paths):

```bash
xattr -dr com.apple.quarantine  <the unzipped project folder>
chmod +x  <the unzipped project folder>/start-polymer.command  <the unzipped project folder>/docker/launchers/Start-Polymer-macOS-Linux.command
```

Then double-click it. If macOS still blocks it, right-click → **Open** → **Open**,
or **System Settings → Privacy & Security → Open Anyway**. (With `git clone`
instead of a ZIP this is not needed.)

In the TUI, select **1 Start Polymer and open browser**. The **first run** takes
**10–20 minutes** (it downloads ~4 GB of scientific libraries and compiles the
compute modules). Later starts are almost instant.

When it is ready, the browser opens by itself at **<http://localhost:8501>**.

> Alternatively, from a terminal in the repository folder:
> ```bash
> docker compose -f docker/docker-compose.yml up --build
> ```
>
> **Official Polymer CLI (terminal):** press **`c`** in the TUI (*Official Polymer CLI*) or run `./start-polymer.command cli help` (`start-polymer.bat cli help` on Windows) to run `polymer`, `polymer.get_auxdata`, `polymer.ancillary_era5`, `polymer.postprocess_modis`, or open an interactive `polymer` conda shell inside the container (works whether the container is running or stopped; relative names map to `/data/input` and `/data/output`).

### Classic or Beta web interface

Two web interfaces run on the same engine, folders, queue, history and saved
profiles, so you can switch between them at any time:

- **Classic** (default) — <http://localhost:8501>
- **Beta** — <http://localhost:8501/beta>: a redesigned, workflow-first
  interface (*Overview → Setup → New correction in 5 guided steps → Activity →
  Results*), with light/dark theme, a live summary of the run being configured,
  automatic pre-run check, and a draft that survives a page reload.

Choose which one the launcher opens: press **`u`** in the TUI, or run
`./start-polymer.command ui beta` / `ui classic` (`start-polymer.bat ui beta` on
Windows). The choice is saved in `data/config/.polymer_ui`. Add `--beta` or
`--classic` to any command to override it once (e.g. `start --beta`). Each
interface also has a link to the other one in its sidebar.

## 4. First-time setup (in the interface)

The first launch opens a focused **"Set up Polymer — one time"** page. When the
three steps below are done it is replaced by the working interface, where
**Processing** is the main tab. Everything you enter is saved in `data/config/`
and reused automatically on every later start.

1. **Accept Polymer's Terms of use.**
2. **Download auxiliary data** (about 1 GB, once).
3. **Meteorological data credentials**: enter your
   [NASA Earthdata](https://urs.earthdata.nasa.gov/users/new) username/password
   or your [CDS API key](https://cds.climate.copernicus.eu/user/register).
   Without credentials, Polymer still works for most sensors using built-in
   climatologies — **except PRISMA**, which requires this download and will not
   run without a NASA Earthdata (or Copernicus CDS) account.

## 5. Process a product

1. Get your **Level-1** products into `data/input/`, either by copying them into
   the folder that appeared next to the repository (`.SEN3` folders for
   Sentinel-3 OLCI, `.SAFE` for Sentinel-2 MSI, `.he5` for PRISMA, `.N1` for
   MERIS, `.L1C` for MODIS/VIIRS/SeaWiFS, `.nc` for PACE OCI / HYPSO…) **or**
   with the **Upload a product** panel on the Processing tab (drop a `.zip` for
   folder products, or a single-file product).
   *To keep the data elsewhere (e.g. an external drive), use **Working folders →
   Change the input / output folders** and restart with the launcher.*
2. On the **Processing** tab: optionally save/load a **configuration profile**,
   pick the product(s) and **Execution mode** (serial or parallel with
   automatic CPU core balancing); with sensor `auto` the interface shows the
   detected sensor (for **PRISMA** and **HICO** choose it manually) and selects
   Polymer API `v4` or `v5` automatically. Set the meteorological source,
   **Masks Manager** (land handling / GSW threshold & aggregation, cloud mask,
   external masks with auto-crop, rectangular regions, bitmask flags), and any
   advanced parameters.
3. Optionally click **Check configuration** to validate inputs, credentials,
   caches, and masks before queueing, then press **Run Polymer**. Progress bars,
   ETA, and logs update while it runs; you can **Cancel** individual jobs or the
   whole batch at any time. It keeps running if you switch tabs or close the tab.
4. Select **several products at once** for batch processing — a summary table
   shows which succeeded, and a button re-runs just the failed ones.
5. On the **Results** tab: pick an output file and **Download** it, export a
   georeferenced **GeoTIFF**, or copy the `data/output` path from the *Working
   folders* panel to open it on your computer. The quick preview renders either
   an RGB/variable map (saveable as PNG) or a **Quality flags / masks**
   overlay. **History** lets you filter past runs and reload any saved
   configuration into the form; **Setup** includes cache cleanup and a
   credential-free **diagnostic bundle** download.

## 6. Stop / update

- Stop: click **Quit Polymer** at the bottom of the left sidebar (can also quit
  Docker Desktop and close the launcher), or run
  `docker compose -f docker/docker-compose.yml down`.
- Update after a `git pull`: restart with the launcher (it rebuilds if needed) or
  `docker compose -f docker/docker-compose.yml up --build`.

## Where the data goes

A `data/` folder is created next to the repository:

| Folder | Content |
|---|---|
| `data/input` | Level-1 products to process (you put them here) |
| `data/output` | Level-2 results + `_jobs.log` (history) |
| `data/auxdata` | Polymer static tables (downloaded once) |
| `data/ancillary` | meteorological data downloaded automatically |
| `data/config` | credentials (`.netrc`, `.cdsapirc`), language and licence consent |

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
| "port 8501 already in use" | change `127.0.0.1:8501:8501` to `127.0.0.1:8502:8501` in `docker/docker-compose.yml` and open `http://localhost:8502` |
| Build failed halfway | `docker compose -f docker/docker-compose.yml build --no-cache` |
| Processing slower than expected on Apple Silicon | a native `arm64` image is built automatically. If your Docker is set to force `linux/amd64`, disable that so it builds native. |
| "out of memory" during processing | in Docker Desktop → *Settings → Resources* raise the RAM (≥ 8 GB recommended) |
| Need more disk space | the image + auxiliary data take ~6–7 GB |

## Known limits

- The image builds natively for `linux/amd64` and `linux/arm64` (Apple Silicon
  uses the explicit lockfile `docker/conda-linux-aarch64.lock`, generated from
  `docker/environment.arm64.yml`, instead of the amd64 lock).
- **PRISMA needs two files** (`PRS_L1_STD_OFFL_*.he5` **and** `PRS_L2C_STD_*.he5`,
  same name, both in `data/input/`) **and** a NASA Earthdata / Copernicus CDS
  account for the meteo data. The interface checks both and refuses to start
  otherwise, with a message telling you what is missing.
- MODIS/VIIRS/SeaWiFS need **Level-1C** files prepared beforehand with `l2gen`
  (NASA OBPG), which is not included here.
- The interface supports both Polymer's **v4 API** (`run_atm_corr` — OLCI, MSI,
  MERIS, MODIS, VIIRS, SeaWiFS, PRISMA, Landsat-8 OLI, HICO) and **v5 API**
  (`run_polymer` — OLCI, PACE OCI, HYPSO, NetCDF output only; external mask
  files, rectangular mask regions, and custom cloud/GSW thresholds are v4-only).
