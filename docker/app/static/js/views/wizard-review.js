// New correction: review, preflight and launch.

import { STORE } from "../constants.js";
import { connectSSE, syncPrevRunning } from "../data.js";
import { canProcess, estimateRunResources, jobInfo, ramInfo, renderRamEstimateBox } from "../estimate.js";
import { buildJobsPayload } from "../form.js";
import { baseName } from "../format.js";
import { api, errText } from "../http.js";
import { esc, inlineMd, t } from "../i18n.js";
import { icon } from "../icons.js";
import { go } from "../router.js";
import { effectiveMaxCores } from "../schema.js";
import { renderPage } from "../shell.js";
import { lsSet, state } from "../store.js";
import { badge, callout, emptyState, progressBar, sectionHead, toast } from "../ui.js";

// ---------------------------------------------------------------- step 5: review & launch
export function renderStepReview() {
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
  const { errs, jobs } = buildJobsPayload({ requireAncillary: true });
  const era5InTurn = f.execMode === "parallel" && jobs.filter((j) => j.ancillary === "ERA5").length > 1;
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
        ${era5InTurn ? callout("info", esc(t("exec.meteo_turn_note"))) : ""}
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

export function autoPreflight() {
  if (!canProcess() || state.preflightBusy || state.preflight || !state.f.selectedProducts.length) return;
  runPreflight();
}

export async function runPreflight() {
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

export async function launch() {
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
