// Constants shared by the views.

export const PARAM_PREFIX = {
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

// Parameters edited in the Masks step rather than in the parameter groups.
export const MASK_MANAGED_ATMOS = new Set(["thres_Rcloud", "thres_Rcloud_std", "band_cloudmask"]);
export const MASK_MANAGED_OPT = new Set(["BITMASK_INVALID", "BITMASK_REJECT"]);

export const STORE = {
  draft: "polymer_draft_v1",
  theme: "polymer_theme",
  batch: "polymer_last_batch",
};

// Only used when /api/bootstrap fails, i.e. before the i18n bundle is available.
export const BOOT_RELOAD_LABEL = { en: "Reload", it: "Ricarica" };

export const VIEWS = ["overview", "setup", "run", "activity", "results", "guide", "faq", "settings"];
export const STEPS = ["scenes", "essentials", "masks", "tuning", "review"];
export const NON_PREFLIGHT_FIELDS = new Set(["execMode", "maxWorkers", "balanceCores"]);
