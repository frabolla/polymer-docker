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
    assert "bands   = 2" in hdr
    assert "interleave = bsq" in hdr
    assert "data type = 4" in hdr
    assert "map info = {Geographic Lat/Lon" in hdr
    assert "coordinate system string = {GEOGCS[" in hdr
    assert "wavelength units = Nanometers" in hdr
    # Only bands with a wavelength: ENVI Classic reverses the axis otherwise.
    assert "wavelength = {\n  443, 560\n}" in hdr
    assert "bbl = {\n  1, 1\n}" in hdr
    assert "bands without wavelength in scene_extra.envi" in hdr

    extra_bin = tmp_path / "scene_extra.envi"
    extra_hdr = tmp_path / "scene_extra.hdr"
    extra = extra_hdr.read_text(encoding="utf-8")
    assert "bands   = 3" in extra and "wavelength" not in extra.replace("without wavelength", "")
    assert "band names = {\n  logchl, latitude, longitude\n}" in extra
    assert "map info = {Geographic Lat/Lon" in extra
    assert quicklook.envi_extra_files(hdr_p) == [extra_bin, extra_hdr]
    assert quicklook.envi_extra_files(extra_hdr) == []
    assert quicklook.envi_is_current(hdr_p) and quicklook.envi_is_current(extra_hdr)

    aux_p = tmp_path / "scene.envi.aux.xml"
    assert aux_p.is_file()
    assert 'GCPList Projection="EPSG:4326"' in aux_p.read_text(encoding="utf-8")

    cube = np.fromfile(bin_p, dtype="<f4").reshape((2, h, w))
    np.testing.assert_array_equal(cube[0], rw443)
    np.testing.assert_array_equal(cube[1], rw560)
    rest = np.fromfile(extra_bin, dtype="<f4").reshape((3, h, w))
    np.testing.assert_array_equal(rest, np.stack([logchl, lat, lon]))


def _assert_north_up_copy(bin_p, hdr_p, names, source, complete=True):
    """Every output value is the value of the source pixel named by latitude/longitude."""
    hdr = hdr_p.read_text(encoding="utf-8")
    assert "map info = {Geographic Lat/Lon" in hdr and "geo points" not in hdr
    assert not hdr_p.with_name(bin_p.name + ".aux.xml").exists()
    size = {k: int(hdr.split(f"{k} ")[1].split("= ")[1].split("\n")[0]) for k in ("samples", "lines")}
    # The bands without wavelength are in a second cube, listed after the others in `names`.
    files = [bin_p, *quicklook.envi_extra_files(hdr_p)[:1]]
    cube = np.concatenate([np.fromfile(f, dtype="<f4") for f in files]).reshape(
        (len(names), size["lines"], size["samples"])
    )
    lat_up, lon_up = cube[names.index("latitude")], cube[names.index("longitude")]
    valid = np.isfinite(lat_up)
    # North at the top, West on the left.
    rows = np.where(valid.any(axis=1))[0]
    cols = np.where(valid.any(axis=0))[0]
    assert np.nanmean(lat_up[rows[0]]) > np.nanmean(lat_up[rows[-1]])
    assert np.nanmean(lon_up[:, cols[0]]) < np.nanmean(lon_up[:, cols[-1]])
    index = {
        (float(a), float(o)): rc
        for rc, (a, o) in enumerate(zip(source["latitude"].ravel(), source["longitude"].ravel()))
    }
    picked = np.array([index[(float(a), float(o))] for a, o in zip(lat_up[valid], lon_up[valid])])
    for name, values in source.items():
        np.testing.assert_array_equal(cube[names.index(name)][valid], values.ravel()[picked])
    if complete:  # no Polymer pixel is left out
        assert len(set(picked)) == source["latitude"].size


def _tilted_scene(h, w, lat0, angle, step=0.0003):
    """Square pixels of `step` degrees of latitude, tilted by `angle` degrees."""
    yy, xx = np.meshgrid(np.arange(h) - h / 2, np.arange(w) - w / 2, indexing="ij")
    c, s = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
    lat = lat0 - (xx * s + yy * c) * step
    lon = 10.0 + (xx * c - yy * s) * step / np.cos(np.deg2rad(lat0))
    return {"latitude": lat.astype("float32"), "longitude": lon.astype("float32")}


