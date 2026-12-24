// Reacting to edits in form fields.

import { NON_PREFLIGHT_FIELDS } from "./constants.js";
import { fetchJobLog, refreshUpdateStatus } from "./data.js";
import { updateLiveRamDisplays } from "./estimate.js";
import { scheduleDraftSave } from "./form.js";
import { api, errText } from "./http.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import {
  applyPreset,
  effectiveDefaultMp,
  effectiveMaxCores,
  findParamDef,
  meteoAccountWarningHtml,
} from "./schema.js";
import { renderLiveRegions, renderPage } from "./shell.js";
import { state } from "./store.js";
import { toast } from "./ui.js";
import { renderHistoryRows } from "./views/activity.js";
import { renderOutputRows } from "./views/results.js";
import { renderProductRows, renderSummary, renderSummaryOnly } from "./views/wizard.js";

function landBitOn() {
  const f = state.f;
  const cur = Number(f.paramValues.BITMASK_INVALID ?? 551);
  if ((cur & 1) !== 0) {
    f.paramValues.BITMASK_INVALID = cur & ~1;
    f.landBitClearedByLandMode = true;
  }
}

function landBitRestore() {
  const f = state.f;
  const cur = Number(f.paramValues.BITMASK_INVALID ?? 551);
  if (f.landBitClearedByLandMode || !f.dirtyParams.has("BITMASK_INVALID")) {
    f.paramValues.BITMASK_INVALID = cur | 1;
  }
  f.landBitClearedByLandMode = false;
}

// Returns true when the current page must be re-rendered.
function setField(name, raw) {
  const f = state.f;
  switch (name) {
    case "sensor":
    case "api":
    case "fmt":
    case "ancillary":
    case "execMode":
      f[name] = raw;
      return true;
    case "preset":
      f.preset = raw;
      applyPreset(raw);
      return true;
    case "landmask": {
      const prev = f.landmask;
      f.landmask = raw;
      if (raw === "process") landBitOn();
      else if (prev === "process" && !f.processLandExtra) landBitRestore();
      return true;
    }
    case "processLandExtra":
      f.processLandExtra = Boolean(raw);
      if (f.processLandExtra) landBitOn();
      else if (f.landmask !== "process") landBitRestore();
      return true;
    case "cloudmaskEnabled":
      f.cloudmaskEnabled = Boolean(raw);
      return true;
    case "externalMaskPath":
      f.externalMaskPath = raw;
      return true;
    case "gswThreshold":
      f.gswThreshold = raw === "" ? 50 : Number(raw);
      return false;
    case "gswAgg":
      f.gswAgg = Number(raw);
      return false;
    case "maxWorkers":
      f.maxWorkers = Math.max(2, parseInt(raw, 10) || 2);
      return true;
    case "invertExternalMask":
    case "balanceCores":
    case "exportEnvi":
    case "postprocessOlci":
      f[name] = Boolean(raw);
      return false;
    default:
      if (name in f) f[name] = raw;
      return false;
  }
}

export function invalidatePreflight() {
  state.preflight = null;
  state.preflightGen += 1; // any in-flight preflight reply is now stale
}

export function afterFormChange(name, rerender) {
  if (!NON_PREFLIGHT_FIELDS.has(name)) invalidatePreflight();
  state.launchErrors = [];
  scheduleDraftSave();
  if (rerender) renderPage();
  else renderSummaryOnly();
}

