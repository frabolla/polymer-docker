# GUIDA — Usare Polymer per la prima volta (tutto grafico, con Docker Desktop)

> 🇬🇧 English version: [HOWTO.md](HOWTO.md)

Questa guida è per chi **non ha mai usato Docker** e vuole fare **tutto con il
mouse** — nessun comando, niente da digitare.

Userai solo tre cose:

1. **Docker Desktop** — un'applicazione con una normale finestra, pulsanti e menu.
2. **Un avviatore (launcher)** — un file su cui fai doppio clic.
3. **L'interfaccia di Polymer** — una normale pagina web nel browser.

Le Parti 1–3 si fanno una volta sola. Dopo, usare Polymer è un doppio clic.

> **Prima di iniziare — Requisiti di sistema:** Polymer richiede un computer con
> almeno **8 GB di RAM** (**16 GB o più consigliati**) e almeno **8 GB**
> assegnati a Docker Desktop (oltre a ~10 GB liberi su disco per l'installazione
> e spazio per i file satellitari). Il launcher e l'interfaccia web verificano
> questi requisiti in automatico e ti avvisano se memoria o disco non bastano.

---

## Parte 1 — Installare Docker Desktop

### Windows 10 / 11

1. Scarica il programma di installazione:
   <https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe>
2. Fai doppio clic su **`Docker Desktop Installer.exe`**.
3. Lascia tutte le opzioni come proposte (mantieni spuntato **"Use WSL 2"**) e
   clicca **OK**. Se l'installazione propone di aggiungere componenti di Windows,
   **accetta**.
4. Al termine clicca **"Close and restart"**. Il PC si riavvia.
5. Dopo il riavvio apri **Docker Desktop** dal menu Start.
6. Nella finestra clicca **Accept** sul *Docker Subscription Service Agreement*
   (gratuito per uso personale).
7. Nella schermata di accesso clicca **"Continue without signing in"**, poi salta
   il sondaggio.
8. Guarda vicino all'orologio (in basso a destra; clicca la piccola **^** per
   mostrare le icone nascoste): compare l'icona di una balena 🐳. Aspetta che
   smetta di muoversi.

> Se Windows segnala che manca "WSL 2" anche dopo il riavvio, apri il messaggio
> di Docker Desktop stesso — ha un **pulsante** che lo installa per te — oppure
> segui <https://docs.docker.com/desktop/setup/install/windows-install/>.

### macOS

1. Scopri che Mac hai: menu **Apple** (in alto a sinistra) → **Informazioni
   su questo Mac**.
   - Dice **"Chip: Apple M1 / M2 / M3 / M4"** → hai un **Apple Silicon**.
   - Dice **"Processore: Intel"** → hai un **Intel**.
2. Scarica il programma di installazione giusto:
   - Apple Silicon: <https://desktop.docker.com/mac/main/arm64/Docker.dmg>
   - Intel: <https://desktop.docker.com/mac/main/amd64/Docker.dmg>
3. Fai doppio clic sul file **`Docker.dmg`** scaricato. Si apre una finestra con
   l'icona **Docker** e la cartella **Applicazioni** — trascina l'icona Docker
   sulla cartella Applicazioni.
4. Apri il **Launchpad** o la cartella **Applicazioni** e clicca **Docker**.
5. Un avviso dice che l'app è stata scaricata da Internet → clicca **Apri**.
6. Un avviso chiede l'**accesso privilegiato** → digita la password del tuo Mac e
   conferma (succede solo la prima volta).
7. Clicca **Accept** sull'accordo, poi **"Continue without signing in"**.
8. Compare l'icona di una balena 🐳 nella barra dei menu in alto. Aspetta che
   smetta di muoversi.

### Linux

Installa **Docker Desktop per Linux** scaricando il pacchetto per la tua
distribuzione da <https://docs.docker.com/desktop/setup/install/linux/> e
aprendolo con il tuo gestore di applicazioni, poi avvia **Docker Desktop** dal
menu delle applicazioni.

---

## Parte 2 — Verificare che Docker Desktop sia pronto

1. Apri la finestra di **Docker Desktop** (clicca l'icona della balena 🐳, poi
   **"Dashboard"** / **"Open Docker Desktop"** se serve).
2. Guarda l'**angolo in basso a sinistra** della finestra: devi vedere un
   **pallino verde** e la scritta **"Engine running"**.

✅ Se c'è scritto **"Engine running"**, sei pronto. Puoi ridurre a icona la
finestra; lascia l'app aperta.

---

## Parte 3 — Scaricare Polymer

