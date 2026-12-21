import os
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Literal, Optional, Union

import numpy as np
import xarray as xr
from hygeos_core.files.save import to_netcdf
from hygeos_core.provenance import version_attrs
from hygeos_core.tools import split
from hygeos_core.process.blockwise import BlockProcessor, CompoundProcessor
from hygeos_core.tools import Var
from dask import config as dask_config
from eoread.flags import FlagsInit, GenericFlags
from eotools.apply_ancillary import ApplyAncillary
from eotools.cm.basic import Cloud_mask
from eotools.gaseous_correction import Gaseous_correction
from eotools.glint import CalcSunGlint
from eotools.rayleigh import RayleighCorrection, calc_odr
from eotools.units import convert
from eotools.srf import get_SRF, get_SRF_gaussian, integrate_srf, rename
from eotools.toa_reflectance import Init_rho_toa
from eotools.water import GSWLandMask
from eotools.dem import DEM
from eotools.geometry import InitGeometry

from polymer.common import L2FLAGS
from polymer.polymer_solver import PolymerSolver
from polymer.uncertainties import InitUncertainties
from polymer.water import ParkRuddick
from polymer.params import Params, rod_v4_factor


default_output_datasets = [
    "latitude",
    "longitude",
    "rho_w",
    "logchl",
    "logfb",
    "Rgli",
    "Rnir",
    "flags",
]

# Modules whose versions are stored in the output attributes
# "<name>_version", as {name: module name}
provenance_modules = {
    "polymer": "polymer",
    "hygeos_core": "hygeos_core",
    "eoread": "eoread",
    "eotools": "eotools",
    "python": "python",
    "numpy": "numpy",
    "xarray": "xarray",
    "dask": "dask",
    "h5netcdf": "h5netcdf",
}


