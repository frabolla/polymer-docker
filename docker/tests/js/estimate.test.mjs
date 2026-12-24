// Browser half of docker/tests/test_ram_estimate.py. Run: node --test docker/tests/js/*.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { estimateRunResources } from "../../app/static/js/estimate.js";
import { defaultForm, state } from "../../app/static/js/store.js";

const cases = JSON.parse(readFileSync(new URL("../ram_cases.json", import.meta.url), "utf8"));

function browserEstimateMb(c) {
  const scenes = Array.from({ length: c.scenes || 1 }, (_, i) => `${i}_${c.scene}`);
  state.schema = {};
  state.resourceSettings = { max_cores: c.cores || 8, hw_cpus: c.cores || 8 };
  state.inputs = { products: scenes.map((name) => ({ name, detected_sensor: c.sensor, size_mb: 100 })) };
  const paramValues = { multiprocessing: c.mp, ...(c.crop || {}) };
  if ("uncertainties" in c) paramValues.uncertainties = c.uncertainties;
  if ("dataset_preset" in c) paramValues.v4_dataset_preset = c.dataset_preset;
  if ("outputs" in c) paramValues.outputs = c.outputs;
  if ("chunks" in c) paramValues.chunks = JSON.stringify(c.chunks);
  state.f = {
    ...defaultForm(),
    selectedProducts: scenes,
    sensor: c.sensor,
    api: c.api,
    execMode: (c.workers || 1) > 1 ? "parallel" : "serial",
    maxWorkers: c.workers || 1,
    balanceCores: c.balance !== false,
    resolution: c.resolution || "60",
    landmask: c.landmask || "mask",
    gswAgg: c.gsw_agg || 1,
    cloudmaskEnabled: c.cloudmask !== false,
    externalMaskPath: c.external_mask || "",
    exportEnvi: Boolean(c.envi),
    paramValues,
  };
  return estimateRunResources().estMb;
}

for (const c of cases) {
  // 1 MiB apart at most: the server rounds each job, the browser the total.
  test(c.title, () => assert.ok(Math.abs(browserEstimateMb(c) - c.expected_mb) <= 1, `${browserEstimateMb(c)} vs ${c.expected_mb}`));
}
