#!/usr/bin/env python3
"""
Zero-token upstream tracker and code/AST analyzer for frabolla/polymer-docker.

Compares the current fork (default: HEAD) against upstream (default:
https://github.com/hygeos/polymer.git, ref upstream/master), without ever
modifying the target branch or working tree.

Capabilities:
- Fetches upstream branches & tags (when --fetch is passed).
- Lists commits ahead, new tags, and other upstream branches (e.g. hawkeye).
- Extracts Python AST diffs (added/removed/signature-changed/body-changed
  classes, functions, methods, and top-level constants) and Cython symbol diffs.
- Compares HYGEOS companion repo SHAs (core, eoread, eotools, luts) between
  upstream's pixi.lock and docker/Dockerfile.
- Maps modified upstream files to potentially impacted polymer-docker files
  and highlights locally patched upstream files (e.g. NumPy 2.x np.trapz).
- Runs a read-only dry-run merge check via `git merge-tree --write-tree`.
- Optionally emails the generated report via SMTP using Python stdlib only.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import html
import json
import os
import re
import smtplib
import ssl
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Any


DEFAULT_UPSTREAM_URL = "https://github.com/hygeos/polymer.git"
DEFAULT_UPSTREAM_REMOTE = "upstream"
DEFAULT_UPSTREAM_REF = "upstream/master"
DEFAULT_TARGET_REF = "HEAD"

UPSTREAM_CORE_PATHS = (
    "polymer/",
    "pyproject.toml",
    "pixi.lock",
    "meson.build",
    "makefile",
    "tools/",
)

IMPACT_RULES: list[tuple[re.Pattern[str], list[str], str]] = [
    (
        re.compile(
            r"^polymer/(params|main|common|atm|polymer_solver|uncertainties|mdb)\.py$"
            r"|^polymer/v4/(main|level2.*)\.py$"
            r"|^polymer/(water|polymer_minimizer|kmeans1d)\.pyx$"
        ),
        [
            "docker/app/params_schema.py",
            "docker/app/polymer_job.py",
            "docker/app/i18n.py",
            "docker/app/static/js/schema.js",
            "docker/app/static/js/estimate.js",
        ],
        "Parametri, sensori v5/v4, flag L2, modelli atmosferici o preset",
    ),
    (
        re.compile(r"^polymer/v4/level1.*\.py$|^polymer/sensors/.*\.py$"),
        [
            "docker/app/params_schema.py",
            "docker/app/setup_status.py",
            "docker/app/polymer_job.py",
            "docker/tests/test_synthetic_sensors.py",
        ],
        "Reader Level-1, sensori personalizzati e test sintetici",
    ),
    (
        re.compile(
            r"^polymer/(cli|get_auxdata|postprocess_.*)\.py$"
            r"|^polymer/v4/(cli|ancillary.*|postprocess_.*)\.py$"
        ),
        [
            "docker/app/aux_job.py",
            "docker/app/setup_status.py",
            "start-polymer-macOS-Linux.command",
            "docker/launchers/polymer-tui.ps1",
        ],
        "CLI Polymer, download auxdata/ancillary o post-processing",
    ),
    (
        re.compile(
            r"^polymer/(neldermead|polymer_main)\.pyx$"
            r"|^polymer/(v4/)?(gsw|copernicus_dem)\.py$"
            r"|^polymer/(v4/)?(level1_)?(prisma|hico)\.py$"
        ),
        ["docker/app/polymer_job.py", "docker/app/benchmark.py"],
        "Nucleo di calcolo, maschere terra/quota o reader usati dal benchmark e dai job",
    ),
    (
        re.compile(r"^polymer/(v4/)?ancillary[^/]*\.py$"),
        ["docker/app/polymer_job.py"],
        "Dati meteo ausiliari usati dai job",
    ),
    (
        re.compile(r"^(pyproject\.toml|pixi\.lock|meson\.build|makefile)$"),
        [
            "docker/Dockerfile",
            "docker/environment.amd64.yml",
            "docker/environment.arm64.yml",
        ],
        "Dipendenze Python/Conda, pacchetti HYGEOS o compilazione Cython",
    ),
]

HYGEOS_REPOS = ("core", "eoread", "eotools", "luts")
HYGEOS_PYPI_PACKAGES = ("hygeos-core", "eoread", "eotools", "luts")
MAX_REPORT_FILES = 40  # keeps the report readable and within GitHub's size limit
MAX_REPORT_ITEMS = 40

CYTHON_DEF_RE = re.compile(
    r"^(?P<indent>[ \t]*)(?P<kind>cdef\s+class|class|cpdef|cdef|def)\s+(?P<rest>.+)$"
)
HYGEOS_SHA_RE = re.compile(
    r"github\.com/hygeos/(?P<repo>[A-Za-z0-9_-]+?)(?:\.git)?[#@](?P<sha>[0-9a-fA-F]{7,40})"
)
HYGEOS_PYPI_SPEC_RE = re.compile(
    r'["\'](?P<pkg>hygeos-core|eoread|eotools|luts)(?:\[[^\]]*\])?(?P<spec>[<>=!~][^"\']*)?["\']'
)
# The same requirement written as a list item of a conda environment file.
HYGEOS_YAML_SPEC_RE = re.compile(
    r"(?m)^[ \t]*-[ \t]*(?P<pkg>hygeos-core|eoread|eotools|luts)(?:\[[^\]]*\])?"
    r"(?P<spec>[<>=!~][^ \t#\n]*)?[ \t]*$"
)
HYGEOS_PYPI_LOCK_RE = re.compile(
    r"/(?P<pkg>hygeos_core|eoread|eotools|luts)-(?P<ver>[0-9][0-9A-Za-z._-]*?)-(?:py3|cp\d|none)"
)


@dataclass
class CommitInfo:
    sha: str
    date: str
    author: str
    subject: str


@dataclass
class FileChange:
    status: str
    path: str
    old_path: str | None = None


@dataclass
class SymbolInfo:
    kind: str  # "class", "function", "method", "async_function", "async_method", "cython"
    qualname: str
    signature: str
    docstring: str
    body_digest: str


@dataclass
class SymbolDiff:
    path: str
    parser: str  # "ast", "cython", "regex-fallback"
    added: list[SymbolInfo] = field(default_factory=list)
    removed: list[SymbolInfo] = field(default_factory=list)
    signature_changed: list[dict[str, Any]] = field(default_factory=list)
    body_changed: list[dict[str, Any]] = field(default_factory=list)
    constants_changed: list[str] = field(default_factory=list)


@dataclass
class BranchStatus:
    name: str
    sha: str
    date: str
    subject: str
    ahead_of_base: int


@dataclass
class MergeCheck:
    status: str  # "up-to-date", "clean", "conflicts", "error"
    conflicting_files: list[str] = field(default_factory=list)
    details: str = ""


def run_git(
    args: list[str],
    cwd: Path,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run a git command in `cwd` and return its CompletedProcess."""
    proc = subprocess.run(
        # quotePath=false: non-ASCII file names are listed as they are.
        ["git", "-c", "core.quotePath=false", *args],
        cwd=str(cwd),
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed (exit {proc.returncode}): {proc.stderr.strip()}"
        )
    return proc


