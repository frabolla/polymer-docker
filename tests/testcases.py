"""
Test cases shared by the test files (test_polymer, test_v4_v5, test_uncertainties)

The paths to the sample products are provided in `.env` (see `sample`).

Fields of each test case:
    sample: name of the environment variable giving the Level1 product
    roi: region of interest ({"x": slice, "y": slice}), in absolute coordinates
    px: pixel for the single-pixel tests, in absolute coordinates
    roi_speed (optional): larger ROI for the speed tests
    chunks_speed (optional): chunk size of the v5 Level1 in the speed tests, so
        that roi_speed has enough chunks for the workers, as a full scene
        (passed as `chunks` to v5_reader, or to polymer.main.read_level1)
    v4_reader (optional): polymer v4 Level1 class (default: v4 autodetection)
    v4_level1_kwargs (optional): function returning additional keyword
        arguments for the v4 Level1 reader (e.g. a land mask, for consistency
        with v5)
    v5_reader (optional): function returning the v5 Level1 dataset from the
        product path, accepting keyword arguments such as chunks (default:
        polymer.main.read_level1)
    v4 (optional, default True): False for the sensors processed only in v5
    v5_flip: axes ("y", "x", "yx" or "") flipped by the v5 reader (eoread v2
        canonical orientation: south-up, west to east) with respect to the
        native orientation of the product, in which roi and px are defined (as
        v4). See read_v5.
    skip (optional): reason for skipping all the tests of this case
"""

from pathlib import Path

import pytest
from hygeos_core import env
from eoread.readers.hico import Level1B_HICO
from eoread.readers.hypso import Level1B_HYPSO
from eoread.readers.meris import Level1_MERIS
from eoread.readers.msi import Level1C_MSI
from eoread.readers.nasa import Level1_NASA
from eoread.readers.oli import Level1_OLI
from eoread.readers.pace import Level1B_PACE_OCI
from eoread.readers.prisma import Level1_PRISMA
from eoread.readers.sgli import Level1B_SGLI
from eoread.readers.venus import Level1C_VENUS
from eoread.transforms.l1c import makeL1C

from hygeos_core.files.fileutils import mdir
from polymer.sensors.enmap import Level1B_EnMAP
from polymer.v4.gsw import GSW
from polymer.v4.level1_hico import Level1_HICO as Level1_HICO_v4
from polymer.v4.level1_landsat8 import Level1_OLI as Level1_OLI_v4
from polymer.v4.level1_prisma import Level1_PRISMA as Level1_PRISMA_v4


def _nasa(p, **kwargs):
    return Level1_NASA(p, **kwargs)


