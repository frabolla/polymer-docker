"""
Structural description of the Polymer parameters exposed in the interface.

Only names, types, constraints, and defaults live here. All user-facing labels
and help texts are translated in i18n.py (keys "param.<name>.label" /
"param.<name>.help", "group.<id>", "watermodel.*", "normalize.*",
"ancillary.*", "atm_model.*", "min_abs.*", "bbopt.*", "partial.*", "dem.*",
"metrics.*", "absorption.*", "v4_datasets.*", "v5_mode.*", "v5_tag.*").

Meanings and defaults come from ``run_atm_corr`` (polymer/main.py),
``polymer/params.py``, and Polymer v5 configuration.
"""
from __future__ import annotations

# Sensors known to the interface. "auto" = detect from the file name.
SENSORS = [
    "auto",
    "OLCI",       # Sentinel-3
    "MSI",        # Sentinel-2
    "MERIS",      # Envisat
    "MODIS",      # Aqua
    "VIIRS",
    "SeaWiFS",
    "PRISMA",
    "LANDSAT8",
    "HICO",
    "PACE_OCI",
    "HYPSO",
    "ENMAP",
    "SGLI",
    "VENUS",
    "HAWKEYE",
]

# Sensors supported exclusively by the Polymer v5 pipeline.
V5_ONLY_SENSORS = {"PACE_OCI", "HYPSO", "ENMAP", "SGLI", "VENUS", "HAWKEYE"}

# Sensors whose crop (sline/eline/scol/ecol, native grid as in v4) can be mapped
# onto the re-oriented Polymer v5 grid (polymer_job.v5_crop_supported; MERIS
# only for .N1 products). For the others a crop makes "auto" fall back to v4.
V5_CROP_SENSORS = {"PRISMA", "MSI", "LANDSAT8", "VENUS", "HYPSO", "PACE_OCI", "ENMAP"}

# Sensors supported by the Polymer v5 pipeline (all 15 sensors in v5.0.0).
V5_SUPPORTED_SENSORS = {
    "OLCI",
    "MSI",
    "MERIS",
    "MODIS",
    "VIIRS",
    "SeaWiFS",
    "PRISMA",
    "LANDSAT8",
    "HICO",
    "PACE_OCI",
    "HYPSO",
    "ENMAP",
    "SGLI",
    "VENUS",
    "HAWKEYE",
}

# Sensors whose file-name auto-detection is NOT supported by polymer.v4.level1.Level1
NEEDS_EXPLICIT_SENSOR = {"PRISMA", "HICO"}

# Sensors validated end-to-end through this Docker GUI (multiple atmospheric
# corrections on real imagery verified with a remote-sensing expert).
VALIDATED_SENSORS = {"PRISMA"}

# Processing API choices.
APIS = ["auto", "v4", "v5"]

# NetCDF4 is portable across GIS/Python tools and is the default here; HDF4 is
# kept as Polymer's legacy format. The interface lists the first entry as default.
OUTPUT_FORMATS = ["netcdf4", "hdf4"]

# Codes only; descriptions come from i18n ("watermodel.<code>").
# MM01/MM01_FOQ raise NotImplementedError in upstream Polymer params.py.
WATER_MODELS = ["PR05"]

# Codes only; descriptions come from i18n ("normalize.<code>").
NORMALIZE = [0, 1, 2, 3]

# Codes only; descriptions come from i18n ("ancillary.<code>"). No "auto": the
# meteorological source is an explicit per-run choice (never silently NASA).
ANCILLARY_SOURCES = ["NASA", "ERA5", "ECMWFT", "none"]

# How land is handled. Codes only; descriptions come from i18n ("landmask.<code>").
#   mask    : Polymer's default — land pixels are flagged and NOT corrected
#   process : correct land pixels too. Drops the geographic land mask and clears
#             the LAND bit from BITMASK_INVALID (see BITMASK_INVALID_PROCESS_LAND)
#   gsw     : use the Global Surface Water dataset as the land mask
#             (needs the GSW tiles in data/auxdata/gsw)
LANDMASK_MODES = ["mask", "process", "gsw"]

# Spatial aggregation factors supported for the GSW mask.
GSW_AGG_VALUES = [1, 2, 4, 8, 16]

