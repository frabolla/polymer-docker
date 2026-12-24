// Dialog windows.

import { fmtWhen, landmaskLabel } from "../format.js";
import { api, errText } from "../http.js";
import { esc, md, t } from "../i18n.js";
import { icon } from "../icons.js";
import { jobCounts } from "../shell.js";
import { state } from "../store.js";
import { callout } from "../ui.js";

export function renderModal() {
  const mount = document.getElementById("modal-root");
  if (!mount) return;
  const m = state.modal;
  const appRoot = document.getElementById("app-root");
  if (!m) {
    mount.innerHTML = "";
    document.body.classList.remove("modal-open");
    if (appRoot) appRoot.inert = false;
    // Give the keyboard focus back to what opened the dialog.
    const back = state.modalReturnFocus;
    state.modalReturnFocus = null;
    if (back) {
      const el = back.el.isConnected ? back.el : back.selector && document.querySelector(back.selector);
      if (el) el.focus({ preventScroll: true });
    }
    return;
  }
  if (!state.modalReturnFocus) {
    const from = document.activeElement;
    if (from && from !== document.body) {
      // If the page is rebuilt meanwhile, find the same control by its id or data attributes.
      const selector = from.id ? `#${CSS.escape(from.id)}`
        : from.dataset && from.dataset.action
          ? [...from.attributes].filter((a) => a.name.startsWith("data-")).map((a) => `[${a.name}="${CSS.escape(a.value)}"]`).join("")
          : "";
      state.modalReturnFocus = { el: from, selector };
    }
  }
  document.body.classList.add("modal-open");
  if (appRoot) appRoot.inert = true; // the page behind cannot be reached by keyboard
  let inner = "";
  if (m.kind === "confirm") inner = renderConfirmModal(m);
  else if (m.kind === "shutdown") inner = renderShutdownModal();
  else if (m.kind === "folders") inner = renderFoldersModal();
  else if (m.kind === "profiles") inner = renderProfilesModal();
  else if (m.kind === "job-log") inner = renderJobLogModal(m);
  mount.innerHTML = `
      <div class="modal-backdrop" data-action="modal-backdrop">
        <div class="modal${m.kind === "folders" || m.kind === "profiles" || m.kind === "job-log" ? " modal-wide" : ""}" role="dialog" aria-modal="true" aria-labelledby="modal-title">
          ${inner}
        </div>
      </div>
    `;
  const first = mount.querySelector("[autofocus]") || mount.querySelector("button, input, select");
  if (first) {
    try {
      first.focus({ preventScroll: true });
    } catch (_) {}
  }
}

function modalHead(title) {
  return `<div class="modal-head"><h3 id="modal-title">${esc(title)}</h3><button type="button" class="icon-btn" data-action="modal-close" aria-label="${esc(t("preflight.dismiss"))}">${icon("x", 18)}</button></div>`;
}

function renderConfirmModal(m) {
  return `
      ${modalHead(m.title)}
      <div class="modal-body md">${m.body || ""}</div>
      <div class="modal-actions">
        <button type="button" class="btn btn-ghost" data-action="modal-close">${esc(t("shutdown.cancel"))}</button>
        <button type="button" class="btn ${m.danger ? "btn-danger" : "btn-primary"}" data-action="confirm-ok" autofocus>${esc(m.confirm || t("licence.continue"))}</button>
      </div>
    `;
}

function renderShutdownModal() {
  const activeJobs = jobCounts().total;
  return `
      ${modalHead(t("shutdown.title"))}
      <div class="modal-body">
        <p>${esc(t("shutdown.desc"))}</p>
        ${activeJobs > 0 ? callout("warn", esc(t("shutdown.active_jobs_warn", { n: activeJobs }))) : ""}
        ${state.shutdownError ? callout("err", esc(state.shutdownError)) : ""}
        <label class="tile-check">
          <input type="checkbox" data-ui="shutdown-desktop"${state.shutdownQuitDesktop ? " checked" : ""}${state.shutdownBusy ? " disabled" : ""}>
          <span><strong>${esc(t("shutdown.ask_docker_desktop"))}</strong><br><span class="muted small">${esc(t("shutdown.ask_docker_desktop_hint"))}</span></span>
        </label>
        <label class="tile-check">
          <input type="checkbox" data-ui="shutdown-close-tab"${state.shutdownCloseTab ? " checked" : ""}${state.shutdownBusy ? " disabled" : ""}>
          <span><strong>${esc(t("shutdown.ask_close_tab"))}</strong><br><span class="muted small">${esc(t("shutdown.ask_close_tab_hint"))}</span></span>
        </label>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-ghost" data-action="modal-close"${state.shutdownBusy ? " disabled" : ""}>${esc(t("shutdown.cancel"))}</button>
        <button type="button" class="btn btn-danger" data-action="shutdown-confirm"${state.shutdownBusy ? " disabled" : ""}>${icon("power", 15)} ${esc(state.shutdownBusy ? t("shutdown.working") : t("shutdown.confirm"))}</button>
      </div>
    `;
}

