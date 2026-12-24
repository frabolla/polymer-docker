// Browser storage and the single application state.

import { STORE } from "./constants.js";

export function lsGet(key, fallback) {
  try {
    const v = localStorage.getItem(key);
    return v === null ? fallback : v;
  } catch (_) {
    return fallback;
  }
}

export function lsSet(key, value) {
  try {
    if (value === null || value === undefined) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch (_) {}
}

export function defaultForm() {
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

export const state = {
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
