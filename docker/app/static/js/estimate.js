// Live estimate of the memory and disk a run needs.

import { esc, t } from "./i18n.js";
import { icon } from "./icons.js";
import { effectiveDefaultMp, effectiveMaxCores, productMap, resolveEffectiveApi } from "./schema.js";
import { state } from "./store.js";
import { badge } from "./ui.js";

export function jobInfo(prodName) {
  const f = state.f;
  const p = productMap().get(prodName);
  const ov = f.overrides[prodName] || {};
  const rawSensor = ov.sensor || f.sensor;
  const sensor = rawSensor && rawSensor !== "auto" ? rawSensor : (p && p.detected_sensor) || "auto";
  const rawApi = ov.api || f.api;
  const anc = ov.ancillary || f.ancillary;
  const outName = f.selectedProducts.length === 1 ? f.outputName : (ov.output_name || "");
  const effApi = resolveEffectiveApi({ prodName, sensor, rawApi, ancillary: anc, outName });
  return {
    product: p,
    sensor,
    api: effApi,
    ancillary: anc,
    landmask: ov.landmask || f.landmask,
    output: outName,
    fmt: effApi === "v5" ? "netcdf4" : f.fmt,
  };
}

export function ramInfo() {
  const res = (state.jobs && state.jobs.resources) || {};
  const rs = state.resourceSettings || {};
  const dockerMb = res.mem_total_mb != null ? Number(res.mem_total_mb) : (rs.hw_ram_gb != null ? Number(rs.hw_ram_gb) * 1024 : null);
  const hostMb = res.host_mem_total_mb != null ? Number(res.host_mem_total_mb) : null;
  const tier = (mb, explicit) => {
    if (explicit && explicit !== "unknown") return explicit;
    if (mb == null || !(mb > 0)) return "unknown";
    if (mb < 7400) return "low";
    if (mb < 15000) return "minimal";
    return "optimal";
  };
  return {
    dockerMb,
    dockerGb: dockerMb != null ? (dockerMb / 1024).toFixed(1) : null,
    hostMb,
    hostGb: hostMb != null ? (hostMb / 1024).toFixed(1) : null,
    dockerStatus: tier(dockerMb, res.docker_ram_status),
    hostStatus: tier(hostMb, res.host_ram_status),
  };
}

// True when the crop parameters select less than the full scene (polymer_job.has_crop).
export function cropActive() {
  const f = state.f;
  const sline = Number(f.paramValues.sline ?? 0);
  const eline = Number(f.paramValues.eline ?? -1);
  const scol = Number(f.paramValues.scol ?? 0);
  const ecol = Number(f.paramValues.ecol ?? -1);
  return (Number.isFinite(sline) && sline > 0)
    || (Number.isFinite(scol) && scol > 0)
    || (Number.isFinite(eline) && eline >= 0)
    || (Number.isFinite(ecol) && ecol >= 0);
}

// polymer_job.v5_crop_supported: can a crop be mapped onto the v5 grid?
export function v5CropSupported(prodName, sensor) {
  const s = String(sensor || "auto").toUpperCase();
  if (s === "MERIS") return String(prodName || "").toUpperCase().endsWith(".N1");
  return ((state.schema && state.schema.V5_CROP_SENSORS) || []).includes(s);
}

function estimateCropScale(sensor, resM) {
  const f = state.f;
  const sline = Number(f.paramValues.sline ?? 0);
  const eline = Number(f.paramValues.eline ?? -1);
  const scol = Number(f.paramValues.scol ?? 0);
  const ecol = Number(f.paramValues.ecol ?? -1);
  if (!cropActive()) return 1.0;
  let refPx = 3000 * 3000;
  if (sensor === "msi") refPx = resM === "10" ? 10980 * 10980 : resM === "20" ? 5490 * 5490 : 1830 * 1830;
  else if (sensor === "olci") refPx = 4090 * 4865;
  else if (sensor === "meris") refPx = 2241 * 4481;
  else if (sensor === "landsat8") refPx = 7700 * 7600;
  else if (sensor === "prisma") refPx = 1000 * 1000;
  else if (sensor === "hico") refPx = 2000 * 512;
  if (eline > sline && sline >= 0 && ecol > scol && scol >= 0) {
    const area = (eline - sline) * (ecol - scol);
    return Math.max(0.15, Math.min(1.0, area / refPx));
  }
  return 0.65;
}

