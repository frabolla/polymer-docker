"""Unit and integration tests for .github/scripts/check_upstream.py."""
from __future__ import annotations

import smtplib
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / ".github" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_upstream as cu  # noqa: E402


def test_diff_file_symbols_python_ast():
    old_src = '''
OLD_CONST = 1
SHARED_CONST = 10

def unchanged(x: int) -> int:
    return x + 1

def modified_body(a):
    return a * 2

def sig_changed(a, b=1):
    return a + b

def removed_fn():
    pass

class Processor:
    def run(self, x):
        return x
'''
    new_src = '''
SHARED_CONST = 20
NEW_CONST = "ok"

def unchanged(x: int) -> int:
    return x + 1

def modified_body(a):
    return a * 3

def sig_changed(a, b=2, c=None):
    return a + b

def added_fn(sensor: str) -> bool:
    """Detect whether the new sensor is supported."""
    return sensor == "HAWKEYE"

class Processor:
    def run(self, x):
        return x

    def postprocess(self, arr):
        """Apply cloud edge filter."""
        return arr
'''
    diff = cu.diff_file_symbols("polymer/example.py", old_src, new_src)
    assert diff is not None
    assert diff.parser == "ast"

    added_names = {s.qualname for s in diff.added}
    assert added_names == {"added_fn", "Processor.postprocess"}
    added_fn = next(s for s in diff.added if s.qualname == "added_fn")
    assert "sensor: str" in added_fn.signature
    assert "Detect whether the new sensor is supported." in added_fn.docstring

    assert [s.qualname for s in diff.removed] == ["removed_fn"]
    assert [c["qualname"] for c in diff.signature_changed] == ["sig_changed"]
    assert "b=2" in diff.signature_changed[0]["after"]
    assert [c["qualname"] for c in diff.body_changed] == ["modified_body"]
    assert diff.constants_changed == ["+ NEW_CONST", "- OLD_CONST", "~ SHARED_CONST"]


def test_diff_file_symbols_cython():
    old_pyx = """
cdef class WaterModel:
    cpdef double eval(self, double x):
        return x
"""
    new_pyx = """
cdef class WaterModel:
    cpdef double eval(self, double x, double y):
        return x + y

cdef double new_helper(double z):
    return z * 2.0
"""
    diff = cu.diff_file_symbols("polymer/water.pyx", old_pyx, new_pyx)
    assert diff is not None
    assert diff.parser == "cython"
    assert [s.qualname for s in diff.added] == ["new_helper"]
    assert [c["qualname"] for c in diff.signature_changed] == ["WaterModel.eval"]


def test_extract_hygeos_pins():
    pixi_snippet = """
    - pypi: git+https://github.com/hygeos/core#552e142aced6b7af70f13c32cee747350697011d
    - pypi: git+https://github.com/hygeos/eoread#0892b312656ac28a3b9382db0de08f26f94ea76b
    """
    dockerfile_snippet = """
    "core @ git+https://github.com/hygeos/core@552e142aced6b7af70f13c32cee747350697011d"
    "luts @ git+https://github.com/hygeos/luts@1d6452697e65af60304cf49448a6ce336b498b69"
    """
    assert cu.extract_hygeos_pins(pixi_snippet) == {
        "core": "552e142aced6b7af70f13c32cee747350697011d",
        "eoread": "0892b312656ac28a3b9382db0de08f26f94ea76b",
    }
    assert cu.extract_hygeos_pins(dockerfile_snippet) == {
        "core": "552e142aced6b7af70f13c32cee747350697011d",
        "luts": "1d6452697e65af60304cf49448a6ce336b498b69",
    }
    assert cu._sha_matches("552E142A", "552e142aced6b7af70f13c32cee747350697011d") is True
    assert cu._sha_matches("552e142aced6b7af70f13c32cee747350697011d", "552e142") is True
    assert cu._sha_matches("aaaaaaa", "bbbbbbb") is False


