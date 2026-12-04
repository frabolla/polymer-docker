import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path
from sys import argv
import numpy as np
import xarray as xr
from scipy import ndimage
from sklearn.cluster import KMeans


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


def streak_mask(logchl,
                mask=None,
                size=50,
                ):
    """
    Compute streak mask from `logchl`

    `mask` indicates valid pixels

    thres_low: mask is valid only when lower cluster has values lower than thres
    
    thres_high: don't consider high values
    """
    if mask is None:
        mask=np.isnan(logchl) | (logchl > 1.7)
    inval = invalid(logchl, sign=1, mask=mask)
    invalid_dilated = ndimage.binary_dilation(
        inval,
        structure=np.ones((1+2*size, 1+2*size)))
    labels, nfeat = ndimage.label(invalid_dilated)
    mask_out = np.zeros_like(inval)
    mask_out_current = np.zeros_like(inval)
    x, y = np.indices(mask_out.shape)
    nc = 12
    for ifeat in range(nfeat):
        ok = labels == ifeat+1

        nc = 8
        if (ok & ~mask).sum() < nc:
            # skip when there are too few pixels
            continue

        kmeans = KMeans(n_clusters=nc,
                        ).fit(
            logchl[ok & ~mask].reshape(-1, 1)
        )
        lab = kmeans.labels_

        # select labels in `inval`
        bad_labels = list(set(lab[inval[ok & ~mask]]))
        count_labels = Counter(lab[inval[ok & ~mask]])
        num_labels = sum(count_labels.values())
        bad_labels = np.array(
            [x for x in bad_labels
             if count_labels[x] > max(1, num_labels*0.1)])
        
        sel = np.in1d(lab, bad_labels)

        mask_out_current[:] = 0
        mask_out_current[
            x[(ok & ~mask)][sel],
            y[(ok & ~mask)][sel],
        ] = 1

        if false_detection(mask_out_current, inval):
            continue

        mask_out[mask_out_current] = 1

    return mask_out
            

def polymer_streak_mask(filename: Path, dir_out: Path,
                        datasets=None, compress=True):
    """
    Add streak mask to `filename` and write it back to `dir_out`
    
    - filename: input Polymer OLCI file
    - dir_out: directory for writing the output file
    - datasets: list of output datasets. Default: all datasets.
    - compress: activate file compression
    """
    t0 = datetime.now()
    target = dir_out/(filename.name)
    target_tmp = dir_out/(filename.name+'.tmp')
    if target.exists():
        raise IOError(f'Error: file {target} exists')
    
    print('Applying streak mask:', filename)
    print('                  -->', target)
    
    ds = xr.open_dataset(filename)

    logchl = ds.logchl.values
    # mask = (ds.bitmask.values.astype('int') & 1023) != 0
    smask = streak_mask(logchl)

    desc = ds.bitmask.attrs.get('description', '')
    desc += ', STREAK:8192'

    # Apply the streak bit with a bitwise OR, preserving the int16 dtype,
    # fill value and attributes (arithmetic on the CF-decoded bitmask would
    # upcast to float and drop the variable attributes).
    bm = ds['bitmask']
    vals = bm.values
    if np.issubdtype(vals.dtype, np.floating):
        # CF decoding: integer values as float, NaN where _FillValue
        fillval = int(bm.encoding.get('_FillValue', -32768))
        ok = ~np.isnan(vals)
        out = np.full(vals.shape, fillval, dtype='int16')
        out[ok] = np.bitwise_or(
            vals[ok].astype('int16'), 8192*smask[ok].astype('int16'))
    else:
        out = np.bitwise_or(
            vals.astype('int16'), 8192*smask.astype('int16'))
    da = xr.DataArray(
        out, dims=bm.dims, name='bitmask',
        attrs={**bm.attrs, 'description': desc},
    )
    da.encoding = {'_FillValue': fillval if np.issubdtype(vals.dtype,
                                                          np.floating)
                   else bm.encoding.get('_FillValue'),
                   'dtype': 'int16'}
    ds['bitmask'] = da

    if datasets is not None:
        ds = ds[datasets]

    encoding = {var: dict(zlib=True, complevel=5)
                for var in ds.data_vars} if compress else None

    ds.to_netcdf(
        target_tmp,
        encoding=encoding,
    )
    shutil.move(target_tmp, target)
    print(f'Done. It took {datetime.now() - t0}')


if __name__ == '__main__':
    polymer_streak_mask(argv[1], argv[2])
