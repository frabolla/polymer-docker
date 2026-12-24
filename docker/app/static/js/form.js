// The correction form: profiles, draft and the job payload.

import { MASK_MANAGED_ATMOS, STORE } from "./constants.js";
import { estimateRunResources } from "./estimate.js";
import { invalidatePreflight } from "./fields.js";
import { t } from "./i18n.js";
import {
  allParams,
  applyPreset,
  clampMultiprocessing,
  effectiveDefaultMp,
  effectiveMaxCores,
  findParamDef,
  initParamDefaults,
  productMap,
  resolveEffectiveApi,
  sameAsBaseline,
  v5MissingMeteoMessages,
} from "./schema.js";
import { defaultForm, lsGet, lsSet, state } from "./store.js";

export function exportFormProfile() {
  const f = state.f;
  return {
    execMode: f.execMode,
    maxWorkers: f.maxWorkers,
    balanceCores: f.balanceCores,
    sensor: f.sensor,
    api: f.api,
    fmt: f.fmt,
    exportEnvi: Boolean(f.exportEnvi),
    postprocessOlci: Boolean(f.postprocessOlci),
    resolution: f.resolution,
    preset: f.preset,
    ancillary: f.ancillary,
    landmask: f.landmask,
    gswThreshold: f.gswThreshold,
    gswAgg: f.gswAgg,
    processLandExtra: f.processLandExtra,
    cloudmaskEnabled: f.cloudmaskEnabled,
    externalMaskPath: f.externalMaskPath,
    externalMaskVar: f.externalMaskVar,
    invertExternalMask: f.invertExternalMask,
    customMaskMode: f.customMaskMode,
    customMaskRegions: f.customMaskRegions,
    paramValues: f.paramValues,
    dirtyParams: [...f.dirtyParams],
    advancedText: f.advancedText,
  };
}

// Apply either a saved profile (isHistoryCfg = false) or a backend job cfg.json
// from History (isHistoryCfg = true) to the form.
export function applyFormConfig(d, isHistoryCfg = false) {
  if (!d || typeof d !== "object") return;
  const f = state.f;
  if (isHistoryCfg) {
    f.sensor = d.sensor || "auto";
    f.api = d.api || "auto";
    f.fmt = d.fmt || "netcdf4";
    f.exportEnvi = Boolean(d.export_envi);
    f.postprocessOlci = Boolean(d.postprocess_olci);
    f.resolution = String(d.resolution || "60");
    f.preset = d.preset || "none";
    const ancAllow = new Set((state.schema && state.schema.ANCILLARY_SOURCES) || ["NASA", "ERA5", "none"]);
    f.ancillary = ancAllow.has(d.ancillary) ? d.ancillary : "";
    f.landmask = d.landmask || "mask";
    f.gswThreshold = Number(d.gsw_threshold ?? 50);
    f.gswAgg = Number(d.gsw_agg ?? 1);
    f.processLandExtra = Boolean(d.process_land);
    f.cloudmaskEnabled = d.cloudmask_enabled !== false;
    f.externalMaskPath = d.external_mask_path || "";
    f.externalMaskVar = d.external_mask_var || "";
    f.invertExternalMask = Boolean(d.invert_external_mask);
    f.customMaskMode = d.custom_mask_mode || "exclude";
    f.customMaskRegions = Array.isArray(d.custom_mask_regions) ? d.custom_mask_regions.map((r) => ({ ...r })) : [];
    f.balanceCores = d.balance_cores !== false;
    f.outputName = d.output_name || "";
    f.advancedText = "";
    f.dirtyParams = new Set();
    f.paramValues = {};
    initParamDefaults();
    const allKw = { ...(d.l1_kwargs || {}), ...(d.polymer_kwargs || {}), ...(d.v5_kwargs || {}) };
    if (d._balanced_from_mp !== undefined) allKw.multiprocessing = d._balanced_from_mp;
    const known = new Set(allParams().map((p) => p.name));
    for (const [k, v] of Object.entries(allKw)) {
      if (v === undefined) continue;
      const def = findParamDef(k);
      if (k === "calib" && v === null) {
        f.paramValues[k] = "";
        f.advancedText += (f.advancedText ? "\n" : "") + "calib = null";
      } else if (def.type === "json") {
        f.paramValues[k] = v != null ? JSON.stringify(v) : "";
        if (!sameAsBaseline(def, f.paramValues[k])) f.dirtyParams.add(k);
      } else if (def.type === "multiselect") {
        f.paramValues[k] = Array.isArray(v) ? [...v] : [];
        if (!sameAsBaseline(def, f.paramValues[k])) f.dirtyParams.add(k);
      } else if (known.has(k)) {
        f.paramValues[k] = v;
        if (!sameAsBaseline(def, v)) f.dirtyParams.add(k);
      } else {
        f.advancedText += (f.advancedText ? "\n" : "") + `${k} = ${JSON.stringify(v)}`;
      }
    }
    const normIn = String(d.input || "").replace(/\\/g, "/").replace(/\/+$/, "");
    const inBase = normIn ? normIn.split("/").pop() : "";
    const products = state.inputs.products || [];
    let match = null;
    if (normIn) {
      const suffix = products
        .filter((p) => normIn === p.name || normIn.endsWith(`/${p.name}`))
        .sort((a, b) => b.name.length - a.name.length);
      match = suffix[0] || products.find((p) => p.name === inBase || p.name.endsWith(`/${inBase}`)) || null;
    }
    f.selectedProducts = match ? [match.name] : [];
  } else {
    f.execMode = d.execMode === "parallel" ? "parallel" : "serial";
    f.maxWorkers = Number(d.maxWorkers || 2);
    f.balanceCores = d.balanceCores !== false;
    f.sensor = d.sensor || "auto";
    f.api = d.api || "auto";
    f.fmt = d.fmt || "netcdf4";
    f.exportEnvi = Boolean(d.exportEnvi);
    f.postprocessOlci = Boolean(d.postprocessOlci);
    f.resolution = String(d.resolution || "60");
    f.preset = d.preset || "none";
    f.ancillary = d.ancillary ?? "";
    f.landmask = d.landmask || "mask";
    f.gswThreshold = Number(d.gswThreshold ?? 50);
    f.gswAgg = Number(d.gswAgg ?? 1);
    f.processLandExtra = Boolean(d.processLandExtra);
    f.cloudmaskEnabled = d.cloudmaskEnabled !== false;
    f.externalMaskPath = d.externalMaskPath || "";
    f.externalMaskVar = d.externalMaskVar || "";
    f.invertExternalMask = Boolean(d.invertExternalMask);
    f.customMaskMode = d.customMaskMode || "exclude";
    f.customMaskRegions = Array.isArray(d.customMaskRegions) ? d.customMaskRegions.map((r) => ({ ...r })) : [];
    f.outputName = d.outputName || "";
    f.dirtyParams = new Set(Array.isArray(d.dirtyParams) ? d.dirtyParams : []);
    f.paramValues = { ...(d.paramValues || {}) };
    initParamDefaults();
    // Untouched fields follow today's Settings and preset, not the saved ones.
    applyPreset(f.preset);
    clampMultiprocessing();
    f.advancedText = d.advancedText || "";
  }
  if (!f.dirtyParams.has("BITMASK_INVALID") && (f.landmask === "process" || f.processLandExtra)) {
    f.paramValues.BITMASK_INVALID = Number(f.paramValues.BITMASK_INVALID ?? 551) & ~1;
    f.landBitClearedByLandMode = true;
  } else {
    f.landBitClearedByLandMode = false;
  }
  f.overrides = {};
  state.launchErrors = [];
  invalidatePreflight();
}

