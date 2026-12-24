# Bug Review & Remediation Tracker — `frabolla/polymer-docker`

**Base analizzata:** commit `44bd8f8` (`master`, `VERSION = 0.4.1`)  
**Data revisione:** 2026-12-15  
**Ultimo aggiornamento stato:** 2026-12-24  
**Nota git:** questo file è un tracker di lavoro (è nel repository ma esce dal contesto di build Docker). Può essere eliminato al termine della remediation.

---

## Dashboard di avanzamento

Stato al 2026-12-24. Il 2026-12-24 Francesco ha chiesto di implementare anche le voci che il 2026-12-23 erano state chiuse senza modifiche (SRV-12, SRV-33, WEB-17, TST-02, CIC-03): sono fatte e **revisionate**. Le voci non risolte sono elencate sotto; tutte le altre sono risolte.

| Area | Risolte | Parziali | Aperte | Chiuse così | Non si fa |
|---|---:|---:|---:|---:|---:|
| `SRV` | 33 | 0 | 0 | 0 | 0 |
| `PIP` | 23 | 1 | 1 | 0 | 1 |
| `WEB` | 17 | 0 | 0 | 0 | 0 |
| `DKR` | 6 | 0 | 0 | 0 | 0 |
| `UNX` | 18 | 0 | 0 | 0 | 0 |
| `WIN` | 12 | 4 | 0 | 0 | 0 |
| `CIC` | 13 | 1 | 0 | 0 | 1 |
| `TST` | 6 | 0 | 0 | 0 | 0 |
| `DOC` | 3 | 0 | 0 | 0 | 0 |
| **Totale (140)** | 131 | 6 | 1 | 0 | 2 |

### Da provare su un PC Windows (codice corretto, mai eseguito)

- **WIN-10** (parziale): dal menu, la scelta delle cartelle deve aprire la finestra davanti al terminale.
- **WIN-14** (parziale): l'avvio da PowerShell ISE non deve andare in errore.
- **WIN-15** (parziale): un comando inesistente deve dare errore; un file `VERSION` vuoto non deve bloccare il launcher.
- **WIN-16** (parziale): codepage della console e limite RAM corretti. Il codice di uscita di `start-polymer-Windows.ps1` su un errore imprevisto è invariato: cambiarlo altera la gestione degli errori e va provato su Windows.

### Implementate il 2026-12-24

- **SRV-12**: la chiave Copernicus è salvata cifrata in `data/config/.cds.enc`; un `.cdsapirc` in chiaro viene convertito all'avvio. Chi torna a una versione 0.4.x deve reinserirla.
- **SRV-33**: il file caricato arriva come corpo della richiesta e viene scritto direttamente nella cartella di input, senza copia temporanea. Un caricamento interrotto dalla chiusura del programma viene cancellato all'avvio successivo.
- **WEB-17**: `app.js` diviso in moduli ES (`static/js/`), senza passo di compilazione; `eslint` e `node --test` nel job `test`. I valori dei preset arrivano dal server. La stima della memoria resta calcolata anche nel browser (si aggiorna mentre si compila il modulo), ma browser e server sono provati sugli stessi casi (`docker/tests/ram_cases.json`); la prova ha trovato e fatto correggere una stima del server troppo alta con 4 scene in parallelo.
- **TST-02**: ogni prova nel browser ha la propria applicazione e sessione; passano anche da sole e in ordine inverso.
- **CIC-03** (parziale fino alla prima esecuzione su GitHub): `science-tests.yml` scarica le tabelle e lancia le prove di calcolo prima di ogni versione (`release.yml` lo richiede) e fallisce se una prova viene saltata. In un container con le tabelle passano 67 prove su 67; le 4 prove v5 che prima fallivano avevano un errore nel lettore finto della prova, ora corretto.

### Dipendono da HYGEOS (`polymer/` resta identica all'upstream)

- **PIP-08** (aperto): segnalato a HYGEOS (issue 31 di `hygeos/polymer`). Il caso dei file CSV è aggirato nell'interfaccia; restano i lettori GLOBE e SRTM, che l'interfaccia non usa.
- **PIP-20** (parziale): i blocchi rimasti in `ancillary/METEO` ora scadono dopo 10 minuti; la corsa tra due processi sulla stessa data meteo è in `polymer/`.

### Non si fanno

- **PIP-24**: Docker fissa di proposito `*_NUM_THREADS=1`, quindi il valore predefinito dell'app non deve sovrascriverlo.
- **CIC-13**: la proposta farebbe scaricare i `.bat` con fine riga LF dal link diretto; le prove controllano già CRLF.

Non provato: launcher e installer Windows (nessun PC Windows; PowerShell non disponibile, la sintassi
sarà controllata dalla CI al primo push),
installazione automatica di Docker Desktop, v5 con scene reali di PACE, HYPSO, SGLI e VENUS.

Scene reali provate il 2026-12-23: Sentinel-3B OLCI intera con la v5 (codice precedente alle correzioni di
oggi, valori plausibili ma senza misura di riferimento); ritaglio PRISMA con la v4 e il codice corretto
(5 bande confrontate, identiche al risultato del 2026-12-04); la stessa scena PRISMA, ritaglio e intera, con la v5
e l'immagine ricostruita (stessa maschera di terra della v4, correlazione 0,99-1,00 sull'acqua, valori v5 più
bassi del 9-16% circa tra 446 e 664 nm e più alti a 703 nm).

Difetti trovati e corretti durante le revisioni:

- **v5 con i dati meteo Copernicus (ERA5)**, fuori dalle 140 voci: falliva se il file meteo dell'ora era già stato scaricato e, comunque, perché Copernicus ora chiama `valid_time` la dimensione che `eoread` 2.0.1 cerca come `time`. Aggirato in `polymer_job.py` (`_era5_v5_provider`); da segnalare a HYGEOS.
- `PIP-08` (parte CSV): i file CSV di MODIS, VIIRS e SeaWiFS fallivano sempre. Le colonne `TOAR_xx` di questi sensori sono lette come riflettanze: è l'unica lettura possibile, perché il lettore non ha l'irradianza solare F0 per convertire le radianze (verificato: con radianze il risultato è vuoto). Un avviso lo dice prima dell'avvio.
- `WEB-05`: l'export ENVI/GeoTIFF caricava tutto il file nella memoria della pagina; sopra 200 MB ora il browser lo scarica direttamente su disco.
- `SRV-16`: due primi salvataggi contemporanei potevano ancora sovrascrivere `cred.key`.
- `WIN-07`: se la copia dei file falliva a metà aggiornamento, il backup veniva cancellato senza ripristino.
- `UNX-03` (parte Windows): `git reset --hard` partiva anche se il ritorno al ramo precedente era fallito, e dopo l'aggiornamento continuava il vecchio launcher.
- `UNX-14` (parte Windows): `stop` e `status` avviavano Docker Desktop.
- `CIC-12`: due regole di impatto puntavano a percorsi inesistenti (`gsw.py`, `copernicus_dem.py` sono in `polymer/v4/`).

---

## Come leggere i codici

- Ogni bug ha un **codice stabile** `AREA-NN` (per esempio `SRV-04`). **Il codice non cambia mai**: se un bug viene risolto resta con il suo codice, se se ne trovano di nuovi si aggiungono in fondo alla propria area con il numero successivo.
- Le aree sono nove: `SRV` backend e sicurezza, `PIP` pipeline scientifica, `WEB` interfaccia, `DKR` Docker, `UNX` launcher macOS/Linux, `WIN` launcher Windows, `CIC` CI/CD e repository, `TST` test, `DOC` documentazione.
- All'interno di ogni area i bug sono ordinati per **priorità** (Critica → Alta → Media → Bassa) e, a parità di priorità, dal più grave: prima le falle di sicurezza e la perdita di dati, poi i crash e i risultati sbagliati, poi robustezza e rifiniture.
- Il vecchio codice (`C1`, `H12`, `M30`, `L7`, `I1`…) resta indicato come «ex» in ogni voce: i riferimenti ai vecchi codici nel testo delle voci restano quindi validi, e in fondo al file c'è la tabella di corrispondenza.
- Le voci `M…` e `L…` raggruppano a volte più difetti piccoli dello stesso file: il codice è per voce (non per singolo sotto-punto).
- Quando un bug tocca più aree (per esempio un launcher e `entrypoint.sh`) è stato messo nell'area principale, indicata dal titolo.

---

## Contesto e decisioni già concordate (per riprendere il lavoro)

### Decisioni esplicite dell'utente
1. **Patch su `polymer/` upstream (Q1):** procedere nel modo tecnicamente più efficace, includendo patch chirurgiche minime in `polymer/` dove necessario (es. `polymer/params.py`, `polymer/utils.py`, e nei prossimi blocchi `polymer/globe.py`, `polymer/srtm.py`, `polymer/level1_ascii.py`), mantenendo allineati `CLAUDE.md`, `.github/scripts/check_upstream.py` e i test.
2. **Ordine di lavoro (Q2):** procedere **per gravità dei bug** (Critical → High → Medium → Low/Info), fermandosi alla fine di ogni blocco di gravità per chiedere conferma prima di passare al blocco successivo.
3. **Export Risultati UI — ENVI vs GeoTIFF (Q3 — vedi `WEB-05`, ex `M27`):** nella scheda Risultati (`docker/app/static/app.js`) rendere **cliccabili entrambe le scelte** (sia **ENVI** sia **GeoTIFF**), con feedback di caricamento/errore coerente.

### Vincoli obbligatori di progetto
- **`AGENTS.md` — Git:** **MAI** eseguire `git commit` o `git push` autonomamente; mostrare sempre cosa è stato modificato/verificato e chiedere consenso esplicito.
- **`AGENTS.md` — `VERSION`:** dopo cambiamenti significativi chiedere sempre esplicitamente all'utente se aggiornare `VERSION` e preparare le relative release notes.
- **`LICENCE.TXT` §2:** **MAI** pubblicare/pushare immagini Docker pre-costruite in alcun workflow o script.
- **Line endings & encoding:**
  - Tutti i file `.bat` e `.ps1` **DEVONO** restare **pure ASCII**, **CRLF (`\r\n`)**, **senza UTF-8 BOM**, con parentesi `{}` bilanciate (verificato da `docker/tests/test_launchers.py`).
  - Tutti i file `.py`, `.sh`, `.command`, `.yml` devono usare **LF (`\n`)**.
- **Compatibilità shell/CI:**
  - `start-polymer-macOS-Linux.command` deve restare compatibile con **Bash 3.2** (macOS default: niente `declare -A`, `mapfile`, `${var,,}`; usare `${arr[@]+"${arr[@]}"}` sugli array vuoti).
  - Il job CI `test` in `.github/workflows/docker-build.yml` installa solo `pytest numpy fastapi httpx python-multipart` (**senza `scipy` / `pyhdf` / `rasterio` / `gdal`**): eventuali test aggiunti in `test_polymer_job.py` devono funzionare senza `scipy`/`pyhdf` (usando stub o `importorskip`).
  - Su questo host macOS locale sono disponibili `/opt/homebrew/bin/python3.14`, `/opt/homebrew/bin/node`, `/usr/bin/ruby`, `/bin/bash` (3.2.57), ma **non** `pytest`, `numpy`, `fastapi`, `pwsh` o `docker`.

### Stato del working tree al 2026-12-15 (storico)
I seguenti **12 file** contengono già i fix `C1–C8` (e `H39`) verificati localmente (82 controlli/test eseguiti con successo via Python 3.14 + Ruby YAML + `bash -n`), **non ancora committati**:
- `polymer/params.py`, `polymer/utils.py`
- `docker/app/polymer_job.py`, `docker/app/server.py`, `docker/app/i18n.py`
- `.github/workflows/upstream-check.yml`
- `docker/launchers/polymer-tui.ps1`, `Install/install-Windows.bat`, `Install/install-Windows.ps1`
- `docker/tests/test_polymer_job.py`, `docker/tests/test_launchers.py`, `docker/tests/test_check_upstream.py`

### Prompt pronto per riprendere in una nuova chat
> *"Leggi `BUG_REVIEW_TRACKER.md` nella root del repository e riprendi il lavoro dai bug aperti di priorità **Alta** (41 voci), area per area, usando i nuovi codici (`SRV-xx`, `PIP-xx`, `WEB-xx`, `DKR-xx`, `UNX-xx`, `WIN-xx`, `CIC-xx`, `TST-xx`, `DOC-xx`). Chiedimi da quale area partire se preferisci dividerli, rispettando tutte le decisioni e i vincoli documentati nel file."*

---

## 1. Backend, API e sicurezza (`SRV`)

*Ambito:* `server.py`, `credentials.py`, `uploads.py`, `updater.py`, `setup_status.py`, `i18n.py`: sicurezza, credenziali, upload, aggiornamenti, stato dell'app.

| Codice | Ex | Priorità | Stato | Titolo |
|---|---|---|---|---|
| **SRV-01** | `H1` | Alta | risolto | Symlink escape nei download companion ENVI e GeoTIFF (Arbitrary File Read) |
| **SRV-02** | `H2` | Alta | risolto | 4 bypass di sicurezza in `validate_workdir()` |
| **SRV-03** | `H3` | Alta | risolto | Esfiltrazione credenziali su redirect (`urllib`) e broadcast globale Bearer token in `.wgetrc` |
| **SRV-04** | `H5` | Alta | risolto | `"testserver"` abilitato in produzione (DNS rebinding) + CSRF cross-port su `localhost` + parsing `Host` permissivo |
| **SRV-05** | `H4` | Alta | risolto | Zip-bomb bypass via `ZipInfo.file_size` falsificabile e limiti mancanti in `_safe_extract()` |
| **SRV-06** | `H6` | Alta | risolto | Redirect SSRF / downgrade HTTPS in `updater.py` |
| **SRV-07** | `H19` | Alta | risolto | Schema URL non validato su `upd.release_url` prima dell'inserimento in `<a href>` (rischio `javascript:` XSS) |
| **SRV-08** | `H7` | Alta | risolto | Race condition in `shutdown_app()`: flag scritto non atomicamente prima di cancellare i job + `aux_job` non cancellato |
| **SRV-09** | `H8` | Alta | risolto | Event-loop starvation in `async def upload_inputs()` e altri endpoint async |
| **SRV-10** | `M1` | Media | risolto | Canonicalizzazione MAC in `credentials.py` |
| **SRV-11** | `M2` | Media | risolto | Credenziali plaintext orfane in `/tmp/polymer_edl_*` su cancel/kill & mutazione globale `os.environ` |
| **SRV-12** | `M12` | Media | risolto | `.cdsapirc` plaintext & Unicode line-break / YAML injection |
| **SRV-13** | `M5` | Media | risolto | 7 bypass di `_redact_secrets()` + `diagnostics.json` non redatto + log caricati interamente in RAM |
| **SRV-14** | `M7` | Media | risolto | `output_name` permette di sovrascrivere `/data/output/_jobs.log` (prefissi `_` / `.`) |
| **SRV-15** | `M8` | Media | risolto | ZIP upload accetta dotfile nascosti / estensioni arbitrarie e lascia estrazioni parziali corrotte |
| **SRV-16** | `M3` | Media | risolto | Race non atomica nella creazione di `cred.key` |
| **SRV-17** | `M9` | Media | risolto | `save_workdirs()` / `clear_workdirs()` cancellano `POLYMER_PORT` / `POLYMER_DNS` da `dirs.env` (scrittura non atomica) |
| **SRV-18** | `M6` | Media | risolto | Leak multi-GB in `/data/output/_run/` su `asyncio.CancelledError` + manca pre-check spazio disco in `output_envi`/… |
| **SRV-19** | `M10` | Media | risolto | Race su temp file fisso in `updater.py` e `save_profile()` + dimensione profilo illimitata + cache stantia con… |
| **SRV-20** | `M11` | Media | risolto | SSE `jobs_stream`: nessun `try/except`, blocco su shutdown e contesa `flock` per tab |
| **SRV-21** | `M4` | Media | risolto | Doppio PBKDF2 (200.000 iterazioni) a ogni `/api/status` e `/api/bootstrap` |
| **SRV-22** | `M29` | Media | risolto | `i18n.py`: scrittura non atomica di `.polymer_lang`, errori silenziati e `_current` globale non thread-safe |
| **SRV-23** | `L4` | Bassa | risolto | Byte nullo nei path dà 500; symlink e `batch_id` non validati |
| **SRV-24** | `L2` | Bassa | risolto | Browsing cartelle dentro `_run`/nascoste e symlink fuori radice |
| **SRV-25** | `L3` | Bassa | risolto | `create_folder` accetta caratteri non validi e dà 500 se esiste un file |
| **SRV-26** | `L9` | Bassa | risolto | `test_nasa`/`test_cds` non validano i caratteri delle credenziali |
| **SRV-27** | `L10` | Bassa | risolto | `NaN`/`Infinity` in `parse_advanced`/`gsw_threshold` causano HTTP 500 |
| **SRV-28** | `L1` | Bassa | risolto | Parser `.netrc` legacy ignora i commenti e si sfasa |
| **SRV-29** | `L5` | Bassa | risolto | `cleanup_storage` incoerente con `storage_summary` |
| **SRV-30** | `L6` | Bassa | risolto | `list_input_products` senza gestione di `OSError` |
| **SRV-31** | `L7` | Bassa | risolto | `auxdata_size_mb`/`_folder_stats` fuori da try/except e seguono i symlink |
| **SRV-32** | `L8` | Bassa | risolto | Manca `encoding="utf-8"` in letture/scritture di file |
| **SRV-33** | `L29` | Bassa | risolto | Codice morto e pulizia backend |

### SRV · priorità Alta

- [x] **SRV-01** · Alta · ex `H1` — **Symlink escape nei download companion ENVI e GeoTIFF (Arbitrary File Read)**
  - **File e righe:** `docker/app/server.py:1496-1531` (`output_envi`), `docker/app/server.py:1610-1617` (`output_geotiff`)
  - **Causa radice:** `_safe_existing_output(filename)` valida solo il file principale `.nc`/`.hdf`. `output_envi()` (`comp_bin = target.with_suffix(".envi")`, `comp_hdr`, `aux_path = Path(f"{bin_path}.aux.xml")`) e `output_geotiff()` (`companion = target.with_suffix(".tif")`) verificano i file sibling solo con `.is_file()` / `.stat()`, che seguono i symlink senza verificare il containment in `OUTPUT_DIR`.
  - **Impatto / Riproduzione:** Un symlink `/data/output/scene.tif -> /etc/polymer-secrets/cred.key` (o `scene.envi` / `scene.hdr` / `.aux.xml`) con `mtime >= scene.nc` permette la lettura di file arbitrari del container via `GET /api/outputs/scene.nc/geotiff?all_bands=true` o `/envi`.
  - **Piano di fix:** Creare un helper `_safe_companion(p: Path, out_root: Path) -> Path | None` che rifiuta `p.is_symlink()` e verifica `p.resolve().is_relative_to(out_root) and p.resolve().is_file()`. Applicarlo a `comp_bin`, `comp_hdr`, `aux_path` e `companion`. Aggiungere test in `docker/tests/test_server.py`.

