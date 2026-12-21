# File di lock per build riproducibili

`docker/Dockerfile` usa questi file, se presenti, invece di risolvere ogni volta
da capo `docker/environment.<arch>.yml` e PyPI:

| File | Contenuto | Usato da |
|---|---|---|
| `polymer-linux-64.lock` | lock conda esplicito (`@EXPLICIT`, URL + md5) | `micromamba create -f` su amd64 |
| `polymer-linux-aarch64.lock` | lock conda esplicito | `micromamba create -f` su arm64 |
| `pip-constraints-linux-64.txt` | `nome==versione` di ogni pacchetto dell'ambiente | `pip install -c` su amd64 |
| `pip-constraints-linux-aarch64.txt` | idem, arm64 | `pip install -c` su arm64 |

Senza questi file il build funziona comunque, ma stampa `WARNING: no ... lock`
e non è riproducibile.

## Rigenerazione

Dopo aver modificato `docker/environment.*.yml` o i pacchetti PyPI fissati in
`docker/Dockerfile` (`hygeos-core`, `eoread`, `eotools`, `luts`, FastAPI, ...):

1. GitHub -> Actions -> **conda-lock** -> *Run workflow* (sul branch da aggiornare).
2. Scarica gli artifact `conda-lock-linux-64` e `conda-lock-linux-aarch64`.
3. Copia i loro file in questa cartella, fai il commit e verifica che il
   workflow `docker-build` sia verde.

Il workflow costruisce solo lo stage `builder` del Dockerfile e non pubblica mai
un'immagine (la licenza di Polymer ne vieta la redistribuzione); i file di lock
contengono solo nomi, versioni, URL e checksum dei pacchetti.

La versione inglese di questa guida è in [README.md](README.md).