1. Apri la pagina del progetto su GitHub nel browser.
2. Clicca il pulsante verde **`Code`**, poi **Download ZIP**.
3. Apri la cartella **Download** ed **estrai** (decomprimi) il file:
   - Windows: tasto destro sullo ZIP → **Estrai tutto… → Estrai**.
   - macOS: doppio clic sullo ZIP.
4. Ora hai una cartella, ad es. **`polymer-docker-master`**. Trascinala nella tua
   cartella **Documenti** così la ritrovi facilmente.

---

## Parte 4 — Primo avvio (TUI interattiva)

1. Apri la cartella della Parte 3 (puoi usare **`start-polymer-Windows.bat`** /
   **`start-polymer-macOS-Linux.command`** direttamente nella cartella principale, oppure
   aprire **`docker`** → **`launchers`**).

2. **Solo macOS — sblocco una tantum.** Un launcher preso da uno ZIP scaricato
   viene bloccato da macOS (Gatekeeper) e non è marcato come eseguibile. Fai
   questo una volta sola:
   1. Apri il **Terminale** (premi ⌘ + Spazio, scrivi `Terminale`, premi Invio).
   2. Nella finestra del Terminale scrivi `xattr -dr com.apple.quarantine `
      (lascia lo spazio finale), poi **trascina la cartella del progetto** dal
      Finder sulla finestra del Terminale e premi **Invio**.
   3. Scrivi `chmod +x ` (di nuovo, lascia lo spazio finale), **trascina**
      `start-polymer-macOS-Linux.command` e `docker/launchers/Start-Polymer-macOS-Linux.command`
      dal Finder sulla finestra del Terminale e premi **Invio**.

   (Se hai ottenuto il progetto con `git clone` invece che da ZIP, puoi saltare
   questo passo — git mantiene il file eseguibile.)

3. Avvia Polymer per il tuo sistema:
   - **Windows** → doppio clic su **`start-polymer-Windows.bat`** (oppure
     `docker/launchers/Start-Polymer-Windows.bat`)
   - **macOS** → doppio clic su **`start-polymer-macOS-Linux.command`** (oppure
     `docker/launchers/Start-Polymer-macOS-Linux.command`)
   - **Linux** → apri un terminale nella cartella del progetto ed esegui
     `./start-polymer-macOS-Linux.command` (oppure `bash start-polymer-macOS-Linux.command`)

   **macOS — solo la prima volta:** se compare ancora *"impossibile aprire perché
   proviene da uno sviluppatore non identificato"* (o *"Apple non può
   verificare…"*): tasto destro sul file → **Apri** → **Apri**. Se non c'è il
   pulsante **Apri**, vai in **Impostazioni di Sistema → Privacy e sicurezza**,
   scorri in fondo, clicca **Apri comunque** accanto al messaggio su
   `start-polymer-macOS-Linux.command`, poi conferma con **Apri**. Dopo, il
   doppio clic normale funziona.
   **Windows — solo la prima volta:** se compare il riquadro blu *"Windows ha
   protetto il PC"*, clicca **Ulteriori informazioni → Esegui comunque**.

4. Si apre la **TUI di Polymer Docker** nel terminale. Premi **Invio** (o **1**)
   su **Avvia Polymer e apri browser**. Vedrai scorrere il testo di costruzione
   e avvio — **il primo avvio richiede 10–20 minuti** perché scarica e compila i
   moduli scientifici. Le volte successive bastano pochi secondi.

5. Quando è pronto, il browser si apre da solo su
   **<http://localhost:8501>**.
   Se non si apre, scrivi tu quell'indirizzo nel browser, oppure usa il metodo
   con Docker Desktop della Parte 7.

✅ Devi vedere una pagina intitolata **"Polymer — Termini d'uso"**.

---

## Parte 5 — Configurare Polymer (nella pagina web)

### 5.1 Accettare i termini (e scegliere la lingua)

La prima pagina mostra i **Termini d'uso** di Polymer. In **alto a destra** ci
sono due pulsanti con le bandiere, **English** e **Italiano**: clicca quello che
preferisci (la scelta viene ricordata). Leggi il testo, spunta **"Ho letto e
accetto i Termini d'uso di Polymer"**, poi clicca **Continua**.

L'interfaccia si apre sulla pagina **Panoramica**. A sinistra c'è il menu —
**Panoramica**, **Preparazione**, **Nuova correzione**, **Attività**,
**Risultati**, **Guida** — e in fondo i pulsanti della lingua **ENG** / **ITA**,
**Impostazioni** (tema, limiti CPU/RAM ed eseguire il **Test prestazioni di sistema** di ~3 secondi
per sapere quanti core CPU usare), **FAQ** (domande frequenti, per esempio su come
cambiano i risultati tra Polymer v4 e v5) e **Chiudi Polymer**. Il pulsante
rotondo in alto a destra cambia anche il tema (automatico / chiaro / scuro). La
scheda **Stato di preparazione** della Panoramica dice cosa manca ancora (inclusi i controlli sulla RAM).