def ensure_upstream_remote(cwd: Path, remote_name: str, upstream_url: str) -> None:
    """Create or verify the upstream git remote URL."""
    existing = run_git(["remote"], cwd=cwd).stdout.splitlines()
    if remote_name not in existing:
        run_git(["remote", "add", remote_name, upstream_url], cwd=cwd)
    else:
        current_url = run_git(["remote", "get-url", remote_name], cwd=cwd).stdout.strip()
        if current_url != upstream_url:
            run_git(["remote", "set-url", remote_name, upstream_url], cwd=cwd)


def fetch_upstream(cwd: Path, remote_name: str, upstream_url: str) -> None:
    """Fetch branches and tags from upstream."""
    ensure_upstream_remote(cwd, remote_name, upstream_url)
    run_git(["fetch", remote_name, "--tags", "--prune"], cwd=cwd)


def git_show_file(cwd: Path, ref: str, path: str) -> str | None:
    """Read a text file from a git revision, returning None if absent."""
    proc = run_git(["show", f"{ref}:{path}"], cwd=cwd, check=False)
    if proc.returncode != 0:
        return None
    return proc.stdout


def parse_commits(cwd: Path, rev_range: str) -> list[CommitInfo]:
    """Return commits in `rev_range` ordered newest first."""
    proc = run_git(
        ["log", "--format=%H%x1f%cs%x1f%an%x1f%s", rev_range],
        cwd=cwd,
        check=False,
    )
    if proc.returncode != 0:
        return []
    commits: list[CommitInfo] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\x1f", 3)
        if len(parts) == 4:
            commits.append(
                CommitInfo(
                    sha=parts[0][:7],
                    date=parts[1],
                    author=parts[2],
                    subject=parts[3],
                )
            )
    return commits


def parse_changed_files(cwd: Path, base_ref: str, head_ref: str) -> list[FileChange]:
    """Return file-level diff summary between `base_ref` and `head_ref`."""
    proc = run_git(
        ["diff", "--name-status", "-M", f"{base_ref}..{head_ref}"],
        cwd=cwd,
        check=False,
    )
    if proc.returncode != 0:
        return []
    changes: list[FileChange] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        status_code = parts[0]
        if status_code.startswith(("R", "C")) and len(parts) >= 3:
            changes.append(FileChange(status=status_code[0], old_path=parts[1], path=parts[2]))
        elif len(parts) >= 2:
            changes.append(FileChange(status=status_code[0], path=parts[1]))
    return changes


def _format_args(args: ast.arguments) -> str:
    """Format an AST arguments node into a readable Python signature string."""
    if hasattr(ast, "unparse"):
        return ast.unparse(args)
    parts = [a.arg for a in getattr(args, "posonlyargs", [])]
    if parts:
        parts.append("/")
    parts.extend(a.arg for a in args.args)
    if args.vararg:
        parts.append(f"*{args.vararg.arg}")
    elif args.kwonlyargs:
        parts.append("*")
    parts.extend(a.arg for a in args.kwonlyargs)
    if args.kwarg:
        parts.append(f"**{args.kwarg.arg}")
    return ", ".join(parts)


def _node_digest(nodes: list[ast.stmt]) -> str:
    """Compute a stable digest of AST body statements (ignoring leading docstring)."""
    cleaned = list(nodes)
    if (
        cleaned
        and isinstance(cleaned[0], ast.Expr)
        and isinstance(cleaned[0].value, ast.Constant)
        and isinstance(cleaned[0].value.value, str)
    ):
        cleaned = cleaned[1:]
    dumped = "|".join(ast.dump(n, include_attributes=False) for n in cleaned)
    return hashlib.sha256(dumped.encode("utf-8")).hexdigest()[:12]


def _first_doc_line(node: ast.AST) -> str:
    """Return the first non-empty line of a node docstring, if any."""
    doc = ast.get_docstring(node)  # type: ignore[arg-type]
    if not doc:
        return ""
    for line in doc.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:120]
    return ""


def _unparse_safe(node: ast.AST | None) -> str:
    if node is None:
        return ""
    if hasattr(ast, "unparse"):
        return ast.unparse(node)
    return ast.dump(node)


def _is_tracked_value(name: str, value: ast.expr) -> bool:
    """Module settings worth reporting: constants and default tables."""
    return name.isupper() or isinstance(value, (ast.Dict, ast.List, ast.Tuple, ast.Set, ast.Constant))


def _decorators(node: ast.AST) -> str:
    return "".join(f"@{_unparse_safe(d)} " for d in getattr(node, "decorator_list", []))


