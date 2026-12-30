# Polymer in Docker, con interfaccia grafica

> 🇬🇧 English version: [README_DOCKER.md](README_DOCKER.md)
>
> 🐣 Non hai mai usato Docker? Segui la guida passo-passo, clic per clic:
> **[HOWTO.it.md](HOWTO.it.md)** (🇬🇧 [HOWTO.md](HOWTO.md)).

Questa cartella contiene tutto il necessario per usare **Polymer** senza installare
Python, senza compilare nulla e senza usare la riga di comando. I parametri si
impostano da una pagina web che si apre nel browser. L'interfaccia è in inglese di
default; l'italiano si seleziona nella schermata dei Termini d'uso, con i pulsanti **ENG / ITA** in fondo al menu a sinistra, oppure in **Impostazioni**.

> **Licenza.** Polymer è di HYGEOS e **non può essere ridistribuito** (vedi
> `LICENCE.TXT`, Sezione 2). Per questo qui trovi solo le *istruzioni di
> costruzione*: l'immagine Docker viene creata sul tuo computer, in locale.
> Al primo avvio dovrai accettare i Termini d'uso di Polymer.

---

## Requisiti di sistema

- **Memoria (RAM):** almeno **8 GB** sul computer **e** assegnati a Docker Desktop / Docker Engine (**16 GB o più consigliati**). Allocazioni inferiori possono causare errori *out of memory* con scene pesanti (MSI 10 m, PRISMA) o più file in parallelo.
  - Il launcher e la pagina **Panoramica** controllano automaticamente la RAM del computer e di Docker all'avvio.
  - Dentro **Nuova correzione**, un **indicatore in tempo reale della RAM prevista** mostra il consumo stimato mentre modifichi sensore, risoluzione, ritaglio, worker paralleli o core CPU.
- **Spazio su disco:** ~8–10 GB liberi per costruire l'immagine Docker e scaricare i dati ausiliari (~1 GB), più spazio sufficiente per input Level-1 e risultati Level-2. Lo spazio libero sulle cartelle di input/output/cache viene verificato automaticamente prima di ogni avvio.
- **Test prestazioni e core consigliati:** in **Impostazioni → Test prestazioni di sistema e core consigliati**, avvia il test locale di ~3 secondi (senza immagini satellitari) per misurare la scalabilità dei core e applicare con un clic i parametri consigliati.

## 1. Installa Docker Desktop (una volta sola)

| Sistema | Link |
|---|---|
| Windows 10/11 | <https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe> |
| macOS (Apple Silicon: M1/M2/M3/M4) | <https://desktop.docker.com/mac/main/arm64/Docker.dmg> |
| macOS (Intel) | <https://desktop.docker.com/mac/main/amd64/Docker.dmg> |
| Linux | <https://docs.docker.com/desktop/setup/install/linux/> |

Installa, avvia **Docker Desktop** e aspetta che l'icona della balena sia stabile
(stato "running").

## 2. Scarica questo repository

- Pulsante verde **Code → Download ZIP** su GitHub, poi estrai la cartella;
- oppure, se hai git: `git clone <url-del-repository>`.

## 3. Avvia Polymer (primo avvio e avvii successivi)

### Primo avvio (build e configurazione iniziale)

