"""
Problem and error messages, English and Italian.

Every entry says what happened and, where the user can do something about it,
what to do. i18n merges this table into its own: use i18n.t("err....").
"""
from __future__ import annotations


def _m(en: str, it: str) -> dict[str, str]:
    return {"en": en, "it": it}


ERROR_STRINGS: dict[str, dict[str, str]] = {
    # ---------------------------------------------------------- checks before a run
    "err.pf.no_input": _m(
        "No input product specified. What to do: go back to the Scenes step and select at least one scene.",
        "Nessun prodotto di input indicato. Cosa fare: torna al passo Scene e seleziona almeno una scena.",
    ),
    "err.pf.input_missing": _m(
        "Input file not found: {name}. It was probably moved, renamed or deleted after you selected it. "
        "What to do: copy it back into the input folder, or reload the Scenes step and select it again.",
        "File di input non trovato: {name}. Probabilmente è stato spostato, rinominato o cancellato dopo la selezione. "
        "Cosa fare: ricopialo nella cartella di input, oppure ricarica il passo Scene e selezionalo di nuovo.",
    ),
    "err.pf.crop_int": _m(
        "Crop field '{field}' must be a whole number (got {value}). "
        "What to do: type a row or column number, or leave the field empty to use the whole scene.",
        "Il campo di ritaglio '{field}' deve essere un numero intero (hai inserito {value}). "
        "Cosa fare: scrivi un numero di riga o colonna, oppure lascia il campo vuoto per usare tutta la scena.",
    ),
    "err.pf.crop_start": _m(
        "The crop cannot start at a negative row or column: sline and scol must be >= 0 (got sline={sline}, scol={scol}). "
        "What to do: in the Masks step set the first row and first column to 0 or more.",
        "Il ritaglio non può iniziare da una riga o colonna negativa (sline={sline}, scol={scol}). "
        "Cosa fare: nel passo Maschere imposta la riga e la colonna iniziali a 0 o più.",
    ),
    "err.pf.crop_end_line": _m(
        "Crop: the last row (eline={eline}) must be greater than the first row (sline={sline}), otherwise nothing is left to process. "
        "What to do: in the Masks step raise the last row above {sline}, or set it to -1 to go to the end.",
        "Ritaglio: la riga finale (eline={eline}) non viene dopo quella iniziale (sline={sline}), quindi non resterebbe nulla da elaborare. "
        "Cosa fare: nel passo Maschere imposta la riga finale oltre {sline}, oppure -1 per arrivare in fondo.",
    ),
    "err.pf.crop_end_col": _m(
        "Crop: the last column (ecol={ecol}) must be greater than the first column (scol={scol}), otherwise nothing is left to process. "
        "What to do: in the Masks step raise the last column above {scol}, or set it to -1 to go to the end.",
        "Ritaglio: la colonna finale (ecol={ecol}) non viene dopo quella iniziale (scol={scol}), quindi non resterebbe nulla da elaborare. "
        "Cosa fare: nel passo Maschere imposta la colonna finale oltre {scol}, oppure -1 per arrivare in fondo.",
    ),
    "err.pf.msi_multiple": _m(
        "Sentinel-2 at {res} m with Polymer v4: the size of the cropped area ({names}) must be a multiple of {factor}. "
        "What to do: change the first or last value so that the difference is divisible by {factor}, or choose 60 m resolution.",
        "Sentinel-2 a {res} m con Polymer v4: la dimensione dell'area ritagliata ({names}) deve essere un multiplo di {factor}. "
        "Cosa fare: cambia il valore iniziale o finale in modo che la differenza sia divisibile per {factor}, oppure scegli la risoluzione 60 m.",
    ),
    "err.pf.crop_unsupported": _m(
        "Crop bounds are not supported for ASCII CSV or SNAP NetCDF inputs with Polymer v4. "
        "What to do: empty the four crop fields in the Masks step.",
        "Il ritaglio non è possibile per input CSV o NetCDF di SNAP con Polymer v4. "
        "Cosa fare: svuota i quattro campi di ritaglio nel passo Maschere.",
    ),
    "err.pf.crop_v5": _m(
        "Polymer API v5 cannot crop this {product} in the same pixel coordinates as v4: its reader re-orients the image. "
        "What to do: process the full scene, or choose API v4 (or Auto) in the Sensor & meteo step.",
        "Polymer API v5 non può ritagliare questo {product} con le stesse coordinate della v4: il suo lettore ri-orienta l'immagine. "
        "Cosa fare: elabora la scena intera, oppure scegli API v4 (o Auto) nel passo Sensore e meteo.",
    ),
    "err.pf.product": _m("product", "prodotto"),
    "err.pf.pace_bands": _m(
        "PACE OCI with Polymer v5: only some of the three band lists are filled in. "
        "What to do: in Fine-tuning fill in bands_corr, bands_oc and bands_rw together, or leave all three empty.",
        "PACE OCI con Polymer v5: hai compilato solo alcune delle tre liste di bande. "
        "Cosa fare: in Regolazioni compila bands_corr, bands_oc e bands_rw tutte insieme, oppure lasciale tutte vuote.",
    ),
    "err.pf.v5_mask": _m(
        "External mask files and rectangular mask regions work with Polymer API v4 only. "
        "What to do: choose API v4 (or Auto) in the Sensor & meteo step, or remove the mask in the Masks step.",
        "I file di maschera esterna e le regioni rettangolari funzionano solo con Polymer API v4. "
        "Cosa fare: scegli API v4 (o Auto) nel passo Sensore e meteo, oppure togli la maschera nel passo Maschere.",
    ),
    "err.pf.mask_missing": _m(
        "External mask file not found: {name}. "
        "What to do: upload it again in the Masks step, or select another mask.",
        "File di maschera esterna non trovato: {name}. "
        "Cosa fare: caricala di nuovo nel passo Maschere, oppure selezionane un'altra.",
    ),
    "err.pf.mask_outside": _m(
        "The external mask must be inside the input folder (/data/input) or /data/auxdata/masks. "
        "What to do: upload it from the Masks step, then select it from the list.",
        "La maschera esterna deve stare nella cartella di input o in data/auxdata/masks. "
        "Cosa fare: caricala dal passo Maschere, poi selezionala dall'elenco.",
    ),
    "err.pf.mask_not_2d": _m(
        "External mask must be 2D (rows × columns), but this one has shape {shape}. "
        "What to do: export a single band or layer and load that file instead.",
        "La maschera esterna deve essere bidimensionale (righe × colonne), ma questa ha dimensioni {shape}. "
        "Cosa fare: esporta una sola banda o livello e carica quel file.",
    ),
    "err.pf.altitude": _m(
        "Invalid 'altitude' value: {value}. What to do: enter a height in metres (a number), or leave the field empty.",
        "Valore di 'altitude' non valido: {value}. Cosa fare: inserisci una quota in metri (un numero), oppure lascia il campo vuoto.",
    ),
    "err.pf.needs_v5": _m(
        "Sensor '{sensor}' works only with Polymer API v5. "
        "What to do: choose API Auto or v5 in the Sensor & meteo step.",
        "Il sensore '{sensor}' funziona solo con Polymer API v5. "
        "Cosa fare: scegli API Auto o v5 nel passo Sensore e meteo.",
    ),
    "err.pf.prisma_l2_file": _m(
        "This is a PRISMA Level-2 file, which cannot be processed. "
        "What to do: select the Level-1 product ({prefix}...he5); its L2C companion is found "
        "automatically in the same folder.",
        "Questo è un file PRISMA di Livello 2, che non si può elaborare. "
        "Cosa fare: seleziona il prodotto di Livello 1 ({prefix}...he5); il file L2C che lo accompagna "
        "viene trovato da solo nella stessa cartella.",
    ),
    "err.pf.prisma_companion_v4": _m(
        "PRISMA needs both files: the L1 and its L2C companion '{expected}' in the same folder "
        "(this one is missing). What to do: download the L2C of the same acquisition and copy it next to "
        "the L1, with that exact name (Polymer API v4 looks for no other).",
        "PRISMA richiede due file: l'L1 e il suo L2C '{expected}' nella stessa cartella (questo manca). "
        "Cosa fare: scarica l'L2C della stessa acquisizione e copialo accanto all'L1 con esattamente "
        "quel nome (Polymer API v4 non ne cerca altri).",
    ),
    "err.pf.prisma_companion": _m(
        "PRISMA needs both files: the L1 and its L2C companion '{expected}' (or a single PRS_L2C_* file "
        "with the same acquisition time) in the same folder (this one is missing). "
        "What to do: download the L2C of the same acquisition and copy it next to the L1.",
        "PRISMA richiede due file: l'L1 e il suo L2C '{expected}' (o un solo file PRS_L2C_* con la stessa "
        "ora di acquisizione) nella stessa cartella (questo manca). "
        "Cosa fare: scarica l'L2C della stessa acquisizione e copialo accanto all'L1.",
    ),
    "err.pf.prisma_no_climatology": _m(
        "PRISMA has no built-in climatologies, so the meteo source 'none' does not work. "
        "What to do: in the Sensor & meteo step choose NASA Earthdata or Copernicus ERA5.",
        "PRISMA non ha climatologie incluse, quindi la fonte meteo 'none' non funziona. "
        "Cosa fare: nel passo Sensore e meteo scegli NASA Earthdata o Copernicus ERA5.",
    ),
    "err.pf.prisma_meteo": _m(
        "PRISMA needs meteo data (ozone, wind, pressure) downloaded from NASA Earthdata or Copernicus "
        "ERA5 (with both Polymer API v4 and v5), and no account is saved. What to do: on the Setup page add a NASA Earthdata account or "
        "a Copernicus CDS key, then start again.",
        "PRISMA ha bisogno di dati meteo (ozono, vento, pressione) scaricati da NASA Earthdata o "
        "Copernicus ERA5 (con Polymer API v4 e v5), e non c'è nessun account salvato. Cosa fare: nella "
        "pagina Setup aggiungi un account NASA Earthdata o una chiave Copernicus CDS, poi riavvia.",
    ),
    "err.pf.gsw_sensor": _m(
        "The '{sensor}' reader does not support the GSW land mask. What to do: in the Masks step choose "
        "'Mask land out (default)' or 'Correct land pixels too' for Land handling.",
        "Il lettore '{sensor}' non supporta la maschera di terra GSW. Cosa fare: nel passo Maschere, "
        "alla voce sulla terra, scegli di mascherarla (predefinito) o di correggere anche i pixel di terra.",
    ),
    "err.pf.gsw_agg": _m(
        "The GSW aggregation factor must be a power of 2 (got {value}). "
        "What to do: in the Masks step use 1, 2, 4, 8 or 16.",
        "Il fattore di aggregazione GSW deve essere una potenza di 2 (ricevuto {value}). "
        "Cosa fare: nel passo Maschere usa 1, 2, 4, 8 o 16.",
    ),
    "err.pf.gsw_threshold": _m(
        "The GSW water threshold must be between 0 and 100 (got {value}). "
        "What to do: in the Masks step enter a percentage, for example 50.",
        "La soglia d'acqua GSW deve essere tra 0 e 100 (ricevuto {value}). "
        "Cosa fare: nel passo Maschere scrivi una percentuale, per esempio 50.",
    ),
    "err.ql.no_latlon": _m(
        "This result has no usable latitude/longitude (2D arrays), so a GeoTIFF cannot be made. "
        "What to do: use the ENVI export, or check that the input product has coordinates.",
        "Questo risultato non ha latitudine e longitudine utilizzabili (griglie 2D), quindi non si può "
        "creare un GeoTIFF. Cosa fare: usa l'esportazione ENVI, oppure controlla che il prodotto di "
        "partenza abbia le coordinate.",
    ),
    "err.ql.no_variable": _m(
        "This result contains no map (2D variable) that can be shown or exported. "
        "What to do: check the output variables chosen for the run, then process the scene again.",
        "Questo risultato non contiene nessuna mappa (variabile 2D) da mostrare o esportare. "
        "Cosa fare: controlla le variabili di uscita scelte per l'elaborazione, poi rielabora la scena.",
    ),
    "err.ql.no_flags": _m(
        "This result has no quality-flag variable (bitmask/flags). "
        "What to do: process the scene again keeping the flags among the output variables.",
        "Questo risultato non contiene i flag di qualità (bitmask/flags). "
        "Cosa fare: rielabora la scena tenendo i flag tra le variabili di uscita.",
    ),
    "err.pf.v5_no_sensor": _m(
        "Polymer API v5 does not support sensor '{sensor}'. "
        "What to do: choose API v4 (or Auto), or another sensor, in the Sensor & meteo step.",
        "Polymer API v5 non supporta il sensore '{sensor}'. "
        "Cosa fare: scegli API v4 (o Auto), oppure un altro sensore, nel passo Sensore e meteo.",
    ),
    "err.pf.hawkeye_l1a": _m(
        "SeaHawk HawkEye needs a Level-1C (.L1C) product, but this is a raw L1A file, which cannot be converted here. "
        "What to do: convert it with NASA OBPG l2gen, or download the L1C product.",
        "SeaHawk HawkEye richiede un prodotto Level-1C (.L1C), ma questo è un file L1A grezzo, che non si può convertire qui. "
        "Cosa fare: convertilo con l2gen di NASA OBPG, oppure scarica il prodotto L1C.",
    ),
    "err.pf.outname_control": _m(
        "Invalid output file name: it contains control characters (invisible ones, for example a line break). "
        "What to do: delete the name and type it again, or leave it empty for an automatic name.",
        "Nome del file di output non valido: contiene caratteri invisibili (per esempio un a capo). "
        "Cosa fare: cancella il nome e riscrivilo, oppure lascialo vuoto per il nome automatico.",
    ),
    "err.pf.v5_hdf_name": _m(
        "Polymer API v5 writes NetCDF (.nc) files only, but the output name ends in '.hdf'. "
        "What to do: change the extension to .nc, or choose API v4 if you need HDF.",
        "Polymer API v5 scrive solo file NetCDF (.nc), ma il nome di output finisce con '.hdf'. "
        "Cosa fare: cambia l'estensione in .nc, oppure scegli API v4 se ti serve l'HDF.",
    ),
    "err.pf.outname_same": _m(
        "The output file name is the same as the input product, which would be overwritten. "
        "What to do: choose a different output name, or leave it empty.",
        "Il nome del file di output è uguale al prodotto di input, che verrebbe sovrascritto. "
        "Cosa fare: scegli un nome di output diverso, oppure lascialo vuoto.",
    ),
    "err.pf.csv_v5": _m(
        "ASCII CSV inputs work only with Polymer API v4. What to do: choose API v4 (or Auto) in the Sensor & meteo step.",
        "I file CSV funzionano solo con Polymer API v4. Cosa fare: scegli API v4 (o Auto) nel passo Sensore e meteo.",
    ),
    "err.pf.csv_sensor": _m(
        "For a CSV file the sensor cannot be guessed. "
        "What to do: in the Sensor & meteo step choose sensor OLCI, MERIS, MODIS, VIIRS or SeaWiFS.",
        "Per un file CSV il sensore non si può indovinare. "
        "Cosa fare: nel passo Sensore e meteo scegli OLCI, MERIS, MODIS, VIIRS o SeaWiFS.",
    ),
    "err.pf.csv_detector": _m(
        "The CSV file has no DETECTOR column, which Polymer requires. "
        "What to do: add a DETECTOR column (values separated by ';', use 0 if unknown) and load the file again.",
        "Nel file CSV manca la colonna DETECTOR, che Polymer richiede. "
        "Cosa fare: aggiungi una colonna DETECTOR (valori separati da ';', usa 0 se non lo conosci) e ricarica il file.",
    ),
    "err.pf.ecmwft_v5": _m(
        "Embedded ECMWF data ('ECMWFT') can only be used for Sentinel-2 MSI with Polymer API v4. "
        "What to do: choose API v4 (or Auto), or another meteo source.",
        "I dati ECMWF inclusi nel prodotto ('ECMWFT') si usano solo per Sentinel-2 MSI con Polymer API v4. "
        "Cosa fare: scegli API v4 (o Auto), oppure un'altra fonte meteo.",
    ),
    "err.pf.ecmwft_sensor": _m(
        "Embedded ECMWF data ('ECMWFT') exist only in Sentinel-2 MSI products, not in '{sensor}'. "
        "What to do: choose NASA Earthdata, Copernicus ERA5 or 'none' in the Sensor & meteo step.",
        "I dati ECMWF inclusi ('ECMWFT') esistono solo nei prodotti Sentinel-2 MSI, non in '{sensor}'. "
        "Cosa fare: scegli NASA Earthdata, Copernicus ERA5 o 'nessuno' nel passo Sensore e meteo.",
    ),
    "err.pf.nasa_missing": _m(
        "NASA Earthdata is the chosen meteo source, but no Earthdata account is saved. "
        "What to do: add it on the Setup page, or choose ERA5.",
        "Hai scelto NASA Earthdata come fonte meteo, ma non c'è nessun account Earthdata salvato. "
        "Cosa fare: aggiungilo nella pagina Preparazione, oppure scegli ERA5.",
    ),
    "err.pf.era5_missing": _m(
        "Copernicus ERA5 is the chosen meteo source, but no CDS key is saved. "
        "What to do: add it on the Setup page, or choose NASA.",
        "Hai scelto Copernicus ERA5 come fonte meteo, ma non c'è nessuna chiave CDS salvata. "
        "Cosa fare: aggiungila nella pagina Preparazione, oppure scegli NASA.",
    ),
    "err.pf.preset": _m(
        "Unknown preset: {preset}. It may come from a profile saved with another version. "
        "What to do: choose a preset from the list in the Sensor & meteo step.",
        "Preset sconosciuto: {preset}. Forse viene da un profilo salvato con un'altra versione. "
        "Cosa fare: scegli un preset dall'elenco nel passo Sensore e meteo.",
    ),
    "err.pf.fmt": _m(
        "Unknown output format: {fmt}. What to do: choose NetCDF or HDF in the Sensor & meteo step.",
        "Formato di output sconosciuto: {fmt}. Cosa fare: scegli NetCDF o HDF nel passo Sensore e meteo.",
    ),
    "err.pf.unc_sensor": _m(
        "Pixel uncertainties (uncertainties=1) work in Polymer v4 only for native Sentinel-3 OLCI (.SEN3) "
        "and Sentinel-2 MSI (.SAFE) products, not for '{source}'. "
        "What to do: set uncertainties to 0 in Fine-tuning.",
        "Le incertezze per pixel (uncertainties=1) in Polymer v4 funzionano solo per i prodotti originali Sentinel-3 OLCI (.SEN3) "
        "e Sentinel-2 MSI (.SAFE), non per '{source}'. "
        "Cosa fare: imposta uncertainties a 0 in Regolazioni.",
    ),
    "err.pf.unc_datasets": _m(
        "You asked for uncertainty datasets ({names}), which require uncertainties=1. "
        "What to do: set uncertainties to 1 in Fine-tuning, or remove them from the dataset list.",
        "Hai chiesto dataset di incertezza ({names}), che richiedono uncertainties=1. "
        "Cosa fare: imposta uncertainties a 1 in Regolazioni, oppure toglili dall'elenco dei dataset.",
    ),
    "err.pf.partial_value": _m(
        "Invalid 'partial' value: {value}. What to do: use a whole number, or 0 for the normal full processing.",
        "Valore di 'partial' non valido: {value}. Cosa fare: usa un numero intero, oppure 0 per l'elaborazione completa.",
    ),
    "err.pf.partial_datasets": _m(
        "Partial processing (partial={value}) skips the atmospheric optimisation, so the default outputs "
        "(Rw, logchl, logfb) do not exist. What to do: set partial to 0, or list in 'datasets' only variables "
        "computed before it, for example [\"latitude\", \"longitude\", \"bitmask\", \"Rtoa\"].",
        "L'elaborazione parziale (partial={value}) salta l'ottimizzazione atmosferica, quindi i risultati predefiniti "
        "(Rw, logchl, logfb) non esistono. Cosa fare: imposta partial a 0, oppure elenca in 'datasets' solo variabili "
        "calcolate prima, per esempio [\"latitude\", \"longitude\", \"bitmask\", \"Rtoa\"].",
    ),
    "err.pf.partial_optim": _m(
        "Partial processing (partial={value}) does not compute these datasets: {names}. "
        "What to do: remove them from the dataset list, or set partial to 0.",
        "L'elaborazione parziale (partial={value}) non calcola questi dataset: {names}. "
        "Cosa fare: toglili dall'elenco dei dataset, oppure imposta partial a 0.",
    ),
    "err.pf.v5_named": _m(
        "Polymer API v5 output mode 'named' needs a list of variable names ('outputs_names'), which is empty. "
        "What to do: in Fine-tuning write the names as a list, for example [\"rho_w\", \"logchl\"], or change output mode.",
        "La modalità di output 'named' di Polymer API v5 richiede un elenco di nomi di variabili ('outputs_names'), che è vuoto. "
        "Cosa fare: in Regolazioni scrivi i nomi come elenco, per esempio [\"rho_w\", \"logchl\"], oppure cambia modalità.",
    ),
    "err.pf.meteo_needed": _m(
        "Sensor '{sensor}' has no built-in climatologies, so it needs downloaded meteo data. "
        "What to do: choose NASA Earthdata or Copernicus ERA5 as the meteo source{other}, "
        "and save the matching account on the Setup page.",
        "Il sensore '{sensor}' non ha climatologie interne, quindi servono dati meteo scaricati. "
        "Cosa fare: scegli NASA Earthdata o Copernicus ERA5 come fonte meteo{other}, "
        "e salva l'account corrispondente nella pagina Preparazione.",
    ),
    "err.pf.meteo_other_msi": _m(", or 'ECMWFT' (embedded ECMWF)", ", oppure 'ECMWFT' (ECMWF incluso)"),
    "err.pf.disk_output": _m(
        "Insufficient free disk space in output folder ({path}): {free} MB available, about {need} MB needed "
        "({est} MB of results + {margin} MB safety margin). What to do: delete old results you no longer need, "
        "free space on the disk, or crop the scene.",
        "Spazio libero insufficiente nella cartella di output ({path}): "
        "{free} MB liberi, ne servono circa {need} ({est} MB di risultati + {margin} MB di margine). "
        "Cosa fare: cancella i vecchi risultati che non ti servono, libera spazio sul disco, oppure ritaglia la scena.",
    ),
    "err.pf.disk_data": _m(
        "Insufficient free disk space in data folder ({path}) for the meteo/GSW download cache: {free} MB available, "
        "about {need} MB needed. What to do: empty the cache on the Settings page, or free space on the disk.",
        "Spazio libero insufficiente nella cartella dati ({path}) per i dati meteo/GSW da scaricare: "
        "{free} MB liberi, ne servono circa {need}. Cosa fare: svuota la cache dalla pagina Impostazioni, oppure libera spazio sul disco.",
    ),
    "err.pf.disk_shared": _m(
        "Insufficient combined free disk space on the disk shared by results and cache ({path}): {free} MB available, "
        "about {need} MB needed ({est} MB of results + {cache} MB of cache + {margin} MB safety margin). "
        "What to do: delete old results, empty the cache on the Settings page, or free space on the disk.",
        "Spazio libero insufficiente sul disco usato sia dai risultati sia dalla cache ({path}): {free} MB liberi, "
        "ne servono circa {need} ({est} MB di risultati + {cache} MB di cache + {margin} MB di margine). "
        "Cosa fare: cancella vecchi risultati, svuota la cache dalla pagina Impostazioni, oppure libera spazio sul disco.",
    ),

    # ------------------------------------------------------- parameters (Fine-tuning)
    "err.param.calib_object": _m(
        "Parameter 'calib' must pair each wavelength with a gain. What to do: write it like {\"412\": 1.01, \"443\": 0.99}.",
        "Il parametro 'calib' deve associare un guadagno a ogni lunghezza d'onda. Cosa fare: scrivilo così {\"412\": 1.01, \"443\": 0.99}.",
    ),
    "err.param.calib_empty": _m(
        "Parameter 'calib' is empty. What to do: add at least one band, or write null to turn calibration off.",
        "Il parametro 'calib' è vuoto. Cosa fare: aggiungi almeno una banda, oppure scrivi null per disattivare la calibrazione.",
    ),
    "err.param.calib_key": _m(
        "Invalid band key in 'calib': {band}. What to do: use the wavelength in nm as a positive whole number, for example 443.",
        "Banda non valida in 'calib': {band}. Cosa fare: usa la lunghezza d'onda in nm come numero intero positivo, per esempio 443.",
    ),
    "err.param.calib_dup": _m(
        "Band {band} appears twice in 'calib'. What to do: keep only one value for it.",
        "La banda {band} compare due volte in 'calib'. Cosa fare: lascia un solo valore.",
    ),
    "err.param.calib_gain": _m(
        "Invalid gain for band {band} in 'calib': {value}. What to do: use a number greater than 0 (1.0 means no change).",
        "Guadagno non valido per la banda {band} in 'calib': {value}. Cosa fare: usa un numero maggiore di 0 (1.0 = nessuna modifica).",
    ),
    "err.param.weights_list": _m(
        "Parameter '{name}' must be a list of numbers from 0 up (formulas are not allowed). "
        "What to do: write it like [1, 1, 0.5], or leave it empty.",
        "Il parametro '{name}' deve essere un elenco di numeri da 0 in su (non sono ammesse formule). "
        "Cosa fare: scrivilo così [1, 1, 0.5], oppure lascialo vuoto.",
    ),
    "err.param.weights_value": _m(
        "Invalid weight value in '{name}': {value}. What to do: use only numbers from 0 up.",
        "Peso non valido in '{name}': {value}. Cosa fare: usa solo numeri da 0 in su.",
    ),
    "err.param.rod_version": _m(
        "Invalid 'rod_version': {value}. What to do: choose 4 or 5.",
        "Valore di 'rod_version' non valido: {value}. Cosa fare: scegli 4 o 5.",
    ),
    "err.param.datasets": _m(
        "Parameter 'datasets' must be a non-empty list of names. What to do: write it like [\"Rw\", \"logchl\"], or remove it.",
        "Il parametro 'datasets' deve essere un elenco di nomi non vuoto. Cosa fare: scrivilo così [\"Rw\", \"logchl\"], oppure toglilo.",
    ),
    "err.param.dataset_preset": _m(
        "Unknown v4_dataset_preset: {preset}. What to do: choose one from the list in Fine-tuning.",
        "Insieme di dataset v4 sconosciuto: {preset}. Cosa fare: scegline uno dall'elenco in Regolazioni.",
    ),

    # ------------------------------------------------- external mask, during the run
    "err.mask.band": _m(
        "The mask {name} has no band {band} (it has {count}). What to do: change the number in the 'variable' field of the Masks step.",
        "La maschera {name} non ha la banda {band} (ne ha {count}). Cosa fare: cambia il numero nel campo 'variabile' del passo Maschere.",
    ),
    "err.mask.open": _m(
        "Could not open the GeoTIFF mask {name}: the file is damaged or not a GeoTIFF. What to do: export it again and upload it.",
        "Impossibile aprire la maschera GeoTIFF {name}: il file è danneggiato o non è un GeoTIFF. Cosa fare: esportalo di nuovo e ricaricalo.",
    ),
    "err.mask.empty": _m(
        "The mask file {name} contains no data layer. What to do: check the file and upload a correct one.",
        "Il file di maschera {name} non contiene nessun livello di dati. Cosa fare: controlla il file e caricane uno corretto.",
    ),
    "err.mask.no_var": _m(
        "The mask file {name} has no variable called '{var}'. It contains: {available}. "
        "What to do: write one of these names in the 'variable' field of the Masks step, or leave it empty.",
        "Nel file di maschera {name} non c'è una variabile chiamata '{var}'. Contiene: {available}. "
        "Cosa fare: scrivi uno di questi nomi nel campo 'variabile' del passo Maschere, oppure lascialo vuoto.",
    ),
    "err.mask.outside_scene": _m(
        "The crop (rows {r0}:{r1}, columns {c0}:{c1}) goes outside full scene size {size}, so the mask cannot be cut to match. "
        "What to do: reduce the crop values in the Masks step.",
        "Il ritaglio (righe {r0}:{r1}, colonne {c0}:{c1}) esce dalla scena intera ({size}), quindi la maschera non si può ritagliare. "
        "Cosa fare: riduci i valori di ritaglio nel passo Maschere.",
    ),
    "err.mask.shape": _m(
        "The external mask does not match the scene: it is {mask} pixels (rows, columns), the scene is {scene}. "
        "What to do: use a mask made on this same scene, with the same size.",
        "La maschera esterna non corrisponde alla scena: è di {mask} pixel (righe, colonne), la scena di {scene}. "
        "Cosa fare: usa una maschera creata su questa stessa scena, con le stesse dimensioni.",
    ),

    # ----------------------------------------------------- warnings before a run
    "err.warn.sensor_auto": _m(
        "The sensor could not be recognised from the file name. What to do: choose it in the Sensor & meteo step.",
        "Il sensore non si riconosce dal nome del file. Cosa fare: sceglilo nel passo Sensore e meteo.",
    ),
    "err.warn.csv_reflectance": _m(
        "CSV columns TOAR_xx are read as top-of-atmosphere reflectances, pi*L/(F0*cos(sun zenith)), already corrected "
        "for polarisation: if your file contains radiances the results will be wrong or empty.",
        "Le colonne TOAR_xx del CSV vengono lette come riflettanze in cima all'atmosfera, pi*L/(F0*cos(zenith solare)), "
        "già corrette per la polarizzazione: se il file contiene radianze i risultati saranno sbagliati o vuoti.",
    ),
    "err.warn.msi_none_no_account": _m(
        "Sentinel-2 with meteo 'none' falls back to NASA Earthdata (NASA Earthdata fallback), and no Earthdata account is saved. "
        "What to do: choose 'ECMWFT' (embedded ECMWF) or 'ERA5'.",
        "Con Sentinel-2 la scelta meteo 'nessuno' usa comunque NASA Earthdata, e non c'è nessun account salvato. "
        "Cosa fare: scegli 'ECMWFT' (ECMWF incluso) o 'ERA5'.",
    ),
    "err.warn.msi_none": _m(
        "Sentinel-2 with meteo 'none' falls back to NASA Earthdata (NASA Earthdata fallback). "
        "To use the ECMWF data inside the product choose 'ECMWFT'.",
        "Con Sentinel-2 la scelta meteo 'nessuno' usa comunque NASA Earthdata. "
        "Per usare i dati ECMWF contenuti nel prodotto scegli 'ECMWFT'.",
    ),
    "err.warn.v5_altitude": _m(
        "Polymer API v5 ignores the 'altitude' number and uses the DEM option instead.",
        "Polymer API v5 ignora il numero 'altitude' e usa l'opzione DEM.",
    ),
    "err.warn.reader_altitude": _m(
        "The reader for '{sensor}' ignores the 'altitude' value.",
        "Il lettore per '{sensor}' ignora il valore 'altitude'.",
    ),
    "err.warn.v5_glint": _m(
        "Polymer API v5 ignores 'glint_precorrection' (it applies to v4 only).",
        "Polymer API v5 ignora 'glint_precorrection' (vale solo per la v4).",
    ),
    "err.warn.v5_bitmask": _m(
        "Polymer API v5 ignores 'BITMASK_REJECT' (it applies to v4 only).",
        "Polymer API v5 ignora 'BITMASK_REJECT' (vale solo per la v4).",
    ),
    "err.warn.partial": _m(
        "Partial processing ({value}) is active: the full atmospheric optimisation will be skipped. Set partial to 0 for normal results.",
        "È attiva l'elaborazione parziale ({value}): l'ottimizzazione atmosferica completa viene saltata. Per i risultati normali imposta partial a 0.",
    ),
    "err.warn.csv_gsw": _m(
        "CSV inputs ignore the land mask (GSW or geographic).",
        "Con i file CSV la maschera della terra (GSW o geografica) viene ignorata.",
    ),
    "err.warn.gsw_empty": _m(
        "GSW cache is empty: the land/water tiles will be downloaded during the run, so keep the internet connection on.",
        "Non c'è ancora nessuna mappa terra/acqua (GSW) salvata: verrà scaricata durante l'elaborazione, quindi resta connesso a internet.",
    ),
    "err.warn.v5_gsw_threshold": _m(
        "Polymer API v5 ignores your GSW water threshold and uses its default. Choose API v4 to set it.",
        "Polymer API v5 ignora la soglia acqua GSW che hai scelto e usa quella predefinita. Per impostarla scegli API v4.",
    ),
    "err.warn.v5_token": _m(
        "Polymer API v5 cannot use a NASA Earthdata Bearer token, so the meteo download would fail. "
        "What to do: on the Setup page save your Earthdata username and password, or choose API v4.",
        "Polymer API v5 non può usare un Bearer token NASA Earthdata, quindi il download meteo fallirebbe. "
        "Cosa fare: nella pagina Preparazione salva nome utente e password Earthdata, oppure scegli API v4.",
    ),
    "err.warn.olci_pp_hdf": _m(
        "OLCI post-processing (STREAK + CLOUD_EDGE) needs NetCDF output, so it will be skipped. Choose NetCDF to have it.",
        "Il post-processing OLCI (STREAK + CLOUD_EDGE) richiede l'output NetCDF, quindi verrà saltato. Per averlo scegli NetCDF.",
    ),
    "err.warn.olci_pp_datasets": _m(
        "OLCI post-processing needs both 'logchl' and 'bitmask' among the output datasets. What to do: add them in Fine-tuning.",
        "Il post-processing OLCI richiede sia 'logchl' sia 'bitmask' fra i dataset di output. Cosa fare: aggiungili in Regolazioni.",
    ),
    "err.warn.olci_pp_sensor": _m(
        "OLCI post-processing is on but it has no effect for sensor '{sensor}'.",
        "Il post-processing OLCI è attivo ma per il sensore '{sensor}' non ha effetto.",
    ),
    "err.warn.crop_mask": _m(
        "Crop is active: a mask with the size of the full scene will be cropped automatically.",
        "Il ritaglio è attivo: una maschera grande quanto la scena intera verrà ritagliata automaticamente.",
    ),
    "err.warn.region_empty": _m(
        "A custom mask region has empty bounds (the end is not after the start), so it has no effect. "
        "What to do: fix its rows and columns in the Masks step.",
        "Una regione di maschera è vuota (la fine non viene dopo l'inizio), quindi non ha effetto. "
        "Cosa fare: correggi righe e colonne nel passo Maschere.",
    ),
    "err.warn.region_int": _m(
        "A custom mask region has values that are not whole numbers. What to do: correct them in the Masks step.",
        "Una regione di maschera contiene valori che non sono numeri interi. Cosa fare: correggili nel passo Maschere.",
    ),

    # ------------------------------------------------------------- failed runs
    "err.job.disk_full": _m(
        "The disk is full, so Polymer could not write. What to do: delete old results, empty the cache on the "
        "Settings page or free space on the computer (also check Docker Desktop's disk limit), then run again.",
        "Il disco è pieno, quindi Polymer non è riuscito a scrivere. Cosa fare: cancella vecchi risultati, svuota la cache "
        "dalla pagina Impostazioni o libera spazio sul computer (controlla anche il limite del disco in Docker Desktop), poi riprova.",
    ),
    "err.job.permission": _m(
        "Polymer is not allowed to read or write a file ({detail}). What to do: check that the input and output folders "
        "are not read-only, are not open in another program, and are shared with Docker Desktop.",
        "Polymer non ha il permesso di leggere o scrivere un file ({detail}). Cosa fare: controlla che le cartelle di input e output "
        "non siano di sola lettura, non siano aperte in un altro programma e siano condivise con Docker Desktop.",
    ),
    "err.job.earthdata": _m(
        "The NASA Earthdata login failed or is missing. What to do: on the Setup page enter your Earthdata username "
        "and password again, use 'Test', then run again.",
        "L'accesso a NASA Earthdata è fallito o mancano le credenziali. Cosa fare: nella pagina Preparazione reinserisci "
        "nome utente e password Earthdata, usa 'Prova', poi rilancia.",
    ),
    "err.job.meteo_stalled": _m(
        "The meteo server sent no data for {minutes} minutes, so the task was stopped. What to do: check the internet "
        "connection and try again later, or choose the other meteo source in the "
        "Sensor & meteo step (NASA Earthdata is recommended: Copernicus is generally slow).",
        "Il server dei dati meteo non ha inviato dati per {minutes} minuti, quindi il task è stato fermato. Cosa fare: "
        "controlla la connessione a internet e riprova più tardi, oppure scegli l'altra fonte meteo nel passo "
        "Sensore e meteo (consigliato NASA Earthdata: Copernicus è in genere lento).",
    ),
    "err.job.meteo_queue_stalled": _m(
        "Copernicus accepted the request but did not deliver the meteo data within {hours} hours, so the task was "
        "stopped. The service is probably very busy. What to do: open your requests page on the Copernicus site and run "
        "the task again when the request is complete (do not start it many times in a row: every run adds a request to "
        "the queue), or choose NASA Earthdata (recommended, as Copernicus is generally slow) as meteo source in the Sensor & meteo step.",
        "Copernicus ha accettato la richiesta ma non ha consegnato i dati meteo entro {hours} ore, quindi il task è stato "
        "fermato. Probabilmente il servizio è molto occupato. Cosa fare: apri la pagina delle tue richieste sul sito "
        "Copernicus e rilancia il task quando la richiesta risulta completata (non avviarlo molte volte di seguito: ogni "
        "avvio aggiunge una richiesta alla coda), oppure scegli NASA Earthdata (consigliato, perché Copernicus è in genere lento) come fonte meteo nel passo Sensore e meteo.",
    ),
    "err.job.stalled": _m(
        "The task did nothing for {minutes} minutes (no computation, no file activity and no new messages), so it was stopped. What to do: "
        "close other programs to free memory and run again, with fewer CPU cores or a smaller crop. If it happens again, "
        "copy the task log from the Activity page and send it to whoever supports you.",
        "Il task non ha fatto nulla per {minutes} minuti (nessun calcolo, nessuna lettura o scrittura di file e nessun nuovo messaggio), quindi è stato "
        "fermato. Cosa fare: chiudi altri programmi per liberare memoria e rilancia, con meno core CPU o un ritaglio "
        "più piccolo. Se succede ancora, copia il log del task dalla pagina Attività e mandalo a chi ti assiste.",
    ),
    "err.job.era5_folder": _m(
        "The ERA5 data folder is missing inside the container. What to do: restart Polymer with the launcher; "
        "if it happens again, rebuild the image (docker compose build).",
        "Manca la cartella dei dati ERA5 dentro il container. Cosa fare: riavvia Polymer dallo script di avvio; "
        "se succede ancora, ricostruisci l'immagine (docker compose build).",
    ),
    "err.job.cds_licence": _m(
        "Your Copernicus account has not accepted the ERA5 licence yet. What to do: sign in at cds.climate.copernicus.eu, "
        "open the 'ERA5 hourly data on single levels' dataset, accept the terms at the bottom of the page, then run again.",
        "Il tuo account Copernicus non ha ancora accettato la licenza ERA5. Cosa fare: entra su cds.climate.copernicus.eu, "
        "apri il dataset 'ERA5 hourly data on single levels', accetta i termini in fondo alla pagina, poi riprova.",
    ),
    "err.job.cds_key": _m(
        "Copernicus did not accept the CDS key. What to do: copy it again from your CDS profile page into the Setup page, "
        "use 'Test', then run again.",
        "Copernicus non ha accettato la chiave CDS. Cosa fare: copiala di nuovo dalla pagina del tuo profilo CDS nella pagina "
        "Preparazione, usa 'Prova', poi rilancia.",
    ),
    "err.job.cds_queue": _m(
        "Copernicus rejected the ERA5 request: too many requests are already queued on your account or on their server. "
        "What to do: cancel pending requests at cds.climate.copernicus.eu/requests (or switch to NASA Earthdata) and retry later.",
        "Copernicus ha rifiutato la richiesta ERA5: ci sono già troppe richieste in coda sul tuo account o sul loro server. "
        "Cosa fare: annulla le richieste in attesa su cds.climate.copernicus.eu/requests (o passa a NASA Earthdata) e riprova più tardi.",
    ),
    "err.job.dns": _m(
        "Polymer could not find a server on the internet (DNS problem): {detail}. What to do: check the connection, "
        "disconnect any VPN, restart Docker Desktop, then run again.",
        "Polymer non riesce a trovare un server su internet (problema DNS): {detail}. Cosa fare: controlla la connessione, "
        "disattiva l'eventuale VPN, riavvia Docker Desktop, poi riprova.",
    ),
    "err.job.certificate": _m(
        "A secure connection was refused because the server certificate could not be verified. What to do: check the "
        "computer's date and time, and disconnect any VPN, proxy or antivirus web filter.",
        "Una connessione sicura è stata rifiutata perché il certificato del server non è verificabile. Cosa fare: controlla "
        "data e ora del computer e disattiva eventuali VPN, proxy o filtri web dell'antivirus.",
    ),
    "err.job.network": _m(
        "The internet connection to a data server failed or timed out ({detail}). What to do: check the connection "
        "and run again in a few minutes; the server may be temporarily down.",
        "La connessione a un server di dati è fallita o è scaduta ({detail}). Cosa fare: controlla internet e riprova "
        "fra qualche minuto; il server potrebbe essere momentaneamente fermo.",
    ),
    "err.job.meteo": _m(
        "The meteorological data (ozone / wind / pressure) could not be downloaded ({detail}). What to do: on the Setup "
        "page test your NASA Earthdata account or Copernicus CDS key; if they are fine, try again later or use the other source.",
        "Non è stato possibile scaricare i dati meteo (ozono / vento / pressione) ({detail}). Cosa fare: nella pagina Preparazione "
        "prova l'account NASA Earthdata o la chiave Copernicus CDS; se funzionano, riprova più tardi o usa l'altra fonte.",
    ),
    "err.job.sensor": _m(
        "Polymer could not tell which sensor this file comes from. What to do: choose the sensor in the "
        "Sensor & meteo step instead of leaving it on 'auto'.",
        "Polymer non capisce da quale sensore venga questo file. Cosa fare: scegli il sensore nel passo "
        "Sensore e meteo invece di lasciare 'auto'.",
    ),
    "err.job.prisma_l2c": _m(
        "PRISMA also needs the matching L2C file ({detail}). What to do: copy the PRS_L2C_STD file of the same "
        "acquisition into the same folder as the L1 file.",
        "PRISMA richiede anche il file L2C corrispondente ({detail}). Cosa fare: copia il file PRS_L2C_STD della stessa "
        "acquisizione nella stessa cartella del file L1.",
    ),
    "err.job.auxdata": _m(
        "The auxiliary data (lookup tables) are missing or incomplete. What to do: on the Setup page press "
        "'Download / update auxiliary data', wait for it to finish, then run again.",
        "I dati ausiliari (le tabelle di riferimento) mancano o sono incompleti. Cosa fare: nella pagina "
        "Preparazione premi 'Scarica / aggiorna dati ausiliari', aspetta che finisca, poi riprova.",
    ),
    "err.job.damaged_input": _m(
        "A file could not be read: it looks incomplete or damaged ({detail}). What to do: download or copy the product "
        "again and check that its size matches the original.",
        "Un file non si riesce a leggere: sembra incompleto o danneggiato ({detail}). Cosa fare: scarica o copia di nuovo "
        "il prodotto e controlla che la dimensione corrisponda all'originale.",
    ),
    "err.job.product_incomplete": _m(
        "A file is missing inside the input product: {detail}. What to do: extract or download the whole product "
        "(.SEN3 or .SAFE folders must contain all their files).",
        "Manca un file dentro il prodotto di input: {detail}. Cosa fare: estrai o scarica il prodotto completo "
        "(le cartelle .SEN3 o .SAFE devono contenere tutti i loro file).",
    ),
    "err.job.missing_folder": _m(
        "The ancillary-data folder is missing inside the container. What to do: restart Polymer; if it happens again, "
        "rebuild the image (docker compose build).",
        "Manca la cartella dei dati ancillari dentro il container. Cosa fare: riavvia Polymer; se succede ancora, "
        "ricostruisci l'immagine (docker compose build).",
    ),
    "err.job.missing_wget": _m(
        "The 'wget' program is missing from the image. What to do: rebuild it (docker compose build).",
        "Nell'immagine manca il programma 'wget'. Cosa fare: ricostruiscila (docker compose build).",
    ),
    "err.job.memory": _m(
        "The container ran out of memory. What to do: in Settings set fewer cores or parallel jobs, crop the scene, "
        "or give Docker Desktop more memory (Settings -> Resources), then run again.",
        "Il container ha finito la memoria. Cosa fare: in Impostazioni usa meno core o meno job in parallelo, "
        "ritaglia la scena, oppure assegna più memoria a Docker Desktop (Settings -> Resources), poi riprova.",
    ),
    "err.job.unknown": _m(
        "Processing failed: {detail}. What to do: open 'View log' for the full details; if you cannot solve it, "
        "create the diagnostic bundle in Settings and send it with your report.",
        "Elaborazione fallita: {detail}. Cosa fare: apri 'Vedi log' per i dettagli; se non riesci a risolvere, "
        "crea il pacchetto diagnostico in Impostazioni e allegalo alla segnalazione.",
    ),
    "err.job.unknown_detail": _m("unknown error", "errore sconosciuto"),
    "err.job.ram_limit": _m(
        "Job stopped because physical RAM usage ({used} GB) went over the limit you set ({limit} GB). "
        "What to do: in Settings lower the number of cores ('multiprocessing') or raise Max RAM.",
        "Elaborazione fermata perché la RAM usata ({used} GB) ha superato il limite che hai impostato ({limit} GB). "
        "Cosa fare: in Impostazioni riduci il numero di core ('multiprocessing') o aumenta la RAM massima.",
    ),
    "err.job.no_result": _m(
        "The job stopped without finishing: the container was closed, or the system killed it, usually for lack of memory. "
        "What to do: run it again with fewer parallel jobs, or give Docker Desktop more memory (Settings -> Resources).",
        "L'elaborazione si è interrotta prima di finire: il container è stato chiuso, oppure il sistema l'ha fermata, di solito "
        "per mancanza di memoria. Cosa fare: rilanciala con meno job in parallelo, o assegna più memoria a Docker Desktop (Settings -> Resources).",
    ),
    "err.job.no_start": _m(
        "Could not start the job: {detail}. What to do: restart Polymer and try again; if it repeats, check the free disk space.",
        "Impossibile avviare l'elaborazione: {detail}. Cosa fare: riavvia Polymer e riprova; se si ripete, controlla lo spazio libero su disco.",
    ),

    # ------------------------------------------------------------------ web server
    "err.api.input_empty": _m(
        "Empty input product name. What to do: select a scene in the Scenes step.",
        "Nome del prodotto di input vuoto. Cosa fare: seleziona una scena nel passo Scene.",
    ),
    "err.api.input_path": _m(
        "Invalid input product path: {path}. Products must be inside the input folder. What to do: select it again in the Scenes step.",
        "Percorso del prodotto non valido: {path}. I prodotti devono stare nella cartella di input. Cosa fare: selezionalo di nuovo nel passo Scene.",
    ),
    "err.api.integer": _m(
        "Invalid integer for {name}: {value}. What to do: type a whole number or leave the field empty.",
        "Numero intero non valido per {name}: {value}. Cosa fare: scrivi un numero intero o lascia il campo vuoto.",
    ),
    "err.api.number": _m(
        "Invalid number for {name}: {value}. What to do: type a number, using the dot for decimals.",
        "Numero non valido per {name}: {value}. Cosa fare: scrivi un numero, usando il punto per i decimali.",
    ),
    "err.api.bad_field": _m(
        "The settings sent are not valid ({name}). What to do: reload the page; if you loaded a profile, save it again.",
        "Le impostazioni inviate non sono valide ({name}). Cosa fare: ricarica la pagina; se hai caricato un profilo, salvalo di nuovo.",
    ),
    "err.api.output_name": _m(
        "Output file not available: the name is not valid. What to do: reload the Results page.",
        "File di output non disponibile: il nome non è valido. Cosa fare: ricarica la pagina Risultati.",
    ),
    "err.api.output_missing": _m(
        "Output file not found. It was probably moved or deleted. What to do: reload the Results page.",
        "File di output non trovato. Probabilmente è stato spostato o cancellato. Cosa fare: ricarica la pagina Risultati.",
    ),
    "err.api.bench_busy_jobs": _m(
        "Cannot start processing while the performance test is running. What to do: wait a few seconds and try again.",
        "Non si può avviare un'elaborazione mentre è in corso il test delle prestazioni. Cosa fare: aspetta qualche secondo e riprova.",
    ),
    "err.api.no_failed": _m(
        "There are no failed jobs to repeat in this batch.",
        "In questo gruppo non ci sono elaborazioni fallite da ripetere.",
    ),
    "err.api.no_config": _m(
        "The settings of this run are no longer available (only the most recent runs are kept). What to do: set them again.",
        "Le impostazioni di questa elaborazione non sono più disponibili (si conservano solo le più recenti). Cosa fare: reimpostale.",
    ),
    "err.api.profile_name": _m(
        "Invalid profile name. What to do: use letters, numbers, spaces, '.', '_' or '-'.",
        "Nome del profilo non valido. Cosa fare: usa lettere, numeri, spazi, '.', '_' o '-'.",
    ),
    "err.api.profile_large": _m(
        "Profile is too large to save. What to do: shorten the text in the advanced fields.",
        "Il profilo è troppo grande per essere salvato. Cosa fare: accorcia il testo nei campi avanzati.",
    ),
    "err.api.profile_missing": _m(
        "Profile not found: it may have been deleted from another window. What to do: reload the page.",
        "Profilo non trovato: forse è stato cancellato da un'altra finestra. Cosa fare: ricarica la pagina.",
    ),
    "err.api.profile_broken": _m(
        "This profile file is damaged and cannot be read ({detail}). What to do: delete it and save it again.",
        "Il file di questo profilo è danneggiato e non si riesce a leggere ({detail}). Cosa fare: cancellalo e salvalo di nuovo.",
    ),
    "err.api.mask_name": _m(
        "Invalid mask filename. What to do: reload the page and choose the mask from the list.",
        "Nome del file di maschera non valido. Cosa fare: ricarica la pagina e scegli la maschera dall'elenco.",
    ),
    "err.api.mask_missing": _m(
        "Mask file not found: it may already have been deleted. What to do: reload the page.",
        "File di maschera non trovato: forse è già stato cancellato. Cosa fare: ricarica la pagina.",
    ),
    "err.api.folder_path": _m(
        "Invalid folder path. What to do: choose a folder from the list.",
        "Percorso della cartella non valido. Cosa fare: scegli una cartella dall'elenco.",
    ),
    "err.api.folder_name": _m(
        "Invalid folder name. What to do: use a simple name without '/', and not starting with '.' or '_'.",
        "Nome della cartella non valido. Cosa fare: usa un nome semplice senza '/', che non inizi con '.' o '_'.",
    ),
    "err.api.folder_missing": _m(
        "Folder not found: it may have been moved or deleted. What to do: go back and choose another one.",
        "Cartella non trovata: forse è stata spostata o cancellata. Cosa fare: torna indietro e scegline un'altra.",
    ),
    "err.api.lang_save": _m(
        "Could not save the language setting. What to do: check the free disk space and that data/config is writable.",
        "Impossibile salvare la lingua scelta. Cosa fare: controlla lo spazio libero e che la cartella data/config sia scrivibile.",
    ),
    "err.api.no_benchmark": _m(
        "No benchmark results available yet. What to do: run the performance test first.",
        "Non ci sono ancora risultati del test. Cosa fare: esegui prima il test delle prestazioni.",
    ),
    "err.api.benchmark_failed": _m(
        "The performance test failed: {detail}. What to do: close other heavy programs and try again.",
        "Il test delle prestazioni è fallito: {detail}. Cosa fare: chiudi altri programmi pesanti e riprova.",
    ),
    "err.api.export_failed": _m(
        "Export failed: {detail}. What to do: check the free disk space; if the file was still being written, wait and retry.",
        "Esportazione fallita: {detail}. Cosa fare: controlla lo spazio libero; se il file era ancora in scrittura, aspetta e riprova.",
    ),
    "err.api.preview_failed": _m(
        "Could not read this result: {detail}. What to do: check that the run finished correctly, or process the scene again.",
        "Impossibile leggere questo risultato: {detail}. Cosa fare: controlla che l'elaborazione sia finita bene, oppure rielabora la scena.",
    ),
    "err.api.batch_disk_output": _m(
        "Insufficient free disk space in output folder ({path}) for these scenes: {free} MB available, about {need} MB needed. "
        "What to do: select fewer scenes, delete old results or free space on the disk.",
        "Spazio libero insufficiente nella cartella di output ({path}) per queste scene: "
        "{free} MB liberi, ne servono circa {need}. Cosa fare: seleziona meno scene, cancella vecchi risultati o libera spazio sul disco.",
    ),
    "err.api.batch_disk_data": _m(
        "Insufficient free disk space in /data for the meteo/GSW cache: {free} MB available, about {need} MB needed. "
        "What to do: empty the cache on the Settings page or free space on the disk.",
        "Spazio libero insufficiente in /data per la cache meteo/GSW: {free} MB liberi, ne servono circa {need}. "
        "Cosa fare: svuota la cache dalla pagina Impostazioni o libera spazio sul disco.",
    ),
    "err.res.integer": _m(
        "'{name}' must be a whole number.",
        "'{name}' deve essere un numero intero.",
    ),
    "err.res.cores": _m(
        "The number of cores must be between 1 and {max} (those available to Docker).",
        "Il numero di core deve essere fra 1 e {max} (quelli disponibili per Docker).",
    ),
    "err.res.ram_min": _m("Max RAM must be at least 1 GB.", "La RAM massima deve essere almeno 1 GB."),
    "err.res.ram_max": _m(
        "Max RAM cannot be more than {max} GB (the memory available to Docker). To have more, raise it in Docker Desktop.",
        "La RAM massima non può superare {max} GB (la memoria disponibile per Docker). Per averne di più, aumentala in Docker Desktop.",
    ),
    "err.res.mp": _m(
        "Default multiprocessing must be -1, 0, or between 1 and {max} (the configured number of cores).",
        "Il multiprocessing predefinito deve essere -1, 0 oppure fra 1 e {max} (il numero di core impostato).",
    ),

    "err.bench.busy": _m(
        "A performance test is already running (benchmark already in progress). What to do: wait a few seconds.",
        "Un test delle prestazioni è già in corso. Cosa fare: aspetta qualche secondo.",
    ),
    "err.bench.jobs": _m(
        "Cannot run the performance test while Polymer jobs are active or queued. What to do: wait for them to finish, or cancel them in Activity.",
        "Non si può fare il test delle prestazioni con elaborazioni in corso o in coda. Cosa fare: aspetta che finiscano, o annullale in Attività.",
    ),

    "err.api.http": _m(
        "The request failed (HTTP {status}). What to do: reload the page; if it repeats, create the diagnostic bundle in Settings.",
        "La richiesta non è riuscita (HTTP {status}). Cosa fare: ricarica la pagina; se si ripete, crea il pacchetto diagnostico in Impostazioni.",
    ),

    # --------------------------------------------------------- account tests
    "err.cred.token": _m(
        "the API token is wrong or expired: generate a new one on urs.earthdata.nasa.gov",
        "il token API è sbagliato o scaduto: generane uno nuovo su urs.earthdata.nasa.gov",
    ),
    "err.cred.password": _m(
        "wrong username or password: check them by signing in at urs.earthdata.nasa.gov",
        "nome utente o password sbagliati: controllali accedendo a urs.earthdata.nasa.gov",
    ),
    "err.cred.cds_key": _m(
        "invalid API key: copy it again from your profile on cds.climate.copernicus.eu",
        "chiave API non valida: copiala di nuovo dal tuo profilo su cds.climate.copernicus.eu",
    ),
    "err.cred.cds_https": _m("the CDS address must start with https://", "l'indirizzo CDS deve iniziare con https://"),
    "err.cred.server": _m(
        "the server answered HTTP {code}: it may be temporarily unavailable, try again later",
        "il server ha risposto HTTP {code}: forse è momentaneamente fuori servizio, riprova più tardi",
    ),
    "err.cred.network": _m(
        "no connection to the server ({detail}): check the internet connection or VPN",
        "il server non si raggiunge ({detail}): controlla la connessione a internet o la VPN",
    ),

    # ----------------------------------------------------------------- uploads
    "err.up.empty_name": _m("ignored: empty filename", "ignorato: nome del file vuoto"),
    "err.up.hidden": _m(
        "ignored {name}: hidden files (starting with a dot) are not allowed",
        "{name} ignorato: i file nascosti (che iniziano con un punto) non sono ammessi",
    ),
    "err.up.type": _m(
        "ignored {name}: file type not accepted. Compress folder products into a .zip, or use one of: {types}",
        "{name} ignorato: tipo di file non accettato. Comprimi in un .zip i prodotti a cartella, oppure usa: {types}",
    ),
    "err.up.mask_type": _m(
        "ignored {name}: a mask must be one of {types}",
        "{name} ignorato: una maschera deve essere di tipo {types}",
    ),
    "err.up.mask_path": _m("rejected {name}: unsafe path", "{name} rifiutato: percorso non sicuro"),
    "err.up.save": _m("failed to save {name}: {detail}", "caricamento di {name} fallito: {detail}"),
    "err.up.extract": _m(
        "failed to extract {name}: {detail}",
        "estrazione di {name} fallita: {detail}",
    ),
    "err.up.no_space": _m(
        "not enough free space: needs {need} MB, {free} MB available. Free space on the disk and upload again",
        "spazio insufficiente: servono {need} MB, disponibili {free} MB. Libera spazio sul disco e ricarica",
    ),
    "err.up.no_space_stream": _m(
        "not enough free space ({free} MB available). Free space on the disk and upload again",
        "spazio insufficiente (disponibili {free} MB). Libera spazio sul disco e ricarica",
    ),
    "err.up.too_many": _m(
        "too many files in the archive ({n}). Zip one product at a time",
        "troppi file nell'archivio ({n}). Comprimi un prodotto alla volta",
    ),
    "err.up.unsafe_zip": _m(
        "unsafe path in zip: {name}. Create the archive again from the product folder",
        "percorso non sicuro nello zip: {name}. Ricrea l'archivio partendo dalla cartella del prodotto",
    ),
    "err.up.link": _m(
        "refusing to write through a link: {name}. Remove that link from the input folder",
        "non scrivo attraverso un collegamento: {name}. Togli quel collegamento dalla cartella di input",
    ),
    "err.up.empty_zip": _m("the archive is empty", "l'archivio è vuoto"),
    "err.up.zip_name": _m("invalid archive name: rename the .zip file", "nome dell'archivio non valido: rinomina il file .zip"),
    "err.up.bad_zip": _m(
        "the file is not a valid zip or is incomplete: create it again",
        "il file non è uno zip valido o è incompleto: ricrealo",
    ),

    # --------------------------------------------------------- auxiliary tables
    "err.aux.missing": _m("missing: {name}", "manca: {name}"),
    "err.aux.too_small": _m(
        "too small: {name} ({size} B instead of at least {min} B), the download was probably interrupted",
        "troppo piccolo: {name} ({size} B invece di almeno {min} B), probabilmente il download si è interrotto",
    ),
}
