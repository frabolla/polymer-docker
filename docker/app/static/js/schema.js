// Parameters, sensors and the choice of Polymer API.

import { cropActive, v5CropSupported } from "./estimate.js";
import { esc, md, t } from "./i18n.js";
import { state } from "./store.js";
import { callout } from "./ui.js";

export function allParams() {
  const out = [];
  for (const g of (state.schema && state.schema.PARAM_GROUPS) || []) out.push(...g.params);
  return out;
}

export function findParamDef(name) {
  return allParams().find((p) => p.name === name) || { name, type: "text", default: null };
}

export function effectiveMaxCores() {
  const rs = state.resourceSettings || {};
  const hw = (state.jobs && state.jobs.resources && state.jobs.resources.cpu_count) || rs.hw_cpus || 2;
  const maxC = Number(rs.max_cores || hw || 2);
  return Math.max(1, Math.min(maxC, Number(hw || maxC)));
}

export function effectiveDefaultMp() {
  const rs = state.resourceSettings || {};
  const maxC = effectiveMaxCores();
  const raw = rs.default_multiprocessing;
  if (raw === undefined || raw === null) return Math.min(2, maxC);
  const val = parseInt(raw, 10);
  if (!Number.isFinite(val)) return Math.min(2, maxC);
  if (val < -1) return 0;
  return Math.min(val, maxC);
}

export function paramDefault(p) {
  if (p.name === "multiprocessing") return effectiveDefaultMp();
  if (p.type === "multiselect") return Array.isArray(p.default) ? [...p.default] : [];
  if (p.type === "json") return p.default ? JSON.stringify(p.default) : "";
  return p.default;
}

export function initParamDefaults() {
  const f = state.f;
  for (const p of allParams()) {
    if (!(p.name in f.paramValues)) f.paramValues[p.name] = paramDefault(p);
  }
  if (f.maxWorkers < 2) f.maxWorkers = 2;
}

export function clampMultiprocessing() {
  const v = Number(state.f.paramValues.multiprocessing);
  if (Number.isFinite(v)) {
    state.f.paramValues.multiprocessing = Math.max(-1, Math.min(effectiveMaxCores(), v));
  }
}

// The preset values of params_schema.py as the form holds them: lists are JSON text.
export function presetValues(code) {
  const vals = ((state.schema && state.schema.PRESET_VALUES) || {})[code];
  if (!vals) return undefined;
  return Object.fromEntries(Object.entries(vals).map(([k, v]) => [k, Array.isArray(v) ? JSON.stringify(v) : v]));
}

export function applyPreset(code) {
  const f = state.f;
  for (const p of allParams()) {
    if (!f.dirtyParams.has(p.name)) f.paramValues[p.name] = paramDefault(p);
  }
  const vals = presetValues(code);
  if (vals) {
    for (const [k, v] of Object.entries(vals)) {
      if (!f.dirtyParams.has(k)) f.paramValues[k] = v;
    }
  }
  if (!f.dirtyParams.has("BITMASK_INVALID") && (f.landmask === "process" || f.processLandExtra)) {
    f.paramValues.BITMASK_INVALID = Number(f.paramValues.BITMASK_INVALID ?? 551) & ~1;
    f.landBitClearedByLandMode = true;
  }
}

// What the field would hold if the user had not touched it: the preset value if
// the preset sets it, else the default; land processing clears the LAND bit.
function paramBaseline(p) {
  const f = state.f;
  const presetVals = presetValues(f.preset);
  let base = presetVals && p.name in presetVals ? presetVals[p.name] : paramDefault(p);
  if (p.name === "BITMASK_INVALID" && (f.landmask === "process" || f.processLandExtra)) base = Number(base) & ~1;
  return base;
}

export function sameAsBaseline(p, val) {
  const base = paramBaseline(p);
  if (p.type === "json") return String(val ?? "").trim() === (base != null ? String(base) : "");
  if (p.type === "multiselect") {
    const cur = Array.isArray(val) ? val : [];
    const defArr = Array.isArray(base) ? base : [];
    return cur.length === defArr.length && !cur.some((x, i) => x !== defArr[i]);
  }
  return val === base;
}

export function isParamModified(p) {
  return !sameAsBaseline(p, state.f.paramValues[p.name]);
}

export function productMap() {
  return new Map((state.inputs.products || []).map((p) => [p.name, p]));
}

export function v5OnlySet() {
  return new Set((state.schema && state.schema.V5_ONLY_SENSORS) || []);
}

function validatedSensorsSet() {
  return new Set((state.schema && state.schema.VALIDATED_SENSORS) || []);
}

export function isSensorValidated(sensor) {
  return Boolean(sensor && sensor !== "auto" && validatedSensorsSet().has(sensor));
}

export function sensorOptionLabel(sensor) {
  if (sensor === "auto") return t("ui.ess.sensor_auto");
  return isSensorValidated(sensor)
    ? t("ui.ess.sensor_opt_validated", { sensor })
    : t("ui.ess.sensor_opt_untested", { sensor });
}