- [x] **SRV-02** · Alta · ex `H2` — **4 bypass di sicurezza in `validate_workdir()`**
  - **File e righe:** `docker/app/setup_status.py:317-362`
  - **Causa radice:**
    1. Confronto case-sensitive su `_POSIX_SYSTEM` e `_POSIX_TOO_BROAD`: su macOS APFS case-insensitive `"/ETC"`, `"/Etc/passwd"`, `"/system"`, `"/library"`, `"/private/etc"`, `"/users"`, `"/tmp"` passano il controllo.
    2. Doppio slash POSIX `"//home"`, `"//Users"`, `"//tmp"`, `"//Volumes"`: `str(PurePosixPath("//home"))` resta `"//home"` e aggira `_POSIX_TOO_BROAD`.
    3. Path UNC `"//attacker/share"` entra nel ramo POSIX e viene accettato.
    4. Carattere `:` non bloccato in `_BAD_CHARS`: `"/Users/alice/data:/etc/target:rw"` altera la short-syntax volume di `docker-compose.yml` (`${POLYMER_INPUT_DIR}:/data/input`).
  - **Impatto / Riproduzione:** `POST /api/workdirs` con uno qualsiasi di questi path restituisce 200 e scrive `data/config/dirs.env`, montando directory di sistema dell'host nel container root al riavvio successivo.
  - **Piano di fix:** Rifiutare subito path che iniziano con `//`; vietare `:` ovunque nei path POSIX e dopo il drive letter (`^[A-Za-z]:`) nei path Windows; confrontare `_POSIX_SYSTEM` (includendo `private`, `srv`, `cores`) e `_POSIX_TOO_BROAD` in lowercase; estendere `_BAD_CHARS` con `\u0085\u2028\u2029`. Aggiungere test in `docker/tests/test_setup_status.py` (o `test_server.py`).

- [x] **SRV-03** · Alta · ex `H3` — **Esfiltrazione credenziali su redirect (`urllib`) e broadcast globale Bearer token in `.wgetrc`**
  - **File e righe:** `docker/app/credentials.py:421-424`, `docker/app/credentials.py:491-536`
  - **Causa radice:**
    1. `urllib.request.urlopen()` in `test_earthdata()` e `test_cds()` copia gli header `Authorization: Bearer ...` e `PRIVATE-TOKEN: ...` su qualunque redirect 301/302/303/307 (anche cross-host o downgrade HTTPS→HTTP). Inoltre `test_cds(key, url=...)` non verifica `scheme == "https"`.
    2. In modalità token NASA, `earthdata_runtime_env()` scrive `header = Authorization: Bearer ...` in `WGETRC`, inviando il token a **tutti** gli host e redirect raggiunti da `wget` (es. S3 presigned URLs / CDN, causando sia leak del token sia possibili HTTP 400 da S3).
  - **Impatto / Riproduzione:** Qualsiasi 302 verso un altro host/HTTP espone le credenziali in chiaro o a terze parti.
  - **Piano di fix:** In `test_earthdata()`/`test_cds()` validare `urlparse(url).scheme == "https"`, usare `req.add_unredirected_header(...)` e installare un `HTTPRedirectHandler` custom che vieta redirect cross-host e non-HTTPS. Per `wget` in modalità token, limitare l'invio dell'header solo agli host Earthdata/NASA (o tramite wrapper script `wget` / opzione mirata) e documentare chiaramente il comportamento. Aggiungere test in `docker/tests/test_credentials.py`.

- [x] **SRV-04** · Alta · ex `H5` — **`"testserver"` abilitato in produzione (DNS rebinding) + CSRF cross-port su `localhost` + parsing `Host` permissivo**
  - **File e righe:** `docker/app/server.py:65-67`, `docker/app/server.py:108-149`
  - **Causa radice:**
    1. `"testserver"` è in `_ALLOWED_HOSTS` e `_ALLOWED_ORIGIN_HOSTS` anche in produzione: via DNS rebinding su LAN/Wi-Fi si aggirano sia il controllo `Host` sia `Origin`.
    2. `_origin_host_allowed()` controlla solo `parsed.hostname` ignorando la porta: un sito locale su `http://localhost:3000` (es. Jupyter, dev server) invia `Sec-Fetch-Site: same-site` e può fare `POST /api/shutdown` o `POST /api/inputs/upload` in `mode: "no-cors"`.
    3. Il parsing di `Host` (`host_hdr.split(":")[0]`, `split("]")[0] + "]"`) accetta `localhost:evil.com` e `[::1]junk`.
    4. Manca protezione `Sec-Fetch-Site: cross-site` sui `GET /api/*` costosi (`/envi`, `/geotiff`, `/preview`, `/api/update?force=true`).
  - **Piano di fix:** Rimuovere `"testserver"` in produzione (configurando `TestClient(server.app, base_url="http://localhost:8501")` nei test o via fixture `conftest.py`); validare `Host` con regex stretto `^(localhost|127\.0\.0\.1|\[::1\])(?::(\d{1,5}))?$` (`1 <= port <= 65535`); confrontare `Origin`/`Referer` per `netloc` completo (host+porta, rifiutando userinfo); bloccare `Sec-Fetch-Site` diverso da `("", "same-origin", "none")` su richieste mutanti e `/api/*` non di navigazione. Aggiornare `test_server.py`.

- [x] **SRV-05** · Alta · ex `H4` — **Zip-bomb bypass via `ZipInfo.file_size` falsificabile e limiti mancanti in `_safe_extract()`**
  - **File e righe:** `docker/app/uploads.py:44-59`
  - **Causa radice:** `_safe_extract()` calcola `need = sum(m.file_size for m in members)` fidandosi dell'header non verificato del central directory e chiama `zf.extractall()`. Non limita il numero di file (es. 200.000 file da 0 byte → esaurimento inode), né il rapporto di decompressione, né verifica i byte realmente estratti man mano durante lo streaming.
  - **Impatto / Riproduzione:** Uno ZIP malevolo con `file_size` falsificato o DEFLATE ad altissimo rapporto riempie il disco dell'host montato in `/data/input` prima che il controllo CRC fallisca.
  - **Piano di fix:** Sostituire `zf.extractall()` con estrazione manuale a chunk (`zf.open(m)`) in directory di staging temporanea + rename atomico; imporre limite massimo di membri (es. 20.000), rapporto massimo di compressione (es. 100:1 per archivi > 10 MB), verifica byte reali `<= m.file_size` e controllo periodico di `shutil.disk_usage()` con cleanup garantito su errore. Aggiungere test in `docker/tests/test_uploads.py`.

- [x] **SRV-06** · Alta · ex `H6` — **Redirect SSRF / downgrade HTTPS in `updater.py`**
  - **File e righe:** `docker/app/updater.py:120-141`, `docker/app/updater.py:165-174`
  - **Causa radice:** `_allowed_asset_url(dl)` valida solo l'URL iniziale, ma `_http_get_json()` usa `urllib.request.urlopen()` col redirect handler di default che segue `302 Location:` verso qualsiasi host o schema (`http://127.0.0.1`, ecc.). Gli asset GitHub usano sempre 302.
  - **Piano di fix:** Installare un `HTTPRedirectHandler` custom in `_http_get_json()` che rivalida ogni `newurl` tramite `_allowed_asset_url()` (HTTPS + `_ALLOWED_ASSET_HOSTS`), sollevando `HTTPError` se non consentito. Aggiungere test in `docker/tests/test_updater.py`.

- [x] **SRV-07** · Alta · ex `H19` — **Schema URL non validato su `upd.release_url` prima dell'inserimento in `<a href>` (rischio `javascript:` XSS)**
  - **File e righe:** `docker/app/static/app.js:3995`, `docker/app/updater.py:193`
  - **Causa radice:** `esc()` fa escape HTML ma non blocca `javascript:`/`data:`, e `updater._build_response()` si fida di `release_url` letto dal file cache su disco senza rivalidare il prefisso `https://github.com/`.
  - **Piano di fix:** Validare `release_url.startswith("https://github.com/")` in `updater.py:_build_response()` e introdurre `safeHttpUrl(u)` in `app.js` (richiedendo `/^https?:\/\//i`) prima di generare `href`. Aggiungere test in `test_updater.py`.

- [x] **SRV-08** · Alta · ex `H7` — **Race condition in `shutdown_app()`: flag scritto non atomicamente prima di cancellare i job + `aux_job` non cancellato**
  - **File e righe:** `docker/app/server.py:1646-1663`, `docker/app/server.py:583-591`
  - **Causa radice:** `.polymer_shutdown_request` viene scritto con `write_text()` (non atomico) **prima** di `await asyncio.to_thread(job_runner.cancel, None)`. Il launcher host (che fa polling ogni 0.2–0.3s) può leggere un JSON tronco o lanciare `docker compose down` prima che i job vengano cancellati e prima che la risposta HTTP 200 arrivi al browser. `aux_job.cancel()` non è mai invocato; `_schedule_self_shutdown()` non conserva un strong reference al `Task` di `asyncio.create_task`.
  - **Piano di fix:** Cancellare prima `job_runner.cancel(None)` e `aux_job.cancel()` via `asyncio.to_thread`; scrivere `.polymer_shutdown_request` atomicamente (`.tmp` + `.replace()`) in `BackgroundTask` (dopo invio HTTP 200) o al termine del cancel; conservare il riferimento al self-shutdown `Task` e segnalare un `asyncio.Event` di shutdown agli stream SSE.

- [x] **SRV-09** · Alta · ex `H8` — **Event-loop starvation in `async def upload_inputs()` e altri endpoint async**
  - **File e righe:** `docker/app/server.py:1087-1096` (`upload_inputs`), `833,844` (`test_nasa`), `873` (`test_cds`), `965-1009` (`open_host_folder`), `1022-1043` (`upload_masks`), `1502-1596` (`output_envi`/`preview`)
  - **Causa radice:** Con Uvicorn `--workers 1`, `upload_inputs()` chiama `list_inputs()` direttamente sull'event loop (camminando ricorsivamente tutte le cartelle `.SAFE`/`.SEN3` su bind-mount virtiofs/9P), congelando `/api/health`, SSE e tutte le richieste. `test_nasa` esegue 200k iterazioni PBKDF2 (~70–200 ms CPU) sull'event loop; gli altri handler fanno I/O disco / `rmtree` / `read_bytes` sincroni sull'event loop.
  - **Piano di fix:** Wrappare `list_inputs()`, `cred.read_earthdata()`, `cred.read_cds()`, `_list_masks()`, `read_bytes()`, `rmtree()` e le operazioni file di `open_host_folder` in `await asyncio.to_thread(...)`.

### SRV · priorità Media

- [x] **SRV-10** · Media · ex `M1` — **Canonicalizzazione MAC in `credentials.py`** (`docker/app/credentials.py:169,189-195`): `_decrypt_payload()` non verifica `len(salt) == 16`, `len(nonce) == 16`, `len(ct) > 0` né `base64.b64decode(..., validate=True)`: spostare byte tra fine `nonce` e inizio `ct` mantiene invariata la concatenazione `b"v1:" + salt + nonce + ct` e supera `hmac.compare_digest`. *Fix:* validare lunghezze esatte + `validate=True` (e valutare formato v2 length-prefixed/AEAD).

- [x] **SRV-11** · Media · ex `M2` — **Credenziali plaintext orfane in `/tmp/polymer_edl_*` su cancel/kill & mutazione globale `os.environ`** (`docker/app/credentials.py:391-454`, `docker/app/polymer_job.py:1823`): `SIGTERM`/`SIGKILL` saltano `TemporaryDirectory.__exit__` lasciando `.netrc`/`.wgetrc` in `/tmp/`; `os.environ` mutato senza lock. *Fix:* handler `SIGTERM` in `polymer_job.py` che pulisce ed esce `143`, sweep `/tmp/polymer_edl_*` in startup `entrypoint.sh`/`_lifespan`, `threading.RLock` in `earthdata_runtime_env()`.

- [x] **SRV-12** · Media · ex `M12` — **`.cdsapirc` plaintext & Unicode line-break / YAML injection** (`docker/app/credentials.py:239-241,463-480`): `invalid_credential_chars()` accetta `\u0085`, `\u2028`, `\u2029` (che `splitlines()` e PyYAML trattano come newline, iniettando `url:` arbitrario); chiave CDS salvata in chiaro su bind-mount host. *Fix:* rifiutare `\u0085\u2028\u2029`, quotare valori YAML in `.cdsapirc` e valutare cifratura a riposo analoga a Earthdata.

- [x] **SRV-13** · Media · ex `M5` — **7 bypass di `_redact_secrets()` + `diagnostics.json` non redatto + log caricati interamente in RAM** (`docker/app/server.py:1386-1462`): sfuggono chiavi JSON quotate (`"password": "..."`, `"Authorization": "Bearer ..."`), `.netrc` multi-riga, `key:` indentato, `access_token=...`/`*_password=...`, `Cookie:`/`Set-Cookie:`, `Bearer <jwt>` isolati, e `setup.workdirs` (username host) in `diagnostics.json`; i log sono letti per intero prima del taglio `[-500:]`. *Fix:* estendere regex, redigere `diagnostics.json` + mascherare home host, leggere solo la coda da EOF (es. 256 KiB) e usare `SpooledTemporaryFile`.

- [x] **SRV-14** · Media · ex `M7` — **`output_name` permette di sovrascrivere `/data/output/_jobs.log` (prefissi `_` / `.`)** (`docker/app/server.py:397`, `docker/app/polymer_job.py:1002-1010`): `output_name="_jobs.log"` sovrascrive il log storico con `overwrite=True` e produce file nascosti non scaricabili. *Fix:* rifiutare nomi che iniziano con `_` o `.` in `_build_job_cfg()` e `_preflight()` (valutare impatto su `test_safe_output_name_stays_in_output_folder` in `test_polymer_job.py:290` che testa `.netrc`).

- [x] **SRV-15** · Media · ex `M8` — **ZIP upload accetta dotfile nascosti / estensioni arbitrarie e lascia estrazioni parziali corrotte** (`docker/app/uploads.py:29-38,84-102`): `_extract_zip_file()` su ZIP a 1 membro permette `.hidden`/`.sh` in `/data/input`, crea `out.mkdir()` prima di validare lo ZIP e lascia file parziali su errore. *Fix:* rifiutare componenti `.`-prefixed, `..`, `\`, `/` iniziale; validare prima di creare directory; staging atomico.

- [x] **SRV-16** · Media · ex `M3` — **Race non atomica nella creazione di `cred.key`** (`docker/app/credentials.py:114-135`): due chiamate concorrenti fanno `tmp.replace(key_path)` sovrascrivendo la chiave della prima. *Fix:* creare con `os.open(..., O_WRONLY | O_CREAT | O_EXCL, 0o600)` e rileggere su `FileExistsError`.

- [x] **SRV-17** · Media · ex `M9` — **`save_workdirs()` / `clear_workdirs()` cancellano `POLYMER_PORT` / `POLYMER_DNS` da `dirs.env` (scrittura non atomica)** (`docker/app/setup_status.py:483-503`): sovrascrivono/eliminano l'intero `dirs.env`. *Fix:* preservare righe non-`POLYMER_{INPUT,OUTPUT}_DIR` e scrivere atomicamente (`.tmp` + `replace()`) con `encoding="utf-8"`.

- [x] **SRV-18** · Media · ex `M6` — **Leak multi-GB in `/data/output/_run/` su `asyncio.CancelledError` + manca pre-check spazio disco in `output_envi`/`output_geotiff`** (`docker/app/server.py:1491-1543,1604-1638`): `except Exception:` non cattura `CancelledError` (`BaseException`), lasciando `_envi_*` e `_export_*.tif` orfani su disconnect client. *Fix:* cleanup sicuro anche su `CancelledError`/thread exit + controllo spazio libero preventivo.

- [x] **SRV-19** · Media · ex `M10` — **Race su temp file fisso in `updater.py` e `save_profile()` + dimensione profilo illimitata + cache stantia con `auto_check=False`** (`docker/app/updater.py:94-101,200-212,238-276`, `docker/app/server.py:1331-1343`): temp file `.tmp` fisso senza lock e payload `ProfileReq.data` illimitato; `_build_response()` espone stato vecchio anche a update check disabilitato. *Fix:* nomi `.tmp` con token random + lock TTL in `updater.py` + cap 64 KiB sui profili + rispetto `auto_check=False` / `POLYMER_DISABLE_UPDATE_CHECK=1`.

- [x] **SRV-20** · Media · ex `M11` — **SSE `jobs_stream`: nessun `try/except`, blocco su shutdown e contesa `flock` per tab** (`docker/app/server.py:1110-1137`): ogni tab fa `poll()`+`state()`+`aux_job.status()` ogni 1.5s e blocca shutdown Uvicorn. *Fix:* solo `_poll_loop()` aggiorna uno snapshot condiviso; gestire errori in `event_gen()` e chiudere su `asyncio.Event` di shutdown.

- [x] **SRV-21** · Media · ex `M4` — **Doppio PBKDF2 (200.000 iterazioni) a ogni `/api/status` e `/api/bootstrap`** (`docker/app/credentials.py:153-157`, `docker/app/server.py:287-290`): brucia ~70–200 ms CPU su una chiave già 256-bit random. *Fix:* cache metadata `(has_earthdata, mode, login)` keyed su `(enc_mtime_ns, enc_size, key_mtime_ns)` e derivazione singola in eventuale v2.

- [x] **SRV-22** · Media · ex `M29` — **`i18n.py`: scrittura non atomica di `.polymer_lang`, errori silenziati e `_current` globale non thread-safe** (`docker/app/i18n.py:21-48,60-71`, `docker/app/server.py:629-630,669-670,1567,1591`): `save_lang()` scrive non atomicamente e ingoia eccezioni; `_current` condiviso tra thread FastAPI/quicklook. *Fix:* `.tmp` + `replace()` sotto `threading.Lock`, gestire errori in `/api/lang` e passare `lang` esplicito a `quicklook`.

### SRV · priorità Bassa

- [x] **SRV-23** · Bassa · ex `L4` — **Byte nullo nei path dà 500; symlink e `batch_id` non validati.** `%00` nei path param solleva HTTP 500 `ValueError` su `.resolve()`; `upload_masks`/`delete_mask`/`delete_profile` agiscono sul target di eventuali symlink interni; `batch_id` senza validazione regex (`docker/app/server.py:194,901,1033,1052,1101,1123,1218,1363`).

- [x] **SRV-24** · Bassa · ex `L2` — **Browsing cartelle dentro `_run`/nascoste e symlink fuori radice.** `_resolve_browse_dir()` permette browsing/creazione dentro `_run` e cartelle nascoste (`docker/app/server.py:897-943`); `browse_folders()` elenca symlink fuori root.

- [x] **SRV-25** · Bassa · ex `L3` — **`create_folder` accetta caratteri non validi e dà 500 se esiste un file.** `create_folder()` accetta `\` e control char su Linux e ritorna 500 se esiste un file omonimo (`docker/app/server.py:933-943`).

- [x] **SRV-26** · Bassa · ex `L9` — **`test_nasa`/`test_cds` non validano i caratteri delle credenziali.** `test_nasa()` e `test_cds()` non chiamano `cred.invalid_credential_chars()` prima del test (`docker/app/server.py:828-851,871-877`).

- [x] **SRV-27** · Bassa · ex `L10` — **`NaN`/`Infinity` in `parse_advanced`/`gsw_threshold` causano HTTP 500.** `NaN`/`Infinity` in `parse_advanced()` e `gsw_threshold` (causano HTTP 500 in serializzazione JSON), `bool` in `multiprocessing`, e compatibilità Python 3.11 su backslash in f-string (`docker/app/server.py:157-172,355-386,954`).

- [x] **SRV-28** · Bassa · ex `L1` — **Parser `.netrc` legacy ignora i commenti e si sfasa.** Parser legacy `.netrc` (`docker/app/credentials.py:244-259`): non ignora `#` e usa stride fisso 2 (si sfasa su `default`/`macdef`). Passare a `netrc.netrc()`.

