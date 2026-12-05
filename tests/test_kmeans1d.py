"""
Regression tests: the compiled kmeans1d_c must return bit-identical labels to
the numpy reference implementation kmeans1d (same optimum, same tie-breaking).
"""
import numpy as np
import pytest

from polymer.kmeans1d import kmeans1d_c
from polymer.postprocess_olci import kmeans1d


def _datasets(rng):
    """One sample of each distribution family used in development"""
    n = int(rng.integers(8, 3000))
    kind = int(rng.integers(0, 8))
    if kind == 0:
        return rng.uniform(size=n)
    if kind == 1:  # well separated gaussians
        c = rng.integers(0, 4, size=n)
        return c*3 + rng.normal(scale=0.5, size=n)
    if kind == 2:  # overlapping gaussians
        c = rng.integers(0, 4, size=n)
        return c*1.2 + rng.normal(size=n)
    if kind == 3:  # heavy ties (integers)
        return rng.integers(0, 6, size=n).astype(float)
    if kind == 4:  # few distinct values (> k)
        return np.repeat(rng.uniform(size=12), n//12 + 1)[:n]
    if kind == 5:  # lognormal (heavy tail)
        return rng.lognormal(size=n)
    if kind == 6:  # step + noise, plateau-heavy
        return np.where(rng.random(size=n) < 0.7, 0.31, rng.normal(size=n))
    return np.repeat(rng.uniform(size=n//4), 4)[:n]  # duplicate blocks


@pytest.mark.parametrize('seed', range(20))
def test_kmeans1d_c_matches_reference(seed):
    rng = np.random.default_rng(seed)
    for _ in range(10):
        v = _datasets(rng)
        lab_r = kmeans1d(v, k=8)
        lab_c = kmeans1d_c(v, k=8)
        assert lab_c.dtype == lab_r.dtype
        np.testing.assert_array_equal(lab_c, lab_r)


def test_kmeans1d_c_few_distinct_values():
    """<= k distinct values: one cluster per distinct value"""
    v = np.array([3.0, 1.0, 3.0, 2.0, 1.0, 3.0, 2.0, 1.0])
    lab_r = kmeans1d(v, k=8)
    lab_c = kmeans1d_c(v, k=8)
    np.testing.assert_array_equal(lab_c, lab_r)
    # labels in ascending order of the values
    assert list(lab_r) == [2, 0, 2, 1, 0, 2, 1, 0]


def test_kmeans1d_c_errors():
    with pytest.raises(ValueError):
        kmeans1d_c(np.ones(5), k=8)
    with pytest.raises(ValueError):
        kmeans1d_c(np.ones((2, 3)).ravel().reshape(2, -1), k=8)
