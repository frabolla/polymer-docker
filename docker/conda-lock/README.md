# Reproducible-build lock files

`docker/Dockerfile` uses these files, when present, instead of resolving
`docker/environment.<arch>.yml` and PyPI afresh at every build:

| File | Content | Used by |
|---|---|---|
| `polymer-linux-64.lock` | explicit conda lock (`@EXPLICIT`, URL + md5) | `micromamba create -f` on amd64 |
| `polymer-linux-aarch64.lock` | explicit conda lock | `micromamba create -f` on arm64 |
| `pip-constraints-linux-64.txt` | `name==version` of every package in the env | `pip install -c` on amd64 |
| `pip-constraints-linux-aarch64.txt` | same, arm64 | `pip install -c` on arm64 |

Without them the build still works but prints `WARNING: no ... lock` and is not
reproducible.

## Regenerating

After changing `docker/environment.*.yml` or the pinned PyPI packages in
`docker/Dockerfile` (`hygeos-core`, `eoread`, `eotools`, `luts`, FastAPI, ...):

1. GitHub -> Actions -> **conda-lock** -> *Run workflow* (on the branch to update).
2. Download the `conda-lock-linux-64` and `conda-lock-linux-aarch64` artifacts.
3. Copy their files into this folder, commit, and check that the
   `docker-build` workflow is green.

The workflow builds only the Dockerfile `builder` stage and never pushes an
image (Polymer's licence forbids redistribution); the lock files contain only
package names, versions, URLs and checksums.

The Italian version of this guide is in [LEGGIMI.md](LEGGIMI.md).
