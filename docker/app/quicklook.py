"""
PNG preview of a Polymer Level-2 product.

- make_png(path, out)            -> auto: water-reflectance RGB, else logchl, else
                                   the first informative 2D variable
- make_png(path, out, var=NAME)  -> map of that variable + a value histogram
- list_2d_vars(path)             -> names that can be shown as a map

Polymer's Level-2 NetCDF (polymer/level2_nc.py) has exactly two dimensions,
`height` and `width`; every variable is 2D. Multi-band datasets are written as
one 2D variable per band, named `<dataset><wavelength>` (e.g. `Rw443`, `Rw560`).
Band centres are not always the exact nominal wavelengths (hyperspectral sensors
such as PRISMA), so band lookup here matches the nearest wavelength within a
tolerance rather than requiring an exact name.
"""
from __future__ import annotations

import re

import numpy as np

import i18n

# Nominal wavelengths (nm) used for the auto RGB composite.
_RGB = {"r": 665, "g": 560, "b": 443}
# Datasets that hold water-leaving reflectance, most-preferred first. `Rw` is
# Polymer's default output; `rho_w_` / `rho_w` cover alternative configurations.
_RW_PREFIXES = ("Rw", "rho_w_", "rho_w")
# Largest band-centre offset (nm) still accepted when matching by nearest wavelength.
_WL_TOLERANCE = 20

_SPATIAL_DIMS = {"height", "width", "y", "x", "rows", "columns", "line", "column"}
# Variables that are 2D but not informative as a standalone preview map.
_UNINTERESTING = {"latitude", "longitude", "lat", "lon"}
# `<prefix><integer>` where the integer is a 3-4 digit wavelength in nm.
_BANDNAME_RE = re.compile(r"^(.+?)(\d{3,4})$")


def _open_hdf4(path: str):
    """Fallback HDF4 reader via pyhdf.SD, returning an in-memory xarray Dataset."""
    import xarray as xr
    from pyhdf.SD import SD, SDC

    sd = SD(path, SDC.READ)
    try:
        data_vars = {}
        for name, info in sd.datasets().items():
            dims_names, shape, _, _ = info
            if len(shape) != 2:
                continue
            sds = sd.select(name)
            raw = sds.get()
            attrs = sds.attributes()
            arr = np.asarray(raw, dtype="float32")
            fill = attrs.get("_FillValue")
            if fill is not None:
                arr = np.where(raw == fill, np.nan, arr)
            slope = attrs.get("slope") or attrs.get("scale_factor")
            intercept = attrs.get("intercept") or attrs.get("add_offset") or 0.0
            if slope is not None and float(slope) != 1.0:
                arr = arr * float(slope) + float(intercept)
            d0 = dims_names[0] if dims_names and dims_names[0] else "height"
            d1 = dims_names[1] if len(dims_names) > 1 and dims_names[1] else "width"
            if d0 == d1:
                d0, d1 = "height", "width"
            data_vars[name] = ((d0, d1), arr)
        return xr.Dataset(data_vars)
    finally:
        sd.end()


def _open(path: str):
    import xarray as xr

    try:
        return xr.open_dataset(path)
    except Exception:
        try:
            return xr.open_dataset(path, engine="netcdf4")
        except Exception:
            if str(path).lower().endswith(".hdf"):
                return _open_hdf4(path)
            raise


def _is_spatial_2d(da, ds) -> bool:
    """True when `da` is a 2D array over the product's spatial grid."""
    if da.ndim != 2:
        return False
    dims = set(da.dims)
    # Known spatial dim names, or a file whose only dimensions are these two.
    return dims <= _SPATIAL_DIMS or dims == set(ds.dims)


def list_2d_vars(path: str) -> list[str]:
    ds = _open(path)
    try:
        return sorted(
            str(v) for v in ds.data_vars if _is_spatial_2d(ds[v], ds)
        )
    finally:
        ds.close()