def test_extract_hygeos_pypi_specs_and_lock_versions():
    pyproject_snippet = '''
    dependencies = [
        "hygeos-core[numba]>=2.0.2",
        "eoread>=2.0.0,<3",
        "eotools>=1.0.1,<2",
        "luts",
    ]
    '''
    lock_snippet = """
    - pypi: https://files.pythonhosted.org/packages/xx/eoread-2.0.0-py3-none-any.whl
    - pypi: https://files.pythonhosted.org/packages/xx/eotools-1.0.1-py3-none-any.whl
    - pypi: https://files.pythonhosted.org/packages/xx/hygeos_core-2.0.2-py3-none-any.whl
    - pypi: https://files.pythonhosted.org/packages/xx/luts-1.0.6-py3-none-any.whl
    """
    assert cu.extract_hygeos_pypi_specs(pyproject_snippet) == {
        "hygeos-core": ">=2.0.2",
        "eoread": ">=2.0.0,<3",
        "eotools": ">=1.0.1,<2",
        "luts": "*",
    }
    assert cu.extract_hygeos_pypi_versions(lock_snippet) == {
        "hygeos-core": "2.0.2",
        "eoread": "2.0.0",
        "eotools": "1.0.1",
        "luts": "1.0.6",
    }


def test_exact_dockerfile_pins_are_checked_against_upstream_ranges():
    dockerfile_snippet = '''
        "hygeos-core[numba]==2.0.2" \\
        "eoread==2.0.1" \\
        "eotools==1.0.1" \\
        "luts==1.0.6" \\
    '''
    assert cu.extract_hygeos_pypi_specs(dockerfile_snippet) == {
        "hygeos-core": "==2.0.2",
        "eoread": "==2.0.1",
        "eotools": "==1.0.1",
        "luts": "==1.0.6",
    }
    assert cu._is_exact_pin("==2.0.1")
    assert not cu._is_exact_pin(">=2.0.0,<3")
    assert not cu._is_exact_pin("==2.*")
    assert cu._version_satisfies("1.0.6", "*")
    pytest.importorskip("packaging")
    assert cu._version_satisfies("2.0.1", ">=2.0.0,<3")
    assert not cu._version_satisfies("3.0.0", ">=2.0.0,<3")


def test_markdown_to_basic_html_preserves_snake_case_code_and_escaped_pipes():
    md = (
        "- **Impatto**: `docker/app/params_schema.py`, `docker/app/setup_status.py` — _nota breve_\n"
        "\n"
        "| SHA | Messaggio |\n"
        "| :--- | :--- |\n"
        "| `abc1234` | fix a \\| b in `polymer_job.py` |\n"
    )
    html_out = cu.markdown_to_basic_html(md)
    assert ">docker/app/params_schema.py</code>" in html_out
    assert ">docker/app/setup_status.py</code>" in html_out
    assert "<em>nota breve</em>" in html_out
    assert "<em>" not in html_out.split("setup_status.py")[0]
    assert "fix a | b in" in html_out
    assert html_out.count("<td ") == 2


def test_compute_impact_map():
    changes = [
        cu.FileChange(status="M", path="polymer/params.py"),
        cu.FileChange(status="M", path="pyproject.toml"),
        cu.FileChange(status="A", path="polymer/sensors/enmap.py"),
    ]
    impacts = cu.compute_impact_map(changes)
    targets = {t for item in impacts for t in item["docker_targets"]}
    assert "docker/app/params_schema.py" in targets
    assert "docker/Dockerfile" in targets
    assert "docker/environment.amd64.yml" in targets
    assert "docker/tests/test_synthetic_sensors.py" in targets


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        text=True,
        capture_output=True,
        check=True,
    )
    return proc.stdout.strip()


