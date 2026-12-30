"""
PNG preview of a Polymer Level-2 product.

- make_png(path, out)            -> auto: water-reflectance RGB, else logchl, else
                                   the first informative 2D variable
- make_png(path, out, var=NAME)  -> map of that variable + a value histogram
- list_2d_vars(path)             -> names that can be shown as a map

Polymer's Level-2 NetCDF (polymer/main.py in v5 or polymer/v4/level2_nc.py in v4)
stores 2D per-band variables (`Rw443`, `rho_w_443`, ...) or a 3D `rho_w(y, x, bands)`
variable (hyperspectral default in v5). Band centres are not always the exact nominal
wavelengths (hyperspectral sensors such as PRISMA, EnMAP, PACE OCI), so band lookup
here matches the nearest wavelength within a tolerance rather than requiring an exact name.
"""
from __future__ import annotations

import re
import tempfile
import uuid
from collections import Counter
from pathlib import Path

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
# `<prefix><wavelength>`: a 3-4 digit wavelength in nm, with decimals only when
# two band centres round to the same integer.
_BANDNAME_RE = re.compile(r"^(.+?)(\d{3,4}(?:\.\d+)?)$")


# HDF4 number type codes (pyhdf SDC) to numpy.
_HDF4_TYPES = {
    3: "uint8", 4: "int8", 5: "float32", 6: "float64", 20: "int8", 21: "uint8",
    22: "int16", 23: "uint16", 24: "int32", 25: "uint32",
}


def _scalar(value) -> float | None:
    """HDF4 attributes may come back as one-element lists."""
    if value is None:
        return None
    return float(np.asarray(value).ravel()[0])


def _open_hdf4(path: str):
    """
    HDF4 reader via pyhdf.SD. Only the metadata is read here; each variable is
    loaded when its values are first used.
    """
    import xarray as xr
    from pyhdf.SD import SD, SDC
    from xarray.backends import BackendArray
    from xarray.core import indexing

    class _SDSArray(BackendArray):
        def __init__(self, name, shape, dtype, fill, slope, intercept):
            self.name, self.shape, self.dtype = name, tuple(shape), np.dtype(dtype)
            self.fill, self.slope, self.intercept = fill, slope, intercept

        def __getitem__(self, key):
            return indexing.explicit_indexing_adapter(
                key, self.shape, indexing.IndexingSupport.BASIC, self._read
            )

        def _read(self, key):
            sd = SD(path, SDC.READ)
            try:
                sds = sd.select(self.name)
                try:
                    raw = np.asarray(sds.get())[key]
                finally:
                    sds.endaccess()
            finally:
                sd.end()
            arr = np.asarray(raw, dtype=self.dtype)
            if self.dtype.kind != "f":
                return arr
            if self.fill is not None:
                arr = np.where(raw == self.fill, np.nan, arr)
            if self.slope != 1.0 or self.intercept != 0.0:
                arr = arr * self.slope + self.intercept
            return np.asarray(arr, dtype=self.dtype)

    sd = SD(path, SDC.READ)
    try:
        found = []
        for name, info in sd.datasets().items():
            _, shape, type_code, _ = info
            if len(shape) != 2:
                continue
            sds = sd.select(name)
            try:
                found.append((name, tuple(shape), type_code, sds.attributes()))
            finally:
                sds.endaccess()
    finally:
        sd.end()

    shapes = {name: shape for name, shape, _, _ in found}
    grid = shapes.get("latitude")
    if grid is None and found:
        grid = Counter(shapes.values()).most_common(1)[0][0]

    data_vars = {}
    for name, shape, type_code, attrs in found:
        slope = _scalar(attrs.get("slope", attrs.get("scale_factor")))
        intercept = _scalar(attrs.get("intercept", attrs.get("add_offset")))
        slope = 1.0 if slope is None else slope
        intercept = 0.0 if intercept is None else intercept
        dtype = "float64" if name.lower() in _UNINTERESTING else "float32"
        if name in ("bitmask", "flags") and slope == 1.0 and intercept == 0.0:
            dtype = _HDF4_TYPES.get(type_code, dtype)  # flag bits must stay integers
        backend = _SDSArray(name, shape, dtype, attrs.get("_FillValue"), slope, intercept)
        # HDF4 names every array's dimensions differently (fakeDim0, fakeDim1...).
        dims = ("height", "width") if shape == grid else (f"{name}_y", f"{name}_x")
        data_vars[name] = xr.Variable(dims, indexing.LazilyIndexedArray(backend))
    return xr.Dataset(data_vars)


def estimate_export_bytes(path: str, var: str | None = None) -> int | None:
    """Uncompressed float32 size of what an export would write; None if unknown."""
    try:
        ds = _open(path)
        try:
            names = [var] if var and var in ds.data_vars else list(ds.data_vars)
            return sum(int(ds[n].size) * 4 for n in names if ds[n].ndim >= 2) or None
        finally:
            ds.close()
    except Exception:
        return None


def _open(path: str, cache: bool = True):
    import xarray as xr

    if str(path).lower().endswith(".hdf"):
        # The netCDF4 engine can open HDF4 too, but with unrelated dimension names.
        try:
            return _open_hdf4(path)
        except Exception:
            pass  # no pyhdf, or not really an HDF4 file
    try:
        return xr.open_dataset(path, cache=cache)
    except Exception:
        return xr.open_dataset(path, engine="netcdf4", cache=cache)


def _is_spatial_2d(da, ds) -> bool:
    """True when `da` is a 2D array over the product's spatial grid."""
    if da.ndim != 2:
        return False
    dims = set(da.dims)
    # Known spatial dim names, or a file whose only dimensions are these two.
    return dims <= _SPATIAL_DIMS or dims == set(ds.dims)


def _list_2d_vars_from_ds(ds) -> list[str]:
    return sorted(str(v) for v in ds.data_vars if _is_spatial_2d(ds[v], ds))


def list_2d_vars(path: str) -> list[str]:
    ds = _open(path)
    try:
        return _list_2d_vars_from_ds(ds)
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
        delta = abs(float(m.group(2)) - wl)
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


def _first_informative_2d(ds, level2_path: str | None = None):
    """A data variable worth showing as a map, preferring non-coordinate ones."""
    twod = _list_2d_vars_from_ds(ds)
    if not twod:
        return None
    for name in twod:
        if name.lower() not in _UNINTERESTING:
            return name
    return twod[0]