export function selectedEffectiveSensors() {
  const f = state.f;
  const prodMap = productMap();
  if (!f.selectedProducts.length) {
    return f.sensor && f.sensor !== "auto" ? [f.sensor] : [];
  }
  const out = new Set();
  for (const name of f.selectedProducts) {
    const ov = f.overrides[name] || {};
    const eff = ov.sensor && ov.sensor !== "auto" ? ov.sensor : f.sensor;
    if (eff && eff !== "auto") {
      out.add(eff);
    } else {
      const p = prodMap.get(name);
      if (p && p.detected_sensor) out.add(p.detected_sensor);
    }
  }
  return [...out];
}

export function effectiveSensorForBatch() {
  const f = state.f;
  if (f.sensor && f.sensor !== "auto") return f.sensor;
  const picked = state.inputs.products.filter((p) => f.selectedProducts.includes(p.name));
  const detected = new Set(picked.map((p) => p.detected_sensor).filter(Boolean));
  if (detected.size === 1) return [...detected][0];
  return "auto";
}

export function hasAnySelectedSensor(target) {
  const f = state.f;
  if (f.sensor === target) return true;
  const prodMap = productMap();
  return f.selectedProducts.some((name) => {
    const ov = f.overrides[name] || {};
    const eff = ov.sensor || f.sensor;
    if (eff === target) return true;
    if (eff === "auto") {
      const p = prodMap.get(name);
      return Boolean(p && p.detected_sensor === target);
    }
    return false;
  });
}

// Why "auto" must fall back to Polymer v4 ("" = it does not). Mirrors
// polymer_job.resolve_api: keep the two in sync. PRISMA has no special case:
// like every v5-capable sensor it uses v5 unless one of these applies.
function v4OnlyReason({ prodName = "", sensor = "auto", ancillary = "", outName = "" } = {}) {
  const f = state.f;
  const lowName = String(prodName || "").toLowerCase();
  const lowSensor = String(sensor || "auto").toLowerCase();
  if (lowName.endsWith(".csv")) return "input";
  if (lowName.endsWith(".nc") && ["", "auto", "olci", "meris", "msi"].includes(lowSensor)) return "input";
  if (String(f.fmt || "netcdf4").toLowerCase() === "hdf4") return "hdf4";
  if (String(outName || "").toLowerCase().endsWith(".hdf")) return "hdf4";
  if (String(ancillary || "").toLowerCase() === "ecmwft") return "ecmwft";
  if ((f.externalMaskPath || "").trim()) return "external_mask";
  if ((f.customMaskRegions || []).length > 0) return "regions";
  if (cropActive() && !v5OnlySet().has(String(sensor || "auto").toUpperCase()) && !v5CropSupported(prodName, sensor)) return "crop";
  const v4Preset = String((f.paramValues && f.paramValues.v4_dataset_preset) || "default").trim().toLowerCase();
  if (v4Preset && v4Preset !== "default") return "datasets";
  if (String((f.paramValues && f.paramValues.datasets) || "").trim()) return "datasets";
  return "";
}

function hasV4OnlyOption(args = {}) {
  return Boolean(v4OnlyReason(args));
}

// Note shown under the API selector when PRISMA scenes are selected.
export function prismaApiNoteHtml() {
  const f = state.f;
  if (!hasAnySelectedSensor("PRISMA")) return "";
  let html = `<span class="help help-accent">${esc(t("process.prisma_api_note"))}</span>`;
  if (f.api === "auto") {
    const reason = v4OnlyReason({
      sensor: "PRISMA",
      ancillary: f.ancillary,
      outName: f.outputName,
    });
    if (reason) {
      html += `<span class="help">${esc(t("process.prisma_api_v4_forced", { reason: t(`process.v4_reason.${reason}`) }))}</span>`;
    }
  }
  return html;
}

// Sensors of selected scenes that would run with Polymer v5 without any
// meteorological source. Mirrors the v5 ancillary check in
// polymer_job._preflight: only OLCI and MERIS embed meteo data, and PRISMA has
// its own messages. "auto" never switches to v4 for this (v4 readers fall back
// to NASA Earthdata too), so the job is blocked with a clear message instead.
function v5MissingMeteoSensors() {
  const f = state.f;
  const creds = (state.setup && state.setup.credentials) || {};
  const prodMap = productMap();
  const out = new Set();
  for (const prodName of f.selectedProducts) {
    const ov = f.overrides[prodName] || {};
    const anc = String(ov.ancillary || f.ancillary || "").toLowerCase();
    if (!anc) continue; // "choose a source" is reported separately
    const noMeteo = anc === "none" || (anc === "auto" && !creds.earthdata && !creds.cds);
    if (!noMeteo) continue;
    const p = prodMap.get(prodName);
    const sensor = (ov.sensor && ov.sensor !== "auto")
      ? ov.sensor
      : (f.sensor && f.sensor !== "auto" ? f.sensor : (p && p.detected_sensor) || "auto");
    if (["OLCI", "MERIS", "PRISMA"].includes(sensor)) continue;
    const outName = f.selectedProducts.length === 1 ? f.outputName : (ov.output_name || "");
    const api = resolveEffectiveApi({ prodName, sensor, rawApi: ov.api || f.api, ancillary: anc, outName });
    if (api === "v5") out.add(sensor);
  }
  return [...out];
}

