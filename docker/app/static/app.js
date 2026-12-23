/*
 * Polymer Web GUI — single-page client for the FastAPI backend (server.py).
 *
 * A guided, workflow-first interface served at "/".
 *
 * Logical flow:  Overview → Setup (once) → New correction (5-step wizard)
 *                → Activity (live queue + history) → Results (quicklook & export)
 *
 * Every user-facing string goes through t() (keys defined in docker/app/i18n.py).
 */
(() => {
  "use strict";

  // ============================================================ constants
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
    rod_version: "rod_version.",
    split_bands: "split_bands.",
    dem: "dem.",
    outputs: "v5_mode.",
    outputs_tags: "v5_tag.",
    firstguess_method: "firstguess.",
  };

  // Curated presets from polymer/params.py.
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

  // Parameters edited in the Masks step rather than in the parameter groups.
  const MASK_MANAGED_ATMOS = new Set(["thres_Rcloud", "thres_Rcloud_std", "band_cloudmask"]);
  const MASK_MANAGED_OPT = new Set(["BITMASK_INVALID", "BITMASK_REJECT"]);

  const STORE = {
    draft: "polymer_draft_v1",
    theme: "polymer_theme",
    batch: "polymer_last_batch",
  };

  // Only used when /api/bootstrap fails, i.e. before the i18n bundle is available.
  const BOOT_RELOAD_LABEL = { en: "Reload", it: "Ricarica" };

  const VIEWS = ["overview", "setup", "run", "activity", "results", "guide", "faq", "settings"];
  const STEPS = ["scenes", "essentials", "masks", "tuning", "review"];
  const NON_PREFLIGHT_FIELDS = new Set(["execMode", "maxWorkers", "balanceCores"]);

  // ============================================================ storage helpers
  function lsGet(key, fallback) {
    try {
      const v = localStorage.getItem(key);
      return v === null ? fallback : v;
    } catch (_) {
      return fallback;
    }
  }

  function lsSet(key, value) {
    try {
      if (value === null || value === undefined) localStorage.removeItem(key);
      else localStorage.setItem(key, value);
    } catch (_) {}
  }

  // ============================================================ state
  function defaultForm() {
    return {
      selectedProducts: [],
      overrides: {}, // product -> { sensor, api, ancillary, landmask, output_name, custom_params }
      execMode: "serial",
      maxWorkers: 2,
      balanceCores: true,
      sensor: "auto",
      api: "auto",
      fmt: "netcdf4",
      exportEnvi: false,
      postprocessOlci: false,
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
    };
  }

  const state = {
    lang: "en",
    languages: { en: "English", it: "Italiano" },
    strings: {},
    schema: null,
    setup: null,
    jobs: null,
    resourceSettings: { max_cores: 2, max_ram_gb: null, default_multiprocessing: 2, hw_cpus: 2, hw_ram_gb: null },
    resDraft: null,
    resSaving: false,
    exportBusy: {},
    jobLogSeq: {},
    sseFailures: 0,
    previewName: "",
    copyTimer: null,
    uploaderOpen: null,
    modalReturnFocus: null,
    folderBrowserGen: 0,
    profiles: [],
    inputs: { products: [], mask_candidates: [], masks: [], free_space_mb: 0 },
    masks: [],
    outputs: [],
    history: [],
    licenceText: "",
    licenceChecked: false,
    update: null,
    updateChecking: false,
    updateDismissed: false,
    benchmark: null,
    benchmarkBusy: false,
    benchmarkApplying: false,

    route: { view: "overview", step: "scenes", tab: "live" },
    navOpen: false,
    theme: lsGet(STORE.theme, "auto"),

    // Correction form (the same structure is stored in saved profiles)
    f: defaultForm(),
    productFilter: "",
    openGroups: new Set(),
    closedGroups: new Set(),

    // Review & launch
    preflight: null,
    preflightBusy: false,
    preflightGen: 0,
    launchBusy: false,
    launchErrors: [],

    // Uploads
    uploadFiles: [],
    uploadProgress: null,
    uploadMessages: [],
    maskUploadMessages: [],

    // Jobs & batches
    lastBatchId: lsGet(STORE.batch, "") || null,
    batchRows: [],
    batchFailedCount: 0,
    chimePlayed: new Set(),
    openJobLogs: new Set(),
    jobLogCache: {},
    prevRunningIds: new Set(),
    prevAuxRunning: false,

    // Setup
    // Credential fields being typed: kept here so background re-renders never wipe them.
    credDraft: { nasaMode: null, nasaUser: null, nasaPass: "", nasaToken: "", cdsKey: "" },
    nasaTest: null,
    cdsTest: null,
    auxLogOpen: false,
    storage: null,
    cleanup: { ancillary: false, gsw_cache: false, run_logs: false },
    cleanupBusy: false,
    copiedKey: null,

    // Modals
    modal: null,
    workdirDraft: { input_dir: "", output_dir: "" },
    workdirRoot: "input",
    folderBrowser: { root: "input", sub: "", host_path: "", container_path: "", subdirs: [], loading: false, error: "" },
    newFolderName: "",
    profileNameDraft: "",
    shutdownQuitDesktop: false,
    shutdownCloseTab: false,
    shutdownTabBlocked: false,
    shutdownBusy: false,
    shutdownError: "",
    shutdownDone: false,

    // Results
    selectedOutput: "",
    outputVars: [],
    outputVarsGen: 0,
    outputFilter: "",
    previewMode: "var",
    previewVar: "",
    previewFlag: "",
    previewNorthUp: false,
    previewUrl: "",
    previewCaption: "",
    previewIsNorthUp: false,
    previewLoading: false,
    previewError: "",
    previewGen: 0,

    // History
    historyFilter: "",
    historySortKey: "when",
    historySortAsc: false,

    // Plumbing
    sse: null,
    sseBatchId: null,
    sseRetryTimer: null,
    draftTimer: null,
  };

  let pendingConfirm = null;

  // ============================================================ i18n, escaping, markdown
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

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function inlineMd(escaped) {
    const tokens = [];
    // Code spans first: nothing inside them is a link or emphasis.
    let s = escaped.replace(/\u0000/g, "").replace(/`([^`]+)`/g, (_, code) => {
      tokens.push(`<code>${code}</code>`);
      return `\u0000LINK${tokens.length - 1}\u0000`;
    });
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label, url) => {
      const idx = tokens.length;
      tokens.push(`<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`);
      return `\u0000LINK${idx}\u0000`;
    });
    s = s.replace(/(https?:\/\/[^\s<]+)/g, (url) => {
      // Escaped quotes and brackets after the address are not part of it.
      const clean = url.replace(/(?:&quot;|&#39;|&lt;|&gt;|[.,;!?)])+$/, "");
      const trail = url.slice(clean.length);
      const idx = tokens.length;
      tokens.push(`<a href="${clean}" target="_blank" rel="noopener noreferrer">${clean}</a>`);
      return `\u0000LINK${idx}\u0000${trail}`;
    });
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/(^|[^*])\*([^*]+)\*/g, "$1<em>$2</em>");
    // Twice: a link label may itself hold a code span.
    for (let i = 0; i < 2; i += 1) s = s.replace(/\u0000LINK(\d+)\u0000/g, (_, idx) => tokens[Number(idx)]);
    return s;
  }

  function md(text) {
    const lines = esc(text || "").split("\n");
    const html = [];
    let listType = null;
    let para = [];
    const flushPara = () => {
      if (para.length) {
        html.push(`<p>${para.map(inlineMd).join("<br>")}</p>`);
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
      if (ol || ul) {
        flushPara();
        const want = ol ? "ol" : "ul";
        if (listType !== want) {
          closeList();
          html.push(`<${want}>`);
          listType = want;
        }
        html.push(`<li>${inlineMd(ol ? ol[2] : ul[1])}</li>`);
      } else {
        closeList();
        para.push(trimmed);
      }
    }
    flushPara();
    closeList();
    return html.join("");
  }

  // ============================================================ formatting
  function fmtDuration(sec) {
    const total = Math.max(0, Math.round(Number(sec) || 0));
    if (total < 60) return `${total}s`;
    if (total < 3600) return `${Math.floor(total / 60)}m ${total % 60}s`;
    return `${Math.floor(total / 3600)}h ${Math.floor((total % 3600) / 60)}m`;
  }

  function fmtSizeMb(mb) {
    const n = Number(mb) || 0;
    if (n >= 1024) return `${(n / 1024).toFixed(1)} GB`;
    if (n >= 10) return `${Math.round(n)} MB`;
    return `${n.toFixed(1)} MB`;
  }

  function fmtWhen(iso) {
    if (!iso) return "";
    return String(iso).replace("T", " ").slice(0, 16);
  }

  // `ts` is epoch seconds (update check) or an ISO-8601 string (benchmark).
  function fmtCheckedTs(ts) {
    let d = null;
    if (typeof ts === "number" && Number.isFinite(ts) && ts > 0) d = new Date(ts * 1000);
    else if (typeof ts === "string" && ts.trim()) d = new Date(ts);
    if (!d || Number.isNaN(d.getTime())) return t("ui.settings.upd_never");
    try {
      return d.toLocaleString();
    } catch (_) {
      return t("ui.settings.upd_never");
    }
  }

  function baseName(p) {
    return String(p || "").replace(/\\/g, "/").split("/").pop();
  }

  function optionLabel(paramName, opt) {
    const prefix = PARAM_PREFIX[paramName];
    return prefix ? t(`${prefix}${String(opt)}`) : String(opt);
  }

  function landmaskLabel(code) {
    return ["mask", "process", "gsw"].includes(code) ? t(`landmask.${code}`) : code;
  }

  function apiLabel(code) {
    return ["auto", "v4", "v5"].includes(code) ? t(`api.${code}`) : code;
  }

  function fmtLabel(code) {
    return ["hdf4", "netcdf4"].includes(code) ? t(`fmt.${code}`) : code;
  }

  function presetLabel(code) {
    return ["none", "v3_5", "minabs2_OLCI", "minabs2_MSI"].includes(code) ? t(`preset.${code}`) : code;
  }

  function ancillaryLabel(code) {
    return ["NASA", "ERA5", "ECMWFT", "none", "auto"].includes(code) ? t(`ancillary.${code}`) : code;
  }

  function phaseLabel(phase) {
    const map = {
      reading: "run.phase_reading",
      meteo: "run.phase_meteo",
      starting: "run.phase_starting",
      processing: "run.phase_processing",
    };
    return t(map[phase] || "run.phase_download");
  }

  // FastAPI validation errors come as a list of {loc, msg} objects.
  function detailText(detail) {
    if (!detail) return "";
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail.map((d) => {
        const where = ((d && d.loc) || []).filter((x) => x !== "body" && x !== "query").join(".");
        return `${where ? `${where}: ` : ""}${(d && d.msg) || JSON.stringify(d)}`;
      }).join("; ");
    }
    return detail.msg || JSON.stringify(detail);
  }

  function serverDetail(rawDetail) {
    const detail = detailText(rawDetail);
    if (!detail) return "";
    const known = [
      "folders.invalid.chars",
      "folders.invalid.relative",
      "folders.invalid.root",
      "folders.invalid.system",
      "folders.invalid.parent",
      "config.cred_invalid_chars",
      "config.nasa_need_both",
      "config.nasa_need_token",
      "config.cds_need_key",
    ];
    return known.includes(detail) ? t(detail) : String(detail);
  }

  // ============================================================ icons
  const ICONS = {
    overview: '<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
    setup: '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>',
    run: '<path d="M12 2v4"/><path d="M12 18v4"/><path d="M4.9 4.9l2.8 2.8"/><path d="M16.3 16.3l2.8 2.8"/><path d="M2 12h4"/><path d="M18 12h4"/><circle cx="12" cy="12" r="4"/>',
    activity: '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
    results: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>',
    guide: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z"/><path d="M4 19.5V21h16"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
    faq: '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    power: '<path d="M18.36 6.64a9 9 0 1 1-12.73 0"/><line x1="12" y1="2" x2="12" y2="12"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/>',
    moon: '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>',
    auto: '<circle cx="12" cy="12" r="9"/><path d="M12 3v18" /><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/>',
    check: '<polyline points="20 6 9 17 4 12"/>',
    x: '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
    alert: '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>',
    download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
    folder: '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>',
    menu: '<line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/>',
    refresh: '<polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>',
    right: '<polyline points="9 18 15 12 9 6"/>',
    left: '<polyline points="15 18 9 12 15 6"/>',
    play: '<polygon points="6 4 20 12 6 20 6 4"/>',
    save: '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/>',
    trash: '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>',
    copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    reset: '<polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/>',
    globe: '<circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
    layers: '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>',
    cloud: '<path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z"/>',
    map: '<polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/>',
    square: '<rect x="3" y="3" width="18" height="18" rx="2" stroke-dasharray="3 3"/>',
    bits: '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/>',
    cpu: '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/>',
    sliders: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    list: '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>',
    key: '<path d="M21 2l-2 2m-7.61 7.61a5.5 5.5 0 1 1-7.778 7.778 5.5 5.5 0 0 1 7.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4"/>',
    database: '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>',
    tool: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
    search: '<circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
    external: '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/>',
  };

  // Flags are inline SVG (flag emoji are not drawn on Windows).
  const FLAGS = {
    en: '<rect width="60" height="40" fill="#012169"/><path d="M0 0L60 40M60 0L0 40" stroke="#fff" stroke-width="8"/><path d="M0 0L60 40M60 0L0 40" stroke="#C8102E" stroke-width="3"/><path d="M30 0v40M0 20h60" stroke="#fff" stroke-width="12"/><path d="M30 0v40M0 20h60" stroke="#C8102E" stroke-width="7"/>',
    it: '<rect width="20" height="40" fill="#009246"/><rect x="20" width="20" height="40" fill="#fff"/><rect x="40" width="20" height="40" fill="#CE2B37"/>',
  };

  function flag(code) {
    const body = FLAGS[code];
    return body
      ? `<svg class="flag" viewBox="0 0 60 40" width="21" height="14" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${body}</svg>`
      : "";
  }

  const SHORT_LANG = { en: "ENG", it: "ITA" };

  function langSwitch(compact = false) {
    return `
      <div class="lang-switch${compact ? " lang-switch-compact" : ""}" role="group" aria-label="${esc(t("sidebar.language"))}">
        ${Object.entries(state.languages).map(([code, label]) => {
          const text = compact ? (SHORT_LANG[code] || code.toUpperCase()) : label;
          return `
          <button type="button" class="lang-btn${code === state.lang ? " active" : ""}" data-action="lang" data-lang="${esc(code)}"
            lang="${esc(code)}" title="${esc(label)}" aria-label="${esc(label)}" aria-pressed="${code === state.lang}">${flag(code)}<span>${esc(text)}</span></button>`;
        }).join("")}
      </div>
    `;
  }

  function icon(name, size = 16) {
    return `<svg class="ico" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;
  }

  const LOGO = `<svg class="logo" viewBox="0 0 32 32" width="30" height="30" aria-hidden="true">
      <rect x="1" y="1" width="30" height="30" rx="8" class="logo-bg"/>
      <path d="M5 19c3.2 0 3.2-3 6.4-3s3.2 3 6.4 3 3.2-3 6.4-3 3.2 3 3.8 3" class="logo-wave"/>
      <path d="M5 24c3.2 0 3.2-3 6.4-3s3.2 3 6.4 3 3.2-3 6.4-3 3.2 3 3.8 3" class="logo-wave logo-wave-2"/>
      <circle cx="21.5" cy="9.5" r="3.2" class="logo-sun"/>
    </svg>`;

  // ============================================================ HTTP
  async function api(url, opts = {}) {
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
      const detail = detailText(data && data.detail);
      const err = new Error(detail || `HTTP ${res.status}`);
      err.status = res.status;
      err.detail = detail;
      throw err;
    }
    return data;
  }

  // Async Clipboard API first; execCommand fallback for non-secure contexts / denied permission.
  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (_) {}
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const done = document.execCommand("copy");
      ta.remove();
      return done;
    } catch (_) {
      return false;
    }
  }

  function errText(err) {
    return serverDetail((err && (err.detail || err.message)) || String(err));
  }

  // ============================================================ schema helpers
  function allParams() {
    const out = [];
    for (const g of (state.schema && state.schema.PARAM_GROUPS) || []) out.push(...g.params);
    return out;
  }

  function findParamDef(name) {
    return allParams().find((p) => p.name === name) || { name, type: "text", default: null };
  }

  function effectiveMaxCores() {
    const rs = state.resourceSettings || {};
    const hw = (state.jobs && state.jobs.resources && state.jobs.resources.cpu_count) || rs.hw_cpus || 2;
    const maxC = Number(rs.max_cores || hw || 2);
    return Math.max(1, Math.min(maxC, Number(hw || maxC)));
  }

  function effectiveDefaultMp() {
    const rs = state.resourceSettings || {};
    const maxC = effectiveMaxCores();
    const raw = rs.default_multiprocessing;
    if (raw === undefined || raw === null) return Math.min(2, maxC);
    const val = parseInt(raw, 10);
    if (!Number.isFinite(val)) return Math.min(2, maxC);
    if (val < -1) return 0;
    return Math.min(val, maxC);
  }

  function paramDefault(p) {
    if (p.name === "multiprocessing") return effectiveDefaultMp();
    if (p.type === "multiselect") return Array.isArray(p.default) ? [...p.default] : [];
    if (p.type === "json") return p.default ? JSON.stringify(p.default) : "";
    return p.default;
  }

  function initParamDefaults() {
    const f = state.f;
    for (const p of allParams()) {
      if (!(p.name in f.paramValues)) f.paramValues[p.name] = paramDefault(p);
    }
    if (f.maxWorkers < 2) f.maxWorkers = 2;
  }

  function clampMultiprocessing() {
    const v = Number(state.f.paramValues.multiprocessing);
    if (Number.isFinite(v)) {
      state.f.paramValues.multiprocessing = Math.max(-1, Math.min(effectiveMaxCores(), v));
    }
  }

  function applyPreset(code) {
    const f = state.f;
    for (const p of allParams()) {
      if (!f.dirtyParams.has(p.name)) f.paramValues[p.name] = paramDefault(p);
    }
    const vals = PRESET_VALUES[code];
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
    const presetVals = PRESET_VALUES[f.preset];
    let base = presetVals && p.name in presetVals ? presetVals[p.name] : paramDefault(p);
    if (p.name === "BITMASK_INVALID" && (f.landmask === "process" || f.processLandExtra)) base = Number(base) & ~1;
    return base;
  }

  function sameAsBaseline(p, val) {
    const base = paramBaseline(p);
    if (p.type === "json") return String(val ?? "").trim() === (base != null ? String(base) : "");
    if (p.type === "multiselect") {
      const cur = Array.isArray(val) ? val : [];
      const defArr = Array.isArray(base) ? base : [];
      return cur.length === defArr.length && !cur.some((x, i) => x !== defArr[i]);
    }
    return val === base;
  }

  function isParamModified(p) {
    return !sameAsBaseline(p, state.f.paramValues[p.name]);
  }

  function productMap() {
    return new Map((state.inputs.products || []).map((p) => [p.name, p]));
  }

  function v5OnlySet() {
    return new Set((state.schema && state.schema.V5_ONLY_SENSORS) || []);
  }

  function validatedSensorsSet() {
    return new Set((state.schema && state.schema.VALIDATED_SENSORS) || []);
  }

  function isSensorValidated(sensor) {
    return Boolean(sensor && sensor !== "auto" && validatedSensorsSet().has(sensor));
  }

  function sensorOptionLabel(sensor) {
    if (sensor === "auto") return t("ui.ess.sensor_auto");
    return isSensorValidated(sensor)
      ? t("ui.ess.sensor_opt_validated", { sensor })
      : t("ui.ess.sensor_opt_untested", { sensor });
  }

  function selectedEffectiveSensors() {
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

  function effectiveSensorForBatch() {
    const f = state.f;
    if (f.sensor && f.sensor !== "auto") return f.sensor;
    const picked = state.inputs.products.filter((p) => f.selectedProducts.includes(p.name));
    const detected = new Set(picked.map((p) => p.detected_sensor).filter(Boolean));
    if (detected.size === 1) return [...detected][0];
    return "auto";
  }

  function hasAnySelectedSensor(target) {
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
  function prismaApiNoteHtml() {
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
  function meteoAccountWarningHtml() {
    const need = sensorsNeedingMeteoAccount();
    if (!need.length) return "";
    const body = [md(t("ui.scenes.needs_account", { sensors: need.join(", ") }))];
    if (need.includes("MSI")) body.push(md(t("process.v5_needs_meteo_msi")));
    return callout("warn", `${body.join(" ")} <a href="#/setup">${esc(t("ui.nav.setup"))}</a>`);
  }

  // Localized error lines for v5MissingMeteoSensors() (empty when none).
  function v5MissingMeteoMessages() {
    const sensors = v5MissingMeteoSensors();
    if (!sensors.length) return [];
    const names = sensors.map((s) => (s === "auto" ? t("ui.scenes.unknown") : s)).join(", ");
    const msgs = [t("process.v5_needs_meteo", { sensors: names })];
    if (sensors.includes("MSI")) msgs.push(t("process.v5_needs_meteo_msi"));
    return msgs;
  }

  function resolveEffectiveApi({ prodName = "", sensor = "auto", rawApi = "auto", ancillary = "", outName = "" } = {}) {
    if (rawApi === "v4" || rawApi === "v5") return rawApi;
    if (v5OnlySet().has(sensor)) return "v5";
    if (hasV4OnlyOption({ prodName, sensor, ancillary, outName })) return "v4";
    return "v5";
  }

  function effectiveApiForBatch() {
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

  function jobInfo(prodName) {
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

  function ramInfo() {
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
  function cropActive() {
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
  function v5CropSupported(prodName, sensor) {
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

  function estimateRunResources() {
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

      const baseMb = api === "v5" ? 620 : 480;
      let sceneMb = 350;
      if (sensor === "msi") sceneMb = resM === "10" ? 2200 : resM === "20" ? 950 : 380;
      else if (["prisma", "hico", "pace_oci", "hypso", "enmap"].includes(sensor)) sceneMb = 1100;
      else if (["olci", "meris", "landsat8", "sgli", "venus"].includes(sensor)) sceneMb = 500;
      sceneMb *= cropScale;

      const landmode = ov.landmask || f.landmask || "mask";
      if (landmode === "process" || f.processLandExtra) sceneMb *= 1.15;
      if (!f.cloudmaskEnabled) sceneMb *= 1.10;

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
            const enviFac = (sensor === "prisma" || sensor === "hico") ? 1.8 : (sensor === "msi" && resM === "10" ? 1.5 : 1.1);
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

  function renderRamEstimateBox(compact = false) {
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

  function updateLiveRamDisplays() {
    document.querySelectorAll("[data-live-ram-mount]").forEach((el) => {
      el.innerHTML = renderRamEstimateBox(el.dataset.liveRamMount === "compact");
    });
  }

  function canProcess() {
    const s = state.setup || {};
    return Boolean(s.modules_ok && s.auxdata_ok);
  }

  function meteoReady() {
    const s = state.setup || {};
    const c = s.credentials || {};
    return Boolean(c.earthdata || c.cds || s.skip_creds);
  }

  // ============================================================ form <-> profile
  function exportFormProfile() {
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
  function applyFormConfig(d, isHistoryCfg = false) {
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
  function scheduleDraftSave() {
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

  function restoreDraft() {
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

  // ============================================================ payload building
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

  function buildJobsPayload({ requireAncillary = true } = {}) {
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
    const v5Only = v5OnlySet();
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

  // ============================================================ data loading
  async function loadAll() {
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

  function syncPrevRunning() {
    const active = (state.jobs && state.jobs.active) || [];
    state.prevRunningIds = new Set(active.map((j) => j.run_id));
    state.prevAuxRunning = Boolean(state.setup && state.setup.aux_job && state.setup.aux_job.running);
  }

  async function refreshInputs() {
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

  async function refreshOutputs() {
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

  async function refreshHistory() {
    try {
      const res = await api("/api/history");
      state.history = res.rows || [];
    } catch (_) {
      return;
    }
    if (state.route.view === "activity" && state.route.tab === "history") renderHistoryRows();
  }

  async function refreshUpdateStatus(force = false, notify = false) {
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

  async function refreshStatus() {
    try {
      state.setup = await api("/api/status");
    } catch (_) {
      return;
    }
    renderNavBadges();
    renderTelemetry();
    if (["overview", "setup", "run"].includes(state.route.view)) renderPage();
  }

  async function loadOutputVars(filename) {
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

  async function refreshStorage() {
    try {
      state.storage = await api("/api/storage/summary");
    } catch (_) {
      state.storage = null;
    }
    if (state.route.view === "setup") renderPage();
  }

  // ============================================================ SSE live feed
  function connectSSE() {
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

  async function fetchJobLog(runId) {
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

  function batchStillRunning() {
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

  // ============================================================ routing
  function parseHash() {
    const h = (location.hash || "").replace(/^#\/?/, "");
    const [view, sub] = h.split("/");
    const r = { ...state.route };
    r.view = VIEWS.includes(view) ? view : "overview";
    if (r.view === "run" && STEPS.includes(sub)) r.step = sub;
    if (r.view === "activity" && (sub === "live" || sub === "history")) r.tab = sub;
    return r;
  }

  function go(view, sub) {
    const hash = sub ? `#/${view}/${sub}` : `#/${view}`;
    if (location.hash === hash) onRoute();
    else location.hash = hash;
  }

  function onRoute() {
    const prev = state.route;
    state.route = parseHash();
    state.navOpen = false;
    if (!state.setup || !state.setup.licence_accepted) return;
    renderNav();
    renderTopbar();
    renderPage();
    if (prev.view !== state.route.view || prev.step !== state.route.step || prev.tab !== state.route.tab) {
      window.scrollTo({ top: 0 });
    }
    if (state.route.view === "run" && state.route.step === "review") autoPreflight();
    if (state.route.view === "results" && state.selectedOutput && !state.outputVars.length) loadOutputVars(state.selectedOutput);
    if (state.route.view === "setup" && !state.storage) refreshStorage();
  }

  // ============================================================ theme
  function applyTheme() {
    const th = ["light", "dark"].includes(state.theme) ? state.theme : "auto";
    document.documentElement.dataset.theme = th;
  }

  // ============================================================ toasts & modals
  function toast(kind, text) {
    const root = document.getElementById("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = `toast toast-${kind}`;
    el.setAttribute("role", kind === "err" ? "alert" : "status");
    el.innerHTML = `
      <span class="toast-ico">${icon(kind === "ok" ? "check" : kind === "info" ? "globe" : "alert", 16)}</span>
      <div class="toast-text">${inlineMd(esc(text))}</div>
      <button type="button" class="icon-btn toast-close" aria-label="${esc(t("preflight.dismiss"))}">${icon("x", 14)}</button>
    `;
    const close = () => {
      el.classList.add("leaving");
      setTimeout(() => el.remove(), 200);
    };
    el.querySelector(".toast-close").addEventListener("click", close);
    root.appendChild(el);
    setTimeout(close, kind === "err" ? 9000 : 5500);
  }

  function confirmDialog({ title, body, confirm, danger = false }) {
    return new Promise((resolve) => {
      if (pendingConfirm) pendingConfirm(false);
      pendingConfirm = resolve;
      state.modal = { kind: "confirm", title, body, confirm, danger };
      renderModal();
    });
  }

  function closeModal(result = false) {
    if (state.modal && state.modal.kind === "confirm" && pendingConfirm) {
      const fn = pendingConfirm;
      pendingConfirm = null;
      fn(result);
    }
    if (state.modal && state.modal.kind === "shutdown" && state.shutdownBusy) return;
    state.modal = null;
    renderModal();
  }

  // ============================================================ rendering: shell
  function renderAll() {
    const root = document.getElementById("app-root");
    if (state.shutdownDone) {
      root.innerHTML = renderShutdownScreen();
      document.getElementById("modal-root").innerHTML = "";
      return;
    }
    if (!state.setup) return;
    if (!state.setup.licence_accepted) {
      root.innerHTML = renderLicenceGate();
      return;
    }
    root.innerHTML = `
      <div class="shell${state.navOpen ? " nav-open" : ""}">
        <aside class="nav" id="nav-mount" aria-label="${esc(t("ui.nav.label"))}"></aside>
        <div class="nav-scrim" data-action="nav-close"></div>
        <div class="workspace">
          <header class="topbar" id="topbar-mount"></header>
          <main class="page" id="page-mount" tabindex="-1"></main>
        </div>
      </div>
    `;
    renderNav();
    renderTopbar();
    renderPage();
    renderModal();
  }

  function jobCounts() {
    const j = state.jobs || {};
    const c = j.counts || {};
    const running = typeof c.running === "number" ? c.running : ((j.active || []).length);
    const queued = typeof c.queued === "number" ? c.queued : ((j.queue || []).length);
    return { running, queued, total: running + queued };
  }

  function navItems() {
    const s = state.setup || {};
    const setupReady = Boolean(s.modules_ok && s.auxdata_ok && meteoReady());
    const busy = jobCounts().total;
    return [
      { id: "overview", label: t("ui.nav.overview"), icon: "overview" },
      { id: "setup", label: t("ui.nav.setup"), icon: "setup", badge: setupReady ? "" : "!", badgeKind: "warn" },
      { id: "run", label: t("ui.nav.run"), icon: "run", disabled: !canProcess() },
      { id: "activity", label: t("ui.nav.activity"), icon: "activity", badge: busy ? String(busy) : "", badgeKind: "live" },
      { id: "results", label: t("ui.nav.results"), icon: "results", badge: state.outputs.length ? String(state.outputs.length) : "", badgeKind: "muted" },
      { id: "guide", label: t("ui.nav.guide"), icon: "guide" },
    ];
  }

  function fmtVerTag(raw) {
    const s = String(raw || "").trim();
    if (!s || s === "dev" || s === "?") return s || "?";
    return s.startsWith("v") || s.startsWith("V") ? s : `v${s}`;
  }

  function renderNavVersion() {
    const gui = fmtVerTag((state.setup && state.setup.version) || "dev");
    const core = fmtVerTag((state.setup && state.setup.polymer_version) || "?");
    const u = state.update;
    const pill = u && u.update_available
      ? `<button type="button" class="nav-update-pill" data-action="open-updates" title="${esc(t("update.avail_title", { v: `v${u.latest_version}` }))}">${esc(t("update.nav_pill", { v: `v${u.latest_version}` }))}</button>`
      : "";
    return `<span>${esc(t("sidebar.versions", { gui, core }))}</span>${pill}`;
  }

  function renderNav() {
    const mount = document.getElementById("nav-mount");
    if (!mount) return;
    mount.innerHTML = `
      <div class="nav-brand">
        ${LOGO}
        <div class="nav-brand-text">
          <div class="nav-title">Polymer</div>
          <div class="nav-sub">${esc(t("app.caption"))}</div>
        </div>
      </div>
      <nav class="nav-list">
        ${navItems().map((it) => `
          <a href="#/${it.id}" class="nav-item${state.route.view === it.id ? " active" : ""}${it.disabled ? " is-disabled" : ""}"
             ${state.route.view === it.id ? 'aria-current="page"' : ""}>
            ${icon(it.icon, 18)}
            <span class="nav-label">${esc(it.label)}</span>
            <span class="nav-badge nav-badge-${it.badgeKind || "muted"}" data-nav-badge="${it.id}"${it.badge ? "" : " hidden"}>${esc(it.badge || "")}</span>
          </a>
        `).join("")}
      </nav>
      <div class="nav-foot">
        <div class="nav-tools">${langSwitch(true)}</div>
        <a href="#/settings" class="nav-link nav-settings${state.route.view === "settings" ? " active" : ""}" ${state.route.view === "settings" ? 'aria-current="page"' : ""}>${icon("settings", 15)}<span>${esc(t("ui.nav.settings"))}</span></a>
        <a href="#/faq" class="nav-link nav-faq${state.route.view === "faq" ? " active" : ""}" ${state.route.view === "faq" ? 'aria-current="page"' : ""}>${icon("faq", 15)}<span>${esc(t("ui.nav.faq"))}</span></a>
        <button type="button" class="nav-link nav-quit" data-action="shutdown-open">${icon("power", 15)}<span>${esc(t("shutdown.btn"))}</span></button>
        <div class="nav-credits">${md(t("ui.nav.credits"))}</div>
        <div class="nav-version" id="nav-version-mount">${renderNavVersion()}</div>
      </div>
    `;
  }

  function renderNavBadges() {
    for (const it of navItems()) {
      const el = document.querySelector(`[data-nav-badge="${it.id}"]`);
      if (!el) continue;
      el.textContent = it.badge || "";
      el.hidden = !it.badge;
      const link = el.closest(".nav-item");
      if (link) link.classList.toggle("is-disabled", Boolean(it.disabled));
    }
  }

  const PAGE_META = {
    overview: ["ui.nav.overview", "ui.page.overview_sub"],
    setup: ["ui.nav.setup", "ui.page.setup_sub"],
    run: ["ui.nav.run", "ui.page.run_sub"],
    activity: ["ui.nav.activity", "ui.page.activity_sub"],
    results: ["ui.nav.results", "ui.page.results_sub"],
    guide: ["ui.nav.guide", "ui.page.guide_sub"],
    faq: ["ui.nav.faq", "ui.page.faq_sub"],
    settings: ["ui.nav.settings", "ui.page.settings_sub"],
  };

  function renderTopbar() {
    const mount = document.getElementById("topbar-mount");
    if (!mount) return;
    const [titleKey, subKey] = PAGE_META[state.route.view] || PAGE_META.overview;
    mount.innerHTML = `
      <button type="button" class="icon-btn nav-toggle" data-action="nav-toggle" aria-label="${esc(t("sidebar.expand"))}">${icon("menu", 20)}</button>
      <div class="topbar-title">
        <h1>${esc(t(titleKey))}</h1>
        <p>${esc(t(subKey))}</p>
      </div>
      <div class="topbar-right">
        <span id="jobs-chip-mount"></span>
        <span class="telemetry" id="telemetry-mount"></span>
        <span id="theme-mount">${themeButton()}</span>
      </div>
    `;
    renderJobsChip();
    renderTelemetry();
  }

  function themeButton() {
    const mode = state.theme === "dark" || state.theme === "light" ? state.theme : "auto";
    const iconName = mode === "dark" ? "moon" : mode === "light" ? "sun" : "auto";
    const label = t(`ui.theme.${mode}`);
    return `<button type="button" class="icon-btn" data-action="theme" title="${esc(label)}" aria-label="${esc(label)}">${icon(iconName, 17)}</button>`;
  }

  function renderTelemetry() {
    const mount = document.getElementById("telemetry-mount");
    if (!mount) return;
    const res = (state.jobs && state.jobs.resources) || {};
    const ri = ramInfo();
    const cpus = res.cpu_count || "–";
    const avail = res.mem_available_mb != null ? (res.mem_available_mb / 1024).toFixed(1) : "–";
    const total = ri.dockerGb || "–";
    const outFreeMb = (state.setup && (state.setup.output_free_space_mb ?? state.setup.free_space_mb)) || 0;
    const inFreeMb = (state.setup && (state.setup.input_free_space_mb ?? outFreeMb)) || 0;
    const minFreeMb = Math.min(outFreeMb, inFreeMb);
    const ramWarnCls = (ri.dockerStatus === "low" || ri.hostStatus === "low") ? "tele-warn" : "";
    const ramTitle = ri.hostGb
      ? `Host ${ri.hostGb} GB · Docker ${total} GB`
      : t("sidebar.resources");
    const diskTitle = t("ui.disk.space_bar", { in_gb: fmtSizeMb(inFreeMb), out_gb: fmtSizeMb(outFreeMb) });
    setHtml(mount, `
      <span title="${esc(t("sidebar.resources"))}">${icon("cpu", 14)} ${esc(String(cpus))} CPU</span>
      <span class="${ramWarnCls}" title="${esc(ramTitle)}">RAM ${esc(avail)}/${esc(total)} GB</span>
      <span class="${minFreeMb < 1500 ? "tele-warn" : ""}" title="${esc(diskTitle)}">${esc(t("sidebar.disk"))} ${esc(fmtSizeMb(outFreeMb))}</span>
    `);
  }

  function setHtml(el, html) {
    if (el._html === html) return;
    el._html = html;
    el.innerHTML = html;
  }

  function renderJobsChip() {
    const mount = document.getElementById("jobs-chip-mount");
    if (!mount) return;
    const active = (state.jobs && state.jobs.active) || [];
    const queue = (state.jobs && state.jobs.queue) || [];
    if (!active.length && !queue.length) {
      setHtml(mount, "");
      return;
    }
    const bp = (state.jobs && state.jobs.batch_progress) || {};
    const pct = Math.round(Math.min(100, Math.max(0, Number(bp.overall_pct) || 0)));
    const label = queue.length
      ? t("topbar.jobs_active_queued", { n: active.length, q: queue.length, pct })
      : t("topbar.jobs_active", { n: active.length, pct });
    setHtml(mount, `
      <a href="#/activity/live" class="jobs-chip">
        <span class="pulse-dot" aria-hidden="true"></span>
        <span>${esc(label)}</span>
        <span class="chip-bar"><span style="width:${pct}%"></span></span>
      </a>
    `);
  }

  function renderPage() {
    const mount = document.getElementById("page-mount");
    if (!mount) return;
    const activeId = document.activeElement && document.activeElement.id;
    const view = state.route.view;
    let html = "";
    if (view === "setup") html = renderSetup();
    else if (view === "run") html = renderRun();
    else if (view === "activity") html = renderActivity();
    else if (view === "results") html = renderResults();
    else if (view === "guide") html = renderGuide();
    else if (view === "faq") html = renderFaq();
    else if (view === "settings") html = renderSettings();
    else html = renderOverview();
    mount.innerHTML = `<div class="page-inner page-${view}">${html}</div>`;
    if (view === "run") {
      const stepper = mount.querySelector(".stepper");
      const cur = stepper && stepper.querySelector("li.current");
      if (cur && stepper.scrollWidth > stepper.clientWidth) stepper.scrollLeft += cur.getBoundingClientRect().left - stepper.getBoundingClientRect().left - 16;
    }
        if (view === "activity" && state.route.tab === "live") {
      restoreLogs();
      const lm = document.getElementById("live-mount");
      if (lm) lm.dataset.sig = liveSignature();
    }
    if (activeId) {
      const el = document.getElementById(activeId);
      if (el && el !== document.activeElement) {
        try {
          el.focus({ preventScroll: true });
        } catch (_) {}
      }
    }
  }

  function renderLiveRegions() {
    const ovMount = document.getElementById("ov-activity-mount");
    if (ovMount) setHtml(ovMount, renderOverviewActivity());
    const benchBusy = state.benchmarkBusy || jobCounts().total > 0;
    document.querySelectorAll('[data-action="benchmark-run"]').forEach((b) => { b.disabled = benchBusy; });
    const liveMount = document.getElementById("live-mount");
    if (liveMount && liveMount.dataset.sig === liveSignature()) {
      patchLiveContent();
    } else if (liveMount) {
      const scrolls = saveLogScroll();
      const focused = document.activeElement && document.activeElement.id === "live-workers";
      const focusedVal = focused ? document.activeElement.value : null;
      liveMount.innerHTML = renderLiveContent();
      liveMount.dataset.sig = liveSignature();
      restoreLogs(scrolls);
      if (focused) {
        const inp = document.getElementById("live-workers");
        if (inp) {
          inp.value = focusedVal;
          inp.focus();
        }
      }
    }
  }

  // Structural fingerprint of the live view: when it is unchanged only the
  // numbers are patched, so buttons and open logs are never re-created mid-click.
  function liveSignature() {
    const jobs = state.jobs || {};
    const ids = (arr) => (arr || []).map((j) => j.run_id).join(",");
    const outcome = state.lastBatchId && state.batchRows.length && !batchStillRunning();
    return [ids(jobs.active), ids(jobs.queue), outcome ? `${state.lastBatchId}:${state.batchRows.length}:${state.batchFailedCount}` : "", jobs.max_workers || 1].join("|");
  }

  function patchLiveContent() {
    const jobs = state.jobs || {};
    const dyn = document.querySelector("[data-live-dyn]");
    if (dyn) dyn.innerHTML = renderLiveDyn();
    for (const job of jobs.active || []) {
      const el = document.querySelector(`[data-job-dyn="${CSS.escape(job.run_id)}"]`);
      if (el) el.innerHTML = renderJobDyn(job);
    }
  }

  // ============================================================ shared UI pieces
  function badge(text, kind = "") {
    return `<span class="badge${kind ? ` badge-${kind}` : ""}">${esc(text)}</span>`;
  }

  function callout(kind, html, extraClass = "") {
    const ico = kind === "ok" ? "check" : kind === "info" ? "globe" : "alert";
    return `<div class="callout callout-${kind} ${extraClass}"><span class="callout-ico">${icon(ico, 16)}</span><div class="callout-body">${html}</div></div>`;
  }

  function sectionHead(iconName, title, sub, right = "") {
    return `
      <div class="card-head">
        <div class="card-head-main">
          ${iconName ? `<span class="card-ico">${icon(iconName, 18)}</span>` : ""}
          <div>
            <h3>${esc(title)}</h3>
            ${sub ? `<div class="card-sub">${sub}</div>` : ""}
          </div>
        </div>
        ${right ? `<div class="card-head-right">${right}</div>` : ""}
      </div>
    `;
  }

  function progressBar(pct, indeterminate = false) {
    const v = Math.min(100, Math.max(0, Number(pct) || 0));
    return `<div class="progress${indeterminate ? " indeterminate" : ""}" role="progressbar" aria-valuemin="0" aria-valuemax="100"${indeterminate ? "" : ` aria-valuenow="${Math.round(v)}"`}><span style="${indeterminate ? "" : `width:${v}%`}"></span></div>`;
  }

  function emptyState(iconName, title, body, action = "") {
    return `
      <div class="empty">
        <div class="empty-ico">${icon(iconName, 26)}</div>
        <h4>${esc(title)}</h4>
        ${body ? `<div class="empty-body">${body}</div>` : ""}
        ${action}
      </div>
    `;
  }

  // ============================================================ licence gate & shutdown screen
  function renderLicenceGate() {
    return `
      <div class="gate">
        <div class="gate-head">
          <div class="gate-brand">${LOGO}<div><div class="nav-title">Polymer</div><div class="nav-sub">${esc(t("app.caption"))}</div></div></div>
          ${langSwitch()}
        </div>
        <div class="card gate-card">
          <h2>${esc(t("licence.title"))}</h2>
          ${callout("warn", md(t("licence.warning")))}
          <div class="gate-steps">${md(t("ui.licence.steps"))}</div>
          <pre class="licence-box">${esc(state.licenceText)}</pre>
          <label class="check">
            <input type="checkbox" id="licence-agree" data-ui="licence"${state.licenceChecked ? " checked" : ""}>
            <span>${esc(t("licence.checkbox"))}</span>
          </label>
          <div class="gate-actions">
            <span></span>
            <button type="button" class="btn btn-primary btn-lg" id="licence-continue" data-action="licence-accept"${state.licenceChecked ? "" : " disabled"}>${esc(t("licence.continue"))}</button>
          </div>
        </div>
        <div class="gate-foot">${md(t("app.footer"))}</div>
      </div>
    `;
  }

  function renderShutdownScreen() {
    const descKey = state.shutdownQuitDesktop ? "shutdown.done_desc_desktop" : "shutdown.done_desc";
    return `
      <div class="gate">
        <div class="card gate-card shutdown-card">
          <div class="shutdown-ico">${icon("power", 30)}</div>
          <h2>${esc(t("shutdown.done_title"))}</h2>
          <p>${esc(t(descKey))}</p>
          ${state.shutdownTabBlocked ? callout("info", esc(t("shutdown.close_tab_blocked"))) : ""}
          <button type="button" class="btn btn-primary" data-action="close-tab">${esc(t("shutdown.close_tab"))}</button>
        </div>
      </div>
    `;
  }

  // ============================================================ OVERVIEW
  function renderOverview() {
    const s = state.setup;
    const products = state.inputs.products || [];
    const setupReady = Boolean(s.modules_ok && s.auxdata_ok && meteoReady());
    const ready = canProcess();
    const nSel = state.f.selectedProducts.length;

    const flow = [
      {
        n: 1,
        icon: "setup",
        title: t("ui.flow.setup_title"),
        desc: t("ui.flow.setup_desc"),
        status: setupReady ? badge(t("ui.status.ready"), "ok") : badge(t("ui.status.todo"), "warn"),
        action: `<a class="btn ${setupReady ? "btn-ghost" : "btn-primary"}" href="#/setup">${esc(setupReady ? t("ui.flow.setup_review") : t("ui.flow.setup_go"))}</a>`,
      },
      {
        n: 2,
        icon: "run",
        title: t("ui.flow.run_title"),
        desc: t("ui.flow.run_desc"),
        status: ready
          ? badge(t("ui.ov.inputs_found", { n: products.length }), products.length ? "ok" : "muted")
          : badge(t("ui.status.locked"), "muted"),
        action: ready
          ? `<a class="btn ${setupReady ? "btn-primary" : "btn-ghost"}" href="#/run/${nSel ? "review" : "scenes"}">${esc(nSel ? t("ui.flow.run_resume", { n: nSel }) : t("ui.flow.run_go"))}</a>`
          : `<button type="button" class="btn btn-ghost" disabled>${esc(t("ui.flow.run_go"))}</button>`,
      },
      {
        n: 3,
        icon: "results",
        title: t("ui.flow.results_title"),
        desc: t("ui.flow.results_desc"),
        status: badge(t("ui.ov.outputs_found", { n: state.outputs.length }), state.outputs.length ? "ok" : "muted"),
        action: `<a class="btn btn-ghost" href="#/results">${esc(t("ui.flow.results_go"))}</a>`,
      },
    ];

    const ri = ramInfo();
    const hostNote = ri.hostGb ? t("ui.ram.host_part", { host: ri.hostGb }) : "";
    let ramCheck = null;
    if (ri.dockerStatus === "low") {
      ramCheck = { ok: false, label: t("ui.ram.docker_low", { gb: ri.dockerGb || "?" }), hint: t("ui.ram.docker_low_hint") };
    } else if (ri.hostStatus === "low") {
      ramCheck = { ok: false, label: t("ui.ram.host_low", { gb: ri.hostGb || "?" }), hint: "" };
    } else if (ri.dockerStatus === "minimal") {
      ramCheck = { ok: true, soft: true, label: t("ui.ram.minimal", { docker: ri.dockerGb || "?", host_note: hostNote }), hint: "" };
    } else if (ri.dockerStatus === "optimal") {
      ramCheck = { ok: true, label: t("ui.ram.optimal", { docker: ri.dockerGb || "?", host_note: hostNote }), hint: "" };
    }
    const checks = [
      { ok: s.modules_ok, label: t("status.modules"), hint: "" },
      { ok: s.auxdata_ok, label: t("status.auxdata", { size: s.auxdata_size_mb || 0 }), hint: s.auxdata_ok ? "" : t("ui.check.aux_hint") },
      {
        ok: meteoReady(),
        label: t("ui.check.meteo"),
        hint: meteoSummary(),
      },
      ...(ramCheck ? [ramCheck] : []),
      { ok: products.length > 0, label: t("ui.check.inputs", { n: products.length }), hint: products.length ? "" : t("ui.check.inputs_hint"), soft: true },
    ];

    const recent = state.outputs.slice(0, 5);
    const upd = state.update;
    const updBanner = upd && upd.update_available && !state.updateDismissed
      ? `<div class="callout callout-info update-banner">
           <div class="update-banner-body">
             <strong>${esc(t("update.banner_title", { v: `v${upd.latest_version}` }))}</strong>
             <span>${esc(t("update.banner_body", { cur: `v${upd.current_version}` }))}</span>
           </div>
           <div class="update-banner-actions">
             <a class="btn btn-primary btn-sm" href="#/settings">${esc(t("update.banner_action"))}</a>
             <button type="button" class="btn btn-ghost btn-sm" data-action="update-dismiss">${esc(t("update.banner_dismiss"))}</button>
           </div>
         </div>`
      : "";

    return `
      ${updBanner}
      <section class="hero">
        <div class="hero-text">
          <h2>${esc(t("ui.ov.title"))}</h2>
          <p>${esc(t("ui.ov.lead"))}</p>
        </div>
        <div class="hero-wave" aria-hidden="true">
          <svg viewBox="0 0 400 120" preserveAspectRatio="none"><path d="M0 70 C 60 40, 120 100, 200 70 S 340 40, 400 70 L400 120 L0 120 Z"/><path d="M0 90 C 70 65, 130 115, 210 90 S 340 65, 400 90 L400 120 L0 120 Z"/></svg>
        </div>
      </section>

      <div class="flow">
        ${flow.map((st) => `
          <div class="flow-card">
            <div class="flow-top">
              <span class="flow-num">${st.n}</span>
              <span class="flow-ico">${icon(st.icon, 20)}</span>
              ${st.status}
            </div>
            <h3>${esc(st.title)}</h3>
            <p>${esc(st.desc)}</p>
            <div class="flow-action">${st.action}</div>
          </div>
        `).join(`<div class="flow-arrow" aria-hidden="true">${icon("right", 20)}</div>`)}
      </div>

      <div class="grid-2">
        <div class="card">
          ${sectionHead("check", t("ui.ov.readiness"), esc(t("ui.ov.readiness_sub")))}
          <ul class="checklist">
            ${checks.map((c) => `
              <li class="${c.ok ? "is-ok" : c.soft ? "is-soft" : "is-todo"}">
                <span class="check-mark">${c.ok ? icon("check", 14) : c.soft ? "–" : "!"}</span>
                <div><div>${esc(c.label)}</div>${c.hint ? `<div class="muted small">${esc(c.hint)}</div>` : ""}</div>
              </li>
            `).join("")}
          </ul>
          ${setupReady ? "" : `<a class="btn btn-ghost btn-sm" href="#/setup">${esc(t("ui.flow.setup_go"))} ${icon("right", 14)}</a>`}
        </div>
        <div class="card" id="ov-activity-mount">${renderOverviewActivity()}</div>
      </div>

      <div class="card">
        ${sectionHead("results", t("ui.ov.recent"), "", state.outputs.length ? `<a class="btn btn-ghost btn-sm" href="#/results">${esc(t("ui.ov.all_results"))}</a>` : "")}
        ${recent.length
          ? `<div class="file-rows">${recent.map((o) => `
              <div class="file-row">
                <span class="file-ico">${icon("layers", 16)}</span>
                <button type="button" class="link-btn mono" data-action="open-output" data-name="${esc(o.name)}">${esc(o.name)}</button>
                <span class="muted small">${esc(fmtSizeMb(o.size_mb))} · ${esc(fmtWhen(o.mtime))}</span>
                <a class="icon-btn" href="/api/outputs/${encodeURIComponent(o.name)}/download" download title="${esc(t("done.download"))}" aria-label="${esc(t("done.download"))}">${icon("download", 16)}</a>
              </div>`).join("")}</div>`
          : `<p class="muted">${esc(t("ui.ov.no_results"))}</p>`}
      </div>
    `;
  }

  function meteoSummary() {
    const s = state.setup || {};
    const c = s.credentials || {};
    const parts = [];
    if (c.earthdata) parts.push(`${t("status.earthdata")} ✓`);
    if (c.cds) parts.push(`${t("status.cds")} ✓`);
    if (parts.length) return parts.join(" · ");
    if (s.skip_creds) return t("ui.check.meteo_skipped");
    return t("ui.check.meteo_hint");
  }

  function renderOverviewActivity() {
    const active = (state.jobs && state.jobs.active) || [];
    const queue = (state.jobs && state.jobs.queue) || [];
    const head = sectionHead("activity", t("ui.ov.activity"), "", `<a class="btn btn-ghost btn-sm" href="#/activity/live">${esc(t("ui.ov.open_activity"))}</a>`);
    if (active.length || queue.length) {
      const bp = state.jobs.batch_progress || {};
      const pct = Number(bp.overall_pct) || 0;
      return `${head}
        <div class="mini-live">
          <div class="mini-live-row"><span class="pulse-dot"></span><strong>${esc(t("exec.active_title", { n: active.length }))}</strong><span class="muted">· ${esc(t("exec.queue_title", { n: queue.length }))}</span></div>
          ${progressBar(pct)}
          <div class="muted small">${esc(bp.batch_eta_s != null ? t("batch.eta_total", { t: fmtDuration(bp.batch_eta_s) }) : t("batch.eta_calculating"))}</div>
          ${active.slice(0, 3).map((j) => `<div class="mini-job"><span class="mono ellipsis">${esc(j.input_name || baseName(j.input))}</span><span class="muted small">${esc(phaseLabel(j.phase || "reading"))}</span></div>`).join("")}
        </div>`;
    }
    if (state.lastBatchId && state.batchRows.length) {
      return `${head}${renderBatchOutcome(true)}`;
    }
    return `${head}<p class="muted">${esc(t("exec.no_jobs"))}</p>`;
  }

  // ============================================================ SETUP
  function renderSetup() {
    const s = state.setup;
    const c = s.credentials || {};
    const steps = [
      { ok: s.auxdata_ok, label: t("ui.setup.step_aux") },
      { ok: meteoReady(), label: t("ui.setup.step_meteo") },
      { ok: true, label: t("ui.setup.step_folders") },
    ];
    return `
      ${!s.modules_ok ? callout("err", md(t("process.incomplete"))) : ""}
      <div class="setup-progress">
        ${steps.map((st, i) => `
          <button type="button" class="setup-pill${st.ok ? " is-ok" : ""}" data-action="scroll-to" data-target="setup-sec-${i + 1}">
            <span class="setup-pill-n">${st.ok ? icon("check", 13) : i + 1}</span>${esc(st.label)}
          </button>`).join("")}
      </div>

      <section class="card" id="setup-sec-1">
        ${sectionHead("database", `1 · ${t("ui.setup.step_aux")}`, esc(t("ui.setup.aux_sub")),
          s.auxdata_ok ? badge(`✓ ${t("config.aux_present", { size: s.auxdata_size_mb || 0 })}`, "ok") : badge(t("ui.status.required"), "warn"))}
        <div id="aux-region">${renderAuxRegion(true)}</div>
      </section>

      <section class="card" id="setup-sec-2">
        ${sectionHead("key", `2 · ${t("ui.setup.step_meteo")}`, md(t("config.cred_text")))}
        <div class="muted small md">${md(t("config.cred_persist"))}</div>
        <div class="grid-2 creds-grid">
          <div class="subcard">
            ${(() => {
              const nasaMode = state.credDraft.nasaMode ?? (c.earthdata_mode === "token" ? "token" : "password");
              const savedWho = c.earthdata_mode === "token"
                ? t("config.saved_token")
                : (c.earthdata_login || t("check.saved_short"));
              return `
                <div class="subcard-head">
                  <strong>${esc(t("status.earthdata"))}</strong>
                  ${c.earthdata ? badge(`✓ ${t("config.saved_as", { who: savedWho })}`, "ok") : badge(t("config.not_saved"), "muted")}
                </div>
                <div class="segmented segmented-sm" role="group" aria-label="${esc(t("status.earthdata"))}">
                  <button type="button" class="${nasaMode === "password" ? "active" : ""}" data-action="nasa-mode" data-mode="password">${esc(t("config.nasa_mode_password"))}</button>
                  <button type="button" class="${nasaMode === "token" ? "active" : ""}" data-action="nasa-mode" data-mode="token">${esc(t("config.nasa_mode_token"))}</button>
                </div>
                ${nasaMode === "token" ? `
                  <div class="field"><label for="nasa-token">${esc(t("config.nasa_token"))}</label>
                    <input type="password" id="nasa-token" autocomplete="off" data-ui="cred" data-key="nasaToken" value="${esc(state.credDraft.nasaToken)}" placeholder="${c.earthdata && c.earthdata_mode === "token" ? esc(t("config.nasa_token_keep")) : ""}">
                    <span class="help">${esc(t("config.nasa_token_help"))}</span></div>
                  <div class="muted small md">${md(t("config.nasa_token_hint"))}</div>
                ` : `
                  <div class="field"><label for="nasa-user">${esc(t("config.nasa_user"))}</label>
                    <input type="text" id="nasa-user" autocomplete="username" data-ui="cred" data-key="nasaUser" value="${esc(state.credDraft.nasaUser ?? (c.earthdata_login || ""))}"></div>
                  <div class="field"><label for="nasa-pass">${esc(t("config.nasa_pass"))}</label>
                    <input type="password" id="nasa-pass" autocomplete="current-password" data-ui="cred" data-key="nasaPass" value="${esc(state.credDraft.nasaPass)}" placeholder="${c.earthdata && c.earthdata_mode !== "token" ? esc(t("config.nasa_pass_keep")) : ""}"></div>
                  <div class="muted small md">${md(t("config.nasa_hint"))}</div>
                `}
                <div class="btn-row">
                  <button type="button" class="btn btn-primary btn-sm" data-action="nasa-save">${esc(t("config.nasa_save"))}</button>
                  <button type="button" class="btn btn-ghost btn-sm" data-action="nasa-test">${esc(t("config.cred_test"))}</button>
                  ${c.earthdata ? `<button type="button" class="btn btn-danger-ghost btn-sm" data-action="nasa-remove">${esc(t("config.remove"))}</button>` : ""}
                </div>
                ${credResult(state.nasaTest)}
              `;
            })()}
          </div>
          <div class="subcard">
            <div class="subcard-head">
              <strong>${esc(t("status.cds"))}</strong>
              ${c.cds ? badge(`✓ ${t("config.saved_as", { who: t("check.saved_short") })}`, "ok") : badge(t("config.not_saved"), "muted")}
            </div>
            <div class="field"><label for="cds-key">${esc(t("config.cds_key"))}</label>
              <input type="password" id="cds-key" autocomplete="off" data-ui="cred" data-key="cdsKey" value="${esc(state.credDraft.cdsKey)}" placeholder="${c.cds ? esc(t("config.cds_key_keep")) : ""}">
              <span class="help">${esc(t("config.cds_key_help"))}</span></div>
            <div class="muted small md">${md(t("config.cds_hint"))}</div>
            <div class="btn-row">
              <button type="button" class="btn btn-primary btn-sm" data-action="cds-save">${esc(t("config.cds_save"))}</button>
              <button type="button" class="btn btn-ghost btn-sm" data-action="cds-test">${esc(t("config.cred_test"))}</button>
              ${c.cds ? `<button type="button" class="btn btn-danger-ghost btn-sm" data-action="cds-remove">${esc(t("config.remove"))}</button>` : ""}
            </div>
            ${credResult(state.cdsTest)}
          </div>
        </div>
        ${!c.earthdata && !c.cds
          ? (s.skip_creds
              ? callout("info", esc(t("ui.setup.skipped_note")))
              : `<div class="skip-row"><span class="muted small">${esc(t("firstrun.skip_creds_note"))}</span>
                  <button type="button" class="btn btn-ghost btn-sm" data-action="skip-creds">${esc(t("firstrun.skip_creds"))}</button></div>`)
          : ""}
      </section>

      <section class="card" id="setup-sec-3">
        ${sectionHead("folder", `3 · ${t("ui.setup.step_folders")}`, esc(t("folders.open_hint")))}
        ${renderWorkdirs()}
      </section>

      <section class="card" id="setup-sec-4">
        ${sectionHead("tool", t("maint.title"), esc(t("maint.hint")),
          `<button type="button" class="icon-btn" data-action="storage-refresh" title="${esc(t("process.refresh"))}" aria-label="${esc(t("process.refresh"))}">${icon("refresh", 16)}</button>`)}
        ${renderMaintenance()}
      </section>
    `;
  }

  function renderAuxRegion(returnHtml = false) {
    const s = state.setup;
    const aux = s.aux_job || {};
    const running = Boolean(aux.running);
    const lowDisk = (s.free_space_mb || 0) < 1500 && !s.auxdata_ok;
    let status = "";
    if (running) {
      status = `<div class="aux-running">${esc(t("config.aux_running", { s: aux.elapsed_s || 0 }))}${progressBar(0, true)}</div>`;
    } else if (aux.rc === 0) {
      status = callout("ok", `${esc(t("config.aux_ok"))} <button type="button" class="link-btn" data-action="aux-dismiss">${esc(t("config.aux_dismiss"))}</button>`);
    } else if (aux.rc === 130 || aux.error === "cancelled") {
      status = callout("warn", `${esc(t("config.aux_cancelled"))} <button type="button" class="link-btn" data-action="aux-dismiss">${esc(t("config.aux_dismiss"))}</button>`);
    } else if (aux.rc != null && aux.rc !== 0) {
      status = callout("err", `${esc(t("config.aux_fail", { rc: aux.rc }))} <button type="button" class="link-btn" data-action="aux-dismiss">${esc(t("config.aux_dismiss"))}</button>`);
      if (aux.error === "dns") status += callout("warn", md(t("config.aux_dns")));
      if ((aux.tail || "").includes("Timeout on Lockfile")) status += callout("info", esc(t("config.aux_retry_hint")));
    }
    const html = `
      <div class="md">${md(t("config.aux_text"))}</div>
      <div class="muted small md">${md(t("config.aux_always_required"))}</div>
      ${lowDisk ? callout("warn", md(t("config.low_disk", { mb: s.free_space_mb || 0 }))) : ""}
      ${status}
      <div class="btn-row">
        ${running
          ? `<button type="button" class="btn btn-danger" data-action="aux-cancel">${esc(t("config.aux_cancel"))}</button>`
          : `<button type="button" class="btn ${s.auxdata_ok ? "btn-ghost" : "btn-primary"}" data-action="aux-start">${icon("download", 15)} ${esc(aux.rc != null && aux.rc !== 0 && aux.rc !== 130 ? t("config.aux_retry") : t("config.aux_button"))}</button>`}
      </div>
      ${aux.tail ? `<details class="disclosure" data-ui="aux-log"${running || state.auxLogOpen ? " open" : ""}><summary>${esc(t("config.aux_log"))}</summary><pre class="log">${esc(aux.tail)}</pre></details>` : ""}
    `;
    if (returnHtml) return html;
    const mount = document.getElementById("aux-region");
    if (mount) setHtml(mount, html);
    return "";
  }

  function credResult(res) {
    if (!res) return "";
    if (res.verdict === "ok") return callout("ok", esc(t("config.cred_test_ok")));
    if (res.verdict === "bad") return callout("err", esc(t("config.cred_test_bad", { msg: res.message || "" })));
    return callout("warn", esc(t("config.cred_test_skip", { msg: res.message || "" })));
  }

  function renderWorkdirs() {
    const wd = (state.setup && state.setup.workdirs) || {};
    const hasHost = Boolean(wd.input || wd.output || wd.config);
    const rows = [
      { key: "input", label: t("folders.input"), host: wd.input, fallback: "/data/input" },
      { key: "output", label: t("folders.output"), host: wd.output, fallback: "/data/output" },
      { key: "config", label: t("folders.config"), host: wd.config, fallback: "/data/config" },
    ];
    return `
      ${wd.custom ? callout("info", esc(t("folders.custom_active"))) : ""}
      <div class="folder-rows">
        ${rows.map((r) => {
          const val = r.host || r.fallback;
          const copied = state.copiedKey === r.key;
          return `
            <div class="folder-row">
              <span class="file-ico">${icon("folder", 16)}</span>
              <div class="folder-main">
                <div class="small strong">${esc(r.label)}</div>
                <div class="folder-path"><code class="ellipsis">${esc(val)}</code>${r.host ? "" : badge(t("folders.in_container"), "muted")}</div>
              </div>
              <button type="button" class="btn btn-ghost btn-sm" data-action="open-folder" data-kind="${r.key}">${icon("external", 14)} ${esc(t("folders.open"))}</button>
              <button type="button" class="btn btn-ghost btn-sm" data-action="copy-path" data-key="${r.key}" data-path="${esc(val)}">${icon(copied ? "check" : "copy", 14)} ${esc(copied ? t("folders.copied") : t("folders.copy"))}</button>
              ${r.key !== "config" ? `<button type="button" class="btn btn-ghost btn-sm" data-action="folders-open" data-root="${r.key}">${esc(r.key === "input" ? t("folders.select_input") : t("folders.select_output"))}</button>` : ""}
            </div>`;
        }).join("")}
      </div>
      ${!hasHost ? `<div class="muted small md">${md(t("folders.container_note"))}</div>` : ""}
    `;
  }

  function renderMaintenance() {
    const sum = state.storage;
    const rows = [
      ["ancillary", t("maint.ancillary")],
      ["gsw_cache", t("maint.gsw_cache")],
      ["run_logs", t("maint.run_logs")],
    ];
    const anyPicked = Object.values(state.cleanup).some(Boolean);
    return `
      <div class="maint-grid">
        ${rows.map(([key, label]) => {
          const info = (sum && sum[key]) || { size_mb: 0, files: 0 };
          return `
            <label class="tile-check">
              <input type="checkbox" data-ui="cleanup" data-key="${key}"${state.cleanup[key] ? " checked" : ""}>
              <span><strong>${esc(label)}</strong><br><span class="muted small">${esc(sum ? t("maint.files_mb", { mb: info.size_mb, n: info.files }) : "…")}</span></span>
            </label>`;
        }).join("")}
      </div>
      <div class="btn-row spread">
        <button type="button" class="btn btn-danger-ghost btn-sm" data-action="cleanup"${!anyPicked || state.cleanupBusy ? " disabled" : ""}>${icon("trash", 14)} ${esc(t("maint.cleanup_btn"))}</button>
        <a class="btn btn-ghost btn-sm" href="/api/diagnostics/bundle" download>${icon("download", 14)} ${esc(t("maint.diag_btn"))}</a>
      </div>
      <p class="muted small">${esc(t("maint.diag_hint"))}</p>
    `;
  }

  // ============================================================ RUN wizard
  function stepState(step) {
    const f = state.f;
    if (step === "scenes") return f.selectedProducts.length ? "done" : "todo";
    if (step === "essentials") return f.ancillary ? "done" : (f.selectedProducts.length ? "attention" : "todo");
    if (step === "review") return state.preflight && state.preflight.ok && !state.preflight.results.some((r) => !r.ok) ? "done" : "todo";
    return "optional";
  }

  function renderRun() {
    if (!canProcess()) {
      return `<div class="card">${emptyState("setup", t("ui.run.locked_title"), md(t("process.incomplete")), `<a class="btn btn-primary" href="#/setup">${esc(t("ui.flow.setup_go"))}</a>`)}</div>`;
    }
    const step = state.route.step;
    const idx = STEPS.indexOf(step);
    let content = "";
    if (step === "scenes") content = renderStepScenes();
    else if (step === "essentials") content = renderStepEssentials();
    else if (step === "masks") content = renderStepMasks();
    else if (step === "tuning") content = renderStepTuning();
    else content = renderStepReview();

    const prevStep = idx > 0 ? STEPS[idx - 1] : null;
    const nextStep = idx < STEPS.length - 1 ? STEPS[idx + 1] : null;

    return `
      <div class="wizard-bar">
        <ol class="stepper">
          ${STEPS.map((st, i) => {
            const ss = stepState(st);
            const cls = [st === step ? "current" : "", ss === "done" ? "done" : "", ss === "attention" ? "attention" : "", ss === "optional" ? "optional" : ""].join(" ");
            return `
              <li class="${cls}">
                <a href="#/run/${st}" ${st === step ? 'aria-current="step"' : ""}>
                  <span class="step-n">${ss === "done" && st !== step ? icon("check", 13) : i + 1}</span>
                  <span class="step-text">
                    <span class="step-label">${esc(t(`ui.step.${st}`))}</span>
                    <span class="step-hint">${esc(t(ss === "optional" ? "ui.step.optional" : `ui.step.${st}_hint`))}</span>
                  </span>
                </a>
              </li>`;
          }).join("")}
        </ol>
        <div class="wizard-tools">
          <button type="button" class="btn btn-ghost btn-sm" data-action="profiles-open">${icon("save", 14)} ${esc(t("ui.profiles.button"))}</button>
          <button type="button" class="btn btn-ghost btn-sm" data-action="form-reset">${icon("reset", 14)} ${esc(t("ui.run.reset"))}</button>
        </div>
      </div>
      <div class="wizard">
        <div class="wizard-main">
          ${content}
          <div class="wizard-nav">
            ${prevStep ? `<a class="btn btn-ghost" href="#/run/${prevStep}">${icon("left", 15)} ${esc(t(`ui.step.${prevStep}`))}</a>` : "<span></span>"}
            ${nextStep
              ? `<a class="btn btn-primary" href="#/run/${nextStep}">${esc(t("ui.run.next", { step: t(`ui.step.${nextStep}`) }))} ${icon("right", 15)}</a>`
              : `<button type="button" class="btn btn-primary btn-lg" data-action="launch"${state.launchBusy || !state.f.selectedProducts.length ? " disabled" : ""}>${icon("play", 15)} ${esc(t("ui.run.launch", { n: state.f.selectedProducts.length }))}</button>`}
          </div>
        </div>
        <aside class="wizard-aside" id="summary-mount">${renderSummary()}</aside>
      </div>
    `;
  }

  function renderSummary() {
    const f = state.f;
    const nSel = f.selectedProducts.length;
    const effApi = effectiveApiForBatch();
    const effSensor = effectiveSensorForBatch();
    const modified = allParams().filter((p) => !MASK_MANAGED_OPT.has(p.name) && !MASK_MANAGED_ATMOS.has(p.name) && isParamModified(p)).length;
    const { errs } = buildJobsPayload({ requireAncillary: true });
    const rows = [
      [t("ui.sum.scenes"), nSel ? t("process.selected_count", { n: nSel }) : "–", "scenes"],
      [t("process.sensor"), f.sensor === "auto" ? `${t("ui.sum.auto")}${effSensor !== "auto" ? ` → ${effSensor}` : ""}` : f.sensor, "essentials"],
      [t("process.api"), f.api === "auto" ? `${t("ui.sum.auto")} → ${effApi}` : f.api, "essentials"],
      [t("ui.sum.meteo"), f.ancillary ? f.ancillary : t("ui.sum.not_chosen"), "essentials"],
      [t("process.fmt"), effApi === "v5" ? "NetCDF" : (f.fmt === "hdf4" ? "HDF" : "NetCDF"), "essentials"],
      [t("ui.sum.envi"), f.exportEnvi ? t("ui.sum.on") : t("ui.sum.off"), "essentials"],
      ...(f.postprocessOlci ? [[t("ui.sum.postprocess_olci"), t("ui.sum.on"), "essentials"]] : []),
      [t("process.preset"), f.preset === "none" ? "–" : f.preset, "essentials"],
      [t("ui.sum.land"), landmaskLabel(f.landmask), "masks"],
      [t("ui.sum.clouds"), f.cloudmaskEnabled ? t("ui.sum.on") : t("ui.sum.off"), "masks"],
      [t("ui.sum.ext_mask"), f.externalMaskPath ? baseName(f.externalMaskPath) : "–", "masks"],
      [t("ui.sum.regions"), f.customMaskRegions.length ? String(f.customMaskRegions.length) : "–", "masks"],
      [t("ui.sum.params"), modified ? t("ui.sum.modified", { n: modified }) : t("ui.sum.defaults"), "tuning"],
      [t("exec.mode"), f.execMode === "parallel" ? `${t("ui.sum.parallel")} × ${f.maxWorkers}` : t("ui.sum.serial"), "review"],
    ];
    return `
      <div class="summary">
        <div class="summary-head">
          <h3>${esc(t("ui.sum.title"))}</h3>
          ${errs.length ? badge(t("ui.sum.issues", { n: errs.length }), "warn") : badge(t("ui.sum.ready"), "ok")}
        </div>
        <dl class="summary-list">
          ${rows.map(([k, v, st]) => `<div><dt>${esc(k)}</dt><dd><a href="#/run/${st}">${esc(v)}</a></dd></div>`).join("")}
        </dl>
        ${errs.length ? `<ul class="issue-list">${errs.slice(0, 5).map((e) => `<li>${inlineMd(esc(e))}</li>`).join("")}${errs.length > 5 ? `<li class="muted">+${errs.length - 5}</li>` : ""}</ul>` : ""}
        <div data-live-ram-mount="box">${renderRamEstimateBox(false)}</div>
      </div>
    `;
  }

  function renderSummaryOnly() {
    const mount = document.getElementById("summary-mount");
    if (mount) mount.innerHTML = renderSummary();
    updateLiveRamDisplays();
    const stepper = document.querySelector(".stepper");
    if (stepper) {
      STEPS.forEach((st, i) => {
        const li = stepper.children[i];
        if (!li) return;
        const ss = stepState(st);
        li.classList.toggle("done", ss === "done");
        li.classList.toggle("attention", ss === "attention");
      });
    }
  }

  // ---------------------------------------------------------------- step 1: scenes
  function renderStepScenes() {
    const f = state.f;
    const products = state.inputs.products || [];
    const sel = new Set(f.selectedProducts);
    const showFilter = products.length > 1;
    const uploading = state.uploadFiles.length || state.uploadProgress !== null || state.uploadMessages.length;
    const uploadOpen = uploading || (state.uploaderOpen ?? !products.length);

    let detection = "";
    if (f.selectedProducts.length === 1) {
      const p = products.find((x) => x.name === f.selectedProducts[0]);
      if (p && p.detected_sensor) detection = callout("info", md(t("process.detected", { sensor: p.detected_sensor })));
      else if (p && f.sensor === "auto") detection = callout("warn", esc(t("process.detect_fail")));
    }
    const needsExplicit = new Set((state.schema && state.schema.NEEDS_EXPLICIT_SENSOR) || []);
    const eff = effectiveSensorForBatch();
    const explicit = f.sensor === "auto" && needsExplicit.has(eff)
      ? callout("warn", `${esc(t("process.explicit_sensor", { sensor: eff }))} <a href="#/run/essentials">${esc(t("ui.step.essentials"))}</a>`)
      : "";

    const est = estimateRunResources();
    const spaceNote = t("ui.disk.space_bar", { in_gb: fmtSizeMb(est.inputFreeMb), out_gb: fmtSizeMb(est.outputFreeMb) });
    return `
      <section class="card">
        ${sectionHead("layers", t("ui.scenes.title"), `${esc(t("ui.scenes.sub"))} <span class="muted">(${esc(spaceNote)})</span>`,
          `<button type="button" class="icon-btn" data-action="inputs-refresh" title="${esc(t("process.refresh"))}" aria-label="${esc(t("process.refresh"))}">${icon("refresh", 16)}</button>`)}
        ${products.length ? `
          <div class="list-tools">
            ${showFilter ? `<label class="search">${icon("search", 15)}<input type="search" id="product-filter" data-ui="productFilter" value="${esc(state.productFilter)}" placeholder="${esc(t("ui.scenes.filter_ph"))}"></label>` : "<span></span>"}
            <div class="btn-row">
              <span class="muted small">${esc(t("process.selected_count", { n: f.selectedProducts.length }))}</span>
              <button type="button" class="btn btn-ghost btn-sm" data-action="select-all">${esc(t("process.select_all"))}</button>
              <button type="button" class="btn btn-ghost btn-sm" data-action="select-none"${f.selectedProducts.length ? "" : " disabled"}>${esc(t("process.select_none"))}</button>
            </div>
          </div>
          <div class="scene-list" id="product-list">${renderProductRows(products, sel)}</div>
        ` : emptyState("folder", t("ui.scenes.empty_title"), md(t("process.no_products")))}
        ${detection}
        ${explicit}
        <div id="scenes-meteo-warn">${meteoAccountWarningHtml()}</div>
      </section>

      <details class="card disclosure-card" data-ui="uploader"${uploadOpen ? " open" : ""}>
        <summary>${icon("upload", 16)} ${esc(t("upload.header"))}</summary>
        ${renderUploader()}
      </details>
    `;
  }

  function renderProductRows(products, sel) {
    const q = state.productFilter.trim().toLowerCase();
    const shown = q ? products.filter((p) => p.name.toLowerCase().includes(q) || String(p.detected_sensor || "").toLowerCase().includes(q)) : products;
    if (!shown.length) return `<p class="muted small pad">${esc(t("ui.scenes.no_match"))}</p>`;
    return shown.map((p) => `
      <label class="scene${sel.has(p.name) ? " selected" : ""}">
        <input type="checkbox" data-product="${esc(p.name)}"${sel.has(p.name) ? " checked" : ""}>
        <span class="scene-name mono">${esc(p.name)}</span>
        ${p.size_mb > 0 ? `<span class="muted small">${esc(fmtSizeMb(p.size_mb))}</span>` : ""}
        ${p.detected_sensor ? badge(p.detected_sensor, "accent") : badge(t("ui.scenes.unknown"), "muted")}
        ${p.missing_companion ? `<span class="scene-warn md">${md(t("process.prisma_needs_pair", { product: baseName(p.name), companion: p.missing_companion }))}</span>` : ""}
      </label>
    `).join("");
  }

  function renderUploader() {
    const files = state.uploadFiles;
    return `
      <div class="dropzone" id="dropzone" data-action="pick-upload" tabindex="0" role="button" aria-label="${esc(t("upload.label"))}">
        <input type="file" id="upload-input" multiple hidden>
        <div class="dz-ico">${icon("upload", 24)}</div>
        <div>${esc(t("upload.label"))}</div>
        ${files.length ? `<div class="mono small muted dz-files">${files.map((fl) => esc(fl.name)).join(", ")}</div>` : ""}
      </div>
      <div class="btn-row">
        <button type="button" class="btn btn-primary btn-sm" data-action="upload-start"${files.length && state.uploadProgress === null ? "" : " disabled"}>${esc(t("upload.save"))}${files.length ? ` (${files.length})` : ""}</button>
      </div>
      ${state.uploadProgress !== null ? `<div class="upload-prog">${progressBar(state.uploadProgress)}<span class="small muted">${state.uploadProgress}%</span></div>` : ""}
      ${state.uploadMessages.length ? callout("info", state.uploadMessages.map((m) => `<div class="mono small">${esc(m)}</div>`).join("")) : ""}
    `;
  }

  // ---------------------------------------------------------------- step 2: essentials
  function renderStepEssentials() {
    const f = state.f;
    const sc = state.schema;
    const effApi = effectiveApiForBatch();
    const showMsi = hasAnySelectedSensor("MSI");
    const showOlci = hasAnySelectedSensor("OLCI") || effectiveSensorForBatch() === "auto";
    const creds = (state.setup && state.setup.credentials) || {};
    const ancNeeds = { NASA: creds.earthdata, ERA5: creds.cds };
    const ancIcon = { NASA: "globe", ERA5: "cloud", ECMWFT: "database", none: "layers" };

    const effSensors = selectedEffectiveSensors();
    const fmtLockedV5 = f.api === "v5" || (effSensors.length > 0 && effSensors.every((s) => v5OnlySet().has(s)));
    const untestedSensors = effSensors.filter((s) => !isSensorValidated(s));
    const sensorStatusHtml = !effSensors.length
      ? ""
      : untestedSensors.length === 0
        ? `<div style="margin-top:10px;display:flex;align-items:center;gap:8px;flex-wrap:wrap">${badge(t("ui.ess.sensor_badge_validated"), "ok")}<span class="help">${esc(t("ui.ess.sensor_validated_help"))}</span></div>`
        : `<div style="margin-top:10px">${callout("info", `${badge(t("ui.ess.sensor_badge_untested"), "warn")} <span>${esc(t("ui.ess.sensor_untested_help", { sensors: untestedSensors.join(", ") }))}</span>`)}</div>`;

    return `
      <section class="card">
        ${sectionHead("cpu", t("ui.ess.chain_title"), esc(t("ui.ess.chain_sub")))}
        <div class="form-grid">
          <div class="field">
            <label for="f-sensor">${esc(t("process.sensor"))}</label>
            <select id="f-sensor" data-bind="sensor">
              ${sc.SENSORS.map((s) => `<option value="${esc(s)}"${f.sensor === s ? " selected" : ""}>${esc(sensorOptionLabel(s))}</option>`).join("")}
            </select>
            <span class="help">${esc(f.sensor === "auto" ? t("ui.ess.sensor_auto_help", { sensor: effectiveSensorForBatch() }) : t("ui.ess.sensor_fixed_help"))}</span>
          </div>
          <div class="field">
            <label for="f-api">${esc(t("process.api"))}</label>
            <select id="f-api" data-bind="api">
              ${sc.APIS.map((a) => `<option value="${esc(a)}"${f.api === a ? " selected" : ""}>${esc(apiLabel(a))}</option>`).join("")}
            </select>
            <span class="help">${esc(t("process.api_help"))}</span>
            ${prismaApiNoteHtml()}
            ${effApi === "v5" ? `<span class="help help-accent">${esc(t("process.v5_hint"))}</span>` : ""}
          </div>
          <div class="field">
            <label for="f-fmt">${esc(t("process.fmt"))}</label>
            <select id="f-fmt" data-bind="fmt"${fmtLockedV5 ? " disabled" : ""}>
              ${sc.OUTPUT_FORMATS.map((x) => `<option value="${esc(x)}"${(fmtLockedV5 ? x === "netcdf4" : f.fmt === x) ? " selected" : ""}>${esc(fmtLabel(x))}</option>`).join("")}
            </select>
            <span class="help">${esc(t("process.fmt_help"))}</span>
          </div>
          ${showMsi ? `
            <div class="field">
              <label for="f-res">${esc(t("process.msi_res"))}</label>
              <select id="f-res" data-bind="resolution">
                ${["10", "20", "60"].map((r) => `<option value="${r}"${f.resolution === r ? " selected" : ""}>${r} m</option>`).join("")}
              </select>
            </div>` : ""}
        </div>
        ${sensorStatusHtml}
      </section>

      <section class="card">
        ${sectionHead("cloud", t("process.ancillary"), esc(t("process.ancillary_help")))}
        <div class="tiles" role="radiogroup" aria-label="${esc(t("process.ancillary"))}">
          ${sc.ANCILLARY_SOURCES.map((a) => {
            const needsAccount = a === "NASA" || a === "ERA5";
            const hasAccount = Boolean(ancNeeds[a]);
            return `
              <label class="tile${f.ancillary === a ? " selected" : ""}">
                <input type="radio" name="f-anc" value="${esc(a)}" data-bind="ancillary"${f.ancillary === a ? " checked" : ""}>
                <span class="tile-ico">${icon(ancIcon[a] || "cloud", 18)}</span>
                <span class="tile-body">
                  <strong>${esc(ancillaryLabel(a))}</strong>
                  <span class="small ${needsAccount && !hasAccount ? "text-warn" : "muted"}">${esc(
                    needsAccount ? (hasAccount ? t("ui.ess.account_ok") : t("ui.ess.account_missing")) : t(`ui.ess.anc_${a}`)
                  )}</span>
                </span>
              </label>`;
          }).join("")}
        </div>
        ${!f.ancillary ? callout("info", esc(t("process.ancillary_need_choice"))) : ""}
        ${(f.ancillary === "NASA" && !creds.earthdata) || (f.ancillary === "ERA5" && !creds.cds)
          ? callout("warn", `${inlineMd(esc(t("process.ancillary_missing_creds", { source: f.ancillary })))} <a href="#/setup">${esc(t("ui.nav.setup"))}</a>`)
          : ""}
        ${(() => {
          const msgs = v5MissingMeteoMessages();
          return msgs.length
            ? callout("err", `${msgs.map((m) => md(m)).join(" ")} <a href="#/setup">${esc(t("ui.nav.setup"))}</a>`)
            : "";
        })()}
      </section>

      <section class="card">
        ${sectionHead("sliders", t("ui.ess.output_title"), esc(t("ui.ess.output_sub")))}
        <div class="form-grid">
          <div class="field">
            <label for="f-preset">${esc(t("process.preset"))}</label>
            <select id="f-preset" data-bind="preset">
              ${sc.PRESETS.map((p) => `<option value="${esc(p)}"${f.preset === p ? " selected" : ""}>${esc(presetLabel(p))}</option>`).join("")}
            </select>
            <span class="help">${esc(t("process.preset_help"))}</span>
          </div>
          ${f.selectedProducts.length === 1 ? `
            <div class="field">
              <label for="f-outname">${esc(t("process.output_name"))}</label>
              <input type="text" id="f-outname" data-bind="outputName" value="${esc(f.outputName)}" placeholder="${esc(t("ui.ess.outname_ph"))}">
              <span class="help">${esc(t("process.output_name_help"))}</span>
            </div>` : `
            <div class="field">
              <span class="label">${esc(t("process.output_name"))}</span>
              <span class="help">${esc(t("ui.ess.outname_batch"))}</span>
            </div>`}
        </div>
        <label class="check">
          <input type="checkbox" id="f-export-envi" data-bind="exportEnvi"${f.exportEnvi ? " checked" : ""}>
          <span><strong>${esc(t("process.export_envi"))}</strong><br><span class="help">${esc(t("process.export_envi_help"))}</span></span>
        </label>
        ${showOlci ? `
        <label class="check" style="margin-top:8px">
          <input type="checkbox" id="f-postprocess-olci" data-bind="postprocessOlci"${f.postprocessOlci ? " checked" : ""}>
          <span><strong>${esc(t("process.postprocess_olci"))}</strong><br><span class="help">${esc(t("process.postprocess_olci_help"))}</span></span>
        </label>` : ""}
      </section>
      <div data-live-ram-mount="compact">${renderRamEstimateBox(true)}</div>
    `;
  }

  // ---------------------------------------------------------------- step 3: masks
  function renderStepMasks() {
    const f = state.f;
    const sc = state.schema;
    const isV5 = effectiveApiForBatch() === "v5";
    const effSensors = selectedEffectiveSensors();
    const lockedV5 = f.api === "v5" || (effSensors.length > 0 && effSensors.every((s) => v5OnlySet().has(s)));
    const masks = state.masks && state.masks.length
      ? state.masks
      : (state.inputs.mask_candidates || []).map((p) => ({ name: baseName(p), path: p, source: String(p).includes("auxdata/masks") ? "auxdata/masks" : "input", size_kb: null, deletable: false }));
    const cloudParams = ["thres_Rcloud", "thres_Rcloud_std", "band_cloudmask"].map(findParamDef).filter((p) => p.type !== "text");
    const landIcons = { mask: "map", process: "layers", gsw: "globe" };
    const bitInvalid = findParamDef("BITMASK_INVALID");
    const bitReject = findParamDef("BITMASK_REJECT");
    const bmModified = isParamModified(bitInvalid) || isParamModified(bitReject);

    return `
      <section class="card">
        ${sectionHead("map", t("mask.land_title"), esc(t("process.landmask_help")))}
        <div class="tiles tiles-3" role="radiogroup" aria-label="${esc(t("process.landmask"))}">
          ${sc.LANDMASK_MODES.map((m) => `
            <label class="tile${f.landmask === m ? " selected" : ""}">
              <input type="radio" name="f-land" value="${esc(m)}" data-bind="landmask"${f.landmask === m ? " checked" : ""}>
              <span class="tile-ico">${icon(landIcons[m] || "map", 18)}</span>
              <span class="tile-body"><strong>${esc(landmaskLabel(m))}</strong><span class="small muted">${esc(t(`ui.mask.land_${m}`))}</span></span>
            </label>`).join("")}
        </div>
        ${f.landmask === "process" ? callout("info", esc(t("process.landmask_process_note"))) : ""}
        ${f.landmask === "gsw" ? `
          <div class="form-grid">
            <div class="field">
              <label for="f-gsw-thr">${esc(t("process.gsw_threshold"))}</label>
              <input type="number" id="f-gsw-thr" min="0" max="100" step="1" data-bind="gswThreshold" value="${esc(f.gswThreshold)}"${isV5 ? " disabled" : ""}>
              <span class="help">${esc(isV5 ? t("mask.v5_gsw_thr_note") : t("process.gsw_threshold_help"))}</span>
            </div>
            <div class="field">
              <label for="f-gsw-agg">${esc(t("process.gsw_agg"))}</label>
              <select id="f-gsw-agg" data-bind="gswAgg">
                ${sc.GSW_AGG_VALUES.map((v) => `<option value="${v}"${Number(f.gswAgg) === Number(v) ? " selected" : ""}>${v}</option>`).join("")}
              </select>
              <span class="help">${esc(t("process.gsw_agg_help"))}</span>
            </div>
          </div>` : ""}
        ${f.landmask !== "process" ? `
          <label class="check">
            <input type="checkbox" id="f-ple" data-bind="processLandExtra"${f.processLandExtra ? " checked" : ""}>
            <span>${esc(t("process.process_land_extra"))}</span>
          </label>` : ""}
      </section>

      <section class="card">
        ${sectionHead("cloud", t("mask.cloud_title"), "", `
          <label class="switch">
            <input type="checkbox" id="f-cloud" data-bind="cloudmaskEnabled"${f.cloudmaskEnabled ? " checked" : ""}>
            <span class="switch-track"></span><span>${esc(t("mask.cloud_enabled"))}</span>
          </label>`)}
        ${f.cloudmaskEnabled
          ? `<div class="form-grid">${cloudParams.map(paramField).join("")}</div>`
          : callout("info", esc(t("mask.cloud_disabled_note")))}
      </section>

      <section class="card">
        ${sectionHead("square", t("mask.external_title"), esc(t("mask.upload_hint")), `
          <input type="file" id="mask-input" multiple accept=".nc,.hdf,.h5,.tif,.tiff,.npy" hidden>
          <button type="button" class="btn btn-ghost btn-sm" data-action="mask-pick">${icon("upload", 14)} ${esc(t("mask.upload_btn"))}</button>`)}
        ${lockedV5 ? callout("warn", esc(t("mask.v5_external_note"))) : ""}
        ${state.maskUploadMessages.length ? callout("info", state.maskUploadMessages.map((m) => `<div class="mono small">${esc(m)}</div>`).join("")) : ""}
        <div class="form-grid">
          <div class="field">
            <label for="f-extmask">${esc(t("process.external_mask"))}</label>
            <select id="f-extmask" data-bind="externalMaskPath">
              <option value="">${esc(t("process.external_mask_none"))}</option>
              ${masks.map((m) => `<option value="${esc(m.path)}"${f.externalMaskPath === m.path ? " selected" : ""}>${esc(m.name)}${m.source ? ` (${esc(m.source)})` : ""}</option>`).join("")}
              ${f.externalMaskPath && !masks.some((m) => m.path === f.externalMaskPath) ? `<option value="${esc(f.externalMaskPath)}" selected>${esc(baseName(f.externalMaskPath))} (!)</option>` : ""}
            </select>
            <span class="help">${esc(t("process.external_mask_help"))}</span>
          </div>
          ${f.externalMaskPath ? `
            <div class="field">
              <label for="f-extmask-var">${esc(t("mask.var_name"))}</label>
              <input type="text" id="f-extmask-var" data-bind="externalMaskVar" value="${esc(f.externalMaskVar)}" placeholder="${esc(t("mask.var_name_ph"))}">
            </div>
            <label class="check field-full">
              <input type="checkbox" id="f-extmask-inv" data-bind="invertExternalMask"${f.invertExternalMask ? " checked" : ""}>
              <span>${esc(t("mask.invert"))}</span>
            </label>` : ""}
        </div>
        ${masks.some((m) => m.deletable) ? `
          <details class="disclosure">
            <summary>${esc(t("ui.mask.manage_files", { n: masks.filter((m) => m.deletable).length }))}</summary>
            <div class="file-rows">
              ${masks.filter((m) => m.deletable).map((m) => `
                <div class="file-row">
                  <span class="file-ico">${icon("square", 15)}</span>
                  <span class="mono ellipsis">${esc(m.name)}</span>
                  <span class="muted small">${m.size_kb != null ? `${esc(String(m.size_kb))} KB` : ""}</span>
                  <button type="button" class="icon-btn danger" data-action="mask-delete" data-name="${esc(m.name)}" title="${esc(t("mask.delete_btn"))}" aria-label="${esc(t("mask.delete_btn"))}">${icon("trash", 15)}</button>
                </div>`).join("")}
            </div>
          </details>` : ""}
      </section>

      <section class="card">
        ${sectionHead("square", t("mask.regions_title"), esc(t("mask.regions_hint")),
          `<button type="button" class="btn btn-ghost btn-sm" data-action="region-add">${esc(t("mask.region_add"))}</button>`)}
        ${lockedV5 ? callout("warn", esc(t("mask.v5_external_note"))) : ""}
        ${f.customMaskRegions.length ? `
          <div class="field narrow">
            <label for="f-region-mode">${esc(t("mask.region_mode"))}</label>
            <select id="f-region-mode" data-bind="customMaskMode">
              <option value="exclude"${f.customMaskMode === "exclude" ? " selected" : ""}>${esc(t("mask.mode_exclude"))}</option>
              <option value="include"${f.customMaskMode === "include" ? " selected" : ""}>${esc(t("mask.mode_include"))}</option>
            </select>
          </div>
          <div class="regions">
            ${f.customMaskRegions.map((reg, idx) => `
              <div class="region">
                <span class="region-n">#${idx + 1}</span>
                ${["sline", "eline", "scol", "ecol"].map((k) => `
                  <div class="field">
                    <label for="reg-${k}-${idx}">${esc(t(`param.${k}.label`))}</label>
                    <input type="number" id="reg-${k}-${idx}" min="${k === "eline" || k === "ecol" ? -1 : 0}" data-region="${idx}" data-region-key="${k}" value="${esc(String(reg[k] ?? (k === "eline" || k === "ecol" ? -1 : 0)))}">
                  </div>`).join("")}
                <button type="button" class="icon-btn danger" data-action="region-remove" data-idx="${idx}" title="${esc(t("mask.region_remove"))}" aria-label="${esc(t("mask.region_remove"))}">${icon("trash", 15)}</button>
              </div>`).join("")}
          </div>` : `<p class="muted small">${esc(t("ui.mask.no_regions"))}</p>`}
      </section>

      <details class="card disclosure-card" data-ui="bitmask"${!state.closedGroups.has("bitmask") && (bmModified || state.openGroups.has("bitmask")) ? " open" : ""}>
        <summary>${icon("bits", 16)} ${esc(t("mask.bitmask_title"))} ${bmModified ? badge(t("ui.sum.custom"), "accent") : `<span class="muted small">${esc(t("ui.step.optional"))}</span>`}</summary>
        <p class="muted small">${esc(t("ui.mask.bitmask_sub"))}</p>
        <div class="btn-row">
          <button type="button" class="btn btn-ghost btn-sm" data-action="bitmask-preset" data-value="551">${esc(t("mask.preset_default"))}</button>
          <button type="button" class="btn btn-ghost btn-sm" data-action="bitmask-preset" data-value="550">${esc(t("mask.preset_no_land"))}</button>
          <button type="button" class="btn btn-ghost btn-sm" data-action="bitmask-preset" data-value="549">${esc(t("mask.preset_no_cloud"))}</button>
          <button type="button" class="btn btn-ghost btn-sm" data-action="bitmask-preset" data-value="0">${esc(t("mask.preset_none"))}</button>
        </div>
        <div class="form-grid">${paramField(bitInvalid)}${paramField(bitReject)}</div>
      </details>
    `;
  }

  // ---------------------------------------------------------------- step 4: fine tuning
  function renderStepTuning() {
    const f = state.f;
    const effApi = effectiveApiForBatch();
    const groups = (state.schema.PARAM_GROUPS || []);
    const crop = groups.find((g) => g.id === "crop");
    const rest = groups.filter((g) => g.id !== "crop");

    const groupHtml = rest.map((grp) => {
      const visible = grp.params.filter((p) => !(grp.id === "atmosphere" && MASK_MANAGED_ATMOS.has(p.name)) && !(grp.id === "optimization" && MASK_MANAGED_OPT.has(p.name)));
      const nMod = visible.filter(isParamModified).length + (grp.id === "bands" && f.advancedText.trim() ? 1 : 0);
      const apiTag = grp.api === "v4" || grp.api === "v5"
        ? badge(grp.api === effApi ? t("ui.tune.applies", { api: grp.api }) : t("ui.tune.not_applies", { api: grp.api }), grp.api === effApi ? "accent" : "muted")
        : "";
      const open = !state.closedGroups.has(grp.id) && (state.openGroups.has(grp.id) || nMod > 0);
      return `
        <details class="group" data-ui="group" data-group="${esc(grp.id)}"${open ? " open" : ""}>
          <summary>
            <span class="group-title">${esc(t(`group.${grp.id}`))}</span>
            ${apiTag}
            ${nMod ? badge(t("ui.sum.modified", { n: nMod }), "warn") : ""}
          </summary>
          <div class="form-grid">${visible.map(paramField).join("")}</div>
          ${grp.id === "bands" ? `
            <div class="field field-full">
              <label for="f-advanced">${esc(t("process.advanced"))}</label>
              <textarea id="f-advanced" class="mono" rows="4" data-bind="advancedText" spellcheck="false">${esc(f.advancedText)}</textarea>
              <div class="help md">${md(t("process.advanced_help"))}</div>
            </div>` : ""}
        </details>`;
    }).join("");

    return `
      ${callout("info", esc(t("ui.tune.intro")))}
      <div data-live-ram-mount="compact">${renderRamEstimateBox(true)}</div>
      <section class="card">
        ${sectionHead("cpu", t("group.crop"), esc(t("ui.tune.crop_sub")))}
        <div class="form-grid">${crop ? crop.params.map(paramField).join("") : ""}</div>
      </section>
      <section class="card">
        ${sectionHead("sliders", t("ui.tune.groups_title"), esc(t("ui.tune.groups_sub")))}
        <div class="groups">${groupHtml}</div>
      </section>
      ${f.selectedProducts.length >= 2 ? renderOverrides() : ""}
    `;
  }

  function renderOverrides() {
    const f = state.f;
    const sc = state.schema;
    const sel = (field, opts, labelFn, prod, ov) => `
      <select data-ov-prod="${esc(prod)}" data-ov-field="${field}" aria-label="${esc(field)}">
        <option value="">${esc(t("ui.ov_inherit"))}</option>
        ${opts.map((o) => `<option value="${esc(o)}"${ov[field] === o ? " selected" : ""}>${esc(labelFn(o))}</option>`).join("")}
      </select>`;
    const anyOv = Object.values(f.overrides).some((o) => o && Object.values(o).some((v) => v));
    return `
      <details class="card disclosure-card" data-ui="overrides"${!state.closedGroups.has("overrides") && (anyOv || state.openGroups.has("overrides")) ? " open" : ""}>
        <summary>${icon("list", 16)} ${esc(t("override.toggle"))} ${anyOv ? badge(t("ui.sum.custom"), "accent") : `<span class="muted small">${esc(t("ui.step.optional"))}</span>`}</summary>
        <div class="row-between">
          <p class="muted small">${esc(t("override.hint"))}</p>
          <button type="button" class="btn btn-ghost btn-sm" data-action="overrides-reset"${anyOv ? "" : " disabled"}>${esc(t("override.reset"))}</button>
        </div>
        <div class="table-wrap">
          <table class="table table-compact">
            <thead><tr>
              <th>${esc(t("override.product"))}</th><th>${esc(t("process.sensor"))}</th><th>${esc(t("process.api"))}</th>
              <th>${esc(t("process.ancillary"))}</th><th>${esc(t("process.landmask"))}</th><th>${esc(t("process.output_name"))}</th><th>${esc(t("override.custom_params"))}</th>
            </tr></thead>
            <tbody>
              ${f.selectedProducts.map((prod) => {
                const ov = f.overrides[prod] || {};
                return `<tr>
                  <td class="mono ellipsis" title="${esc(prod)}">${esc(baseName(prod))}</td>
                  <td>${sel("sensor", sc.SENSORS, sensorOptionLabel, prod, ov)}</td>
                  <td>${sel("api", sc.APIS, apiLabel, prod, ov)}</td>
                  <td>${sel("ancillary", sc.ANCILLARY_SOURCES, ancillaryLabel, prod, ov)}</td>
                  <td>${sel("landmask", sc.LANDMASK_MODES, landmaskLabel, prod, ov)}</td>
                  <td><input type="text" data-ov-prod="${esc(prod)}" data-ov-field="output_name" value="${esc(ov.output_name || "")}" placeholder="${esc(t("ui.ov_inherit"))}"></td>
                  <td><input type="text" class="mono" data-ov-prod="${esc(prod)}" data-ov-field="custom_params" value="${esc(ov.custom_params || "")}" placeholder="max_iter=50"></td>
                </tr>`;
              }).join("")}
            </tbody>
          </table>
        </div>
      </details>
    `;
  }

  // ---------------------------------------------------------------- parameter fields
  function paramField(p) {
    const f = state.f;
    const val = f.paramValues[p.name];
    const label = t(`param.${p.name}.label`);
    const help = t(`param.${p.name}.help`);
    const id = `p-${p.name}`;
    const modified = isParamModified(p);
    const resetBtn = modified
      ? `<button type="button" class="reset-btn" data-action="param-reset" data-name="${esc(p.name)}" title="${esc(t("ui.tune.reset_param"))}" aria-label="${esc(t("ui.tune.reset_param"))}">${icon("reset", 12)}</button>`
      : "";
    const labelRow = (forId) => `<div class="label-row"><label for="${forId}">${esc(label)}</label>${modified ? '<span class="mod-dot" aria-hidden="true"></span>' : ""}${resetBtn}<code class="pname">${esc(p.name)}</code></div>`;

    if (p.type === "bool") {
      return `
        <div class="field${modified ? " is-mod" : ""}">
          <div class="label-row"><label class="check">
            <input type="checkbox" id="${id}" data-param="${esc(p.name)}"${val ? " checked" : ""}>
            <span>${esc(label)}</span></label>${modified ? '<span class="mod-dot" aria-hidden="true"></span>' : ""}${resetBtn}<code class="pname">${esc(p.name)}</code></div>
          <span class="help">${esc(help)}</span>
        </div>`;
    }
    if (p.type === "select") {
      return `
        <div class="field${modified ? " is-mod" : ""}">
          ${labelRow(id)}
          <select id="${id}" data-param="${esc(p.name)}">
            ${p.options.map((opt) => `<option value="${esc(String(opt))}"${String(val) === String(opt) ? " selected" : ""}>${esc(optionLabel(p.name, opt))}</option>`).join("")}
          </select>
          <span class="help">${esc(help)}</span>
        </div>`;
    }
    if (p.type === "multiselect") {
      const arr = Array.isArray(val) ? val : [];
      return `
        <div class="field field-full${modified ? " is-mod" : ""}">
          <div class="label-row"><span class="label">${esc(label)}</span>${modified ? '<span class="mod-dot" aria-hidden="true"></span>' : ""}${resetBtn}<code class="pname">${esc(p.name)}</code></div>
          <div class="chips">
            ${p.options.map((opt) => `
              <label class="chip"><input type="checkbox" data-param-multi="${esc(p.name)}" value="${esc(opt)}"${arr.includes(opt) ? " checked" : ""}><span>${esc(optionLabel(p.name, opt))}</span></label>`).join("")}
          </div>
          <span class="help">${esc(help)}</span>
        </div>`;
    }
    if (p.type === "bitmask") {
      const num = Number(val) || 0;
      const flags = (state.schema && state.schema.L2_FLAGS) || {};
      return `
        <div class="field field-full${modified ? " is-mod" : ""}">
          ${labelRow(id)}
          <div class="bitmask">
            <div class="bitmask-head">
              <input type="number" id="${id}" min="0" data-param-bitmask="${esc(p.name)}" value="${num}">
              <code data-bitmask-hex="${esc(p.name)}">0x${num.toString(16).toUpperCase()}</code>
            </div>
            <div class="bitmask-flags">
              ${Object.entries(flags).map(([fname, bit]) => `
                <label class="chip"><input type="checkbox" data-bitmask-flag="${esc(p.name)}" data-bit="${bit}"${(num & bit) !== 0 ? " checked" : ""}><span>${esc(fname)} <span class="muted">${bit}</span></span></label>`).join("")}
            </div>
          </div>
          <span class="help">${esc(help)}</span>
        </div>`;
    }
    if (p.type === "json") {
      return `
        <div class="field${modified ? " is-mod" : ""}">
          ${labelRow(id)}
          <input type="text" class="mono" id="${id}" data-param="${esc(p.name)}" value="${esc(val || "")}" placeholder="null" spellcheck="false">
          <span class="help">${esc(help)}</span>
        </div>`;
    }
    const maxCap = p.name === "multiprocessing" ? effectiveMaxCores() : p.max;
    const attrs = [
      p.min !== undefined ? `min="${p.min}"` : "",
      maxCap !== undefined ? `max="${maxCap}"` : "",
      p.step !== undefined ? `step="${p.step}"` : `step="${p.type === "float" ? "any" : "1"}"`,
    ].filter(Boolean).join(" ");
    return `
      <div class="field${modified ? " is-mod" : ""}">
        ${labelRow(id)}
        <input type="number" id="${id}" data-param="${esc(p.name)}" ${attrs} value="${esc(String(val ?? ""))}">
        <span class="help">${esc(help)}</span>
      </div>`;
  }

  // ---------------------------------------------------------------- step 5: review & launch
  function renderStepReview() {
    const f = state.f;
    const res = (state.jobs && state.jobs.resources) || {};
    const cpus = effectiveMaxCores();
    const maxW = Math.max(1, cpus);
    const canParallel = maxW >= 2;
    if (!canParallel && f.execMode === "parallel") f.execMode = "serial";
    if (f.maxWorkers > Math.max(2, maxW)) f.maxWorkers = Math.max(2, maxW);
    if (f.maxWorkers < 2) f.maxWorkers = 2;
    const availMb = res.mem_available_mb;
    const cfgRamGb = state.resourceSettings && state.resourceSettings.max_ram_gb;
    const availGb = availMb != null ? (availMb / 1024).toFixed(1) : "–";
    const totalGb = cfgRamGb != null ? Number(cfgRamGb).toFixed(1) : (res.mem_total_mb != null ? (res.mem_total_mb / 1024).toFixed(1) : "–");
    const est = estimateRunResources();
    const ri = ramInfo();
    const ramWarn = (f.execMode === "parallel" && est.ramStatus === "warn") || est.ramStatus === "critical";
    const { errs } = buildJobsPayload({ requireAncillary: true });
    const multi = f.selectedProducts.length > 1;

    return `
      <section class="card">
        ${sectionHead("list", t("ui.review.jobs_title"), esc(t("ui.review.jobs_sub", { n: f.selectedProducts.length })))}
        ${f.selectedProducts.length ? `
          <div class="table-wrap">
            <table class="table">
              <thead><tr>
                <th>${esc(t("override.product"))}</th><th>${esc(t("process.sensor"))}</th><th>${esc(t("process.api"))}</th>
                <th>${esc(t("ui.sum.meteo"))}</th><th>${esc(t("ui.sum.land"))}</th><th>${esc(t("process.fmt"))}</th>
              </tr></thead>
              <tbody>
                ${f.selectedProducts.map((name) => {
                  const ji = jobInfo(name);
                  return `<tr>
                    <td class="mono ellipsis td-name" title="${esc(name)}">${esc(baseName(name))}${ji.output ? `<div class="muted small">→ ${esc(ji.output)}</div>` : ""}</td>
                    <td>${esc(ji.sensor)}</td>
                    <td>${badge(ji.api, ji.api === "v5" ? "accent" : "")}</td>
                    <td>${ji.ancillary ? esc(ji.ancillary) : `<span class="text-warn">${esc(t("ui.sum.not_chosen"))}</span>`}</td>
                    <td>${esc(ji.landmask)}</td>
                    <td>${esc(ji.fmt === "netcdf4" ? "NetCDF" : "HDF")}</td>
                  </tr>`;
                }).join("")}
              </tbody>
            </table>
          </div>` : emptyState("layers", t("ui.issue.no_scenes"), "", `<a class="btn btn-primary" href="#/run/scenes">${esc(t("ui.step.scenes"))}</a>`)}
      </section>

      <section class="card">
        ${sectionHead("cpu", t("exec.mode"), esc(t("exec.ram_hint", { avail: availGb, total: totalGb })))}
        <div class="tiles tiles-2" role="radiogroup" aria-label="${esc(t("exec.mode"))}">
          <label class="tile${f.execMode === "serial" ? " selected" : ""}">
            <input type="radio" name="f-exec" value="serial" data-bind="execMode"${f.execMode === "serial" ? " checked" : ""}>
            <span class="tile-body"><strong>${esc(t("exec.serial"))}</strong><span class="small muted">${esc(t("exec.serial_help"))}</span></span>
          </label>
          <label class="tile${f.execMode === "parallel" ? " selected" : ""}${multi && canParallel ? "" : " is-dim"}">
            <input type="radio" name="f-exec" value="parallel" data-bind="execMode"${f.execMode === "parallel" ? " checked" : ""}${canParallel ? "" : " disabled"}>
            <span class="tile-body"><strong>${esc(t("exec.parallel"))}</strong><span class="small muted">${esc(t("exec.parallel_help"))}</span></span>
          </label>
        </div>
        ${f.execMode === "parallel" ? `
          <div class="form-grid">
            <div class="field">
              <label for="f-workers">${esc(t("exec.workers"))}: <strong>${f.maxWorkers}</strong></label>
              <input type="range" id="f-workers" min="2" max="${maxW}" value="${f.maxWorkers}" data-bind="maxWorkers">
              <span class="help">${esc(t("exec.workers_help"))}</span>
            </div>
            <label class="check">
              <input type="checkbox" id="f-balance" data-bind="balanceCores"${f.balanceCores ? " checked" : ""}>
              <span><strong>${esc(t("exec.balance_cores"))}</strong><br><span class="help">${esc(t("exec.balance_cores_help"))}</span></span>
            </label>
          </div>
          ` : ""}
        ${ri.dockerStatus === "low" ? callout("err", `<strong>${esc(t("ui.ram.docker_low", { gb: ri.dockerGb || "?" }))}</strong><br><span class="small">${esc(t("ui.ram.docker_low_hint"))}</span>`) : ""}
        ${ri.hostStatus === "low" ? callout("warn", esc(t("ui.ram.host_low", { gb: ri.hostGb || "?" }))) : ""}
        <div data-live-ram-mount="compact" style="margin-top:12px">${renderRamEstimateBox(true)}</div>
        ${ramWarn ? callout("warn", esc(t("exec.ram_warn", { n: f.execMode === "parallel" ? f.maxWorkers : 1 }))) : ""}
      </section>

      <section class="card">
        ${sectionHead("check", t("ui.review.check_title"), esc(t("ui.review.check_sub")),
          `<button type="button" class="btn btn-ghost btn-sm" data-action="preflight"${state.preflightBusy || !f.selectedProducts.length ? " disabled" : ""}>${icon("refresh", 14)} ${esc(state.preflightBusy ? t("preflight.checking") : t("ui.review.recheck"))}</button>`)}
        ${renderPreflight()}
      </section>

      ${errs.length ? callout("err", `<strong>${esc(t("ui.review.blockers"))}</strong><ul>${errs.map((e) => `<li>${inlineMd(esc(e))}</li>`).join("")}</ul>`) : ""}
      ${state.launchErrors.length ? callout("err", state.launchErrors.map((e) => `<div>${inlineMd(esc(e))}</div>`).join("")) : ""}
    `;
  }

  function renderPreflight() {
    if (state.preflightBusy) return `<div class="muted">${esc(t("preflight.checking"))}</div>${progressBar(0, true)}`;
    const pf = state.preflight;
    if (!pf) return `<p class="muted small">${esc(t("ui.review.not_checked"))}</p>`;
    if (pf.error) return callout("err", esc(pf.error));
    const hasErr = !pf.ok || pf.results.some((r) => !r.ok);
    const hasWarn = pf.low_disk || pf.results.some((r) => (r.warnings || []).length > 0);
    const kind = hasErr ? "err" : hasWarn ? "warn" : "ok";
    const headline = hasErr ? t("preflight.has_errors") : hasWarn ? t("preflight.has_warnings") : t("preflight.ok_all", { n: pf.results.length });
    const sys = [];
    if (pf.auxdata_ok === false) sys.push(`<li class="pf-err">${esc(t("preflight.auxdata_bad", { problems: (pf.auxdata_problems || []).join(", ") || "?" }))}</li>`);
    const diskEst = pf.disk_estimate || {};
    const outAvail = Math.round(pf.output_free_space_mb ?? pf.free_space_mb ?? 0);
    const reqOut = Math.round(diskEst.required_output_mb ?? 500);
    if (pf.disk_out_ok === false) {
      sys.push(`<li class="pf-err">${esc(t("ui.disk.insufficient", { avail: outAvail, req: reqOut }))}</li>`);
    } else if (pf.disk_data_ok === false) {
      sys.push(`<li class="pf-err">${esc(t("ui.disk.data_insufficient", { req: Math.round(diskEst.required_data_mb ?? 400) }))}</li>`);
    } else if (pf.disk_tight || pf.low_disk) {
      sys.push(`<li class="pf-warn">${esc(t("ui.disk.tight", { avail: outAvail, req: reqOut }))}</li>`);
    } else {
      sys.push(`<li class="pf-info">${esc(t("ui.disk.ok", { avail: outAvail, req: reqOut }))}</li>`);
    }
    return `
      ${callout(kind, `<strong>${esc(headline)}</strong>`)}
      ${sys.length ? `<ul class="pf-list">${sys.join("")}</ul>` : ""}
      <div class="pf-items">
        ${pf.results.map((r) => `
          <details class="pf-item"${(r.errors || []).length || (r.warnings || []).length ? " open" : ""}>
            <summary>
              <span class="pf-state pf-${!r.ok ? "err" : (r.warnings || []).length ? "warn" : "ok"}">${icon(!r.ok ? "x" : (r.warnings || []).length ? "alert" : "check", 13)}</span>
              <span class="mono ellipsis">${esc(r.input_name || baseName(r.input))}</span>
            </summary>
            <ul class="pf-list">
              ${(r.errors || []).map((e) => `<li class="pf-err">${esc(e)}</li>`).join("")}
              ${(r.warnings || []).map((w) => `<li class="pf-warn">${esc(w)}</li>`).join("")}
              ${(r.info || []).map((i) => `<li class="pf-info">${esc(i)}</li>`).join("")}
            </ul>
          </details>`).join("")}
      </div>
    `;
  }

  function autoPreflight() {
    if (!canProcess() || state.preflightBusy || state.preflight || !state.f.selectedProducts.length) return;
    runPreflight();
  }

  async function runPreflight() {
    const { errs, jobs } = buildJobsPayload({ requireAncillary: false });
    if (errs.length || !jobs.length) {
      state.preflight = null;
      if (state.route.view === "run") renderPage();
      return;
    }
    const gen = state.preflightGen;
    state.preflightBusy = true;
    if (state.route.view === "run") renderPage();
    let result;
    try {
      const f = state.f;
      const pf = await api("/api/jobs/preflight", {
        method: "POST",
        body: JSON.stringify({
          jobs,
          mode: f.execMode,
          max_workers: f.execMode === "serial" ? 1 : f.maxWorkers,
          balance_cores: Boolean(f.balanceCores),
        }),
      });
      if (pf && Array.isArray(pf.results)) {
        pf.results.forEach((r, idx) => {
          // "auto" is what buildJobsPayload sends when no meteo source was chosen.
          if (jobs[idx] && jobs[idx].ancillary === "auto") r.warnings = [...(r.warnings || []), t("process.ancillary_need_choice")];
        });
      }
      result = pf;
    } catch (err) {
      result = { error: errText(err), results: [] };
    }
    state.preflightBusy = false;
    // The form changed while the check was running: drop the stale reply.
    if (gen === state.preflightGen) state.preflight = result;
    if (state.route.view === "run") {
      renderPage();
      if (gen !== state.preflightGen && state.route.step === "review") autoPreflight();
    }
  }

  async function launch() {
    state.launchErrors = [];
    const { errs, jobs } = buildJobsPayload({ requireAncillary: true });
    if (errs.length) {
      state.launchErrors = errs;
      if (state.route.step !== "review") go("run", "review");
      else renderPage();
      return;
    }
    state.launchBusy = true;
    renderPage();
    try {
      const f = state.f;
      const res = await api("/api/jobs/enqueue", {
        method: "POST",
        body: JSON.stringify({ mode: f.execMode, max_workers: f.execMode === "serial" ? 1 : f.maxWorkers, jobs }),
      });
      state.lastBatchId = res.batch_id;
      lsSet(STORE.batch, res.batch_id);
      state.batchRows = [];
      state.batchFailedCount = 0;
      state.jobs = res.state;
      syncPrevRunning();
      connectSSE();
      toast("ok", t("ui.run.launched", { n: res.count || jobs.length }));
      state.launchBusy = false;
      go("activity", "live");
    } catch (err) {
      state.launchErrors = [errText(err)];
      state.launchBusy = false;
      renderPage();
    }
  }

  // ============================================================ ACTIVITY
  function renderActivity() {
    const tab = state.route.tab;
    return `
      <div class="segmented" role="group">
        <a href="#/activity/live" role="tab" class="${tab === "live" ? "active" : ""}" aria-selected="${tab === "live"}">${icon("activity", 15)} ${esc(t("ui.act.live"))}</a>
        <a href="#/activity/history" role="tab" class="${tab === "history" ? "active" : ""}" aria-selected="${tab === "history"}">${icon("list", 15)} ${esc(t("tab.history"))}</a>
      </div>
      ${tab === "history" ? renderHistory() : `<div id="live-mount">${renderLiveContent()}</div>`}
    `;
  }

  function renderLiveContent() {
    const jobs = state.jobs || {};
    const active = jobs.active || [];
    const queue = jobs.queue || [];
    let html = "";
    if (state.lastBatchId && state.batchRows.length && !batchStillRunning()) {
      html += `<section class="card">${renderBatchOutcome(false)}</section>`;
    }
    if (!active.length && !queue.length) {
      html += `<section class="card">${emptyState("activity", t("exec.no_jobs"), esc(t("ui.act.idle_body")),
        canProcess() ? `<a class="btn btn-primary" href="#/run/scenes">${esc(t("ui.flow.run_go"))}</a>` : "")}</section>`;
      return html;
    }
    const cpus = (jobs.resources && jobs.resources.cpu_count) || 4;
    html += `
      <section class="card card-live">
        <div data-live-dyn>${renderLiveDyn()}</div>
        <div class="live-meta">
          <span class="live-controls">
            <label for="live-workers" class="small">${esc(t("exec.live_workers"))}</label>
            <input type="number" id="live-workers" min="1" max="${Math.min(32, cpus)}" value="${esc(jobs.max_workers || 1)}" data-ui="live-workers">
            <button type="button" class="btn btn-danger-ghost btn-sm" data-action="cancel-all">${esc(t("exec.cancel_all"))}</button>
          </span>
        </div>
      </section>
      ${active.map(renderJobCard).join("")}
      ${queue.length ? `
        <section class="card">
          ${sectionHead("list", t("exec.queue_title", { n: queue.length }), "")}
          <div class="queue">
            ${queue.map((q, i) => `
              <div class="queue-row">
                <span class="queue-n">${i + 1}</span>
                <span class="mono ellipsis">${esc(q.input_name || baseName(q.input))}</span>
                ${badge(`${q.sensor || "auto"} · ${q.api || "auto"}`)}
                <button type="button" class="btn btn-ghost btn-sm" data-action="cancel-run" data-run="${esc(q.run_id)}">${esc(t("exec.remove_queued"))}</button>
              </div>`).join("")}
          </div>
        </section>` : ""}
    `;
    return html;
  }

  function renderLiveDyn() {
    const jobs = state.jobs || {};
    const active = jobs.active || [];
    const queue = jobs.queue || [];
    const bp = jobs.batch_progress || { total_tasks: active.length + queue.length, completed_tasks: 0, overall_pct: 0, batch_eta_s: null };
    const pct = Math.min(100, Math.max(0, Number(bp.overall_pct) || 0));
    return `
      <div class="live-head">
        <div>
          <h3>${esc(t("run.title"))}</h3>
          <p class="muted small">${esc(t("batch.progress_counts", { done: bp.completed_tasks ?? 0, total: bp.total_tasks ?? 0, active: bp.active_tasks ?? active.length, queued: bp.queued_tasks ?? queue.length }))}</p>
        </div>
        <div class="live-big">${Math.round(pct)}<span>%</span></div>
      </div>
      ${progressBar(pct)}
      <div class="live-eta muted small">${esc(bp.batch_eta_s != null ? t("batch.eta_total", { t: fmtDuration(bp.batch_eta_s) }) : t("batch.eta_calculating"))}</div>
    `;
  }

  function renderJobDyn(job) {
    const hasPct = job.progress_pct !== null && job.progress_pct !== undefined;
    const pct = hasPct ? Math.min(100, Math.max(0, Number(job.progress_pct) || 0)) : 0;
    const blocks = job.blocks_total != null && job.blocks_total > 0
      ? t("run.blocks", { d: job.blocks_done || 0, n: job.blocks_total })
      : t("run.blocks_nototal", { d: job.blocks_done || 0 });
    const eta = job.eta_s != null
      ? t(job.eta_estimated ? "run.eta_task_est" : "run.eta_task", { t: fmtDuration(job.eta_s) })
      : t("batch.eta_calculating");
    return `
      <div class="job-phase">${esc(phaseLabel(job.phase || "reading"))}</div>
      <div class="job-bar">${progressBar(pct, !hasPct)}${hasPct ? `<span class="small strong">${Math.round(pct)}%</span>` : ""}</div>
      <div class="job-meta">
        <span>${esc(t("run.batch_pos", { i: job.index || 1, n: job.total_in_batch || 1, q: ((state.jobs && state.jobs.queue) || []).length }))}</span>
        <span>${esc(blocks)}</span>
        <span>${esc(t("run.elapsed_fmt", { t: fmtDuration(job.elapsed_s || 0) }))}</span>
        <span>${esc(eta)}</span>
      </div>
    `;
  }

  function renderJobCard(job) {
    const open = state.openJobLogs.has(job.run_id);
    return `
      <section class="card job">
        <div class="job-head">
          <span class="pulse-dot"></span>
          <span class="mono job-name ellipsis">${esc(job.input_name || baseName(job.input))}</span>
          ${badge(`${job.sensor || "auto"} · ${job.api || "auto"}`, "accent")}
          <button type="button" class="btn btn-danger-ghost btn-sm" data-action="cancel-run" data-run="${esc(job.run_id)}">${esc(t("exec.cancel_one"))}</button>
        </div>
        <div class="job-dyn" data-job-dyn="${esc(job.run_id)}">${renderJobDyn(job)}</div>
        <details class="disclosure" data-ui="job-log" data-run="${esc(job.run_id)}"${open ? " open" : ""}>
          <summary>${esc(t("run.log"))}</summary>
          <pre class="log" data-job-log="${esc(job.run_id)}">${esc(state.jobLogCache[job.run_id] || "")}</pre>
        </details>
      </section>
    `;
  }

  function saveLogScroll() {
    const out = {};
    document.querySelectorAll("[data-job-log]").forEach((el) => {
      out[el.dataset.jobLog] = { top: el.scrollTop, atBottom: el.scrollHeight - el.scrollTop - el.clientHeight < 30 };
    });
    return out;
  }

  function restoreLogs(scrolls = {}) {
    document.querySelectorAll("[data-job-log]").forEach((el) => {
      const s = scrolls[el.dataset.jobLog];
      if (!s || s.atBottom) el.scrollTop = el.scrollHeight;
      else el.scrollTop = s.top;
    });
  }

  function renderBatchOutcome(compact) {
    const rows = state.batchRows;
    const ok = rows.filter((r) => r.result === "ok");
    const fail = rows.filter((r) => r.result !== "ok");
    const kind = !fail.length ? "ok" : !ok.length ? "err" : "warn";
    let headline = t("done.title", { n: ok.length });
    if (ok.length && fail.length) headline = t("done.partial", { ok: ok.length, fail: fail.length });
    else if (!ok.length) headline = t("done.failed", { n: fail.length });
    const outNames = new Set(state.outputs.map((o) => o.name));
    return `
      <div class="outcome outcome-${kind}">
        <div class="outcome-head">
          <span class="outcome-ico">${icon(kind === "ok" ? "check" : "alert", 18)}</span>
          <div>
            <div class="small muted">${esc(t("batch.title"))}</div>
            <strong>${esc(headline)}</strong>
          </div>
        </div>
        ${compact ? "" : `
          <div class="file-rows">
            ${ok.filter((r) => r.output).map((r) => {
              const b = baseName(r.output);
              return `<div class="file-row">
                <span class="file-ico ok">${icon("check", 14)}</span>
                <span class="mono ellipsis">${esc(b)}</span>
                ${outNames.has(b) ? `<button type="button" class="btn btn-ghost btn-sm" data-action="open-output" data-name="${esc(b)}">${esc(t("ui.act.preview"))}</button>
                <a class="icon-btn" href="/api/outputs/${encodeURIComponent(b)}/download" download aria-label="${esc(t("done.download"))}" title="${esc(t("done.download"))}">${icon("download", 16)}</a>` : ""}
              </div>`;
            }).join("")}
            ${fail.map((r) => `<div class="file-row">
                <span class="file-ico err">${icon("x", 14)}</span>
                <span class="mono ellipsis">${esc(baseName(r.input))}</span>
                <span class="small text-err ellipsis" title="${esc(r.error || r.result)}">${esc(r.error || r.result)}</span>
                ${r.run_id ? `<button type="button" class="btn btn-ghost btn-sm" data-action="job-log-open" data-run="${esc(r.run_id)}" data-name="${esc(baseName(r.input))}">${icon("list", 14)} ${esc(t("run.view_log"))}</button>` : ""}
                ${r.run_id ? `<button type="button" class="btn btn-ghost btn-sm" data-action="history-load" data-run="${esc(r.run_id)}">${esc(t("history.load_cfg"))}</button>` : ""}
              </div>`).join("")}
          </div>`}
        <div class="btn-row">
          ${ok.length ? `<a class="btn btn-ghost btn-sm" href="#/results">${esc(t("ui.act.open_results"))}</a>` : ""}
          ${ok.length ? `<button type="button" class="btn btn-ghost btn-sm" data-action="open-folder" data-kind="output">${icon("external", 14)} ${esc(t("results.open_folder"))}</button>` : ""}
          ${compact && fail.length === 1 && fail[0].run_id ? `<button type="button" class="btn btn-ghost btn-sm" data-action="job-log-open" data-run="${esc(fail[0].run_id)}" data-name="${esc(baseName(fail[0].input))}">${icon("list", 14)} ${esc(t("run.view_log"))}</button>` : ""}
          ${compact && fail.length > 1 ? `<a class="btn btn-ghost btn-sm" href="#/activity/live">${icon("list", 14)} ${esc(t("run.view_log"))}</a>` : ""}
          ${!compact && state.batchFailedCount > 0 ? `<button type="button" class="btn btn-primary btn-sm" data-action="rerun-failed">${esc(t("batch.rerun_failed", { n: state.batchFailedCount }))}</button>` : ""}
          ${!compact ? `<button type="button" class="btn btn-ghost btn-sm" data-action="batch-dismiss">${esc(t("batch.dismiss"))}</button>` : ""}
        </div>
      </div>
    `;
  }

  // ---------------------------------------------------------------- history
  function renderHistory() {
    return `
      <section class="card">
        <div class="list-tools">
          <label class="search">${icon("search", 15)}<input type="search" id="hist-filter" data-ui="historyFilter" value="${esc(state.historyFilter)}" placeholder="${esc(t("history.search_ph"))}"></label>
          <button type="button" class="icon-btn" data-action="history-refresh" title="${esc(t("process.refresh"))}" aria-label="${esc(t("process.refresh"))}">${icon("refresh", 16)}</button>
        </div>
        <div id="hist-rows">${renderHistoryTable()}</div>
      </section>
    `;
  }

  function renderHistoryRows() {
    const mount = document.getElementById("hist-rows");
    if (mount) mount.innerHTML = renderHistoryTable();
  }

  function renderHistoryTable() {
    const q = state.historyFilter.trim().toLowerCase();
    const rows = (state.history || []).filter((r) => !q || [r.input, r.sensor, r.api, r.result, r.output, r.error]
      .some((v) => String(v || "").toLowerCase().includes(q)));
    if (!rows.length) return `<p class="muted pad">${esc(t("history.empty"))}</p>`;
    const key = state.historySortKey;
    const dir = state.historySortAsc ? 1 : -1;
    rows.sort((a, b) => {
      const va = a[key] ?? "";
      const vb = b[key] ?? "";
      if (typeof va === "number" && typeof vb === "number") return (va - vb) * dir;
      return String(va).localeCompare(String(vb)) * dir;
    });
    const cols = ["when", "input", "sensor", "duration_s", "result", "output"];
    const outNames = new Set(state.outputs.map((o) => o.name));
    return `
      <div class="table-wrap">
        <table class="table">
          <thead><tr>
            ${cols.map((c) => `<th><button type="button" class="th-sort" data-action="history-sort" data-key="${c}">${esc(t(`history.col.${c}`))}${key === c ? (state.historySortAsc ? " ↑" : " ↓") : ""}</button></th>`).join("")}
            <th></th>
          </tr></thead>
          <tbody>
            ${rows.map((r) => {
              const isOk = r.result === "ok";
              const rc = String(r.result || "").match(/\((-?\d+)\)/);
              const outBase = r.output ? baseName(r.output) : "";
              const outCell = outBase
                ? (outNames.has(outBase)
                    ? `<button type="button" class="link-btn mono" data-action="open-output" data-name="${esc(outBase)}">${esc(outBase)}</button>`
                    : `<span class="mono muted">${esc(outBase)}</span>`)
                : (r.error ? `<span class="text-err small">${esc(r.error)}</span>` : "–");
              return `<tr>
                <td class="nowrap">${esc(fmtWhen(r.when))}</td>
                <td class="mono ellipsis td-name" title="${esc(r.input || "")}">${esc(baseName(r.input))}</td>
                <td class="nowrap">${esc(r.sensor || "")}${r.api ? ` ${badge(r.api)}` : ""}<div class="muted small">${esc([r.format, r.version ? `v${r.version}` : ""].filter(Boolean).join(" · "))}</div></td>
                <td class="nowrap">${esc(r.duration_s != null ? fmtDuration(r.duration_s) : "")}</td>
                <td>${badge(isOk ? t("history.result.ok") : t("history.result.error", { rc: rc ? rc[1] : 1 }), isOk ? "ok" : "err")}</td>
                <td class="ellipsis td-name">${outCell}</td>
                <td>${r.run_id ? `<div class="btn-row">
                  ${!isOk ? `<button type="button" class="btn btn-ghost btn-sm nowrap" data-action="job-log-open" data-run="${esc(r.run_id)}" data-name="${esc(baseName(r.input))}">${icon("list", 14)} ${esc(t("run.view_log"))}</button>` : ""}
                  <button type="button" class="btn btn-ghost btn-sm nowrap" data-action="history-load" data-run="${esc(r.run_id)}">${esc(t("history.load_cfg"))}</button>
                </div>` : ""}</td>
              </tr>`;
            }).join("")}
          </tbody>
        </table>
      </div>
    `;
  }

  // ============================================================ RESULTS
  function renderResults() {
    const files = state.outputs || [];
    if (!files.length) {
      return `<section class="card">${emptyState("results", t("ui.res.empty_title"), md(t("results.none")),
        canProcess() ? `<a class="btn btn-primary" href="#/run/scenes">${esc(t("ui.flow.run_go"))}</a>` : "")}</section>`;
    }
    const current = files.find((x) => x.name === state.selectedOutput) || files[0];
    state.selectedOutput = current.name;
    const flagNames = Object.keys((state.schema && state.schema.L2_FLAGS) || {});
    const pngName = state.previewName || `${current.name}_preview.png`;

    return `
      <div class="results">
        <section class="card results-list">
          <div class="list-tools">
            <label class="search">${icon("search", 15)}<input type="search" id="out-filter" data-ui="outputFilter" value="${esc(state.outputFilter)}" placeholder="${esc(t("ui.res.filter_ph"))}"></label>
            <button type="button" class="icon-btn" data-action="outputs-refresh" title="${esc(t("process.refresh"))}" aria-label="${esc(t("process.refresh"))}">${icon("refresh", 16)}</button>
          </div>
          <div class="out-list" id="out-list" role="listbox" aria-label="${esc(t("results.pick"))}">${renderOutputRows(files, current.name)}</div>
        </section>

        <section class="card results-view">
          <div class="res-head">
            <div class="res-title">
              <span class="mono ellipsis strong">${esc(current.name)}</span>
              <span class="muted small">${esc(fmtSizeMb(current.size_mb))} · ${esc(fmtWhen(current.mtime))}</span>
            </div>
            <div class="btn-row">
              <a class="btn btn-primary btn-sm" href="/api/outputs/${encodeURIComponent(current.name)}/download" download>${icon("download", 14)} ${esc(t("results.download"))}</a>
              <button type="button" class="btn btn-ghost btn-sm" data-action="export" data-kind="envi" data-name="${esc(current.name)}"${state.exportBusy.envi ? " disabled" : ""}>${icon("layers", 14)} ${esc(state.exportBusy.envi ? t("results.exporting") : current.envi_file ? t("results.download_envi") : t("results.export_envi"))}${current.envi_size_mb != null ? ` (${esc(fmtSizeMb(current.envi_size_mb))})` : ""}</button>
              <button type="button" class="btn btn-ghost btn-sm" data-action="export" data-kind="geotiff" data-name="${esc(current.name)}"${state.exportBusy.geotiff ? " disabled" : ""}>${icon("layers", 14)} ${esc(state.exportBusy.geotiff ? t("results.exporting") : t("results.export_geotiff"))}</button>
              <button type="button" class="btn btn-ghost btn-sm" data-action="open-folder" data-kind="output">${icon("external", 14)} ${esc(t("results.open_folder"))}</button>
            </div>
          </div>
          ${current.size_mb > 500 ? callout("warn", md(t("results.too_big", { size: current.size_mb }))) : ""}

          <div class="viewer-tools">
            <div class="segmented segmented-sm" role="group">
              <button type="button" class="${state.previewMode === "var" ? "active" : ""}" aria-pressed="${state.previewMode === "var"}" data-action="preview-mode" data-mode="var">${esc(t("results.mode_var"))}</button>
              <button type="button" class="${state.previewMode === "flags" ? "active" : ""}" aria-pressed="${state.previewMode === "flags"}" data-action="preview-mode" data-mode="flags">${esc(t("results.mode_flags"))}</button>
            </div>
            ${state.previewMode === "var" ? `
              <select id="res-var" data-ui="previewVar" aria-label="${esc(t("results.variable"))}">
                <option value=""${state.previewVar === "" ? " selected" : ""}>${esc(t("results.auto"))}</option>
                ${previewableVars().map((v) => `<option value="${esc(v)}"${state.previewVar === v ? " selected" : ""}>${esc(v)}</option>`).join("")}
              </select>` : `
              <select id="res-flag" data-ui="previewFlag" aria-label="${esc(t("results.flag_label"))}">
                <option value=""${state.previewFlag === "" ? " selected" : ""}>${esc(t("results.flag_summary"))}</option>
                ${flagNames.map((fn) => `<option value="${esc(fn)}"${state.previewFlag === fn ? " selected" : ""}>${esc(fn)}</option>`).join("")}
              </select>`}
            <label class="chip" title="${esc(t("results.north_up_help"))}">
              <input type="checkbox" id="res-north-up" data-ui="previewNorthUp"${state.previewNorthUp ? " checked" : ""}>
              <span>${esc(t("results.north_up"))}</span>
            </label>
            <button type="button" class="btn btn-primary btn-sm" data-action="preview"${state.previewLoading ? " disabled" : ""}>${esc(state.previewLoading ? t("results.generating") : t("results.preview_make"))}</button>
            ${state.previewUrl ? `<a class="btn btn-ghost btn-sm" href="${state.previewUrl}" download="${esc(pngName)}">${esc(t("results.download_png"))}</a>` : ""}
          </div>

          <div class="viewer${state.previewUrl ? " has-img" : ""}">
            ${state.previewLoading ? `<div class="viewer-empty"><div class="spinner"></div><span>${esc(t("results.generating"))}</span></div>` : ""}
            ${!state.previewLoading && state.previewUrl ? `<img src="${state.previewUrl}" alt="${esc(state.previewCaption || current.name)}">` : ""}
            ${!state.previewLoading && !state.previewUrl ? `<div class="viewer-empty">${icon("results", 30)}<span>${esc(t("results.preview_hint"))}</span></div>` : ""}
          </div>
          ${state.previewCaption && state.previewUrl ? `<div class="caption">${esc(state.previewCaption)}</div>` : ""}
          ${state.previewError ? callout("warn", esc(t("process.preview_unavailable", { exc: state.previewError }))) : ""}
        </section>
      </div>
    `;
  }

  // Geolocation grids are 2D too, but a map of them is not a useful preview.
  const GEO_VARS = new Set(["latitude", "longitude", "lat", "lon"]);

  function previewableVars() {
    return state.outputVars.filter((v) => !GEO_VARS.has(String(v).toLowerCase()));
  }

  function renderOutputRows(files, currentName) {
    const q = state.outputFilter.trim().toLowerCase();
    const shown = q ? files.filter((x) => x.name.toLowerCase().includes(q)) : files;
    if (!shown.length) return `<p class="muted small pad">${esc(t("ui.scenes.no_match"))}</p>`;
    return shown.map((x) => `
      <button type="button" class="out-row${x.name === currentName ? " selected" : ""}" data-action="select-output" data-name="${esc(x.name)}" role="option" aria-selected="${x.name === currentName}">
        <span class="mono ellipsis">${esc(x.name)}</span>
        <span class="muted small">${esc(fmtSizeMb(x.size_mb))} · ${esc(fmtWhen(x.mtime))}</span>
      </button>`).join("");
  }

  function clearPreview(invalidate = true) {
    if (invalidate) {
      state.previewGen += 1;
      state.previewLoading = false;
    }
    if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
    state.previewUrl = "";
    state.previewCaption = "";
    state.previewIsNorthUp = false;
    state.previewError = "";
  }

  // Above this size the browser streams the export straight to disk: kept in the
  // page's memory first, a multi-GB file could crash the tab.
  const EXPORT_IN_MEMORY_MAX_MB = 200;

  function clickDownload(href, fileName) {
    const link = document.createElement("a");
    link.href = href;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    link.remove();
  }

  // Small files are fetched first, so that a failure shows a message instead of
  // saving an error page.
  async function downloadExport(kind, name) {
    if (state.exportBusy[kind]) return;
    const out = state.outputs.find((o) => o.name === name) || {};
    const url = `/api/outputs/${encodeURIComponent(name)}/${kind}${kind === "geotiff" ? "?all_bands=true" : ""}`;
    if (Math.max(Number(out.size_mb) || 0, Number(out.envi_size_mb) || 0) > EXPORT_IN_MEMORY_MAX_MB) {
      clickDownload(url, "");
      toast("info", t("results.export_streaming"));
      return;
    }
    state.exportBusy[kind] = true;
    renderPage();
    try {
      const res = await fetch(url);
      if (!res.ok) {
        let detail = "";
        try {
          detail = detailText((await res.json()).detail);
        } catch (_) {}
        throw new Error(detail || `HTTP ${res.status}`);
      }
      const blob = await res.blob();
      const match = (res.headers.get("Content-Disposition") || "").match(/filename\*?=(?:utf-8'')?"?([^";]+)"?/i);
      let fileName = match ? match[1] : `${name}.${kind === "geotiff" ? "tif" : "zip"}`;
      try {
        fileName = decodeURIComponent(fileName);
      } catch (_) {}
      const href = URL.createObjectURL(blob);
      clickDownload(href, fileName);
      setTimeout(() => URL.revokeObjectURL(href), 60000);
      refreshOutputs();
    } catch (err) {
      toast("err", errText(err));
    } finally {
      state.exportBusy[kind] = false;
      renderPage();
    }
  }

  async function generatePreview() {
    const target = state.selectedOutput;
    if (!target) return;
    const gen = ++state.previewGen;
    const wantNorthUp = Boolean(state.previewNorthUp);
    state.previewLoading = true;
    state.previewError = "";
    renderPage();
    try {
      const base = `/api/outputs/${encodeURIComponent(target)}`;
      const params = new URLSearchParams();
      let path = `${base}/preview`;
      if (state.previewMode === "flags") {
        path = `${base}/flags-preview`;
        if (state.previewFlag) params.set("flag", state.previewFlag);
      } else if (state.previewVar) {
        params.set("var", state.previewVar);
      }
      if (wantNorthUp) params.set("north_up", "true");
      const qs = params.toString();
      const endpoint = qs ? `${path}?${qs}` : path;
      const res = await fetch(endpoint);
      if (gen !== state.previewGen || state.selectedOutput !== target) return;
      if (!res.ok) {
        let msg = `HTTP ${res.status}`;
        try {
          const j = await res.json();
          if (j && j.detail) msg = j.detail;
        } catch (_) {}
        throw new Error(msg);
      }
      const raw = res.headers.get("X-Preview-Caption") || "";
      let caption = raw;
      try {
        caption = decodeURIComponent(raw);
      } catch (_) {}
      const blob = await res.blob();
      if (gen !== state.previewGen || state.selectedOutput !== target) return;
      clearPreview(false);
      state.previewUrl = URL.createObjectURL(blob);
      state.previewCaption = caption;
      state.previewIsNorthUp = wantNorthUp;
      const kind = path.endsWith("flags-preview") ? "_flags" : (params.get("var") ? `_${params.get("var")}` : "_preview");
      state.previewName = `${target}${kind}${wantNorthUp ? "_north_up" : ""}.png`;
    } catch (err) {
      if (gen !== state.previewGen || state.selectedOutput !== target) return;
      state.previewError = err.message;
    } finally {
      if (gen === state.previewGen) {
        state.previewLoading = false;
        if (state.route.view === "results") renderPage();
      }
    }
  }

  // ============================================================ GUIDE
  function renderGuide() {
    const steps = ["setup", "scenes", "essentials", "masks", "tuning", "review", "activity", "results", "settings"];
    return `
      <section class="card">
        ${sectionHead("guide", t("ui.guide.flow_title"), esc(t("ui.guide.flow_sub")))}
        <ol class="guide-steps">
          ${steps.map((s) => `<li><strong>${esc(t(`ui.guide.${s}_title`))}</strong><span>${esc(t(`ui.guide.${s}_body`))}</span></li>`).join("")}
        </ol>
      </section>
      <section class="card md">${md(t("guide.intro"))}</section>
      <section class="card">
        <h3>${esc(t("guide.first_header"))}</h3>
        <div class="md">${md(t("guide.first_body"))}</div>
      </section>
      <section class="card">
        <h3>${esc(t("guide.update_header"))}</h3>
        <div class="md">${md(t("guide.update_body"))}</div>
      </section>
      <section class="card">
        <h3>${esc(t("ui.guide.sensors_header"))}</h3>
        <p class="muted small" style="margin-bottom:10px">${esc(t("ui.guide.sensors_intro"))}</p>
        <div class="table-wrap">
          <table class="table table-compact">
            <thead><tr>
              <th>${esc(t("ui.guide.sensors_col_sensor"))}</th>
              <th>${esc(t("ui.guide.sensors_col_api"))}</th>
              <th>${esc(t("ui.guide.sensors_col_status"))}</th>
            </tr></thead>
            <tbody>
              ${((state.schema && state.schema.SENSORS) || []).filter((s) => s !== "auto").map((s) => {
                const v5Only = v5OnlySet().has(s);
                const v5Sup = new Set((state.schema && state.schema.V5_SUPPORTED_SENSORS) || []).has(s);
                const apiStr = v5Only ? "v5" : (v5Sup ? "v4 / v5" : "v4");
                const stBadge = isSensorValidated(s)
                  ? badge(t("ui.guide.sensors_status_ok"), "ok")
                  : badge(t("ui.guide.sensors_status_untested"), "muted");
                return `<tr><td class="mono">${esc(s)}</td><td>${esc(apiStr)}</td><td>${stBadge}</td></tr>`;
              }).join("")}
            </tbody>
          </table>
        </div>
      </section>
      <section class="card">
        <h3>${esc(t("guide.about_header"))}</h3>
        <div class="md">${md(t("guide.about_body"))}</div>
        <div class="md muted small">${md(t("app.fork_note"))}</div>
        <div class="md muted small">${md(t("app.author"))}</div>
      </section>
    `;
  }

  // ============================================================ FAQ
  function renderFaq() {
    const entries = ["v4_v5"];
    return entries.map((id) => `
      <section class="card">
        <h3>${esc(t(`ui.faq.${id}_q`))}</h3>
        <div class="md">${md(t(`ui.faq.${id}_a`))}</div>
      </section>
    `).join("");
  }

  // ============================================================ SETTINGS
  function renderBenchmarkCard() {
    const b = state.benchmark;
    const rec = b && b.recommendation;
    const badgeHtml = !b
      ? badge(t("ui.bench.badge_none"), "muted")
      : b.stale
        ? badge(t("ui.bench.badge_stale"), "warn")
        : badge(t("ui.bench.badge_done"), "ok");
    const runLabel = state.benchmarkBusy
      ? t("ui.bench.running")
      : (b ? t("ui.bench.rerun") : t("ui.bench.run"));

    let bodyHtml = "";
    if (!b) {
      bodyHtml = `<p class="muted small">${esc(t("ui.bench.empty"))}</p>`;
    } else {
      const c = b.compute || {};
      const d = b.disk || {};
      const engineLabel = b.engine === "polymer_cython" ? t("ui.bench.engine_cython") : t("ui.bench.engine_numpy");
      const scaling = Array.isArray(c.scaling) ? c.scaling : [];
      const maxSp = Math.max(1, ...scaling.map((r) => Number(r.speedup || 1)));

      const stdMp = rec && rec.single_scene ? Number(rec.single_scene.standard_mp ?? 1) : 1;
      const heavyMp = rec && rec.single_scene ? Number(rec.single_scene.heavy_mp ?? 0) : 0;
      const bw = rec && rec.parallel_batch ? Number(rec.parallel_batch.max_workers ?? 1) : 1;
      const bmp = rec && rec.parallel_batch ? Number(rec.parallel_batch.multiprocessing_per_job ?? 0) : 0;
      const notes = rec && Array.isArray(rec.notes) ? rec.notes : [];

      bodyHtml = `
        ${b.stale ? callout("warn", esc(t("ui.bench.stale_msg"))) : ""}
        <p class="muted small" style="margin-bottom:12px">${esc(t("ui.bench.last_run", {
          ts: fmtCheckedTs(b.timestamp),
          dur: b.duration_s ?? "–",
          engine: engineLabel,
        }))}</p>
        <div class="bench-metrics">
          <div class="bench-metric">
            <div class="bench-metric-label">${esc(t("ui.bench.m_single"))}</div>
            <div class="bench-metric-val">${esc(c.single_core_kpix_s != null ? `${c.single_core_kpix_s} kpix/s` : "–")}</div>
            <div class="bench-metric-sub">${esc(t("ui.bench.m_single_sub", { kpix: c.single_core_kpix_s ?? "–", sec: c.single_core_s ?? "–" }))}</div>
          </div>
          <div class="bench-metric">
            <div class="bench-metric-label">${esc(t("ui.bench.m_peak"))}</div>
            <div class="bench-metric-val">${esc(c.peak_speedup != null ? `${c.peak_speedup}x` : "–")}</div>
            <div class="bench-metric-sub">${esc(t("ui.bench.m_peak_sub", { sp: c.peak_speedup ?? 1, k: c.peak_workers ?? 1 }))}</div>
          </div>
          <div class="bench-metric">
            <div class="bench-metric-label">${esc(t("ui.bench.m_mem"))}</div>
            <div class="bench-metric-val">${esc(c.measured_worker_mb != null ? `${c.measured_worker_mb} MB` : "–")}</div>
            <div class="bench-metric-sub">${esc(t("ui.bench.m_mem_sub", { mb: c.measured_worker_mb != null ? c.measured_worker_mb : "–" }))}</div>
          </div>
          <div class="bench-metric">
            <div class="bench-metric-label">${esc(t("ui.bench.m_disk"))}</div>
            <div class="bench-metric-val">${esc(d.skipped ? t("ui.bench.m_disk_skipped") : (d.write_mb_s != null ? `${d.write_mb_s} MB/s` : "–"))}</div>
            <div class="bench-metric-sub">${esc(d.skipped ? (d.reason || "") : t("ui.bench.m_disk_sub", { w: d.write_mb_s ?? "–", r: d.read_mb_s ?? "–" }))}</div>
          </div>
        </div>
        ${scaling.length ? `
          <div class="bench-block">
            <div class="bench-block-title">${esc(t("ui.bench.scaling_title"))}</div>
            <div class="bench-scale">
              <div class="bench-scale-head">
                <span>${esc(t("ui.bench.col_cores"))}</span>
                <span>${esc(t("ui.bench.col_speedup"))}</span>
                <span>${esc(t("ui.bench.col_time"))}</span>
                <span>${esc(t("ui.bench.col_eff"))}</span>
              </div>
              ${scaling.map((pt) => {
                const wPct = Math.max(8, Math.min(100, Math.round((Number(pt.speedup || 1) / maxSp) * 100)));
                const effPct = Math.round(Number(pt.efficiency || 0) * 100);
                return `
                  <div class="bench-scale-row">
                    <span class="mono">${esc(String(pt.workers))}</span>
                    <span class="bench-bar-cell">
                      <span class="bench-bar-track"><span class="bench-bar-fill" style="width:${wPct}%"></span></span>
                      <span class="mono">${esc(String(pt.speedup))}x</span>
                    </span>
                    <span class="mono muted">${esc(String(pt.elapsed_s))} s</span>
                    <span class="mono muted">${esc(String(effPct))}%</span>
                  </div>`;
              }).join("")}
            </div>
          </div>
        ` : ""}
        ${rec ? `
          <div class="bench-block">
            <div class="bench-block-title">${esc(t("ui.bench.rec_title"))}</div>
            <div class="bench-recs">
              <div class="bench-rec-row">
                <span>${esc(t("ui.bench.rec_std"))}</span>
                <span class="badge badge-accent mono">${esc(stdMp === 0 ? t("ui.bench.rec_mp_zero") : t("ui.bench.rec_mp_val", { mp: stdMp }))}</span>
              </div>
              <div class="bench-rec-row">
                <span>${esc(t("ui.bench.rec_heavy"))}</span>
                <span class="badge ${heavyMp === 0 ? "badge-warn" : "badge-accent"} mono">${esc(heavyMp === 0 ? t("ui.bench.rec_mp_zero") : t("ui.bench.rec_mp_val", { mp: heavyMp }))}</span>
              </div>
              <div class="bench-rec-row">
                <span>${esc(t("ui.bench.rec_batch"))}</span>
                <span class="badge badge-muted mono">${esc(t("ui.bench.rec_batch_val", { workers: bw, mp: bmp }))}</span>
              </div>
            </div>
            ${notes.length ? `<div class="bench-notes">${notes.map((n) => {
              const kind = n.severity === "warn" ? "warn" : n.severity === "ok" ? "ok" : "info";
              return callout(kind, esc(t(`ui.bench.note_${n.code}`, n.params || {})));
            }).join("")}</div>` : ""}
          </div>
        ` : ""}
      `;
    }

    const jobsActive = Boolean(state.jobs && (state.jobs.running || (state.jobs.queued || 0) > 0));
    return `
      <section class="card" id="bench-card">
        ${sectionHead("activity", t("ui.bench.title"), esc(t("ui.bench.sub")), badgeHtml)}
        ${bodyHtml}
        ${jobsActive ? `<p class="muted small" style="margin-top:10px">${esc(t("ui.bench.jobs_active"))}</p>` : ""}
        <div class="btn-row" style="margin-top:14px">
          <button type="button" class="btn btn-primary" data-action="benchmark-run"${(state.benchmarkBusy || jobsActive) ? " disabled" : ""}>${icon("activity", 15)} ${esc(runLabel)}</button>
          ${rec ? `<button type="button" class="btn btn-ghost" data-action="benchmark-apply"${(state.benchmarkApplying || state.benchmarkBusy) ? " disabled" : ""}>${icon("check", 15)} ${esc(t("ui.bench.apply"))}</button>` : ""}
        </div>
      </section>
    `;
  }

  function renderSettings() {
    const curTheme = ["light", "dark"].includes(state.theme) ? state.theme : "auto";
    const themeOptions = [
      { id: "light", icon: "sun" },
      { id: "dark", icon: "moon" },
      { id: "auto", icon: "auto" },
    ];
    const rs = state.resourceSettings || {};
    const res = (state.jobs && state.jobs.resources) || {};
    const hwCpus = Math.max(1, Number(rs.hw_cpus || res.cpu_count || 2));
    const hwRamGb = rs.hw_ram_gb != null ? Number(rs.hw_ram_gb) : (res.mem_total_mb != null ? Number((res.mem_total_mb / 1024).toFixed(1)) : null);
    const draft = state.resDraft || {
      max_cores: effectiveMaxCores(),
      max_ram_gb: rs.max_ram_gb ?? hwRamGb ?? "",
      default_multiprocessing: effectiveDefaultMp(),
    };
    const draftCores = Math.max(1, Math.min(hwCpus, parseInt(draft.max_cores, 10) || hwCpus));
    const upd = state.update || {
      current_version: (state.setup && state.setup.version) || "dev",
      latest_version: "",
      update_available: false,
      auto_check: true,
      disabled_by_env: false,
      checked_at: null,
      release_url: "https://github.com/frabolla/polymer-docker/releases/latest",
      rebuild_tier: "unknown",
      status: "unchecked",
      error: "",
    };
    const updStatusInfo = {
      up_to_date: [t("ui.settings.upd_status_up_to_date"), "ok"],
      update_available: [t("ui.settings.upd_status_update_available"), "warn"],
      dev: [t("ui.settings.upd_status_dev"), "muted"],
      offline: [t("ui.settings.upd_status_offline"), "muted"],
      disabled: [t("ui.settings.upd_status_disabled"), "muted"],
      unchecked: [t("ui.settings.upd_status_unchecked"), "muted"],
    }[upd.status || "unchecked"] || [t("ui.settings.upd_status_unchecked"), "muted"];
    const curVerDisplay = upd.current_version && upd.current_version !== "dev" ? `v${upd.current_version}` : "dev";
    const latVerDisplay = upd.latest_version ? `v${upd.latest_version}` : "–";
    const unixCmd = "./start-polymer-macOS-Linux.command update";
    const winCmd = "start-polymer-Windows.bat update";
    const tierNote = upd.rebuild_tier === "fast"
      ? `<p class="small">${esc(t("ui.settings.upd_tier_fast"))}</p>`
      : upd.rebuild_tier === "full"
        ? `<p class="small">${esc(t("ui.settings.upd_tier_full"))}</p>`
        : "";
    return `
      <section class="card">
        ${sectionHead("cpu", t("ui.settings.res_title"), esc(t("ui.settings.res_sub")))}
        <div class="form-grid">
          <div class="field">
            <label for="res-max-cores">${esc(t("ui.settings.max_cores"))}</label>
            <input type="number" id="res-max-cores" data-ui="res-draft" data-key="max_cores" min="1" max="${hwCpus}" step="1" value="${esc(String(draft.max_cores))}">
            <span class="help">${esc(t("ui.settings.max_cores_help", { hw: hwCpus }))}</span>
          </div>
          <div class="field">
            <label for="res-max-ram">${esc(t("ui.settings.max_ram"))}</label>
            <input type="number" id="res-max-ram" data-ui="res-draft" data-key="max_ram_gb" min="1"${hwRamGb != null ? ` max="${hwRamGb}"` : ""} step="0.5" value="${esc(String(draft.max_ram_gb ?? ""))}">
            <span class="help">${esc(t("ui.settings.max_ram_help", { hw: hwRamGb != null ? hwRamGb : "–" }))}</span>
          </div>
          <div class="field">
            <label for="res-default-mp">${esc(t("ui.settings.default_mp"))}</label>
            <input type="number" id="res-default-mp" data-ui="res-draft" data-key="default_multiprocessing" min="-1" max="${draftCores}" step="1" value="${esc(String(draft.default_multiprocessing))}">
            <span class="help">${esc(t("ui.settings.default_mp_help", { max: draftCores }))}</span>
          </div>
        </div>
        <div class="btn-row">
          <button type="button" class="btn btn-primary" data-action="res-save"${state.resSaving ? " disabled" : ""}>${icon("save", 15)} ${esc(t("ui.settings.save_res"))}</button>
        </div>
      </section>
      ${renderBenchmarkCard()}
      <section class="card">
        ${sectionHead("refresh", t("ui.settings.upd_title"), esc(t("ui.settings.upd_sub")), badge(updStatusInfo[0], updStatusInfo[1]))}
        <div class="upd-meta">
          <div class="upd-meta-item">
            <div class="upd-meta-label">${esc(t("ui.settings.upd_current"))}</div>
            <div class="upd-meta-val mono">${esc(curVerDisplay)}</div>
          </div>
          <div class="upd-meta-item">
            <div class="upd-meta-label">${esc(t("ui.settings.upd_latest"))}</div>
            <div class="upd-meta-val mono">${esc(latVerDisplay)}</div>
          </div>
          <div class="upd-meta-item">
            <div class="upd-meta-label">${esc(t("ui.settings.upd_checked"))}</div>
            <div class="upd-meta-val">${esc(fmtCheckedTs(upd.checked_at))}</div>
          </div>
        </div>
        ${upd.update_available ? `
          <div class="callout callout-info" style="margin-bottom:14px">
            <strong>${esc(t("ui.settings.upd_how_title"))}</strong>
            <p class="small">${esc(t("ui.settings.upd_how_desc"))}</p>
            ${tierNote}
            <div class="upd-commands">
              <div class="upd-cmd-row">
                <span><strong>macOS / Linux:</strong> <code>${esc(unixCmd)}</code></span>
                <button type="button" class="btn btn-ghost btn-sm" data-action="copy-path" data-key="upd-unix" data-path="${esc(unixCmd)}">${icon(state.copiedKey === "upd-unix" ? "check" : "copy", 14)} ${esc(state.copiedKey === "upd-unix" ? t("folders.copied") : t("folders.copy"))}</button>
              </div>
              <div class="upd-cmd-row">
                <span><strong>Windows:</strong> <code>${esc(winCmd)}</code></span>
                <button type="button" class="btn btn-ghost btn-sm" data-action="copy-path" data-key="upd-win" data-path="${esc(winCmd)}">${icon(state.copiedKey === "upd-win" ? "check" : "copy", 14)} ${esc(state.copiedKey === "upd-win" ? t("folders.copied") : t("folders.copy"))}</button>
              </div>
            </div>
            <p class="muted small" style="margin-top:8px">${esc(t("ui.settings.upd_how_tui"))}</p>
          </div>
        ` : ""}
        ${upd.disabled_by_env ? callout("info", esc(t("ui.settings.upd_env_disabled"))) : `
          <div class="field" style="margin-bottom:12px">
            <label class="switch">
              <input type="checkbox" data-ui="update-auto-check"${upd.auto_check ? " checked" : ""}>
              <span class="switch-track"></span>
              <span>${esc(t("ui.settings.upd_auto_label"))}</span>
            </label>
            <span class="help">${esc(t("ui.settings.upd_auto_help"))}</span>
          </div>
        `}
        <div class="btn-row">
          <button type="button" class="btn btn-primary" data-action="update-check"${state.updateChecking ? " disabled" : ""}>${icon("refresh", 15)} ${esc(state.updateChecking ? t("ui.settings.upd_checking") : t("ui.settings.upd_check_btn"))}</button>
          ${/^https:\/\//i.test(upd.release_url || "") ? `<a class="btn btn-ghost" href="${esc(upd.release_url)}" target="_blank" rel="noopener noreferrer">${icon("external", 14)} ${esc(t("ui.settings.upd_release_notes"))}</a>` : ""}
          <a class="btn btn-ghost" href="https://github.com/frabolla/polymer-docker" target="_blank" rel="noopener noreferrer">${icon("external", 14)} ${esc(t("ui.settings.upd_github_repo"))}</a>
        </div>
      </section>
      <section class="card">
        ${sectionHead("settings", t("ui.settings.theme_title"), esc(t("ui.settings.theme_sub")))}
        <div class="tiles tiles-3" role="group" aria-label="${esc(t("ui.settings.theme_title"))}">
          ${themeOptions.map((opt) => {
            const active = curTheme === opt.id;
            return `
              <button type="button" class="tile tile-btn${active ? " selected" : ""}" data-action="set-theme" data-theme="${opt.id}" aria-pressed="${active}">
                <span class="tile-ico">${icon(opt.icon, 18)}</span>
                <span class="tile-body">
                  <strong>${esc(t(`ui.settings.theme_${opt.id}`))}</strong>
                  <span class="muted small">${esc(t(`ui.settings.theme_${opt.id}_desc`))}</span>
                </span>
              </button>`;
          }).join("")}
        </div>
      </section>
    `;
  }

  // ============================================================ MODALS
  function renderModal() {
    const mount = document.getElementById("modal-root");
    if (!mount) return;
    const m = state.modal;
    const appRoot = document.getElementById("app-root");
    if (!m) {
      mount.innerHTML = "";
      document.body.classList.remove("modal-open");
      if (appRoot) appRoot.inert = false;
      // Give the keyboard focus back to what opened the dialog.
      const back = state.modalReturnFocus;
      state.modalReturnFocus = null;
      if (back) {
        const el = back.el.isConnected ? back.el : back.selector && document.querySelector(back.selector);
        if (el) el.focus({ preventScroll: true });
      }
      return;
    }
    if (!state.modalReturnFocus) {
      const from = document.activeElement;
      if (from && from !== document.body) {
        // If the page is rebuilt meanwhile, find the same control by its id or data attributes.
        const selector = from.id ? `#${CSS.escape(from.id)}`
          : from.dataset && from.dataset.action
            ? [...from.attributes].filter((a) => a.name.startsWith("data-")).map((a) => `[${a.name}="${CSS.escape(a.value)}"]`).join("")
            : "";
        state.modalReturnFocus = { el: from, selector };
      }
    }
    document.body.classList.add("modal-open");
    if (appRoot) appRoot.inert = true; // the page behind cannot be reached by keyboard
    let inner = "";
    if (m.kind === "confirm") inner = renderConfirmModal(m);
    else if (m.kind === "shutdown") inner = renderShutdownModal();
    else if (m.kind === "folders") inner = renderFoldersModal();
    else if (m.kind === "profiles") inner = renderProfilesModal();
    else if (m.kind === "job-log") inner = renderJobLogModal(m);
    mount.innerHTML = `
      <div class="modal-backdrop" data-action="modal-backdrop">
        <div class="modal${m.kind === "folders" || m.kind === "profiles" || m.kind === "job-log" ? " modal-wide" : ""}" role="dialog" aria-modal="true" aria-labelledby="modal-title">
          ${inner}
        </div>
      </div>
    `;
    const first = mount.querySelector("[autofocus]") || mount.querySelector("button, input, select");
    if (first) {
      try {
        first.focus({ preventScroll: true });
      } catch (_) {}
    }
  }

  function modalHead(title) {
    return `<div class="modal-head"><h3 id="modal-title">${esc(title)}</h3><button type="button" class="icon-btn" data-action="modal-close" aria-label="${esc(t("preflight.dismiss"))}">${icon("x", 18)}</button></div>`;
  }

  function renderConfirmModal(m) {
    return `
      ${modalHead(m.title)}
      <div class="modal-body md">${m.body || ""}</div>
      <div class="modal-actions">
        <button type="button" class="btn btn-ghost" data-action="modal-close">${esc(t("shutdown.cancel"))}</button>
        <button type="button" class="btn ${m.danger ? "btn-danger" : "btn-primary"}" data-action="confirm-ok" autofocus>${esc(m.confirm || t("licence.continue"))}</button>
      </div>
    `;
  }

  function renderShutdownModal() {
    const activeJobs = jobCounts().total;
    return `
      ${modalHead(t("shutdown.title"))}
      <div class="modal-body">
        <p>${esc(t("shutdown.desc"))}</p>
        ${activeJobs > 0 ? callout("warn", esc(t("shutdown.active_jobs_warn", { n: activeJobs }))) : ""}
        ${state.shutdownError ? callout("err", esc(state.shutdownError)) : ""}
        <label class="tile-check">
          <input type="checkbox" data-ui="shutdown-desktop"${state.shutdownQuitDesktop ? " checked" : ""}${state.shutdownBusy ? " disabled" : ""}>
          <span><strong>${esc(t("shutdown.ask_docker_desktop"))}</strong><br><span class="muted small">${esc(t("shutdown.ask_docker_desktop_hint"))}</span></span>
        </label>
        <label class="tile-check">
          <input type="checkbox" data-ui="shutdown-close-tab"${state.shutdownCloseTab ? " checked" : ""}${state.shutdownBusy ? " disabled" : ""}>
          <span><strong>${esc(t("shutdown.ask_close_tab"))}</strong><br><span class="muted small">${esc(t("shutdown.ask_close_tab_hint"))}</span></span>
        </label>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-ghost" data-action="modal-close"${state.shutdownBusy ? " disabled" : ""}>${esc(t("shutdown.cancel"))}</button>
        <button type="button" class="btn btn-danger" data-action="shutdown-confirm"${state.shutdownBusy ? " disabled" : ""}>${icon("power", 15)} ${esc(state.shutdownBusy ? t("shutdown.working") : t("shutdown.confirm"))}</button>
      </div>
    `;
  }

  function renderFoldersModal() {
    const fb = state.folderBrowser;
    const root = state.workdirRoot === "output" ? "output" : "input";
    const display = fb.host_path || fb.container_path || (root === "input" ? "/data/input" : "/data/output");
    return `
      ${modalHead(t("folders.change_title"))}
      <div class="modal-body">
        <div class="md muted small">${md(t("folders.change_hint"))}</div>
        ${callout("info", esc(t("folders.mac_finder_tip")))}
        ${state.modal.error ? callout("err", esc(state.modal.error)) : ""}
        ${["input", "output"].map((r) => `
          <div class="field">
            <label for="wd-${r}">${esc(r === "input" ? t("folders.input") : t("folders.output"))}</label>
            <div class="input-group">
              <input type="text" id="wd-${r}" data-ui="wd" data-key="${r}_dir" value="${esc(state.workdirDraft[`${r}_dir`])}" placeholder="/path/to/${r}">
              <button type="button" class="btn btn-ghost btn-sm" data-action="wd-paste" data-key="${r}_dir">${esc(t("folders.paste"))}</button>
              <button type="button" class="btn btn-sm ${root === r ? "btn-primary" : "btn-ghost"}" data-action="wd-browse" data-root="${r}">${esc(t("folders.browse_sub"))}</button>
            </div>
          </div>`).join("")}
        <div class="browser">
          <div class="browser-head">
            <strong class="small">${esc(t("folders.browse_sub"))} — ${esc(root === "input" ? t("folders.input") : t("folders.output"))}</strong>
            <div class="btn-row">
              ${fb.sub ? `<button type="button" class="btn btn-ghost btn-sm" data-action="wd-up">${icon("left", 14)} ${esc(t("folders.up_dir"))}</button>` : ""}
              <button type="button" class="btn btn-ghost btn-sm" data-action="open-folder" data-kind="${root}" data-sub="${esc(fb.sub || "")}">${icon("external", 14)} ${esc(t("folders.open"))}</button>
              <button type="button" class="btn btn-primary btn-sm" data-action="wd-use"${fb.host_path ? "" : " disabled"}>${esc(t("folders.use_this"))}</button>
            </div>
          </div>
          <code class="browser-path">${esc(display)}</code>
          ${fb.error ? callout("err", esc(fb.error)) : ""}
          <div class="browser-list">
            ${fb.loading ? `<div class="pad muted small">…</div>` : (fb.subdirs.length
              ? fb.subdirs.map((d) => `<button type="button" class="browser-item" data-action="wd-open" data-sub="${esc(d)}">${icon("folder", 15)}<span>${esc(d)}</span>${icon("right", 14)}</button>`).join("")
              : `<div class="pad muted small">${esc(t("folders.no_subfolders"))}</div>`)}
          </div>
          <div class="input-group">
            <input type="text" id="wd-newfolder" maxlength="120" data-ui="newFolderName" value="${esc(state.newFolderName)}" placeholder="${esc(t("folders.new_folder_ph"))}">
            <button type="button" class="btn btn-ghost btn-sm" data-action="wd-create">${esc(t("folders.create_folder"))}</button>
          </div>
        </div>
      </div>
      <div class="modal-actions spread">
        <button type="button" class="btn btn-ghost btn-sm" data-action="wd-reset">${esc(t("folders.reset"))}</button>
        <div class="btn-row">
          <button type="button" class="btn btn-ghost" data-action="modal-close">${esc(t("shutdown.cancel"))}</button>
          <button type="button" class="btn btn-primary" data-action="wd-save">${esc(t("folders.save"))}</button>
        </div>
      </div>
    `;
  }

  function renderProfilesModal() {
    const profiles = state.profiles || [];
    return `
      ${modalHead(t("profiles.title"))}
      <div class="modal-body">
        <p class="muted small">${esc(t("ui.profiles.hint"))}</p>
        <div class="field">
          <label for="profile-name">${esc(t("profiles.save"))}</label>
          <div class="input-group">
            <input type="text" id="profile-name" data-ui="profileName" value="${esc(state.profileNameDraft)}" placeholder="${esc(t("profiles.name_ph"))}" maxlength="80">
            <button type="button" class="btn btn-primary btn-sm" data-action="profile-save"${state.profileNameDraft.trim() ? "" : " disabled"}>${icon("save", 14)} ${esc(t("profiles.save"))}</button>
          </div>
        </div>
        <div class="profile-list">
          ${profiles.length ? profiles.map((p) => `
            <div class="profile-row">
              <div class="profile-main">
                <strong>${esc(p.name)}</strong>
                <span class="muted small">${esc(p.sensor || "auto")} · ${esc(p.api || "auto")} · ${esc(landmaskLabel(p.landmask || "mask"))} · ${esc(fmtWhen(p.updated_at))}</span>
              </div>
              <button type="button" class="btn btn-primary btn-sm" data-action="profile-load" data-name="${esc(p.name)}">${esc(t("profiles.load"))}</button>
              <button type="button" class="btn btn-ghost btn-sm" data-action="profile-overwrite" data-name="${esc(p.name)}" title="${esc(t("ui.profiles.overwrite"))}">${icon("save", 14)}</button>
              <button type="button" class="icon-btn danger" data-action="profile-delete" data-name="${esc(p.name)}" aria-label="${esc(t("profiles.delete"))}" title="${esc(t("profiles.delete"))}">${icon("trash", 15)}</button>
            </div>`).join("") : `<p class="muted small pad">${esc(t("ui.profiles.empty"))}</p>`}
        </div>
      </div>
    `;
  }

  function renderJobLogModal(m) {
    const title = m.name ? `${t("run.log_modal_title")} — ${m.name}` : t("run.log_modal_title");
    return `
      ${modalHead(title)}
      <div class="modal-body">
        ${m.error ? callout("err", esc(m.error)) : ""}
        ${m.loading
          ? `<p class="muted small">…</p>`
          : `<pre class="log job-log-modal-pre">${esc(m.log || t("run.log_empty"))}</pre>`}
      </div>
      <div class="modal-actions spread">
        <button type="button" class="btn btn-ghost btn-sm" data-action="job-log-refresh">${icon("refresh", 14)} ${esc(t("process.refresh"))}</button>
        <div class="btn-row">
          <button type="button" class="btn btn-ghost btn-sm" data-action="job-log-copy"${m.log ? "" : " disabled"}>${icon("copy", 14)} ${esc(t("run.log_copy"))}</button>
          <button type="button" class="btn btn-primary" data-action="modal-close">${esc(t("ui.close"))}</button>
        </div>
      </div>
    `;
  }

  async function loadJobLogModal(runId, name = "") {
    state.modal = { kind: "job-log", runId, name, log: "", loading: true, error: "" };
    renderModal();
    try {
      const res = await api(`/api/jobs/${encodeURIComponent(runId)}/log?tail=1000`);
      if (!state.modal || state.modal.kind !== "job-log" || state.modal.runId !== runId) return;
      state.modal = { ...state.modal, log: res.log || "", loading: false, error: "" };
      state.jobLogCache[runId] = res.log || "";
    } catch (err) {
      if (!state.modal || state.modal.kind !== "job-log" || state.modal.runId !== runId) return;
      state.modal = { ...state.modal, loading: false, error: errText(err) };
    }
    renderModal();
    const pre = document.querySelector(".job-log-modal-pre");
    if (pre) pre.scrollTop = pre.scrollHeight;
  }

  async function loadFolderBrowser(root, sub) {
    const gen = ++state.folderBrowserGen;
    state.folderBrowser = { ...state.folderBrowser, root, sub: sub || "", loading: true, error: "" };
    renderModal();
    try {
      const res = await api(`/api/folders/browse?root=${encodeURIComponent(root)}&sub=${encodeURIComponent(sub || "")}`);
      if (gen !== state.folderBrowserGen) return; // the user has moved on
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
      if (gen !== state.folderBrowserGen) return;
      state.folderBrowser = { ...state.folderBrowser, loading: false, error: errText(err) };
    }
    renderModal();
  }

  // ============================================================ field handling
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

  function invalidatePreflight() {
    state.preflight = null;
    state.preflightGen += 1; // any in-flight preflight reply is now stale
  }

  function afterFormChange(name, rerender) {
    if (!NON_PREFLIGHT_FIELDS.has(name)) invalidatePreflight();
    state.launchErrors = [];
    scheduleDraftSave();
    if (rerender) renderPage();
    else renderSummaryOnly();
  }

  function onFieldEvent(ev) {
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
  function onToggle(ev) {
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

  // ============================================================ actions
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

  function uploadFiles() {
    if (!state.uploadFiles.length) return;
    const fd = new FormData();
    for (const fl of state.uploadFiles) fd.append("files", fl);
    state.uploadProgress = 0;
    state.uploadMessages = [];
    renderPage();
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/inputs/upload");
    let lastPct = -1;
    xhr.upload.onprogress = (e) => {
      if (!e.lengthComputable) return;
      const pct = Math.round((e.loaded / e.total) * 100);
      if (pct === lastPct) return;
      lastPct = pct;
      state.uploadProgress = pct;
      const bar = document.querySelector(".upload-prog .progress span");
      const lbl = document.querySelector(".upload-prog .small");
      if (bar) bar.style.width = `${pct}%`;
      if (lbl) lbl.textContent = `${pct}%`;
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
        let detail = "";
        try {
          detail = serverDetail(JSON.parse(xhr.responseText).detail);
        } catch (_) {}
        state.uploadMessages = [detail || `HTTP ${xhr.status}`];
      }
      renderPage();
      refreshStatus(); // free disk space changed
    };
    xhr.onerror = xhr.onabort = xhr.ontimeout = () => {
      state.uploadProgress = null;
      state.uploadMessages = [t("ui.err.network")];
      renderPage();
    };
    xhr.send(fd);
  }

  async function uploadMasks(files) {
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
      if (!res.ok) throw new Error((data && data.detail) || `HTTP ${res.status}`);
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
      state.maskUploadMessages = [err.message || t("ui.err.network")];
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

  const ACTIONS = {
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
      const presetVals = PRESET_VALUES[f.preset];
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

  // ============================================================ global listeners
  function onClick(ev) {
    const el = ev.target.closest("[data-action]");
    if (!el) {
      // Close the mobile nav when following a nav link.
      if (ev.target.closest(".nav a") && state.navOpen) ACTIONS["nav-close"]();
      return;
    }
    const fn = ACTIONS[el.dataset.action];
    if (!fn) return;
    if (el.tagName === "BUTTON" && el.disabled) return;
    fn(el, ev);
  }

  function onFileChange(ev) {
    const el = ev.target;
    if (el.id === "upload-input") {
      state.uploadFiles = [...(el.files || [])];
      renderPage();
      return true;
    }
    if (el.id === "mask-input") {
      const files = [...(el.files || [])];
      el.value = "";
      uploadMasks(files);
      return true;
    }
    return false;
  }

  function onKey(ev) {
    if (ev.key === "Escape" && state.modal) {
      ev.preventDefault();
      closeModal(false);
    } else if (ev.key === "Escape" && state.navOpen) {
      ACTIONS["nav-close"]();
    } else if ((ev.key === "Enter" || ev.key === " ") && ev.target && ev.target.id === "dropzone") {
      ev.preventDefault();
      const inp = document.getElementById("upload-input");
      if (inp) inp.click();
    }
  }

  function onDrag(ev) {
    const hasFiles = ev.dataTransfer && [...(ev.dataTransfer.types || [])].includes("Files");
    const dz = ev.target.closest && ev.target.closest("#dropzone");
    if (!dz) {
      // A file dropped outside the dropzone must not navigate away from the app.
      if (hasFiles && (ev.type === "dragover" || ev.type === "drop")) ev.preventDefault();
      return;
    }
    ev.preventDefault();
    if (ev.type === "dragover") dz.classList.add("dragover");
    else if (ev.type === "dragleave") dz.classList.remove("dragover");
    else if (ev.type === "drop") {
      dz.classList.remove("dragover");
      if (ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files.length) {
        state.uploadFiles = [...ev.dataTransfer.files];
        renderPage();
      }
    }
  }

  document.addEventListener("click", onClick);
  document.addEventListener("input", onFieldEvent);
  document.addEventListener("change", (ev) => {
    if (ev.target && ev.target.type === "file") {
      onFileChange(ev);
      return;
    }
    onFieldEvent(ev);
  });
  document.addEventListener("toggle", onToggle, true);
  document.addEventListener("keydown", onKey);
  window.addEventListener("pagehide", () => {
    if (state.sse) state.sse.close();
    state.sse = null;
  });
  window.addEventListener("pageshow", (ev) => {
    if (ev.persisted) connectSSE();
  });
  ["dragover", "dragleave", "drop"].forEach((evt) => document.addEventListener(evt, onDrag));
  window.addEventListener("hashchange", onRoute);

  // ============================================================ boot
  window.addEventListener("DOMContentLoaded", async () => {
    applyTheme();
    try {
      await loadAll();
    } catch (err) {
      document.getElementById("app-root").innerHTML = `<div class="gate"><div class="card gate-card">${callout("err", esc(err.message))}<a class="btn btn-ghost" href="/">${esc(BOOT_RELOAD_LABEL[(navigator.language || "en").slice(0, 2)] || BOOT_RELOAD_LABEL.en)}</a></div></div>`;
      return;
    }
    state.route = parseHash();
    renderAll();
    connectSSE();
    if (state.setup.licence_accepted) {
      refreshUpdateStatus(false, false);
      if (state.route.view === "run" && state.route.step === "review") autoPreflight();
      if (state.route.view === "results" && state.selectedOutput) loadOutputVars(state.selectedOutput);
      if (state.route.view === "setup") refreshStorage();
    }
  });
})();
