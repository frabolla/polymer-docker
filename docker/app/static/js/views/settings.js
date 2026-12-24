// Settings page and benchmark card.

import { fmtCheckedTs } from "../format.js";
import { esc, t } from "../i18n.js";
import { icon } from "../icons.js";
import { effectiveDefaultMp, effectiveMaxCores } from "../schema.js";
import { state } from "../store.js";
import { badge, callout, sectionHead } from "../ui.js";

function renderBenchmarkCard() {
  const b = state.benchmark;
  const rec = b && b.recommendation;
  const badgeHtml = !b
    ? badge(t("ui.bench.badge_none"), "muted")
    : b.stale
      ? badge(t("ui.bench.badge_stale"), "warn")
      : badge(t("ui.bench.badge_done"), "ok");
  const runLabel = state.benchmarkBusy
    ? t("ui.bench.running")
    : (b ? t("ui.bench.rerun") : t("ui.bench.run"));

  let bodyHtml = "";
  if (!b) {
    bodyHtml = `<p class="muted small">${esc(t("ui.bench.empty"))}</p>`;
  } else {
    const c = b.compute || {};
    const d = b.disk || {};
    const engineLabel = b.engine === "polymer_cython" ? t("ui.bench.engine_cython") : t("ui.bench.engine_numpy");
    const scaling = Array.isArray(c.scaling) ? c.scaling : [];
    const maxSp = Math.max(1, ...scaling.map((r) => Number(r.speedup || 1)));

    const stdMp = rec && rec.single_scene ? Number(rec.single_scene.standard_mp ?? 1) : 1;
    const heavyMp = rec && rec.single_scene ? Number(rec.single_scene.heavy_mp ?? 0) : 0;
    const bw = rec && rec.parallel_batch ? Number(rec.parallel_batch.max_workers ?? 1) : 1;
    const bmp = rec && rec.parallel_batch ? Number(rec.parallel_batch.multiprocessing_per_job ?? 0) : 0;
    const notes = rec && Array.isArray(rec.notes) ? rec.notes : [];

    bodyHtml = `
        ${b.stale ? callout("warn", esc(t("ui.bench.stale_msg"))) : ""}
        <p class="muted small" style="margin-bottom:12px">${esc(t("ui.bench.last_run", {
        ts: fmtCheckedTs(b.timestamp),
        dur: b.duration_s ?? "–",
        engine: engineLabel,
      }))}</p>
        <div class="bench-metrics">
          <div class="bench-metric">
            <div class="bench-metric-label">${esc(t("ui.bench.m_single"))}</div>
            <div class="bench-metric-val">${esc(c.single_core_kpix_s != null ? `${c.single_core_kpix_s} kpix/s` : "–")}</div>
            <div class="bench-metric-sub">${esc(t("ui.bench.m_single_sub", { kpix: c.single_core_kpix_s ?? "–", sec: c.single_core_s ?? "–" }))}</div>
          </div>
          <div class="bench-metric">
            <div class="bench-metric-label">${esc(t("ui.bench.m_peak"))}</div>
            <div class="bench-metric-val">${esc(c.peak_speedup != null ? `${c.peak_speedup}x` : "–")}</div>
            <div class="bench-metric-sub">${esc(t("ui.bench.m_peak_sub", { sp: c.peak_speedup ?? 1, k: c.peak_workers ?? 1 }))}</div>
          </div>
          <div class="bench-metric">
            <div class="bench-metric-label">${esc(t("ui.bench.m_mem"))}</div>
            <div class="bench-metric-val">${esc(c.measured_worker_mb != null ? `${c.measured_worker_mb} MB` : "–")}</div>
            <div class="bench-metric-sub">${esc(t("ui.bench.m_mem_sub", { mb: c.measured_worker_mb != null ? c.measured_worker_mb : "–" }))}</div>
          </div>
          <div class="bench-metric">
            <div class="bench-metric-label">${esc(t("ui.bench.m_disk"))}</div>
            <div class="bench-metric-val">${esc(d.skipped ? t("ui.bench.m_disk_skipped") : (d.write_mb_s != null ? `${d.write_mb_s} MB/s` : "–"))}</div>
            <div class="bench-metric-sub">${esc(d.skipped ? (d.reason || "") : t("ui.bench.m_disk_sub", { w: d.write_mb_s ?? "–", r: d.read_mb_s ?? "–" }))}</div>
          </div>
        </div>
        ${scaling.length ? `
          <div class="bench-block">
            <div class="bench-block-title">${esc(t("ui.bench.scaling_title"))}</div>
            <div class="bench-scale">
              <div class="bench-scale-head">
                <span>${esc(t("ui.bench.col_cores"))}</span>
                <span>${esc(t("ui.bench.col_speedup"))}</span>
                <span>${esc(t("ui.bench.col_time"))}</span>
                <span>${esc(t("ui.bench.col_eff"))}</span>
              </div>
              ${scaling.map((pt) => {
              const wPct = Math.max(8, Math.min(100, Math.round((Number(pt.speedup || 1) / maxSp) * 100)));
              const effPct = Math.round(Number(pt.efficiency || 0) * 100);
              return `
                  <div class="bench-scale-row">
                    <span class="mono">${esc(String(pt.workers))}</span>
                    <span class="bench-bar-cell">
                      <span class="bench-bar-track"><span class="bench-bar-fill" style="width:${wPct}%"></span></span>
                      <span class="mono">${esc(String(pt.speedup))}x</span>
                    </span>
                    <span class="mono muted">${esc(String(pt.elapsed_s))} s</span>
                    <span class="mono muted">${esc(String(effPct))}%</span>
                  </div>`;
            }).join("")}
            </div>
          </div>
        ` : ""}
        ${rec ? `
          <div class="bench-block">
            <div class="bench-block-title">${esc(t("ui.bench.rec_title"))}</div>
            <div class="bench-recs">
              <div class="bench-rec-row">
                <span>${esc(t("ui.bench.rec_std"))}</span>
                <span class="badge badge-accent mono">${esc(stdMp === 0 ? t("ui.bench.rec_mp_zero") : t("ui.bench.rec_mp_val", { mp: stdMp }))}</span>
              </div>
              <div class="bench-rec-row">
                <span>${esc(t("ui.bench.rec_heavy"))}</span>
                <span class="badge ${heavyMp === 0 ? "badge-warn" : "badge-accent"} mono">${esc(heavyMp === 0 ? t("ui.bench.rec_mp_zero") : t("ui.bench.rec_mp_val", { mp: heavyMp }))}</span>
              </div>
              <div class="bench-rec-row">
                <span>${esc(t("ui.bench.rec_batch"))}</span>
                <span class="badge badge-muted mono">${esc(t("ui.bench.rec_batch_val", { workers: bw, mp: bmp }))}</span>
              </div>
            </div>
            ${notes.length ? `<div class="bench-notes">${notes.map((n) => {
            const kind = n.severity === "warn" ? "warn" : n.severity === "ok" ? "ok" : "info";
            return callout(kind, esc(t(`ui.bench.note_${n.code}`, n.params || {})));
          }).join("")}</div>` : ""}
          </div>
        ` : ""}
      `;
  }

  const jobsActive = Boolean(state.jobs && (state.jobs.running || (state.jobs.queued || 0) > 0));
  return `
      <section class="card" id="bench-card">
        ${sectionHead("activity", t("ui.bench.title"), esc(t("ui.bench.sub")), badgeHtml)}
        ${bodyHtml}
        ${jobsActive ? `<p class="muted small" style="margin-top:10px">${esc(t("ui.bench.jobs_active"))}</p>` : ""}
        <div class="btn-row" style="margin-top:14px">
          <button type="button" class="btn btn-primary" data-action="benchmark-run"${(state.benchmarkBusy || jobsActive) ? " disabled" : ""}>${icon("activity", 15)} ${esc(runLabel)}</button>
          ${rec ? `<button type="button" class="btn btn-ghost" data-action="benchmark-apply"${(state.benchmarkApplying || state.benchmarkBusy) ? " disabled" : ""}>${icon("check", 15)} ${esc(t("ui.bench.apply"))}</button>` : ""}
        </div>
      </section>
    `;
}

