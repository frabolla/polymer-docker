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


def _frontend_source() -> str:
    """app.js and every module under static/js/."""
    static = APP / "static"
    modules = sorted(static.glob("js/**/*.js"))
    assert modules
    return "\n".join(f.read_text(encoding="utf-8") for f in [static / "app.js", *modules])


def test_frontend_only_uses_defined_keys():
    keys = set(i18n._STRINGS)
    src = _frontend_source()
    static = set(re.findall(r"""(?<![\w.$])t\(\s*["']([a-zA-Z0-9_.]+)["']""", src))
    assert not (static - keys), f"undefined i18n keys in the web interface: {sorted(static - keys)}"
    # Keys built dynamically from a template literal in beta/app.js.
    dynamic = (
        [f"ui.step.{s}" for s in ("scenes", "essentials", "masks", "tuning", "review")]
        + [f"ui.step.{s}_hint" for s in ("scenes", "essentials", "masks", "tuning", "review")]
        + [f"ui.guide.{s}_{k}" for s in ("setup", "scenes", "essentials", "masks", "tuning", "review", "activity", "results") for k in ("title", "body")]
        + [f"ui.faq.{x}_{k}" for x in ("v4_v5",) for k in ("q", "a")]
        + [f"ui.mask.land_{m}" for m in params_schema.LANDMASK_MODES]
        + [f"ui.ess.anc_{a}" for a in params_schema.ANCILLARY_SOURCES if a not in ("NASA", "ERA5")]
        + [f"ui.theme.{x}" for x in ("auto", "light", "dark")]
        + [f"ui.settings.theme_{x}" for x in ("auto", "light", "dark")]
        + [f"ui.settings.theme_{x}_desc" for x in ("auto", "light", "dark")]
    )
    missing = [k for k in dynamic if k not in keys]
    assert not missing, f"missing dynamic ui keys: {missing}"


def test_select_option_keys_defined():
    keys = set(i18n._STRINGS)
    option_groups = [
        ("ancillary.", params_schema.ANCILLARY_SOURCES),
        ("atm_model.", params_schema.ATM_MODELS),
        ("metrics.", params_schema.METRICS_OPTIONS),
        ("absorption.", params_schema.ABSORPTION_OPTIONS),
        ("bbopt.", params_schema.BBOPT_OPTIONS),
        ("rod_version.", params_schema.ROD_VERSION_OPTIONS),
        ("split_bands.", params_schema.SPLIT_BANDS_OPTIONS),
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


def test_one_language_is_kept_for_a_whole_rendering():
    import i18n

    before = i18n.get_lang()
    try:
        i18n.set_lang("en")

        @i18n.one_language
        def render():
            i18n.set_lang("it")  # changed by another request meanwhile
            return i18n.get_lang()

        assert render() == "en"
        assert i18n.get_lang() == "it"
    finally:
        i18n.set_lang(before)


def test_keys_built_from_lists_in_the_code_are_defined():
    """history.col.*, the v4 fallback reasons and the benchmark notes are built at run time."""
    keys = set(i18n._STRINGS)
    src = _frontend_source()
    cols = re.findall(r'"(\w+)"', re.search(r"const cols = \[(.*?)\];", src).group(1))
    body = src[src.index("function v4OnlyReason"):src.index("function hasV4OnlyOption")]
    reasons = set(re.findall(r'return "(\w+)";', body))
    notes = re.findall(r'"code": "(\w+)"', (APP / "benchmark.py").read_text())
    assert cols and reasons and notes
    wanted = (
        [f"history.col.{c}" for c in cols]
        + [f"process.v4_reason.{r}" for r in reasons]
        + [f"ui.bench.note_{n}" for n in notes]
    )
    missing = [k for k in wanted if k not in keys]
    assert not missing, f"missing dynamic keys: {missing}"
