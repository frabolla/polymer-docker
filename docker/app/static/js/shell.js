// The page frame: navigation, top bar and re-rendering.

import { batchStillRunning } from "./data.js";
import { canProcess, meteoReady, ramInfo } from "./estimate.js";
import { fmtSizeMb } from "./format.js";
import { esc, md, t } from "./i18n.js";
import { LOGO, icon, langSwitch } from "./icons.js";
import { state } from "./store.js";
import {
  renderActivity,
  renderJobDyn,
  renderLiveContent,
  renderLiveDyn,
  restoreLogs,
  saveLogScroll,
} from "./views/activity.js";
import { renderLicenceGate, renderShutdownScreen } from "./views/gate.js";
import { renderFaq, renderGuide } from "./views/guide.js";
import { renderModal } from "./views/modals.js";
import { renderOverview, renderOverviewActivity } from "./views/overview.js";
import { renderResults } from "./views/results.js";
import { renderSettings } from "./views/settings.js";
import { renderSetup } from "./views/setup.js";
import { renderRun } from "./views/wizard.js";

export function renderAll() {
  const root = document.getElementById("app-root");
  if (state.shutdownDone) {
    root.innerHTML = renderShutdownScreen();
    document.getElementById("modal-root").innerHTML = "";
    return;
  }
  if (!state.setup) return;
  if (!state.setup.licence_accepted) {
    root.innerHTML = renderLicenceGate();
    return;
  }
  root.innerHTML = `
      <div class="shell${state.navOpen ? " nav-open" : ""}">
        <aside class="nav" id="nav-mount" aria-label="${esc(t("ui.nav.label"))}"></aside>
        <div class="nav-scrim" data-action="nav-close"></div>
        <div class="workspace">
          <header class="topbar" id="topbar-mount"></header>
          <main class="page" id="page-mount" tabindex="-1"></main>
        </div>
      </div>
    `;
  renderNav();
  renderTopbar();
  renderPage();
  renderModal();
}

export function jobCounts() {
  const j = state.jobs || {};
  const c = j.counts || {};
  const running = typeof c.running === "number" ? c.running : ((j.active || []).length);
  const queued = typeof c.queued === "number" ? c.queued : ((j.queue || []).length);
  return { running, queued, total: running + queued };
}

function navItems() {
  const s = state.setup || {};
  const setupReady = Boolean(s.modules_ok && s.auxdata_ok && meteoReady());
  const busy = jobCounts().total;
  return [
    { id: "overview", label: t("ui.nav.overview"), icon: "overview" },
    { id: "setup", label: t("ui.nav.setup"), icon: "setup", badge: setupReady ? "" : "!", badgeKind: "warn" },
    { id: "run", label: t("ui.nav.run"), icon: "run", disabled: !canProcess() },
    { id: "activity", label: t("ui.nav.activity"), icon: "activity", badge: busy ? String(busy) : "", badgeKind: "live" },
    { id: "results", label: t("ui.nav.results"), icon: "results", badge: state.outputs.length ? String(state.outputs.length) : "", badgeKind: "muted" },
    { id: "guide", label: t("ui.nav.guide"), icon: "guide" },
  ];
}

function fmtVerTag(raw) {
  const s = String(raw || "").trim();
  if (!s || s === "dev" || s === "?") return s || "?";
  return s.startsWith("v") || s.startsWith("V") ? s : `v${s}`;
}

export function renderNavVersion() {
  const gui = fmtVerTag((state.setup && state.setup.version) || "dev");
  const core = fmtVerTag((state.setup && state.setup.polymer_version) || "?");
  const u = state.update;
  const pill = u && u.update_available
    ? `<button type="button" class="nav-update-pill" data-action="open-updates" title="${esc(t("update.avail_title", { v: `v${u.latest_version}` }))}">${esc(t("update.nav_pill", { v: `v${u.latest_version}` }))}</button>`
    : "";
  return `<span>${esc(t("sidebar.versions", { gui, core }))}</span>${pill}`;
}