export function renderSettings() {
  const curTheme = ["light", "dark"].includes(state.theme) ? state.theme : "auto";
  const themeOptions = [
    { id: "light", icon: "sun" },
    { id: "dark", icon: "moon" },
    { id: "auto", icon: "auto" },
  ];
  const rs = state.resourceSettings || {};
  const res = (state.jobs && state.jobs.resources) || {};
  const hwCpus = Math.max(1, Number(rs.hw_cpus || res.cpu_count || 2));
  const hwRamGb = rs.hw_ram_gb != null ? Number(rs.hw_ram_gb) : (res.mem_total_mb != null ? Number((res.mem_total_mb / 1024).toFixed(1)) : null);
  const draft = state.resDraft || {
    max_cores: effectiveMaxCores(),
    max_ram_gb: rs.max_ram_gb ?? hwRamGb ?? "",
    default_multiprocessing: effectiveDefaultMp(),
  };
  const draftCores = Math.max(1, Math.min(hwCpus, parseInt(draft.max_cores, 10) || hwCpus));
  const upd = state.update || {
    current_version: (state.setup && state.setup.version) || "dev",
    latest_version: "",
    update_available: false,
    auto_check: true,
    disabled_by_env: false,
    checked_at: null,
    release_url: "https://github.com/frabolla/polymer-docker/releases/latest",
    rebuild_tier: "unknown",
    status: "unchecked",
    error: "",
  };
  const updStatusInfo = {
    up_to_date: [t("ui.settings.upd_status_up_to_date"), "ok"],
    update_available: [t("ui.settings.upd_status_update_available"), "warn"],
    dev: [t("ui.settings.upd_status_dev"), "muted"],
    offline: [t("ui.settings.upd_status_offline"), "muted"],
    disabled: [t("ui.settings.upd_status_disabled"), "muted"],
    unchecked: [t("ui.settings.upd_status_unchecked"), "muted"],
  }[upd.status || "unchecked"] || [t("ui.settings.upd_status_unchecked"), "muted"];
  const curVerDisplay = upd.current_version && upd.current_version !== "dev" ? `v${upd.current_version}` : "dev";
  const latVerDisplay = upd.latest_version ? `v${upd.latest_version}` : "–";
  const unixCmd = "./start-polymer-macOS-Linux.command update";
  const winCmd = "start-polymer-Windows.bat update";
  const tierNote = upd.rebuild_tier === "fast"
    ? `<p class="small">${esc(t("ui.settings.upd_tier_fast"))}</p>`
    : upd.rebuild_tier === "full"
      ? `<p class="small">${esc(t("ui.settings.upd_tier_full"))}</p>`
      : "";
  return `
      <section class="card">
        ${sectionHead("cpu", t("ui.settings.res_title"), esc(t("ui.settings.res_sub")))}
        <div class="form-grid">
          <div class="field">
            <label for="res-max-cores">${esc(t("ui.settings.max_cores"))}</label>
            <input type="number" id="res-max-cores" data-ui="res-draft" data-key="max_cores" min="1" max="${hwCpus}" step="1" value="${esc(String(draft.max_cores))}">
            <span class="help">${esc(t("ui.settings.max_cores_help", { hw: hwCpus }))}</span>
          </div>
          <div class="field">
            <label for="res-max-ram">${esc(t("ui.settings.max_ram"))}</label>
            <input type="number" id="res-max-ram" data-ui="res-draft" data-key="max_ram_gb" min="1"${hwRamGb != null ? ` max="${hwRamGb}"` : ""} step="0.5" value="${esc(String(draft.max_ram_gb ?? ""))}">
            <span class="help">${esc(t("ui.settings.max_ram_help", { hw: hwRamGb != null ? hwRamGb : "–" }))}</span>
          </div>
          <div class="field">
            <label for="res-default-mp">${esc(t("ui.settings.default_mp"))}</label>
            <input type="number" id="res-default-mp" data-ui="res-draft" data-key="default_multiprocessing" min="-1" max="${draftCores}" step="1" value="${esc(String(draft.default_multiprocessing))}">
            <span class="help">${esc(t("ui.settings.default_mp_help", { max: draftCores }))}</span>
          </div>
        </div>
        <div class="btn-row">
          <button type="button" class="btn btn-primary" data-action="res-save"${state.resSaving ? " disabled" : ""}>${icon("save", 15)} ${esc(t("ui.settings.save_res"))}</button>
        </div>
      </section>
      ${renderBenchmarkCard()}
      <section class="card">
        ${sectionHead("refresh", t("ui.settings.upd_title"), esc(t("ui.settings.upd_sub")), badge(updStatusInfo[0], updStatusInfo[1]))}
        <div class="upd-meta">
          <div class="upd-meta-item">
            <div class="upd-meta-label">${esc(t("ui.settings.upd_current"))}</div>
            <div class="upd-meta-val mono">${esc(curVerDisplay)}</div>
          </div>
          <div class="upd-meta-item">
            <div class="upd-meta-label">${esc(t("ui.settings.upd_latest"))}</div>
            <div class="upd-meta-val mono">${esc(latVerDisplay)}</div>
          </div>
          <div class="upd-meta-item">
            <div class="upd-meta-label">${esc(t("ui.settings.upd_checked"))}</div>
            <div class="upd-meta-val">${esc(fmtCheckedTs(upd.checked_at))}</div>
          </div>
        </div>
        ${upd.update_available ? `
          <div class="callout callout-info" style="margin-bottom:14px">
            <strong>${esc(t("ui.settings.upd_how_title"))}</strong>
            <p class="small">${esc(t("ui.settings.upd_how_desc"))}</p>
            ${tierNote}
            <div class="upd-commands">
              <div class="upd-cmd-row">
                <span><strong>macOS / Linux:</strong> <code>${esc(unixCmd)}</code></span>
                <button type="button" class="btn btn-ghost btn-sm" data-action="copy-path" data-key="upd-unix" data-path="${esc(unixCmd)}">${icon(state.copiedKey === "upd-unix" ? "check" : "copy", 14)} ${esc(state.copiedKey === "upd-unix" ? t("folders.copied") : t("folders.copy"))}</button>
              </div>
              <div class="upd-cmd-row">
                <span><strong>Windows:</strong> <code>${esc(winCmd)}</code></span>
                <button type="button" class="btn btn-ghost btn-sm" data-action="copy-path" data-key="upd-win" data-path="${esc(winCmd)}">${icon(state.copiedKey === "upd-win" ? "check" : "copy", 14)} ${esc(state.copiedKey === "upd-win" ? t("folders.copied") : t("folders.copy"))}</button>
              </div>
            </div>
            <p class="muted small" style="margin-top:8px">${esc(t("ui.settings.upd_how_tui"))}</p>
          </div>
        ` : ""}
        ${upd.disabled_by_env ? callout("info", esc(t("ui.settings.upd_env_disabled"))) : `
          <div class="field" style="margin-bottom:12px">
            <label class="switch">
              <input type="checkbox" data-ui="update-auto-check"${upd.auto_check ? " checked" : ""}>
              <span class="switch-track"></span>
              <span>${esc(t("ui.settings.upd_auto_label"))}</span>
            </label>
            <span class="help">${esc(t("ui.settings.upd_auto_help"))}</span>
          </div>
        `}
        <div class="btn-row">
          <button type="button" class="btn btn-primary" data-action="update-check"${state.updateChecking ? " disabled" : ""}>${icon("refresh", 15)} ${esc(state.updateChecking ? t("ui.settings.upd_checking") : t("ui.settings.upd_check_btn"))}</button>
          ${/^https:\/\//i.test(upd.release_url || "") ? `<a class="btn btn-ghost" href="${esc(upd.release_url)}" target="_blank" rel="noopener noreferrer">${icon("external", 14)} ${esc(t("ui.settings.upd_release_notes"))}</a>` : ""}
          <a class="btn btn-ghost" href="https://github.com/frabolla/polymer-docker" target="_blank" rel="noopener noreferrer">${icon("external", 14)} ${esc(t("ui.settings.upd_github_repo"))}</a>
        </div>
      </section>
      <section class="card">
        ${sectionHead("settings", t("ui.settings.theme_title"), esc(t("ui.settings.theme_sub")))}
        <div class="tiles tiles-3" role="group" aria-label="${esc(t("ui.settings.theme_title"))}">
          ${themeOptions.map((opt) => {
          const active = curTheme === opt.id;
          return `
              <button type="button" class="tile tile-btn${active ? " selected" : ""}" data-action="set-theme" data-theme="${opt.id}" aria-pressed="${active}">
                <span class="tile-ico">${icon(opt.icon, 18)}</span>
                <span class="tile-body">
                  <strong>${esc(t(`ui.settings.theme_${opt.id}`))}</strong>
                  <span class="muted small">${esc(t(`ui.settings.theme_${opt.id}_desc`))}</span>
                </span>
              </button>`;
        }).join("")}
        </div>
      </section>
    `;
}