### 5.2 Scaricare i dati ausiliari

1. Clicca **Preparazione** nel menu a sinistra.
2. In **1 · Dati di riferimento**, clicca **"Scarica / aggiorna dati ausiliari"**.
3. Attendi il download di circa **1 GB** di tabelle di riferimento (compare una
   barra di avanzamento; puoi aprire il log). Si fa **una volta sola**.

✅ La scheda mostra un'etichetta verde **"Dati ausiliari presenti"**.

### 5.3 (Facoltativo) Account per i dati meteo

Polymer può scaricare in automatico ozono / vento / pressione se hai un account
gratuito. Senza, funziona per la maggior parte dei sensori con dati interni — ma
**PRISMA non parte** senza un account NASA Earthdata o Copernicus CDS.

In **Preparazione → 2 · Account meteo**, inserisci utente e password NASA
Earthdata (oppure il token API Bearer) e/o la tua API key Copernicus CDS, clicca **Verifica** per
controllarli, poi **Salva** (NASA / CDS). I link per registrarsi sono sotto i campi. Se ora
non vuoi un account, clicca **Salta le credenziali meteo per ora**.

---

## Parte 6 — Elaborare un prodotto satellitare

1. Metti i tuoi prodotti **Level-1** nella cartella **`data/input`**. Questa
   cartella si trova **dentro la cartella scompattata nella Parte 3**
   (`…/polymer-docker-master/data/input`) ed è comparsa da sola al primo avvio.
   Trascinaci dentro con il mouse le cartelle/i file dei prodotti.
   (**Preparazione → 3 · Cartelle** mostra il percorso esatto e ha il pulsante
   **Copia percorso**.)

   Accettati: cartelle `.SEN3` (Sentinel-3 OLCI), cartelle `.SAFE`
   (Sentinel-2 MSI), file `.he5` (PRISMA), file `.N1` (MERIS), file `.L1C`
   (MODIS / VIIRS / SeaWiFS), file `.nc` (PACE OCI / HYPSO).

   **PRISMA richiede due file:** il Level-1 (`PRS_L1_STD_OFFL_….he5`) **e** il
   suo compagno Level-2C (`PRS_L2C_STD_….he5`, stesso nome). Mettili **entrambi**
   in `data/input`; nell'interfaccia seleziona solo l'L1. PRISMA **richiede
   anche un account NASA Earthdata (o Copernicus CDS)** per i dati meteo.
   L'interfaccia ti avvisa se manca qualcosa e non avvia l'elaborazione.

