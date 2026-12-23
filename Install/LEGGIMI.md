# Polymer Docker — Installazione Automatica (`Install/`)

> 🇬🇧 English version: [README.md](README.md)

Questa cartella contiene gli script di avvio automatico che rilevano da soli il
tuo sistema operativo e l'architettura del processore (`amd64` / `x86_64` oppure
`arm64`), preparano Polymer Docker e aprono l'interfaccia web.

> **Nota su fork e licenza:** Questo progetto è un fork non ufficiale del
> software originale **Polymer** di **HYGEOS** (<https://github.com/hygeos/polymer>),
> impacchettato con Docker, interfaccia web e TUI da Francesco Tarini (`@frabolla`).
> Polymer è gratuito **solo per uso non commerciale / scientifico** e **non può
> essere ridistribuito** (`LICENCE.TXT`), quindi l'immagine Docker viene costruita
> in locale sul tuo computer.

---

## Comandi da eseguire (una sola volta)

### Windows 10 / 11 (`x64` e `ARM64`)

- **PowerShell:**
  ```powershell
  irm https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-Windows.ps1 | iex
  ```
- **Terminale / Prompt dei comandi (`cmd.exe`, funziona anche in PowerShell):**
  ```bat
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-Windows.ps1 | iex"
  ```

Script (per avvio locale / manuale sia da Terminale sia da PowerShell):
[`install-Windows.bat`](install-Windows.bat) · [`install-Windows.ps1`](install-Windows.ps1)

### macOS (`Apple Silicon arm64` e `Intel x86_64`) e Linux (`x86_64` e `arm64`)

Apri il **Terminale** e incolla:

```bash
curl -fsSL https://raw.githubusercontent.com/frabolla/polymer-docker/master/Install/install-macOS-Linux.sh | bash
```

Script: [`install-macOS-Linux.sh`](install-macOS-Linux.sh)

---

## Cosa fanno questi comandi, passo dopo passo

1. **Rilevano sistema operativo e architettura**
   - `install-Windows.ps1` controlla se Windows è `amd64` (`x64`) oppure `arm64`.
   - `install-macOS-Linux.sh` controlla se il sistema è `Darwin` (macOS) o `Linux`, e se la CPU è `arm64` o `amd64` (su macOS controlla anche `hw.optional.arm64` nel caso il Terminale stia girando sotto Rosetta).
2. **Scaricano o aggiornano il repository**
   - Installano il progetto nella cartella `~/polymer-docker` (su Windows `%USERPROFILE%\polymer-docker`; personalizzabile con la variabile `POLYMER_INSTALL_DIR`).
   - Se `git` è installato usano `git clone`; altrimenti scaricano automaticamente lo `.zip` da GitHub e lo estraggono senza bisogno di altri programmi.
   - Se `polymer-docker` esiste già ed è stato scaricato con `git`, lo aggiornano con `git pull --ff-only` conservando intatta la cartella `data/`. Una copia installata dallo `.zip` resta com'è: si aggiorna con il comando `update` del launcher.
   - Prima di scaricare controllano lo spazio libero su disco (circa 8,5 GB per la prima installazione, 2 GB se c'è già; `POLYMER_IGNORE_REQS=1` salta il blocco).
3. **Sbloccano i permessi di sicurezza del sistema**
   - Su Windows: eseguono `Unblock-File` sui file scaricati per evitare blocchi SmartScreen.
   - Su macOS: rimuovono la quarantena di Gatekeeper (`xattr`) e rendono eseguibili i launcher (`chmod +x`).
4. **Controllano e installano Docker Desktop se manca**
   - Se `docker` non è installato, chiedono conferma e installano la versione giusta di **Docker Desktop** per OS e architettura:
     - Windows (`amd64` / `arm64`): tramite `winget` (`Docker.DockerDesktop`) o scaricando `Docker Desktop Installer.exe` ufficiale *(conferma il prompt amministratore UAC; se WSL 2 viene abilitato per la prima volta può essere necessario riavviare il PC una volta)*.
     - macOS (`arm64` / `amd64`): scarica `Docker.dmg` ufficiale, copia `Docker.app` in `/Applications` e lo avvia *(accetta i termini di Docker e inserisci una volta la password del Mac quando richiesto)*.
     - Linux (`amd64` Debian/Ubuntu): configura il repository ufficiale Docker e installa `docker-desktop-amd64.deb` con `sudo apt-get` *(per altre distro/architetture mostra il link ufficiale di Docker Desktop per Linux)*.
   - Se Docker Desktop è già installato ma spento, lo avviano in automatico e attendono che il motore sia pronto.
5. **Costruiscono e avviano Polymer**
   - Scaricano in anticipo l'immagine base `mambaorg/micromamba:1.5-jammy` (con digest fissato e retry automatici).
   - Costruiscono l'immagine Docker locale (`docker/environment.amd64.yml` su `amd64`, `docker/environment.arm64.yml` su `arm64`) — **10–20 minuti la prima volta**, pochi secondi ai riavvii successivi.
   - Attendono che il server web risponda e aprono automaticamente **<http://localhost:8501>** nel browser.

---

## Avvii successivi (con la TUI interattiva)

Dopo la prima installazione **non** serve rieseguire il comando di installazione. Docker Desktop si avvia automaticamente se chiuso e la Web UI si apre su **<http://localhost:8501>** in pochi secondi:

- **Windows 10 / 11:**
  - **Esplora file:** apri `%USERPROFILE%\polymer-docker` (o la cartella scelta) e fai doppio clic su **`start-polymer-Windows.bat`**.
  - **Terminale di Windows (scheda Prompt dei comandi `cmd`):**
    ```bat
    cd %USERPROFILE%\polymer-docker
    start-polymer-Windows.bat
    ```
  - **PowerShell (o scheda PowerShell nel Terminale di Windows):**
    ```powershell
    cd $HOME\polymer-docker
    .\start-polymer-Windows.ps1
    ```
    *(Se PowerShell blocca gli script `.ps1` per via della `ExecutionPolicy`, usa `.\start-polymer-Windows.bat` al suo posto.)*
- **macOS:**
  - **Finder:** apri `~/polymer-docker` (o la cartella del progetto) e fai doppio clic su **`start-polymer-macOS-Linux.command`**.
  - **Terminale:**
    ```bash
    cd ~/polymer-docker
    ./start-polymer-macOS-Linux.command
    ```
- **Linux:** da terminale in `~/polymer-docker` esegui `./start-polymer-macOS-Linux.command`.

Nella TUI premi **`1`** (*Avvia Polymer e apri browser*) — oppure passa `start` direttamente (`start-polymer-Windows.bat start`, `.\start-polymer-Windows.ps1 start`, `./start-polymer-macOS-Linux.command start`) per saltare il menu. Per chiudere in modo pulito, clicca **Chiudi Polymer** nella Web UI o premi **`3`** nella TUI.
