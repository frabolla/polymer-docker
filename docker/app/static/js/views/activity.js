// Live queue and history.

import { batchStillRunning } from "../data.js";
import { canProcess } from "../estimate.js";
import { baseName, fmtDuration, fmtWhen, phaseLabel } from "../format.js";
import { esc, t } from "../i18n.js";
import { icon } from "../icons.js";
import { state } from "../store.js";
import { badge, emptyState, progressBar, sectionHead } from "../ui.js";

export function renderActivity() {
  const tab = state.route.tab;
  return `
      <div class="segmented" role="group">
        <a href="#/activity/live" role="tab" class="${tab === "live" ? "active" : ""}" aria-selected="${tab === "live"}">${icon("activity", 15)} ${esc(t("ui.act.live"))}</a>
        <a href="#/activity/history" role="tab" class="${tab === "history" ? "active" : ""}" aria-selected="${tab === "history"}">${icon("list", 15)} ${esc(t("tab.history"))}</a>
      </div>
      ${tab === "history" ? renderHistory() : `<div id="live-mount">${renderLiveContent()}</div>`}
    `;
}

export function renderLiveContent() {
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

export function renderLiveDyn() {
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

export function renderJobDyn(job) {
  const hasPct = job.progress_pct !== null && job.progress_pct !== undefined;
  const pct = hasPct ? Math.min(100, Math.max(0, Number(job.progress_pct) || 0)) : 0;
  const blocks = job.blocks_total != null && job.blocks_total > 0
    ? t("run.blocks", { d: job.blocks_done || 0, n: job.blocks_total })
    : t("run.blocks_nototal", { d: job.blocks_done || 0 });
  const eta = job.eta_s != null
    ? t(job.eta_estimated ? "run.eta_task_est" : "run.eta_task", { t: fmtDuration(job.eta_s) })
    : t("batch.eta_calculating");
  return `
      <div class="job-phase">${esc(job.meteo_state
    ? t(`run.meteo_${job.meteo_state}`, { t: fmtDuration(job.meteo_wait_s || 0) })
    : phaseLabel(job.phase || "reading"))}</div>
      ${job.meteo_state && job.meteo_state !== "turn" ? `<p class="muted small">${esc(t("run.meteo_help", { t: fmtDuration(job.meteo_limit_s) }))} ${esc(t("process.ancillary_prefer_nasa"))}
        <a href="https://cds.climate.copernicus.eu/requests?tab=all" target="_blank" rel="noopener noreferrer">${esc(t("run.meteo_requests_link"))}</a></p>` : ""}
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

export function saveLogScroll() {
  const out = {};
  document.querySelectorAll("[data-job-log]").forEach((el) => {
    out[el.dataset.jobLog] = { top: el.scrollTop, atBottom: el.scrollHeight - el.scrollTop - el.clientHeight < 30 };
  });
  return out;
}

export function restoreLogs(scrolls = {}) {
  document.querySelectorAll("[data-job-log]").forEach((el) => {
    const s = scrolls[el.dataset.jobLog];
    if (!s || s.atBottom) el.scrollTop = el.scrollHeight;
    else el.scrollTop = s.top;
  });
}

export function renderBatchOutcome(compact) {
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
            ${fail.map((r) => `<div class="file-row file-row-err">
                <span class="file-ico err">${icon("x", 14)}</span>
                <span class="mono ellipsis">${esc(baseName(r.input))}</span>
                <span class="small text-err file-msg">${esc(r.error || r.result)}</span>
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

export function renderHistoryRows() {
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
