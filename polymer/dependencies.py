"""
Check of the versions of the dependencies at runtime

The requirements are those of `[project.dependencies]` in pyproject.toml (the
single place where they are defined): they are read from pyproject.toml when
polymer is run from the source code, otherwise from the metadata of the
installed polymer package. Only the requirements with a version specifier
(such as `eoread>=2.0.0`) are checked.
"""

import tomllib
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement


def requirements() -> list[str]:
    """
    Requirements of polymer (PEP 508 strings)
    """
    pyproject = Path(__file__).parent.parent / "pyproject.toml"
    if pyproject.exists():
        # polymer is run from the source code
        with open(pyproject, "rb") as fp:
            project = tomllib.load(fp).get("project", {})
        if project.get("name") == "polymer":
            return list(project.get("dependencies", []))

    try:
        return list(metadata.requires("polymer") or [])
    except metadata.PackageNotFoundError:
        return []


def check_dependencies(reqs: list[str] | None = None):
    """
    Check that the installed dependencies satisfy the requirements of polymer

    Raises an ImportError listing the dependencies which are missing or whose
    version is not compatible.
    """
    problems = []
    for req in map(Requirement, requirements() if reqs is None else reqs):
        if req.marker is not None and not req.marker.evaluate({"extra": ""}):
            # optional dependency (extra) or other environment
            continue
        if not req.specifier:
            continue
        try:
            version = metadata.version(req.name)
        except metadata.PackageNotFoundError:
            problems.append(f"{req.name} is not installed (required: {req})")
            continue
        if not req.specifier.contains(version, prereleases=True):
            problems.append(f"{req.name} {version} is installed (required: {req})")

    if problems:
        raise ImportError(
            "Incompatible dependencies for polymer:\n"
            + "\n".join(f"  - {p}" for p in problems)
            + "\nPlease update your environment (see the installation section "
            "of README.md)"
        )