function renderFoldersModal() {
  const fb = state.folderBrowser;
  const root = state.workdirRoot === "output" ? "output" : "input";
  const display = fb.host_path || fb.container_path || (root === "input" ? "/data/input" : "/data/output");
  return `
      ${modalHead(t("folders.change_title"))}
      <div class="modal-body">
        <div class="md muted small">${md(t("folders.change_hint"))}</div>
        ${callout("info", esc(t("folders.mac_finder_tip")))}
        ${state.modal.error ? callout("err", esc(state.modal.error)) : ""}
        ${["input", "output"].map((r) => `
          <div class="field">
            <label for="wd-${r}">${esc(r === "input" ? t("folders.input") : t("folders.output"))}</label>
            <div class="input-group">
              <input type="text" id="wd-${r}" data-ui="wd" data-key="${r}_dir" value="${esc(state.workdirDraft[`${r}_dir`])}" placeholder="/path/to/${r}">
              <button type="button" class="btn btn-ghost btn-sm" data-action="wd-paste" data-key="${r}_dir">${esc(t("folders.paste"))}</button>
              <button type="button" class="btn btn-sm ${root === r ? "btn-primary" : "btn-ghost"}" data-action="wd-browse" data-root="${r}">${esc(t("folders.browse_sub"))}</button>
            </div>
          </div>`).join("")}
        <div class="browser">
          <div class="browser-head">
            <strong class="small">${esc(t("folders.browse_sub"))} — ${esc(root === "input" ? t("folders.input") : t("folders.output"))}</strong>
            <div class="btn-row">
              ${fb.sub ? `<button type="button" class="btn btn-ghost btn-sm" data-action="wd-up">${icon("left", 14)} ${esc(t("folders.up_dir"))}</button>` : ""}
              <button type="button" class="btn btn-ghost btn-sm" data-action="open-folder" data-kind="${root}" data-sub="${esc(fb.sub || "")}">${icon("external", 14)} ${esc(t("folders.open"))}</button>
              <button type="button" class="btn btn-primary btn-sm" data-action="wd-use"${fb.host_path ? "" : " disabled"}>${esc(t("folders.use_this"))}</button>
            </div>
          </div>
          <code class="browser-path">${esc(display)}</code>
          ${fb.error ? callout("err", esc(fb.error)) : ""}
          <div class="browser-list">
            ${fb.loading ? `<div class="pad muted small">…</div>` : (fb.subdirs.length
            ? fb.subdirs.map((d) => `<button type="button" class="browser-item" data-action="wd-open" data-sub="${esc(d)}">${icon("folder", 15)}<span>${esc(d)}</span>${icon("right", 14)}</button>`).join("")
            : `<div class="pad muted small">${esc(t("folders.no_subfolders"))}</div>`)}
          </div>
          <div class="input-group">
            <input type="text" id="wd-newfolder" maxlength="120" data-ui="newFolderName" value="${esc(state.newFolderName)}" placeholder="${esc(t("folders.new_folder_ph"))}">
            <button type="button" class="btn btn-ghost btn-sm" data-action="wd-create">${esc(t("folders.create_folder"))}</button>
          </div>
        </div>
      </div>
      <div class="modal-actions spread">
        <button type="button" class="btn btn-ghost btn-sm" data-action="wd-reset">${esc(t("folders.reset"))}</button>
        <div class="btn-row">
          <button type="button" class="btn btn-ghost" data-action="modal-close">${esc(t("shutdown.cancel"))}</button>
          <button type="button" class="btn btn-primary" data-action="wd-save">${esc(t("folders.save"))}</button>
        </div>
      </div>
    `;
}

