(() => {
  "use strict";

  const PARAM_PREFIX = {
    atm_model: "atm_model.",
    water_model: "watermodel.",
    normalize: "normalize.",
    min_abs: "min_abs.",
    bbopt: "bbopt.",
    metrics: "metrics.",
    absorption: "absorption.",
    v4_dataset_preset: "v4_datasets.",
    partial: "partial.",
    dem: "dem.",
    outputs: "v5_mode.",
    outputs_tags: "v5_tag.",
    firstguess_method: "firstguess.",
  };

  const state = {
    lang: "en",
    languages: { en: "English", it: "Italiano" },
    strings: {},
    schema: null,
    setup: null,
    jobs: null,
    inputs: { products: [], mask_candidates: [], masks: [], free_space_mb: 0 },
    masks: [],
    maskUploadMessages: [],
    outputs: [],
    history: [],
    licenceText: "",
    licenceChecked: false,
    activeTab: "process",

    // Processing form state (preserved across lang switches & SSE updates)
    selectedProducts: [],
    execMode: "serial",
    maxWorkers: 2,
    balanceCores: true,
    sensor: "auto",
    api: "auto",
    fmt: "hdf4",
    resolution: "60",
    preset: "none",
    ancillary: "",
    landmask: "mask",
    gswThreshold: 50,
    gswAgg: 1,
    processLandExtra: false,
    landBitClearedByLandMode: false,
    cloudmaskEnabled: true,
    externalMaskPath: "",
    externalMaskVar: "",
    invertExternalMask: false,
    customMaskMode: "exclude",
    customMaskRegions: [],
    outputName: "",
    paramValues: {},
    dirtyParams: new Set(),
    advancedText: "",
    overrides: {}, // product -> { sensor, api, ancillary, landmask, output_name, custom_params }

    // Upload state
    uploadFiles: [],
    uploadProgress: null,
    uploadMessages: [],

    // Batch tracking & chime
    lastBatchId: null,
    batchRows: [],
    batchFailedCount: 0,
    chimePlayedBatches: new Set(),
    openJobLogs: new Set(),
    auxLogOpen: false,
    jobLogCache: {},
    prevRunningIds: new Set(),
    prevAuxRunning: false,

    // Validation & action feedback
    processErrors: [],
    processNotice: "",
    nasaTestResult: null,
    cdsTestResult: null,
    credNotice: null,
    copiedFolderKey: null,
    copiedFolderTimer: null,
    workdirModalOpen: false,
    workdirActiveRoot: "input",
    workdirDraft: { input_dir: "", output_dir: "" },
    workdirNotice: null,
    folderBrowser: {
      root: "input",
      sub: "",
      host_path: "",
      container_path: "",
      subdirs: [],
      loading: false,
      error: "",
    },
    newFolderName: "",

    // Quicklook state
    selectedOutput: "",
    outputVars: [],
    previewMode: "var", // "var" | "flags"
    selectedPreviewVar: "",
    selectedPreviewFlag: "",
    previewUrl: "",
    previewCaption: "",
    previewLoading: false,
    previewError: "",

    // Profiles & interactive preflight
    profiles: [],
    selectedProfile: "",
    profileNameDraft: "",
    profileNotice: null,
    preflightBusy: false,
    preflightResult: null,

    // History sort & filter
    historySortKey: "when",
    historySortAsc: false,
    historyFilter: "",
    historyNotice: null,

    // Storage maintenance
    storageSummary: null,
    cleanupTargets: { ancillary: false, gsw_cache: false, run_logs: false },
    cleanupBusy: false,
    cleanupNotice: null,

    // SSE handle
    sse: null,
    sseBatchId: null,
    sseRetryTimer: null,

    // Shutdown modal & state
    shutdownModalOpen: false,
    shutdownQuitDesktop: false,
    shutdownBusy: false,
    shutdownError: "",
    shutdownDone: false,

    // Sidebar collapse & view state
    sidebarCollapsed: (() => {
      try { return localStorage.getItem("polymer_sidebar_collapsed") === "1"; } catch (_) { return false; }
    })(),
    activeParamGroup: null,
    jobsDrawerOpen: true,
    uploaderOpen: false,
    overridesOpen: false,
    profilesOpen: false,
  };

  function clearStalePreflight() {
    if (!state.preflightResult) return;
    state.preflightResult = null;
    renderRunPanel();
  }

  function toggleSidebar(collapsed) {
    state.sidebarCollapsed = Boolean(collapsed);
    try {
      localStorage.setItem("polymer_sidebar_collapsed", state.sidebarCollapsed ? "1" : "0");
    } catch (_) {}
    const layout = document.querySelector(".layout");
    if (layout) layout.classList.toggle("sidebar-collapsed", state.sidebarCollapsed);
    renderSidebar();
  }

  // ------------------------------------------------------------------ i18n & escaping
  function t(key, vars) {
    const raw = (state.strings && state.strings[key]) || key;
    if (!vars) return raw;
    return raw.replace(/\{(\w+)(?::([^}]+))?\}/g, (_, k, fmt) => {
      if (vars[k] === undefined || vars[k] === null) return `{${k}}`;
      const v = vars[k];
      if (fmt) {
        const m = fmt.match(/^\.(\d+)f$/);
        if (m) {
          const num = Number(v);
          if (!Number.isNaN(num)) return num.toFixed(Number(m[1]));
        }
      }
      return String(v);
    });
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatInlineMd(escaped) {
    // Extract markdown links first, then bare https URLs
    const tokens = [];
    let s = escaped.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label, url) => {
      const idx = tokens.length;
      tokens.push(`<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`);
      return `\u0000LINK${idx}\u0000`;
    });
    s = s.replace(/(https?:\/\/[^\s<]+)/g, (url) => {
      const clean = url.replace(/[.,;!?)]+$/, "");
      const trail = url.slice(clean.length);
      const idx = tokens.length;
      tokens.push(`<a href="${clean}" target="_blank" rel="noopener noreferrer">${clean}</a>`);
      return `\u0000LINK${idx}\u0000${trail}`;
    });
    s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/(^|[^*])\*([^*]+)\*/g, "$1<em>$2</em>");
    s = s.replace(/\u0000LINK(\d+)\u0000/g, (_, idx) => tokens[Number(idx)]);
    return s;
  }

  function renderMarkdown(text) {
    const escaped = escapeHtml(text || "");
    const lines = escaped.split("\n");
    const html = [];
    let listType = null;
    let para = [];

    const flushPara = () => {
      if (para.length) {
        html.push(`<p>${para.map(formatInlineMd).join("<br>")}</p>`);
        para = [];
      }
    };
    const closeList = () => {
      if (listType) {
        html.push(listType === "ol" ? "</ol>" : "</ul>");
        listType = null;
      }
    };

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) {
        flushPara();
        closeList();
        continue;
      }
      const ol = trimmed.match(/^(\d+)\.\s+(.*)$/);
      const ul = trimmed.match(/^[-*]\s+(.*)$/);
      if (ol) {
        flushPara();
        if (listType !== "ol") {
          closeList();
          html.push("<ol>");
          listType = "ol";
        }
        html.push(`<li>${formatInlineMd(ol[2])}</li>`);
      } else if (ul) {
        flushPara();
        if (listType !== "ul") {
          closeList();
          html.push("<ul>");
          listType = "ul";
        }
        html.push(`<li>${formatInlineMd(ul[1])}</li>`);
      } else {
        closeList();
        para.push(trimmed);
      }
    }
    flushPara();
    closeList();
    return html.join("");
  }

  // ------------------------------------------------------------------ HTTP helpers
  async function apiJson(url, opts = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
      ...opts,
    });
    let data = null;
    try {
      data = await res.json();
    } catch (_) {
      data = null;
    }
    if (!res.ok) {
      const err = new Error((data && data.detail) || `HTTP ${res.status}`);
      err.status = res.status;
      err.detail = data && data.detail;
      throw err;
    }
    return data;
  }

  // ------------------------------------------------------------------ Schema helpers
  const PRESET_VALUES = {
    v3_5: {
      reinit_rw_neg: true,
      constraint_logfb: JSON.stringify([1e-3, 0.2258, 0.9233]),
      metrics: "polymer_3_5",
      Rprime_consistency: false,
      absorption: "bricaud95_aphy",
    },
    minabs2_OLCI: {
      min_abs: -2,
      bounds: JSON.stringify([[-2, 4], [-2, 3.5]]),
      bands_corr: JSON.stringify([443, 490, 510, 560, 620, 665, 754, 779, 865, 1020]),
      bands_oc: JSON.stringify([443, 490, 510, 560, 620, 665, 754, 779, 865, 1020]),
    },
    minabs2_MSI: {
      min_abs: -2,
      bounds: JSON.stringify([[-2, 4], [-2, 3.5]]),
      bands_corr: JSON.stringify([443, 490, 560, 665, 705, 740, 783, 865, 1610]),
      bands_oc: JSON.stringify([443, 490, 560, 665, 705, 740, 783, 865, 1610]),
      weights_corr: JSON.stringify([1, 1, 1, 1, 1, 1, 1, 1, 0.01]),
      weights_oc: JSON.stringify([1, 1, 1, 1, 1, 1, 1, 1, 0.01]),
    },
  };

  function applyPresetToForm(presetCode) {
    if (!state.schema || !state.schema.PARAM_GROUPS) return;
    // Reset non-dirty fields back to schema defaults first
    for (const grp of state.schema.PARAM_GROUPS) {
      for (const p of grp.params) {
        if (state.dirtyParams.has(p.name)) continue;
        if (p.type === "multiselect") {
          state.paramValues[p.name] = Array.isArray(p.default) ? [...p.default] : [];
        } else if (p.type === "json") {
          state.paramValues[p.name] = p.default ? JSON.stringify(p.default) : "";
        } else {
          state.paramValues[p.name] = p.default;
        }
      }
    }
    const vals = PRESET_VALUES[presetCode];
    if (vals) {
      for (const [k, v] of Object.entries(vals)) {
        if (!state.dirtyParams.has(k)) {
          state.paramValues[k] = v;
        }
      }
    }
    if (!state.dirtyParams.has("BITMASK_INVALID") && (state.landmask === "process" || state.processLandExtra)) {
      state.paramValues.BITMASK_INVALID = Number(state.paramValues.BITMASK_INVALID ?? 551) & ~1;
      state.landBitClearedByLandMode = true;
    }
  }

  function initParamDefaults() {
    if (!state.schema || !state.schema.PARAM_GROUPS) return;
    for (const grp of state.schema.PARAM_GROUPS) {
      for (const p of grp.params) {
        if (!(p.name in state.paramValues)) {
          if (p.type === "multiselect") {
            state.paramValues[p.name] = Array.isArray(p.default) ? [...p.default] : [];
          } else if (p.type === "json") {
            state.paramValues[p.name] = p.default ? JSON.stringify(p.default) : "";
          } else {
            state.paramValues[p.name] = p.default;
          }
        }
      }
    }
    const cpus = (state.jobs && state.jobs.resources && state.jobs.resources.cpu_count) || 2;
    if (state.maxWorkers < 2) state.maxWorkers = Math.min(2, Math.max(2, cpus));
  }

  function effectiveSensorForBatch() {
    if (state.sensor && state.sensor !== "auto") return state.sensor;
    const picked = state.inputs.products.filter((p) => state.selectedProducts.includes(p.name));
    const detected = new Set(picked.map((p) => p.detected_sensor).filter(Boolean));
    if (detected.size === 1) return [...detected][0];
    return "auto";
  }

  function hasAnySelectedSensor(target) {
    if (state.sensor === target) return true;
    const prodMap = new Map((state.inputs.products || []).map((p) => [p.name, p]));
    return state.selectedProducts.some((name) => {
      const ov = state.overrides[name] || {};
      const eff = ov.sensor || state.sensor;
      if (eff === target) return true;
      if (eff === "auto") {
        const p = prodMap.get(name);
        return Boolean(p && p.detected_sensor === target);
      }
      return false;
    });
  }

  function effectiveApiForBatch() {
    if (state.api === "v4" || state.api === "v5") return state.api;
    const v5Only = new Set((state.schema && state.schema.V5_ONLY_SENSORS) || []);
    const eff = effectiveSensorForBatch();
    if (v5Only.has(eff)) return "v5";
    const anyV5Only = state.sensor === "auto" && state.inputs.products.some(
      (p) => state.selectedProducts.includes(p.name) && v5Only.has(p.detected_sensor)
    );
    return anyV5Only ? "v5" : "v4";
  }

  function formatOptionLabel(paramName, opt) {
    const prefix = PARAM_PREFIX[paramName];
    if (!prefix) return String(opt);
    return t(`${prefix}${String(opt)}`);
  }

  function formatLandmaskOption(code) {
    if (code === "mask") return t("landmask.mask");
    if (code === "process") return t("landmask.process");
    if (code === "gsw") return t("landmask.gsw");
    return code;
  }

  function formatApiOption(code) {
    if (code === "auto") return t("api.auto");
    if (code === "v4") return t("api.v4");
    if (code === "v5") return t("api.v5");
    return code;
  }

  function formatFmtOption(code) {
    if (code === "hdf4") return t("fmt.hdf4");
    if (code === "netcdf4") return t("fmt.netcdf4");
    return code;
  }

  function formatPresetOption(code) {
    if (code === "none") return t("preset.none");
    if (code === "v3_5") return t("preset.v3_5");
    if (code === "minabs2_OLCI") return t("preset.minabs2_OLCI");
    if (code === "minabs2_MSI") return t("preset.minabs2_MSI");
    return code;
  }

  function formatAncillaryOption(code) {
    if (code === "NASA") return t("ancillary.NASA");
    if (code === "ERA5") return t("ancillary.ERA5");
    if (code === "none") return t("ancillary.none");
    if (code === "auto") return t("ancillary.auto");
    return code;
  }

  function formatPhase(phase) {
    if (phase === "reading") return t("run.phase_reading");
    if (phase === "meteo") return t("run.phase_meteo");
    if (phase === "starting") return t("run.phase_starting");
    if (phase === "processing") return t("run.phase_processing");
    return t("run.phase_download");
  }

  function formatDuration(sec) {
    const total = Math.max(0, Math.round(Number(sec) || 0));
    if (total < 60) return `${total}s`;
    if (total < 3600) {
      const m = Math.floor(total / 60);
      const s = total % 60;
      return `${m}m ${s}s`;
    }
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    return `${h}h ${m}m`;
  }

  function translateServerDetail(detail) {
    if (!detail) return "";
    const folderMap = {
      "folders.invalid.chars": t("folders.invalid.chars"),
      "folders.invalid.relative": t("folders.invalid.relative"),
      "folders.invalid.root": t("folders.invalid.root"),
      "folders.invalid.system": t("folders.invalid.system"),
      "folders.invalid.parent": t("folders.invalid.parent"),
    };
    if (folderMap[detail]) return folderMap[detail];
    if (detail === "config.cred_invalid_chars") return t("config.cred_invalid_chars");
    if (detail === "config.nasa_need_both") return t("config.nasa_need_both");
    if (detail === "config.cds_need_key") return t("config.cds_need_key");
    return detail;
  }

  // ------------------------------------------------------------------ Data fetching & SSE
  async function loadAllData() {
    const boot = await apiJson("/api/bootstrap");
    state.lang = boot.lang;
    state.languages = boot.languages;
    state.strings = boot.strings;
    state.schema = boot.schema;
    state.setup = boot.setup;
    state.jobs = boot.jobs;
    state.profiles = boot.profiles || [];
    document.documentElement.lang = state.lang;
    initParamDefaults();

    if (state.setup.licence_accepted) {
      const [inputsRes, outputsRes, historyRes] = await Promise.all([
        apiJson("/api/inputs").catch(() => ({ products: [], mask_candidates: [], masks: [], free_space_mb: 0 })),
        apiJson("/api/outputs").catch(() => ({ files: [] })),
        apiJson("/api/history").catch(() => ({ rows: [] })),
      ]);
      state.inputs = inputsRes;
      state.masks = inputsRes.masks || [];
      if (!state.masks.length) {
        const mRes = await apiJson("/api/masks").catch(() => ({ masks: [] }));
        state.masks = mRes.masks || [];
      }
      state.outputs = outputsRes.files || [];
      state.history = historyRes.rows || [];
      if (!state.selectedOutput && state.outputs.length) {
        state.selectedOutput = state.outputs[0].name;
      }
      if (state.setup.configured && state.selectedOutput) {
        loadOutputVars(state.selectedOutput);
      }
    } else {
      const lic = await apiJson("/api/licence").catch(() => ({ text: "" }));
      state.licenceText = lic.text || "";
    }
    syncPrevRunning();
  }

  function syncPrevRunning() {
    const active = (state.jobs && state.jobs.active) || [];
    state.prevRunningIds = new Set(active.map((j) => j.run_id));
    state.prevAuxRunning = Boolean(state.setup && state.setup.aux_job && state.setup.aux_job.running);
  }

  async function refreshInputs() {
    state.inputs = await apiJson("/api/inputs");
    state.masks = state.inputs.masks || [];
    const valid = new Set(state.inputs.products.map((p) => p.name));
    state.selectedProducts = state.selectedProducts.filter((n) => valid.has(n));
    render();
  }

  async function refreshOutputs() {
    const res = await apiJson("/api/outputs");
    const prevSelected = state.selectedOutput;
    state.outputs = res.files || [];
    if (state.outputs.length && !state.outputs.some((f) => f.name === state.selectedOutput)) {
      state.selectedOutput = state.outputs[0].name;
      if (prevSelected && prevSelected !== state.selectedOutput) {
        if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
        state.selectedPreviewVar = "";
        state.selectedPreviewFlag = "";
        state.previewUrl = "";
        state.previewCaption = "";
        state.previewError = "";
      }
      await loadOutputVars(state.selectedOutput);
    } else if (!state.outputs.length) {
      state.selectedOutput = "";
      state.outputVars = [];
      state.selectedPreviewVar = "";
      state.selectedPreviewFlag = "";
      if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
      state.previewUrl = "";
      state.previewCaption = "";
      state.previewError = "";
    }
    if (state.activeTab === "results") renderMainContent();
    const outBadge = document.getElementById("rail-outputs-count");
    if (outBadge) outBadge.textContent = String(state.outputs.length);
  }

  async function refreshHistory() {
    const res = await apiJson("/api/history");
    state.history = res.rows || [];
    if (state.activeTab === "history") renderMainContent();
  }

  async function refreshSetupStatus() {
    state.setup = await apiJson("/api/status");
    renderSidebarStatus();
    if (!state.setup.configured) {
      render();
    } else {
      renderAuxPanel();
    }
  }

  async function loadOutputVars(filename) {
    if (!filename) {
      state.outputVars = [];
      return;
    }
    try {
      const res = await apiJson(`/api/outputs/${encodeURIComponent(filename)}/vars`);
      state.outputVars = res.vars || [];
    } catch (_) {
      state.outputVars = [];
    }
    if (state.activeTab === "results") renderMainContent();
    const outBadge = document.getElementById("rail-outputs-count");
    if (outBadge) outBadge.textContent = String(state.outputs.length);
  }

  function connectSSE() {
    const wantedBatch = state.lastBatchId || "";
    if (state.sse && state.sseBatchId === wantedBatch) return;
    if (state.sse) {
      state.sse.close();
      state.sse = null;
    }
    if (state.sseRetryTimer) {
      clearTimeout(state.sseRetryTimer);
      state.sseRetryTimer = null;
    }
    if (!state.setup || !state.setup.licence_accepted) return;

    state.sseBatchId = wantedBatch;
    const url = wantedBatch
      ? `/api/jobs/stream?batch_id=${encodeURIComponent(wantedBatch)}`
      : "/api/jobs/stream";
    const es = new EventSource(url);
    state.sse = es;

    es.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        handleStreamUpdate(msg);
      } catch (_) {}
    };

    es.onerror = () => {
      es.close();
      if (state.sse === es) state.sse = null;
      if (!state.sseRetryTimer) {
        state.sseRetryTimer = setTimeout(() => {
          state.sseRetryTimer = null;
          connectSSE();
        }, 2500);
      }
    };
  }

  function handleStreamUpdate(msg) {
    if (msg.jobs) {
      const prevActive = state.prevRunningIds;
      const nextActive = new Set((msg.jobs.active || []).map((j) => j.run_id));
      state.jobs = msg.jobs;

      const finishedAny = [...prevActive].some((id) => !nextActive.has(id));
      state.prevRunningIds = nextActive;

      if (msg.batch_rows !== undefined) {
        state.batchRows = msg.batch_rows || [];
        state.batchFailedCount = msg.batch_failed_count || 0;
      }

      if (finishedAny) {
        refreshOutputs();
        refreshHistory();
        refreshSetupStatus();
      }

      // Refresh open job logs
      for (const rid of state.openJobLogs) {
        if (nextActive.has(rid)) {
          fetchJobLog(rid);
        }
      }

      updateBatchChime();
      renderSidebarResources();
      renderTopbarJobsPill();
      renderWorkflowStepper();
      renderJobsPanel();
      renderBatchBanner();
    }

    if (msg.aux_job && state.setup) {
      const wasRunning = state.prevAuxRunning;
      const isRunning = Boolean(msg.aux_job.running);
      state.setup.aux_job = msg.aux_job;
      state.prevAuxRunning = isRunning;

      if (wasRunning && !isRunning) {
        refreshSetupStatus();
      } else {
        renderAuxPanel();
      }
    }
  }

  async function fetchJobLog(runId) {
    try {
      const res = await apiJson(`/api/jobs/${encodeURIComponent(runId)}/log?tail=300`);
      state.jobLogCache[runId] = res.log || "";
      const el = document.querySelector(`[data-job-log="${CSS.escape(runId)}"]`);
      if (el) {
        const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 30;
        el.textContent = state.jobLogCache[runId];
        if (atBottom) el.scrollTop = el.scrollHeight;
      }
    } catch (_) {}
  }

  function updateBatchChime() {
    if (!state.lastBatchId || !state.batchRows.length) return;
    const active = (state.jobs && state.jobs.active) || [];
    const queue = (state.jobs && state.jobs.queue) || [];
    const stillInBatch = [...active, ...queue].some((j) => j.batch_id === state.lastBatchId);
    if (stillInBatch) return;
    if (state.chimePlayedBatches.has(state.lastBatchId)) return;

    const okCount = state.batchRows.filter((r) => r.result === "ok").length;
    state.chimePlayedBatches.add(state.lastBatchId);
    if (okCount > 0) {
      try {
        const audio = new Audio("/api/chime.wav");
        audio.play().catch(() => {});
      } catch (_) {}
    }
  }

  // ------------------------------------------------------------------ Actions
  async function changeLanguage(newLang) {
    if (!newLang || newLang === state.lang) return;
    const res = await apiJson("/api/lang", {
      method: "POST",
      body: JSON.stringify({ lang: newLang }),
    });
    state.lang = res.lang;
    state.strings = res.strings;
    document.documentElement.lang = state.lang;
    render();
  }

  async function acceptLicence() {
    await apiJson("/api/licence/accept", { method: "POST" });
    await loadAllData();
    render();
    connectSSE();
  }

  async function skipCredentials() {
    const res = await apiJson("/api/setup/skip-creds", { method: "POST" });
    state.setup = res.setup;
    render();
  }

  async function startAuxDownload() {
    const res = await apiJson("/api/auxdata/start", { method: "POST" });
    state.setup.aux_job = res.status;
    state.prevAuxRunning = Boolean(res.status.running);
    renderAuxPanel();
  }

  async function cancelAuxDownload() {
    const res = await apiJson("/api/auxdata/cancel", { method: "POST" });
    state.setup.aux_job = res.status;
    state.prevAuxRunning = false;
    await refreshSetupStatus();
  }

  async function clearAuxBanner() {
    const res = await apiJson("/api/auxdata/clear", { method: "POST" });
    state.setup.aux_job = res.status;
    renderAuxPanel();
  }

  // ------------------------------------------------------------------ Rendering: Shell & Sidebar
  function render() {
    const root = document.getElementById("app-root");
    if (state.shutdownDone) {
      root.innerHTML = renderShutdownScreen();
      const closeBtn = document.getElementById("shutdown-close-tab-btn");
      if (closeBtn) {
        closeBtn.addEventListener("click", () => {
          try { window.open("", "_self"); window.close(); } catch (_e) {}
        });
      }
      const modalMount = document.getElementById("modal-root");
      if (modalMount) modalMount.innerHTML = "";
      return;
    }
    if (!state.setup) return;

    if (!state.setup.licence_accepted) {
      root.innerHTML = renderLicenceGate();
      bindLicenceEvents();
      return;
    }

    root.innerHTML = `
      <div class="layout${state.sidebarCollapsed ? " sidebar-collapsed" : ""}">
        <aside class="sidebar" id="sidebar-mount"></aside>
        <main class="main-area" id="main-mount"></main>
      </div>
    `;
    renderSidebar();
    renderMainArea();
    renderModal();
  }

  function navIconSvg(id) {
    const attrs = 'width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"';
    if (id === "process") {
      return `<svg ${attrs}><polygon points="5 3 19 12 5 21 5 3"/></svg>`;
    }
    if (id === "results") {
      return `<svg ${attrs}><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>`;
    }
    if (id === "history") {
      return `<svg ${attrs}><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>`;
    }
    if (id === "config") {
      return `<svg ${attrs}><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>`;
    }
    return `<svg ${attrs}><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>`;
  }

  function renderSidebar() {
    const mount = document.getElementById("sidebar-mount");
    if (!mount) return;
    const langOpts = Object.entries(state.languages)
      .map(([code, label]) => `<option value="${escapeHtml(code)}"${code === state.lang ? " selected" : ""}>${escapeHtml(label)}</option>`)
      .join("");
    const configured = Boolean(state.setup && state.setup.configured);
    const navTabs = configured
      ? [
          { id: "process", key: "tab.process" },
          { id: "results", key: "tab.results", count: (state.outputs || []).length },
          { id: "history", key: "tab.history" },
          { id: "config", key: "tab.config" },
          { id: "guide", key: "tab.guide" },
        ]
      : [];

    mount.innerHTML = `
      <div class="sidebar-top">
        <div class="brand">
          <div class="rail-label">
            <div class="brand-wordmark">POLYMER</div>
            <p class="brand-caption">${escapeHtml(t("sidebar.version", { v: state.setup.version || "dev" }))}</p>
          </div>
          <button type="button" class="sidebar-toggle-btn" id="sidebar-collapse-btn"
            title="${escapeHtml(state.sidebarCollapsed ? t("sidebar.expand") : t("sidebar.collapse"))}"
            aria-label="${escapeHtml(state.sidebarCollapsed ? t("sidebar.expand") : t("sidebar.collapse"))}"
            aria-expanded="${!state.sidebarCollapsed}">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <rect x="3" y="3" width="18" height="18" rx="2"/><line x1="9" y1="3" x2="9" y2="21"/>
            </svg>
          </button>
        </div>

        ${navTabs.length ? `
          <nav class="rail-nav" role="tablist" aria-label="Polymer sections">
            ${navTabs.map((tb) => `
              <button type="button" role="tab" aria-selected="${state.activeTab === tb.id}"
                class="rail-item${state.activeTab === tb.id ? " active" : ""}"
                data-tab="${tb.id}" title="${escapeHtml(t(tb.key))}">
                <span class="rail-item-main">
                  ${navIconSvg(tb.id)}
                  <span class="rail-label">${escapeHtml(t(tb.key))}</span>
                </span>
                ${tb.id === "results" ? `<span class="rail-meta rail-count" id="rail-outputs-count">${tb.count}</span>` : ""}
              </button>
            `).join("")}
          </nav>
        ` : ""}

        <div class="sidebar-section" id="sidebar-status-mount"></div>
      </div>

      <div class="sidebar-bottom">
        <div class="rail-meta rail-lang-row">
          <label for="lang-select">${escapeHtml(t("sidebar.language"))}</label>
          <select id="lang-select">${langOpts}</select>
        </div>

        <a class="rail-item" href="/beta" title="${escapeHtml(t("beta.classic_link"))}" style="text-decoration:none;">
          <span class="rail-item-main">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <polyline points="17 1 21 5 17 9"/><path d="M3 11V9a4 4 0 0 1 4-4h14"/><polyline points="7 23 3 19 7 15"/><path d="M21 13v2a4 4 0 0 1-4 4H3"/>
            </svg>
            <span class="rail-label">${escapeHtml(t("beta.classic_link"))}</span>
          </span>
        </a>

        <button type="button" class="rail-item btn-quit-rail" id="quit-polymer-btn" title="${escapeHtml(t("shutdown.btn"))}">
          <span class="rail-item-main">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M18.36 6.64a9 9 0 1 1-12.73 0"/><line x1="12" y1="2" x2="12" y2="12"/>
            </svg>
            <span class="rail-label">${escapeHtml(t("shutdown.btn"))}</span>
          </span>
        </button>

        <div class="sidebar-footer">
          <div class="markdown-block">${renderMarkdown(t("app.fork_note"))}</div>
          <div class="markdown-block">${renderMarkdown(t("app.author"))}</div>
        </div>
      </div>
    `;

    document.getElementById("lang-select").addEventListener("change", (e) => {
      changeLanguage(e.target.value);
    });
    const collapseBtn = document.getElementById("sidebar-collapse-btn");
    if (collapseBtn) {
      collapseBtn.addEventListener("click", () => toggleSidebar(!state.sidebarCollapsed));
    }
    mount.querySelectorAll("[data-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activeTab = btn.dataset.tab;
        renderSidebar();
        renderMainArea();
        if (state.activeTab === "results") refreshOutputs();
        if (state.activeTab === "history") refreshHistory();
        if (state.activeTab === "config") refreshStorageSummary();
      });
    });
    document.getElementById("quit-polymer-btn").addEventListener("click", () => {
      state.shutdownModalOpen = true;
      state.shutdownBusy = false;
      state.shutdownError = "";
      renderModal();
    });
    renderSidebarStatus();
    renderSidebarResources();
  }

  function renderSidebarStatus() {
    const mount = document.getElementById("sidebar-status-mount");
    if (!mount || !state.setup) return;
    const s = state.setup;
    const c = s.credentials || {};
    const nasaText = c.earthdata
      ? `${t("status.earthdata")} (${c.earthdata_login || t("check.saved_short")})`
      : t("status.earthdata");
    const cdsText = c.cds
      ? `${t("status.cds")} (${t("check.saved_short")})`
      : t("status.cds");

    mount.innerHTML = `
      <h3>${escapeHtml(t("status.header"))}</h3>
      <ul class="check-list">
        <li class="check-item">
          <span class="sym ${s.modules_ok ? "sym-ok" : "sym-err"}">${s.modules_ok ? "✓" : "×"}</span>
          <span>${escapeHtml(t("status.modules"))}</span>
        </li>
        <li class="check-item">
          <span class="sym ${s.auxdata_ok ? "sym-ok" : "sym-err"}">${s.auxdata_ok ? "✓" : "×"}</span>
          <span>${escapeHtml(t("status.auxdata", { size: s.auxdata_size_mb || 0 }))}</span>
        </li>
        <li class="check-item">
          <span class="sym ${c.earthdata ? "sym-ok" : "sym-muted"}">${c.earthdata ? "✓" : "–"}</span>
          <span>${escapeHtml(nasaText)}</span>
        </li>
        <li class="check-item">
          <span class="sym ${c.cds ? "sym-ok" : "sym-muted"}">${c.cds ? "✓" : "–"}</span>
          <span>${escapeHtml(cdsText)}</span>
        </li>
      </ul>
      ${!s.auxdata_ok ? `<div class="banner banner-warn markdown-block" style="margin-top:10px;margin-bottom:0;font-size:12px;">${renderMarkdown(t("status.need_auxdata"))}</div>` : ""}
    `;
  }

  function renderSidebarResources() {
    const mount = document.getElementById("sidebar-resources-mount");
    if (!mount || !state.setup) return;
    const res = (state.jobs && state.jobs.resources) || {};
    const cpus = res.cpu_count || 1;
    const availGb = res.mem_available_mb != null ? (res.mem_available_mb / 1024).toFixed(1) : "–";
    const totalGb = res.mem_total_mb != null ? (res.mem_total_mb / 1024).toFixed(1) : "–";
    const freeMb = state.setup.free_space_mb || 0;
    const freeGb = (freeMb / 1024).toFixed(1);

    mount.innerHTML = `<span class="topbar-telemetry">${escapeHtml(String(cpus))} CPU · RAM ${escapeHtml(String(availGb))}/${escapeHtml(String(totalGb))} GB · ${escapeHtml(t("sidebar.disk"))} ${escapeHtml(freeGb)} GB</span>`;
  }

  function renderTopbarJobsPill() {
    const mount = document.getElementById("topbar-jobs-pill-mount");
    if (!mount || !state.jobs) return;
    const active = state.jobs.active || [];
    const queue = state.jobs.queue || [];
    const total = active.length + queue.length;
    if (!total) {
      mount.innerHTML = "";
      return;
    }
    const bp = state.jobs.batch_progress || {};
    const pct = Math.round(Math.min(100, Math.max(0, Number(bp.overall_pct) || 0)));
    const label = queue.length
      ? t("topbar.jobs_active_queued", { n: active.length, q: queue.length, pct })
      : t("topbar.jobs_active", { n: active.length, pct });
    const expanded = state.activeTab === "process" && state.jobsDrawerOpen;
    mount.innerHTML = `
      <button type="button" class="topbar-jobs-pill active" id="topbar-jobs-toggle-btn" aria-expanded="${expanded}">
        <span class="status-dot" aria-hidden="true"></span>
        <span>${escapeHtml(label)}</span>
      </button>
    `;
    document.getElementById("topbar-jobs-toggle-btn").addEventListener("click", () => {
      if (state.activeTab !== "process") {
        state.activeTab = "process";
        state.jobsDrawerOpen = true;
        renderSidebar();
        renderMainArea();
      } else {
        state.jobsDrawerOpen = !state.jobsDrawerOpen;
        renderJobsPanel();
      }
      if (state.jobsDrawerOpen) {
        const jp = document.getElementById("jobs-panel-mount");
        if (jp) jp.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    });
  }

  // ------------------------------------------------------------------ Licence Gate
  function renderLicenceGate() {
    const langOpts = Object.entries(state.languages)
      .map(([code, label]) => `<option value="${escapeHtml(code)}"${code === state.lang ? " selected" : ""}>${escapeHtml(label)}</option>`)
      .join("");

    return `
      <div class="gate-wrap">
        <div class="gate-top">
          <div class="brand">
            <div>
              <div class="brand-wordmark">POLYMER</div>
              <p class="brand-caption">${escapeHtml(t("app.caption"))}</p>
            </div>
          </div>
          <div style="width:150px;">
            <select id="gate-lang-select" aria-label="${escapeHtml(t("sidebar.language"))}">${langOpts}</select>
          </div>
        </div>

        <div class="banner banner-warn markdown-block">${renderMarkdown(t("licence.warning"))}</div>

        <div class="card">
          <h2 class="card-title" style="margin-bottom:8px;">${escapeHtml(t("licence.steps_header"))}</h2>
          <div class="markdown-block">${renderMarkdown(t("licence.steps_body"))}</div>
        </div>

        <div class="card">
          <h2 class="card-title" style="margin-bottom:8px;">${escapeHtml(t("licence.title"))}</h2>
          <pre class="licence-box">${escapeHtml(state.licenceText)}</pre>
          <label class="check-row" style="margin-bottom:14px;">
            <input type="checkbox" id="licence-agree" ${state.licenceChecked ? "checked" : ""}>
            <span>${escapeHtml(t("licence.checkbox"))}</span>
          </label>
          <button type="button" class="btn btn-primary btn-lg" id="licence-continue" ${state.licenceChecked ? "" : "disabled"}>
            ${escapeHtml(t("licence.continue"))}
          </button>
        </div>

        <div class="markdown-block" style="font-size:12px;color:var(--text-muted);text-align:center;">${renderMarkdown(t("app.footer"))}</div>
      </div>
    `;
  }

  function bindLicenceEvents() {
    const langSel = document.getElementById("gate-lang-select");
    if (langSel) {
      langSel.addEventListener("change", (e) => changeLanguage(e.target.value));
    }
    const cb = document.getElementById("licence-agree");
    const btn = document.getElementById("licence-continue");
    if (cb && btn) {
      cb.addEventListener("change", () => {
        state.licenceChecked = cb.checked;
        btn.disabled = !cb.checked;
      });
      btn.addEventListener("click", () => {
        btn.disabled = true;
        acceptLicence().catch(() => {
          btn.disabled = false;
        });
      });
    }
  }

  // ------------------------------------------------------------------ Main Area (First-Run vs 5-Tab)
  function renderSidebarExpandBar() {
    return "";
  }

  function bindSidebarExpandBar() {}

  function renderMainArea() {
    const main = document.getElementById("main-mount");
    if (!main || !state.setup) return;

    if (!state.setup.configured) {
      const s = state.setup;
      const hasCreds = Boolean(s.credentials && (s.credentials.earthdata || s.credentials.cds));
      main.innerHTML = `
        <header class="topbar">
          <div class="topbar-left">
            <h1 class="topbar-title">${escapeHtml(t("firstrun.title"))}</h1>
          </div>
          <div class="topbar-right">
            <div id="sidebar-resources-mount"></div>
          </div>
        </header>
        <div class="workspace-content first-run">
          <div class="card card-accent">
            <h2 class="card-title" style="font-size:16px;margin-bottom:8px;">${escapeHtml(t("firstrun.title"))}</h2>
            <div class="markdown-block" style="margin-bottom:14px;">${renderMarkdown(t("firstrun.intro"))}</div>
            <ul class="check-list">
              <li class="check-item">
                <span class="sym ${s.modules_ok ? "sym-ok" : "sym-err"}">${s.modules_ok ? "✓" : "×"}</span>
                <span>${escapeHtml(t("status.modules"))}</span>
              </li>
              <li class="check-item">
                <span class="sym ${s.auxdata_ok ? "sym-ok" : "sym-warn"}">${s.auxdata_ok ? "✓" : "–"}</span>
                <span>${escapeHtml(t("check.auxdata"))}</span>
              </li>
              <li class="check-item">
                <span class="sym ${hasCreds ? "sym-ok" : "sym-muted"}">${hasCreds ? "✓" : "–"}</span>
                <span>${escapeHtml(t("check.creds"))}</span>
              </li>
            </ul>
          </div>
          <div id="aux-panel-mount"></div>
          <div id="creds-panel-mount"></div>
          <div id="workdirs-panel-mount"></div>
          ${s.modules_ok && s.auxdata_ok ? `
            <div class="card" style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
              <span style="font-size:12.5px;color:var(--text-muted);max-width:650px;">${escapeHtml(t("firstrun.skip_creds_note"))}</span>
              <button type="button" class="btn btn-subtle" id="skip-creds-btn">${escapeHtml(t("firstrun.skip_creds"))}</button>
            </div>
          ` : ""}
        </div>
      `;
      renderSidebarResources();
      renderAuxPanel();
      renderCredsPanel();
      renderWorkdirsPanel();
      const skipBtn = document.getElementById("skip-creds-btn");
      if (skipBtn) skipBtn.addEventListener("click", skipCredentials);
      return;
    }

    const titleMap = {
      config: "tab.config",
      process: "tab.process",
      results: "tab.results",
      history: "tab.history",
      guide: "tab.guide",
    };
    const showBottomBar = state.activeTab === "process" && state.setup.modules_ok && state.setup.auxdata_ok;

    main.innerHTML = `
      <header class="topbar">
        <div class="topbar-left">
          <h1 class="topbar-title">${escapeHtml(t(titleMap[state.activeTab] || "tab.process"))}</h1>
          <span class="topbar-sep" aria-hidden="true">|</span>
          <div id="workflow-stepper-mount"></div>
        </div>
        <div class="topbar-right">
          <div id="sidebar-resources-mount"></div>
          <div id="topbar-jobs-pill-mount"></div>
        </div>
      </header>
      <div class="workspace-content" id="tab-content-mount"></div>
      ${showBottomBar ? `<div class="run-bar-sticky" id="run-panel-mount"></div>` : ""}
    `;
    renderSidebarResources();
    renderTopbarJobsPill();
    renderWorkflowStepper();
    renderMainContent();
  }

  function renderWorkflowStepper() {
    const mount = document.getElementById("workflow-stepper-mount");
    if (!mount || !state.setup || !state.setup.configured) {
      if (mount) mount.innerHTML = "";
      return;
    }
    const activeCount = (state.jobs && state.jobs.active ? state.jobs.active.length : 0);
    const queuedCount = (state.jobs && state.jobs.queue ? state.jobs.queue.length : 0);
    const hasOps = activeCount + queuedCount > 0;
    const step1Active = state.activeTab === "config";
    const step2Active = state.activeTab === "process" && !hasOps;
    const step3Active = state.activeTab === "results" || (state.activeTab === "process" && hasOps);

    mount.innerHTML = `
      <div class="workflow-stepper" role="navigation" aria-label="Workflow">
        <button type="button" class="stepper-step done${step1Active ? " active" : ""}" id="step-nav-1">
          <span class="stepper-step-main">
            <span class="stepper-num">✓</span>
            <span class="stepper-label">${escapeHtml(t("workflow.phase1"))}</span>
          </span>
        </button>
        <span class="stepper-divider" aria-hidden="true">/</span>
        <button type="button" class="stepper-step${step3Active ? " done" : ""}${step2Active ? " active" : ""}" id="step-nav-2">
          <span class="stepper-step-main">
            <span class="stepper-num">${step3Active ? "✓" : "2."}</span>
            <span class="stepper-label">${escapeHtml(t("workflow.phase2"))}</span>
          </span>
        </button>
        <span class="stepper-divider" aria-hidden="true">/</span>
        <button type="button" class="stepper-step${step3Active ? " active" : ""}" id="step-nav-3">
          <span class="stepper-step-main">
            <span class="stepper-num">3.</span>
            <span class="stepper-label">${escapeHtml(t("workflow.phase3"))}</span>
          </span>
          ${activeCount > 0 ? `<span class="badge badge-ok">${activeCount}</span>` : ""}
        </button>
      </div>
    `;

    document.getElementById("step-nav-1").addEventListener("click", () => {
      state.activeTab = "config";
      renderSidebar();
      renderMainArea();
      refreshStorageSummary();
    });
    document.getElementById("step-nav-2").addEventListener("click", () => {
      state.activeTab = "process";
      renderSidebar();
      renderMainArea();
      const target = document.getElementById("phase2-section");
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    document.getElementById("step-nav-3").addEventListener("click", () => {
      const a = (state.jobs && state.jobs.active ? state.jobs.active.length : 0);
      const q = (state.jobs && state.jobs.queue ? state.jobs.queue.length : 0);
      if (a + q > 0) {
        state.activeTab = "process";
        state.jobsDrawerOpen = true;
        renderSidebar();
        renderMainArea();
        const target = document.getElementById("phase3-section");
        if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
      } else {
        state.activeTab = "results";
        renderSidebar();
        renderMainArea();
        refreshOutputs();
      }
    });
  }

  function renderMainContent() {
    const mount = document.getElementById("tab-content-mount");
    if (!mount) return;
    if (state.activeTab === "process") renderProcessingTab(mount);
    else if (state.activeTab === "results") renderResultsTab(mount);
    else if (state.activeTab === "config") renderSetupTab(mount);
    else if (state.activeTab === "history") renderHistoryTab(mount);
    else if (state.activeTab === "guide") renderGuideTab(mount);
  }

  // ------------------------------------------------------------------ Setup panels (Auxdata, Creds, Workdirs)
  function renderAuxPanel() {
    const mount = document.getElementById("aux-panel-mount");
    if (!mount || !state.setup) return;
    const s = state.setup;
    const aux = s.aux_job || {};
    const running = Boolean(aux.running);
    const lowDisk = (s.free_space_mb || 0) < 1500 && !s.auxdata_ok;

    let statusBanner = "";
    if (running) {
      statusBanner = `
        <div class="banner banner-info">
          <div style="margin-bottom:8px;">${escapeHtml(t("config.aux_running", { s: aux.elapsed_s || 0 }))}</div>
          <div class="progress-track"><div class="progress-fill indeterminate"></div></div>
        </div>
      `;
    } else if (aux.rc === 0) {
      statusBanner = `
        <div class="banner banner-ok" style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
          <span>${escapeHtml(t("config.aux_ok"))}</span>
          <button type="button" class="btn btn-sm" id="aux-dismiss-btn">${escapeHtml(t("config.aux_dismiss"))}</button>
        </div>
      `;
    } else if (aux.rc === 130 || aux.error === "cancelled") {
      statusBanner = `
        <div class="banner banner-warn" style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
          <span>${escapeHtml(t("config.aux_cancelled"))}</span>
          <button type="button" class="btn btn-sm" id="aux-dismiss-btn">${escapeHtml(t("config.aux_dismiss"))}</button>
        </div>
      `;
    } else if (aux.rc != null && aux.rc !== 0) {
      const dnsHint = aux.error === "dns"
        ? `<div class="banner banner-warn markdown-block">${renderMarkdown(t("config.aux_dns"))}</div>`
        : "";
      const lockHint = (aux.tail || "").includes("Timeout on Lockfile")
        ? `<div class="banner banner-info">${escapeHtml(t("config.aux_retry_hint"))}</div>`
        : "";
      statusBanner = `
        <div class="banner banner-err" style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
          <span>${escapeHtml(t("config.aux_fail", { rc: aux.rc }))}</span>
          <div class="btn-row">
            <button type="button" class="btn btn-sm btn-primary" id="aux-retry-btn">${escapeHtml(t("config.aux_retry"))}</button>
            <button type="button" class="btn btn-sm" id="aux-dismiss-btn">${escapeHtml(t("config.aux_dismiss"))}</button>
          </div>
        </div>
        ${dnsHint}
        ${lockHint}
      `;
    }

    const logBlock = aux.tail
      ? `<details class="panel" id="aux-log-details" style="margin-top:12px;margin-bottom:0;" ${running || state.auxLogOpen ? "open" : ""}>
          <summary>${escapeHtml(t("config.aux_log"))}</summary>
          <div class="panel-body"><pre class="log-box">${escapeHtml(aux.tail)}</pre></div>
        </details>`
      : "";

    mount.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${escapeHtml(t("phase.1_1"))}</h3>
          ${s.auxdata_ok
            ? `<span class="badge badge-ok">✓ ${escapeHtml(t("config.aux_present", { size: s.auxdata_size_mb || 0 }))}</span>`
            : `<span class="badge badge-warn">– ${escapeHtml(t("sidebar.freespace", { mb: s.free_space_mb || 0 }))}</span>`
          }
        </div>
        <div class="markdown-block" style="margin-bottom:8px;">${renderMarkdown(t("config.aux_text"))}</div>
        <div class="markdown-block section-sub">${renderMarkdown(t("config.aux_always_required"))}</div>
        ${lowDisk ? `<div class="banner banner-warn markdown-block">${renderMarkdown(t("config.low_disk", { mb: s.free_space_mb || 0 }))}</div>` : ""}
        ${statusBanner}
        <div class="btn-row">
          ${running
            ? `<button type="button" class="btn btn-danger" id="aux-cancel-btn">${escapeHtml(t("config.aux_cancel"))}</button>`
            : `<button type="button" class="btn btn-primary" id="aux-start-btn">${escapeHtml(t("config.aux_button"))}</button>`
          }
        </div>
        ${logBlock}
      </div>
    `;

    const auxDet = document.getElementById("aux-log-details");
    if (auxDet) {
      auxDet.addEventListener("toggle", () => {
        state.auxLogOpen = auxDet.open;
      });
    }

    const startBtn = document.getElementById("aux-start-btn");
    const retryBtn = document.getElementById("aux-retry-btn");
    const cancelBtn = document.getElementById("aux-cancel-btn");
    const dismissBtn = document.getElementById("aux-dismiss-btn");
    if (startBtn) startBtn.addEventListener("click", startAuxDownload);
    if (retryBtn) retryBtn.addEventListener("click", startAuxDownload);
    if (cancelBtn) cancelBtn.addEventListener("click", cancelAuxDownload);
    if (dismissBtn) dismissBtn.addEventListener("click", clearAuxBanner);
  }

  function renderCredResult(res) {
    if (!res) return "";
    if (res.verdict === "ok") return `<div class="banner banner-ok" style="margin-top:10px;margin-bottom:0;">✓ ${escapeHtml(t("config.cred_test_ok"))}</div>`;
    if (res.verdict === "bad") return `<div class="banner banner-err" style="margin-top:10px;margin-bottom:0;">× ${escapeHtml(t("config.cred_test_bad", { msg: res.message || "" }))}</div>`;
    return `<div class="banner banner-warn" style="margin-top:10px;margin-bottom:0;">${escapeHtml(t("config.cred_test_skip", { msg: res.message || "" }))}</div>`;
  }

  function renderCredsPanel() {
    const mount = document.getElementById("creds-panel-mount");
    if (!mount || !state.setup) return;
    const c = state.setup.credentials || {};
    const noticeHtml = state.credNotice
      ? `<div class="banner banner-${state.credNotice.kind}" style="margin-bottom:12px;">${escapeHtml(state.credNotice.text)}</div>`
      : "";

    mount.innerHTML = `
      <div class="card">
        <h3 class="card-title" style="margin-bottom:8px;">${escapeHtml(t("phase.1_2"))}</h3>
        <div class="markdown-block" style="margin-bottom:6px;">${renderMarkdown(t("config.cred_text"))}</div>
        <div class="markdown-block section-sub">${renderMarkdown(t("config.cred_persist"))}</div>
        ${noticeHtml}

        <div class="form-grid">
          <div class="card" style="margin-bottom:0;background:var(--surface-alt);">
            <div class="card-header" style="margin-bottom:8px;">
              <strong>${escapeHtml(t("status.earthdata"))}</strong>
              ${c.earthdata
                ? `<span class="badge badge-ok">✓ ${escapeHtml(t("config.saved_as", { who: c.earthdata_login || t("check.saved_short") }))}</span>`
                : `<span class="badge badge-muted">${escapeHtml(t("config.not_saved"))}</span>`
              }
            </div>
            <div class="field" style="margin-bottom:10px;">
              <label for="nasa-user">${escapeHtml(t("config.nasa_user"))}</label>
              <input type="text" id="nasa-user" autocomplete="username" value="${escapeHtml(c.earthdata_login || "")}">
            </div>
            <div class="field" style="margin-bottom:10px;">
              <label for="nasa-pass">${escapeHtml(t("config.nasa_pass"))}</label>
              <input type="password" id="nasa-pass" autocomplete="current-password" value="">
            </div>
            <div class="field-help markdown-block" style="margin-bottom:12px;">${renderMarkdown(t("config.nasa_hint"))}</div>
            <div class="btn-row">
              <button type="button" class="btn btn-primary btn-sm" id="nasa-save-btn">${escapeHtml(t("config.nasa_save"))}</button>
              <button type="button" class="btn btn-sm" id="nasa-test-btn">${escapeHtml(t("config.cred_test"))}</button>
              ${c.earthdata ? `<button type="button" class="btn btn-danger btn-sm" id="nasa-del-btn">${escapeHtml(t("config.remove"))}</button>` : ""}
            </div>
            ${renderCredResult(state.nasaTestResult)}
          </div>

          <div class="card" style="margin-bottom:0;background:var(--surface-alt);">
            <div class="card-header" style="margin-bottom:8px;">
              <strong>${escapeHtml(t("status.cds"))}</strong>
              ${c.cds
                ? `<span class="badge badge-ok">✓ ${escapeHtml(t("config.saved_as", { who: t("check.saved_short") }))}</span>`
                : `<span class="badge badge-muted">${escapeHtml(t("config.not_saved"))}</span>`
              }
            </div>
            <div class="field" style="margin-bottom:10px;">
              <label for="cds-key">${escapeHtml(t("config.cds_key"))}</label>
              <input type="password" id="cds-key" autocomplete="off" value="" placeholder="${c.cds ? escapeHtml(t("config.cds_key_keep")) : ""}">
              <span class="field-help">${escapeHtml(t("config.cds_key_help"))}</span>
            </div>
            <div class="field-help markdown-block" style="margin-bottom:12px;">${renderMarkdown(t("config.cds_hint"))}</div>
            <div class="btn-row">
              <button type="button" class="btn btn-primary btn-sm" id="cds-save-btn">${escapeHtml(t("config.cds_save"))}</button>
              <button type="button" class="btn btn-sm" id="cds-test-btn">${escapeHtml(t("config.cred_test"))}</button>
              ${c.cds ? `<button type="button" class="btn btn-danger btn-sm" id="cds-del-btn">${escapeHtml(t("config.remove"))}</button>` : ""}
            </div>
            ${renderCredResult(state.cdsTestResult)}
          </div>
        </div>
      </div>
    `;

    document.getElementById("nasa-save-btn").addEventListener("click", async () => {
      const login = document.getElementById("nasa-user").value;
      const password = document.getElementById("nasa-pass").value;
      state.nasaTestResult = null;
      try {
        const res = await apiJson("/api/credentials/nasa", {
          method: "POST",
          body: JSON.stringify({ login, password }),
        });
        state.setup = res.setup;
        state.credNotice = { kind: "ok", text: t("config.nasa_saved") };
        render();
      } catch (err) {
        state.credNotice = { kind: "err", text: translateServerDetail(err.detail || err.message) };
        renderCredsPanel();
      }
    });

    document.getElementById("nasa-test-btn").addEventListener("click", async () => {
      const login = document.getElementById("nasa-user").value;
      const password = document.getElementById("nasa-pass").value;
      try {
        state.nasaTestResult = await apiJson("/api/credentials/nasa/test", {
          method: "POST",
          body: JSON.stringify({ login, password }),
        });
      } catch (err) {
        state.credNotice = { kind: "err", text: translateServerDetail(err.detail || err.message) };
      }
      renderCredsPanel();
    });

    const nasaDel = document.getElementById("nasa-del-btn");
    if (nasaDel) {
      nasaDel.addEventListener("click", async () => {
        const res = await apiJson("/api/credentials/nasa", { method: "DELETE" });
        state.setup = res.setup;
        state.nasaTestResult = null;
        state.credNotice = { kind: "ok", text: t("config.nasa_removed") };
        render();
      });
    }

    document.getElementById("cds-save-btn").addEventListener("click", async () => {
      const key = document.getElementById("cds-key").value;
      state.cdsTestResult = null;
      try {
        const res = await apiJson("/api/credentials/cds", {
          method: "POST",
          body: JSON.stringify({ key }),
        });
        state.setup = res.setup;
        state.credNotice = { kind: "ok", text: t("config.cds_saved") };
        render();
      } catch (err) {
        state.credNotice = { kind: "err", text: translateServerDetail(err.detail || err.message) };
        renderCredsPanel();
      }
    });

    document.getElementById("cds-test-btn").addEventListener("click", async () => {
      const key = document.getElementById("cds-key").value;
      try {
        state.cdsTestResult = await apiJson("/api/credentials/cds/test", {
          method: "POST",
          body: JSON.stringify({ key }),
        });
      } catch (err) {
        state.credNotice = { kind: "err", text: translateServerDetail(err.detail || err.message) };
      }
      renderCredsPanel();
    });

    const cdsDel = document.getElementById("cds-del-btn");
    if (cdsDel) {
      cdsDel.addEventListener("click", async () => {
        const res = await apiJson("/api/credentials/cds", { method: "DELETE" });
        state.setup = res.setup;
        state.cdsTestResult = null;
        state.credNotice = { kind: "ok", text: t("config.cds_removed") };
        render();
      });
    }
  }

  function openFolderPickerModal(root) {
    const wd = (state.setup && state.setup.workdirs) || {};
    state.workdirDraft = {
      input_dir: wd.input || "",
      output_dir: wd.output || "",
    };
    state.workdirActiveRoot = root === "output" ? "output" : "input";
    state.workdirNotice = null;
    state.newFolderName = "";
    state.workdirModalOpen = true;
    renderModal();
    loadFolderBrowser(state.workdirActiveRoot, "");
  }

  async function loadFolderBrowser(root, sub) {
    state.folderBrowser = {
      ...state.folderBrowser,
      root,
      sub: sub || "",
      loading: true,
      error: "",
    };
    renderModal();
    try {
      const qs = `?root=${encodeURIComponent(root)}&sub=${encodeURIComponent(sub || "")}`;
      const res = await apiJson(`/api/folders/browse${qs}`);
      state.folderBrowser = {
        root: res.root || root,
        sub: res.sub || "",
        host_path: res.host_path || "",
        container_path: res.container_path || "",
        subdirs: res.subdirs || [],
        loading: false,
        error: "",
      };
    } catch (err) {
      state.folderBrowser = {
        ...state.folderBrowser,
        loading: false,
        error: translateServerDetail(err.detail || err.message),
      };
    }
    renderModal();
  }

  function renderWorkdirsPanel() {
    const mount = document.getElementById("workdirs-panel-mount");
    if (!mount || !state.setup) return;
    const wd = state.setup.workdirs || {};
    const hasHost = Boolean(wd.input || wd.output || wd.config);
    const inputPath = wd.input || "/data/input";
    const outputPath = wd.output || "/data/output";
    const configPath = wd.config || "/data/config";
    const showVal = (v, fallback) => v
      ? `<code>${escapeHtml(v)}</code>`
      : `<code>${escapeHtml(fallback)}</code> <span class="badge badge-muted">${escapeHtml(t("folders.in_container"))}</span>`;

    const copyBtn = (key, pathVal) => {
      const copied = state.copiedFolderKey === key;
      return `<button type="button" class="btn btn-sm" data-copy-key="${key}" data-copy-path="${escapeHtml(pathVal)}">${copied ? `✓ ${escapeHtml(t("folders.copied"))}` : escapeHtml(t("folders.copy"))}</button>`;
    };

    mount.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${escapeHtml(t("phase.1_3"))}</h3>
        </div>
        <p class="section-sub">${escapeHtml(t("folders.open_hint"))}</p>
        ${wd.custom ? `<div class="banner banner-info">${escapeHtml(t("folders.custom_active"))}</div>` : ""}
        ${state.workdirNotice ? `<div class="banner banner-${state.workdirNotice.kind}">${escapeHtml(state.workdirNotice.text)}</div>` : ""}
        <div>
          <div class="workdir-row">
            <strong>${escapeHtml(t("folders.input"))}</strong>
            <div class="workdir-path">${showVal(wd.input, "/data/input")}</div>
            <div class="workdir-actions">
              ${copyBtn("input", inputPath)}
              <button type="button" class="btn btn-primary btn-sm" id="select-input-folder-btn">${escapeHtml(t("folders.select_input"))}</button>
            </div>
          </div>
          <div class="workdir-row">
            <strong>${escapeHtml(t("folders.output"))}</strong>
            <div class="workdir-path">${showVal(wd.output, "/data/output")}</div>
            <div class="workdir-actions">
              ${copyBtn("output", outputPath)}
              <button type="button" class="btn btn-primary btn-sm" id="select-output-folder-btn">${escapeHtml(t("folders.select_output"))}</button>
            </div>
          </div>
          <div class="workdir-row">
            <strong>${escapeHtml(t("folders.config"))}</strong>
            <div class="workdir-path">${showVal(wd.config, "/data/config")}</div>
            <div class="workdir-actions">
              ${copyBtn("config", configPath)}
            </div>
          </div>
        </div>
        ${!hasHost ? `<div class="markdown-block section-sub" style="margin-top:10px;">${renderMarkdown(t("folders.container_note"))}</div>` : ""}
      </div>
    `;

    mount.querySelectorAll("[data-copy-key]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const key = btn.dataset.copyKey;
        const val = btn.dataset.copyPath;
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(val);
          }
          state.copiedFolderKey = key;
          if (state.copiedFolderTimer) clearTimeout(state.copiedFolderTimer);
          renderWorkdirsPanel();
          state.copiedFolderTimer = setTimeout(() => {
            state.copiedFolderKey = null;
            renderWorkdirsPanel();
          }, 1800);
        } catch (_) {}
      });
    });

    document.getElementById("select-input-folder-btn").addEventListener("click", () => {
      openFolderPickerModal("input");
    });
    document.getElementById("select-output-folder-btn").addEventListener("click", () => {
      openFolderPickerModal("output");
    });
  }

  function renderShutdownScreen() {
    const descKey = state.shutdownQuitDesktop ? "shutdown.done_desc_desktop" : "shutdown.done_desc";
    return `
      <div class="shutdown-screen">
        <div class="card card-accent shutdown-card">
          <div class="shutdown-icon" aria-hidden="true">⏻</div>
          <h2>${escapeHtml(t("shutdown.done_title"))}</h2>
          <p>${escapeHtml(t(descKey))}</p>
          <button type="button" class="btn btn-primary" id="shutdown-close-tab-btn">${escapeHtml(t("shutdown.close_tab"))}</button>
        </div>
      </div>
    `;
  }

  function renderShutdownModal(mount) {
    const counts = (state.jobs && state.jobs.counts) || {};
    const activeJobs = (counts.running || 0) + (counts.queued || 0);

    mount.innerHTML = `
      <div class="modal-backdrop" id="shutdown-backdrop">
        <div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="shutdown-modal-title">
          <h3 id="shutdown-modal-title">${escapeHtml(t("shutdown.title"))}</h3>
          <p class="section-sub">${escapeHtml(t("shutdown.desc"))}</p>
          ${activeJobs > 0 ? `<div class="banner banner-warn">${escapeHtml(t("shutdown.active_jobs_warn", { n: activeJobs }))}</div>` : ""}
          ${state.shutdownError ? `<div class="banner banner-err">${escapeHtml(state.shutdownError)}</div>` : ""}
          <label class="shutdown-check-box">
            <input type="checkbox" id="shutdown-quit-desktop"${state.shutdownQuitDesktop ? " checked" : ""}${state.shutdownBusy ? " disabled" : ""}>
            <div>
              <div class="shutdown-check-title">${escapeHtml(t("shutdown.ask_docker_desktop"))}</div>
              <div class="shutdown-check-hint">${escapeHtml(t("shutdown.ask_docker_desktop_hint"))}</div>
            </div>
          </label>
          <div class="modal-actions">
            <button type="button" class="btn" id="shutdown-cancel-btn"${state.shutdownBusy ? " disabled" : ""}>${escapeHtml(t("shutdown.cancel"))}</button>
            <button type="button" class="btn btn-danger" id="shutdown-confirm-btn"${state.shutdownBusy ? " disabled" : ""}>${escapeHtml(state.shutdownBusy ? t("shutdown.working") : t("shutdown.confirm"))}</button>
          </div>
        </div>
      </div>
    `;

    document.getElementById("shutdown-backdrop").addEventListener("click", (e) => {
      if (e.target.id === "shutdown-backdrop" && !state.shutdownBusy) {
        state.shutdownModalOpen = false;
        renderModal();
      }
    });
    document.getElementById("shutdown-cancel-btn").addEventListener("click", () => {
      if (state.shutdownBusy) return;
      state.shutdownModalOpen = false;
      renderModal();
    });
    document.getElementById("shutdown-quit-desktop").addEventListener("change", (e) => {
      state.shutdownQuitDesktop = Boolean(e.target.checked);
    });
    document.getElementById("shutdown-confirm-btn").addEventListener("click", async () => {
      if (state.shutdownBusy) return;
      state.shutdownBusy = true;
      state.shutdownError = "";
      renderModal();

      if (state.sse) {
        try { state.sse.close(); } catch (_e) {}
        state.sse = null;
      }
      if (state.sseRetryTimer) {
        clearTimeout(state.sseRetryTimer);
        state.sseRetryTimer = null;
      }

      try {
        await apiJson("/api/shutdown", {
          method: "POST",
          body: JSON.stringify({ quit_docker_desktop: state.shutdownQuitDesktop }),
        });
        state.shutdownModalOpen = false;
        state.shutdownBusy = false;
        state.shutdownDone = true;
        render();
        try {
          window.open("", "_self");
          window.close();
        } catch (_e) {}
      } catch (err) {
        state.shutdownBusy = false;
        state.shutdownError = t("shutdown.error", { err: err.detail || err.message || String(err) });
        renderModal();
      }
    });
  }

  function renderModal() {
    const mount = document.getElementById("modal-root");
    if (!mount) return;
    if (state.shutdownModalOpen) {
      renderShutdownModal(mount);
      return;
    }
    if (!state.workdirModalOpen) {
      mount.innerHTML = "";
      return;
    }

    const fb = state.folderBrowser || {};
    const activeRoot = state.workdirActiveRoot === "output" ? "output" : "input";
    const activeLabel = activeRoot === "input" ? t("folders.input") : t("folders.output");
    const displayPath = fb.host_path || fb.container_path || (activeRoot === "input" ? "/data/input" : "/data/output");
    const canGoUp = Boolean(fb.sub);

    mount.innerHTML = `
      <div class="modal-backdrop" id="workdir-backdrop">
        <div class="modal-card modal-wide" role="dialog" aria-modal="true">
          <h3>${escapeHtml(t("folders.change_title"))}</h3>
          <div class="markdown-block section-sub">${renderMarkdown(t("folders.change_hint"))}</div>
          <div class="banner banner-info" style="font-size:12.5px;margin-bottom:12px;">${escapeHtml(t("folders.mac_finder_tip"))}</div>
          ${state.workdirNotice && state.workdirNotice.kind === "err"
            ? `<div class="banner banner-err">${escapeHtml(state.workdirNotice.text)}</div>` : ""}

          <div class="field" style="margin-bottom:12px;">
            <label for="wd-input">${escapeHtml(t("folders.input"))}</label>
            <div class="input-with-btn">
              <input type="text" id="wd-input" value="${escapeHtml(state.workdirDraft.input_dir)}" placeholder="/path/to/input">
              <button type="button" class="btn btn-sm" id="wd-paste-input">${escapeHtml(t("folders.paste"))}</button>
              <button type="button" class="btn btn-sm${activeRoot === "input" ? " btn-primary" : ""}" id="wd-browse-input">${escapeHtml(t("folders.browse_sub"))}</button>
            </div>
          </div>

          <div class="field" style="margin-bottom:14px;">
            <label for="wd-output">${escapeHtml(t("folders.output"))}</label>
            <div class="input-with-btn">
              <input type="text" id="wd-output" value="${escapeHtml(state.workdirDraft.output_dir)}" placeholder="/path/to/output">
              <button type="button" class="btn btn-sm" id="wd-paste-output">${escapeHtml(t("folders.paste"))}</button>
              <button type="button" class="btn btn-sm${activeRoot === "output" ? " btn-primary" : ""}" id="wd-browse-output">${escapeHtml(t("folders.browse_sub"))}</button>
            </div>
          </div>

          <div class="folder-browser">
            <div class="folder-browser-head">
              <strong style="font-size:13px;color:var(--primary-dark);">${escapeHtml(t("folders.browse_sub"))} — ${escapeHtml(activeLabel)}</strong>
              <div class="btn-row">
                ${canGoUp ? `<button type="button" class="btn btn-sm" id="wd-up-btn">${escapeHtml(t("folders.up_dir"))}</button>` : ""}
                <button type="button" class="btn btn-primary btn-sm" id="wd-use-this-btn" ${fb.host_path ? "" : "disabled"}>${escapeHtml(t("folders.use_this"))}</button>
              </div>
            </div>
            <div class="folder-browser-path">${escapeHtml(displayPath)}</div>
            ${fb.error ? `<div class="banner banner-err" style="margin-bottom:8px;">${escapeHtml(fb.error)}</div>` : ""}
            <div class="folder-browser-list">
              ${fb.loading
                ? `<div style="padding:10px;font-size:12.5px;color:var(--text-muted);">...</div>`
                : (fb.subdirs && fb.subdirs.length
                    ? fb.subdirs.map((subName) => `
                        <button type="button" class="folder-browser-item" data-browse-sub="${escapeHtml(subName)}">
                          <span>${escapeHtml(subName)}</span>
                          <span style="color:var(--text-muted);">→</span>
                        </button>
                      `).join("")
                    : `<div style="padding:10px;font-size:12.5px;color:var(--text-muted);">${escapeHtml(t("folders.no_subfolders"))}</div>`)
              }
            </div>
            <div class="folder-create-row">
              <input type="text" id="wd-new-folder-name" value="${escapeHtml(state.newFolderName)}" placeholder="${escapeHtml(t("folders.new_folder_ph"))}">
              <button type="button" class="btn btn-sm" id="wd-create-folder-btn">${escapeHtml(t("folders.create_folder"))}</button>
            </div>
          </div>

          <div class="btn-row" style="justify-content:space-between;">
            <button type="button" class="btn btn-subtle btn-sm" id="wd-reset-btn">${escapeHtml(t("folders.reset"))}</button>
            <div class="btn-row">
              <button type="button" class="btn btn-sm" id="wd-cancel-btn">${escapeHtml(t("config.aux_dismiss"))}</button>
              <button type="button" class="btn btn-primary btn-sm" id="wd-save-btn">${escapeHtml(t("folders.save"))}</button>
            </div>
          </div>
        </div>
      </div>
    `;

    const syncDraftInputs = () => {
      const inpEl = document.getElementById("wd-input");
      const outEl = document.getElementById("wd-output");
      if (inpEl) state.workdirDraft.input_dir = inpEl.value;
      if (outEl) state.workdirDraft.output_dir = outEl.value;
    };

    document.getElementById("wd-input").addEventListener("input", syncDraftInputs);
    document.getElementById("wd-output").addEventListener("input", syncDraftInputs);

    const pasteInto = async (fieldKey, inputId) => {
      syncDraftInputs();
      const targetEl = document.getElementById(inputId);
      try {
        if (navigator.clipboard && navigator.clipboard.readText) {
          const txt = await navigator.clipboard.readText();
          if (txt && txt.trim()) {
            state.workdirDraft[fieldKey] = txt.trim();
            if (targetEl) targetEl.value = state.workdirDraft[fieldKey];
            return;
          }
        }
      } catch (_) {}
      if (targetEl) targetEl.focus();
    };

    document.getElementById("wd-paste-input").addEventListener("click", () => pasteInto("input_dir", "wd-input"));
    document.getElementById("wd-paste-output").addEventListener("click", () => pasteInto("output_dir", "wd-output"));

    document.getElementById("wd-browse-input").addEventListener("click", () => {
      syncDraftInputs();
      state.workdirActiveRoot = "input";
      loadFolderBrowser("input", "");
    });
    document.getElementById("wd-browse-output").addEventListener("click", () => {
      syncDraftInputs();
      state.workdirActiveRoot = "output";
      loadFolderBrowser("output", "");
    });

    const upBtn = document.getElementById("wd-up-btn");
    if (upBtn) {
      upBtn.addEventListener("click", () => {
        syncDraftInputs();
        const parts = String(fb.sub || "").split("/").filter(Boolean);
        parts.pop();
        loadFolderBrowser(activeRoot, parts.join("/"));
      });
    }

    document.getElementById("wd-use-this-btn").addEventListener("click", () => {
      syncDraftInputs();
      const chosen = fb.host_path || "";
      if (chosen) {
        if (activeRoot === "input") state.workdirDraft.input_dir = chosen;
        else state.workdirDraft.output_dir = chosen;
      }
      renderModal();
    });

    mount.querySelectorAll("[data-browse-sub]").forEach((btn) => {
      btn.addEventListener("click", () => {
        syncDraftInputs();
        const subName = btn.dataset.browseSub;
        const nextSub = fb.sub ? `${fb.sub}/${subName}` : subName;
        loadFolderBrowser(activeRoot, nextSub);
      });
    });

    const newFolderInp = document.getElementById("wd-new-folder-name");
    newFolderInp.addEventListener("input", () => {
      state.newFolderName = newFolderInp.value;
    });
    document.getElementById("wd-create-folder-btn").addEventListener("click", async () => {
      syncDraftInputs();
      const name = (newFolderInp.value || "").trim();
      if (!name) return;
      try {
        const res = await apiJson("/api/folders/create", {
          method: "POST",
          body: JSON.stringify({ root: activeRoot, sub: fb.sub || "", name }),
        });
        state.newFolderName = "";
        state.folderBrowser = {
          root: res.root || activeRoot,
          sub: res.sub || "",
          host_path: res.host_path || "",
          container_path: res.container_path || "",
          subdirs: res.subdirs || [],
          loading: false,
          error: "",
        };
        renderModal();
      } catch (err) {
        state.folderBrowser = {
          ...state.folderBrowser,
          error: translateServerDetail(err.detail || err.message),
        };
        renderModal();
      }
    });

    document.getElementById("workdir-backdrop").addEventListener("click", (e) => {
      if (e.target.id === "workdir-backdrop") {
        state.workdirModalOpen = false;
        renderModal();
      }
    });
    document.getElementById("wd-cancel-btn").addEventListener("click", () => {
      state.workdirModalOpen = false;
      renderModal();
    });
    document.getElementById("wd-save-btn").addEventListener("click", async () => {
      syncDraftInputs();
      try {
        const res = await apiJson("/api/workdirs", {
          method: "POST",
          body: JSON.stringify(state.workdirDraft),
        });
        state.setup.workdirs = res.workdirs;
        state.workdirModalOpen = false;
        state.workdirNotice = { kind: "ok", text: t("folders.saved_restart") };
        renderModal();
        renderWorkdirsPanel();
      } catch (err) {
        state.workdirNotice = { kind: "err", text: translateServerDetail(err.detail || err.message) };
        renderModal();
      }
    });
    document.getElementById("wd-reset-btn").addEventListener("click", async () => {
      const res = await apiJson("/api/workdirs", { method: "DELETE" });
      state.setup.workdirs = res.workdirs;
      state.workdirModalOpen = false;
      state.workdirNotice = { kind: "ok", text: t("folders.reset_done") };
      renderModal();
      renderWorkdirsPanel();
    });
  }

  // ------------------------------------------------------------------ Processing Tab
  function renderProcessingTab(mount) {
    if (!state.setup.modules_ok || !state.setup.auxdata_ok) {
      mount.innerHTML = `<div class="banner banner-warn markdown-block">${renderMarkdown(t("process.incomplete"))}</div>`;
      return;
    }

    mount.innerHTML = `
      <div id="phase3-section">
        <div id="jobs-panel-mount"></div>
        <div id="batch-banner-mount"></div>
      </div>
      <div id="phase2-section">
        <div id="profiles-bar-mount"></div>
        <div class="card">
          <div id="products-mount"></div>
          <div id="uploader-mount" style="margin-top:10px;"></div>
        </div>
        <div class="proc-split-grid">
          <div>
            <div id="exec-mode-mount"></div>
            <div id="core-opts-mount"></div>
            <div id="masks-manager-mount"></div>
          </div>
          <div>
            <div id="crop-group-mount"></div>
            <div id="param-groups-mount"></div>
            <div id="overrides-mount"></div>
          </div>
        </div>
      </div>
    `;

    renderJobsPanel();
    renderBatchBanner();
    renderProfilesBar();
    renderProductSelector();
    renderUploader();
    renderExecutionModeBar();
    renderCoreOptions();
    renderMasksManager();
    renderCropGroup();
    renderParamGroups();
    renderOverridesPanel();
    renderRunPanel();
  }

  function renderJobsPanel() {
    renderWorkflowStepper();
    renderTopbarJobsPill();
    const mount = document.getElementById("jobs-panel-mount");
    if (!mount || !state.jobs) return;
    const active = state.jobs.active || [];
    const queue = state.jobs.queue || [];

    if ((!active.length && !queue.length) || !state.jobsDrawerOpen) {
      mount.innerHTML = "";
      return;
    }

    // Preserve live-workers input focus if editing
    const focused = document.activeElement && document.activeElement.id === "live-workers-input";
    const focusedVal = focused ? document.activeElement.value : null;

    const cpus = (state.jobs.resources && state.jobs.resources.cpu_count) || 4;
    const maxWorkersLimit = Math.max(4, cpus);
    const bp = state.jobs.batch_progress || {
      total_tasks: active.length + queue.length,
      completed_tasks: 0,
      active_tasks: active.length,
      queued_tasks: queue.length,
      overall_pct: 0,
      batch_eta_s: null,
    };
    const overallPct = Math.min(100, Math.max(0, Number(bp.overall_pct) || 0));
    const overallPctLabel = `${Math.round(overallPct)}%`;
    const totalEtaText = bp.batch_eta_s != null
      ? t("batch.eta_total", { t: formatDuration(bp.batch_eta_s) })
      : t("batch.eta_calculating");

    const activeHtml = active.length
      ? `
        <div class="phase-subblock">
          <h3 class="phase-subtitle">${escapeHtml(t("phase.3_2"))} <span class="badge badge-ok">${active.length}</span></h3>
          ${active.map((job) => {
            const hasPct = job.progress_pct !== null && job.progress_pct !== undefined;
            const pctVal = hasPct ? Math.min(100, Math.max(0, Number(job.progress_pct) || 0)) : 0;
            const pctText = hasPct ? `${Math.round(pctVal)}%` : "";
            const hasTotal = job.blocks_total != null && job.blocks_total > 0;
            const blocksLabel = hasTotal
              ? t("run.blocks", { d: job.blocks_done || 0, n: job.blocks_total })
              : t("run.blocks_nototal", { d: job.blocks_done || 0 });
            const taskEtaText = job.eta_s != null
              ? t(job.eta_estimated ? "run.eta_task_est" : "run.eta_task", { t: formatDuration(job.eta_s) })
              : t("batch.eta_calculating");
            const isOpen = state.openJobLogs.has(job.run_id);
            const logText = state.jobLogCache[job.run_id] || "";

            return `
              <div class="job-card">
                <div class="job-top">
                  <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    <span class="badge badge-ok">${escapeHtml(t("exec.status_running"))}</span>
                    <span class="job-name">${escapeHtml(job.input_name || job.input)}</span>
                    <span class="badge">${escapeHtml(job.sensor || "auto")} · ${escapeHtml(job.api || "auto")}</span>
                  </div>
                  <button type="button" class="btn btn-danger btn-sm" data-cancel-run="${escapeHtml(job.run_id)}">
                    ${escapeHtml(t("exec.cancel_one"))}
                  </button>
                </div>
                <div class="job-meta">
                  <span>${escapeHtml(t("run.batch_pos", { i: job.index || 1, n: job.total_in_batch || 1, q: queue.length }))}</span>
                  <span>${escapeHtml(formatPhase(job.phase || "reading"))}</span>
                  <span>${escapeHtml(blocksLabel)}</span>
                  <span>${escapeHtml(t("run.elapsed_fmt", { t: formatDuration(job.elapsed_s || 0) }))}</span>
                  <span class="eta-pill">${escapeHtml(taskEtaText)}</span>
                </div>
                <div class="progress-bar-row">
                  <div class="progress-track">
                    <div class="progress-fill${hasPct ? "" : " indeterminate"}" style="${hasPct ? `width:${pctVal}%` : ""}"></div>
                  </div>
                  ${hasPct ? `<span class="progress-pct-label">${escapeHtml(pctText)}</span>` : ""}
                </div>
                <details class="panel" style="margin-top:10px;margin-bottom:0;" data-log-toggle="${escapeHtml(job.run_id)}" ${isOpen ? "open" : ""}>
                  <summary style="padding:7px 11px;font-size:12.5px;">${escapeHtml(t("run.log"))}</summary>
                  <div class="panel-body" style="padding:8px 11px;">
                    <pre class="log-box" data-job-log="${escapeHtml(job.run_id)}">${escapeHtml(logText)}</pre>
                  </div>
                </details>
              </div>
            `;
          }).join("")}
        </div>
      `
      : "";

    const queueHtml = queue.length
      ? `
        <div class="phase-subblock">
          <h3 class="phase-subtitle">${escapeHtml(t("phase.3_3"))} <span class="badge badge-muted">${queue.length}</span></h3>
          ${queue.map((q) => `
            <div class="queue-row">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <span class="badge badge-muted">${escapeHtml(t("exec.status_queued"))}</span>
                <span class="mono" style="font-size:12.5px;">${escapeHtml(q.input_name || q.input)}</span>
                <span class="badge">${escapeHtml(q.sensor || "auto")} · ${escapeHtml(q.api || "auto")}</span>
              </div>
              <button type="button" class="btn btn-sm" data-cancel-run="${escapeHtml(q.run_id)}">
                ${escapeHtml(t("exec.remove_queued"))}
              </button>
            </div>
          `).join("")}
        </div>
      `
      : "";

    mount.innerHTML = `
      <div class="card card-accent">
        <div class="card-header">
          <div>
            <h2 class="card-title">${escapeHtml(t("run.title"))}</h2>
            <span class="section-sub" style="margin:0;">
              ${escapeHtml(t("exec.active_title", { n: active.length }))} · ${escapeHtml(t("exec.queue_title", { n: queue.length }))}
            </span>
          </div>
          <div class="btn-row">
            <label for="live-workers-input" style="font-size:12.5px;font-weight:600;">${escapeHtml(t("exec.live_workers"))}</label>
            <input type="number" id="live-workers-input" min="1" max="${maxWorkersLimit}" style="width:70px;"
              value="${escapeHtml(focusedVal !== null ? focusedVal : state.jobs.max_workers)}">
            <button type="button" class="btn btn-danger btn-sm" id="cancel-all-jobs-btn">${escapeHtml(t("exec.cancel_all"))}</button>
          </div>
        </div>

        <div class="batch-progress-box">
          <div class="progress-header-row">
            <h3 class="phase-subtitle" style="margin:0;">${escapeHtml(t("phase.3_1"))}</h3>
            <span class="eta-pill">${escapeHtml(totalEtaText)}</span>
          </div>
          <div style="margin-bottom:8px;">
            <span class="badge">${escapeHtml(t("batch.progress_counts", {
              done: bp.completed_tasks ?? 0,
              total: bp.total_tasks ?? 0,
              active: bp.active_tasks ?? active.length,
              queued: bp.queued_tasks ?? queue.length,
            }))}</span>
          </div>
          <div class="progress-bar-row">
            <div class="progress-track">
              <div class="progress-fill" style="width:${overallPct}%"></div>
            </div>
            <span class="progress-pct-label">${escapeHtml(overallPctLabel)}</span>
          </div>
        </div>

        ${activeHtml}
        ${queueHtml}
        <div style="margin-top:10px;font-size:12.5px;color:var(--text-muted);">
          ${escapeHtml(t("exec.enqueue_more"))}
        </div>
      </div>
    `;

    if (focused) {
      const inp = document.getElementById("live-workers-input");
      if (inp) inp.focus();
    }

    const lwInp = document.getElementById("live-workers-input");
    if (lwInp) {
      lwInp.addEventListener("change", async () => {
        const val = Math.max(1, Math.min(32, parseInt(lwInp.value, 10) || 1));
        const res = await apiJson("/api/jobs/settings", {
          method: "POST",
          body: JSON.stringify({ max_workers: val }),
        });
        state.jobs = res.state;
        renderJobsPanel();
      });
    }

    document.getElementById("cancel-all-jobs-btn").addEventListener("click", async () => {
      const res = await apiJson("/api/jobs/cancel", {
        method: "POST",
        body: JSON.stringify({}),
      });
      state.jobs = res.state;
      renderJobsPanel();
      refreshOutputs();
      refreshHistory();
    });

    mount.querySelectorAll("[data-cancel-run]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const res = await apiJson("/api/jobs/cancel", {
          method: "POST",
          body: JSON.stringify({ run_id: btn.dataset.cancelRun }),
        });
        state.jobs = res.state;
        renderJobsPanel();
        refreshOutputs();
        refreshHistory();
      });
    });

    mount.querySelectorAll("[data-log-toggle]").forEach((det) => {
      det.addEventListener("toggle", () => {
        const rid = det.dataset.logToggle;
        if (det.open) {
          state.openJobLogs.add(rid);
          fetchJobLog(rid);
        } else {
          state.openJobLogs.delete(rid);
        }
      });
    });
  }

  function renderBatchBanner() {
    const mount = document.getElementById("batch-banner-mount");
    if (!mount) return;
    if (!state.lastBatchId || !state.batchRows.length) {
      mount.innerHTML = "";
      return;
    }
    const active = (state.jobs && state.jobs.active) || [];
    const queue = (state.jobs && state.jobs.queue) || [];
    if ([...active, ...queue].some((j) => j.batch_id === state.lastBatchId)) {
      mount.innerHTML = "";
      return;
    }

    const rows = state.batchRows;
    const okRows = rows.filter((r) => r.result === "ok");
    const failRows = rows.filter((r) => r.result !== "ok");
    const kind = failRows.length === 0 ? "ok" : okRows.length === 0 ? "err" : "warn";

    let headline = t("done.title", { n: okRows.length });
    if (okRows.length > 0 && failRows.length > 0) headline = t("done.partial", { ok: okRows.length, fail: failRows.length });
    else if (okRows.length === 0) headline = t("done.failed", { n: failRows.length });

    const outLinks = okRows
      .filter((r) => r.output)
      .map((r) => {
        const base = String(r.output).split("/").pop();
        return `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:6px 0;border-bottom:1px solid rgba(0,0,0,0.06);">
            <span class="mono" style="font-size:12.5px;">${escapeHtml(t("done.file", { name: base }))}</span>
            <a class="btn btn-sm" href="/api/outputs/${encodeURIComponent(base)}/download" download>${escapeHtml(t("done.download"))}</a>
          </div>
        `;
      }).join("");

    const failList = failRows.map((r) => {
      const inName = String(r.input || "").split("/").pop();
      return `
        <div style="padding:6px 0;border-bottom:1px solid rgba(0,0,0,0.06);">
          <strong class="mono">${escapeHtml(inName)}</strong>: ${escapeHtml(r.error || r.result)}
        </div>
      `;
    }).join("");

    mount.innerHTML = `
      <div class="banner banner-${kind}">
        <div class="card-header" style="margin-bottom:6px;">
          <div>
            <strong>${escapeHtml(t("batch.title"))}</strong> — ${escapeHtml(headline)}
            <span style="margin-left:6px;font-size:12.5px;">(${escapeHtml(t("batch.summary", { ok: okRows.length, fail: failRows.length, n: rows.length }))})</span>
          </div>
          <div class="btn-row">
            ${okRows.length > 0 ? `<button type="button" class="btn btn-sm" id="batch-open-results">${escapeHtml(t("done.results_tab"))}</button>` : ""}
            ${state.batchFailedCount > 0 ? `<button type="button" class="btn btn-primary btn-sm" id="batch-rerun-failed">${escapeHtml(t("batch.rerun_failed", { n: state.batchFailedCount }))}</button>` : ""}
            <button type="button" class="btn btn-sm" id="batch-dismiss">${escapeHtml(t("batch.dismiss"))}</button>
          </div>
        </div>
        ${outLinks}
        ${failList}
      </div>
    `;

    const resBtn = document.getElementById("batch-open-results");
    if (resBtn) {
      resBtn.addEventListener("click", () => {
        state.activeTab = "results";
        renderSidebar();
        renderMainArea();
        refreshOutputs();
      });
    }
    const rerunBtn = document.getElementById("batch-rerun-failed");
    if (rerunBtn) {
      rerunBtn.addEventListener("click", async () => {
        const res = await apiJson(`/api/jobs/rerun-failed/${encodeURIComponent(state.lastBatchId)}`, {
          method: "POST",
        });
        state.lastBatchId = res.batch_id;
        state.batchRows = [];
        state.batchFailedCount = 0;
        state.jobs = res.state;
        syncPrevRunning();
        connectSSE();
        renderJobsPanel();
        renderBatchBanner();
      });
    }
    document.getElementById("batch-dismiss").addEventListener("click", () => {
      state.lastBatchId = null;
      state.batchRows = [];
      state.batchFailedCount = 0;
      connectSSE();
      renderBatchBanner();
    });
  }

  function renderUploader() {
    const mount = document.getElementById("uploader-mount");
    if (!mount) return;

    const msgs = state.uploadMessages.length
      ? `<div class="banner banner-info" style="margin-top:10px;margin-bottom:0;">
          ${state.uploadMessages.map((m) => `<div class="mono" style="font-size:12px;">${escapeHtml(m)}</div>`).join("")}
        </div>`
      : "";

    const prog = state.uploadProgress !== null
      ? `<div style="margin-top:10px;">
          <div class="progress-track"><div class="progress-fill" style="width:${state.uploadProgress}%"></div></div>
          <div style="font-size:12px;color:var(--text-muted);margin-top:4px;">${state.uploadProgress}%</div>
        </div>`
      : "";

    mount.innerHTML = `
      <details class="panel" id="uploader-details" ${state.uploaderOpen || state.uploadFiles.length || state.uploadMessages.length || state.uploadProgress !== null ? "open" : ""}>
        <summary>${escapeHtml(t("upload.header"))}</summary>
        <div class="panel-body">
          <div class="dropzone" id="upload-dropzone">
            <input type="file" id="upload-file-input" multiple>
            <div style="margin-bottom:8px;">${escapeHtml(t("upload.label"))}</div>
            <div class="btn-row" style="justify-content:center;">
              <button type="button" class="btn btn-sm" id="upload-pick-btn">${escapeHtml(t("upload.header"))}</button>
              <button type="button" class="btn btn-primary btn-sm" id="upload-save-btn" ${state.uploadFiles.length ? "" : "disabled"}>
                ${escapeHtml(t("upload.save"))}${state.uploadFiles.length ? ` (${state.uploadFiles.length})` : ""}
              </button>
            </div>
            ${state.uploadFiles.length ? `<div class="mono" style="font-size:12px;margin-top:8px;color:var(--text-muted);">${state.uploadFiles.map((f) => escapeHtml(f.name)).join(", ")}</div>` : ""}
          </div>
          ${prog}
          ${msgs}
        </div>
      </details>
    `;

    const dz = document.getElementById("upload-dropzone");
    const inp = document.getElementById("upload-file-input");
    const pickBtn = document.getElementById("upload-pick-btn");
    const saveBtn = document.getElementById("upload-save-btn");
    const det = document.getElementById("uploader-details");
    if (det) {
      det.addEventListener("toggle", () => { state.uploaderOpen = det.open; });
    }

    pickBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      inp.click();
    });
    dz.addEventListener("click", () => inp.click());
    dz.addEventListener("dragover", (e) => {
      e.preventDefault();
      dz.classList.add("dragover");
    });
    dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
    dz.addEventListener("drop", (e) => {
      e.preventDefault();
      dz.classList.remove("dragover");
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
        state.uploadFiles = [...e.dataTransfer.files];
        renderUploader();
      }
    });
    inp.addEventListener("change", () => {
      state.uploadFiles = [...(inp.files || [])];
      renderUploader();
    });
    saveBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      uploadSelectedFiles();
    });
  }

  function uploadSelectedFiles() {
    if (!state.uploadFiles.length) return;
    const fd = new FormData();
    for (const f of state.uploadFiles) fd.append("files", f);

    state.uploadProgress = 0;
    state.uploadMessages = [];
    renderUploader();

    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/inputs/upload");
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) {
        state.uploadProgress = Math.round((e.loaded / e.total) * 100);
        renderUploader();
      }
    };
    xhr.onload = () => {
      state.uploadProgress = null;
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const data = JSON.parse(xhr.responseText);
          state.uploadMessages = data.messages || [];
          if (data.inputs) {
            state.inputs = data.inputs;
            state.masks = data.inputs.masks || state.masks;
          }
          state.uploadFiles = [];
        } catch (_) {
          state.uploadMessages = [`HTTP ${xhr.status}`];
        }
      } else {
        state.uploadMessages = [`HTTP ${xhr.status}`];
      }
      renderUploader();
      renderProductSelector();
      renderMasksManager();
    };
    xhr.onerror = () => {
      state.uploadProgress = null;
      state.uploadMessages = ["Network error"];
      renderUploader();
    };
    xhr.send(fd);
  }

  function renderProductSelector() {
    const mount = document.getElementById("products-mount");
    if (!mount) return;
    const products = state.inputs.products || [];
    const selSet = new Set(state.selectedProducts);

    let detectionBanner = "";
    if (state.selectedProducts.length === 1) {
      const p = products.find((x) => x.name === state.selectedProducts[0]);
      if (p) {
        if (p.detected_sensor) {
          detectionBanner = `<div class="banner banner-info markdown-block" style="margin-top:10px;margin-bottom:0;">${renderMarkdown(t("process.detected", { sensor: p.detected_sensor }))}</div>`;
        } else if (state.sensor === "auto") {
          detectionBanner = `<div class="banner banner-warn" style="margin-top:10px;margin-bottom:0;">${escapeHtml(t("process.detect_fail"))}</div>`;
        }
      }
    }

    const needsExplicit = new Set((state.schema && state.schema.NEEDS_EXPLICIT_SENSOR) || []);
    const eff = effectiveSensorForBatch();
    const explicitWarn = state.sensor === "auto" && needsExplicit.has(eff)
      ? `<div class="banner banner-warn" style="margin-top:10px;margin-bottom:0;">${escapeHtml(t("process.explicit_sensor", { sensor: eff }))}</div>`
      : "";

    mount.innerHTML = `
      <div>
        <div class="card-header">
          <div>
            <h3 class="card-title">${escapeHtml(t("phase.2_1"))}</h3>
            <span class="section-sub" style="margin:0;">${escapeHtml(t("process.products_help"))}</span>
          </div>
          <div class="btn-row">
            <span class="badge">${escapeHtml(t("process.selected_count", { n: state.selectedProducts.length }))}</span>
            <button type="button" class="btn btn-sm" id="prod-all-btn">${escapeHtml(t("process.select_all"))}</button>
            <button type="button" class="btn btn-sm" id="prod-none-btn">${escapeHtml(t("process.select_none"))}</button>
            <button type="button" class="btn btn-sm" id="prod-refresh-btn">${escapeHtml(t("process.refresh"))}</button>
          </div>
        </div>
        ${!products.length
          ? `<div class="banner banner-warn markdown-block" style="margin-bottom:0;">${renderMarkdown(t("process.no_products"))}</div>`
          : `<div class="product-list">
              ${products.map((p) => {
                const checked = selSet.has(p.name);
                return `
                  <div class="product-item">
                    <div class="product-row">
                      <label>
                        <input type="checkbox" data-product-name="${escapeHtml(p.name)}" ${checked ? "checked" : ""}>
                        <span>${escapeHtml(p.name)}</span>
                      </label>
                      ${p.detected_sensor ? `<span class="badge">${escapeHtml(p.detected_sensor)}</span>` : ""}
                    </div>
                    ${p.missing_companion
                      ? `<div class="product-warn markdown-block">${renderMarkdown(t("process.prisma_needs_pair", { product: p.name, companion: p.missing_companion }))}</div>`
                      : ""}
                  </div>
                `;
              }).join("")}
            </div>`
        }
        ${detectionBanner}
        ${explicitWarn}
      </div>
    `;

    document.getElementById("prod-all-btn").addEventListener("click", () => {
      state.selectedProducts = products.map((p) => p.name);
      onSelectionChanged();
    });
    document.getElementById("prod-none-btn").addEventListener("click", () => {
      state.selectedProducts = [];
      onSelectionChanged();
    });
    document.getElementById("prod-refresh-btn").addEventListener("click", refreshInputs);

    mount.querySelectorAll("[data-product-name]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const name = cb.dataset.productName;
        if (cb.checked && !state.selectedProducts.includes(name)) {
          state.selectedProducts.push(name);
        } else if (!cb.checked) {
          state.selectedProducts = state.selectedProducts.filter((n) => n !== name);
        }
        onSelectionChanged();
      });
    });
  }

  function onSelectionChanged() {
    state.preflightResult = null;
    renderProductSelector();
    renderCoreOptions();
    renderMasksManager();
    renderCropGroup();
    renderParamGroups();
    renderOverridesPanel();
    renderRunPanel();
  }

  function renderExecutionModeBar() {
    const mount = document.getElementById("exec-mode-mount");
    if (!mount) return;
    const res = (state.jobs && state.jobs.resources) || {};
    const cpus = res.cpu_count || 2;
    const maxW = Math.max(2, cpus);
    if (state.maxWorkers > maxW) state.maxWorkers = maxW;
    if (state.maxWorkers < 2) state.maxWorkers = 2;

    const availMb = res.mem_available_mb;
    const availGb = availMb != null ? (availMb / 1024).toFixed(1) : "–";
    const totalGb = res.mem_total_mb != null ? (res.mem_total_mb / 1024).toFixed(1) : "–";
    const ramExceeded = state.execMode === "parallel" && availMb != null && state.maxWorkers * 2048 > availMb;

    mount.innerHTML = `
      <div class="card card-accent">
        <div class="card-header">
          <h3 class="card-title">${escapeHtml(t("phase.2_2"))}</h3>
          <span class="badge">${escapeHtml(t("exec.ram_hint", { avail: availGb, total: totalGb }))}</span>
        </div>
        <div class="field" style="margin-bottom:12px;">
          <span class="field-label">${escapeHtml(t("exec.mode"))}</span>
          <div class="seg-group">
            <label class="seg-option${state.execMode === "serial" ? " selected" : ""}">
              <input type="radio" name="exec-mode" value="serial" ${state.execMode === "serial" ? "checked" : ""}>
              <div>
                <strong>${escapeHtml(t("exec.serial"))}</strong>
                <small>${escapeHtml(t("exec.serial_help"))}</small>
              </div>
            </label>
            <label class="seg-option${state.execMode === "parallel" ? " selected" : ""}">
              <input type="radio" name="exec-mode" value="parallel" ${state.execMode === "parallel" ? "checked" : ""}>
              <div>
                <strong>${escapeHtml(t("exec.parallel"))}</strong>
                <small>${escapeHtml(t("exec.parallel_help"))}</small>
              </div>
            </label>
          </div>
        </div>
        ${state.execMode === "parallel" ? `
          <div class="form-grid">
            <div class="field">
              <label for="parallel-workers-num">${escapeHtml(t("exec.workers"))}</label>
              <div style="display:flex;align-items:center;gap:10px;">
                <input type="range" id="parallel-workers-range" min="2" max="${maxW}" value="${state.maxWorkers}" style="flex:1;">
                <input type="number" id="parallel-workers-num" min="2" max="${maxW}" value="${state.maxWorkers}" style="width:76px;">
              </div>
              <span class="field-help">${escapeHtml(t("exec.workers_help"))}</span>
            </div>
            <div class="field" style="justify-content:center;">
              <label class="check-row">
                <input type="checkbox" id="balance-cores-cb" ${state.balanceCores ? "checked" : ""}>
                <span>
                  <strong>${escapeHtml(t("exec.balance_cores"))}</strong><br>
                  <span class="field-help">${escapeHtml(t("exec.balance_cores_help"))}</span>
                </span>
              </label>
            </div>
          </div>
          ${ramExceeded ? `<div class="banner banner-warn" style="margin-top:10px;margin-bottom:0;">${escapeHtml(t("exec.ram_warn", { n: state.maxWorkers }))}</div>` : ""}
        ` : ""}
      </div>
    `;

    mount.querySelectorAll('input[name="exec-mode"]').forEach((r) => {
      r.addEventListener("change", () => {
        state.execMode = r.value;
        renderExecutionModeBar();
        renderRunPanel();
      });
    });

    const rng = document.getElementById("parallel-workers-range");
    const num = document.getElementById("parallel-workers-num");
    const bal = document.getElementById("balance-cores-cb");
    if (rng && num) {
      const updateW = (v) => {
        state.maxWorkers = Math.max(2, Math.min(maxW, parseInt(v, 10) || 2));
        renderExecutionModeBar();
        renderRunPanel();
      };
      rng.addEventListener("input", () => { num.value = rng.value; });
      rng.addEventListener("change", () => updateW(rng.value));
      num.addEventListener("change", () => updateW(num.value));
    }
    if (bal) {
      bal.addEventListener("change", () => {
        state.balanceCores = bal.checked;
      });
    }
  }

  function renderCoreOptions() {
    const mount = document.getElementById("core-opts-mount");
    if (!mount || !state.schema) return;
    const sc = state.schema;
    const creds = (state.setup && state.setup.credentials) || {};
    const savedSrcs = [];
    if (creds.earthdata) savedSrcs.push("NASA");
    if (creds.cds) savedSrcs.push("ERA5");

    const showMsi = hasAnySelectedSensor("MSI");
    const effApi = effectiveApiForBatch();
    const showSingleOut = state.selectedProducts.length === 1;

    mount.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${escapeHtml(t("phase.2_3"))}</h3>
        </div>
        <div class="form-grid">
          <div class="field">
            <label for="opt-sensor">${escapeHtml(t("process.sensor"))}</label>
            <select id="opt-sensor">
              ${sc.SENSORS.map((s) => `<option value="${escapeHtml(s)}"${state.sensor === s ? " selected" : ""}>${escapeHtml(s)}</option>`).join("")}
            </select>
          </div>

          <div class="field">
            <label for="opt-api">${escapeHtml(t("process.api"))}</label>
            <select id="opt-api">
              ${sc.APIS.map((a) => `<option value="${escapeHtml(a)}"${state.api === a ? " selected" : ""}>${escapeHtml(formatApiOption(a))}</option>`).join("")}
            </select>
            <span class="field-help">${escapeHtml(t("process.api_help"))}</span>
            ${effApi === "v5" ? `<span class="badge" style="margin-top:4px;width:fit-content;">${escapeHtml(t("process.v5_hint"))}</span>` : ""}
          </div>

          <div class="field">
            <label for="opt-fmt">${escapeHtml(t("process.fmt"))}</label>
            <select id="opt-fmt" ${effApi === "v5" ? "disabled" : ""}>
              ${sc.OUTPUT_FORMATS.map((f) => `<option value="${escapeHtml(f)}"${(effApi === "v5" ? f === "netcdf4" : state.fmt === f) ? " selected" : ""}>${escapeHtml(formatFmtOption(f))}</option>`).join("")}
            </select>
            <span class="field-help">${escapeHtml(t("process.fmt_help"))}</span>
          </div>

          ${showMsi ? `
            <div class="field">
              <label for="opt-res">${escapeHtml(t("process.msi_res"))}</label>
              <select id="opt-res">
                ${["10", "20", "60"].map((r) => `<option value="${r}"${state.resolution === r ? " selected" : ""}>${r}</option>`).join("")}
              </select>
            </div>
          ` : ""}

          <div class="field">
            <label for="opt-preset">${escapeHtml(t("process.preset"))}</label>
            <select id="opt-preset">
              ${sc.PRESETS.map((p) => `<option value="${escapeHtml(p)}"${state.preset === p ? " selected" : ""}>${escapeHtml(formatPresetOption(p))}</option>`).join("")}
            </select>
            <span class="field-help">${escapeHtml(t("process.preset_help"))}</span>
          </div>

          <div class="field">
            <label for="opt-ancillary">${escapeHtml(t("process.ancillary"))}</label>
            <select id="opt-ancillary">
              <option value=""${state.ancillary === "" ? " selected" : ""}>${escapeHtml(t("process.ancillary_choose"))}</option>
              ${sc.ANCILLARY_SOURCES.map((a) => `<option value="${escapeHtml(a)}"${state.ancillary === a ? " selected" : ""}>${escapeHtml(formatAncillaryOption(a))}</option>`).join("")}
            </select>
            <span class="field-help">${escapeHtml(t("process.ancillary_help"))}</span>
            <span class="field-help">
              ${savedSrcs.length
                ? escapeHtml(t("process.ancillary_configured", { srcs: savedSrcs.join(", ") }))
                : escapeHtml(t("process.ancillary_none_configured"))}
            </span>
          </div>

          ${showSingleOut ? `
            <div class="field">
              <label for="opt-output-name">${escapeHtml(t("process.output_name"))}</label>
              <input type="text" id="opt-output-name" value="${escapeHtml(state.outputName)}">
              <span class="field-help">${escapeHtml(t("process.output_name_help"))}</span>
            </div>
          ` : ""}
        </div>
      </div>
    `;

    document.getElementById("opt-sensor").addEventListener("change", (e) => {
      state.sensor = e.target.value;
      state.preflightResult = null;
      renderProductSelector();
      renderCoreOptions();
      renderMasksManager();
      renderCropGroup();
      renderParamGroups();
      renderRunPanel();
    });
    document.getElementById("opt-api").addEventListener("change", (e) => {
      state.api = e.target.value;
      state.preflightResult = null;
      renderCoreOptions();
      renderMasksManager();
      renderCropGroup();
      renderParamGroups();
      renderRunPanel();
    });
    document.getElementById("opt-fmt").addEventListener("change", (e) => {
      state.fmt = e.target.value;
      clearStalePreflight();
    });
    const resEl = document.getElementById("opt-res");
    if (resEl) {
      resEl.addEventListener("change", (e) => {
        state.resolution = e.target.value;
        clearStalePreflight();
      });
    }
    document.getElementById("opt-preset").addEventListener("change", (e) => {
      state.preset = e.target.value;
      state.preflightResult = null;
      applyPresetToForm(state.preset);
      renderMasksManager();
      renderParamGroups();
      renderRunPanel();
    });
    document.getElementById("opt-ancillary").addEventListener("change", (e) => {
      state.ancillary = e.target.value;
      state.preflightResult = null;
      renderRunPanel();
    });
    const outEl = document.getElementById("opt-output-name");
    if (outEl) {
      outEl.addEventListener("input", (e) => {
        state.outputName = e.target.value;
        clearStalePreflight();
      });
    }
  }

  function renderMasksManager() {
    const mount = document.getElementById("masks-manager-mount");
    if (!mount || !state.schema) return;
    const sc = state.schema;
    const isV5 = effectiveApiForBatch() === "v5";
    const masks = state.masks && state.masks.length
      ? state.masks
      : (state.inputs.mask_candidates || []).map((p) => ({
          name: String(p).split("/").pop(),
          path: p,
          source: String(p).includes("auxdata/masks") ? "auxdata/masks" : "input",
          size_kb: null,
          deletable: false,
        }));

    const cloudParams = ["thres_Rcloud", "thres_Rcloud_std", "band_cloudmask"]
      .map((n) => findParamDef(n))
      .filter((p) => p && p.type !== "text");

    const bitInvalidDef = findParamDef("BITMASK_INVALID");
    const bitRejectDef = findParamDef("BITMASK_REJECT");

    const maskMsgsHtml = state.maskUploadMessages.length
      ? `<div class="banner banner-info" style="margin-top:8px;margin-bottom:8px;">
          ${state.maskUploadMessages.map((m) => `<div class="mono" style="font-size:12px;">${escapeHtml(m)}</div>`).join("")}
        </div>`
      : "";

    const maskFilesHtml = masks.length
      ? `<div class="mask-files-list">
          ${masks.map((m) => `
            <div class="mask-file-row">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-width:0;">
                <span class="mono">${escapeHtml(m.name)}</span>
                <span class="badge badge-muted">${escapeHtml(m.source || "")}</span>
                ${m.size_kb != null ? `<span style="color:var(--text-muted);">${escapeHtml(String(m.size_kb))} KB</span>` : ""}
              </div>
              ${m.deletable
                ? `<button type="button" class="btn btn-danger btn-sm" data-delete-mask="${escapeHtml(m.name)}">${escapeHtml(t("mask.delete_btn"))}</button>`
                : ""}
            </div>
          `).join("")}
        </div>`
      : `<p class="field-help" style="margin:6px 0 10px;">${escapeHtml(t("mask.none_uploaded"))}</p>`;

    const regionsHtml = state.customMaskRegions.length
      ? `<div class="mask-region-list">
          ${state.customMaskRegions.map((reg, idx) => `
            <div class="mask-region-row">
              <div class="field">
                <label for="reg-sline-${idx}">${escapeHtml(t("param.sline.label"))}</label>
                <input type="number" id="reg-sline-${idx}" min="0" data-reg-idx="${idx}" data-reg-key="sline" value="${escapeHtml(String(reg.sline ?? 0))}">
              </div>
              <div class="field">
                <label for="reg-eline-${idx}">${escapeHtml(t("param.eline.label"))}</label>
                <input type="number" id="reg-eline-${idx}" min="-1" data-reg-idx="${idx}" data-reg-key="eline" value="${escapeHtml(String(reg.eline ?? -1))}">
              </div>
              <div class="field">
                <label for="reg-scol-${idx}">${escapeHtml(t("param.scol.label"))}</label>
                <input type="number" id="reg-scol-${idx}" min="0" data-reg-idx="${idx}" data-reg-key="scol" value="${escapeHtml(String(reg.scol ?? 0))}">
              </div>
              <div class="field">
                <label for="reg-ecol-${idx}">${escapeHtml(t("param.ecol.label"))}</label>
                <input type="number" id="reg-ecol-${idx}" min="-1" data-reg-idx="${idx}" data-reg-key="ecol" value="${escapeHtml(String(reg.ecol ?? -1))}">
              </div>
              <button type="button" class="btn btn-danger btn-sm" data-reg-remove="${idx}">${escapeHtml(t("mask.region_remove"))}</button>
            </div>
          `).join("")}
        </div>`
      : "";

    mount.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${escapeHtml(t("phase.2_4"))}</h3>
        </div>

        <div class="masks-subsection">
          <div class="masks-subhead">
            <h4>A. ${escapeHtml(t("mask.land_title"))}</h4>
          </div>
          <div class="form-grid">
            <div class="field">
              <label for="opt-landmask">${escapeHtml(t("process.landmask"))}</label>
              <select id="opt-landmask">
                ${sc.LANDMASK_MODES.map((m) => `<option value="${escapeHtml(m)}"${state.landmask === m ? " selected" : ""}>${escapeHtml(formatLandmaskOption(m))}</option>`).join("")}
              </select>
              <span class="field-help">${escapeHtml(t("process.landmask_help"))}</span>
              ${state.landmask === "process" ? `<div class="banner banner-info" style="margin-top:6px;margin-bottom:0;font-size:12px;">${escapeHtml(t("process.landmask_process_note"))}</div>` : ""}
            </div>

            ${state.landmask === "gsw" ? `
              <div class="field">
                <label for="opt-gsw-thr">${escapeHtml(t("process.gsw_threshold"))}</label>
                <input type="number" id="opt-gsw-thr" min="0" max="100" step="1" value="${state.gswThreshold}" ${isV5 ? "disabled" : ""}>
                <span class="field-help">${escapeHtml(t("process.gsw_threshold_help"))}</span>
                ${isV5 ? `<div class="banner banner-info" style="margin-top:6px;margin-bottom:0;font-size:12px;">${escapeHtml(t("mask.v5_gsw_thr_note"))}</div>` : ""}
              </div>
              <div class="field">
                <label for="opt-gsw-agg">${escapeHtml(t("process.gsw_agg"))}</label>
                <select id="opt-gsw-agg">
                  ${sc.GSW_AGG_VALUES.map((v) => `<option value="${v}"${Number(state.gswAgg) === Number(v) ? " selected" : ""}>${v}</option>`).join("")}
                </select>
                <span class="field-help">${escapeHtml(t("process.gsw_agg_help"))}</span>
              </div>
            ` : ""}

            ${state.landmask !== "process" ? `
              <div class="field" style="justify-content:center;">
                <label class="check-row">
                  <input type="checkbox" id="opt-process-land-extra" ${state.processLandExtra ? "checked" : ""}>
                  <span>${escapeHtml(t("process.process_land_extra"))}</span>
                </label>
              </div>
            ` : ""}
          </div>
        </div>

        <div class="masks-subsection">
          <div class="masks-subhead">
            <h4>B. ${escapeHtml(t("mask.cloud_title"))}</h4>
            <label class="check-row">
              <input type="checkbox" id="opt-cloudmask-enabled" ${state.cloudmaskEnabled ? "checked" : ""}>
              <strong>${escapeHtml(t("mask.cloud_enabled"))}</strong>
            </label>
          </div>
          ${isV5 ? `<div class="banner banner-info" style="margin-bottom:8px;">${escapeHtml(t("mask.v5_cloud_note"))}</div>` : ""}
          ${!state.cloudmaskEnabled
            ? `<div class="banner banner-info" style="margin-bottom:0;">${escapeHtml(t("mask.cloud_disabled_note"))}</div>`
            : `<div class="form-grid">${cloudParams.map(renderParamField).join("")}</div>`
          }
        </div>

        <div class="masks-subsection">
          <div class="masks-subhead">
            <h4>C. ${escapeHtml(t("mask.external_title"))}</h4>
            <div>
              <input type="file" id="mask-file-input" multiple accept=".nc,.hdf,.h5,.tif,.tiff,.npy" class="hidden">
              <button type="button" class="btn btn-sm" id="mask-upload-btn">${escapeHtml(t("mask.upload_btn"))}</button>
            </div>
          </div>
          ${isV5 ? `<div class="banner banner-warn" style="margin-bottom:8px;">${escapeHtml(t("mask.v5_external_note"))}</div>` : ""}
          <p class="field-help" style="margin:0 0 6px;">${escapeHtml(t("mask.upload_hint"))}</p>
          ${maskMsgsHtml}
          ${maskFilesHtml}
          <div class="form-grid">
            <div class="field">
              <label for="opt-ext-mask">${escapeHtml(t("process.external_mask"))}</label>
              <select id="opt-ext-mask">
                <option value="">${escapeHtml(t("process.external_mask_none"))}</option>
                ${masks.map((m) => `<option value="${escapeHtml(m.path)}"${state.externalMaskPath === m.path ? " selected" : ""}>${escapeHtml(m.name)}${m.source ? ` (${escapeHtml(m.source)})` : ""}</option>`).join("")}
                ${state.externalMaskPath && !masks.some((m) => m.path === state.externalMaskPath)
                  ? `<option value="${escapeHtml(state.externalMaskPath)}" selected>${escapeHtml(state.externalMaskPath.split("/").pop())} (!)</option>`
                  : ""}
              </select>
              <span class="field-help">${escapeHtml(t("process.external_mask_help"))}</span>
            </div>
            <div class="field">
              <label for="opt-ext-mask-var">${escapeHtml(t("mask.var_name"))}</label>
              <input type="text" id="opt-ext-mask-var" value="${escapeHtml(state.externalMaskVar)}" placeholder="${escapeHtml(t("mask.var_name_ph"))}">
            </div>
            <div class="field field-full">
              <label class="check-row">
                <input type="checkbox" id="opt-invert-ext-mask" ${state.invertExternalMask ? "checked" : ""}>
                <span>${escapeHtml(t("mask.invert"))}</span>
              </label>
            </div>
          </div>
        </div>

        <div class="masks-subsection">
          <div class="masks-subhead">
            <h4>D. ${escapeHtml(t("mask.regions_title"))}</h4>
            <button type="button" class="btn btn-sm" id="mask-region-add-btn">${escapeHtml(t("mask.region_add"))}</button>
          </div>
          ${isV5 ? `<div class="banner banner-warn" style="margin-bottom:8px;">${escapeHtml(t("mask.v5_external_note"))}</div>` : ""}
          <p class="field-help" style="margin:0 0 8px;">${escapeHtml(t("mask.regions_hint"))}</p>
          <div class="field" style="max-width:360px;">
            <label for="opt-custom-mask-mode">${escapeHtml(t("mask.region_mode"))}</label>
            <select id="opt-custom-mask-mode">
              <option value="exclude"${state.customMaskMode === "exclude" ? " selected" : ""}>${escapeHtml(t("mask.mode_exclude"))}</option>
              <option value="include"${state.customMaskMode === "include" ? " selected" : ""}>${escapeHtml(t("mask.mode_include"))}</option>
            </select>
          </div>
          ${regionsHtml}
        </div>

        <div class="masks-subsection">
          <div class="masks-subhead">
            <h4>E. ${escapeHtml(t("mask.bitmask_title"))}</h4>
          </div>
          <div class="preset-bar">
            <button type="button" class="btn btn-sm" data-bitmask-preset="551">${escapeHtml(t("mask.preset_default"))}</button>
            <button type="button" class="btn btn-sm" data-bitmask-preset="550">${escapeHtml(t("mask.preset_no_land"))}</button>
            <button type="button" class="btn btn-sm" data-bitmask-preset="549">${escapeHtml(t("mask.preset_no_cloud"))}</button>
            <button type="button" class="btn btn-sm" data-bitmask-preset="0">${escapeHtml(t("mask.preset_none"))}</button>
          </div>
          <div class="form-grid">
            ${bitInvalidDef ? renderParamField(bitInvalidDef) : ""}
            ${bitRejectDef ? renderParamField(bitRejectDef) : ""}
          </div>
        </div>
      </div>
    `;

    // Bind A. Land mask (keep BITMASK_INVALID LAND bit=1 in sync visually)
    document.getElementById("opt-landmask").addEventListener("change", (e) => {
      const prev = state.landmask;
      state.landmask = e.target.value;
      const curMask = Number(state.paramValues.BITMASK_INVALID ?? 551);
      if (state.landmask === "process") {
        if ((curMask & 1) !== 0) {
          state.paramValues.BITMASK_INVALID = curMask & ~1;
          state.landBitClearedByLandMode = true;
        }
      } else if (prev === "process" && !state.processLandExtra) {
        if (state.landBitClearedByLandMode || !state.dirtyParams.has("BITMASK_INVALID")) {
          state.paramValues.BITMASK_INVALID = curMask | 1;
        }
        state.landBitClearedByLandMode = false;
      }
      state.preflightResult = null;
      renderMasksManager();
      renderRunPanel();
    });
    const thrEl = document.getElementById("opt-gsw-thr");
    if (thrEl) {
      const onThr = (e) => {
        state.gswThreshold = Number(e.target.value);
        clearStalePreflight();
      };
      thrEl.addEventListener("input", onThr);
      thrEl.addEventListener("change", onThr);
    }
    const aggEl = document.getElementById("opt-gsw-agg");
    if (aggEl) {
      aggEl.addEventListener("change", (e) => {
        state.gswAgg = Number(e.target.value);
        clearStalePreflight();
      });
    }
    const pleEl = document.getElementById("opt-process-land-extra");
    if (pleEl) {
      pleEl.addEventListener("change", (e) => {
        state.processLandExtra = e.target.checked;
        const curMask = Number(state.paramValues.BITMASK_INVALID ?? 551);
        if (state.processLandExtra) {
          if ((curMask & 1) !== 0) {
            state.paramValues.BITMASK_INVALID = curMask & ~1;
            state.landBitClearedByLandMode = true;
          }
        } else if (state.landmask !== "process") {
          if (state.landBitClearedByLandMode || !state.dirtyParams.has("BITMASK_INVALID")) {
            state.paramValues.BITMASK_INVALID = curMask | 1;
          }
          state.landBitClearedByLandMode = false;
        }
        state.preflightResult = null;
        renderMasksManager();
        renderRunPanel();
      });
    }

    // Bind B. Cloud mask
    document.getElementById("opt-cloudmask-enabled").addEventListener("change", (e) => {
      state.cloudmaskEnabled = e.target.checked;
      state.preflightResult = null;
      renderMasksManager();
      renderRunPanel();
    });

    // Bind C. External mask
    const maskInp = document.getElementById("mask-file-input");
    document.getElementById("mask-upload-btn").addEventListener("click", () => maskInp.click());
    maskInp.addEventListener("change", async () => {
      const files = [...(maskInp.files || [])];
      if (!files.length) return;
      const fd = new FormData();
      for (const f of files) fd.append("files", f);
      state.maskUploadMessages = [];
      try {
        const res = await fetch("/api/masks/upload", { method: "POST", body: fd });
        let data = null;
        try { data = await res.json(); } catch (_) {}
        if (!res.ok) {
          throw new Error((data && data.detail) || `HTTP ${res.status}`);
        }
        state.maskUploadMessages = (data && data.messages) || [];
        state.masks = (data && data.masks) || [];
        state.inputs.masks = state.masks;
        state.inputs.mask_candidates = state.masks.map((m) => m.path);
        const savedNames = state.maskUploadMessages
          .filter((m) => m.startsWith("saved: "))
          .map((m) => m.slice("saved: ".length));
        if (savedNames.length && (savedNames.length === 1 || !state.externalMaskPath)) {
          const uploaded = state.masks.find((m) => m.name === savedNames[0] && m.source === "auxdata/masks");
          if (uploaded) state.externalMaskPath = uploaded.path;
        }
      } catch (err) {
        state.maskUploadMessages = [err.message || "Upload failed"];
      } finally {
        maskInp.value = "";
      }
      renderMasksManager();
    });

    mount.querySelectorAll("[data-delete-mask]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const fname = btn.dataset.deleteMask;
        try {
          const data = await apiJson(`/api/masks/${encodeURIComponent(fname)}`, { method: "DELETE" });
          state.masks = data.masks || [];
          state.inputs.masks = state.masks;
          state.inputs.mask_candidates = state.masks.map((m) => m.path);
          if (state.externalMaskPath && state.externalMaskPath.endsWith(`/${fname}`)) {
            state.externalMaskPath = "";
          }
          renderMasksManager();
        } catch (err) {
          state.maskUploadMessages = [err.detail || err.message];
          renderMasksManager();
        }
      });
    });

    document.getElementById("opt-ext-mask").addEventListener("change", (e) => {
      state.externalMaskPath = e.target.value;
      clearStalePreflight();
    });
    document.getElementById("opt-ext-mask-var").addEventListener("input", (e) => {
      state.externalMaskVar = e.target.value;
      clearStalePreflight();
    });
    document.getElementById("opt-invert-ext-mask").addEventListener("change", (e) => {
      state.invertExternalMask = e.target.checked;
      clearStalePreflight();
    });

    // Bind D. Rectangular Mask Regions
    document.getElementById("opt-custom-mask-mode").addEventListener("change", (e) => {
      state.customMaskMode = e.target.value;
      clearStalePreflight();
    });
    document.getElementById("mask-region-add-btn").addEventListener("click", () => {
      state.customMaskRegions.push({ sline: 0, eline: -1, scol: 0, ecol: -1 });
      state.preflightResult = null;
      renderMasksManager();
      renderRunPanel();
    });
    mount.querySelectorAll("[data-reg-idx]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const idx = Number(inp.dataset.regIdx);
        const key = inp.dataset.regKey;
        if (state.customMaskRegions[idx]) {
          const fallback = (key === "eline" || key === "ecol") ? -1 : 0;
          const parsed = parseInt(inp.value, 10);
          state.customMaskRegions[idx][key] = (inp.value === "" || Number.isNaN(parsed)) ? fallback : parsed;
          clearStalePreflight();
        }
      });
    });
    mount.querySelectorAll("[data-reg-remove]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.regRemove);
        state.customMaskRegions.splice(idx, 1);
        state.preflightResult = null;
        renderMasksManager();
        renderRunPanel();
      });
    });

    // Bind E. Bitmask presets + editors
    mount.querySelectorAll("[data-bitmask-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        let val = Number(btn.dataset.bitmaskPreset);
        const globalProcessLand = state.landmask === "process" || state.processLandExtra;
        if (val === 549 && globalProcessLand) {
          val = val & ~1;
          state.landBitClearedByLandMode = true;
        } else {
          state.landBitClearedByLandMode = false;
        }
        state.paramValues.BITMASK_INVALID = val;
        state.dirtyParams.add("BITMASK_INVALID");
        state.preflightResult = null;
        renderMasksManager();
        renderRunPanel();
      });
    });

    bindParamControls(mount);
  }

  function renderParamField(p) {
    const val = state.paramValues[p.name];
    const label = t(`param.${p.name}.label`);
    const help = t(`param.${p.name}.help`);
    const id = `param-${p.name}`;

    if (p.type === "bool") {
      return `
        <div class="field">
          <label class="check-row">
            <input type="checkbox" id="${id}" data-param="${escapeHtml(p.name)}" ${val ? "checked" : ""}>
            <span>
              <strong>${escapeHtml(label)}</strong><br>
              <span class="field-help">${escapeHtml(help)}</span>
            </span>
          </label>
        </div>
      `;
    }

    if (p.type === "select") {
      return `
        <div class="field">
          <label for="${id}">${escapeHtml(label)}</label>
          <select id="${id}" data-param="${escapeHtml(p.name)}">
            ${p.options.map((opt) => `
              <option value="${escapeHtml(String(opt))}"${String(val) === String(opt) ? " selected" : ""}>
                ${escapeHtml(formatOptionLabel(p.name, opt))}
              </option>
            `).join("")}
          </select>
          <span class="field-help">${escapeHtml(help)}</span>
        </div>
      `;
    }

    if (p.type === "multiselect") {
      const arr = Array.isArray(val) ? val : [];
      return `
        <div class="field field-full">
          <span class="field-label">${escapeHtml(label)}</span>
          <div class="multiselect-row">
            ${p.options.map((opt) => `
              <label class="multiselect-chip">
                <input type="checkbox" data-param-multi="${escapeHtml(p.name)}" value="${escapeHtml(opt)}" ${arr.includes(opt) ? "checked" : ""}>
                <span>${escapeHtml(formatOptionLabel(p.name, opt))}</span>
              </label>
            `).join("")}
          </div>
          <span class="field-help">${escapeHtml(help)}</span>
        </div>
      `;
    }

    if (p.type === "bitmask") {
      const numVal = Number(val) || 0;
      const flags = (state.schema && state.schema.L2_FLAGS) || {};
      return `
        <div class="field field-full">
          <label for="${id}">${escapeHtml(label)}</label>
          <div class="bitmask-box">
            <div class="bitmask-head">
              <input type="number" id="${id}" data-param-bitmask="${escapeHtml(p.name)}" min="0" value="${numVal}">
              <span class="mono" data-bitmask-hex="${escapeHtml(p.name)}" style="font-size:12px;color:var(--text-muted);">0x${numVal.toString(16).toUpperCase()}</span>
            </div>
            <div class="bitmask-flags">
              ${Object.entries(flags).map(([fname, fbit]) => `
                <label class="bitmask-flag">
                  <input type="checkbox" data-bitmask-flag="${escapeHtml(p.name)}" data-bit="${fbit}" ${(numVal & fbit) !== 0 ? "checked" : ""}>
                  <span>${escapeHtml(fname)} (${fbit})</span>
                </label>
              `).join("")}
            </div>
          </div>
          <span class="field-help">${escapeHtml(help)}</span>
        </div>
      `;
    }

    if (p.type === "json") {
      return `
        <div class="field">
          <label for="${id}">${escapeHtml(label)}</label>
          <input type="text" class="mono" id="${id}" data-param="${escapeHtml(p.name)}" value="${escapeHtml(val || "")}" placeholder="null">
          <span class="field-help">${escapeHtml(help)}</span>
        </div>
      `;
    }

    const attrs = [
      p.min !== undefined ? `min="${p.min}"` : "",
      p.max !== undefined ? `max="${p.max}"` : "",
      p.step !== undefined ? `step="${p.step}"` : `step="${p.type === "float" ? "any" : "1"}"`,
    ].filter(Boolean).join(" ");

    return `
      <div class="field">
        <label for="${id}">${escapeHtml(label)}</label>
        <input type="number" id="${id}" data-param="${escapeHtml(p.name)}" ${attrs} value="${escapeHtml(String(val ?? ""))}">
        <span class="field-help">${escapeHtml(help)}</span>
      </div>
    `;
  }

  const MASK_MANAGED_ATMOS = new Set(["thres_Rcloud", "thres_Rcloud_std", "band_cloudmask"]);
  const MASK_MANAGED_OPT = new Set(["BITMASK_INVALID", "BITMASK_REJECT"]);

  function bindParamControls(mount) {
    // Bind standard param controls
    mount.querySelectorAll("[data-param]").forEach((el) => {
      const name = el.dataset.param;
      const def = findParamDef(name);
      const evtName = el.tagName === "SELECT" || el.type === "checkbox" ? "change" : "input";
      el.addEventListener(evtName, () => {
        state.dirtyParams.add(name);
        if (def.type === "bool") state.paramValues[name] = el.checked;
        else if (def.type === "int") state.paramValues[name] = el.value === "" ? def.default : parseInt(el.value, 10);
        else if (def.type === "float") state.paramValues[name] = el.value === "" ? def.default : parseFloat(el.value);
        else if (def.type === "select") {
          state.paramValues[name] = typeof def.default === "number" ? Number(el.value) : el.value;
        } else {
          state.paramValues[name] = el.value;
        }
        clearStalePreflight();
        updateActiveParamTabDot();
      });
    });

    // Bind multiselect checkboxes
    mount.querySelectorAll("[data-param-multi]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const name = cb.dataset.paramMulti;
        state.dirtyParams.add(name);
        const checked = [...mount.querySelectorAll(`[data-param-multi="${CSS.escape(name)}"]:checked`)].map((x) => x.value);
        state.paramValues[name] = checked;
        clearStalePreflight();
        updateActiveParamTabDot();
      });
    });

    // Bind bitmask inputs & checkboxes
    mount.querySelectorAll("[data-param-bitmask]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const name = inp.dataset.paramBitmask;
        const val = Math.max(0, parseInt(inp.value, 10) || 0);
        state.dirtyParams.add(name);
        if (name === "BITMASK_INVALID") state.landBitClearedByLandMode = false;
        state.paramValues[name] = val;
        const hexEl = mount.querySelector(`[data-bitmask-hex="${CSS.escape(name)}"]`);
        if (hexEl) hexEl.textContent = `0x${val.toString(16).toUpperCase()}`;
        mount.querySelectorAll(`[data-bitmask-flag="${CSS.escape(name)}"]`).forEach((cb) => {
          const bit = Number(cb.dataset.bit);
          cb.checked = (val & bit) !== 0;
        });
        clearStalePreflight();
        updateActiveParamTabDot();
      });
    });

    mount.querySelectorAll("[data-bitmask-flag]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const name = cb.dataset.bitmaskFlag;
        const bit = Number(cb.dataset.bit);
        let cur = Number(state.paramValues[name]) || 0;
        if (cb.checked) cur |= bit;
        else cur &= ~bit;
        state.dirtyParams.add(name);
        if (name === "BITMASK_INVALID") state.landBitClearedByLandMode = false;
        state.paramValues[name] = cur;
        const numInp = mount.querySelector(`[data-param-bitmask="${CSS.escape(name)}"]`);
        if (numInp) numInp.value = String(cur);
        const hexEl = mount.querySelector(`[data-bitmask-hex="${CSS.escape(name)}"]`);
        if (hexEl) hexEl.textContent = `0x${cur.toString(16).toUpperCase()}`;
        clearStalePreflight();
        updateActiveParamTabDot();
      });
    });
  }

  function renderCropGroup() {
    const mount = document.getElementById("crop-group-mount");
    if (!mount || !state.schema) return;
    const cropGrp = state.schema.PARAM_GROUPS.find((g) => g.id === "crop");
    if (!cropGrp) {
      mount.innerHTML = "";
      return;
    }
    mount.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${escapeHtml(t("phase.2_5"))}</h3>
        </div>
        <div class="form-grid">
          ${cropGrp.params.map(renderParamField).join("")}
        </div>
      </div>
    `;
    bindParamControls(mount);
  }

  function getVisibleGroupParams(grp) {
    return grp.params.filter((p) => {
      if (grp.id === "atmosphere" && MASK_MANAGED_ATMOS.has(p.name)) return false;
      if (grp.id === "optimization" && MASK_MANAGED_OPT.has(p.name)) return false;
      return true;
    });
  }

  function isParamModified(p) {
    if (state.dirtyParams.has(p.name)) return true;
    const val = state.paramValues[p.name];
    if (p.type === "json") {
      const defStr = p.default != null ? JSON.stringify(p.default) : "";
      return String(val ?? "").trim() !== defStr;
    }
    if (p.type === "multiselect") {
      const cur = Array.isArray(val) ? val : [];
      const defArr = Array.isArray(p.default) ? p.default : [];
      return cur.length !== defArr.length || cur.some((x, i) => x !== defArr[i]);
    }
    return val !== p.default;
  }

  function isGroupActiveOrDirty(grp, effApi) {
    const visible = getVisibleGroupParams(grp);
    const hasDirty = visible.some(isParamModified)
      || (grp.id === "bands" && Boolean((state.advancedText || "").trim()));
    const isV5Active = grp.id === "v5" && effApi === "v5";
    return hasDirty || isV5Active;
  }

  function updateActiveParamTabDot() {
    if (!state.schema || !state.activeParamGroup) return;
    const grp = state.schema.PARAM_GROUPS.find((g) => g.id === state.activeParamGroup);
    const btn = document.querySelector(`[data-param-tab="${CSS.escape(state.activeParamGroup)}"]`);
    if (!grp || !btn) return;
    const wantDot = isGroupActiveOrDirty(grp, effectiveApiForBatch());
    const curDot = btn.querySelector(".param-tab-dot");
    if (wantDot && !curDot) {
      const dot = document.createElement("span");
      dot.className = "param-tab-dot";
      dot.setAttribute("aria-hidden", "true");
      btn.appendChild(dot);
    } else if (!wantDot && curDot) {
      curDot.remove();
    }
  }

  function renderParamGroups() {
    const mount = document.getElementById("param-groups-mount");
    if (!mount || !state.schema) return;
    const effApi = effectiveApiForBatch();
    const groups = state.schema.PARAM_GROUPS.filter((grp) => grp.id !== "crop");
    if (!groups.length) {
      mount.innerHTML = "";
      return;
    }

    if (!state.activeParamGroup || !groups.some((g) => g.id === state.activeParamGroup)) {
      state.activeParamGroup = (effApi === "v5" && groups.some((g) => g.id === "v5")) ? "v5" : groups[0].id;
    }
    const activeGrp = groups.find((g) => g.id === state.activeParamGroup) || groups[0];
    const visibleParams = getVisibleGroupParams(activeGrp);
    const advExtra = activeGrp.id === "bands"
      ? `
        <div class="field field-full" style="margin-top:12px;">
          <label for="opt-advanced-text">${escapeHtml(t("process.advanced"))}</label>
          <textarea id="opt-advanced-text">${escapeHtml(state.advancedText)}</textarea>
          <div class="field-help markdown-block">${renderMarkdown(t("process.advanced_help"))}</div>
        </div>
      `
      : "";

    const tabsHtml = groups.map((grp) => {
      const showDot = isGroupActiveOrDirty(grp, effApi);
      return `
        <button type="button" class="param-tab-btn${grp.id === activeGrp.id ? " active" : ""}" data-param-tab="${escapeHtml(grp.id)}">
          ${escapeHtml(t(`group.${grp.id}`))}${showDot ? '<span class="param-tab-dot" aria-hidden="true"></span>' : ""}
        </button>
      `;
    }).join("");

    mount.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${escapeHtml(t("phase.2_6"))}</h3>
        </div>
        <div class="param-tabs-bar" role="tablist">
          ${tabsHtml}
        </div>
        <div class="form-grid">
          ${visibleParams.map(renderParamField).join("")}
        </div>
        ${advExtra}
      </div>
    `;

    mount.querySelectorAll("[data-param-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activeParamGroup = btn.dataset.paramTab;
        renderParamGroups();
      });
    });

    bindParamControls(mount);

    const advEl = document.getElementById("opt-advanced-text");
    if (advEl) {
      advEl.addEventListener("input", () => {
        state.advancedText = advEl.value;
        clearStalePreflight();
        updateActiveParamTabDot();
      });
    }
  }

  function findParamDef(name) {
    for (const g of state.schema.PARAM_GROUPS) {
      for (const p of g.params) {
        if (p.name === name) return p;
      }
    }
    return { name, type: "text", default: null };
  }

  function renderOverridesPanel() {
    const mount = document.getElementById("overrides-mount");
    if (!mount || !state.schema) return;
    if (state.selectedProducts.length < 2) {
      mount.innerHTML = "";
      return;
    }

    const sc = state.schema;
    const rowsHtml = state.selectedProducts.map((prod) => {
      const ov = state.overrides[prod] || {};
      return `
        <tr>
          <td class="mono">${escapeHtml(prod)}</td>
          <td>
            <select data-ov-prod="${escapeHtml(prod)}" data-ov-field="sensor">
              <option value="">${escapeHtml(t("override.inherit"))}</option>
              ${sc.SENSORS.map((s) => `<option value="${escapeHtml(s)}"${ov.sensor === s ? " selected" : ""}>${escapeHtml(s)}</option>`).join("")}
            </select>
          </td>
          <td>
            <select data-ov-prod="${escapeHtml(prod)}" data-ov-field="api">
              <option value="">${escapeHtml(t("override.inherit"))}</option>
              ${sc.APIS.map((a) => `<option value="${escapeHtml(a)}"${ov.api === a ? " selected" : ""}>${escapeHtml(formatApiOption(a))}</option>`).join("")}
            </select>
          </td>
          <td>
            <select data-ov-prod="${escapeHtml(prod)}" data-ov-field="ancillary">
              <option value="">${escapeHtml(t("override.inherit"))}</option>
              ${sc.ANCILLARY_SOURCES.map((a) => `<option value="${escapeHtml(a)}"${ov.ancillary === a ? " selected" : ""}>${escapeHtml(formatAncillaryOption(a))}</option>`).join("")}
            </select>
          </td>
          <td>
            <select data-ov-prod="${escapeHtml(prod)}" data-ov-field="landmask">
              <option value="">${escapeHtml(t("override.inherit"))}</option>
              ${sc.LANDMASK_MODES.map((m) => `<option value="${escapeHtml(m)}"${ov.landmask === m ? " selected" : ""}>${escapeHtml(formatLandmaskOption(m))}</option>`).join("")}
            </select>
          </td>
          <td>
            <input type="text" data-ov-prod="${escapeHtml(prod)}" data-ov-field="output_name" value="${escapeHtml(ov.output_name || "")}" placeholder="${escapeHtml(t("override.inherit"))}">
          </td>
          <td>
            <input type="text" class="mono" data-ov-prod="${escapeHtml(prod)}" data-ov-field="custom_params" value="${escapeHtml(ov.custom_params || "")}" placeholder="max_iter=50">
          </td>
        </tr>
      `;
    }).join("");

    mount.innerHTML = `
      <details class="panel" id="overrides-details" ${state.overridesOpen ? "open" : ""}>
        <summary>${escapeHtml(t("phase.2_7"))}</summary>
        <div class="panel-body">
          <div class="card-header">
            <span class="section-sub" style="margin:0;">${escapeHtml(t("override.hint"))}</span>
            <button type="button" class="btn btn-sm" id="ov-reset-btn">${escapeHtml(t("override.reset"))}</button>
          </div>
          <div class="table-wrap">
            <table class="data-table override-table">
              <thead>
                <tr>
                  <th>${escapeHtml(t("override.product"))}</th>
                  <th>${escapeHtml(t("process.sensor"))}</th>
                  <th>${escapeHtml(t("process.api"))}</th>
                  <th>${escapeHtml(t("process.ancillary"))}</th>
                  <th>${escapeHtml(t("process.landmask"))}</th>
                  <th>${escapeHtml(t("process.output_name"))}</th>
                  <th>${escapeHtml(t("override.custom_params"))}</th>
                </tr>
              </thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>
        </div>
      </details>
    `;

    const ovDet = document.getElementById("overrides-details");
    if (ovDet) {
      ovDet.addEventListener("toggle", () => { state.overridesOpen = ovDet.open; });
    }
    mount.querySelectorAll("[data-ov-prod]").forEach((el) => {
      const evt = el.tagName === "SELECT" ? "change" : "input";
      el.addEventListener(evt, () => {
        const prod = el.dataset.ovProd;
        const field = el.dataset.ovField;
        if (!state.overrides[prod]) state.overrides[prod] = {};
        state.overrides[prod][field] = el.value;
        clearStalePreflight();
        if (field === "sensor" || field === "api") {
          renderCoreOptions();
          renderMasksManager();
          renderParamGroups();
        }
      });
    });

    document.getElementById("ov-reset-btn").addEventListener("click", () => {
      state.overrides = {};
      state.preflightResult = null;
      renderCoreOptions();
      renderMasksManager();
      renderParamGroups();
      renderOverridesPanel();
      renderRunPanel();
    });
  }

  function exportFormProfile() {
    return {
      execMode: state.execMode,
      maxWorkers: state.maxWorkers,
      balanceCores: state.balanceCores,
      sensor: state.sensor,
      api: state.api,
      fmt: state.fmt,
      resolution: state.resolution,
      preset: state.preset,
      ancillary: state.ancillary,
      landmask: state.landmask,
      gswThreshold: state.gswThreshold,
      gswAgg: state.gswAgg,
      processLandExtra: state.processLandExtra,
      cloudmaskEnabled: state.cloudmaskEnabled,
      externalMaskPath: state.externalMaskPath,
      externalMaskVar: state.externalMaskVar,
      invertExternalMask: state.invertExternalMask,
      customMaskMode: state.customMaskMode,
      customMaskRegions: state.customMaskRegions,
      paramValues: state.paramValues,
      dirtyParams: [...state.dirtyParams],
      advancedText: state.advancedText,
    };
  }

  function applyFormConfig(d, isHistoryCfg = false) {
    if (!d || typeof d !== "object") return;
    if (isHistoryCfg) {
      // Map backend cfg.json schema back into UI state
      state.sensor = d.sensor || "auto";
      state.api = d.api || "auto";
      state.fmt = d.fmt || "hdf4";
      state.resolution = String(d.resolution || "60");
      state.preset = d.preset || "none";
      const ancAllow = new Set((state.schema && state.schema.ANCILLARY_SOURCES) || ["NASA", "ERA5", "none"]);
      state.ancillary = ancAllow.has(d.ancillary) ? d.ancillary : "";
      state.landmask = d.landmask || "mask";
      state.gswThreshold = Number(d.gsw_threshold ?? 50);
      state.gswAgg = Number(d.gsw_agg ?? 1);
      state.processLandExtra = Boolean(d.process_land);
      state.cloudmaskEnabled = d.cloudmask_enabled !== false;
      state.externalMaskPath = d.external_mask_path || "";
      state.externalMaskVar = d.external_mask_var || "";
      state.invertExternalMask = Boolean(d.invert_external_mask);
      state.customMaskMode = d.custom_mask_mode || "exclude";
      state.customMaskRegions = Array.isArray(d.custom_mask_regions) ? d.custom_mask_regions.map((r) => ({ ...r })) : [];
      state.balanceCores = d.balance_cores !== false;
      state.outputName = d.output_name || "";
      state.advancedText = "";
      state.dirtyParams = new Set();
      state.paramValues = {};
      initParamDefaults();
      const allKw = { ...(d.l1_kwargs || {}), ...(d.polymer_kwargs || {}), ...(d.v5_kwargs || {}) };
      if (d._balanced_from_mp !== undefined) {
        allKw.multiprocessing = d._balanced_from_mp;
      }
      for (const [k, v] of Object.entries(allKw)) {
        if (v === undefined) continue;
        const def = findParamDef(k);
        if (k === "calib" && v === null) {
          state.paramValues[k] = "";
          state.advancedText += (state.advancedText ? "\n" : "") + "calib = null";
        } else if (def.type === "json") {
          state.paramValues[k] = v != null ? JSON.stringify(v) : "";
          state.dirtyParams.add(k);
        } else if (def.type === "multiselect") {
          state.paramValues[k] = Array.isArray(v) ? [...v] : [];
          state.dirtyParams.add(k);
        } else if (def.name === k && state.schema && state.schema.PARAM_GROUPS.some((g) => g.params.some((p) => p.name === k))) {
          state.paramValues[k] = v;
          if (!(k === "multiprocessing" && v === def.default)) {
            state.dirtyParams.add(k);
          }
        } else {
          state.advancedText += (state.advancedText ? "\n" : "") + `${k} = ${JSON.stringify(v)}`;
        }
      }
      const normIn = String(d.input || "").replace(/\\/g, "/").replace(/\/+$/, "");
      const inBase = normIn ? normIn.split("/").pop() : "";
      const products = state.inputs.products || [];
      let match = null;
      if (normIn) {
        const suffixMatches = products
          .filter((p) => normIn === p.name || normIn.endsWith(`/${p.name}`))
          .sort((a, b) => b.name.length - a.name.length);
        match = suffixMatches[0] || products.find((p) => p.name === inBase || p.name.endsWith(`/${inBase}`)) || null;
      }
      state.selectedProducts = match ? [match.name] : [];
    } else {
      state.execMode = d.execMode || "serial";
      state.maxWorkers = Number(d.maxWorkers || 2);
      state.balanceCores = d.balanceCores !== false;
      state.sensor = d.sensor || "auto";
      state.api = d.api || "auto";
      state.fmt = d.fmt || "hdf4";
      state.resolution = String(d.resolution || "60");
      state.preset = d.preset || "none";
      state.ancillary = d.ancillary ?? "";
      state.landmask = d.landmask || "mask";
      state.gswThreshold = Number(d.gswThreshold ?? 50);
      state.gswAgg = Number(d.gswAgg ?? 1);
      state.processLandExtra = Boolean(d.processLandExtra);
      state.cloudmaskEnabled = d.cloudmaskEnabled !== false;
      state.externalMaskPath = d.externalMaskPath || "";
      state.externalMaskVar = d.externalMaskVar || "";
      state.invertExternalMask = Boolean(d.invertExternalMask);
      state.customMaskMode = d.customMaskMode || "exclude";
      state.customMaskRegions = Array.isArray(d.customMaskRegions) ? d.customMaskRegions.map((r) => ({ ...r })) : [];
      state.outputName = d.outputName || "";
      state.dirtyParams = new Set(Array.isArray(d.dirtyParams) ? d.dirtyParams : []);
      state.paramValues = { ...(d.paramValues || {}) };
      initParamDefaults();
      state.advancedText = d.advancedText || "";
    }
    const hasManualBitmask = state.dirtyParams.has("BITMASK_INVALID");
    if (!hasManualBitmask && (state.landmask === "process" || state.processLandExtra)) {
      state.paramValues.BITMASK_INVALID = Number(state.paramValues.BITMASK_INVALID ?? 551) & ~1;
      state.landBitClearedByLandMode = true;
    } else {
      state.landBitClearedByLandMode = false;
    }
    state.overrides = {};
    state.processErrors = [];
    state.preflightResult = null;
  }

  function renderProfilesBar() {
    const mount = document.getElementById("profiles-bar-mount");
    if (!mount) return;
    const profiles = state.profiles || [];
    const noticeHtml = state.profileNotice
      ? `<div class="banner banner-${state.profileNotice.kind}" style="margin-top:10px;margin-bottom:0;">${escapeHtml(state.profileNotice.text)}</div>`
      : "";

    mount.innerHTML = `
      <details class="panel" id="profiles-details"${(state.profilesOpen || state.profileNotice) ? " open" : ""}>
        <summary>${escapeHtml(t("profiles.title"))}</summary>
        <div class="panel-body">
          <p class="section-sub" style="margin-top:0;">${escapeHtml(t("profiles.hint"))}</p>
          <div class="form-grid" style="align-items:end;">
            <div class="field">
              <label for="profile-select">${escapeHtml(t("profiles.pick"))}</label>
              <div class="input-with-btn">
                <select id="profile-select">
                  <option value="">${escapeHtml(t("profiles.none"))}</option>
                  ${profiles.map((p) => `<option value="${escapeHtml(p.name)}"${state.selectedProfile === p.name ? " selected" : ""}>${escapeHtml(p.name)} (${escapeHtml(p.sensor || "auto")} · ${escapeHtml(p.landmask || "mask")})</option>`).join("")}
                </select>
                <button type="button" class="btn btn-sm" id="profile-load-btn" ${state.selectedProfile ? "" : "disabled"}>${escapeHtml(t("profiles.load"))}</button>
                <button type="button" class="btn btn-danger btn-sm" id="profile-delete-btn" ${state.selectedProfile ? "" : "disabled"}>${escapeHtml(t("profiles.delete"))}</button>
              </div>
            </div>
            <div class="field">
              <label for="profile-name-input">${escapeHtml(t("profiles.save"))}</label>
              <div class="input-with-btn">
                <input type="text" id="profile-name-input" value="${escapeHtml(state.profileNameDraft)}" placeholder="${escapeHtml(t("profiles.name_ph"))}">
                <button type="button" class="btn btn-primary btn-sm" id="profile-save-btn">${escapeHtml(t("profiles.save"))}</button>
              </div>
            </div>
          </div>
          ${noticeHtml}
        </div>
      </details>
    `;

    const profDet = document.getElementById("profiles-details");
    if (profDet) {
      profDet.addEventListener("toggle", () => { state.profilesOpen = profDet.open; });
    }
    document.getElementById("profile-select").addEventListener("change", (e) => {
      state.selectedProfile = e.target.value;
      renderProfilesBar();
    });
    document.getElementById("profile-name-input").addEventListener("input", (e) => {
      state.profileNameDraft = e.target.value;
    });
    document.getElementById("profile-load-btn").addEventListener("click", async () => {
      if (!state.selectedProfile) return;
      try {
        const res = await apiJson(`/api/profiles/${encodeURIComponent(state.selectedProfile)}`);
        applyFormConfig(res.data, false);
        state.processNotice = "";
        state.profileNotice = { kind: "ok", text: t("profiles.loaded", { name: res.name }) };
        renderMainContent();
      } catch (err) {
        state.profileNotice = { kind: "err", text: err.detail || err.message };
        renderProfilesBar();
      }
    });
    document.getElementById("profile-save-btn").addEventListener("click", async () => {
      const name = (state.profileNameDraft || state.selectedProfile || "").trim();
      if (!name) return;
      try {
        const res = await apiJson("/api/profiles", {
          method: "POST",
          body: JSON.stringify({ name, data: exportFormProfile() }),
        });
        state.profiles = res.profiles || [];
        state.selectedProfile = res.name || name;
        state.profileNameDraft = "";
        state.profileNotice = { kind: "ok", text: t("profiles.saved", { name: state.selectedProfile }) };
        renderProfilesBar();
      } catch (err) {
        state.profileNotice = { kind: "err", text: err.detail || err.message };
        renderProfilesBar();
      }
    });
    document.getElementById("profile-delete-btn").addEventListener("click", async () => {
      if (!state.selectedProfile) return;
      const target = state.selectedProfile;
      try {
        const res = await apiJson(`/api/profiles/${encodeURIComponent(target)}`, { method: "DELETE" });
        state.profiles = res.profiles || [];
        state.selectedProfile = "";
        state.profileNotice = { kind: "info", text: t("profiles.deleted", { name: target }) };
        renderProfilesBar();
      } catch (err) {
        state.profileNotice = { kind: "err", text: err.detail || err.message };
        renderProfilesBar();
      }
    });
  }

  function renderRunPanel() {
    const mount = document.getElementById("run-panel-mount");
    if (!mount) return;
    const errsHtml = state.processErrors.length
      ? `<div class="banner banner-err" style="margin-bottom:8px;">
          <div class="run-banner-head">
            <div style="min-width:0;flex:1;">
              ${state.processErrors.map((e) => `<div class="markdown-block" style="margin-bottom:4px;">${renderMarkdown(e)}</div>`).join("")}
            </div>
            <button type="button" class="banner-close-btn" id="run-dismiss-errors" aria-label="${escapeHtml(t("preflight.dismiss"))}" title="${escapeHtml(t("preflight.dismiss"))}">×</button>
          </div>
        </div>`
      : "";
    const noticeHtml = state.processNotice
      ? `<div class="banner banner-info" style="margin-bottom:8px;">
          <div class="run-banner-head">
            <span>${escapeHtml(state.processNotice)}</span>
            <button type="button" class="banner-close-btn" id="run-dismiss-notice" aria-label="${escapeHtml(t("preflight.dismiss"))}" title="${escapeHtml(t("preflight.dismiss"))}">×</button>
          </div>
        </div>`
      : "";

    let preflightHtml = "";
    if (state.preflightResult) {
      const pf = state.preflightResult;
      const hasErr = !pf.ok || pf.results.some((r) => !r.ok);
      const hasWarn = pf.low_disk || pf.results.some((r) => (r.warnings || []).length > 0);
      const kind = hasErr ? "err" : (hasWarn ? "warn" : "ok");
      const headline = hasErr
        ? t("preflight.has_errors")
        : (hasWarn ? t("preflight.has_warnings") : t("preflight.ok_all", { n: pf.results.length }));
      const sysNotes = [];
      if (pf.auxdata_ok === false) {
        const probs = (pf.auxdata_problems || []).join(", ") || "unknown";
        sysNotes.push(`<div style="color:var(--err);font-size:12.5px;margin-top:6px;">× ${escapeHtml(t("preflight.auxdata_bad", { problems: probs }))}</div>`);
      }
      if (pf.low_disk) {
        sysNotes.push(`<div style="color:var(--warn);font-size:12.5px;margin-top:6px;">! ${escapeHtml(t("process.low_disk", { mb: pf.free_space_mb ?? 0 }))}</div>`);
      }
      const itemsHtml = pf.results.map((r) => {
        const errs = (r.errors || []).map((e) => `<div style="color:var(--err);">× ${escapeHtml(e)}</div>`).join("");
        const warns = (r.warnings || []).map((w) => `<div style="color:var(--warn);">! ${escapeHtml(w)}</div>`).join("");
        const infos = (r.info || []).map((inf) => `<div style="color:var(--text-muted);">✓ ${escapeHtml(inf)}</div>`).join("");
        return `
          <div style="margin-top:8px;padding-top:8px;border-top:1px solid rgba(0,0,0,0.08);">
            <strong class="mono">${escapeHtml(r.input_name || r.input)}</strong>
            <div style="font-size:12.5px;margin-top:4px;">${infos}${warns}${errs}</div>
          </div>
        `;
      }).join("");
      preflightHtml = `
        <div class="banner banner-${kind}" style="margin-bottom:10px;">
          <div class="run-banner-head">
            <strong>${escapeHtml(headline)}</strong>
            <button type="button" class="banner-close-btn" id="run-dismiss-preflight" aria-label="${escapeHtml(t("preflight.dismiss"))}" title="${escapeHtml(t("preflight.dismiss"))}">×</button>
          </div>
          ${sysNotes.join("")}
          ${itemsHtml}
        </div>
      `;
    }

    const execSummary = state.execMode === "parallel"
      ? `${t("exec.parallel")} (${state.maxWorkers})`
      : t("exec.serial");
    const pfBadge = state.preflightResult
      ? (state.preflightResult.ok && !state.preflightResult.results.some((r) => !r.ok)
          ? `<span class="badge badge-ok">${escapeHtml(t("preflight.badge_ok"))}</span>`
          : `<span class="badge badge-err">${escapeHtml(t("preflight.badge_err"))}</span>`)
      : "";

    mount.innerHTML = `
      <div class="run-bar-inner">
        <div class="run-bar-notices">
          ${errsHtml}
          ${noticeHtml}
          ${preflightHtml}
        </div>
        <div class="run-bar-row">
          <div class="run-bar-summary">
            <strong>${escapeHtml(t("process.selected_count", { n: state.selectedProducts.length }))}</strong>
            <span>·</span>
            <span>${escapeHtml(execSummary)}</span>
            ${pfBadge}
          </div>
          <div class="btn-row">
            <button type="button" class="btn" id="preflight-check-btn" ${state.selectedProducts.length === 0 || state.preflightBusy ? "disabled" : ""}>
              ${escapeHtml(state.preflightBusy ? t("preflight.checking") : t("preflight.btn"))}
            </button>
            <button type="button" class="btn btn-primary btn-lg" id="run-polymer-btn" ${state.selectedProducts.length === 0 ? "disabled" : ""}>
              ${escapeHtml(t("process.run"))}
            </button>
          </div>
        </div>
      </div>
    `;

    const dismissErr = document.getElementById("run-dismiss-errors");
    if (dismissErr) dismissErr.addEventListener("click", () => { state.processErrors = []; renderRunPanel(); });
    const dismissNotice = document.getElementById("run-dismiss-notice");
    if (dismissNotice) dismissNotice.addEventListener("click", () => { state.processNotice = ""; renderRunPanel(); });
    const dismissPf = document.getElementById("run-dismiss-preflight");
    if (dismissPf) dismissPf.addEventListener("click", () => { state.preflightResult = null; renderRunPanel(); });
    document.getElementById("run-polymer-btn").addEventListener("click", submitEnqueue);
    document.getElementById("preflight-check-btn").addEventListener("click", runPreflightCheck);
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
    let esc = false;
    for (let i = 0; i < txt.length; i++) {
      const ch = txt[i];
      if (inStr) {
        if (esc) esc = false;
        else if (ch === "\\") esc = true;
        else if (ch === "\"") inStr = false;
        continue;
      }
      if (ch === "\"") {
        inStr = true;
      } else if (ch === "{" || ch === "[") {
        depth++;
      } else if (ch === "}" || ch === "]") {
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
      if (!s || !s.includes("=")) continue;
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

  function buildJobsRequestPayload({ requireAncillary = true } = {}) {
    const errs = [];

    if (!state.selectedProducts.length) {
      errs.push(t("process.no_products"));
    }
    if (requireAncillary && !state.ancillary) {
      errs.push(t("process.ancillary_need_choice"));
    }

    const freeMb = (state.inputs && state.inputs.free_space_mb) ?? (state.setup && state.setup.free_space_mb) ?? 0;
    if (requireAncillary && freeMb < 500) {
      errs.push(t("process.low_disk", { mb: freeMb }));
    }

    const creds = (state.setup && state.setup.credentials) || {};
    const prodMap = new Map((state.inputs.products || []).map((p) => [p.name, p]));

    for (const prodName of state.selectedProducts) {
      const p = prodMap.get(prodName);
      const ov = state.overrides[prodName] || {};
      const effAnc = ov.ancillary || state.ancillary;
      if (requireAncillary) {
        if (effAnc === "NASA" && !creds.earthdata) {
          errs.push(t("process.ancillary_missing_creds", { source: "NASA" }));
        }
        if (effAnc === "ERA5" && !creds.cds) {
          errs.push(t("process.ancillary_missing_creds", { source: "ERA5" }));
        }
        if (p && p.missing_companion) {
          errs.push(t("process.prisma_needs_pair", { product: p.name, companion: p.missing_companion }));
        }
        const effSensor = ov.sensor || state.sensor;
        const isPrisma = effSensor === "PRISMA" || (effSensor === "auto" && p && p.detected_sensor === "PRISMA");
        if (isPrisma && !creds.earthdata && !creds.cds) {
          errs.push(t("process.prisma_needs_creds"));
        }
        if (isPrisma && effAnc === "none") {
          errs.push(t("process.prisma_no_climatology"));
        }
      }
    }

    // Build shared l1_kwargs, polymer_kwargs, v5_kwargs
    const l1_kwargs = {};
    const polymer_kwargs = {
      multiprocessing: Number(state.paramValues.multiprocessing ?? -1),
    };
    const v5_kwargs = {};

    try {
      for (const grp of state.schema.PARAM_GROUPS) {
        for (const p of grp.params) {
          if (p.name === "multiprocessing") continue;
          const val = state.paramValues[p.name];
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
              if (JSON.stringify(cur) !== JSON.stringify(p.default) || state.dirtyParams.has(p.name)) {
                v5_kwargs[p.name] = cur;
              }
            } else if (val !== p.default || state.dirtyParams.has(p.name)) {
              v5_kwargs[p.name] = val;
            }
            continue;
          }
          if (!state.cloudmaskEnabled && MASK_MANAGED_ATMOS.has(p.name)) {
            continue;
          }
          if (
            p.name === "BITMASK_INVALID" &&
            !state.dirtyParams.has("BITMASK_INVALID") &&
            (Number(val) | 1) === p.default
          ) {
            continue;
          }
          if (p.type === "json") {
            const parsed = parseJsonOrThrow(p.name, val);
            if (parsed !== null) polymer_kwargs[p.name] = parsed;
          } else if (p.type === "multiselect") {
            const cur = Array.isArray(val) ? val : [];
            if (JSON.stringify(cur) !== JSON.stringify(p.default) || state.dirtyParams.has(p.name)) {
              polymer_kwargs[p.name] = cur;
            }
          } else if (val !== p.default || state.dirtyParams.has(p.name)) {
            if (val !== null && val !== "" && !Number.isNaN(val)) {
              polymer_kwargs[p.name] = val;
            }
          }
        }
      }
    } catch (jsonErr) {
      errs.push(jsonErr.message);
    }

    let jobsPayload = [];
    const v5OnlySet = new Set((state.schema && state.schema.V5_ONLY_SENSORS) || []);
    try {
      const optNum = (v, fallback) => {
        if (v === null || v === undefined || v === "") return fallback;
        const n = Number(v);
        return Number.isFinite(n) ? n : fallback;
      };
      const cleanRegions = (state.customMaskRegions || []).map((r) => ({
        sline: optNum(r.sline, 0),
        eline: optNum(r.eline, -1),
        scol: optNum(r.scol, 0),
        ecol: optNum(r.ecol, -1),
      }));
      const globalProcessLand = state.landmask === "process" || state.processLandExtra;
      jobsPayload = state.selectedProducts.map((prodName) => {
        const prodMeta = prodMap.get(prodName);
        const ov = state.overrides[prodName] || {};
        const ovPk = ov.custom_params ? parseOverrideParams(ov.custom_params) : {};
        const effLandmask = ov.landmask || state.landmask;
        const effProcessLand = effLandmask === "process" || (!ov.landmask && state.processLandExtra);
        const jobPk = { ...polymer_kwargs };
        if ("BITMASK_INVALID" in jobPk && !("BITMASK_INVALID" in ovPk)) {
          const bm = Number(jobPk.BITMASK_INVALID);
          if (effProcessLand && !globalProcessLand) {
            jobPk.BITMASK_INVALID = bm & ~1;
          } else if (!effProcessLand && globalProcessLand) {
            jobPk.BITMASK_INVALID = bm | 1;
          }
        }
        const effJobSensor = (ov.sensor && ov.sensor !== "auto")
          ? ov.sensor
          : (state.sensor && state.sensor !== "auto" ? state.sensor : (prodMeta && prodMeta.detected_sensor) || "auto");
        const rawJobApi = ov.api || state.api;
        const effJobApi = (rawJobApi === "v4" || rawJobApi === "v5")
          ? rawJobApi
          : (v5OnlySet.has(effJobSensor) ? "v5" : "v4");
        if (
          effJobApi === "v5" &&
          v5_kwargs.outputs === "named" &&
          (
            !Array.isArray(v5_kwargs.outputs_names) ||
            !v5_kwargs.outputs_names.length ||
            v5_kwargs.outputs_names.some((n) => typeof n !== "string" || !n.trim())
          )
        ) {
          errs.push(t("process.v5_outputs_named_missing"));
        }
        const rawOutName = state.selectedProducts.length === 1
          ? state.outputName
          : (ov.output_name || "");
        return {
          input: prodName,
          sensor: ov.sensor || state.sensor,
          api: ov.api || state.api,
          fmt: state.fmt,
          resolution: state.resolution,
          ancillary: ov.ancillary || state.ancillary || (requireAncillary ? "none" : "auto"),
          landmask: effLandmask,
          process_land: effProcessLand,
          cloudmask_enabled: state.cloudmaskEnabled,
          gsw_threshold: state.gswThreshold,
          gsw_agg: state.gswAgg,
          external_mask_path: state.externalMaskPath,
          external_mask_var: state.externalMaskVar,
          invert_external_mask: state.invertExternalMask,
          custom_mask_mode: state.customMaskMode,
          custom_mask_regions: cleanRegions,
          preset: state.preset,
          balance_cores: state.balanceCores,
          output_name: rawOutName,
          l1_kwargs,
          polymer_kwargs: jobPk,
          override_kwargs: ovPk,
          v5_kwargs,
          advanced_text: state.advancedText,
        };
      });
    } catch (ovErr) {
      errs.push(ovErr.message);
    }
    return { errs, jobsPayload };
  }

  async function runPreflightCheck() {
    state.processErrors = [];
    state.processNotice = "";
    const { errs, jobsPayload } = buildJobsRequestPayload({ requireAncillary: false });
    if (errs.length) {
      state.processErrors = [...new Set(errs)];
      renderRunPanel();
      return;
    }
    state.preflightBusy = true;
    renderRunPanel();
    try {
      const pf = await apiJson("/api/jobs/preflight", {
        method: "POST",
        body: JSON.stringify({ jobs: jobsPayload }),
      });
      if (pf && Array.isArray(pf.results)) {
        pf.results.forEach((r, idx) => {
          const sent = jobsPayload[idx];
          const prodName = sent && sent.input;
          const ov = (prodName && state.overrides[prodName]) || {};
          if (!ov.ancillary && !state.ancillary) {
            r.warnings = [...(r.warnings || []), t("process.ancillary_need_choice")];
          }
        });
      }
      state.preflightResult = pf;
    } catch (err) {
      state.processErrors = [err.detail || err.message];
    } finally {
      state.preflightBusy = false;
      renderRunPanel();
    }
  }

  async function submitEnqueue() {
    state.processErrors = [];
    state.processNotice = "";
    const { errs, jobsPayload } = buildJobsRequestPayload({ requireAncillary: true });

    if (errs.length) {
      state.processErrors = [...new Set(errs)];
      renderRunPanel();
      return;
    }

    try {
      const res = await apiJson("/api/jobs/enqueue", {
        method: "POST",
        body: JSON.stringify({
          mode: state.execMode,
          max_workers: state.execMode === "serial" ? 1 : state.maxWorkers,
          jobs: jobsPayload,
        }),
      });
      state.lastBatchId = res.batch_id;
      state.batchRows = [];
      state.batchFailedCount = 0;
      state.jobs = res.state;
      state.jobsDrawerOpen = true;
      syncPrevRunning();
      connectSSE();
      renderJobsPanel();
      renderBatchBanner();
      renderRunPanel();
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      state.processErrors = [err.detail || err.message];
      renderRunPanel();
    }
  }

  // ------------------------------------------------------------------ Results Tab
  function renderResultsTab(mount) {
    const files = state.outputs || [];
    if (!files.length) {
      mount.innerHTML = `
        <h2 class="card-title" style="margin-bottom:12px;">${escapeHtml(t("phase.3_4"))}</h2>
        <div class="banner banner-info markdown-block">${renderMarkdown(t("results.none"))}</div>
        <div id="workdirs-panel-mount"></div>
      `;
      renderWorkdirsPanel();
      return;
    }

    const current = files.find((f) => f.name === state.selectedOutput) || files[0];
    state.selectedOutput = current.name;
    const flagNames = Object.keys((state.schema && state.schema.L2_FLAGS) || {});
    const geotiffHref = `/api/outputs/${encodeURIComponent(current.name)}/geotiff` +
      (state.previewMode === "var" && state.selectedPreviewVar ? `?var=${encodeURIComponent(state.selectedPreviewVar)}` : "");
    const pngName = `${current.name}${state.previewMode === "flags" ? "_flags" : (state.selectedPreviewVar ? `_${state.selectedPreviewVar}` : "_preview")}.png`;

    mount.innerHTML = `
      <div class="results-split">
        <div class="card">
          <div class="card-header">
            <h2 class="card-title">${escapeHtml(t("phase.3_4"))}</h2>
            <button type="button" class="btn btn-sm" id="res-refresh-btn">${escapeHtml(t("process.refresh"))}</button>
          </div>
          <div class="output-list" role="listbox" aria-label="${escapeHtml(t("results.pick"))}">
            ${files.map((f) => `
              <button type="button" class="output-row${f.name === current.name ? " selected" : ""}" data-output-name="${escapeHtml(f.name)}">
                <div class="output-row-name">${escapeHtml(f.name)}</div>
                <div class="output-row-meta">${escapeHtml(String(f.size_mb))} MB · ${escapeHtml(f.mtime || "")}</div>
              </button>
            `).join("")}
          </div>
          <div class="btn-row" style="flex-direction:column;align-items:stretch;">
            <a class="btn btn-primary" href="/api/outputs/${encodeURIComponent(current.name)}/download" download>
              ${escapeHtml(t("results.download"))}
            </a>
            <a class="btn" href="${geotiffHref}" download>
              ${escapeHtml(t("results.export_geotiff"))}
            </a>
          </div>
          ${current.size_mb > 500 ? `<div class="banner banner-warn markdown-block" style="margin-top:10px;margin-bottom:0;">${renderMarkdown(t("results.too_big", { size: current.size_mb }))}</div>` : ""}
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">${escapeHtml(t("results.preview_header"))}</h3>
              <p class="section-sub" style="margin:2px 0 0;">${escapeHtml(t("results.preview_hint"))}</p>
            </div>
          </div>
          <div class="form-grid" style="align-items:end;">
            <div class="field">
              <label for="res-mode-select">${escapeHtml(t("results.preview_mode"))}</label>
              <select id="res-mode-select">
                <option value="var"${state.previewMode === "var" ? " selected" : ""}>${escapeHtml(t("results.mode_var"))}</option>
                <option value="flags"${state.previewMode === "flags" ? " selected" : ""}>${escapeHtml(t("results.mode_flags"))}</option>
              </select>
            </div>
            ${state.previewMode === "var" ? `
              <div class="field">
                <label for="res-var-select">${escapeHtml(t("results.variable"))}</label>
                <select id="res-var-select">
                  <option value=""${state.selectedPreviewVar === "" ? " selected" : ""}>${escapeHtml(t("results.auto"))}</option>
                  ${state.outputVars.map((v) => `<option value="${escapeHtml(v)}"${state.selectedPreviewVar === v ? " selected" : ""}>${escapeHtml(v)}</option>`).join("")}
                </select>
              </div>
            ` : `
              <div class="field">
                <label for="res-flag-select">${escapeHtml(t("results.flag_label"))}</label>
                <select id="res-flag-select">
                  <option value=""${state.selectedPreviewFlag === "" ? " selected" : ""}>${escapeHtml(t("results.flag_summary"))}</option>
                  ${flagNames.map((fn) => `<option value="${escapeHtml(fn)}"${state.selectedPreviewFlag === fn ? " selected" : ""}>${escapeHtml(fn)}</option>`).join("")}
                </select>
              </div>
            `}
            <div class="btn-row">
              <button type="button" class="btn btn-primary" id="res-preview-btn" ${state.previewLoading ? "disabled" : ""}>
                ${escapeHtml(state.previewLoading ? t("results.generating") : t("results.preview_make"))}
              </button>
              ${state.previewUrl ? `<a class="btn" href="${state.previewUrl}" download="${escapeHtml(pngName)}">${escapeHtml(t("results.download_png"))}</a>` : ""}
            </div>
          </div>
          ${state.previewError ? `<div class="banner banner-warn" style="margin-top:12px;margin-bottom:0;">${escapeHtml(t("process.preview_unavailable", { exc: state.previewError }))}</div>` : ""}
          ${state.previewUrl ? `
            <div class="preview-frame">
              <img src="${state.previewUrl}" alt="${escapeHtml(state.previewCaption || current.name)}">
              ${state.previewCaption ? `<div class="preview-caption">${escapeHtml(state.previewCaption)}</div>` : ""}
            </div>
          ` : ""}
        </div>
      </div>

      <div id="workdirs-panel-mount"></div>
    `;

    renderWorkdirsPanel();

    mount.querySelectorAll("[data-output-name]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.selectedOutput = btn.dataset.outputName;
        state.selectedPreviewVar = "";
        state.previewCaption = "";
        state.previewError = "";
        if (state.previewUrl) {
          URL.revokeObjectURL(state.previewUrl);
          state.previewUrl = "";
        }
        loadOutputVars(state.selectedOutput);
      });
    });
    document.getElementById("res-refresh-btn").addEventListener("click", refreshOutputs);
    document.getElementById("res-mode-select").addEventListener("change", (e) => {
      state.previewMode = e.target.value;
      state.previewCaption = "";
      state.previewError = "";
      if (state.previewUrl) {
        URL.revokeObjectURL(state.previewUrl);
        state.previewUrl = "";
      }
      renderMainContent();
    });
    const varSel = document.getElementById("res-var-select");
    if (varSel) {
      varSel.addEventListener("change", (e) => {
        state.selectedPreviewVar = e.target.value;
        renderMainContent();
      });
    }
    const flagSel = document.getElementById("res-flag-select");
    if (flagSel) {
      flagSel.addEventListener("change", (e) => {
        state.selectedPreviewFlag = e.target.value;
      });
    }
    document.getElementById("res-preview-btn").addEventListener("click", generateQuicklook);
  }

  async function generateQuicklook() {
    if (!state.selectedOutput) return;
    state.previewLoading = true;
    state.previewError = "";
    renderMainContent();

    try {
      let endpoint = `/api/outputs/${encodeURIComponent(state.selectedOutput)}/preview`;
      if (state.previewMode === "flags") {
        const qs = state.selectedPreviewFlag ? `?flag=${encodeURIComponent(state.selectedPreviewFlag)}` : "";
        endpoint = `/api/outputs/${encodeURIComponent(state.selectedOutput)}/flags-preview${qs}`;
      } else if (state.selectedPreviewVar) {
        endpoint += `?var=${encodeURIComponent(state.selectedPreviewVar)}`;
      }
      const res = await fetch(endpoint);
      if (!res.ok) {
        let msg = `HTTP ${res.status}`;
        try {
          const j = await res.json();
          if (j && j.detail) msg = j.detail;
        } catch (_) {}
        throw new Error(msg);
      }
      const rawCaption = res.headers.get("X-Preview-Caption") || "";
      let caption = rawCaption;
      try { caption = decodeURIComponent(rawCaption); } catch (_) {}
      const blob = await res.blob();
      if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
      state.previewUrl = URL.createObjectURL(blob);
      state.previewCaption = caption;
    } catch (err) {
      state.previewError = err.message;
    } finally {
      state.previewLoading = false;
      if (state.activeTab === "results") renderMainContent();
    }
  }

  // ------------------------------------------------------------------ Setup Tab & Maintenance
  async function refreshStorageSummary() {
    try {
      state.storageSummary = await apiJson("/api/storage/summary");
      renderMaintenancePanel();
    } catch (_) {}
  }

  function renderMaintenancePanel() {
    const mount = document.getElementById("maintenance-panel-mount");
    if (!mount) return;
    const sum = state.storageSummary;
    const anc = (sum && sum.ancillary) || { size_mb: 0, files: 0 };
    const gsw = (sum && sum.gsw_cache) || { size_mb: 0, files: 0 };
    const logs = (sum && sum.run_logs) || { size_mb: 0, files: 0 };
    const anyPicked = state.cleanupTargets.ancillary || state.cleanupTargets.gsw_cache || state.cleanupTargets.run_logs;
    const noticeHtml = state.cleanupNotice
      ? `<div class="banner banner-${state.cleanupNotice.kind}" style="margin-bottom:10px;">${escapeHtml(state.cleanupNotice.text)}</div>`
      : "";

    mount.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${escapeHtml(t("maint.title"))}</h3>
          <button type="button" class="btn btn-sm" id="maint-refresh-btn">${escapeHtml(t("process.refresh"))}</button>
        </div>
        <p class="section-sub">${escapeHtml(t("maint.hint"))}</p>
        ${noticeHtml}
        <div class="form-grid" style="margin-bottom:12px;">
          <label class="check-row">
            <input type="checkbox" data-cleanup-target="ancillary" ${state.cleanupTargets.ancillary ? "checked" : ""}>
            <span><strong>${escapeHtml(t("maint.ancillary"))}</strong><br><span class="field-help">${escapeHtml(t("maint.files_mb", { mb: anc.size_mb, n: anc.files }))}</span></span>
          </label>
          <label class="check-row">
            <input type="checkbox" data-cleanup-target="gsw_cache" ${state.cleanupTargets.gsw_cache ? "checked" : ""}>
            <span><strong>${escapeHtml(t("maint.gsw_cache"))}</strong><br><span class="field-help">${escapeHtml(t("maint.files_mb", { mb: gsw.size_mb, n: gsw.files }))}</span></span>
          </label>
          <label class="check-row">
            <input type="checkbox" data-cleanup-target="run_logs" ${state.cleanupTargets.run_logs ? "checked" : ""}>
            <span><strong>${escapeHtml(t("maint.run_logs"))}</strong><br><span class="field-help">${escapeHtml(t("maint.files_mb", { mb: logs.size_mb, n: logs.files }))}</span></span>
          </label>
        </div>
        <div class="btn-row" style="justify-content:space-between;">
          <button type="button" class="btn btn-danger btn-sm" id="maint-clean-btn" ${!anyPicked || state.cleanupBusy ? "disabled" : ""}>
            ${escapeHtml(t("maint.cleanup_btn"))}
          </button>
          <a class="btn btn-sm" href="/api/diagnostics/bundle" download>
            ${escapeHtml(t("maint.diag_btn"))}
          </a>
        </div>
        <p class="field-help" style="margin:8px 0 0;">${escapeHtml(t("maint.diag_hint"))}</p>
      </div>
    `;

    document.getElementById("maint-refresh-btn").addEventListener("click", refreshStorageSummary);
    mount.querySelectorAll("[data-cleanup-target]").forEach((cb) => {
      cb.addEventListener("change", () => {
        state.cleanupTargets[cb.dataset.cleanupTarget] = cb.checked;
        renderMaintenancePanel();
      });
    });
    document.getElementById("maint-clean-btn").addEventListener("click", async () => {
      const targets = Object.entries(state.cleanupTargets).filter(([, v]) => v).map(([k]) => k);
      if (!targets.length) return;
      state.cleanupBusy = true;
      state.cleanupNotice = null;
      renderMaintenancePanel();
      try {
        const res = await apiJson("/api/storage/cleanup", {
          method: "POST",
          body: JSON.stringify({ targets }),
        });
        state.storageSummary = res.summary || state.storageSummary;
        state.cleanupTargets = { ancillary: false, gsw_cache: false, run_logs: false };
        state.cleanupNotice = {
          kind: "ok",
          text: t("maint.cleaned", { n: res.deleted_files || 0, mb: res.freed_mb || 0 }),
        };
        if (state.setup && res.summary && res.summary.free_space_mb != null) {
          state.setup.free_space_mb = res.summary.free_space_mb;
          renderSidebarResources();
        }
      } catch (err) {
        state.cleanupNotice = { kind: "err", text: err.detail || err.message };
      } finally {
        state.cleanupBusy = false;
        renderMaintenancePanel();
      }
    });
  }

  function renderSetupTab(mount) {
    mount.innerHTML = `
      <div class="banner banner-info markdown-block">${renderMarkdown(t("config.intro"))}</div>
      <div id="aux-panel-mount"></div>
      <div id="creds-panel-mount"></div>
      <div id="workdirs-panel-mount"></div>
      <div id="maintenance-panel-mount"></div>
    `;
    renderAuxPanel();
    renderCredsPanel();
    renderWorkdirsPanel();
    renderMaintenancePanel();
    if (!state.storageSummary) refreshStorageSummary();
  }

  // ------------------------------------------------------------------ History Tab
  async function loadHistoryRunConfig(runId) {
    state.historyNotice = null;
    try {
      const res = await apiJson(`/api/jobs/${encodeURIComponent(runId)}/config`);
      applyFormConfig(res.cfg, true);
      state.profileNotice = null;
      state.processNotice = t("history.loaded_notice", { id: runId });
      state.activeTab = "process";
      renderSidebar();
      renderMainArea();
    } catch (_) {
      state.historyNotice = { kind: "warn", text: t("history.load_missing") };
      renderMainContent();
    }
  }

  function renderHistoryTab(mount) {
    const qFilter = (state.historyFilter || "").trim().toLowerCase();
    const rows = [...(state.history || [])].filter((r) => {
      if (!qFilter) return true;
      return [r.input, r.sensor, r.api, r.result, r.output, r.error]
        .some((v) => String(v || "").toLowerCase().includes(qFilter));
    });
    const key = state.historySortKey;
    const dir = state.historySortAsc ? 1 : -1;

    rows.sort((a, b) => {
      const va = a[key] ?? "";
      const vb = b[key] ?? "";
      if (typeof va === "number" && typeof vb === "number") return (va - vb) * dir;
      return String(va).localeCompare(String(vb)) * dir;
    });

    const cols = [
      { key: "when", label: t("history.col.when") },
      { key: "input", label: t("history.col.input") },
      { key: "sensor", label: t("history.col.sensor") },
      { key: "format", label: t("history.col.format") },
      { key: "duration_s", label: t("history.col.duration_s") },
      { key: "result", label: t("history.col.result") },
      { key: "output", label: t("history.col.output") },
      { key: "version", label: t("history.col.version") },
    ];

    const outNames = new Set((state.outputs || []).map((f) => f.name));
    const activeEl = document.activeElement;
    const focusedFilter = activeEl && activeEl.id === "hist-filter-input";
    const filterSelStart = focusedFilter ? activeEl.selectionStart : null;
    const filterSelEnd = focusedFilter ? activeEl.selectionEnd : null;

    mount.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">${escapeHtml(t("tab.history"))}</h2>
          <div class="btn-row">
            <input type="text" id="hist-filter-input" value="${escapeHtml(state.historyFilter)}" placeholder="${escapeHtml(t("history.search_ph"))}" style="width:220px;">
            <button type="button" class="btn btn-sm" id="hist-refresh-btn">${escapeHtml(t("process.refresh"))}</button>
          </div>
        </div>
        ${state.historyNotice ? `<div class="banner banner-${state.historyNotice.kind}" style="margin-bottom:10px;">${escapeHtml(state.historyNotice.text)}</div>` : ""}
        ${!rows.length
          ? `<p class="section-sub" style="margin:0;">${escapeHtml(t("history.empty"))}</p>`
          : `<div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr>
                    ${cols.map((c) => `
                      <th class="sortable" data-sort="${escapeHtml(c.key)}">
                        ${escapeHtml(c.label)}${key === c.key ? (state.historySortAsc ? " ↑" : " ↓") : ""}
                      </th>
                    `).join("")}
                    <th>${escapeHtml(t("history.col.actions"))}</th>
                  </tr>
                </thead>
                <tbody>
                  ${rows.map((r) => {
                    const isOk = r.result === "ok";
                    const rcMatch = String(r.result || "").match(/\((\d+)\)/);
                    const resText = isOk ? t("history.result.ok") : t("history.result.error", { rc: rcMatch ? rcMatch[1] : 1 });
                    const inName = String(r.input || "").split("/").pop();
                    const outBase = r.output ? String(r.output).split("/").pop() : "";
                    const outCell = outBase
                      ? (outNames.has(outBase)
                          ? `<a href="/api/outputs/${encodeURIComponent(outBase)}/download" download class="mono">${escapeHtml(outBase)}</a>`
                          : `<span class="mono">${escapeHtml(outBase)}</span>`)
                      : (r.error ? `<span style="color:var(--err);">${escapeHtml(r.error)}</span>` : "–");

                    return `
                      <tr>
                        <td style="white-space:nowrap;">${escapeHtml(r.when || "")}</td>
                        <td class="mono">${escapeHtml(inName)}</td>
                        <td>${escapeHtml(r.sensor || "")}${r.api ? ` <span class="badge">${escapeHtml(r.api)}</span>` : ""}</td>
                        <td>${escapeHtml(r.format || "")}</td>
                        <td>${escapeHtml(String(r.duration_s ?? ""))}</td>
                        <td><span class="badge ${isOk ? "badge-ok" : "badge-err"}">${escapeHtml(resText)}</span></td>
                        <td>${outCell}</td>
                        <td class="mono">${escapeHtml(r.version || "")}</td>
                        <td>${r.run_id ? `<button type="button" class="btn btn-sm" data-load-cfg="${escapeHtml(r.run_id)}">${escapeHtml(t("history.load_cfg"))}</button>` : "–"}</td>
                      </tr>
                    `;
                  }).join("")}
                </tbody>
              </table>
            </div>`
        }
      </div>
    `;

    const filterInp = document.getElementById("hist-filter-input");
    if (filterInp) {
      if (focusedFilter) {
        filterInp.focus();
        const sPos = filterSelStart != null ? filterSelStart : filterInp.value.length;
        const ePos = filterSelEnd != null ? filterSelEnd : sPos;
        filterInp.setSelectionRange(sPos, ePos);
      }
      filterInp.addEventListener("input", () => {
        state.historyFilter = filterInp.value;
        renderHistoryTab(mount);
      });
    }
    document.getElementById("hist-refresh-btn").addEventListener("click", refreshHistory);
    mount.querySelectorAll("[data-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const k = th.dataset.sort;
        if (state.historySortKey === k) state.historySortAsc = !state.historySortAsc;
        else {
          state.historySortKey = k;
          state.historySortAsc = false;
        }
        renderMainContent();
      });
    });
    mount.querySelectorAll("[data-load-cfg]").forEach((btn) => {
      btn.addEventListener("click", () => loadHistoryRunConfig(btn.dataset.loadCfg));
    });
  }

  // ------------------------------------------------------------------ Guide Tab
  function renderGuideTab(mount) {
    mount.innerHTML = `
      <div class="card">
        <div class="markdown-block" style="margin-bottom:14px;">${renderMarkdown(t("guide.intro"))}</div>
        <h3 class="card-title" style="margin-bottom:8px;">${escapeHtml(t("guide.first_header"))}</h3>
        <div class="markdown-block" style="margin-bottom:18px;">${renderMarkdown(t("guide.first_body"))}</div>
        <h3 class="card-title" style="margin-bottom:8px;">${escapeHtml(t("guide.update_header"))}</h3>
        <div class="markdown-block" style="margin-bottom:18px;">${renderMarkdown(t("guide.update_body"))}</div>
        <h3 class="card-title" style="margin-bottom:8px;">${escapeHtml(t("guide.about_header"))}</h3>
        <div class="markdown-block">${renderMarkdown(t("guide.about_body"))}</div>
      </div>
    `;
  }

  // ------------------------------------------------------------------ Boot
  window.addEventListener("DOMContentLoaded", async () => {
    try {
      await loadAllData();
      render();
      connectSSE();
    } catch (err) {
      document.getElementById("app-root").innerHTML = `
        <div class="gate-wrap">
          <div class="banner banner-err">${escapeHtml(err.message)}</div>
        </div>
      `;
    }
  });
})();