- [x] **SRV-29** · Bassa · ex `L5` — **`cleanup_storage` incoerente con `storage_summary`.** `cleanup_storage()` vs `storage_summary()` mismatch su sottocartelle `ANCILLARY_DIR`, cancellazione `ancillary`/`gsw_cache` durante job attivi, euristica `aux_active` senza check PID vivo, `p.stat()` che segue symlink (`docker/app/setup_status.py:394-480`).

- [x] **SRV-30** · Bassa · ex `L6` — **`list_input_products` senza gestione di `OSError`.** `list_input_products()` senza `try/except OSError` e non salta sottocartelle nascoste `.`-prefixed in `GRANULE/` (`docker/app/setup_status.py:126-147`).

- [x] **SRV-31** · Bassa · ex `L7` — **`auxdata_size_mb`/`_folder_stats` fuori da try/except e seguono i symlink.** `auxdata_size_mb()` e `_folder_stats()` eseguono `rglob("*")` fuori dal `try/except OSError` e seguono symlink (`docker/app/setup_status.py:106-123,364-380`).

- [x] **SRV-32** · Bassa · ex `L8` — **Manca `encoding="utf-8"` in letture/scritture di file.** Manca `encoding="utf-8"` su letture/scritture di `LICENCE.TXT` (87 byte non-ASCII), `dirs.env` e log (`docker/app/server.py:647,654,661,1427,1433,1451`, `docker/app/setup_status.py:298,498,512`).

- [x] **SRV-33** · Bassa · ex `L29` — **Codice morto e pulizia backend.** Dead code & pulizia backend minore: `AUXDATA_SENTINEL`, `overall_ready`, `save_uploads`, `chime_data_uri`, `_list_masks()` duplicato, docstring/click di `sound.py`, pre-spooling `/tmp` di Starlette su upload multi-GB.

---

## 2. Pipeline scientifica, job runner e quicklook (`PIP`)

*Ambito:* `polymer_job.py`, `job_runner.py`, `aux_job.py`, `benchmark.py`, `quicklook.py` e le patch locali in `polymer/`.

| Codice | Ex | Priorità | Stato | Titolo |
|---|---|---|---|---|
| **PIP-01** | `C1` | Critica | risolto | RCE via `eval()` su `weights_corr` / `weights_oc` |
| **PIP-02** | `C2` | Critica | risolto | OS Command Injection e perdita dati su spazi/parentesi in `polymer/utils.py:safemove()` |
| **PIP-03** | `C3` | Critica | risolto | Crash garantito con `v4_dataset_preset="all"`, `uncertainties=1` su 7/9 sensori v4 e `partial >= 1` |
| **PIP-04** | `H13` | Alta | risolto | Maschere esterne NetCDF con `_FillValue = 0` mascherano il 100% della scena + bug GDAL/rasterio fallback |
| **PIP-05** | `H12` | Alta | risolto | `ancillary = "none"` fa fallback silenzioso su `Ancillary_NASA()` su 6 sensori v4 e crasha v5 PACE_OCI/HYPSO |
| **PIP-06** | `H14` | Alta | risolto | `aux_job.clear_stale_locks()` cancella i file `.tmp` GSW attivi sotto `/data/auxdata/gsw/` |
| **PIP-07** | `H10` | Alta | risolto | RAM watchdog si auto-uccide prima di `SIGKILL`, lascia worker orfani e bypassa il limite RAM aggregato in parallelo |
| **PIP-08** | `H16` | Alta | aperto | API NumPy 2.x rimosse in `polymer/` (`np.fromstring` binario) e `Level1_ASCII` rotto per MODIS/VIIRS/SeaWiFS |
| **PIP-09** | `H9` | Alta | risolto | Output HDF4 rotti in `quicklook.py`: `list_2d_vars()` ritorna sempre `[]` e `_open_hdf4()` va in OOM |
| **PIP-10** | `H11` | Alta | risolto | Bug di georeferenziazione e resampling in `quicklook.py`: swath ruotati (PRISMA), antimeridiano ±180° e shift di 0.5… |
| **PIP-11** | `H15` | Alta | risolto | `job_runner.enqueue()` e `server.enqueue_jobs()` ignorano il limite `max_cores` |
| **PIP-12** | `M13` | Media | risolto | `Level1_NETCDF` (SNAP NetCDF) disattiva il landmask con `landmask="mask"` e `_is_snap_netcdf_v4` classifica ogni… |
| **PIP-13** | `M18` | Media | risolto | Incoerenze crop/regioni/preflight in `polymer_job.py` |
| **PIP-14** | `M16` | Media | risolto | Scritture non atomiche, `clear()` senza lock e stato corrotto in `aux_job.py` / `job_runner.py` |
| **PIP-15** | `M15` | Media | risolto | `_pid_alive()` falso positivo su race `/proc` e riutilizzo PID tra job |
| **PIP-16** | `M17` | Media | risolto | `multiprocessing = 1` non ridotto a `0` nel bilanciamento (2× RAM, più lento di `0`) + incoerenza `slots` vs… |
| **PIP-17** | `M19` | Media | risolto | `benchmark.py`: nessun timeout su `pool.map()` (rischio blocco permanente `_BENCH_LOCK`), TOCTOU con… |
| **PIP-18** | `M20` | Media | risolto | `quicklook.py`: picchi RAM multi-GB, `/tmp` overlayfs esauribile in `_warp_multiband_gdal`, collisioni temp-file tra… |
| **PIP-19** | `M14` | Media | risolto | Progresso blocchi v4 salta a 100% con `mp > 0` e fase `"meteo"` blocca ETA/progresso in v5 e post-download v4 |
| **PIP-20** | `L17` | Bassa | parziale | Race su batch paralleli con stessa data meteo e lock orfani |
| **PIP-21** | `L13` | Bassa | risolto | `ram_stop_ev` non fermato sui return di errore di `run()` |
| **PIP-22** | `L16` | Bassa | risolto | PACE_OCI + incertezze senza `DIR_STATIC`; Dask Client non chiuso |
| **PIP-23** | `L14` | Bassa | risolto | `flock` tenuto durante `sleep`; storia salva il sensore "auto" |
| **PIP-24** | `L12` | Bassa | non si fa | `setdefault` dei `*_NUM_THREADS` è inefficace in Docker |
| **PIP-25** | `L15` | Bassa | risolto | `benchmark._with_staleness` non gestisce `benchmark.json` corrotto |
| **PIP-26** | `L11` | Bassa | risolto | Parametri v4-only marcati "both" e override bande su PACE_OCI |

### PIP · priorità Critica

- [x] **PIP-01** · Critica · ex `C1` — **RCE via `eval()` su `weights_corr` / `weights_oc`**
  - **File modificati:** `polymer/params.py:1099-1120`, `docker/app/polymer_job.py:651-675,1385-1389,1931`, `docker/app/server.py:48-52,356`, `docker/tests/test_polymer_job.py:1260-1305`
  - **Problema originale:** `Params.finalize()` eseguiva `eval()` su valori stringa di `weights_corr` e `weights_oc`, raggiungibili tramite API, `advanced_text` e profili JSON.
  - **Fix applicata:** Rimosso `eval()` in `polymer/params.py` (ora solleva `ValueError` su `str`, mantenendo sequenze numeriche e callable); aggiunta `validate_weights()` chiamata in `server.py:_build_job_cfg()`, `polymer_job.py:_preflight()` e `polymer_job.py:run()`.
  - **Test aggiunti:** `test_validate_weights_and_params_no_eval` (validazione input, AST zero-`eval` su `polymer/params.py` + test runtime di `Params.finalize()`).

- [x] **PIP-02** · Critica · ex `C2` — **OS Command Injection e perdita dati su spazi/parentesi in `polymer/utils.py:safemove()`**
  - **File modificati:** `polymer/utils.py:7-9,32-58`, `docker/app/polymer_job.py:1046-1057,1230-1233`, `docker/app/server.py:395-404`, `docker/tests/test_polymer_job.py:1308-1359`
  - **Problema originale:** `safemove()` eseguiva `os.system('mv {} {}'.format(A, B))` senza quoting, permettendo RCE tramite metacaratteri nel nome file e causando perdita del `.tmp` elaborato su file con spazi o parentesi.
  - **Fix applicata:** Sostituito `os.system('mv ...')` con `_move_atomic()` basato su `os.replace()` + fallback `shutil.move()` su `EXDEV`; rifiutati/rimossi caratteri di controllo ASCII (`\x00-\x1f`, `\x7f`) in `output_name` (`server.py`, `_preflight()`, `safe_output_name()`).
  - **Test aggiunti:** `test_safemove_handles_spaces_and_shell_metacharacters`.

- [x] **PIP-03** · Critica · ex `C3` — **Crash garantito con `v4_dataset_preset="all"`, `uncertainties=1` su 7/9 sensori v4 e `partial >= 1`**
  - **File modificati:** `docker/app/polymer_job.py:75-91,468-473,1392-1461`, `docker/app/i18n.py:1107-1110,1686-1689`, `docker/tests/test_polymer_job.py:1362-1487`
  - **Problema originale:** `resolve_v4_datasets()` aggiungeva sempre `uncertainty_datasets` con `preset="all"` anche con `uncertainties=0` (crash al blocco 1); `uncertainties=1` crashava con `AttributeError: Ltyp` su tutti i sensori v4 tranne OLCI `.SEN3` e MSI `.SAFE`; `partial >= 1` crashava con `datasets` default.
  - **Fix applicata:** `uncertainty_datasets` inclusi solo se `want_unc` è True; `_preflight()` blocca `uncertainties=1` su tutti i sensori/formati v4 non supportati, blocca dataset `*_unc` espliciti senza `uncertainties=1`, e richiede lista esplicita pre-ottimizzazione per `partial >= 1`.
  - **Test aggiunti:** `test_v4_dataset_preset_all_and_uncertainties_and_partial_preflight`.

### PIP · priorità Alta

- [x] **PIP-04** · Alta · ex `H13` — **Maschere esterne NetCDF con `_FillValue = 0` mascherano il 100% della scena + bug GDAL/rasterio fallback**
  - **File e righe:** `docker/app/polymer_job.py:680-693,753-781`
  - **Causa radice:**
    1. `xr.open_dataset()` usa `mask_and_scale=True` di default: se la maschera ha `_FillValue = 0` (standard SNAP/GDAL/QGIS), ogni `0` diventa `NaN` e `(arr != 0)` valuta `NaN != 0` come `True` → **100% dei pixel mascherati**.
    2. Nel fallback `gdal` (righe 688–693), `var_name` è ignorato, `ds.ReadAsArray()` legge tutte le bande come 3D fallendo su GeoTIFF multi-banda, e `ds` non è mai chiuso.
    3. Nel ramo `rasterio` (riga 685), `var_name="0"` passa `.isdigit()` e crasha `src.read(0)` con `IndexError`.
  - **Piano di fix:** Aprire maschere NetCDF con `mask_and_scale=False` e valutare `np.isfinite(arr) & (arr != 0)`; validare `bidx >= 1` in entrambi i rami; usare `ds.GetRasterBand(bidx).ReadAsArray()` e `ds = None` nel ramo GDAL. Aggiungere test in `test_polymer_job.py`.

- [x] **PIP-05** · Alta · ex `H12` — **`ancillary = "none"` fa fallback silenzioso su `Ancillary_NASA()` su 6 sensori v4 e crasha v5 PACE_OCI/HYPSO**
  - **File e righe:** `docker/app/polymer_job.py:891-893,996-997,1229-1254,1430-1439`, `docker/app/params_schema.py:58-60`, `polymer/level1_{nasa,landsat8,hico,msi,netcdf}.py`, `polymer/main_v5.py:303-304`
  - **Causa radice:** `build_ancillary("none")` ritorna `None`, quindi `build_level1()` omette `ancillary=`. Ma i reader upstream `Level1_NASA` (MODIS/VIIRS/SeaWiFS), `Level1_OLI` (Landsat-8), `Level1_HICO`, `Level1_MSI` e `Level1_NETCDF` (MSI) istanziano `Ancillary_NASA()` quando `ancillary is None`. `_preflight()` blocca solo PRISMA. In v5, PACE_OCI e HYPSO non hanno meteo embedded e falliscono con `ancillary="none"` nonostante i messaggi citino `"built-in climatologies ('none')"`.
  - **Piano di fix:** In `_preflight()`, bloccare `ancillary="none"` per tutti i sensori privi di meteo embedded (`modis`, `viirs`, `seawifs`, `landsat8`, `hico`, `msi`, `prisma` in v4; `pace_oci`, `hypso` in v5) suggerendo `ECMWFT` (MSI), `NASA` o `ERA5`, e correggere i testi di errore/help. Aggiornare/aggiungere test in `test_polymer_job.py`.

- [x] **PIP-06** · Alta · ex `H14` — **`aux_job.clear_stale_locks()` cancella i file `.tmp` GSW attivi sotto `/data/auxdata/gsw/`**
  - **File e righe:** `docker/app/aux_job.py:34,90,181-200,234,238`, `polymer/gsw.py:77,91`
  - **Causa radice:** `AUXDATA_DIR` punta a `/data/auxdata` (genitore di `static/`, `gsw/` e `masks/`). `clear_stale_locks()` fa `AUXDATA_DIR.rglob("*.tmp")` e cancella qualsiasi `.nc.tmp` che un job Polymer sta scaricando in `/data/auxdata/gsw/`.
  - **Piano di fix:** Limitare `clear_stale_locks()` alla directory statica (`DIR_POLYMER_AUXDATA`, es. `AUXDATA_DIR / "static"` se presente, evitando `gsw/` e `masks/`). Aggiungere test in `test_aux_job.py`.

- [x] **PIP-07** · Alta · ex `H10` — **RAM watchdog si auto-uccide prima di `SIGKILL`, lascia worker orfani e bypassa il limite RAM aggregato in parallelo**
  - **File e righe:** `docker/app/polymer_job.py:1680-1748,1777,1893-1894`, `docker/app/job_runner.py:387-388,592-603,613-630`, `docker/app/aux_job.py:165-174`
  - **Causa radice:**
    1. `_start_ram_watchdog()` invia `os.killpg(pgid, SIGTERM)` al proprio gruppo: il processo leader muore subito con disposition di default, uccidendo il thread watchdog prima della finestra di 2s e della escalation `SIGKILL`. Worker Cython/Dask che ritardano `SIGTERM` sopravvivono; `job_runner.poll()` vede `_pid_alive(leader) == False`, salta `_kill_process_group()` e avvia il job successivo mentre i vecchi worker occupano ancora GB di RAM.
    2. Stesso bug in `job_runner._kill_process_group()` e `aux_job.cancel()`: escono dal loop appena `_pid_alive(leader)` è `False` invece di verificare il gruppo con `os.killpg(pgid, 0)` (e `os.getpgid(pid)` fallisce dopo il reaping del leader, mentre `pgid == pid` grazie a `start_new_session=True`).
    3. In parallelo ogni job riceve l'intero `max_ram_gb` (3 job × 5 GB con limite 12 GB non attivano mai il watchdog).
    4. `_process_group_pss_kb()` non ha fallback `VmRSS` se `smaps_rollup` non è leggibile; in esecuzione CLI diretta `killpg(os.getpgrp())` ucciderebbe la shell chiamante.
  - **Piano di fix:** Nel watchdog verificare `os.getpgrp() == os.getpid()`, ignorare `SIGTERM` durante la sequenza di abort (o segnalare prima i figli, attendere 2s, `SIGKILL` ai figli, poi `os._exit(1)`), aggiungere fallback `VmRSS`; in `job_runner`/`aux_job` segnalare `pgid = pid` verificando l'esistenza del gruppo via `os.killpg(pgid, 0)`; monitorare la somma PSS aggregata di tutti gli active `pgid` in `job_runner.poll()`. Aggiungere test dedicati.

- [ ] **PIP-08** · Alta · ex `H16` — **API NumPy 2.x rimosse in `polymer/` (`np.fromstring` binario) e `Level1_ASCII` rotto per MODIS/VIIRS/SeaWiFS**
  - **File e righe:** `polymer/globe.py:76`, `polymer/srtm.py:39`, `polymer/level1_ascii.py:151-154,312,320`
  - **Causa radice:**
    1. Con NumPy 2.3.5 / 2.5.5, `np.fromstring(..., dtype=...)` su `bytes` è rimosso (`ValueError`), rompendo `GLOBE.read_tile()` e `SRTM3`/`read_hgt()`.
    2. In `polymer/level1_ascii.py`: riga 312 ha il typo `tau_r_seadas_virrsn` (`NameError` su MODIS/VIIRS/SeaWiFS), righe 151–154 accedono a `self.F0_band_names`/`self.wav_band_names` non inizializzati (`AttributeError`), e riga 320 legge `DETECTOR_INDEX` escluso da `usecols` (`KeyError`).
  - **Piano di fix:** Sostituire `np.fromstring` con `np.frombuffer(..., dtype=...).copy()` in `polymer/globe.py:76` e `polymer/srtm.py:39`; correggere il typo `tau_r_seadas_viirsn` e gestire `F0`/`LAMBDA0`/`DETECTOR_INDEX` in `polymer/level1_ascii.py`. Aggiungere regression test in `test_synthetic_sensors.py` / `test_polymer_job.py` e aggiornare `CLAUDE.md` per documentare le patch locali in `polymer/`.

- [x] **PIP-09** · Alta · ex `H9` — **Output HDF4 rotti in `quicklook.py`: `list_2d_vars()` ritorna sempre `[]` e `_open_hdf4()` va in OOM**
  - **File e righe:** `docker/app/quicklook.py:42-76,92-110,165-173`, `polymer/level2_hdf.py:111,133`
  - **Causa radice:**
    1. `Level2_HDF` crea ogni SDS senza nomi di dimensione condivisi (`fakeDim0/fakeDim1`, `fakeDim2/fakeDim3`...). `_open_hdf4()` mantiene quei nomi distinti, quindi `_is_spatial_2d()` (`dims <= _SPATIAL_DIMS or dims == set(ds.dims)`) è sempre `False` su HDF4 multi-variabile → `list_2d_vars()` ritorna `[]` e le preview non-RGB falliscono.
    2. `_open_hdf4()` chiama `sds.get()` su **tutti** gli SDS in RAM anche solo per elencare le variabili (MSI 10m ≈ 8.7 GB → OOM).
    3. Cast di `bitmask`/`flags` a `float32`, mancata chiamata a `sds.endaccess()`, potenziale `TypeError` su `float(slope)` se `pyhdf` restituisce una lista di 1 elemento.
  - **Piano di fix:** Branch metadata-only in `list_2d_vars()` tramite `sd.datasets()` (zero `sds.get()`); normalizzare dimensioni 2D HDF4 condividenti `(h, w)` a `("height", "width")`; caricare selettivamente solo le variabili richieste in `_open_hdf4()`; chiamare `sds.endaccess()`; preservare dtype intero per `bitmask`/`flags`; estrarre scalari da liste/array 1-elemento prima di `float()`. Aggiungere test in `test_quicklook.py`.

