"""
Minimal translation layer for the Polymer web interface.

English is the primary language; Italian is available from a selector in the
sidebar. The chosen language is remembered in /data/config/.polymer_lang.

Usage:
    import i18n
    i18n.set_lang("it")
    i18n.t("licence.continue")
    i18n.t("process.file_produced", name="out.nc", size=12.3)
"""
from __future__ import annotations

import os
from pathlib import Path

LANGUAGES = {"en": "English", "it": "Italiano"}
DEFAULT_LANG = "en"

_LANG_FILE = Path(os.environ.get("HOME", "/data/config")) / ".polymer_lang"
_current = DEFAULT_LANG


def load_saved_lang() -> str:
    try:
        val = _LANG_FILE.read_text().strip()
        if val in LANGUAGES:
            return val
    except Exception:
        pass
    return DEFAULT_LANG


def save_lang(lang: str) -> None:
    if lang not in LANGUAGES:
        return
    try:
        _LANG_FILE.parent.mkdir(parents=True, exist_ok=True)
        _LANG_FILE.write_text(lang)
    except Exception:
        pass


def set_lang(lang: str) -> None:
    global _current
    _current = lang if lang in LANGUAGES else DEFAULT_LANG


def get_lang() -> str:
    return _current


def get_bundle(lang: str | None = None) -> dict[str, str]:
    """Return the full translation dictionary for `lang` (or the current language)."""
    lg = lang if lang in LANGUAGES else _current
    return {k: v.get(lg) or v["en"] for k, v in _STRINGS.items()}


def t(key: str, **fmt) -> str:
    """Translate `key` into the current language, formatting with `fmt` if given."""
    entry = _STRINGS.get(key)
    if entry is None:
        return key
    text = entry.get(_current) or entry.get("en") or key
    if fmt:
        try:
            return text.format(**fmt)
        except Exception:
            return text
    return text