# Polymer's default `BITMASK_INVALID` is 1+2+4+32+512 (polymer/params.py):
# LAND | CLOUD_BASE | L1_INVALID | EXCEPTION | EXTERNAL_MASK. Removing LAND (1)
# lets land pixels be corrected while still skipping clouds / invalid data.
BITMASK_INVALID_DEFAULT = 1 + 2 + 4 + 32 + 512  # 551
BITMASK_INVALID_PROCESS_LAND = 2 + 4 + 32 + 512  # 550
BITMASK_REJECT_DEFAULT = 1023

# Supported external mask file extensions and rectangular mask region modes.
MASK_EXTENSIONS = [".nc", ".hdf", ".h5", ".tif", ".tiff", ".npy"]
MASK_REGION_MODES = ["exclude", "include"]

# Atmospheric model choices (polymer/atm.py).
ATM_MODELS = [
    "T0,-1,Rmol",
    "T0,-1,-4",
    "T0,-1",
    "T0,-2",
    "T0,-1,veg",
    "T0,-1,-4,veg",
    "none",
]

# Cost-function metric choices (polymer/polymer_minimizer.pyx).
METRICS_OPTIONS = [
    "W_dR2_norm",
    "W_absdR",
    "W_absdR_norm",
    "W_absdR_Rprime",
    "W_absdR2_Rprime2",
    "W_dR2_Rprime_noglint2",
    "W_dR2_Rprime_noglint2_norm",
    "polymer_3_5",
]

# Phytoplankton absorption parameterization choices (polymer/water.pyx).
ABSORPTION_OPTIONS = ["bricaud98_aphy", "bricaud95_aphy", "matsuoka"]

# Particulate absorption mode choices.
MIN_ABS_OPTIONS = [0, 1, 2, -2]

# Particulate backscattering model choices (polymer/water.pyx).
BBOPT_OPTIONS = [0, 1, 2, 3]

# Partial processing stop stages.
PARTIAL_OPTIONS = [0, 1, 2, 3, 4, 5]

# Digital Elevation Model sources for v5 processing.
DEM_OPTIONS = ["", "zero", "gtopo30", "copernicus"]

# Rayleigh optical depth formula version (polymer/params.py: 4 = v4 compatible default in v5.0, 5 = corrected Bodhaine).
ROD_VERSION_OPTIONS = [4, 5]

# Polymer v5 band-splitting option ("auto" = sensor default: False for hyperspectral, True otherwise).
SPLIT_BANDS_OPTIONS = ["auto", "true", "false"]

# Polymer v4 Level-2 dataset presets (polymer/v4/level2.py).
V4_DATASET_PRESETS = [
    "default",
    "default+analysis",
    "default+ancillary",
    "default+analysis+ancillary",
    "all",
]

# Polymer v5 output selection modes and tags.
V5_OUTPUT_MODES = ["tags", "created_modified", "all", "named"]
V5_OUTPUT_TAGS = ["level2", "ancillary", "geometry", "debug"]

# Curated parameter presets from polymer/params.py. The values are what the form
# shows when a preset is chosen (the job applies the full preset from
# polymer.params); test_params_presets.py keeps the two in step.
PRESETS = ["none", "v3_5", "minabs2_OLCI", "minabs2_MSI"]
_MINABS2 = {"min_abs": -2, "bounds": [[-2, 4], [-2, 3.5]]}
PRESET_VALUES = {
    "v3_5": {
        "reinit_rw_neg": True,
        "constraint_logfb": [1e-3, 0.2258, 0.9233],
        "metrics": "polymer_3_5",
        "Rprime_consistency": False,
        "absorption": "bricaud95_aphy",
    },
    "minabs2_OLCI": {
        **_MINABS2,
        "bands_corr": [443, 490, 510, 560, 620, 665, 754, 779, 865, 1020],
        "bands_oc": [443, 490, 510, 560, 620, 665, 754, 779, 865, 1020],
    },
    "minabs2_MSI": {
        **_MINABS2,
        "bands_corr": [443, 490, 560, 665, 705, 740, 783, 865, 1610],
        "bands_oc": [443, 490, 560, 665, 705, 740, 783, 865, 1610],
        "weights_corr": [1, 1, 1, 1, 1, 1, 1, 1, 0.01],
        "weights_oc": [1, 1, 1, 1, 1, 1, 1, 1, 0.01],
    },
}

