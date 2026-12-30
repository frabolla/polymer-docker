// Setup page.

import { meteoReady } from "../estimate.js";
import { esc, md, t } from "../i18n.js";
import { icon } from "../icons.js";
import { setHtml } from "../shell.js";
import { state } from "../store.js";
import { badge, callout, progressBar, sectionHead } from "../ui.js";

export function renderSetup() {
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
        ${callout("info", esc(t("process.ancillary_prefer_nasa")))}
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

export function renderAuxRegion(returnHtml = false) {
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