def _find_band_var(ds, prefixes, wl):
    """Water-reflectance band nearest to `wl` nm: exact name, then nearest match."""
    # 1) exact "<prefix><wl>" (fast path, e.g. Rw560)
    for pref in prefixes:
        name = f"{pref}{wl}"
        if name in ds.variables:
            return ds[name]

    # 2) nearest wavelength among "<prefix><integer>" variables
    best_name, best_delta = None, None
    for var in ds.variables:
        m = _BANDNAME_RE.match(str(var))
        if not m or m.group(1) not in prefixes:
            continue
        delta = abs(int(m.group(2)) - wl)
        if best_delta is None or delta < best_delta:
            best_name, best_delta = str(var), delta
    if best_name is not None and best_delta <= _WL_TOLERANCE:
        return ds[best_name]

    # 3) a single variable with a `bands` dimension (non-split layouts)
    for pref in prefixes:
        if pref in ds.variables and "bands" in ds[pref].dims:
            coord = None
            for cand in ("bands", "cwav", "wavelength", "wav"):
                if cand in ds.variables and ds[cand].dims == ("bands",):
                    try:
                        vals = np.asarray(ds[cand].values, dtype="float64")
                        if np.any(np.isfinite(vals)):
                            coord = vals
                            break
                    except (TypeError, ValueError):
                        continue
            if coord is not None:
                diffs = np.abs(coord - wl)
                idx = int(np.nanargmin(diffs))
                if np.isfinite(diffs[idx]) and diffs[idx] <= _WL_TOLERANCE:
                    return ds[pref].isel(bands=idx)
    return None


def _stretch(a):
    a = np.asarray(a, dtype="float32")
    finite = a[np.isfinite(a)]
    if finite.size == 0:
        return np.zeros_like(a)
    lo, hi = np.percentile(finite, [2, 98])
    if hi <= lo:
        hi = lo + 1e-6
    return np.clip((a - lo) / (hi - lo), 0, 1)


def _first_informative_2d(ds, level2_path: str):
    """A data variable worth showing as a map, preferring non-coordinate ones."""
    twod = list_2d_vars(level2_path)
    if not twod:
        return None
    for name in twod:
        if name.lower() not in _UNINTERESTING:
            return name
    return twod[0]


