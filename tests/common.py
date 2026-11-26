from pathlib import Path

import numpy as np
import xarray as xr
from matplotlib import pyplot as plt
from tempfile import TemporaryDirectory
from hygeos_core.tests.graphics import xrimshow
from hygeos_core.tools import merge
from polymer.main_v5 import run_polymer
from polymer.v4.main import run_atm_corr
from polymer.v4.level1 import Level1
from polymer.v4.level2 import default_datasets, analysis_datasets
from polymer.v4.level2_nc import Level2_NETCDF

from . import conftest
from .testcases import read_v5

# v5 equivalent of the v4 default datasets (polymer.v4.level2.default_datasets)
DEFAULT_DATASETS_V5 = [
    "latitude", "longitude", "rho_w", "Rnir", "flags", "logchl", "logfb", "Rgli",
]


def run_v4(testcase, roi=None, datasets="analysis", level1_kwargs=None,
           **kwargs) -> xr.Dataset:
    """
    Run polymer v4

    datasets: "analysis" (default and analysis datasets, for the comparison
        with v5) or "default" (default datasets only)
    level1_kwargs: additional arguments passed to the Level1 reader
        (for example `ancillary`), in addition to those of the testcase
        (`v4_level1_kwargs`)
    other kwargs are passed to run_atm_corr
    """
    assert testcase["level1"].exists()
    if roi is None:
        roi = testcase["roi"]
    sx = roi['x']
    sy = roi['y']
    with TemporaryDirectory() as tmpdir:
        # Run polymer v4
        if True:
            l2 = run_atm_corr(
                testcase.get("v4_reader", Level1)(
                    str(testcase["level1"]),
                    sline=sy.start,
                    eline=sy.stop,
                    scol=sx.start,
                    ecol=sx.stop,
                    **testcase.get("v4_level1_kwargs", dict)(),
                    **(level1_kwargs or {}),
                ),
                Level2_NETCDF(
                    outdir=tmpdir,
                    datasets=(
                        default_datasets
                        if datasets == "default"
                        else default_datasets
                        + analysis_datasets
                        + ["Rtoa_gc", "Rmol", "Rmolgli"]
                    ),
                ),
                rod_version=5,   # For comparison between v4 and v5
                **kwargs,
            )

        ds = load_polymer(l2.filename)

    return ds


def run_v5(testcase, roi=None, datasets="analysis", **kwargs) -> xr.Dataset:
    """
    Run polymer v5

    datasets: "analysis" (all bands in a single variable, for the comparison
        with v4) or "default" (same datasets as the v4 default, split by band)
    """
    if roi is None:
        roi = testcase["roi"]
    with TemporaryDirectory() as tmpdir:
        if True:
            file_v5 = run_polymer(
                read_v5(testcase),
                dir_out=tmpdir,
                roi=roi,
                split_bands=(datasets == "default"),
                # outputs_tags=["level2", "debug"],
                outputs="named",
                outputs_names=DEFAULT_DATASETS_V5 if datasets == "default" else [
                    "Rtoa",
                    "rho_gc",
                    "Rprime",
                    "rho_r",
                    "rho_rg",
                    "rho_rc",
                    "Ratm",
                    "rho_w",
                    "latitude",
                    "longitude",
                    "flags",
                ],
                verbose=False,
                dem='zero',
                **kwargs,
            )
        ds = load_polymer(file_v5)
    return ds

def load_polymer(filename: Path):
    """
    Load Polymer product as a xr.Dataset
    """
    ds = xr.open_dataset(filename, mask_and_scale={"bitmask": False})

    if "bitmask" in ds:
        # v4
        ds = merge(ds, 'bands', 'rho_w', r'Rw(\d+)')
        ds = merge(ds, 'bands', 'Rtoa', r'Rtoa(\d+)')
        ds = merge(ds, 'bands', 'rho_gc', r'Rtoa_gc(\d+)')
        ds = merge(ds, 'bands', 'Rprime', r'Rprime(\d+)')
        ds = merge(ds, 'bands', 'Ratm', r'Ratm(\d+)')
        ds = ds.rename({
            'bitmask': 'flags',
        }).rename_dims({
            'height': 'y',
            'width': 'x',
        })

    return ds