TESTCASES = {
    "OLCI": {
        "sample": "LEVEL1_SAMPLE_OLCI",
        "v5_flip": "y",
        "roi": {"x": slice(0, 500), "y": slice(3500, 4000)},
        "px": {"x": 200, "y": 3600},
        "roi_speed": {"x": slice(0, 1000), "y": slice(3000, 4000)},
        # with the reader default (500), roi_speed has only 4 chunks for the
        # workers, whereas a full scene has ~90: v5 multiprocessing appeared
        # 1.8x slower than v4, while it is faster on the full scene
        # (122-129s vs 143-146s, 8 CPUs, 2026-11-18)
        "chunks_speed": 250,
    },
    "OLCI_inland": {
        "sample": "LEVEL1_SAMPLE_OLCI",
        "v5_flip": "y",
        "roi": {"x": slice(680, 1168), "y": slice(2424, 2739)},
        "px": {"x": 1000, "y": 2571},
    },
    "MSI": {
        "sample": "LEVEL1_SAMPLE_MSI",
        "v5_flip": "y",
        # 60 m grid, as v4 (the eoread v2 MSI reader default is 10 m)
        "v5_reader": lambda p, **kw: Level1C_MSI(p, resolution=60, **kw),
        # v5 uses a GSW land mask by default for MSI (params.gsw_agg): use
        # also a GSW land mask in v4, at full resolution
        "v4_level1_kwargs": lambda: {"landmask": GSW(
            directory=mdir(env.getdir("DIR_ANCILLARY") / "GSW_v4"), agg=1)},
        "roi": {"x": slice(1000, 1400), "y": slice(500, 800)},
        "px": {"x": 1100, "y": 600},
        "roi_speed": {"x": slice(0, 1000), "y": slice(500, 1500)},
    },
    "MERIS_N1": {
        # MERIS 3rd reprocessing (ENVISAT N1 format)
        "sample": "LEVEL1_SAMPLE_MERIS_N1",
        "v5_flip": "y",
        "v5_reader": Level1_MERIS,
        "roi": {"x": slice(820, 1020), "y": slice(11370, 11570)},
        "px": {"x": 920, "y": 11470},
        "roi_speed": {"x": slice(121, 1121), "y": slice(11000, 12000)},
        # see OLCI; full scene: v5 76.5s vs v4 88.1s (2026-11-18)
        "chunks_speed": 250,
    },
    "MERIS_N1_coast": {
        # coast (21% land, Indonesia), clear waters (72%) and clouds (8%):
        # tests the land and cloud masks (requires the LAND flag of the eoread
        # MERIS N1 reader)
        "sample": "LEVEL1_SAMPLE_MERIS_N1",
        "v5_flip": "y",
        "v5_reader": Level1_MERIS,
        "roi": {"x": slice(250, 450), "y": slice(11200, 11400)},
        "px": {"x": 350, "y": 11350},   # clear water, >15 px from land and clouds
    },
    "MERIS_SAFE": {
        # MERIS 4th reprocessing (SAFE format)
        "sample": "LEVEL1_SAMPLE_MERIS",
        "v5_flip": "y",
        "roi": {"x": slice(200, 400), "y": slice(8750, 8950)},
        "px": {"x": 300, "y": 8850},
        "roi_speed": {"x": slice(121, 1121), "y": slice(8200, 9200)},
        # see OLCI; full scene: v5 49.4s vs v4 71.5s (2026-11-18)
        "chunks_speed": 250,
    },
    # NASA sensors: Level-1C (l2gen) products
    "MODIS": {
        "sample": "LEVEL1C_SAMPLE_MODIS",
        "v5_flip": "x",
        "v5_reader": _nasa,
        "roi": {"x": slice(570, 770), "y": slice(690, 890)},
        "px": {"x": 670, "y": 790},
        "roi_speed": {"x": slice(300, 1300), "y": slice(300, 1300)},
    },
    "VIIRSN": {
        # Suomi-NPP
        "sample": "LEVEL1C_SAMPLE_VIIRSN",
        "v5_flip": "x",
        "v5_reader": _nasa,
        "roi": {"x": slice(1190, 1390), "y": slice(1290, 1490)},
        "px": {"x": 1290, "y": 1390},
        "roi_speed": {"x": slice(800, 1800), "y": slice(800, 1800)},
    },
    "VIIRSJ1": {
        # JPSS-1 (NOAA-20), 2019-06-13: Bering Sea, coast near Cape Navarin
        # (mostly cloudy scene: no roi_speed)
        "sample": "LEVEL1C_SAMPLE_VIIRSJ1",
        "v5_flip": "",
        "v5_reader": _nasa,
        "roi": {"x": slice(1850, 2050), "y": slice(2950, 3150)},
        "px": {"x": 1950, "y": 3050},
    },
    "VIIRSJ2": {
        # JPSS-2 (NOAA-21), 2024-07-24: Gulf of Lion and Catalan coast
        # (L1C generated from JPSS2_VIIRS.20240724T124200.L1A.nc with
        # eoread.transforms.l1c.makeL1C)
        "sample": "LEVEL1C_SAMPLE_VIIRSJ2",
        "v5_flip": "x",
        "v5_reader": _nasa,
        "roi": {"x": slice(1350, 1550), "y": slice(1400, 1600)},
        "px": {"x": 1450, "y": 1500},
        "roi_speed": {"x": slice(800, 1800), "y": slice(800, 1800)},
    },
    "SeaWiFS": {
        "sample": "LEVEL1C_SAMPLE_SEAWIFS",
        "v5_flip": "y",
        "v5_reader": _nasa,
        "roi": {"x": slice(48, 248), "y": slice(1190, 1390)},
        "px": {"x": 148, "y": 1290},
        "roi_speed": {"x": slice(0, 248), "y": slice(800, 2800)},
    },
    "OLI": {
        # Landsat 8
        "sample": "LEVEL1_SAMPLE_OLI",
        "v5_flip": "y",
        "v5_reader": Level1_OLI,
        "roi": {"x": slice(2950, 3150), "y": slice(2350, 2550)},
        "px": {"x": 3050, "y": 2450},
        "roi_speed": {"x": slice(2500, 3500), "y": slice(2000, 3000)},
    },
    "OLI_cloud": {
        # clouds and sun glint (tests the cloud mask)
        "sample": "LEVEL1_SAMPLE_OLI",
        "v5_flip": "y",
        "v5_reader": Level1_OLI,
        "roi": {"x": slice(2700, 2900), "y": slice(2200, 2400)},
        "px": {"x": 2800, "y": 2300},
    },
    "OLI_L9": {
        # v4 does not detect Landsat 9 products, and uses the Landsat 8 SRF
        "sample": "LEVEL1_SAMPLE_OLI_L9",
        "v5_flip": "y",
        "v4_reader": Level1_OLI_v4,
        "v5_reader": Level1_OLI,
        "roi": {"x": slice(3600, 3800), "y": slice(5200, 5400)},
        "px": {"x": 3700, "y": 5300},
        "roi_speed": {"x": slice(3200, 4200), "y": slice(4800, 5800)},   # TODO: check roi_speed
    },
    "PRISMA": {
        # Lake Garda (94% valid pixels in the roi)
        "sample": "LEVEL1_SAMPLE_PRISMA",
        "v5_flip": "x",
        "v4_reader": Level1_PRISMA_v4,
        "v5_reader": Level1_PRISMA,
        "roi": {"x": slice(50, 250), "y": slice(400, 600)},
        "px": {"x": 100, "y": 430},   # open water, >30 px from flagged pixels
        "roi_speed": {"x": slice(0, 1000), "y": slice(0, 1000)},
    },
    "HICO": {
        # v4 Level1 autodetection does not handle HICO filenames
        "sample": "LEVEL1_SAMPLE_HICO",
        "v5_flip": "y",
        "v4_reader": Level1_HICO_v4,
        "v5_reader": Level1B_HICO,
        # open water in the northern Adriatic (Venice area)
        "roi": {"x": slice(25, 225), "y": slice(1075, 1275)},
        "px": {"x": 125, "y": 1175},
    },
    # Sensors processed only in v5
    "VENUS": {
        # VILAINE scene
        "sample": "LEVEL1_SAMPLE_VENUS",
        # data flipped in y (the eoread v1 latitude/longitude were flipped with
        # respect to the data)
        "v5_flip": "y",
        "v4": False,
        "v5_reader": Level1C_VENUS,
        "roi": {"x": slice(6750, 7250), "y": slice(2250, 2750)},
        "px": {"x": 7000, "y": 2500},
    },
    "PACE_OCI": {
        "sample": "LEVEL1_SAMPLE_PACE_OCI",
        "v5_flip": "",
        "v4": False,
        "v5_reader": Level1B_PACE_OCI,
        "roi": {"x": slice(700, 900), "y": slice(1680, 1710)},
        "px": {"x": 850, "y": 1695},
    },
    "SGLI": {
        # clear water, off the south coast of Australia
        "sample": "LEVEL1_SAMPLE_SGLI",
        "v5_flip": "y",
        "v4": False,
        "v5_reader": Level1B_SGLI,
        "roi": {"x": slice(1000, 1500), "y": slice(4000, 4500)},
        "px": {"x": 1100, "y": 4350},
    },
    "HYPSO": {
        # Venice AERONET site
        "sample": "LEVEL1_SAMPLE_HYPSO",
        "v5_flip": "",
        "v4": False,
        "skip": "eoread Level1B_HYPSO fails on the sample (L1C): no "
                "products/Lt radiance variable",
        "v5_reader": Level1B_HYPSO,
        # TODO: check roi and px on the browse once the reader works
        "roi": {"x": slice(100, 300), "y": slice(300, 500)},
        "px": {"x": 200, "y": 400},
    },
    "EnMAP": {
        # AAOT (northern Adriatic)
        "sample": "LEVEL1_SAMPLE_ENMAP",
        "v5_flip": "",
        "v4": False,
        "v5_reader": Level1B_EnMAP,
        "roi": {"x": slice(391, 591), "y": slice(179, 379)},
        "px": {"x": 491, "y": 279},   # AAOT (12.508E, 45.314N)
    },
    "HawkEye": {
        # Level-1A, converted to Level-1C with l2gen
        "sample": "LEVEL1A_SAMPLE_HAWKEYE",
        "v5_flip": "y",
        "v4": False,
        "v5_reader": lambda p: Level1_NASA(makeL1C(p)),
        "roi": {"x": slice(0, 500), "y": slice(4700, 5200)},
        "px": {"x": 100, "y": 5000},
    },
}