1. Avvia il launcher per il tuo sistema (apre una **TUI interattiva** per avviare,
   fermare, riavviare, ricostruire, vedere log/RAM, scegliere le cartelle o
   consultare crediti e licenza del fork):
   - **Windows** → doppio clic su `start-polymer-Windows.bat` nella cartella principale
     (oppure `docker/launchers/Start-Polymer-Windows.bat`), oppure esegui
     `start-polymer-Windows.bat` da **Terminale di Windows** / Prompt dei comandi, oppure `.\start-polymer-Windows.ps1`
     / `.\start-polymer-Windows.bat` da **PowerShell** (se PowerShell blocca gli script `.ps1` tramite `ExecutionPolicy`, usa `.\start-polymer-Windows.bat`).
     (La prima volta: sul riquadro *"Windows ha protetto il PC"*, **Ulteriori
     informazioni → Esegui comunque**.)
   - **macOS** → doppio clic su `start-polymer-macOS-Linux.command` nella cartella principale
     (oppure `docker/launchers/Start-Polymer-macOS-Linux.command`), oppure `./start-polymer-macOS-Linux.command` nel **Terminale**.
   - **Linux** → da un terminale nella cartella del progetto esegui
     `./start-polymer-macOS-Linux.command` (oppure `bash start-polymer-macOS-Linux.command`). Funziona sia
     con Docker Desktop sia con Docker Engine + `docker-compose-plugin`.

2. **macOS, sblocco una tantum (solo se scaricato come ZIP).** Un launcher preso da uno ZIP scaricato viene messo
   in quarantena da Gatekeeper e perde il flag di eseguibile. Nel **Terminale**
   esegui una volta (trascina i file per non digitare i percorsi):

   ```bash
   xattr -dr com.apple.quarantine  <la cartella del progetto decompressa>
   chmod +x  <la cartella del progetto decompressa>/start-polymer-macOS-Linux.command  <la cartella del progetto decompressa>/docker/launchers/Start-Polymer-macOS-Linux.command
   ```

   Poi fai doppio clic. Se macOS lo blocca ancora, tasto destro → **Apri** →
   **Apri**, oppure **Impostazioni di Sistema → Privacy e sicurezza → Apri
   comunque**. (Con `git clone` invece dello ZIP non serve.)

3. Nella TUI scegli **1 Avvia Polymer e apri browser**. La **prima volta** la
   costruzione richiede **10–20 minuti** (scarica ~4 GB di librerie scientifiche e
   compila i moduli di calcolo).

4. Quando è pronto, il browser si apre da solo su **<http://localhost:8501>**.

### Avvii successivi (uso quotidiano)

Dopo la prima build, l'avvio richiede pochi secondi (il launcher avvia anche Docker Desktop se è chiuso):

- **Windows (Esplora file / Terminale di Windows / CMD):** doppio clic su `start-polymer-Windows.bat` oppure esegui `start-polymer-Windows.bat` nella cartella del progetto.
- **Windows (PowerShell / scheda PowerShell nel Terminale di Windows):** esegui `.\start-polymer-Windows.ps1` (oppure `.\start-polymer-Windows.bat`) nella cartella del progetto.
- **macOS (Finder / Terminale):** doppio clic su `start-polymer-macOS-Linux.command` oppure esegui `./start-polymer-macOS-Linux.command` nella cartella del progetto.
- **Avvio diretto (senza menu TUI):** aggiungi `start` (`start-polymer-Windows.bat start`, `.\start-polymer-Windows.ps1 start`, `./start-polymer-macOS-Linux.command start`).
- **Chiusura pulita:** clicca **Chiudi Polymer** in fondo al menu laterale della Web UI, oppure premi **`3`** (*Ferma container*) nella TUI.

> In alternativa, da un terminale nella cartella del repository:
> ```bash
> docker compose -f docker/docker-compose.yml up --build
> ```
>
> **Polymer CLI ufficiale (terminale):** premi **`c`** nella TUI (*Polymer CLI ufficiale*) oppure esegui `./start-polymer-macOS-Linux.command cli help` (`start-polymer-Windows.bat cli help` da Terminale / Prompt dei comandi Windows, o `.\start-polymer-Windows.ps1 cli help` da PowerShell) per lanciare `polymer` (v5), `polymer-v4` (v4 legacy), `polymer.get_auxdata`, `polymer.v4.ancillary_era5`, `polymer.postprocess_olci`, `polymer.v4.postprocess_modis`, `polymer.v4.postprocess_viirs` o aprire una shell nell'ambiente conda `polymer` dentro il container (funziona sia a container attivo sia fermo; i nomi relativi puntano a `/data/input` e `/data/output`).

