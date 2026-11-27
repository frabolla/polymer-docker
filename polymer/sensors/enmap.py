"""
EnMAP Level-1B reader (VNIR)

The reader follows the eoread v2 reader contract (`eoread.reader.Reader`): it
returns a lazy dataset with the TOA radiance `Ltoa`, the central wavelengths
`cwav` and `fwhm` (polymer integrates the solar irradiance over gaussian
spectral responses), the geometry and the geographic coordinates. The flags
are decoded on demand (see `Level1B_EnMAP.getflag`).

Only the VNIR detector is read (418-992 nm). The geometry and the geographic
coordinates are approximations (see `init_geometry` and `init_geo_coords`).

References: EnPT (enpt/model/metadata/metadata_sensorgeo.py,
enpt/model/images/images_sensorgeo.py) and AWI's acwater
(https://gitlab.awi.de/phytooptics/acwater)
"""

from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import rioxarray
import xarray as xr
from eoread.flags import GenericFlags
from eoread.reader import Reader
from hygeos_core.geo.naming import names
from hygeos_core.tools import only

# Nominal wavelengths (nm) of the EnMAP VNIR bands, used as polymer band
# identifiers (Params.bands_l1)
bands_enmap = [
    418, 423, 429, 434, 439, 444, 449, 454, 458, 463, 468, 472, 477, 482,
    486, 491, 496, 500, 505, 510, 515, 520, 525, 530, 535, 540, 545, 550,
    555, 560, 566, 571, 576, 582, 587, 593, 599, 604, 610, 616, 622, 628,
    634, 640, 647, 653, 659, 666, 672, 679, 685, 692, 699, 706, 713, 720,
    727, 734, 741, 748, 755, 763, 770, 778, 785, 793, 800, 808, 816, 823,
    831, 839, 847, 855, 863, 871, 879, 887, 895, 903, 911, 919, 927, 935,
    944, 952, 960, 968, 976, 984, 992
]

# Values of the QL_QUALITY_CLASSES layer
QUALITY_CLASS_LAND = 1
QUALITY_CLASS_WATER = 2


class EnMAP_Metadata:
    def __init__(self, level1_enmap: Path, lbl: str):
        """
        Read metadata from EnMAP Level1B xml file

        lbl: 'vnir' or 'swir'

        Check: enpt/model/metadata/metadata_sensorgeo.py
        """
        # metadata file
        path_xml = only(level1_enmap.glob('*-METADATA.XML'))

        # open xml file
        xml = ElementTree.parse(path_xml).getroot()

        def text(tag: str) -> str:
            ele = xml.find(tag)
            assert (ele is not None) and (ele.text is not None), tag
            return ele.text

        def texts(tag: str) -> list[str]:
            return [str(ele.text) for ele in xml.findall(tag)]

        # read some basic information concerning the detector
        self.nrows = int(text(f"product/image/{lbl}/dimension/rows"))
        self.ncols = int(text(f"product/image/{lbl}/dimension/columns"))

        # read the band related information: wavelength, fwhm
        self.nwvl = int(text(f"product/image/{lbl}/channels"))

        bi = "specific/bandCharacterisation/bandID/"
        startband = 0 if lbl == "vnir" else int(text("product/image/vnir/channels"))
        subset = slice(startband, startband + self.nwvl)
        self.gains = np.array([float(x) for x in texts(bi + "GainOfBand")[subset]])
        self.offsets = np.array([float(x) for x in texts(bi + "OffsetOfBand")[subset]])

        # geometry
        # Note: vza may be negative, take its absolute value as in enpt
        self.geom_view_zenith = abs(float(text("specific/acrossOffNadirAngle/center")))
        self.geom_view_azimuth = float(text("specific/sceneAzimuthAngle/center"))
        self.geom_sun_zenith = 90 - float(text("specific/sunElevationAngle/center"))
        self.geom_sun_azimuth = float(text("specific/sunAzimuthAngle/center"))

        # spectral information
        self.wvl_center = np.array([float(x) for x in texts(bi + "wavelengthCenterOfBand")[subset]])
        self.fwhm = np.array([float(x) for x in texts(bi + "FWHMOfBand")[subset]])

        # acquisition time (UTC)
        self.observation_datetime = datetime.fromisoformat(
            text("base/temporalCoverage/startTime")).replace(tzinfo=None)

        # latitude/longitude of the corners
        coords_xy = {
            str(p.findtext("frame")): (
                float(str(p.findtext("longitude"))),
                float(str(p.findtext("latitude"))),
            )
            for p in xml.findall("base/spatialCoverage/boundingPolygon/point")
        }
        coord_tags = ['upper_left', 'upper_right', 'lower_left', 'lower_right']
        self.lon_UL_UR_LL_LR = [coords_xy[ct][0] for ct in coord_tags]
        self.lat_UL_UR_LL_LR = [coords_xy[ct][1] for ct in coord_tags]


