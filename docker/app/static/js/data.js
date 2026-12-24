// Loading data from the backend and the live (SSE) feed.

import { restoreDraft, scheduleDraftSave } from "./form.js";
import { api, errText } from "./http.js";
import { t } from "./i18n.js";
import { effectiveDefaultMp, effectiveMaxCores, initParamDefaults } from "./schema.js";
import {
  renderJobsChip,
  renderLiveRegions,
  renderNavBadges,
  renderNavVersion,
  renderPage,
  renderTelemetry,
} from "./shell.js";
import { state } from "./store.js";
import { toast } from "./ui.js";
import { renderHistoryRows } from "./views/activity.js";
import { clearPreview } from "./views/results.js";
import { renderAuxRegion } from "./views/setup.js";

export async function loadAll() {
  const boot = await api("/api/bootstrap");
  state.lang = boot.lang;
  state.languages = boot.languages;
  state.strings = boot.strings;
  state.schema = boot.schema;
  state.setup = boot.setup;
  state.jobs = boot.jobs;
  if (boot.resource_settings) state.resourceSettings = boot.resource_settings;
  else if (boot.jobs && boot.jobs.resource_settings) state.resourceSettings = boot.jobs.resource_settings;
  state.resDraft = {
    max_cores: effectiveMaxCores(),
    max_ram_gb: state.resourceSettings.max_ram_gb ?? state.resourceSettings.hw_ram_gb ?? "",
    default_multiprocessing: effectiveDefaultMp(),
  };
  state.profiles = boot.profiles || [];
  state.update = boot.update || null;
  state.benchmark = boot.benchmark || null;
  document.documentElement.lang = state.lang;
  initParamDefaults();

  if (state.setup.licence_accepted) {
    const [inputsRes, outputsRes, historyRes] = await Promise.all([
      api("/api/inputs").catch(() => ({ products: [], mask_candidates: [], masks: [], free_space_mb: 0 })),
      api("/api/outputs").catch(() => ({ files: [] })),
      api("/api/history").catch(() => ({ rows: [] })),
    ]);
    state.inputs = inputsRes;
    state.masks = inputsRes.masks || [];
    state.outputs = outputsRes.files || [];
    state.history = historyRes.rows || [];
    if (!state.selectedOutput && state.outputs.length) state.selectedOutput = state.outputs[0].name;
    restoreDraft();
    if (state.lastBatchId) {
      state.batchRows = state.history.filter((r) => r.batch_id === state.lastBatchId).reverse();
      if (!batchStillRunning()) state.chimePlayed.add(state.lastBatchId);
    }
  } else {
    const lic = await api("/api/licence").catch(() => ({ text: "" }));
    state.licenceText = lic.text || "";
  }
  syncPrevRunning();
}

export function syncPrevRunning() {
  const active = (state.jobs && state.jobs.active) || [];
  state.prevRunningIds = new Set(active.map((j) => j.run_id));
  state.prevAuxRunning = Boolean(state.setup && state.setup.aux_job && state.setup.aux_job.running);
}

export async function refreshInputs() {
  try {
    state.inputs = await api("/api/inputs");
    state.masks = state.inputs.masks || [];
    const valid = new Set(state.inputs.products.map((p) => p.name));
    state.f.selectedProducts = state.f.selectedProducts.filter((n) => valid.has(n));
    scheduleDraftSave();
  } catch (err) {
    toast("err", errText(err));
  }
  renderPage();
  renderNavBadges();
}

export async function refreshOutputs() {
  try {
    const res = await api("/api/outputs");
    state.outputs = res.files || [];
  } catch (_) {
    return;
  }
  if (!state.outputs.some((o) => o.name === state.selectedOutput)) {
    clearPreview();
    state.selectedOutput = state.outputs.length ? state.outputs[0].name : "";
    state.outputVars = [];
    if (state.selectedOutput && state.route.view === "results") loadOutputVars(state.selectedOutput);
  }
  renderNavBadges();
  if (state.route.view === "results" || state.route.view === "overview") renderPage();
}

export async function refreshHistory() {
  try {
    const res = await api("/api/history");
    state.history = res.rows || [];
  } catch (_) {
    return;
  }
  if (state.route.view === "activity" && state.route.tab === "history") renderHistoryRows();
}

export async function refreshUpdateStatus(force = false, notify = false) {
  if (state.updateChecking) return;
  state.updateChecking = true;
  if (force && state.route.view === "settings") renderPage();
  try {
    const res = await api(`/api/update${force ? "?force=1" : ""}`);
    state.update = res;
    if (res && res.update_available) state.updateDismissed = false;
    const verMount = document.getElementById("nav-version-mount");
    if (verMount) verMount.innerHTML = renderNavVersion();
    if (notify) {
      if (res.update_available) {
        toast("ok", t("ui.settings.upd_toast_avail", { v: `v${res.latest_version}` }));
      } else if (res.error) {
        toast("warn", t("ui.settings.upd_toast_err", { err: res.error }));
      } else {
        toast("ok", t("ui.settings.upd_toast_ok", { v: `v${res.current_version}` }));
      }
    }
  } catch (err) {
    if (notify) toast("err", errText(err));
  } finally {
    state.updateChecking = false;
    if (state.route.view === "overview" || state.route.view === "settings") renderPage();
  }
}

export async function refreshStatus() {
  try {
    state.setup = await api("/api/status");
  } catch (_) {
    return;
  }
  renderNavBadges();
  renderTelemetry();
  if (["overview", "setup", "run"].includes(state.route.view)) renderPage();
}

