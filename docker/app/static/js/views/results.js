// Results: quicklook and export.

import { refreshOutputs } from "../data.js";
import { canProcess } from "../estimate.js";
import { detailText, fmtSizeMb, fmtWhen } from "../format.js";
import { errText } from "../http.js";
import { esc, md, t } from "../i18n.js";
import { icon } from "../icons.js";
import { renderPage } from "../shell.js";
import { state } from "../store.js";
import { callout, emptyState, toast } from "../ui.js";

export function renderResults() {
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

export function renderOutputRows(files, currentName) {
  const q = state.outputFilter.trim().toLowerCase();
  const shown = q ? files.filter((x) => x.name.toLowerCase().includes(q)) : files;
  if (!shown.length) return `<p class="muted small pad">${esc(t("ui.scenes.no_match"))}</p>`;
  return shown.map((x) => `
      <button type="button" class="out-row${x.name === currentName ? " selected" : ""}" data-action="select-output" data-name="${esc(x.name)}" role="option" aria-selected="${x.name === currentName}">
        <span class="mono ellipsis">${esc(x.name)}</span>
        <span class="muted small">${esc(fmtSizeMb(x.size_mb))} · ${esc(fmtWhen(x.mtime))}</span>
      </button>`).join("");
}

export function clearPreview(invalidate = true) {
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
export async function downloadExport(kind, name) {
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

export async function generatePreview() {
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