def read_Ltoa(ds: xr.Dataset, level1_enmap: Path, meta: EnMAP_Metadata, chunks: dict):
    """
    TOA radiance from the digital numbers: L = DN * GAIN + OFFSET
    (DN = 0 is the fill value, converted to NaN)

    The DLR gains and offsets are provided in W/m2/sr/nm (check DN2TOARadiance
    in enpt/model/images/images_sensorgeo.py)
    """
    file_vnir = only(level1_enmap.glob('*SPECTRAL_IMAGE_VNIR.TIF'))
    dn = rioxarray.open_rasterio(file_vnir, chunks=chunks)
    assert isinstance(dn, xr.DataArray)
    dims = (str(names.bands), str(names.rows), str(names.columns))
    gains = xr.DataArray(meta.gains.astype('float32'), dims=dims[:1])
    offsets = xr.DataArray(meta.offsets.astype('float32'), dims=dims[:1])
    dn = dn.drop_vars(['band', 'x', 'y', 'xc', 'yc', 'spatial_ref'], errors='ignore').rename(band=dims[0])
    radiance = (dn * gains + offsets).where(dn != 0)
    radiance.attrs = {'units': 'W/m^2/sr/nm'}
    ds[str(names.ltoa)] = radiance.transpose(*dims)


def read_quality_layer(level1_enmap: Path, name: str, chunks: dict) -> xr.DataArray:
    """
    2D quality layer `name` (e.g. 'QL_QUALITY_CLASSES')
    """
    path = only(level1_enmap.glob(f'*-{name}.TIF'))
    da = rioxarray.open_rasterio(path, chunks=chunks)
    assert isinstance(da, xr.DataArray)
    return (da.isel(band=0)
            .drop_vars(['band', 'x', 'y', 'xc', 'yc', 'spatial_ref'], errors='ignore')
            .rename(y=str(names.rows), x=str(names.columns)))


def init_geometry(ds: xr.Dataset, meta: EnMAP_Metadata):
    """
    Initialize the geometry (scene center values)
    """
    dims = (str(names.rows), str(names.columns))
    shp = tuple(ds.sizes[d] for d in dims)
    for var, value in [(names.sza, meta.geom_sun_zenith),
                       (names.vza, meta.geom_view_zenith),
                       (names.saa, meta.geom_sun_azimuth),
                       (names.vaa, meta.geom_view_azimuth)]:
        ds[str(var)] = xr.DataArray(
            np.full(shp, value, dtype='float32'), dims=dims)


def interpolate_corners(ul: float, ur: float, ll: float, lr: float, nx: int, ny: int):
    """Compute interpolated field from corner values of a scalar field given at: ul, ur, ll, lr.

    :param nx: final shape (x-axis direction)
    :param ny: final shape (y-axis direction)
    """
    # FIXME this method must later be replaced by the geolayer provided by the ground segment
    #       => a linear interpolation between the EnMAP corner coordinates is NOT sufficient for modelling the
    #          geometry of VNIR and SWIR
    #       - especially at off-nadir acquisitions and with some terrain present, a linear interpolation leads
    #         to large deviations (> 180 m y-coordinate offset for the EnPT test dataset)

    # TODO ensure that lons/lats represent UL coordinates not pixel coordinate centers (as given by Karl / DLR(?))

    corner_coords = np.array([[ul, ur],
                              [ll, lr]])
    rowpos, colpos = [0, 1], [0, 1]

    from scipy.interpolate import RegularGridInterpolator
    rgi = RegularGridInterpolator([rowpos, colpos], corner_coords, method='linear')
    out_rows_grid, out_cols_grid = np.meshgrid(np.linspace(0, 1, ny),
                                               np.linspace(0, 1, nx),
                                               indexing='ij')

    return rgi(np.dstack([out_rows_grid, out_cols_grid]))