@pytest.mark.parametrize("lat0", [0.5, 45.0, 70.0])
@pytest.mark.parametrize("angle", [12.0, 45.0, 102.0])
def test_export_envi_keeps_every_pixel_and_the_proportions(tmp_path, lat0, angle):
    pytest.importorskip("osgeo.gdal")
    source = _tilted_scene(60, 60, lat0, angle)
    source["Rw443"] = np.arange(3600, dtype="float32").reshape(60, 60)
    p = str(tmp_path / "s.nc")
    xr.Dataset({k: (("height", "width"), v) for k, v in source.items()}).to_netcdf(p)
    bin_p, hdr_p, names = quicklook.export_envi(p, str(tmp_path / "s.envi"))
    _assert_north_up_copy(bin_p, hdr_p, names, source)
    hdr = hdr_p.read_text(encoding="utf-8")
    dx, dy = (float(v) for v in hdr.split("map info = {")[1].split(",")[5:7])
    assert dx * np.cos(np.deg2rad(lat0)) == pytest.approx(dy, rel=0.02)  # square on the ground
    lines, samples = (int(hdr.split(f"{k} ")[1].split("= ")[1].split("\n")[0]) for k in ("lines", "samples"))
    assert lines * samples < 4.5 * 3600


@pytest.mark.parametrize("scene", ["pole", "one_row"])
def test_export_envi_refuses_what_it_cannot_place(tmp_path, scene):
    pytest.importorskip("osgeo.gdal")
    if scene == "pole":
        yy, xx = np.meshgrid(np.arange(60) - 30.2, np.arange(60) - 30.2, indexing="ij")
        geo = {"latitude": 90 - np.hypot(yy, xx) * 0.01, "longitude": np.rad2deg(np.arctan2(yy, xx))}
    else:
        geo = _tilted_scene(1, 40, 45.0, 12.0)
    source = {**geo, "Rw443": np.ones(geo["latitude"].shape, dtype="float32")}
    p = str(tmp_path / "s.nc")
    xr.Dataset({k: (("height", "width"), v) for k, v in source.items()}).to_netcdf(p)
    with pytest.raises(RuntimeError, match="North-up ENVI"):
        quicklook.export_envi(p, str(tmp_path / "s.envi"))
    assert [f.name for f in tmp_path.iterdir()] == ["s.nc"]  # nothing left behind


def test_export_envi_puts_a_rotated_swath_north_up(tmp_path):
    pytest.importorskip("osgeo.gdal")
    h, w = 40, 32
    yy, xx = np.meshgrid(np.arange(h), np.arange(w), indexing="ij")
    # PRISMA-like layout: rows run East to West, columns North to South, tilted.
    source = {
        "latitude": (45.6 + 0.00006 * yy - 0.00026 * xx).astype("float32"),
        "longitude": (10.6 - 0.00038 * yy - 0.00009 * xx).astype("float32"),
        "Rw443": np.random.default_rng(3).random((h, w), dtype="float32"),
    }
    source["Rw443"][5, :] = np.nan
    p = str(tmp_path / "swath.nc")
    xr.Dataset({k: (("height", "width"), v) for k, v in source.items()}).to_netcdf(p)
    bin_p, hdr_p, names = quicklook.export_envi(p, str(tmp_path / "swath.envi"))
    _assert_north_up_copy(bin_p, hdr_p, names, source)
    assert quicklook.envi_is_current(hdr_p)


def test_envi_in_sensor_geometry_is_not_current(tmp_path):
    hdr = tmp_path / "old.hdr"
    hdr.write_text("ENVI\ngeo points = {\n  1.0, 1.0, 45.0, 10.0\n}\n", encoding="utf-8")
    assert not quicklook.envi_is_current(hdr)
    assert not quicklook.envi_is_current(tmp_path / "missing.hdr")
    # One cube ending with bands without wavelength: the axis comes out reversed.
    hdr.write_text("ENVI\nwavelength = {\n  443, 0\n}\nbbl = {\n  1, 0\n}\n", encoding="utf-8")
    assert not quicklook.envi_is_current(hdr)
    # The second cube named in the header has to be there.
    hdr.write_text("ENVI\ndescription = {bands without wavelength in old_extra.envi}\n", encoding="utf-8")
    assert not quicklook.envi_is_current(hdr)
    (tmp_path / "old_extra.envi").write_bytes(b"x")
    (tmp_path / "old_extra.hdr").write_text("ENVI\n", encoding="utf-8")
    assert quicklook.envi_is_current(hdr)