def extract_python_symbols(
    source: str,
) -> tuple[dict[str, SymbolInfo], dict[str, str], str]:
    """
    Extract classes, functions, methods and top-level constants from Python source.

    Returns (symbols_by_qualname, top_level_constants_digest, parser_used).
    Falls back to a regex scan if `source` uses syntax newer than this Python runtime.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return _extract_regex_symbols(source), {}, "regex-fallback"

    symbols: dict[str, SymbolInfo] = {}
    constants: dict[str, str] = {}

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            kind = "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function"
            ret = f" -> {_unparse_safe(node.returns)}" if node.returns else ""
            sig = f"{_decorators(node)}({ _format_args(node.args) }){ret}"
            symbols[node.name] = SymbolInfo(
                kind=kind,
                qualname=node.name,
                signature=sig,
                docstring=_first_doc_line(node),
                body_digest=_node_digest(node.body),
            )
        elif isinstance(node, ast.ClassDef):
            bases = ", ".join(_unparse_safe(b) for b in node.bases)
            symbols[node.name] = SymbolInfo(
                kind="class",
                qualname=node.name,
                signature=f"({bases})" if bases else "()",
                docstring=_first_doc_line(node),
                body_digest=_node_digest(node.body),
            )
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    mkind = "async_method" if isinstance(item, ast.AsyncFunctionDef) else "method"
                    ret = f" -> {_unparse_safe(item.returns)}" if item.returns else ""
                    msig = f"{_decorators(item)}({ _format_args(item.args) }){ret}"
                    qual = f"{node.name}.{item.name}"
                    # A property setter must not hide the getter of the same name.
                    for dec in item.decorator_list:
                        if isinstance(dec, ast.Attribute) and dec.attr in ("setter", "deleter"):
                            qual = f"{qual}.{dec.attr}"
                    symbols[qual] = SymbolInfo(
                        kind=mkind,
                        qualname=qual,
                        signature=msig,
                        docstring=_first_doc_line(item),
                        body_digest=_node_digest(item.body),
                    )
            for item in node.body:
                if isinstance(item, (ast.Assign, ast.AnnAssign)) and item.value is not None:
                    targets = item.targets if isinstance(item, ast.Assign) else [item.target]
                    for target in targets:
                        if isinstance(target, ast.Name):
                            constants[f"{node.name}.{target.id}"] = hashlib.sha256(
                                ast.dump(item.value).encode("utf-8")
                            ).hexdigest()[:12]
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and _is_tracked_value(target.id, node.value):
                    constants[target.id] = hashlib.sha256(
                        ast.dump(node.value).encode("utf-8")
                    ).hexdigest()[:12]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.value is not None and _is_tracked_value(node.target.id, node.value):
                constants[node.target.id] = hashlib.sha256(
                    ast.dump(node.value).encode("utf-8")
                ).hexdigest()[:12]

    return symbols, constants, "ast"


def _extract_regex_symbols(source: str) -> dict[str, SymbolInfo]:
    """Lightweight fallback extractor for Cython (.pyx/.pxd) or unsupported Python syntax."""
    symbols: dict[str, SymbolInfo] = {}
    current_class: str | None = None
    class_indent = -1
    lines = source.splitlines()
    for idx, line in enumerate(lines):
        m = CYTHON_DEF_RE.match(line)
        if not m:
            continue
        indent = len(m.group("indent").expandtabs(4))
        kind_raw = " ".join(m.group("kind").split())
        rest = m.group("rest").split("#", 1)[0].strip()
        # A signature may span several lines: join until the parentheses close.
        follow = idx + 1
        while rest.count("(") > rest.count(")") and follow < min(idx + 40, len(lines)):
            rest += " " + lines[follow].split("#", 1)[0].strip()
            follow += 1
        if kind_raw in ("class", "cdef class"):
            if not rest.endswith(":"):
                continue
            rest = rest[:-1].strip()
        else:
            # A function has "name(...)" before any "=", and a def ends with ":".
            # ".pxd" declarations have no ":"; "cdef int n = f(x)" is a variable.
            head = rest.split("(", 1)[0]
            if "(" not in rest or "=" in head or not head.split():
                continue
            rest = rest.rsplit(":", 1)[0].strip() if rest.endswith(":") else rest
        if indent <= class_indent:
            current_class = None
            class_indent = -1

        if kind_raw in ("class", "cdef class"):
            name = rest.split("(", 1)[0].strip()
            sig = "(" + rest.split("(", 1)[1] if "(" in rest else "()"
            current_class = name
            class_indent = indent
            qual = name
            kind = "class"
        else:
            name_part = rest.split("(", 1)[0].strip().split()[-1]
            sig = "(" + rest.split("(", 1)[1] if "(" in rest else ""
            qual = f"{current_class}.{name_part}" if current_class and indent > class_indent else name_part
            kind = "cython"

        snippet = "\n".join(lines[idx : min(idx + 30, len(lines))])
        digest = hashlib.sha256(snippet.encode("utf-8")).hexdigest()[:12]
        symbols[qual] = SymbolInfo(
            kind=kind,
            qualname=qual,
            signature=sig,
            docstring="",
            body_digest=digest,
        )
    return symbols


def diff_file_symbols(
    path: str,
    old_source: str | None,
    new_source: str | None,
) -> SymbolDiff | None:
    """Compare symbols between `old_source` and `new_source` for .py/.pyx/.pxd files."""
    is_python = path.endswith(".py")
    is_cython = path.endswith((".pyx", ".pxd"))
    if not (is_python or is_cython):
        return None

    if is_python:
        old_syms, old_consts, p_old = (
            extract_python_symbols(old_source) if old_source is not None else ({}, {}, "ast")
        )
        new_syms, new_consts, p_new = (
            extract_python_symbols(new_source) if new_source is not None else ({}, {}, "ast")
        )
        parser = "regex-fallback" if "regex-fallback" in (p_old, p_new) else "ast"
    else:
        old_syms = _extract_regex_symbols(old_source) if old_source is not None else {}
        new_syms = _extract_regex_symbols(new_source) if new_source is not None else {}
        old_consts, new_consts = {}, {}
        parser = "cython"

    diff = SymbolDiff(path=path, parser=parser)

    old_keys = set(old_syms)
    new_keys = set(new_syms)

    for key in sorted(new_keys - old_keys):
        diff.added.append(new_syms[key])
    for key in sorted(old_keys - new_keys):
        diff.removed.append(old_syms[key])

    for key in sorted(old_keys & new_keys):
        before = old_syms[key]
        after = new_syms[key]
        if before.signature != after.signature:
            diff.signature_changed.append(
                {
                    "qualname": key,
                    "kind": after.kind,
                    "before": before.signature,
                    "after": after.signature,
                }
            )
        elif before.body_digest != after.body_digest and after.kind != "class":
            diff.body_changed.append(
                {
                    "qualname": key,
                    "kind": after.kind,
                    "signature": after.signature,
                }
            )

    all_consts = sorted(set(old_consts) | set(new_consts))
    for name in all_consts:
        if name not in old_consts:
            diff.constants_changed.append(f"+ {name}")
        elif name not in new_consts:
            diff.constants_changed.append(f"- {name}")
        elif old_consts[name] != new_consts[name]:
            diff.constants_changed.append(f"~ {name}")

    if (
        not diff.added
        and not diff.removed
        and not diff.signature_changed
        and not diff.body_changed
        and not diff.constants_changed
    ):
        return None
    return diff


def extract_hygeos_pins(text: str | None) -> dict[str, str]:
    """Extract the commit of every hygeos/<repo> git dependency in `text`."""
    if not text:
        return {}
    pins: dict[str, str] = {}
    for m in HYGEOS_SHA_RE.finditer(text):
        if m.group("repo") != "polymer":  # the repository being checked
            pins[m.group("repo")] = m.group("sha").lower()
    return pins


def extract_hygeos_pypi_specs(text: str | None) -> dict[str, str]:
    """Extract HYGEOS PyPI version specifiers (hygeos-core, eoread, eotools, luts) from pyproject.toml/Dockerfile."""
    if not text:
        return {}
    specs: dict[str, str] = {}
    text = re.sub(r"(?m)^[ \t]*#.*$", "", text)  # a commented-out pin is not a pin
    for m in HYGEOS_PYPI_SPEC_RE.finditer(text):
        pkg = m.group("pkg").lower()
        spec = (m.group("spec") or "").strip()
        specs[pkg] = spec or "*"
    for m in HYGEOS_YAML_SPEC_RE.finditer(text):
        specs[m.group("pkg")] = (m.group("spec") or "").strip() or "*"
    return specs


def extract_hygeos_pypi_versions(text: str | None) -> dict[str, str]:
    """Extract resolved HYGEOS PyPI wheel versions from pixi.lock."""
    if not text:
        return {}
    versions: dict[str, str] = {}
    for m in HYGEOS_PYPI_LOCK_RE.finditer(text):
        pkg = m.group("pkg").lower().replace("_", "-")
        versions[pkg] = m.group("ver")
    return versions


def _is_exact_pin(spec: str) -> bool:
    """True for a single exact PyPI pin such as '==2.0.1'."""
    s = (spec or "").strip()
    return s.startswith("==") and "," not in s and "*" not in s


def _version_satisfies(version: str, spec: str) -> bool:
    """
    Whether `version` satisfies the PEP 440 specifier `spec` ('*' = any).

    Uses `packaging` when installed; without it the check is skipped (True),
    so a missing optional dependency never produces a false alarm.
    """
    if not spec or spec == "*":
        return True
    try:
        from packaging.specifiers import SpecifierSet
        from packaging.version import Version
    except ImportError:
        return True
    try:
        return Version(version) in SpecifierSet(spec)
    except Exception:
        return False


def _sha_matches(sha_a: str, sha_b: str) -> bool:
    """Return True when two hex commit SHAs match (supporting short/full SHA prefixes)."""
    a = sha_a.strip().lower()
    b = sha_b.strip().lower()
    if not a or not b:
        return False
    return a == b or a.startswith(b) or b.startswith(a)


def inspect_upstream_branches(cwd: Path, remote_name: str, base_sha: str) -> list[BranchStatus]:
    """List remote branches on `remote_name` (excluding HEAD and master)."""
    proc = run_git(
        [
            "for-each-ref",
            "--format=%(refname:short)%1f%(objectname:short)%1f%(committerdate:short)%1f%(subject)",
            f"refs/remotes/{remote_name}",
        ],
        cwd=cwd,
        check=False,
    )
    if proc.returncode != 0:
        return []
    branches: list[BranchStatus] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\x1f", 3)
        if len(parts) != 4:
            continue
        name, sha, date, subject = parts
        if name in (f"{remote_name}/HEAD", f"{remote_name}/master", remote_name):
            continue
        ahead_proc = run_git(
            ["rev-list", "--count", f"{base_sha}..{name}"],
            cwd=cwd,
            check=False,
        )
        ahead = int(ahead_proc.stdout.strip()) if ahead_proc.returncode == 0 else 0
        branches.append(
            BranchStatus(
                name=name,
                sha=sha,
                date=date,
                subject=subject,
                ahead_of_base=ahead,
            )
        )
    return branches


def check_dry_run_merge(
    cwd: Path,
    target_ref: str,
    upstream_ref: str,
    ahead_count: int,
) -> MergeCheck:
    """Simulate a merge using read-only `git merge-tree --write-tree`."""
    if ahead_count == 0:
        return MergeCheck(status="up-to-date")

    proc = run_git(
        ["merge-tree", "--write-tree", "--name-only", "--no-messages", target_ref, upstream_ref],
        cwd=cwd,
        check=False,
    )
    if proc.returncode == 0:
        return MergeCheck(status="clean")
    if proc.returncode == 1:
        # First line: the merged tree; then one conflicted file per line.
        conflicts: list[str] = []
        for line in proc.stdout.splitlines()[1:]:
            path = line.strip()
            if path and path not in conflicts:
                conflicts.append(path)
        return MergeCheck(
            status="conflicts",
            conflicting_files=conflicts,
            details=proc.stdout.strip(),
        )
    return MergeCheck(
        status="error",
        details=(proc.stderr or proc.stdout).strip(),
    )


def compute_impact_map(changed_files: list[FileChange]) -> list[dict[str, Any]]:
    """Map modified upstream paths to potentially impacted polymer-docker files."""
    impacts: list[dict[str, Any]] = []
    seen_targets: set[tuple[str, ...]] = set()
    for fc in changed_files:
        for pattern, targets, reason in IMPACT_RULES:
            if pattern.match(fc.path):
                key = tuple(targets)
                if key not in seen_targets:
                    seen_targets.add(key)
                    impacts.append(
                        {
                            "reason": reason,
                            "upstream_files": [fc.path],
                            "docker_targets": targets,
                        }
                    )
                else:
                    for item in impacts:
                        if tuple(item["docker_targets"]) == key and fc.path not in item["upstream_files"]:
                            item["upstream_files"].append(fc.path)
    return impacts


def analyze_repository(
    repo_dir: Path,
    upstream_url: str = DEFAULT_UPSTREAM_URL,
    upstream_remote: str = DEFAULT_UPSTREAM_REMOTE,
    upstream_ref: str = DEFAULT_UPSTREAM_REF,
    target_ref: str = DEFAULT_TARGET_REF,
    do_fetch: bool = False,
    test_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run full upstream inspection and return structured status dictionary."""
    if do_fetch:
        fetch_upstream(repo_dir, upstream_remote, upstream_url)

    target_sha = run_git(["rev-parse", "--short", target_ref], cwd=repo_dir).stdout.strip()
    upstream_sha = run_git(["rev-parse", "--short", upstream_ref], cwd=repo_dir).stdout.strip()
    base_sha_full = run_git(
        ["merge-base", target_ref, upstream_ref],
        cwd=repo_dir,
    ).stdout.strip()
    base_sha = base_sha_full[:7]
    base_date = run_git(
        ["show", "-s", "--format=%cs", base_sha_full],
        cwd=repo_dir,
    ).stdout.strip()

    latest_upstream_tag = run_git(
        ["describe", "--tags", "--abbrev=0", upstream_ref],
        cwd=repo_dir,
        check=False,
    ).stdout.strip()
    new_tags_raw = run_git(
        ["tag", "--points-at", upstream_ref],
        cwd=repo_dir,
        check=False,
    ).stdout.splitlines()
    tags_since_base = [
        t.strip()
        for t in run_git(
            ["tag", "--merged", upstream_ref, "--no-merged", base_sha_full],
            cwd=repo_dir,
            check=False,
        ).stdout.splitlines()
        if t.strip()
    ]

    commits = parse_commits(repo_dir, f"{base_sha_full}..{upstream_ref}")
    changed_files = parse_changed_files(repo_dir, base_sha_full, upstream_ref)

    symbol_diffs: list[SymbolDiff] = []
    for fc in changed_files:
        if not fc.path.endswith((".py", ".pyx", ".pxd")):
            continue
        old_src = None if fc.status == "A" else git_show_file(repo_dir, base_sha_full, fc.old_path or fc.path)
        new_src = None if fc.status == "D" else git_show_file(repo_dir, upstream_ref, fc.path)
        sdiff = diff_file_symbols(fc.path, old_src, new_src)
        if sdiff is not None:
            symbol_diffs.append(sdiff)

    # Local patches inside upstream-originated paths (e.g. np.trapz compatibility)
    local_changed = parse_changed_files(repo_dir, base_sha_full, target_ref)
    local_upstream_patches = [
        fc.path
        for fc in local_changed
        if any(fc.path == p.rstrip("/") or fc.path.startswith(p) for p in UPSTREAM_CORE_PATHS)
    ]
    # A renamed file also overlaps a local patch made under its old name.
    upstream_changed_paths = {p for fc in changed_files for p in (fc.path, fc.old_path) if p}
    overlapping_patches = sorted(set(local_upstream_patches) & upstream_changed_paths)

    # Compare HYGEOS companion dependencies (git SHA pins or PyPI specs/versions)
    dockerfile_text = git_show_file(repo_dir, target_ref, "docker/Dockerfile")
    base_pixi_text = git_show_file(repo_dir, base_sha_full, "pixi.lock")
    upstream_pixi_text = git_show_file(repo_dir, upstream_ref, "pixi.lock")
    base_pyproject_text = git_show_file(repo_dir, base_sha_full, "pyproject.toml")
    upstream_pyproject_text = git_show_file(repo_dir, upstream_ref, "pyproject.toml")

    dockerfile_pins = extract_hygeos_pins(dockerfile_text)
    base_pixi_pins = extract_hygeos_pins(base_pixi_text)
    upstream_pixi_pins = extract_hygeos_pins(upstream_pixi_text)

    hygeos_pin_diffs: list[dict[str, str]] = []
    extra_repos = sorted((set(base_pixi_pins) | set(upstream_pixi_pins)) - set(HYGEOS_REPOS))
    for repo in (*HYGEOS_REPOS, *extra_repos):
        df_sha = dockerfile_pins.get(repo, "")
        up_sha = upstream_pixi_pins.get(repo, "")
        base_pin = base_pixi_pins.get(repo, "")
        if base_pin and not up_sha:
            up_sha = "rimosso"
        if up_sha and not _sha_matches(df_sha, up_sha):
            hygeos_pin_diffs.append(
                {
                    "repo": f"hygeos/{repo}",
                    "dockerfile_sha": df_sha or "n/a",
                    "base_pixi_sha": base_pin or "n/a",
                    "upstream_pixi_sha": up_sha,
                }
            )

    dockerfile_pypi = extract_hygeos_pypi_specs(dockerfile_text)
    base_pyproject_pypi = extract_hygeos_pypi_specs(base_pyproject_text)
    upstream_pyproject_pypi = extract_hygeos_pypi_specs(upstream_pyproject_text)
    upstream_lock_pypi = extract_hygeos_pypi_versions(upstream_pixi_text)

    base_lock_pypi = extract_hygeos_pypi_versions(base_pixi_text)

    for pkg in HYGEOS_PYPI_PACKAGES:
        up_spec = upstream_pyproject_pypi.get(pkg, "")
        df_spec = dockerfile_pypi.get(pkg, "")
        base_spec = base_pyproject_pypi.get(pkg, "")
        lock_ver = upstream_lock_pypi.get(pkg, "")
        if base_spec and not up_spec:
            hygeos_pin_diffs.append(
                {
                    "repo": pkg,
                    "dockerfile_sha": df_spec or "n/a",
                    "base_pixi_sha": base_spec,
                    "upstream_pixi_sha": "rimosso",
                }
            )
        elif up_spec and _is_exact_pin(df_spec):
            # The Dockerfile pins an exact version (reproducible builds): it may
            # differ on purpose from upstream's pixi.lock. Report only when the
            # pin falls outside upstream's requirement or upstream moved its
            # requirement or its lock since the fork base.
            pinned = df_spec[2:].strip()
            moved = (base_spec and up_spec != base_spec) or (
                lock_ver and lock_ver != base_lock_pypi.get(pkg, lock_ver)
            )
            if moved or not _version_satisfies(pinned, up_spec):
                up_label = f"{up_spec} (lock {lock_ver})" if lock_ver else up_spec
                hygeos_pin_diffs.append(
                    {
                        "repo": pkg,
                        "dockerfile_sha": df_spec,
                        "base_pixi_sha": base_spec or "n/a",
                        "upstream_pixi_sha": up_label,
                    }
                )
        elif up_spec and df_spec != up_spec:
            up_label = f"{up_spec} (lock {lock_ver})" if lock_ver else up_spec
            hygeos_pin_diffs.append(
                {
                    "repo": pkg,
                    "dockerfile_sha": df_spec or "n/a",
                    "base_pixi_sha": base_spec or "n/a",
                    "upstream_pixi_sha": up_label,
                }
            )

    # The arm64 environment must not ask for a different version than the Dockerfile.
    arm_env = extract_hygeos_pypi_specs(git_show_file(repo_dir, target_ref, "docker/environment.arm64.yml"))
    for pkg, spec in sorted(arm_env.items()):
        if spec != "*" and spec != dockerfile_pypi.get(pkg, spec):
            hygeos_pin_diffs.append(
                {
                    "repo": f"{pkg} (environment.arm64.yml)",
                    "dockerfile_sha": dockerfile_pypi[pkg],
                    "base_pixi_sha": "n/a",
                    "upstream_pixi_sha": f"environment.arm64.yml: {spec}",
                }
            )

    dep_files_changed = [
        fc.path
        for fc in changed_files
        if fc.path in ("pyproject.toml", "pixi.lock", "meson.build", "makefile")
    ]

    version_text = git_show_file(repo_dir, target_ref, "VERSION")
    fork_version = version_text.strip() if version_text else "unknown"

    branches = inspect_upstream_branches(repo_dir, upstream_remote, base_sha_full)
    merge_check = check_dry_run_merge(repo_dir, target_ref, upstream_ref, len(commits))
    impacts = compute_impact_map(changed_files)

    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "upstream_url": upstream_url,
        "upstream_ref": upstream_ref,
        "target_ref": target_ref,
        "fork_version": fork_version,
        "target_sha": target_sha,
        "upstream_sha": upstream_sha,
        "base_sha": base_sha,
        "base_date": base_date,
        "latest_upstream_tag": latest_upstream_tag or (new_tags_raw[0] if new_tags_raw else "n/a"),
        "tags_since_base": tags_since_base,
        "ahead_count": len(commits),
        "commits": [asdict(c) for c in commits],
        "changed_files": [asdict(fc) for fc in changed_files],
        "symbol_diffs": [asdict(sd) for sd in symbol_diffs],
        "hygeos_pin_diffs": hygeos_pin_diffs,
        "dep_files_changed": dep_files_changed,
        "local_upstream_patches": sorted(local_upstream_patches),
        "overlapping_patches": overlapping_patches,
        "impact_map": impacts,
        "other_branches": [asdict(b) for b in branches],
        "merge_check": asdict(merge_check),
        "test_result": test_result,
    }