export function onFieldEvent(ev) {
  const el = ev.target;
  if (!(el instanceof HTMLElement)) return;
  const isChange = ev.type === "change";
  const tag = el.tagName;
  const isToggle = tag === "SELECT" || el.type === "checkbox" || el.type === "radio";
  const isRange = el.type === "range";
  // Select / checkbox / radio fire both input and change: act on change only.
  if (isToggle && !isChange) return;
  // Text-like fields act on input; range and the live-workers box act on change.
  const changeOnly = isRange || (el.dataset && el.dataset.ui === "live-workers");
  if (!isToggle && !changeOnly && isChange) return;
  if (el.dataset && el.dataset.ui === "live-workers" && !isChange) return;

  if (isRange && !isChange) {
    const lbl = el.closest(".field") && el.closest(".field").querySelector("label strong");
    if (lbl) lbl.textContent = el.value;
    if (el.dataset && el.dataset.bind === "maxWorkers") {
      state.f.maxWorkers = Math.max(2, parseInt(el.value, 10) || 2);
      updateLiveRamDisplays();
      const sm = document.getElementById("summary-mount");
      if (sm) sm.innerHTML = renderSummary();
    }
    return;
  }

  if (el.dataset.bind) {
    const name = el.dataset.bind;
    let val;
    if (el.type === "checkbox") val = el.checked;
    else if (el.type === "radio") {
      if (!el.checked) return;
      val = el.value;
    } else val = el.value;
    const rerender = setField(name, val);
    afterFormChange(name, rerender);
    return;
  }

  if (el.dataset.product !== undefined && el.type === "checkbox") {
    const name = el.dataset.product;
    const f = state.f;
    if (el.checked && !f.selectedProducts.includes(name)) f.selectedProducts.push(name);
    else if (!el.checked) f.selectedProducts = f.selectedProducts.filter((n) => n !== name);
    el.closest(".scene") && el.closest(".scene").classList.toggle("selected", el.checked);
    afterFormChange("selectedProducts", false);
    const meteoWarn = document.getElementById("scenes-meteo-warn");
    if (meteoWarn) meteoWarn.innerHTML = meteoAccountWarningHtml();
    const count = document.querySelector(".list-tools .btn-row .muted");
    if (count) count.textContent = t("process.selected_count", { n: f.selectedProducts.length });
    const noneBtn = document.querySelector('[data-action="select-none"]');
    if (noneBtn) noneBtn.disabled = !f.selectedProducts.length;
    return;
  }

  if (el.dataset.param) {
    const name = el.dataset.param;
    const def = findParamDef(name);
    const f = state.f;
    f.dirtyParams.add(name);
    if (def.type === "bool") f.paramValues[name] = el.checked;
    else if (def.type === "int") {
      let v = el.value === "" ? def.default : parseInt(el.value, 10);
      if (name === "multiprocessing") {
        if (el.value === "" || !Number.isFinite(v)) {
          v = effectiveDefaultMp(); // emptied: back to the Settings value
          f.dirtyParams.delete(name);
        } else if (v > effectiveMaxCores() || v < -1) {
          v = Math.max(-1, Math.min(effectiveMaxCores(), v));
          el.value = String(v);
        }
      }
      f.paramValues[name] = v;
    }
    else if (def.type === "float") f.paramValues[name] = el.value === "" ? def.default : parseFloat(el.value);
    else if (def.type === "select") f.paramValues[name] = typeof def.default === "number" ? Number(el.value) : el.value;
    else f.paramValues[name] = el.value;
    markFieldModified(el);
    afterFormChange(name, false);
    return;
  }

  if (el.dataset.paramMulti) {
    const name = el.dataset.paramMulti;
    state.f.dirtyParams.add(name);
    state.f.paramValues[name] = [...document.querySelectorAll(`[data-param-multi="${CSS.escape(name)}"]:checked`)].map((x) => x.value);
    markFieldModified(el);
    afterFormChange(name, false);
    return;
  }

  if (el.dataset.paramBitmask) {
    const name = el.dataset.paramBitmask;
    const val = Math.max(0, parseInt(el.value, 10) || 0);
    setBitmask(name, val, el);
    return;
  }

  if (el.dataset.bitmaskFlag) {
    const name = el.dataset.bitmaskFlag;
    const bit = Number(el.dataset.bit);
    let cur = Number(state.f.paramValues[name]) || 0;
    cur = el.checked ? cur | bit : cur & ~bit;
    setBitmask(name, cur, el);
    return;
  }

  if (el.dataset.region !== undefined) {
    const idx = Number(el.dataset.region);
    const key = el.dataset.regionKey;
    const reg = state.f.customMaskRegions[idx];
    if (reg) {
      const fallback = key === "eline" || key === "ecol" ? -1 : 0;
      const parsed = parseInt(el.value, 10);
      reg[key] = el.value === "" || Number.isNaN(parsed) ? fallback : parsed;
      afterFormChange("customMaskRegions", false);
    }
    return;
  }

  if (el.dataset.ovProd) {
    const prod = el.dataset.ovProd;
    const field = el.dataset.ovField;
    if (!state.f.overrides[prod]) state.f.overrides[prod] = {};
    state.f.overrides[prod][field] = el.value;
    afterFormChange("overrides", false);
    return;
  }

  if (el.dataset.ui) onUiField(el);
}