// Bands read by default on v5; same table as polymer_job._V5_HYPERSPECTRAL_BANDS.
const V5_HYPERSPECTRAL_BANDS = { prisma: 63, hico: 81, hypso: 114, enmap: 91, pace_oci: 236 };

// polymer_job._crop_size
function cropSize(height, width) {
  const v = state.f.paramValues;
  const size = (first, last, full) => {
    const a = Number(first ?? 0);
    const b = Number(last ?? -1);
    const n = (b >= 0 ? Math.min(b, full) : full) - Math.max(a, 0);
    return n > 0 ? n : full;
  };
  return [size(v.sline, v.eline, height), size(v.scol, v.ecol, width)];
}

// polymer_job._hyperspectral_v5_mb
function hyperspectralV5Mb(sensor, cropScale, threads, factor) {
  let block = 500 * 500;
  try {
    const ch = JSON.parse(String(state.f.paramValues.chunks || "null"));
    // A negative size means the whole dimension (dask): count it as 1000 pixels.
    const side = (n) => (Number(n || 500) > 0 ? Number(n || 500) : 1000);
    if (ch && typeof ch === "object") block = side(ch.y) * side(ch.x);
  } catch (_) {}
  let pixels = Math.max(1, threads) * block;
  if (sensor === "prisma") {
    const [rows, cols] = cropSize(1000, 1000);
    pixels = Math.min(pixels, rows * cols);
  }
  return 650 * cropScale + 25 * V5_HYPERSPECTRAL_BANDS[sensor] * pixels / 250000 * factor;
}

// polymer_job._prisma_v4_mb
function prismaV4Mb(processes, factor) {
  const [rows, cols] = cropSize(1000, 1000);
  const width = cols / 1000;
  const strips = processes > 0 ? Math.min(Math.ceil(rows / 100), processes + 3) : 0;
  return 290 + 1200 * width * factor + strips * (100 + 330 * width);
}