def get_testcase(name: str) -> dict:
    """
    Copy of the test case `name`, with its `name` and the path to its
    Level1 product (`level1`).

    Skips the test if the test case defines `skip`, or if the environment
    variable of the sample is not defined.
    """
    tc = dict(TESTCASES[name], name=name)
    if "skip" in tc:
        pytest.skip(tc["skip"])
    try:
        level1 = Path(env.getvar(tc["sample"]))
    except KeyError:
        pytest.skip(f'{tc["sample"]} is not defined')
    # Handle nested SEN3/SAFE structure where data files are in a subdirectory
    # with the same name as the parent directory
    nested = level1 / level1.name
    if nested.is_dir():
        level1 = nested
    tc["level1"] = level1
    return tc


# test cases processed in v4 (for the v4/v5 comparisons)
TESTCASES_V4 = [name for name, tc in TESTCASES.items() if tc.get("v4", True)]


def read_v5(tc: dict, **kwargs):
    """
    v5 Level1 dataset of the test case `tc` (from get_testcase), in the native
    orientation of the product (as v4), so that roi and px apply

    kwargs are passed to the reader (e.g. chunks)
    """
    import numpy as np
    from polymer.main import read_level1

    reader = tc.get("v5_reader", read_level1)
    ds = reader(tc["level1"], **kwargs)
    for dim in tc.get("v5_flip", ""):
        ds = ds.isel({dim: slice(None, None, -1)})
        if dim in ds.coords:
            ds = ds.assign_coords({dim: np.arange(ds.sizes[dim])})
    return ds
