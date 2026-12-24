// New correction: masks and tuning steps.

import { MASK_MANAGED_ATMOS, MASK_MANAGED_OPT } from "../constants.js";
import { renderRamEstimateBox } from "../estimate.js";
import { ancillaryLabel, apiLabel, baseName, landmaskLabel, optionLabel } from "../format.js";
import { esc, md, t } from "../i18n.js";
import { icon } from "../icons.js";
import {
  effectiveApiForBatch,
  effectiveMaxCores,
  findParamDef,
  isParamModified,
  selectedEffectiveSensors,
  sensorOptionLabel,
  v5OnlySet,
} from "../schema.js";
import { state } from "../store.js";
import { badge, callout, sectionHead } from "../ui.js";

// ---------------------------------------------------------------- step 3: masks
export function renderStepMasks() {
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
export function renderStepTuning() {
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