// ---------------------------------------------------------------- draft persistence
export function scheduleDraftSave() {
  if (state.draftTimer) clearTimeout(state.draftTimer);
  state.draftTimer = setTimeout(() => {
    state.draftTimer = null;
    const f = state.f;
    const payload = {
      form: { ...exportFormProfile(), outputName: f.outputName },
      selectedProducts: f.selectedProducts,
      overrides: f.overrides,
    };
    lsSet(STORE.draft, JSON.stringify(payload));
  }, 300);
}

export function restoreDraft() {
  const raw = lsGet(STORE.draft, "");
  if (!raw) {
    initParamDefaults();
    return;
  }
  try {
    const d = JSON.parse(raw);
    applyFormConfig(d.form || {}, false);
    const valid = new Set((state.inputs.products || []).map((p) => p.name));
    state.f.selectedProducts = (d.selectedProducts || []).filter((n) => valid.has(n));
    const ov = {};
    for (const [k, v] of Object.entries(d.overrides || {})) {
      if (valid.has(k) && v && typeof v === "object") ov[k] = { ...v };
    }
    state.f.overrides = ov;
  } catch (_) {
    state.f = defaultForm();
    initParamDefaults();
  }
}

function parseJsonOrThrow(name, raw) {
  const trimmed = String(raw || "").trim();
  if (!trimmed || trimmed === "null") return null;
  try {
    return JSON.parse(trimmed);
  } catch (err) {
    throw new Error(`${name}: ${err.message}`);
  }
}