def diff_flags(
    A, B, flagsA: list | None = None, flagsB: list | None = None, plot=False
):
    """
    Plot each individual flag in A and B, print their differences
    """
    if flagsA is not None:
        N = len(flagsA)
    elif flagsB is not None:
        N = len(flagsB)
    else:
        N = 8*A.dtype.itemsize
    for i in range(N):
        Ai = (A & 1<<i) >>i
        Bi = (B & 1<<i) >>i
        fA = f"{flagsA[i]}\t" if (flagsA is not None) else ''
        fB = f"{flagsB[i]}\t" if (flagsB is not None) else ''
        print(i, '\t', fA, fB,
                int((Ai & Bi).sum()), '\t',
                int((Ai & ~Bi).sum()), '\t',
                int((~Ai & Bi).sum()), '\t',
                int((~Ai & ~Bi).sum()),
                )
        if plot:
            fig, axes = plt.subplots(nrows=1, ncols=2, figsize=(5*2, 4*1))

            ax = axes.flat[0]
            ax.imshow(Ai)
            if flagsA is not None:
                ax.set_title(flagsA[i])

            ax = axes.flat[1]
            ax.imshow(Bi)
            if flagsB is not None:
                ax.set_title(flagsB[i])

            yield


def diff(A, label_A: str, B, label_B: str, percentile=2, single_row=True):
    """
    Plot a diff of arrays A and B
    """
    vmin = min(np.nanpercentile(A, percentile), np.nanpercentile(B, percentile))
    vmax = max(np.nanpercentile(A, 100-percentile), np.nanpercentile(B, 100-percentile))

    if single_row:
        nrows, ncols = 1, 4
    else:
        nrows, ncols = 2, 2

    fig, axes = plt.subplots(nrows=nrows, ncols=ncols, figsize=(5*ncols, 4*nrows))

    # Plot each figure individually
    ax = axes.flat[0]
    im = ax.imshow(A, vmin=vmin, vmax=vmax)
    plt.colorbar(im, ax=ax)
    ax.set_title(label_A)

    ax = axes.flat[1]
    im = ax.imshow(B, vmin=vmin, vmax=vmax)
    plt.colorbar(im, ax=ax)
    ax.set_title(label_B)

    # Plot and histogram of the difference
    D = B - A
    vmin = np.nanpercentile(D, percentile)
    vmax = np.nanpercentile(D, 100-percentile)
    vmin, vmax = min(vmin, -vmax), max(vmax, -vmin)

    ax = axes.flat[2]
    im = ax.imshow(D, vmin=vmin, vmax=vmax, cmap='bwr')
    plt.colorbar(im, ax=ax)
    ax.set_title(f"'{label_B}' - '{label_A}'")

    ax = axes.flat[3]
    ax.hist(np.ravel(D), range=(vmin, vmax), bins=70)
    ax.set_title(f"'{label_B}' - '{label_A}'")

    plt.tight_layout()


def _px_roi(testcase, ds: xr.Dataset):
    """
    Convert absolute px coordinates from testcase to ROI-relative indices
    for array indexing into ds.
    """
    px = testcase.get('px')
    roi = testcase.get('roi')

    if px is None:
        return None

    if roi is not None:
        return {
            'x': px['x'] - roi['x'].start,
            'y': px['y'] - roi['y'].start,
        }
    return px


