# Bundled auxiliary tables

Small public tables that Polymer v5 (through `eotools`) downloads on first use
from URLs that no longer serve them. They are copied into the image at
`/opt/polymer-seed/auxdata/` and `entrypoint.sh` copies each one into
`/data/auxdata/static/<subfolder>/` when it is missing there. `core`'s
`download_url` then finds the file and skips the download.

| File | Used by | Original URL (now redirects, HTTP 403) |
|------|---------|-----------------------------------------|
| `common/k_no2.txt` | `eotools.gaseous_correction.Gas_correction_NO2` | `https://oceancolor.gsfc.nasa.gov/resources/docs/rsr/k_no2.txt` |
| `common/k_o3_anderson.txt` | `eotools.gaseous_correction.Gas_correction_O3` | `https://oceancolor.gsfc.nasa.gov/resources/docs/rsr/k_o3_anderson.txt` |

Both are NASA Ocean Biology Processing Group (OBPG) absorption cross-section
tables in SeaBASS-style text format, retrieved unchanged from the Internet
Archive copy of the original URLs (`web.archive.org/web/2024id_/<url>`):

- `k_no2.txt`: NO2 cross-sections (cm^2/molecule), 200–2450 nm at 1 nm,
  from Bogumil et al. (2003) and Schneider et al. (1987).
- `k_o3_anderson.txt`: O3 cross-sections computed at 229.15 K with code by
  E. P. Shettle (NRL).

These are US Government data, not part of Polymer, so the LICENCE.TXT
redistribution restriction does not apply to them. Remove an entry here once
`eotools` points to a working URL.