function parseOverrideParams(raw) {
  const txt = String(raw || "").trim();
  if (!txt) return {};
  if (txt.startsWith("{")) {
    const parsed = JSON.parse(txt);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error("custom_params JSON must be an object");
    }
    return parsed;
  }
  const parts = [];
  let start = 0;
  let depth = 0;
  let inStr = false;
  let escNext = false;
  for (let i = 0; i < txt.length; i++) {
    const ch = txt[i];
    if (inStr) {
      if (escNext) escNext = false;
      else if (ch === "\\") escNext = true;
      else if (ch === "\"") inStr = false;
      continue;
    }
    if (ch === "\"") inStr = true;
    else if (ch === "{" || ch === "[") depth++;
    else if (ch === "}" || ch === "]") {
      if (depth > 0) depth--;
    } else if (depth === 0) {
      if (ch === "\n" || ch === ";") {
        parts.push(txt.slice(start, i));
        start = i + 1;
      } else if (ch === "," && /^\s*[A-Za-z_][A-Za-z0-9_]*\s*=/.test(txt.slice(i + 1))) {
        parts.push(txt.slice(start, i));
        start = i + 1;
      }
    }
  }
  parts.push(txt.slice(start));
  const out = {};
  for (const part of parts) {
    const s = part.trim();
    if (!s) continue;
    if (!s.includes("=")) throw new Error(t("ui.issue.param_syntax", { text: s }));
    const eq = s.indexOf("=");
    const k = s.slice(0, eq).trim();
    const v = s.slice(eq + 1).trim();
    if (!k) continue;
    try {
      out[k] = JSON.parse(v);
    } catch (_) {
      out[k] = v;
    }
  }
  return out;
}

