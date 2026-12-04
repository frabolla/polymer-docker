"""quicklook against a synthetic Polymer-shaped Level-2 NetCDF.

Skipped where xarray / netCDF4 are absent (e.g. the lean CI 'test' job); runs in
the container image, which has the full scientific stack.
"""
import numpy as np
import pytest

xr = pytest.importorskip("xarray")
pytest.importorskip("netCDF4")

import quicklook


def _write_l2(path, band_names=("Rw443", "Rw560", "Rw665"), extra=None, shape=(12, 10)):
    """A Level-2-like file: 2D vars over ('height', 'width'), like level2_nc.py."""
    first_extra = next(iter((extra or {}).values()), None)
    if first_extra is not None and np.asarray(first_extra).ndim == 2:
        h, w = np.asarray(first_extra).shape
    else:
        h, w = shape
    rng = np.random.default_rng(0)
    data = {name: (("height", "width"), rng.random((h, w), dtype="float32"))
            for name in band_names}
    data["logchl"] = (("height", "width"), rng.random((h, w), dtype="float32"))
    data["latitude"] = (("height", "width"), rng.random((h, w), dtype="float32"))
    data["longitude"] = (("height", "width"), rng.random((h, w), dtype="float32"))
    for k, v in (extra or {}).items():
        data[k] = (("height", "width"), v)
    xr.Dataset(data).to_netcdf(path)
    return str(path)


def test_list_2d_vars_finds_maps(tmp_path):
    p = _write_l2(tmp_path / "out.nc")
    got = quicklook.list_2d_vars(p)
    assert {"Rw443", "Rw560", "Rw665", "logchl", "latitude", "longitude"} <= set(got)


def test_make_png_auto_uses_rgb(tmp_path):
    p = _write_l2(tmp_path / "out.nc")
    out = tmp_path / "prev.png"
    desc = quicklook.make_png(p, str(out))
    assert out.exists() and out.stat().st_size > 0
    assert desc == quicklook.i18n.t("quicklook.rgb")


def test_rgb_matches_nearest_wavelength(tmp_path):
    # Band centres offset from the nominal 443/560/665 (hyperspectral-style).
    p = _write_l2(tmp_path / "out.nc", band_names=("Rw444", "Rw558", "Rw667"))
    out = tmp_path / "prev.png"
    desc = quicklook.make_png(p, str(out))
    assert desc == quicklook.i18n.t("quicklook.rgb")


def test_falls_back_to_logchl_when_no_bands(tmp_path):
    p = _write_l2(tmp_path / "out.nc", band_names=())
    out = tmp_path / "prev.png"
    desc = quicklook.make_png(p, str(out))
    assert out.exists()
    assert "logchl" in desc or desc == quicklook.i18n.t("quicklook.map_chl", name="logchl")


def test_first_informative_2d_skips_coordinates(tmp_path):
    p = tmp_path / "coords_plus_one.nc"
    h, w = 5, 5
    xr.Dataset(
        {
            "latitude": (("height", "width"), np.zeros((h, w), "float32")),
            "longitude": (("height", "width"), np.zeros((h, w), "float32")),
            "bitmask": (("height", "width"), np.ones((h, w), "float32")),
        }
    ).to_netcdf(p)
    ds = quicklook._open(str(p))
    try:
        # 'bitmask' is picked ahead of the latitude/longitude coordinate ramps
        assert quicklook._first_informative_2d(ds, str(p)) == "bitmask"
    finally:
        ds.close()


def test_make_png_specific_var(tmp_path):
    p = _write_l2(tmp_path / "out.nc")
    out = tmp_path / "prev.png"
    desc = quicklook.make_png(p, str(out), var="logchl")
    assert out.exists() and out.stat().st_size > 0
    assert "logchl" in desc