# PRISMA VNIR nominal wavelengths written by Polymer v5 as `bands` labels
# (polymer.params.bands_prisma, used by prisma_bands_l1 / bands_rw).
_PRISMA_V5_BANDS = [
    406, 415, 423, 431, 438, 446, 453, 460, 468, 475,
    482, 489, 497, 504, 512, 519, 527, 535, 542, 550,
    559, 567, 575, 583, 592, 601, 609, 618, 627, 636,
    645, 655, 664, 674, 684, 694, 703, 713, 723, 733,
    744, 754, 764, 775, 785, 796, 806, 817, 827, 838,
    849, 859, 870, 881, 892, 902, 913, 923, 934, 944,
    956, 967, 977,
]


def _write_prisma_v5_l2(path, h=14, w=11):
    """A Polymer v5 PRISMA Level-2 (split_bands=False): rho_w(y, x, bands) + flags."""
    rng = np.random.default_rng(5)
    nb = len(_PRISMA_V5_BANDS)
    # Rotated swath (PRISMA scenes are not North-up).
    yy, xx = np.meshgrid(np.arange(h), np.arange(w), indexing="ij")
    lat = (45.6 - 0.002 * yy - 0.0008 * xx).astype("float32")
    lon = (10.6 + 0.0009 * yy + 0.0025 * xx).astype("float32")
    flags = np.zeros((h, w), dtype="uint16")
    flags[0, :] = 1  # LAND
    flags[1, :3] = 2  # CLOUD_BASE
    rho_w = rng.random((h, w, nb), dtype="float32") * 0.05
    rho_w[0, :, :] = np.nan  # land pixels
    xr.Dataset(
        data_vars={
            "latitude": (("y", "x"), lat),
            "longitude": (("y", "x"), lon),
            "flags": (("y", "x"), flags, {
                "flag_meanings": "LAND CLOUD_BASE L1_INVALID",
                "flag_masks": np.array([1, 2, 4], dtype="uint16"),
            }),
            "rho_w": (("y", "x", "bands"), rho_w),
            "cwav": (("bands",), (np.array(_PRISMA_V5_BANDS, dtype="float32") + 0.37)),
            "Rnir": (("y", "x"), rng.random((h, w), dtype="float32")),
            "logchl": (("y", "x"), rng.random((h, w), dtype="float32")),
        },
        coords={"bands": np.array(_PRISMA_V5_BANDS, dtype="int64")},
        attrs={"sensor": "PRISMA", "split_bands": 0},
    ).to_netcdf(path)
    return str(path)


def test_prisma_v5_quicklook_rgb_flags_and_north_up(tmp_path):
    p = _write_prisma_v5_l2(tmp_path / "PRS_L1_STD_OFFL_x.he5.polymer.nc")

    # The RGB composite picks the nearest PRISMA bands in the 3D rho_w cube.
    ds = xr.open_dataset(p)
    try:
        assert int(quicklook._find_band_var(ds, quicklook._RW_PREFIXES, 665)["bands"]) == 664
        assert int(quicklook._find_band_var(ds, quicklook._RW_PREFIXES, 443)["bands"]) == 446
    finally:
        ds.close()

    png = tmp_path / "rgb.png"
    assert quicklook.make_png(p, str(png)) == quicklook.i18n.t("quicklook.rgb")
    assert png.stat().st_size > 0

    png_flags = tmp_path / "flags.png"
    assert "flags" in quicklook.make_flags_png(p, str(png_flags))
    assert png_flags.stat().st_size > 0

    pytest.importorskip("scipy")
    png_n = tmp_path / "rgb_north.png"
    quicklook.make_png(p, str(png_n), north_up=True)
    assert png_n.stat().st_size > 0
    png_fn = tmp_path / "flags_north.png"
    quicklook.make_flags_png(p, str(png_fn), north_up=True)
    assert png_fn.stat().st_size > 0


