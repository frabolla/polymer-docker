// Overview page.

import { canProcess, meteoReady, ramInfo } from "../estimate.js";
import { baseName, fmtDuration, fmtSizeMb, fmtWhen, phaseLabel } from "../format.js";
import { esc, t } from "../i18n.js";
import { icon } from "../icons.js";
import { state } from "../store.js";
import { badge, progressBar, sectionHead } from "../ui.js";
import { renderBatchOutcome } from "./activity.js";

export function renderOverview() {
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

export function renderOverviewActivity() {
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
