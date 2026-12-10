# cython: boundscheck=False, initializedcheck=False, cdivision=True
import numpy as np
cimport numpy as np
from libc.stdint cimport int64_t
from libc.stdlib cimport malloc, free


cdef double INF = 1e308


cdef void dandc(int j, int iLo, int iHi, int optL, int optH,
                const double* P, const double* Q, const double* prev,
                double* cur, int* arg) noexcept nogil:
    """
    Divide-and-conquer evaluation of one DP row.

    For every i in [iLo, iHi] find the s in [optL, optH] (clamped to
    [j-1, i-1]) that minimizes prev[s] + SSE(vs[s:i]); monotonicity of the
    argmin makes this exact and O(n log n) per row.  Ties go to the lowest
    s (strict '<'), matching np.argmin.
    """
    cdef int mid, sLo, sHi, s, im, m
    cdef double best, val, p, pmid, qmid

    if iLo > iHi:
        return
    mid = (iLo + iHi)//2
    sLo = optL
    if sLo < j - 1:
        sLo = j - 1
    sHi = mid - 1
    if sHi > optH:
        sHi = optH

    pmid = P[mid]
    qmid = Q[mid]
    best = INF
    im = sLo
    for s in range(sLo, sHi + 1):
        m = mid - s
        p = pmid - P[s]
        val = prev[s] + (qmid - Q[s]) - p*p/m
        if val < best:
            best = val
            im = s

    cur[mid] = best
    arg[mid] = im

    dandc(j, iLo, mid - 1, optL, im, P, Q, prev, cur, arg)
    dandc(j, mid + 1, iHi, im, optH, P, Q, prev, cur, arg)


def kmeans1d_c(values, int k=8):
    """
    Optimal 1-D k-means clustering (compiled version of kmeans1d).

    Returns one integer cluster label per input value. Labels are assigned in
    ascending order of the values: cluster 0 holds the lowest values.

    Same algorithm, same label convention and same tie-breaking as
    polymer.postprocess_olci.kmeans1d (divide-and-conquer dynamic
    programming over the sorted values), so the two implementations return
    bit-identical labels for any input; this compiled version just evaluates
    the recurrence in C instead of with one numpy call per divide-and-conquer
    node, which makes it O(n log n) without the per-node Python overhead.

    When there are no more than `k` distinct values, each distinct value is
    assigned its own cluster.
    """
    cdef np.ndarray v = np.asarray(values, dtype='float64')
    if v.ndim != 1:
        raise ValueError('kmeans1d expects a 1-D array')
    cdef Py_ssize_t n = v.shape[0]
    if n < k:
        raise ValueError('kmeans1d: need at least k=%d values, got %d' % (k, n))

    order = np.argsort(v, kind='stable')
    inv = np.empty(n, dtype=np.intp)
    inv[order] = np.arange(n)
    vs = v[order]

    ku = np.unique(vs)
    if ku.size <= k:
        # one cluster per distinct value (labels in ascending value order)
        return np.searchsorted(ku, vs)[inv]

    P = np.concatenate(([0.], np.cumsum(vs)))
    Q = np.concatenate(([0.], np.cumsum(vs*vs)))

    cdef np.ndarray[double, ndim=1] Pt = <np.ndarray[double, ndim=1]>P
    cdef np.ndarray[double, ndim=1] Qt = <np.ndarray[double, ndim=1]>Q
    cdef const double* Pp = &Pt[0]
    cdef const double* Qp = &Qt[0]

    cdef double* prev = <double*>malloc((n + 1)*sizeof(double))
    cdef double* cur = <double*>malloc((n + 1)*sizeof(double))
    cdef int* arg = <int*>malloc((n + 1)*sizeof(int))
    cdef int* cut = <int*>malloc(k*(n + 1)*sizeof(int))
    cdef int i, j
    cdef double* tmp

    for i in range(n + 1):
        prev[i] = INF
    prev[0] = 0.0

    for j in range(1, k + 1):
        for i in range(n + 1):
            cur[i] = INF
        with nogil:
            dandc(j, j, n, j - 1, n - 1, Pp, Qp, prev, cur, arg)
        for i in range(n + 1):
            cut[(j - 1)*(n + 1) + i] = arg[i]
        # swap prev and cur
        tmp = prev
        prev = cur
        cur = tmp

    # backtrack the (k-1) internal boundaries of the optimal partition
    cdef int* bnd = <int*>malloc((k + 1)*sizeof(int))
    bnd[k] = n
    for j in range(k, 1, -1):
        bnd[j - 1] = cut[(j - 1)*(n + 1) + bnd[j]]

    # labels of the sorted values: lab_s[i] = #{j : bnd[j] <= i}
    # (bnd is non-decreasing, so a single pointer walk equals
    #  np.searchsorted(bnd[1:k], arange(n), side='right'))
    cdef np.ndarray[int64_t, ndim=1] lab_s = np.empty(n, dtype='int64')
    cdef int64_t* ls = &lab_s[0]
    cdef int jj = 0
    for i in range(n):
        while jj < k - 1 and bnd[jj + 1] <= i:
            jj += 1
        ls[i] = jj

    out = lab_s[inv]

    free(prev)
    free(cur)
    free(arg)
    free(cut)
    free(bnd)
    return out
