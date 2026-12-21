#!/usr/bin/env python
# -*- coding: utf-8 -*-

from __future__ import print_function, division, absolute_import
from typing import List
import warnings
import numpy as np
from os.path import join, dirname
from collections import OrderedDict
from pyhdf.SD import SD
from scipy.interpolate import interp1d
from os import environ
from pathlib import Path
import hygeos_core.env  # noqa: F401 (loads the .env files)


def _data_dir(envvars: list[str], subdir: str) -> Path:
    """
    Returns the directory given by the first defined environment variable in
    `envvars`, defaulting to $DIR_DATA/<subdir>, or data/<subdir> in the current
    directory if DIR_DATA is undefined.

    The directory is not required to exist: it is created when downloading data.
    """
    for envvar in envvars:
        if envvar in environ:
            return Path(environ[envvar])
    return Path(environ.get("DIR_DATA", "data")) / subdir


# The directory with static auxiliary data: $DIR_POLYMER_AUXDATA, or $DIR_STATIC, or
# $DIR_DATA/static (consistently with eoread and eotools).
dir_static = _data_dir(["DIR_POLYMER_AUXDATA", "DIR_STATIC"], "static")

# The directory with ancillary meteo data (used in v4): $DIR_POLYMER_ANCILLARY, or
# $DIR_ANCILLARY, or $DIR_DATA/ancillary.
dir_ancillary = _data_dir(["DIR_POLYMER_ANCILLARY", "DIR_ANCILLARY"], "ancillary")

# pass these parameters to polymer to obtain the quasi-same results as polymer v3.5
# polymer(<level>, <level2>, **params_v3_5)
params_v3_5 = {
    'reinit_rw_neg': True,
    'constraint_logfb': [1e-3, 0.2258, 0.9233],
    'metrics': 'polymer_3_5',
    'Rprime_consistency': False,
    'absorption': 'bricaud95_aphy',
    }


# these parameters will quasi-reproduce the VIIRS v3.5 with MM01 model
params_v3_5_VIIRS_MM01 = {
        'reinit_rw_neg': True,
        'constraint_logfb': [1e-3, 0.2258, 0.9233],
        'metrics': 'polymer_3_5',
        'Rprime_consistency': False,
        'absorption': 'bricaud95_aphy',
        'bands_corr' : [410,443,486,551,671,745,862],
        'bands_oc'   : [410,443,486,551,671,745,862],
        'water_model' : 'MM01_FOQ',
        'atm_model' : 'T0,-1,-4',
        'calib' : {  # vicarious calibration R2014.0
            410: 0.9631, 443: 1.0043,
            486: 1.0085, 551: 0.9765,
            671: 1.0204, 745: 1.0434,
            862: 1.0   , 1238:1.0   ,
            },
        'thres_Rcloud_std': 0.02,
    }

params_minabs2 = {
    # merge mineral absorption with chl
    # Note: add bands 1020 for OLCI and 1610 for MSI in bands_corr and bands_oc
    # (see params_minabs2_MSI and params_minabs2_OLCI)
    'min_abs': -2,
    'bounds': [[-2, 4], [-2, 3.5]],
    'initial_points': [
        [x, y]
        for x in [-2, -1, 0, 1]
        for y in [0, 1]
    ] + [[1, 2], [2, 2]],
}

params_minabs2_OLCI = {
    'bands_corr': [443,490,510,560,620,665,754,779,865,1020],
    'bands_oc':   [443,490,510,560,620,665,754,779,865,1020],
    **params_minabs2
}

params_minabs2_MSI = {
    'bands_corr': [443,490,560,665,705,740,783,865,1610],
    'bands_oc':   [443,490,560,665,705,740,783,865,1610],
    'weights_corr': [1,1,1,1,1,1,1,1,0.01],
    'weights_oc':   [1,1,1,1,1,1,1,1,0.01],
    **params_minabs2
}

# OLCI parameters consistent with params_v3_5_VIIRS_MM01
params_v3_5_OLCI_MM01 = {
        'reinit_rw_neg': True,
        'constraint_logfb': [1e-3, 0.2258, 0.9233],
        'metrics': 'polymer_3_5',
        'Rprime_consistency': False,
        'absorption': 'bricaud95_aphy',
        'water_model' : 'MM01_FOQ',
        'atm_model' : 'T0,-1,-4',
        }


# Rayleigh optical thicknesses as defined in SeaDAS
tau_r_seadas_modis = {
        412: 3.099E-01,
        443: 2.367E-01,
        469: 1.914E-01,
        488: 1.592E-01,
        531: 1.126E-01,
        547: 9.906E-02,
        555: 9.432E-02,
        645: 5.082E-02,
        667: 4.443E-02,
        678: 4.146E-02,
        748: 2.849E-02,
        859: 1.613E-02,
        869: 1.540E-02,
        1240: 3.617E-03,
        }

tau_r_seadas_seawifs = {
        412: 3.128E-01,
        443: 2.329E-01,
        490: 1.542E-01,
        510: 1.326E-01,
        555: 9.444E-02,
        670: 4.444E-02,
        765: 2.553E-02,
        865: 1.690E-02,
        }

tau_r_seadas_viirsn = {
        410 : 3.175E-01,
        443 : 2.328E-01,
        486 : 1.600E-01,
        551 : 9.738E-02,
        671 : 4.395E-02,
        745 : 2.865E-02,
        862 : 1.594E-02,
        1238: 3.650E-03,
        1601: 1.305E-03,
        2257: 3.294E-04,
        }

tau_r_seadas_viirsj1 = {
        411 : 3.210E-01,
        445 : 2.312E-01,
        489 : 1.573E-01,
        556 : 9.252E-02,
        667 : 4.420E-02,
        746 : 2.815E-02,
        868 : 1.533E-02,
        1238: 3.650E-03,
        1604: 1.296E-03,
        2258: 3.285E-04,
        }

# VIIRS JPSS-2 (NOAA-21): from the sensor_band_parameters of the NASA R2025 L2
tau_r_seadas_viirsj2 = {
        411 : 3.205E-01,
        445 : 2.307E-01,
        489 : 1.578E-01,
        556 : 9.338E-02,
        667 : 4.307E-02,
        746 : 2.791E-02,
        868 : 1.528E-02,
        1238: 3.618E-03,
        1604: 1.266E-03,
        2258: 3.327E-04,
        }


# Nominal central wavelengths (nm) of the HICO bands, used as band identifiers
bands_hico = [
    353,  358,  364,  370,  375,  381,  387,  393,  398,  404,  410,
    416,  421,  427,  433,  438,  444,  450,  456,  461,  467,  473,
    479,  484,  490,  496,  501,  507,  513,  519,  524,  530,  536,
    542,  547,  553,  559,  564,  570,  576,  582,  587,  593,  599,
    605,  610,  616,  622,  627,  633,  639,  645,  650,  656,  662,
    668,  673,  679,  685,  690,  696,  702,  708,  713,  719,  725,
    731,  736,  742,  748,  753,  759,  765,  771,  776,  782,  788,
    794,  799,  805,  811,  816,  822,  828,  834,  839,  845,  851,
    857,  862,  868,  874,  880,  885,  891,  897,  902,  908,  914,
    920,  925,  931,  937,  943,  948,  954,  960,  965,  971,  977,
    983,  988,  994, 1000, 1006, 1011, 1017, 1023, 1028, 1034, 1040,
    1046, 1051, 1057,1063, 1069, 1074, 1080]

# Identifiers (nm) of the PRISMA VNIR bands, which are named by position
bands_prisma = [
    406, 415, 423, 431, 438, 446, 453, 460, 468, 475,
    482, 489, 497, 504, 512, 519, 527, 535, 542, 550,
    559, 567, 575, 583, 592, 601, 609, 618, 627, 636,
    645, 655, 664, 674, 684, 694, 703, 713, 723, 733,
    744, 754, 764, 775, 785, 796, 806, 817, 827, 838,
    849, 859, 870, 881, 892, 902, 913, 923, 934, 944,
    956, 967, 977,
    1000, 1001, 1002
]


