// What each data-action button does.

import { STORE } from "./constants.js";
import {
  connectSSE,
  loadAll,
  loadOutputVars,
  refreshHistory,
  refreshInputs,
  refreshOutputs,
  refreshStatus,
  refreshStorage,
  refreshUpdateStatus,
  syncPrevRunning,
} from "./data.js";
import { afterFormChange, invalidatePreflight } from "./fields.js";
import { applyFormConfig, buildJobsPayload, exportFormProfile, scheduleDraftSave } from "./form.js";
import { serverDetail } from "./format.js";
import { api, copyText, errText } from "./http.js";
import { esc, t } from "./i18n.js";
import { icon } from "./icons.js";
import { applyTheme, go, parseHash } from "./router.js";
import {
  effectiveDefaultMp,
  effectiveMaxCores,
  findParamDef,
  initParamDefaults,
  paramDefault,
  presetValues,
} from "./schema.js";
import {
  jobCounts,
  renderAll,
  renderJobsChip,
  renderLiveRegions,
  renderNavBadges,
  renderPage,
  renderTelemetry,
  themeButton,
} from "./shell.js";
import { defaultForm, lsSet, state } from "./store.js";
import { closeModal, confirmDialog, toast } from "./ui.js";
import { renderHistoryRows } from "./views/activity.js";
import { loadFolderBrowser, loadJobLogModal, renderModal } from "./views/modals.js";
import { clearPreview, downloadExport, generatePreview } from "./views/results.js";
import { renderAuxRegion } from "./views/setup.js";
import { launch, runPreflight } from "./views/wizard-review.js";

async function changeLanguage(lang) {
  if (!lang || lang === state.lang) return;
  try {
    const res = await api("/api/lang", { method: "POST", body: JSON.stringify({ lang }) });
    state.lang = res.lang;
    state.strings = res.strings;
    document.documentElement.lang = state.lang;
    renderAll();
  } catch (err) {
    toast("err", errText(err));
  }
}

