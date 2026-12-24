// Licence gate and shutdown screen.

import { esc, md, t } from "../i18n.js";
import { LOGO, icon, langSwitch } from "../icons.js";
import { state } from "../store.js";
import { callout } from "../ui.js";

export function renderLicenceGate() {
  return `
      <div class="gate">
        <div class="gate-head">
          <div class="gate-brand">${LOGO}<div><div class="nav-title">Polymer</div><div class="nav-sub">${esc(t("app.caption"))}</div></div></div>
          ${langSwitch()}
        </div>
        <div class="card gate-card">
          <h2>${esc(t("licence.title"))}</h2>
          ${callout("warn", md(t("licence.warning")))}
          <div class="gate-steps">${md(t("ui.licence.steps"))}</div>
          <pre class="licence-box">${esc(state.licenceText)}</pre>
          <label class="check">
            <input type="checkbox" id="licence-agree" data-ui="licence"${state.licenceChecked ? " checked" : ""}>
            <span>${esc(t("licence.checkbox"))}</span>
          </label>
          <div class="gate-actions">
            <span></span>
            <button type="button" class="btn btn-primary btn-lg" id="licence-continue" data-action="licence-accept"${state.licenceChecked ? "" : " disabled"}>${esc(t("licence.continue"))}</button>
          </div>
        </div>
        <div class="gate-foot">${md(t("app.footer"))}</div>
      </div>
    `;
}

export function renderShutdownScreen() {
  const descKey = state.shutdownQuitDesktop ? "shutdown.done_desc_desktop" : "shutdown.done_desc";
  return `
      <div class="gate">
        <div class="card gate-card shutdown-card">
          <div class="shutdown-ico">${icon("power", 30)}</div>
          <h2>${esc(t("shutdown.done_title"))}</h2>
          <p>${esc(t(descKey))}</p>
          ${state.shutdownTabBlocked ? callout("info", esc(t("shutdown.close_tab_blocked"))) : ""}
          <button type="button" class="btn btn-primary" data-action="close-tab">${esc(t("shutdown.close_tab"))}</button>
        </div>
      </div>
    `;
}