def test_prisma_v5_envi_export_keeps_every_band(tmp_path):
    pytest.importorskip("osgeo.gdal")
    p = _write_prisma_v5_l2(tmp_path / "prisma_v5.nc")
    bin_p, hdr_p, names = quicklook.export_envi(p, str(tmp_path / "prisma_v5.envi"))
    rw_names = [n for n in names if n.startswith("rho_w")]
    assert rw_names == [f"rho_w{b}" for b in _PRISMA_V5_BANDS]
    assert {"flags", "logchl", "Rnir", "latitude", "longitude"} <= set(names)
    assert "cwav" not in names

    hdr = hdr_p.read_text(encoding="utf-8")
    extra = quicklook.envi_extra_files(hdr_p)[1].read_text(encoding="utf-8")
    assert f"bands   = {len(rw_names)}" in hdr
    assert f"bands   = {len(names) - len(rw_names)}" in extra and names[: len(rw_names)] == rw_names
    assert "0" not in [v.strip() for v in hdr.split("bbl = {")[1].split("}")[0].split(",")]
    # ENVI wavelengths come from the actual central wavelengths (cwav).
    assert "406.37" in hdr and "977.37" in hdr

    # Values are copied, not changed.
    ds = xr.open_dataset(p)
    try:
        source = {
            "latitude": ds["latitude"].values,
            "longitude": ds["longitude"].values,
            "rho_w664": ds["rho_w"].sel(bands=664).values,
            "flags": ds["flags"].values.astype("float32"),
        }
    finally:
        ds.close()
    # This grid is strongly sheared, unlike a real sensor: not every pixel is sampled.
    _assert_north_up_copy(bin_p, hdr_p, names, source, complete=False)


def test_prisma_v5_geotiff_multiband(tmp_path):
    rasterio = pytest.importorskip("rasterio")
    pytest.importorskip("scipy")
    p = _write_prisma_v5_l2(tmp_path / "prisma_v5.nc")
    tif = tmp_path / "prisma_v5.tif"
    names = quicklook.export_geotiff_multiband(p, str(tif))
    assert [n for n in names if n.startswith("rho_w")] == [f"rho_w{b}" for b in _PRISMA_V5_BANDS]
    assert "flags" in names
    with rasterio.open(str(tif)) as src:
        assert src.crs.to_epsg() == 4326
        assert src.count == len(names)


def _write_hdf4(path, arrays):
    pyhdf = pytest.importorskip("pyhdf.SD")
    types = {"float32": pyhdf.SDC.FLOAT32, "uint16": pyhdf.SDC.UINT16}
    sd = pyhdf.SD(str(path), pyhdf.SDC.WRITE | pyhdf.SDC.CREATE | pyhdf.SDC.TRUNC)
    for name, arr in arrays.items():
        sds = sd.create(name, types[arr.dtype.name], arr.shape)
        sds[:] = arr
        sds.endaccess()
    sd.end()


def test_hdf4_output_lists_maps_and_keeps_flag_bits(tmp_path):
    path = tmp_path / "out.hdf"
    ramp = np.linspace(0.0, 1.0, 20, dtype="float32").reshape(4, 5)
    _write_hdf4(path, {
        "latitude": ramp + 40.0, "longitude": ramp + 10.0, "Rw443": ramp, "Rw560": ramp,
        "Rw665": ramp, "bitmask": np.full((4, 5), 2, dtype="uint16"),
    })
    names = quicklook.list_2d_vars(str(path))
    assert {"Rw443", "Rw560", "Rw665", "bitmask"} <= set(names)
    ds = quicklook._open(str(path))
    try:
        assert ds["bitmask"].dtype == np.uint16
        np.testing.assert_allclose(ds["Rw443"].values, ramp)
    finally:
        ds.close()
    quicklook.make_png(str(path), str(tmp_path / "rgb.png"))
    quicklook.make_flags_png(str(path), str(tmp_path / "flags.png"))


def test_resampler_keeps_resolution_on_a_rotated_swath():
    pytest.importorskip("scipy")
    rows, cols = np.mgrid[0:100, 0:100].astype("float64")
    angle = np.deg2rad(45.0)
    lat = 0.01 * (rows * np.cos(angle) - cols * np.sin(angle))
    lon = 0.01 * (rows * np.sin(angle) + cols * np.cos(angle))
    res = quicklook._build_north_up_resampler(lat, lon, metric_aspect=False)
    pixel = (res.lon_max - res.lon_min) / res.out_w
    assert pixel == pytest.approx(0.01, rel=0.05)
    out = res.resample(np.ones_like(lat, dtype="float32"))
    assert np.isfinite(out[res.out_h // 2, res.out_w // 2])


def test_continuous_longitude_across_the_antimeridian():
    lon = np.array([[179.5, 179.9, -179.7, -179.3]])
    out = quicklook._continuous_lon(lon, np.ones_like(lon, dtype=bool))
    assert np.all(np.diff(out) > 0) and np.ptp(out) < 2.0


def test_close_band_centres_get_distinct_names():
    assert quicklook._band_labels([442.6, 443.4, 560.0]) == ["442.60", "443.40", "560"]
    assert quicklook._BANDNAME_RE.match("Rw442.60").group(2) == "442.60"