def make_png(level2_path: str, out_png: str, var: str | None = None) -> str:
    """Write `out_png`; return a short description of what it shows."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ds = _open(level2_path)
    try:
        if var:
            if var not in ds.variables:
                raise RuntimeError(f"Variable {var!r} not found in output.")
            da_var = ds[var]
            if da_var.ndim != 2:
                raise RuntimeError(f"Variable {var!r} is not 2D (shape {da_var.shape}).")
            data = np.asarray(da_var.values, dtype="float32")
            fig, (ax, axh) = plt.subplots(
                1, 2, figsize=(11, 5), gridspec_kw={"width_ratios": [3, 2]}
            )
            im = ax.imshow(data, origin="upper", cmap="viridis")
            fig.colorbar(im, ax=ax, shrink=0.8)
            ax.set_xticks([])
            ax.set_yticks([])
            finite = data[np.isfinite(data)]
            if finite.size:
                axh.hist(finite.ravel(), bins=80, color="#4C78A8")
            axh.set_title("histogram")
            desc = i18n.t("quicklook.map_var", name=var)
            ax.set_title(desc, fontsize=10)
            fig.tight_layout()
            fig.savefig(out_png, dpi=110)
            plt.close(fig)
            return desc

        r = _find_band_var(ds, _RW_PREFIXES, _RGB["r"])
        g = _find_band_var(ds, _RW_PREFIXES, _RGB["g"])
        b = _find_band_var(ds, _RW_PREFIXES, _RGB["b"])

        fig, ax = plt.subplots(figsize=(7, 7))
        if r is not None and g is not None and b is not None:
            rgb = np.dstack([_stretch(r.values), _stretch(g.values), _stretch(b.values)])
            ax.imshow(rgb, origin="upper")
            desc = i18n.t("quicklook.rgb")
        else:
            chl = None
            for cand in ("logchl", "logchl_mean", "logchl_stdev"):
                if cand in ds.variables:
                    chl = ds[cand]
                    break
            if chl is None:
                name = _first_informative_2d(ds, level2_path)
                if name is None:
                    raise RuntimeError("No 2D variable suitable for a preview.")
                chl = ds[name]
                desc = i18n.t("quicklook.map_var", name=name)
            else:
                desc = i18n.t("quicklook.map_chl", name=chl.name)
            im = ax.imshow(chl.values, origin="upper", cmap="viridis")
            fig.colorbar(im, ax=ax, shrink=0.8)
        ax.set_title(desc, fontsize=10)
        ax.set_xticks([])
        ax.set_yticks([])
        fig.tight_layout()
        fig.savefig(out_png, dpi=110)
        plt.close(fig)
        return desc
    finally:
        ds.close()


def _find_flag_var(ds):
    for name in ("bitmask", "flags"):
        if name in ds.variables:
            return name, ds[name]
    return None, None


def make_flags_png(level2_path: str, out_png: str, flag_name: str | None = None) -> str:
    """Render a discrete quality-flags / mask inspection PNG from `bitmask` or `flags`."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    import params_schema

    ds = _open(level2_path)
    try:
        vname, da = _find_flag_var(ds)
        if da is None:
            raise RuntimeError("No bitmask/flags variable in output.")
        raw = np.asarray(da.values)
        if raw.ndim > 2:
            raw = np.squeeze(raw)
        if raw.ndim != 2:
            raise RuntimeError(f"Flag variable {vname!r} must be 2D, got shape {raw.shape}.")
        if np.issubdtype(raw.dtype, np.floating):
            finite = np.isfinite(raw)
            arr = np.where(finite, raw, 0).astype(np.int64)
            invalid_fill = ~finite
        else:
            arr = raw.astype(np.int64)
            invalid_fill = np.zeros(arr.shape, dtype=bool)
        total = max(1, arr.size)
        flags = params_schema.L2_FLAGS
        sy = max(1, arr.shape[0] // 2500)
        sx = max(1, arr.shape[1] // 2500)

        fig, ax = plt.subplots(figsize=(7.5, 6.5))
        if flag_name:
            if flag_name not in flags:
                raise RuntimeError(f"Unknown quality flag: {flag_name!r}")
            bit = int(flags[flag_name])
            hit = (arr & bit) != 0
            if flag_name == "L1_INVALID":
                hit = hit | invalid_fill
            else:
                hit = hit & (~invalid_fill)
            pct = 100.0 * float(np.count_nonzero(hit)) / total
            cmap = ListedColormap(["#1e81b0", "#e6550d"])
            ax.imshow(
                hit[::sy, ::sx].astype(np.uint8),
                origin="upper",
                cmap=cmap,
                vmin=0,
                vmax=1,
                interpolation="nearest",
            )
            ax.legend(
                handles=[
                    Patch(facecolor="#1e81b0", label=f"Clear ({100.0 - pct:.1f}%)"),
                    Patch(facecolor="#e6550d", label=f"{flag_name} ({pct:.1f}%)"),
                ],
                loc="lower right",
                fontsize=9,
                framealpha=0.9,
            )
            desc = i18n.t("quicklook.flag_single", flag=flag_name, pct=pct)
        else:
            # Categorical summary: 0=Valid water, 1=Land, 2=Cloud, 3=External mask, 4=Other invalid
            cat = np.zeros(arr.shape, dtype=np.uint8)
            other_bits = (flags["L1_INVALID"] | flags["EXCEPTION"] | flags["OUT_OF_BOUNDS"])
            cat[((arr & other_bits) != 0) | invalid_fill] = 4
            cat[(arr & flags["EXTERNAL_MASK"]) != 0] = 3
            cat[(arr & (flags["CLOUD_BASE"] | flags["CLOUD_EDGE"])) != 0] = 2
            cat[(arr & flags["LAND"]) != 0] = 1

            palette = ["#0b7285", "#c8a97e", "#f1f3f5", "#e67700", "#c92a2a"]
            labels = [
                "Valid water",
                "LAND",
                "CLOUD",
                "EXTERNAL_MASK",
                "INVALID / EXC",
            ]
            cmap = ListedColormap(palette)
            ax.imshow(
                cat[::sy, ::sx],
                origin="upper",
                cmap=cmap,
                vmin=0,
                vmax=4,
                interpolation="nearest",
            )
            handles = []
            for idx, (col, lbl) in enumerate(zip(palette, labels)):
                pct = 100.0 * float(np.count_nonzero(cat == idx)) / total
                handles.append(Patch(facecolor=col, edgecolor="#555", label=f"{lbl} ({pct:.1f}%)"))
            ax.legend(handles=handles, loc="lower right", fontsize=8.5, framealpha=0.92)
            desc = i18n.t("quicklook.flag_summary", var=vname)

        ax.set_title(desc, fontsize=10)
        ax.set_xticks([])
        ax.set_yticks([])
        fig.tight_layout()
        fig.savefig(out_png, dpi=110)
        plt.close(fig)
        return desc
    finally:
        ds.close()


def _find_lat_lon(ds):
    lat_name = next((n for n in ("latitude", "lat") if n in ds.variables), None)
    lon_name = next((n for n in ("longitude", "lon") if n in ds.variables), None)
    if not lat_name or not lon_name:
        raise RuntimeError("Latitude/longitude variables are required for GeoTIFF export.")
    lat = np.asarray(ds[lat_name].values, dtype="float64")
    lon = np.asarray(ds[lon_name].values, dtype="float64")
    if lat.ndim != 2 or lon.ndim != 2 or lat.shape != lon.shape:
        raise RuntimeError("2D latitude/longitude arrays are required for GeoTIFF export.")
    return lat, lon


def export_geotiff(level2_path: str, out_tif: str, var: str | None = None) -> str:
    """Resample a Polymer Level-2 product onto a regular EPSG:4326 GeoTIFF."""
    import rasterio
    from rasterio.transform import from_bounds
    from scipy.spatial import cKDTree

    ds = _open(level2_path)
    try:
        lat_full, lon_full = _find_lat_lon(ds)
        h_src, w_src = lat_full.shape

        # Estimate native angular pixel spacing from adjacent pixels (handling antimeridian jumps).
        dlat = np.abs(np.diff(lat_full, axis=0))
        pos_lat = dlat[np.isfinite(dlat) & (dlat > 0) & (dlat <= 90.0)]
        dlon_raw = np.abs(np.diff(lon_full, axis=1))
        dlon_raw = np.where(dlon_raw > 180.0, np.abs(360.0 - dlon_raw), dlon_raw)
        pos_lon = dlon_raw[np.isfinite(dlon_raw) & (dlon_raw > 0) & (dlon_raw <= 180.0)]

        # Cap source resolution for cKDTree so very large scenes (e.g. 10980x10980) stay bounded in memory.
        sy = max(1, h_src // 2500)
        sx = max(1, w_src // 2500)
        lat = lat_full[::sy, ::sx] if (sy > 1 or sx > 1) else lat_full
        lon = lon_full[::sy, ::sx] if (sy > 1 or sx > 1) else lon_full

        valid_geo = (
            np.isfinite(lat)
            & np.isfinite(lon)
            & (lat >= -90.0)
            & (lat <= 90.0)
            & (lon >= -180.0)
            & (lon <= 360.0)
        )
        if not np.any(valid_geo):
            raise RuntimeError("No valid latitude/longitude coordinates found.")

        def _read_2d(da_obj, label: str) -> np.ndarray:
            if tuple(da_obj.shape) != (h_src, w_src):
                raise RuntimeError(
                    f"Variable {label!r} shape {tuple(da_obj.shape)} does not match geolocation shape {(h_src, w_src)}."
                )
            sub = da_obj[::sy, ::sx] if (sy > 1 or sx > 1) else da_obj
            return np.asarray(sub.values, dtype="float32")

        bands_data: list[np.ndarray] = []
        if var:
            if var not in ds.variables:
                raise RuntimeError(f"Variable {var!r} not found in output.")
            bands_data = [_read_2d(ds[var], var)]
            desc = var
        else:
            r = _find_band_var(ds, _RW_PREFIXES, _RGB["r"])
            g = _find_band_var(ds, _RW_PREFIXES, _RGB["g"])
            b = _find_band_var(ds, _RW_PREFIXES, _RGB["b"])
            if r is not None and g is not None and b is not None:
                bands_data = [
                    _read_2d(r, str(getattr(r, "name", "R"))),
                    _read_2d(g, str(getattr(g, "name", "G"))),
                    _read_2d(b, str(getattr(b, "name", "B"))),
                ]
                desc = "RGB (Rw 665/560/443)"
            else:
                name = next((c for c in ("logchl", "logchl_mean") if c in ds.variables), None)
                if name is None:
                    name = _first_informative_2d(ds, level2_path)
                if name is None:
                    raise RuntimeError("No 2D variable suitable for GeoTIFF export.")
                bands_data = [_read_2d(ds[name], name)]
                desc = name

        # Normalize 0..360 longitudes to [-180, 180], and unwrap scenes crossing the antimeridian.
        lon_norm = np.where(valid_geo & (lon > 180.0), lon - 360.0, lon)
        lat_v = lat[valid_geo]
        lon_v = lon_norm[valid_geo]
        lon_min, lon_max = float(np.min(lon_v)), float(np.max(lon_v))
        lon_360 = np.where(lon_v < 0.0, lon_v + 360.0, lon_v)
        lon360_min, lon360_max = float(np.min(lon_360)), float(np.max(lon_360))
        if (lon360_max - lon360_min) < (lon_max - lon_min):
            lon_v = lon_360
            lon_min, lon_max = lon360_min, lon360_max

        lat_min, lat_max = float(np.min(lat_v)), float(np.max(lat_v))
        if lon_max <= lon_min or lat_max <= lat_min:
            raise RuntimeError("Degenerate geographic bounding box.")

        step_lat = float(np.nanmedian(pos_lat)) if pos_lat.size else (lat_max - lat_min) / max(1, h_src)
        step_lon = float(np.nanmedian(pos_lon)) if pos_lon.size else (lon_max - lon_min) / max(1, w_src)
        res = max(min(step_lat, step_lon), 1e-5)

        out_w = int(np.clip(round((lon_max - lon_min) / res), 16, 2000))
        out_h = int(np.clip(round((lat_max - lat_min) / res), 16, 2000))
        grid_lon = np.linspace(lon_min, lon_max, out_w)
        grid_lat = np.linspace(lat_max, lat_min, out_h)
        gx, gy = np.meshgrid(grid_lon, grid_lat)

        tree = cKDTree(np.column_stack([lat_v, lon_v]))
        max_dist = 2.0 * max(
            (lat_max - lat_min) / out_h,
            (lon_max - lon_min) / out_w,
            step_lat * sy,
            step_lon * sx,
        )
        dist, idx = tree.query(np.column_stack([gy.ravel(), gx.ravel()]), distance_upper_bound=max_dist)
        inside = np.isfinite(dist) & (idx < lat_v.size)

        transform = from_bounds(lon_min, lat_min, lon_max, lat_max, out_w, out_h)
        with rasterio.open(
            out_tif,
            "w",
            driver="GTiff",
            height=out_h,
            width=out_w,
            count=len(bands_data),
            dtype="float32",
            crs="EPSG:4326",
            transform=transform,
            nodata=np.nan,
            compress="lzw",
        ) as dst:
            for bidx, arr in enumerate(bands_data, 1):
                flat_src = arr[valid_geo]
                out_band = np.full(out_h * out_w, np.nan, dtype="float32")
                out_band[inside] = flat_src[idx[inside]]
                dst.write(out_band.reshape((out_h, out_w)), bidx)
        return desc
    finally:
        ds.close()