- [x] **PIP-10** · Alta · ex `H11` — **Bug di georeferenziazione e resampling in `quicklook.py`: swath ruotati (PRISMA), antimeridiano ±180° e shift di 0.5 pixel in GDAL**
  - **File e righe:** `docker/app/quicklook.py:529-531,567-598` (`_warp_multiband_gdal`), `744-758` (`_build_north_up_resampler`), `1070-1108` (`_write_gdal_pam_aux_xml`)
  - **Causa radice:**
    1. In `_build_north_up_resampler(metric_aspect=False)` (usato da `export_geotiff`), `step_lat`/`step_lon` calcolano solo `diff(lat_full, axis=0)` e `diff(lon_full, axis=1)` invece di `np.hypot(dlat, dlon * cos_lat)` su entrambi gli assi: su swath ruotati come PRISMA/HICO il passo è sottostimato 5–10× → strisce/buchi NaN nel GeoTIFF (inoltre alloca ~1.9 GB su MSI 10m diffando `lat_full`/`lon_full` non-strided).
    2. `_warp_multiband_gdal()` e `_write_gdal_pam_aux_xml()` normalizzano `lon` a `[-180, +180]` senza unwrap antimeridiano → una scena a cavallo di ±180° esplode a un raster largo 360° (OOM/corruzione).
    3. `_warp_multiband_gdal()` imposta `GEOLOCATION` senza `GEOREFERENCING_CONVENTION=PIXEL_CENTER` (GDAL assume `TOP_LEFT_CORNER` → shift sistematico di 0.5 pixel).
  - **Piano di fix:** Calcolare `step` con `np.hypot` su entrambi gli assi usando array mascherati/unwrapped per entrambi i rami di `_build_north_up_resampler`; aggiungere `"GEOREFERENCING_CONVENTION": "PIXEL_CENTER"` in `_warp_multiband_gdal()`; rilevare e fare unwrap `[0, 360]` su scene che attraversano ±180° in `_warp_multiband_gdal()` e `_write_gdal_pam_aux_xml()`. Aggiungere test in `test_quicklook.py`.

- [x] **PIP-11** · Alta · ex `H15` — **`job_runner.enqueue()` e `server.enqueue_jobs()` ignorano il limite `max_cores`**
  - **File e righe:** `docker/app/job_runner.py:448-460`, `docker/app/server.py:1181-1202,1297`
  - **Causa radice:** `job_runner.enqueue()` applica solo `MAX_WORKERS_HARD_CAP` (32) e forza `max(2, val)` in parallelo, ignorando `max_cores` configurato in Settings e persistendo il valore non clampato in `settings.json`. Stessa omissione in `server.py:enqueue_jobs()` e `preflight_jobs()`.
  - **Piano di fix:** Dentro `with _Lock():` in `job_runner.enqueue()` leggere `_normalize_resource_settings(s)["max_cores"]` e clampare `max(1, min(val, MAX_WORKERS_HARD_CAP, max_cores))`; spostare la lettura `max_cores` dentro `_Lock()` anche in `set_max_workers()`; applicare lo stesso clamp in `server.py:enqueue_jobs()` e `preflight_jobs()`. Aggiungere test in `test_job_runner.py` e `test_server.py`.

### PIP · priorità Media

- [x] **PIP-12** · Media · ex `M13` — **`Level1_NETCDF` (SNAP NetCDF) disattiva il landmask con `landmask="mask"` e `_is_snap_netcdf_v4` classifica ogni `.nc` sconosciuto come SNAP** (`docker/app/polymer_job.py:394-400,548-562,904-912,1421-1428`, `polymer/level1_netcdf.py:49`): default upstream è `landmask=None`, non `'default'`. *Fix:* passare `landmask="default"` a `Level1_NETCDF` quando `_land_mode == "mask"`; restringere `_is_snap_netcdf_v4` (o ispezionare attributi globali NetCDF) evitando falsi positivi su `.nc` generici.

- [x] **PIP-13** · Media · ex `M18` — **Incoerenze crop/regioni/preflight in `polymer_job.py`** (`docker/app/polymer_job.py:790-817,1016-1052,1175-1338,1864-1879`, `polymer/level1_msi.py:90-93,342-360`): `custom_mask_regions` non traslate per `sline`/`scol` né validate; `build_v5_roi()` crasha su `""` e ignora `eline < -1`; manca check multipli di 3/6 per crop MSI 20m/10m e validazione `resolution`; v5 preflight non autodetecta sensori su `sensor="auto"`; `preset`/`fmt`/`landmask` non validati in preflight. *Fix:* aggiungere validazioni in `_preflight()`, sistemare `build_v5_roi()` e gestire/avvisare offset `sline`/`scol` sulle regioni.

- [x] **PIP-14** · Media · ex `M16` — **Scritture non atomiche, `clear()` senza lock e stato corrotto in `aux_job.py` / `job_runner.py`** (`docker/app/aux_job.py:102-155,176,231,242`, `docker/app/job_runner.py:612-642`): `aux_job` scrive non atomicamente, `clear()` non prende `auxdata.lock` né blocca download attivi, `elapsed_s` cresce anche dopo la fine; in `job_runner.poll()` un'eccezione in `_start(q[0])` non rimuove `q[0]` bloccando la coda in loop infinito. *Fix:* scritture atomiche, lock e guard in `clear()`, salvataggio `elapsed_s` in `RESULT`, validazione schema JSON e pop+record errore se `_start()` fallisce.

- [x] **PIP-15** · Media · ex `M15` — **`_pid_alive()` falso positivo su race `/proc` e riutilizzo PID tra job** (`docker/app/job_runner.py:90-110`, `docker/app/aux_job.py:55-71`): `except Exception: return True` segnala vivi processi terminati; `job_runner` non verifica `--run-id` in `/proc/<pid>/cmdline`. *Fix:* ritornare `False` su `FileNotFoundError`/`ProcessLookupError` se `/proc` esiste e verificare `run_id` nella cmdline.

- [x] **PIP-16** · Media · ex `M17` — **`multiprocessing = 1` non ridotto a `0` nel bilanciamento (2× RAM, più lento di `0`) + incoerenza `slots` vs `max_workers` + `mp < -1`** (`docker/app/job_runner.py:249,397-413`, `docker/app/polymer_job.py:328,339-344`, `docker/app/benchmark.py:358-359`): `mp=1` spawna un worker separato peggiorando RAM e tempi; `mp < -1` crasha v5 `Client`. *Fix:* ridurre `mp == 1` a `0` quando `per_job <= 1`, raccomandare `0` invece di `1` su 1-core, clampare `mp < -1` e allineare il divisore tra stima e runtime.

- [x] **PIP-17** · Media · ex `M19` — **`benchmark.py`: nessun timeout su `pool.map()` (rischio blocco permanente `_BENCH_LOCK`), TOCTOU con `enqueue_jobs()`, mutazione `os.environ` e lettura disco falsata dalla page cache** (`docker/app/benchmark.py:245-266,485-597`, `docker/app/server.py:1182-1220`): senza `posix_fadvise(POSIX_FADV_DONTNEED)` misura la RAM invece del disco. *Fix:* `pool.map_async(...).get(timeout=...)` + `pool.terminate()`, mutua esclusione coordinata con `job_runner._Lock()`, e `os.posix_fadvise` dopo `fsync()`.

- [x] **PIP-18** · Media · ex `M20` — **`quicklook.py`: picchi RAM multi-GB, `/tmp` overlayfs esauribile in `_warp_multiband_gdal`, collisioni temp-file tra thread, crash su `cwav` tutto-NaN e flag summary fuorviante** (`docker/app/quicklook.py:179-198,309-391,481-501,535-538,680-681,814,953-958,1138-1140`): `_find_lat_lon()` carica tutto `float64` prima dello stride; `make_flags_png()` alloca `int64` e conta `THICK_AEROSOL`/`HIGH_AIR_MASS`/`POSTFILTER` come `"Valid water"`; `TemporaryDirectory()` usa `/tmp` (multi-GB); temp name usa solo `os.getpid()`; `np.nanargmin` crasha su `cwav` all-NaN; arrotondamento `int(round(f))` collide su iperspettrali densi. *Fix:* slicing lazy con ceiling stride, `int32` + bucket/categoria per flag rigettati, `dir=out_tif.parent`, UUID nei temp file, guard `np.any(np.isfinite(vals))` e conservazione lunghezze d'onda esatte.

- [x] **PIP-19** · Media · ex `M14` — **Progresso blocchi v4 salta a 100% con `mp > 0` e fase `"meteo"` blocca ETA/progresso in v5 e post-download v4** (`docker/app/job_runner.py:57,735-754,817-826,944-970`, `polymer/main.py:440-445`): `Processing block:` viene stampato al queueing nel Pool e non al completamento; inoltre `"download"` + `"meteo"` viene controllato prima delle fasi successive, tenendo v5 bloccato su `"meteo"` fino alla fine; `_compute_batch_progress()` non limita gli slot se `max_workers` scende sotto `len(active_views)`. *Fix:* priorità alle fasi post-download (o analisi coda log), capping/logging completamento blocchi reali, e scheduler batch coerente con `w`.

### PIP · priorità Bassa

- [ ] **PIP-20** · Bassa · ex `L17` — **Race su batch paralleli con stessa data meteo e lock orfani.** Race upstream su batch paralleli con stessa data meteo (`polymer/ancillary.py:371-373` `.lock`, `polymer/ancillary_era5.py:146-175` `.tmp` condiviso) + `clear_stale_locks()` non pulisce `.lock` orfani in `/data/ancillary/METEO/`; chiarire quantizzazione `float32` di lat/lon nei cubi ENVI (`quicklook.py:1148`).

- [x] **PIP-21** · Bassa · ex `L13` — **`ram_stop_ev` non fermato sui return di errore di `run()`.** `ram_stop_ev.set()` non chiamato sui return di errore in `polymer_job.run()` (`docker/app/polymer_job.py:1777,1798-1894`): wrappare in `try/finally`.

- [x] **PIP-22** · Bassa · ex `L16` — **PACE_OCI + incertezze senza `DIR_STATIC`; Dask Client non chiuso.** `PACE_OCI` con `uncertainties=1` richiede `DIR_STATIC` non impostato in `docker/Dockerfile` (`polymer/uncertainties.py:110`); `Dask Client` non chiuso con `with`/`.close()` in `polymer/main_v5.py:135-143`.

- [x] **PIP-23** · Bassa · ex `L14` — **`flock` tenuto durante `sleep`; storia salva il sensore "auto".** `flock` globale tenuto durante `time.sleep()` in `job_runner.py:607,620-626,667`, e storia/ETA salva `"sensor": "auto"` grezzo (`job_runner.py:533,874`).

- [ ] **PIP-24** · Bassa · ex `L12` — **`setdefault` dei `*_NUM_THREADS` è inefficace in Docker.** `os.environ.setdefault("*_NUM_THREADS", threads)` è no-op in Docker perché `Dockerfile:85-88` pre-imposta `=1` (`docker/app/polymer_job.py:1772-1776`).

- [x] **PIP-25** · Bassa · ex `L15` — **`benchmark._with_staleness` non gestisce `benchmark.json` corrotto.** `benchmark._with_staleness()` non cattura tipi corrotti in `benchmark.json` (`docker/app/benchmark.py:459-462`).

- [x] **PIP-26** · Bassa · ex `L11` — **Parametri v4-only marcati "both" e override bande su PACE_OCI.** Parametri v4-only (`glint_precorrection`, `thres_Rcloud`, `thres_Rcloud_std`, `altitude`, `partial`, `BITMASK_REJECT`) marcati `"api": "both"` in `docker/app/params_schema.py:178-220`; in `polymer/main_v5.py:179-189` override parziale di `bands_corr`/`bands_oc`/`bands_rw` su PACE_OCI può causare `AssertionError`.

---

## 3. Interfaccia web (frontend) (`WEB`)

*Ambito:* `app.js`, `style.css`, `index.html`, testi tradotti dell'interfaccia, accessibilità.

| Codice | Ex | Priorità | Stato | Titolo |
|---|---|---|---|---|
| **WEB-01** | `H17` | Alta | risolto | `ReferenceError: saveFormDraft is not defined` rompe "Applica impostazioni consigliate" del benchmark |
| **WEB-02** | `H20` | Alta | risolto | `max_workers` non limitato a 32 + errori FastAPI 422 mostrati come `"[object Object]"` |
| **WEB-03** | `H18` | Alta | risolto | Timestamp dell'ultimo benchmark mostra sempre "Mai controllato" / "Not checked yet" |
| **WEB-04** | `H21` | Alta | risolto | Contrasto gravemente insufficiente su `.btn-danger` in dark mode (2.73:1 — fallisce WCAG AA) |
| **WEB-05** | `M27` | Media | risolto | `#live-workers` stantio dopo il clamp; Markdown letterale in Step 2; pulsanti ENVI e GeoTIFF cliccabili nei Risultati |
| **WEB-06** | `M22` | Media | risolto | `localStorage` draft e profili sovrascrivono i nuovi Settings (`default_multiprocessing` / `max_cores`) |
| **WEB-07** | `M24` | Media | risolto | Fallback `multiprocessing ?? -1` (rischio OOM) e clamp mancante per `< -1` |
| **WEB-08** | `M21` | Media | risolto | Race asincrone e `TypeError` nel modale Cartelle (`wd-save`, `loadFolderBrowser`, `wd-create`, `wd-paste`) |
| **WEB-09** | `M23` | Media | risolto | Corruzione `dirtyParams` / preset al ricaricamento dalla cronologia e auto-espansione Bitmask su `landmask="process"` |
| **WEB-10** | `M25` | Media | risolto | Telemetria spazio disco obsoleta dopo Cleanup e Upload + `uploadFiles` error/abort |
| **WEB-11** | `M26` | Media | risolto | SSE client senza backoff/banner offline, rimpiazzi `innerHTML` distruttivi ogni 1.5s, `fetchJobLog` out-of-order e… |
| **WEB-12** | `M28` | Media | risolto | Difetti di accessibilità WCAG/ARIA/tastiera |
| **WEB-13** | `L19` | Bassa | risolto | Edge case di form e stato in `app.js` |
| **WEB-14** | `L18` | Bassa | risolto | Edge case di `inlineMd`/modali/escape e header di sicurezza HTTP mancanti |
| **WEB-15** | `L21` | Bassa | risolto | Localizzazione: refusi, plurali e chiavi inutilizzate |
| **WEB-16** | `L20` | Bassa | risolto | CSS: contrasto `--muted`, overflow benchmark, regole morte |
| **WEB-17** | `I1` | Bassa | risolto | Modularizzazione di `docker/app/static/app.js` (5.623 righe) + linting/test JS in CI |

### WEB · priorità Alta

- [x] **WEB-01** · Alta · ex `H17` — **`ReferenceError: saveFormDraft is not defined` rompe "Applica impostazioni consigliate" del benchmark**
  - **File e righe:** `docker/app/static/app.js:4774-4816` (riga 4804; funzione reale: `scheduleDraftSave()` a riga 1140)
  - **Causa radice:** Dopo `POST /api/settings/benchmark/apply`, riga 4804 invoca `saveFormDraft()` inesistente → eccezione `ReferenceError`, toast rosso di errore, mancato salvataggio del draft in `localStorage`. Inoltre riga 4800 imposta `maxWorkers = 1` se `bw <= 1`, incoerente con `defaultForm()`/`renderStepReview()`.
  - **Piano di fix:** Sostituire `saveFormDraft()` con `scheduleDraftSave()` e rendere coerente il valore `maxWorkers` (`bw > 1 ? Math.min(32, bw) : Math.max(2, Math.min(32, effectiveMaxCores()))` o coerente col backend). Verificare con `node --check`.

- [x] **WEB-02** · Alta · ex `H20` — **`max_workers` non limitato a 32 + errori FastAPI 422 mostrati come `"[object Object]"`**
  - **File e righe:** `docker/app/static/app.js:396-410,507-512,3092,3150,3331,4125` vs `docker/app/server.py:450,460,465,490`
  - **Causa radice:** `server.py` limita `max_workers <= 32` e `CreateFolderReq.name <= 120`, ma la UI non applica questi limiti. Quando Pydantic risponde 422, `data.detail` è un array di oggetti che `String(detail)` trasforma in `"[object Object]"`.
  - **Piano di fix:** Formattare `Array.isArray(detail)` in `api()` e `serverDetail()`; applicare `Math.min(32, effectiveMaxCores())` a `maxW`, `estimateRunResources()` e `#live-workers`; aggiungere `maxlength="120"` a `#wd-newfolder`.

- [x] **WEB-03** · Alta · ex `H18` — **Timestamp dell'ultimo benchmark mostra sempre "Mai controllato" / "Not checked yet"**
  - **File e righe:** `docker/app/static/app.js:348-355,3784-3788` vs `docker/app/benchmark.py:620`
  - **Causa radice:** `benchmark.py` salva `"timestamp"` come stringa ISO-8601, ma `fmtCheckedTs()` scarta tutto ciò che non ha `typeof ts === "number"`.
  - **Piano di fix:** Estendere `fmtCheckedTs(ts)` per accettare sia numeri (epoch seconds) sia stringhe ISO-8601 (`new Date(ts)` con controllo `!Number.isNaN(d.getTime())`).

- [x] **WEB-04** · Alta · ex `H21` — **Contrasto gravemente insufficiente su `.btn-danger` in dark mode (2.73:1 — fallisce WCAG AA)**
  - **File e righe:** `docker/app/static/style.css:75,111,245`
  - **Causa radice:** In dark mode `--err` è `#f07a67` e `.btn-danger` forza `color: #fff` → contrasto 2.73:1 (sotto il minimo AA 4.5:1) su pulsanti critici (Shut down, Cancel, Delete).
  - **Piano di fix:** Aggiungere token dedicati `--err-bg` / `--err-ink` (es. sfondo `#b93824` con `#ffffff` in dark mode, contrasto > 5.5:1) usati da `.btn-danger`.

### WEB · priorità Media