## 4. Prima configurazione (nell'interfaccia)

Dopo aver accettato i **Termini d'uso** di Polymer, l'interfaccia si apre sulla
pagina **Panoramica**: mostra il flusso *Prepara → Correggi → Controlla* e una
lista di controllo. Lingua (**English** / **Italiano**), tema (automatico /
chiaro / scuro), limiti CPU/RAM e il **Test prestazioni di sistema e core consigliati** si configurano in qualsiasi momento da
**Impostazioni** (in fondo al menu a sinistra, sotto i pulsanti **ENG / ITA**; nella barra in alto c'è anche il
pulsante rapido per il tema). Tutto ciò che inserisci viene salvato in
`data/config/` e riutilizzato a ogni avvio successivo.

Nella pagina **Preparazione** (una volta sola):

1. **Dati di riferimento** — **Scarica / aggiorna dati ausiliari** (circa 1 GB).
2. **Account meteo** — utente/password (o API token Bearer) di
   [NASA Earthdata](https://urs.earthdata.nasa.gov/users/new) e/o la
   [CDS API key](https://cds.climate.copernicus.eu/user/register) (puoi
   verificarli prima di salvarli). Senza credenziali Polymer funziona per la
   maggior parte dei sensori con climatologie interne — **tranne PRISMA**.
3. **Cartelle** — mostra le cartelle input/output/config sul tuo computer (con
   pulsanti **Apri cartella** quando avviato dal launcher) e permette di
   sceglierne altre (attive dopo un riavvio dal launcher).
4. **Manutenzione e diagnostica** — pulizia sicura delle cache e pacchetto di
   diagnostica senza credenziali.

## 5. Elabora un prodotto

1. Porta i tuoi prodotti **Level-1** nella cartella di input (`data/input/` di
   default: cartelle `.SEN3` per Sentinel-3 OLCI, `.SAFE` per Sentinel-2 MSI,
   `.he5` per PRISMA, `.N1` per MERIS, `.L1C` per MODIS/VIIRS/SeaWiFS, `.nc` per
   PACE OCI / HYPSO…) **oppure** caricali al passo 1 di **Nuova correzione**
   (trascina uno `.zip` per i prodotti a cartella, o un prodotto a file singolo).
2. Apri **Nuova correzione** e segui i cinque passi; un riepilogo laterale
   mostra le impostazioni effettive e cosa resta da sistemare:
   1. **Scene** — seleziona un prodotto, o più prodotti per un lotto.
   2. **Sensore e meteo** — sensore e API di Polymer (`auto` li rileva, PRISMA
      compreso; per **HICO** sceglilo a mano), formato di output (`NetCDF4`
      predefinito, `HDF4` in v4, più esportazione **ENVI** facoltativa (nord in
      alto)), fonte dei dati meteo, preset dell'algoritmo e nome
      dell'output.
   3. **Maschere** — terra (escludi / correggi anche la terra / GSW con soglia e
      aggregazione), maschera nuvole, file maschera esterni (ritagliati in
      automatico), regioni rettangolari e bitmask di qualità.
   4. **Regolazioni** (facoltative) — core CPU (`multiprocessing`, predefinito
      `2`; aumentando i processi in parallelo aumenta l'uso della RAM), ritaglio,
      tutti i parametri di Polymer (i valori modificati sono segnati e
      ripristinabili uno per uno) ed eccezioni per singola scena.
   5. **Verifica e avvio** — l'elenco dei job, esecuzione seriale o parallela
      (con bilanciamento dei core), verifica pre-avvio automatica su prodotti, RAM prevista e spazio libero su disco, poi **Avvia
      correzione**.

   I **profili** salvano e ricaricano un'intera configurazione; il modulo resta
   anche come bozza se ricarichi la pagina.
3. **Attività → In corso** mostra barre di avanzamento, ETA e log; **Annulla**
   ferma un job o l'intero lotto. I job proseguono anche se chiudi il browser.
   Un lotto concluso mostra quali scene sono riuscite e un pulsante ripete solo
   quelle fallite. **Attività → Cronologia** elenca le elaborazioni passate e
   può ricaricarne la configurazione nel modulo.
4. **Risultati**: scegli un file di output, visualizza una mappa RGB/variabile o
   i **flag di qualità** (con orientamento **Nord in alto** facoltativo),
   **Scaricalo**, esporta un **GeoTIFF** georeferenziato o un cubo **ENVI** (entrambi con il nord in alto),
   apri la cartella di output o salva l'anteprima come PNG.

## 6. Fermare / aggiornare

- Fermare: clicca **Chiudi Polymer** in fondo al menu a sinistra (può
  chiudere anche la scheda del browser, Docker Desktop e il launcher), oppure esegui
  `docker compose -f docker/docker-compose.yml down`.
- Aggiornare dal launcher: esegui `./start-polymer-macOS-Linux.command update`
  (macOS/Linux) o `start-polymer-Windows.bat update` (Windows), oppure premi **`u`**
  nella TUI del launcher (conserva `data/` e riusa la cache Docker).
- Aggiornare dopo un `git pull` manuale: riavvia con il launcher (ricostruisce se serve) o
  `docker compose -f docker/docker-compose.yml up --build`.

## Dove finiscono i dati

Accanto al repository viene creata la cartella `data/`:

| Cartella | Contenuto |
|---|---|
| `data/input` | prodotti Level-1 da elaborare (li metti tu) |
| `data/output` | risultati Level-2 + `_jobs.log` (cronologia) |
| `data/auxdata` | tabelle statiche di Polymer (scaricate una volta) |
| `data/ancillary` | dati meteo scaricati automaticamente |
| `data/config` | credenziali cifrate (`.earthdata.enc`, `.cds.enc`), lingua, impostazioni e consenso alla licenza |

Nessuno di questi dati è dentro l'immagine: puoi cancellare e ricostruire
l'immagine senza perdere configurazione e download.

Su **Linux** il launcher avvia l'interfaccia con il tuo utente, così i file che
scrive in `data/` sono tuoi (non di `root`). Se la avvii a mano con
`docker compose`, esporta prima `POLYMER_UID=$(id -u) POLYMER_GID=$(id -g)` per
ottenere lo stesso. Su macOS / Windows ci pensa Docker Desktop.

Quando sposti le cartelle input / output, indica il percorso completo di una
**tua** cartella (es. `/Users/nome/satellite`, `D:\satellite`): dischi interi e
cartelle di sistema (`/`, `/etc`, `C:\Windows`, …) vengono rifiutati, perché la
cartella viene montata in lettura e scrittura nel container.

## Risoluzione problemi

| Problema | Soluzione |
|---|---|
| «porta 8501 già in uso» | Un altro programma sta usando quel numero. Chiudilo, oppure scrivi la riga `POLYMER_PORT=8502` nel file `data/config/dirs.env` (crealo se non c'è), riavvia Polymer e usa <http://localhost:8502>. |
| Build fallita a metà | `docker compose -f docker/docker-compose.yml build --no-cache` |
| Elaborazione più lenta del previsto su Apple Silicon | viene costruita automaticamente un'immagine `arm64` nativa. Se il tuo Docker è impostato per forzare `linux/amd64`, disattivalo così costruisce nativa. |
| «out of memory» durante l'elaborazione | in *Regolazioni* riduci **Numero di core CPU** (`multiprocessing`, predefinito `2`) a `0` o `1`, esegui **Impostazioni → Avvia test prestazioni** per calibrare i core sicuri, oppure aumenta la RAM in Docker Desktop → *Settings → Resources* (almeno 8 GB, 16+ GB consigliati) |
| Serve più spazio disco | l'immagine + dati ausiliari occupano ~6–7 GB; la verifica pre-avvio blocca l'avvio se `data/output` non ha spazio per il risultato + 250 MB di margine |

## Limiti noti

- L'immagine si costruisce nativa per `linux/amd64` e `linux/arm64` da
  `docker/environment.amd64.yml` e `docker/environment.arm64.yml` (installando
  i pacchetti PyPI ufficiali HYGEOS per Polymer v5.0.0).
- **PRISMA richiede due file** (`PRS_L1_STD_OFFL_*.he5` **e** `PRS_L2C_STD_*.he5`,
  stesso nome, entrambi in `data/input/`; con la v5 è accettato anche un unico
  file `PRS_L2C_*` con la stessa ora di acquisizione) **e** un account NASA
  Earthdata / Copernicus CDS per i dati meteo, sia in v4 sia in v5.
  L'interfaccia controlla entrambi e non parte altrimenti, indicando cosa manca
  (non cambia mai API per aggirare il problema).
- **PRISMA e l'API di Polymer:** con `auto` PRISMA usa la **v5** (consigliata,
  indicata sotto il selettore API); scegli **v4** esplicitamente per usare la
  catena legacy. `auto` passa alla v4 solo se è selezionata un'opzione
  disponibile solo in v4 (output HDF4, maschere esterne/personalizzate, preset
  dataset v4), e l'interfaccia indica quale.
- MODIS/VIIRS/SeaWiFS/HawkEye richiedono file **Level-1C** già preparati con `l2gen` (NASA
  OBPG), non incluso qui.
- L'interfaccia supporta sia l'**API v5.0.0** di Polymer (`run_polymer`,
  predefinita in modalità `auto` — tutti i 15 sensori inclusi OLCI, MSI, MERIS,
  MODIS, VIIRS, SeaWiFS, PRISMA, Landsat 8/9 OLI, HICO, PACE OCI, HYPSO, EnMAP,
  SGLI, VENµS e HawkEye; output NetCDF4, dati meteo NASA ed ERA5, soglie nuvole
  personalizzate, post-processing OLCI `STREAK`/`CLOUD_EDGE` opzionale) sia
  l'**API legacy v4** (`polymer.v4.main.run_atm_corr`, fallback automatico per
  CSV ASCII (il file deve avere una colonna `DETECTOR`, 0 se ignota; le colonne
  `TOAR_xx` sono riflettanze, `pi*L/(F0*cos(SZA))` già corrette per la
  polarizzazione, per MODIS, VIIRS e SeaWiFS, e radianze per MERIS e OLCI),
  SNAP NetCDF, HDF4, `ECMWFT` integrato Sentinel-2 e maschere esterne).
- **Ritaglio con Polymer v5:** righe e colonne del ritaglio si riferiscono
  sempre alla griglia originale del prodotto (come in v4). La v5 riorienta
  l'immagine (sud in alto) e l'interfaccia converte il ritaglio per PRISMA,
  MSI, Landsat 8/9, MERIS `.N1`, VENµS, HYPSO, PACE OCI ed EnMAP. Per OLCI,
  MERIS `.SEN3`, HICO, MODIS, VIIRS e SeaWiFS un ritaglio fa usare la v4 in
  `auto` (una v5 esplicita viene rifiutata), mentre le scene SGLI / HawkEye
  vanno elaborate intere. L'immagine di output v5 resta in questo orientamento
  sud in alto; latitudine e longitudine restano esatte.
- **Stato di validazione dei sensori:** al momento **PRISMA** è l'unico sensore
  validato end-to-end tramite questa GUI Docker (almeno due correzioni
  atmosferiche su immagini reali verificate con un esperto di telerilevamento),
  con l'API **v4**; PRISMA su v5.0.0 non è ancora stato verificato su immagini
  reali.
  Tutti gli altri sensori restano disponibili nell'interfaccia, ma non hanno
  ancora completato questa verifica (vedi la tabella in
  [`README.md`](../README.md#notes-and-limits)).
