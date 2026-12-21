"""
Tests for the OLCI post-processing (polymer.postprocess_olci)
"""
from pathlib import Path

import netCDF4
import numpy as np
import pytest
import xarray as xr

from scipy import ndimage

from polymer import postprocess_olci as pp


def _legacy_product(path: Path, ny=60, nx=50, seed=0) -> Path:
    """
    Small product with the legacy 'bitmask' variable (int16 on disk with
    _FillValue, 'description' attribute), plus logchl and one Rw band.
    """
    rng = np.random.default_rng(seed)
    flags = np.zeros((ny, nx), dtype='int16')
    flags[:5, :] = -32767                      # fill
    flags[10:14, 10:14] = 2                    # CLOUD_BASE
    logchl = (-0.5 + 0.05*rng.normal(size=(ny, nx))).astype('float32')
    logchl[30:33, 5:45] -= 1.5                 # a streak
    logchl[:5, :] = np.nan
    ds = xr.Dataset({
        'bitmask': (('height', 'width'), flags, {
            'description': 'LAND:1, CLOUD_BASE:2, L1_INVALID:4',
            'bitmask_reject': 'bitmask & 1023 != 0'}),
        'logchl': (('height', 'width'), logchl),
        'Rw443': (('height', 'width'), rng.uniform(size=(ny, nx)).astype('float32')),
    })
    ds.to_netcdf(path, encoding={'bitmask': {'_FillValue': -32767}})
    return path


def _cf_product(path: Path, ny=60, nx=50) -> Path:
    """Small product with the CF 'flags' variable (uint16, no fill value)"""
    flags = np.zeros((ny, nx), dtype='uint16')
    flags[10:14, 10:14] = 2
    ds = xr.Dataset({
        'flags': (('y', 'x'), flags, {
            'flag_meanings': 'LAND CLOUD_BASE L1_INVALID',
            'flag_masks': np.array([1, 2, 4], dtype='uint16')}),
        'logchl': (('y', 'x'), np.full((ny, nx), -0.5, dtype='float32')),
    })
    ds.to_netcdf(path)
    return path


def test_set_flag_bit_legacy(tmp_path):
    ds = xr.open_dataset(_legacy_product(tmp_path/'in.nc'))
    assert ds['bitmask'].dtype.kind == 'f'     # CF-decoded
    mask = np.zeros(ds['bitmask'].shape, dtype=bool)
    mask[20, 20] = True
    pp._set_flag_bit(ds, 'bitmask', 8192, 'STREAK', mask)
    bm = ds['bitmask']
    assert bm.dtype == np.int16
    assert bm.encoding['_FillValue'] == -32767
    assert bm.values[20, 20] == 8192
    assert bm.values[11, 11] == 2
    assert (bm.values[:5] == -32767).all()
    assert bm.attrs['description'].endswith(', STREAK:8192')
    # idempotent registration
    pp._set_flag_bit(ds, 'bitmask', 8192, 'STREAK', mask)
    assert bm.attrs['description'].count('STREAK') == 1


def test_set_flag_bit_cf(tmp_path):
    ds = xr.open_dataset(_cf_product(tmp_path/'in.nc'))
    mask = np.zeros(ds['flags'].shape, dtype=bool)
    mask[0, 0] = True
    pp._set_flag_bit(ds, 'flags', 8192, 'STREAK', mask)
    fl = ds['flags']
    assert fl.dtype == np.uint16
    assert fl.values[0, 0] == 8192
    assert fl.attrs['flag_meanings'] == 'LAND CLOUD_BASE L1_INVALID STREAK'
    assert fl.attrs['flag_masks'].tolist() == [1, 2, 4, 8192]
    # CF: flag_masks has the type of the flag variable
    assert fl.attrs['flag_masks'].dtype == np.uint16


@pytest.mark.parametrize('compress', [True, False])
def test_write_keeps_fill_value(tmp_path, compress):
    """The written flag variable keeps its dtype and _FillValue"""
    src = _legacy_product(tmp_path/'in.nc')
    ds = xr.open_dataset(src)
    pp._set_flag_bit(ds, 'bitmask', 8192, 'STREAK',
                     np.zeros(ds['bitmask'].shape, dtype=bool))
    out = tmp_path/'out.nc'
    ds.to_netcdf(out, encoding=pp._netcdf_encoding(ds, compress))
    ds.close()

    with netCDF4.Dataset(out) as nc:
        v = nc['bitmask']
        assert v.dtype == np.int16
        assert v._FillValue == -32767
        assert v.filters()['zlib'] == compress
    with xr.open_dataset(out) as d:
        assert np.isnan(d['bitmask'].values[:5]).all()