function renderProfilesModal() {
  const profiles = state.profiles || [];
  return `
      ${modalHead(t("profiles.title"))}
      <div class="modal-body">
        <p class="muted small">${esc(t("ui.profiles.hint"))}</p>
        <div class="field">
          <label for="profile-name">${esc(t("profiles.save"))}</label>
          <div class="input-group">
            <input type="text" id="profile-name" data-ui="profileName" value="${esc(state.profileNameDraft)}" placeholder="${esc(t("profiles.name_ph"))}" maxlength="80">
            <button type="button" class="btn btn-primary btn-sm" data-action="profile-save"${state.profileNameDraft.trim() ? "" : " disabled"}>${icon("save", 14)} ${esc(t("profiles.save"))}</button>
          </div>
        </div>
        <div class="profile-list">
          ${profiles.length ? profiles.map((p) => `
            <div class="profile-row">
              <div class="profile-main">
                <strong>${esc(p.name)}</strong>
                <span class="muted small">${esc(p.sensor || "auto")} · ${esc(p.api || "auto")} · ${esc(landmaskLabel(p.landmask || "mask"))} · ${esc(fmtWhen(p.updated_at))}</span>
              </div>
              <button type="button" class="btn btn-primary btn-sm" data-action="profile-load" data-name="${esc(p.name)}">${esc(t("profiles.load"))}</button>
              <button type="button" class="btn btn-ghost btn-sm" data-action="profile-overwrite" data-name="${esc(p.name)}" title="${esc(t("ui.profiles.overwrite"))}">${icon("save", 14)}</button>
              <button type="button" class="icon-btn danger" data-action="profile-delete" data-name="${esc(p.name)}" aria-label="${esc(t("profiles.delete"))}" title="${esc(t("profiles.delete"))}">${icon("trash", 15)}</button>
            </div>`).join("") : `<p class="muted small pad">${esc(t("ui.profiles.empty"))}</p>`}
        </div>
      </div>
    `;
}

function renderJobLogModal(m) {
  const title = m.name ? `${t("run.log_modal_title")} — ${m.name}` : t("run.log_modal_title");
  return `
      ${modalHead(title)}
      <div class="modal-body">
        ${m.error ? callout("err", esc(m.error)) : ""}
        ${m.loading
        ? `<p class="muted small">…</p>`
        : `<pre class="log job-log-modal-pre">${esc(m.log || t("run.log_empty"))}</pre>`}
      </div>
      <div class="modal-actions spread">
        <button type="button" class="btn btn-ghost btn-sm" data-action="job-log-refresh">${icon("refresh", 14)} ${esc(t("process.refresh"))}</button>
        <div class="btn-row">
          <button type="button" class="btn btn-ghost btn-sm" data-action="job-log-copy"${m.log ? "" : " disabled"}>${icon("copy", 14)} ${esc(t("run.log_copy"))}</button>
          <button type="button" class="btn btn-primary" data-action="modal-close">${esc(t("ui.close"))}</button>
        </div>
      </div>
    `;
}

export async function loadJobLogModal(runId, name = "") {
  state.modal = { kind: "job-log", runId, name, log: "", loading: true, error: "" };
  renderModal();
  try {
    const res = await api(`/api/jobs/${encodeURIComponent(runId)}/log?tail=1000`);
    if (!state.modal || state.modal.kind !== "job-log" || state.modal.runId !== runId) return;
    state.modal = { ...state.modal, log: res.log || "", loading: false, error: "" };
    state.jobLogCache[runId] = res.log || "";
  } catch (err) {
    if (!state.modal || state.modal.kind !== "job-log" || state.modal.runId !== runId) return;
    state.modal = { ...state.modal, loading: false, error: errText(err) };
  }
  renderModal();
  const pre = document.querySelector(".job-log-modal-pre");
  if (pre) pre.scrollTop = pre.scrollHeight;
}

export async function loadFolderBrowser(root, sub) {
  const gen = ++state.folderBrowserGen;
  state.folderBrowser = { ...state.folderBrowser, root, sub: sub || "", loading: true, error: "" };
  renderModal();
  try {
    const res = await api(`/api/folders/browse?root=${encodeURIComponent(root)}&sub=${encodeURIComponent(sub || "")}`);
    if (gen !== state.folderBrowserGen) return; // the user has moved on
    state.folderBrowser = {
      root: res.root || root,
      sub: res.sub || "",
      host_path: res.host_path || "",
      container_path: res.container_path || "",
      subdirs: res.subdirs || [],
      loading: false,
      error: "",
    };
  } catch (err) {
    if (gen !== state.folderBrowserGen) return;
    state.folderBrowser = { ...state.folderBrowser, loading: false, error: errText(err) };
  }
  renderModal();
}
