"""Every user-facing string is translated consistently in both languages."""
import re
from pathlib import Path

import i18n
import params_schema

APP = Path(__file__).resolve().parents[1] / "app"


def test_every_key_has_both_languages():
    missing = [k for k, v in i18n._STRINGS.items() if "en" not in v or "it" not in v]
    assert not missing, f"keys missing a language: {missing}"


def test_placeholders_match_between_languages():
    bad = []
    for k, v in i18n._STRINGS.items():
        en = set(re.findall(r"{(\w+)", v["en"]))
        it = set(re.findall(r"{(\w+)", v["it"]))
        if en != it:
            bad.append((k, en, it))
    assert not bad, f"placeholder mismatch: {bad}"


def test_no_empty_translations():
    empty = [k for k, v in i18n._STRINGS.items() if not v["en"].strip() or not v["it"].strip()]
    assert not empty


def test_get_bundle_returns_all_keys():
    for lang in i18n.LANGUAGES:
        bundle = i18n.get_bundle(lang)
        assert set(bundle) == set(i18n._STRINGS)
        assert all(isinstance(v, str) and v.strip() for v in bundle.values())


def test_param_schema_keys_defined():
    keys = set(i18n._STRINGS)
    missing = []
    for group in params_schema.PARAM_GROUPS:
        gkey = f"group.{group['id']}"
        if gkey not in keys:
            missing.append(gkey)
        for param in group["params"]:
            name = param["name"]
            for suffix in ("label", "help"):
                pkey = f"param.{name}.{suffix}"
                if pkey not in keys:
                    missing.append(pkey)
    assert not missing, f"missing schema translation keys: {missing}"


def test_frontend_only_uses_defined_keys():
    keys = set(i18n._STRINGS)
    app_js = APP / "static" / "app.js"
    assert app_js.is_file()
    src = app_js.read_text()
    static = set(re.findall(r"""(?<![\w.$])t\(\s*["']([a-zA-Z0-9_.]+)["']""", src))
    assert not (static - keys), f"undefined i18n keys in app.js: {sorted(static - keys)}"


def test_beta_frontend_only_uses_defined_keys():
    keys = set(i18n._STRINGS)
    app_js = APP / "static" / "beta" / "app.js"
    assert app_js.is_file()
    src = app_js.read_text()
    static = set(re.findall(r"""(?<![\w.$])t\(\s*["']([a-zA-Z0-9_.]+)["']""", src))
    assert static, "no t() calls found in beta app.js"
    assert not (static - keys), f"undefined i18n keys in beta/app.js: {sorted(static - keys)}"
    # Keys built dynamically from a template literal in beta/app.js.
    dynamic = (
        [f"beta.step.{s}" for s in ("scenes", "essentials", "masks", "tuning", "review")]
        + [f"beta.step.{s}_hint" for s in ("scenes", "essentials", "masks", "tuning", "review")]
        + [f"beta.guide.{s}_{k}" for s in ("setup", "scenes", "essentials", "masks", "tuning", "review", "activity", "results") for k in ("title", "body")]
        + [f"beta.mask.land_{m}" for m in params_schema.LANDMASK_MODES]
        + [f"beta.ess.anc_{a}" for a in params_schema.ANCILLARY_SOURCES if a not in ("NASA", "ERA5")]
        + [f"beta.theme.{x}" for x in ("auto", "light", "dark")]
    )
    missing = [k for k in dynamic if k not in keys]
    assert not missing, f"missing dynamic beta keys: {missing}"


def test_select_option_keys_defined():
    keys = set(i18n._STRINGS)
    option_groups = [
        ("ancillary.", params_schema.ANCILLARY_SOURCES),
        ("atm_model.", params_schema.ATM_MODELS),
        ("metrics.", params_schema.METRICS_OPTIONS),
        ("absorption.", params_schema.ABSORPTION_OPTIONS),
        ("bbopt.", params_schema.BBOPT_OPTIONS),
        ("v4_datasets.", params_schema.V4_DATASET_PRESETS),
    ]
    missing = [
        f"{prefix}{opt}"
        for prefix, opts in option_groups
        for opt in opts
        if f"{prefix}{opt}" not in keys
    ]
    assert not missing, f"missing select option translation keys: {missing}"


def test_translate_formats_and_falls_back():
    i18n.set_lang("it")
    assert i18n.t("sidebar.version", v="9") == "Versione 9"
    i18n.set_lang("en")
    assert i18n.t("sidebar.version", v="9") == "Version 9"
    assert i18n.t("does.not.exist") == "does.not.exist"