def plot_images(request, testcase, ds: xr.Dataset):
    """
    Plot polymer result images (Rtoa, rho_w band views).
    """
    px_roi = _px_roi(testcase, ds)

    # nearest band, for the sensors without 865 or 560 nm (e.g. MODIS 869/555)
    for varname, band, vmin, vmax in [
        ('Rtoa', 865, 0, 0.07),
        ('rho_w', 560, 0, 0.07),
        ]:
        data = ds[varname].sel(bands=band, method='nearest')
        label = f'{varname}({data.bands.values})'
        fig, ax, im = xrimshow(data, vmin=vmin, vmax=vmax)
        if px_roi is not None:
            x_coord = float(data.x.values[px_roi['x']])
            y_coord = float(data.y.values[px_roi['y']])
            ax.plot([x_coord], [y_coord], 'r+')
        ax.set_title(label)
        conftest.savefig(request)


def plot_spectra(request, testcase, ds: xr.Dataset):
    """
    Plot spectra at the central pixel.
    """
    px_roi = _px_roi(testcase, ds)

    if px_roi is None:
        return

    plt.figure()
    px_data = ds.isel({'x': px_roi['x'], 'y': px_roi['y']})
    for varname in [
        'Rtoa',
        'rho_gc',
        'Rprime',
        # 'rho_r',
        # 'rho_rg',
        # 'Rmol',
        # 'Rmolgli',
        'rho_rc',
        'Ratm',
        'rho_w',
        ]:
        if varname in px_data:
            px_data[varname].plot(label=varname)
    plt.axis(ymin=-0.02, ymax=0.15)
    plt.legend()
    plt.grid(True)
    conftest.savefig(request)


def plot(request, testcase, ds: xr.Dataset):
    """
    Plot polymer result (images + spectra).
    """
    plot_images(request, testcase, ds)
    plot_spectra(request, testcase, ds)

def compare_stats(v4: xr.Dataset, v5: xr.Dataset) -> dict:
    """
    Difference statistics between v4 and v5 outputs (harmonized with load_polymer)

    Bands are matched by position (v4 and v5 may use different band labels).
    rho_w is compared over the pixels that are valid (finite) in both versions.
    """
    nbands = min(v4.sizes['bands'], v5.sizes['bands'])
    stats = {'nbands_v4': v4.sizes['bands'], 'nbands_v5': v5.sizes['bands']}

    lat4, lat5 = v4.latitude.values, v5.latitude.values
    stats['lat_maxdiff'] = float(np.nanmax(np.abs(lat5 - lat4)))

    for varname in ['Rtoa', 'rho_w']:
        A = v4[varname].isel(bands=slice(0, nbands)).transpose('bands', ...).values
        B = v5[varname].isel(bands=slice(0, nbands)).transpose('bands', ...).values
        D = np.abs(B - A)[:, np.isfinite(A).all(0) & np.isfinite(B).all(0)]
        stats[f'{varname}_npix'] = D.shape[1]
        if D.shape[1] == 0:
            stats[f'{varname}_median'] = np.nan
            stats[f'{varname}_p99'] = np.nan
        else:
            stats[f'{varname}_median'] = float(np.median(D))
            stats[f'{varname}_p99'] = float(np.percentile(D, 99))

    # agreement of the validity masks (bitmasks are not directly comparable)
    valid4 = np.isfinite(v4.rho_w.isel(bands=0).values)
    valid5 = np.isfinite(v5.rho_w.isel(bands=0).values)
    stats['valid_v4'] = float(valid4.mean())
    stats['valid_v5'] = float(valid5.mean())
    stats['valid_agreement'] = float((valid4 == valid5).mean())

    # agreement of the land flag (the LAND bit is 1 in both versions:
    # L2FLAGS['LAND'] in v4, GenericFlags.LAND in v5)
    land4 = (v4.flags.values.astype('int64') & 1) != 0
    land5 = (v5.flags.values.astype('int64') & 1) != 0
    stats['land_v4'] = float(land4.mean())
    stats['land_v5'] = float(land5.mean())
    stats['land_agreement'] = float((land4 == land5).mean())

    return stats