function markFieldModified(el) {
  const field = el.closest(".field");
  if (field && !field.classList.contains("is-mod")) {
    field.classList.add("is-mod");
    const row = field.querySelector(".label-row");
    if (row && !row.querySelector(".mod-dot")) {
      const dot = document.createElement("span");
      dot.className = "mod-dot";
      dot.setAttribute("aria-hidden", "true");
      const pname = row.querySelector(".pname");
      row.insertBefore(dot, pname);
      const name = (el.dataset.param || el.dataset.paramMulti || el.dataset.paramBitmask || el.dataset.bitmaskFlag || "");
      if (name && !row.querySelector(".reset-btn")) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "reset-btn";
        btn.dataset.action = "param-reset";
        btn.dataset.name = name;
        btn.title = t("ui.tune.reset_param");
        btn.setAttribute("aria-label", t("ui.tune.reset_param"));
        btn.innerHTML = icon("reset", 12);
        row.insertBefore(btn, pname);
      }
    }
  }
}

function setBitmask(name, val, srcEl) {
  const f = state.f;
  f.dirtyParams.add(name);
  if (name === "BITMASK_INVALID") f.landBitClearedByLandMode = false;
  f.paramValues[name] = val;
  const num = document.querySelector(`[data-param-bitmask="${CSS.escape(name)}"]`);
  if (num && num !== srcEl) num.value = String(val);
  const hex = document.querySelector(`[data-bitmask-hex="${CSS.escape(name)}"]`);
  if (hex) hex.textContent = `0x${val.toString(16).toUpperCase()}`;
  document.querySelectorAll(`[data-bitmask-flag="${CSS.escape(name)}"]`).forEach((cb) => {
    cb.checked = (val & Number(cb.dataset.bit)) !== 0;
  });
  markFieldModified(srcEl);
  afterFormChange(name, false);
}