// Early warning for the scenes step: sensors of the selected scenes that need
// meteorological data from a NASA Earthdata account or a Copernicus CDS key
// while neither is saved yet. Independent of the ancillary choice (which is
// made later), so the user hears about it before filling the wizard. OLCI and
// MERIS embed their meteo data; PRISMA needs it on both APIs; every other
// sensor needs it when it would run with Polymer v5 (see _preflight).
function sensorsNeedingMeteoAccount() {
  const f = state.f;
  const creds = (state.setup && state.setup.credentials) || {};
  if (creds.earthdata || creds.cds) return [];
  const prodMap = productMap();
  const out = new Set();
  for (const prodName of f.selectedProducts) {
    const ov = f.overrides[prodName] || {};
    const p = prodMap.get(prodName);
    const sensor = (ov.sensor && ov.sensor !== "auto")
      ? ov.sensor
      : (f.sensor && f.sensor !== "auto" ? f.sensor : (p && p.detected_sensor) || "auto");
    if (sensor === "auto" || ["OLCI", "MERIS"].includes(sensor)) continue;
    const anc = String(ov.ancillary || f.ancillary || "").toLowerCase();
    if (anc === "ecmwft") continue; // MSI with embedded ECMWF data needs no account
    if (sensor === "PRISMA") { out.add(sensor); continue; }
    const outName = f.selectedProducts.length === 1 ? f.outputName : (ov.output_name || "");
    const api = resolveEffectiveApi({ prodName, sensor, rawApi: ov.api || f.api, ancillary: anc, outName });
    if (api === "v5") out.add(sensor);
  }
  return [...out];
}

// Callout for sensorsNeedingMeteoAccount() ("" when nothing to warn about).
export function meteoAccountWarningHtml() {
  const need = sensorsNeedingMeteoAccount();
  if (!need.length) return "";
  const body = [md(t("ui.scenes.needs_account", { sensors: need.join(", ") }))];
  if (need.includes("MSI")) body.push(md(t("process.v5_needs_meteo_msi")));
  return callout("warn", `${body.join(" ")} <a href="#/setup">${esc(t("ui.nav.setup"))}</a>`);
}

// Localized error lines for v5MissingMeteoSensors() (empty when none).
export function v5MissingMeteoMessages() {
  const sensors = v5MissingMeteoSensors();
  if (!sensors.length) return [];
  const names = sensors.map((s) => (s === "auto" ? t("ui.scenes.unknown") : s)).join(", ");
  const msgs = [t("process.v5_needs_meteo", { sensors: names })];
  if (sensors.includes("MSI")) msgs.push(t("process.v5_needs_meteo_msi"));
  return msgs;
}

export function resolveEffectiveApi({ prodName = "", sensor = "auto", rawApi = "auto", ancillary = "", outName = "" } = {}) {
  if (rawApi === "v4" || rawApi === "v5") return rawApi;
  if (v5OnlySet().has(sensor)) return "v5";
  if (hasV4OnlyOption({ prodName, sensor, ancillary, outName })) return "v4";
  return "v5";
}

export function effectiveApiForBatch() {
  const f = state.f;
  if (f.api === "v4" || f.api === "v5") return f.api;
  const effSensor = effectiveSensorForBatch();
  if (v5OnlySet().has(effSensor)) return "v5";
  const prodMap = productMap();
  if (f.selectedProducts.length) {
    const anyV5Only = f.selectedProducts.some((name) => {
      const ov = f.overrides[name] || {};
      const s = (ov.sensor && ov.sensor !== "auto")
        ? ov.sensor
        : (f.sensor && f.sensor !== "auto" ? f.sensor : (prodMap.get(name) && prodMap.get(name).detected_sensor) || "auto");
      return v5OnlySet().has(s);
    });
    if (anyV5Only) return "v5";
    const allV4Fallback = f.selectedProducts.every((name) => {
      const ov = f.overrides[name] || {};
      const s = (ov.sensor && ov.sensor !== "auto")
        ? ov.sensor
        : (f.sensor && f.sensor !== "auto" ? f.sensor : (prodMap.get(name) && prodMap.get(name).detected_sensor) || "auto");
      return hasV4OnlyOption({
        prodName: name,
        sensor: s,
        ancillary: ov.ancillary || f.ancillary,
        outName: f.selectedProducts.length === 1 ? f.outputName : (ov.output_name || ""),
      });
    });
    if (allV4Fallback) return "v4";
    return "v5";
  }
  return hasV4OnlyOption({ sensor: effSensor, ancillary: f.ancillary, outName: f.outputName }) ? "v4" : "v5";
}