def prisma_bands_l1(ds) -> list:
    """
    Band names of a PRISMA Level1 dataset (eoread): the VNIR bands are named
    by position (as `bands`, independently of the actual central wavelengths
    of the product), the SWIR bands by their central wavelength

    The names are returned in the order of `ds.bands`:
    - eoread v2: the bands are sorted by wavelength, and their group (VNIR or
      SWIR) is given by the `bands_group` coordinate; the SWIR bands are named
      by the integer part of their central wavelength
    - eoread v1: the VNIR bands come first, then the SWIR bands, each in
      ascending wavelength order, and the SWIR bands are labelled by their
      central wavelength
    """
    cwav = ds.cwav.values
    if 'bands_group' in ds.coords:
        vnir = ds.bands_group.values == 'bands_vnir'
        assert vnir.sum() <= len(bands_prisma)
        # VNIR band index -> name by position, in ascending wavelength order
        ivnir = np.flatnonzero(vnir)
        ivnir = ivnir[np.argsort(cwav[ivnir], kind='stable')]
        names = dict(zip(ivnir, bands_prisma[:len(ivnir)]))
        return [names[i] if vnir[i] else int(cwav[i]) for i in range(len(cwav))]

    decrease = np.where(np.diff(cwav) < 0)[0]
    assert len(decrease) == 1
    nvnir = decrease[0] + 1
    assert nvnir <= len(bands_prisma)
    return bands_prisma[:nvnir] + [int(b) for b in ds.bands.values[nvnir:]]


def pace_bands_l1(ds) -> list:
    '''
    PACE OCI band names: integer part of the central wavelength (eoread v1
    labels the bands by their integer central wavelength, as str; eoread v2
    labels them B001...)
    '''
    try:
        return [int(b) for b in ds.bands.values]
    except ValueError:
        return [int(c) for c in ds.cwav.values]


def rod_v4_factor(z=0., lat=45.):
    '''
    Ratio of the Rayleigh optical depth of polymer v4 (rod_version=4) to the
    corrected one of eotools (Bodhaine et al., 1999), at altitude z (m)

    v4 evaluates the gravity at the surface, instead of the mass-weighted
    altitude of the air column (0.73737*z + 5517.56 m): its Rayleigh optical
    depth is 0.17% lower at sea level, at all wavelengths.
    (TODO v5.1: remove, with the default rod_version=5)
    '''
    from eotools.bodhaine import g
    return g(lat, 0.73737*z + 5517.56) / g(lat, z)


def odr_at_cwav(cwav: dict, rod_version: int) -> dict:
    '''
    Rayleigh optical depth at 1013 hPa at the central wavelength of each band
    ({band: cwav} in nm)

    rod_version: 4 (as in v4) or 5 (corrected formula), see Params.rod_version
    '''
    from eotools.bodhaine import rod
    factor = rod_v4_factor() if rod_version == 4 else 1.
    return {b: float(rod(w/1000., P=1013.)*factor) for b, w in cwav.items()}