def test_make_flags_png_summary_and_single(tmp_path):
    flags_arr = np.zeros((12, 10), dtype=np.int32)
    flags_arr[:3, :] = 1  # LAND
    flags_arr[3:5, :] = 2  # CLOUD_BASE
    flags_arr[5, :] = 512  # EXTERNAL_MASK
    p = _write_l2(tmp_path / "out_flags.nc", extra={"bitmask": flags_arr})

    out_sum = tmp_path / "flags_sum.png"
    desc_sum = quicklook.make_flags_png(p, str(out_sum))
    assert out_sum.exists() and out_sum.stat().st_size > 0
    assert "bitmask" in desc_sum

    out_land = tmp_path / "flags_land.png"
    desc_land = quicklook.make_flags_png(p, str(out_land), flag_name="LAND")
    assert out_land.exists() and out_land.stat().st_size > 0
    assert "LAND" in desc_land

    out_pf = tmp_path / "flags_postfilter.png"
    desc_pf = quicklook.make_flags_png(p, str(out_pf), flag_name="POSTFILTER")
    assert out_pf.exists() and out_pf.stat().st_size > 0
    assert "POSTFILTER" in desc_pf


def test_export_geotiff(tmp_path):
    pytest.importorskip("rasterio")
    pytest.importorskip("scipy")

    h, w = 12, 10
    lat = np.broadcast_to(np.linspace(45.0, 44.0, h)[:, None], (h, w)).astype("float32")
    lon = np.broadcast_to(np.linspace(10.0, 11.0, w)[None, :], (h, w)).astype("float32")
    p = _write_l2(tmp_path / "geo.nc", extra={"latitude": lat, "longitude": lon})

    tif = tmp_path / "geo.tif"
    desc = quicklook.export_geotiff(p, str(tif), var="logchl")
    assert tif.exists() and tif.stat().st_size > 0
    assert desc == "logchl"


def test_v5_flags_nonsplit_rgb_and_geotiff_antimeridian(tmp_path):
    h, w = 12, 10
    rng = np.random.default_rng(1)
    flags_f = np.zeros((h, w), dtype="float32")
    flags_f[0, 0] = np.nan  # NaN fill value must not crash int64 cast
    flags_f[1, :] = 1.0  # LAND

    # Non-split v5 dataset with string band names and cwav wavelengths
    lat = np.broadcast_to(np.linspace(20.0, 19.0, h)[:, None], (h, w)).astype("float32")
    lon_antimeridian = np.broadcast_to(
        np.array([178.0, 178.5, 179.0, 179.5, 179.9, -179.8, -179.3, -178.8, -178.3, -178.0], dtype="float32")[None, :],
        (h, w),
    )
    ds = xr.Dataset(
        data_vars={
            "rho_w": (("y", "x", "bands"), rng.random((h, w, 3), dtype="float32")),
            "cwav": (("bands",), np.array([443.1, 560.2, 665.3], dtype="float32")),
            "flags": (("y", "x"), flags_f),
            "latitude": (("y", "x"), lat),
            "longitude": (("y", "x"), lon_antimeridian),
        },
        coords={"bands": ["Oa03", "Oa06", "Oa08"]},
    )
    p = str(tmp_path / "v5_nonsplit.nc")
    ds.to_netcdf(p)

    png_rgb = tmp_path / "v5_rgb.png"
    assert quicklook.make_png(p, str(png_rgb)) == quicklook.i18n.t("quicklook.rgb")
    assert png_rgb.exists() and png_rgb.stat().st_size > 0

    png_flags = tmp_path / "v5_flags.png"
    desc_flags = quicklook.make_flags_png(p, str(png_flags))
    assert "flags" in desc_flags
    assert png_flags.exists() and png_flags.stat().st_size > 0

    rasterio = pytest.importorskip("rasterio")
    pytest.importorskip("scipy")
    tif = tmp_path / "v5_geo.tif"
    desc_tif = quicklook.export_geotiff(p, str(tif))
    assert tif.exists() and tif.stat().st_size > 0
    assert "RGB" in desc_tif
    with rasterio.open(str(tif)) as src:
        assert src.count == 3
        # Unwrapped antimeridian bounds span ~4 deg, not ~358 deg
        assert (src.bounds.right - src.bounds.left) < 10.0


