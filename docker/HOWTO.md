# HOW-TO — Run Polymer for the first time (graphical, with Docker Desktop)

> 🇮🇹 Versione italiana: [HOWTO.it.md](HOWTO.it.md)

This guide is for someone who has **never used Docker** and wants to do
**everything with the mouse** — no commands, no text to type.

You use only three things:

1. **Docker Desktop** — an app with a normal window, buttons and menus.
2. **A launcher** — a file you double-click.
3. **The Polymer interface** — a normal web page in your browser.

Parts 1–3 are done once. After that, using Polymer is a double-click.

> **Before you start — System requirements:** Polymer needs a computer with at
> least **8 GB of RAM** (**16 GB or more recommended**) and at least **8 GB**
> assigned to Docker Desktop (plus ~10 GB free disk space for setup and room
> for your satellite files). The launcher and web interface check these limits
> automatically and warn you if memory or disk space is too low.

---

## Part 1 — Install Docker Desktop

### Windows 10 / 11

1. Download the installer:
   <https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe>
2. Double-click **`Docker Desktop Installer.exe`**.
3. Leave every option as proposed (keep **"Use WSL 2"** ticked) and click **OK**.
   If the installer offers to install extra Windows components, **accept**.
4. When it finishes, click **"Close and restart"**. Your PC restarts.
5. After the restart, open **Docker Desktop** from the Start menu.
6. In the window, click **Accept** on the *Docker Subscription Service Agreement*
   (free for personal use).
7. On the sign-in screen click **"Continue without signing in"**, then skip the
   survey.
8. Look near the clock (bottom-right of the screen, click the small **^** to show
   hidden icons): a whale icon 🐳 appears. Wait until it stops moving.

> If Windows shows a message that "WSL 2" is missing even after restarting, open
> Docker Desktop's own message — it has a **button** that installs it for you —
> or follow <https://docs.docker.com/desktop/setup/install/windows-install/>.

### macOS

1. Find out which Mac you have: click the **Apple menu** (top-left) →
   **About This Mac**.
   - It says **"Chip: Apple M1 / M2 / M3 / M4"** → you have **Apple Silicon**.
   - It says **"Processor: Intel"** → you have **Intel**.
2. Download the matching installer:
   - Apple Silicon: <https://desktop.docker.com/mac/main/arm64/Docker.dmg>
   - Intel: <https://desktop.docker.com/mac/main/amd64/Docker.dmg>
3. Double-click the downloaded **`Docker.dmg`**. A window opens showing the
   **Docker** icon and an **Applications** folder — drag the Docker icon onto
   the Applications folder.
4. Open **Launchpad** or the **Applications** folder and click **Docker**.
5. A box says the app was downloaded from the Internet → click **Open**.
6. A box asks for **privileged access** → type your Mac login password and
   confirm (this happens only once).
7. Click **Accept** on the agreement, then **"Continue without signing in"**.
8. A whale icon 🐳 appears in the menu bar at the top of the screen. Wait until
   it stops moving.

### Linux

Install **Docker Desktop for Linux** by downloading the package for your
distribution from <https://docs.docker.com/desktop/setup/install/linux/> and
opening it with your software installer, then launch **Docker Desktop** from your
applications menu.

---

## Part 2 — Check that Docker Desktop is ready

1. Open the **Docker Desktop** window (click the whale icon 🐳, then
   **"Dashboard"** / **"Open Docker Desktop"** if needed).
2. Look at the **bottom-left corner** of the window: you should see a **green
   dot** and the words **"Engine running"**.

✅ If it says **"Engine running"**, you are ready. You can minimize the window;
leave the app open.

---

## Part 3 — Download Polymer

1. Open the project page on GitHub in your browser.
2. Click the green **`Code`** button, then **Download ZIP**.
3. Open your **Downloads** folder and **extract** (unzip) the file:
   - Windows: right-click the ZIP → **Extract All… → Extract**.
   - macOS: double-click the ZIP.
4. You now have a folder, e.g. **`polymer-docker-master`**. Drag it into your
   **Documents** folder so it is easy to find later.

---

## Part 4 — First start (interactive TUI)

1. Open the folder from Part 3 (you can use **`start-polymer-Windows.bat`** /
   **`start-polymer-macOS-Linux.command`** directly in the main folder, or open
   **`docker`** → **`launchers`**).