def init_geo_coords(ds: xr.Dataset, meta: EnMAP_Metadata):
    """
    Initialize the geographic coordinates (linear interpolation of the corners)
    """
    dims = (str(names.rows), str(names.columns))
    for var, corners in [(names.lat, meta.lat_UL_UR_LL_LR),
                         (names.lon, meta.lon_UL_UR_LL_LR)]:
        ds[str(var)] = xr.DataArray(
            interpolate_corners(*corners, meta.ncols, meta.nrows).astype('float32'),
            dims=dims)


class Level1B_EnMAP(Reader):
    """
    EnMAP Level-1B product (DLR), VNIR detector

    Bands are labelled by position (B001...), with their central wavelengths in
    `cwav` and their FWHM in `fwhm`.

    Flags (see `getflag`): LAND = land in QL_QUALITY_CLASSES, CLOUD = cloud in
    QL_QUALITY_CLOUD, L1_INVALID = no radiance in at least one band (fill
    value).
    QL_PIXELMASK_VNIR (per-band defective pixels) is not used: it flags about
    half of the pixels of the sample products.
    """

    sensor = 'ENMAP'
    level = 'L1B'
    chunks_default = 500
    payload_var = str(names.ltoa)
    flags = True

    def read(self, path: Path) -> xr.Dataset:
        path = Path(path)
        assert path.is_dir(), f'{path} is not a directory'
        meta = EnMAP_Metadata(path, 'vnir')
        assert meta.nwvl == len(bands_enmap)
        assert (np.abs(np.array(bands_enmap) - meta.wvl_center) < 2.).all()

        chunks = {'band': -1,
                  'y': self.chunks[str(names.rows)],
                  'x': self.chunks[str(names.columns)]}
        chunks2d = {'band': 1, 'y': chunks['y'], 'x': chunks['x']}

        ds = xr.Dataset()
        read_Ltoa(ds, path, meta, chunks)
        ds['quality_classes'] = read_quality_layer(path, 'QL_QUALITY_CLASSES', chunks2d)
        ds['quality_cloud'] = read_quality_layer(path, 'QL_QUALITY_CLOUD', chunks2d)

        bands = str(names.bands)
        ds = ds.assign_coords({bands: [f'B{i + 1:03d}' for i in range(meta.nwvl)]})
        ds[str(names.cwav)] = xr.DataArray(
            meta.wvl_center, dims=(bands,),
            attrs={'units': 'nm', 'desc': 'Central wavelength'})
        ds['fwhm'] = xr.DataArray(
            meta.fwhm, dims=(bands,),
            attrs={'units': 'nm', 'description': 'Full width at half maximum'})

        init_geometry(ds, meta)
        init_geo_coords(ds, meta)

        # consistent chunks for all variables
        ds = ds.chunk({str(names.rows): chunks['y'],
                       str(names.columns): chunks['x']})

        ds.attrs.update({
            str(names.sensor): self.sensor,
            str(names.platform): 'EnMAP',
            str(names.product_name): path.name,
            str(names.input_directory): str(path.parent),
            str(names.datetime): meta.observation_datetime.isoformat(),
            str(names.resolution): 30,
            str(names.shortname): 'ENMAP_L1B',
            str(names.crs): 'EPSG:4326',
        })

        return self.finalize(ds)

    @classmethod
    def flag_requires(cls) -> list[str]:
        return ['quality_classes', 'quality_cloud', str(names.ltoa)]

    @classmethod
    def flag_dims_like(cls) -> str:
        # 2D flags
        return str(names.lat)

    @classmethod
    def getflag(cls, ds: xr.Dataset, flag_name: GenericFlags) -> xr.DataArray:
        if flag_name == GenericFlags.LAND:
            return ds['quality_classes'] == QUALITY_CLASS_LAND
        if flag_name == GenericFlags.CLOUD:
            return ds['quality_cloud'] > 0
        if flag_name == GenericFlags.L1_INVALID:
            return ds[str(names.ltoa)].isnull().any(dim=str(names.bands))
        raise ValueError(
            f'{cls.sensor} {cls.level}: unsupported flag {flag_name!r}')
