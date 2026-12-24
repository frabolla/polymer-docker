/*
 * Polymer Web GUI — single-page client for the FastAPI backend (server.py).
 *
 * A guided, workflow-first interface served at "/".
 *
 * Logical flow:  Overview → Setup (once) → New correction (5-step wizard)
 *                → Activity (live queue + history) → Results (quicklook & export)
 *
 * Every user-facing string goes through t() (keys defined in docker/app/i18n.py).
 *
 * Entry point: global listeners and boot. The rest is in js/.
 */

import { ACTIONS, uploadMasks } from "./js/actions.js";
import { BOOT_RELOAD_LABEL } from "./js/constants.js";
import { connectSSE, loadAll, loadOutputVars, refreshStorage, refreshUpdateStatus } from "./js/data.js";
import { onFieldEvent, onToggle } from "./js/fields.js";
import { esc } from "./js/i18n.js";
import { applyTheme, onRoute, parseHash } from "./js/router.js";
import { renderAll, renderPage } from "./js/shell.js";
import { state } from "./js/store.js";
import { callout, closeModal } from "./js/ui.js";
import { autoPreflight } from "./js/views/wizard-review.js";

function onClick(ev) {
  const el = ev.target.closest("[data-action]");
  if (!el) {
    // Close the mobile nav when following a nav link.
    if (ev.target.closest(".nav a") && state.navOpen) ACTIONS["nav-close"]();
    return;
  }
  const fn = ACTIONS[el.dataset.action];
  if (!fn) return;
  if (el.tagName === "BUTTON" && el.disabled) return;
  fn(el, ev);
}

function onFileChange(ev) {
  const el = ev.target;
  if (el.id === "upload-input") {
    state.uploadFiles = [...(el.files || [])];
    renderPage();
    return true;
  }
  if (el.id === "mask-input") {
    const files = [...(el.files || [])];
    el.value = "";
    uploadMasks(files);
    return true;
  }
  return false;
}

function onKey(ev) {
  if (ev.key === "Escape" && state.modal) {
    ev.preventDefault();
    closeModal(false);
  } else if (ev.key === "Escape" && state.navOpen) {
    ACTIONS["nav-close"]();
  } else if ((ev.key === "Enter" || ev.key === " ") && ev.target && ev.target.id === "dropzone") {
    ev.preventDefault();
    const inp = document.getElementById("upload-input");
    if (inp) inp.click();
  }
}

function onDrag(ev) {
  const hasFiles = ev.dataTransfer && [...(ev.dataTransfer.types || [])].includes("Files");
  const dz = ev.target.closest && ev.target.closest("#dropzone");
  if (!dz) {
    // A file dropped outside the dropzone must not navigate away from the app.
    if (hasFiles && (ev.type === "dragover" || ev.type === "drop")) ev.preventDefault();
    return;
  }
  ev.preventDefault();
  if (ev.type === "dragover") dz.classList.add("dragover");
  else if (ev.type === "dragleave") dz.classList.remove("dragover");
  else if (ev.type === "drop") {
    dz.classList.remove("dragover");
    if (ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files.length) {
      state.uploadFiles = [...ev.dataTransfer.files];
      renderPage();
    }
  }
}

document.addEventListener("click", onClick);
document.addEventListener("input", onFieldEvent);
document.addEventListener("change", (ev) => {
  if (ev.target && ev.target.type === "file") {
    onFileChange(ev);
    return;
  }
  onFieldEvent(ev);
});
document.addEventListener("toggle", onToggle, true);
document.addEventListener("keydown", onKey);
window.addEventListener("pagehide", () => {
  if (state.sse) state.sse.close();
  state.sse = null;
});
window.addEventListener("pageshow", (ev) => {
  if (ev.persisted) connectSSE();
});
["dragover", "dragleave", "drop"].forEach((evt) => document.addEventListener(evt, onDrag));
window.addEventListener("hashchange", onRoute);

window.addEventListener("DOMContentLoaded", async () => {
  applyTheme();
  try {
    await loadAll();
  } catch (err) {
    document.getElementById("app-root").innerHTML = `<div class="gate"><div class="card gate-card">${callout("err", esc(err.message))}<a class="btn btn-ghost" href="/">${esc(BOOT_RELOAD_LABEL[(navigator.language || "en").slice(0, 2)] || BOOT_RELOAD_LABEL.en)}</a></div></div>`;
    return;
  }
  state.route = parseHash();
  renderAll();
  connectSSE();
  if (state.setup.licence_accepted) {
    refreshUpdateStatus(false, false);
    if (state.route.view === "run" && state.route.step === "review") autoPreflight();
    if (state.route.view === "results" && state.selectedOutput) loadOutputVars(state.selectedOutput);
    if (state.route.view === "setup") refreshStorage();
  }
});
