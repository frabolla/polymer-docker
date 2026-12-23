# Polymer Docker — Automatic Installer (`Install/`)

> 🇮🇹 Versione italiana: [LEGGIMI.md](LEGGIMI.md)

This folder contains the one-line bootstrap scripts that automatically detect your
operating system and CPU architecture (`amd64` / `x86_64` or `arm64`), set up
Polymer Docker, and launch the web interface.

> **Fork & Licence notice:** This project is an unofficial fork of the original
> **Polymer** atmospheric-correction software by **HYGEOS**
> (<https://github.com/hygeos/polymer>), packaged with Docker, a Web UI and a TUI
> by Francesco Tarini (`@frabolla`). Polymer is free for **non-commercial /
> scientific use only** and **must not be redistributed** (`LICENCE.TXT`), so the
> Docker image is built locally on your computer.

---

## Commands

### Windows 10 / 11 (`x64` and `ARM64`)

- **PowerShell:**
  ```powershell
  irm https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-Windows.ps1 | iex
  ```
- **Command Prompt (`cmd.exe`) / Windows Terminal (also works in PowerShell):**
  ```bat
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-Windows.ps1 | iex"
  ```

Scripts (for local / manual execution in either Command Prompt or PowerShell):
[`install-Windows.bat`](install-Windows.bat) · [`install-Windows.ps1`](install-Windows.ps1)

### macOS (`Apple Silicon arm64` and `Intel x86_64`) & Linux (`x86_64` and `arm64`)

Open **Terminal** and run:

```bash
curl -fsSL https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-macOS-Linux.sh | bash
```

Script: [`install-macOS-Linux.sh`](install-macOS-Linux.sh)

---

## What these commands do step by step

1. **Detect OS and architecture**
   - `install-Windows.ps1` checks whether Windows is running on `amd64` (`x64`) or `arm64`.
   - `install-macOS-Linux.sh` checks whether the machine is `Darwin` (macOS) or `Linux`, and `arm64` vs `amd64` (including checking `hw.optional.arm64` on macOS in case Terminal runs under Rosetta).
2. **Download or update the repository**
   - Installs into `~/polymer-docker` (Windows: `%USERPROFILE%\polymer-docker`; override with `POLYMER_INSTALL_DIR`).
   - Uses `git clone` if `git` is installed; otherwise downloads the GitHub `.zip` archive and extracts it automatically.
   - If `polymer-docker` already exists there and was cloned with `git`, updates it via `git pull --ff-only` while preserving your `data/` folder. A copy installed from the `.zip` is left as it is: update it with the launcher's `update` command.
   - Before downloading, checks the free disk space (about 8.5 GB for a first installation, 2 GB for an existing one; `POLYMER_IGNORE_REQS=1` skips the block).
3. **Clear OS download locks**
   - On Windows: runs `Unblock-File` so Windows SmartScreen does not block the local scripts.
   - On macOS: removes `com.apple.quarantine` (`xattr`) and sets executable permissions (`chmod +x`) on the launchers.
4. **Check and install Docker Desktop if missing**
   - If `docker` is not installed yet, asks for confirmation and installs the matching **Docker Desktop** package for your OS and architecture:
     - Windows (`amd64` / `arm64`): via `winget` (`Docker.DockerDesktop`) or the official `Docker Desktop Installer.exe` *(accept the UAC prompt; a one-time reboot may be required if WSL 2 is enabled for the first time)*.
     - macOS (`arm64` / `amd64`): downloads the official `Docker.dmg`, copies `Docker.app` into `/Applications`, and opens it *(accept Docker's terms and enter your Mac password once when prompted)*.
     - Linux (`amd64` Debian/Ubuntu): configures Docker's official repository and installs `docker-desktop-amd64.deb` via `sudo apt-get` *(other Linux distros/architectures are shown the official Docker Desktop Linux link)*.
   - If Docker Desktop is already installed but stopped, launches it automatically and waits until the engine is ready.
5. **Build and start Polymer**
   - Pre-pulls the base image `mambaorg/micromamba:1.5-jammy` (digest-pinned, with automatic retries).
   - Builds the local Docker image (`docker/environment.amd64.yml` on `amd64`, `docker/environment.arm64.yml` on `arm64`) — **10–20 minutes on the first run**, a few seconds on later starts.
   - Waits until the web server passes its health check and opens **<http://localhost:8501>** in your browser.

---

## Subsequent runs (using the TUI)

After the first setup you do **not** need the install command again. Docker Desktop starts automatically if closed, and the Web UI opens at **<http://localhost:8501>** in a few seconds:

- **Windows 10 / 11:**
  - **File Explorer:** open `%USERPROFILE%\polymer-docker` (or your install folder) and double-click **`start-polymer-Windows.bat`**.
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
    *(If PowerShell blocks `.ps1` scripts due to `ExecutionPolicy`, run `.\start-polymer-Windows.bat` instead.)*
- **macOS:**
  - **Finder:** open `~/polymer-docker` (or your install folder) and double-click **`start-polymer-macOS-Linux.command`**.
  - **Terminal:**
    ```bash
    cd ~/polymer-docker
    ./start-polymer-macOS-Linux.command
    ```
- **Linux:** open a terminal in `~/polymer-docker` and run `./start-polymer-macOS-Linux.command`.

In the TUI menu, press **`1`** (*Start Polymer and open browser*) — or pass `start` directly (`start-polymer-Windows.bat start`, `.\start-polymer-Windows.ps1 start`, `./start-polymer-macOS-Linux.command start`) to skip the menu. To stop cleanly, click **Quit Polymer** in the Web UI or press **`3`** in the TUI.