def test_streak_postprocess_roundtrip(tmp_path):
    src = _legacy_product(tmp_path/'in.nc')
    pp.olci_postprocess(src, tmp_path/'out', size=5, kernel=None)
    out = tmp_path/'out'/src.name
    with netCDF4.Dataset(out) as nc:
        nc.set_auto_mask(False)
        bm = nc['bitmask']
        assert bm._FillValue == -32767
        vals = bm[:]
    with netCDF4.Dataset(src) as nc:
        nc.set_auto_mask(False)
        vin = nc['bitmask'][:]
    # only the STREAK bit may change, and never on fill pixels
    assert ((vals & ~8192) == vin).all()
    assert (vals[:5] == -32767).all()
    with xr.open_dataset(out) as d, xr.open_dataset(src) as s:
        np.testing.assert_array_equal(d['Rw443'].values, s['Rw443'].values)


@pytest.mark.parametrize('kernel', [(13, 13), (49, 49), (12, 12), (5, 9)])
def test_cloud_edge_separable_equals_box(kernel):
    rng = np.random.default_rng(1)
    flags = np.where(rng.random((300, 260)) < 0.002, 2, 0).astype('int16')
    flags |= np.where(rng.random(flags.shape) < 0.5, 4096, 0).astype('int16')
    ref = ((flags & 4096) != 0) & ndimage.binary_dilation(
        (flags & 2) != 0, structure=np.ones(kernel, dtype=bool))
    np.testing.assert_array_equal(pp.olci_cloud_edge_mask(flags, kernel), ref)


def test_cloud_edge_centered():
    flags = np.full((41, 41), 4096, dtype='int16')    # ANOMALY everywhere
    flags[20, 20] |= 2                                # one CLOUD_BASE pixel
    ce = pp.olci_cloud_edge_mask(flags, kernel=(13, 13))
    rows, cols = np.nonzero(ce)
    assert (rows.min(), rows.max(), cols.min(), cols.max()) == (14, 26, 14, 26)
    # no ANOMALY: no CLOUD_EDGE
    assert not pp.olci_cloud_edge_mask(flags & 2, kernel=(13, 13)).any()


def test_olci_kernel():
    RR, FR = pp.OLCI_CLOUD_EDGE_KERNEL['RR'], pp.OLCI_CLOUD_EDGE_KERNEL['FR']
    assert RR == (13, 13) and FR == (49, 49)
    assert pp._olci_kernel('S3A_OL_1_ERR____2025_xxx.SEN3.polymer.nc') == RR
    assert pp._olci_kernel('/a/S3B_OL_1_EFR____2025_xxx.polymer.nc') == FR
    assert pp._olci_kernel('renamed.nc', (15000, 1217)) == RR
    assert pp._olci_kernel('renamed.nc', (4091, 4865)) == FR
    with pytest.raises(ValueError):
        pp._olci_kernel('renamed.nc', (100, 200))
    with pytest.raises(ValueError):
        pp._olci_kernel('renamed.nc')


def test_postprocess_cloud_edge_cf(tmp_path):
    src = _cf_product(tmp_path/'in.nc')
    with xr.open_dataset(src) as d:
        fl = d['flags'].values.copy()
    fl[8:16, 20:30] |= 4096           # ANOMALY, partly near the cloud
    fl[50:55, 40:45] |= 4096          # ANOMALY far from the cloud
    ds = xr.open_dataset(src).load()
    ds['flags'].values = fl
    ds.to_netcdf(tmp_path/'in2.nc')
    ds.close()

    pp.olci_postprocess(tmp_path/'in2.nc', tmp_path/'out', kernel=(5, 5))
    with xr.open_dataset(tmp_path/'out'/'in2.nc') as d:
        out = d['flags']
        assert out.dtype == np.uint16
        ce = (out.values & 8) != 0
        assert out.attrs['flag_meanings'].split()[-2:] == ['STREAK', 'CLOUD_EDGE']
        assert out.attrs['flag_masks'].dtype == np.uint16
    halo = np.zeros(ce.shape, dtype=bool)
    halo[8:16, 8:16] = True           # cloud 10:14 dilated by 2 px
    np.testing.assert_array_equal(ce, halo & ((fl & 4096) != 0))
    assert not ce[50:55, 40:45].any()
