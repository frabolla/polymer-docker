"""The preset values the form shows must be those of polymer/params.py.

polymer/params.py is read with ast: importing Polymer needs the Docker image.
"""
from __future__ import annotations

import ast
from pathlib import Path

import params_schema

PARAMS_PY = Path(__file__).resolve().parents[2] / "polymer" / "params.py"


def _upstream_presets() -> dict:
    tree = ast.parse(PARAMS_PY.read_text(encoding="utf-8"))
    wanted = [
        node for node in tree.body
        if isinstance(node, ast.Assign)
        and getattr(node.targets[0], "id", "").startswith(("params_v3_5", "params_minabs2"))
    ]
    namespace: dict = {}
    exec(compile(ast.Module(body=wanted, type_ignores=[]), str(PARAMS_PY), "exec"), namespace)
    return namespace


def test_preset_values_match_polymer():
    upstream = _upstream_presets()
    assert set(params_schema.PRESET_VALUES) == set(params_schema.PRESETS) - {"none"}
    for name, values in params_schema.PRESET_VALUES.items():
        expected = dict(upstream[f"params_{name}"])
        expected.pop("initial_points", None)  # not a form field
        assert values == expected, name
