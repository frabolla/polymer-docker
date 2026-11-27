
  POLYMER
  =======

  ATMOSPHERIC CORRECTION OF SUN-GLINT
  CONTAMINATED OCEAN COLOUR OBSERVATIONS

  François Steinmetz  
  Pierre-Yves Deschamps  
  Didier Ramon  
  [HYGEOS](www.hygeos.com)

--------------------------------------------------


This is the python/cython implementation of the Polymer atmospheric correction
algorithm.
http://www.opticsinfobase.org/oe/abstract.cfm?uri=oe-19-10-9783

Polymer v5 is a full rewrite of the processing framework (input, output and data
structure management) around the Polymer atmospheric correction:

- The internal data structure is based on xarray and dask, which facilitates modularity,
  blockwise processing and parallel processing.
- The Polymer code base, besides this repository which contains the main Polymer
  atmospheric correction code, is split into several packages:
  - [eoread](https://github.com/hygeos/eoread): Level1 product readers and ancillary data
  - [eotools](https://github.com/hygeos/eotools): atmospheric correction modules, such as
    Rayleigh correction, correction for gaseous absorption, spectral response functions...
  - [hygeos-core](https://github.com/hygeos/core): low level utilities (blockwise
    processing, environment, downloads, file output...)

The previous processing chain (Polymer v4) is still available in the `polymer.v4`
subpackage, see [section 4](#4-polymer-v4).


## 1. Installation

### 1.1 Python environment

Polymer is written in python. It requires the installation of a python environment with the
required dependencies.

#### 1.1.1 From conda-forge

The released versions of Polymer are available on [conda-forge](https://anaconda.org/conda-forge/polymer)
(Linux, macOS, Windows), as a compiled package with its dependencies:
```
conda install -c conda-forge polymer
```
or, in a [pixi](https://pixi.sh/) project:
```
pixi add polymer
```

In this case, the compilation (section 1.3) is not necessary.

#### 1.1.2 From the source code, with pixi (recommended for development)

A python environment for Polymer can be installed with the [pixi](https://pixi.sh/) package
manager.

In the Polymer directory, run the following command to install and activate the environment:
```
pixi shell
```

Polymer itself is installed in this environment in editable mode: the Cython modules are
compiled during the installation, and recompiled when Polymer is imported after a
modification (the compilation of section 1.3 is not necessary).

Note: after Polymer update, pixi automatically updates the environment.

Development versions of the HYGEOS packages (hygeos-core, eoread, eotools) can be used
instead of the released versions, by adding them as editable dependencies in the
`[tool.pixi.pypi-dependencies]` table of the `pyproject.toml` file, for example:
```
eoread = { path = "../eoread", editable = true }
```

#### 1.1.3 From the source code, with conda

A conda environment can be created with the main Polymer dependencies from conda-forge, then
Polymer is installed from the source code, in editable mode, with the HYGEOS packages
(hygeos-core, eoread, eotools, luts) from PyPI. The Cython modules are compiled during the
installation, so that the compilation of section 1.3 is not necessary:
```
conda create -n polymer -c conda-forge python=3.13 pip cython meson-python ninja compilers \
    numpy scipy "pandas<3" xarray dask h5py h5netcdf netcdf4 pyhdf numba
conda activate polymer
pip install --no-build-isolation -e .
```

Optional dependencies, to be added to the `conda create` command (before installing Polymer
with pip): `cdsapi` (ERA5 ancillary data), and for Polymer v4: `gdal`, `glymur`, `pyproj`,
`pyepr`.

### 1.2 Auxiliary data

Polymer and its dependencies store their data files (look-up tables, spectral response
functions, absorption spectra, ancillary meteorological data...) in a data directory,
given by the environment variable `$DIR_DATA`. Static data files are stored in
`$DIR_DATA/static`, and ancillary data in `$DIR_DATA/ancillary`.

`$DIR_DATA` defaults to `data` in the current working directory: it is therefore
recommended to define it, so that the data files are shared across all your working
directories. This variable can be defined in your `.bashrc`:

```
export DIR_DATA=/path/to/data/
```

or in a `.env` file, located in the directory where Polymer is run, or in any of its
parent directories (for example in your home directory):

```
DIR_DATA=/path/to/data/
```

The data files are downloaded on the fly when first needed, and the directories are
created if necessary. This includes the Polymer auxiliary data (about 100 MB, downloaded
from https://download.hygeos.com/POLYMER/auxdata/ to `$DIR_DATA/static`); together with
the data files of eoread and eotools, the first run downloads about 300 MB.

These files can also be downloaded beforehand (for example, before processing on a
machine without internet access) with the following command, which also downloads the
files required by Polymer v4:
```
python -m polymer.get_auxdata
```
(or `make auxdata` in the Polymer repository).

These locations can be further customized with the following variables:
- `$DIR_STATIC` and `$DIR_ANCILLARY` (used by Polymer, eoread and eotools), defaulting to
  `$DIR_DATA/static` and `$DIR_DATA/ancillary`
- `$DIR_POLYMER_AUXDATA` and `$DIR_POLYMER_ANCILLARY` (used by Polymer only), defaulting
  to `$DIR_STATIC` and `$DIR_ANCILLARY`


### 1.3 Compilation

The pyx files are cython files which need to be converted to C, then compiled. This is done
automatically when Polymer is installed (sections 1.1.2 and 1.1.3). Otherwise, a makefile is
provided, so just type:
```
$ make
```

NOTE: the command `make all` will download the auxiliary files and proceed to the compilation.


## 2. Usage

### 2.1 Command line interface

The `polymer` command (or the script `polymer_cli.py` in the Polymer repository)
processes a Level1 product:
```
polymer <level1> <level2.nc>
polymer <level1> -o <output_directory>
```

Where `<level1>` is a Level1 file or directory for any of the supported sensors,
and `<level2.nc>` is the output file to be generated. With `-o`, the output file is
written to the output directory and named after the Level1 product.

Note: the NASA Level1C products (MODIS, SeaWiFS, VIIRS) can not be processed with the
command line interface: please use the python interface (see 2.4).

Additional options, for example:
- `-j -1`: one thread per CPU core (`-j N`: N threads)
- `--roi y=0:500,x=0:500`: region of interest, in pixels
- `-p key=value`: processing parameter (see `polymer.params.Params`), the value being a
  python literal; can be repeated

```
polymer <level1> -o <output_directory> -j -1 --roi y=0:500,x=0:500 \
    -p thres_Rcloud=0.1 -p "bands_rw=[412, 443, 490]"
```

See `polymer -h` for more help.


### 2.2 Python interface

More options are available by running polymer directly from your own python script,
with the function `run_polymer`:

```python
from polymer.main import run_polymer

run_polymer(
    'S3B_OL_1_EFR____[...].SEN3',
    dir_out='/path/to/output_directory/',
    multiprocessing=-1,
    roi={'y': slice(0, 500), 'x': slice(0, 500)},
    # other processing parameters, see polymer.params.Params
)
```

The main arguments of `run_polymer` are:
- `level1`: path to the Level1 product, or an `xarray.Dataset` read with eoread
- `file_out`, or `dir_out` and `ext`: output file, or output directory and extension
- `roi`: region of interest (dictionary of slices in the `x` and `y` dimensions)
- `chunks`: size of the processing blocks
- `level1_kwargs`: additional arguments to the Level1 reader
- `multiprocessing`: 0 for single-threaded processing (default), -1 for one thread per
  CPU core, or N > 0 for N threads. The dask threaded scheduler is used, as the Polymer
  solver releases the GIL.
- `split_bands`: whether to write the spectral variables as one variable per band
  (`rho_w_443`...) or as 3D variables (`rho_w`). The default depends on the sensor (one
  variable per band, except for the hyperspectral sensors).
- `outputs`, `outputs_tags` and `outputs_names`: selection of the output variables
- `if_exists`: what to do if the output file exists (`skip`, `overwrite`, `backup` or
  `error`)
- other keyword arguments are processing parameters (see `polymer.params.Params`)

Please refer to the docstring of `run_polymer` for more details, and to `example.py` for
more examples.

The Level1 product can also be read and processed as an `xarray.Dataset`, with the function
`run_polymer_dataset`:
```python
from polymer.main import read_level1, run_polymer_dataset

l1 = read_level1('S3B_OL_1_EFR____[...].SEN3')
l2 = run_polymer_dataset(l1)
```

Note: Polymer relies on numpy, which can also use parallel processing, and results in a
moderate usage of multiple cores. To deactivate numpy multiprocessing, you can pass the
environment variable `OMP_NUM_THREADS=1` (or use the
[threadpoolctl](https://github.com/joblib/threadpoolctl) library).


### 2.3 Ancillary data

Polymer uses the following ancillary data: ozone total column, wind speed, surface
pressure. By default:
- MERIS and OLCI: the meteorological data embedded in the Level1 product are used
- other sensors: NASA ancillary data are downloaded on the fly
  (`eoread.ancillary.nasa.Ancillary_NASA`)

The credentials for accessing NASA ancillary data should be provided in your ~/.netrc file:
```
cd ~
touch .netrc
echo "machine urs.earthdata.nasa.gov login uid_goes_here password password_goes_here" > .netrc
chmod 0600 .netrc
```

More information here: https://urs.earthdata.nasa.gov/documentation/for_users/data_access/curl_and_wget

The ancillary data provider can be set with the `ancillary` parameter, for example to use
ECMWF's [ERA5](https://www.ecmwf.int/en/forecasts/datasets/reanalysis-datasets/era5)
reanalysis (this requires the `cdsapi` module and a
[CDS API key](https://cds.climate.copernicus.eu/how-to-api)):

```python
from eoread.ancillary.era5 import ERA5
from polymer.main import run_polymer

run_polymer(<level1>, dir_out=<output_directory>, ancillary=ERA5())
```

For more information about the optional parameters, please look at the docstrings of
`Ancillary_NASA` and `ERA5`.


### 2.4 Input data

The Level1 products are read with the eoread library: the reader is selected
automatically from the product name (`polymer.main.read_level1`).

The NASA Level1C products (MODIS, SeaWiFS, VIIRS, see 2.5) are read with the eoread reader
`Level1_NASA`, and passed to `run_polymer` as a dataset. They do not include the
altitude, which must be provided by a DEM:
```python
from eoread.readers.nasa import Level1_NASA
from polymer.main import run_polymer

run_polymer(Level1_NASA('A2008106124500.L1C'), dir_out=<output_directory>,
            dem='copernicus')
```

Supported sensors:

| Sensor                     | Level1 input                     | v5  | v4  |
| -------------------------- | -------------------------------- | --- | --- |
| Sentinel-3 OLCI            | Level1 (EFR, ERR) `.SEN3`        | X   | X   |
| ENVISAT MERIS              | Level1 (N1, or SAFE `.SEN3`)     | X   | X   |
| Sentinel-2 MSI             | Level1C `.SAFE`                  | X   | X   |
| Landsat 8/9 OLI            | Level1 (Collection 2)            | X   | X   |
| MODIS Aqua                 | Level1C (see 2.5)                | X   | X   |
| SeaWiFS                    | Level1C (see 2.5)                | X   | X   |
| VIIRS (SNPP, JPSS-1, JPSS-2) | Level1C (see 2.5)              | X   | X   |
| ISS HICO                   | Level1B                          | X   | X   |
| PRISMA                     | Level1                           | X   | X   |
| PACE OCI                   | Level1B                          | X   |     |
| GCOM-C SGLI                | Level1B                          | X   |     |
| VENµS                      | Level1C                          | X   |     |
| HYPSO HSI                  | Level1C                          | X   |     |
| SeaHawk HawkEye            | Level1A                          | X   |     |

**Match-up databases**: the EUMETSAT OC-DB match-up database files (OLCI) can be processed
with `polymer.mdb.run_polymer_mdb`, see the docstring of the `polymer.mdb` module.


### 2.5 Level 1C files

NASA OBPG L1A and L1B don't include all necessary radiometric corrections.
Thus it is necessary to apply `l2gen` with custom options to write the TOA
reflectances into what we call "Level1C" product.

The command line is typically:

```
l2gen ifile=<level1a> ofile=<level1c> gain="1 1 1 1 1 1 1 1" oformat="netcdf4" l2prod="rhot_nnn polcor_nnn sena senz sola solz latitude longitude"
```

See `tools/make_L1C.py`, which is a helper script to generate level 1c products.


### 2.6 Output

The output files are in NetCDF4 format.
They contain the water reflectance `rho_w` (dimensionless, fully-normalized for sun and
sensor at nadir), the flags (`flags`) and other self-explanatory parameters. The
processing parameters and the versions of the main modules are stored as global
attributes.

### 2.7 Flagging

The Polymer flags are the following:

```
---------------------------------------------------------------------------------
| Flag name          | Flag value  | Description                                |
|--------------------|-------------|--------------------------------------------|
| LAND               | 1           | Land mask                                  |
| CLOUD_BASE         | 2           | Polymer's basic cloud mask                 |
| L1_INVALID         | 4           | Invalid level1 pixel                       |
| CLOUD_EDGE         | 8           | ANOMALY_RWMOD_BLUE pixels close to a       |
|                    |             | cloud base ; set by postprocess_olci.py    |
| OUT_OF_BOUNDS      | 16          | Retrieved marine parameters are outside    |
|                    |             | valid bounds                               |
| EXCEPTION          | 32          | A processing error was encountered         |
| THICK_AEROSOL      | 64          | Thick aerosol flag                         |
| HIGH_AIR_MASS      | 128         | Air mass exceeds 5                         |
| EXTERNAL_MASK      | 512         | Pixel was masked using external mask       |
| CASE2              | 1024        | Pixel was processed in "case2" mode        |
| INCONSISTENCY      | 2048        | Inconsistent result was detected           |
|                    |             | (atmospheric reflectance out of bounds     |
| ANOMALY_RWMOD_BLUE | 4096        | Excessive difference was found at 412nm    |
|                    |             | between Rw and Rwmod                       |
| STREAK             | 8192        | Chlorophyll-a streaks ; set by             |
|                    |             | postprocess_olci.py                        |
--------------------------------------------------------------------------------|
```

The recommended flagging of output pixels is the following ('&' represents
the bitwise AND operator; the flags variable is `flags` in v5, `bitmask` in v4):

```
-------------------------------------------------------------------------------
| Sensor   | Recommended flagging          | Notes                            |
|          | (valid pixels)                |                                  |
|----------|-------------------------------|----------------------------------|
| OLCI     | flags & 1023+2048+8192 == 0   | Run postprocess_olci.py first    |
|          |                               | (sets CLOUD_EDGE and STREAK).    |
|          |                               |                                  |
| MSI      | flags & 1023 == 0             |                                  |
|          |                               |                                  |
| MERIS    | flags & 1023 == 0             |                                  |
|          |                               |                                  |
| VIIRS    | flags & 1023+4096 == 0        | Sun glint and bright (cloudy)    |
|          | (see v4/postprocess_viirs.py) | pixels are discarded             |
|          |                               | ANOMALY_RWMOD_BLUE (4096)        |
|          |                               | removes some outliers.           |
|          |                               |                                  |
| SeaWiFS  | flags & 1023+2048 == 0        | The INCONSISTENCY flag           |
|          |                               | cleans up most noisy pixels      |
|          |                               |                                  |
| MODIS    | flags & 1023+4096 == 0        | The ANOMALY_RWMOD_BLUE removes   |
|          | (see v4/postprocess_modis.py) | outliers appearing on MODIS      |
|          |                               | results at high SZA              |
------------------------------------------------------------------------------|
```
Note: additional cloud masking using IdePix (https://github.com/bcdev/snap-idepix) is recommended.


## 3. Licencing information

This software is available under the Polymer licence v2.0, available in the
LICENCE.TXT file.


## 4. Polymer v4

The Polymer v4 processing chain (Level1 readers, block-wise processing and Level2 writers)
is available in the `polymer.v4` subpackage. It is kept for reference and for
comparison, and new developments are made in v5.

Command line interface:
```
python -m polymer.v4.cli <level1> <level2>
```

Python interface:
```python
from polymer.v4.main import run_atm_corr
from polymer.v4.level1 import Level1
from polymer.v4.level2 import Level2

run_atm_corr(
    Level1('MER_RR__1PRACR20050501_092849_000026372036_00480_16566_0000.N1',
           <other optional level1 arguments>),
    Level2('output.nc', <other optional level2 arguments>),
    multiprocessing=-1,
    <optional polymer arguments>,
)
```

In v4:
- The class `Level1` (`polymer.v4.level1`) autodetects the file format and returns the
  appropriate specific Level1 object: `Level1_MERIS`, `Level1_OLCI`, `Level1_MSI`,
  `Level1_OLI`, `Level1_MODIS`, `Level1_SeaWiFS`, `Level1_VIIRS` (in the modules
  `polymer.v4.level1_*`). `Level1_HICO`, `Level1_PRISMA`, `Level1_ASCII` (ascii/CSV input)
  and `Level1_NETCDF` (MERIS, OLCI or MSI products subsetted with SNAP) can be used
  explicitly. The Level1 classes accept the optional arguments `sline`, `eline`, `scol`,
  `ecol` (region of interest) and `ancillary`.
- The ancillary data are provided to the Level1 classes with the `ancillary` argument:
  `polymer.v4.ancillary.Ancillary_NASA` (default for the NASA sensors),
  `polymer.v4.ancillary_era5.Ancillary_ERA5` or `polymer.v4.ancillary_era.Ancillary_ERA`
  (ERA-Interim).
- The output files can be in NetCDF4 (`Level2_NETCDF`) or HDF4 (`Level2_HDF`) format.


## 5. Referencing

When acknowledging the use of Polymer for scientific papers, reports etc please
cite the following reference:

* François Steinmetz, Pierre-Yves Deschamps, and Didier Ramon, "Atmospheric
  correction in presence of sun glint: application to MERIS", Opt. Express 19,
  9783-9800 (2011), http://dx.doi.org/10.1364/OE.19.009783

* François Steinmetz and Didier Ramon "Sentinel-2 MSI and Sentinel-3 OLCI consistent
  ocean colour products using POLYMER", Proc. SPIE 10778, Remote Sensing of the Open
  and Coastal Ocean and Inland Waters, 107780E (30 October 2018); https://doi.org/10.1117/12.2500232