export function estimateRunResources() {
  const f = state.f;
  const prodMap = productMap();
  const ri = ramInfo();
  const capCores = effectiveMaxCores();
  const rs = state.resourceSettings || {};
  const cfgRamGb = rs.max_ram_gb != null ? Number(rs.max_ram_gb) : null;
  const maxWorkers = f.execMode === "parallel" ? Math.max(1, Math.min(Math.max(2, Number(f.maxWorkers || 2)), capCores)) : 1;
  const selected = f.selectedProducts.length ? f.selectedProducts : [];
  const slots = selected.length ? Math.min(maxWorkers, selected.length) : (f.execMode === "parallel" ? maxWorkers : 1);

  const rawMp = parseInt(f.paramValues.multiprocessing ?? effectiveDefaultMp(), 10);
  let reqMp = Number.isFinite(rawMp) ? rawMp : effectiveDefaultMp();
  if (reqMp > capCores) reqMp = capCores;
  let effMp = reqMp < 0 ? capCores : Math.max(0, reqMp);
  if (slots > 1 && f.balanceCores) {
    const perJob = Math.floor(capCores / slots);
    const balanced = perJob <= 1 ? 0 : perJob;
    if (reqMp < 0 || reqMp > Math.max(1, perJob) || (perJob <= 1 && reqMp === 1)) effMp = balanced;
  }

  const targets = selected.length ? selected : ["__preview__"];
  const jobRams = [];
  let diskOutMb = 0;
  let diskCacheMb = 0;
  const seenDrivers = new Set();

  for (const name of targets) {
    const p = prodMap.get(name);
    const ov = name === "__preview__" ? {} : (f.overrides[name] || {});
    const rawSensor = ov.sensor || f.sensor;
    const effSensor = rawSensor && rawSensor !== "auto" ? rawSensor : (p && p.detected_sensor) || "auto";
    const sensor = effSensor.toLowerCase();
    const rawApi = ov.api || f.api;
    const api = resolveEffectiveApi({
      prodName: name === "__preview__" ? "" : name,
      sensor: effSensor,
      rawApi,
      ancillary: ov.ancillary || f.ancillary,
      outName: selected.length === 1 ? f.outputName : (ov.output_name || ""),
    });
    const resM = String(f.resolution || "60");
    const cropScale = estimateCropScale(sensor, resM);

    let baseMb = api === "v5" ? 620 : 480;
    let sceneMb = 350;
    if (sensor === "msi") sceneMb = resM === "10" ? 2200 : resM === "20" ? 950 : 380;
    else if (["prisma", "hico", "pace_oci", "hypso", "enmap"].includes(sensor)) sceneMb = 1100;
    else if (["olci", "meris", "landsat8", "sgli", "venus"].includes(sensor)) sceneMb = 500;
    sceneMb *= cropScale;

    const landmode = ov.landmask || f.landmask || "mask";
    let maskFactor = 1;
    if (landmode === "process" || f.processLandExtra) maskFactor *= 1.15;
    if (!f.cloudmaskEnabled) maskFactor *= 1.10;
    sceneMb *= maskFactor;

    let workersMb = 0;
    if (effMp > 0) {
      let perW = (api === "v5" ? 420 : 310) + 0.25 * sceneMb;
      if (api === "v5" && f.paramValues.chunks) {
        try {
          const ch = JSON.parse(String(f.paramValues.chunks));
          if (ch && typeof ch === "object") {
            const px = Number(ch.y || 200) * Number(ch.x || 200);
            if (px > 250000) perW *= 1.2;
            else if (px > 0 && px <= 40000) perW *= 0.85;
          }
        } catch (_) {}
      }
      workersMb = effMp * perW;
    }

    if (api === "v5" && sensor in V5_HYPERSPECTRAL_BANDS) {
      baseMb = 600;
      workersMb = 0;
      sceneMb = hyperspectralV5Mb(sensor, cropScale, effMp, maskFactor);
    } else if (api === "v4" && sensor === "prisma") {
      baseMb = 0;
      workersMb = 0;
      sceneMb = prismaV4Mb(effMp, maskFactor);
    }

    let extraMb = 0;
    if (landmode === "gsw") {
      const agg = Math.max(1, Number(f.gswAgg || 1));
      const gswBase = (sensor === "msi" && resM === "10") ? 520 : 360;
      extraMb += Math.max(120, (gswBase / Math.sqrt(agg)) * Math.max(0.35, cropScale));
      seenDrivers.add("GSW");
    }
    if ((f.externalMaskPath || "").trim()) {
      extraMb += ((sensor === "msi" && resM === "10") ? 320 : 160) * Math.max(0.35, cropScale);
    }
    if (Number(f.paramValues.uncertainties || 0)) extraMb += 240;
    if (api === "v4") {
      const dsPreset = String(f.paramValues.v4_dataset_preset || "default").toLowerCase();
      if (dsPreset === "all") extraMb += 280;
      else if (dsPreset !== "default") extraMb += 140;
    } else {
      const outMode = String(f.paramValues.outputs || "tags");
      const tags = Array.isArray(f.paramValues.outputs_tags) ? f.paramValues.outputs_tags : [];
      if (outMode === "all" || tags.includes("debug")) extraMb += 300;
    }
    if (f.exportEnvi) {
      extraMb += 220;
      seenDrivers.add("ENVI");
    }
    if (sensor === "msi") seenDrivers.add(`MSI ${resM} m`);
    else if (sensor && sensor !== "auto") seenDrivers.add(sensor.toUpperCase());
    if (cropScale < 0.99) seenDrivers.add("crop");

    const jobMb = baseMb + sceneMb + workersMb + extraMb;
    jobRams.push(jobMb);

    const inMb = p && p.size_mb != null ? Number(p.size_mb) : 0;
    if (selected.length) {
      if (inMb < 1) {
        diskOutMb += 5;
      } else {
        let ratio = 0.50;
        if (api === "v5") {
          const outMode = String(f.paramValues.outputs || "tags");
          const tags = Array.isArray(f.paramValues.outputs_tags) ? f.paramValues.outputs_tags : [];
          ratio = (outMode === "all" || tags.includes("debug")) ? 1.35 : 0.70;
        } else {
          if (sensor === "msi") ratio = resM === "10" ? 1.25 : resM === "20" ? 0.75 : 0.45;
          else if (sensor === "prisma" || sensor === "hico") ratio = 0.65;
          const dsPreset = String(f.paramValues.v4_dataset_preset || "default").toLowerCase();
          if (dsPreset === "all") ratio *= 1.65;
          else if (dsPreset === "default+analysis+ancillary") ratio *= 1.45;
          else if (dsPreset === "default+analysis" || dsPreset === "default+ancillary") ratio *= 1.25;
          else if ((f.paramValues.datasets || "").trim()) ratio *= 1.3;
          if (Number(f.paramValues.uncertainties || 0)) ratio *= 1.2;
          if (f.fmt === "hdf4" || f.paramValues.compress === false) ratio *= 1.75;
        }
        let oneOut = Math.max(25, inMb * ratio * cropScale);
        if (f.exportEnvi) {
          const enviFac = (sensor === "prisma" || sensor === "hico") ? 1.8 : sensor === "msi" ? (resM === "10" ? 1.5 : 1.1) : 4;
          oneOut += Math.max(30, inMb * enviFac * cropScale);
        }
        diskOutMb += oneOut;
      }
      const anc = String(ov.ancillary || f.ancillary || "auto").toLowerCase();
      if (["nasa", "era5", "auto", ""].includes(anc)) diskCacheMb = Math.max(diskCacheMb, 150);
    }
  }

  jobRams.sort((a, b) => b - a);
  const estMb = 140 + jobRams.slice(0, slots).reduce((a, b) => a + b, 0);
  const minMb = 140 + jobRams.slice(0, slots).reduce((a, b) => a + b * 0.80, 0);
  const maxMb = 140 + jobRams.slice(0, slots).reduce((a, b) => a + b * 1.25, 0);

  let limitMb = ri.dockerMb;
  if (cfgRamGb != null && cfgRamGb > 0) {
    const cfgMb = cfgRamGb * 1024;
    limitMb = limitMb != null ? Math.min(limitMb, cfgMb) : cfgMb;
  }
  const pct = limitMb ? Math.round((estMb / limitMb) * 100) : null;
  let ramStatus = "unknown";
  if (limitMb) {
    if (estMb > limitMb * 0.95) ramStatus = "critical";
    else if (estMb > limitMb * 0.72) ramStatus = "warn";
    else ramStatus = "ok";
  }

  const drivers = [];
  if (slots > 1) drivers.push(`${slots}× parallel`);
  drivers.push(effMp === 0 ? "1 thread" : `${effMp} cores/job`);
  for (const d of seenDrivers) if (drivers.length < 4) drivers.push(d);

  const diskMarginMb = 250;
  const diskReqMb = Math.round(diskOutMb + diskMarginMb);
  const outFreeMb = Number((state.inputs && state.inputs.output_free_space_mb) ?? (state.setup && state.setup.output_free_space_mb) ?? (state.inputs && state.inputs.free_space_mb) ?? (state.setup && state.setup.free_space_mb) ?? 0);
  const inFreeMb = Number((state.inputs && state.inputs.input_free_space_mb) ?? (state.setup && state.setup.input_free_space_mb) ?? outFreeMb);
  let diskStatus = "ok";
  if (selected.length && outFreeMb < diskReqMb) diskStatus = "critical";
  else if (selected.length && (outFreeMb < diskReqMb * 1.5 || outFreeMb < 500)) diskStatus = "tight";

  return {
    hasSelection: selected.length > 0,
    estMb: Math.round(estMb),
    estGb: (estMb / 1024).toFixed(1),
    minGb: (minMb / 1024).toFixed(1),
    maxGb: (maxMb / 1024).toFixed(1),
    limitMb,
    limitGb: limitMb != null ? (limitMb / 1024).toFixed(1) : null,
    pct,
    ramStatus,
    slots,
    mpPerJob: effMp,
    drivers,
    diskOutMb: Math.round(diskOutMb),
    diskCacheMb: Math.round(diskCacheMb),
    diskMarginMb,
    diskReqMb,
    outputFreeMb: Math.round(outFreeMb),
    inputFreeMb: Math.round(inFreeMb),
    diskStatus,
  };
}