- [x] **WEB-05** · Media · ex `M27` — **`#live-workers` stantio dopo clamp backend; Markdown `**Setup**` letterale in Step 2; esporre entrambi i pulsanti cliccabili **ENVI** e **GeoTIFF** nei Risultati** (`docker/app/static/app.js:1975-1991,2738,3324-3335,3576-3580,4616-4625`, `docker/app/i18n.py:754-757,1799-1800,1981-1982`):
  - **Decisione utente Q3:** nella vista Risultati (`renderResults()`), rendere **cliccabili entrambe le scelte: ENVI e GeoTIFF** (entrambi gli endpoint `GET /api/outputs/{filename}/envi` e `GET /api/outputs/{filename}/geotiff` esistono già in `server.py`), aggiungendo stato busy + gestione errori via toast (`fetch` + Blob download) ed allineando la copia i18n.
  - Sincronizzare `inp.value = String(res.max_workers)` su `#live-workers` e usare `inlineMd(esc(t("process.ancillary_missing_creds", ...)))` a riga 2738.

- [x] **WEB-06** · Media · ex `M22` — **`localStorage` draft e profili sovrascrivono i nuovi Settings (`default_multiprocessing` / `max_cores`)** (`docker/app/static/app.js:580-586,1123-1126,1154-1174,4849-4853`): `res-save` non salva il draft e `applyFormConfig()` non aggiorna parametri non-dirty come `multiprocessing`. *Fix:* `scheduleDraftSave()` in `res-save`, refresh dei parametri non-dirty da `paramDefault(p)` e clamp `<= effectiveMaxCores()`.

- [x] **WEB-07** · Media · ex `M24` — **Fallback `multiprocessing ?? -1` (rischio OOM) e clamp mancante per `< -1`** (`docker/app/static/app.js:1276,4367-4379`, `docker/app/server.py:355-362`): `buildJobsPayload()` fa fallback a `-1` (tutti i core); svuotare `#p-multiprocessing` imposta `2` anche con `max_cores=1`; `< -1` non clampato. *Fix:* usare `effectiveDefaultMp()`, clampare a `[-1, effectiveMaxCores()]` (anche su backend) e rimuovere da `dirtyParams` quando resettato.

- [x] **WEB-08** · Media · ex `M21` — **Race asincrone e `TypeError` nel modale Cartelle (`wd-save`, `loadFolderBrowser`, `wd-create`, `wd-paste`)** (`docker/app/static/app.js:4206-4224,5099-5180`): chiudere il modale mentre `POST /api/workdirs` fallisce lancia `TypeError` su `state.modal.error`; `loadFolderBrowser()` manca di generation counter. *Fix:* `folderBrowserGen` + verifica `state.modal?.kind === "folders"` con fallback `toast()`.

- [x] **WEB-09** · Media · ex `M23` — **Corruzione `dirtyParams` / preset al ricaricamento dalla cronologia e auto-espansione Bitmask su `landmask="process"`** (`docker/app/static/app.js:588-620,1077-1088,2784,5272-5284`): i parametri del preset vengono marcati dirty impedendo il cambio preset; `isParamModified()` non confronta con la baseline effettiva (preset + landmask). *Fix:* calcolare baseline effettiva in `isParamModified()` e non marcare dirty i valori coincidenti con `PRESET_VALUES[f.preset]` o `effectiveDefaultMp()`.

- [x] **WEB-10** · Media · ex `M25` — **Telemetria spazio disco obsoleta dopo Cleanup e Upload + `uploadFiles` error/abort** (`docker/app/static/app.js:4668-4679,5194-5197`): `cleanup` aggiorna solo `free_space_mb` (non `output_free_space_mb`/`input_free_space_mb`); `uploadFiles` non aggiorna telemetria/badge, scarta `detail` JSON su errore e manca di `onabort`/`ontimeout`. *Fix:* sincronizzare tutte le metriche disco su `state.setup` e `state.inputs`, gestire `onabort`/`ontimeout` e `detail`, chiamare `renderTelemetry()`/`renderNavBadges()`.

- [x] **WEB-11** · Media · ex `M26` — **SSE client senza backoff/banner offline, rimpiazzi `innerHTML` distruttivi ogni 1.5s, `fetchJobLog` out-of-order e benchmark card stantia in Settings** (`docker/app/static/app.js:1524,1554-1640,1971-2011,2396-2398,3864`): `connectSSE()` ritenta ogni 2.5s senza backoff né `pagehide` né stato offline; `#telemetry-mount`/`#ov-activity-mount`/`#aux-region` si riscrivono ogni 1.5s perdendo click e scroll; `fetchJobLog` senza sequence guard; `#bench-card` resta disabilitata a fine job. *Fix:* backoff esponenziale + `pagehide` + banner offline; signature guard su regioni live; sequence guard su `fetchJobLog`; aggiornamento bottone benchmark al termine dei job.

- [x] **WEB-12** · Media · ex `M28` — **Difetti di accessibilità WCAG/ARIA/tastiera** (`docker/app/static/app.js:1734-1743,1869,2038-2041,2303-2306,2610,2648-2653,2964,2991-2992,3483,3564,3585-3588,4019-4048,4161`, `docker/app/static/style.css:149,188`): `#dropzone` irraggiungibile da tastiera; modali senza focus trap / `inert` su `#app-root` / ripristino focus; `role="tablist"` senza `role="tab"`/`aria-selected`; `aria-label`/`aria-expanded`/`role="progressbar"` mancanti; `input:focus { outline: none }` sopprime il focus su checkbox/radio/range. *Fix:* correggere attributi ARIA/tastiera, focus trap + `inert`, e limitare `outline: none` ai soli input testuali preservando `:focus-visible`.

### WEB · priorità Bassa

- [x] **WEB-13** · Bassa · ex `L19` — **Edge case di form e stato in `app.js`.** Edge case form/stato in `app.js`: `pngName` usa `state.previewVar` corrente invece di quello renderizzato (`3558,4506-4509`); `estimateRunResources()` su 1 core parallelo calcola 2 slot (`774`); check globale `f.ancillary` ignora override completi per prodotto (`1246`); "Check again" silenzioso su errore JSON (`3225-3230`); collisione timer `copy-path` (`5072-5089`); exit code negativi (`-9`) mostrati come `(1)` (`3521`); drop silenzioso di override senza `=` (`1228,1236`); `<details data-ui="uploader">` non tracciato in `onToggle()` (`2623,4590-4614`); testo help `default_mp` non aggiornato live (`3941,4553-4566`); `res-save` su `hw_ram_gb < 1.0` e reset `max_ram_gb` vuoto (`4825`).