class Params(object):
    '''
    A class to store the processing parameters
    '''
    def __init__(self, sensor=None, platform=None, **kwargs):

        # store attributes in an OrderedDict
        self.__dict__['_odict'] = OrderedDict()

        if 'dir_base' in kwargs:
            warnings.warn("The 'dir_base' argument is deprecated, please locate it with the DIR_POLYMER_AUXDATA", DeprecationWarning)

        self.sensor = sensor
        self.platform = platform

        self.dir_static = dir_static
        self.dir_common = dir_static/'common'

        # download the missing auxiliary data files
        from polymer.get_auxdata import get_auxdata, AUXDATA_V5
        get_auxdata(AUXDATA_V5, self.dir_static)

        # define common parameters
        self.common(**kwargs)

        # define sensor-specific parameters
        self.sensor_specific(sensor, platform)

        # setup custom parameters
        self.update(**kwargs)

        # finalization
        self.finalize()

    def common(self, **kwargs):
        '''
        define common parameters
        '''

        # Rayleigh optical depth (Bodhaine et al., 1999):
        #   4: as implemented in polymer v4 (gravity at the surface)
        #   5: corrected formula (gravity at the mass-weighted altitude of the
        #      air column), 0.17% higher
        # v5.0 reproduces v4 (TODO v5.1: default 5)
        # (read here, as the sensor defaults compute odr with it)
        self.rod_version = kwargs.get('rod_version', 4)
        assert self.rod_version in [4, 5]

        # cloud masking (negative values disactivate)
        self.thres_Rcloud = 0.2
        self.thres_Rcloud_std = 0.04  # may be overridden by sensor-specific options

        # optimization parameters
        self.force_initialization = False
        self.reinit_rw_neg = False
        self.max_iter = 100
        self.size_end_iter = 0.005
        self.metrics = 'W_dR2_norm'
        self.glint_precorrection = True
        self.external_mask = None

        # Generic look-up table
        self.lut_file = str(self.dir_static/'generic'/'LUT.hdf')

        self.thres_chi2 = 0.005

        self.partial = 0    # whether to perform partial processing
                            #   0: standard processing
                            #   1: stop before minimize
                            #   2: stop before rayleigh correction
                            #   3: stop before cloud mask
                            #   4: stop before gaseous correction
                            #   5: stop before conversion to reflectance

        # weights_corr_and weights_oc:
        # weights for atmospheric (corr) and cost function (oc) fits
        # can be:
        #  * array-like of weights, of same size as bands_corr and bands_oc
        #  * function taking bands_corr or bands_oc as input, returning array-like of weights
        #  * strings eval'd to such function
        self.weights_corr = None
        self.weights_oc = None

        self.atm_model = 'T0,-1,Rmol'

        # water reflectance normalization
        #   * no geometry nor wavelength normalization (0)
        #   * apply normalization of the water reflectance for
        #     bidirectional effects (BRDF) to the nadir-nadir geometry (1)
        #   * apply wavelength normalization for MERIS and OLCI (2)
        #   * apply both (3)
        self.normalize = 3

        # geometry normalization angles (used when normalize & 1)
        self.sza0 = 0.0    # solar zenith angle for normalization
        self.vza0 = 0.0    # viewer zenith angle for normalization
        self.raa0 = 0.0    # relative azimuth angle for normalization

        self.Rprime_consistency = True

        # water model
        # PR05: based on Park and Ruddick, 2005
        # MM01: based on Morel and Maritorena, 2001
        # MM01_FOQ: MM01 including directional reflectances using f/Q tables
        if 'water_model' in kwargs:
            self.water_model = kwargs['water_model']
        else:
            self.water_model = 'PR05'

        if self.water_model == 'PR05':
            self.initial_point_1 = [-1, 0]
            self.initial_point_2 = [1, 1]
            self.initial_points = [[]]
            self.initial_step = [0.2, 0.2]
            self.firstguess_method = 1
            self.bounds = [[-2, 2], [-3, 3]]

            # Constraint on bbs: amplitude, sigma(chl=0.01), sigma(chl=0.1)
            # (disactivate with amplitude == 0)
            # NOTE: amplitude changed from 1e-3 to 1e-4 since sumsq is now
            # divided by the sum of weights (inter-sensor consistency)
            self.constraint_logfb = [1e-4, 0.2258, 0.9233]

            # PR05 model only
            self.bbopt = 0      # particle backscattering model
            self.min_abs = 0           # 0: don't include particle absorption
                                       # 1: include mineral absorption (data from HZG)
                                       # 2: include NAP absorption (Babin2003)
            self.absorption = 'bricaud98_aphy'

        elif self.water_model.startswith('MM01'):
            self.initial_point_1 = [-1, 0]
            self.initial_point_2 = [-1, 0]
            self.initial_step = [0.05, 0.0005]
            self.bounds = [[-2, 2], [-0.005, 0.1]]

            # Constraint on bbs: amplitude, sigma(chl=0.01), sigma(chl=0.1)
            # (disactivate with amplitude == 0)
            self.constraint_logfb = [1e-3, 0.0001, 0.005]
            raise NotImplementedError


        # no2 absorption data
        self.no2_climatology = str(self.dir_static/'common/no2_climatology.hdf')
        self.no2_frac200m  = str(self.dir_static/'common/trop_f_no2_200m.hdf')

        self.multiprocessing = 0 # 0: single thread
                                 # N != 0: multiprocessing, with:
                                 # N < 0: use as many threads as there are CPUs

        # Digital Elevation Model (DEM)
        # can be:
        #     * a constant (use this constant altitude for the whole scene)
        #     * a DEM_SRTM object
        self.altitude = 0

        # DEM source for v5 processing
        # can be: "zero", "gtopo30", "copernicus", or None (expect altitude in ds)
        self.dem = None

        # central wavelength of each band, in nm ({band: cwav}), for v5
        # processing. If provided, it overrides the central wavelengths
        # provided by the Level1 reader or integrated over the SRF.
        self.cwav = None

        # v5: compute the central wavelengths by integration over the SRF, even
        # if the Level1 reader provides them (e.g. nominal wavelengths)
        self.cwav_from_srf = False

        # Rayleigh optical depth of each band at 1013 hPa ({band: odr}), for v5
        # processing. If provided, it is scaled by the pressure at each pixel
        # and used instead of the Rayleigh optical depth calculated from the
        # SRF or the central wavelengths.
        self.odr = None

        # GSW land mask aggregation factor, for v5 processing. If provided, the
        # land mask is computed from the Global Surface Water dataset.
        self.gsw_agg = None

        # BITMASK
        # (see common.py for bitmask definition)
        # no product (NaN) in case of...
        self.BITMASK_INVALID = 1+2+4+32+512

        # recommended pixek rejection test: (bitmask & BITMASK_REJECT) != 0
        self.BITMASK_REJECT = 1023

        self.verbose = True

        self.dbg_pt = [-1, -1]

        # uncertainties
        self.uncertainties = 0

        # v5: write each spectral band as an individual output variable
        # (rho_w -> rho_w_412, rho_w_443, ...). Disabled by default for
        # hyperspectral sensors, whose outputs keep a "bands" dimension.
        self.split_bands = True

    def sensor_specific(self, sensor, platform):
        '''
        define sensor-specific default parameters
        '''
        if sensor in ['MERIS', 'MERIS_FR', 'MERIS_RR']:
            self.defaults_meris()
        elif sensor == 'MSI':
            self.defaults_msi()
            if platform == 'Sentinel-2A':
                self.defaults_msiA()
            if platform == 'Sentinel-2B':
                self.defaults_msiB()
            if platform == 'Sentinel-2C':
                self.defaults_msiC()
        elif sensor == 'OLCI':
            self.defaults_olci()
        elif sensor in ['VIIRS', 'VIIRSN', 'VIIRSJ1', 'VIIRSJ2']:
            if sensor == 'VIIRS':
                # v5 (eoread): the instrument is "VIIRS", identify the satellite
                # from the platform
                viirs_platforms = {
                    None: 'VIIRSN',
                    'Suomi-NPP': 'VIIRSN',
                    'JPSS-1': 'VIIRSJ1',   # NOAA-20
                    'JPSS-2': 'VIIRSJ2',   # NOAA-21
                }
                if platform not in viirs_platforms:
                    raise ValueError(f'Unsupported VIIRS platform "{platform}"')
                sensor = viirs_platforms[platform]
            {
                'VIIRSN': self.defaults_viirsn,
                'VIIRSJ1': self.defaults_viirsj1,
                'VIIRSJ2': self.defaults_viirsj2,
            }[sensor]()
        elif sensor == 'MODIS':
            self.defaults_modis()
        elif sensor == 'SeaWiFS':
            self.defaults_seawifs()
        elif sensor == 'HICO':
            self.defaults_hico()
        elif sensor == 'OLI':
            self.defaults_oli()
            if platform == 'LANDSAT_9':
                self.defaults_oli_landsat9()
        elif sensor == 'PRISMA':
            self.defaults_prisma()
        elif sensor == 'ENMAP':
            self.defaults_enmap()
        elif sensor == 'OCI':
            self.defaults_pace_oci()
        elif sensor == 'HAWKEYE':
            self.defaults_hawkeye()
        elif sensor.startswith('HYPSO'):
            self.defaults_hypso()
        elif sensor == 'SGLI':
            self.defaults_sgli()
        elif sensor == 'VENUS':
            self.defaults_venus()


    def defaults_meris(self):
        '''
        define default parameters for ENVISAT/MERIS
        '''

        # v5: eoread bands are the band numbers 1-15 (N1 format)
        # or M01-M15 (SAFE format)
        self.bands_l1 =  [412,443,490,510,560,620,665,681,709,754,760,779,865,885,900]

        # embedded meteo data
        self.ancillary = None

        # zero altitude, as v4 (the N1 reader provides no altitude, the SAFE
        # reader does: zero altitude for both formats, for consistency)
        self.dem = 'zero'

        # nominal central wavelengths
        self.wav_norm = {
            412: 412.691, 443: 442.559,
            490: 489.882, 510: 509.819,
            560: 559.694, 620: 619.601,
            665: 664.573, 681: 680.821,
            709: 708.329, 754: 753.371,
            760: 761.508, 779: 778.409,
            865: 864.876, 885: 884.944,
            900: 900.000,
        }

        self.bands_corr = [412,443,490,510,560,620,665,        754,    779,865]
        self.bands_oc =   [412,443,490,510,560,620,665,        754,    779,865]
        self.bands_rw =   [412,443,490,510,560,620,665,681,709,754,    779,865]

        self.band_cloudmask = 865

        # self.calib = {
                    # 412: 1.0, 443: 1.0, 490: 1.0, 510: 1.0,
                    # 560: 1.0, 620: 1.0, 665: 1.0, 681: 1.0,
                    # 709: 1.0, 754: 1.0, 760: 1.0, 779: 1.0,
                    # 865: 1.0, 885: 1.0, 900: 1.0,
                # }

        self.calib = {  # OC-CCI VC 20161215 (NCEP)
                412: 0.997727, 443: 0.999919,
                490: 0.996547, 510: 0.999385,
                560: 0.996184, 620: 1.002931,
                665: 0.999352, 754: 1.000000,
                681: 1.000000, 709: 1.000000,
                760: 1.000000, 779: 1.000000,
                865: 1.000000, 885: 1.000000,
                900: 1.000000,
                }
        # self.calib = {  # OC-CCI VC 20161017 (ERA)
                # 412: 0.996985, 443: 0.998956,
                # 490: 0.995681, 510: 0.999163,
                # 560: 0.997005, 620: 1.004477,
                # 665: 0.999794, 754: 1.000000,
                # 779: 1.000000, 865: 1.000000,
                # }

        self.K_OZ = {
                    412: 0.000301800 , 443: 0.00327200 ,
                    490: 0.0211900   , 510: 0.0419600  ,
                    560: 0.104100    , 620: 0.109100   ,
                    665: 0.0511500   , 681: 0.0359600  ,
                    709: 0.0196800   , 754: 0.00955800 ,
                    760: 0.00730400  , 779: 0.00769300 ,
                    865: 0.00219300  , 885: 0.00121100 ,
                    900: 0.00151600  ,
                }

        self.K_NO2 = {
                412: 6.074E-19 , 443: 4.907E-19,
                490: 2.916E-19 , 510: 2.218E-19,
                560: 7.338E-20 , 620: 2.823E-20,
                665: 6.626E-21 , 681: 6.285E-21,
                709: 4.950E-21 , 754: 1.384E-21,
                760: 4.717E-22 , 779: 3.692E-22,
                865: 2.885E-23 , 885: 4.551E-23,
                900: 5.522E-23 ,
                }

        # TOA noise, for the uncertainties
        # https://space.oscar.wmo.int/instruments/view/meris
        toa_unc_data_meris = [
            # Band (nm) | SNR | Ltyp (@ W m-2 sr-1 μm-1)
            (412, 1871, 47.9),
            (443, 1650, 41.9),
            (490, 1418, 31.2),
            (510, 1222, 23.7),
            (560, 1156, 18.5),
            (620, 863, 12.0),
            (665, 708, 9.2),
            (681, 589, 8.3),
            (709, 631, 6.9),
            (754, 486, 5.6),
            (760, 205, 3.4),
            (779, 628, 4.9),
            (865, 457, 3.2),
            (885, 271, 3.1),
            (900, 211, 2.4),
        ]
        self.Ltyp = {d[0]: d[2] for d in toa_unc_data_meris}
        self.snr = {d[0]: d[1] for d in toa_unc_data_meris}
        self.sigma_typ = {k: self.Ltyp[k]/self.snr[k]
                          for k in self.snr}

    def defaults_olci(self):
        '''
        define default parameters for Sentinel-3/OLCI
        '''

        self.bands_l1   = [400,412,443,490,510,560,620,665,674,681,709,754,760,764,767,779,865,885,900,940,1020]
        self.bands_corr = [        443,490,510,560,620,665,            754,779,865]
        self.bands_oc   = [        443,490,510,560,620,665,            754,779,865]
        self.bands_rw   = [400,412,443,490,510,560,620,665,674,681,709,754,779,865,885,1020]
        self.wav_norm = {
            400: 400.664,
            412: 412.076,
            443: 443.183,
            490: 490.713,
            510: 510.639,
            560: 560.579,
            620: 620.632,
            665: 665.3719,
            674: 674.105,
            681: 681.66,
            709: 709.1799,
            754: 754.2236,
            760: 761.8164,
            764: 764.9075,
            767: 767.9734,
            779: 779.2685,
            865: 865.4625,
            885: 884.3256,
            900: 899.3162,
            940: 939.02,
            1020: 1015.9766,
            1375: 1375.0,
            1610: 1610.0,
            2250: 2250.0,
        }

        self.band_cloudmask = 865

        # self.calib = {   # SVC Constant Aug18 (not valid anymore with band configuration without 412nm)
                # 400 : 1.0  , 412 : 0.997,
                # 443 : 0.997, 490 : 0.989,
                # 510 : 0.993, 560 : 0.998,
                # 620 : 1.0  , 665 : 1.0,
                # 674 : 1.0  , 681 : 1.0,
                # 709 : 1.0  , 754 : 1.0,
                # 760 : 1.0  , 764 : 1.0,
                # 767 : 1.0  , 779 : 1.0,
                # 865 : 1.0  , 885 : 1.0,
                # 900 : 1.0  , 940 : 1.0,
                # 1020: 1.0  , 1375: 1.0,
                # 1610: 1.0  , 2250: 1.0,
                # }

        self.calib = {  # SVC 01/08/19
            400 : 1.000000, 412 : 1.000000,
            443 : 0.999210, 490 : 0.984674,
            510 : 0.986406, 560 : 0.988970,
            620 : 0.991810, 665 : 0.987590,
            674 : 1.000000, 681 : 1.000000,
            709 : 1.000000, 754 : 1.000000,
            760 : 1.000000, 764 : 1.000000,
            767 : 1.000000, 779 : 1.000000,
            865 : 1.000000, 885 : 1.000000,
            900 : 1.000000, 940 : 1.000000,
            1020: 1.000000,
        }

        # from SeaDAS v7.3.2
        self.K_OZ = {
                400 : 2.985E-06, 412 : 2.341E-04,
                443 : 2.897E-03, 490 : 2.066E-02,
                510 : 4.129E-02, 560 : 1.058E-01,
                620 : 1.085E-01, 665 : 5.005E-02,
                674 : 4.095E-02, 681 : 3.507E-02,
                709 : 1.887E-02, 754 : 8.743E-03,
                760 : 6.713E-03, 764 : 6.916E-03,
                767 : 6.754E-03, 779 : 7.700E-03,
                865 : 2.156E-03, 885 : 1.226E-03,
                900 : 1.513E-03, 940 : 7.120E-04,
                1020: 8.448E-05,
                }

        # from SeaDAS v7.3.2
        self.K_NO2 = {
                400 : 6.175E-19, 412 : 6.083E-19,
                443 : 4.907E-19, 490 : 2.933E-19,
                510 : 2.187E-19, 560 : 7.363E-20,
                620 : 2.818E-20, 665 : 6.645E-21,
                674 : 1.014E-20, 681 : 6.313E-21,
                709 : 4.938E-21, 754 : 1.379E-21,
                760 : 4.472E-22, 764 : 6.270E-22,
                767 : 5.325E-22, 779 : 3.691E-22,
                865 : 2.868E-23, 885 : 4.617E-23,
                900 : 5.512E-23, 940 : 3.167E-24,
                1020: 0.000E+00,
                }

        self.sigma_typ = {
            400: 0.079123, 412: 0.075843, 443: 0.066794, 490: 0.049074,
            510: 0.043102, 560: 0.033475, 620: 0.028571, 665: 0.021893,
            674: 0.024714, 681: 0.0282, 709: 0.019318, 754: 0.018199,
            760: 0.033306, 764: 0.036202, 767: 0.035583, 779: 0.011097,
            865: 0.010115, 885: 0.01282, 900: 0.016216, 940: 0.031001,
            1020:0.085567,
        }

        self.Ltyp = {
            400:85.583336, 412:81., 443:70., 490:53., 510:45.3,
            560:31.4, 620:20.4, 665:15.5, 674:14.746154, 681:14.1,
            709:11.9, 754:9.5, 760:7.469231, 764:7.477778,
            767:7.7, 779:8.5, 865:5.3, 885:4.750141,
            900:4.2, 940:2.732958, 1020:2.267843,
        }

        self.ancillary = None

    def defaults_msi(self):

        self.bands_l1 =   [443, 490, 560, 665, 705, 740, 783, 842, 865, 945, 1375, 1610, 2190]

        self.bands_corr = [443,490,560,665,705,740,783,    865,                  ]
        self.bands_oc   = [443,490,560,665,705,740,783,    865,                  ]
        self.bands_rw   = [443,490,560,665,705,740,783,842,865,         1610,    ]

        self.band_cloudmask = 865

        self.calib = {
                443 : 1.0,
                490 : 1.0,
                560 : 1.0,
                665 : 1.0,
                705 : 1.0,
                740 : 1.0,
                783 : 1.0,
                842 : 1.0,
                865 : 1.0,
                945 : 1.0,
                1375: 1.0,
                1610: 1.0,
                2190: 1.0,
                }

        self.K_OZ = {   # FIXME: rough values from OLCI
                443 : 2.897E-03,
                490 : 2.066E-02,
                560 : 1.058E-01,
                665 : 5.005E-02,
                705 : 1.887E-02,
                740 : 8.743E-03,
                783 : 7.700E-03,
                842 : 0.,
                865 : 2.156E-03,
                945 : 0.,
                1375: 0.,
                1610: 0.,
                2190: 0.,
                }

        self.K_NO2 = {   # FIXME
                443 : 0.,
                490 : 0.,
                560 : 0.,
                665 : 0.,
                705 : 0.,
                740 : 0.,
                783 : 0.,
                842 : 0.,
                865 : 0.,
                945 : 0.,
                1375: 0.,
                1610: 0.,
                2190: 0.,
                }

        self.Ltyp = { # reference radiance
            443: 129 , 490: 128,
            560: 128 , 665: 108,
            705: 74.5, 740: 68,
            783: 67  , 842: 103,
            865: 52.5, 945: 9,
            1375: 6  , 1610: 4,
            2190: 1.5,
        }

        # https://sentinels.copernicus.eu/web/sentinel/user-guides/sentinel-2-msi/resolutions/radiometric
        self.snr = {
            443: 129, 490: 154,
            560: 168, 665: 142,
            705: 117, 740: 89,
            783: 105, 842: 174,
            865: 72,  945: 114,
            1375: 50, 1610: 100,
            2190: 100,
        }
        self.sigma_typ = {k: self.Ltyp[k]/self.snr[k]
                          for k in self.snr}

        # zero altitude, as v4 (dem="copernicus" for the altitude from the
        # Copernicus DEM)
        self.dem = 'zero'

        # GSW land mask, at full resolution (~30 m), for v5 processing: the MSI
        # Level1 does not provide a land flag (in v4, the land mask is optional,
        # see the `landmask` argument of Level1_MSI)
        self.gsw_agg = 1

        from eoread.ancillary.nasa import Ancillary_NASA

        self.ancillary = Ancillary_NASA()

    def defaults_msiA(self):
        self.srf_getter = 'eotools.srf.get_SRF_eumetsat'
        self.srf_getter_arg = 'sentinel2_1_msi'
        # v5.0: reproduce v4, with the equivalent wavelengths of the ESA SRF
        # (S2-SRF_COPE-GSEG-EOPG-TN-15-0007_3.0), and the Rayleigh optical
        # depth calculated at these wavelengths (TODO v5.1: remove, to
        # integrate the Rayleigh optical depth over the SRF)
        self.cwav = {443: 442.695, 490: 492.437, 560: 559.849, 665: 664.622, 705: 704.115, 740: 740.492, 783: 782.753,
                     842: 832.790, 865: 864.711, 945: 945.054, 1375: 1373.462, 1610: 1613.659, 2190: 2202.367}
        self.odr = odr_at_cwav(self.cwav, self.rod_version)

    def defaults_msiB(self):
        self.srf_getter = 'eotools.srf.get_SRF_eumetsat'
        self.srf_getter_arg = 'sentinel2_2_msi'
        # v5.0: reproduce v4, with the equivalent wavelengths of the ESA SRF
        # (S2-SRF_COPE-GSEG-EOPG-TN-15-0007_3.0), and the Rayleigh optical
        # depth calculated at these wavelengths (TODO v5.1: remove, to
        # integrate the Rayleigh optical depth over the SRF)
        self.cwav = {443: 442.231, 490: 492.133, 560: 558.951, 665: 664.937, 705: 703.828, 740: 739.126, 783: 779.720,
                     842: 832.949, 865: 863.980, 945: 943.174, 1375: 1376.883, 1610: 1610.419, 2190: 2185.699}
        self.odr = odr_at_cwav(self.cwav, self.rod_version)

    def defaults_msiC(self):
        self.srf_getter = 'eotools.srf.get_SRF_eumetsat'
        self.srf_getter_arg = 'sentinel2_3_msi'
        # v5.0: reproduce v4, with the equivalent wavelengths of the ESA SRF
        # (S2-SRF_COPE-GSEG-EOPG-TN-15-0007_3.0), and the Rayleigh optical
        # depth calculated at these wavelengths (TODO v5.1: remove, to
        # integrate the Rayleigh optical depth over the SRF)
        self.cwav = {443: 444.224, 490: 489.028, 560: 560.632, 665: 666.529, 705: 707.065, 740: 741.071, 783: 784.660,
                     842: 834.613, 865: 865.574, 945: 947.202, 1375: 1372.177, 1610: 1612.004, 2190: 2191.270}
        self.odr = odr_at_cwav(self.cwav, self.rod_version)

    def defaults_viirsn(self):

        self.bands_corr = [    443,486,551,671,745,862               ]
        self.bands_oc   = [    443,486,551,671,745,862               ]
        self.bands_rw   = [410,443,486,551,671,745,862               ]

        self.band_cloudmask = 862

        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()

        # zero altitude, as v4 (the Level1 reader provides no altitude)
        self.dem = 'zero'

        # v5.0: reproduce v4, with the SeaDAS Rayleigh optical thicknesses and
        # the nominal central wavelengths (TODO v5.1: integrate both over the SRF)
        self.odr = tau_r_seadas_viirsn
        self.cwav = {b: float(b) for b in tau_r_seadas_viirsn}

        self.thres_Rcloud_std = 0.005

        # self.calib = {  # vicarious calibration R2014.0
                # 410: 0.9631, 443: 1.0043,
                # 486: 1.0085, 551: 0.9765,
                # 671: 1.0204, 745: 1.0434,
                # 862: 1.0   , 1238:1.0   ,
                # }

        # self.calib = {  # OC-CCI VC 20161017
        #         410:0.963100, 443:1.002699,
        #         486:1.002965, 551:0.966786,
        #         671:1.012163, 745:1.043400,
        #         862:1.000000,
        #         }

        # self.calib = {  # standard vicarious valibration R2018
        #         410 : 0.9752, 443 : 0.9579,
        #         486 : 0.9874, 551 : 0.9824,
        #         671 : 0.9918, 745 : 0.9922,
        #         862 : 1.0, 1238: 1.0,
        #         1601: 1.0, 2257: 1.0,
        #     }

        self.calib = {  # OC-CCI SVC 20190430 (ERA) for NASA R2018 (L1C generated with g=1)
                410: 0.975200, 443: 0.955771,
                486: 0.983928, 551: 0.978784,
                671: 0.991800, 745: 0.992200,
                862: 1.000000, }

        self.K_OZ = {  # from SeaDAS
                410: 5.827E-04,
                443: 3.079E-03,
                486: 1.967E-02,
                551: 8.934E-02,
                671: 4.427E-02,
                745: 1.122E-02,
                862: 2.274E-03,
                1238:0.
                }
        self.K_NO2 = {  # from SeaDAS
                410: 5.914E-19,
                443: 5.013E-19,
                486: 3.004E-19,
                551: 1.050E-19,
                671: 1.080E-20,
                745: 2.795E-21,
                862: 3.109E-22,
                1238:0.000E+00,
                }

        # https://www.star.nesdis.noaa.gov/jpss/VIIRS.php (M1-M7, high-gain mode)
        self.Ltyp = {  # reference radiance (W/m²/µm/sr)
                410: 44.9, 443: 40.0, 486: 32.0,
                551: 21.0, 671: 10.0, 745:  9.6, 862: 6.4,
                }
        self.snr = {  # required SNR at Ltyp
                410: 352, 443: 380, 486: 416,
                551: 362, 671: 342, 745: 199, 862: 215,
                }
        self.sigma_typ = {k: self.Ltyp[k]/self.snr[k] for k in self.snr}

    def defaults_viirsj1(self):

        self.bands_corr = [    445,489,556,667,746,868               ]
        self.bands_oc   = [    445,489,556,667,746,868               ]
        self.bands_rw   = [411,445,489,556,667,746,868               ]

        self.band_cloudmask = 868

        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()

        # zero altitude, as v4 (the Level1 reader provides no altitude)
        self.dem = 'zero'

        # v5.0: reproduce v4, with the SeaDAS Rayleigh optical thicknesses and
        # the nominal central wavelengths (TODO v5.1: integrate both over the SRF)
        self.odr = tau_r_seadas_viirsj1
        self.cwav = {b: float(b) for b in tau_r_seadas_viirsj1}

        self.thres_Rcloud_std = 0.005

        # SeaDAS gains 7.5.3
        # self.calib = {
        #     411 : 1.0017, 445 : 1.0160, 489 : 1.0222,
        #     556 : 1.0115, 667 : 1.0088, 746 : 1.0099,
        #     868 : 1.0, 1238: 1.0, 1604: 1.0, 2258: 1.0,
        #     }

        self.calib = None

        self.K_OZ = {  # from SeaDAS
                411 : 2.618E-04,
                445 : 3.220E-03,
                489 : 2.129E-02,
                556 : 9.965E-02,
                667 : 4.771E-02,
                746 : 1.083E-02,
                868 : 2.062E-03,
                1238: 3.897E-14,
                1604: 2.357E-14,
                2258: 1.388E-13,
                }
        self.K_NO2 = {  # from SeaDAS
                411 : 6.006E-19,
                445 : 4.932E-19,
                489 : 2.886E-19,
                556 : 8.767E-20,
                667 : 8.008E-21,
                746 : 1.820E-21,
                868 : 6.223E-23,
                1238: 0.000E+00,
                1604: 0.000E+00,
                2258: 0.000E+00,
                }

        # https://www.star.nesdis.noaa.gov/jpss/VIIRS.php (M1-M7, high-gain mode)
        self.Ltyp = {  # reference radiance (W/m²/µm/sr)
                411: 44.9, 445: 40.0, 489: 32.0,
                556: 21.0, 667: 10.0, 746:  9.6, 868: 6.4,
                }
        self.snr = {  # required SNR at Ltyp
                411: 352, 445: 380, 489: 416,
                556: 362, 667: 342, 746: 199, 868: 215,
                }
        self.sigma_typ = {k: self.Ltyp[k]/self.snr[k] for k in self.snr}

    def defaults_viirsj2(self):
        '''
        VIIRS on JPSS-2 (NOAA-21)
        '''
        self.bands_corr = [    445,489,556,667,746,868               ]
        self.bands_oc   = [    445,489,556,667,746,868               ]
        self.bands_rw   = [411,445,489,556,667,746,868               ]

        self.band_cloudmask = 868

        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()

        # zero altitude, as v4 (the Level1 reader provides no altitude)
        self.dem = 'zero'

        # SeaDAS Rayleigh optical thicknesses and nominal central wavelengths
        # (as VIIRSN and VIIRSJ1)
        self.odr = tau_r_seadas_viirsj2
        self.cwav = {b: float(b) for b in tau_r_seadas_viirsj2}

        self.thres_Rcloud_std = 0.005

        # no vicarious calibration (as VIIRSJ1)
        self.calib = None

        # K_OZ and K_NO2 from SeaDAS (sensor_band_parameters of the NASA
        # R2025 VIIRS-J2 L2 products)
        self.K_OZ = {
                411 : 2.293E-04,
                445 : 3.226E-03,
                489 : 2.097E-02,
                556 : 9.796E-02,
                667 : 4.371E-02,
                746 : 1.058E-02,
                868 : 2.019E-03,
                1238: 5.452E-14,
                1604: 2.223E-14,
                2258: 1.501E-13,
                }
        self.K_NO2 = {
                411 : 6.041E-19,
                445 : 4.916E-19,
                489 : 2.924E-19,
                556 : 9.326E-20,
                667 : 7.851E-21,
                746 : 1.698E-21,
                868 : 3.966E-23,
                1238: 0.000E+00,
                1604: 0.000E+00,
                2258: 0.000E+00,
                }

        # https://www.star.nesdis.noaa.gov/jpss/VIIRS.php (M1-M7, high-gain
        # mode): same specification as SNPP and JPSS-1
        self.Ltyp = {  # reference radiance (W/m²/µm/sr)
                411: 44.9, 445: 40.0, 489: 32.0,
                556: 21.0, 667: 10.0, 746:  9.6, 868: 6.4,
                }
        self.snr = {  # required SNR at Ltyp
                411: 352, 445: 380, 489: 416,
                556: 362, 667: 342, 746: 199, 868: 215,
                }
        self.sigma_typ = {k: self.Ltyp[k]/self.snr[k] for k in self.snr}

    def defaults_seawifs(self):
        self.bands_corr = [412,443,490,510,555,670,    865]
        self.bands_oc   = [412,443,490,510,555,670,    865]
        self.bands_rw   = [412,443,490,510,555,670,    865]

        self.band_cloudmask = 865

        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()

        # zero altitude, as v4 (the Level1 reader provides no altitude)
        self.dem = 'zero'

        # v5.0: reproduce v4, with the SeaDAS Rayleigh optical thicknesses and
        # the nominal central wavelengths (TODO v5.1: integrate both over the SRF)
        self.odr = tau_r_seadas_seawifs
        self.cwav = {b: float(b) for b in tau_r_seadas_seawifs}

        # self.calib = {  # OC-CCI VC 20161017
                # 412: 0.993524, 443: 0.989207,
                # 490: 0.988410, 510: 0.986153,
                # 555: 1.000000, 670: 1.000000,
                # 865: 1.000000,
                # }

        self.calib = {  # OC-CCI SVC 20190417 (ERA) for NASA R2018 (L1C generated with g=1)
                412: 0.999438, 443: 0.995541,
                490: 0.993768, 510: 0.992603,
                555: 1.000000, 670: 1.000000,
                865: 1.000000,
                }

        self.K_OZ = {  # from SeaDAS
                412: 4.114E-04,
                443: 3.162E-03,
                490: 2.346E-02,
                510: 4.094E-02,
                555: 9.568E-02,
                670: 4.649E-02,
                765: 8.141E-03,
                865: 3.331E-03,
                }
        self.K_NO2 = {  # from SeaDAS
                412: 6.004E-19,
                443: 4.963E-19,
                490: 2.746E-19,
                510: 2.081E-19,
                555: 9.411E-20,
                670: 9.234E-21,
                765: 1.078E-21,
                865: 1.942E-21,
                }

    def defaults_modis(self):
        self.bands_corr = [412,443,    488,531,547,        667,678,748,    869,    ]
        self.bands_oc   = [412,443,    488,531,547,        667,678,748,    869,    ]
        self.bands_rw   = [412,443,    488,531,547,        667,678,748,    869,    ]

        self.band_cloudmask = 869

        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()

        # zero altitude, as v4 (the Level1 reader provides no altitude)
        self.dem = 'zero'

        # v5.0: reproduce v4, with the SeaDAS Rayleigh optical thicknesses and
        # the nominal central wavelengths (TODO v5.1: integrate both over the SRF)
        self.odr = tau_r_seadas_modis
        self.cwav = {b: float(b) for b in tau_r_seadas_modis}

        # self.calib = {  # OC_CCI VICARIOUS CALIBRATION 2015 (VIC2, ERA-INTERIM)
                # 412 : 0.995, 443 : 1.001,
                # 469 : 1.0  , 488 : 1.000,
                # 531 : 1.001, 547 : 1.000,
                # 555 : 1.0  , 645 : 1.0  ,
                # 667 : 0.992, 678 : 1.0  ,
                # 748 : 1.0  , 859 : 1.0  ,
                # 869 : 1.0  , 1240: 1.0  ,
                # }

        # self.calib = {  # OC-CCI VC 20161215 (NCEP)
            # 412:1.019888, 443:1.025089,
            # 488:1.020164, 531:1.018262,
            # 547:1.017205, 667:1.007744,
            # 678:1.000000, 748:1.000000,
            # 869:1.000000,
            # }
        # self.calib = {  # OC-CCI VC 20161017 (ERA)
            # 412:1.014446, 443:1.019815,
            # 488:1.015669, 531:1.015656,
            # 547:1.015389, 667:1.007577,
            # 678:1.000000, 748:1.000000,
            # 869:1.000000,
            # }

        self.calib = { # OC-CCI SVC 20190425 (ERA) for NASA R2018 (L1C generated with g=1)
            412: 0.998926, 443: 1.002921,
            488: 0.998408, 531: 0.998077,
            547: 0.997570, 667: 1.000000,
            678: 1.000000, 748: 1.000000,
            869: 1.000000,
            469: 1., 555: 1., 645: 1.,
            859: 1., 1240:1.,
            }

        self.K_OZ = {  # from SeaDAS
                412 :1.987E-03,
                443 :3.189E-03,
                469 :8.745E-03,
                488 :2.032E-02,
                531 :6.838E-02,
                547 :8.622E-02,
                555 :9.553E-02,
                645 :7.382E-02,
                667 :4.890E-02,
                678 :3.787E-02,
                748 :1.235E-02,
                859 :2.347E-03,
                869 :1.936E-03,
                1240:0.000E+00,
                }
        self.K_NO2 = {  # from SeaDAS
                412 :5.814E-19,
                443 :4.985E-19,
                469 :3.938E-19,
                488 :2.878E-19,
                531 :1.525E-19,
                547 :1.194E-19,
                555 :9.445E-20,
                645 :1.382E-20,
                667 :7.065E-21,
                678 :8.304E-21,
                748 :2.157E-21,
                859 :6.212E-23,
                869 :7.872E-23,
                1240:0.000E+00,
                }

        # https://modis.gsfc.nasa.gov/about/specifications.php (bands 8-16)
        self.Ltyp = {  # reference radiance (W/m²/µm/sr)
                412: 44.9, 443: 41.9, 488: 32.1,
                531: 27.9, 547: 21.0, 667:  9.5,
                678:  8.7, 748: 10.2, 869:  6.2,
                }
        self.snr = {  # required SNR at Ltyp
                412: 880, 443: 838, 488: 802,
                531: 754, 547: 750, 667: 910,
                678:1087, 748: 586, 869: 516,
                }
        self.sigma_typ = {k: self.Ltyp[k]/self.snr[k] for k in self.snr}

    def defaults_hico(self):
        self.split_bands = False  # hyperspectral
        bands_to_use = [
                                                                        410,
            416,  421,  427,  433,  438,  444,  450,  456,  461,  467,  473,
            479,  484,  490,  496,  501,  507,  513,  519,  524,  530,  536,
            542,  547,  553,  559,  564,  570,  576,  582,  587,  593,  599,
            605,  610,  616,  622,  627,  633,  639,  645,  650,  656,  662,
                        742,  748,  753,              771,  776,
            ]
        self.bands_corr = bands_to_use
        self.bands_oc = bands_to_use
        self.bands_rw = [                                               410,
            416,  421,  427,  433,  438,  444,  450,  456,  461,  467,  473,
            479,  484,  490,  496,  501,  507,  513,  519,  524,  530,  536,
            542,  547,  553,  559,  564,  570,  576,  582,  587,  593,  599,
            605,  610,  616,  622,  627,  633,  639,  645,  650,  656,  662,
            668,  673,  679,  685,  690,  696,  702,  708,  713,  719,  725,
            731,  736,  742,  748,  753,  759,  765,  771,  776,  782,  788,
            794,  799,  805,  811,  816,  822,  828,  834,  839,  845,  851,
            857,  862,  868,
            ]

        self.calib = {   # from Ibrahim et al, 2017,
                         # Atmospheric correction for hyperspectral ocean color retrieval with
                         # application to the Hyperspectral Imager for the Coastal Ocean (HICO)
            404: 1.042, 410: 1.012, 416: 1.009, 421: 1.025, 427: 1.034, 433: 1.017, 438: 1.019, 444: 1.028,
            450: 1.035, 456: 1.046, 461: 1.051, 467: 1.044, 473: 1.041, 479: 1.041, 484: 1.023, 490: 1.013,
            496: 1.020, 501: 1.013, 507: 1.013, 513: 1.000, 519: 0.991, 524: 0.993, 530: 0.998, 536: 1.006,
            542: 1.014, 547: 1.020, 553: 1.021, 559: 1.015, 564: 1.016, 570: 1.028, 576: 1.038, 582: 1.039,
            587: 1.036, 593: 1.033, 599: 1.038, 605: 1.038, 610: 1.038, 616: 1.038, 622: 1.050, 627: 1.060,
            633: 1.063, 639: 1.063, 645: 1.058, 650: 1.057, 656: 1.046, 662: 1.044, 668: 1.043, 673: 1.041,
            679: 1.041, 685: 1.023, 690: 1.026, 696: 1.063, 702: 1.076, 708: 1.072, 713: 1.069, 719: 1.058,
            725: 1.059, 731: 1.066, 736: 1.059, 742: 1.052, 748: 1.038, 753: 1.022, 759: 0.986, 765: 0.973,
            771: 0.995, 776: 1.000, 782: 1.005, 788: 1.000, 794: 0.992, 799: 0.981,
            # complete with ones
            805: 1.,811: 1.,816: 1.,822: 1.,828: 1.,834: 1.,839: 1.,845: 1.,851: 1., 857: 1.,862: 1.,868: 1.,
            }

        # v5: eoread bands are the nominal central wavelengths (as strings),
        # renamed to these integer identifiers
        self.bands_l1 = bands_hico

        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()

        # K_OZ and K_NO2 are not defined: in v5, the O3 and NO2 absorption
        # coefficients are computed at the central wavelengths of the Level1
        # (v4 uses the SeaDAS tables of polymer.v4.hico)

        self.band_cloudmask = 862
    

    def defaults_prisma(self):
        self.split_bands = False  # hyperspectral
        self.bands_corr = [
                                          453, 460, 468, 475,
            482, 489, 497, 504, 512, 519, 527, 535, 542, 550,
            559, 567, 575, 583, 592, 601, 609, 618, 627, 636,
            645, 655, 664,
                                785, 796, 806,
            849, 859, 870, 881,
        ]
        self.bands_oc = self.bands_corr
        self.bands_rw = [
            406, 415, 423, 431, 438, 446, 453, 460, 468, 475,
            482, 489, 497, 504, 512, 519, 527, 535, 542, 550,
            559, 567, 575, 583, 592, 601, 609, 618, 627, 636,
            645, 655, 664, 674, 684, 694, 703, 713, 723, 733,
            744, 754, 764, 775, 785, 796, 806, 817, 827, 838,
            849, 859, 870, 881, 892, 902, 913, 923, 934, 944,
            956, 967, 977
        ]

        # v5: VNIR bands named by position
        self.bands_l1 = prisma_bands_l1

        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()

        # zero altitude, as v4 (the Level1 reader provides no altitude)
        self.dem = 'zero'

        # K_OZ and K_NO2 are not defined: in v5, the O3 and NO2 absorption
        # coefficients are computed at the central wavelengths of the Level1
        # (v4 uses the SeaDAS tables of polymer.v4.prisma)
        self.calib = None
        self.band_cloudmask = 859
        self.thres_Rcloud = 0.1

    def defaults_enmap(self):
        self.split_bands = False  # hyperspectral
        from polymer.sensors.enmap import bands_enmap
        # Only O3 and NO2 are corrected before the Polymer fit: the bands
        # affected by O2, O2-O2 (O4) and H2O absorption are excluded from the
        # fit (as for PACE OCI, with windows widened for the 6.5-10 nm FWHM of
        # the EnMAP bands): O4 ~477 nm (472-482), H2O + O4 ~577 nm and H2O
        # ~593 nm (563-596), O2-gamma 628 nm and H2O ~650 nm (617-662), O2-B
        # and H2O ~720 nm (680-746), O2-A (752-775), H2O ~820 nm (783-857),
        # H2O ~940 nm (>= 880)
        self.bands_corr = [
                                               454, 458, 463, 468,
            486, 491, 496, 500, 505, 510, 515, 520, 525, 530, 535, 540, 545, 550,
            555, 560,                     599, 604, 610, 616,
                                    666,
                                                   863, 871, 879,
        ]
        self.bands_oc = self.bands_corr
        self.bands_rw = bands_enmap

        # v5: VNIR bands named by position, identified by their nominal
        # wavelengths
        self.bands_l1 = bands_enmap

        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()

        # zero altitude, as v4 (the Level1 reader provides no altitude)
        self.dem = 'zero'

        self.calib = None
        self.band_cloudmask = 847

    def defaults_oli_landsat9(self):
        '''
        Landsat9/OLI-2 defaults (in addition to defaults_oli)
        '''
        # v5.0: as for Landsat 8, with the equivalent wavelengths of the
        # Landsat 9 OLI-2 SRF (EUMETSAT, landsat_9_oli) (TODO v5.1: remove)
        self.cwav = {440: 442.762, 480: 482.303, 560: 560.919, 655: 654.308,
                     865: 864.608, 1610: 1608.385, 2200: 2201.051}
        self.odr = odr_at_cwav(self.cwav, self.rod_version)

    def defaults_oli(self):
        '''
        Landsat8/OLI defaults
        '''
        import xlrd
        import pandas as pd

        # v5: eoread bands are the band numbers 1-7, 9-11 (8 is the panchromatic band)
        self.bands_l1 = [440, 480, 560, 655, 865, 1610, 2200, 1375, 10900, 12000]
        self.bands_corr = [440, 480, 560, 655, 865      ]
        self.bands_oc   = [440, 480, 560, 655, 865      ]
        self.bands_rw   = [440, 480, 560, 655, 865      ]

        # v5.0: reproduce v4, with the equivalent wavelengths of the Landsat 8
        # OLI SRF (Ball_BA_RSR.v1.2), and the Rayleigh optical depth calculated
        # at these wavelengths (TODO v5.1: remove, to integrate the Rayleigh
        # optical depth over the SRF)
        self.cwav = {440: 442.982, 480: 482.589, 560: 561.332, 655: 654.606,
                     865: 864.571, 1610: 1609.091, 2200: 2201.248}
        self.odr = odr_at_cwav(self.cwav, self.rod_version)

        self.calib = {
                440: 1.,
                480: 1.,
                560: 1.,
                655: 1.,
                865: 1.,
                1610: 1.,
                2200: 1.,
                }


        # Ozone optical depth for 1000 DU
        self.K_OZ = OrderedDict()
        srf_file = self.dir_static / "oli" / "Ball_BA_RSR.v1.2.xlsx"
        wb = xlrd.open_workbook(srf_file)

        solar_spectrum_file = join(self.dir_common, 'SOLAR_SPECTRUM_WMO_86')
        solar_data = pd.read_csv(solar_spectrum_file, sep=' ')

        k_oz_data = pd.read_csv(join(self.dir_common, 'k_oz.csv'),
                                skiprows=1)
        k_oz = interp1d(k_oz_data.wavelength, k_oz_data.K_OZ,
                        bounds_error=False, fill_value=0.)
        F0 = interp1d(solar_data['lambda(nm)'], solar_data['Sl(W.m-2.nm-1)'])

        for b, bname in [(440, 'CoastalAerosol'),
                         (480, 'Blue'),
                         (560, 'Green'),
                         (655, 'Red'),
                         (865, 'NIR'),
                         (1610, 'SWIR1'),
                         (2200, 'SWIR2')]:
            sh = wb.sheet_by_name(bname)

            wav, srf = [], []

            i=0
            while True:
                i += 1
                try:
                    wav.append(sh.cell(i, 0).value)
                    srf.append(sh.cell(i, 1).value)
                except IndexError:
                    break

            wav, srf = np.array(wav), np.array(srf)

            self.K_OZ[b] = np.trapezoid(k_oz(wav)*srf*F0(wav))/np.trapezoid(srf*F0(wav))

        self.K_NO2 = {
                440: 0.,
                480: 0.,
                560: 0.,
                655: 0.,
                865: 0.,
                1610: 0.,
                2200: 0.,
                }

        self.band_cloudmask = 865

        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()

        # zero altitude, as v4 (the Level1 reader provides no altitude)
        self.dem = 'zero'

    def defaults_sgli(self):
        '''
        GCOM-C SGLI defaults (VNR Level1B)
        '''
        # eoread bands are the channels VN01 to VN11. VN07/VN08 (673.5 nm) and
        # VN10/VN11 (868.5 nm) are the high (ocean) and low (land) gain channels.
        self.bands_l1   = [380, 412, 443, 490, 530, 565, 673, 674, 763, 868, 869]
        self.bands_corr = [          443, 490, 530, 565, 673,           868     ]
        self.bands_oc   = [          443, 490, 530, 565, 673,           868     ]
        self.bands_rw   = [     412, 443, 490, 530, 565, 673,           868, 869]

        self.srf_getter = 'eotools.srf.get_SRF_sgli'
        self.srf_getter_arg = 'VN'

        self.calib = None
        self.band_cloudmask = 868
        self.dem = 'zero'

        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()

    def defaults_venus(self):
        '''
        VENµS defaults (v5 only)
        '''
        # eoread bands are B1-B12. B5 and B6 are both centered at 620 nm: B6
        # is named 621 (not used).
        self.bands_l1 =   [420,443,490,555,620,621,667,702,742,782,865,910]
        self.bands_corr = [    443,490,555,620,    667,    742,782,865    ]
        self.bands_oc   = [    443,490,555,620,    667,    742,782,865    ]
        self.bands_rw   = [420,443,490,555,620,    667,    742,782,865    ]
        self.band_cloudmask = 865
        self.calib = None

        # DEM source
        self.dem = "copernicus"

        # GSW land mask, at full resolution
        self.gsw_agg = 1

        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()

    def defaults_hypso(self):
        self.split_bands = False  # hyperspectral
        # hypso_bands = [
        #     379, 383, 386, 390, 393, 397, 401, 404, 408, 411, 415, 418, 422, 425,
        #     429, 432, 436, 439, 443, 446, 450, 453, 457, 460, 464, 467, 471, 474,
        #     478, 481, 485, 488, 492, 495, 499, 502, 506, 509, 513, 516, 520, 523,
        #     526, 530, 533, 537, 540, 544, 547, 551, 554, 558, 561, 565, 568, 572,
        #     575, 579, 582, 585, 589, 592, 596, 599, 603, 606, 610, 613, 617, 620,
        #     623, 627, 630, 634, 637, 641, 644, 648, 651, 654, 658, 661, 665, 668,
        #     672, 675, 678, 682, 685, 689, 692, 696, 699, 702, 706, 709, 713, 716,
        #     719, 723, 726, 730, 733, 737, 740, 743, 747, 750, 754, 757, 760, 764,
        #     767, 771, 774, 777, 781, 784, 787, 791]
        hypso_bands_rw = [
                                        401, 404, 408, 411, 415, 418, 422, 425,
            429, 432, 436, 439, 443, 446, 450, 453, 457, 460, 464, 467, 471, 474,
            478, 481, 485, 488, 492, 495, 499, 502, 506, 509, 513, 516, 520, 523,
            526, 530, 533, 537, 540, 544, 547, 551, 554, 558, 561, 565, 568, 572,
            575, 579, 582, 585, 589, 592, 596, 599, 603, 606, 610, 613, 617, 620,
            623, 627, 630, 634, 637, 641, 644, 648, 651, 654, 658, 661, 665, 668,
            672, 675, 678, 682, 685, 689, 692, 696, 699, 702, 706, 709, 713, 716,
            719, 723, 726, 730, 733, 737, 740, 743, 747, 750, 754, 757, 760, 764,
            767, 771, 774, 777, 781, 784, 787, 791]
        hypso_bands_corr = [

                                        450, 453, 457, 460, 464, 467, 471, 474,
            478, 481, 485, 488, 492, 495, 499, 502, 506, 509, 513, 516, 520, 523,
            526, 530, 533, 537, 540, 544, 547, 551, 554, 558, 561, 565, 568, 572,
            575, 579, 582, 585, 589, 592, 596, 599, 603, 606, 610, 613, 617, 620,
            623, 627, 630, 634, 637, 641, 644, 648, 651, 654, 658, 661,
            
            
                                781, 784, 787, 791]
        self.bands_corr = hypso_bands_corr
        self.bands_oc = hypso_bands_corr
        self.bands_rw = hypso_bands_rw
        self.band_cloudmask = 791
        self.gsw_agg = 8
        self.calib = None
        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()
    

    def defaults_hawkeye(self):
        """
        Defaults for SeaHawk Hawkeye
        """
        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary=Ancillary_NASA()
        self.bands_corr=[     447, 488, 510, 556, 670, 752, 867]
        self.bands_oc=  [     447, 488, 510, 556, 670, 752, 867]
        self.bands_rw=  [412, 447, 488, 510, 556, 670, 752, 867]
        self.calib=None
        self.srf_getter="eotools.srf.get_SRF_NASA"
        self.srf_getter_arg="seahawk1_hawkeye"
        self.band_cloudmask=867
        # the L1C provides the nominal wavelengths: use the central wavelengths
        # integrated over the SRF
        self.cwav_from_srf = True

        # DEM source (the L1C provides no altitude)
        self.dem = "copernicus"


    def defaults_pace_oci(self):
        self.split_bands = False  # hyperspectral

        def filter_pace_bands(A: List) -> List:
            return [
                x
                for x in A
                # avoid overlap between blue and red bands https://pace.oceansciences.org/about_pace_data.htm
                if (not 590 < x < 610)
                # avoid SWIR bands
                and (x < 1200)
                # avoid LUT limitation
                and x > 400
            ]

        def filter_pace_bands_ac(A: List) -> List:
            """
            From a list of bands, return which bands are used for atmospheric correction

            Only O3 and NO2 are corrected before the Polymer fit: OCI bands
            (5 nm FWHM, 2.5 nm sampling) affected by O2, O2-O2 (O4) and H2O
            absorption are excluded. The windows below exclude the bands whose
            two-way O2 x H2O transmission is lower than 0.99, for a US standard
            atmosphere and an air mass of 3 (GATIAB/CKDMIP transmission
            convolved with a 5 nm gaussian SRF): O4 ~477 nm, H2O/O4 ~570-590 nm,
            O2-gamma and H2O ~628-655 nm, O2-B and H2O ~690-730 nm, O2-A,
            H2O ~820 nm, H2O ~940 nm (the 1038 nm SWIR band, 80 nm wide, is
            also affected by H2O).

            The fit starts at 420 nm. Starting at 450 nm, the water reflectance
            below 450 nm is an extrapolation of the atmospheric model, which
            overestimates the blue water reflectance in absorbing waters (Lake
            Leman, vs WISPstation and OLCI). Including the 400-415 nm bands
            degrades the blue water reflectance in clear waters (Mediterranean,
            vs OLCI and NASA l2gen).
            band_cloudmask=859 is read from the full-band Rprime, not from the
            AC band set.
            """
            return [
                x
                for x in A
                if (not x < 420)
                and (not 474 <= x <= 479)   # O4 477 nm
                and (not 565 <= x <= 590)   # H2O + O4 ~577 nm
                and (not 620 <= x <= 659)   # O2-gamma 628 nm, H2O ~650 nm
                and (not 683 <= x <= 743)   # O2-B, H2O ~720 nm
                and (not 755 <= x <= 771)   # O2-A
                and (not 786 <= x <= 854)   # H2O ~820 nm
                and (not x >= 884)          # H2O ~940 nm, 1038 nm SWIR band
            ]

        self.bands_l1 = pace_bands_l1
        self.bands_corr = filter_pace_bands_ac
        self.bands_oc = filter_pace_bands_ac
        self.bands_rw = filter_pace_bands
        self.calib = None
        self.band_cloudmask = 859

        from eoread.ancillary.nasa import Ancillary_NASA
        self.ancillary = Ancillary_NASA()

    def bands_read(self):
        assert (np.diff(self.bands_corr) > 0).all()
        assert (np.diff(self.bands_oc) > 0).all()
        assert (np.diff(self.bands_rw) > 0).all()
        bands_read = set(self.bands_corr)
        bands_read = bands_read.union(self.bands_oc)
        bands_read = bands_read.union(self.bands_rw)
        return sorted(bands_read)

    def preprocess(self, l1):
        '''
        This method is executed after params initialization
        '''
        #
        # initialize external mask
        #
        if self.external_mask is not None:
            if isinstance(self.external_mask, str) and self.external_mask.endswith(".nc"):
                import xarray as xr
                with xr.open_dataset(self.external_mask) as ds:
                    self.external_mask = ds["mask"].values
            elif isinstance(self.external_mask, str):
                # read external mask
                hdf = SD(self.external_mask)
                self.external_mask = hdf.select('mask').get()
            elif isinstance(self.external_mask, np.ndarray):
                pass
            else:
                raise Exception('external_mask should be a hdf filename containing a mask dataset, or a numpy array, or None')

            # check external mask size
            assert (l1.height, l1.width) == self.external_mask.shape, \
                    'Error, product shape is {} but external mask shape is {}'.format( (l1.width, l1.height), self.external_mask.shape)


    def print_info(self):
        print(self.__class__)
        for k, v in self.items():
            print('*', k,':', v)

    def update(self, **kwargs):
        self.__dict__['_odict'].update(kwargs)

    def __getattr__(self, key):
        try:
            return self.__dict__['_odict'][key]
        except KeyError:
            # AttributeError (not KeyError) so that hasattr and getattr with a
            # default work on undefined parameters
            raise AttributeError(key) from None

    def __setattr__(self, key, value):
        self.__dict__['_odict'][key] = value

    def asdict(self):
        return self.__dict__['_odict']

    def items(self):
        return self.__dict__['_odict'].items()

    def __getstate__(self):
        # make this class picklable
        return dict(self.__dict__['_odict'])

    def __setstate__(self, state):
        # make this class picklable
        self.__dict__['_odict'] = state

    def finalize(self):

        if isinstance(self.weights_corr, str):
            raise ValueError(
                "String expressions for 'weights_corr' are not allowed; "
                "pass a numeric sequence or callable."
            )
        if hasattr(self.weights_corr, '__call__'):
            self.weights_corr = self.weights_corr(self.bands_corr)

        if isinstance(self.weights_oc, str):
            raise ValueError(
                "String expressions for 'weights_oc' are not allowed; "
                "pass a numeric sequence or callable."
            )
        if hasattr(self.weights_oc, '__call__'):
            self.weights_oc = self.weights_oc(self.bands_oc)

        # number of terms in the model
        if self.atm_model == 'none':
            self.Ncoef = 0
        else:
            self.Ncoef = self.atm_model.count(',')+1