export function renderRamEstimateBox(compact = false) {
  const e = estimateRunResources();
  const badgeKind = e.ramStatus === "critical" ? "err" : e.ramStatus === "warn" ? "warn" : "ok";
  const statusLabel = e.ramStatus === "critical"
    ? t("ui.ram.status_critical")
    : e.ramStatus === "warn"
      ? t("ui.ram.status_warn")
      : t("ui.ram.status_ok");
  const limitLine = e.limitGb != null && e.pct != null
    ? t("ui.ram.est_of_limit", { limit: e.limitGb, pct: e.pct })
    : "";
  const tip = e.ramStatus === "critical"
    ? t("ui.ram.est_tip_critical", { est: e.estGb, limit: e.limitGb || "–" })
    : e.ramStatus === "warn"
      ? t("ui.ram.est_tip_warn", { pct: e.pct || 0 })
      : "";
  if (compact) {
    return `
        <div class="ram-pill ram-${esc(e.ramStatus)}">
          <div class="ram-pill-main">
            <strong>${esc(t("ui.ram.est_label"))}: ${esc(t("ui.ram.est_range", { est: e.estGb, min: e.minGb, max: e.maxGb }))}</strong>
            ${limitLine ? `<span class="muted small">${esc(limitLine)}</span>` : ""}
            ${e.ramStatus !== "unknown" ? badge(statusLabel, badgeKind) : ""}
          </div>
          <div class="ram-drivers">${e.drivers.map((d) => `<span class="ram-chip">${esc(d)}</span>`).join("")}</div>
          ${tip ? `<div class="ram-tip">${esc(tip)}</div>` : ""}
        </div>`;
  }
  return `
      <div class="ram-box ram-${esc(e.ramStatus)}">
        <div class="ram-box-head">
          <span class="ram-box-title">${icon("cpu", 14)} ${esc(t("ui.ram.est_label"))}</span>
          ${e.ramStatus !== "unknown" ? badge(statusLabel, badgeKind) : ""}
        </div>
        <div class="ram-box-val">${esc(t("ui.ram.est_range", { est: e.estGb, min: e.minGb, max: e.maxGb }))}</div>
        ${limitLine ? `<div class="muted small">${esc(limitLine)}</div>` : ""}
        ${e.pct != null ? `<div class="ram-meter"><span style="width:${Math.min(100, e.pct)}%"></span></div>` : ""}
        <div class="ram-drivers">${e.drivers.map((d) => `<span class="ram-chip">${esc(d)}</span>`).join("")}</div>
        ${tip ? `<div class="ram-tip">${esc(tip)}</div>` : `<div class="muted small">${esc(t("ui.ram.est_note"))}</div>`}
      </div>`;
}

export function updateLiveRamDisplays() {
  document.querySelectorAll("[data-live-ram-mount]").forEach((el) => {
    el.innerHTML = renderRamEstimateBox(el.dataset.liveRamMount === "compact");
  });
}

export function canProcess() {
  const s = state.setup || {};
  return Boolean(s.modules_ok && s.auxdata_ok);
}

export function meteoReady() {
  const s = state.setup || {};
  const c = s.credentials || {};
  return Boolean(c.earthdata || c.cds || s.skip_creds);
}