function onUiField(el) {
  const ui = el.dataset.ui;
  switch (ui) {
    case "licence": {
      state.licenceChecked = el.checked;
      const btn = document.getElementById("licence-continue");
      if (btn) btn.disabled = !el.checked;
      break;
    }
    case "productFilter": {
      state.productFilter = el.value;
      const list = document.getElementById("product-list");
      if (list) list.innerHTML = renderProductRows(state.inputs.products || [], new Set(state.f.selectedProducts));
      break;
    }
    case "outputFilter": {
      state.outputFilter = el.value;
      const list = document.getElementById("out-list");
      if (list) list.innerHTML = renderOutputRows(state.outputs, state.selectedOutput);
      break;
    }
    case "historyFilter":
      state.historyFilter = el.value;
      renderHistoryRows();
      break;
    case "previewVar":
      state.previewVar = el.value;
      renderPage();
      break;
    case "previewFlag":
      state.previewFlag = el.value;
      break;
    case "previewNorthUp":
      state.previewNorthUp = el.checked;
      break;
    case "cleanup":
      state.cleanup[el.dataset.key] = el.checked;
      renderPage();
      break;
    case "cred":
      state.credDraft[el.dataset.key] = el.value;
      break;
    case "shutdown-desktop":
      state.shutdownQuitDesktop = el.checked;
      break;
    case "shutdown-close-tab":
      state.shutdownCloseTab = el.checked;
      break;
    case "update-auto-check": {
      const nextAuto = Boolean(el.checked);
      api("/api/update/prefs", {
        method: "POST",
        body: JSON.stringify({ auto_check: nextAuto }),
      })
        .then((res) => {
          state.update = res;
          if (nextAuto) refreshUpdateStatus(false, false);
          else if (state.route.view === "settings") renderPage();
        })
        .catch((err) => toast("err", errText(err)));
      break;
    }
    case "res-draft": {
      if (!state.resDraft) {
        state.resDraft = {
          max_cores: effectiveMaxCores(),
          max_ram_gb: (state.resourceSettings && state.resourceSettings.max_ram_gb) ?? "",
          default_multiprocessing: effectiveDefaultMp(),
        };
      }
      const key = el.dataset.key;
      state.resDraft[key] = el.value;
      if (key === "max_cores") {
        const rs = state.resourceSettings || {};
        const hwCpus = Math.max(1, Number(rs.hw_cpus || 2));
        const cVal = Math.max(1, Math.min(hwCpus, parseInt(el.value, 10) || hwCpus));
        const mpInput = document.getElementById("res-default-mp");
        if (mpInput) {
          mpInput.max = String(cVal);
          const curMp = parseInt(mpInput.value, 10);
          if (Number.isFinite(curMp) && curMp > cVal) {
            mpInput.value = String(cVal);
            state.resDraft.default_multiprocessing = cVal;
          }
          const help = mpInput.closest(".field").querySelector(".help");
          if (help) help.textContent = t("ui.settings.default_mp_help", { max: cVal });
        }
      }
      break;
    }
    case "wd":
      state.workdirDraft[el.dataset.key] = el.value;
      break;
    case "newFolderName":
      state.newFolderName = el.value;
      break;
    case "profileName": {
      state.profileNameDraft = el.value;
      const btn = document.querySelector('[data-action="profile-save"]');
      if (btn) btn.disabled = !el.value.trim();
      break;
    }
    case "live-workers":
      updateLiveWorkers(el.value);
      break;
    default:
      break;
  }
}

// <details> toggles do not bubble: listen in the capture phase.
export function onToggle(ev) {
  const el = ev.target;
  if (!(el instanceof HTMLElement) || !el.dataset || !el.dataset.ui) return;
  const ui = el.dataset.ui;
  const groupKey = ui === "group" ? el.dataset.group : (ui === "bitmask" || ui === "overrides") ? ui : null;
  if (groupKey) {
    if (el.open) {
      state.openGroups.add(groupKey);
      state.closedGroups.delete(groupKey);
    } else {
      state.openGroups.delete(groupKey);
      state.closedGroups.add(groupKey);
    }
  } else if (ui === "uploader") {
    state.uploaderOpen = el.open;
  } else if (ui === "aux-log") {
    state.auxLogOpen = el.open;
  } else if (ui === "job-log") {
    const rid = el.dataset.run;
    if (el.open) {
      state.openJobLogs.add(rid);
      fetchJobLog(rid);
    } else {
      state.openJobLogs.delete(rid);
    }
  }
}

async function updateLiveWorkers(raw) {
  const val = Math.max(1, Math.min(32, parseInt(raw, 10) || 1));
  try {
    const res = await api("/api/jobs/settings", { method: "POST", body: JSON.stringify({ max_workers: val }) });
    state.jobs = res.state;
    // The server may lower the number to the allowed CPU cores: show what it uses.
    const inp = document.getElementById("live-workers");
    if (inp) inp.value = String(res.max_workers);
    renderLiveRegions();
  } catch (err) {
    toast("err", errText(err));
  }
}