2. **macOS only — one-time unlock.** A launcher taken from a downloaded ZIP is
   blocked by macOS (Gatekeeper) and is not marked runnable. Do this once:
   1. Open **Terminal** (press ⌘ + Space, type `Terminal`, press Return).
   2. In the Terminal window type `xattr -dr com.apple.quarantine ` (keep the
      space at the end), then **drag the project folder** from Finder onto the
      Terminal window and press **Return**.
   3. Type `chmod +x ` (again, keep the trailing space), **drag**
      `start-polymer-macOS-Linux.command` and `docker/launchers/Start-Polymer-macOS-Linux.command`
      from Finder onto the Terminal window, and press **Return**.

   (If you got the project with `git clone` instead of a ZIP, you can skip this —
   git keeps the file runnable.)

3. Launch Polymer for your system:
   - **Windows** → double-click **`start-polymer-Windows.bat`** (or
     `docker/launchers/Start-Polymer-Windows.bat`)
   - **macOS** → double-click **`start-polymer-macOS-Linux.command`** (or
     `docker/launchers/Start-Polymer-macOS-Linux.command`)
   - **Linux** → open a terminal in the project folder and run
     `./start-polymer-macOS-Linux.command` (or `bash start-polymer-macOS-Linux.command`)

   **macOS — first time only:** if you still see *"cannot be opened because it is
   from an unidentified developer"* (or *"Apple could not verify…"*):
   right-click the file → **Open** → **Open**. If there is no **Open** button,
   go to  **System Settings → Privacy & Security**, scroll to the bottom, click
   **Open Anyway** next to the message about `start-polymer-macOS-Linux.command`,
   then confirm with **Open**. After this the normal double-click works.
   **Windows — first time only:** if a blue *"Windows protected your PC"* box
   appears, click **More info → Run anyway**.

4. The **Polymer Docker TUI** opens in a terminal window. Press **Enter** (or
   **1**) on **Start Polymer and open browser**. Text scrolls while it builds
   and starts — **the first start takes 10–20 minutes** because it downloads and
   compiles the scientific modules. Later starts take a few seconds.

5. When it is ready, your browser opens automatically at
   **<http://localhost:8501>**.
   If it does not open, type that address into your browser yourself, or use the
   Docker Desktop method in Part 7.

✅ You should see a page titled **"Polymer — Terms of use"**.

---

## Part 5 — Set up Polymer (in the web page)

### 5.1 Accept the terms (and pick your language)

The first page shows Polymer's **Terms of use**. At the **top-right** there are
two buttons with flags, **English** and **Italiano**: click the one you prefer
(your choice is remembered). Read the text, tick **"I have read and accept
Polymer's Terms of use"**, then click **Continue**.

The interface then opens on the **Overview** page. On the left there is the
menu — **Overview**, **Setup**, **New correction**, **Activity**, **Results**,
**Guide** — and at its bottom the **ENG** / **ITA** language buttons, **Settings**
(theme, CPU/RAM limits, and the 3-second **System performance test** to see how many
CPU cores fit your computer), **FAQ** (frequently asked questions, such as how
Polymer v4 and v5 results differ) and **Quit Polymer**. The round button at the
top-right also switches the theme (automatic / light / dark).
The **Readiness** card on the Overview tells you what is still missing (including system RAM checks).

### 5.2 Download the auxiliary data

1. Click **Setup** in the left menu.
2. In **1 · Reference data**, click **"Download / update auxiliary data"**.
3. Wait while it downloads about **1 GB** of reference tables (a progress bar is
   shown; you can open the log). This is done **only once**.

✅ The card shows a green **"Auxiliary data present"** badge.

### 5.3 (Optional) Weather-data account

Polymer can fetch ozone / wind / pressure automatically if you have a free
account. Without one it still works for most sensors using built-in data — but
**PRISMA will not run** without a NASA Earthdata or Copernicus CDS account.

In **Setup → 2 · Meteo accounts**, type your NASA Earthdata username and
password (or API Bearer token) and/or your Copernicus CDS API key, click **Verify** to check them,
then **Save** (NASA / CDS). The sign-up links are shown under the fields. If you do not want
an account now, click **Skip meteorological credentials for now**.

---

## Part 6 — Process a satellite product