def _stride_2d(da, max_dim: int = 2500):
    """Subsample very large 2D DataArrays before loading into memory for previews."""
    h, w = int(da.shape[0]), int(da.shape[1])
    sy = max(1, h // max_dim)
    sx = max(1, w // max_dim)
    return da[::sy, ::sx] if (sy > 1 or sx > 1) else da


@i18n.one_language
def make_png(
    level2_path: str,
    out_png: str,
    var: str | None = None,
    north_up: bool = False,
) -> str:
    """Write `out_png` using thread-safe OO Matplotlib; return a short description."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    ds = _open(level2_path)
    try:
        resampler = None
        if north_up:
            lat_full, lon_full = _find_lat_lon(ds)
            resampler = _build_north_up_resampler(
                lat_full,
                lon_full,
                max_source_dim=1500,
                max_out_dim=1200,
                metric_aspect=True,
            )

        def _load_2d(da_obj, name: str | None = None) -> np.ndarray:
            if resampler is not None:
                return resampler.resample(da_obj, fill=np.nan, out_dtype="float32", name=name)
            return np.asarray(_stride_2d(da_obj).values, dtype="float32")

        def _with_north_tag(text: str) -> str:
            if not north_up:
                return text
            return f"{text} — {i18n.t('quicklook.north_up_tag')}"

        if var:
            if var not in ds.variables:
                raise RuntimeError(f"Variable {var!r} not found in output.")
            da_var = ds[var]
            if da_var.ndim != 2:
                raise RuntimeError(f"Variable {var!r} is not 2D (shape {da_var.shape}).")
            data = _load_2d(da_var, name=var)
            fig = Figure(figsize=(11, 5))
            FigureCanvasAgg(fig)
            ax, axh = fig.subplots(1, 2, gridspec_kw={"width_ratios": [3, 2]})
            im = ax.imshow(data, origin="upper", cmap="viridis")
            fig.colorbar(im, ax=ax, shrink=0.8)
            ax.set_xticks([])
            ax.set_yticks([])
            finite = data[np.isfinite(data)]
            if finite.size:
                axh.hist(finite.ravel(), bins=80, color="#4C78A8")
            axh.set_title("histogram")
            desc = _with_north_tag(i18n.t("quicklook.map_var", name=var))
            ax.set_title(desc, fontsize=10)
            fig.tight_layout()
            fig.savefig(out_png, dpi=110)
            return desc

        r = _find_band_var(ds, _RW_PREFIXES, _RGB["r"])
        g = _find_band_var(ds, _RW_PREFIXES, _RGB["g"])
        b = _find_band_var(ds, _RW_PREFIXES, _RGB["b"])

        fig = Figure(figsize=(7, 7))
        FigureCanvasAgg(fig)
        ax = fig.subplots()
        if r is not None and g is not None and b is not None:
            rgb = np.dstack(
                [
                    _stretch(_load_2d(r, name=str(getattr(r, "name", "R")))),
                    _stretch(_load_2d(g, name=str(getattr(g, "name", "G")))),
                    _stretch(_load_2d(b, name=str(getattr(b, "name", "B")))),
                ]
            )
            ax.imshow(rgb, origin="upper")
            desc = _with_north_tag(i18n.t("quicklook.rgb"))
        else:
            chl = None
            for cand in ("logchl", "logchl_mean", "logchl_stdev"):
                if cand in ds.variables:
                    chl = ds[cand]
                    break
            if chl is None:
                name = _first_informative_2d(ds)
                if name is None:
                    raise RuntimeError(i18n.t("err.ql.no_variable"))
                chl = ds[name]
                desc = _with_north_tag(i18n.t("quicklook.map_var", name=name))
            else:
                desc = _with_north_tag(i18n.t("quicklook.map_chl", name=chl.name))
            im = ax.imshow(_load_2d(chl, name=str(getattr(chl, "name", "var"))), origin="upper", cmap="viridis")
            fig.colorbar(im, ax=ax, shrink=0.8)
        ax.set_title(desc, fontsize=10)
        ax.set_xticks([])
        ax.set_yticks([])
        fig.tight_layout()
        fig.savefig(out_png, dpi=110)
        return desc
    finally:
        ds.close()


def _find_flag_var(ds):
    for name in ("bitmask", "flags"):
        if name in ds.variables:
            return name, ds[name]
    return None, None


@i18n.one_language
def make_flags_png(
    level2_path: str,
    out_png: str,
    flag_name: str | None = None,
    north_up: bool = False,
) -> str:
    """Render a discrete quality-flags / mask inspection PNG from `bitmask` or `flags`."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import ListedColormap
    from matplotlib.figure import Figure
    from matplotlib.patches import Patch
    import params_schema

    ds = _open(level2_path)
    try:
        vname, da = _find_flag_var(ds)
        if da is None:
            raise RuntimeError(i18n.t("err.ql.no_flags"))
        raw = np.asarray(da.values)
        if raw.ndim > 2:
            raw = np.squeeze(raw)
        if raw.ndim != 2:
            raise RuntimeError(f"Flag variable {vname!r} must be 2D, got shape {raw.shape}.")
        if np.issubdtype(raw.dtype, np.floating):
            finite = np.isfinite(raw)
            arr = np.where(finite, raw, 0).astype(np.uint32)
            invalid_fill = ~finite
        else:
            arr = raw
            invalid_fill = np.zeros(arr.shape, dtype=bool)
        total = max(1, arr.size)
        flags = params_schema.L2_FLAGS

        resampler = None
        if north_up:
            lat_full, lon_full = _find_lat_lon(ds)
            resampler = _build_north_up_resampler(
                lat_full,
                lon_full,
                max_source_dim=1500,
                max_out_dim=1200,
                metric_aspect=True,
            )
        else:
            sy = max(1, arr.shape[0] // 2500)
            sx = max(1, arr.shape[1] // 2500)

        def _with_north_tag(text: str) -> str:
            if not north_up:
                return text
            return f"{text} — {i18n.t('quicklook.north_up_tag')}"

        fig = Figure(figsize=(7.5, 6.5))
        FigureCanvasAgg(fig)
        ax = fig.subplots()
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
            cmap.set_bad("#ffffff", alpha=0.0)
            if resampler is not None:
                img = np.ma.masked_less(
                    resampler.resample(hit.astype(np.int16), fill=-1, out_dtype="int16", name=vname),
                    0,
                )
            else:
                img = hit[::sy, ::sx].astype(np.uint8)
            ax.imshow(
                img,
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
            desc = _with_north_tag(i18n.t("quicklook.flag_single", flag=flag_name, pct=pct))
        else:
            # Categorical summary: 0=Valid water, 1=Land, 2=Cloud, 3=External mask, 4=Other invalid
            cat = np.zeros(arr.shape, dtype=np.uint8)
            other_bits = (
                flags["L1_INVALID"]
                | flags["EXCEPTION"]
                | flags["OUT_OF_BOUNDS"]
                # Polymer's BITMASK_REJECT also drops these pixels.
                | flags["THICK_AEROSOL"]
                | flags["HIGH_AIR_MASS"]
                | flags["POSTFILTER"]
                | flags.get("STREAK", 0)
            )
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
                "INVALID / REJECTED",
            ]
            cmap = ListedColormap(palette)
            cmap.set_bad("#ffffff", alpha=0.0)
            if resampler is not None:
                img = np.ma.masked_less(
                    resampler.resample(cat.astype(np.int16), fill=-1, out_dtype="int16", name=vname),
                    0,
                )
            else:
                img = cat[::sy, ::sx]
            ax.imshow(
                img,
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
            desc = _with_north_tag(i18n.t("quicklook.flag_summary", var=vname))

        ax.set_title(desc, fontsize=10)
        ax.set_xticks([])
        ax.set_yticks([])
        fig.tight_layout()
        fig.savefig(out_png, dpi=110)
        return desc
    finally:
        ds.close()


def _find_lat_lon(ds):
    """The latitude/longitude arrays, not loaded yet (previews only read a subsample)."""
    lat_name = next((n for n in ("latitude", "lat") if n in ds.variables), None)
    lon_name = next((n for n in ("longitude", "lon") if n in ds.variables), None)
    if not lat_name or not lon_name:
        raise RuntimeError(i18n.t("err.ql.no_latlon"))
    lat, lon = ds[lat_name], ds[lon_name]
    if lat.ndim != 2 or lon.ndim != 2 or lat.shape != lon.shape:
        raise RuntimeError(i18n.t("err.ql.no_latlon"))
    return lat, lon


def _continuous_lon(lon: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """
    Longitudes in [-180, 180], or in [0, 360] for a scene across the antimeridian,
    so that neighbouring pixels stay numerically close.
    """
    out = np.where(lon > 180.0, lon - 360.0, lon)
    if not np.any(valid):
        return out
    shifted = np.where(out < 0.0, out + 360.0, out)
    if np.ptp(shifted[valid]) < np.ptp(out[valid]):
        return shifted
    return out


_PRIORITY_SCIENCE = (
    "logchl",
    "logchl_mean",
    "logchl_stdev",
    "logfb",
    "Rgli",
    "Rnir",
    "bitmask",
    "flags",
)


def _band_sort_key(name: str) -> tuple[int, str, int, str]:
    """Order bands cleanly: Rw/rho_w by wavelength, then core L2 vars, then others."""
    m = _BANDNAME_RE.match(name)
    if m and m.group(1) in _RW_PREFIXES:
        return (0, m.group(1), float(m.group(2)), name)
    if name in _PRIORITY_SCIENCE:
        return (1, "", _PRIORITY_SCIENCE.index(name), name)
    if m:
        return (2, m.group(1), float(m.group(2)), name)
    return (3, name.lower(), 0, name)


def _band_labels(values) -> list[str]:
    """Whole nanometres, with decimals only for centres that would get the same name."""
    nums: list[float | None] = []
    for v in values:
        try:
            f = float(v)
        except (TypeError, ValueError):
            f = float("nan")
        nums.append(f if np.isfinite(f) else None)
    rounded = Counter(int(round(f)) for f in nums if f is not None)
    labels = []
    for v, f in zip(values, nums):
        if f is None:
            labels.append(str(v))
        elif rounded[int(round(f))] > 1:
            labels.append(f"{f:.2f}")
        else:
            labels.append(str(int(round(f))))
    return labels


def _collect_all_2d_bands(ds, shape_2d: tuple[int, int]) -> list[tuple[str, object]]:
    """Return sorted `(band_name, 2D DataArray)` pairs for all spatial science variables."""
    h_src, w_src = shape_2d
    collected: list[tuple[str, object]] = []
    for var_name in ds.data_vars:
        name = str(var_name)
        if name.lower() in _UNINTERESTING:
            continue
        da = ds[var_name]
        if da.ndim == 2 and tuple(da.shape) == (h_src, w_src):
            collected.append((name, da))
        elif da.ndim == 3 and "bands" in da.dims:
            other_dims = [d for d in da.dims if d != "bands"]
            if len(other_dims) == 2 and (da.sizes[other_dims[0]], da.sizes[other_dims[1]]) == (h_src, w_src):
                da_t = da.transpose(other_dims[0], other_dims[1], "bands")
                # Prefer numeric wavelength coordinate when available for band names.
                labels: list[str] = []
                for cand in ("cwav", "wavelength", "wav", "bands"):
                    if cand in ds.variables and ds[cand].dims == ("bands",):
                        vals = ds[cand].values
                        if len(vals) == da.sizes["bands"]:
                            labels = _band_labels(vals)
                            break
                if len(labels) != da.sizes["bands"]:
                    labels = [str(i) for i in range(da.sizes["bands"])]
                for idx, lbl in enumerate(labels):
                    collected.append((f"{name}{lbl}", da_t.isel(bands=idx)))
    collected.sort(key=lambda item: _band_sort_key(item[0]))
    return collected


def _warp_multiband_gdal(
    lat_full: np.ndarray,
    lon_full: np.ndarray,
    bands: list[tuple[str, object]],
    out_tif: Path,
    source_name: str,
) -> list[str]:
    """Warp all 2D science bands to EPSG:4326 GeoTIFF via GDAL GEOLOCATION arrays."""
    from osgeo import gdal

    gdal.UseExceptions()
    lat_full = np.asarray(lat_full, dtype="float64")
    lon_full = np.asarray(lon_full, dtype="float64")
    h_src, w_src = lat_full.shape
    valid_geo = (
        np.isfinite(lat_full)
        & np.isfinite(lon_full)
        & (lat_full >= -90.0)
        & (lat_full <= 90.0)
        & (lon_full >= -180.0)
        & (lon_full <= 360.0)
    )
    if not np.any(valid_geo):
        raise RuntimeError(i18n.t("err.ql.no_latlon"))

    lat_clean = np.where(valid_geo, lat_full, np.nan).astype("float64", copy=False)
    lon_clean = np.where(valid_geo, _continuous_lon(lon_full, valid_geo), np.nan)

    names = [name for name, _ in bands]
    out_tif.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_tif.with_name(f".{out_tif.name}.{uuid.uuid4().hex[:8]}.tmp.tif")

    try:
        # Next to the output: the container's /tmp is too small for large scenes.
        with tempfile.TemporaryDirectory(prefix=".polymer_geotiff_", dir=out_tif.parent) as td:
            td_path = Path(td)
            lat_path = td_path / "lat.tif"
            lon_path = td_path / "lon.tif"
            stack_path = td_path / "stack.tif"

            drv = gdal.GetDriverByName("GTiff")

            for path, arr in ((lat_path, lat_clean), (lon_path, lon_clean)):
                gds = drv.Create(str(path), w_src, h_src, 1, gdal.GDT_Float64)
                rb = gds.GetRasterBand(1)
                rb.SetNoDataValue(float("nan"))
                rb.WriteArray(arr)
                gds.FlushCache()
                gds = None

            stack_ds = drv.Create(
                str(stack_path),
                w_src,
                h_src,
                len(bands),
                gdal.GDT_Float32,
                options=["BIGTIFF=IF_SAFER"],
            )
            for bidx, (bname, da) in enumerate(bands, 1):
                rb = stack_ds.GetRasterBand(bidx)
                rb.SetDescription(bname)
                rb.SetNoDataValue(float("nan"))
                rb.WriteArray(np.asarray(da.values, dtype="float32"))
            stack_ds.SetMetadata(
                {
                    "X_DATASET": str(lon_path),
                    "X_BAND": "1",
                    "Y_DATASET": str(lat_path),
                    "Y_BAND": "1",
                    "PIXEL_OFFSET": "0",
                    "LINE_OFFSET": "0",
                    "PIXEL_STEP": "1",
                    "LINE_STEP": "1",
                    "SRS": "EPSG:4326",
                    # Latitude/longitude are given at pixel centres.
                    "GEOREFERENCING_CONVENTION": "PIXEL_CENTER",
                },
                "GEOLOCATION",
            )
            stack_ds.FlushCache()
            stack_ds = None

            src_ds = gdal.Open(str(stack_path), gdal.GA_ReadOnly)
            try:
                warped = gdal.Warp(
                    str(tmp_out),
                    src_ds,
                    dstSRS="EPSG:4326",
                    format="GTiff",
                    geoloc=True,
                    resampleAlg="near",
                    srcNodata=float("nan"),
                    dstNodata=float("nan"),
                    creationOptions=["COMPRESS=LZW", "TILED=YES", "BIGTIFF=IF_SAFER"],
                    warpOptions=["NUM_THREADS=ALL_CPUS"],
                )
            finally:
                src_ds = None

            if warped is None:
                raise RuntimeError("GDAL geolocation warp failed.")
            for bidx, bname in enumerate(names, 1):
                warped.GetRasterBand(bidx).SetDescription(bname)
            warped.SetMetadataItem("POLYMER_SOURCE", source_name)
            warped.SetMetadataItem("POLYMER_BANDS", ",".join(names))
            warped.FlushCache()
            warped = None

        tmp_out.replace(out_tif)
        return names
    except Exception:
        tmp_out.unlink(missing_ok=True)
        raise


class _NorthUpResampler:
    """Precomputed nearest-neighbour North-up grid mapper using cKDTree."""

    def __init__(
        self,
        shape_2d: tuple[int, int],
        sy: int,
        sx: int,
        valid_geo: np.ndarray,
        inside: np.ndarray,
        idx: np.ndarray,
        out_h: int,
        out_w: int,
        lon_min: float,
        lat_min: float,
        lon_max: float,
        lat_max: float,
    ) -> None:
        self.shape_2d = shape_2d
        self.sy = sy
        self.sx = sx
        self.valid_geo = valid_geo
        self.inside = inside
        self.idx = idx
        self.out_h = out_h
        self.out_w = out_w
        self.lon_min = lon_min
        self.lat_min = lat_min
        self.lon_max = lon_max
        self.lat_max = lat_max

    def resample(
        self,
        arr_or_da,
        fill=np.nan,
        out_dtype: str = "float32",
        name: str | None = None,
    ) -> np.ndarray:
        if tuple(arr_or_da.shape) != self.shape_2d:
            label = f"Variable {name!r}" if name else "Array"
            raise RuntimeError(
                f"{label} shape {tuple(arr_or_da.shape)} does not match geolocation shape {self.shape_2d}."
            )
        sub = arr_or_da[:: self.sy, :: self.sx] if (self.sy > 1 or self.sx > 1) else arr_or_da
        raw_vals = sub.values if hasattr(sub, "values") else sub
        arr = np.asarray(raw_vals, dtype=out_dtype)
        flat_src = arr[self.valid_geo]
        out = np.full(self.out_h * self.out_w, fill, dtype=out_dtype)
        out[self.inside] = flat_src[self.idx[self.inside]]
        return out.reshape((self.out_h, self.out_w))


def _ground_steps(lat_clean: np.ndarray, lon_cont: np.ndarray, cos_lat: float) -> list[float]:
    """Median ground distance (degrees of latitude) between neighbours along each image axis.

    On a rotated swath neither axis follows a parallel or a meridian.
    """
    steps: list[float] = []
    for axis in (0, 1):
        dlat = np.diff(lat_clean, axis=axis)
        dlon = np.diff(lon_cont, axis=axis)
        dlon = np.where(dlon > 180.0, dlon - 360.0, np.where(dlon < -180.0, dlon + 360.0, dlon))
        dist = np.hypot(dlat, dlon * cos_lat)
        pos = dist[np.isfinite(dist) & (dist > 0) & (dist <= 90.0)]
        if pos.size:
            steps.append(float(np.median(pos)))
    return steps


def _north_up_steps(lat: np.ndarray, lon: np.ndarray, valid: np.ndarray) -> tuple[float, float] | None:
    """Cell size `(dlon, dlat)` in degrees of a North-up grid that keeps every sensor pixel.

    Cells are square on the ground, so the scene is not stretched away from the
    equator. A square pixel of side s tilted by an angle a always contains the
    centre of a cell when the cells are not larger than s / (|cos a| + |sin a|).
    """
    lat_clean = np.where(valid, lat, np.nan)
    lon_cont = np.where(valid, _continuous_lon(lon, valid), np.nan)
    cos_mean = max(0.05, float(np.cos(np.deg2rad(np.mean(lat[valid])))))
    steps = _ground_steps(lat_clean, lon_cont, cos_mean)
    if not steps:
        return None
    # Tilt of the image rows (of the columns for a one-column image); it varies
    # across a wide swath: take nearly the worst case.
    axis = 1 if lat.shape[1] > 1 else 0
    dn = np.abs(np.diff(lat_clean, axis=axis))
    de = np.abs(np.diff(lon_cont, axis=axis)) * cos_mean
    length = np.hypot(dn, de)
    tilt = (dn + de)[length > 0] / length[length > 0]
    spread = float(np.percentile(tilt, 95)) if tilt.size else float(np.sqrt(2.0))
    dlat = max(min(steps) / spread, 1e-5)
    # A degree of longitude is longest at the edge nearest to the equator.
    cos_max = max(0.05, float(np.cos(np.deg2rad(np.min(np.abs(lat[valid]))))))
    return dlat / cos_max, dlat


# A tilted scene needs up to 4 times its pixels; far more means a scene next to a
# pole, where a latitude/longitude grid is mostly empty.
_ENVI_MAX_GRID_RATIO = 8


def _check_envi_grid_size(lat: np.ndarray, lon: np.ndarray, valid: np.ndarray, steps: tuple[float, float]) -> None:
    lon_span = float(np.ptp(_continuous_lon(lon, valid)[valid]))
    lat_span = float(np.ptp(lat[valid]))
    cells = (lon_span / steps[0] + 3.0) * (lat_span / steps[1] + 3.0)
    # More than half a turn of longitude: the pole is inside the scene.
    if lon_span > 180.0 or cells > _ENVI_MAX_GRID_RATIO * lat.size + 10_000:
        raise RuntimeError(i18n.t("err.ql.envi_grid"))


def _north_up_source_index(
    lat: np.ndarray, lon: np.ndarray, valid: np.ndarray, steps: tuple[float, float], work_dir: Path
) -> tuple[np.ndarray, tuple[float, ...]]:
    """Flat source pixel number (-1 outside the scene) for every cell of a North-up grid.

    Returns the index array and the GDAL geotransform. Nearest neighbour, with the
    same GDAL geolocation warp as the GeoTIFF export.
    """
    from osgeo import gdal

    gdal.UseExceptions()
    h, w = lat.shape
    drv = gdal.GetDriverByName("GTiff")
    lat_path, lon_path = work_dir / "lat.tif", work_dir / "lon.tif"
    lon = _continuous_lon(lon, valid)
    lon_v = lon[valid]
    for path, arr in ((lat_path, lat), (lon_path, lon)):
        ds = drv.Create(str(path), w, h, 1, gdal.GDT_Float64)
        ds.GetRasterBand(1).SetNoDataValue(float("nan"))
        ds.GetRasterBand(1).WriteArray(np.where(valid, arr, np.nan))
        ds = None

    index_path = work_dir / "index.tif"
    ds = drv.Create(str(index_path), w, h, 1, gdal.GDT_Int32)
    ds.GetRasterBand(1).WriteArray(np.arange(h * w, dtype="int32").reshape(h, w))
    ds.SetMetadata(
        {
            "X_DATASET": str(lon_path),
            "X_BAND": "1",
            "Y_DATASET": str(lat_path),
            "Y_BAND": "1",
            "PIXEL_OFFSET": "0",
            "LINE_OFFSET": "0",
            "PIXEL_STEP": "1",
            "LINE_STEP": "1",
            "SRS": _WGS84_ENVI_WKT,
            # Latitude/longitude are given at pixel centres.
            "GEOREFERENCING_CONVENTION": "PIXEL_CENTER",
        },
        "GEOLOCATION",
    )
    ds = None

    # GDAL writes its work files in the current folder unless told otherwise.
    with gdal.config_option("CPL_TMPDIR", str(work_dir)):
        warped = gdal.Warp(
            str(work_dir / "north_up.tif"),
            str(index_path),
            dstSRS="EPSG:4326",
            format="GTiff",
            geoloc=True,
            resampleAlg="near",
            # One cell of margin: GDAL's own frame can cut the corners of a tilted scene.
            outputBounds=(
                float(np.min(lon_v)) - steps[0],
                max(-90.0, float(np.min(lat[valid])) - steps[1]),
                float(np.max(lon_v)) + steps[0],
                min(90.0, float(np.max(lat[valid])) + steps[1]),
            ),
            xRes=steps[0],
            yRes=steps[1],
            errorThreshold=0,  # exact position of every cell
            dstNodata=-1,
        )
    if warped is None:
        raise RuntimeError("GDAL geolocation warp failed.")
    index = warped.ReadAsArray()
    if not np.any(index >= 0):  # e.g. a crop one pixel wide: GDAL finds no surface to place
        raise RuntimeError(i18n.t("err.ql.envi_grid"))
    return index, warped.GetGeoTransform()


def _build_north_up_resampler(
    lat_full: np.ndarray,
    lon_full: np.ndarray,
    max_source_dim: int = 2500,
    max_out_dim: int = 2000,
    metric_aspect: bool = False,
) -> _NorthUpResampler:
    """Build a North-up regular lat/lon resampler from 2D geolocation arrays."""
    from scipy.spatial import cKDTree

    h_src, w_src = lat_full.shape
    sy = max(1, h_src // max_source_dim)
    sx = max(1, w_src // max_source_dim)
    lat = np.asarray(lat_full[::sy, ::sx], dtype="float64")
    lon = np.asarray(lon_full[::sy, ::sx], dtype="float64")

    valid_geo = (
        np.isfinite(lat)
        & np.isfinite(lon)
        & (lat >= -90.0)
        & (lat <= 90.0)
        & (lon >= -180.0)
        & (lon <= 360.0)
    )
    if not np.any(valid_geo):
        raise RuntimeError(i18n.t("err.ql.no_latlon"))

    lon_cont = np.where(valid_geo, _continuous_lon(lon, valid_geo), np.nan)
    lat_clean = np.where(valid_geo, lat, np.nan)
    lat_v = lat[valid_geo]
    lon_v = lon_cont[valid_geo]
    lon_min, lon_max = float(np.min(lon_v)), float(np.max(lon_v))
    lat_min, lat_max = float(np.min(lat_v)), float(np.max(lat_v))
    if lon_max <= lon_min or lat_max <= lat_min:
        raise RuntimeError("Degenerate geographic bounding box.")

    cos_lat = max(0.05, float(np.cos(np.deg2rad(0.5 * (lat_min + lat_max)))))

    axis_steps = _ground_steps(lat_clean, lon_cont, cos_lat)
    res = min(axis_steps) if axis_steps else min(
        (lat_max - lat_min) / max(1, lat.shape[0]),
        ((lon_max - lon_min) * cos_lat) / max(1, lat.shape[1]),
    )
    res = max(res, 1e-5)

    if metric_aspect:
        # Preview: keep the ground proportions of the scene.
        raw_w = ((lon_max - lon_min) * cos_lat) / res
        raw_h = (lat_max - lat_min) / res
        peak = max(raw_w, raw_h)
        if peak > max_out_dim:
            raw_w *= max_out_dim / peak
            raw_h *= max_out_dim / peak
    else:
        # Export: square pixels in degrees.
        raw_w = (lon_max - lon_min) / res
        raw_h = (lat_max - lat_min) / res
    out_w = int(np.clip(round(raw_w), 16, max_out_dim))
    out_h = int(np.clip(round(raw_h), 16, max_out_dim))
    dx = (lon_max - lon_min) / out_w
    dy = (lat_max - lat_min) / out_h
    max_dist = 2.0 * max(dy, dx * cos_lat, max(axis_steps) if axis_steps else res)

    # Align sample points with pixel centres of from_bounds(lon_min, lat_min, lon_max, lat_max, ...).
    grid_lon = lon_min + (np.arange(out_w, dtype="float64") + 0.5) * dx
    grid_lat = lat_max - (np.arange(out_h, dtype="float64") + 0.5) * dy
    gx, gy = np.meshgrid(grid_lon, grid_lat)

    tree = cKDTree(np.column_stack([lat_v, lon_v * cos_lat]))
    dist, idx = tree.query(
        np.column_stack([gy.ravel(), gx.ravel() * cos_lat]),
        distance_upper_bound=max_dist,
    )
    inside = np.isfinite(dist) & (idx < lat_v.size)
    return _NorthUpResampler(
        shape_2d=(h_src, w_src),
        sy=sy,
        sx=sx,
        valid_geo=valid_geo,
        inside=inside,
        idx=idx,
        out_h=out_h,
        out_w=out_w,
        lon_min=lon_min,
        lat_min=lat_min,
        lon_max=lon_max,
        lat_max=lat_max,
    )


def _resample_bands_rasterio(
    lat_full: np.ndarray,
    lon_full: np.ndarray,
    bands: list[tuple[str, object]],
    out_tif: Path,
    max_source_dim: int = 2500,
    max_out_dim: int = 2000,
) -> list[str]:
    """Resample 2D bands onto a regular EPSG:4326 GeoTIFF using rasterio + cKDTree."""
    import rasterio
    from rasterio.transform import from_bounds

    resampler = _build_north_up_resampler(
        lat_full,
        lon_full,
        max_source_dim=max_source_dim,
        max_out_dim=max_out_dim,
        metric_aspect=False,
    )
    transform = from_bounds(
        resampler.lon_min,
        resampler.lat_min,
        resampler.lon_max,
        resampler.lat_max,
        resampler.out_w,
        resampler.out_h,
    )
    out_tif.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_tif.with_name(f".{out_tif.name}.{uuid.uuid4().hex[:8]}.tmp.tif")
    names: list[str] = []
    try:
        with rasterio.open(
            str(tmp_out),
            "w",
            driver="GTiff",
            height=resampler.out_h,
            width=resampler.out_w,
            count=len(bands),
            dtype="float32",
            crs="EPSG:4326",
            transform=transform,
            nodata=np.nan,
            compress="lzw",
            BIGTIFF="IF_SAFER",
        ) as dst:
            for bidx, (bname, da_obj) in enumerate(bands, 1):
                dst.write(
                    resampler.resample(da_obj, fill=np.nan, out_dtype="float32", name=bname),
                    bidx,
                )
                dst.set_band_description(bidx, bname)
                names.append(bname)
        tmp_out.replace(out_tif)
        return names
    except Exception:
        tmp_out.unlink(missing_ok=True)
        raise


def export_geotiff_multiband(level2_path: str, out_tif: str) -> list[str]:
    """
    Export all 2D science bands of a Polymer Level-2 product (.nc or .hdf) to a
    native-resolution, georeferenced EPSG:4326 multi-band GeoTIFF.

    Uses GDAL's geolocation-array warper (`gdal.Warp(..., geoloc=True)`) when
    `osgeo.gdal` is available, falling back to `rasterio` + `cKDTree`.
    """
    ds = _open(level2_path)
    try:
        lat_full, lon_full = _find_lat_lon(ds)
        bands = _collect_all_2d_bands(ds, lat_full.shape)
        if not bands:
            raise RuntimeError(i18n.t("err.ql.no_variable"))
        out_path = Path(out_tif)
        try:
            import osgeo.gdal  # noqa: F401
        except ImportError:
            return _resample_bands_rasterio(
                lat_full,
                lon_full,
                bands,
                out_path,
                max_source_dim=4096,
                max_out_dim=4096,
            )
        return _warp_multiband_gdal(lat_full, lon_full, bands, out_path, Path(level2_path).name)
    finally:
        ds.close()


def export_geotiff(
    level2_path: str,
    out_tif: str,
    var: str | None = None,
    all_bands: bool = False,
) -> str:
    """Resample a Polymer Level-2 product onto a regular EPSG:4326 GeoTIFF."""
    if all_bands:
        names = export_geotiff_multiband(level2_path, out_tif)
        return f"All bands ({len(names)})"

    ds = _open(level2_path)
    try:
        lat_full, lon_full = _find_lat_lon(ds)
        h_src, w_src = lat_full.shape

        selected: list[tuple[str, object]] = []
        if var:
            if var not in ds.variables:
                raise RuntimeError(f"Variable {var!r} not found in output.")
            selected = [(var, ds[var])]
            desc = var
        else:
            r = _find_band_var(ds, _RW_PREFIXES, _RGB["r"])
            g = _find_band_var(ds, _RW_PREFIXES, _RGB["g"])
            b = _find_band_var(ds, _RW_PREFIXES, _RGB["b"])
            if r is not None and g is not None and b is not None:
                selected = [
                    (str(getattr(r, "name", "R")), r),
                    (str(getattr(g, "name", "G")), g),
                    (str(getattr(b, "name", "B")), b),
                ]
                desc = "RGB (Rw 665/560/443)"
            else:
                name = next((c for c in ("logchl", "logchl_mean") if c in ds.variables), None)
                if name is None:
                    name = _first_informative_2d(ds)
                if name is None:
                    raise RuntimeError(i18n.t("err.ql.no_variable"))
                selected = [(name, ds[name])]
                desc = name

        _resample_bands_rasterio(lat_full, lon_full, selected, Path(out_tif))
        return desc
    finally:
        ds.close()


def _infer_2d_shape(ds) -> tuple[int, int]:
    """Return `(height, width)` of the primary 2D spatial grid in `ds`."""
    for name in ("latitude", "lat", "longitude", "lon"):
        if name in ds.variables and ds[name].ndim == 2:
            return (int(ds[name].shape[0]), int(ds[name].shape[1]))
    for vname in _list_2d_vars_from_ds(ds):
        da = ds[vname]
        if da.ndim == 2:
            return (int(da.shape[0]), int(da.shape[1]))
    for vname in ds.data_vars:
        da = ds[vname]
        if da.ndim == 3 and "bands" in da.dims:
            other = [d for d in da.dims if d != "bands"]
            if len(other) == 2:
                return (int(da.sizes[other[0]]), int(da.sizes[other[1]]))
    raise RuntimeError(i18n.t("err.ql.no_variable"))


def _envi_band_wavelength(name: str, ds) -> tuple[float, int]:
    """Return `(wavelength_nm, bbl_flag)` for an ENVI band name."""
    m = _BANDNAME_RE.match(name)
    if m and m.group(1) in _RW_PREFIXES:
        pref, wl_str = m.group(1), m.group(2)
        # Prefer exact central wavelength from `cwav`/`wav` if available for non-split layouts.
        base_pref = pref.rstrip("_")
        for cand_var in (pref, base_pref):
            if cand_var in ds.variables and "bands" in ds[cand_var].dims:
                for coord_name in ("cwav", "wavelength", "wav"):
                    if coord_name in ds.variables and ds[coord_name].dims == ("bands",):
                        vals = np.asarray(ds[coord_name].values, dtype="float64")
                        if np.any(np.isfinite(vals)):
                            diffs = np.abs(vals - float(wl_str))
                            idx = int(np.nanargmin(diffs))
                            if np.isfinite(vals[idx]) and diffs[idx] <= 1.5:
                                return (round(float(vals[idx]), 4), 1)
        return (float(wl_str), 1)
    return (0.0, 0)


def _format_envi_list(values: list[str], indent: str = "  ") -> str:
    lines: list[str] = []
    for i in range(0, len(values), 8):
        chunk = ", ".join(values[i : i + 8])
        lines.append(f"{indent}{chunk}")
    return "{\n" + ",\n".join(lines) + "\n}"


_WGS84_ENVI_WKT = (
    'GEOGCS["GCS_WGS_1984",'
    'DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],'
    'PRIMEM["Greenwich",0.0],'
    'UNIT["Degree",0.0174532925199433]]'
)


def _extract_lat_lon_2d(ds, shape_2d: tuple[int, int]) -> tuple[np.ndarray | None, np.ndarray | None]:
    lat_name = next(
        (n for n in ("latitude", "lat") if n in ds.variables and tuple(ds[n].shape) == shape_2d),
        None,
    )
    lon_name = next(
        (n for n in ("longitude", "lon") if n in ds.variables and tuple(ds[n].shape) == shape_2d),
        None,
    )
    if not lat_name or not lon_name:
        return None, None
    lat = np.asarray(ds[lat_name].values, dtype="float64")
    lon = np.asarray(ds[lon_name].values, dtype="float64")
    return lat, lon


def _valid_geo_mask(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    return (
        np.isfinite(lat)
        & np.isfinite(lon)
        & (lat >= -90.0)
        & (lat <= 90.0)
        & (lon >= -180.0)
        & (lon <= 360.0)
    )


def _norm_lon(lon: np.ndarray) -> np.ndarray:
    return np.where(lon > 180.0, lon - 360.0, lon)


def _is_regular_latlon_grid(
    lat: np.ndarray, lon: np.ndarray
) -> tuple[float, float, float, float] | None:
    """Return `(lon_ul_corner, lat_ul_corner, dx, dy)` if `(lat, lon)` is a north-up regular grid."""
    h, w = lat.shape
    if h < 2 or w < 2:
        return None
    valid = _valid_geo_mask(lat, lon)
    if not np.all(valid):
        return None
    lon_n = _norm_lon(lon)
    if np.ptp(lon_n) > 180.0:  # crosses antimeridian
        return None
    if np.max(np.ptp(lat, axis=1)) > 1e-4 or np.max(np.ptp(lon_n, axis=0)) > 1e-4:
        return None
    dlat = np.diff(lat[:, 0])
    dlon = np.diff(lon_n[0, :])
    if not (np.all(dlat < 0) and np.all(dlon > 0)):
        return None
    dy = float(abs(np.mean(dlat)))
    dx = float(np.mean(dlon))
    if dx <= 0 or dy <= 0:
        return None
    if np.ptp(np.abs(dlat)) > max(1e-5, 0.01 * dy) or np.ptp(dlon) > max(1e-5, 0.01 * dx):
        return None
    return (float(lon_n[0, 0]) - 0.5 * dx, float(lat[0, 0]) + 0.5 * dy, dx, dy)


def envi_extra_path(envi_path: Path) -> Path:
    """Second cube of an ENVI export: the bands that have no wavelength."""
    p = Path(envi_path)
    return p.with_name(f"{p.stem}_extra.envi")


def envi_extra_files(hdr_path: Path) -> list[Path]:
    """The second cube (.envi and .hdr) named in this header; empty if none."""
    hdr_path = Path(hdr_path)
    extra = envi_extra_path(hdr_path.with_suffix(".envi"))
    try:
        text = hdr_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [extra, extra.with_suffix(".hdr")] if extra.name in text else []


def envi_is_current(hdr_path: Path) -> bool:
    """False for an ENVI export that has to be made again: written by an earlier
    version (sensor geometry, or bands without wavelength in the main cube), or
    with its second cube missing."""
    try:
        text = Path(hdr_path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    if "geo points" in text:
        return False
    bbl = re.search(r"\bbbl = \{(.*?)\}", text, re.S)
    if bbl and "0" in [v.strip() for v in bbl.group(1).split(",")]:
        return False
    return all(p.is_file() for p in envi_extra_files(hdr_path))


def _write_gdal_pam_aux_xml(aux_path: Path, lat: np.ndarray, lon: np.ndarray) -> bool:
    """Write a portable `<filename>.envi.aux.xml` with EPSG:4326 GCPs for GDAL/QGIS."""
    h, w = lat.shape
    valid = _valid_geo_mask(lat, lon)
    if not np.any(valid):
        return False
    lon_n = _continuous_lon(lon, valid)
    r_idx = np.unique(np.linspace(0, h - 1, min(5, h), dtype=int))
    c_idx = np.unique(np.linspace(0, w - 1, min(5, w), dtype=int))
    gcps: list[str] = []
    gid = 1
    for r in r_idx:
        for c in c_idx:
            if not valid[r, c]:
                continue
            gcps.append(
                f'    <GCP Id="{gid}" Info="" Pixel="{c + 0.5:.1f}" Line="{r + 0.5:.1f}" '
                f'X="{float(lon_n[r, c]):.8f}" Y="{float(lat[r, c]):.8f}" Z="0" />'
            )
            gid += 1
    if len(gcps) < 3:
        rr, cc = np.nonzero(valid)
        step = max(1, rr.size // 9)
        gcps = []
        for idx, (r, c) in enumerate(zip(rr[::step][:9], cc[::step][:9]), 1):
            gcps.append(
                f'    <GCP Id="{idx}" Info="" Pixel="{int(c) + 0.5:.1f}" Line="{int(r) + 0.5:.1f}" '
                f'X="{float(lon_n[r, c]):.8f}" Y="{float(lat[r, c]):.8f}" Z="0" />'
            )
    if not gcps:
        return False
    content = (
        "<PAMDataset>\n"
        '  <GCPList Projection="EPSG:4326">\n'
        + "\n".join(gcps)
        + "\n  </GCPList>\n</PAMDataset>\n"
    )
    aux_path.write_text(content, encoding="utf-8")
    return True


def export_envi(level2_path: str, out_envi: str) -> tuple[Path, Path, list[str]]:
    """
    Export all 2D science and geolocation bands of a Polymer Level-2 product
    (.nc or .hdf) to an ENVI Standard BSQ float32 binary + `.hdr` header, North
    at the top.

    A swath product is placed on a regular EPSG:4326 grid, fine enough to keep the
    sensor pixels, by nearest neighbour: values are copied, never interpolated.
    Some Polymer pixels are repeated, the area outside the scene is NaN, and
    `latitude`/`longitude` keep the position of the copied pixel. A product already on a North-up regular grid, or without
    geolocation, is written as it is.

    ENVI Classic draws the spectral axis backwards when the last bands have no
    wavelength: if there are both kinds, `out_envi` holds the bands with a
    wavelength and `envi_extra_path(out_envi)` all the others, on the same grid.

    All bands are float32, as in the Polymer output: a latitude/longitude value
    stored this way is precise to about 1-2 m.
    """
    # Bands are read once each: caching them would keep the whole product in memory.
    ds = _open(level2_path, cache=False)
    try:
        h_src, w_src = _infer_2d_shape(ds)
        lat_2d, lon_2d = _extract_lat_lon_2d(ds, (h_src, w_src))
        bands = _collect_all_2d_bands(ds, (h_src, w_src))
        # Preserve native geolocation grids losslessly at the end of the ENVI cube.
        for geo_name in ("latitude", "longitude", "lat", "lon"):
            if geo_name in ds.variables:
                da = ds[geo_name]
                if da.ndim == 2 and tuple(da.shape) == (h_src, w_src):
                    if all(bname != geo_name for bname, _ in bands):
                        bands.append((geo_name, da))
        if not bands:
            raise RuntimeError(i18n.t("err.ql.no_variable"))

        out_bin = Path(out_envi)
        out_hdr = out_bin.with_suffix(".hdr")
        out_aux = Path(f"{out_bin}.aux.xml")
        out_bin.parent.mkdir(parents=True, exist_ok=True)
        token = uuid.uuid4().hex[:8]
        tmp_aux = out_bin.with_name(f".{out_bin.name}.{token}.aux.xml.tmp")

        described = [(bname, da, *_envi_band_wavelength(bname, ds)) for bname, da in bands]
        spectral = [band for band in described if band[3]]
        others = [band for band in described if not band[3]]
        extra_bin = envi_extra_path(out_bin) if spectral and others else None
        cubes = [(out_bin, spectral), (extra_bin, others)] if extra_bin else [(out_bin, described)]

        def _tmp(path: Path) -> Path:
            return path.with_name(f".{path.name}.{token}.tmp")

        names: list[str] = []
        try:
            reg = None
            steps = None
            if lat_2d is not None and lon_2d is not None:
                reg = _is_regular_latlon_grid(lat_2d, lon_2d)
                valid = _valid_geo_mask(lat_2d, lon_2d)
                if reg is None and np.any(valid):
                    steps = _north_up_steps(lat_2d, lon_2d, valid)

            index = None
            h_out, w_out = h_src, w_src
            if steps is not None:
                _check_envi_grid_size(lat_2d, lon_2d, valid, steps)
                # Next to the output: the container's /tmp is too small for large scenes.
                with tempfile.TemporaryDirectory(prefix=".polymer_envi_", dir=out_bin.parent) as td:
                    index, (lon_ul, dx, _, lat_ul, _, dy_neg) = _north_up_source_index(
                        lat_2d, lon_2d, valid, steps, Path(td)
                    )
                h_out, w_out = index.shape
                reg = (lon_ul, lat_ul, dx, -dy_neg)

            safe_src = Path(level2_path).name.replace("{", "(").replace("}", ")")
            wrote_aux = False
            for cube_bin, cube_bands in cubes:
                wavelengths: list[str] = []
                bbl: list[str] = []
                cube_names: list[str] = []
                with open(_tmp(cube_bin), "wb") as fh:
                    for bname, da, wl, good in cube_bands:
                        arr = np.asarray(da.values, dtype="<f4")
                        if arr.shape != (h_src, w_src):
                            raise RuntimeError(f"Band {bname!r} shape {arr.shape} != {(h_src, w_src)}")
                        if index is None:
                            np.ascontiguousarray(arr, dtype="<f4").tofile(fh)
                        else:
                            flat = arr.ravel()
                            for top in range(0, h_out, 512):  # a few rows at a time, to save memory
                                rows = index[top : top + 512]
                                np.where(rows >= 0, flat[rows], np.float32(np.nan)).astype("<f4").tofile(fh)
                        cube_names.append(bname)
                        wavelengths.append(f"{wl:g}")
                        bbl.append(str(good))
                names.extend(cube_names)

                note = ", North up" if reg is not None else ""
                if extra_bin and cube_bin == out_bin:
                    note += f"; bands without wavelength in {extra_bin.name}"
                safe_names = [n.replace(",", "_").replace("{", "(").replace("}", ")") for n in cube_names]
                hdr_lines = [
                    "ENVI",
                    f"description = {{Polymer Level-2 export from {safe_src}{note}}}",
                    f"samples = {w_out}",
                    f"lines   = {h_out}",
                    f"bands   = {len(cube_names)}",
                    "header offset = 0",
                    "file type = ENVI Standard",
                    "data type = 4",
                    "interleave = bsq",
                    "sensor type = Unknown",
                    "byte order = 0",
                    "data ignore value = NaN",
                ]
                if reg is not None:
                    lon_ul, lat_ul, dx, dy = reg
                    hdr_lines.append(
                        f"map info = {{Geographic Lat/Lon, 1.0, 1.0, {lon_ul:.8f}, {lat_ul:.8f}, "
                        f"{dx:.10g}, {dy:.10g}, WGS-84, units=Degrees}}"
                    )
                    hdr_lines.append(f"coordinate system string = {{{_WGS84_ENVI_WKT}}}")
                    # Ground control points only for a grid that was not resampled:
                    # they refer to the pixels of the source product.
                    if steps is None and cube_bin == out_bin:
                        wrote_aux = _write_gdal_pam_aux_xml(tmp_aux, lat_2d, lon_2d)

                hdr_lines.append(f"band names = {_format_envi_list(safe_names)}")
                if any(flag == "1" for flag in bbl):
                    hdr_lines.append("wavelength units = Nanometers")
                    hdr_lines.append(f"wavelength = {_format_envi_list(wavelengths)}")
                    hdr_lines.append(f"bbl = {_format_envi_list(bbl)}")
                _tmp(cube_bin.with_suffix(".hdr")).write_text("\n".join(hdr_lines) + "\n", encoding="utf-8")

            # The main cube last: once it is there, the second one is there too.
            for cube_bin, _ in reversed(cubes):
                _tmp(cube_bin).replace(cube_bin)
                _tmp(cube_bin.with_suffix(".hdr")).replace(cube_bin.with_suffix(".hdr"))
            if wrote_aux and tmp_aux.is_file():
                tmp_aux.replace(out_aux)
            else:
                out_aux.unlink(missing_ok=True)
            return out_bin, out_hdr, names
        except Exception:
            for cube_bin, _ in cubes:
                _tmp(cube_bin).unlink(missing_ok=True)
                _tmp(cube_bin.with_suffix(".hdr")).unlink(missing_ok=True)
            tmp_aux.unlink(missing_ok=True)
            raise
    finally:
        ds.close()
