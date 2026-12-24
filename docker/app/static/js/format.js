// Text for durations, sizes, option names and server messages.

import { PARAM_PREFIX } from "./constants.js";
import { t } from "./i18n.js";

export function fmtDuration(sec) {
  const total = Math.max(0, Math.round(Number(sec) || 0));
  if (total < 60) return `${total}s`;
  if (total < 3600) return `${Math.floor(total / 60)}m ${total % 60}s`;
  return `${Math.floor(total / 3600)}h ${Math.floor((total % 3600) / 60)}m`;
}

export function fmtSizeMb(mb) {
  const n = Number(mb) || 0;
  if (n >= 1024) return `${(n / 1024).toFixed(1)} GB`;
  if (n >= 10) return `${Math.round(n)} MB`;
  return `${n.toFixed(1)} MB`;
}

export function fmtWhen(iso) {
  if (!iso) return "";
  return String(iso).replace("T", " ").slice(0, 16);
}

// `ts` is epoch seconds (update check) or an ISO-8601 string (benchmark).
export function fmtCheckedTs(ts) {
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

export function baseName(p) {
  return String(p || "").replace(/\\/g, "/").split("/").pop();
}

export function optionLabel(paramName, opt) {
  const prefix = PARAM_PREFIX[paramName];
  return prefix ? t(`${prefix}${String(opt)}`) : String(opt);
}

export function landmaskLabel(code) {
  return ["mask", "process", "gsw"].includes(code) ? t(`landmask.${code}`) : code;
}

export function apiLabel(code) {
  return ["auto", "v4", "v5"].includes(code) ? t(`api.${code}`) : code;
}

export function fmtLabel(code) {
  return ["hdf4", "netcdf4"].includes(code) ? t(`fmt.${code}`) : code;
}

export function presetLabel(code) {
  return ["none", "v3_5", "minabs2_OLCI", "minabs2_MSI"].includes(code) ? t(`preset.${code}`) : code;
}

export function ancillaryLabel(code) {
  return ["NASA", "ERA5", "ECMWFT", "none", "auto"].includes(code) ? t(`ancillary.${code}`) : code;
}

export function phaseLabel(phase) {
  const map = {
    reading: "run.phase_reading",
    meteo: "run.phase_meteo",
    starting: "run.phase_starting",
    processing: "run.phase_processing",
  };
  return t(map[phase] || "run.phase_download");
}

// FastAPI validation errors come as a list of {loc, msg} objects.
export function detailText(detail) {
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

export function serverDetail(rawDetail) {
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
