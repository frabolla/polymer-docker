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

import functools
import os
from contextvars import ContextVar
from pathlib import Path

from error_strings import ERROR_STRINGS

LANGUAGES = {"en": "English", "it": "Italiano"}
DEFAULT_LANG = "en"

_LANG_FILE = Path(os.environ.get("HOME", "/data/config")) / ".polymer_lang"
_current = DEFAULT_LANG
_pinned: ContextVar[str | None] = ContextVar("polymer_lang", default=None)


def load_saved_lang() -> str:
    try:
        val = _LANG_FILE.read_text().strip()
        if val in LANGUAGES:
            return val
    except Exception:
        pass
    return DEFAULT_LANG


def save_lang(lang: str) -> bool:
    """Persist the chosen language; False if it could not be written."""
    if lang not in LANGUAGES:
        return False
    tmp = _LANG_FILE.with_name(_LANG_FILE.name + ".tmp")
    try:
        _LANG_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(lang, encoding="utf-8")
        tmp.replace(_LANG_FILE)
    except OSError:
        return False
    return True


def one_language(fn):
    """Run `fn` in the language current at its start, even if it is changed meanwhile."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        token = _pinned.set(get_lang())
        try:
            return fn(*args, **kwargs)
        finally:
            _pinned.reset(token)

    return wrapper


def set_lang(lang: str) -> None:
    global _current
    _current = lang if lang in LANGUAGES else DEFAULT_LANG


def get_lang() -> str:
    return _pinned.get() or _current


def get_bundle(lang: str | None = None) -> dict[str, str]:
    """Return the full translation dictionary for `lang` (or the current language)."""
    lg = lang if lang in LANGUAGES else get_lang()
    return {k: v.get(lg) or v["en"] for k, v in _STRINGS.items()}


def t(key: str, **fmt) -> str:
    """Translate `key` into the current language, formatting with `fmt` if given."""
    entry = _STRINGS.get(key)
    if entry is None:
        return key
    text = entry.get(get_lang()) or entry.get("en") or key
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
    "check.saved_short": {"en": "saved", "it": "salvata"},
    "sidebar.language": {"en": "Language", "it": "Lingua"},
    "sidebar.expand": {"en": "Show sidebar", "it": "Mostra barra laterale"},
    "sidebar.version": {"en": "Version {v}", "it": "Versione {v}"},
    "sidebar.versions": {"en": "Polymer-GUI {gui} · Polymer {core}", "it": "Polymer-GUI {gui} · Polymer {core}"},
    "tab.history": {"en": "History", "it": "Cronologia"},

    # -- running job panel
    "run.title": {"en": "Processing in progress", "it": "Elaborazione in corso"},
    "run.batch_pos": {
        "en": "Job {i} of {n} — {q} queued",
        "it": "Job {i} di {n} — {q} in coda",
    },
    "run.blocks": {"en": "{d} / {n} blocks", "it": "{d} / {n} blocchi"},
    "run.blocks_nototal": {"en": "{d} blocks processed", "it": "{d} blocchi elaborati"},
    "run.log": {"en": "Show detailed log", "it": "Mostra log dettagliato"},
    "run.view_log": {"en": "View log", "it": "Vedi log"},
    "run.log_modal_title": {"en": "Task log", "it": "Log del task"},
    "run.log_empty": {
        "en": "No log output available for this task.",
        "it": "Nessun output di log disponibile per questo task.",
    },
    "run.log_copy": {"en": "Copy log", "it": "Copia log"},
    "run.log_copied": {"en": "Log copied to clipboard.", "it": "Log copiato negli appunti."},
    "ui.close": {"en": "Close", "it": "Chiudi"},
    "run.phase_reading": {
        "en": "Reading the input image…", "it": "Lettura dell'immagine di input…",
    },
    "run.meteo_queued": {
        "en": "Waiting in the Copernicus queue for {t}. The computation has not started yet.",
        "it": "In coda sul servizio Copernicus da {t}. Il calcolo non è ancora iniziato.",
    },
    "run.meteo_turn": {
        "en": "Waiting for its turn: Copernicus gets one meteo request at a time.",
        "it": "In attesa del proprio turno: a Copernicus si chiede il meteo di un'immagine alla volta.",
    },
    "exec.meteo_turn_note": {
        "en": "Parallel run with Copernicus: meteo data is requested for one image at a time, and the next one is "
              "requested only after the previous data has arrived (or that task has failed). The computations still "
              "run in parallel. NASA Earthdata has no such wait.",
        "it": "Analisi in parallelo con Copernicus: i dati meteo vengono chiesti per un'immagine alla volta, e la "
              "successiva si chiede solo dopo aver ricevuto quelli precedenti (o se quel task è fallito). I calcoli "
              "restano in parallelo. Con NASA Earthdata questa attesa non c'è.",
    },
    "process.ancillary_prefer_nasa": {
        "en": "Use NASA Earthdata if you can (free account, added on the Setup page): Copernicus is generally slow, "
              "and a request can wait in its queue for hours.",
        "it": "Se puoi, usa NASA Earthdata (account gratuito, da aggiungere in Preparazione): Copernicus è in genere "
              "lento e una richiesta può restare in coda per ore.",
    },
    "run.meteo_preparing": {
        "en": "Copernicus is preparing the meteo data ({t} since the request).",
        "it": "Copernicus sta preparando i dati meteo (richiesta inviata da {t}).",
    },
    "run.meteo_help": {
        "en": "The queue can last from a few seconds to some hours. The task stops with an error after {t} without data.",
        "it": "La coda può durare da pochi secondi ad alcune ore. Il task si ferma con un errore dopo {t} senza dati.",
    },
    "run.meteo_requests_link": {
        "en": "See your requests on Copernicus",
        "it": "Vedi le tue richieste su Copernicus",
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
        "it": "Correzione atmosferica completata. File pronti: {n}.",
    },
    "done.partial": {
        "en": "Finished: {ok} ok, {fail} failed.",
        "it": "Terminato: {ok} riusciti, {fail} falliti.",
    },
    "done.failed": {
        "en": "The correction failed ({n} file(s)). See the message below.",
        "it": "La correzione è fallita ({n} file). Vedi il messaggio qui sotto.",
    },
    "done.download": {"en": "Download", "it": "Scarica"},

    # -- batch summary
    "batch.title": {"en": "Last run", "it": "Ultima elaborazione"},
    "batch.dismiss": {"en": "Clear", "it": "Nascondi"},
    "batch.rerun_failed": {"en": "Re-run the {n} failed", "it": "Ripeti quelli falliti ({n})"},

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
    "results.variable": {"en": "Variable to preview", "it": "Variabile da visualizzare"},
    "results.auto": {"en": "auto (RGB / chlorophyll)", "it": "auto (RGB / clorofilla)"},
    "results.download": {"en": "Download this file", "it": "Scarica questo file"},
    "results.too_big": {
        "en": "File is {size:.0f} MB — copy it from the `data/output` folder instead.",
        "it": "File di {size:.0f} MB — copialo dalla cartella `data/output`.",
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
    "folders.open_hint": {
        "en": "Open a folder directly in Finder / File Explorer (when started via "
              "the launcher TUI), or copy its path.",
        "it": "Apri una cartella direttamente in Finder / Esplora file (se avviato "
              "dal launcher TUI), oppure copia il percorso.",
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

    # -- in-app guide
    "guide.intro": {
        "en": "Polymer runs entirely on your computer, inside a Docker container. "
              "You drive it from this page; there is nothing to type on a command "
              "line.\n\n"
              "**System requirements**: at least **8 GB RAM** on the host and allocated to Docker (**16 GB or more recommended**), plus enough free disk space for input scenes, intermediate caches and output files. "
              "You can run the 3-second **System performance test** in **Settings** to calibrate the recommended core counts.",
        "it": "Polymer gira interamente sul tuo computer, dentro un container "
              "Docker. Lo comandi da questa pagina; non c'è nulla da digitare a "
              "riga di comando.\n\n"
              "**Requisiti di sistema**: almeno **8 GB di RAM** sul computer e assegnati a Docker (**16 GB o più consigliati**), più spazio libero sufficiente su disco per scene di input, cache temporanee e file di output. "
              "Puoi eseguire il **Test prestazioni di sistema** (~3 s) in **Impostazioni** per calibrare i core consigliati.",
    },
    "guide.first_header": {"en": "First time you start it", "it": "La prima volta che lo avvii"},
    "guide.first_body": {
        "en": "1. **Accept the Terms of use** (done — this is the first page).\n2. Open **Setup** and click **Download / update auxiliary data**. This fetches about 1 GB of reference tables and is needed only once.\n3. *(Optional)* Still in **Setup**, save a **NASA Earthdata** or **Copernicus CDS** account so Polymer can download weather data automatically. Without it, built-in climatologies are used (not for PRISMA).\n4. Put your **Level-1** products into the input folder (`data/input` by default), or upload them in step 1 of **New correction**.\n5. Open **New correction**: pick the scenes, check sensor and meteo source, adjust masks if needed, then **Check & launch**.\n6. Follow progress in **Activity**; corrected files appear in **Results** (and in `data/output`).",
        "it": "1. **Accetta i Termini d'uso** (fatto — è questa prima pagina).\n2. Apri **Preparazione** e clicca **Scarica / aggiorna dati ausiliari**. Scarica circa 1 GB di tabelle di riferimento e serve una sola volta.\n3. *(Facoltativo)* Sempre in **Preparazione**, salva un account **NASA Earthdata** o **Copernicus CDS** perché Polymer scarichi i dati meteo in automatico. Senza, si usano le climatologie interne (non per PRISMA).\n4. Metti i tuoi prodotti **Level-1** nella cartella di input (`data/input` di default), oppure caricali al passo 1 di **Nuova correzione**.\n5. Apri **Nuova correzione**: scegli le scene, controlla sensore e fonte meteo, regola le maschere se serve, poi **Verifica e avvio**.\n6. Segui l'avanzamento in **Attività**; i file corretti compaiono in **Risultati** (e in `data/output`).",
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

    # -- sidebar status
    "status.modules": {"en": "Compute modules compiled", "it": "Moduli di calcolo compilati"},
    "status.auxdata": {
        "en": "Static auxiliary data ({size:.0f} MB)",
        "it": "Dati ausiliari statici ({size:.0f} MB)",
    },
    "status.earthdata": {"en": "NASA Earthdata", "it": "NASA Earthdata"},
    "status.cds": {"en": "Copernicus CDS / ERA5", "it": "Copernicus CDS / ERA5"},

    # -- setup tab: auxiliary data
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
        "en": "Download failed (code {rc}). What to do: check the internet connection, any VPN and the free disk space, then press 'Retry'. The download log shows the exact cause.",
        "it": "Download fallito (codice {rc}). Cosa fare: controlla connessione internet, eventuale VPN e spazio libero, poi premi 'Riprova'. Il log del download mostra la causa esatta.",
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
    "config.cred_text": {
        "en": "Used to download ozone, wind and pressure **on the fly**. "
              "Sentinel-2/3 can fall back to built-in climatologies; **PRISMA "
              "cannot** — it needs one of these accounts.",
        "it": "Servono per scaricare **al volo** ozono, vento e pressione. "
              "Sentinel-2/3 possono ripiegare su climatologie interne; **PRISMA "
              "no** — richiede uno di questi account.",
    },
    "config.cred_persist": {
        "en": "Saved in `data/config/` (NASA Earthdata credentials are encrypted "
              "with a key stored inside Docker) and reused on the next launch. Use "
              "**Remove** to clear one and enter a different account.",
        "it": "Salvate in `data/config/` (le credenziali NASA Earthdata sono "
              "cifrate con una chiave salvata dentro Docker) e riutilizzate al "
              "prossimo avvio. Usa **Rimuovi** per cancellarne una e inserire un altro account.",
    },
    "config.saved_as": {"en": "Currently saved: {who}", "it": "Attualmente salvata: {who}"},
    "config.saved_token": {"en": "API token", "it": "Token API"},
    "config.not_saved": {"en": "Nothing saved yet.", "it": "Ancora nulla di salvato."},
    "config.nasa_mode_password": {"en": "Username & password", "it": "Utente e password"},
    "config.nasa_mode_token": {"en": "API token", "it": "Token API"},
    "config.nasa_user": {"en": "Earthdata username", "it": "Nome utente Earthdata"},
    "config.nasa_pass": {"en": "Earthdata password", "it": "Password Earthdata"},
    "config.nasa_pass_keep": {
        "en": "Saved encrypted — leave empty to keep or enter a new one",
        "it": "Salvata cifrata — lascia vuoto per mantenerla o inseriscine una nuova",
    },
    "config.nasa_token": {"en": "Earthdata API token (Bearer)", "it": "Token API Earthdata (Bearer)"},
    "config.nasa_token_help": {
        "en": "Generated on your profile at urs.earthdata.nasa.gov (Generate Token).",
        "it": "Generato dal tuo profilo su urs.earthdata.nasa.gov (Generate Token).",
    },
    "config.nasa_token_keep": {
        "en": "Token saved encrypted — leave empty to keep or paste a new one",
        "it": "Token salvato cifrato — lascia vuoto per mantenerlo o incollane uno nuovo",
    },
    "config.nasa_save": {"en": "Save NASA credentials", "it": "Salva credenziali NASA"},
    "config.remove": {"en": "Remove", "it": "Rimuovi"},
    "config.nasa_saved": {
        "en": "NASA credentials encrypted and saved inside Docker.",
        "it": "Credenziali NASA cifrate e salvate dentro Docker.",
    },
    "config.nasa_need_both": {
        "en": "Enter both username and password.",
        "it": "Inserisci sia nome utente sia password.",
    },
    "config.nasa_need_token": {
        "en": "Enter the NASA Earthdata API token.",
        "it": "Inserisci il token API di NASA Earthdata.",
    },
    "config.nasa_removed": {"en": "NASA credentials removed.", "it": "Credenziali NASA rimosse."},
    "config.nasa_hint": {
        "en": "Free registration: https://urs.earthdata.nasa.gov/users/new — remember "
              "to authorize the «NASA GESDISC DATA ARCHIVE» application.",
        "it": "Registrazione gratuita: https://urs.earthdata.nasa.gov/users/new — "
              "ricorda di autorizzare l'applicazione «NASA GESDISC DATA ARCHIVE».",
    },
    "config.nasa_token_hint": {
        "en": "Create or renew a token on your Earthdata profile: https://urs.earthdata.nasa.gov/profile "
              "(remember to authorize «NASA GESDISC DATA ARCHIVE»).",
        "it": "Crea o rinnova un token dal profilo Earthdata: https://urs.earthdata.nasa.gov/profile "
              "(ricorda di autorizzare «NASA GESDISC DATA ARCHIVE»).",
    },
    "config.cds_key": {"en": "CDS API key", "it": "CDS API key"},
    "config.cds_key_help": {
        "en": "Found on your profile page at cds.climate.copernicus.eu",
        "it": "La trovi nella tua pagina profilo su cds.climate.copernicus.eu",
    },
    "config.cds_save": {"en": "Save CDS API key", "it": "Salva API key CDS"},
    "config.cds_saved": {
        "en": "API key saved, encrypted, in data/config/.cds.enc",
        "it": "API key salvata cifrata in data/config/.cds.enc",
    },
    "config.cds_need_key": {"en": "Enter the API key.", "it": "Inserisci la API key."},
    "config.cds_removed": {"en": "CDS API key removed.", "it": "API key CDS rimossa."},
    "config.cds_hint": {
        "en": "Free registration: https://cds.climate.copernicus.eu/user/register",
        "it": "Registrazione gratuita: https://cds.climate.copernicus.eu/user/register",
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
        "en": "Could not verify: {msg}",
        "it": "Impossibile verificare: {msg}",
    },
    "config.low_disk": {
        "en": "Only {mb:.0f} MB free in `data/`. Free up space before downloading.",
        "it": "Solo {mb:.0f} MB liberi in `data/`. Libera spazio prima di scaricare.",
    },

    # -- processing tab
    "process.incomplete": {
        "en": "Setup incomplete: compiled modules and auxiliary data are required. Open the **Setup** page.",
        "it": "Preparazione incompleta: servono i moduli compilati e i dati ausiliari. Apri la pagina **Preparazione**.",
    },
    "process.fmt_help": {
        "en": "NetCDF (.nc) is portable and recommended across Python/GIS tools. "
              "HDF4 (.hdf) is Polymer's legacy format. The pixel values are identical.",
        "it": "NetCDF (.nc) è portabile e consigliato per gli strumenti Python/GIS. "
              "HDF4 (.hdf) è il formato legacy di Polymer. I valori dei pixel sono identici.",
    },
    "process.export_envi": {
        "en": "Also export ENVI file (.envi + .hdr)",
        "it": "Esporta anche file ENVI (.envi + .hdr)",
    },
    "process.export_envi_help": {
        "en": "Writes an ENVI BSQ float32 cube (.envi + .hdr with band names and wavelengths) next to the Polymer output, North at the top. Pixels are moved onto a geographic grid: values are copied, not changed, and some appear more than once. Latitude, longitude, flags and the other bands without a wavelength go in a second pair of files (_extra.envi + _extra.hdr). The Polymer output file is not touched.",
        "it": "Scrive un cubo ENVI BSQ float32 (.envi + .hdr con nomi banda e lunghezze d'onda) accanto all'output Polymer, con il nord in alto. I pixel vengono disposti su una griglia geografica: i valori sono copiati, non modificati, e alcuni compaiono più di una volta. Latitudine, longitudine, flag e le altre bande senza lunghezza d'onda vanno in una seconda coppia di file (_extra.envi + _extra.hdr). Il file di output di Polymer resta com'è.",
    },
    "process.postprocess_olci": {
        "en": "Run OLCI post-processing (STREAK + CLOUD_EDGE flags)",
        "it": "Esegui post-processing OLCI (flag STREAK + CLOUD_EDGE)",
    },
    "process.postprocess_olci_help": {
        "en": "Applies polymer.postprocess_olci to Sentinel-3 OLCI NetCDF4 outputs to add the chlorophyll streak (STREAK) and cloud-edge halo (CLOUD_EDGE) flags.",
        "it": "Applica polymer.postprocess_olci agli output NetCDF4 di Sentinel-3 OLCI per aggiungere i flag STREAK (strisce clorofilla) e CLOUD_EDGE (alone nuvole).",
    },
    "process.ancillary_help": {
        "en": "Where Polymer gets ozone / wind / pressure. Pick it yourself each "
              "run. 'None' uses built-in climatologies (not allowed for PRISMA).",
        "it": "Da dove Polymer prende ozono / vento / pressione. Scegli tu a ogni "
              "elaborazione. 'Nessuna' usa climatologie interne (non per PRISMA).",
    },
    "process.ancillary_need_choice": {
        "en": "Choose the meteorological-data source above before running.",
        "it": "Scegli la fonte dei dati meteo qui sopra prima di elaborare.",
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
    "fmt.netcdf4": {"en": "NetCDF (.nc) — recommended", "it": "NetCDF (.nc) — consigliato"},
    "fmt.hdf4": {"en": "HDF (.hdf)", "it": "HDF (.hdf)"},
    "process.no_products": {
        "en": "No products in `data/input/`. Copy your Level-1 products there "
              "(`.SEN3`, `.SAFE` folders, `.N1`, `.L1C`, `.he5` files …) and reload "
              "the page.",
        "it": "Nessun prodotto in `data/input/`. Copia lì i tuoi prodotti Level-1 "
              "(cartelle `.SEN3`, `.SAFE`, file `.N1`, `.L1C`, `.he5` …) e ricarica "
              "la pagina.",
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
        "en": "PRISMA also needs meteorological data (ozone / wind / pressure) that Polymer downloads from NASA Earthdata. Add a **NASA Earthdata** account (or a **Copernicus CDS** key) on the **Setup** page first.",
        "it": "PRISMA richiede anche dati meteo (ozono / vento / pressione) che Polymer scarica da NASA Earthdata. Inserisci prima un account **NASA Earthdata** (o una chiave **Copernicus CDS**) nella pagina **Preparazione**.",
    },
    "process.prisma_no_climatology": {
        "en": "PRISMA cannot use built-in climatologies ('None'). Choose **NASA Earthdata** or **Copernicus ERA5** as the meteorological data source.",
        "it": "PRISMA non può usare le climatologie interne ('Nessuno'). Scegli **NASA Earthdata** oppure **Copernicus ERA5** come fonte dei dati meteo.",
    },
    "process.v5_needs_meteo": {
        "en": "{sensors}: Polymer v5 needs meteorological data (ozone, wind, pressure) and has no built-in climatologies for this sensor (only OLCI and MERIS embed them in the product). Add a NASA Earthdata account or a Copernicus CDS key on the **Setup** page and choose **NASA Earthdata** or **Copernicus ERA5** as the meteorological source. Polymer v4 does not help here: it also downloads these data from NASA Earthdata.",
        "it": "{sensors}: Polymer v5 richiede dati meteo (ozono, vento, pressione) e per questo sensore non ha climatologie interne (solo OLCI e MERIS li includono nel prodotto). Aggiungi un account NASA Earthdata o una chiave Copernicus CDS nella pagina **Preparazione** e scegli **NASA Earthdata** o **Copernicus ERA5** come fonte dei dati meteo. Polymer v4 non risolve: anche la v4 scarica questi dati da NASA Earthdata.",
    },
    "ui.scenes.needs_account": {
        "en": "**{sensors}**: this sensor needs meteorological data (ozone, wind, pressure) downloaded with a **NASA Earthdata** account or a **Copernicus CDS** (ERA5) key, and none is saved yet. Add one on the **Setup** page before processing, otherwise the run is blocked.",
        "it": "**{sensors}**: questo sensore richiede dati meteo (ozono, vento, pressione) scaricati con un account **NASA Earthdata** o una chiave **Copernicus CDS** (ERA5), e al momento non ne è salvato nessuno. Aggiungine uno nella pagina **Preparazione** prima di elaborare, altrimenti l'elaborazione viene bloccata.",
    },
    "process.v5_needs_meteo_msi": {
        "en": "For Sentinel-2 MSI you can also choose **ECMWFT** (ECMWF data embedded in the product), which runs with Polymer v4 and needs no account.",
        "it": "Per Sentinel-2 MSI puoi anche scegliere **ECMWFT** (dati ECMWF inclusi nel prodotto), che usa Polymer v4 e non richiede account.",
    },
    "process.v5_outputs_named_missing": {
        "en": "Polymer v5 output mode 'named' requires a non-empty JSON list in 'Output variable names'.",
        "it": "La modalità di output Polymer v5 'named' richiede una lista JSON non vuota in 'Nomi variabili di output'.",
    },
    "process.ancillary": {"en": "Auxiliary meteorological data", "it": "Dati meteo ausiliari"},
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
        "en": "Empty = automatic name based on the input product. Only letters, digits, '.', '_' and '-' are kept; any other character (spaces included) becomes '_'.",
        "it": "Vuoto = nome automatico basato sul prodotto di input. Restano solo lettere, cifre, '.', '_' e '-'; ogni altro carattere (spazi compresi) diventa '_'.",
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
        "en": "2 = default.  0 = single process (lowest RAM).  -1 = all available cores.  N = N parallel processes. Note: increasing the number of parallel processes also increases RAM usage (higher values or -1 may cause out-of-memory errors if Docker RAM is limited, e.g. 8 GB).",
        "it": "2 = predefinito.  0 = processo singolo (RAM minima).  -1 = tutti i core disponibili.  N = N processi in parallelo. Nota: aumentando il numero di processi in parallelo aumenta anche l'uso della RAM (valori alti o -1 possono causare errori 'out of memory' se la RAM di Docker è limitata, es. 8 GB).",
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
              "($, quotes, #, : or a line break).",
        "it": "Il percorso contiene un carattere non ammesso "
              "($, virgolette, #, : o un a capo).",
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
        "en": "The value contains a line break or an invisible character. What to do: delete the field and type or paste it again.",
        "it": "Il valore contiene un a capo o un carattere invisibile. Cosa fare: svuota il campo e riscrivilo o incollalo di nuovo.",
    },
    "config.cds_key_keep": {
        "en": "A key is already saved. Type a new one only to replace it.",
        "it": "Una chiave è già salvata. Scrivine una nuova solo per sostituirla.",
    },
    "process.ancillary_missing_creds": {
        "en": "{source} is selected as the meteorological source, but its account is not saved. Add it on the **Setup** page, or choose another source.",
        "it": "Come fonte meteo è selezionato {source}, ma il suo account non è salvato. Aggiungilo nella pagina **Preparazione** o scegli un'altra fonte.",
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
    "quicklook.north_up_tag": {"en": "North up", "it": "Nord in alto"},
    "results.generating": {
        "en": "Generating quicklook preview…",
        "it": "Generazione dell'anteprima in corso…",
    },

    # -- execution mode & queue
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
    "override.custom_params": {
        "en": "Custom parameters (JSON or key=value)",
        "it": "Parametri personalizzati (JSON o chiave=valore)",
    },
    "override.reset": {"en": "Reset overrides", "it": "Ripristina predefiniti"},

    # -- API & presets
    "process.api": {"en": "Polymer API", "it": "API Polymer"},
    "process.api_help": {
        "en": "Auto uses Polymer v5 by default and falls back to v4 for v4-only inputs/options (CSV, SNAP NetCDF, HDF4, ECMWFT, external masks).",
        "it": "Auto usa Polymer v5 come predefinito e passa automaticamente a v4 per input/opzioni solo v4 (CSV, SNAP NetCDF, HDF4, ECMWFT, maschere esterne).",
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
        "it": "Prodotti selezionati: {n}",
    },
    "process.prisma_api_note": {
        "en": "PRISMA: Polymer v5 recommended (default with Auto); v4 still available.",
        "it": "PRISMA: Polymer v5 consigliata (predefinita con Automatico); v4 disponibile.",
    },
    "process.prisma_api_v4_forced": {
        "en": "PRISMA will run with Polymer v4 because a v4-only option is selected ({reason}).",
        "it": "PRISMA userà Polymer v4 perché è selezionata un'opzione disponibile solo in v4 ({reason}).",
    },
    "process.v4_reason.hdf4": {"en": "HDF4 output", "it": "output HDF4"},
    "process.v4_reason.ecmwft": {"en": "ECMWFT ancillary", "it": "dati meteo ECMWFT"},
    "process.v4_reason.external_mask": {"en": "external mask", "it": "maschera esterna"},
    "process.v4_reason.regions": {"en": "custom mask regions", "it": "regioni di maschera personalizzate"},
    "process.v4_reason.datasets": {"en": "v4 dataset selection", "it": "selezione dataset v4"},
    "process.v4_reason.input": {"en": "v4-only input format", "it": "formato di input solo v4"},
    "process.v4_reason.crop": {"en": "crop of a scene that v5 re-orients per file", "it": "ritaglio di una scena che la v5 riorienta file per file"},
    "process.v5_hint": {
        "en": "Uses Polymer v5.0.0 pipeline (xarray/dask; supports all 15 sensors, NASA & ERA5 ancillary, NetCDF4 output).",
        "it": "Usa la pipeline Polymer v5.0.0 (xarray/dask; supporta tutti i 15 sensori, dati meteo NASA ed ERA5, output NetCDF4).",
    },

    # -- sidebar resources & first-run skip
    "sidebar.resources": {"en": "System resources", "it": "Risorse di sistema"},
    "firstrun.skip_creds": {
        "en": "Skip meteorological credentials for now",
        "it": "Salta le credenziali meteo per ora",
    },
    "firstrun.skip_creds_note": {
        "en": "Without credentials only OLCI and MERIS (meteo data embedded in the product) and Sentinel-2 MSI with the ECMWFT source can be processed; the other sensors, PRISMA included, need NASA or CDS credentials.",
        "it": "Senza credenziali si possono elaborare solo OLCI e MERIS (dati meteo inclusi nel prodotto) e Sentinel-2 MSI con la fonte ECMWFT; gli altri sensori, PRISMA compreso, richiedono credenziali NASA o CDS.",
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
        "en": "0 = disabled, 1 = estimate pixel-level retrieval uncertainties (slower; Polymer v4 native OLCI .SEN3 and MSI .SAFE only).",
        "it": "0 = disattivato, 1 = stima le incertezze per pixel (più lento; solo OLCI .SEN3 e MSI .SAFE nativi in Polymer v4).",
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

    "param.rod_version.label": {
        "en": "Rayleigh optical depth formula (rod_version)",
        "it": "Formula spessore ottico di Rayleigh (rod_version)",
    },
    "param.rod_version.help": {
        "en": "4 reproduces Polymer v4 (default in v5.0); 5 uses the corrected Bodhaine et al. (1999) column-gravity formula (+0.17%).",
        "it": "4 riproduce Polymer v4 (predefinito in v5.0); 5 usa la formula corretta di Bodhaine et al. (1999) con gravità di colonna (+0,17%).",
    },
    "rod_version.4": {
        "en": "4 — Polymer v4 compatible (default in v5.0)",
        "it": "4 — Compatibile con Polymer v4 (predefinito in v5.0)",
    },
    "rod_version.5": {
        "en": "5 — Corrected Bodhaine (1999) formula",
        "it": "5 — Formula Bodhaine (1999) corretta",
    },

    # -- v5 parameters
    "param.dem.label": {"en": "DEM source (v5)", "it": "Sorgente DEM (v5)"},
    "param.dem.help": {
        "en": "Digital Elevation Model source used by Polymer v5 (empty = from dataset).",
        "it": "Sorgente del modello digitale di elevazione usata da Polymer v5 (vuoto = dal dataset).",
    },
    "param.split_bands.label": {"en": "Split spectral bands", "it": "Separa bande spettrali"},
    "param.split_bands.help": {
        "en": "Auto follows the sensor default (3D bands for hyperspectral sensors, individual variables per band for multispectral sensors).",
        "it": "Auto segue il predefinito del sensore (variabile 3D per sensori iperspettrali, una variabile per banda per i multispettrali).",
    },
    "split_bands.auto": {
        "en": "Auto (sensor default)",
        "it": "Auto (predefinito del sensore)",
    },
    "split_bands.true": {
        "en": "Yes — split into per-band variables",
        "it": "Sì — separa in variabili per banda",
    },
    "split_bands.false": {
        "en": "No — keep 3D spectral variable (bands dim)",
        "it": "No — mantieni variabile spettrale 3D (dim bands)",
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

    # -- simplified folder selection buttons
    "folders.select_input": {"en": "Select Input folder", "it": "Seleziona cartella Input"},
    "folders.select_output": {"en": "Select Output folder", "it": "Seleziona cartella Output"},
    "folders.open": {"en": "Open folder", "it": "Apri cartella"},
    "folders.opened": {"en": "Opened folder: {path}", "it": "Cartella aperta: {path}"},
    "folders.open_not_found": {
        "en": "Folder does not exist yet on this computer: {path}",
        "it": "La cartella non esiste ancora su questo computer: {path}",
    },
    "folders.open_no_launcher": {
        "en": "Keep the Polymer launcher TUI open to open folders directly from the browser; otherwise copy and paste the path into Finder or File Explorer.",
        "it": "Tieni aperto il launcher TUI di Polymer per aprire le cartelle direttamente dal browser; altrimenti copia e incolla il percorso in Finder o Esplora file.",
    },
    "folders.open_no_launcher_copied": {
        "en": "Launcher TUI is not active to open Finder/Explorer — path copied to clipboard: {path}",
        "it": "Il launcher TUI non è attivo per aprire Finder/Esplora file — percorso copiato negli appunti: {path}",
    },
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
        "en": "Define pixel coordinate boxes [row start..end, col start..end] to mask out or keep exclusively. Coordinates refer to the full scene, also when cropping.",
        "it": "Definisci rettangoli in coordinate pixel [riga inizio..fine, col inizio..fine] da escludere o mantenere. Le coordinate si riferiscono alla scena intera, anche con il ritaglio.",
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
        "it": "Flag bitmask qualità pixel",
    },
    "mask.preset_default": {"en": "Default (551)", "it": "Predefinito (551)"},
    "mask.preset_no_land": {"en": "Include land (550)", "it": "Includi terra (550)"},
    "mask.preset_no_cloud": {"en": "Include clouds", "it": "Includi nuvole"},
    "mask.preset_none": {"en": "Clear all (0)", "it": "Nessun flag (0)"},
    "mask.v5_gsw_thr_note": {
        "en": "Polymer API v5 uses GSW's default water threshold; only the aggregation factor applies here.",
        "it": "Polymer API v5 usa la soglia acqua predefinita di GSW; qui viene applicato solo il fattore di aggregazione.",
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
        "en": "This will stop the Polymer Docker container and close the launcher script.",
        "it": "Verranno arrestati il container Docker di Polymer e lo script iniziale.",
    },
    "shutdown.active_jobs_warn": {
        "en": "Warning: {n} task(s) are currently running or queued and will be stopped.",
        "it": "Attenzione: {n} task risultano ancora in corso o in coda e verranno interrotti.",
    },
    "shutdown.ask_docker_desktop": {
        "en": "Also quit Docker Desktop / Docker engine on this computer",
        "it": "Chiudi anche Docker Desktop (o Docker core) sul computer",
    },
    "shutdown.ask_docker_desktop_hint": {
        "en": "Stops Docker Desktop and its background engine/VM to free up RAM and CPU (recommended if you do not run other containers).",
        "it": "Arresta Docker Desktop e il motore/VM in background liberando RAM e CPU (consigliato se non usi altri container Docker).",
    },
    "shutdown.ask_close_tab": {
        "en": "Also close this browser page",
        "it": "Chiudi anche questa pagina del browser",
    },
    "shutdown.ask_close_tab_hint": {
        "en": "Attempts to close this tab automatically once Polymer shuts down (some browsers block closing tabs not opened by a script).",
        "it": "Prova a chiudere automaticamente questa scheda dopo l'arresto (alcuni browser bloccano la chiusura automatica delle schede aperte esternamente).",
    },
    "shutdown.close_tab_blocked": {
        "en": "Your browser blocked closing this tab automatically — you can close it manually or click the button below.",
        "it": "Il browser ha bloccato la chiusura automatica della scheda: puoi chiuderla manualmente oppure usare il pulsante qui sotto.",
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
        "en": "Could not reach the server to shut down: {err} What to do: close the launcher window, or stop Polymer from Docker Desktop.",
        "it": "Impossibile contattare il server per l'arresto: {err} Cosa fare: chiudi la finestra di avvio, oppure ferma Polymer da Docker Desktop.",
    },

    # -- results flags & export
    "results.mode_var": {"en": "RGB / variable map", "it": "RGB / mappa variabile"},
    "results.mode_flags": {"en": "Quality flags / masks", "it": "Flag qualità / maschere"},
    "results.flag_label": {"en": "Quality flag", "it": "Flag di qualità"},
    "results.flag_summary": {"en": "Summary (water / land / cloud / external)", "it": "Riepilogo (acqua / terra / nuvole / esterna)"},
    "results.download_png": {"en": "Save preview PNG", "it": "Salva anteprima PNG"},
    "results.export_envi": {"en": "Export ENVI (.envi + .hdr)", "it": "Esporta ENVI (.envi + .hdr)"},
    "results.exporting": {"en": "Preparing the file…", "it": "Preparazione del file…"},
    "results.export_streaming": {
        "en": "Large file: it can take a few minutes, then the browser saves it by itself.",
        "it": "File grande: può richiedere qualche minuto, poi il browser lo salva da solo.",
    },
    "results.download_envi": {"en": "Download ENVI (.zip)", "it": "Scarica ENVI (.zip)"},
    "err.ql.envi_grid": {
        "en": "This image cannot be turned into a North-up ENVI file (too close to a pole, or only one pixel wide): use the Polymer output file (.nc or .hdf) instead.",
        "it": "Questa immagine non si può mettere in un file ENVI con il nord in alto (troppo vicina a un polo, o larga un solo pixel): usa il file di output di Polymer (.nc o .hdf).",
    },
    "err.export_no_space": {
        "en": "Not enough free space for this export: about {need} MB needed, {free} MB available.",
        "it": "Spazio libero insufficiente per questa esportazione: servono circa {need} MB, disponibili {free} MB.",
    },
    "results.export_geotiff": {"en": "Export GeoTIFF (all bands)", "it": "Esporta GeoTIFF (tutte le bande)"},
    "results.open_folder": {"en": "Open output folder", "it": "Apri cartella output"},
    "results.north_up": {"en": "North up", "it": "Nord in alto"},
    "results.north_up_help": {
        "en": "Reproject the PNG preview using latitude/longitude so North is at the top (useful for rotated swaths such as PRISMA)",
        "it": "Riproietta l'anteprima PNG usando latitudine e longitudine con il Nord in alto (utile per strisciate ruotate come PRISMA)",
    },
    "ui.sum.envi": {"en": "ENVI (.envi/.hdr)", "it": "ENVI (.envi/.hdr)"},
    "ui.sum.postprocess_olci": {"en": "OLCI post-process", "it": "Post-processing OLCI"},

    # -- processing profiles
    "profiles.title": {"en": "Saved configuration profiles", "it": "Profili di configurazione salvati"},
    "profiles.load": {"en": "Load", "it": "Carica"},
    "profiles.delete": {"en": "Delete", "it": "Elimina"},
    "profiles.name_ph": {"en": "New profile name (e.g. OLCI-coast)", "it": "Nome nuovo profilo (es. OLCI-costa)"},
    "profiles.save": {"en": "Save profile", "it": "Salva profilo"},
    "profiles.saved": {"en": "Saved profile '{name}'.", "it": "Profilo '{name}' salvato."},
    "profiles.loaded": {"en": "Loaded profile '{name}'.", "it": "Profilo '{name}' caricato."},
    "profiles.deleted": {"en": "Deleted profile '{name}'.", "it": "Profilo '{name}' eliminato."},

    # -- interactive preflight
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
        "en": "Auxiliary static data is missing or incomplete ({problems}). What to do: on the Setup page press 'Download / update auxiliary data'.",
        "it": "I dati ausiliari statici sono mancanti o incompleti ({problems}). Cosa fare: nella pagina Preparazione premi 'Scarica / aggiorna dati ausiliari'.",
    },

    # -- history actions & filter
    "history.col.actions": {"en": "actions", "it": "azioni"},
    "history.load_cfg": {"en": "Load into form", "it": "Carica nel form"},
    "history.loaded_notice": {
        "en": "Loaded settings from run {id}.",
        "it": "Impostazioni caricate dal run {id}.",
    },
    "history.load_missing": {
        "en": "The settings of this older run are no longer available (only recent runs are kept). What to do: set them again in New correction.",
        "it": "Le impostazioni di questa elaborazione meno recente non sono più disponibili (si conservano solo le ultime). Cosa fare: reimpostale in Nuova correzione.",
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
    "maint.skipped_busy": {
        "en": "Meteo and water-mask files were kept because jobs are queued or running.",
        "it": "I file meteo e le maschere d'acqua sono stati conservati perché ci sono lavori in coda o in corso.",
    },
    "maint.cleaned": {
        "en": "Removed {n} file(s), freed {mb:.2f} MB.",
        "it": "Rimossi {n} file, liberati {mb:.2f} MB.",
    },
    "maint.diag_btn": {"en": "Download diagnostic bundle (.zip)", "it": "Scarica pacchetto diagnostico (.zip)"},
    "maint.diag_hint": {
        "en": "Includes setup status, recent job configs and logs. NASA and Copernicus credentials are never included.",
        "it": "Include stato setup, config e log recenti. Le credenziali NASA e Copernicus non sono mai incluse.",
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
        "en": "all — All available datasets (default + analysis + ancillary; adds uncertainties when enabled)",
        "it": "all — Tutti i dataset disponibili (default + analisi + ausiliari; aggiunge le incertezze se attive)",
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
    "preflight.dismiss": {"en": "Dismiss", "it": "Chiudi"},

    # -- Web interface (static/app.js and static/js/)
    "ui.nav.label": {"en": "Main navigation", "it": "Navigazione principale"},
    "ui.nav.overview": {"en": "Overview", "it": "Panoramica"},
    "ui.nav.setup": {"en": "Setup", "it": "Preparazione"},
    "ui.nav.run": {"en": "New correction", "it": "Nuova correzione"},
    "ui.nav.activity": {"en": "Activity", "it": "Attività"},
    "ui.nav.results": {"en": "Results", "it": "Risultati"},
    "ui.nav.guide": {"en": "Guide", "it": "Guida"},
    "ui.nav.faq": {"en": "FAQ", "it": "FAQ"},
    "ui.nav.settings": {"en": "Settings", "it": "Impostazioni"},
    "ui.nav.credits": {
        "en": "Fork of [Polymer](https://github.com/hygeos/polymer) by HYGEOS · Docker & UI by Francesco Tarini ([@frabolla](https://github.com/frabolla))",
        "it": "Fork di [Polymer](https://github.com/hygeos/polymer) di HYGEOS · Docker e UI di Francesco Tarini ([@frabolla](https://github.com/frabolla))",
    },
    "ui.theme.auto": {"en": "Theme: automatic (click to change)", "it": "Tema: automatico (clic per cambiare)"},
    "ui.theme.light": {"en": "Theme: light (click to change)", "it": "Tema: chiaro (clic per cambiare)"},
    "ui.theme.dark": {"en": "Theme: dark (click to change)", "it": "Tema: scuro (clic per cambiare)"},

    "ui.page.overview_sub": {"en": "Where you are and what to do next", "it": "Dove sei e cosa fare dopo"},
    "ui.page.setup_sub": {"en": "One-time preparation: reference data, meteo accounts, folders", "it": "Preparazione una tantum: dati di riferimento, account meteo, cartelle"},
    "ui.page.run_sub": {"en": "Configure and launch an atmospheric correction in five steps", "it": "Configura e avvia una correzione atmosferica in cinque passi"},
    "ui.page.activity_sub": {"en": "Live progress of running jobs and the history of past runs", "it": "Avanzamento in tempo reale dei job e storico delle elaborazioni"},
    "ui.page.results_sub": {"en": "Browse, preview and export the corrected Level-2 files", "it": "Sfoglia, visualizza ed esporta i file Level-2 corretti"},
    "ui.page.guide_sub": {"en": "How the workflow fits together", "it": "Come funziona il flusso di lavoro"},
    "ui.page.faq_sub": {"en": "Frequently asked questions", "it": "Domande frequenti"},
    "ui.page.settings_sub": {"en": "Compute resources, updates and interface theme", "it": "Risorse di calcolo, aggiornamenti e tema dell'interfaccia"},

    "ui.settings.res_title": {"en": "Compute resources & defaults", "it": "Risorse di calcolo e predefiniti"},
    "ui.settings.res_sub": {"en": "Limit the CPU cores and RAM Polymer can use and set the default multiprocessing value.", "it": "Limita i core CPU e la RAM utilizzabili da Polymer e imposta il valore predefinito di multiprocessing."},
    "ui.settings.max_cores": {"en": "Usable CPU cores", "it": "Core CPU utilizzabili"},
    "ui.settings.max_cores_help": {"en": "Maximum {hw} core(s) available in Docker / on this machine.", "it": "Massimo {hw} core disponibili in Docker / su questa macchina."},
    "ui.settings.max_ram": {"en": "Max RAM (GB)", "it": "RAM massima (GB)"},
    "ui.settings.max_ram_help": {"en": "Maximum {hw} GB available in Docker / on this machine.", "it": "Massimo {hw} GB disponibili in Docker / su questa macchina."},
    "ui.settings.default_mp": {"en": "Default multiprocessing", "it": "Valore predefinito multiprocessing"},
    "ui.settings.default_mp_help": {"en": "Base default is 2. 0 = single process (lowest RAM), -1 = up to usable cores, N = up to {max} (cannot exceed usable CPU cores).", "it": "Valore base 2. 0 = processo singolo (RAM minima), -1 = fino ai core utilizzabili, N = fino a {max} (non può superare i core utilizzabili)."},
    "ui.err.connection_lost": {
        "en": "Connection to Polymer lost. Retrying… If it does not come back, check Docker Desktop and the Polymer launcher.",
        "it": "Connessione con Polymer persa. Nuovo tentativo in corso… Se non torna, controlla Docker Desktop e la finestra di avvio di Polymer.",
    },
    "ui.err.reconnected": {"en": "Connection to Polymer restored.", "it": "Connessione con Polymer ripristinata."},
    "ui.issue.param_syntax": {"en": "Custom parameter without '=': {text}", "it": "Parametro personalizzato senza '=': {text}"},
    "ui.settings.save_res": {"en": "Save resource settings", "it": "Salva impostazioni risorse"},
    "ui.settings.res_saved": {"en": "Resource settings saved.", "it": "Impostazioni risorse salvate."},
    "ui.settings.theme_title": {"en": "Interface theme", "it": "Tema della GUI"},
    "ui.settings.theme_sub": {"en": "Choose light, dark, or follow your operating system automatically.", "it": "Scegli chiaro, scuro oppure automatico in base al sistema operativo."},
    "ui.settings.theme_light": {"en": "Light", "it": "Chiaro"},
    "ui.settings.theme_light_desc": {"en": "Bright background with high daylight readability.", "it": "Sfondo chiaro ad alta leggibilità diurna."},
    "ui.settings.theme_dark": {"en": "Dark", "it": "Scuro"},
    "ui.settings.theme_dark_desc": {"en": "Low-glare dark palette for dimly lit environments.", "it": "Palette scura riposante per ambienti poco illuminati."},
    "ui.settings.theme_auto": {"en": "Automatic", "it": "Automatico"},
    "ui.settings.theme_auto_desc": {"en": "Follows your system appearance setting.", "it": "Segue automaticamente il tema del sistema operativo."},

    "ui.status.ready": {"en": "Ready", "it": "Pronto"},
    "ui.status.todo": {"en": "To do", "it": "Da fare"},
    "ui.status.locked": {"en": "Needs setup", "it": "Serve la preparazione"},
    "ui.status.required": {"en": "Required", "it": "Obbligatorio"},

    "ui.ov.title": {"en": "Atmospheric correction for water remote sensing", "it": "Correzione atmosferica per il telerilevamento delle acque"},
    "ui.ov.lead": {
        "en": "Prepare once, configure a correction in five guided steps, then review and export the results. Everything runs locally in Docker.",
        "it": "Prepara una volta, configura una correzione in cinque passi guidati, poi controlla ed esporta i risultati. Tutto gira in locale in Docker.",
    },
    "ui.ov.inputs_found": {"en": "{n} scene(s) available", "it": "Scene disponibili: {n}"},
    "ui.ov.outputs_found": {"en": "{n} file(s)", "it": "{n} file"},
    "ui.ov.readiness": {"en": "Readiness", "it": "Stato di preparazione"},
    "ui.ov.readiness_sub": {"en": "What Polymer needs before it can process", "it": "Cosa serve a Polymer prima di poter elaborare"},
    "ui.ov.activity": {"en": "Activity", "it": "Attività"},
    "ui.ov.open_activity": {"en": "Open activity", "it": "Apri attività"},
    "ui.ov.recent": {"en": "Latest results", "it": "Ultimi risultati"},
    "ui.ov.all_results": {"en": "All results", "it": "Tutti i risultati"},
    "ui.ov.no_results": {"en": "No corrected files yet.", "it": "Ancora nessun file corretto."},

    "ui.flow.setup_title": {"en": "Prepare", "it": "Prepara"},
    "ui.flow.setup_desc": {
        "en": "Download the reference tables, add a meteo account and check the folders. Done once.",
        "it": "Scarica le tabelle di riferimento, aggiungi un account meteo e controlla le cartelle. Si fa una volta.",
    },
    "ui.flow.setup_go": {"en": "Complete setup", "it": "Completa la preparazione"},
    "ui.flow.setup_review": {"en": "Review setup", "it": "Rivedi la preparazione"},
    "ui.flow.run_title": {"en": "Correct", "it": "Correggi"},
    "ui.flow.run_desc": {
        "en": "Pick the scenes, choose sensor and meteo data, adjust masks, then check and launch.",
        "it": "Scegli le scene, il sensore e i dati meteo, regola le maschere, poi verifica e avvia.",
    },
    "ui.flow.run_go": {"en": "Start a new correction", "it": "Avvia una nuova correzione"},
    "ui.flow.run_resume": {"en": "Resume ({n} selected)", "it": "Riprendi ({n} selezionate)"},
    "ui.flow.results_title": {"en": "Review", "it": "Controlla"},
    "ui.flow.results_desc": {
        "en": "Preview reflectance and quality flags, download NetCDF/HDF or export GeoTIFF.",
        "it": "Visualizza riflettanza e flag di qualità, scarica NetCDF/HDF o esporta in GeoTIFF.",
    },
    "ui.flow.results_go": {"en": "Open results", "it": "Apri i risultati"},

    "ui.check.aux_hint": {"en": "About 1 GB, downloaded once from the Setup page.", "it": "Circa 1 GB, da scaricare una volta dalla pagina Preparazione."},
    "ui.check.meteo": {"en": "Meteorological data account", "it": "Account per i dati meteorologici"},
    "ui.check.meteo_hint": {"en": "Add NASA Earthdata or Copernicus CDS, or continue with climatologies.", "it": "Aggiungi NASA Earthdata o Copernicus CDS, oppure prosegui con le climatologie."},
    "ui.check.meteo_skipped": {"en": "Skipped: built-in climatologies will be used.", "it": "Saltato: verranno usate le climatologie incorporate."},
    "ui.check.inputs": {"en": "Level-1 scenes in the input folder: {n}", "it": "Scene Level-1 nella cartella di input: {n}"},
    "ui.check.inputs_hint": {"en": "Copy products into the input folder or upload them in step 1.", "it": "Copia i prodotti nella cartella di input o caricali al passo 1."},

    "ui.setup.step_aux": {"en": "Reference data", "it": "Dati di riferimento"},
    "ui.setup.step_meteo": {"en": "Meteo accounts", "it": "Account meteo"},
    "ui.setup.step_folders": {"en": "Folders", "it": "Cartelle"},
    "ui.setup.aux_sub": {"en": "Lookup tables used by every correction (about 1 GB).", "it": "Tabelle di lookup usate da ogni correzione (circa 1 GB)."},
    "ui.setup.skipped_note": {
        "en": "Meteo accounts skipped: corrections will use built-in climatologies unless you add an account here.",
        "it": "Account meteo saltati: le correzioni useranno le climatologie incorporate finché non aggiungi un account qui.",
    },

    "ui.step.scenes": {"en": "Scenes", "it": "Scene"},
    "ui.step.essentials": {"en": "Sensor & meteo", "it": "Sensore e meteo"},
    "ui.step.masks": {"en": "Masks", "it": "Maschere"},
    "ui.step.tuning": {"en": "Fine-tuning", "it": "Regolazioni"},
    "ui.step.review": {"en": "Check & launch", "it": "Verifica e avvio"},
    "ui.step.scenes_hint": {"en": "What to process", "it": "Cosa elaborare"},
    "ui.step.essentials_hint": {"en": "How to process", "it": "Come elaborare"},
    "ui.step.masks_hint": {"en": "Which pixels", "it": "Quali pixel"},
    "ui.step.tuning_hint": {"en": "Expert parameters", "it": "Parametri esperti"},
    "ui.step.review_hint": {"en": "Run it", "it": "Avvia"},
    "ui.step.optional": {"en": "Optional", "it": "Facoltativo"},

    "ui.run.locked_title": {"en": "Finish the setup first", "it": "Completa prima la preparazione"},
    "ui.run.next": {"en": "Next: {step}", "it": "Avanti: {step}"},
    "ui.run.launch": {"en": "Launch correction ({n})", "it": "Avvia correzione ({n})"},
    "ui.run.launched": {"en": "{n} job(s) added to the queue.", "it": "{n} job aggiunti alla coda."},
    "ui.run.reset": {"en": "Reset form", "it": "Azzera modulo"},
    "ui.run.reset_done": {"en": "Form reset to the default settings.", "it": "Modulo riportato alle impostazioni predefinite."},

    "ui.sum.title": {"en": "Summary", "it": "Riepilogo"},
    "ui.sum.ready": {"en": "Ready", "it": "Pronto"},
    "ui.sum.issues": {"en": "{n} to fix", "it": "{n} da sistemare"},
    "ui.sum.scenes": {"en": "Scenes", "it": "Scene"},
    "ui.sum.auto": {"en": "auto", "it": "auto"},
    "ui.sum.meteo": {"en": "Meteo data", "it": "Dati meteo"},
    "ui.sum.not_chosen": {"en": "not chosen", "it": "non scelto"},
    "ui.sum.land": {"en": "Land", "it": "Terra"},
    "ui.sum.clouds": {"en": "Cloud mask", "it": "Maschera nubi"},
    "ui.sum.on": {"en": "on", "it": "attiva"},
    "ui.sum.off": {"en": "off", "it": "disattiva"},
    "ui.sum.ext_mask": {"en": "External mask", "it": "Maschera esterna"},
    "ui.sum.regions": {"en": "Regions", "it": "Regioni"},
    "ui.sum.params": {"en": "Parameters", "it": "Parametri"},
    "ui.sum.defaults": {"en": "defaults", "it": "predefiniti"},
    "ui.sum.modified": {"en": "{n} modified", "it": "{n} modificati"},
    "ui.sum.custom": {"en": "custom", "it": "personalizzato"},
    "ui.sum.serial": {"en": "serial", "it": "seriale"},
    "ui.sum.parallel": {"en": "parallel", "it": "parallelo"},

    "ui.issue.no_scenes": {"en": "Select at least one scene to process.", "it": "Seleziona almeno una scena da elaborare."},

    "ui.scenes.title": {"en": "Scenes in the input folder", "it": "Scene nella cartella di input"},
    "ui.scenes.sub": {"en": "Tick one scene, or several for a batch. The sensor is detected from the file name.", "it": "Spunta una scena, o più scene per un batch. Il sensore viene riconosciuto dal nome del file."},
    "ui.scenes.filter_ph": {"en": "Filter by name or sensor…", "it": "Filtra per nome o sensore…"},
    "ui.scenes.no_match": {"en": "Nothing matches the filter.", "it": "Nessun elemento corrisponde al filtro."},
    "ui.scenes.unknown": {"en": "sensor?", "it": "sensore?"},
    "ui.scenes.empty_title": {"en": "The input folder is empty", "it": "La cartella di input è vuota"},

    "ui.ess.chain_title": {"en": "Sensor & processing chain", "it": "Sensore e catena di elaborazione"},
    "ui.ess.chain_sub": {"en": "Leave both on automatic unless the sensor is not detected.", "it": "Lascia entrambi su automatico a meno che il sensore non venga riconosciuto."},
    "ui.ess.sensor_auto": {"en": "Automatic (from file name)", "it": "Automatico (dal nome del file)"},
    "ui.ess.sensor_auto_help": {"en": "Detected for the current selection: {sensor}", "it": "Riconosciuto per la selezione attuale: {sensor}"},
    "ui.ess.sensor_fixed_help": {"en": "Forced for every selected scene (per-scene overrides are in Fine-tuning).", "it": "Forzato per tutte le scene selezionate (le eccezioni per scena sono in Regolazioni)."},
    "ui.ess.sensor_opt_validated": {"en": "{sensor} ✓ (validated)", "it": "{sensor} ✓ (validato)"},
    "ui.ess.sensor_opt_untested": {"en": "{sensor} (not yet validated)", "it": "{sensor} (non ancora validato)"},
    "ui.ess.sensor_badge_validated": {"en": "✓ Validated in Docker GUI", "it": "✓ Validato nella GUI Docker"},
    "ui.ess.sensor_badge_untested": {"en": "Not yet validated in Docker GUI", "it": "Non ancora validato nella GUI Docker"},
    "ui.ess.sensor_validated_help": {
        "en": "Validated end-to-end on real imagery through this Docker GUI with a remote-sensing expert.",
        "it": "Validato end-to-end su immagini reali tramite questa GUI Docker con un esperto di telerilevamento.",
    },
    "ui.ess.sensor_untested_help": {
        "en": "Supported by Polymer, but {sensors} has not yet been validated through this Docker GUI on real imagery. Processing remains available — review your Level-2 outputs carefully.",
        "it": "Supportato da Polymer, ma {sensors} non è ancora stato validato tramite questa GUI Docker su immagini reali. L'elaborazione resta disponibile: verifica con attenzione i risultati Level-2.",
    },
    "ui.ess.account_ok": {"en": "Account saved in Setup", "it": "Account salvato in Preparazione"},
    "ui.ess.account_missing": {"en": "Needs an account — add it in Setup", "it": "Serve un account — aggiungilo in Preparazione"},
    "ui.ess.anc_ECMWFT": {"en": "Sentinel-2 MSI only, read from the product metadata", "it": "Solo Sentinel-2 MSI, letto dai metadati del prodotto"},
    "ui.ess.anc_none": {"en": "No download; not available for PRISMA", "it": "Nessun download; non disponibile per PRISMA"},
    "ui.ess.output_title": {"en": "Algorithm preset & output name", "it": "Preset dell'algoritmo e nome dell'output"},
    "ui.ess.output_sub": {"en": "Presets fill the expert parameters with curated values.", "it": "I preset compilano i parametri esperti con valori consigliati."},
    "ui.ess.outname_ph": {"en": "automatic", "it": "automatico"},
    "ui.ess.outname_batch": {"en": "Several scenes selected: names are automatic (set them per scene in Fine-tuning).", "it": "Più scene selezionate: i nomi sono automatici (impostali per scena in Regolazioni)."},

    "ui.mask.land_mask": {"en": "Land is flagged and left uncorrected", "it": "La terra viene marcata e non corretta"},
    "ui.mask.land_process": {"en": "Every pixel is corrected, land included", "it": "Ogni pixel viene corretto, terra inclusa"},
    "ui.mask.land_gsw": {"en": "Water/land from the Global Surface Water dataset", "it": "Acqua/terra dal dataset Global Surface Water"},
    "ui.mask.manage_files": {"en": "Manage uploaded mask files ({n})", "it": "Gestisci i file maschera caricati ({n})"},
    "ui.mask.no_regions": {"en": "No regions: the whole scene is processed.", "it": "Nessuna regione: viene elaborata l'intera scena."},
    "ui.mask.bitmask_sub": {"en": "Which Level-2 flags make a pixel invalid (skipped) or rejected. Defaults suit most cases.", "it": "Quali flag Level-2 rendono un pixel non valido (saltato) o scartato. I valori predefiniti vanno bene nella maggior parte dei casi."},

    "ui.tune.intro": {"en": "Everything on this page is optional: Polymer's defaults are used unless you change something. Modified values are marked with a dot and can be reset one by one.", "it": "Tutto in questa pagina è facoltativo: Polymer usa i valori predefiniti finché non cambi qualcosa. I valori modificati sono segnati da un punto e si possono ripristinare uno per uno."},
    "ui.tune.crop_sub": {
        "en": "Parallel CPU processes per job (default 2: increasing it also increases RAM usage; set 0 for minimum RAM) and an optional pixel window.",
        "it": "Processi CPU in parallelo per job (predefinito 2: aumentandoli aumenta anche l'uso della RAM; imposta 0 per RAM minima) e ritaglio pixel facoltativo.",
    },
    "ui.tune.groups_title": {"en": "Algorithm parameters", "it": "Parametri dell'algoritmo"},
    "ui.tune.groups_sub": {"en": "Grouped as in polymer/params.py. Groups with changes open automatically.", "it": "Raggruppati come in polymer/params.py. I gruppi con modifiche si aprono da soli."},
    "ui.tune.applies": {"en": "used with {api}", "it": "usato con {api}"},
    "ui.tune.not_applies": {"en": "{api} only", "it": "solo {api}"},
    "ui.tune.reset_param": {"en": "Reset to default", "it": "Ripristina il predefinito"},
    "ui.ov_inherit": {"en": "same as above", "it": "come sopra"},

    "ui.review.jobs_title": {"en": "What will run", "it": "Cosa verrà eseguito"},
    "ui.review.jobs_sub": {"en": "{n} job(s), one per scene, with the effective settings.", "it": "{n} job, uno per scena, con le impostazioni effettive."},
    "ui.review.check_title": {"en": "Pre-run check", "it": "Verifica prima dell'avvio"},
    "ui.review.check_sub": {"en": "Opens each product and checks sensor, files, masks and disk space without processing.", "it": "Apre ogni prodotto e controlla sensore, file, maschere e spazio su disco senza elaborare."},
    "ui.review.recheck": {"en": "Check again", "it": "Verifica di nuovo"},
    "ui.review.not_checked": {"en": "Not checked yet.", "it": "Non ancora verificato."},
    "ui.review.blockers": {"en": "Fix these before launching:", "it": "Sistema questi punti prima dell'avvio:"},

    "ui.act.live": {"en": "Live", "it": "In corso"},
    "ui.act.idle_body": {"en": "When you launch a correction its progress appears here. You can close the browser: jobs keep running in the container.", "it": "Quando avvii una correzione l'avanzamento compare qui. Puoi chiudere il browser: i job continuano nel container."},
    "ui.act.open_results": {"en": "Open results", "it": "Apri i risultati"},
    "ui.act.preview": {"en": "Preview", "it": "Anteprima"},

    "ui.res.empty_title": {"en": "No results yet", "it": "Ancora nessun risultato"},
    "ui.res.filter_ph": {"en": "Filter files…", "it": "Filtra i file…"},

    "ui.profiles.button": {"en": "Profiles", "it": "Profili"},
    "ui.profiles.hint": {
        "en": "A profile stores sensor, meteo, masks and parameters (not the scene selection).",
        "it": "Un profilo memorizza sensore, meteo, maschere e parametri (non la selezione delle scene).",
    },
    "ui.profiles.empty": {"en": "No saved profiles yet.", "it": "Ancora nessun profilo salvato."},
    "ui.profiles.overwrite": {"en": "Overwrite with the current settings", "it": "Sovrascrivi con le impostazioni attuali"},

    "ui.confirm.aux_cancel": {"en": "Stop the auxiliary-data download? You can start it again later.", "it": "Interrompere il download dei dati ausiliari? Potrai riavviarlo più tardi."},
    "ui.confirm.remove_creds": {"en": "Remove the saved {name} credentials from data/config?", "it": "Rimuovere le credenziali {name} salvate in data/config?"},
    "ui.confirm.cleanup": {"en": "Delete the selected cache files? Credentials and running jobs are never touched.", "it": "Eliminare i file di cache selezionati? Credenziali e job in corso non vengono mai toccati."},
    "ui.confirm.delete_mask": {"en": "Delete the mask file '{name}' from data/auxdata/masks?", "it": "Eliminare il file maschera '{name}' da data/auxdata/masks?"},
    "ui.confirm.delete_profile": {"en": "Delete the profile '{name}'?", "it": "Eliminare il profilo '{name}'?"},
    "ui.confirm.overwrite_profile": {"en": "Replace the profile '{name}' with the current settings?", "it": "Sostituire il profilo '{name}' con le impostazioni attuali?"},
    "ui.confirm.reset_form": {"en": "Clear the scene selection and restore every setting to its default?", "it": "Svuotare la selezione delle scene e riportare ogni impostazione al valore predefinito?"},
    "ui.confirm.cancel_all": {"en": "Stop all {n} running or queued job(s)?", "it": "Fermare tutti i {n} job in corso o in coda?"},

    "ui.err.copy": {"en": "Could not copy automatically. Select and copy this path: {path}", "it": "Copia automatica non riuscita. Seleziona e copia questo percorso: {path}"},
    "ui.err.network": {
        "en": "Cannot reach Polymer. What to do: check that Docker Desktop is running and the Polymer launcher window is still open, then reload this page.",
        "it": "Polymer non risponde. Cosa fare: controlla che Docker Desktop sia acceso e che la finestra di avvio di Polymer sia ancora aperta, poi ricarica la pagina.",
    },

    "ui.guide.flow_title": {"en": "The workflow at a glance", "it": "Il flusso di lavoro in breve"},
    "ui.guide.flow_sub": {"en": "The left menu follows the same order.", "it": "Il menu a sinistra segue lo stesso ordine."},
    "ui.guide.setup_title": {"en": "Setup (once)", "it": "Preparazione (una volta)"},
    "ui.guide.setup_body": {"en": "Download the reference data, save a NASA Earthdata or Copernicus CDS account, check the input/output folders.", "it": "Scarica i dati di riferimento, salva un account NASA Earthdata o Copernicus CDS, controlla le cartelle di input/output."},
    "ui.guide.scenes_title": {"en": "Scenes", "it": "Scene"},
    "ui.guide.scenes_body": {"en": "Select one or more Level-1 products found in the input folder, or upload them.", "it": "Seleziona uno o più prodotti Level-1 presenti nella cartella di input, o caricali."},
    "ui.guide.essentials_title": {"en": "Sensor & meteo", "it": "Sensore e meteo"},
    "ui.guide.essentials_body": {"en": "Confirm the sensor and processing chain, pick the meteorological data source and the output format.", "it": "Conferma sensore e catena di elaborazione, scegli la fonte dei dati meteorologici e il formato di output."},
    "ui.guide.masks_title": {"en": "Masks", "it": "Maschere"},
    "ui.guide.masks_body": {"en": "Decide how land and clouds are handled, optionally add an external mask or pixel regions.", "it": "Decidi come trattare terra e nubi, aggiungi se vuoi una maschera esterna o regioni di pixel."},
    "ui.guide.tuning_title": {"en": "Fine-tuning (optional)", "it": "Regolazioni (facoltative)"},
    "ui.guide.tuning_body": {
        "en": "Parallel CPU processes (defaults to 2 — increasing the number of parallel processes also increases RAM usage; use 0 or 1 if Docker has 8 GB RAM), cropping, expert Polymer parameters and per-scene overrides.",
        "it": "Processi CPU in parallelo (predefinito 2 — aumentando il numero di processi in parallelo aumenta anche l'uso della RAM; usa 0 o 1 se Docker ha 8 GB di RAM), ritaglio, parametri esperti di Polymer ed eccezioni per singola scena.",
    },
    "ui.guide.review_title": {"en": "Check & launch", "it": "Verifica e avvio"},
    "ui.guide.review_body": {
        "en": "See predicted RAM and required output disk space, let the pre-run check verify each product and free space, choose serial or parallel, and launch.",
        "it": "Controlla la RAM prevista e lo spazio su disco richiesto, lascia che la verifica pre-avvio controlli ogni prodotto e lo spazio libero, scegli seriale o parallelo e avvia.",
    },
    "ui.guide.settings_title": {"en": "Settings & performance test", "it": "Impostazioni e test prestazioni"},
    "ui.guide.settings_body": {
        "en": "Run the built-in performance test to measure CPU speed, core scaling, worker RAM and disk I/O, and apply the recommended core counts with one click.",
        "it": "Esegui il test di prestazioni integrato per misurare velocità CPU, scalabilità dei core, RAM per processo e disco, e applica i core consigliati con un clic.",
    },
    "ui.guide.activity_title": {"en": "Activity", "it": "Attività"},
    "ui.guide.activity_body": {
        "en": "Follow progress and logs live, cancel jobs, re-run failures, reload any past configuration from History.",
        "it": "Segui avanzamento e log in tempo reale, annulla job, rilancia gli errori, ricarica qualsiasi configurazione passata dalla Cronologia.",
    },
    "ui.guide.results_title": {"en": "Results", "it": "Risultati"},
    "ui.guide.results_body": {
        "en": "Preview reflectance or quality flags (with optional North-up orientation), download the Level-2 file, export a georeferenced GeoTIFF or ENVI cube (North up), or open the output folder.",
        "it": "Visualizza riflettanza o flag di qualità (con orientamento Nord in alto facoltativo), scarica il file Level-2, esporta un GeoTIFF georeferenziato o un cubo ENVI (nord in alto), oppure apri la cartella di output.",
    },
    "ui.guide.sensors_header": {"en": "Supported sensors & validation status", "it": "Sensori supportati e stato di validazione"},
    "ui.guide.sensors_intro": {
        "en": "Validated means at least two atmospheric corrections on real imagery through this Docker GUI, with results verified by a remote-sensing expert.",
        "it": "Validato significa almeno due correzioni atmosferiche su immagini reali tramite questa GUI Docker, con risultati verificati da un esperto di telerilevamento.",
    },
    "ui.guide.sensors_col_sensor": {"en": "Sensor", "it": "Sensore"},
    "ui.guide.sensors_col_api": {"en": "Polymer API", "it": "API Polymer"},
    "ui.guide.sensors_col_status": {"en": "Docker GUI status", "it": "Stato GUI Docker"},
    "ui.guide.sensors_status_ok": {"en": "✓ Validated", "it": "✓ Validato"},
    "ui.guide.sensors_status_untested": {"en": "Not yet validated", "it": "Non ancora validato"},
    "ui.faq.v4_v5_q": {"en": "Do Polymer v4 and v5 give the same results?", "it": "Polymer v4 e v5 danno gli stessi risultati?"},
    "ui.faq.v4_v5_a": {
        "en": "Not exactly. We compared them on **a single scene**: one full PRISMA image.\n\n- Positions and land areas match.\n- Over water the spatial pattern is almost identical.\n- From blue to red (446 to 664 nm) the v5 values are about **9-16% lower** than the v4 ones.\n- At 703 nm the v5 values are **higher**.\n\nWithout field measurements we cannot tell which version is closer to the truth. With a single scene, we also do not know whether the difference is the same on other images or other sensors.\n\nWhen you compare several images with each other, process them all with the same version. You choose it in **New correction**, step **Sensor & meteo**, under **Polymer API**. The automatic choice uses v5, except when an input or option only works with v4.",
        "it": "Non del tutto. Le abbiamo confrontate su **una sola scena**: un'immagine PRISMA intera.\n\n- Posizione e terraferma coincidono.\n- Sull'acqua l'andamento è quasi identico.\n- Dal blu al rosso (da 446 a 664 nm) i valori della v5 sono più bassi del **9-16% circa** rispetto alla v4.\n- A 703 nm i valori della v5 sono **più alti**.\n\nSenza misure sul campo non si può dire quale versione sia più vicina al vero. Con una sola scena non sappiamo nemmeno se la differenza resta uguale su altre immagini o altri sensori.\n\nQuando confronti più immagini tra loro, elaborale tutte con la stessa versione. La scegli in **Nuova correzione**, passo **Sensore e meteo**, alla voce **API Polymer**. La scelta automatica usa la v5, tranne quando un file in ingresso o un'opzione funziona solo con la v4.",
    },
    "ui.licence.steps": {
        "en": "1. Accept the terms below (once).\n2. **Setup**: download the reference data (~1 GB) and add a meteo account.\n3. **New correction**: pick the scenes, check the settings, launch.\n4. **Results**: preview and download the corrected files.",
        "it": "1. Accetta i termini qui sotto (una volta).\n2. **Preparazione**: scarica i dati di riferimento (~1 GB) e aggiungi un account meteo.\n3. **Nuova correzione**: scegli le scene, controlla le impostazioni, avvia.\n4. **Risultati**: visualizza e scarica i file corretti.",
    },

    "update.nav_pill": {"en": "Update {v}", "it": "Aggiorna {v}"},
    "update.avail_title": {
        "en": "Polymer-GUI {v} is available — click for update instructions",
        "it": "È disponibile Polymer-GUI {v} — clicca per le istruzioni di aggiornamento",
    },
    "update.banner_title": {"en": "Update available: {v}", "it": "Aggiornamento disponibile: {v}"},
    "update.banner_body": {
        "en": "You are running {cur}. Follow the update guide in Settings to rebuild safely while keeping all files in data/.",
        "it": "Stai usando {cur}. Segui la guida all'aggiornamento in Impostazioni per ricostruire in sicurezza conservando tutti i file in data/.",
    },
    "update.banner_action": {"en": "How to update", "it": "Come aggiornare"},
    "update.banner_dismiss": {"en": "Dismiss", "it": "Nascondi"},

    "ui.settings.upd_title": {"en": "Updates", "it": "Aggiornamenti"},
    "ui.settings.upd_sub": {
        "en": "Check GitHub Releases for newer versions of Polymer-GUI.",
        "it": "Controlla su GitHub Releases la disponibilità di nuove versioni di Polymer-GUI.",
    },
    "ui.settings.upd_current": {"en": "Installed version", "it": "Versione installata"},
    "ui.settings.upd_latest": {"en": "Latest release", "it": "Ultima release"},
    "ui.settings.upd_checked": {"en": "Last checked", "it": "Ultimo controllo"},
    "ui.settings.upd_never": {"en": "Not checked yet", "it": "Mai controllato"},
    "ui.settings.upd_status_up_to_date": {"en": "Up to date", "it": "Aggiornato"},
    "ui.settings.upd_status_update_available": {"en": "Update available", "it": "Aggiornamento disponibile"},
    "ui.settings.upd_status_dev": {"en": "Development build", "it": "Versione di sviluppo"},
    "ui.settings.upd_status_offline": {"en": "Offline / unreachable", "it": "Offline / non raggiungibile"},
    "ui.settings.upd_status_disabled": {"en": "Auto-check disabled", "it": "Controllo automatico disattivo"},
    "ui.settings.upd_status_unchecked": {"en": "Not checked", "it": "Non controllato"},
    "ui.settings.upd_auto_label": {"en": "Check automatically for updates", "it": "Controlla automaticamente gli aggiornamenti"},
    "ui.settings.upd_auto_help": {
        "en": "Performs a lightweight GitHub check at most once every 12 hours; sends no personal data.",
        "it": "Esegue un controllo leggero su GitHub al massimo ogni 12 ore; non invia alcun dato personale.",
    },
    "ui.settings.upd_env_disabled": {
        "en": "Automatic update checks are disabled via POLYMER_DISABLE_UPDATE_CHECK.",
        "it": "Il controllo automatico è disabilitato tramite POLYMER_DISABLE_UPDATE_CHECK.",
    },
    "ui.settings.upd_check_btn": {"en": "Check for updates", "it": "Controlla aggiornamenti"},
    "ui.settings.upd_checking": {"en": "Checking…", "it": "Controllo in corso…"},
    "ui.settings.upd_release_notes": {"en": "Release notes", "it": "Note di rilascio"},
    "ui.settings.upd_github_repo": {"en": "GitHub project page", "it": "Pagina GitHub del progetto"},
    "ui.settings.upd_how_title": {"en": "Update with the Polymer launcher", "it": "Aggiorna tramite il launcher Polymer"},
    "ui.settings.upd_how_desc": {
        "en": "Because Polymer's licence requires building locally, updates are applied by the host launcher (all products, results, credentials and settings in data/ are preserved):",
        "it": "Poiché la licenza di Polymer richiede la compilazione locale, gli aggiornamenti vengono eseguiti dal launcher sull'host (prodotti, risultati, credenziali e impostazioni in data/ restano intatti):",
    },
    "ui.settings.upd_how_tui": {
        "en": "Or open the launcher TUI and choose \"Update Polymer-GUI\" (key u).",
        "it": "Oppure apri la TUI del launcher e scegli \"Aggiorna Polymer-GUI\" (tasto u).",
    },
    "ui.settings.upd_tier_fast": {
        "en": "Estimated rebuild: fast (app/UI changes only, Docker cache reused).",
        "it": "Rebuild stimato: rapido (solo modifiche app/UI, cache Docker riutilizzata).",
    },
    "ui.settings.upd_tier_full": {
        "en": "Estimated rebuild: full (dependencies or Polymer core changed, ~10–20 min).",
        "it": "Rebuild stimato: completo (dipendenze o core Polymer modificati, ~10–20 min).",
    },
    "ui.settings.upd_toast_avail": {"en": "Polymer-GUI {v} is available.", "it": "È disponibile Polymer-GUI {v}."},
    "ui.settings.upd_toast_ok": {"en": "You are running the latest version ({v}).", "it": "Stai già usando l'ultima versione ({v})."},
    "ui.settings.upd_toast_err": {
        "en": "Could not check for updates on GitHub: {err}. Polymer keeps working; try again when you are online.",
        "it": "Impossibile controllare gli aggiornamenti su GitHub: {err}. Polymer funziona lo stesso; riprova quando sei connesso.",
    },

    # -- system requirements, live RAM prediction & pre-run disk checks
    "ui.ram.docker_low": {
        "en": "Docker RAM: {gb} GB — minimum 8 GB required (16+ GB recommended).",
        "it": "RAM Docker: {gb} GB — minimo 8 GB richiesti (16+ GB consigliati).",
    },
    "ui.ram.docker_low_hint": {
        "en": "Increase memory in Docker Desktop -> Settings -> Resources (or host/cgroup limit for Docker Engine).",
        "it": "Aumenta la memoria in Docker Desktop -> Settings -> Resources (o sul sistema/cgroup per Docker Engine).",
    },
    "ui.ram.host_low": {
        "en": "Host RAM: {gb} GB — minimum 8 GB required (16+ GB recommended).",
        "it": "RAM computer: {gb} GB — minimo 8 GB richiesti (16+ GB consigliati).",
    },
    "ui.ram.minimal": {
        "en": "System RAM: {docker} GB Docker ({host_note}8 GB minimum met; 16+ GB recommended).",
        "it": "RAM di sistema: {docker} GB Docker ({host_note}minimo 8 GB soddisfatto; 16+ GB consigliati).",
    },
    "ui.ram.optimal": {
        "en": "System RAM: {docker} GB Docker ({host_note}16+ GB).",
        "it": "RAM di sistema: {docker} GB Docker ({host_note}16+ GB).",
    },
    "ui.ram.host_part": {"en": "{host} GB host, ", "it": "{host} GB host, "},
    "ui.ram.est_label": {"en": "Estimated RAM", "it": "RAM prevista"},
    "ui.ram.est_range": {"en": "~{est} GB ({min}–{max} GB)", "it": "~{est} GB ({min}–{max} GB)"},
    "ui.ram.est_of_limit": {"en": "of {limit} GB available ({pct}%)", "it": "su {limit} GB disponibili ({pct}%)"},
    "ui.ram.status_ok": {"en": "OK", "it": "OK"},
    "ui.ram.status_warn": {"en": "High", "it": "Alta"},
    "ui.ram.status_critical": {"en": "Exceeds RAM", "it": "Oltre la RAM"},
    "ui.ram.est_note": {
        "en": "Indicative estimate based on sensor, resolution, cores and parallel workers; updates live.",
        "it": "Stima indicativa in base a sensore, risoluzione, core e worker paralleli; si aggiorna in tempo reale.",
    },
    "ui.ram.est_tip_warn": {
        "en": "Near Docker RAM capacity ({pct}%). Consider fewer parallel workers, lower multiprocessing, or 20/60 m resolution.",
        "it": "Vicino al limite RAM di Docker ({pct}%). Valuta meno worker paralleli, multiprocessing più basso o risoluzione 20/60 m.",
    },
    "ui.ram.est_tip_critical": {
        "en": "Predicted RAM (~{est} GB) may exceed available Docker RAM ({limit} GB) and cause a crash. Lower parallel workers, multiprocessing, or enable crop.",
        "it": "La RAM prevista (~{est} GB) può superare quella disponibile in Docker ({limit} GB) e causare blocchi. Riduci worker paralleli, multiprocessing o attiva un ritaglio.",
    },
    "ui.disk.space_bar": {
        "en": "Free disk: {in_gb} in input · {out_gb} in output",
        "it": "Spazio libero: {in_gb} in input · {out_gb} in output",
    },
    "ui.disk.est_label": {"en": "Estimated output space", "it": "Spazio output previsto"},
    "ui.disk.est_value": {
        "en": "~{req} MB (~{out} MB output + {margin} MB margin)",
        "it": "~{req} MB (~{out} MB output + {margin} MB margine)",
    },
    "ui.disk.insufficient": {
        "en": "Insufficient free space in output folder ({avail} MB free, ~{req} MB required). Free space or change the Output folder before running.",
        "it": "Spazio insufficiente nella cartella di output ({avail} MB liberi, richiesti ~{req} MB). Libera spazio o cambia la cartella Output prima di avviare.",
    },
    "ui.disk.tight": {
        "en": "Tight free space in output folder ({avail} MB free, ~{req} MB estimated).",
        "it": "Spazio libero ridotto nella cartella di output ({avail} MB liberi, stimati ~{req} MB).",
    },
    "ui.disk.data_insufficient": {
        "en": "Insufficient free space in data/ for meteo/GSW cache (~{req} MB required).",
        "it": "Spazio insufficiente in data/ per la cache meteo/GSW (richiesti ~{req} MB).",
    },
    "ui.disk.ok": {
        "en": "Disk space OK: {avail} MB free in output (~{req} MB required).",
        "it": "Spazio su disco OK: {avail} MB liberi in output (richiesti ~{req} MB).",
    },

    "ui.bench.title": {"en": "System performance test & core advisor", "it": "Test prestazioni di sistema e core consigliati"},
    "ui.bench.sub": {
        "en": "Runs a quick 3-second local test (no satellite images needed) to recommend how many cores and parallel workers fit your CPU and Docker RAM.",
        "it": "Esegue un rapido test locale di ~3 secondi (senza immagini satellitari) per consigliare quanti core e worker paralleli usare in base a CPU e RAM di Docker.",
    },
    "ui.bench.run": {"en": "Run performance test", "it": "Avvia test prestazioni"},
    "ui.bench.rerun": {"en": "Re-run test", "it": "Ripeti test"},
    "ui.bench.running": {"en": "Running benchmark (~3 s)...", "it": "Test in corso (~3 s)..."},
    "ui.bench.jobs_active": {
        "en": "Wait for running or queued jobs to finish before starting the performance test.",
        "it": "Attendi il completamento dei job in esecuzione o in coda prima di avviare il test prestazioni.",
    },
    "ui.bench.empty": {
        "en": "No benchmark run yet. Run the test to measure single-core speed, multi-core scaling, worker RAM and output disk throughput.",
        "it": "Nessun test ancora eseguito. Avvia il test per misurare velocità single-core, scalabilità multi-core, RAM per worker e velocità del disco di output.",
    },
    "ui.bench.badge_none": {"en": "Not tested", "it": "Non testato"},
    "ui.bench.badge_stale": {"en": "Re-run needed", "it": "Da ripetere"},
    "ui.bench.badge_done": {"en": "Calibrated", "it": "Calibrato"},
    "ui.bench.stale_msg": {
        "en": "Docker CPU or RAM limits changed since this test was run. Re-run to refresh recommendations.",
        "it": "I limiti CPU o RAM di Docker sono cambiati rispetto a questo test. Ripetilo per aggiornare i consigli.",
    },
    "ui.bench.last_run": {"en": "Last tested {ts} ({dur} s · {engine})", "it": "Ultimo test {ts} ({dur} s · {engine})"},
    "ui.bench.engine_cython": {"en": "Polymer Cython", "it": "Polymer Cython"},
    "ui.bench.engine_numpy": {"en": "NumPy kernel", "it": "Kernel NumPy"},
    "ui.bench.m_single": {"en": "Single-core speed", "it": "Velocità single-core"},
    "ui.bench.m_single_sub": {"en": "{kpix} kpix/s ({sec} s)", "it": "{kpix} kpix/s ({sec} s)"},
    "ui.bench.m_peak": {"en": "Peak multi-core scaling", "it": "Picco scalabilità multi-core"},
    "ui.bench.m_peak_sub": {"en": "{sp}x faster at {k} core(s)", "it": "{sp}x più veloce a {k} core"},
    "ui.bench.m_mem": {"en": "Measured worker RAM", "it": "RAM worker misurata"},
    "ui.bench.m_mem_sub": {"en": "{mb} MB test kernel (budget ~450–950 MB)", "it": "{mb} MB kernel test (budget ~450–950 MB)"},
    "ui.bench.m_disk": {"en": "Output disk speed", "it": "Velocità disco output"},
    "ui.bench.m_disk_sub": {"en": "Write {w} MB/s · Read {r} MB/s", "it": "Scrittura {w} MB/s · Lettura {r} MB/s"},
    "ui.bench.m_disk_skipped": {"en": "Skipped (low free space)", "it": "Saltato (poco spazio libero)"},
    "ui.bench.scaling_title": {"en": "Multi-core scaling curve", "it": "Curva di scalabilità multi-core"},
    "ui.bench.col_cores": {"en": "Cores", "it": "Core"},
    "ui.bench.col_time": {"en": "Time", "it": "Tempo"},
    "ui.bench.col_speedup": {"en": "Speedup", "it": "Accelerazione"},
    "ui.bench.col_eff": {"en": "Efficiency", "it": "Efficienza"},
    "ui.bench.rec_title": {"en": "Recommended settings for your system", "it": "Impostazioni consigliate per questo sistema"},
    "ui.bench.rec_std": {"en": "Single scene — Standard sensors (OLCI, MODIS, VIIRS, MERIS)", "it": "Scena singola — Sensori standard (OLCI, MODIS, VIIRS, MERIS)"},
    "ui.bench.rec_heavy": {"en": "Single scene — Heavy scenes (MSI 10m, PRISMA, v5)", "it": "Scena singola — Scene pesanti (MSI 10m, PRISMA, v5)"},
    "ui.bench.rec_batch": {"en": "Parallel batch (multiple files at once)", "it": "Elaborazione parallela (più file insieme)"},
    "ui.bench.rec_mp_val": {"en": "multiprocessing = {mp}", "it": "multiprocessing = {mp}"},
    "ui.bench.rec_mp_zero": {"en": "multiprocessing = 0 (single process)", "it": "multiprocessing = 0 (processo singolo)"},
    "ui.bench.rec_batch_val": {
        "en": "{workers} concurrent file(s) × {mp} core(s)/file",
        "it": "{workers} file simultanei × {mp} core/file",
    },
    "ui.bench.apply": {"en": "Apply recommended settings", "it": "Applica impostazioni consigliate"},
    "ui.bench.applied": {
        "en": "Applied recommended defaults: max {cores} cores, default multiprocessing = {mp}, parallel workers = {workers}.",
        "it": "Impostazioni consigliate applicate: max {cores} core, multiprocessing predefinito = {mp}, worker paralleli = {workers}.",
    },
    "ui.bench.note_low_docker_ram": {
        "en": "Docker RAM is {ram_gb} GB (< 8 GB minimum). Multiprocessing is capped aggressively to avoid crashes; allocate at least 8–16 GB in Docker.",
        "it": "La RAM di Docker è {ram_gb} GB (< 8 GB minimi). Il multiprocessing è limitato per evitare crash; assegna almeno 8–16 GB in Docker.",
    },
    "ui.bench.note_minimal_docker_ram": {
        "en": "Docker RAM is {ram_gb} GB{host_note}. Good for single scenes with moderate cores; 16+ GB is recommended for parallel MSI 10m / PRISMA runs.",
        "it": "La RAM di Docker è {ram_gb} GB{host_note}. Adatta a singole scene con core moderati; per elaborazioni parallele MSI 10m / PRISMA si consigliano 16+ GB.",
    },
    "ui.bench.note_heavy_ram_capped": {
        "en": "Heavy high-res scenes (MSI 10m / PRISMA / v5) are capped at multiprocessing = {heavy_mp} (vs {std_mp} for standard sensors) to stay within Docker RAM.",
        "it": "Le scene pesanti ad alta risoluzione (MSI 10m / PRISMA / v5) sono limitate a multiprocessing = {heavy_mp} (contro {std_mp} per i sensori standard) per restare nella RAM di Docker.",
    },
    "ui.bench.note_scaling_saturated": {
        "en": "CPU scaling flattened past {best_k} cores (at {saturated_at} cores); adding more cores yields diminishing returns.",
        "it": "La scalabilità CPU si appiattisce oltre {best_k} core (a {saturated_at} core); aggiungere altri core porta benefici minimi.",
    },
    "ui.bench.note_slow_disk": {
        "en": "Output disk throughput is slow (write {write_mb_s} MB/s, read {read_mb_s} MB/s); avoid high concurrent file counts.",
        "it": "Il disco di output è lento (scrittura {write_mb_s} MB/s, lettura {read_mb_s} MB/s); evita troppi file in parallelo.",
    },
    "ui.bench.note_optimal": {
        "en": "CPU scaling, memory headroom and disk I/O look healthy (recommended standard multiprocessing = {std_mp}).",
        "it": "Scalabilità CPU, margine RAM e disco I/O sono ottimali (multiprocessing standard consigliato = {std_mp}).",
    },
}

_STRINGS.update(ERROR_STRINGS)