export function renderNav() {
  const mount = document.getElementById("nav-mount");
  if (!mount) return;
  mount.innerHTML = `
      <div class="nav-brand">
        ${LOGO}
        <div class="nav-brand-text">
          <div class="nav-title">Polymer</div>
          <div class="nav-sub">${esc(t("app.caption"))}</div>
        </div>
      </div>
      <nav class="nav-list">
        ${navItems().map((it) => `
          <a href="#/${it.id}" class="nav-item${state.route.view === it.id ? " active" : ""}${it.disabled ? " is-disabled" : ""}"
             ${state.route.view === it.id ? 'aria-current="page"' : ""}>
            ${icon(it.icon, 18)}
            <span class="nav-label">${esc(it.label)}</span>
            <span class="nav-badge nav-badge-${it.badgeKind || "muted"}" data-nav-badge="${it.id}"${it.badge ? "" : " hidden"}>${esc(it.badge || "")}</span>
          </a>
        `).join("")}
      </nav>
      <div class="nav-foot">
        <div class="nav-tools">${langSwitch(true)}</div>
        <a href="#/settings" class="nav-link nav-settings${state.route.view === "settings" ? " active" : ""}" ${state.route.view === "settings" ? 'aria-current="page"' : ""}>${icon("settings", 15)}<span>${esc(t("ui.nav.settings"))}</span></a>
        <a href="#/faq" class="nav-link nav-faq${state.route.view === "faq" ? " active" : ""}" ${state.route.view === "faq" ? 'aria-current="page"' : ""}>${icon("faq", 15)}<span>${esc(t("ui.nav.faq"))}</span></a>
        <button type="button" class="nav-link nav-quit" data-action="shutdown-open">${icon("power", 15)}<span>${esc(t("shutdown.btn"))}</span></button>
        <div class="nav-credits">${md(t("ui.nav.credits"))}</div>
        <div class="nav-version" id="nav-version-mount">${renderNavVersion()}</div>
      </div>
    `;
}

export function renderNavBadges() {
  for (const it of navItems()) {
    const el = document.querySelector(`[data-nav-badge="${it.id}"]`);
    if (!el) continue;
    el.textContent = it.badge || "";
    el.hidden = !it.badge;
    const link = el.closest(".nav-item");
    if (link) link.classList.toggle("is-disabled", Boolean(it.disabled));
  }
}

const PAGE_META = {
  overview: ["ui.nav.overview", "ui.page.overview_sub"],
  setup: ["ui.nav.setup", "ui.page.setup_sub"],
  run: ["ui.nav.run", "ui.page.run_sub"],
  activity: ["ui.nav.activity", "ui.page.activity_sub"],
  results: ["ui.nav.results", "ui.page.results_sub"],
  guide: ["ui.nav.guide", "ui.page.guide_sub"],
  faq: ["ui.nav.faq", "ui.page.faq_sub"],
  settings: ["ui.nav.settings", "ui.page.settings_sub"],
};

export function renderTopbar() {
  const mount = document.getElementById("topbar-mount");
  if (!mount) return;
  const [titleKey, subKey] = PAGE_META[state.route.view] || PAGE_META.overview;
  mount.innerHTML = `
      <button type="button" class="icon-btn nav-toggle" data-action="nav-toggle" aria-label="${esc(t("sidebar.expand"))}">${icon("menu", 20)}</button>
      <div class="topbar-title">
        <h1>${esc(t(titleKey))}</h1>
        <p>${esc(t(subKey))}</p>
      </div>
      <div class="topbar-right">
        <span id="jobs-chip-mount"></span>
        <span class="telemetry" id="telemetry-mount"></span>
        <span id="theme-mount">${themeButton()}</span>
      </div>
    `;
  renderJobsChip();
  renderTelemetry();
}

export function themeButton() {
  const mode = state.theme === "dark" || state.theme === "light" ? state.theme : "auto";
  const iconName = mode === "dark" ? "moon" : mode === "light" ? "sun" : "auto";
  const label = t(`ui.theme.${mode}`);
  return `<button type="button" class="icon-btn" data-action="theme" title="${esc(label)}" aria-label="${esc(label)}">${icon(iconName, 17)}</button>`;
}

export function renderTelemetry() {
  const mount = document.getElementById("telemetry-mount");
  if (!mount) return;
  const res = (state.jobs && state.jobs.resources) || {};
  const ri = ramInfo();
  const cpus = res.cpu_count || "–";
  const avail = res.mem_available_mb != null ? (res.mem_available_mb / 1024).toFixed(1) : "–";
  const total = ri.dockerGb || "–";
  const outFreeMb = (state.setup && (state.setup.output_free_space_mb ?? state.setup.free_space_mb)) || 0;
  const inFreeMb = (state.setup && (state.setup.input_free_space_mb ?? outFreeMb)) || 0;
  const minFreeMb = Math.min(outFreeMb, inFreeMb);
  const ramWarnCls = (ri.dockerStatus === "low" || ri.hostStatus === "low") ? "tele-warn" : "";
  const ramTitle = ri.hostGb
    ? `Host ${ri.hostGb} GB · Docker ${total} GB`
    : t("sidebar.resources");
  const diskTitle = t("ui.disk.space_bar", { in_gb: fmtSizeMb(inFreeMb), out_gb: fmtSizeMb(outFreeMb) });
  setHtml(mount, `
      <span title="${esc(t("sidebar.resources"))}">${icon("cpu", 14)} ${esc(String(cpus))} CPU</span>
      <span class="${ramWarnCls}" title="${esc(ramTitle)}">RAM ${esc(avail)}/${esc(total)} GB</span>
      <span class="${minFreeMb < 1500 ? "tele-warn" : ""}" title="${esc(diskTitle)}">${esc(t("sidebar.disk"))} ${esc(fmtSizeMb(outFreeMb))}</span>
    `);
}

