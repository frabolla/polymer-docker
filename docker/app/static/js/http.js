// Calls to the backend and the clipboard.

import { detailText, serverDetail } from "./format.js";
import { t } from "./i18n.js";

export async function api(url, opts = {}) {
  let res;
  try {
    res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
      ...opts,
    });
  } catch (cause) {
    // The browser only says "Failed to fetch": explain what that means here.
    if (cause && cause.name === "AbortError") throw cause;
    const err = new Error(t("ui.err.network"), { cause });
    err.detail = err.message;
    throw err;
  }
  let data = null;
  try {
    data = await res.json();
  } catch (_) {
    data = null;
  }
  if (!res.ok) {
    const detail = detailText(data && data.detail);
    const err = new Error(detail || t("err.api.http", { status: res.status }));
    err.status = res.status;
    err.detail = detail;
    throw err;
  }
  return data;
}

// Async Clipboard API first; execCommand fallback for non-secure contexts / denied permission.
export async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (_) {}
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const done = document.execCommand("copy");
    ta.remove();
    return done;
  } catch (_) {
    return false;
  }
}

export function errText(err) {
  return serverDetail((err && (err.detail || err.message)) || String(err));
}
