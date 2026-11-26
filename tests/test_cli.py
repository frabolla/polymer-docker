"""
Command line interface (argument parsing only)
"""
from pathlib import Path

import pytest

from polymer.cli import run_polymer_args


def test_output_file():
    kw = run_polymer_args(["L1", "out.nc"])
    assert kw["level1"] == Path("L1")
    assert kw["file_out"] == Path("out.nc")
    assert kw["dir_out"] is None
    assert kw["multiprocessing"] == 0
    assert kw["roi"] is None
    assert kw["split_bands"] is None  # sensor default
    assert kw["verbose"]


def test_output_dir():
    kw = run_polymer_args(["L1", "-o", "outdir", "--ext", ".nc", "-j", "-1",
                           "--no-split-bands", "-q", "--if-exists", "skip",
                           "--chunks", "500"])
    assert kw["file_out"] is None
    assert kw["dir_out"] == Path("outdir")
    assert kw["ext"] == ".nc"
    assert kw["multiprocessing"] == -1
    assert kw["split_bands"] is False
    assert not kw["verbose"]
    assert kw["if_exists"] == "skip"
    assert kw["chunks"] == 500


@pytest.mark.parametrize("args", [
    ["L1"],                         # no output
    ["L1", "out.nc", "-o", "dir"],  # both output file and directory
    ["L1", "out.nc", "--roi", "y=0"],
    ["L1", "out.nc", "--roi", "y=a:b"],
    ["L1", "out.nc", "-p", "novalue"],
    ["L1", "out.nc", "--split-bands", "--no-split-bands"],
])
def test_invalid(args):
    with pytest.raises(SystemExit):
        run_polymer_args(args)


def test_split_bands():
    kw = run_polymer_args(["L1", "out.nc", "--split-bands"])
    assert kw["split_bands"] is True


def test_roi():
    kw = run_polymer_args(["L1", "out.nc", "--roi", "y=10:500,x=:1000:2"])
    assert kw["roi"] == {"y": slice(10, 500), "x": slice(None, 1000, 2)}


def test_params():
    kw = run_polymer_args([
        "L1", "out.nc",
        "-p", "thres_Rcloud=0.1",
        "-p", "bands_rw=[412, 443]",
        "-p", "calib=None",
        "-p", "water_model=PR05",
        "-p", "ancillary=ERA5=x",
    ])
    assert kw["thres_Rcloud"] == 0.1
    assert kw["bands_rw"] == [412, 443]
    assert kw["calib"] is None
    assert kw["water_model"] == "PR05"
    assert kw["ancillary"] == "ERA5=x"