# Common fields, kept for backward compatibility.
COMMON_PARAMS = [
    {"name": "multiprocessing", "type": "int", "default": 2},
    {"name": "sline", "type": "int", "default": 0},
    {"name": "eline", "type": "int", "default": -1},
    {"name": "scol", "type": "int", "default": 0},
    {"name": "ecol", "type": "int", "default": -1},
]

# Human-readable names for Polymer's quality flags (polymer/common.py).
L2_FLAGS = {
    "LAND": 1,
    "CLOUD_BASE": 2,
    "L1_INVALID": 4,
    "CLOUD_EDGE": 8,
    "OUT_OF_BOUNDS": 16,
    "EXCEPTION": 32,
    "THICK_AEROSOL": 64,
    "HIGH_AIR_MASS": 128,
    "POSTFILTER": 256,
    "EXTERNAL_MASK": 512,
    "CASE2": 1024,
    "INCONSISTENCY": 2048,
    "ANOMALY_RWMOD_BLUE": 4096,
    "STREAK": 8192,
}

# Full structured parameter groups exposed to the web UI via /api/bootstrap.
PARAM_GROUPS = [
    {
        "id": "crop",
        "api": "both",
        "params": [
            {"name": "multiprocessing", "type": "int", "default": 2, "min": -1, "max": 128},
            {"name": "sline", "type": "int", "default": 0, "min": 0},
            {"name": "eline", "type": "int", "default": -1, "min": -1},
            {"name": "scol", "type": "int", "default": 0, "min": 0},
            {"name": "ecol", "type": "int", "default": -1, "min": -1},
        ],
    },
    {
        "id": "atmosphere",
        "api": "both",
        "params": [
            {"name": "atm_model", "type": "select", "default": "T0,-1,Rmol", "options": ATM_MODELS},
            {"name": "rod_version", "type": "select", "default": 4, "options": ROD_VERSION_OPTIONS},
            {"name": "glint_precorrection", "type": "bool", "default": True},
            {"name": "thres_Rcloud", "type": "float", "default": 0.2, "step": 0.01},
            {"name": "thres_Rcloud_std", "type": "float", "default": 0.04, "step": 0.005},
            {"name": "band_cloudmask", "type": "int", "default": None, "min": 400, "max": 2500, "step": 1},
            {"name": "altitude", "type": "float", "default": 0.0, "step": 10.0},
            {"name": "Rprime_consistency", "type": "bool", "default": True},
        ],
    },
    {
        "id": "water",
        "api": "both",
        "params": [
            {"name": "water_model", "type": "select", "default": "PR05", "options": WATER_MODELS},
            {"name": "normalize", "type": "select", "default": 3, "options": NORMALIZE},
            {"name": "sza0", "type": "float", "default": 0.0, "min": 0, "max": 88, "step": 1.0},
            {"name": "vza0", "type": "float", "default": 0.0, "min": 0, "max": 88, "step": 1.0},
            {"name": "raa0", "type": "float", "default": 0.0, "min": 0, "max": 180, "step": 1.0},
            {"name": "min_abs", "type": "select", "default": 0, "options": MIN_ABS_OPTIONS},
            {"name": "bbopt", "type": "select", "default": 0, "options": BBOPT_OPTIONS},
            {"name": "absorption", "type": "select", "default": "bricaud98_aphy", "options": ABSORPTION_OPTIONS},
        ],
    },
    {
        "id": "optimization",
        "api": "both",
        "params": [
            {"name": "force_initialization", "type": "bool", "default": False},
            {"name": "reinit_rw_neg", "type": "bool", "default": False},
            {"name": "firstguess_method", "type": "select", "default": 1, "options": [0, 1]},
            {"name": "max_iter", "type": "int", "default": 100, "min": 1, "max": 1000},
            {"name": "size_end_iter", "type": "float", "default": 0.005, "min": 0.0001, "step": 0.001},
            {"name": "metrics", "type": "select", "default": "W_dR2_norm", "options": METRICS_OPTIONS},
            {"name": "thres_chi2", "type": "float", "default": 0.005, "min": 0.0, "step": 0.001},
            {"name": "uncertainties", "type": "int", "default": 0, "min": 0, "max": 1},
            {"name": "partial", "type": "select", "default": 0, "options": PARTIAL_OPTIONS},
            {"name": "BITMASK_INVALID", "type": "bitmask", "default": BITMASK_INVALID_DEFAULT},
            {"name": "BITMASK_REJECT", "type": "bitmask", "default": BITMASK_REJECT_DEFAULT},
        ],
    },
    {
        "id": "v4",
        "api": "v4",
        "params": [
            {"name": "v4_dataset_preset", "type": "select", "default": "default", "options": V4_DATASET_PRESETS},
            {"name": "datasets", "type": "json", "default": None},
            {"name": "compress", "type": "bool", "default": True},
        ],
    },
    {
        "id": "v5",
        "api": "v5",
        "params": [
            {"name": "dem", "type": "select", "default": "", "options": DEM_OPTIONS},
            {"name": "split_bands", "type": "select", "default": "auto", "options": SPLIT_BANDS_OPTIONS},
            {"name": "outputs", "type": "select", "default": "tags", "options": V5_OUTPUT_MODES},
            {"name": "outputs_tags", "type": "multiselect", "default": ["level2"], "options": V5_OUTPUT_TAGS},
            {"name": "outputs_names", "type": "json", "default": None},
            {"name": "chunks", "type": "json", "default": None},
        ],
    },
    {
        "id": "bands",
        "api": "both",
        "params": [
            {"name": "bands_corr", "type": "json", "default": None},
            {"name": "bands_oc", "type": "json", "default": None},
            {"name": "bands_rw", "type": "json", "default": None},
            {"name": "calib", "type": "json", "default": None},
            {"name": "weights_corr", "type": "json", "default": None},
            {"name": "weights_oc", "type": "json", "default": None},
            {"name": "bounds", "type": "json", "default": None},
            {"name": "constraint_logfb", "type": "json", "default": None},
        ],
    },
]