def provenance_attrs() -> dict[str, str]:
    """
    Global attributes describing the processing environment: versions of
    polymer, of the hygeos modules and of the main dependencies, and
    processing date (UTC, ISO 8601)
    """
    attrs = version_attrs(provenance_modules)
    attrs["date_created"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return attrs


additional_output_datasets = [
    "Rtoa",
    "rho_gc",
    "Rprime",
    "Ratm",
]


def read_level1(path: Path, **kwargs) -> xr.Dataset:
    """
    Read a Level1 product with the eoread reader corresponding to its name

    The eoread module is determined from the product name (hygeos_core.geo.product_name patterns),
    then the Level1 readers of this module are tried in turn (e.g. MERIS N1
    and SAFE formats).

    kwargs are passed to the reader (e.g. chunks).
    """
    import importlib
    from hygeos_core.geo.product_name import get_pattern
    from eoread.reader import Reader

    path = Path(path)
    pattern = get_pattern(path.stem)
    assert pattern['reader'], f"No reader for product {path.name} ({pattern['Name']})"
    module_name = pattern['reader'].split()[0]
    # eoread v2: one module per sensor in eoread.readers
    module_name = {
        'eoread.landsat8_oli': 'eoread.oli',
        'eoread.landsat9_oli': 'eoread.oli',
    }.get(module_name, module_name).replace('eoread.', 'eoread.readers.', 1)
    module = importlib.import_module(module_name)
    readers = [
        obj for obj in vars(module).values()
        if isinstance(obj, type) and issubclass(obj, Reader)
        and (obj.__module__ == module.__name__)
        and not obj.__name__.startswith('_')
        and str(obj.level).startswith('L1')
    ]
    assert readers, f'No Level1 reader in {module_name}'
    errors = []
    for reader in readers:
        try:
            return reader(path, **kwargs)
        except Exception as e:
            errors.append(f'{reader.__name__}: {type(e).__name__}: {e}')
    raise ValueError(f'Could not read {path} with any reader of {module_name}:\n'
                     + '\n'.join(errors))


def run_polymer(
    level1: Union[Path, str, xr.Dataset],
    *,
    roi: Optional[Dict] = None,
    chunks: Optional[Dict] | int = None,
    level1_kwargs: Optional[Dict] = None,
    file_out: Optional[Path | str] = None,
    ext: str = ".polymer.nc",
    dir_out: Optional[Path | str] = None,
    multiprocessing: int = 0,
    split_bands: Optional[bool] = None,
    if_exists: Literal["skip", "overwrite", "backup", "error"] = "error",
    verbose: bool = True,
    outputs: Literal["created_modified", "all", "tags", "named"] = "tags",
    outputs_tags: Optional[list[str]] = ["level2"],
    outputs_names: Optional[list[str]] = None,
    **kwargs,
) -> Path:
    """
    Polymer: main function at file level

    Arguments:
        level1 is either a Path or a xr.Dataset (read with the eoread library)
        roi: definition of the region of interest. A dictionary such as
             {'x': slice(xmin, xmax, xstep), # or [xmin, xmax, xstep]
              'y': slice(ymin, ymax, ystep)}
        chunks: chunking configuration to pass to the Level1 constructor, when
                `level1` is a path (a dataset is used with its own chunks).
                Example: {'y': 200, 'x': 200}. Each chunk is a polymer block.
                None (default): reader default
        level1_kwargs: additional arguments to the Level1 constructor, when
                `level1` is a path.
                Example, per-band viewing geometry for MSI: {'angle_band': 'all'}
        file_out (Path, optional): path to the output file. If not provided, use the
            two next arguments to determine the output file.
        ext (str): output filename extension
        dir_out (Path, optional): path to the output directory
        multiprocessing: dask execution mode
            - 0: single-threaded, synchronous execution (default)
            - -1: dask threaded scheduler, with one thread per CPU core
            - N (int > 0): dask threaded scheduler, with N threads
            The polymer solver releases the GIL, so that threads run in
            parallel in a single process (no data transfers between workers,
            auxiliary data read once).
        split_bands (bool, optional): whether to split the output spectral bands
            into individual variables. Example: rho_w -> [rho_w_412, rho_w_443, ...]
            None (default): sensor default (params.split_bands), which is
            False for hyperspectral sensors and True otherwise.
        output_datasets: list of datasets to write to the output product.
            In case of empty list, print all available datasets and exit.
        if_exists: how to deal with existing output file
            ["skip", "overwrite", "backup", "error"]

    Returns:
        The path to the output product.
    """
    t0 = datetime.now()
    attrs = {}
    if isinstance(level1, (Path, str)):
        attrs["l1_filename"] = str(level1)
        kw = {"chunks": chunks} if chunks is not None else {}
        ds = read_level1(Path(level1), **kw, **(level1_kwargs or {}))
        basename = Path(level1).name
    elif isinstance(level1, xr.Dataset):
        ds = level1
        basename : str = ds.attrs['product_name']
    else:
        raise TypeError('Error in level1 dtype')

    if file_out is None:
        # determine file_out from dir_out and ext
        assert dir_out is not None
        file_out = Path(dir_out) / (basename + ext)
    assert file_out is not None
    
    if (roi is not None):
        ds = ds.isel({k: (v if isinstance(v, slice)
                      else slice(*v))
                      for k, v in roi.items()})

    if split_bands is not None:
        # override the sensor default (Params.split_bands)
        kwargs["split_bands"] = split_bands

    # Run polymer main function
    ds = run_polymer_dataset(
        ds,
        outputs=outputs,
        outputs_tags=outputs_tags,
        outputs_names=outputs_names,
        **kwargs,
    )

    # params are stored in the dataset attributes (see init)
    if ds.attrs["split_bands"]:
        ds = split(ds, 'bands')

    attrs["l2_filename"] = str(file_out)
    attrs["l2_format"] = "NETCDF4"
    attrs["history"] = (f"{ds.attrs['date_created']}: "
                        f"{shlex.join([Path(sys.argv[0]).name] + sys.argv[1:])}")
    # Private attributes (starting with "_") are used internally, and not
    # written to the output product
    ds.attrs = {k: v for k, v in {**ds.attrs, **attrs}.items()
                if not k.startswith('_')}

    if not isinstance(multiprocessing, int):
        raise TypeError('multiprocessing should be an int '
                        '(0: sync, -1: one thread per core, N: N threads)')
    if multiprocessing == 0:
        scheduler, num_workers = "sync", None
    elif multiprocessing == -1:
        scheduler, num_workers = "threads", os.cpu_count()
    else:
        scheduler, num_workers = "threads", multiprocessing

    if (if_exists == "skip") and Path(file_out).exists():
        # the existing output file is left untouched
        return Path(file_out)

    with dask_config.set(scheduler=scheduler, num_workers=num_workers):
        to_netcdf(ds, filename=Path(file_out), if_exists=if_exists,
                  verbose=verbose)

    # The processing duration is known once the file is written: append it
    import h5netcdf
    with h5netcdf.File(file_out, "a") as f:
        f.attrs["processing_duration"] = str(datetime.now() - t0)
    
    return Path(file_out)


def band_labels(ds: xr.Dataset, params) -> list | None:
    """
    Polymer identifiers of the Level1 bands (nominal wavelengths in nm), in the
    order of `ds.bands`, or None to keep the Level1 band labels

    - `params.bands_l1` is a list: the nominal wavelengths of the sensor bands,
      assigned to the Level1 bands in the order of their central wavelength
      (the order of the bands in the Level1 is not assumed)
    - `params.bands_l1` is a function of the Level1 dataset: it returns the
      identifiers in the order of `ds.bands`
    - `params.bands_l1` is not defined: the Level1 labels are kept if they are
      wavelengths, otherwise (e.g. "B1") the integer part of the central
      wavelengths is used

    The identifiers are checked against the central wavelengths of the Level1
    (`cwav`), when available.
    """
    bands_l1 = getattr(params, 'bands_l1', None)
    has_cwav = ('cwav' in ds) and (ds.cwav.dims == ('bands',))

    def is_number(x) -> bool:
        try:
            float(str(x))
            return True
        except ValueError:
            return False

    if bands_l1 is None:
        if all(is_number(b) for b in ds.bands.values):
            return None
        assert has_cwav, 'Non-numeric Level1 band labels and no cwav: please define bands_l1'
        return [int(c) for c in ds.cwav.values]

    if callable(bands_l1):
        labels = list(bands_l1(ds))
        by_rank = False
    else:
        labels = list(bands_l1)
        by_rank = True
    assert len(labels) == len(ds.bands), \
        f'bands_l1 has {len(labels)} bands, the Level1 has {len(ds.bands)}'

    if has_cwav:
        cwav = ds.cwav.values.astype('float64')
        if by_rank:
            order_ds = np.argsort(cwav, kind='stable')
            order_l1 = np.argsort(np.array(labels, dtype='float64'), kind='stable')
            ranked = np.empty(len(labels), dtype=object)
            ranked[order_ds] = np.array(labels, dtype=object)[order_l1]
            labels = ranked.tolist()
        diff = np.abs(np.array(labels, dtype='float64') - cwav)
        tol = np.maximum(15., 0.02*cwav)
        if (diff > tol).any():
            bad = [(str(b), lab, round(float(c), 1))
                   for b, lab, c, d, t in zip(ds.bands.values, labels, cwav, diff, tol)
                   if d > t]
            raise ValueError('Band identifiers inconsistent with the central '
                             f'wavelengths of the Level1 (band, id, cwav): {bad}')
    return labels


def init(
    ds: xr.Dataset, srf: xr.Dataset | None, params
) -> tuple[xr.Dataset, xr.Dataset | None]:
    """
    Initialize dataset `ds` for use with Polymer
    (in place)
    
    Returns:
        Tuple of (ds, srf) with bands renamed if bands_l1 is defined.
    """
    # Rename the bands with the polymer band identifiers (see band_labels)
    labels = band_labels(ds, params)
    if labels is not None:
        setattr(params, 'bands_l1', labels)
        old = list(ds.bands.values)
        ds = ds.assign_coords(bands=labels)
        if srf is not None:
            # the srf bands are named after the Level1 bands (get_SRF with
            # rename_method="bands")
            mapping = dict(zip(old, labels))
            srf = rename(srf, [mapping[b] for b in srf if b != "id"])
    if 'bands_group' in ds.coords:
        ds = ds.drop_vars('bands_group')

    # Central wavelength
    if ('cwav' not in ds) or params.cwav_from_srf:
        assert srf is not None
        ds['cwav'] = xr.DataArray(
            list(integrate_srf(srf, lambda x: x).values()),
            dims=['bands'],
            ).astype('float32')
    if ds.cwav.dtype == 'float64':
        ds['cwav'] = ds.cwav.astype('float32')
    
    # initialize bands_corr, bands_oc, bands_rw if they are defined from a callable
    if not isinstance(params.bands_corr, list):
        assert not isinstance(params.bands_oc, list)
        assert not isinstance(params.bands_rw, list)
        # as a list of python scalars, so that the attributes written to the
        # output file read [412, ...] instead of [np.int64(412), ...]
        bands_level1 = ds.bands.values.tolist()
        bands_rw = params.bands_rw(bands_level1)
        setattr(params, "bands_rw", bands_rw)
        setattr(params, "bands_corr", params.bands_corr(bands_rw))
        setattr(params, "bands_oc", params.bands_oc(bands_rw))

        # make sure there are no duplicates in bands_rw
        assert len(bands_rw) == len(set(bands_rw))
    
    # Store the params in the object attributes, to be written in the output
    # file: the values that can not be written to netcdf (lists, dicts,
    # None...) are stored as strings, as in polymer v4
    ds.attrs.update({
        k: (v if isinstance(v, (str, bool, int, float, np.number, np.ndarray))
            else str(v))
        for k, v in params.items()
    })

    return ds, srf


def compat(ds: xr.Dataset) -> xr.Dataset:
    '''
    Compatibility of new eoread inputs with current implementation.
    This compatibility function may be removed eventually.

    '''
    # (bands_group is used in init to identify the bands, then dropped)

    # cwav is a coordinate of the band variables in some eoread v2 readers:
    # make it a variable, as it may be replaced (params.cwav, cwav_from_srf),
    # which would otherwise leave conflicting values on the band variables
    if 'cwav' in ds.coords:
        ds = ds.reset_coords('cwav')

    for varname in ds:
        if ds[varname].dtype == 'float64':
            ds[varname] = ds[varname].astype('float32')
    
    if ds.sensor in ['OLCI', 'MERIS']:
        # Consider moving global "Central wavelength" to attributes
        if 'wav' in ds:
            if 'cwav' in ds:
                ds = ds.drop_vars('cwav')
            ds = ds.rename(wav = 'cwav')

    assert 'wav' not in ds
        
    return ds


def run_polymer_dataset(
    ds: xr.Dataset,
    *,
    outputs: Literal["created_modified", "all", "tags", "named"] = "created_modified",
    outputs_tags: Optional[list[str]] = None,
    outputs_names: Optional[list[str]] = None,
    **kwargs,
) -> xr.Dataset:
    """
    Polymer: main function at dataset level

    Arguments:
        ds: Input Level-1 dataset.
        outputs ({"created_modified", "all", "tags", "named"}):
            How to select output variables for the CompoundProcessor.
            - "created_modified": variables created or modified by the processors
            - "all": all variables (created, modified, and input)
            - "tags": variables with tags matching outputs_tags
            - "named": variables with names matching outputs_names
        outputs_tags: list of tags to filter output variables when outputs="tags".
            Available tags:
            - "level2": latitude, longitude, flags, rho_w, Rnir, Rgli, SPM
            - "ancillary": total_column_ozone, altitude, horizontal_wind, sea_level_pressure
            - "geometry": raa, sza, vza
            - "debug": cwav, Rtoa, rho_gc, rho_r, rho_rg, t_d, rho_rc,
                       logchl, logfb, niter, Ratm, Rwmod, eps,
                       total_column_ozone, altitude, horizontal_wind, sea_level_pressure
        outputs_names: list of variable names to include when outputs="named".
        **kwargs: additional arguments passed to Params.

    Returns:
        The processed dataset with Level-2 products.
    """
    ds = compat(ds)

    sensor = getattr(ds, 'sensor', None)
    platform = getattr(ds, 'platform', None)
    params = Params(sensor, platform=platform, **kwargs)

    if ("srf_getter" in params.asdict()) or ("cwav" not in ds):
        # SRF from params, otherwise from the dataset (its `_srf_getter`
        # attribute, or its platform and sensor)
        srf = get_SRF(ds, **params.asdict(), rename_method="bands")
    else:
        # no SRF: the central wavelengths `cwav` are used
        srf = None

    ds, srf = init(ds, srf, params)

    # SRF to integrate the solar irradiance, if the Level1 provides neither
    # Rtoa nor F0
    srf_F0 = srf
    if ('Rtoa' not in ds) and ('F0' not in ds) and (srf_F0 is None):
        if 'fwhm' in ds:
            srf_F0 = get_SRF_gaussian(ds.cwav, ds.fwhm)
        else:
            srf_F0 = get_SRF(ds, **params.asdict(), rename_method="bands")

    # Bands selection (in ds and srf)
    ds = ds.sel(bands=params.bands_read()).chunk(bands=-1)
    if srf is not None:
        srf = srf[params.bands_read()]
    if srf_F0 is not None:
        srf_F0 = srf_F0[params.bands_read()]

    if params.cwav is not None:
        # central wavelengths provided in params (override the Level1 ones)
        missing = [b for b in ds.bands.values if b not in params.cwav]
        if missing:
            raise ValueError(f'params.cwav is not provided for bands {missing}')
        ds['cwav'] = xr.DataArray(
            [params.cwav[b] for b in ds.bands.values],
            dims=['bands'],
            ).astype('float32')

    #
    # Build list of processors
    #
    processors = []

    # Geometry variable initialization
    # The view angles vza and vaa may have a `bands` dimension (per-band
    # viewing geometry, e.g. MSI read with angle_band='all'): it is then used
    # in all processing steps, except in the water model of the Polymer solver
    # which uses the geometry of the first band.
    processors.append(InitGeometry(ds, calc_air_mass=True, calc_scat_angle=True))

    # TOA reflectance (if not provided by the Level1), from F0 if provided by
    # the Level1, otherwise from the solar irradiance integrated over srf_F0
    processors.append(Init_rho_toa(ds, srf_F0))
    
    # Flags initialization
    processors.append(
        FlagsInit(
            flags={
                GenericFlags.LAND: 1 << 0,
                GenericFlags.L1_INVALID: 1 << 2,
            },
            dtype="uint16",
            flag_reader=ds.attrs["_flag_reader"],
            flag_reader_kwargs=ds.attrs.get("_flag_reader_kwargs", {}),
            strict=False,
        )
    )
    
    # Set ancillary data: altitude
    if params.dem is not None:
        processors.append(DEM(ds, source=params.dem))
    else:
        assert "altitude" in ds

    # Andillary data: meteo/ozone
    if params.ancillary is not None:
        processors.append(ApplyAncillary(ds, params.ancillary))
    
    # Vicarious calibration
    processors.append(ApplyCalib(ds, 'Rtoa', params.calib))
    
    # Uncertainties initialization
    processors.append(InitUncertainties(ds, params))
    
    # Land mask
    if params.gsw_agg is not None:
        processors.append(GSWLandMask(l1=ds, agg=params.gsw_agg))
    
    # Gaseous correction
    processors.append(
        Gaseous_correction(ds, srf, input_var="Rtoa", **dict(params.items()))
    )
    
    # As in v4, the cloud mask is applied on the reflectance corrected for
    # Rayleigh scattering only (sun glint included) in the NIR band, and the
    # Rayleigh correction is then applied in all bands to the remaining pixels
    # (params.odr: Rayleigh optical depths at 1013 hPa, as in v4)
    processors.append(
        CalcRnir(params.band_cloudmask, srf, params.odr, params.BITMASK_INVALID,
                 params.rod_version)
    )

    # Cloud mask
    processors.append(
        Cloud_mask(
            cm_input_var="Rnir",
            cm_band_nir=None,
            cm_flag_value=L2FLAGS["CLOUD_BASE"],
            cm_flag_name="CLOUD_BASE",
            cm_thres_Rcloud=params.thres_Rcloud,
            cm_thres_Rcloud_std=params.thres_Rcloud_std,
            bitmask_invalid=params.BITMASK_INVALID,
        )
    )

    # Rayleigh correction
    processors.append(
        RayleighCorrectionROD(
            srf=srf,
            odr=params.odr,
            odr_pressure=1013.,
            rod_version=params.rod_version,
            bitmask_invalid=params.BITMASK_INVALID,
        )
    )

    # Rename RayleighCorrection output to Polymer naming conventions
    processors.append(RenameRayleigh())

    # Sun glint calculation
    processors.append(CalcSunGlint())

    # Polymer solver — pass class + kwargs so each worker process can
    # reconstruct its own fresh Cython instances.
    processors.append(
        PolymerSolver(
            watermodel_cls=ParkRuddick,
            watermodel_kwargs={
                "directory": params.dir_common,
                "bbopt": params.bbopt,
                "min_abs": params.min_abs,
                "absorption": params.absorption,
            },
            params=params,
        )
    )

    # Tag Level-2 output variables for selection
    processors.append(TagOutputs(params))

    # Apply all processors to the input dataset (lazily)
    compound = CompoundProcessor(
        processors,
        outputs=outputs,
        outputs_tags=outputs_tags,
        outputs_names=outputs_names,
    )
    res = compound.map_blocks(ds)

    # Processing environment (versions, date)
    res.attrs.update(provenance_attrs())

    return res


def normalize_water_reflectance(
    ds: xr.Dataset,
    *,
    wind_speed: float = 5.0,
    sza0: float = 0.0,
    vza0: float = 0.0,
    raa0: float = 0.0,
    **kwargs,
) -> xr.Dataset:
    """
    Normalize water-leaving reflectance spectra using PolymerSolver.

    This function wraps PolymerSolver with atm_model='none', meaning no atmospheric
    correction is performed. The input water reflectance spectrum should be provided
    as "Rprime" in the input dataset.
    The solver will fit the water model parameters and return the normalized rho_w.

    Arguments:
        ds: xarray Dataset with at least these variables:
            - Rprime (y, x, bands): input water reflectance
            - wav (bands): wavelengths in nm
            - sza (y, x): solar zenith angle in degrees
            - vza (y, x): viewer zenith angle in degrees
            - raa (y, x): relative azimuth angle in degrees
            - horizontal_wind (y, x): wind speed in m/s (optional, defaults to wind_speed)
        wind_speed: default wind speed in m/s if horizontal_wind is not in ds
        sza0: solar zenith angle for geometry normalization (degrees, default 0.0)
        vza0: viewer zenith angle for geometry normalization (degrees, default 0.0)
        raa0: relative azimuth angle for geometry normalization (degrees, default 0.0)

    Returns:
        The input dataset augmented with rho_w, logchl, logfb and updated flags.
    """
    bands = ds.bands.values.tolist()

    params = Params(
        sensor='default',
        atm_model='none',
        bands_corr=bands,
        bands_oc=bands,
        bands_rw=bands,
        sza0=sza0,
        vza0=vza0,
        raa0=raa0,
        **kwargs,
    )
    params.finalize()

    # Create dummy variables needed by PolymerSolver
    if 'cwav' not in ds:
        ds = ds.assign(cwav=ds.wav)
    if 'Rprime_noglint' not in ds:
        ds = ds.assign(Rprime_noglint=ds.Rprime)
    if 'rho_r' not in ds:
        ds = ds.assign(rho_r=xr.zeros_like(ds.Rprime))
    if 'Tmol' not in ds:
        ds = ds.assign(Tmol=xr.ones_like(ds.Rprime))
    if 'Rgli' not in ds:
        ds = ds.assign(Rgli=xr.zeros_like(ds.sza))
    if 'Rnir' not in ds:
        ds = ds.assign(Rnir=ds.Rprime.isel(bands=-1))
    if 'horizontal_wind' not in ds:
        ds = ds.assign(horizontal_wind=xr.full_like(ds.sza, float(wind_speed)))
    if 'mus' not in ds:
        ds = ds.assign(mus=np.cos(np.radians(ds.sza)).astype('float32'))
    if 'muv' not in ds:
        ds = ds.assign(muv=np.cos(np.radians(ds.vza)).astype('float32'))
    if 'flags' not in ds:
        ds = ds.assign(flags=xr.zeros_like(ds.sza, dtype='uint16'))

    solver = PolymerSolver(
        watermodel_cls=ParkRuddick,
        watermodel_kwargs={'directory': params.dir_common},
        params=params,
    )
    solver.process_block(ds)

    return ds


class RayleighCorrectionROD(RayleighCorrection):
    """
    eotools RayleighCorrection, with the Rayleigh optical depth of polymer v4
    if rod_version=4 (see Params.rod_version), when it is calculated from the
    central wavelengths or the SRF (a custom `odr` is used as is)

    (TODO v5.1: remove, with the default rod_version=5)
    """
    def __init__(self, *args, rod_version: int = 5, **kwargs):
        self.rod_version = rod_version
        super().__init__(*args, **kwargs)

    def process_block(self, block: xr.Dataset):
        # as eotools RayleighCorrection.process_block, with the odr scaled
        # by rod_v4_factor
        odr = calc_odr(
            block, self.srf, odr=self.odr, odr_pressure=self.odr_pressure
        )
        if (self.rod_version == 4) and (self.odr is None):
            odr = odr * rod_v4_factor(z=convert(block["altitude"], "m"))
        block['odr'] = odr.transpose(*block.rho_gc.dims)

        if self.bitmask_invalid >= 0:
            self.interp_valid(block)
        else:
            self.interpolator.process_block(block)

        if self.sun_glint_corr:
            block['rho_rc'] = block['rho_gc'] - block['rho_rg']
        else:
            block['rho_rc'] = block['rho_gc'] - block['rho_r']

        if self.transmittance_corr:
            block['rho_rc'] = block['rho_rc'] / block['t_d']

        for var in ['rho_r', 'rho_rg', 't_d', 'rho_rc']:
            block[var] = block[var].astype(self.dtype)


class CalcRnir(BlockProcessor):
    """
    Reflectance corrected for Rayleigh scattering only (sun glint included) in
    the cloud mask band `Rnir`, for the valid pixels (NaN elsewhere)
    """
    def __init__(self, band_cloudmask: int, srf: xr.Dataset | None,
                 odr: dict | None, bitmask_invalid: int, rod_version: int):
        self.band_cloudmask = band_cloudmask
        if srf is not None:
            srf = srf[[v for v in srf.data_vars if str(v) == str(band_cloudmask)]]
        self.rayleigh = RayleighCorrectionROD(
            srf=srf, odr=odr, odr_pressure=1013., bitmask_invalid=bitmask_invalid,
            rod_version=rod_version)

    def input_vars(self) -> list[Var]:
        return self.rayleigh.input_vars()

    def created_vars(self) -> list[Var]:
        return [Var('Rnir', dtype='float32', dims=('y', 'x'))]

    def process_block(self, block: xr.Dataset) -> None:
        sub = block[list(self.input_vars())].sel(bands=[self.band_cloudmask])
        self.rayleigh.process_block(sub)
        block['Rnir'] = (sub['rho_gc'] - sub['rho_r']).isel(
            bands=0, drop=True).astype('float32')


class RenameRayleigh(BlockProcessor):
    """
    Rename RayleighCorrection output variables to Polymer naming conventions.
    
    Maps:
        - rho_rc (Rayleigh + glint corrected) -> Rprime
        - rho_gc - rho_r (Rayleigh only corrected) -> Rprime_noglint
        - t_d (total transmittance) -> Tmol
    """
    def input_vars(self) -> list[Var]:
        return [
            Var('rho_rc'),
            Var('rho_gc'),
            Var('rho_r'),
            Var('t_d'),
        ]

    def created_vars(self) -> list[Var]:
        return [
            Var('Rprime', dtype='float32', dims_like='rho_rc'),
            Var('Rprime_noglint', dtype='float32', dims_like='rho_gc'),
            Var('Tmol', dtype='float32', dims_like='t_d'),
        ]

    def process_block(self, block: xr.Dataset) -> None:
        block['Rprime'] = block['rho_rc'].astype('float32')
        block['Rprime_noglint'] = (block['rho_gc'] - block['rho_r']).astype('float32')
        block['Tmol'] = block['t_d'].astype('float32')


class TagOutputs(BlockProcessor):
    """
    Tag Level-2 output variables for selection.

    Declares a fixed set of variables with tags=["level2"] so they can be
    selected using outputs="tags" and outputs_tags=["level2"] in CompoundProcessor.

    Tagged variables are: latitude, longitude, flags, rho_w.

    Variables are declared via modified_vars, which merges with created_vars
    from other processors through CompoundProcessor's merge logic.
    """
    def __init__(self, params):
        self.tags = {
            "latitude": ["level2"],
            "longitude": ["level2"],
            "flags": ["level2"],
            "rho_w": ["level2"],
            "total_column_ozone": ["ancillary", "debug"],
            "altitude": ["ancillary", "debug"],
            "horizontal_wind": ["ancillary", "debug"],
            "sea_level_pressure": ["ancillary", "debug"],
            "raa": ["geometry"],
            "sza": ["geometry"],
            "vza": ["geometry"],
            "cwav": ["level2", "debug"],
            "Rtoa": ["debug"],
            "rho_gc": ["debug"],
            "rho_r": ["debug"],
            "rho_rg": ["debug"],
            "t_d": ["debug"],
            "rho_rc": ["debug"],
            "Rnir": ["level2"],
            "Rgli": ["level2"],
            "logchl": ["debug"],
            "logfb": ["debug"],
            "SPM": ["level2"],
            "niter": ["debug"],
            "Ratm": ["debug"],
            "Rwmod": ["debug"],
            "eps": ["debug"],
        }
        if params.uncertainties:
            self.tags["rho_w_unc"] = ["level2"]
            self.tags["Rtoa_var"] = ["debug"]

    def modified_vars(self) -> list[Var]:
        return [Var(varname, tags=self.tags[varname]) for varname in self.tags]

    def process_block(self, block: xr.Dataset) -> None:
        pass


class ApplyCalib(BlockProcessor):
    """
    Apply calibration coefficients to a variable (in place).
    """
    def __init__(self, ds: xr.Dataset, varname: str, calib: dict|None):
        self.varname = varname
        self.calib = calib
        self.activate = calib is not None
        if self.activate and calib is not None:
            self.coeff = xr.DataArray(
                [calib[x] for x in ds.bands.data],
                dims=['bands'],
                coords={'bands': ds.bands.data},
            ).astype('float32')

    def modified_vars(self) -> list[Var]:
        if self.activate:
            return [Var(self.varname)]
        return []

    def process_block(self, block: xr.Dataset) -> None:
        coeff = self.coeff.sel(bands=block[self.varname].bands)
        block[self.varname] = block[self.varname] * coeff