export function setHtml(el, html) {
  if (el._html === html) return;
  el._html = html;
  el.innerHTML = html;
}

export function renderJobsChip() {
  const mount = document.getElementById("jobs-chip-mount");
  if (!mount) return;
  const active = (state.jobs && state.jobs.active) || [];
  const queue = (state.jobs && state.jobs.queue) || [];
  if (!active.length && !queue.length) {
    setHtml(mount, "");
    return;
  }
  const bp = (state.jobs && state.jobs.batch_progress) || {};
  const pct = Math.round(Math.min(100, Math.max(0, Number(bp.overall_pct) || 0)));
  const label = queue.length
    ? t("topbar.jobs_active_queued", { n: active.length, q: queue.length, pct })
    : t("topbar.jobs_active", { n: active.length, pct });
  setHtml(mount, `
      <a href="#/activity/live" class="jobs-chip">
        <span class="pulse-dot" aria-hidden="true"></span>
        <span>${esc(label)}</span>
        <span class="chip-bar"><span style="width:${pct}%"></span></span>
      </a>
    `);
}

export function renderPage() {
  const mount = document.getElementById("page-mount");
  if (!mount) return;
  const activeId = document.activeElement && document.activeElement.id;
  const view = state.route.view;
  let html = "";
  if (view === "setup") html = renderSetup();
  else if (view === "run") html = renderRun();
  else if (view === "activity") html = renderActivity();
  else if (view === "results") html = renderResults();
  else if (view === "guide") html = renderGuide();
  else if (view === "faq") html = renderFaq();
  else if (view === "settings") html = renderSettings();
  else html = renderOverview();
  mount.innerHTML = `<div class="page-inner page-${view}">${html}</div>`;
  if (view === "run") {
    const stepper = mount.querySelector(".stepper");
    const cur = stepper && stepper.querySelector("li.current");
    if (cur && stepper.scrollWidth > stepper.clientWidth) stepper.scrollLeft += cur.getBoundingClientRect().left - stepper.getBoundingClientRect().left - 16;
  }
      if (view === "activity" && state.route.tab === "live") {
    restoreLogs();
    const lm = document.getElementById("live-mount");
    if (lm) lm.dataset.sig = liveSignature();
  }
  if (activeId) {
    const el = document.getElementById(activeId);
    if (el && el !== document.activeElement) {
      try {
        el.focus({ preventScroll: true });
      } catch (_) {}
    }
  }
}

export function renderLiveRegions() {
  const ovMount = document.getElementById("ov-activity-mount");
  if (ovMount) setHtml(ovMount, renderOverviewActivity());
  const benchBusy = state.benchmarkBusy || jobCounts().total > 0;
  document.querySelectorAll('[data-action="benchmark-run"]').forEach((b) => { b.disabled = benchBusy; });
  const liveMount = document.getElementById("live-mount");
  if (liveMount && liveMount.dataset.sig === liveSignature()) {
    patchLiveContent();
  } else if (liveMount) {
    const scrolls = saveLogScroll();
    const focused = document.activeElement && document.activeElement.id === "live-workers";
    const focusedVal = focused ? document.activeElement.value : null;
    liveMount.innerHTML = renderLiveContent();
    liveMount.dataset.sig = liveSignature();
    restoreLogs(scrolls);
    if (focused) {
      const inp = document.getElementById("live-workers");
      if (inp) {
        inp.value = focusedVal;
        inp.focus();
      }
    }
  }
}

// Structural fingerprint of the live view: when it is unchanged only the
// numbers are patched, so buttons and open logs are never re-created mid-click.
function liveSignature() {
  const jobs = state.jobs || {};
  const ids = (arr) => (arr || []).map((j) => j.run_id).join(",");
  const outcome = state.lastBatchId && state.batchRows.length && !batchStillRunning();
  return [ids(jobs.active), ids(jobs.queue), outcome ? `${state.lastBatchId}:${state.batchRows.length}:${state.batchFailedCount}` : "", jobs.max_workers || 1].join("|");
}

function patchLiveContent() {
  const jobs = state.jobs || {};
  const dyn = document.querySelector("[data-live-dyn]");
  if (dyn) dyn.innerHTML = renderLiveDyn();
  for (const job of jobs.active || []) {
    const el = document.querySelector(`[data-job-dyn="${CSS.escape(job.run_id)}"]`);
    if (el) el.innerHTML = renderJobDyn(job);
  }
}