def to_dict() -> dict:
    """Return all schema constants and parameter groups ready for JSON serialization."""
    return {
        "SENSORS": list(SENSORS),
        "V5_ONLY_SENSORS": sorted(V5_ONLY_SENSORS),
        "V5_SUPPORTED_SENSORS": sorted(V5_SUPPORTED_SENSORS),
        "V5_CROP_SENSORS": sorted(V5_CROP_SENSORS),
        "NEEDS_EXPLICIT_SENSOR": sorted(NEEDS_EXPLICIT_SENSOR),
        "VALIDATED_SENSORS": sorted(VALIDATED_SENSORS),
        "APIS": list(APIS),
        "OUTPUT_FORMATS": list(OUTPUT_FORMATS),
        "WATER_MODELS": list(WATER_MODELS),
        "NORMALIZE": list(NORMALIZE),
        "ANCILLARY_SOURCES": list(ANCILLARY_SOURCES),
        "LANDMASK_MODES": list(LANDMASK_MODES),
        "GSW_AGG_VALUES": list(GSW_AGG_VALUES),
        "BITMASK_INVALID_DEFAULT": BITMASK_INVALID_DEFAULT,
        "BITMASK_INVALID_PROCESS_LAND": BITMASK_INVALID_PROCESS_LAND,
        "BITMASK_REJECT_DEFAULT": BITMASK_REJECT_DEFAULT,
        "MASK_EXTENSIONS": list(MASK_EXTENSIONS),
        "MASK_REGION_MODES": list(MASK_REGION_MODES),
        "ATM_MODELS": list(ATM_MODELS),
        "METRICS_OPTIONS": list(METRICS_OPTIONS),
        "ABSORPTION_OPTIONS": list(ABSORPTION_OPTIONS),
        "MIN_ABS_OPTIONS": list(MIN_ABS_OPTIONS),
        "BBOPT_OPTIONS": list(BBOPT_OPTIONS),
        "PARTIAL_OPTIONS": list(PARTIAL_OPTIONS),
        "DEM_OPTIONS": list(DEM_OPTIONS),
        "ROD_VERSION_OPTIONS": list(ROD_VERSION_OPTIONS),
        "SPLIT_BANDS_OPTIONS": list(SPLIT_BANDS_OPTIONS),
        "V4_DATASET_PRESETS": list(V4_DATASET_PRESETS),
        "V5_OUTPUT_MODES": list(V5_OUTPUT_MODES),
        "V5_OUTPUT_TAGS": list(V5_OUTPUT_TAGS),
        "PRESETS": list(PRESETS),
        "PRESET_VALUES": PRESET_VALUES,
        "COMMON_PARAMS": list(COMMON_PARAMS),
        "L2_FLAGS": dict(L2_FLAGS),
        "PARAM_GROUPS": PARAM_GROUPS,
    }