1. Put your **Level-1** products into the **`data/input`** folder. This folder is
   **inside the folder you unzipped in Part 3**
   (`…/polymer-docker-master/data/input`). It appeared automatically at first
   start. Just drag your product folders/files into it with the mouse.
   (**Setup → 3 · Folders** shows the exact path and has a **Copy path** button.)

   Accepted: `.SEN3` folders (Sentinel-3 OLCI), `.SAFE` folders (Sentinel-2 MSI),
   `.he5` files (PRISMA), `.N1` files (MERIS), `.L1C` files
   (MODIS / VIIRS / SeaWiFS), `.nc` files (PACE OCI / HYPSO).

   **PRISMA takes two files:** the Level-1 (`PRS_L1_STD_OFFL_….he5`) **and** its
   Level-2C companion (`PRS_L2C_STD_….he5`, same name). Put **both** in
   `data/input`; select only the L1 in the interface. PRISMA also **requires a
   NASA Earthdata (or Copernicus CDS) account** for its weather data. The
   interface tells you if either is missing and does not start.

2. Click **New correction** in the left menu. Five steps are shown at the top;
   a **Summary** on the right shows what you chose and what is still to fix.
   Move between steps with the buttons at the bottom (or click a step).
   1. **Scenes** — tick one product (or several, for batch processing). Click
      the refresh icon if you just copied new files. You can also **Upload a
      product** here (a `.zip` for `.SEN3` / `.SAFE` folders, or a single file).
   2. **Sensor & meteo** — leave **Sensor** and **Polymer API** on automatic;
      the page shows the detected sensor (for **PRISMA** and **HICO** pick it
      yourself). Choose the **output format** (`NetCDF`, default, or `HDF` in v4;
      you can also tick an optional **ENVI** export, North up) and
      click one **meteorological data** source: **NASA Earthdata**,
      **Copernicus ERA5**, **Embedded ECMWF** (Sentinel-2 only) or **None**
      (built-in climatologies; not allowed for PRISMA). Nothing is pre-selected.
   3. **Masks** — how land is handled (**Mask land out**, the default;
      **Correct land pixels too**; or **Use the GSW land mask**), the cloud mask
      switch and thresholds, an optional external mask file, rectangular
      regions, and (folded) the pixel quality bitmasks. Defaults are fine for
      most uses.
   4. **Fine-tuning** — optional: CPU cores (`multiprocessing`, defaults to `2` to
      keep RAM usage low; increasing parallel processes increases RAM usage — the
      **Estimated RAM** box in the Summary panel updates live as you change options), a
      crop of the scene, every Polymer parameter (a changed value gets an orange
      dot and a reset button) and, with several scenes, per-scene overrides.
   5. **Check & launch** — a table shows exactly what will run. Choose
      **Serial** or **Parallel** execution. A **pre-run check** verifies every scene,
      estimated RAM, and free disk space on your output folder before allowing launch. Then click **Launch correction**.

   Tip: the **Profiles** button (top-right of the steps) saves the whole
   configuration under a name and reloads it later.

3. The page switches to **Activity → Live**: progress bars, remaining time and
   the detailed log update while it runs; **Cancel job** / **Cancel all** stop
   it. It keeps going if you close the browser. When it finishes you hear a
   short chime and see which scenes succeeded; **Re-run the … failed** retries
   only the failed ones.
4. Open **Results**: pick the output file on the left, click **Generate
   preview** to see an RGB/variable map or the **quality flags** (with optional
   **North-up** orientation), then **Download this file**, **Export GeoTIFF**
   (a georeferenced GIS raster), **Export ENVI**, **Open folder**, or
   **Save preview PNG**. The file is also in the **`data/output`** folder.