def test_export_geotiff_multiband_orders_bands_and_sets_descriptions(tmp_path):
    rasterio = pytest.importorskip("rasterio")
    pytest.importorskip("scipy")

    h, w = 12, 10
    lat = np.broadcast_to(np.linspace(45.0, 44.0, h)[:, None], (h, w)).astype("float32")
    lon = np.broadcast_to(np.linspace(10.0, 11.0, w)[None, :], (h, w)).astype("float32")
    bitmask = np.zeros((h, w), dtype=np.int32)
    bitmask[0, :] = 1
    p = _write_l2(
        tmp_path / "prisma_like.nc",
        band_names=("Rw664", "Rw446", "Rw560"),
        extra={"latitude": lat, "longitude": lon, "bitmask": bitmask},
    )

    tif = tmp_path / "prisma_like.tif"
    names = quicklook.export_geotiff_multiband(p, str(tif))
    assert names[:3] == ["Rw446", "Rw560", "Rw664"]
    assert "logchl" in names and "bitmask" in names
    assert "latitude" not in names and "longitude" not in names

    with rasterio.open(str(tif)) as src:
        assert src.crs.to_epsg() == 4326
        assert src.count == len(names)
        assert list(src.descriptions) == names


def test_north_up_resampler_reorients_rotated_prisma_like_grid():
    pytest.importorskip("scipy")

    # PRISMA-like layout: axis 0 = East->West, axis 1 = North->South (North is at col=0)
    h, w = 24, 20
    lat = np.broadcast_to(np.linspace(45.7, 45.4, w)[None, :], (h, w)).astype("float32")
    lon = np.broadcast_to(np.linspace(10.8, 10.4, h)[:, None], (h, w)).astype("float32")
    resampler = quicklook._build_north_up_resampler(
        lat, lon, max_source_dim=1500, max_out_dim=200, metric_aspect=True
    )
    lat_up = resampler.resample(lat, fill=np.nan, out_dtype="float32")
    lon_up = resampler.resample(lon, fill=np.nan, out_dtype="float32")

    # Top row must be northernmost, bottom row southernmost
    assert np.nanmean(lat_up[0, :]) > np.nanmean(lat_up[-1, :])
    # Left column must be westernmost, right column easternmost
    assert np.nanmean(lon_up[:, 0]) < np.nanmean(lon_up[:, -1])


def test_make_png_and_flags_north_up(tmp_path):
    pytest.importorskip("scipy")

    h, w = 24, 20
    lat = np.broadcast_to(np.linspace(45.7, 45.4, w)[None, :], (h, w)).astype("float32")
    lon = np.broadcast_to(np.linspace(10.8, 10.4, h)[:, None], (h, w)).astype("float32")
    bitmask = np.zeros((h, w), dtype=np.int32)
    bitmask[:4, :] = 1  # LAND
    p = _write_l2(
        tmp_path / "rotated.nc",
        extra={"latitude": lat, "longitude": lon, "bitmask": bitmask},
    )

    out_rgb = tmp_path / "rgb_north.png"
    desc_rgb = quicklook.make_png(p, str(out_rgb), north_up=True)
    assert out_rgb.exists() and out_rgb.stat().st_size > 0
    assert quicklook.i18n.t("quicklook.north_up_tag") in desc_rgb

    out_var = tmp_path / "var_north.png"
    desc_var = quicklook.make_png(p, str(out_var), var="logchl", north_up=True)
    assert out_var.exists() and out_var.stat().st_size > 0
    assert "logchl" in desc_var
    assert quicklook.i18n.t("quicklook.north_up_tag") in desc_var

    out_flags = tmp_path / "flags_north.png"
    desc_flags = quicklook.make_flags_png(p, str(out_flags), north_up=True)
    assert out_flags.exists() and out_flags.stat().st_size > 0
    assert quicklook.i18n.t("quicklook.north_up_tag") in desc_flags

    out_flag = tmp_path / "flag_land_north.png"
    desc_flag = quicklook.make_flags_png(p, str(out_flag), flag_name="LAND", north_up=True)
    assert out_flag.exists() and out_flag.stat().st_size > 0
    assert "LAND" in desc_flag
    assert quicklook.i18n.t("quicklook.north_up_tag") in desc_flag