def test_analyze_repository_end_to_end(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "master")
    _git(repo, "config", "user.name", "Tester")
    _git(repo, "config", "user.email", "tester@example.com")

    (repo / "polymer").mkdir()
    (repo / "docker").mkdir()
    (repo / "VERSION").write_text("0.3.3\n", encoding="utf-8")
    (repo / "polymer" / "params.py").write_text("def init():\n    return 1\n", encoding="utf-8")
    (repo / "pixi.lock").write_text(
        "- pypi: git+https://github.com/hygeos/core#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n",
        encoding="utf-8",
    )
    (repo / "docker" / "Dockerfile").write_text(
        '"core @ git+https://github.com/hygeos/core@aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"\n',
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Base commit")
    _git(repo, "tag", "v4.18")

    # Simulate upstream branch moving ahead
    _git(repo, "checkout", "-b", "upstream-sim")
    (repo / "polymer" / "params.py").write_text(
        "def init(mode='v5'):\n    return 1\n\ndef new_sensor():\n    \"\"\"Add sensor.\"\"\"\n    return True\n",
        encoding="utf-8",
    )
    (repo / "pixi.lock").write_text(
        "- pypi: git+https://github.com/hygeos/core#bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Add new_sensor and bump core")
    _git(repo, "tag", "v4.19")

    # Create remote-tracking ref refs/remotes/upstream/master
    upstream_sha = _git(repo, "rev-parse", "HEAD")
    _git(repo, "update-ref", "refs/remotes/upstream/master", upstream_sha)

    # Switch back to master and add a fork-only commit
    _git(repo, "checkout", "master")
    (repo / "docker" / "gui.py").write_text("print('gui')\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Fork GUI change")

    status = cu.analyze_repository(
        repo_dir=repo,
        upstream_ref="upstream/master",
        target_ref="HEAD",
        do_fetch=False,
        test_result={"status": "passed", "summary": "pytest OK"},
    )
    assert status["ahead_count"] == 1
    assert status["fork_version"] == "0.3.3"
    assert status["latest_upstream_tag"] == "v4.19"
    assert "v4.19" in status["tags_since_base"]
    assert len(status["hygeos_pin_diffs"]) == 1
    assert status["hygeos_pin_diffs"][0]["repo"] == "hygeos/core"
    assert status["symbol_diffs"][0]["added"][0]["qualname"] == "new_sensor"
    assert status["symbol_diffs"][0]["signature_changed"][0]["qualname"] == "init"

    report = cu.render_markdown_report(status)
    assert "Report Upstream Polymer" in report
    assert "new_sensor" in report
    assert "hygeos/core" in report
    assert "docker/app/params_schema.py" in report
    assert "pytest OK" in report

    html_out = cu.markdown_to_basic_html(report)
    assert "<h1" in html_out
    assert "<strong>" in html_out
    assert "new_sensor" in html_out


def test_send_report_email_skips_without_secrets(monkeypatch):
    monkeypatch.delenv("SMTP_USERNAME", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    assert cu.send_report_email("# Report\n", status={"ahead_count": 0}) is False
    with pytest.raises(RuntimeError):
        cu.send_report_email("# Report\n", require_config=True)


def test_send_report_email_sends_with_smtp_ssl(monkeypatch):
    monkeypatch.setenv("SMTP_USERNAME", "bot@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-pass")
    monkeypatch.setenv("REPORT_EMAIL_TO", "user@example.com")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "465")

    mock_server = MagicMock()
    mock_ctx_mgr = MagicMock()
    mock_ctx_mgr.__enter__.return_value = mock_server
    mock_ctx_mgr.__exit__.return_value = False
    mock_smtp_ssl = MagicMock(return_value=mock_ctx_mgr)
    monkeypatch.setattr(smtplib, "SMTP_SSL", mock_smtp_ssl)

    sent = cu.send_report_email(
        "# Test Report\n\n- item 1\n",
        status={"ahead_count": 2, "merge_check": {"status": "clean"}},
    )
    assert sent is True
    mock_smtp_ssl.assert_called_once()
    mock_server.login.assert_called_once_with("bot@example.com", "app-pass")
    mock_server.send_message.assert_called_once()
    msg = mock_server.send_message.call_args[0][0]
    assert msg["To"] == "user@example.com"
    assert "+2 commit" in msg["Subject"]

    # Invalid SMTP_PORT falls back to 465 when optional, or raises RuntimeError when require_config=True.
    monkeypatch.setenv("SMTP_PORT", "not-a-port")
    assert cu.send_report_email("# Test\n", status={"ahead_count": 0}) is True
    with pytest.raises(RuntimeError, match="SMTP_PORT"):
        cu.send_report_email("# Test\n", require_config=True)


def test_analyze_repository_detects_merge_conflicts(tmp_path: Path):
    repo = tmp_path / "repo_conflict"
    repo.mkdir()
    _git(repo, "init", "-b", "master")
    _git(repo, "config", "user.name", "Tester")
    _git(repo, "config", "user.email", "tester@example.com")

    (repo / "polymer").mkdir()
    (repo / "polymer" / "params.py").write_text("VALUE = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Base")

    _git(repo, "checkout", "-b", "upstream-sim")
    (repo / "polymer" / "params.py").write_text("VALUE = 2\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Upstream change")
    _git(repo, "update-ref", "refs/remotes/upstream/master", _git(repo, "rev-parse", "HEAD"))

    _git(repo, "checkout", "master")
    (repo / "polymer" / "params.py").write_text("VALUE = 99\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Local patch")

    status = cu.analyze_repository(
        repo_dir=repo,
        upstream_ref="upstream/master",
        target_ref="HEAD",
        do_fetch=False,
    )
    assert status["ahead_count"] == 1
    assert status["merge_check"]["status"] == "conflicts"
    assert "polymer/params.py" in status["merge_check"]["conflicting_files"]
    assert "polymer/params.py" in status["overlapping_patches"]


def test_upstream_check_workflow_isolates_untrusted_execution():
    wf_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "upstream-check.yml"
    wf = wf_path.read_text(encoding="utf-8")

    # Split into unprivileged `analyze` job and privileged `report` job.
    assert "\n  analyze:\n" in wf
    assert "\n  report:\n" in wf
    analyze_part, report_part = wf.split("\n  report:\n", 1)

    assert "issues: write" not in analyze_part
    assert "secrets.SMTP_" not in analyze_part
    assert "persist-credentials: false" in analyze_part
    assert "mktemp -d" in analyze_part
    assert "set +e" not in analyze_part

    assert "needs: [analyze]" in report_part
    assert "issues: write" in report_part
    assert "persist-credentials: false" in report_part
    assert "actions/download-artifact@" in report_part
    assert "Validate downloaded report artifact" in report_part
    assert "secrets.SMTP_USERNAME" in report_part



def test_cython_parser_reads_multiline_and_ignores_variables():
    source = (
        "cdef class Solver:\n"
        "    cdef int run(self,\n"
        "                 float x):\n"
        "        cdef int n = int(x)\n"
        "        cdef (int, int) pair\n"
        "        return n\n"
    )
    assert set(cu._extract_regex_symbols(source)) == {"Solver", "Solver.run"}


def test_python_diff_sees_default_tables_and_class_settings():
    old = "default_datasets = ['a']\nclass P:\n    bands = [1]\n"
    new = "default_datasets = ['a', 'b']\nclass P:\n    bands = [2]\n"
    diff = cu.diff_file_symbols("polymer/x.py", old, new)
    assert diff.constants_changed == ["~ P.bands", "~ default_datasets"]


def test_yaml_pins_and_any_hygeos_repo_are_recognised():
    env = "  - pip:\n      - eoread==2.0.1\n      - numpy\n"
    assert cu.extract_hygeos_pypi_specs(env) == {"eoread": "==2.0.1"}
    lock = "git+https://github.com/hygeos/newtool#" + "a" * 40 + "\n"
    assert cu.extract_hygeos_pins(lock) == {"newtool": "a" * 40}


def test_report_code_block_survives_backticks_in_test_output():
    fence = "````"
    body = f"{fence}text\n```\nstill code\n{fence}\nafter\n"
    page = cu.markdown_to_basic_html(body)
    assert page.index("still code") < page.index("</code></pre>") < page.index("after")


def test_impact_rules_reach_the_files_of_this_polymer_tree():
    """A rule pointing at a path that does not exist would never fire."""
    root = Path(__file__).resolve().parents[2]
    files = [p.relative_to(root).as_posix() for p in (root / "polymer").rglob("*") if p.suffix in (".py", ".pyx")]
    for name in ("gsw", "copernicus_dem", "neldermead", "polymer_main", "polymer_solver", "hico", "level1_prisma"):
        matching = [f for f in files if Path(f).stem == name]
        assert matching, name
        assert any(rule.search(f) for f in matching for rule, _, _ in cu.IMPACT_RULES), name