**Activity → History** shows your past runs (with search and a **Load into
form** button to reuse any run's settings). On the **Setup** page,
**Maintenance & diagnostics** lets you clean old caches safely or download a
credential-free diagnostic bundle. When you are done, click **Quit Polymer** at
the bottom of the left menu to stop Docker cleanly.

---

## Part 7 — Managing Polymer from the Docker Desktop window

Everything below is done with buttons in the Docker Desktop window — no typing.

1. Open **Docker Desktop** and click **Containers** in the left menu.
2. You see a row named **`polymer-gui`**.

| You want to… | Click… |
|---|---|
| **Open the interface** | the blue link **`8501:8501`** on that row — it opens the browser at the Polymer page |
| **Stop Polymer** | the **■ (Stop)** button on that row |
| **Start it again** | the **▶ (Start)** button on that row |
| **See what it is doing** | the container **name** → the **Logs** tab |
| **Delete it** (to rebuild fresh) | the **🗑 (Delete)** button — your `data/` folder is kept |

To start Polymer after your computer was switched off: make sure Docker Desktop
shows **"Engine running"**, then either double-click the launcher (Part 4) or
press **▶** on the `polymer-gui` row.

---

## Part 8 — Settings and repair (all in the Docker Desktop window)

Open **Docker Desktop**, then click the **gear icon ⚙ (Settings)** at the top.

- **Adjust how much memory Docker reserves:** **Resources** → the **Memory**
  slider. Docker Desktop reserves this much RAM from your computer while it is
  running, *whether Polymer is busy or not* — set at least **8 GB** (**16 GB
  or more recommended** when your computer has 16+ GB of RAM, especially for
  Sentinel-2 MSI at 10 m, PRISMA, or parallel jobs).
  The Polymer container itself uses about **250 MB** when idle.
  On Windows you can also set this in `C:\Users\<you>\.wslconfig`:
  `[wsl2]` on one line, `memory=8GB` (or `16GB`) on the next; then run `wsl --shutdown`.
- **Start fresh if something is broken:** click the **bug icon 🐞 (Troubleshoot)**
  at the top → **"Clean / Purge data"** (or **"Reset to factory defaults"**).
  Then do Part 4 again (it will rebuild).
- **Free up disk space:** **Images** in the left menu → select **`polymer-gui`**
  → **Delete**. Your products and results in `data/` are not touched.

---

## Part 9 — Update to a new version

When a new version is available, the left sidebar footer and **Settings** show an
update notice:

1. Make sure no correction jobs are running.
2. Open the launcher and choose **`u · Check / update Polymer-GUI`** (or run
   `./start-polymer-macOS-Linux.command update` on macOS/Linux, `start-polymer-Windows.bat update`
   on Windows). Your `data/` folder is never touched and Docker rebuilds only
   what changed.
3. Alternatively, stop `polymer-gui` in Docker Desktop, unzip the new release
   archive over the old folder keeping `data/`, and double-click the launcher.

---

## Common problems

| What you see | What to do |
|---|---|
| Launcher window says **"Docker is not running"** | Open Docker Desktop, wait for **"Engine running"** (bottom-left), then double-click the launcher again. |
| Whale icon 🐳 keeps moving / **"Docker Desktop starting…"** never ends | Right-click the whale → **Restart**. Still stuck → restart the computer. |
| Browser says **it can't connect** to `localhost:8501` | On the first start, wait a few more minutes. Then check Docker Desktop → **Containers**: the `polymer-gui` row should say **Running**. Click its **`8501:8501`** link. |
| Message **"port 8501 already in use"** | Another program is using that number. Close it, or write the line `POLYMER_PORT=8502` in the file `data/config/dirs.env` (create it if missing), restart Polymer, and use <http://localhost:8502>. |
| Build stops with **"load metadata for docker.io/mambaorg/micromamba …"** or a network / TLS error | Docker could not reach Docker Hub. Check you are online; if you use a **VPN or a company proxy**, disconnect it (or have IT allow `hub.docker.com` / `registry-1.docker.io`); wait a minute and double-click the launcher again. The launcher now retries the download automatically. |
| Auxiliary-data download or credential check fails with **"Name or service not known"** / **"Temporary failure in name resolution"** | The container cannot resolve internet addresses. Make sure your host has internet access; if you are behind a VPN or public Wi-Fi, Polymer now uses the host's DNS automatically. If your network still needs a specific DNS server, add the line `POLYMER_DNS=<ip>` to `data/config/dirs.env` (or restart Docker Desktop: right-click the whale → **Restart**). |
| Processing stops with **"out of memory"** | In **Settings**, click **Run performance test** and click **Apply recommended settings** to automatically calibrate CPU cores and parallel workers to your Docker RAM. Or in **New correction → Fine-tuning**, reduce **Number of CPU cores** (`multiprocessing`) to `0` or `1`, and in Docker Desktop → ⚙ **Settings → Resources** → set **Memory** to at least **8 GB** (**16+ GB** recommended) → **Apply & restart**. |
| Processing is **slower than expected on an Apple Silicon Mac** | A native Apple-Silicon version is built automatically. If it still feels emulated, check Docker Desktop is not forcing "Rosetta" / `linux/amd64` for this image. |
| Nothing works, you want a clean slate | Docker Desktop → 🐞 **Troubleshoot → Clean / Purge data**, then redo Part 4. |

---

## Good to know

- Polymer belongs to HYGEOS and **must not be shared or redistributed** (see
  `LICENCE.TXT`). You build it on your own computer and accept the terms on the
  first page.
- Your products, results, downloads, language and settings all live in the
  **`data/`** folder next to the unzipped project — never inside Docker. You can
  delete and rebuild the container without losing them.
- MODIS / VIIRS / SeaWiFS need **Level-1C** files prepared in advance with
  `l2gen` (NASA OBPG); that step is not part of this tool.
