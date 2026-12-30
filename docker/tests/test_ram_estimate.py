"""The memory estimate exists twice: in the browser (live, while the form is
edited) and on the server (preflight). Both are checked against the same cases
in ram_cases.json, so they cannot drift apart; the browser half is
docker/tests/js/estimate.test.mjs.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import polymer_job

CASES = json.loads((Path(__file__).parent / "ram_cases.json").read_text()) if (
    Path(__file__).parent / "ram_cases.json"
).is_file() else []


def server_estimate_mb(case: dict) -> int:
    cfg = {
        "input": "/nowhere/" + case["scene"],
        "sensor": case["sensor"],
        "api": case["api"],
        "resolution": case.get("resolution", "60"),
        "landmask": case.get("landmask", "mask"),
        "gsw_agg": case.get("gsw_agg", 1),
        "cloudmask_enabled": case.get("cloudmask", True),
        "external_mask_path": case.get("external_mask", ""),
        "export_envi": case.get("envi", False),
        "l1_kwargs": case.get("crop", {}),
        "polymer_kwargs": {"multiprocessing": case["mp"]},
        "v5_kwargs": {},
    }
    if "uncertainties" in case:
        cfg["polymer_kwargs"]["uncertainties"] = case["uncertainties"]
    if "dataset_preset" in case:
        cfg["polymer_kwargs"]["v4_dataset_preset"] = case["dataset_preset"]
    for key in ("outputs", "chunks"):
        if key in case:
            cfg["v5_kwargs"][key] = case[key]
    return int(polymer_job.estimate_batch_ram_mb(
        [dict(cfg) for _ in range(case.get("scenes", 1))],
        max_workers=case.get("workers", 1),
        balance_cores=case.get("balance", True),
        max_cores=case.get("cores", 8),
    )["estimated_mb"])


@pytest.mark.parametrize("case", CASES, ids=[c["title"] for c in CASES])
def test_server_estimate(case):
    assert server_estimate_mb(case) == case["expected_mb"]


def test_cases_are_present():
    assert len(CASES) >= 15


@pytest.mark.parametrize("case", [c for c in CASES if "measured_mb" in c], ids=lambda c: c["title"])
def test_estimate_is_close_to_the_measured_peak(case):
    """`measured_mb`: peak of the real job (2026-12-30); the estimate adds 140 MiB for the server."""
    job = case["expected_mb"] - 140
    assert 0.97 * case["measured_mb"] <= job <= 1.25 * case["measured_mb"]