def render_markdown_report(status: dict[str, Any]) -> str:
    """Render a human-readable Markdown report from `analyze_repository` output."""
    ahead = status["ahead_count"]
    merge_info = status["merge_check"]
    mstat = merge_info["status"]
    upstream_ref = status["upstream_ref"]
    # "HEAD" is not a branch one can switch to: the commands then use master.
    branch = status["target_ref"] if status["target_ref"] != "HEAD" else "master"

    if ahead == 0:
        headline = f"ALLINEATO — Nessun nuovo commit su `{status['upstream_ref']}`"
    elif mstat == "clean":
        headline = f"AGGIORNAMENTI DISPONIBILI (+{ahead} commit) — Merge simulato pulito"
    elif mstat == "conflicts":
        headline = f"AGGIORNAMENTI DISPONIBILI (+{ahead} commit) — Conflitti rilevati"
    else:
        headline = f"AGGIORNAMENTI DISPONIBILI (+{ahead} commit)"

    lines: list[str] = [
        f"# Report Upstream Polymer — {headline}",
        "",
        f"- **Data controllo**: {status['generated_at_utc']}",
        f"- **Fork locale/target**: `Polymer-GUI v{status['fork_version']}` (`{status['target_sha']}`)",
        f"- **Upstream**: `{status['upstream_url']}` (`{status['upstream_ref']}` @ `{status['upstream_sha']}`, ultimo tag: `{status['latest_upstream_tag']}`)",
        f"- **Base comune (`merge-base`)**: `{status['base_sha']}` ({status['base_date']})",
        f"- **Integrazione automatica**: **Disabilitata** (nessuna modifica viene applicata automaticamente a `{branch}`)",
        "",
    ]

    # Merge simulation & pre-integration tests
    lines.append("## 1. Verifica pre-integrazione (dry-run & test)")
    if mstat == "up-to-date":
        lines.append(f"- **Dry-run merge**: `{branch}` contiene già tutti i commit di `{upstream_ref}`.")
    elif mstat == "clean":
        lines.append("- **Dry-run merge (`git merge-tree`)**: **PULITO** — nessun conflitto Git rilevato.")
    elif mstat == "conflicts":
        cfiles = merge_info.get("conflicting_files") or []
        lines.append(f"- **Dry-run merge (`git merge-tree`)**: **CONFLITTI** su {len(cfiles)} file:")
        for cf in cfiles:
            lines.append(f"  - `{cf}`")
    else:
        lines.append(f"- **Dry-run merge**: non disponibile ({merge_info.get('details', 'errore')}).")

    test_res = status.get("test_result")
    if test_res:
        t_status = test_res.get("status", "unknown").upper()
        lines.append(f"- **Test suite su merge effimero (CI)**: **{t_status}** — {test_res.get('summary', '')}")
        if test_res.get("details"):
            details = test_res["details"].strip()
            longest = max((len(run) for run in re.findall(r"`+", details)), default=0)
            fence = "`" * max(3, longest + 1)  # the output may contain ``` itself
            lines.extend(["", f"{fence}text", details, fence])
    elif ahead > 0:
        lines.append("- **Test suite su merge effimero**: non eseguita (eseguire localmente su branch temporaneo prima di integrare).")

    if status["tags_since_base"]:
        lines.append(f"- **Nuovi tag upstream**: {', '.join(f'`{t}`' for t in status['tags_since_base'])}")
    lines.append("")

    # Commits
    lines.append(f"## 2. Commit su `{status['upstream_ref']}` ({ahead})")
    if not status["commits"]:
        lines.append("Nessun nuovo commit rispetto alla base integrata.")
    else:
        lines.append("| SHA | Data | Autore | Messaggio |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for c in status["commits"][:50]:
            subj = c["subject"].replace("|", "\\|")
            author = c["author"].replace("|", "\\|")
            lines.append(f"| `{c['sha']}` | {c['date']} | {author} | {subj} |")
        if len(status["commits"]) > 50:
            lines.append(f"\n_...altri {len(status['commits']) - 50} commit omessi._")
    lines.append("")

    # Changed functions / AST
    lines.append("## 3. Analisi codice e funzioni (AST Python / Cython)")
    sdiffs = status["symbol_diffs"]
    if not sdiffs:
        if ahead == 0:
            lines.append("Nessuna modifica al codice rispetto alla base corrente.")
        else:
            lines.append("Nessuna aggiunta/rimozione/modifica di funzioni o classi rilevata nei file `.py`/`.pyx`.")
        lines.append("")
    else:
        for sd in sdiffs[:MAX_REPORT_FILES]:
            sd = {k: (v[:MAX_REPORT_ITEMS] if isinstance(v, list) else v) for k, v in sd.items()}
            lines.append(f"### `{sd['path']}` ({sd['parser']})")
            for sym in sd["added"]:
                doc = f" — _{sym['docstring']}_" if sym["docstring"] else ""
                lines.append(f"- **+ Aggiunto ({sym['kind']})**: `{sym['qualname']}{sym['signature']}`{doc}")
            for sym in sd["removed"]:
                lines.append(f"- **- Rimosso ({sym['kind']})**: `{sym['qualname']}{sym['signature']}`")
            for ch in sd["signature_changed"]:
                lines.append(
                    f"- **~ Firma modificata ({ch['kind']})**: `{ch['qualname']}`: `{ch['before']}` -> `{ch['after']}`"
                )
            for ch in sd["body_changed"]:
                lines.append(
                    f"- **~ Corpo modificato ({ch['kind']})**: `{ch['qualname']}{ch['signature']}`"
                )
            if sd["constants_changed"]:
                lines.append(f"- **Costanti**: {', '.join(f'`{c}`' for c in sd['constants_changed'])}")
            lines.append("")

        if len(sdiffs) > MAX_REPORT_FILES:
            lines.extend([f"_...altri {len(sdiffs) - MAX_REPORT_FILES} file omessi._", ""])

    # Dependencies & HYGEOS pins
    lines.append("## 4. Dipendenze e pacchetti HYGEOS (`pyproject.toml` / `pixi.lock` vs `docker/Dockerfile`)")
    if status["dep_files_changed"]:
        lines.append(
            f"- File build/dipendenze modificati su upstream: {', '.join(f'`{f}`' for f in status['dep_files_changed'])}"
        )
    else:
        lines.append("- Nessun file di build/dipendenze (`pyproject.toml`, `pixi.lock`, `meson.build`, `makefile`) modificato su upstream.")

    if status["hygeos_pin_diffs"]:
        lines.append("- **Disallineamento pacchetti HYGEOS rilevato**:")
        lines.append("")
        lines.append("| Pacchetto / Repo | `docker/Dockerfile` | Base | Upstream |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for pin in status["hygeos_pin_diffs"]:
            lines.append(
                f"| `{pin['repo']}` | `{pin['dockerfile_sha']}` | `{pin['base_pixi_sha']}` | `{pin['upstream_pixi_sha']}` |"
            )
    else:
        lines.append("- Le versioni di `hygeos-core`, `eoread`, `eotools`, `luts` in `docker/Dockerfile` corrispondono a upstream.")
    lines.append("")

    # Impact map & local patches
    lines.append("## 5. Impatto su Polymer Docker GUI e patch locali")
    if status["local_upstream_patches"]:
        lines.append(
            "- Patch locali attualmente presenti in `polymer/` rispetto alla base: "
            + ", ".join(f"`{p}`" for p in status["local_upstream_patches"])
        )
    if status["overlapping_patches"]:
        lines.append(
            "- **ATTENZIONE — file modificati sia localmente sia su upstream**: "
            + ", ".join(f"`{p}`" for p in status["overlapping_patches"])
        )
    if status["impact_map"]:
        for imp in status["impact_map"]:
            ufiles = ", ".join(f"`{f}`" for f in imp["upstream_files"])
            dfiles = ", ".join(f"`{f}`" for f in imp["docker_targets"])
            lines.append(f"- **{imp['reason']}**: upstream ({ufiles}) -> verifica {dfiles}")
    else:
        lines.append("- Nessun file GUI/Docker direttamente impattato secondo le regole statiche.")
    lines.append("")

    # Other upstream branches
    if status["other_branches"]:
        lines.append("## 6. Altri branch su upstream")
        lines.append("| Branch | SHA | Data | Commit oltre base | Ultimo messaggio |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for b in status["other_branches"]:
            subj = b["subject"].replace("|", "\\|")
            lines.append(f"| `{b['name']}` | `{b['sha']}` | {b['date']} | {b['ahead_of_base']} | {subj} |")
        lines.append("")

    # Safe manual commands
    if ahead > 0:
        lines.extend(
            [
                f"## 7. Comandi per valutare e testare localmente (nessuna modifica a `{branch}`)",
                "```bash",
                "git fetch upstream --tags",
                f"git switch -c test/upstream-review {branch}",
                f"git merge --no-commit --no-ff {upstream_ref}",
                "# Verifica diff, conflitti e lancia i test:",
                "pytest docker/tests -q",
                "# Se vuoi solo ispezionare senza tenere il branch:",
                f"# git merge --abort && git switch {branch} && git branch -D test/upstream-review",
                "```",
                "",
            ]
        )

    return "\n".join(lines).rstrip() + "\n"


def markdown_to_basic_html(md_text: str) -> str:
    """Convert the generated Markdown report into clean, readable HTML for email."""
    out: list[str] = [
        "<html><body style=\"font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;line-height:1.5;color:#1f2937;max-width:860px;margin:0 auto;padding:16px;\">"
    ]
    in_code = False
    code_fence = ""
    in_list = False
    in_table = False
    table_header_done = False

    def close_blocks() -> None:
        nonlocal in_list, in_table, table_header_done
        if in_list:
            out.append("</ul>")
            in_list = False
        if in_table:
            out.append("</tbody></table>")
            in_table = False
            table_header_done = False

    def fmt_inline(text: str) -> str:
        escaped = html.escape(text)
        code_spans: list[str] = []

        def _stash_code(match: re.Match[str]) -> str:
            idx = len(code_spans)
            code_spans.append(
                f'<code style="background:#f3f4f6;padding:1px 4px;border-radius:3px;font-size:90%;">{match.group(1)}</code>'
            )
            return f"\x00CODE{idx}\x00"

        escaped = re.sub(r"`([^`]+)`", _stash_code, escaped)
        escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
        escaped = re.sub(r"(?<!\w)_([^_]+)_(?!\w)", r"<em>\1</em>", escaped)
        for idx, snippet in enumerate(code_spans):
            escaped = escaped.replace(f"\x00CODE{idx}\x00", snippet)
        return escaped

    for raw_line in md_text.splitlines():
        line = raw_line.rstrip()
        # A block is closed only by the fence that opened it (its text may hold ```).
        if (not in_code and line.startswith("```")) or (in_code and line == code_fence):
            close_blocks()
            if not in_code:
                out.append(
                    '<pre style="background:#111827;color:#f9fafb;padding:12px;border-radius:6px;overflow-x:auto;font-size:12px;"><code>'
                )
                code_fence = re.match(r"`+", line).group(0)
                in_code = True
            else:
                out.append("</code></pre>")
                in_code = False
            continue

        if in_code:
            out.append(html.escape(line))
            continue

        if not line.strip():
            close_blocks()
            continue

        if line.startswith("# "):
            close_blocks()
            out.append(f'<h1 style="font-size:20px;border-bottom:1px solid #e5e7eb;padding-bottom:6px;">{fmt_inline(line[2:])}</h1>')
        elif line.startswith("## "):
            close_blocks()
            out.append(f'<h2 style="font-size:16px;margin-top:20px;color:#0f172a;">{fmt_inline(line[3:])}</h2>')
        elif line.startswith("### "):
            close_blocks()
            out.append(f'<h3 style="font-size:14px;margin-top:14px;color:#334155;">{fmt_inline(line[4:])}</h3>')
        elif line.startswith("|") and line.endswith("|"):
            if in_list:
                out.append("</ul>")
                in_list = False
            cells = [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", line[1:-1])]
            if all(re.fullmatch(r":?-+:?", c) for c in cells):
                continue
            if not in_table:
                out.append('<table style="border-collapse:collapse;width:100%;font-size:13px;margin:8px 0;">')
                out.append("<thead><tr>")
                for c in cells:
                    out.append(
                        f'<th style="border:1px solid #d1d5db;background:#f8fafc;padding:6px 8px;text-align:left;">{fmt_inline(c)}</th>'
                    )
                out.append("</tr></thead><tbody>")
                in_table = True
                table_header_done = True
            elif table_header_done:
                out.append("<tr>")
                for c in cells:
                    out.append(f'<td style="border:1px solid #d1d5db;padding:6px 8px;">{fmt_inline(c)}</td>')
                out.append("</tr>")
        elif line.lstrip().startswith("- "):
            if in_table:
                out.append("</tbody></table>")
                in_table = False
                table_header_done = False
            if not in_list:
                out.append('<ul style="padding-left:20px;margin:6px 0;">')
                in_list = True
            content = line.lstrip()[2:]
            out.append(f"<li>{fmt_inline(content)}</li>")
        else:
            close_blocks()
            out.append(f"<p>{fmt_inline(line)}</p>")

    close_blocks()
    if in_code:
        out.append("</code></pre>")
    out.append("</body></html>")
    return "\n".join(out)


def build_email_subject(status: dict[str, Any] | None) -> str:
    """Create a concise email subject reflecting the upstream status."""
    month_label = datetime.now(timezone.utc).strftime("%Y-%m")
    if not status:
        return f"[polymer-docker] Report upstream Polymer ({month_label})"
    ahead = status.get("ahead_count", 0)
    mstat = status.get("merge_check", {}).get("status", "")
    if ahead == 0:
        return f"[polymer-docker] Upstream check {month_label}: nessun aggiornamento"
    if mstat == "conflicts":
        return f"[polymer-docker] Upstream check {month_label}: +{ahead} commit (conflitti da valutare)"
    return f"[polymer-docker] Upstream check {month_label}: +{ahead} commit pronti da valutare"


def send_report_email(
    report_md: str,
    status: dict[str, Any] | None = None,
    require_config: bool = False,
) -> bool:
    """
    Send `report_md` via SMTP using environment variables.

    Environment variables:
      SMTP_USERNAME     (required to send)
      SMTP_PASSWORD     (required to send; e.g. Gmail App Password)
      REPORT_EMAIL_TO   (optional; defaults to SMTP_USERNAME; comma-separated allowed)
      REPORT_EMAIL_FROM (optional; defaults to SMTP_USERNAME)
      SMTP_HOST         (optional; defaults to smtp.gmail.com)
      SMTP_PORT         (optional; defaults to 465; 465 uses SSL, others use STARTTLS)
    """
    username = os.environ.get("SMTP_USERNAME", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "").strip()
    if not username or not password:
        msg = (
            "SMTP_USERNAME / SMTP_PASSWORD non configurati: invio email diretto saltato "
            "(verrà comunque notificato tramite GitHub Issue se abilitato)."
        )
        if require_config:
            raise RuntimeError(msg)
        print(msg, file=sys.stderr)
        return False

    recipient = os.environ.get("REPORT_EMAIL_TO", "").strip() or username
    sender = os.environ.get("REPORT_EMAIL_FROM", "").strip() or username
    host = os.environ.get("SMTP_HOST", "").strip() or "smtp.gmail.com"
    raw_port = os.environ.get("SMTP_PORT", "").strip() or "465"
    try:
        port = int(raw_port)
        if not (1 <= port <= 65535):
            raise ValueError("port out of range")
    except ValueError:
        msg = f"SMTP_PORT non valido ({raw_port!r}): uso porta predefinita 465."
        if require_config:
            raise RuntimeError(f"SMTP_PORT non valido: {raw_port!r}")
        print(msg, file=sys.stderr)
        port = 465

    email_msg = EmailMessage()
    email_msg["Subject"] = build_email_subject(status)
    email_msg["From"] = sender
    email_msg["To"] = recipient
    email_msg.set_content(report_md)
    email_msg.add_alternative(markdown_to_basic_html(report_md), subtype="html")
    email_msg.add_attachment(
        report_md.encode("utf-8"),
        maintype="text",
        subtype="markdown",
        filename="upstream-report.md",
    )

    context = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=context, timeout=30) as server:
            server.login(username, password)
            server.send_message(email_msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(username, password)
            server.send_message(email_msg)

    print("Report email sent.")  # CI logs are public: no address, no server
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check hygeos/polymer upstream progress without using LLM tokens."
    )
    parser.add_argument("--repo-dir", type=Path, default=Path.cwd())
    parser.add_argument("--upstream-url", default=DEFAULT_UPSTREAM_URL)
    parser.add_argument("--upstream-remote", default=DEFAULT_UPSTREAM_REMOTE)
    parser.add_argument("--upstream-ref", default=DEFAULT_UPSTREAM_REF)
    parser.add_argument("--target-ref", default=DEFAULT_TARGET_REF)
    parser.add_argument("--fetch", action="store_true", help="Fetch upstream remote before checking")
    parser.add_argument("--report-out", type=Path, help="Write Markdown report to this path")
    parser.add_argument("--json-out", type=Path, help="Write JSON status to this path")
    parser.add_argument("--test-result-json", type=Path, help="Optional JSON file with CI test results")
    parser.add_argument("--email-report", type=Path, help="Send an existing Markdown report file via SMTP")
    parser.add_argument("--status-json", type=Path, help="Optional status JSON used with --email-report")
    parser.add_argument("--require-email", action="store_true", help="Fail if SMTP secrets are missing")
    args = parser.parse_args(argv)

    if args.email_report:
        report_md = args.email_report.read_text(encoding="utf-8")
        status_data = (
            json.loads(args.status_json.read_text(encoding="utf-8"))
            if args.status_json and args.status_json.exists()
            else None
        )
        send_report_email(report_md, status=status_data, require_config=args.require_email)
        return 0

    test_result = None
    if args.test_result_json and args.test_result_json.exists():
        test_result = json.loads(args.test_result_json.read_text(encoding="utf-8"))

    status = analyze_repository(
        repo_dir=args.repo_dir.resolve(),
        upstream_url=args.upstream_url,
        upstream_remote=args.upstream_remote,
        upstream_ref=args.upstream_ref,
        target_ref=args.target_ref,
        do_fetch=args.fetch,
        test_result=test_result,
    )
    report_md = render_markdown_report(status)

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(status, indent=2), encoding="utf-8")

    if args.report_out:
        args.report_out.parent.mkdir(parents=True, exist_ok=True)
        args.report_out.write_text(report_md, encoding="utf-8")
    else:
        sys.stdout.write(report_md)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