# --------------------------------------------------------------------------- data
# Every user-facing string in the interface. Keep the two languages in sync.
_STRINGS: dict[str, dict[str, str]] = {
    # -- generic / layout
    "app.caption": {
        "en": "Atmospheric corrector",
        "it": "Correttore atmosferico",
    },
    "app.fork_note": {
        "en": "This tool is a fork of the open-source **Polymer** algorithm by "
              "HYGEOS. Original software: "
              "[github.com/hygeos/polymer](https://github.com/hygeos/polymer).",
        "it": "Questo strumento è un fork dell'algoritmo open-source **Polymer** di "
              "HYGEOS. Software originale: "
              "[github.com/hygeos/polymer](https://github.com/hygeos/polymer).",
    },
    "app.author": {
        "en": "Docker packaging and interface by **Francesco Tarini** "
              "([@frabolla](https://github.com/frabolla)).",
        "it": "Pacchetto Docker e interfaccia realizzati da **Francesco Tarini** "
              "([@frabolla](https://github.com/frabolla)).",
    },
    "app.footer": {
        "en": "Fork of original **Polymer** by HYGEOS ([github.com/hygeos/polymer](https://github.com/hygeos/polymer)). "
              "Docker packaging & UI by Francesco Tarini ([@frabolla](https://github.com/frabolla)). "
              "Polymer is © HYGEOS — see `LICENCE.TXT`.",
        "it": "Fork dell'originale **Polymer** di HYGEOS ([github.com/hygeos/polymer](https://github.com/hygeos/polymer)). "
              "Pacchetto Docker e UI di Francesco Tarini ([@frabolla](https://github.com/frabolla)). "
              "Polymer è © HYGEOS — vedi `LICENCE.TXT`.",
    },
    "check.auxdata": {
        "en": "Auxiliary data downloaded",
        "it": "Dati ausiliari scaricati",
    },
    "check.creds": {
        "en": "Meteorological-data credentials entered",
        "it": "Credenziali dati meteo inserite",
    },
    "check.saved_short": {"en": "saved", "it": "salvata"},
    "sidebar.language": {"en": "Language", "it": "Lingua"},
    "sidebar.collapse": {"en": "Collapse sidebar", "it": "Comprimi barra laterale"},
    "sidebar.expand": {"en": "Show sidebar", "it": "Mostra barra laterale"},
    "sidebar.version": {"en": "Version {v}", "it": "Versione {v}"},
    "sidebar.freespace": {"en": "Free space: {mb:.0f} MB", "it": "Spazio libero: {mb:.0f} MB"},
    "tab.process": {"en": "Processing", "it": "Elaborazione"},
    "tab.config": {"en": "Setup", "it": "Configurazione"},
    "tab.guide": {"en": "Guide", "it": "Guida"},
    "tab.results": {"en": "Results", "it": "Risultati"},
    "tab.history": {"en": "History", "it": "Cronologia"},

    # -- running job panel
    "run.title": {"en": "Processing in progress", "it": "Elaborazione in corso"},
    "run.batch_pos": {
        "en": "Job {i} of {n} — {q} queued",
        "it": "Job {i} di {n} — {q} in coda",
    },
    "run.processing": {"en": "Current product: {input}", "it": "Prodotto in corso: {input}"},
    "run.blocks": {"en": "{d} / {n} blocks", "it": "{d} / {n} blocchi"},
    "run.blocks_nototal": {"en": "{d} blocks processed", "it": "{d} blocchi elaborati"},
    "run.elapsed": {"en": "Elapsed: {s} s", "it": "Trascorso: {s} s"},
    "run.eta": {"en": "about {s} s left", "it": "circa {s} s rimanenti"},
    "run.cancel": {"en": "Cancel", "it": "Annulla"},
    "run.queued_only": {"en": "{q} job(s) queued.", "it": "{q} job in coda."},
    "run.log": {"en": "Show detailed log", "it": "Mostra log dettagliato"},
    "run.phase_reading": {
        "en": "Reading the input image…", "it": "Lettura dell'immagine di input…",
    },
    "run.phase_meteo": {
        "en": "Downloading meteorological data (ozone / wind / pressure)…",
        "it": "Scaricamento dati meteo (ozono / vento / pressione)…",
    },
    "run.phase_starting": {
        "en": "Preparing the output file…", "it": "Preparazione del file di output…",
    },
    "run.phase_processing": {
        "en": "Applying the atmospheric correction…",
        "it": "Applicazione della correzione atmosferica…",
    },
    "run.phase_download": {
        "en": "Downloading…", "it": "Scaricamento in corso…",
    },
    "done.title": {
        "en": "Atmospheric correction completed — {n} file(s) ready.",
        "it": "Correzione atmosferica completata — {n} file pronti.",
    },
    "done.partial": {
        "en": "Finished: {ok} ok, {fail} failed.",
        "it": "Terminato: {ok} riusciti, {fail} falliti.",
    },
    "done.failed": {
        "en": "The correction failed ({n} file(s)). See the message below.",
        "it": "La correzione è fallita ({n} file). Vedi il messaggio qui sotto.",
    },
    "done.file": {"en": "Output: {name}", "it": "Output: {name}"},
    "done.download": {"en": "Download", "it": "Scarica"},
    "done.results_tab": {
        "en": "Open in the Results tab", "it": "Apri nella scheda Risultati",
    },

    # -- batch summary
    "batch.title": {"en": "Last run", "it": "Ultima elaborazione"},
    "batch.summary": {
        "en": "{ok} succeeded, {fail} failed out of {n}.",
        "it": "{ok} riuscite, {fail} fallite su {n}.",
    },
    "batch.dismiss": {"en": "Clear", "it": "Nascondi"},
    "batch.rerun_failed": {"en": "Re-run the {n} failed", "it": "Ripeti i {n} falliti"},

    # -- upload
    "upload.header": {"en": "Upload a product", "it": "Carica un prodotto"},
    "upload.label": {
        "en": "Drop a .zip (for .SEN3 / .SAFE folder products) or a single-file "
              "product (.nc, .he5, .N1, .L1C, .csv)",
        "it": "Trascina uno .zip (per prodotti a cartella .SEN3 / .SAFE) o un "
              "prodotto a file singolo (.nc, .he5, .N1, .L1C, .csv)",
    },
    "upload.save": {"en": "Save to data/input", "it": "Salva in data/input"},

    # -- results tab
    "results.none": {
        "en": "No results yet in `data/output/`. Run a processing first.",
        "it": "Ancora nessun risultato in `data/output/`. Esegui prima "
              "un'elaborazione.",
    },
    "results.pick": {"en": "Result file", "it": "File risultato"},
    "results.info": {"en": "{name} — {size:.1f} MB — {when}", "it": "{name} — {size:.1f} MB — {when}"},
    "results.variable": {"en": "Variable to preview", "it": "Variabile da visualizzare"},
    "results.auto": {"en": "auto (RGB / chlorophyll)", "it": "auto (RGB / clorofilla)"},
    "results.download": {"en": "Download this file", "it": "Scarica questo file"},
    "results.too_big": {
        "en": "File is {size:.0f} MB — copy it from the `data/output` folder instead.",
        "it": "File di {size:.0f} MB — copialo dalla cartella `data/output`.",
    },
    "results.preview_header": {
        "en": "Quick visual check (optional)", "it": "Controllo visivo rapido (facoltativo)",
    },
    "results.preview_hint": {
        "en": "A small RGB preview of the water reflectance, only to confirm the "
              "correction ran. Polymer's real output is the file above.",
        "it": "Una piccola anteprima RGB della riflettanza dell'acqua, solo per "
              "confermare che la correzione è stata eseguita. L'output vero di "
              "Polymer è il file qui sopra.",
    },
    "results.preview_make": {"en": "Generate preview", "it": "Genera anteprima"},

    # -- working folders panel
    "folders.header": {"en": "Working folders on your computer", "it": "Cartelle di lavoro sul tuo computer"},
    "folders.open_hint": {
        "en": "Copy a path and paste it into Finder (macOS) or File Explorer "
              "(Windows) to open the folder.",
        "it": "Copia un percorso e incollalo in Finder (macOS) o Esplora file "
              "(Windows) per aprire la cartella.",
    },
    "folders.input": {"en": "Input — put your Level-1 products here", "it": "Input — metti qui i prodotti Level-1"},
    "folders.output": {"en": "Output — corrected images appear here", "it": "Output — qui compaiono le immagini corrette"},
    "folders.config": {"en": "Config — saved credentials and settings", "it": "Config — credenziali e impostazioni salvate"},
    "folders.in_container": {"en": "path inside the container", "it": "percorso dentro il container"},
    "folders.container_note": {
        "en": "The container was started by hand, so the exact host paths are "
              "unknown. They are the `data/input`, `data/output` and `data/config` "
              "folders next to the launcher.",
        "it": "Il container è stato avviato manualmente, quindi i percorsi esatti "
              "sul computer non sono noti. Sono le cartelle `data/input`, "
              "`data/output` e `data/config` accanto al launcher.",
    },
    "folders.change_button": {
        "en": "Change the input / output folders…",
        "it": "Cambia le cartelle input / output…",
    },
    "folders.change_title": {
        "en": "Choose the input and output folders",
        "it": "Scegli le cartelle di input e output",
    },
    "folders.change_hint": {
        "en": "Type or paste a full folder path from this computer (e.g. an "
              "external drive). The **config** folder cannot be moved. The change "
              "takes effect the next time you start Polymer with the launcher.",
        "it": "Digita o incolla il percorso completo di una cartella di questo "
              "computer (es. un disco esterno). La cartella **config** non si può "
              "spostare. La modifica ha effetto al prossimo avvio di Polymer dal "
              "launcher.",
    },
    "folders.save": {"en": "Save", "it": "Salva"},
    "folders.saved_restart": {
        "en": "Saved. Close Polymer and start it again with the launcher to use "
              "the new folders.",
        "it": "Salvato. Chiudi Polymer e riavvialo dal launcher per usare le "
              "nuove cartelle.",
    },
    "folders.reset": {"en": "Back to default", "it": "Torna ai valori predefiniti"},
    "folders.reset_done": {
        "en": "Reset. Restart Polymer to use the default folders.",
        "it": "Ripristinato. Riavvia Polymer per usare le cartelle predefinite.",
    },
    "folders.custom_active": {
        "en": "Custom input/output folders are set (active after the next start).",
        "it": "Sono impostate cartelle input/output personalizzate (attive dal "
              "prossimo avvio).",
    },
    "firstrun.title": {
        "en": "Set up Polymer — one time", "it": "Configura Polymer — una volta sola",
    },
    "firstrun.intro": {
        "en": "Two quick steps before your first processing. Once both are done "
              "this page is replaced by the working interface, and **Processing** "
              "becomes the main tab. What you enter here is saved and reused on "
              "every later start.",
        "it": "Due passaggi rapidi prima della prima elaborazione. Completati "
              "entrambi, questa pagina lascia il posto all'interfaccia di lavoro "
              "e **Elaborazione** diventa la scheda principale. Ciò che inserisci "
              "qui viene salvato e riutilizzato a ogni avvio successivo.",
    },

    # -- in-app guide
    "guide.intro": {
        "en": "Polymer runs entirely on your computer, inside a Docker container. "
              "You drive it from this page; there is nothing to type on a command "
              "line.",
        "it": "Polymer gira interamente sul tuo computer, dentro un container "
              "Docker. Lo comandi da questa pagina; non c'è nulla da digitare a "
              "riga di comando.",
    },
    "guide.first_header": {"en": "First time you start it", "it": "La prima volta che lo avvii"},
    "guide.first_body": {
        "en": "1. **Accept the Terms of use** (done — this is the first page).\n"
              "2. Open the **Setup** tab and click **Download / update auxiliary "
              "data**. This fetches about 1 GB of reference tables and is needed "
              "only once.\n"
              "3. *(Optional)* In **Setup**, enter a **NASA Earthdata** or "
              "**Copernicus CDS** account to let Polymer download weather data "
              "automatically. Without it, built-in climatologies are used.\n"
              "4. Put your **Level-1** products into the `data/input` folder next "
              "to the project, then reload this page.\n"
              "5. Open **Processing**, pick a product and a sensor (`auto` is "
              "usually right), then click **Run Polymer**.\n"
              "6. Results are written to the `data/output` folder; a preview is "
              "shown here.",
        "it": "1. **Accetta i Termini d'uso** (fatto — è questa prima pagina).\n"
              "2. Apri la scheda **Configurazione** e clicca **Scarica / aggiorna "
              "dati ausiliari**. Scarica circa 1 GB di tabelle di riferimento e "
              "serve una sola volta.\n"
              "3. *(Facoltativo)* In **Configurazione**, inserisci un account "
              "**NASA Earthdata** o **Copernicus CDS** per far scaricare a Polymer "
              "i dati meteo in automatico. Senza, si usano le climatologie "
              "interne.\n"
              "4. Metti i tuoi prodotti **Level-1** nella cartella `data/input` "
              "accanto al progetto, poi ricarica questa pagina.\n"
              "5. Apri **Elaborazione**, scegli un prodotto e un sensore (`auto` "
              "di solito va bene), poi clicca **Avvia Polymer**.\n"
              "6. I risultati vengono scritti nella cartella `data/output`; qui "
              "compare un'anteprima.",
    },
    "guide.update_header": {
        "en": "After an update (no full rebuild needed)",
        "it": "Dopo un aggiornamento (senza ricostruire tutto)",
    },
    "guide.update_body": {
        "en": "When a new version of this project is released, you do **not** "
              "rebuild the container from scratch:\n\n"
              "1. Stop the container (Docker Desktop → Containers → Stop), or close "
              "it.\n"
              "2. Download the new version (new ZIP from GitHub, or `git pull`) "
              "over the project folder, keeping your `data/` folder.\n"
              "3. Start it again with the usual launcher. Docker rebuilds **only "
              "the changed layers** — usually under a minute — because the heavy "
              "steps (scientific libraries, compiled modules) are cached.\n\n"
              "Your downloaded auxiliary data, credentials, language and history "
              "all live in `data/` and are kept across updates. You only need to "
              "download the auxiliary data again if this page says it is missing.",
        "it": "Quando esce una nuova versione di questo progetto **non** si "
              "ricostruisce il container da zero:\n\n"
              "1. Ferma il container (Docker Desktop → Containers → Stop), oppure "
              "chiudilo.\n"
              "2. Scarica la nuova versione (nuovo ZIP da GitHub, o `git pull`) "
              "sopra la cartella del progetto, tenendo la cartella `data/`.\n"
              "3. Riavvialo con il solito launcher. Docker ricostruisce **solo i "
              "livelli cambiati** — di solito meno di un minuto — perché i passi "
              "pesanti (librerie scientifiche, moduli compilati) sono in cache.\n\n"
              "I dati ausiliari scaricati, le credenziali, la lingua e la "
              "cronologia stanno tutti in `data/` e si conservano tra un "
              "aggiornamento e l'altro. Devi riscaricare i dati ausiliari solo se "
              "questa pagina segnala che mancano.",
    },
    "guide.about_header": {"en": "About this tool", "it": "Informazioni su questo strumento"},
    "guide.about_body": {
        "en": "This is a **fork** of the open-source Polymer atmospheric-correction "
              "algorithm by **HYGEOS**, packaged as a Docker container with this "
              "graphical interface for easier cross-platform installation.\n\n"
              "- Original Polymer repository: "
              "[github.com/hygeos/polymer](https://github.com/hygeos/polymer)\n"
              "- Docker packaging, Web UI & TUI launcher: **Francesco Tarini** "
              "([@frabolla](https://github.com/frabolla)) — "
              "[github.com/frabolla/polymer-docker](https://github.com/frabolla/polymer-docker)\n"
              "- Polymer is free for **non-commercial use** and **must not be "
              "redistributed** (see the Terms of use on the first page).\n"
              "- Scientific reference: Steinmetz, Deschamps & Ramon, *Atmospheric "
              "correction in presence of sun glint*, Opt. Express 19 (2011).",
        "it": "Questo è un **fork** dell'algoritmo open-source di correzione "
              "atmosferica Polymer di **HYGEOS**, impacchettato come container Docker "
              "con questa interfaccia grafica per semplificarne l'installazione.\n\n"
              "- Repository originale di Polymer: "
              "[github.com/hygeos/polymer](https://github.com/hygeos/polymer)\n"
              "- Pacchetto Docker, Web UI e launcher TUI: **Francesco Tarini** "
              "([@frabolla](https://github.com/frabolla)) — "
              "[github.com/frabolla/polymer-docker](https://github.com/frabolla/polymer-docker)\n"
              "- Polymer è gratuito per **uso non commerciale** e **non può essere "
              "ridistribuito** (vedi i Termini d'uso nella prima pagina).\n"
              "- Riferimento scientifico: Steinmetz, Deschamps & Ramon, "
              "*Atmospheric correction in presence of sun glint*, Opt. Express 19 "
              "(2011).",
    },

    # -- licence gate
    "licence.title": {"en": "Polymer — Terms of use", "it": "Polymer — Termini d'uso"},
    "licence.warning": {
        "en": "Before using Polymer you must accept HYGEOS' Terms of use. In short: "
              "free for **non-commercial purposes only** and **not redistributable**.",
        "it": "Prima di usare Polymer devi accettare i Termini d'uso di HYGEOS. In "
              "sintesi: uso gratuito **solo per scopi non commerciali** e **non "
              "ridistribuibile**.",
    },
    "licence.checkbox": {
        "en": "I have read and accept Polymer's Terms of use",
        "it": "Ho letto e accetto i Termini d'uso di Polymer",
    },
    "licence.continue": {"en": "Continue", "it": "Continua"},
    "licence.steps_header": {
        "en": "How to use this tool, in short",
        "it": "Come si usa questo strumento, in breve",
    },
    "licence.steps_body": {
        "en": "1. Accept the terms below.\n"
              "2. **Setup** tab → download the auxiliary data (once, ~1 GB).\n"
              "3. Put your Level-1 products in the `data/input` folder, reload.\n"
              "4. **Processing** tab → choose the product, click *Run Polymer*.\n"
              "5. Get the results from `data/output`.\n\n"
              "The **Guide** tab has the full steps and what to do after an "
              "update.",
        "it": "1. Accetta i termini qui sotto.\n"
              "2. Scheda **Configurazione** → scarica i dati ausiliari (una volta, "
              "~1 GB).\n"
              "3. Metti i tuoi prodotti Level-1 nella cartella `data/input`, "
              "ricarica.\n"
              "4. Scheda **Elaborazione** → scegli il prodotto, clicca *Avvia "
              "Polymer*.\n"
              "5. Prendi i risultati da `data/output`.\n\n"
              "La scheda **Guida** ha i passaggi completi e cosa fare dopo un "
              "aggiornamento.",
    },

    # -- sidebar status
    "status.header": {"en": "Setup status", "it": "Stato configurazione"},
    "status.modules": {"en": "Compute modules compiled", "it": "Moduli di calcolo compilati"},
    "status.auxdata": {
        "en": "Static auxiliary data ({size:.0f} MB)",
        "it": "Dati ausiliari statici ({size:.0f} MB)",
    },
    "status.earthdata": {"en": "NASA Earthdata", "it": "NASA Earthdata"},
    "status.cds": {"en": "Copernicus CDS / ERA5", "it": "Copernicus CDS / ERA5"},
    "status.need_auxdata": {
        "en": "Download the auxiliary data from the **Setup** tab.",
        "it": "Scarica i dati ausiliari dalla scheda **Configurazione**.",
    },
    "status.folders": {
        "en": "Folders on the host:\n\n`data/input` → Level-1 products\n\n"
              "`data/output` → results\n\n`data/config` → credentials",
        "it": "Cartelle sull'host:\n\n`data/input` → prodotti Level-1\n\n"
              "`data/output` → risultati\n\n`data/config` → credenziali",
    },

    # -- setup tab: auxiliary data
    "config.aux_header": {"en": "Static auxiliary data", "it": "Dati ausiliari statici"},
    "config.aux_text": {
        "en": "Polymer needs some reference tables (about 1 GB, including `LUT.hdf`). "
              "They are downloaded **once** into the `data/auxdata` folder.",
        "it": "Polymer ha bisogno di alcune tabelle di riferimento (circa 1 GB, incluso "
              "`LUT.hdf`). Si scaricano **una sola volta** nella cartella `data/auxdata`.",
    },
    "config.aux_present": {
        "en": "Auxiliary data present ({size:.0f} MB).",
        "it": "Dati ausiliari presenti ({size:.0f} MB).",
    },
    "config.aux_button": {
        "en": "Download / update auxiliary data",
        "it": "Scarica / aggiorna dati ausiliari",
    },
    "config.aux_ok": {"en": "Download complete.", "it": "Download completato."},
    "config.aux_fail": {
        "en": "Download failed (code {rc}). Check your connection and try again.",
        "it": "Download fallito (codice {rc}). Controlla la connessione e riprova.",
    },
    "config.aux_running": {
        "en": "Downloading auxiliary data… ({s} s). It runs in the background — "
              "you can switch tabs; this panel updates on its own.",
        "it": "Download dei dati ausiliari in corso… ({s} s). Procede in "
              "background: puoi cambiare scheda, questo pannello si aggiorna da solo.",
    },
    "config.aux_cancel": {"en": "Cancel download", "it": "Annulla download"},
    "config.aux_cancelled": {"en": "Download cancelled.", "it": "Download annullato."},
    "config.aux_log": {"en": "Download log", "it": "Log del download"},
    "config.aux_dismiss": {"en": "Dismiss", "it": "Chiudi"},
    "config.aux_always_required": {
        "en": "These reference tables (the atmospheric-correction lookup tables) "
              "are **always required**, for every sensor. They are not weather "
              "data and are unrelated to the NASA / Copernicus credentials on the "
              "next step — so this step cannot be skipped.",
        "it": "Queste tabelle di riferimento (le lookup table della correzione "
              "atmosferica) sono **sempre necessarie**, per ogni sensore. Non "
              "sono dati meteo e non c'entrano con le credenziali NASA / "
              "Copernicus del passaggio successivo — quindi non si può saltare.",
    },
    "config.aux_retry": {"en": "Retry the download", "it": "Riprova il download"},
    "config.aux_dns": {
        "en": "The container cannot look up internet addresses (DNS): "
              "`download.hygeos.com` does not resolve. This is a network problem "
              "outside Polymer — usually a **VPN** that must be disconnected, or "
              "a network with its own **DNS server** (set it in "
              "`docker/docker-compose.yml`, the `dns:` lines, then restart with "
              "the launcher). Restarting Docker Desktop (right-click the whale "
              "icon → Restart) also often fixes it.",
        "it": "Il container non riesce a risolvere gli indirizzi internet (DNS): "
              "`download.hygeos.com` non si risolve. È un problema di rete "
              "esterno a Polymer — di solito una **VPN** da disconnettere, o una "
              "rete con un proprio **server DNS** (impostalo in "
              "`docker/docker-compose.yml`, le righe `dns:`, poi riavvia dal "
              "launcher). Anche riavviare Docker Desktop (tasto destro "
              "sull'icona della balena → Restart) spesso risolve.",
    },
    "config.aux_retry_hint": {
        "en": "If it stopped on a \"Timeout on Lockfile\" message, just press "
              "Retry: it clears the leftover lock files and continues where it "
              "left off (already-downloaded files are kept).",
        "it": "Se si è fermato su un messaggio «Timeout on Lockfile», premi "
              "Riprova: cancella i file di lock rimasti e riparte da dove si era "
              "interrotto (i file già scaricati vengono mantenuti).",
    },

    # -- setup tab: credentials
    "config.intro": {
        "en": "Before your first run, set up two things here: **(1)** download the "
              "auxiliary data once, and **(2)** enter the credentials for a "
              "meteorological-data service. What you enter is saved on your "
              "computer (in the `config` folder) and reused automatically every "
              "time you start Polymer — you do not need to type it again.",
        "it": "Prima della prima elaborazione, configura due cose qui: **(1)** "
              "scarica una volta i dati ausiliari e **(2)** inserisci le "
              "credenziali di un servizio di dati meteo. Quello che inserisci "
              "viene salvato sul tuo computer (nella cartella `config`) e "
              "riutilizzato automaticamente a ogni avvio di Polymer — non devi "
              "reinserirlo.",
    },
    "config.cred_header": {
        "en": "Meteorological data credentials",
        "it": "Credenziali dati meteo",
    },
    "config.cred_text": {
        "en": "Used to download ozone, wind and pressure **on the fly**. "
              "Sentinel-2/3 can fall back to built-in climatologies; **PRISMA "
              "cannot** — it needs one of these accounts.",
        "it": "Servono per scaricare **al volo** ozono, vento e pressione. "
              "Sentinel-2/3 possono ripiegare su climatologie interne; **PRISMA "
              "no** — richiede uno di questi account.",
    },
    "config.cred_persist": {
        "en": "Saved in `data/config/` and reused on the next launch. Use "
              "**Remove** to clear one and enter a different account.",
        "it": "Salvate in `data/config/` e riutilizzate al prossimo avvio. Usa "
              "**Rimuovi** per cancellarne una e inserire un altro account.",
    },
    "config.saved_as": {"en": "Currently saved: {who}", "it": "Attualmente salvata: {who}"},
    "config.not_saved": {"en": "Nothing saved yet.", "it": "Ancora nulla di salvato."},
    "config.cred_source": {"en": "Meteorological data source", "it": "Fonte dei dati meteo"},
    "config.nasa_user": {"en": "Earthdata username", "it": "Nome utente Earthdata"},
    "config.nasa_pass": {"en": "Earthdata password", "it": "Password Earthdata"},
    "config.nasa_save": {"en": "Save NASA credentials", "it": "Salva credenziali NASA"},
    "config.remove": {"en": "Remove", "it": "Rimuovi"},
    "config.nasa_saved": {
        "en": "NASA credentials saved to data/config/.netrc",
        "it": "Credenziali NASA salvate in data/config/.netrc",
    },
    "config.nasa_need_both": {
        "en": "Enter both username and password.",
        "it": "Inserisci sia nome utente sia password.",
    },
    "config.nasa_removed": {"en": "NASA credentials removed.", "it": "Credenziali NASA rimosse."},
    "config.nasa_hint": {
        "en": "Free registration: https://urs.earthdata.nasa.gov/users/new — remember "
              "to authorize the «NASA GESDISC DATA ARCHIVE» application.",
        "it": "Registrazione gratuita: https://urs.earthdata.nasa.gov/users/new — "
              "ricorda di autorizzare l'applicazione «NASA GESDISC DATA ARCHIVE».",
    },
    "config.cds_key": {"en": "CDS API key", "it": "CDS API key"},
    "config.cds_key_help": {
        "en": "Found on your profile page at cds.climate.copernicus.eu",
        "it": "La trovi nella tua pagina profilo su cds.climate.copernicus.eu",
    },
    "config.cds_save": {"en": "Save CDS API key", "it": "Salva API key CDS"},
    "config.cds_saved": {
        "en": "API key saved to data/config/.cdsapirc",
        "it": "API key salvata in data/config/.cdsapirc",
    },
    "config.cds_need_key": {"en": "Enter the API key.", "it": "Inserisci la API key."},
    "config.cds_removed": {"en": "CDS API key removed.", "it": "API key CDS rimossa."},
    "config.cds_hint": {
        "en": "Free registration: https://cds.climate.copernicus.eu/user/register",
        "it": "Registrazione gratuita: https://cds.climate.copernicus.eu/user/register",
    },
    "config.cred_none": {
        "en": "No credentials required for this choice.",
        "it": "Nessuna credenziale richiesta per questa scelta.",
    },
    "config.cred_test": {"en": "Verify", "it": "Verifica"},
    "config.cred_test_ok": {
        "en": "Credentials look valid.",
        "it": "Le credenziali sembrano valide.",
    },
    "config.cred_test_bad": {
        "en": "Verification failed: {msg}",
        "it": "Verifica fallita: {msg}",
    },
    "config.cred_test_skip": {
        "en": "Could not verify (no network?): {msg}",
        "it": "Impossibile verificare (rete assente?): {msg}",
    },
    "config.low_disk": {
        "en": "Only {mb:.0f} MB free in `data/`. Free up space before downloading.",
        "it": "Solo {mb:.0f} MB liberi in `data/`. Libera spazio prima di scaricare.",
    },

    # -- processing tab
    "process.incomplete": {
        "en": "Setup incomplete: compiled modules and auxiliary data are required. "
              "Open the **Setup** tab.",
        "it": "Configurazione incompleta: servono i moduli compilati e i dati "
              "ausiliari. Apri la scheda **Configurazione**.",
    },
    "process.checklist_header": {
        "en": "Before you can process: 3 steps", "it": "Prima di elaborare: 3 passaggi",
    },
    "process.checklist_intro": {
        "en": "Do these once. Everything is set on the **Setup** tab and then "
              "remembered for next time.",
        "it": "Da fare una volta sola. Si configura tutto nella scheda "
              "**Configurazione** e poi viene ricordato.",
    },
    "process.go_setup": {
        "en": "Open the **Setup** tab to finish the missing steps.",
        "it": "Apri la scheda **Configurazione** per completare i passaggi mancanti.",
    },
    "process.fmt_help": {
        "en": "HDF is Polymer's native Level-2 format. NetCDF is more portable. "
              "The pixel values are the same.",
        "it": "HDF è il formato Level-2 nativo di Polymer. NetCDF è più portabile. "
              "I valori dei pixel sono identici.",
    },
    "process.ancillary_help": {
        "en": "Where Polymer gets ozone / wind / pressure. Pick it yourself each "
              "run. 'None' uses built-in climatologies (not allowed for PRISMA).",
        "it": "Da dove Polymer prende ozono / vento / pressione. Scegli tu a ogni "
              "elaborazione. 'Nessuna' usa climatologie interne (non per PRISMA).",
    },
    "process.ancillary_choose": {"en": "Choose a source…", "it": "Scegli una fonte…"},
    "process.ancillary_need_choice": {
        "en": "Choose the meteorological-data source above before running.",
        "it": "Scegli la fonte dei dati meteo qui sopra prima di elaborare.",
    },
    "process.ancillary_configured": {
        "en": "Configured in Setup: {srcs}", "it": "Configurate in Configurazione: {srcs}",
    },
    "process.ancillary_none_configured": {
        "en": "No meteo account configured yet — add one on the Setup tab.",
        "it": "Nessun account meteo configurato — aggiungine uno nella scheda Configurazione.",
    },
    "process.landmask": {"en": "Land handling", "it": "Gestione della terra"},
    "process.landmask_help": {
        "en": "By default Polymer flags land pixels and does not correct them. "
              "'Correct land pixels too' processes every pixel (clouds and invalid "
              "data are still skipped). 'GSW' uses the Global Surface Water "
              "dataset as the mask (it must be present in data/auxdata/gsw).",
        "it": "Di default Polymer segna i pixel di terra e non li corregge. "
              "'Correggi anche i pixel di terra' elabora ogni pixel (nuvole e dati "
              "non validi restano esclusi). 'GSW' usa il dataset Global Surface "
              "Water come maschera (deve essere in data/auxdata/gsw).",
    },
    "process.landmask_process_note": {
        "en": "Every pixel is corrected, land included. Cloud and invalid pixels "
              "are still left out.",
        "it": "Ogni pixel viene corretto, terra inclusa. Nuvole e pixel non "
              "validi restano comunque esclusi.",
    },
    "landmask.mask": {"en": "Mask land out (default)", "it": "Escludi la terra (predefinito)"},
    "landmask.process": {"en": "Correct land pixels too", "it": "Correggi anche i pixel di terra"},
    "landmask.gsw": {"en": "Use the GSW land mask", "it": "Usa la maschera GSW"},
    "fmt.hdf4": {"en": "HDF (.hdf) — recommended", "it": "HDF (.hdf) — consigliato"},
    "fmt.netcdf4": {"en": "NetCDF (.nc)", "it": "NetCDF (.nc)"},
    "process.no_products": {
        "en": "No products in `data/input/`. Copy your Level-1 products there "
              "(`.SEN3`, `.SAFE` folders, `.N1`, `.L1C`, `.he5` files …) and reload "
              "the page.",
        "it": "Nessun prodotto in `data/input/`. Copia lì i tuoi prodotti Level-1 "
              "(cartelle `.SEN3`, `.SAFE`, file `.N1`, `.L1C`, `.he5` …) e ricarica "
              "la pagina.",
    },
    "process.products": {"en": "Level-1 products to process", "it": "Prodotti Level-1 da elaborare"},
    "process.products_help": {
        "en": "Select more than one for batch processing.",
        "it": "Selezionane più di uno per l'elaborazione in lotto.",
    },
    "process.sensor": {"en": "Sensor", "it": "Sensore"},
    "process.fmt": {"en": "Output format", "it": "Formato di output"},
    "process.msi_res": {"en": "MSI resolution (m)", "it": "Risoluzione MSI (m)"},
    "process.explicit_sensor": {
        "en": "The {sensor} sensor is not auto-detected: select it explicitly here.",
        "it": "Il sensore {sensor} non è rilevabile automaticamente: selezionalo qui "
              "esplicitamente.",
    },
    "process.detected": {
        "en": "Auto-detected sensor: **{sensor}**",
        "it": "Sensore rilevato: **{sensor}**",
    },
    "process.detect_fail": {
        "en": "Could not auto-detect the sensor from the file name — pick one below.",
        "it": "Impossibile rilevare il sensore dal nome file — scegline uno qui sotto.",
    },
    "process.low_disk": {
        "en": "Only {mb:.0f} MB free in `data/`. Free up space before running.",
        "it": "Solo {mb:.0f} MB liberi in `data/`. Libera spazio prima di elaborare.",
    },
    "process.prisma_needs_pair": {
        "en": "**{product}**: PRISMA needs *both* files — the L1 you selected **and** "
              "its L2C companion `{companion}` in the same folder. Add "
              "`{companion}` to `data/input/` and reload.",
        "it": "**{product}**: PRISMA richiede *entrambi* i file — l'L1 selezionato "
              "**e** il suo file L2C `{companion}` nella stessa cartella. Aggiungi "
              "`{companion}` in `data/input/` e ricarica.",
    },
    "process.prisma_needs_creds": {
        "en": "PRISMA also needs meteorological data (ozone / wind / pressure) that "
              "Polymer downloads from NASA Earthdata. Add a **NASA Earthdata** "
              "account (or a **Copernicus CDS** key) in the **Setup** tab first.",
        "it": "PRISMA richiede anche dati meteo (ozono / vento / pressione) che "
              "Polymer scarica da NASA Earthdata. Inserisci prima un account "
              "**NASA Earthdata** (o una chiave **Copernicus CDS**) nella scheda "
              "**Configurazione**.",
    },
    "process.prisma_no_climatology": {
        "en": "PRISMA cannot use built-in climatologies ('None'). Choose **NASA Earthdata** or **Copernicus ERA5** as the meteorological data source.",
        "it": "PRISMA non può usare le climatologie interne ('Nessuno'). Scegli **NASA Earthdata** oppure **Copernicus ERA5** come fonte dei dati meteo.",
    },
    "process.v5_outputs_named_missing": {
        "en": "Polymer v5 output mode 'named' requires a non-empty JSON list in 'Output variable names'.",
        "it": "La modalità di output Polymer v5 'named' richiede una lista JSON non vuota in 'Nomi variabili di output'.",
    },
    "process.ancillary": {"en": "Auxiliary meteorological data", "it": "Dati meteo ausiliari"},
    "process.common_params": {"en": "**Common parameters**", "it": "**Parametri comuni**"},
    "process.water_model": {"en": "Water model", "it": "Modello dell'acqua"},
    "process.normalize": {"en": "Normalization", "it": "Normalizzazione"},
    "process.force_init": {"en": "force_initialization", "it": "force_initialization"},
    "process.advanced": {
        "en": "Advanced parameters (one « name = value » pair per line)",
        "it": "Parametri avanzati (una coppia « nome = valore » per riga)",
    },
    "process.advanced_help": {
        "en": "Passed straight to `run_atm_corr`. Reference: `polymer/params.py`. "
              "Examples:\n\n`Rprime_consistency = false`\n\n`calib = null`",
        "it": "Passati direttamente a `run_atm_corr`. Riferimento: `polymer/params.py`. "
              "Esempi:\n\n`Rprime_consistency = false`\n\n`calib = null`",
    },
    "process.output_name": {"en": "Output file name (optional)", "it": "Nome file di output (facoltativo)"},
    "process.output_name_help": {
        "en": "Empty = automatic name based on the input product.",
        "it": "Vuoto = nome automatico basato sul prodotto di input.",
    },
    "process.run": {"en": "Run Polymer", "it": "Avvia Polymer"},
    "process.processing_of": {"en": "**Processing:** `{input}`", "it": "**Elaborazione di:** `{input}`"},
    "process.failed": {
        "en": "Processing failed (code {rc}). See the log above.",
        "it": "Elaborazione fallita (codice {rc}). Vedi il log qui sopra.",
    },
    "process.done": {
        "en": "Done in {dt:.0f} s. Results in `data/output/`.",
        "it": "Completato in {dt:.0f} s. Risultati in `data/output/`.",
    },
    "process.file_produced": {
        "en": "**File produced:** `{name}` ({size:.1f} MB)",
        "it": "**File prodotto:** `{name}` ({size:.1f} MB)",
    },
    "process.preview_unavailable": {
        "en": "(Preview unavailable: {exc})",
        "it": "(Anteprima non disponibile: {exc})",
    },

    # -- history tab
    "history.empty": {
        "en": "No processing recorded yet.",
        "it": "Nessuna elaborazione registrata finora.",
    },
    "history.col.when": {"en": "when", "it": "quando"},
    "history.col.input": {"en": "input", "it": "input"},
    "history.col.sensor": {"en": "sensor", "it": "sensore"},
    "history.col.format": {"en": "format", "it": "formato"},
    "history.col.duration_s": {"en": "duration (s)", "it": "durata (s)"},
    "history.col.result": {"en": "result", "it": "esito"},
    "history.col.output": {"en": "output", "it": "output"},
    "history.col.version": {"en": "version", "it": "versione"},
    "history.result.ok": {"en": "ok", "it": "ok"},
    "history.result.error": {"en": "error ({rc})", "it": "errore ({rc})"},

    # -- common parameter labels / help (keyed by param name)
    "param.multiprocessing.label": {"en": "Number of CPU cores", "it": "Numero di core CPU"},
    "param.multiprocessing.help": {
        "en": "0 = single core.  -1 = all available cores.  N = N cores.",
        "it": "0 = un solo core.  -1 = tutti i core disponibili.  N = N core.",
    },
    "param.sline.label": {"en": "First row (crop)", "it": "Riga iniziale (ritaglio)"},
    "param.sline.help": {
        "en": "Crop the product: first row to process (0 = from the start).",
        "it": "Ritaglia il prodotto: prima riga da elaborare (0 = dall'inizio).",
    },
    "param.eline.label": {"en": "Last row (crop)", "it": "Riga finale (ritaglio)"},
    "param.eline.help": {
        "en": "Last row to process (-1 = to the end).",
        "it": "Ultima riga da elaborare (-1 = fino alla fine).",
    },
    "param.scol.label": {"en": "First column (crop)", "it": "Colonna iniziale (ritaglio)"},
    "param.scol.help": {
        "en": "First column to process (0 = from the start). Ignored by some sensors.",
        "it": "Prima colonna da elaborare (0 = dall'inizio). Ignorato da alcuni sensori.",
    },
    "param.ecol.label": {"en": "Last column (crop)", "it": "Colonna finale (ritaglio)"},
    "param.ecol.help": {
        "en": "Last column to process (-1 = to the end).",
        "it": "Ultima colonna da elaborare (-1 = fino alla fine).",
    },

    # -- water model options
    "watermodel.PR05": {
        "en": "Park & Ruddick 2005 (default, recommended)",
        "it": "Park & Ruddick 2005 (predefinito, consigliato)",
    },
    "watermodel.MM01": {"en": "Morel & Maritorena 2001", "it": "Morel & Maritorena 2001"},
    "watermodel.MM01_FOQ": {
        "en": "Morel & Maritorena 2001 with directional f/Q",
        "it": "Morel & Maritorena 2001 con f/Q direzionale",
    },

    # -- normalization options
    "normalize.0": {"en": "No normalization", "it": "Nessuna normalizzazione"},
    "normalize.1": {
        "en": "Normalize water reflectance at nadir",
        "it": "Normalizza la riflettanza dell'acqua al nadir",
    },
    "normalize.2": {
        "en": "Wavelength normalization (MERIS/OLCI)",
        "it": "Normalizzazione in lunghezza d'onda (MERIS/OLCI)",
    },
    "normalize.3": {"en": "Both (nadir + wavelength)", "it": "Entrambe (nadir + lunghezza d'onda)"},

    # -- ancillary source options
    "ancillary.auto": {
        "en": "Automatic (use NASA if credentials are available)",
        "it": "Automatico (usa NASA se disponibili le credenziali)",
    },
    "ancillary.NASA": {
        "en": "NASA Earthdata (ozone, wind, pressure)",
        "it": "NASA Earthdata (ozono, vento, pressione)",
    },
    "ancillary.ERA5": {"en": "Copernicus ERA5 / CDS", "it": "Copernicus ERA5 / CDS"},
    "ancillary.ECMWFT": {
        "en": "Embedded ECMWF (Sentinel-2 MSI metadata, via cfgrib)",
        "it": "ECMWF integrato (metadati Sentinel-2 MSI, tramite cfgrib)",
    },
    "ancillary.none": {
        "en": "None (use built-in climatologies)",
        "it": "Nessuno (usa le climatologie interne)",
    },

    # -- validation messages
    "folders.invalid.chars": {
        "en": "The folder path contains a character that is not allowed "
              "($, quotes, # or a line break).",
        "it": "Il percorso contiene un carattere non ammesso "
              "($, virgolette, # o un a capo).",
    },
    "folders.invalid.relative": {
        "en": "Enter the full path of the folder (e.g. /Users/name/satellite or "
              "D:\\satellite).",
        "it": "Inserisci il percorso completo della cartella (es. /Users/nome/satellite "
              "o D:\\satellite).",
    },
    "folders.invalid.root": {
        "en": "A whole disk cannot be used: choose a folder on it.",
        "it": "Non si può usare un intero disco: scegli una cartella al suo interno.",
    },
    "folders.invalid.system": {
        "en": "That is a system or top-level folder: choose one of your own "
              "folders instead.",
        "it": "È una cartella di sistema o di primo livello: scegli invece una "
              "tua cartella.",
    },
    "folders.invalid.parent": {
        "en": "The path must not contain '..'.",
        "it": "Il percorso non deve contenere '..'.",
    },
    "config.cred_invalid_chars": {
        "en": "The value contains a line break or a control character: re-type it.",
        "it": "Il valore contiene un a capo o un carattere di controllo: riscrivilo.",
    },
    "config.cds_key_keep": {
        "en": "A key is already saved. Type a new one only to replace it.",
        "it": "Una chiave è già salvata. Scrivine una nuova solo per sostituirla.",
    },
    "process.ancillary_missing_creds": {
        "en": "{source} is selected as the meteorological source, but its account "
              "is not saved. Add it in the **Setup** tab, or choose another source.",
        "it": "Come fonte meteo è selezionato {source}, ma il suo account non è "
              "salvato. Aggiungilo nella scheda **Configurazione** o scegli un'altra fonte.",
    },
    "process.output_name_sanitized": {
        "en": "Only a file name is used; the file is written as '{name}' in the "
              "output folder.",
        "it": "Si usa solo il nome del file: verrà scritto come '{name}' nella "
              "cartella di output.",
    },

    # -- quicklook captions
    "quicklook.rgb": {
        "en": "Water reflectance RGB (665 / 560 / 443 nm)",
        "it": "RGB della riflettanza dell'acqua (665 / 560 / 443 nm)",
    },
    "quicklook.map_chl": {
        "en": "Map of '{name}' (log chlorophyll)",
        "it": "Mappa di '{name}' (log clorofilla)",
    },
    "quicklook.map_var": {"en": "Map of '{name}'", "it": "Mappa di '{name}'"},
    "quicklook.flag_single": {
        "en": "Flag '{flag}' ({pct:.1f}% of pixels)",
        "it": "Flag '{flag}' ({pct:.1f}% dei pixel)",
    },
    "quicklook.flag_summary": {
        "en": "Quality flags summary ({var})",
        "it": "Riepilogo flag di qualità ({var})",
    },
    "results.generating": {
        "en": "Generating quicklook preview…",
        "it": "Generazione dell'anteprima in corso…",
    },
    "results.var_label": {"en": "Variable", "it": "Variabile"},

    # -- execution mode & queue
    "exec.header": {
        "en": "Execution mode & queue",
        "it": "Modalità di esecuzione e coda",
    },
    "exec.mode": {"en": "Execution mode", "it": "Modalità di esecuzione"},
    "exec.serial": {
        "en": "Serial (one product at a time)",
        "it": "Sequenziale (un prodotto alla volta)",
    },
    "exec.serial_help": {
        "en": "Process products one after another, giving all configured CPU cores to each job.",
        "it": "Elabora i prodotti uno dopo l'altro, dedicando tutti i core CPU configurati a ciascun job.",
    },
    "exec.parallel": {
        "en": "Parallel (multiple workers)",
        "it": "Parallelo (più worker)",
    },
    "exec.parallel_help": {
        "en": "Process multiple products concurrently using separate worker processes.",
        "it": "Elabora più prodotti contemporaneamente usando processi worker separati.",
    },
    "exec.workers": {"en": "Parallel workers", "it": "Worker paralleli"},
    "exec.workers_help": {
        "en": "Maximum number of products processed simultaneously.",
        "it": "Numero massimo di prodotti elaborati contemporaneamente.",
    },
    "exec.balance_cores": {
        "en": "Auto-balance CPU cores",
        "it": "Bilancia automaticamente i core CPU",
    },
    "exec.balance_cores_help": {
        "en": "Divide available CPU cores evenly across active workers to avoid oversubscription.",
        "it": "Distribuisce equamente i core CPU disponibili tra i worker attivi per evitare sovraccarichi.",
    },
    "exec.ram_hint": {
        "en": "Available memory: {avail} / {total} GB.",
        "it": "Memoria disponibile: {avail} / {total} GB.",
    },
    "exec.ram_warn": {
        "en": "Running {n} parallel workers may exceed available RAM; consider fewer workers or serial mode.",
        "it": "Eseguire {n} worker paralleli potrebbe superare la RAM disponibile; valuta meno worker o la modalità sequenziale.",
    },
    "exec.active_title": {"en": "Active jobs ({n})", "it": "Elaborazioni attive ({n})"},
    "exec.queue_title": {"en": "Queued jobs ({n})", "it": "Elaborazioni in coda ({n})"},
    "exec.cancel_one": {"en": "Cancel job", "it": "Annulla elaborazione"},
    "exec.cancel_all": {"en": "Cancel all", "it": "Annulla tutto"},
    "exec.remove_queued": {"en": "Remove from queue", "it": "Rimuovi dalla coda"},
    "exec.live_workers": {"en": "Live workers", "it": "Worker attivi"},
    "exec.enqueue_more": {"en": "Enqueue more products", "it": "Accoda altri prodotti"},
    "exec.status_running": {"en": "Running", "it": "In esecuzione"},
    "exec.status_queued": {"en": "Queued", "it": "In coda"},
    "exec.no_jobs": {
        "en": "No active or queued jobs.",
        "it": "Nessuna elaborazione attiva o in coda.",
    },

    # -- per-image overrides
    "override.toggle": {
        "en": "Per-product overrides",
        "it": "Personalizzazione per singolo prodotto",
    },
    "override.hint": {
        "en": "Override sensor, output name, or Polymer parameters for individual selected products.",
        "it": "Sovrascrivi sensore, nome di output o parametri Polymer per i singoli prodotti selezionati.",
    },
    "override.product": {"en": "Product", "it": "Prodotto"},
    "override.inherit": {"en": "Inherit global setting", "it": "Usa impostazione globale"},
    "override.custom_params": {
        "en": "Custom parameters (JSON or key=value)",
        "it": "Parametri personalizzati (JSON o chiave=valore)",
    },
    "override.reset": {"en": "Reset overrides", "it": "Ripristina predefiniti"},

    # -- API & presets
    "process.api": {"en": "Polymer API", "it": "API Polymer"},
    "process.api_help": {
        "en": "Auto uses v5 for v5-only sensors (PACE_OCI, HYPSO) and v4 otherwise.",
        "it": "Auto usa v5 per i sensori solo v5 (PACE_OCI, HYPSO) e v4 negli altri casi.",
    },
    "api.auto": {"en": "Auto (recommended)", "it": "Automatico (consigliato)"},
    "api.v4": {"en": "v4 (classic pipeline)", "it": "v4 (pipeline classica)"},
    "api.v5": {"en": "v5 (xarray / Dask pipeline)", "it": "v5 (pipeline xarray / Dask)"},
    "process.preset": {"en": "Parameter preset", "it": "Preset parametri"},
    "process.preset_help": {
        "en": "Load a curated parameter preset from polymer/params.py (fills matching fields).",
        "it": "Carica un preset di parametri da polymer/params.py (compila i campi corrispondenti).",
    },
    "preset.none": {"en": "None (defaults)", "it": "Nessuno (predefiniti)"},
    "preset.v3_5": {"en": "Polymer v3.5 compatibility", "it": "Compatibilità Polymer v3.5"},
    "preset.minabs2_OLCI": {
        "en": "minabs2 — OLCI (with 1020 nm)",
        "it": "minabs2 — OLCI (con 1020 nm)",
    },
    "preset.minabs2_MSI": {
        "en": "minabs2 — MSI (with 1610 nm)",
        "it": "minabs2 — MSI (con 1610 nm)",
    },

    # -- landmask extras
    "process.gsw_threshold": {
        "en": "GSW water occurrence threshold (%)",
        "it": "Soglia di occorrenza acqua GSW (%)",
    },
    "process.gsw_threshold_help": {
        "en": "Minimum GSW water occurrence percentage (0-100) required to consider a pixel water.",
        "it": "Percentuale minima di occorrenza acqua GSW (0-100) necessaria per considerare un pixel come acqua.",
    },
    "process.gsw_agg": {
        "en": "GSW spatial aggregation",
        "it": "Aggregazione spaziale GSW",
    },
    "process.gsw_agg_help": {
        "en": "Spatial aggregation factor applied to GSW tiles (1 = native 30 m).",
        "it": "Fattore di aggregazione spaziale applicato alle tile GSW (1 = 30 m nativi).",
    },
    "process.process_land_extra": {
        "en": "Also clears the LAND bit in BITMASK_INVALID (550) so land pixels are processed.",
        "it": "Azzera anche il bit LAND in BITMASK_INVALID (550) per elaborare i pixel di terra.",
    },
    "process.external_mask": {"en": "External mask file", "it": "File maschera esterna"},
    "process.external_mask_help": {
        "en": "Optional external mask file in data/input/ or data/auxdata/ (sets external_mask).",
        "it": "File maschera esterna facoltativo in data/input/ o data/auxdata/ (imposta external_mask).",
    },
    "process.external_mask_none": {"en": "None", "it": "Nessuna"},

    # -- product controls
    "process.select_all": {"en": "Select all", "it": "Seleziona tutti"},
    "process.select_none": {"en": "Clear selection", "it": "Deseleziona tutti"},
    "process.refresh": {"en": "Refresh", "it": "Aggiorna"},
    "process.selected_count": {
        "en": "{n} product(s) selected",
        "it": "{n} prodotti selezionati",
    },
    "process.v5_hint": {
        "en": "Uses Polymer v5 pipeline (supports OLCI, PACE_OCI, HYPSO; NetCDF output).",
        "it": "Usa la pipeline Polymer v5 (supporta OLCI, PACE_OCI, HYPSO; output NetCDF).",
    },

    # -- sidebar resources & first-run skip
    "sidebar.resources": {"en": "System resources", "it": "Risorse di sistema"},
    "sidebar.cpus": {"en": "CPUs: {n}", "it": "CPU: {n}"},
    "sidebar.ram": {
        "en": "RAM: {avail} / {total} GB free",
        "it": "RAM: {avail} / {total} GB liberi",
    },
    "firstrun.skip_creds": {
        "en": "Skip meteorological credentials for now",
        "it": "Salta le credenziali meteo per ora",
    },
    "firstrun.skip_creds_note": {
        "en": "Built-in climatologies will be used (works for OLCI/MSI/MERIS; PRISMA still requires NASA or CDS credentials).",
        "it": "Verranno usate le climatologie interne (funziona per OLCI/MSI/MERIS; PRISMA richiede comunque credenziali NASA o CDS).",
    },

    # -- parameter group headers
    "group.crop": {
        "en": "Multiprocessing & spatial crop",
        "it": "Multiprocessing e ritaglio spaziale",
    },
    "group.atmosphere": {
        "en": "Atmosphere & cloud masking",
        "it": "Atmosfera e mascheratura nuvole",
    },
    "group.water": {
        "en": "Water model & normalization",
        "it": "Modello dell'acqua e normalizzazione",
    },
    "group.optimization": {
        "en": "Optimization & quality bitmasks",
        "it": "Ottimizzazione e bitmask di qualità",
    },
    "group.v4": {
        "en": "Polymer v4 output & datasets",
        "it": "Output e dataset Polymer v4",
    },
    "group.v5": {
        "en": "Polymer v5 options",
        "it": "Opzioni Polymer v5",
    },
    "group.bands": {
        "en": "Bands, calibration & bounds (JSON)",
        "it": "Bande, calibrazione e limiti (JSON)",
    },

    # -- atmosphere parameters
    "param.atm_model.label": {"en": "Atmospheric model", "it": "Modello atmosferico"},
    "param.atm_model.help": {
        "en": "Polynomial model used to represent the atmospheric reflectance.",
        "it": "Modello polinomiale usato per rappresentare la riflettanza atmosferica.",
    },
    "param.glint_precorrection.label": {
        "en": "Glint pre-correction",
        "it": "Pre-correzione del sun glint",
    },
    "param.glint_precorrection.help": {
        "en": "Subtract sun-glint estimate using wind speed before atmospheric inversion.",
        "it": "Sottrae una stima del sun glint basata sul vento prima dell'inversione atmosferica.",
    },
    "param.thres_Rcloud.label": {
        "en": "Cloud reflectance threshold",
        "it": "Soglia riflettanza nuvole",
    },
    "param.thres_Rcloud.help": {
        "en": "Pixels above this Rayleigh-corrected NIR threshold are masked as clouds (negative disables).",
        "it": "I pixel sopra questa soglia NIR corretta per Rayleigh vengono mascherati come nuvole (negativo per disattivare).",
    },
    "param.thres_Rcloud_std.label": {
        "en": "Cloud spatial std threshold",
        "it": "Soglia deviazione standard nuvole",
    },
    "param.thres_Rcloud_std.help": {
        "en": "Spatial standard-deviation threshold for cloud masking (negative disables).",
        "it": "Soglia di deviazione standard spaziale per il mascheramento nuvole (negativo per disattivare).",
    },
    "param.altitude.label": {"en": "Scene altitude (m)", "it": "Altitudine della scena (m)"},
    "param.altitude.help": {
        "en": "Constant surface elevation in meters used for Rayleigh pressure correction.",
        "it": "Quota superficiale costante in metri usata per la correzione della pressione di Rayleigh.",
    },
    "param.Rprime_consistency.label": {
        "en": "Rprime consistency check",
        "it": "Controllo coerenza Rprime",
    },
    "param.Rprime_consistency.help": {
        "en": "Verify spectral consistency of Rayleigh-corrected reflectance during optimization.",
        "it": "Verifica la coerenza spettrale della riflettanza corretta per Rayleigh durante l'ottimizzazione.",
    },

    # -- water parameters
    "param.water_model.label": {"en": "Water model", "it": "Modello dell'acqua"},
    "param.water_model.help": {
        "en": "Bio-optical water reflectance model used in the inversion.",
        "it": "Modello bio-ottico di riflettanza dell'acqua usato nell'inversione.",
    },
    "param.normalize.label": {"en": "Normalization", "it": "Normalizzazione"},
    "param.normalize.help": {
        "en": "Apply bidirectional (BRDF) nadir geometry and/or spectral wavelength normalization.",
        "it": "Applica la normalizzazione bidirezionale (BRDF) al nadir e/o spettrale in lunghezza d'onda.",
    },
    "param.sza0.label": {
        "en": "Target solar zenith angle (deg)",
        "it": "Angolo zenitale solare target (gradi)",
    },
    "param.sza0.help": {
        "en": "Target solar zenith angle for BRDF normalization (used when normalize includes bit 1).",
        "it": "Angolo zenitale solare target per la normalizzazione BRDF (usato quando normalize include il bit 1).",
    },
    "param.vza0.label": {
        "en": "Target viewing zenith angle (deg)",
        "it": "Angolo zenitale di vista target (gradi)",
    },
    "param.vza0.help": {
        "en": "Target viewing zenith angle for BRDF normalization (used when normalize includes bit 1).",
        "it": "Angolo zenitale di vista target per la normalizzazione BRDF (usato quando normalize include il bit 1).",
    },
    "param.raa0.label": {
        "en": "Target relative azimuth angle (deg)",
        "it": "Angolo azimutale relativo target (gradi)",
    },
    "param.raa0.help": {
        "en": "Target relative azimuth angle for BRDF normalization (used when normalize includes bit 1).",
        "it": "Angolo azimutale relativo target per la normalizzazione BRDF (usato quando normalize include il bit 1).",
    },
    "param.min_abs.label": {
        "en": "Particle absorption mode (min_abs)",
        "it": "Modalità assorbimento particellare (min_abs)",
    },
    "param.min_abs.help": {
        "en": "Controls how non-algal or mineral particle absorption is included in PR05.",
        "it": "Controlla come viene incluso l'assorbimento da particelle non algali o minerali in PR05.",
    },
    "param.bbopt.label": {
        "en": "Backscattering option (bbopt)",
        "it": "Opzione backscattering (bbopt)",
    },
    "param.bbopt.help": {
        "en": "Selects the particle backscattering spectral parameterization in PR05.",
        "it": "Seleziona la parametrizzazione spettrale del backscattering particellare in PR05.",
    },
    "param.absorption.label": {
        "en": "Phytoplankton absorption",
        "it": "Assorbimento del fitoplancton",
    },
    "param.absorption.help": {
        "en": "Phytoplankton specific absorption coefficient parameterization (Bricaud 1998 or 1995).",
        "it": "Parametrizzazione del coefficiente di assorbimento specifico del fitoplancton (Bricaud 1998 o 1995).",
    },

    # -- optimization parameters
    "param.force_initialization.label": {
        "en": "Force initialization",
        "it": "Forza inizializzazione",
    },
    "param.force_initialization.help": {
        "en": "Re-initialize optimization from the starting points at every pixel instead of reusing neighbors.",
        "it": "Re-inizializza l'ottimizzazione dai punti iniziali a ogni pixel invece di riutilizzare i pixel vicini.",
    },
    "param.reinit_rw_neg.label": {
        "en": "Re-initialize on negative Rw",
        "it": "Re-inizializza su Rw negativa",
    },
    "param.reinit_rw_neg.help": {
        "en": "Trigger re-initialization when retrieved water reflectance is negative.",
        "it": "Ripete l'inizializzazione quando la riflettanza dell'acqua stimata risulta negativa.",
    },
    "param.max_iter.label": {
        "en": "Max Nelder-Mead iterations",
        "it": "Numero massimo di iterazioni",
    },
    "param.max_iter.help": {
        "en": "Maximum number of simplex iterations per pixel.",
        "it": "Numero massimo di iterazioni del simplesso per ciascun pixel.",
    },
    "param.size_end_iter.label": {
        "en": "Convergence simplex size",
        "it": "Dimensione simplesso di convergenza",
    },
    "param.size_end_iter.help": {
        "en": "Simplex size stopping tolerance for Nelder-Mead optimization.",
        "it": "Tolleranza sulla dimensione del simplesso per l'arresto dell'ottimizzazione Nelder-Mead.",
    },
    "param.metrics.label": {"en": "Cost-function metric", "it": "Metrica funzione di costo"},
    "param.metrics.help": {
        "en": "Spectral residual weighting metric minimized during optimization.",
        "it": "Metrica di pesatura dei residui spettrali minimizzata durante l'ottimizzazione.",
    },
    "param.thres_chi2.label": {"en": "Chi-square threshold", "it": "Soglia chi-quadro"},
    "param.thres_chi2.help": {
        "en": "Residual threshold above which the CASE2 / inconsistency flag is raised.",
        "it": "Soglia del residuo oltre la quale viene attivato il flag CASE2 / inconsistenza.",
    },
    "param.uncertainties.label": {
        "en": "Compute uncertainties",
        "it": "Calcola incertezze",
    },
    "param.uncertainties.help": {
        "en": "0 = disabled, 1 = estimate pixel-level retrieval uncertainties (slower).",
        "it": "0 = disattivato, 1 = stima le incertezze per pixel (più lento).",
    },
    "param.partial.label": {"en": "Partial processing stage", "it": "Elaborazione parziale"},
    "param.partial.help": {
        "en": "Stop processing early at an intermediate stage (0 = full atmospheric correction).",
        "it": "Interrompe l'elaborazione a uno stadio intermedio (0 = correzione atmosferica completa).",
    },
    "param.BITMASK_INVALID.label": {
        "en": "BITMASK_INVALID (skip pixels)",
        "it": "BITMASK_INVALID (salta pixel)",
    },
    "param.BITMASK_INVALID.help": {
        "en": "Bitmask of L2 flags for which pixels are skipped and filled with NaN (default 551).",
        "it": "Bitmask dei flag L2 per cui i pixel vengono saltati e impostati a NaN (predefinito 551).",
    },
    "param.BITMASK_REJECT.label": {
        "en": "BITMASK_REJECT (recommended mask)",
        "it": "BITMASK_REJECT (maschera consigliata)",
    },
    "param.BITMASK_REJECT.help": {
        "en": "Bitmask stored for recommended pixel quality rejection (default 1023).",
        "it": "Bitmask salvata per il filtraggio consigliato della qualità dei pixel (predefinito 1023).",
    },

    # -- v5 parameters
    "param.dem.label": {"en": "DEM source (v5)", "it": "Sorgente DEM (v5)"},
    "param.dem.help": {
        "en": "Digital Elevation Model source used by Polymer v5 (empty = from dataset).",
        "it": "Sorgente del modello digitale di elevazione usata da Polymer v5 (vuoto = dal dataset).",
    },
    "param.split_bands.label": {"en": "Split spectral bands", "it": "Separa bande spettrali"},
    "param.split_bands.help": {
        "en": "Write each spectral band as an individual variable in the v5 output dataset.",
        "it": "Scrive ogni banda spettrale come variabile separata nel dataset di output v5.",
    },
    "param.outputs.label": {"en": "Output selection mode", "it": "Modalità selezione output"},
    "param.outputs.help": {
        "en": "How Polymer v5 selects variables to include in the output file.",
        "it": "Come Polymer v5 seleziona le variabili da includere nel file di output.",
    },
    "param.outputs_tags.label": {"en": "Output variable tags", "it": "Tag variabili di output"},
    "param.outputs_tags.help": {
        "en": "Variable groups to include when output selection mode is 'tags'.",
        "it": "Gruppi di variabili da includere quando la modalità di selezione output è 'tags'.",
    },
    "param.outputs_names.label": {"en": "Output variable names (JSON)", "it": "Nomi variabili di output (JSON)"},
    "param.outputs_names.help": {
        "en": "JSON list of variable names to include when output selection mode is 'named', e.g. [\"rho_w\", \"flags\"].",
        "it": "Lista JSON di nomi di variabili da includere quando la modalità output è 'named', es. [\"rho_w\", \"flags\"].",
    },
    "param.chunks.label": {"en": "Dask chunks (JSON)", "it": "Chunk Dask (JSON)"},
    "param.chunks.help": {
        "en": "Optional JSON object specifying chunk sizes for v5 processing, e.g. {\"y\": 512, \"x\": 512}.",
        "it": "Oggetto JSON facoltativo per le dimensioni dei chunk in v5, es. {\"y\": 512, \"x\": 512}.",
    },

    # -- bands / calibration / bounds JSON parameters
    "param.bands_corr.label": {
        "en": "Atmospheric correction bands (bands_corr)",
        "it": "Bande correzione atmosferica (bands_corr)",
    },
    "param.bands_corr.help": {
        "en": "Optional JSON list of wavelengths (nm) used in the atmospheric fit; null uses sensor default.",
        "it": "Lista JSON facoltativa di lunghezze d'onda (nm) per il fit atmosferico; null usa il predefinito del sensore.",
    },
    "param.bands_oc.label": {
        "en": "Cost-function bands (bands_oc)",
        "it": "Bande funzione di costo (bands_oc)",
    },
    "param.bands_oc.help": {
        "en": "Optional JSON list of wavelengths (nm) evaluated in the cost function; null uses sensor default.",
        "it": "Lista JSON facoltativa di lunghezze d'onda (nm) valutate nella funzione di costo; null usa il predefinito del sensore.",
    },
    "param.bands_rw.label": {
        "en": "Output reflectance bands (bands_rw)",
        "it": "Bande riflettanza in output (bands_rw)",
    },
    "param.bands_rw.help": {
        "en": "Optional JSON list of wavelengths (nm) written to the Level-2 product; null uses sensor default.",
        "it": "Lista JSON facoltativa di lunghezze d'onda (nm) salvate nel prodotto Level-2; null usa il predefinito del sensore.",
    },
    "param.calib.label": {
        "en": "Vicarious calibration gains (calib)",
        "it": "Coefficienti calibrazione vicaria (calib)",
    },
    "param.calib.help": {
        "en": "Optional JSON object mapping band wavelengths (nm) to gain factors; null uses sensor default.",
        "it": "Oggetto JSON facoltativo che associa le lunghezze d'onda (nm) ai fattori di guadagno; null usa il predefinito del sensore.",
    },
    "param.weights_corr.label": {
        "en": "Atmospheric fit weights (weights_corr)",
        "it": "Pesi fit atmosferico (weights_corr)",
    },
    "param.weights_corr.help": {
        "en": "Optional JSON list of weights matching bands_corr; null uses equal weights.",
        "it": "Lista JSON facoltativa di pesi corrispondenti a bands_corr; null usa pesi uguali.",
    },
    "param.weights_oc.label": {
        "en": "Cost-function weights (weights_oc)",
        "it": "Pesi funzione di costo (weights_oc)",
    },
    "param.weights_oc.help": {
        "en": "Optional JSON list of weights matching bands_oc; null uses sensor default.",
        "it": "Lista JSON facoltativa di pesi corrispondenti a bands_oc; null usa il predefinito del sensore.",
    },
    "param.bounds.label": {
        "en": "Optimization parameter bounds (bounds)",
        "it": "Limiti dei parametri di ottimizzazione (bounds)",
    },
    "param.bounds.help": {
        "en": "Optional JSON 2x2 array [[log_chl_min, log_chl_max], [log_fb_min, log_fb_max]].",
        "it": "Array JSON 2x2 facoltativo [[log_chl_min, log_chl_max], [log_fb_min, log_fb_max]].",
    },
    "param.constraint_logfb.label": {
        "en": "Backscattering constraint (constraint_logfb)",
        "it": "Vincolo su backscattering (constraint_logfb)",
    },
    "param.constraint_logfb.help": {
        "en": "Optional JSON 3-element list [amplitude, sigma_chl_0.01, sigma_chl_0.1]; null uses default.",
        "it": "Lista JSON facoltativa di 3 elementi [ampiezza, sigma_chl_0.01, sigma_chl_0.1]; null usa il predefinito.",
    },

    # -- option labels
    "atm_model.T0,-1,Rmol": {
        "en": "T0, -1, Rmol (standard 3-component)",
        "it": "T0, -1, Rmol (standard a 3 componenti)",
    },
    "atm_model.T0,-1,-4": {
        "en": "T0, -1, -4 (classic Polymer v3.5)",
        "it": "T0, -1, -4 (classico Polymer v3.5)",
    },
    "atm_model.T0,-1": {
        "en": "T0, -1 (2-term polynomial)",
        "it": "T0, -1 (polinomio a 2 termini)",
    },
    "atm_model.T0,-2": {
        "en": "T0, -2 (alternative 2-term)",
        "it": "T0, -2 (2 termini alternativo)",
    },
    "atm_model.T0,-1,veg": {
        "en": "T0, -1, veg (vegetation red-edge component)",
        "it": "T0, -1, veg (componente red-edge vegetazione)",
    },
    "atm_model.T0,-1,-4,veg": {
        "en": "T0, -1, -4, veg (v3.5 + vegetation)",
        "it": "T0, -1, -4, veg (v3.5 + vegetazione)",
    },
    "atm_model.none": {
        "en": "None (skip atmospheric model)",
        "it": "Nessuno (salta modello atmosferico)",
    },
    "min_abs.0": {
        "en": "0 — No particle absorption",
        "it": "0 — Nessun assorbimento particellare",
    },
    "min_abs.1": {
        "en": "1 — Mineral absorption (HZG)",
        "it": "1 — Assorbimento minerale (HZG)",
    },
    "min_abs.2": {
        "en": "2 — NAP absorption (Babin 2003)",
        "it": "2 — Assorbimento NAP (Babin 2003)",
    },
    "min_abs.-2": {
        "en": "-2 — Merge mineral absorption with Chl",
        "it": "-2 — Combina assorbimento minerale con Chl",
    },
    "bbopt.0": {"en": "0 — Standard PR05 bbp", "it": "0 — Standard PR05 bbp"},
    "bbopt.1": {"en": "1 — Alternative bbp model", "it": "1 — Modello bbp alternativo"},
    "bbopt.2": {"en": "2 — Matsuoka power-law bbp", "it": "2 — Modello bbp a legge di potenza Matsuoka"},
    "bbopt.3": {"en": "3 — Huot08 bbp model", "it": "3 — Modello bbp Huot08"},
    "partial.0": {
        "en": "0 — Full processing (default)",
        "it": "0 — Elaborazione completa (predefinito)",
    },
    "partial.1": {
        "en": "1 — Stop before optimization",
        "it": "1 — Ferma prima dell'ottimizzazione",
    },
    "partial.2": {
        "en": "2 — Stop before Rayleigh correction",
        "it": "2 — Ferma prima della correzione Rayleigh",
    },
    "partial.3": {
        "en": "3 — Stop before cloud mask",
        "it": "3 — Ferma prima della maschera nuvole",
    },
    "partial.4": {
        "en": "4 — Stop before gaseous correction",
        "it": "4 — Ferma prima della correzione gassosa",
    },
    "partial.5": {
        "en": "5 — Stop before reflectance conversion",
        "it": "5 — Ferma prima della conversione in riflettanza",
    },
    "dem.": {
        "en": "Dataset altitude (default)",
        "it": "Altitudine dal dataset (predefinito)",
    },
    "dem.zero": {"en": "Zero elevation (sea level)", "it": "Quota zero (livello del mare)"},
    "dem.gtopo30": {"en": "GTOPO30 global DEM", "it": "DEM globale GTOPO30"},
    "dem.copernicus": {"en": "Copernicus DEM", "it": "DEM Copernicus"},
    "v5_mode.tags": {"en": "By tags", "it": "Per tag"},
    "v5_mode.created_modified": {
        "en": "Created & modified variables",
        "it": "Variabili create e modificate",
    },
    "v5_mode.all": {"en": "All variables", "it": "Tutte le variabili"},
    "v5_mode.named": {"en": "Explicitly named variables", "it": "Variabili nominate esplicitamente"},
    "v5_tag.level2": {"en": "Level-2 products", "it": "Prodotti Level-2"},
    "v5_tag.ancillary": {"en": "Ancillary meteo data", "it": "Dati meteo ausiliari"},
    "v5_tag.geometry": {"en": "Viewing & solar geometry", "it": "Geometria di vista e solare"},
    "v5_tag.debug": {"en": "Debug variables", "it": "Variabili di debug"},

    # -- workflow stepper & phases
    "workflow.phase1": {"en": "1. Initial Setup", "it": "1. Configurazione iniziale"},
    "workflow.phase2": {"en": "2. Parameters & Masks", "it": "2. Scelta parametri"},
    "workflow.phase3": {"en": "3. Operations & Results", "it": "3. Fase operativa"},
    "phase.1_1": {"en": "1.1 Static auxiliary data", "it": "1.1 Dati ausiliari statici"},
    "phase.1_2": {"en": "1.2 Meteorological credentials", "it": "1.2 Credenziali dati meteo"},
    "phase.1_3": {"en": "1.3 Working folders", "it": "1.3 Cartelle di lavoro"},
    "phase.2_1": {"en": "2.1 Input satellite products", "it": "2.1 Selezione prodotti Level-1"},
    "phase.2_2": {
        "en": "2.2 Execution mode (serial / parallel)",
        "it": "2.2 Modalita' di esecuzione (serie / parallelo)",
    },
    "phase.2_3": {"en": "2.3 Core correction settings", "it": "2.3 Impostazioni principali"},
    "phase.2_4": {
        "en": "2.4 Masks (land, clouds, external & bitmask)",
        "it": "2.4 Maschere (terra, nuvole, esterna e bitmask)",
    },
    "phase.2_5": {"en": "2.5 Crop & CPU cores", "it": "2.5 Ritaglio e core CPU"},
    "phase.2_6": {
        "en": "2.6 Advanced atmospheric & water parameters",
        "it": "2.6 Parametri avanzati di correzione",
    },
    "phase.2_7": {"en": "2.7 Per-image overrides", "it": "2.7 Personalizzazione per singola immagine"},
    "phase.3_1": {"en": "3.1 Overall batch progress", "it": "3.1 Avanzamento globale dei task"},
    "phase.3_2": {"en": "3.2 Running tasks", "it": "3.2 Task in esecuzione"},
    "phase.3_3": {"en": "3.3 Queued tasks", "it": "3.3 Coda in attesa"},
    "phase.3_4": {"en": "3.4 Output files & quick preview", "it": "3.4 Risultati e anteprima rapida"},

    # -- simplified folder selection buttons
    "folders.select_input": {"en": "Select Input folder", "it": "Seleziona cartella Input"},
    "folders.select_output": {"en": "Select Output folder", "it": "Seleziona cartella Output"},
    "folders.copy": {"en": "Copy path", "it": "Copia percorso"},
    "folders.copied": {"en": "Copied", "it": "Copiato"},
    "folders.paste": {"en": "Paste path", "it": "Incolla percorso"},
    "folders.browse_sub": {"en": "Browse subfolders", "it": "Sfoglia sottocartelle"},
    "folders.use_this": {"en": "Use this folder", "it": "Usa questa cartella"},
    "folders.up_dir": {"en": "Parent folder", "it": "Cartella superiore"},
    "folders.new_folder_ph": {"en": "New subfolder name...", "it": "Nome nuova sottocartella..."},
    "folders.create_folder": {"en": "Create folder", "it": "Crea cartella"},
    "folders.no_subfolders": {"en": "No subfolders here.", "it": "Nessuna sottocartella presente."},
    "folders.mac_finder_tip": {
        "en": "Tip: you can also pick folders with the native OS folder dialog from the launcher TUI (option 7 on Windows, macOS, and Linux).",
        "it": "Suggerimento: puoi anche scegliere le cartelle con il selettore nativo di sistema dal launcher TUI (opzione 7 su Windows, macOS e Linux).",
    },

    # -- mask manager
    "mask.land_title": {"en": "Land mask", "it": "Maschera terra"},
    "mask.cloud_title": {"en": "Cloud mask", "it": "Maschera nuvole"},
    "mask.cloud_enabled": {"en": "Enable cloud mask", "it": "Attiva maschera nuvole"},
    "mask.cloud_disabled_note": {
        "en": "Cloud masking disabled (thres_Rcloud = -1, thres_Rcloud_std = -1).",
        "it": "Maschera nuvole disattivata (thres_Rcloud = -1, thres_Rcloud_std = -1).",
    },
    "mask.external_title": {"en": "External mask file", "it": "File maschera esterna"},
    "mask.upload_btn": {"en": "Add mask file", "it": "Aggiungi file maschera"},
    "mask.upload_hint": {
        "en": "Upload .nc, .hdf, .h5, .tif, .tiff or .npy mask files into data/auxdata/masks.",
        "it": "Carica file maschera .nc, .hdf, .h5, .tif, .tiff o .npy in data/auxdata/masks.",
    },
    "mask.delete_btn": {"en": "Remove", "it": "Rimuovi"},
    "mask.none_uploaded": {
        "en": "No custom mask files uploaded yet.",
        "it": "Nessun file maschera caricato finora.",
    },
    "mask.var_name": {
        "en": "Mask dataset / band (optional)",
        "it": "Variabile / banda maschera (facoltativo)",
    },
    "mask.var_name_ph": {
        "en": "auto ('mask' or band 1)",
        "it": "auto ('mask' o banda 1)",
    },
    "mask.invert": {
        "en": "Invert mask (swap masked / valid pixels)",
        "it": "Inverti maschera (scambia pixel mascherati / validi)",
    },
    "mask.regions_title": {
        "en": "Define rectangular mask regions (optional)",
        "it": "Definisci regioni di maschera rettangolari (facoltativo)",
    },
    "mask.regions_hint": {
        "en": "Define pixel coordinate boxes [row start..end, col start..end] to mask out or keep exclusively.",
        "it": "Definisci rettangoli in coordinate pixel [riga inizio..fine, col inizio..fine] da escludere o mantenere.",
    },
    "mask.region_mode": {"en": "Region rule", "it": "Regola regioni"},
    "mask.mode_exclude": {
        "en": "Mask out inside regions (exclude)",
        "it": "Escludi pixel dentro le regioni",
    },
    "mask.mode_include": {
        "en": "Process only inside regions (mask outside)",
        "it": "Elabora solo dentro le regioni (maschera fuori)",
    },
    "mask.region_add": {"en": "+ Add region", "it": "+ Aggiungi regione"},
    "mask.region_remove": {"en": "Remove", "it": "Rimuovi"},
    "mask.bitmask_title": {
        "en": "Pixel quality bitmask flags",
        "it": "Flag bitmask qualita' pixel",
    },
    "mask.preset_default": {"en": "Default (551)", "it": "Predefinito (551)"},
    "mask.preset_no_land": {"en": "Include land (550)", "it": "Includi terra (550)"},
    "mask.preset_no_cloud": {"en": "Include clouds", "it": "Includi nuvole"},
    "mask.preset_none": {"en": "Clear all (0)", "it": "Nessun flag (0)"},
    "mask.v5_gsw_thr_note": {
        "en": "Polymer API v5 uses GSW's default water threshold; only the aggregation factor applies here.",
        "it": "Polymer API v5 usa la soglia acqua predefinita di GSW; qui viene applicato solo il fattore di aggregazione.",
    },
    "mask.v5_cloud_note": {
        "en": "Polymer API v5 uses fixed cloud thresholds (disabling cloud mask and custom Rcloud thresholds apply to v4 only; NIR band applies to both).",
        "it": "Polymer API v5 usa soglie nuvole fisse (disattivazione e soglie Rcloud personalizzate valgono solo per v4; la banda NIR vale per entrambi).",
    },
    "mask.v5_external_note": {
        "en": "Polymer API v5 does not support external mask files or rectangular mask regions (v4 only).",
        "it": "Polymer API v5 non supporta file maschera esterni o regioni rettangolari (solo v4).",
    },

    # -- new parameter labels & options
    "param.band_cloudmask.label": {
        "en": "Cloud mask NIR band (nm)",
        "it": "Banda NIR maschera nuvole (nm)",
    },
    "param.band_cloudmask.help": {
        "en": "Optional NIR wavelength in nm used for cloud masking; leave empty to use the sensor default.",
        "it": "Lunghezza d'onda NIR facoltativa in nm usata per la maschera nuvole; lascia vuoto per il predefinito del sensore.",
    },
    "param.firstguess_method.label": {
        "en": "First-guess initialization method",
        "it": "Metodo di inizializzazione (first guess)",
    },
    "param.firstguess_method.help": {
        "en": "Selects whether optimization starts from one (0) or two (1, default) initial points.",
        "it": "Seleziona se l'ottimizzazione parte da uno (0) o due (1, predefinito) punti iniziali.",
    },
    "firstguess.0": {
        "en": "Single initial point (method 0)",
        "it": "Singolo punto iniziale (metodo 0)",
    },
    "firstguess.1": {
        "en": "Two initial points (method 1, default)",
        "it": "Due punti iniziali (metodo 1, predefinito)",
    },

    # -- batch overall progress & ETA
    "batch.progress_counts": {
        "en": "{done} / {total} tasks completed · {active} running · {queued} queued",
        "it": "{done} / {total} task completati · {active} in corso · {queued} in coda",
    },
    "batch.eta_total": {
        "en": "Total remaining: ~{t}",
        "it": "Tempo residuo totale: ~{t}",
    },
    "batch.eta_calculating": {
        "en": "Estimating remaining time...",
        "it": "Calcolo tempo residuo...",
    },
    "run.eta_task": {"en": "Task ETA: ~{t}", "it": "Stima task: ~{t}"},
    "run.eta_task_est": {"en": "Task ETA (est.): ~{t}", "it": "Stima task (media): ~{t}"},
    "run.elapsed_fmt": {"en": "Elapsed: {t}", "it": "Trascorso: {t}"},

    # -- shutdown / quit Polymer & Docker
    "shutdown.btn": {
        "en": "Quit Polymer",
        "it": "Chiudi Polymer",
    },
    "shutdown.title": {
        "en": "Quit Polymer",
        "it": "Chiudi Polymer",
    },
    "shutdown.desc": {
        "en": "This will stop the Polymer Docker container, close the launcher script, and close this web page.",
        "it": "Verranno arrestati il container Docker di Polymer, lo script iniziale e questa pagina web.",
    },
    "shutdown.active_jobs_warn": {
        "en": "Warning: {n} task(s) are currently running or queued and will be stopped.",
        "it": "Attenzione: {n} task risultano ancora in corso o in coda e verranno interrotti.",
    },
    "shutdown.ask_docker_desktop": {
        "en": "Also quit Docker Desktop on this computer",
        "it": "Chiudi anche l'applicazione Docker Desktop sul computer",
    },
    "shutdown.ask_docker_desktop_hint": {
        "en": "Recommended if you are not using other Docker containers, to free up RAM and CPU.",
        "it": "Consigliato se non usi altri container Docker, per liberare RAM e CPU.",
    },
    "shutdown.confirm": {
        "en": "Shut down",
        "it": "Spegni tutto",
    },
    "shutdown.cancel": {
        "en": "Cancel",
        "it": "Annulla",
    },
    "shutdown.working": {
        "en": "Shutting down...",
        "it": "Arresto in corso...",
    },
    "shutdown.done_title": {
        "en": "Polymer has been shut down",
        "it": "Polymer è stato arrestato",
    },
    "shutdown.done_desc": {
        "en": "The Docker container and launcher script are stopping. You can close this browser tab.",
        "it": "Il container Docker e lo script iniziale si stanno chiudendo. Ora puoi chiudere questa scheda del browser.",
    },
    "shutdown.done_desc_desktop": {
        "en": "The Docker container, Docker Desktop, and launcher script are closing. You can close this browser tab.",
        "it": "Il container Docker, Docker Desktop e lo script iniziale si stanno chiudendo. Ora puoi chiudere questa scheda del browser.",
    },
    "shutdown.close_tab": {
        "en": "Close this page",
        "it": "Chiudi questa pagina",
    },
    "shutdown.error": {
        "en": "Could not reach the server to shut down: {err}",
        "it": "Impossibile contattare il server per l'arresto: {err}",
    },

    # -- results flags & export
    "results.preview_mode": {"en": "Preview mode", "it": "Modalità anteprima"},
    "results.mode_var": {"en": "RGB / variable map", "it": "RGB / mappa variabile"},
    "results.mode_flags": {"en": "Quality flags / masks", "it": "Flag qualità / maschere"},
    "results.flag_label": {"en": "Quality flag", "it": "Flag di qualità"},
    "results.flag_summary": {"en": "Summary (water / land / cloud / external)", "it": "Riepilogo (acqua / terra / nuvole / esterna)"},
    "results.download_png": {"en": "Save preview PNG", "it": "Salva anteprima PNG"},
    "results.export_geotiff": {"en": "Export GeoTIFF", "it": "Esporta GeoTIFF"},

    # -- processing profiles
    "profiles.title": {"en": "Saved configuration profiles", "it": "Profili di configurazione salvati"},
    "profiles.hint": {
        "en": "Save and reuse your sensor, mask, and parameter presets.",
        "it": "Salva e riutilizza le tue impostazioni di sensore, maschere e parametri.",
    },
    "profiles.pick": {"en": "Saved profile", "it": "Profilo salvato"},
    "profiles.none": {"en": "Select a profile...", "it": "Seleziona un profilo..."},
    "profiles.load": {"en": "Load", "it": "Carica"},
    "profiles.delete": {"en": "Delete", "it": "Elimina"},
    "profiles.name_ph": {"en": "New profile name (e.g. OLCI-coast)", "it": "Nome nuovo profilo (es. OLCI-costa)"},
    "profiles.save": {"en": "Save profile", "it": "Salva profilo"},
    "profiles.saved": {"en": "Saved profile '{name}'.", "it": "Profilo '{name}' salvato."},
    "profiles.loaded": {"en": "Loaded profile '{name}'.", "it": "Profilo '{name}' caricato."},
    "profiles.deleted": {"en": "Deleted profile '{name}'.", "it": "Profilo '{name}' eliminato."},

    # -- interactive preflight
    "preflight.btn": {"en": "Check configuration", "it": "Verifica configurazione"},
    "preflight.checking": {"en": "Checking...", "it": "Verifica in corso..."},
    "preflight.ok_all": {
        "en": "All {n} selected job(s) passed pre-run checks.",
        "it": "Tutti i {n} job selezionati hanno superato i controlli pre-run.",
    },
    "preflight.has_errors": {
        "en": "Pre-run check found issues to fix before running.",
        "it": "La verifica pre-run ha rilevato problemi da risolvere prima dell'avvio.",
    },
    "preflight.has_warnings": {
        "en": "Pre-run check passed with warnings.",
        "it": "Verifica pre-run superata con avvisi.",
    },
    "preflight.auxdata_bad": {
        "en": "Auxiliary static data is missing or incomplete ({problems}).",
        "it": "I dati ausiliari statici sono mancanti o incompleti ({problems}).",
    },

    # -- history actions & filter
    "history.col.actions": {"en": "actions", "it": "azioni"},
    "history.load_cfg": {"en": "Load into form", "it": "Carica nel form"},
    "history.loaded_notice": {
        "en": "Loaded settings from run {id}.",
        "it": "Impostazioni caricate dal run {id}.",
    },
    "history.load_missing": {
        "en": "Saved config for this older run is no longer available.",
        "it": "La configurazione salvata per questo run meno recente non è più disponibile.",
    },
    "history.search_ph": {"en": "Filter by product, sensor, result...", "it": "Filtra per prodotto, sensore, esito..."},

    # -- maintenance & diagnostics
    "maint.title": {"en": "Maintenance & diagnostics", "it": "Manutenzione e diagnostica"},
    "maint.hint": {
        "en": "Clean temporary caches/logs safely (credentials and active runs are never touched) or export a diagnostic bundle for troubleshooting.",
        "it": "Pulisci in sicurezza cache e log temporanei (credenziali e run attivi non vengono mai toccati) oppure scarica un pacchetto diagnostico.",
    },
    "maint.ancillary": {"en": "Meteo cache (data/ancillary)", "it": "Cache meteo (data/ancillary)"},
    "maint.gsw_cache": {"en": "GSW water tiles (data/auxdata/gsw)", "it": "Tile GSW (data/auxdata/gsw)"},
    "maint.run_logs": {"en": "Finished job logs & configs (_run)", "it": "Log e config job terminati (_run)"},
    "maint.files_mb": {"en": "{mb:.2f} MB ({n} files)", "it": "{mb:.2f} MB ({n} file)"},
    "maint.cleanup_btn": {"en": "Clean selected caches", "it": "Pulisci cache selezionate"},
    "maint.cleaned": {
        "en": "Removed {n} file(s), freed {mb:.2f} MB.",
        "it": "Rimossi {n} file, liberati {mb:.2f} MB.",
    },
    "maint.diag_btn": {"en": "Download diagnostic bundle (.zip)", "it": "Scarica pacchetto diagnostico (.zip)"},
    "maint.diag_hint": {
        "en": "Includes setup status, recent job configs and logs. Credentials (.netrc / .cdsapirc) are never included.",
        "it": "Include stato setup, config e log recenti. Le credenziali (.netrc / .cdsapirc) non sono mai incluse.",
    },

    # -- metrics & absorption options
    "metrics.W_dR2_norm": {
        "en": "W_dR2_norm — Normalized weighted squared residual (default)",
        "it": "W_dR2_norm — Residuo quadratico pesato normalizzato (predefinito)",
    },
    "metrics.W_absdR": {
        "en": "W_absdR — Weighted absolute residual",
        "it": "W_absdR — Residuo assoluto pesato",
    },
    "metrics.W_absdR_norm": {
        "en": "W_absdR_norm — Normalized weighted absolute residual",
        "it": "W_absdR_norm — Residuo assoluto pesato normalizzato",
    },
    "metrics.W_absdR_Rprime": {
        "en": "W_absdR_Rprime — Weighted abs residual on R'",
        "it": "W_absdR_Rprime — Residuo assoluto pesato su R'",
    },
    "metrics.W_absdR2_Rprime2": {
        "en": "W_absdR2_Rprime2 — Weighted squared abs residual on R'",
        "it": "W_absdR2_Rprime2 — Residuo quadratico pesato su R'",
    },
    "metrics.W_dR2_Rprime_noglint2": {
        "en": "W_dR2_Rprime_noglint2 — Squared residual on R'_noglint",
        "it": "W_dR2_Rprime_noglint2 — Residuo quadratico su R'_noglint",
    },
    "metrics.W_dR2_Rprime_noglint2_norm": {
        "en": "W_dR2_Rprime_noglint2_norm — Normalized squared residual on R'_noglint",
        "it": "W_dR2_Rprime_noglint2_norm — Residuo quadratico normalizzato su R'_noglint",
    },
    "metrics.polymer_3_5": {
        "en": "polymer_3_5 — Classic Polymer v3.5 metric",
        "it": "polymer_3_5 — Metrica classica Polymer v3.5",
    },
    "absorption.bricaud98_aphy": {
        "en": "bricaud98_aphy — Bricaud 1998 phytoplankton absorption (default)",
        "it": "bricaud98_aphy — Assorbimento fitoplancton Bricaud 1998 (predefinito)",
    },
    "absorption.bricaud95_aphy": {
        "en": "bricaud95_aphy — Bricaud 1995 phytoplankton absorption",
        "it": "bricaud95_aphy — Assorbimento fitoplancton Bricaud 1995",
    },
    "absorption.matsuoka": {
        "en": "matsuoka — Matsuoka absorption model",
        "it": "matsuoka — Modello di assorbimento Matsuoka",
    },

    # -- Polymer v4 output & datasets parameters
    "param.v4_dataset_preset.label": {
        "en": "v4 output datasets preset",
        "it": "Preset dataset di output v4",
    },
    "param.v4_dataset_preset.help": {
        "en": "Select which Level-2 variable sets are written by Polymer v4. Ignored if explicit 'datasets' JSON is provided.",
        "it": "Sceglie quali insiemi di variabili Level-2 scrivere in Polymer v4. Ignorato se si fornisce il JSON esplicito 'datasets'.",
    },
    "v4_datasets.default": {
        "en": "default — Standard Level-2 variables (Rw, logchl, bitmask, Rnir...)",
        "it": "default — Variabili Level-2 standard (Rw, logchl, bitmask, Rnir...)",
    },
    "v4_datasets.default+analysis": {
        "en": "default+analysis — Default + analysis diagnostics (SPM, fa, eps, niters, chi2...)",
        "it": "default+analysis — Default + diagnostica di analisi (SPM, fa, eps, niters, chi2...)",
    },
    "v4_datasets.default+ancillary": {
        "en": "default+ancillary — Default + meteo ancillary datasets (ozone, pressure, wind...)",
        "it": "default+ancillary — Default + dataset meteo ausiliari (ozono, pressione, vento...)",
    },
    "v4_datasets.default+analysis+ancillary": {
        "en": "default+analysis+ancillary — Default + analysis + ancillary",
        "it": "default+analysis+ancillary — Default + analisi + ausiliari",
    },
    "v4_datasets.all": {
        "en": "all — All datasets (default + analysis + ancillary + uncertainties)",
        "it": "all — Tutti i dataset (default + analisi + ausiliari + incertezze)",
    },
    "param.datasets.label": {
        "en": "Custom datasets list (JSON)",
        "it": "Lista dataset personalizzata (JSON)",
    },
    "param.datasets.help": {
        "en": "Optional JSON list of exact Level-2 dataset names for Polymer v4 (overrides preset), e.g. [\"Rw443\", \"Rw560\", \"logchl\", \"bitmask\"].",
        "it": "Lista JSON opzionale dei nomi esatti dei dataset Level-2 per Polymer v4 (sovrascrive il preset), es. [\"Rw443\", \"Rw560\", \"logchl\", \"bitmask\"].",
    },
    "param.compress.label": {
        "en": "Compress Level-2 output",
        "it": "Comprimi file di output Level-2",
    },
    "param.compress.help": {
        "en": "Enable zlib/deflate compression in Level2 NetCDF4/HDF4 output (default: enabled).",
        "it": "Abilita la compressione zlib/deflate nell'output Level2 NetCDF4/HDF4 (predefinito: attivo).",
    },

    # -- UI chrome & preflight controls
    "sidebar.disk": {"en": "Disk", "it": "Disco"},
    "topbar.jobs_active": {
        "en": "{n} active ({pct}%)",
        "it": "{n} attivi ({pct}%)",
    },
    "topbar.jobs_active_queued": {
        "en": "{n} active · {q} queued ({pct}%)",
        "it": "{n} attivi · {q} in coda ({pct}%)",
    },
    "preflight.badge_ok": {"en": "Preflight OK", "it": "Verifica OK"},
    "preflight.badge_err": {"en": "Preflight", "it": "Verifica"},
    "preflight.dismiss": {"en": "Dismiss", "it": "Chiudi"},

    # -- Beta web interface (static/beta/app.js, served at /beta)
    "beta.nav.label": {"en": "Main navigation", "it": "Navigazione principale"},
    "beta.nav.overview": {"en": "Overview", "it": "Panoramica"},
    "beta.nav.setup": {"en": "Setup", "it": "Preparazione"},
    "beta.nav.run": {"en": "New correction", "it": "Nuova correzione"},
    "beta.nav.activity": {"en": "Activity", "it": "Attività"},
    "beta.nav.results": {"en": "Results", "it": "Risultati"},
    "beta.nav.guide": {"en": "Guide", "it": "Guida"},
    "beta.nav.classic": {"en": "Switch to the classic interface", "it": "Passa all'interfaccia classica"},
    "beta.nav.credits": {
        "en": "Fork of [Polymer](https://github.com/hygeos/polymer) by HYGEOS · Docker & UI by Francesco Tarini ([@frabolla](https://github.com/frabolla))",
        "it": "Fork di [Polymer](https://github.com/hygeos/polymer) di HYGEOS · Docker e UI di Francesco Tarini ([@frabolla](https://github.com/frabolla))",
    },
    "beta.theme.auto": {"en": "Theme: automatic (click to change)", "it": "Tema: automatico (clic per cambiare)"},
    "beta.theme.light": {"en": "Theme: light (click to change)", "it": "Tema: chiaro (clic per cambiare)"},
    "beta.theme.dark": {"en": "Theme: dark (click to change)", "it": "Tema: scuro (clic per cambiare)"},

    "beta.page.overview_sub": {"en": "Where you are and what to do next", "it": "Dove sei e cosa fare dopo"},
    "beta.page.setup_sub": {"en": "One-time preparation: reference data, meteo accounts, folders", "it": "Preparazione una tantum: dati di riferimento, account meteo, cartelle"},
    "beta.page.run_sub": {"en": "Configure and launch an atmospheric correction in five steps", "it": "Configura e avvia una correzione atmosferica in cinque passi"},
    "beta.page.activity_sub": {"en": "Live progress of running jobs and the history of past runs", "it": "Avanzamento in tempo reale dei job e storico delle elaborazioni"},
    "beta.page.results_sub": {"en": "Browse, preview and export the corrected Level-2 files", "it": "Sfoglia, visualizza ed esporta i file Level-2 corretti"},
    "beta.page.guide_sub": {"en": "How the workflow fits together", "it": "Come funziona il flusso di lavoro"},

    "beta.status.ready": {"en": "Ready", "it": "Pronto"},
    "beta.status.todo": {"en": "To do", "it": "Da fare"},
    "beta.status.locked": {"en": "Needs setup", "it": "Serve la preparazione"},
    "beta.status.required": {"en": "Required", "it": "Obbligatorio"},

    "beta.ov.title": {"en": "Atmospheric correction for water remote sensing", "it": "Correzione atmosferica per il telerilevamento delle acque"},
    "beta.ov.lead": {
        "en": "Prepare once, configure a correction in five guided steps, then review and export the results. Everything runs locally in Docker.",
        "it": "Prepara una volta, configura una correzione in cinque passi guidati, poi controlla ed esporta i risultati. Tutto gira in locale in Docker.",
    },
    "beta.ov.inputs_found": {"en": "{n} scene(s) available", "it": "{n} scene disponibili"},
    "beta.ov.outputs_found": {"en": "{n} file(s)", "it": "{n} file"},
    "beta.ov.readiness": {"en": "Readiness", "it": "Stato di preparazione"},
    "beta.ov.readiness_sub": {"en": "What Polymer needs before it can process", "it": "Cosa serve a Polymer prima di poter elaborare"},
    "beta.ov.activity": {"en": "Activity", "it": "Attività"},
    "beta.ov.open_activity": {"en": "Open activity", "it": "Apri attività"},
    "beta.ov.recent": {"en": "Latest results", "it": "Ultimi risultati"},
    "beta.ov.all_results": {"en": "All results", "it": "Tutti i risultati"},
    "beta.ov.no_results": {"en": "No corrected files yet.", "it": "Ancora nessun file corretto."},

    "beta.flow.setup_title": {"en": "Prepare", "it": "Prepara"},
    "beta.flow.setup_desc": {
        "en": "Download the reference tables, add a meteo account and check the folders. Done once.",
        "it": "Scarica le tabelle di riferimento, aggiungi un account meteo e controlla le cartelle. Si fa una volta.",
    },
    "beta.flow.setup_go": {"en": "Complete setup", "it": "Completa la preparazione"},
    "beta.flow.setup_review": {"en": "Review setup", "it": "Rivedi la preparazione"},
    "beta.flow.run_title": {"en": "Correct", "it": "Correggi"},
    "beta.flow.run_desc": {
        "en": "Pick the scenes, choose sensor and meteo data, adjust masks, then check and launch.",
        "it": "Scegli le scene, il sensore e i dati meteo, regola le maschere, poi verifica e avvia.",
    },
    "beta.flow.run_go": {"en": "Start a new correction", "it": "Avvia una nuova correzione"},
    "beta.flow.run_resume": {"en": "Resume ({n} selected)", "it": "Riprendi ({n} selezionate)"},
    "beta.flow.results_title": {"en": "Review", "it": "Controlla"},
    "beta.flow.results_desc": {
        "en": "Preview reflectance and quality flags, download NetCDF/HDF or export GeoTIFF.",
        "it": "Visualizza riflettanza e flag di qualità, scarica NetCDF/HDF o esporta in GeoTIFF.",
    },
    "beta.flow.results_go": {"en": "Open results", "it": "Apri i risultati"},

    "beta.check.aux_hint": {"en": "About 1 GB, downloaded once from the Setup page.", "it": "Circa 1 GB, da scaricare una volta dalla pagina Preparazione."},
    "beta.check.meteo": {"en": "Meteorological data account", "it": "Account per i dati meteorologici"},
    "beta.check.meteo_hint": {"en": "Add NASA Earthdata or Copernicus CDS, or continue with climatologies.", "it": "Aggiungi NASA Earthdata o Copernicus CDS, oppure prosegui con le climatologie."},
    "beta.check.meteo_skipped": {"en": "Skipped: built-in climatologies will be used.", "it": "Saltato: verranno usate le climatologie incorporate."},
    "beta.check.inputs": {"en": "Level-1 scenes in the input folder: {n}", "it": "Scene Level-1 nella cartella di input: {n}"},
    "beta.check.inputs_hint": {"en": "Copy products into the input folder or upload them in step 1.", "it": "Copia i prodotti nella cartella di input o caricali al passo 1."},

    "beta.setup.step_aux": {"en": "Reference data", "it": "Dati di riferimento"},
    "beta.setup.step_meteo": {"en": "Meteo accounts", "it": "Account meteo"},
    "beta.setup.step_folders": {"en": "Folders", "it": "Cartelle"},
    "beta.setup.aux_sub": {"en": "Lookup tables used by every correction (about 1 GB).", "it": "Tabelle di lookup usate da ogni correzione (circa 1 GB)."},
    "beta.setup.skipped_note": {
        "en": "Meteo accounts skipped: corrections will use built-in climatologies unless you add an account here.",
        "it": "Account meteo saltati: le correzioni useranno le climatologie incorporate finché non aggiungi un account qui.",
    },

    "beta.step.scenes": {"en": "Scenes", "it": "Scene"},
    "beta.step.essentials": {"en": "Sensor & meteo", "it": "Sensore e meteo"},
    "beta.step.masks": {"en": "Masks", "it": "Maschere"},
    "beta.step.tuning": {"en": "Fine-tuning", "it": "Regolazioni"},
    "beta.step.review": {"en": "Check & launch", "it": "Verifica e avvio"},
    "beta.step.scenes_hint": {"en": "What to process", "it": "Cosa elaborare"},
    "beta.step.essentials_hint": {"en": "How to process", "it": "Come elaborare"},
    "beta.step.masks_hint": {"en": "Which pixels", "it": "Quali pixel"},
    "beta.step.tuning_hint": {"en": "Expert parameters", "it": "Parametri esperti"},
    "beta.step.review_hint": {"en": "Run it", "it": "Avvia"},
    "beta.step.optional": {"en": "Optional", "it": "Facoltativo"},

    "beta.run.locked_title": {"en": "Finish the setup first", "it": "Completa prima la preparazione"},
    "beta.run.next": {"en": "Next: {step}", "it": "Avanti: {step}"},
    "beta.run.launch": {"en": "Launch correction ({n})", "it": "Avvia correzione ({n})"},
    "beta.run.launched": {"en": "{n} job(s) added to the queue.", "it": "{n} job aggiunti alla coda."},
    "beta.run.reset": {"en": "Reset form", "it": "Azzera modulo"},
    "beta.run.reset_done": {"en": "Form reset to the default settings.", "it": "Modulo riportato alle impostazioni predefinite."},

    "beta.sum.title": {"en": "Summary", "it": "Riepilogo"},
    "beta.sum.ready": {"en": "Ready", "it": "Pronto"},
    "beta.sum.issues": {"en": "{n} to fix", "it": "{n} da sistemare"},
    "beta.sum.scenes": {"en": "Scenes", "it": "Scene"},
    "beta.sum.auto": {"en": "auto", "it": "auto"},
    "beta.sum.meteo": {"en": "Meteo data", "it": "Dati meteo"},
    "beta.sum.not_chosen": {"en": "not chosen", "it": "non scelto"},
    "beta.sum.land": {"en": "Land", "it": "Terra"},
    "beta.sum.clouds": {"en": "Cloud mask", "it": "Maschera nubi"},
    "beta.sum.on": {"en": "on", "it": "attiva"},
    "beta.sum.off": {"en": "off", "it": "disattiva"},
    "beta.sum.ext_mask": {"en": "External mask", "it": "Maschera esterna"},
    "beta.sum.regions": {"en": "Regions", "it": "Regioni"},
    "beta.sum.params": {"en": "Parameters", "it": "Parametri"},
    "beta.sum.defaults": {"en": "defaults", "it": "predefiniti"},
    "beta.sum.modified": {"en": "{n} modified", "it": "{n} modificati"},
    "beta.sum.custom": {"en": "custom", "it": "personalizzato"},
    "beta.sum.serial": {"en": "serial", "it": "seriale"},
    "beta.sum.parallel": {"en": "parallel", "it": "parallelo"},

    "beta.issue.no_scenes": {"en": "Select at least one scene to process.", "it": "Seleziona almeno una scena da elaborare."},

    "beta.scenes.title": {"en": "Scenes in the input folder", "it": "Scene nella cartella di input"},
    "beta.scenes.sub": {"en": "Tick one scene, or several for a batch. The sensor is detected from the file name.", "it": "Spunta una scena, o più scene per un batch. Il sensore viene riconosciuto dal nome del file."},
    "beta.scenes.filter_ph": {"en": "Filter by name or sensor…", "it": "Filtra per nome o sensore…"},
    "beta.scenes.no_match": {"en": "Nothing matches the filter.", "it": "Nessun elemento corrisponde al filtro."},
    "beta.scenes.unknown": {"en": "sensor?", "it": "sensore?"},
    "beta.scenes.empty_title": {"en": "The input folder is empty", "it": "La cartella di input è vuota"},

    "beta.ess.chain_title": {"en": "Sensor & processing chain", "it": "Sensore e catena di elaborazione"},
    "beta.ess.chain_sub": {"en": "Leave both on automatic unless the sensor is not detected.", "it": "Lascia entrambi su automatico a meno che il sensore non venga riconosciuto."},
    "beta.ess.sensor_auto": {"en": "Automatic (from file name)", "it": "Automatico (dal nome del file)"},
    "beta.ess.sensor_auto_help": {"en": "Detected for the current selection: {sensor}", "it": "Riconosciuto per la selezione attuale: {sensor}"},
    "beta.ess.sensor_fixed_help": {"en": "Forced for every selected scene (per-scene overrides are in Fine-tuning).", "it": "Forzato per tutte le scene selezionate (le eccezioni per scena sono in Regolazioni)."},
    "beta.ess.account_ok": {"en": "Account saved in Setup", "it": "Account salvato in Preparazione"},
    "beta.ess.account_missing": {"en": "Needs an account — add it in Setup", "it": "Serve un account — aggiungilo in Preparazione"},
    "beta.ess.anc_ECMWFT": {"en": "Sentinel-2 MSI only, read from the product metadata", "it": "Solo Sentinel-2 MSI, letto dai metadati del prodotto"},
    "beta.ess.anc_none": {"en": "No download; not available for PRISMA", "it": "Nessun download; non disponibile per PRISMA"},
    "beta.ess.output_title": {"en": "Algorithm preset & output name", "it": "Preset dell'algoritmo e nome dell'output"},
    "beta.ess.output_sub": {"en": "Presets fill the expert parameters with curated values.", "it": "I preset compilano i parametri esperti con valori consigliati."},
    "beta.ess.outname_ph": {"en": "automatic", "it": "automatico"},
    "beta.ess.outname_batch": {"en": "Several scenes selected: names are automatic (set them per scene in Fine-tuning).", "it": "Più scene selezionate: i nomi sono automatici (impostali per scena in Regolazioni)."},

    "beta.mask.land_mask": {"en": "Land is flagged and left uncorrected", "it": "La terra viene marcata e non corretta"},
    "beta.mask.land_process": {"en": "Every pixel is corrected, land included", "it": "Ogni pixel viene corretto, terra inclusa"},
    "beta.mask.land_gsw": {"en": "Water/land from the Global Surface Water dataset", "it": "Acqua/terra dal dataset Global Surface Water"},
    "beta.mask.manage_files": {"en": "Manage uploaded mask files ({n})", "it": "Gestisci i file maschera caricati ({n})"},
    "beta.mask.no_regions": {"en": "No regions: the whole scene is processed.", "it": "Nessuna regione: viene elaborata l'intera scena."},
    "beta.mask.bitmask_sub": {"en": "Which Level-2 flags make a pixel invalid (skipped) or rejected. Defaults suit most cases.", "it": "Quali flag Level-2 rendono un pixel non valido (saltato) o scartato. I valori predefiniti vanno bene nella maggior parte dei casi."},

    "beta.tune.intro": {"en": "Everything on this page is optional: Polymer's defaults are used unless you change something. Modified values are marked with a dot and can be reset one by one.", "it": "Tutto in questa pagina è facoltativo: Polymer usa i valori predefiniti finché non cambi qualcosa. I valori modificati sono segnati da un punto e si possono ripristinare uno per uno."},
    "beta.tune.crop_sub": {"en": "CPU cores per job and an optional pixel window (rows / columns).", "it": "Core CPU per job e una finestra di pixel facoltativa (righe / colonne)."},
    "beta.tune.groups_title": {"en": "Algorithm parameters", "it": "Parametri dell'algoritmo"},
    "beta.tune.groups_sub": {"en": "Grouped as in polymer/params.py. Groups with changes open automatically.", "it": "Raggruppati come in polymer/params.py. I gruppi con modifiche si aprono da soli."},
    "beta.tune.applies": {"en": "used with {api}", "it": "usato con {api}"},
    "beta.tune.not_applies": {"en": "{api} only", "it": "solo {api}"},
    "beta.tune.reset_param": {"en": "Reset to default", "it": "Ripristina il predefinito"},
    "beta.ov_inherit": {"en": "same as above", "it": "come sopra"},

    "beta.review.jobs_title": {"en": "What will run", "it": "Cosa verrà eseguito"},
    "beta.review.jobs_sub": {"en": "{n} job(s), one per scene, with the effective settings.", "it": "{n} job, uno per scena, con le impostazioni effettive."},
    "beta.review.check_title": {"en": "Pre-run check", "it": "Verifica prima dell'avvio"},
    "beta.review.check_sub": {"en": "Opens each product and checks sensor, files, masks and disk space without processing.", "it": "Apre ogni prodotto e controlla sensore, file, maschere e spazio su disco senza elaborare."},
    "beta.review.recheck": {"en": "Check again", "it": "Verifica di nuovo"},
    "beta.review.not_checked": {"en": "Not checked yet.", "it": "Non ancora verificato."},
    "beta.review.blockers": {"en": "Fix these before launching:", "it": "Sistema questi punti prima dell'avvio:"},

    "beta.act.live": {"en": "Live", "it": "In corso"},
    "beta.act.idle_body": {"en": "When you launch a correction its progress appears here. You can close the browser: jobs keep running in the container.", "it": "Quando avvii una correzione l'avanzamento compare qui. Puoi chiudere il browser: i job continuano nel container."},
    "beta.act.open_results": {"en": "Open results", "it": "Apri i risultati"},
    "beta.act.preview": {"en": "Preview", "it": "Anteprima"},

    "beta.res.empty_title": {"en": "No results yet", "it": "Ancora nessun risultato"},
    "beta.res.filter_ph": {"en": "Filter files…", "it": "Filtra i file…"},

    "beta.profiles.button": {"en": "Profiles", "it": "Profili"},
    "beta.profiles.hint": {"en": "A profile stores sensor, meteo, masks and parameters (not the scene selection). Profiles are shared with the classic interface.", "it": "Un profilo memorizza sensore, meteo, maschere e parametri (non la selezione delle scene). I profili sono condivisi con l'interfaccia classica."},
    "beta.profiles.empty": {"en": "No saved profiles yet.", "it": "Ancora nessun profilo salvato."},
    "beta.profiles.overwrite": {"en": "Overwrite with the current settings", "it": "Sovrascrivi con le impostazioni attuali"},

    "beta.confirm.aux_cancel": {"en": "Stop the auxiliary-data download? You can start it again later.", "it": "Interrompere il download dei dati ausiliari? Potrai riavviarlo più tardi."},
    "beta.confirm.remove_creds": {"en": "Remove the saved {name} credentials from data/config?", "it": "Rimuovere le credenziali {name} salvate in data/config?"},
    "beta.confirm.cleanup": {"en": "Delete the selected cache files? Credentials and running jobs are never touched.", "it": "Eliminare i file di cache selezionati? Credenziali e job in corso non vengono mai toccati."},
    "beta.confirm.delete_mask": {"en": "Delete the mask file '{name}' from data/auxdata/masks?", "it": "Eliminare il file maschera '{name}' da data/auxdata/masks?"},
    "beta.confirm.delete_profile": {"en": "Delete the profile '{name}'?", "it": "Eliminare il profilo '{name}'?"},
    "beta.confirm.overwrite_profile": {"en": "Replace the profile '{name}' with the current settings?", "it": "Sostituire il profilo '{name}' con le impostazioni attuali?"},
    "beta.confirm.reset_form": {"en": "Clear the scene selection and restore every setting to its default?", "it": "Svuotare la selezione delle scene e riportare ogni impostazione al valore predefinito?"},
    "beta.confirm.cancel_all": {"en": "Stop all {n} running or queued job(s)?", "it": "Fermare tutti i {n} job in corso o in coda?"},

    "beta.err.network": {"en": "Network error — is Polymer still running?", "it": "Errore di rete — Polymer è ancora in esecuzione?"},

    "beta.guide.flow_title": {"en": "The workflow at a glance", "it": "Il flusso di lavoro in breve"},
    "beta.guide.flow_sub": {"en": "The left menu follows the same order.", "it": "Il menu a sinistra segue lo stesso ordine."},
    "beta.guide.setup_title": {"en": "Setup (once)", "it": "Preparazione (una volta)"},
    "beta.guide.setup_body": {"en": "Download the reference data, save a NASA Earthdata or Copernicus CDS account, check the input/output folders.", "it": "Scarica i dati di riferimento, salva un account NASA Earthdata o Copernicus CDS, controlla le cartelle di input/output."},
    "beta.guide.scenes_title": {"en": "Scenes", "it": "Scene"},
    "beta.guide.scenes_body": {"en": "Select one or more Level-1 products found in the input folder, or upload them.", "it": "Seleziona uno o più prodotti Level-1 presenti nella cartella di input, o caricali."},
    "beta.guide.essentials_title": {"en": "Sensor & meteo", "it": "Sensore e meteo"},
    "beta.guide.essentials_body": {"en": "Confirm the sensor and processing chain, pick the meteorological data source and the output format.", "it": "Conferma sensore e catena di elaborazione, scegli la fonte dei dati meteorologici e il formato di output."},
    "beta.guide.masks_title": {"en": "Masks", "it": "Maschere"},
    "beta.guide.masks_body": {"en": "Decide how land and clouds are handled, optionally add an external mask or pixel regions.", "it": "Decidi come trattare terra e nubi, aggiungi se vuoi una maschera esterna o regioni di pixel."},
    "beta.guide.tuning_title": {"en": "Fine-tuning (optional)", "it": "Regolazioni (facoltative)"},
    "beta.guide.tuning_body": {"en": "CPU cores, cropping, expert Polymer parameters and per-scene overrides.", "it": "Core CPU, ritaglio, parametri esperti di Polymer ed eccezioni per singola scena."},
    "beta.guide.review_title": {"en": "Check & launch", "it": "Verifica e avvio"},
    "beta.guide.review_body": {"en": "See exactly what will run, let the pre-run check open each product, choose serial or parallel, launch.", "it": "Guarda esattamente cosa verrà eseguito, lascia che la verifica apra ogni prodotto, scegli seriale o parallelo, avvia."},
    "beta.guide.activity_title": {"en": "Activity", "it": "Attività"},
    "beta.guide.activity_body": {"en": "Follow progress and logs live, cancel jobs, re-run failures, reload any past configuration from History.", "it": "Segui avanzamento e log in tempo reale, annulla job, rilancia gli errori, ricarica qualsiasi configurazione passata dallo Storico."},
    "beta.guide.results_title": {"en": "Results", "it": "Risultati"},
    "beta.guide.results_body": {"en": "Preview reflectance or quality flags, download the Level-2 file or export a GeoTIFF.", "it": "Visualizza riflettanza o flag di qualità, scarica il file Level-2 o esporta un GeoTIFF."},
    "beta.guide.beta_title": {"en": "About this beta interface", "it": "Informazioni su questa interfaccia beta"},
    "beta.guide.beta_body": {
        "en": "This is a **beta** redesign of the web interface. It uses the same engine, folders, queue, history and profiles as the classic interface, so you can switch back and forth at any time. Choose which one the launcher opens from its menu (**u** key) or with `start-polymer.command ui beta` / `ui classic`.",
        "it": "Questa è una riprogettazione **beta** dell'interfaccia web. Usa lo stesso motore, cartelle, coda, storico e profili dell'interfaccia classica, quindi puoi passare dall'una all'altra in qualsiasi momento. Scegli quale apre il launcher dal suo menu (tasto **u**) o con `start-polymer.command ui beta` / `ui classic`.",
    },
    "beta.licence.steps": {
        "en": "1. Accept the terms below (once).\n2. **Setup**: download the reference data (~1 GB) and add a meteo account.\n3. **New correction**: pick the scenes, check the settings, launch.\n4. **Results**: preview and download the corrected files.",
        "it": "1. Accetta i termini qui sotto (una volta).\n2. **Preparazione**: scarica i dati di riferimento (~1 GB) e aggiungi un account meteo.\n3. **Nuova correzione**: scegli le scene, controlla le impostazioni, avvia.\n4. **Risultati**: visualizza e scarica i file corretti.",
    },
    "beta.classic_link": {"en": "Try the new beta interface", "it": "Prova la nuova interfaccia beta"},
}