export function buildJobsPayload({ requireAncillary = true } = {}) {
  const f = state.f;
  const errs = [];
  if (!f.selectedProducts.length) errs.push(t("ui.issue.no_scenes"));
  // A source chosen per product makes the global one unnecessary.
  if (requireAncillary && !f.ancillary && f.selectedProducts.some((n) => !(f.overrides[n] || {}).ancillary)) {
    errs.push(t("process.ancillary_need_choice"));
  }

  const freeMb = (state.inputs && state.inputs.free_space_mb) ?? (state.setup && state.setup.free_space_mb) ?? 0;
  const est = estimateRunResources();
  if (requireAncillary && est.hasSelection && est.diskStatus === "critical") {
    errs.push(t("ui.disk.insufficient", { avail: est.outputFreeMb, req: est.diskReqMb }));
  } else if (requireAncillary && freeMb < 500) {
    errs.push(t("process.low_disk", { mb: freeMb }));
  }

  const creds = (state.setup && state.setup.credentials) || {};
  const prodMap = productMap();

  for (const prodName of f.selectedProducts) {
    const p = prodMap.get(prodName);
    const ov = f.overrides[prodName] || {};
    const effAnc = ov.ancillary || f.ancillary;
    if (!requireAncillary) continue;
    if (effAnc === "NASA" && !creds.earthdata) errs.push(t("process.ancillary_missing_creds", { source: "NASA" }));
    if (effAnc === "ERA5" && !creds.cds) errs.push(t("process.ancillary_missing_creds", { source: "ERA5" }));
    if (p && p.missing_companion) {
      errs.push(t("process.prisma_needs_pair", { product: p.name, companion: p.missing_companion }));
    }
    const effSensor = ov.sensor || f.sensor;
    const isPrisma = effSensor === "PRISMA" || (effSensor === "auto" && p && p.detected_sensor === "PRISMA");
    if (isPrisma && !creds.earthdata && !creds.cds) errs.push(t("process.prisma_needs_creds"));
    if (isPrisma && effAnc === "none") errs.push(t("process.prisma_no_climatology"));
  }
  if (requireAncillary) errs.push(...v5MissingMeteoMessages());

  const l1_kwargs = {};
  const mpRaw = Number(f.paramValues.multiprocessing ?? effectiveDefaultMp());
  const mp = Number.isFinite(mpRaw) ? Math.max(-1, Math.min(effectiveMaxCores(), mpRaw)) : effectiveDefaultMp();
  const polymer_kwargs = { multiprocessing: mp };
  const v5_kwargs = {};

  try {
    for (const grp of state.schema.PARAM_GROUPS) {
      for (const p of grp.params) {
        if (p.name === "multiprocessing") continue;
        const val = f.paramValues[p.name];
        if (grp.id === "crop") {
          const num = Number(val);
          if (val !== p.default && val !== "" && val !== null && val !== undefined && Number.isFinite(num)) {
            l1_kwargs[p.name] = num;
          }
          continue;
        }
        if (grp.id === "v5") {
          if (p.type === "json") {
            const parsed = parseJsonOrThrow(p.name, val);
            if (parsed !== null) v5_kwargs[p.name] = parsed;
          } else if (p.type === "multiselect") {
            const cur = Array.isArray(val) ? val : [];
            if (JSON.stringify(cur) !== JSON.stringify(p.default) || f.dirtyParams.has(p.name)) v5_kwargs[p.name] = cur;
          } else if (val !== p.default || f.dirtyParams.has(p.name)) {
            v5_kwargs[p.name] = val;
          }
          continue;
        }
        if (!f.cloudmaskEnabled && MASK_MANAGED_ATMOS.has(p.name)) continue;
        if (p.name === "BITMASK_INVALID" && !f.dirtyParams.has("BITMASK_INVALID") && (Number(val) | 1) === p.default) {
          continue;
        }
        if (p.type === "json") {
          const parsed = parseJsonOrThrow(p.name, val);
          if (parsed !== null) polymer_kwargs[p.name] = parsed;
        } else if (p.type === "multiselect") {
          const cur = Array.isArray(val) ? val : [];
          if (JSON.stringify(cur) !== JSON.stringify(p.default) || f.dirtyParams.has(p.name)) polymer_kwargs[p.name] = cur;
        } else if (val !== p.default || f.dirtyParams.has(p.name)) {
          if (val !== null && val !== "" && !Number.isNaN(val)) polymer_kwargs[p.name] = val;
        }
      }
    }
  } catch (jsonErr) {
    errs.push(jsonErr.message);
  }

  let jobs = [];
  try {
    const optNum = (v, fallback) => {
      if (v === null || v === undefined || v === "") return fallback;
      const n = Number(v);
      return Number.isFinite(n) ? n : fallback;
    };
    const cleanRegions = (f.customMaskRegions || []).map((r) => ({
      sline: optNum(r.sline, 0),
      eline: optNum(r.eline, -1),
      scol: optNum(r.scol, 0),
      ecol: optNum(r.ecol, -1),
    }));
    const globalProcessLand = f.landmask === "process" || f.processLandExtra;
    jobs = f.selectedProducts.map((prodName) => {
      const prodMeta = prodMap.get(prodName);
      const ov = f.overrides[prodName] || {};
      const ovPk = ov.custom_params ? parseOverrideParams(ov.custom_params) : {};
      const effLandmask = ov.landmask || f.landmask;
      const effProcessLand = effLandmask === "process" || (!ov.landmask && f.processLandExtra);
      const jobPk = { ...polymer_kwargs };
      if ("BITMASK_INVALID" in jobPk && !("BITMASK_INVALID" in ovPk)) {
        const bm = Number(jobPk.BITMASK_INVALID);
        if (effProcessLand && !globalProcessLand) jobPk.BITMASK_INVALID = bm & ~1;
        else if (!effProcessLand && globalProcessLand) jobPk.BITMASK_INVALID = bm | 1;
      }
      const effJobSensor = (ov.sensor && ov.sensor !== "auto")
        ? ov.sensor
        : (f.sensor && f.sensor !== "auto" ? f.sensor : (prodMeta && prodMeta.detected_sensor) || "auto");
      const rawJobApi = ov.api || f.api;
      const jobAnc = ov.ancillary || f.ancillary || (requireAncillary ? "none" : "auto");
      const jobOutName = f.selectedProducts.length === 1 ? f.outputName : (ov.output_name || "");
      const effJobApi = resolveEffectiveApi({
        prodName,
        sensor: effJobSensor,
        rawApi: rawJobApi,
        ancillary: jobAnc,
        outName: jobOutName,
      });
      if (
        effJobApi === "v5" &&
        v5_kwargs.outputs === "named" &&
        (!Array.isArray(v5_kwargs.outputs_names) ||
          !v5_kwargs.outputs_names.length ||
          v5_kwargs.outputs_names.some((n) => typeof n !== "string" || !n.trim()))
      ) {
        errs.push(t("process.v5_outputs_named_missing"));
      }
      return {
        input: prodName,
        sensor: ov.sensor || f.sensor,
        api: ov.api || f.api,
        fmt: f.fmt,
        export_envi: Boolean(f.exportEnvi),
        postprocess_olci: Boolean(f.postprocessOlci),
        resolution: f.resolution,
        ancillary: jobAnc,
        landmask: effLandmask,
        process_land: effProcessLand,
        cloudmask_enabled: f.cloudmaskEnabled,
        gsw_threshold: f.gswThreshold,
        gsw_agg: f.gswAgg,
        external_mask_path: f.externalMaskPath,
        external_mask_var: f.externalMaskVar,
        invert_external_mask: f.invertExternalMask,
        custom_mask_mode: f.customMaskMode,
        custom_mask_regions: cleanRegions,
        preset: f.preset,
        balance_cores: f.balanceCores,
        output_name: jobOutName,
        l1_kwargs,
        polymer_kwargs: jobPk,
        override_kwargs: ovPk,
        v5_kwargs,
        advanced_text: f.advancedText,
      };
    });
  } catch (ovErr) {
    errs.push(ovErr.message);
  }
  return { errs: [...new Set(errs)], jobs };
}
