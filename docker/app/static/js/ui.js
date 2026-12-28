// Toasts, dialogs and small HTML pieces used by several views.

import { esc, inlineMd, t } from "./i18n.js";
import { icon } from "./icons.js";
import { state } from "./store.js";
import { renderModal } from "./views/modals.js";

let pendingConfirm = null;

export function toast(kind, text) {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const el = document.createElement("div");
  el.className = `toast toast-${kind}`;
  el.setAttribute("role", kind === "err" ? "alert" : "status");
  el.innerHTML = `
      <span class="toast-ico">${icon(kind === "ok" ? "check" : kind === "info" ? "globe" : "alert", 16)}</span>
      <div class="toast-text">${inlineMd(esc(text))}</div>
      <button type="button" class="icon-btn toast-close" aria-label="${esc(t("preflight.dismiss"))}">${icon("x", 14)}</button>
    `;
  const close = () => {
    el.classList.add("leaving");
    setTimeout(() => el.remove(), 200);
  };
  el.querySelector(".toast-close").addEventListener("click", close);
  root.appendChild(el);
  // Error messages say what to do too: leave time to read them.
  setTimeout(close, kind === "err" ? Math.max(9000, String(text).length * 80) : 5500);
}

export function confirmDialog({ title, body, confirm, danger = false }) {
  return new Promise((resolve) => {
    if (pendingConfirm) pendingConfirm(false);
    pendingConfirm = resolve;
    state.modal = { kind: "confirm", title, body, confirm, danger };
    renderModal();
  });
}

export function closeModal(result = false) {
  if (state.modal && state.modal.kind === "confirm" && pendingConfirm) {
    const fn = pendingConfirm;
    pendingConfirm = null;
    fn(result);
  }
  if (state.modal && state.modal.kind === "shutdown" && state.shutdownBusy) return;
  state.modal = null;
  renderModal();
}

export function badge(text, kind = "") {
  return `<span class="badge${kind ? ` badge-${kind}` : ""}">${esc(text)}</span>`;
}

export function callout(kind, html, extraClass = "") {
  const ico = kind === "ok" ? "check" : kind === "info" ? "globe" : "alert";
  return `<div class="callout callout-${kind} ${extraClass}"><span class="callout-ico">${icon(ico, 16)}</span><div class="callout-body">${html}</div></div>`;
}

export function sectionHead(iconName, title, sub, right = "") {
  return `
      <div class="card-head">
        <div class="card-head-main">
          ${iconName ? `<span class="card-ico">${icon(iconName, 18)}</span>` : ""}
          <div>
            <h3>${esc(title)}</h3>
            ${sub ? `<div class="card-sub">${sub}</div>` : ""}
          </div>
        </div>
        ${right ? `<div class="card-head-right">${right}</div>` : ""}
      </div>
    `;
}

export function progressBar(pct, indeterminate = false) {
  const v = Math.min(100, Math.max(0, Number(pct) || 0));
  return `<div class="progress${indeterminate ? " indeterminate" : ""}" role="progressbar" aria-valuemin="0" aria-valuemax="100"${indeterminate ? "" : ` aria-valuenow="${Math.round(v)}"`}><span style="${indeterminate ? "" : `width:${v}%`}"></span></div>`;
}

export function emptyState(iconName, title, body, action = "") {
  return `
      <div class="empty">
        <div class="empty-ico">${icon(iconName, 26)}</div>
        <h4>${esc(title)}</h4>
        ${body ? `<div class="empty-body">${body}</div>` : ""}
        ${action}
      </div>
    `;
}