export async function loadOutputVars(filename) {
  const gen = ++state.outputVarsGen;
  if (!filename) {
    state.outputVars = [];
    return;
  }
  try {
    const res = await api(`/api/outputs/${encodeURIComponent(filename)}/vars`);
    if (gen !== state.outputVarsGen || state.selectedOutput !== filename) return;
    state.outputVars = res.vars || [];
  } catch (_) {
    if (gen !== state.outputVarsGen || state.selectedOutput !== filename) return;
    state.outputVars = [];
  }
  if (state.route.view === "results") renderPage();
}

export async function refreshStorage() {
  try {
    state.storage = await api("/api/storage/summary");
  } catch (_) {
    state.storage = null;
  }
  if (state.route.view === "setup") renderPage();
}

export function connectSSE() {
  const wanted = state.lastBatchId || "";
  if (state.sse && state.sseBatchId === wanted) return;
  if (state.sse) {
    state.sse.close();
    state.sse = null;
  }
  if (state.sseRetryTimer) {
    clearTimeout(state.sseRetryTimer);
    state.sseRetryTimer = null;
  }
  if (!state.setup || !state.setup.licence_accepted || state.shutdownDone) return;
  state.sseBatchId = wanted;
  const url = wanted ? `/api/jobs/stream?batch_id=${encodeURIComponent(wanted)}` : "/api/jobs/stream";
  const es = new EventSource(url);
  state.sse = es;
  es.onmessage = (evt) => {
    if (state.sseFailures >= 2) toast("ok", t("ui.err.reconnected"));
    state.sseFailures = 0;
    try {
      onStream(JSON.parse(evt.data));
    } catch (_) {}
  };
  es.onerror = () => {
    es.close();
    if (state.sse === es) state.sse = null;
    if (!state.sseRetryTimer && !state.shutdownDone) {
      state.sseFailures += 1;
      if (state.sseFailures === 2) toast("warn", t("ui.err.connection_lost"));
      state.sseRetryTimer = setTimeout(() => {
        state.sseRetryTimer = null;
        connectSSE();
      }, Math.min(30000, 2500 * 2 ** (state.sseFailures - 1)));
    }
  };
}

function onStream(msg) {
  if (msg.jobs) {
    const prev = state.prevRunningIds;
    const next = new Set((msg.jobs.active || []).map((j) => j.run_id));
    state.jobs = msg.jobs;
    const finishedAny = [...prev].some((id) => !next.has(id));
    state.prevRunningIds = next;
    if (msg.batch_rows !== undefined) {
      state.batchRows = msg.batch_rows || [];
      state.batchFailedCount = msg.batch_failed_count || 0;
    }
    if (finishedAny) {
      refreshOutputs();
      refreshHistory();
      refreshStatus();
    }
    for (const rid of [...state.openJobLogs]) {
      if (next.has(rid)) fetchJobLog(rid);
      else state.openJobLogs.delete(rid);
    }
    const cacheKeys = Object.keys(state.jobLogCache);
    if (cacheKeys.length > 30) {
      for (const k of cacheKeys) {
        if (!next.has(k) && (!state.modal || state.modal.runId !== k)) delete state.jobLogCache[k];
      }
    }
    maybeChime();
    renderNavBadges();
    renderTelemetry();
    renderJobsChip();
    renderLiveRegions();
  }
  if (msg.aux_job && state.setup) {
    const was = state.prevAuxRunning;
    const isRunning = Boolean(msg.aux_job.running);
    state.setup.aux_job = msg.aux_job;
    state.prevAuxRunning = isRunning;
    if (was && !isRunning) refreshStatus();
    else if (isRunning && state.route.view === "setup") renderAuxRegion();
  }
}

export async function fetchJobLog(runId) {
  const seq = (state.jobLogSeq[runId] || 0) + 1;
  state.jobLogSeq[runId] = seq;
  try {
    const res = await api(`/api/jobs/${encodeURIComponent(runId)}/log?tail=300`);
    if (state.jobLogSeq[runId] !== seq) return; // a newer request answers
    state.jobLogCache[runId] = res.log || "";
    const el = document.querySelector(`[data-job-log="${CSS.escape(runId)}"]`);
    if (el) {
      const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 30;
      el.textContent = state.jobLogCache[runId];
      if (atBottom) el.scrollTop = el.scrollHeight;
    }
  } catch (_) {}
}

export function batchStillRunning() {
  if (!state.lastBatchId) return false;
  const active = (state.jobs && state.jobs.active) || [];
  const queue = (state.jobs && state.jobs.queue) || [];
  return [...active, ...queue].some((j) => j.batch_id === state.lastBatchId);
}

function maybeChime() {
  if (!state.lastBatchId || !state.batchRows.length || batchStillRunning()) return;
  if (state.chimePlayed.has(state.lastBatchId)) return;
  state.chimePlayed.add(state.lastBatchId);
  const ok = state.batchRows.filter((r) => r.result === "ok").length;
  const fail = state.batchRows.length - ok;
  if (ok > 0) {
    try {
      new Audio("/api/chime.wav").play().catch(() => {});
    } catch (_) {}
  }
  toast(fail ? (ok ? "warn" : "err") : "ok", fail
    ? (ok ? t("done.partial", { ok, fail }) : t("done.failed", { n: fail }))
    : t("done.title", { n: ok }));
}
