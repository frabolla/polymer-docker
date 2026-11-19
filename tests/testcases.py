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
        (passed as `chunks` to v5_reader, or to the eoread autodetection)
    v4_reader (optional): polymer v4 Level1 class (default: v4 autodetection)
    v5_reader (optional): function returning the v5 Level1 dataset from the
        product path (default: eoread autodetection)
    browse_band (optional): band label of the browse image, in the v5 reader
        (default: band 865 of the eoread v1_compat Rtoa)
    v4 (optional, default True): False for the sensors processed only in v5
    skip (optional): reason for skipping all the tests of this case
"""

from pathlib import Path

import pytest
from core import env
from eoread.hico import Level1_HICO
from eoread.hypso import Level1_HYPSO
from eoread.make_L1C import makeL1C
from eoread.meris import Level1_MERIS
from eoread.nasa import Level1_NASA
from eoread.oli import Level1_OLI
from eoread.pace import Level1B_PACE_OCI
from eoread.prisma import Level1_PRISMA
from eoread.sgli import Level1_SGLI
from eoread.venus import Level1_VENUS

from polymer.level1_hico import Level1_HICO as Level1_HICO_v4
from polymer.level1_landsat8 import Level1_OLI as Level1_OLI_v4
from polymer.level1_prisma import Level1_PRISMA as Level1_PRISMA_v4


def _nasa(p):
    # original orientation, as in v4
    return Level1_NASA(p, normalize_orientation=False)


TESTCASES = {
    "OLCI": {
        "sample": "LEVEL1_SAMPLE_OLCI",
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
        "roi": {"x": slice(680, 1168), "y": slice(2424, 2739)},
        "px": {"x": 1000, "y": 2571},
    },
    "MSI": {
        "sample": "LEVEL1_SAMPLE_MSI",
        "roi": {"x": slice(1000, 1400), "y": slice(500, 800)},
        "px": {"x": 1100, "y": 600},
        "roi_speed": {"x": slice(0, 1000), "y": slice(500, 1500)},
    },
    "MERIS_N1": {
        # MERIS 3rd reprocessing (ENVISAT N1 format)
        "sample": "LEVEL1_SAMPLE_MERIS_N1",
        "v5_reader": Level1_MERIS,
        "roi": {"x": slice(820, 1020), "y": slice(11370, 11570)},
        "px": {"x": 920, "y": 11470},
        "roi_speed": {"x": slice(121, 1121), "y": slice(11000, 12000)},
        # see OLCI; full scene: v5 76.5s vs v4 88.1s (2026-11-18)
        "chunks_speed": 250,
        # browse the TOA reflectance computed from Ltoa (band 13: 865 nm)
        "browse_band": "13",
    },
    "MERIS_N1_coast": {
        # coast (21% land, Indonesia), clear waters (72%) and clouds (8%):
        # tests the land and cloud masks (requires the LAND flag of the eoread
        # MERIS N1 reader)
        "sample": "LEVEL1_SAMPLE_MERIS_N1",
        "v5_reader": Level1_MERIS,
        "roi": {"x": slice(250, 450), "y": slice(11200, 11400)},
        "px": {"x": 350, "y": 11350},   # clear water, >15 px from land and clouds
        "browse_band": "13",
    },
    "MERIS_SAFE": {
        # MERIS 4th reprocessing (SAFE format)
        "sample": "LEVEL1_SAMPLE_MERIS",
        "roi": {"x": slice(200, 400), "y": slice(8750, 8950)},
        "px": {"x": 300, "y": 8850},
        "roi_speed": {"x": slice(121, 1121), "y": slice(8200, 9200)},
        # see OLCI; full scene: v5 49.4s vs v4 71.5s (2026-11-18)
        "chunks_speed": 250,
        # browse the TOA reflectance computed from Ltoa
        "browse_band": "M13",
    },
    # NASA sensors: Level-1C (l2gen) products
    "MODIS": {
        "sample": "LEVEL1C_SAMPLE_MODIS",
        "v5_reader": _nasa,
        "roi": {"x": slice(570, 770), "y": slice(690, 890)},
        "px": {"x": 670, "y": 790},
        "roi_speed": {"x": slice(300, 1300), "y": slice(300, 1300)},
        "browse_band": 869,
    },
    "VIIRS": {
        "sample": "LEVEL1C_SAMPLE_VIIRS",
        "v5_reader": _nasa,
        "roi": {"x": slice(1190, 1390), "y": slice(1290, 1490)},
        "px": {"x": 1290, "y": 1390},
        "roi_speed": {"x": slice(800, 1800), "y": slice(800, 1800)},
        "browse_band": 862,
    },
    "SeaWiFS": {
        "sample": "LEVEL1C_SAMPLE_SEAWIFS",
        "v5_reader": _nasa,
        "roi": {"x": slice(48, 248), "y": slice(1190, 1390)},
        "px": {"x": 148, "y": 1290},
        "roi_speed": {"x": slice(0, 248), "y": slice(800, 2800)},
        "browse_band": 865,
    },
    "OLI": {
        # Landsat 8
        "sample": "LEVEL1_SAMPLE_OLI",
        "v5_reader": Level1_OLI,
        "roi": {"x": slice(2950, 3150), "y": slice(2350, 2550)},
        "px": {"x": 3050, "y": 2450},
        "roi_speed": {"x": slice(2500, 3500), "y": slice(2000, 3000)},
        "browse_band": "5",  # 865 nm
    },
    "OLI_cloud": {
        # clouds and sun glint (tests the cloud mask)
        "sample": "LEVEL1_SAMPLE_OLI",
        "v5_reader": Level1_OLI,
        "roi": {"x": slice(2700, 2900), "y": slice(2200, 2400)},
        "px": {"x": 2800, "y": 2300},
        "browse_band": "5",  # 865 nm
    },
    "OLI_L9": {
        # v4 does not detect Landsat 9 products, and uses the Landsat 8 SRF
        "sample": "LEVEL1_SAMPLE_OLI_L9",
        "v4_reader": Level1_OLI_v4,
        "v5_reader": Level1_OLI,
        "roi": {"x": slice(3600, 3800), "y": slice(5200, 5400)},
        "px": {"x": 3700, "y": 5300},
        "roi_speed": {"x": slice(3200, 4200), "y": slice(4800, 5800)},   # TODO: check roi_speed
        "browse_band": "5",  # 865 nm
    },
    "PRISMA": {
        "sample": "LEVEL1_SAMPLE_PRISMA",
        "v4_reader": Level1_PRISMA_v4,
        "v5_reader": Level1_PRISMA,
        "roi": {"x": slice(400, 600), "y": slice(400, 600)},
        "px": {"x": 500, "y": 500},
        "roi_speed": {"x": slice(0, 1000), "y": slice(0, 1000)},
        "browse_band": "859",
    },
    "HICO": {
        # v4 Level1 autodetection does not handle HICO filenames
        "sample": "LEVEL1_SAMPLE_HICO",
        "v4_reader": Level1_HICO_v4,
        "v5_reader": Level1_HICO,
        # open water in the northern Adriatic (Venice area)
        "roi": {"x": slice(25, 225), "y": slice(1075, 1275)},
        "px": {"x": 125, "y": 1175},
        "browse_band": "862",
    },
    # Sensors processed only in v5
    "VENUS": {
        # VILAINE scene
        "sample": "LEVEL1_SAMPLE_VENUS",
        "v4": False,
        "v5_reader": Level1_VENUS,
        "roi": {"x": slice(6750, 7250), "y": slice(2250, 2750)},
        "px": {"x": 7000, "y": 2500},
        "browse_band": "B11",  # 861 nm
    },
    "PACE_OCI": {
        "sample": "LEVEL1_SAMPLE_PACE_OCI",
        "v4": False,
        "v5_reader": Level1B_PACE_OCI,
        "roi": {"x": slice(700, 900), "y": slice(1680, 1710)},
        "px": {"x": 850, "y": 1695},
        "browse_band": "867",
    },
    "SGLI": {
        # clear water, off the south coast of Australia
        "sample": "LEVEL1_SAMPLE_SGLI",
        "v4": False,
        "v5_reader": Level1_SGLI,
        "roi": {"x": slice(1000, 1500), "y": slice(4000, 4500)},
        "px": {"x": 1100, "y": 4350},
        "browse_band": "VN10(S01)",  # 868 nm
    },
    "HYPSO": {
        # Venice AERONET site
        "sample": "LEVEL1_SAMPLE_HYPSO",
        "v4": False,
        "skip": "eoread Level1_HYPSO fails on the sample: chunks ('x', 'y') "
                "not in the navigation dimensions ('lines', 'samples')",
        "v5_reader": Level1_HYPSO,
        # TODO: check roi and px on the browse once the reader works
        "roi": {"x": slice(100, 300), "y": slice(300, 500)},
        "px": {"x": 200, "y": 400},
    },
    "HawkEye": {
        # Level-1A, converted to Level-1C with l2gen
        "sample": "LEVEL1A_SAMPLE_HAWKEYE",
        "v4": False,
        "v5_reader": lambda p: Level1_NASA(makeL1C(p)),
        "roi": {"x": slice(0, 500), "y": slice(4700, 5200)},
        "px": {"x": 100, "y": 5000},
        "browse_band": 867,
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
