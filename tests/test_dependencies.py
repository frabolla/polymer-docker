"""
Runtime check of the versions of the dependencies (polymer.dependencies)
"""
import pytest
from packaging.requirements import Requirement

from polymer.dependencies import check_dependencies, requirements


def test_requirements():
    # read from pyproject.toml: the HYGEOS packages have a version specifier
    names = {Requirement(r).name for r in requirements()}
    assert {"hygeos-core", "eoread", "eotools"} <= names


def test_check():
    check_dependencies()


@pytest.mark.parametrize("reqs", [
    ["eoread>=99"],
    ["eoread<1"],
    ["hygeos-core[numba]>=99"],
    ["package-that-does-not-exist>=1.0"],
])
def test_incompatible(reqs):
    with pytest.raises(ImportError, match="Incompatible dependencies"):
        check_dependencies(reqs)


@pytest.mark.parametrize("reqs", [
    ["numpy"],                                 # no version specifier
    ["eoread>=2.0.0"],
    ['eoread>=99; extra == "msi"'],            # optional dependency
    ['eoread>=99; python_version < "3.0"'],    # other environment
])
def test_compatible(reqs):
    check_dependencies(reqs)
