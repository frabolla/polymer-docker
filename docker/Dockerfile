# Polymer + lightweight web GUI, in a single container.
#
# LICENCE NOTE: this image must NOT be redistributed (LICENCE.TXT, Section 2).
# Every user builds it locally from this repository.
#
# Build (from the repository root):
#   docker compose -f docker/docker-compose.yml build
#
# Multi-architecture:
#   - linux/amd64 uses the exact conda-forge lock environment.yml
#   - linux/arm64 (Apple Silicon, etc.) uses the explicit conda-lock file
#     docker/conda-linux-aarch64.lock (generated from docker/environment.arm64.yml)
#
# Two stages: the builder has the C toolchain and compiles the Cython modules;
# the final image copies only the finished conda env + Polymer source, so
# build-essential / make / git (~250 MB) are not shipped.

# =========================================================================
# Stage 1 — builder: conda env + Cython compilation
# =========================================================================
FROM mambaorg/micromamba:1.5-jammy@sha256:210b5453f73baf5dce1f72ec269564c11fa6bcc60fa7f4cc8b883e7e3272c6e4 AS builder

ARG TARGETARCH

USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
        git ca-certificates curl wget make build-essential \
    && rm -rf /var/lib/apt/lists/*

# --- "polymer" conda environment ---
COPY environment.yml                  /tmp/environment.amd64.yml
COPY docker/conda-linux-aarch64.lock  /tmp/conda-linux-aarch64.lock
RUN set -eux; \
    case "${TARGETARCH:-amd64}" in \
      arm64|aarch64) \
        echo "Using /tmp/conda-linux-aarch64.lock for TARGETARCH=${TARGETARCH}"; \
        micromamba create -y -n polymer -f /tmp/conda-linux-aarch64.lock; \
        micromamba run -n polymer pip install --no-cache-dir "pyepr==1.2.0" \
        ;; \
      *) \
        echo "Using /tmp/environment.amd64.yml for TARGETARCH=${TARGETARCH:-amd64}"; \
        micromamba create -y -n polymer -f /tmp/environment.amd64.yml \
        ;; \
    esac; \
    micromamba run -n polymer pip install --no-cache-dir \
        "fastapi==0.141.1" "uvicorn==0.52.4" "python-multipart==0.0.32"; \
    micromamba clean -y --all

# Pin HYGEOS packages to the exact pixi.lock commits expected by Polymer v4+v5
# (environment.yml uses '#sha' fragments which pip ignores, pulling newer HEAD
# where e.g. eoread.autodetect was removed/moved).
RUN micromamba run -n polymer pip install --no-cache-dir --no-deps --force-reinstall \
        "core @ git+https://github.com/hygeos/core@552e142aced6b7af70f13c32cee747350697011d" \
        "eoread @ git+https://github.com/hygeos/eoread@0892b312656ac28a3b9382db0de08f26f94ea76b" \
        "eotools @ git+https://github.com/hygeos/eotools@f5dc1f6d262b9d601be6537746ceb70a8946b624" \
        "luts @ git+https://github.com/hygeos/luts@1d6452697e65af60304cf49448a6ce336b498b69"

ENV DIR_DATA=/data \
    DIR_POLYMER_AUXDATA=/data/auxdata/static \
    DIR_POLYMER_ANCILLARY=/data/ancillary \
    HOME=/data/config
RUN mkdir -p /data/auxdata/static /data/auxdata/gsw /data/ancillary

# --- Polymer source + Cython module compilation ---
WORKDIR /opt/polymer
COPY polymer/     ./polymer/
COPY meson.build makefile pyproject.toml ./
COPY tools/       ./tools/
RUN micromamba run -n polymer make \
    && micromamba run -n polymer python -c "import polymer.polymer_main, polymer.water, polymer.clut, polymer.neldermead, polymer.polymer_minimizer; print('Cython modules OK')"

# =========================================================================
# Stage 2 — final image: runtime only, no C toolchain
# =========================================================================
FROM mambaorg/micromamba:1.5-jammy@sha256:210b5453f73baf5dce1f72ec269564c11fa6bcc60fa7f4cc8b883e7e3272c6e4

# wget: polymer.ancillary.Ancillary_NASA fetches meteo/ozone data.
# curl: container healthcheck. tini: PID 1.
USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl wget tini \
    && rm -rf /var/lib/apt/lists/*

# The finished conda env and the compiled Polymer source, straight from builder.
COPY --from=builder /opt/conda/envs/polymer /opt/conda/envs/polymer
COPY --from=builder /opt/polymer            /opt/polymer

ENV MAMBA_DEFAULT_ENV=polymer \
    ENV_NAME=polymer \
    PATH=/opt/conda/envs/polymer/bin:$PATH \
    PYTHONPATH=/opt/polymer \
    PYTHONUNBUFFERED=1

# The data (input/output/auxdata/ancillary/config) lives here, on mounted volumes.
# The variables and the folders must already exist at build time: importing
# polymer, params.py resolves these directories via core.env.getdir, which RAISES
# if the folder does not exist. DIR_DATA is the shared fallback and must be set
# too (it is always evaluated, even when the other variables are defined).
# Polymer v5 reads its static data through eotools/eoread, which use DIR_STATIC
# and DIR_ANCILLARY (not the DIR_POLYMER_* names). Unset, DIR_STATIC falls back
# to /data/static, which is not a bind mount: its downloads (NO2 climatology,
# LUTs, SRFs...) would be lost each time the container is recreated.
ENV DIR_DATA=/data \
    DIR_POLYMER_AUXDATA=/data/auxdata/static \
    DIR_POLYMER_ANCILLARY=/data/ancillary \
    DIR_STATIC=/data/auxdata/static \
    DIR_ANCILLARY=/data/ancillary \
    HOME=/data/config \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1 \
    NUMBA_NUM_THREADS=1 \
    MALLOC_ARENA_MAX=2
# The *_NUM_THREADS caps keep numpy's BLAS backends from spawning one thread pool
# per CPU (Polymer parallelises with processes, not threads). MALLOC_ARENA_MAX
# limits glibc malloc arenas, which trims resident memory for this workload.
RUN mkdir -p /data/input /data/output /data/auxdata/static /data/auxdata/gsw \
             /data/auxdata/masks /data/config /data/ancillary \
             /data/ancillary/METEO /data/ancillary/ERA5 \
    && micromamba run -n polymer python -c "import polymer.polymer_main, polymer.water, epr, netCDF4, osgeo.gdal, fastapi, uvicorn; from polymer.main import run_atm_corr; from polymer.main_v5 import run_polymer; print('Polymer v4+v5 & runtime OK')"

# --- lightweight web GUI + licence + version (shown inside the app) ---
ARG POLYMER_GUI_VERSION=dev
ENV POLYMER_GUI_VERSION=$POLYMER_GUI_VERSION
COPY docker/app/  /app/
COPY LICENCE.TXT  /app/LICENCE.TXT
COPY VERSION      /app/VERSION
# Public NASA tables that eotools can no longer download (see docker/auxdata/README.md);
# entrypoint.sh copies them into /data/auxdata/static when missing.
COPY docker/auxdata/ /opt/polymer-seed/auxdata/
COPY docker/entrypoint.sh /entrypoint.sh
RUN sed -i 's/\r$//' /entrypoint.sh && chmod +x /entrypoint.sh \
    && printf '#!/bin/sh\nexec micromamba run -n polymer python -c "import sys; sys.path.insert(0, '\''/app'\''); import credentials as _c; from polymer.cli import main; _c.run_with_earthdata(main, sys.argv[1:])" "$@"\n' > /usr/local/bin/polymer \
    && chmod +x /usr/local/bin/polymer

ARG POLYMER_DEPS_HASH=unknown
ARG POLYMER_BUILD_HASH=unknown
LABEL org.polymer.deps_hash=$POLYMER_DEPS_HASH \
      org.polymer.build_hash=$POLYMER_BUILD_HASH

EXPOSE 8501
ENTRYPOINT ["/usr/bin/tini", "--", "/entrypoint.sh"]