// One file per request with the file itself as the body, so the server can
// write it straight to the input folder.
function sendUpload(file, onProgress) {
  return new Promise((resolve) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/inputs/upload?name=${encodeURIComponent(file.name)}`);
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded);
    };
    xhr.onload = () => {
      let data = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch (_) {}
      if (xhr.status >= 200 && xhr.status < 300 && data) resolve({ data });
      else resolve({ error: (data && serverDetail(data.detail)) || t("err.api.http", { status: xhr.status }) });
    };
    xhr.onerror = xhr.onabort = xhr.ontimeout = () => resolve({ error: t("ui.err.network") });
    xhr.send(file);
  });
}

async function uploadFiles() {
  if (!state.uploadFiles.length || state.uploadProgress !== null) return;
  const files = [...state.uploadFiles];
  const total = files.reduce((sum, file) => sum + file.size, 0) || 1;
  let done = 0;
  let lastPct = -1;
  const showProgress = (loaded) => {
    const pct = Math.min(100, Math.round(((done + loaded) / total) * 100));
    if (pct === lastPct) return;
    lastPct = pct;
    state.uploadProgress = pct;
    const bar = document.querySelector(".upload-prog .progress span");
    const lbl = document.querySelector(".upload-prog .small");
    if (bar) bar.style.width = `${pct}%`;
    if (lbl) lbl.textContent = `${pct}%`;
  };
  state.uploadProgress = 0;
  state.uploadMessages = [];
  renderPage();
  for (const file of files) {
    const res = await sendUpload(file, showProgress);
    if (res.error) {
      // The files not sent stay selected, ready for another try.
      state.uploadMessages.push(`${file.name}: ${res.error}`);
      break;
    }
    done += file.size;
    state.uploadMessages.push(...(res.data.messages || []));
    state.uploadFiles = state.uploadFiles.filter((f) => f !== file);
    if (res.data.inputs) {
      state.inputs = res.data.inputs;
      state.masks = res.data.inputs.masks || state.masks;
    }
  }
  state.uploadProgress = null;
  renderPage();
  refreshStatus(); // free disk space changed
}

export async function uploadMasks(files) {
  if (!files.length) return;
  const fd = new FormData();
  for (const fl of files) fd.append("files", fl);
  state.maskUploadMessages = [];
  try {
    const res = await fetch("/api/masks/upload", { method: "POST", body: fd });
    let data = null;
    try {
      data = await res.json();
    } catch (_) {}
    if (!res.ok) throw new Error((data && data.detail) || t("err.api.http", { status: res.status }));
    state.maskUploadMessages = (data && data.messages) || [];
    state.masks = (data && data.masks) || [];
    state.inputs.masks = state.masks;
    state.inputs.mask_candidates = state.masks.map((m) => m.path);
    const saved = state.maskUploadMessages.filter((m) => m.startsWith("saved: ")).map((m) => m.slice(7));
    if (saved.length && (saved.length === 1 || !state.f.externalMaskPath)) {
      const up = state.masks.find((m) => m.name === saved[0] && m.source === "auxdata/masks");
      if (up) {
        state.f.externalMaskPath = up.path;
        afterFormChange("externalMaskPath", false);
      }
    }
  } catch (err) {
    state.maskUploadMessages = [err instanceof TypeError ? t("ui.err.network") : err.message];
  }
  renderPage();
}

async function saveProfile(name) {
  const clean = (name || "").trim();
  if (!clean) return;
  try {
    const res = await api("/api/profiles", { method: "POST", body: JSON.stringify({ name: clean, data: exportFormProfile() }) });
    state.profiles = res.profiles || [];
    state.profileNameDraft = "";
    toast("ok", t("profiles.saved", { name: res.name || clean }));
    renderModal();
  } catch (err) {
    toast("err", errText(err));
  }
}

export const ACTIONS = {
  "nav-toggle": () => {
    state.navOpen = !state.navOpen;
    document.querySelector(".shell") && document.querySelector(".shell").classList.toggle("nav-open", state.navOpen);
  },
  "nav-close": () => {
    state.navOpen = false;
    document.querySelector(".shell") && document.querySelector(".shell").classList.remove("nav-open");
  },
  theme: () => {
    const order = ["auto", "light", "dark"];
    state.theme = order[(order.indexOf(state.theme) + 1) % order.length];
    lsSet(STORE.theme, state.theme);
    applyTheme();
    const mount = document.getElementById("theme-mount");
    if (mount) mount.innerHTML = themeButton();
    if (state.route.view === "settings") renderPage();
  },
  "set-theme": (el) => {
    const next = el.dataset.theme;
    state.theme = ["light", "dark", "auto"].includes(next) ? next : "auto";
    lsSet(STORE.theme, state.theme);
    applyTheme();
    const mount = document.getElementById("theme-mount");
    if (mount) mount.innerHTML = themeButton();
    if (state.route.view === "settings") renderPage();
  },
  "benchmark-run": async () => {
    if (state.benchmarkBusy) return;
    state.benchmarkBusy = true;
    renderPage();
    try {
      const res = await api("/api/settings/benchmark/run", { method: "POST", body: "{}" });
      if (res && res.benchmark) state.benchmark = res.benchmark;
    } catch (err) {
      toast("err", errText(err));
    } finally {
      state.benchmarkBusy = false;
      renderPage();
    }
  },
  "benchmark-apply": async () => {
    if (state.benchmarkApplying || state.benchmarkBusy || !state.benchmark || !state.benchmark.recommendation) return;
    state.benchmarkApplying = true;
    renderPage();
    try {
      const res = await api("/api/settings/benchmark/apply", { method: "POST", body: "{}" });
      if (res.resource_settings) state.resourceSettings = res.resource_settings;
      if (res.jobs) state.jobs = res.jobs;
      if (res.benchmark) state.benchmark = res.benchmark;
      const rs = state.resourceSettings || {};
      state.resDraft = {
        max_cores: rs.max_cores,
        max_ram_gb: rs.max_ram_gb ?? "",
        default_multiprocessing: rs.default_multiprocessing,
      };
      const rec = state.benchmark.recommendation || {};
      const capCores = effectiveMaxCores();
      const rawBw = Number((rec.parallel_batch && rec.parallel_batch.max_workers) || 1);
      const bw = Math.max(1, Math.min(capCores, Number.isFinite(rawBw) ? rawBw : 1));
      if (!state.f.dirtyParams.has("multiprocessing")) {
        state.f.paramValues.multiprocessing = effectiveDefaultMp();
      } else if (Number(state.f.paramValues.multiprocessing) > capCores) {
        state.f.paramValues.multiprocessing = capCores;
      }
      if (bw <= 1) {
        state.f.execMode = "serial";
        state.f.maxWorkers = Math.min(2, Math.max(1, capCores));
      } else {
        state.f.maxWorkers = bw;
      }
      scheduleDraftSave();
      toast("ok", t("ui.bench.applied", {
        cores: rs.max_cores,
        mp: rs.default_multiprocessing,
        workers: bw,
      }));
    } catch (err) {
      toast("err", errText(err));
    } finally {
      state.benchmarkApplying = false;
      renderPage();
    }
  },
  "res-save": async () => {
    if (state.resSaving) return;
    const d = state.resDraft || {};
    const rs = state.resourceSettings || {};
    const hwCpus = Math.max(1, Number(rs.hw_cpus || 2));
    const hwRam = rs.hw_ram_gb != null ? Number(rs.hw_ram_gb) : null;
    const maxCores = Math.max(1, Math.min(hwCpus, parseInt(d.max_cores, 10) || hwCpus));
    const rawRam = d.max_ram_gb !== "" && d.max_ram_gb != null ? parseFloat(d.max_ram_gb) : null;
    // An emptied field goes back to all the available RAM.
    let maxRam = rawRam != null && Number.isFinite(rawRam) ? Math.max(1.0, hwRam != null ? Math.min(hwRam, rawRam) : rawRam) : hwRam;
    if (hwRam != null && hwRam < 1.0) maxRam = null;
    let defMp = parseInt(d.default_multiprocessing, 10);
    if (!Number.isFinite(defMp)) defMp = Math.min(2, maxCores);
    if (defMp < -1) defMp = 0;
    if (defMp > maxCores) defMp = maxCores;

    state.resSaving = true;
    renderPage();
    try {
      const res = await api("/api/settings/resources", {
        method: "POST",
        body: JSON.stringify({
          max_cores: maxCores,
          max_ram_gb: maxRam,
          default_multiprocessing: defMp,
        }),
      });
      state.resourceSettings = res.resource_settings;
      if (res.jobs) state.jobs = res.jobs;
      state.resDraft = {
        max_cores: res.resource_settings.max_cores,
        max_ram_gb: res.resource_settings.max_ram_gb ?? "",
        default_multiprocessing: res.resource_settings.default_multiprocessing,
      };
      if (!state.f.dirtyParams.has("multiprocessing")) {
        state.f.paramValues.multiprocessing = effectiveDefaultMp();
      } else if (Number(state.f.paramValues.multiprocessing) > maxCores) {
        state.f.paramValues.multiprocessing = maxCores;
      }
      scheduleDraftSave();
      toast("ok", t("ui.settings.res_saved"));
    } catch (err) {
      toast("err", errText(err));
    } finally {
      state.resSaving = false;
      renderPage();
    }
  },
  lang: (el) => changeLanguage(el.dataset.lang),
  "update-check": () => refreshUpdateStatus(true, true),
  "update-dismiss": () => {
    state.updateDismissed = true;
    renderPage();
  },
  "open-updates": () => {
    if (state.navOpen) ACTIONS["nav-close"]();
    location.hash = "#/settings";
  },
  "licence-accept": async (el) => {
    el.disabled = true;
    try {
      await api("/api/licence/accept", { method: "POST" });
      await loadAll();
      state.route = parseHash();
      renderAll();
      connectSSE();
      refreshUpdateStatus(false, false);
    } catch (err) {
      el.disabled = false;
      toast("err", errText(err));
    }
  },
  "close-tab": () => {
    try {
      window.open("", "_self");
      window.close();
    } catch (_) {}
    setTimeout(() => {
      if (!window.closed && state.shutdownDone && !state.shutdownTabBlocked) {
        state.shutdownTabBlocked = true;
        renderAll();
      }
    }, 250);
  },
  "open-output": (el) => {
    clearPreview();
    state.selectedOutput = el.dataset.name;
    state.previewVar = "";
    state.outputVars = [];
    go("results");
  },

  // -- setup
  "aux-start": async () => {
    try {
      const res = await api("/api/auxdata/start", { method: "POST" });
      state.setup.aux_job = res.status;
      state.prevAuxRunning = Boolean(res.status.running);
    } catch (err) {
      toast("err", errText(err));
    }
    renderAuxRegion();
  },
  "aux-cancel": async () => {
    const ok = await confirmDialog({ title: t("config.aux_cancel"), body: esc(t("ui.confirm.aux_cancel")), confirm: t("config.aux_cancel"), danger: true });
    if (!ok) return;
    const res = await api("/api/auxdata/cancel", { method: "POST" }).catch(() => null);
    if (res) state.setup.aux_job = res.status;
    state.prevAuxRunning = false;
    await refreshStatus();
  },
  "aux-dismiss": async () => {
    const res = await api("/api/auxdata/clear", { method: "POST" }).catch(() => null);
    if (res) state.setup.aux_job = res.status;
    renderAuxRegion();
  },
  "nasa-mode": (el) => {
    state.credDraft.nasaMode = el.dataset.mode === "token" ? "token" : "password";
    state.nasaTest = null;
    renderPage();
  },
  "nasa-save": async () => {
    const c = (state.setup && state.setup.credentials) || {};
    const mode = state.credDraft.nasaMode ?? (c.earthdata_mode === "token" ? "token" : "password");
    const body = mode === "token"
      ? { mode: "token", token: (document.getElementById("nasa-token") || {}).value || "" }
      : {
          mode: "password",
          login: (document.getElementById("nasa-user") || {}).value || "",
          password: (document.getElementById("nasa-pass") || {}).value || "",
        };
    state.nasaTest = null;
    try {
      const res = await api("/api/credentials/nasa", { method: "POST", body: JSON.stringify(body) });
      state.setup = res.setup;
      state.credDraft.nasaMode = null;
      state.credDraft.nasaUser = null;
      state.credDraft.nasaPass = "";
      state.credDraft.nasaToken = "";
      toast("ok", t("config.nasa_saved"));
      renderNavBadges();
      renderPage();
    } catch (err) {
      toast("err", errText(err));
    }
  },
  "nasa-test": async (el) => {
    const c = (state.setup && state.setup.credentials) || {};
    const mode = state.credDraft.nasaMode ?? (c.earthdata_mode === "token" ? "token" : "password");
    const body = mode === "token"
      ? { mode: "token", token: (document.getElementById("nasa-token") || {}).value || "" }
      : {
          mode: "password",
          login: (document.getElementById("nasa-user") || {}).value || "",
          password: (document.getElementById("nasa-pass") || {}).value || "",
        };
    el.disabled = true;
    try {
      state.nasaTest = await api("/api/credentials/nasa/test", { method: "POST", body: JSON.stringify(body) });
    } catch (err) {
      toast("err", errText(err));
    }
    renderPage();
  },
  "nasa-remove": async () => {
    const ok = await confirmDialog({ title: t("config.remove"), body: esc(t("ui.confirm.remove_creds", { name: t("status.earthdata") })), confirm: t("config.remove"), danger: true });
    if (!ok) return;
    try {
      const res = await api("/api/credentials/nasa", { method: "DELETE" });
      state.setup = res.setup;
      state.credDraft.nasaMode = null;
      state.credDraft.nasaUser = null;
      state.credDraft.nasaPass = "";
      state.credDraft.nasaToken = "";
      state.nasaTest = null;
      toast("ok", t("config.nasa_removed"));
    } catch (err) {
      toast("err", errText(err));
    }
    renderNavBadges();
    renderPage();
  },
  "scroll-to": (el) => {
    const target = el.dataset.target && document.getElementById(el.dataset.target);
    if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
  },
  "cds-save": async () => {
    const key = (document.getElementById("cds-key") || {}).value || "";
    state.cdsTest = null;
    try {
      const res = await api("/api/credentials/cds", { method: "POST", body: JSON.stringify({ key }) });
      state.setup = res.setup;
      state.credDraft.cdsKey = "";
      toast("ok", t("config.cds_saved"));
      renderNavBadges();
      renderPage();
    } catch (err) {
      toast("err", errText(err));
    }
  },
  "cds-test": async (el) => {
    const key = (document.getElementById("cds-key") || {}).value || "";
    el.disabled = true;
    try {
      state.cdsTest = await api("/api/credentials/cds/test", { method: "POST", body: JSON.stringify({ key }) });
    } catch (err) {
      toast("err", errText(err));
    }
    renderPage();
  },
  "cds-remove": async () => {
    const ok = await confirmDialog({ title: t("config.remove"), body: esc(t("ui.confirm.remove_creds", { name: t("status.cds") })), confirm: t("config.remove"), danger: true });
    if (!ok) return;
    try {
      const res = await api("/api/credentials/cds", { method: "DELETE" });
      state.setup = res.setup;
      state.cdsTest = null;
      toast("ok", t("config.cds_removed"));
    } catch (err) {
      toast("err", errText(err));
    }
    renderNavBadges();
    renderPage();
  },
  "skip-creds": async () => {
    try {
      const res = await api("/api/setup/skip-creds", { method: "POST" });
      state.setup = res.setup;
      renderNavBadges();
      renderPage();
    } catch (err) {
      toast("err", errText(err));
    }
  },
  "open-folder": async (el) => {
    const kind = el.dataset.kind || "input";
    const sub = el.dataset.sub || "";
    el.disabled = true;
    try {
      const res = await api("/api/folders/open", {
        method: "POST",
        body: JSON.stringify({ kind, sub }),
      });
      if (res.opened) {
        toast("ok", t("folders.opened", { path: res.host_path || kind }));
      } else if (res.reason === "not_found") {
        toast("warn", t("folders.open_not_found", { path: res.host_path || kind }));
      } else if (res.host_path && (await copyText(res.host_path))) {
        toast("warn", t("folders.open_no_launcher_copied", { path: res.host_path }));
      } else {
        toast("warn", t("folders.open_no_launcher"));
      }
    } catch (err) {
      toast("err", errText(err));
    } finally {
      el.disabled = false;
    }
  },
  "copy-path": async (el) => {
    const path = el.dataset.path;
    if (!(await copyText(path))) {
      toast("warn", t("ui.err.copy", { path }));
      return;
    }
    state.copiedKey = el.dataset.key;
    const label = (key) => {
      const btn = document.querySelector(`[data-action="copy-path"][data-key="${CSS.escape(key)}"]`);
      if (btn) btn.innerHTML = `${icon(state.copiedKey === key ? "check" : "copy", 14)} ${esc(state.copiedKey === key ? t("folders.copied") : t("folders.copy"))}`;
    };
    label(el.dataset.key);
    clearTimeout(state.copyTimer);
    state.copyTimer = setTimeout(() => {
      const key = state.copiedKey;
      state.copiedKey = null;
      if (key) label(key);
    }, 1600);
  },
  "folders-open": (el) => {
    const wd = (state.setup && state.setup.workdirs) || {};
    state.workdirDraft = { input_dir: wd.input || "", output_dir: wd.output || "" };
    state.workdirRoot = el.dataset.root === "output" ? "output" : "input";
    state.newFolderName = "";
    state.modal = { kind: "folders", error: "" };
    renderModal();
    loadFolderBrowser(state.workdirRoot, "");
  },
  "wd-paste": async (el) => {
    const key = el.dataset.key;
    try {
      if (navigator.clipboard && navigator.clipboard.readText) {
        const txt = (await navigator.clipboard.readText() || "").trim();
        if (txt) {
          state.workdirDraft[key] = txt;
          renderModal();
          return;
        }
      }
    } catch (_) {}
    const inp = document.getElementById(`wd-${key.replace("_dir", "")}`);
    if (inp) inp.focus();
  },
  "wd-browse": (el) => {
    state.workdirRoot = el.dataset.root;
    loadFolderBrowser(state.workdirRoot, "");
  },
  "wd-up": () => {
    const parts = String(state.folderBrowser.sub || "").split("/").filter(Boolean);
    parts.pop();
    loadFolderBrowser(state.workdirRoot, parts.join("/"));
  },
  "wd-open": (el) => {
    const sub = state.folderBrowser.sub ? `${state.folderBrowser.sub}/${el.dataset.sub}` : el.dataset.sub;
    loadFolderBrowser(state.workdirRoot, sub);
  },
  "wd-use": () => {
    const chosen = state.folderBrowser.host_path || "";
    if (!chosen) return;
    state.workdirDraft[state.workdirRoot === "output" ? "output_dir" : "input_dir"] = chosen;
    renderModal();
  },
  "wd-create": async () => {
    const name = (state.newFolderName || "").trim();
    if (!name) return;
    try {
      const res = await api("/api/folders/create", {
        method: "POST",
        body: JSON.stringify({ root: state.workdirRoot, sub: state.folderBrowser.sub || "", name }),
      });
      state.newFolderName = "";
      state.folderBrowser = {
        root: res.root || state.workdirRoot,
        sub: res.sub || "",
        host_path: res.host_path || "",
        container_path: res.container_path || "",
        subdirs: res.subdirs || [],
        loading: false,
        error: "",
      };
    } catch (err) {
      state.folderBrowser = { ...state.folderBrowser, error: errText(err) };
    }
    renderModal();
  },
  "wd-save": async () => {
    try {
      const res = await api("/api/workdirs", { method: "POST", body: JSON.stringify(state.workdirDraft) });
      state.setup.workdirs = res.workdirs;
      state.modal = null;
      renderModal();
      toast("ok", t("folders.saved_restart"));
      renderPage();
    } catch (err) {
      if (state.modal && state.modal.kind === "folders") {
        state.modal.error = errText(err);
        renderModal();
      } else {
        toast("err", errText(err));
      }
    }
  },
  "wd-reset": async () => {
    try {
      const res = await api("/api/workdirs", { method: "DELETE" });
      state.setup.workdirs = res.workdirs;
      state.modal = null;
      renderModal();
      toast("ok", t("folders.reset_done"));
      renderPage();
    } catch (err) {
      toast("err", errText(err));
    }
  },
  "storage-refresh": () => refreshStorage(),
  export: (el) => downloadExport(el.dataset.kind, el.dataset.name),
  cleanup: async () => {
    const targets = Object.entries(state.cleanup).filter(([, v]) => v).map(([k]) => k);
    if (!targets.length) return;
    const ok = await confirmDialog({ title: t("maint.cleanup_btn"), body: esc(t("ui.confirm.cleanup")), confirm: t("maint.cleanup_btn"), danger: true });
    if (!ok) return;
    state.cleanupBusy = true;
    renderPage();
    try {
      const res = await api("/api/storage/cleanup", { method: "POST", body: JSON.stringify({ targets }) });
      state.storage = res.summary || state.storage;
      state.cleanup = { ancillary: false, gsw_cache: false, run_logs: false };
      toast("ok", t("maint.cleaned", { n: res.deleted_files || 0, mb: res.freed_mb || 0 }));
      if (res.skipped && res.skipped.length) toast("info", t("maint.skipped_busy"));
      if (res.summary) {
        ["free_space_mb", "input_free_space_mb", "output_free_space_mb"].forEach((k) => {
          if (res.summary[k] == null) return;
          state.setup[k] = res.summary[k];
          if (state.inputs) state.inputs[k] = res.summary[k];
        });
        renderTelemetry();
      }
    } catch (err) {
      toast("err", errText(err));
    } finally {
      state.cleanupBusy = false;
      renderPage();
    }
  },

  // -- wizard
  "inputs-refresh": () => refreshInputs(),
  "select-all": () => {
    const q = state.productFilter.trim().toLowerCase();
    const names = (state.inputs.products || [])
      .filter((p) => !q || p.name.toLowerCase().includes(q) || String(p.detected_sensor || "").toLowerCase().includes(q))
      .map((p) => p.name);
    const set = new Set([...state.f.selectedProducts, ...names]);
    state.f.selectedProducts = [...set];
    afterFormChange("selectedProducts", true);
  },
  "select-none": () => {
    state.f.selectedProducts = [];
    afterFormChange("selectedProducts", true);
  },
  "pick-upload": (el, ev) => {
    if (ev.target.closest("input")) return;
    const inp = document.getElementById("upload-input");
    if (inp) inp.click();
  },
  "upload-start": () => uploadFiles(),
  "mask-pick": () => {
    const inp = document.getElementById("mask-input");
    if (inp) inp.click();
  },
  "mask-delete": async (el) => {
    const name = el.dataset.name;
    const ok = await confirmDialog({ title: t("mask.delete_btn"), body: esc(t("ui.confirm.delete_mask", { name })), confirm: t("mask.delete_btn"), danger: true });
    if (!ok) return;
    try {
      const data = await api(`/api/masks/${encodeURIComponent(name)}`, { method: "DELETE" });
      state.masks = data.masks || [];
      state.inputs.masks = state.masks;
      state.inputs.mask_candidates = state.masks.map((m) => m.path);
      if (state.f.externalMaskPath === `/data/auxdata/masks/${name}`) {
        state.f.externalMaskPath = "";
        afterFormChange("externalMaskPath", false);
      }
    } catch (err) {
      toast("err", errText(err));
    }
    renderPage();
  },
  "region-add": () => {
    state.f.customMaskRegions.push({ sline: 0, eline: -1, scol: 0, ecol: -1 });
    afterFormChange("customMaskRegions", true);
  },
  "region-remove": (el) => {
    state.f.customMaskRegions.splice(Number(el.dataset.idx), 1);
    afterFormChange("customMaskRegions", true);
  },
  "bitmask-preset": (el) => {
    const f = state.f;
    let val = Number(el.dataset.value);
    if (val === 549 && (f.landmask === "process" || f.processLandExtra)) {
      val &= ~1;
      f.landBitClearedByLandMode = true;
    } else {
      f.landBitClearedByLandMode = false;
    }
    f.paramValues.BITMASK_INVALID = val;
    f.dirtyParams.add("BITMASK_INVALID");
    state.openGroups.add("bitmask");
    state.closedGroups.delete("bitmask");
    afterFormChange("BITMASK_INVALID", true);
  },
  "param-reset": (el) => {
    const p = findParamDef(el.dataset.name);
    const f = state.f;
    f.dirtyParams.delete(p.name);
    f.paramValues[p.name] = paramDefault(p);
    const presetVals = presetValues(f.preset);
    if (presetVals && p.name in presetVals) f.paramValues[p.name] = presetVals[p.name];
    if (p.name === "BITMASK_INVALID" && (f.landmask === "process" || f.processLandExtra)) {
      f.paramValues.BITMASK_INVALID = Number(f.paramValues.BITMASK_INVALID) & ~1;
      f.landBitClearedByLandMode = true;
    }
    afterFormChange(p.name, true);
  },
  "overrides-reset": () => {
    state.f.overrides = {};
    afterFormChange("overrides", true);
  },
  "form-reset": async () => {
    const ok = await confirmDialog({ title: t("ui.run.reset"), body: esc(t("ui.confirm.reset_form")), confirm: t("ui.run.reset"), danger: true });
    if (!ok) return;
    state.f = defaultForm();
    initParamDefaults();
    invalidatePreflight();
    state.launchErrors = [];
    state.openGroups = new Set();
    state.closedGroups = new Set();
    lsSet(STORE.draft, null);
    toast("info", t("ui.run.reset_done"));
    go("run", "scenes");
  },
  preflight: () => {
    // A form that cannot be turned into jobs would otherwise fail without a word.
    const { errs } = buildJobsPayload({ requireAncillary: false });
    if (errs.length) toast("warn", errs.join(" "));
    invalidatePreflight();
    runPreflight();
  },
  launch: () => launch(),

  // -- profiles
  "profiles-open": () => {
    state.profileNameDraft = "";
    state.modal = { kind: "profiles" };
    renderModal();
  },
  "profile-save": () => saveProfile(state.profileNameDraft),
  "profile-overwrite": async (el) => {
    const ok = await confirmDialog({ title: t("ui.profiles.overwrite"), body: esc(t("ui.confirm.overwrite_profile", { name: el.dataset.name })), confirm: t("profiles.save") });
    state.modal = { kind: "profiles" };
    if (ok) await saveProfile(el.dataset.name);
    else renderModal();
  },
  "profile-load": async (el) => {
    try {
      const res = await api(`/api/profiles/${encodeURIComponent(el.dataset.name)}`);
      const keepSel = [...state.f.selectedProducts];
      applyFormConfig(res.data, false);
      state.f.selectedProducts = keepSel;
      scheduleDraftSave();
      state.modal = null;
      renderModal();
      toast("ok", t("profiles.loaded", { name: res.name }));
      renderPage();
    } catch (err) {
      toast("err", errText(err));
    }
  },
  "profile-delete": async (el) => {
    const name = el.dataset.name;
    const ok = await confirmDialog({ title: t("profiles.delete"), body: esc(t("ui.confirm.delete_profile", { name })), confirm: t("profiles.delete"), danger: true });
    state.modal = { kind: "profiles" };
    if (!ok) {
      renderModal();
      return;
    }
    try {
      const res = await api(`/api/profiles/${encodeURIComponent(name)}`, { method: "DELETE" });
      state.profiles = res.profiles || [];
      toast("info", t("profiles.deleted", { name }));
    } catch (err) {
      toast("err", errText(err));
    }
    renderModal();
  },

  // -- activity
  "cancel-run": async (el) => {
    try {
      const res = await api("/api/jobs/cancel", { method: "POST", body: JSON.stringify({ run_id: el.dataset.run }) });
      state.jobs = res.state;
      renderLiveRegions();
      renderJobsChip();
      renderNavBadges();
      refreshOutputs();
      refreshHistory();
    } catch (err) {
      toast("err", errText(err));
    }
  },
  "cancel-all": async () => {
    const n = jobCounts().total;
    const ok = await confirmDialog({ title: t("exec.cancel_all"), body: esc(t("ui.confirm.cancel_all", { n })), confirm: t("exec.cancel_all"), danger: true });
    if (!ok) return;
    try {
      const res = await api("/api/jobs/cancel", { method: "POST", body: JSON.stringify({}) });
      state.jobs = res.state;
      renderLiveRegions();
      renderJobsChip();
      renderNavBadges();
      refreshOutputs();
      refreshHistory();
    } catch (err) {
      toast("err", errText(err));
    }
  },
  "rerun-failed": async () => {
    try {
      const res = await api(`/api/jobs/rerun-failed/${encodeURIComponent(state.lastBatchId)}`, { method: "POST" });
      state.lastBatchId = res.batch_id;
      lsSet(STORE.batch, res.batch_id);
      state.batchRows = [];
      state.batchFailedCount = 0;
      state.jobs = res.state;
      syncPrevRunning();
      connectSSE();
      renderLiveRegions();
      renderJobsChip();
    } catch (err) {
      toast("err", errText(err));
    }
  },
  "batch-dismiss": () => {
    state.lastBatchId = null;
    lsSet(STORE.batch, null);
    state.batchRows = [];
    state.batchFailedCount = 0;
    connectSSE();
    renderLiveRegions();
  },
  "history-refresh": () => refreshHistory(),
  "history-sort": (el) => {
    const k = el.dataset.key;
    if (state.historySortKey === k) state.historySortAsc = !state.historySortAsc;
    else {
      state.historySortKey = k;
      state.historySortAsc = false;
    }
    renderHistoryRows();
  },
  "history-load": async (el) => {
    try {
      const res = await api(`/api/jobs/${encodeURIComponent(el.dataset.run)}/config`);
      applyFormConfig(res.cfg, true);
      scheduleDraftSave();
      toast("ok", t("history.loaded_notice", { id: el.dataset.run }));
      go("run", state.f.selectedProducts.length ? "review" : "scenes");
    } catch (_) {
      toast("warn", t("history.load_missing"));
    }
  },
  "job-log-open": (el) => {
    const runId = el.dataset.run;
    if (!runId) return;
    loadJobLogModal(runId, el.dataset.name || "");
  },
  "job-log-refresh": () => {
    if (state.modal && state.modal.kind === "job-log" && state.modal.runId) {
      loadJobLogModal(state.modal.runId, state.modal.name || "");
    }
  },
  "job-log-copy": async () => {
    const logText = state.modal && state.modal.kind === "job-log" ? state.modal.log : "";
    if (!logText) return;
    if (await copyText(logText)) {
      toast("ok", t("run.log_copied"));
    } else {
      toast("warn", t("ui.err.copy", { path: "log" }));
    }
  },

  // -- results
  "outputs-refresh": () => refreshOutputs(),
  "select-output": (el) => {
    if (el.dataset.name === state.selectedOutput) return;
    clearPreview();
    state.selectedOutput = el.dataset.name;
    state.previewVar = "";
    state.outputVars = [];
    renderPage();
    loadOutputVars(state.selectedOutput);
  },
  "preview-mode": (el) => {
    if (state.previewMode === el.dataset.mode) return;
    state.previewMode = el.dataset.mode;
    clearPreview();
    renderPage();
  },
  preview: () => generatePreview(),

  // -- modal plumbing
  "modal-close": () => closeModal(false),
  "modal-backdrop": (el, ev) => {
    if (ev.target === el) closeModal(false);
  },
  "confirm-ok": () => closeModal(true),
  "shutdown-open": () => {
    state.shutdownError = "";
    state.shutdownTabBlocked = false;
    state.shutdownBusy = false;
    state.modal = { kind: "shutdown" };
    renderModal();
  },
  "shutdown-confirm": async () => {
    if (state.shutdownBusy) return;
    state.shutdownBusy = true;
    state.shutdownError = "";
    state.shutdownTabBlocked = false;
    renderModal();
    if (state.sse) {
      try {
        state.sse.close();
      } catch (_) {}
      state.sse = null;
    }
    if (state.sseRetryTimer) {
      clearTimeout(state.sseRetryTimer);
      state.sseRetryTimer = null;
    }
    try {
      await api("/api/shutdown", {
        method: "POST",
        body: JSON.stringify({
          quit_docker_desktop: state.shutdownQuitDesktop,
          close_browser_tab: state.shutdownCloseTab,
        }),
      });
      state.shutdownBusy = false;
      state.shutdownDone = true;
      state.modal = null;
      document.body.classList.remove("modal-open");
      renderAll();
      if (state.shutdownCloseTab) {
        try {
          window.open("", "_self");
          window.close();
        } catch (_) {}
        setTimeout(() => {
          if (!window.closed && state.shutdownDone && !state.shutdownTabBlocked) {
            state.shutdownTabBlocked = true;
            renderAll();
          }
        }, 700);
      }
    } catch (err) {
      state.shutdownBusy = false;
      state.shutdownError = t("shutdown.error", { err: errText(err) });
      renderModal();
      connectSSE();
    }
  },
};
