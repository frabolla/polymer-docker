// Hash routing and theme.

import { STEPS, VIEWS } from "./constants.js";
import { loadOutputVars, refreshStorage } from "./data.js";
import { renderNav, renderPage, renderTopbar } from "./shell.js";
import { state } from "./store.js";
import { autoPreflight } from "./views/wizard-review.js";

export function parseHash() {
  const h = (location.hash || "").replace(/^#\/?/, "");
  const [view, sub] = h.split("/");
  const r = { ...state.route };
  r.view = VIEWS.includes(view) ? view : "overview";
  if (r.view === "run" && STEPS.includes(sub)) r.step = sub;
  if (r.view === "activity" && (sub === "live" || sub === "history")) r.tab = sub;
  return r;
}

export function go(view, sub) {
  const hash = sub ? `#/${view}/${sub}` : `#/${view}`;
  if (location.hash === hash) onRoute();
  else location.hash = hash;
}

export function onRoute() {
  const prev = state.route;
  state.route = parseHash();
  state.navOpen = false;
  if (!state.setup || !state.setup.licence_accepted) return;
  renderNav();
  renderTopbar();
  renderPage();
  if (prev.view !== state.route.view || prev.step !== state.route.step || prev.tab !== state.route.tab) {
    window.scrollTo({ top: 0 });
  }
  if (state.route.view === "run" && state.route.step === "review") autoPreflight();
  if (state.route.view === "results" && state.selectedOutput && !state.outputVars.length) loadOutputVars(state.selectedOutput);
  if (state.route.view === "setup" && !state.storage) refreshStorage();
}

export function applyTheme() {
  const th = ["light", "dark"].includes(state.theme) ? state.theme : "auto";
  document.documentElement.dataset.theme = th;
}
