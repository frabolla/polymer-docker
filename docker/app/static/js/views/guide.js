// Guide and FAQ pages.

import { esc, md, t } from "../i18n.js";
import { isSensorValidated, v5OnlySet } from "../schema.js";
import { state } from "../store.js";
import { badge, sectionHead } from "../ui.js";

export function renderGuide() {
  const steps = ["setup", "scenes", "essentials", "masks", "tuning", "review", "activity", "results", "settings"];
  return `
      <section class="card">
        ${sectionHead("guide", t("ui.guide.flow_title"), esc(t("ui.guide.flow_sub")))}
        <ol class="guide-steps">
          ${steps.map((s) => `<li><strong>${esc(t(`ui.guide.${s}_title`))}</strong><span>${esc(t(`ui.guide.${s}_body`))}</span></li>`).join("")}
        </ol>
      </section>
      <section class="card md">${md(t("guide.intro"))}</section>
      <section class="card">
        <h3>${esc(t("guide.first_header"))}</h3>
        <div class="md">${md(t("guide.first_body"))}</div>
      </section>
      <section class="card">
        <h3>${esc(t("guide.update_header"))}</h3>
        <div class="md">${md(t("guide.update_body"))}</div>
      </section>
      <section class="card">
        <h3>${esc(t("ui.guide.sensors_header"))}</h3>
        <p class="muted small" style="margin-bottom:10px">${esc(t("ui.guide.sensors_intro"))}</p>
        <div class="table-wrap">
          <table class="table table-compact">
            <thead><tr>
              <th>${esc(t("ui.guide.sensors_col_sensor"))}</th>
              <th>${esc(t("ui.guide.sensors_col_api"))}</th>
              <th>${esc(t("ui.guide.sensors_col_status"))}</th>
            </tr></thead>
            <tbody>
              ${((state.schema && state.schema.SENSORS) || []).filter((s) => s !== "auto").map((s) => {
              const v5Only = v5OnlySet().has(s);
              const v5Sup = new Set((state.schema && state.schema.V5_SUPPORTED_SENSORS) || []).has(s);
              const apiStr = v5Only ? "v5" : (v5Sup ? "v4 / v5" : "v4");
              const stBadge = isSensorValidated(s)
                ? badge(t("ui.guide.sensors_status_ok"), "ok")
                : badge(t("ui.guide.sensors_status_untested"), "muted");
              return `<tr><td class="mono">${esc(s)}</td><td>${esc(apiStr)}</td><td>${stBadge}</td></tr>`;
            }).join("")}
            </tbody>
          </table>
        </div>
      </section>
      <section class="card">
        <h3>${esc(t("guide.about_header"))}</h3>
        <div class="md">${md(t("guide.about_body"))}</div>
        <div class="md muted small">${md(t("app.fork_note"))}</div>
        <div class="md muted small">${md(t("app.author"))}</div>
      </section>
    `;
}

export function renderFaq() {
  const entries = ["v4_v5"];
  return entries.map((id) => `
      <section class="card">
        <h3>${esc(t(`ui.faq.${id}_q`))}</h3>
        <div class="md">${md(t(`ui.faq.${id}_a`))}</div>
      </section>
    `).join("");
}