def test_export_envi_lossless_and_header(tmp_path):
    h, w = 8, 6
    rng = np.random.default_rng(7)
    rw443 = rng.random((h, w), dtype="float32")
    rw560 = rng.random((h, w), dtype="float32")
    rw560[0, 0] = np.nan
    logchl = rng.random((h, w), dtype="float32")
    lat = np.broadcast_to(np.linspace(45.0, 44.0, h)[:, None], (h, w)).astype("float32")
    lon = np.broadcast_to(np.linspace(10.0, 11.0, w)[None, :], (h, w)).astype("float32")

    p = str(tmp_path / "scene.nc")
    xr.Dataset(
        {
            "Rw560": (("height", "width"), rw560),
            "Rw443": (("height", "width"), rw443),
            "logchl": (("height", "width"), logchl),
            "latitude": (("height", "width"), lat),
            "longitude": (("height", "width"), lon),
        }
    ).to_netcdf(p)

    out_envi = tmp_path / "scene.envi"
    bin_p, hdr_p, names = quicklook.export_envi(p, str(out_envi))
    assert bin_p.is_file() and hdr_p.is_file()
    assert names == ["Rw443", "Rw560", "logchl", "latitude", "longitude"]

    hdr = hdr_p.read_text(encoding="utf-8")
    assert f"samples = {w}" in hdr
    assert f"lines   = {h}" in hdr
    assert "bands   = 5" in hdr
    assert "interleave = bsq" in hdr
    assert "data type = 4" in hdr
    assert "map info = {Geographic Lat/Lon" in hdr
    assert "coordinate system string = {GEOGCS[" in hdr
    assert "wavelength units = Nanometers" in hdr
    assert "443, 560, 0, 0, 0" in hdr
    assert "1, 1, 0, 0, 0" in hdr

    aux_p = tmp_path / "scene.envi.aux.xml"
    assert aux_p.is_file()
    assert 'GCPList Projection="EPSG:4326"' in aux_p.read_text(encoding="utf-8")

    # Rotated swath grid must emit `geo points` instead of `map info`.
    lat_rot = np.broadcast_to(np.linspace(45.7, 45.4, w)[None, :], (h, w)).astype("float32")
    lon_rot = np.broadcast_to(np.linspace(10.8, 10.4, h)[:, None], (h, w)).astype("float32")
    p_rot = str(tmp_path / "swath.nc")
    xr.Dataset(
        {
            "Rw443": (("height", "width"), rw443),
            "latitude": (("height", "width"), lat_rot),
            "longitude": (("height", "width"), lon_rot),
        }
    ).to_netcdf(p_rot)
    _, rot_hdr_p, _ = quicklook.export_envi(p_rot, str(tmp_path / "swath.envi"))
    rot_hdr = rot_hdr_p.read_text(encoding="utf-8")
    assert "geo points = {" in rot_hdr
    assert "map info =" not in rot_hdr
    assert "coordinate system string = {GEOGCS[" in rot_hdr
    assert (tmp_path / "swath.envi.aux.xml").is_file()

    cube = np.fromfile(bin_p, dtype="<f4").reshape((5, h, w))
    np.testing.assert_allclose(cube[0], rw443, equal_nan=True)
    np.testing.assert_allclose(cube[1], rw560, equal_nan=True)
    np.testing.assert_allclose(cube[2], logchl, equal_nan=True)
    np.testing.assert_allclose(cube[3], lat, equal_nan=True)
    np.testing.assert_allclose(cube[4], lon, equal_nan=True)
