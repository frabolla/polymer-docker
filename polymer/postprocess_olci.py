#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
Add the STREAK and CLOUD_EDGE flags to OLCI by post-processing.
"""

from argparse import ArgumentParser
from pathlib import Path
from shutil import move
from tempfile import TemporaryDirectory

import numpy as np
import xarray as xr
from scipy import ndimage

from polymer.common import L2FLAGS, L2FLAGS_POLYMER


def kmeans1d(values, k=8):
    """
    Optimal 1-D k-means clustering (numpy only)

    Returns one integer cluster label per input value. Labels are assigned in
    ascending order of the values: cluster 0 holds the lowest values.

    In one dimension the optimal k-means partition is contiguous along the
    sorted values, so the exact optimum is found by dynamic programming:

        D[j, i] = min over s of D[j-1, s] + SSE(vs[s:i])

    where vs are the sorted values and SSE(vs[s:i]) is the squared error of
    fitting the block vs[s:i] with its mean. The argmin of this recurrence is
    monotone in i (the cost satisfies the quadrangle inequality), so each row
    is evaluated with divide-and-conquer optimization in O(n log n) instead
    of O(n^2).

    The result is fully deterministic (unlike sklearn.cluster.KMeans, whose
    random initialization yields a different local optimum from one run to
    another) and equal to the global optimum, not just a local one.

    When there are no more than `k` distinct values, each distinct value is
    assigned its own cluster.

    This is the reference implementation: polymer.kmeans1d.kmeans1d_c (the
    compiled version of the same recurrence) returns bit-identical labels but
    is ~40x faster on large components, since it evaluates the divide-and-
    conquer in C instead of with one numpy call per node.
    """
    v = np.asarray(values, dtype='float64')
    if v.ndim != 1:
        raise ValueError('kmeans1d expects a 1-D array')
    n = v.size
    if n < k:
        raise ValueError(f'kmeans1d: need at least k={k} values, got {n}')

    order = np.argsort(v, kind='stable')
    inv = np.empty(n, dtype=np.intp)
    inv[order] = np.arange(n)
    vs = v[order]

    ku = np.unique(vs)
    if ku.size <= k:
        # one cluster per distinct value (labels in ascending value order)
        return np.searchsorted(ku, vs)[inv]

    P = np.concatenate(([0.0], np.cumsum(vs)))
    Q = np.concatenate(([0.0], np.cumsum(vs*vs)))

    def cost(s, i):
        # SSE of fitting vs[s:i] with its mean (s is an array, i a scalar)
        m = i - s
        return (Q[i] - Q[s]) - (P[i] - P[s])**2/m

    INF = np.inf
    prev = np.full(n + 1, INF)
    prev[0] = 0.0
    cut = []
    for j in range(1, k + 1):
        cur = np.full(n + 1, INF)
        arg = np.zeros(n + 1, dtype=np.intp)
        # divide-and-conquer over i in [j, n], candidate s in [j-1, i-1]
        stack = [(j, n, j - 1, n - 1)]
        while stack:
            iLo, iHi, optL, optH = stack.pop()
            if iLo > iHi:
                continue
            mid = (iLo + iHi)//2
            s = np.arange(max(optL, j - 1), min(mid - 1, optH) + 1)
            vals = prev[s] + cost(s, mid)
            im = int(np.argmin(vals))       # ties -> lowest s (deterministic)
            cur[mid] = vals[im]
            arg[mid] = int(s[im])
            stack.append((iLo, mid - 1, optL, arg[mid]))
            stack.append((mid + 1, iHi, arg[mid], optH))
        cut.append(arg)
        prev = cur

    # backtrack the (k-1) internal boundaries of the optimal partition
    bnd = np.zeros(k + 1, dtype=np.intp)
    bnd[k] = n
    for j in range(k, 1, -1):
        bnd[j - 1] = int(cut[j - 1][bnd[j]])

    lab_s = np.searchsorted(bnd[1:k], np.arange(n), side='right')
    return lab_s[inv]


try:
    # compiled version of kmeans1d (bit-identical, much faster) ; used by
    # olci_streak_mask below when the extension is built
    from polymer.kmeans1d import kmeans1d_c as _kmeans1d
except ImportError:  # source checkout without the compiled extensions
    _kmeans1d = kmeans1d


def invalid(A, sign=1, mask=None, thres=-1):
    """
    sign = 1 for interior, -1 for exterior
    """

    if mask is None:
        logchl = A
    else:
        logchl = A.copy()
        logchl[mask] = np.nan
    diff1 = logchl[1:,:] - logchl[:-1,:]
    diff2 = logchl[:,1:] - logchl[:,:-1]

    edges = np.zeros_like(logchl, dtype='bool')
    edges[1:, :]  =  sign*diff1 < thres
    edges[:-1,:] |= -sign*diff1 < thres
    edges[:, 1:] |=  sign*diff2 < thres
    edges[:,:-1] |= -sign*diff2 < thres

    return edges


def false_detection(mask_out, A):
    """
    Try to identify false detection

    => The edge of `mask_out` must be quite similar to A
    """
    kern = np.ones((3, 3), dtype='int')
    edge = mask_out & (~ndimage.binary_erosion(mask_out, kern))
    return 0.2*edge.sum() > (edge & A).sum()


def _false_detection_box(flat_idx, inval, ny, nx):
    """
    false_detection restricted to the bounding box of `flat_idx` (flat pixel
    indices), padded by 1 px.

    Exact: binary_erosion with a 3x3 kernel only looks one pixel away, and the
    flagged pixels are at least 1 px inside the window, so erosion values there
    are identical to the full-array computation (out-of-window/out-of-grid
    pixels are False in both cases). `edge` is zero outside the window, so the
    sums are identical too.
    """
    if flat_idx.size == 0:
        return False
    rows = flat_idx // nx
    cols = flat_idx - rows*nx
    y0 = max(int(rows.min()) - 1, 0)
    y1 = min(int(rows.max()) + 2, ny)
    x0 = max(int(cols.min()) - 1, 0)
    x1 = min(int(cols.max()) + 2, nx)

    cur = np.zeros((y1-y0)*(x1-x0), dtype='bool')
    cur[(rows - y0)*(x1-x0) + (cols - x0)] = True
    cur = cur.reshape(y1-y0, x1-x0)
    kern = np.ones((3, 3), dtype='int')
    edge = cur & ~ndimage.binary_erosion(cur, kern)
    return 0.2*edge.sum() > (edge & inval[y0:y1, x0:x1]).sum()


def olci_streak_mask(logchl,
                     mask=None,
                     size=50,
                     ):
    """
    Compute the OLCI streak mask from `logchl`

    `mask` indicates invalid pixels.

    Same result as the original per-feature loop, but much faster:

    - the box dilation of radius `size` is computed as two separable line
      dilations (the Minkowski sum of the two lines is the square box) instead
      of one binary_dilation with a (2*size+1)**2 structure;
    - the valid pixels are gathered once and grouped by connected component
      with a stable argsort, instead of one full-array comparison per feature;
    - the clustering uses the compiled kmeans1d_c when available (bit-identical
      to kmeans1d, ~40x faster on large components);
    - the false-detection test is evaluated on each component's bounding box
      (padded by 1 px), which is exact for a 3x3 erosion.
    """
    if mask is None:
        mask=np.isnan(logchl) | (logchl > 1.7)
    inval = invalid(logchl, sign=1, mask=mask)

    # box dilation of radius `size`, as two separable line dilations
    dilated = ndimage.binary_dilation(
        ndimage.binary_dilation(
            inval, structure=np.ones((2*size+1, 1), dtype=bool)),
        structure=np.ones((1, 2*size+1), dtype=bool))

    labels, nfeat = ndimage.label(dilated)
    mask_out = np.zeros_like(inval)
    if nfeat == 0:
        return mask_out

    ny, nx = logchl.shape
    flat_labels = labels.ravel()

    # valid pixels inside the dilated invalid regions, grouped by component ;
    # the stable sort keeps the raster order within each component, as in the
    # original implementation
    pix = np.flatnonzero((flat_labels > 0) & (~mask).ravel())
    if pix.size == 0:
        return mask_out
    comp = flat_labels[pix]
    vals_all = logchl.ravel()[pix]
    inval_all = inval.ravel()[pix]

    order = np.argsort(comp, kind='stable')
    comp_s = comp[order]
    starts = np.flatnonzero(np.diff(comp_s) != 0) + 1
    bounds = np.concatenate(([0], starts, [comp_s.size]))

    out_flat = mask_out.ravel()
    for c0, c1 in zip(bounds[:-1], bounds[1:]):
        o = order[c0:c1]
        vals = vals_all[o]
        if vals.size < 8:
            # skip when there are too few pixels
            continue

        lab = _kmeans1d(vals, k=8)

        # select labels in `inval`
        inv = inval_all[o]
        count_labels = np.bincount(lab[inv], minlength=8)
        num_labels = int(count_labels.sum())
        bad_labels = np.flatnonzero(
            count_labels > max(1, num_labels*0.1))
        if bad_labels.size == 0:
            continue

        idx = pix[o][np.isin(lab, bad_labels)]
        if _false_detection_box(idx, inval, ny, nx):
            continue

        out_flat[idx] = 1

    return mask_out


def olci_cloud_edge_mask(flags,
                         kernel=(13, 13),
                         ):
    """
    OLCI cloud-edge mask from the product flags

    Computes:

        cloud_edge = ANOMALY_RWMOD_BLUE & dilate(CLOUD_BASE, kernel)

    i.e. pixels flagged as an anomaly in the blue band (Rw - Rwmod > 0.005 at
    the solver level) that lie within `kernel` of a CLOUD_BASE pixel. No other
    L2 quality flag is used.

    - flags: product flag values (integer array)
    - kernel: dilation kernel size HxW applied to CLOUD_BASE (default
      (13, 13), i.e. 6 px on each side). Use odd sizes: an even size can not be
      centered and extends one pixel further on one side.

    The box dilation is computed as two separable line dilations (the
    Minkowski sum of a vertical and a horizontal line is the box), which gives
    the same result as a single dilation with the HxW box, much faster.
    """
    cloud_base = (flags & L2FLAGS['CLOUD_BASE']) != 0
    anomaly = (flags & L2FLAGS_POLYMER['ANOMALY_RWMOD_BLUE']) != 0
    kh, kw = kernel
    halo = ndimage.binary_dilation(cloud_base,
                                   structure=np.ones((kh, 1), dtype=bool))
    halo = ndimage.binary_dilation(halo,
                                   structure=np.ones((1, kw), dtype=bool))
    return anomaly & halo


# OLCI full-swath width in pixels, per resolution
OLCI_WIDTH = {'RR': 1217, 'FR': 4865}

# CLOUD_EDGE halo kernel per resolution: 6 px on each side at reduced
# resolution (RR, 1.2 km) and 24 px at full resolution (FR, 300 m), i.e. the
# same physical half-width of ~7.2 km
OLCI_CLOUD_EDGE_KERNEL = {'RR': (13, 13), 'FR': (49, 49)}


def _olci_kernel(filename: Path,
                 shape: tuple[int, int] | None = None) -> tuple[int, int]:
    """
    CLOUD_EDGE halo kernel size for the OLCI resolution of a product

    The resolution is detected from the scene name (_ERR / _EFR) or, if the
    name does not tell, from the image width `shape[1]` (full swath: 1217 px
    in RR, 4865 px in FR). See OLCI_CLOUD_EDGE_KERNEL.
    """
    name = Path(filename).name.upper()
    if '_ERR' in name:
        return OLCI_CLOUD_EDGE_KERNEL['RR']
    if '_EFR' in name:
        return OLCI_CLOUD_EDGE_KERNEL['FR']
    if shape is not None:
        for res, width in OLCI_WIDTH.items():
            if shape[1] == width:
                return OLCI_CLOUD_EDGE_KERNEL[res]
    raise ValueError(
        f'cannot determine the OLCI resolution of {name!r} (shape {shape}) ; '
        'pass the CLOUD_EDGE kernel explicitly')


def _flag_varname(ds: xr.Dataset) -> str:
    """Name of the product flag variable ('flags' or legacy 'bitmask')"""
    if 'flags' in ds.data_vars:
        return 'flags'
    if 'bitmask' in ds.data_vars:
        return 'bitmask'
    raise ValueError('product contains neither "flags" nor "bitmask"')


def _set_flag_bit(ds: xr.Dataset, varname: str, bit: int, name: str,
                  mask: np.ndarray) -> None:
    """
    Set the flag `bit` where `mask` is True in ds[varname] (in place), and
    register it in the variable attributes.

    Handles both CF flag variables (flag_meanings/flag_masks) and the legacy
    'description' attribute, as well as CF-decoded values (float with NaN at
    the fill value).
    """
    fv = ds[varname]
    vals = fv.values
    attrs = dict(fv.attrs)

    if np.issubdtype(vals.dtype, np.floating):
        # CF decoding: integer values as float, NaN where _FillValue
        fillval = int(fv.encoding.get('_FillValue', -32768))
        ok = ~np.isnan(vals)
        out = np.full(vals.shape, fillval, dtype='int16')
        out[ok] = np.bitwise_or(vals[ok].astype('int16'),
                                (bit*mask[ok]).astype('int16'))
        da = xr.DataArray(out, dims=fv.dims, name=varname, attrs=attrs)
        da.encoding = {'_FillValue': fillval, 'dtype': 'int16'}
        ds[varname] = da
    else:
        ds[varname].values = np.bitwise_or(
            vals, (bit*mask).astype(vals.dtype))

    if 'flag_meanings' in attrs:
        meanings = attrs['flag_meanings'].split()
        masks = [int(x) for x in np.atleast_1d(attrs.get('flag_masks', []))]
        if bit not in masks:
            meanings.append(name)
            masks.append(bit)
        ds[varname].attrs['flag_meanings'] = ' '.join(meanings)
        # CF: flag_masks must have the same type as the flag variable
        ds[varname].attrs['flag_masks'] = np.array(
            masks, dtype=ds[varname].encoding.get('dtype', ds[varname].dtype))
    elif 'description' in attrs:
        desc = attrs['description']
        if f'{name}:' not in desc:
            ds[varname].attrs['description'] = desc + f', {name}:{bit}'


def _netcdf_encoding(ds: xr.Dataset, compress: bool) -> dict | None:
    """
    netCDF encoding for writing `ds`

    The encoding passed to to_netcdf replaces the encoding of each variable,
    so the on-disk representation read from the input product (_FillValue,
    dtype, scale_factor, add_offset) is carried over explicitly, and zlib
    compression is added on top of it when `compress` is set.
    """
    if not compress:
        return None
    keep = ('_FillValue', 'dtype', 'scale_factor', 'add_offset')
    encoding = {}
    for var in ds.data_vars:
        enc = {k: v for k, v in ds[var].encoding.items() if k in keep}
        enc.update(zlib=True, complevel=5)
        encoding[var] = enc
    return encoding


def olci_postprocess(filename: Path, dir_out: Path,
                     size: int | None = 50,
                     kernel: str | tuple[int, int] | None = 'auto',
                     datasets: list[str] | None = None,
                     compress: bool = True) -> None:
    """
    Add the OLCI STREAK and CLOUD_EDGE flags to `filename` and write it back
    to `dir_out`.

    - STREAK (value 8192): chlorophyll-a streak mask computed from the
      `logchl` variable of the product (see olci_streak_mask). The input
      product must therefore contain logchl ; it has to be generated with
      logchl in the outputs, e.g.::

          run_polymer(file, dir_out=..., outputs='named',
                      outputs_names=['logchl', 'flags'])

    - CLOUD_EDGE (value 8): pixels flagged ANOMALY_RWMOD_BLUE that lie within
      `kernel` of a CLOUD_BASE pixel (see olci_cloud_edge_mask). Only the
      flag variable is needed.

    The flags are stored in the product flag variable ('flags', or legacy
    'bitmask'); the variable attributes are updated accordingly.

    - filename: input Polymer OLCI L2 product
    - dir_out: output directory (created if needed)
    - size: streak edge dilation half-size, passed to olci_streak_mask ; None
      disables STREAK (default 50)
    - kernel: CLOUD_EDGE halo dilation kernel size HxW applied to CLOUD_BASE ;
      'auto' selects 13x13 for reduced resolution (RR) and 49x49 for full
      resolution (FR), detected from the scene name or the image width (see
      OLCI_CLOUD_EDGE_KERNEL) ; None disables CLOUD_EDGE (default 'auto')
    - datasets: list of output datasets. Default: all datasets.
    - compress: activate file compression
    """
    bit_streak = L2FLAGS_POLYMER['STREAK']
    bit_ce = L2FLAGS_POLYMER['CLOUD_EDGE']

    dir_out.mkdir(parents=True, exist_ok=True)
    target = dir_out/filename.name
    if target.exists():
        raise IOError(f'Error: file {target} exists')

    print('Applying OLCI post-processing:', filename)
    print('                           -->', target)

    ds = xr.open_dataset(str(filename))

    varname = _flag_varname(ds)
    vals = ds[varname].values
    if np.issubdtype(vals.dtype, np.floating):
        # CF decoding: integer values as float, NaN where _FillValue
        flags = np.where(np.isnan(vals), 0, vals).astype('int16')
    else:
        flags = vals.astype('int16', copy=False)

    if size is None:
        smask = None
    else:
        if 'logchl' not in ds.data_vars:
            raise ValueError(
                'product does not contain "logchl" ; regenerate it with '
                "run_polymer(..., outputs='named', "
                "outputs_names=['logchl', 'flags'])")
        smask = olci_streak_mask(ds['logchl'].values, size=size)
        print(f'STREAK: {int(smask.sum())} px')

    if kernel == 'auto':
        kernel = _olci_kernel(filename, flags.shape)
    if kernel is None:
        ceflag = None
    else:
        ceflag = olci_cloud_edge_mask(flags, kernel=kernel)
        print(f'CLOUD_EDGE: {int(ceflag.sum())} px')

    if smask is not None:
        _set_flag_bit(ds, varname, bit_streak, 'STREAK', smask)
    if ceflag is not None:
        _set_flag_bit(ds, varname, bit_ce, 'CLOUD_EDGE', ceflag)

    if datasets is not None:
        ds = ds[datasets]

    with TemporaryDirectory() as tmpdir:
        target_tmp = Path(tmpdir)/filename.name
        ds.to_netcdf(target_tmp, encoding=_netcdf_encoding(ds, compress))
        ds.close()
        move(target_tmp, target)


if __name__ == '__main__':
    def _pair(s: str) -> tuple[int, int] | None:
        if s.lower() == 'none':
            return None
        h, w = s.lower().split('x')
        return int(h), int(w)

    ap = ArgumentParser(
        description='Add the OLCI STREAK and CLOUD_EDGE flags to a Polymer '
                    'L2 product')
    ap.add_argument('filename', type=Path, help='input Polymer L2 product')
    ap.add_argument('dir_out', type=Path, help='output directory (created if needed)')
    ap.add_argument('--size', default='50',
                    help='streak edge dilation half-size ; "none" disables '
                         'STREAK (default: 50)')
    ap.add_argument('--kernel', default='auto',
                    help='CLOUD_EDGE halo kernel size HxW applied to CLOUD_BASE '
                         '; "auto" selects 13x13 for RR and 49x49 for FR from '
                         'the scene name or image width, "none" disables '
                         'CLOUD_EDGE (default: auto)')
    ap.add_argument('--datasets', default=None,
                    help='comma-separated list of output datasets (default: all)')
    ap.add_argument('--no-compress', action='store_true',
                    help='disable netCDF compression (on by default)')
    args = ap.parse_args()

    size = None if args.size.lower() == 'none' else int(args.size)
    kernel = 'auto' if args.kernel.lower() == 'auto' else _pair(args.kernel)
    datasets = [d.strip() for d in args.datasets.split(',')] if args.datasets is not None else None

    olci_postprocess(
        args.filename,
        args.dir_out,
        size=size,
        kernel=kernel,
        datasets=datasets,
        compress=not args.no_compress,
    )