- [x] **WEB-14** · Bassa · ex `L18` — **Edge case di `inlineMd`/modali/escape e header di sicurezza HTTP mancanti.** `inlineMd()` edge case (entità HTML finali negli URL, `*...*` dentro `<code>`, sentinella `\u0000`), `renderConfirmModal()` HTML grezzo in `body`, attributi non escapati in `paramField()`, header HTTP di sicurezza mancanti (`CSP`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`) (`app.js:262-281,3008-3082,4057`, `index.html:8`, `server.py:122-150`).

- [x] **WEB-15** · Bassa · ex `L21` — **Localizzazione: refusi, plurali e chiavi inutilizzate.** Localizzazione `docker/app/i18n.py`: `qualita'` → `qualità` (L1404); coerenza `'Nessuna'`/`'Nessuno'` (L537 vs 607/716); graffe non escapate in `param.chunks.help` (L1161-1162); singolare/plurale IT per `n=1` (`done.title`, `process.selected_count`, `ui.ov.inputs_found`, `batch.rerun_failed`); 8 chiavi inutilizzate (`sidebar.version`, `history.col.format`, `history.col.version`, `history.col.actions`, `watermodel.MM01*`, `ui.disk.est_*`); commento `static/beta/app.js` (L1719).

- [x] **WEB-16** · Bassa · ex `L20` — **CSS: contrasto `--muted`, overflow benchmark, regole morte.** CSS & responsive (`docker/app/static/style.css`): `--muted` light-mode 4.19–4.46:1 (scurire a `#556373`, L15); `.bench-scale` clippa su `<440px` (`overflow-x: auto`, L828-832); fallback `background: var(--bg)` prima di `color-mix()` su `.topbar` (L375); pulizia regole morte `.tile-ico.tile-flag` (L655-656), blocco dark duplicato (L52-122), `textarea:disabled` (L189), commento obsoleto `"Beta theme"` (L2).

- [x] **WEB-17** · Bassa · ex `I1` — **Modularizzazione di `docker/app/static/app.js` (5.623 righe) + linting/test JS in CI:** suddividere la singola IIFE in moduli ES nativi (`<script type="module">`, zero build step) per vista/responsabilità (`state.js`, `api.js`, `i18n.js`, `payload.js`, `sse.js`, `modals.js`, `views/*.js`), eliminare duplicazione di `estimateRunResources()` / `PRESET_VALUES` rispetto al backend, e aggiungere `eslint` (`no-undef`) + `node --test` nel job CI `test`.

---

## 4. Docker (immagine e container) (`DKR`)

*Ambito:* `Dockerfile`, `Dockerfile.dockerignore`, `entrypoint.sh`, `docker-compose.yml`.

| Codice | Ex | Priorità | Stato | Titolo |
|---|---|---|---|---|
| **DKR-01** | `H30` | Alta | risolto | `docker/Dockerfile`: `${TARGETARCH:-amd64}` rompe arm64 senza BuildKit + amd64 clona HYGEOS `HEAD` non pinnato |
| **DKR-02** | `H29` | Alta | risolto | `docker/entrypoint.sh` (`configure_dns`): accetta pacchetti `REFUSED`/`SERVFAIL`, tronca `/etc/resolv.conf` a 0 byte… |
| **DKR-03** | `H31` | Alta | risolto | `docker/Dockerfile.dockerignore`: pattern non ricorsivi copiano `.pyc`/`__pycache__`/`.so` + manca `.dockerignore`… |
| **DKR-04** | `M31` | Media | risolto | Container `root` di default e `cli` effimero Linux (`--entrypoint "" -u uid:gid`) che rompe `/etc/polymer-secrets` e… |
| **DKR-05** | `M30` | Media | risolto | `tini` senza `-g` con `micromamba run` wrapper + 4 attivazioni conda al boot + `/opt/polymer/build/` copiato in Stage 2 |
| **DKR-06** | `L30` | Bassa | risolto | Dockerfile multi-arch: cache, versioni Python, pin transitivi |

### DKR · priorità Alta

- [x] **DKR-01** · Alta · ex `H30` — **`docker/Dockerfile`: `${TARGETARCH:-amd64}` rompe arm64 senza BuildKit + amd64 clona HYGEOS `HEAD` non pinnato**
  - **File e righe:** `docker/Dockerfile:33-44,52-56`
  - **Causa radice:**
    1. Con `DOCKER_BUILDKIT=0`, `TARGETARCH` è vuoto → fallback `amd64` anche su arm64.
    2. `environment.yml:272-275` usa `#sha` (ignorati da `pip`): riga 42 clona i 4 repo `hygeos/*` su `HEAD` non pinnato e installa dipendenze transitive da `HEAD` prima del pin a riga 52.
  - **Piano di fix:** Usare `arch="${TARGETARCH:-$(uname -m)}"`; prima di `micromamba create -f /tmp/environment.amd64.yml` riscrivere o rimuovere le 4 righe `git+https://github.com/hygeos/...` da `/tmp/environment.amd64.yml` così da installare esclusivamente i commit pinnati.

- [x] **DKR-02** · Alta · ex `H29` — **`docker/entrypoint.sh` (`configure_dns`): accetta pacchetti `REFUSED`/`SERVFAIL`, tronca `/etc/resolv.conf` a 0 byte se `mktemp` fallisce, globbing non quotato**
  - **File e righe:** `docker/entrypoint.sh:71-122`
  - **Causa radice:**
    1. `len(resp) > 12` accetta risposte `REFUSED`/`SERVFAIL`/`NXDOMAIN` (35 byte), sovrascrivendo DNS aziendali funzionanti con `8.8.8.8`/`1.1.1.1` bloccati dal firewall.
    2. Sotto `configure_dns || true`, se `mktemp` fallisce (`tmp_resolv=""`), `cat "" > /etc/resolv.conf` azzera `/etc/resolv.conf` a 0 byte.
    3. `for ip in $dns_list` è soggetto a globbing (`*`) e la validazione accetta stringhe non-IP (`cafe`, `....`).
    4. Elimina righe `search`/`options` esistenti e stampa successo anche se la scrittura fallisce.
  - **Piano di fix:** Verificare txid `b"\x12\x34"`, bit QR `(resp[2] & 0x80)`, `RCODE == 0` `(resp[3] & 0x0F) == 0`, e `ANCOUNT > 0`; validare IP con `ipaddress.ip_address` (senza globbing, `set -f`); controllare `[ -n "$tmp_resolv" ] && [ -s "$tmp_resolv" ]`; preservare `search`/`options`; loggare successo solo se la scrittura riesce.

- [x] **DKR-03** · Alta · ex `H31` — **`docker/Dockerfile.dockerignore`: pattern non ricorsivi copiano `.pyc`/`__pycache__`/`.so` + manca `.dockerignore` in root**
  - **File e righe:** `docker/Dockerfile.dockerignore:1-25`
  - **Causa radice:** `*.so`, `*.pyc`, `__pycache__/`, `*.nc`, `*.hdf` senza `**/` matchano solo la root (i `.pyc` in `docker/app/__pycache__/` ed eventuali `polymer/*.so` host entrano nel build context). Senza `.dockerignore` in root, `DOCKER_BUILDKIT=0` invia `data/` (centinaia di GB + credenziali) e `.git/` al daemon Docker.
  - **Piano di fix:** Prefissare `**/` ai pattern ricorsivi (`**/*.so`, `**/*.pyc`, `**/*.pyo`, `**/__pycache__/`, `**/.DS_Store`, `**/*.nc`, `**/*.hdf`, `**/*.o`, `**/*.pyd`, `.pytest_cache/`) e creare `.dockerignore` identico in root.

### DKR · priorità Media

- [x] **DKR-04** · Media · ex `M31` — **Container `root` di default e `cli` effimero Linux (`--entrypoint "" -u uid:gid`) che rompe `/etc/polymer-secrets` e salta `configure_dns`** (`docker/Dockerfile:79`, `docker/docker-compose.yml:34-38`, `start-polymer-macOS-Linux.command:2875-2928`): bypassare `/entrypoint.sh` impedisce l'accesso a `/etc/polymer-secrets/cred.key`, salta `configure_dns` e non pre-crea le cartelle host. *Fix:* aggiungere una modalità leggera `--exec` in `/entrypoint.sh` usata da `_run_in_container` così permessi, segreti e DNS vengono preparati coerentemente.

- [x] **DKR-05** · Media · ex `M30` — **`tini` senza `-g` con `micromamba run` wrapper + 4 attivazioni conda al boot + `/opt/polymer/build/` copiato in Stage 2** (`docker/Dockerfile:69,85-86,134`, `docker/entrypoint.sh:21,33,76,150`): rischio timeout `SIGTERM`/`SIGKILL` su `docker stop`, boot più lento e artefatti build copiati nell'immagine finale. *Fix:* `ENTRYPOINT ["/usr/bin/tini", "-g", "--", "/entrypoint.sh"]`, attivare l'env conda una sola volta in `entrypoint.sh` prima di `exec "${RUN_AS[@]}" uvicorn ...`, e `rm -rf /opt/polymer/build` in Stage 1.

### DKR · priorità Bassa

- [x] **DKR-06** · Bassa · ex `L30` — **Dockerfile multi-arch: cache, versioni Python, pin transitivi.** Multi-arch `Dockerfile` / `environment.arm64.yml`: accoppiamento cache tra `environment.yml` e `conda-linux-aarch64.lock` (`Dockerfile:31-32`), Python 3.12 (arm64) vs 3.13.0 (amd64), pacchetti `apt`/pip transitivi non pinnati.

---

## 5. Launcher e installer macOS / Linux (`UNX`)

*Ambito:* `start-polymer-macOS-Linux.command` (da ora con il nome del sistema operativo), `Install/install-macOS-Linux.sh`.

| Codice | Ex | Priorità | Stato | Titolo |
|---|---|---|---|---|
| **UNX-01** | `H25` | Alta | risolto | macOS `open "$target"` in `_open_host_folder` esegue bundle `.app` in `data/input`/`data/output` + manca check symlink |
| **UNX-02** | `H26` | Alta | risolto | `_validate_folder_path`: `*..)` manca `*` finale (permette `/Users/alice/../../etc`), omette `/private/*`, path… |
| **UNX-03** | `H27` | Alta | risolto | `_apply_zip_update` & `_apply_git_update` (Unix): backup silenzioso prima di `rm -rf`, SIGPIPE `pipefail`, launcher… |
| **UNX-04** | `H32` | Alta | risolto | Prune aggressivo `docker builder prune -af` su tutti i progetti dell'host + `clean` rebuild distrugge l'immagine… |
| **UNX-05** | `H22` | Alta | risolto | Shim Xcode CLT (`/usr/bin/git`, `/usr/bin/python3`) su macOS (e alias Microsoft Store) rompono installazioni pulite… |
| **UNX-06** | `H33` | Alta | risolto | `_resolve_host_dirs` esce `1` su valore vuoto in `dirs.env`; `open_browser` crasha su macOS SSH e manca… |
| **UNX-07** | `H23` | Alta | risolto | Unix TUI: `trap cleanup_terminal EXIT INT TERM` ingoia `SIGINT`/`SIGTERM`, `stty` parziale e `do_logs` esce… |
| **UNX-08** | `H24` | Alta | risolto | `Install/install-macOS-Linux.sh`: `[ -r /dev/tty ]` è sempre vero senza terminale di controllo → crash su `</dev/tty` |
| **UNX-09** | `H28` | Alta | risolto | Linux `systemctl --user list-unit-files docker-desktop.service` esce `0` anche se il servizio non esiste (blocco 90s… |
| **UNX-10** | `M35` | Media | risolto | `do_pick_folders` (Unix) cancella `POLYMER_PORT`/`POLYMER_DNS`, ricrea container senza conferma job attivi, omette… |
| **UNX-11** | `M38` | Media | risolto | `Install/install-macOS-Linux.sh` (leak `$TMP_WORK`, glob `mv`, `$DEST` non-dir, partial install) + mapping path… |
| **UNX-12** | `M37` | Media | risolto | `_semver_gt` crasha su suffissi (`v1.2.3rc1`/`v1.2.3.4`), `_json_field` `sed` multi-riga, `$tag` non validato, `df`… |
| **UNX-13** | `M36` | Media | risolto | Auto-installer Docker Desktop (macOS & Linux) fragili |
| **UNX-14** | `M33` | Media | risolto | `do_stop` e `do_status` chiamano `ensure_docker`, avviando Docker Desktop quando è già fermo |
| **UNX-15** | `M34` | Media | risolto | Chiamate `curl` su `localhost` senza `--noproxy '*'` (e senza `--max-time`) + compose healthcheck su `localhost` |
| **UNX-16** | `M32` | Media | risolto | `_pad_right`: BSD `awk` / `mawk` `substr()` taglia a byte rompendo UTF-8 e bordi TUI |
| **UNX-17** | `L22` | Bassa | risolto | `_close_browser_tabs` per prefisso, `pkill` troppo ampio, `dirname` e symlink |
| **UNX-18** | `L23` | Bassa | risolto | Launcher Unix: spazio disco, timestamp, AppleScript, architetture, UX update |

### UNX · priorità Alta

- [x] **UNX-01** · Alta · ex `H25` — **macOS `open "$target"` in `_open_host_folder` esegue bundle `.app` in `data/input`/`data/output` + manca check symlink**
  - **File e righe:** `start-polymer-macOS-Linux.command:1894-1899,1940-1994`
  - **Causa radice:** Su macOS una directory `.app` supera `[ -d "$base" ]` e `open "$target"` senza `-a Finder` la lancia come applicazione host (RCE al clic su "Open folder" su uno ZIP malevolo estratto in `data/input`). Inoltre symlink dentro `data/input`/`data/output` non sono verificati contro `HOST_INPUT_DIR`/`HOST_OUTPUT_DIR`, e gli ack di errore (righe 1962, 1970) non sono atomici.
  - **Piano di fix:** Usare `open -a Finder -- "$target"` (o `open -R -- "$target"` per bundle `.app`/`.pkg`/`.workflow`/`.action`); canonicalizzare via `cd -P ... && pwd -P` verificando containment nella root canonica; scrivere tutti gli ack atomicamente (`.tmp` + `mv -f`).

- [x] **UNX-02** · Alta · ex `H26` — **`_validate_folder_path`: `*..)` manca `*` finale (permette `/Users/alice/../../etc`), omette `/private/*`, path Windows, newline e `:`**
  - **File e righe:** `start-polymer-macOS-Linux.command:2593-2620`
  - **Causa radice:** `*..)` matcha solo path che *terminano* con `..`, lasciando passare `/Users/alice/../../etc`. Mancano `/private/*`, `/srv/*`, tutti i path di sistema Windows (`C:\Windows`, `C:\Program Files`, `C:\Users`, root drive), caratteri di controllo/newline (iniezione righe in `dirs.env`) e `:` sui path POSIX.
  - **Piano di fix:** Normalizzare `\`→`/`, rifiutare `..|../*|*/..|*/../*`, `*[[:cntrl:]]*`, `:` su POSIX, e allineare completamente blocklist POSIX/macOS e Windows con `setup_status.py`. Aggiungere test in `test_launchers.py`.

- [x] **UNX-03** · Alta · ex `H27` — **`_apply_zip_update` & `_apply_git_update` (Unix): backup silenzioso prima di `rm -rf`, SIGPIPE `pipefail`, launcher stantio in memoria e rollback `VERSION` rotto**
  - **File e righe:** `start-polymer-macOS-Linux.command:2125-2167` (`_apply_git_update`), `2195-2212,2232-2279` (`_apply_zip_update`)
  - **Causa radice:**
    - `_apply_zip_update`: `cp -R ... || true` nasconde fallimenti di backup prima di `rm -rf`; `find ... | head -n 1` fallisce con SIGPIPE (141) sotto `pipefail` su ZIP con >1 directory top-level (es. `__MACOSX`); `exec bash "$helper"` salta `cleanup_terminal` lasciando alt-screen bloccato e `$tmp_work` orfano su interruzione.
    - `_apply_git_update`: lancia `do_start auto` dal vecchio script in memoria; non ripristina `VERSION`/`POLYMER_GUI_VERSION` in rollback; esegue `git reset --hard` anche se `git checkout` fallisce; lascia `HEAD` detached.
  - **Piano di fix:** In `_apply_zip_update` verificare l'esito del backup senza `|| true`, selezionare la directory estratta iterando `"$tmp_extract"/*` (cercando `docker/docker-compose.yml` + `VERSION`), uscire da alt-screen prima di `exec` e aggiungere trap di pulizia in `$helper`. In `_apply_git_update` invocare il nuovo `"$REPO_ROOT/start-polymer-macOS-Linux.command" start` in sottoprocesso, proteggere il rollback con `if checkout ...; then reset --hard ...; fi` e rileggere `VERSION` dopo rollback.

- [x] **UNX-04** · Alta · ex `H32` — **Prune aggressivo `docker builder prune -af` su tutti i progetti dell'host + `clean` rebuild distrugge l'immagine prima dei pre-check**
  - **File e righe:** `start-polymer-macOS-Linux.command:1170-1179,1235-1238,1642-1684,1712-1716`, `docker/launchers/polymer-tui.ps1:811-898,1325-1390`
  - **Causa radice:**
    1. `docker builder prune -af` distrugge la cache BuildKit di tutti gli altri progetti Docker dell'utente; sul retry dopo tentativo 1 cancella proprio i layer conda appena costruiti.
    2. `do_start clean` / `Do-Start "clean"` cancella `polymer-gui:local` prima di verificare RAM, porte/mount e rete (`prepull_base`).
  - **Piano di fix:** Usare `docker builder prune -f` (senza `-a`, o `--filter until=...`) nei retry/spazio basso; avvisare esplicitamente per `clean`; eseguire i pre-check RAM, porte/mount e conferma prima di `purge_polymer_docker_builds` / `Remove-PolymerDockerBuilds`.

- [x] **UNX-05** · Alta · ex `H22` — **Shim Xcode CLT (`/usr/bin/git`, `/usr/bin/python3`) su macOS (e alias Microsoft Store) rompono installazioni pulite e fallback shell**
  - **File e righe:** `Install/install-macOS-Linux.sh:83,97-99,120-121`, `start-polymer-macOS-Linux.command:757-759,1087-1089,1474-1486,1933-1936,2085-2090,2338`
  - **Causa radice:** `command -v git`/`python3` ritorna `0` sugli stub `xcrun` di macOS senza CLT: `install-macOS-Linux.sh` apre il popup Xcode e abortisce invece del fallback ZIP; `_is_port_bound_on_host` salta `lsof`; `_json_field` salta `sed` (rompendo `open_folder` e update check); `_active_jobs_running` salta il fallback shell; la TUI idle rilancia il popup Xcode ogni 15s via `compute_build_hashes`.
  - **Piano di fix:** Introdurre probe cached `_has_working_git` e `_has_working_python3` (su `Darwin`, se il binario è `/usr/bin/*`, verificare `xcode-select -p >/dev/null 2>&1` prima di invocarlo; altrove verificare una sola volta `git --version` / `python3 -c 'import sys'`). Aggiungere test in `test_launchers.py`.

- [x] **UNX-06** · Alta · ex `H33` — **`_resolve_host_dirs` esce `1` su valore vuoto in `dirs.env`; `open_browser` crasha su macOS SSH e manca `MSYS_NO_PATHCONV=1`; `entrypoint.sh` fa `chown` su `/data/input`**
  - **File e righe:** `start-polymer-macOS-Linux.command:2735-2763` (`_resolve_host_dirs`), `1559-1582` (`open_browser`), `docker/entrypoint.sh:130-145`
  - **Causa radice:**
    1. In `_resolve_host_dirs`, se `dirs.env` termina con `POLYMER_OUTPUT_DIR=`, `[ -n "$val" ] && ...` esce `1` abbattendo i chiamanti sotto `set -e` (inclusa la TUI).
    2. In `open_browser`, macOS `open "$URL"` senza `|| true` crasha via SSH; Linux `xdg-open` non controlla `DISPLAY`/`WAYLAND_DISPLAY`; Windows/Git Bash `cmd.exe /c` senza `MSYS_NO_PATHCONV=1` converte `/c` in `C:/`.
    3. In `docker/entrypoint.sh:130-145`, `find /data -uid 0 -exec chown` cammina ricorsivamente anche dentro `/data/input` (rallentando il boot e alterando file host dell'utente), `case "$uid:$gid"` accetta `:` interni, `chown -R` su `/etc/polymer-secrets` segue symlink e `setpriv` omette `--no-new-privs`.
  - **Piano di fix:** Usare `if [ -n "$val" ]; then ...; fi` + `return 0` in `_resolve_host_dirs`; `|| true`, check `DISPLAY`/`WAYLAND_DISPLAY`, `MSYS_NO_PATHCONV=1` in `open_browser`; limitare `find ... -uid 0 -exec chown` a `/data/config /data/output /data/auxdata /data/ancillary` (mai dentro `/data/input`), validare `uid` e `gid` separatamente, usare `chown -hR` e `--no-new-privs`.

- [x] **UNX-07** · Alta · ex `H23` — **Unix TUI: `trap cleanup_terminal EXIT INT TERM` ingoia `SIGINT`/`SIGTERM`, `stty` parziale e `do_logs` esce dall'alt-screen**
  - **File e righe:** `start-polymer-macOS-Linux.command:152-163,2585,2590,4027-4029`
  - **Causa radice:**
    1. `cleanup_terminal` non chiama `exit`: in Bash 3.2 `Ctrl+C`/`SIGTERM` esce dall'alt-screen ma riprende il `while true` della TUI sovrascrivendo il terminale principale.
    2. In `(trap - INT; do_logs)`, il subshell eredita `TUI_ALT_SCREEN=1`, re-registra `cleanup_terminal` e al ritorno emette `\033[?1049l` mentre il parent continua a disegnare fuori dall'alt-screen.
    3. `stty echo` non ripristina `-icanon` e `HUP` non è trappato.
  - **Piano di fix:** Salvare `ORIG_STTY="$(stty -g 2>/dev/null || true)"` e ripristinarlo in `cleanup_terminal`; separare i trap (`trap cleanup_terminal EXIT; trap 'exit 130' INT; trap 'exit 143' TERM; trap 'exit 129' HUP`); in `tui_run_action:4028` azzerare `TUI_ALT_SCREEN=0` e in `do_logs` trappare solo `_cleanup_logs_tail`. Aggiungere test in `test_launchers.py`.

- [x] **UNX-08** · Alta · ex `H24` — **`Install/install-macOS-Linux.sh`: `[ -r /dev/tty ]` è sempre vero senza terminale di controllo → crash su `</dev/tty`**
  - **File e righe:** `Install/install-macOS-Linux.sh:67-70,140-144`
  - **Causa radice:** `/dev/tty` ha permessi `0666`, quindi `[ -r /dev/tty ]` è vero anche in CI/SSH senza PTY/cron, causando crash `Device not configured` su `exec ./start-polymer-macOS-Linux.command start </dev/tty` e sul prompt disco basso.
  - **Piano di fix:** Sostituire `[ -r /dev/tty ]` con `if (: </dev/tty) 2>/dev/null; then`. Aggiungere test in `test_launchers.py` (`start_new_session=True`).

- [x] **UNX-09** · Alta · ex `H28` — **Linux `systemctl --user list-unit-files docker-desktop.service` esce `0` anche se il servizio non esiste (blocco 90s su Docker Engine)**
  - **File e righe:** `start-polymer-macOS-Linux.command:456-458,594-599`
  - **Causa radice:** Stampa `0 unit files listed.` con exit code `0`, facendo entrare `ensure_docker` nel ramo Docker Desktop (attesa 90s) e saltando la diagnostica `permission denied` (`sudo usermod -aG docker $USER`) e `sudo systemctl start docker`.
  - **Piano di fix:** Sostituire con `systemctl --user cat docker-desktop.service >/dev/null 2>&1`.

### UNX · priorità Media

- [x] **UNX-10** · Media · ex `M35` — **`do_pick_folders` (Unix) cancella `POLYMER_PORT`/`POLYMER_DNS`, ricrea container senza conferma job attivi, omette `mkdir -p` e short-syntax volume compose** (`start-polymer-macOS-Linux.command:2693-2731`, `docker/docker-compose.yml:55-56`): *Fix:* preservare chiavi extra in `dirs.env`, chiamare `_confirm_interrupt_active_jobs`, `mkdir -p` prima di compose, valutare long-syntax `type: bind` in `docker-compose.yml`.

- [x] **UNX-11** · Media · ex `M38` — **`Install/install-macOS-Linux.sh` (leak `$TMP_WORK`, glob `mv`, `$DEST` non-dir, partial install) + mapping path nested/Git Bash/WSL in `start-polymer-macOS-Linux.command`** (`Install/install-macOS-Linux.sh:13,81-132`, `start-polymer-macOS-Linux.command:1495-1512,2765-2784,2831-2838`): *Fix:* trap su `$TMP_WORK`, strip trailing `/`, controllo `[ -e "$DEST" ] && [ ! -d "$DEST" ]`, staging atomico `"${DEST}.tmp.$$"`, niente glob cieco su `mv`; in `_map_container_path` usare longest-prefix match, normalizzare `/c/`↔`c:/` su Git Bash e `wslpath -u` su WSL.

- [x] **UNX-12** · Media · ex `M37` — **`_semver_gt` crasha su suffissi (`v1.2.3rc1`/`v1.2.3.4`), `_json_field` `sed` multi-riga, `$tag` non validato, `df` con spazi nel Filesystem e `detect_docker_vm_free_mb` Git Bash** (`start-polymer-macOS-Linux.command:868,965,1937,2024-2051,2301-2342`, `docker/entrypoint.sh:57`, `Install/install-macOS-Linux.sh:49`): *Fix:* validare componenti numerici in `_semver_gt`, `head -n 1` in `_json_field`, regex strict su `$tag`, `awk` che cerca `%` da destra a sinistra per `df`, e `MSYS_NO_PATHCONV=1` in `detect_docker_vm_free_mb`.

- [x] **UNX-13** · Media · ex `M36` — **Auto-installer Docker Desktop (macOS & Linux) fragili** (`start-polymer-macOS-Linux.command:406-446,486-518`): macOS hardcoda `/Volumes/Docker`, non controlla l'esito di `ditto` dopo `rm -rf /Applications/Docker.app` e lascia DMG montato su interrupt; Linux fallisce su Mint/Pop!_OS (`ID` vs `ID_LIKE`/`UBUNTU_CODENAME`), blocca su `gpg --dearmor` senza `--batch --yes`, e `$tmp_dir` `0700` blocca `_apt`. *Fix:* `-mountpoint "$tmp_dir/mnt"`, verifica esito `ditto`, trap cleanup; mapping `ID_LIKE`/`UBUNTU_CODENAME`, `--batch --yes`, `chmod 755`/`644`, check `sudo`.

- [x] **UNX-14** · Media · ex `M33` — **`do_stop` e `do_status` chiamano `ensure_docker`, avviando Docker Desktop quando è già fermo** (`start-polymer-macOS-Linux.command:1749-1760,2345-2372`): avvia Docker Desktop e attende 90s solo per dire che Polymer è fermo. *Fix:* verificare `docker_installed` e `docker_ready` direttamente senza lanciare Docker Desktop.

- [x] **UNX-15** · Media · ex `M34` — **Chiamate `curl` su `localhost` senza `--noproxy '*'` (e senza `--max-time`) + compose healthcheck su `localhost`** (`start-polymer-macOS-Linux.command:1596,2082-2083`, `docker/docker-compose.yml:71`): falliscono dietro proxy HTTP aziendali/universitari; `localhost` può tentare IPv6 `::1`. *Fix:* `--noproxy '*'` e `--max-time 2` nei `curl` + `http://127.0.0.1:8501/api/health` nel compose healthcheck.

- [x] **UNX-16** · Media · ex `M32` — **`_pad_right`: BSD `awk` / `mawk` `substr()` taglia a byte rompendo UTF-8 e bordi TUI** (`start-polymer-macOS-Linux.command:3189-3202`): simboli 3-byte (`●`, `✓`, `▸`) sfalsano il bordo destro `│`. *Fix:* usare `${#text}` e `${text:0:width}` nativi Bash con `LC_ALL="$UTF8_LOCALE"` (zero fork `awk`).

### UNX · priorità Bassa

- [x] **UNX-17** · Bassa · ex `L22` — **`_close_browser_tabs` per prefisso, `pkill` troppo ampio, `dirname` e symlink.** `_close_browser_tabs` prefix match (`8501` chiude `85010`, `start-polymer-macOS-Linux.command:1839,1854`); `pkill -f docker-desktop` su Linux troppo ampio (`L1809`); `dirname "$0"` non segue symlink (`L26`, `Start-Polymer-macOS-Linux.command:11`).

- [x] **UNX-18** · Bassa · ex `L23` — **Launcher Unix: spazio disco, timestamp, AppleScript, architetture, UX update.** `detect_data_free_mb` ignora `POLYMER_OUTPUT_DIR` custom (`start-polymer-macOS-Linux.command:938-940`); parser timestamp legacy forza UTC su offset non-UTC (`L1103-1112`); `_pick_one_folder_gui` interpola `${prompt}` in AppleScript (`L2626`); architetture sconosciute defaultano silenziosamente a `amd64` (`L399-402`, `install-macOS-Linux.sh:28-31`); UX `do_update` prompt e reset GUI in `do_pick_folders` (`L2325-2330,2666-2682`).

---

## 6. Launcher e installer Windows (`WIN`)

*Ambito:* `start-polymer-Windows.bat`, `start-polymer-Windows.ps1`, `docker/launchers/polymer-tui.ps1`, `Install/install-Windows.*`.

| Codice | Ex | Priorità | Stato | Titolo |
|---|---|---|---|---|
| **WIN-01** | `C5` | Critica | risolto | Windows PowerShell: pipeline output pollution rompe controlli d'errore, ingoia `status` e rompe TTY interattivo |
| **WIN-02** | `C6` | Critica | risolto | Windows PowerShell: crash fatale in `Do-Logs -InteractiveTui` (`ScriptBlock` su ThreadPool senza Runspace) |
| **WIN-03** | `C7` | Critica | risolto | Windows PowerShell 5.1: virgolette doppie rimosse in `docker image inspect` rompono il build-hash |
| **WIN-04** | `C8` | Critica | risolto | `Install/install-Windows.bat` fallisce su Windows 10/PS 5.1 per TLS 1.2 mancante + sovrascrittura `SecurityProtocol` |
| **WIN-05** | `H35` | Alta | risolto | Hijacking di binario dalla directory corrente via `where powershell.exe` / `where pwsh.exe` |
| **WIN-06** | `H34` | Alta | risolto | Batch command injection & crash sintattico su `if "%~1"==""` |
| **WIN-07** | `H38` | Alta | risolto | `Invoke-ZipUpdate` (Windows) rischia perdita file/nesting cartelle; `install-Windows.ps1` fallisce su `Move-Item`… |
| **WIN-08** | `H36` | Alta | risolto | Windows PowerShell 5.1 mojibake UTF-8 su `dirs.env` BOM-less rompe i path con caratteri accentati |
| **WIN-09** | `H37` | Alta | risolto | `Remove-CarriageReturnBytes` srotola 1.4M byte nella pipeline: crash su file da 1 byte e freeze TUI 5–15s ogni 15s |
| **WIN-10** | `M40` | Media | parziale | `Do-PickFolders` (Windows) cancella `POLYMER_PORT`/`POLYMER_DNS`, niente reset in GUI, manca conferma job attivi… |
| **WIN-11** | `M39` | Media | risolto | Uso sistematico di `-Path` anziché `-LiteralPath` rompe percorsi con `[` o `]` |
| **WIN-12** | `M42` | Media | risolto | WOW64 32-bit rompe rilevamento Docker 64-bit e `wsl.exe` + download lento PS 5.1 e installer UAC non verificato |
| **WIN-13** | `M43` | Media | risolto | `Invoke-WebShutdown` può riavviare Docker Desktop prima di chiuderlo, `Stop-DockerDesktop` fa hard-kill immediato e… |
| **WIN-14** | `M41` | Media | parziale | `start-polymer-Windows.bat` usa `call ... %*` corrompendo `%` e `^` + crash `[Console]::ReadKey` in PowerShell ISE |
| **WIN-15** | `L24` | Bassa | parziale | `polymer-tui.ps1`: flag CLI, `$args`, overflow, null-deref, quoting |
| **WIN-16** | `L25` | Bassa | parziale | `start-polymer-Windows.ps1`: exit code, codepage `cmd.exe`, piccole differenze di parità |

### WIN · priorità Critica

- [x] **WIN-01** · Critica · ex `C5` — **Windows PowerShell: pipeline output pollution rompe controlli d'errore, ingoia `status` e rompe TTY interattivo**
  - **File modificati:** `docker/launchers/polymer-tui.ps1` (23 edit), `docker/tests/test_launchers.py:1232-1275`
  - **Problema originale:** Comandi nativi non ridiretti in funzioni booleane restituivano `@("output...", $false)` (valutato `$true` in PowerShell); `$null = Do-Status` scartava `docker stats`; `$cont = Invoke-TuiAction`/`Invoke-CliTuiAction` redirigeva stdout di `docker exec -it`.
  - **Fix applicata:** Aggiunto `| Out-Host` / `| Out-Null` a tutti i comandi nativi non-TTY in funzioni booleane; eliminato il valore di ritorno da `Invoke-TuiAction` / `Invoke-CliTuiAction` tramite `$Script:TuiShouldExit` / `$Script:CliTuiShouldExit` con chiamate bare; corretto dispatch di `status` (`if (-not (Do-Status)) { exit 1 }`).
  - **Test aggiunti:** `test_windows_tui_critical_hardening`.

- [x] **WIN-02** · Critica · ex `C6` — **Windows PowerShell: crash fatale in `Do-Logs -InteractiveTui` (`ScriptBlock` su ThreadPool senza Runspace)**
  - **File modificati:** `docker/launchers/polymer-tui.ps1:1929-1997`, `docker/tests/test_launchers.py:1254-1257`
  - **Problema originale:** `[System.Diagnostics.DataReceivedEventHandler]{ ... }` eseguito su ThreadPool .NET senza Runspace causava `PSInvalidOperationException` immediata e terminazione del processo PowerShell.
  - **Fix applicata:** Introdotta classe C# pura `PolymerLogPump` tramite `Add-Type` (compatibile PS 5.1/.NET 4.x e PS 7+/.NET 8) con `ConcurrentQueue<string>` e `StandardOutputEncoding`/`StandardErrorEncoding` UTF-8.

- [x] **WIN-03** · Critica · ex `C7` — **Windows PowerShell 5.1: virgolette doppie rimosse in `docker image inspect` rompono il build-hash**
  - **File modificati:** `docker/launchers/polymer-tui.ps1:963-980`, `docker/tests/test_launchers.py:1259-1262`
  - **Problema originale:** `'{{index .Config.Labels "org.polymer.deps_hash"}}'` perdeva le `"` interne su PS 5.1 rendendo `$imgDeps`/`$imgBuild` sempre vuoti.
  - **Fix applicata:** Singola query priva di virgolette `'{{json .Config.Labels}}'` + parsing `ConvertFrom-Json`.

- [x] **WIN-04** · Critica · ex `C8` — **`Install/install-Windows.bat` fallisce su Windows 10/PS 5.1 per TLS 1.2 mancante + sovrascrittura `SecurityProtocol`**
  - **File modificati:** `Install/install-Windows.bat:21`, `Install/install-Windows.ps1:7-10,101`, `docker/launchers/polymer-tui.ps1:342,1495,1598`, `docker/tests/test_launchers.py:325-329,1264-1275`
  - **Problema originale:** `irm | iex` usava TLS 1.0 di default su Win10/PS 5.1 fallendo contro GitHub; assegnazioni `= [Net.SecurityProtocolType]::Tls12` disabilitavano TLS 1.3.
  - **Fix applicata:** Abilitato TLS 1.2 via `-bor [Net.SecurityProtocolType]::Tls12` + `irm -UseBasicParsing` ovunque.

### WIN · priorità Alta

- [x] **WIN-05** · Alta · ex `H35` — **Hijacking di binario dalla directory corrente via `where powershell.exe` / `where pwsh.exe`**
  - **File e righe:** `Install/install-Windows.bat:7-9`, `docker/launchers/Start-Polymer-Windows.bat:5-7`
  - **Causa radice:** `where.exe` cerca nella CWD (es. `%USERPROFILE%\Downloads`) prima di `%PATH%`. Un `powershell.exe` malevolo in `Downloads` viene eseguito al posto di Windows PowerShell.
  - **Piano di fix:** Controllare prima i path canonici di sistema (`%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe` se WOW64, poi `%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe`), e usare `where "$path:pwsh.exe"` (`$path:` esclude CWD).

- [x] **WIN-06** · Alta · ex `H34` — **Batch command injection & crash sintattico su `if "%~1"==""`**
  - **File e righe:** `docker/launchers/Start-Polymer-Windows.bat:11,18`, `Install/install-Windows.bat:13,26`
  - **Causa radice:** `%~1` rimuove solo virgolette esterne bilanciate; in un blocco parentesizzato viene espanso anche quando `RC == 0`. Un argomento con `"` e `&` rompe le virgolette ed esegue comandi arbitrari in `cmd.exe`.
  - **Piano di fix:** Sostituire `if "%~1"==""` con rilevamento sicuro del doppio clic Explorer tramite delayed expansion su `!cmdcmdline!` (`if /i not "!CL!"=="!CL:/c ""=!" set "WAS_CLICKED=1"` → `if defined WAS_CLICKED pause`). Aggiornare `docker/tests/test_launchers.py:322` e verificare CRLF + ASCII.

- [x] **WIN-07** · Alta · ex `H38` — **`Invoke-ZipUpdate` (Windows) rischia perdita file/nesting cartelle; `install-Windows.ps1` fallisce su `Move-Item` cross-volume e stderr nativo**
  - **File e righe:** `docker/launchers/polymer-tui.ps1:1575,1587-1661`, `Install/install-Windows.ps1:12,59,74-76,97,102-112,128`
  - **Causa radice:**
    - `Invoke-ZipUpdate`: senza `-ErrorAction Stop`, un backup fallito non ferma `Remove-Item`; se una cartella è bloccata `Copy-Item -Recurse` annida `docker\docker\`; `Do-Stop` manca di `-Force`; manca fallback `pwsh.exe`, propagazione `POLYMER_TUI_LANG` e refresh di `$Script:Version` (e in `Invoke-GitUpdate` manca il ripristino di `$Script:Version` su rollback).
    - `install-Windows.ps1`: `Move-Item` da `%TEMP%` (`C:`) verso `POLYMER_INSTALL_DIR` su `D:` fallisce su PS 5.1 (`identical roots`); manca `try/finally` su `$TmpZip`/`$TmpDir`; `$ErrorActionPreference = "Stop"` può interrompere `git clone` (L97) e `polymer-tui.ps1 start` (L128) su stderr; il `catch` a L74-76 ingoia errori di `[Console]::IsInputRedirected`.
  - **Piano di fix:** `-ErrorAction Stop` su extract/backup/copy, `-Force` su `Do-Stop`, helper out-of-tree coerente con `start-polymer-macOS-Linux.command` senza nesting cartelle e con refresh/ripristino `$Script:Version`; in `install-Windows.ps1` spostare `$TmpZip` in `$TmpDir` con `try/finally` + fallback cross-volume `Copy-Item`+`Remove-Item` e `$ErrorActionPreference = "Continue"` con verifica `$LASTEXITCODE` attorno ai binari nativi.

- [x] **WIN-08** · Alta · ex `H36` — **Windows PowerShell 5.1 mojibake UTF-8 su `dirs.env` BOM-less rompe i path con caratteri accentati**
  - **File e righe:** `docker/launchers/polymer-tui.ps1:34,63,921,938,1486,1574,2051,2117,3312,3337`
  - **Causa radice:** `dirs.env` è salvato UTF-8 senza BOM, ma `Get-Content` senza `-Encoding UTF8` in PS 5.1 legge in Windows-1252 (`C:\Users\Niccolò\...` diventa `NiccolÃ²`), rompendo `Test-PortAndMounts`, `Invoke-WebOpenFolder`, `Resolve-ContainerPath` e i wizard CLI.
  - **Piano di fix:** Aggiungere `-Encoding UTF8` (o `[System.IO.File]::ReadAllLines(..., [System.Text.Encoding]::UTF8)` / `ReadAllText`) a tutte le letture file in `polymer-tui.ps1`.

- [x] **WIN-09** · Alta · ex `H37` — **`Remove-CarriageReturnBytes` srotola 1.4M byte nella pipeline: crash su file da 1 byte e freeze TUI 5–15s ogni 15s**
  - **File e righe:** `docker/launchers/polymer-tui.ps1:562-570,581-583,3466-3470`
  - **Causa radice:** `return $out.ToArray()` senza `,` unaria srotola 1.394.419 byte come oggetti boxed (freeze 5–15s ogni 15s che fa scadere il timeout di 2.2s di `open-folder`!) e converte file da 1 byte in uno scalare `[byte]` rompendo `$Stream.Write(...)`. Inoltre `if (-not $Bytes)` considera falsy `[byte[]]@(0)`.
  - **Piano di fix:** Fast-path `[Array]::IndexOf($Bytes, [byte]13) -lt 0` con `return ,$Bytes` oppure micro-metodo C# via `Add-Type` (<2 ms, ritorna sempre `[byte[]]`), e controllo `if ($null -eq $Bytes -or $Bytes.Length -eq 0)`.

### WIN · priorità Media

- [ ] **WIN-10** · Media · ex `M40` — **`Do-PickFolders` (Windows) cancella `POLYMER_PORT`/`POLYMER_DNS`, niente reset in GUI, manca conferma job attivi, dialog WinForms nascosto/MTA e path POSIX non bloccati** (`docker/launchers/polymer-tui.ps1:2000-2109`): *Fix:* preservare chiavi extra in `dirs.env`, offrire Change vs Reset, chiamare `Confirm-InterruptActiveJobs` + controllare `$LASTEXITCODE`, verificare `STA` + passare e fare `Dispose()` di `Form` `TopMost` + `$dlg`, allineare `Test-ValidFolderPath` ai path POSIX di sistema.

- [x] **WIN-11** · Media · ex `M39` — **Uso sistematico di `-Path` anziché `-LiteralPath` rompe percorsi con `[` o `]`** (`docker/launchers/polymer-tui.ps1:26-27,33-34,63,...`, `Install/install-Windows.ps1:38,78-117`): fallisce già all'avvio su cartelle come `C:\Projects\[Polymer]`. *Fix:* usare `-LiteralPath` (e `[System.IO.Directory]::CreateDirectory`) ovunque.

- [x] **WIN-12** · Media · ex `M42` — **WOW64 32-bit rompe rilevamento Docker 64-bit e `wsl.exe` + download lento PS 5.1 e installer UAC non verificato** (`docker/launchers/Start-Polymer-Windows.bat:5-6`, `Install/install-Windows.bat:7-8`, `docker/launchers/polymer-tui.ps1:294,301,338-358,378-383,1608,3300`, `Install/install-Windows.ps1:104`): *Fix:* preferire `%SystemRoot%\Sysnative\...` in WOW64 e controllare `$env:ProgramW6432`; impostare `$ProgressPreference = 'SilentlyContinue'` attorno a `Invoke-WebRequest`; scaricare l'installer Docker in sottocartella GUID, verificare `(Get-AuthenticodeSignature).Status -eq 'Valid'` e wrappare `Start-Process` in `try/catch` verificando `$null -ne $p`.

- [x] **WIN-13** · Media · ex `M43` — **`Invoke-WebShutdown` può riavviare Docker Desktop prima di chiuderlo, `Stop-DockerDesktop` fa hard-kill immediato e `Invoke-WebOpenFolder` nasconde errori `Invoke-Item`** (`docker/launchers/polymer-tui.ps1:3288-3329,3391`): *Fix:* in `Invoke-WebShutdown` chiamare `Do-Stop -Force` solo se `Test-DockerReady`; in `Stop-DockerDesktop` attendere ~15s prima del fallback `Stop-Process -Force`/`wsl --terminate`; aggiungere `-ErrorAction Stop` a `Invoke-Item` (L3391).

- [ ] **WIN-14** · Media · ex `M41` — **`start-polymer-Windows.bat` usa `call ... %*` corrompendo `%` e `^` + crash `[Console]::ReadKey` in PowerShell ISE** (`start-polymer-Windows.bat:4-5`, `docker/launchers/polymer-tui.ps1:177-180,1970-1971,3132-3136,3406,3463,3476`): *Fix:* rimuovere `call` in `start-polymer-Windows.bat`; introdurre `Test-InteractiveConsole` (`$Host.Name -eq 'ConsoleHost'` + `try/catch`) con fallback a `Do-Start "auto"` / `Read-Host`.

### WIN · priorità Bassa

- [ ] **WIN-15** · Bassa · ex `L24` — **`polymer-tui.ps1`: flag CLI, `$args`, overflow, null-deref, quoting.** `polymer-tui.ps1`: ignora flag CLI sconosciuti (`L71-87`), appiattisce `$args` (`L21`), `OverflowException` su `[int]` (`L43,2834,2998`), null-deref su `VERSION` vuoto (`L63,1574`), path drive-relative `C:foo.nc` (`L2211`), quoting in `Do-Logs` (`L1921`), exit code git e validazione `$Tag` (`L1525-1531,1551,1599`).

- [ ] **WIN-16** · Bassa · ex `L25` — **`start-polymer-Windows.ps1`: exit code, codepage `cmd.exe`, piccole differenze di parità.** `start-polymer-Windows.ps1:11` maschera exit code su eccezione non gestita; `polymer-tui.ps1:90-93` non ripristina codepage `cmd.exe` `65001` in `finally`; parità minore (`POLYMER_HOST_RAM_MB` in `Get-HostRamMb`, `Esc` nella TUI principale, `$Script:WebShutdownTriggered` sui tasti `1-9` già sistemato in C5).

---

## 7. CI/CD, upstream checker e configurazione repository (`CIC`)

*Ambito:* Workflow GitHub, `check_upstream.py`, `.gitattributes`.

| Codice | Ex | Priorità | Stato | Titolo |
|---|---|---|---|---|
| **CIC-01** | `C4` | Critica | risolto | Esecuzione di codice upstream non fidato nello stesso job CI con `issues: write` e secret SMTP |
| **CIC-02** | `H39` | Alta | risolto | `upstream-check.yml`: `set +e` prima di `git worktree add` poteva fare merge in `$GITHUB_WORKSPACE` |
| **CIC-03** | `H40` | Alta | parziale | 30 test scientifici (`test_quicklook.py` + `test_synthetic_sensors.py` Tier 2/3) non vengono mai eseguiti in CI |
| **CIC-04** | `H41` | Alta | risolto | Parser Cython in `check_upstream.py` estrae simboli fasulli, perde funzioni multi-riga e può andare in `IndexError` |
| **CIC-05** | `M45` | Media | risolto | Tag mutabili delle GitHub Actions e `pip install` CI non pinnati |
| **CIC-06** | `M44` | Media | risolto | `docker-build.yml`: manca `permissions: { contents: read }` e `paths:` incompleto |
| **CIC-07** | `M46` | Media | risolto | `release.yml`: manca branch guard `master`, `concurrency`, `pipefail`, `prev_tag` e `rebuild_tier` multi-hop fragili… |
| **CIC-08** | `M47` | Media | risolto | `upstream-check.yml`: troncamento body Issue a 61.000 char può tagliare dentro un code fence ```` ``` ```` |
| **CIC-09** | `M49` | Media | risolto | `check_upstream.py`: `run_git` encoding crash su Windows, `core.quotePath` su nomi non-ASCII e rename gap in… |
| **CIC-10** | `M50` | Media | risolto | `check_upstream.py`: `check_dry_run_merge` parsa `modify/delete` come file `tree.` |
| **CIC-11** | `M48` | Media | risolto | `check_upstream.py`: Python AST diff ignora dict/liste lowercase (`params_v3_5`, `default_datasets`), attributi di… |
| **CIC-12** | `M51` | Media | risolto | `check_upstream.py`: pin HYGEOS ignora `environment.arm64.yml`, commenti `#`, pin rimossi e nuovi repo `hygeos/*`… |
| **CIC-13** | `M56` | Media | non si fa | `.gitattributes` usa `*.bat -text` invece di `*.bat text eol=crlf` |
| **CIC-14** | `L26` | Bassa | risolto | `docker-build.yml`: cache GHA e timeout del job `test` |
| **CIC-15** | `L27` | Bassa | risolto | `check_upstream.py`: escape, fence, riferimenti hardcoded, email nei log |

### CIC · priorità Critica

- [x] **CIC-01** · Critica · ex `C4` — **Esecuzione di codice upstream non fidato nello stesso job CI con `issues: write` e secret SMTP**
  - **File modificati:** `.github/workflows/upstream-check.yml`, `docker/tests/test_check_upstream.py:316-336`
  - **Problema originale:** Un unico job faceva merge di `hygeos/polymer` ed eseguiva `pytest` avendo nello stesso ambiente `issues: write` e poi i secret `SMTP_*`.
  - **Fix applicata:** Separazione in due job: `analyze` (`permissions: contents: read`, `persist-credentials: false`, zero secret, `set -euo pipefail`, `mktemp -d` con `trap`, validazione `UPSTREAM_REF`, `errors="replace"` sulle letture, `$GITHUB_WORKSPACE`) e `report` (`needs: [analyze]`, checkout pulito di `HEAD`, validazione schema JSON/Markdown dell'artifact prima di issue + SMTP). *(Risolve contestualmente anche **H39**.)*
  - **Test aggiunti:** `test_upstream_check_workflow_isolates_untrusted_execution`.

### CIC · priorità Alta

- [x] **CIC-02** · Alta · ex `H39` — **`upstream-check.yml`: `set +e` prima di `git worktree add` poteva fare merge in `$GITHUB_WORKSPACE`**
  - **Stato:** **Già risolto** insieme a **C4** in `.github/workflows/upstream-check.yml` (`set -euo pipefail`, `mktemp -d`, `trap cleanup EXIT`, exit code catturati singolarmente con `|| rc=$?`).

- [ ] **CIC-03** · Alta · ex `H40` — **30 test scientifici (`test_quicklook.py` + `test_synthetic_sensors.py` Tier 2/3) non vengono mai eseguiti in CI**
  - **File e righe:** `.github/workflows/docker-build.yml:51-54,105-111`
  - **Causa radice:** Nel job `test` saltano tutti via `importorskip`; nel job `build`, pur avendo `pytest` già installato in `polymer-gui:ci`, vengono eseguiti solo due `python -c "import ..."`.
  - **Piano di fix:** Aggiungere uno step nel job `build` che esegua `docker run --rm --entrypoint micromamba -v "$PWD:/src:ro" -w /src -e PYTEST_ADDOPTS="-o cache_dir=/tmp/pytest_cache" polymer-gui:ci run -n polymer python -m pytest docker/tests/test_quicklook.py docker/tests/test_synthetic_sensors.py -v`.

- [x] **CIC-04** · Alta · ex `H41` — **Parser Cython in `check_upstream.py` estrae simboli fasulli, perde funzioni multi-riga e può andare in `IndexError`**
  - **File e righe:** `.github/scripts/check_upstream.py:100-102,369-408`
  - **Causa radice:** `CYTHON_DEF_RE` matcha il `:` dei memoryview (`cdef float[:,:]`) producendo simboli fasulli (`CLUT.float[`, `WaterModel.float[`, `"fresnel.c"`); salta tutte le firme multi-riga (`polymer_main.pyx:loop`, `neldermead.pyx:minimize`) e le dichiarazioni `.pxd`; `split()[-1]` può lanciare `IndexError`; l'hash su 30 righe ignora modifiche oltre riga 30.
  - **Piano di fix:** Sostituire `CYTHON_DEF_RE` con uno scanner basato su indentazione che ignori `cdef extern`/`struct`/`enum`/`ctypedef` e variabili/memoryview, unisca intestazioni multi-riga bilanciando `(...)`, protegga `.split()` vuoto e faccia hash dell'intero blocco indentato. Aggiungere test su snippet reali `.pyx`/`.pxd` in `docker/tests/test_check_upstream.py`.

### CIC · priorità Media

- [x] **CIC-05** · Media · ex `M45` — **Tag mutabili delle GitHub Actions e `pip install` CI non pinnati** (`.github/workflows/{docker-build,release,upstream-check}.yml`): *Fix:* valutare pinning a commit SHA completi per le Actions (specialmente su `release.yml` e `upstream-check.yml`) e centralizzare le dipendenze CI in `docker/tests/requirements-ci.txt` allineato a `Dockerfile:46`.

- [x] **CIC-06** · Media · ex `M44` — **`docker-build.yml`: manca `permissions: { contents: read }` e `paths:` incompleto** (`.github/workflows/docker-build.yml:1-45`): mancano `.github/workflows/docker-build.yml` in `pull_request.paths`, `.github/scripts/check_upstream.py`, `tools/**` e `LICENCE.TXT` in entrambi i trigger. *Fix:* aggiungere top-level `permissions: { contents: read }` e allineare `push.paths` e `pull_request.paths`.

- [x] **CIC-07** · Media · ex `M46` — **`release.yml`: manca branch guard `master`, `concurrency`, `pipefail`, `prev_tag` e `rebuild_tier` multi-hop fragili + `printf` JSON** (`.github/workflows/release.yml:19-62`): `prev_tag` può matchare tag upstream (`v4.*`), `rebuild_tier` a singolo hop inganna chi salta versioni (es. `v0.3.1 → v0.4.1`), e `case` usa glob non strict. *Fix:* `concurrency`, check `refs/heads/master`, `bash` con `set -euo pipefail`, regex strict `VER`, JSON via `python3`, `git describe --first-parent --match 'v[0-9]*.[0-9]*.[0-9]*' --exclude 'v4.*'`, e includere `deps_hash` / `last_full_rebuild_version` in `update-manifest.json`.

- [x] **CIC-08** · Media · ex `M47` — **`upstream-check.yml`: troncamento body Issue a 61.000 char può tagliare dentro un code fence ```` ``` ````** (`.github/workflows/upstream-check.yml:236-238`): *(Nota: gli altri 3 sub-item originali — `UPSTREAM_REF` leading `-`, `errors="replace"` e `$GITHUB_WORKSPACE` — sono già stati risolti insieme a C4!)* *Fix:* chiudere eventuali fence ```` ``` ```` dispari prima di appendere il footer di troncamento.

- [x] **CIC-09** · Media · ex `M49` — **`check_upstream.py`: `run_git` encoding crash su Windows, `core.quotePath` su nomi non-ASCII e rename gap in `overlapping_patches`** (`.github/scripts/check_upstream.py:165-170,231-248,671-678`): *Fix:* `encoding="utf-8", errors="replace"` in `run_git`, `-c core.quotePath=false` in `git diff`, e includere `fc.old_path` in `upstream_changed_paths`.

- [x] **CIC-10** · Media · ex `M50` — **`check_upstream.py`: `check_dry_run_merge` parsa `modify/delete` come file `tree.`** (`.github/scripts/check_upstream.py:557-581`): *Fix:* usare `git merge-tree --write-tree --name-only --no-messages <target_ref> <upstream_ref>`.

- [x] **CIC-11** · Media · ex `M48` — **`check_upstream.py`: Python AST diff ignora dict/liste lowercase (`params_v3_5`, `default_datasets`), attributi di classe, decoratori e `@x.setter`** (`.github/scripts/check_upstream.py:320-366,446-466`): *Fix:* tracciare assegnamenti modulo-level di container/scalari (non solo `.isupper()`), includere decoratori nella signature, disambiguare `.setter`/`.deleter`, e tracciare attributi di classe.

- [x] **CIC-12** · Media · ex `M51` — **`check_upstream.py`: pin HYGEOS ignora `environment.arm64.yml`, commenti `#`, pin rimossi e nuovi repo `hygeos/*`; `IMPACT_RULES` incompleto** (`.github/scripts/check_upstream.py:56-98,103-105,487-494,680-703`): *Fix:* ignorare commenti `#`, controllare sia `Dockerfile` sia `environment.arm64.yml`, rilevare dinamicamente qualsiasi `hygeos/<repo>` e segnalare pin scomparsi; aggiungere `gsw.py`, `neldermead.pyx` (→ `benchmark.py`), `polymer_main.pyx`, `polymer_solver.py`, `prisma.py`, `hico.py`, `copernicus_dem.py` e `polymer_job.py` per `ancillary*.py` in `IMPACT_RULES`.

- [ ] **CIC-13** · Media · ex `M56` — **`.gitattributes` usa `*.bat -text` invece di `*.bat text eol=crlf`** (`.gitattributes:8`): *Fix:* cambiare a `*.bat text eol=crlf`.

### CIC · priorità Bassa

- [x] **CIC-14** · Bassa · ex `L26` — **`docker-build.yml`: cache GHA e timeout del job `test`.** `docker-build.yml:44-55,99-100`: `cache-to: type=gha,mode=max` su 2 architetture rischia cache eviction (>10 GB); manca `timeout-minutes` sul job `test`.

- [x] **CIC-15** · Bassa · ex `L27` — **`check_upstream.py`: escape, fence, riferimenti hardcoded, email nei log.** `check_upstream.py:527,773-901,1109`: escape `|` in `author`, dynamic fence `~~~~` per details con ```` ``` ````, cap `symbol_diffs`, sostituire `master`/`upstream/master` hardcoded con `target_ref`/`upstream_ref`, non stampare indirizzo email/SMTP host nei log CI pubblici.

---

## 8. Suite di test (`TST`)

*Ambito:* `docker/tests/*` e copertura dei test.

| Codice | Ex | Priorità | Stato | Titolo |
|---|---|---|---|---|
| **TST-01** | `H42` | Alta | risolto | `test_aux_job.py` invia `os.killpg` reale al PID `515151` dell'host e non ripristina i global |
| **TST-02** | `M52` | Media | risolto | `test_ui_e2e.py`: `pytest.skip` su qualsiasi errore Chromium rende verde il job CI `e2e`, port race TOCTOU, sleep… |
| **TST-03** | `M55` | Media | risolto | Gap di copertura su 15 rotte `server.py`, RAM watchdog, `apply_preset()`, `test_earthdata`/`test_cds`, chiavi i18n… |
| **TST-04** | `M53` | Media | risolto | `test_job_runner.py:test_parallel_balances_cpu_cores` non isola `RUN_DIR` e fallisce in container con `< 8` CPU |
| **TST-05** | `M54` | Media | risolto | `test_updater.py` over-mocka `_fetch_latest_release` (0% coverage su SSRF allowlist e HTTP/JSON) |
| **TST-06** | `I2` | Bassa | risolto | Semplificazione sincronizzazione `start-polymer-macOS-Linux.command` ↔ `polymer-tui.ps1` |

### TST · priorità Alta

- [x] **TST-01** · Alta · ex `H42` — **`test_aux_job.py` invia `os.killpg` reale al PID `515151` dell'host e non ripristina i global**
  - **File e righe:** `docker/tests/test_aux_job.py:10-25,70-76,102-107`
  - **Causa radice:** La fixture `aux` mocka `Popen` (PID `515151`) e `_pid_alive`, ma non `os.getpgid`/`os.killpg`: su Linux (`pid_max=4M`) può uccidere un processo reale e non verifica la sequenza `SIGTERM`→`SIGKILL`; inoltre muta global di `aux_job` senza teardown e non testa il retry di `_download_once`.
  - **Piano di fix:** Fare monkeypatch di `os.getpgid`, `os.killpg` e `time.sleep`, usare `monkeypatch.setattr` per i global di `aux_job`, e aggiungere asserzioni su `SIGTERM`→`SIGKILL` e sui retry/recovery di `_download_once`.

### TST · priorità Media

- [x] **TST-02** · Media · ex `M52` — **`test_ui_e2e.py`: `pytest.skip` su qualsiasi errore Chromium rende verde il job CI `e2e`, port race TOCTOU, sleep fissi e ordine test accoppiato** (`docker/tests/test_ui_e2e.py:63-66,135-136,154-160,182-460`): *Fix:* fallire hard se `os.environ.get("CI")`, sostituire `wait_for_timeout` con `expect(...)`/`wait_for_selector`, pre-bind socket per uvicorn, disaccoppiare stato fra test e aggiungere test per benchmark UI / `VALIDATED_SENSORS` / upload.

- [x] **TST-03** · Media · ex `M55` — **Gap di copertura su 15 rotte `server.py`, RAM watchdog, `apply_preset()`, `test_earthdata`/`test_cds`, chiavi i18n dinamiche e AST `pwsh` in CI** (`docker/tests/test_{server,polymer_job,credentials,i18n,launchers}.py`): *Fix:* aggiungere test mirati sulle rotte non coperte (`/api/inputs/upload`, `/api/jobs/stream`, `/api/jobs/{run_id}/log`, `/api/jobs/rerun-failed/{batch_id}`, `/api/credentials/*/test`, `/api/auxdata/*`), su `_start_ram_watchdog()`/`apply_preset()`, sulle chiavi i18n dinamiche, e aggiungere validazione AST `pwsh` in `test_launchers.py` quando `pwsh` è disponibile (obbligatoria in CI).

- [x] **TST-04** · Media · ex `M53` — **`test_job_runner.py:test_parallel_balances_cpu_cores` non isola `RUN_DIR` e fallisce in container con `< 8` CPU** (`docker/tests/test_job_runner.py:153-164`, `docker/tests/test_benchmark.py:104`): *Fix:* aggiungere fixture `runner`, mockare `job_runner.system_resources` e ripristinare i global di `job_runner` in teardown.

- [x] **TST-05** · Media · ex `M54` — **`test_updater.py` over-mocka `_fetch_latest_release` (0% coverage su SSRF allowlist e HTTP/JSON)** (`docker/tests/test_updater.py:7-9,52,89,130,180`): *Fix:* testare direttamente `_allowed_asset_url()`, `_http_get_json()` e `_fetch_latest_release()` mockando `urlopen`, e spostare `pytest.importorskip("fastapi")` dentro il solo test API.

### TST · priorità Bassa

- [x] **TST-06** · Bassa · ex `I2` — **Semplificazione sincronizzazione `start-polymer-macOS-Linux.command` ↔ `polymer-tui.ps1`:** considerare di condividere regole di validazione/hash/configurazione o estendere `docker/tests/test_launchers.py` per verificare la parità di comportamento tra Unix e Windows su tutti i flussi critici.

---

## 9. Documentazione (`DOC`)

*Ambito:* README, HOWTO, `CLAUDE.md`, release notes.

| Codice | Ex | Priorità | Stato | Titolo |
|---|---|---|---|---|
| **DOC-01** | `M57` | Media | risolto | Documentazione disallineata su selettore lingua (6 file) e troubleshooting `8501`/`POLYMER_DNS` (4 file) |
| **DOC-02** | `M58` | Media | risolto | `CLAUDE.md` obsoleto (`v0.2.0` vs `v0.4.1`, falsa affermazione "`polymer/` is NOT modified", mappa file incompleta) |
| **DOC-03** | `L28` | Bassa | risolto | Imprecisioni minori nella documentazione |

### DOC · priorità Media

- [x] **DOC-01** · Media · ex `M57` — **Documentazione disallineata su selettore lingua (6 file) e troubleshooting `8501`/`POLYMER_DNS` (4 file)** (`README.md:92-93`, `docker/README_DOCKER.md:10-11,103-105,199`, `docker/README_DOCKER.it.md:10-11,104-106,202`, `docker/HOWTO.md:160,318-320`, `docker/HOWTO.it.md:164-165,334-336`, `CLAUDE.md:45,151-152,248`): *Fix:* indicare la posizione reale del selettore `ENG`/`ITA` (footer sidebar in basso a sinistra sopra Impostazioni), aggiornare il pattern `127.0.0.1:${POLYMER_PORT:-8501}:8501` / `POLYMER_PORT=8502` e usare sintassi YAML valida `POLYMER_DNS: "8.8.8.8"`.

- [x] **DOC-02** · Media · ex `M58` — **`CLAUDE.md` obsoleto (`v0.2.0` vs `v0.4.1`, falsa affermazione "`polymer/` is NOT modified", mappa file incompleta)** (`CLAUDE.md:13-200`): *Fix:* aggiornare versione, patch locali in `polymer/` (NumPy 2.x + fix C1/C2 + eventuali H16), moduli mancanti (`benchmark.py`, `upstream-check.yml`, `check_upstream.py`, `.gitattributes`, `VALIDATED_SENSORS`, `postprocess_viirs`).

### DOC · priorità Bassa

- [x] **DOC-03** · Bassa · ex `L28` — **Imprecisioni minori nella documentazione.** Inaccuratezze docs minori: `polymer-docker-main` → `polymer-docker-master` (`HOWTO.md:94,192`, `HOWTO.it.md:96,196`); `**Apple menu **` / `**Apple **` malformati (`HOWTO.md:48`, `HOWTO.it.md:50`); URL Docker Desktop Linux vecchio (`README_DOCKER*.md:35`); `README.md:209-216` omette `cli postprocess_viirs`/`cli exec` e disallineamento label cartelle (`L192`); `Install/README.md` & `LEGGIMI.md` omettono nota su ZIP-install e disk check; `.github/release-notes/v0.4.0.md:9` cita `/api/schema` inesistente (è `/api/bootstrap`).

---

## Tabella di corrispondenza vecchi → nuovi codici

`C1`→`PIP-01` · `C2`→`PIP-02` · `C3`→`PIP-03` · `C4`→`CIC-01` · `C5`→`WIN-01` · `C6`→`WIN-02` · `C7`→`WIN-03` · `C8`→`WIN-04`  
`H1`→`SRV-01` · `H2`→`SRV-02` · `H3`→`SRV-03` · `H4`→`SRV-05` · `H5`→`SRV-04` · `H6`→`SRV-06` · `H7`→`SRV-08` · `H8`→`SRV-09`  
`H9`→`PIP-09` · `H10`→`PIP-07` · `H11`→`PIP-10` · `H12`→`PIP-05` · `H13`→`PIP-04` · `H14`→`PIP-06` · `H15`→`PIP-11` · `H16`→`PIP-08`  
`H17`→`WEB-01` · `H18`→`WEB-03` · `H19`→`SRV-07` · `H20`→`WEB-02` · `H21`→`WEB-04` · `H22`→`UNX-05` · `H23`→`UNX-07` · `H24`→`UNX-08`  
`H25`→`UNX-01` · `H26`→`UNX-02` · `H27`→`UNX-03` · `H28`→`UNX-09` · `H29`→`DKR-02` · `H30`→`DKR-01` · `H31`→`DKR-03` · `H32`→`UNX-04`  
`H33`→`UNX-06` · `H34`→`WIN-06` · `H35`→`WIN-05` · `H36`→`WIN-08` · `H37`→`WIN-09` · `H38`→`WIN-07` · `H39`→`CIC-02` · `H40`→`CIC-03`  
`H41`→`CIC-04` · `H42`→`TST-01` · `M1`→`SRV-10` · `M2`→`SRV-11` · `M3`→`SRV-16` · `M4`→`SRV-21` · `M5`→`SRV-13` · `M6`→`SRV-18`  
`M7`→`SRV-14` · `M8`→`SRV-15` · `M9`→`SRV-17` · `M10`→`SRV-19` · `M11`→`SRV-20` · `M12`→`SRV-12` · `M13`→`PIP-12` · `M14`→`PIP-19`  
`M15`→`PIP-15` · `M16`→`PIP-14` · `M17`→`PIP-16` · `M18`→`PIP-13` · `M19`→`PIP-17` · `M20`→`PIP-18` · `M21`→`WEB-08` · `M22`→`WEB-06`  
`M23`→`WEB-09` · `M24`→`WEB-07` · `M25`→`WEB-10` · `M26`→`WEB-11` · `M27`→`WEB-05` · `M28`→`WEB-12` · `M29`→`SRV-22` · `M30`→`DKR-05`  
`M31`→`DKR-04` · `M32`→`UNX-16` · `M33`→`UNX-14` · `M34`→`UNX-15` · `M35`→`UNX-10` · `M36`→`UNX-13` · `M37`→`UNX-12` · `M38`→`UNX-11`  
`M39`→`WIN-11` · `M40`→`WIN-10` · `M41`→`WIN-14` · `M42`→`WIN-12` · `M43`→`WIN-13` · `M44`→`CIC-06` · `M45`→`CIC-05` · `M46`→`CIC-07`  
`M47`→`CIC-08` · `M48`→`CIC-11` · `M49`→`CIC-09` · `M50`→`CIC-10` · `M51`→`CIC-12` · `M52`→`TST-02` · `M53`→`TST-04` · `M54`→`TST-05`  
`M55`→`TST-03` · `M56`→`CIC-13` · `M57`→`DOC-01` · `M58`→`DOC-02` · `L1`→`SRV-28` · `L2`→`SRV-24` · `L3`→`SRV-25` · `L4`→`SRV-23`  
`L5`→`SRV-29` · `L6`→`SRV-30` · `L7`→`SRV-31` · `L8`→`SRV-32` · `L9`→`SRV-26` · `L10`→`SRV-27` · `L11`→`PIP-26` · `L12`→`PIP-24`  
`L13`→`PIP-21` · `L14`→`PIP-23` · `L15`→`PIP-25` · `L16`→`PIP-22` · `L17`→`PIP-20` · `L18`→`WEB-14` · `L19`→`WEB-13` · `L20`→`WEB-16`  
`L21`→`WEB-15` · `L22`→`UNX-17` · `L23`→`UNX-18` · `L24`→`WIN-15` · `L25`→`WIN-16` · `L26`→`CIC-14` · `L27`→`CIC-15` · `L28`→`DOC-03`  
`L29`→`SRV-33` · `L30`→`DKR-06` · `I1`→`WEB-17` · `I2`→`TST-06`  