2. Clicca **Nuova correzione** nel menu a sinistra. In alto compaiono cinque
   passi; un **Riepilogo** a destra mostra cosa hai scelto e cosa resta da
   sistemare. Passa da un passo all'altro con i pulsanti in basso (o cliccando
   un passo).
   1. **Scene** — spunta un prodotto (o più prodotti, per un lotto). Clicca
      l'icona di aggiornamento se hai appena copiato nuovi file. Qui puoi anche
      **Caricare un prodotto** (uno `.zip` per le cartelle `.SEN3` / `.SAFE`, o
      un file singolo).
   2. **Sensore e meteo** — lascia **Sensore** e **API Polymer** su automatico;
      la pagina mostra il sensore rilevato (per **PRISMA** e **HICO** sceglilo
      tu). Scegli il **formato di output** (`NetCDF`, predefinito, o `HDF` in v4;
      puoi anche spuntare l'esportazione **ENVI**, con il nord in alto) e
      clicca una fonte di **dati meteo**: **NASA Earthdata**, **Copernicus
      ERA5**, **ECMWF integrato** (solo Sentinel-2) o **Nessuno** (climatologie
      interne; non ammesso per PRISMA). Nulla è preselezionato.
   3. **Maschere** — come trattare la terra (**Escludi la terra**, predefinito;
      **Correggi anche i pixel di terra**; oppure **Usa la maschera GSW**),
      l'interruttore e le soglie della maschera nuvole, un eventuale file
      maschera esterno, regioni rettangolari e (chiuse) le bitmask di qualità.
      I valori predefiniti vanno bene nella maggior parte dei casi.
   4. **Regolazioni** — facoltative: core CPU (`multiprocessing`, predefinito `2`
      per contenere il consumo di RAM; aumentando i processi in parallelo
      aumenta anche l'uso della RAM — il riquadro **RAM prevista** nel Riepilogo
      si aggiorna in tempo reale mentre cambi le opzioni), ritaglio della scena, tutti i parametri
      di Polymer (un valore modificato ha un punto arancione e un pulsante di
      ripristino) e, con più scene, le eccezioni per singola scena.
   5. **Verifica e avvio** — una tabella mostra esattamente cosa verrà
      eseguito. Scegli esecuzione **Sequenziale** o **Parallela**. Una
      **verifica pre-avvio** controlla ogni prodotto, la RAM prevista e lo spazio
      libero su disco nella cartella di output prima di far partire il job. Poi
      clicca **Avvia correzione**.

   Suggerimento: il pulsante **Profili** (in alto a destra dei passi) salva
   l'intera configurazione con un nome e la ricarica in seguito.

3. La pagina passa ad **Attività → In corso**: barre di avanzamento, tempo
   residuo e log dettagliato si aggiornano durante l'elaborazione; **Annulla
   elaborazione** / **Annulla tutto** la fermano. Prosegue anche se chiudi il
   browser. Alla fine senti un breve suono e vedi quali scene sono riuscite;
   **Ripeti i … falliti** rilancia solo quelle fallite.
4. Apri **Risultati**: scegli il file di output a sinistra, clicca **Genera
   anteprima** per vedere una mappa RGB/variabile o i **flag di qualità** (con
   orientamento **Nord in alto** facoltativo), poi **Scarica questo file**,
   **Esporta GeoTIFF** (raster georeferenziato per GIS), **Esporta ENVI**,
   **Apri cartella** o **Salva anteprima PNG**. Il file si trova anche nella
   cartella **`data/output`**.

**Attività → Cronologia** mostra le elaborazioni passate (con ricerca e il
pulsante **Carica nel form** per riusare le impostazioni di un run). Nella
pagina **Preparazione**, **Manutenzione e diagnostica** permette di pulire le
vecchie cache in sicurezza o scaricare un pacchetto di diagnostica senza
credenziali. Quando hai finito, clicca **Chiudi Polymer** in fondo al menu a
sinistra per fermare Docker in modo pulito.

---

## Parte 7 — Gestire Polymer dalla finestra di Docker Desktop

Tutto qui sotto si fa con i pulsanti della finestra di Docker Desktop — senza
digitare nulla.

1. Apri **Docker Desktop** e clicca **Containers** nel menu a sinistra.
2. Vedi una riga chiamata **`polymer-gui`**.

| Vuoi… | Clicca… |
|---|---|
| **Aprire l'interfaccia** | il link blu **`8501:8501`** su quella riga — apre il browser sulla pagina di Polymer |
| **Fermare Polymer** | il pulsante **■ (Stop)** su quella riga |
| **Riavviarlo** | il pulsante **▶ (Start)** su quella riga |
| **Vedere cosa sta facendo** | il **nome** del container → la scheda **Logs** |
| **Eliminarlo** (per ricostruirlo da capo) | il pulsante **🗑 (Delete)** — la cartella `data/` viene conservata |

Per avviare Polymer dopo aver spento il computer: assicurati che Docker Desktop
mostri **"Engine running"**, poi fai doppio clic sul launcher (Parte 4) oppure
premi **▶** sulla riga `polymer-gui`.

---

## Parte 8 — Impostazioni e riparazione (tutto nella finestra di Docker Desktop)

Apri **Docker Desktop**, poi clicca l'**icona a ingranaggio ⚙ (Settings)** in
alto.

- **Regolare quanta memoria riserva Docker:** **Resources** → cursore **Memory**.
  Docker Desktop riserva questa quantità di RAM dal computer mentre è in
  esecuzione, *sia che Polymer stia lavorando o no* — imposta almeno **8 GB**
  (**16 GB o più consigliati** se il computer ha 16+ GB di RAM, soprattutto per
  Sentinel-2 MSI a 10 m, PRISMA o elaborazioni parallele).
  Il container di Polymer da solo usa circa **250 MB** da fermo.
  Su Windows puoi impostarlo anche in `C:\Users\<tu>\.wslconfig`:
  `[wsl2]` su una riga, `memory=8GB` (o `16GB`) sulla successiva; poi esegui `wsl --shutdown`.
- **Ripartire da zero se qualcosa è rotto:** clicca l'**icona a coleottero 🐞
  (Troubleshoot)** in alto → **"Clean / Purge data"** (oppure **"Reset to
  factory defaults"**). Poi rifai la Parte 4 (ricostruirà).
- **Liberare spazio su disco:** **Images** nel menu a sinistra → seleziona
  **`polymer-gui`** → **Delete**. I tuoi prodotti e risultati in `data/` non
  vengono toccati.

---

## Parte 9 — Aggiornare a una nuova versione

Quando è disponibile una nuova versione, in fondo alla barra laterale sinistra e
in **Impostazioni** compare un avviso:

1. Assicurati che non ci siano elaborazioni in corso.
2. Apri il launcher e scegli **`u · Controlla / aggiorna Polymer-GUI`** (oppure
   esegui `./start-polymer-macOS-Linux.command update` su macOS/Linux o
   `start-polymer-Windows.bat update` su Windows). La cartella `data/` non viene mai
   toccata e Docker ricostruisce solo ciò che è cambiato.
3. In alternativa, ferma `polymer-gui` in Docker Desktop, decomprimi il nuovo
   **ZIP** sopra la cartella esistente conservando `data/`, e fai doppio clic
   sul launcher.

---

## Problemi comuni

| Cosa vedi | Cosa fare |
|---|---|
| La finestra del launcher dice **"Docker is not running"** | Apri Docker Desktop, aspetta **"Engine running"** (in basso a sinistra), poi rifai doppio clic sul launcher. |
| L'icona della balena 🐳 continua a muoversi / **"Docker Desktop starting…"** non finisce mai | Tasto destro sulla balena → **Restart**. Se resta bloccato → riavvia il computer. |
| Il browser dice che **non riesce a connettersi** a `localhost:8501` | Al primo avvio aspetta qualche minuto in più. Poi controlla Docker Desktop → **Containers**: la riga `polymer-gui` deve dire **Running**. Clicca il suo link **`8501:8501`**. |
| Messaggio **"port 8501 already in use"** | Un altro programma sta usando quel numero. Chiudilo, oppure scrivi la riga `POLYMER_PORT=8502` nel file `data/config/dirs.env` (crealo se non c'è), riavvia Polymer e usa <http://localhost:8502>. |
| La build si ferma con **"load metadata for docker.io/mambaorg/micromamba …"** o un errore di rete / TLS | Docker non è riuscito a raggiungere Docker Hub. Verifica di essere online; se usi una **VPN o un proxy aziendale**, disconnettila (o fai autorizzare `hub.docker.com` / `registry-1.docker.io`); aspetta un minuto e rifai doppio clic sul launcher. Il launcher ora riprova il download da solo. |
| Il download dei dati ausiliari o la verifica delle credenziali fallisce con **"Name or service not known"** / **"Temporary failure in name resolution"** | Il container non riesce a risolvere gli indirizzi internet. Verifica che il computer sia online; se usi una VPN o una rete Wi-Fi pubblica, Polymer ora usa automaticamente i DNS del computer. Se la tua rete richiede comunque un server DNS specifico, imposta `POLYMER_DNS=<ip>` in `data/config/dirs.env` (oppure riavvia Docker Desktop: tasto destro sulla balena → **Restart**). |
| L'elaborazione si ferma con **"out of memory"** | In **Impostazioni**, avvia **Avvia test prestazioni** e clicca **Applica impostazioni consigliate** per calibrare automaticamente core CPU e worker paralleli sulla RAM di Docker. Oppure in **Nuova correzione → Regolazioni**, riduci **Numero di core CPU** (`multiprocessing`) a `0` o `1`, e in Docker Desktop → ⚙ **Settings → Resources** → imposta **Memory** ad almeno **8 GB** (**16+ GB** consigliati) → **Apply & restart**. |
| L'elaborazione è **più lenta del previsto su un Mac Apple Silicon** | Viene costruita in automatico una versione nativa Apple Silicon. Se sembra ancora emulata, controlla che Docker Desktop non stia forzando "Rosetta" / `linux/amd64` per questa immagine. |
| Non funziona niente, vuoi ripartire pulito | Docker Desktop → 🐞 **Troubleshoot → Clean / Purge data**, poi rifai la Parte 4. |

---

## Buono a sapersi

- Polymer è di HYGEOS e **non può essere condiviso o ridistribuito** (vedi
  `LICENCE.TXT`). Lo costruisci sul tuo computer e accetti i termini nella prima
  pagina.
- I tuoi prodotti, risultati, download, lingua e impostazioni stanno tutti nella
  cartella **`data/`** accanto al progetto decompresso — mai dentro Docker. Puoi
  cancellare e ricostruire il container senza perderli.
- MODIS / VIIRS / SeaWiFS richiedono file **Level-1C** preparati prima con
  `l2gen` (NASA OBPG); quel passaggio non fa parte di questo strumento.
