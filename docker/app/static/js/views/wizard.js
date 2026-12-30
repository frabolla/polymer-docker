// New correction: frame, summary, scenes and essentials steps.

import { MASK_MANAGED_ATMOS, MASK_MANAGED_OPT, STEPS } from "../constants.js";
import {
  canProcess,
  estimateRunResources,
  renderRamEstimateBox,
  updateLiveRamDisplays,
} from "../estimate.js";
import { buildJobsPayload } from "../form.js";
import {
  ancillaryLabel,
  apiLabel,
  baseName,
  fmtLabel,
  fmtSizeMb,
  landmaskLabel,
  presetLabel,
} from "../format.js";
import { esc, inlineMd, md, t } from "../i18n.js";
import { icon } from "../icons.js";
import {
  allParams,
  effectiveApiForBatch,
  effectiveSensorForBatch,
  hasAnySelectedSensor,
  isParamModified,
  isSensorValidated,
  meteoAccountWarningHtml,
  prismaApiNoteHtml,
  selectedEffectiveSensors,
  sensorOptionLabel,
  v5MissingMeteoMessages,
  v5OnlySet,
} from "../schema.js";
import { state } from "../store.js";
import { badge, callout, emptyState, progressBar, sectionHead } from "../ui.js";
import { renderStepMasks, renderStepTuning } from "./wizard-masks.js";
import { renderStepReview } from "./wizard-review.js";

function stepState(step) {
  const f = state.f;
  if (step === "scenes") return f.selectedProducts.length ? "done" : "todo";
  if (step === "essentials") return f.ancillary ? "done" : (f.selectedProducts.length ? "attention" : "todo");
  if (step === "review") return state.preflight && state.preflight.ok && !state.preflight.results.some((r) => !r.ok) ? "done" : "todo";
  return "optional";
}

export function renderRun() {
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

export function renderSummary() {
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

export function renderSummaryOnly() {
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

export function renderProductRows(products, sel) {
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
        ${f.ancillary !== "NASA" ? callout("info", esc(t("process.ancillary_prefer_nasa"))) : ""}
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
