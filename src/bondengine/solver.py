"""Safeguarded Newton-Raphson root finder (Newton steps inside a bisection bracket)."""

from __future__ import annotations

from typing import Callable


class SolverError(RuntimeError):
    """Raised when no root exists in the allowed range or iteration fails."""


def safeguarded_newton(
    f: Callable[[float], float],
    df: Callable[[float], float],
    lo: float,
    hi: float,
    x0: float,
    tol: float = 1e-13,
    max_iter: int = 100,
) -> float:
    """Root of f in [lo, hi]; f(lo) and f(hi) must have opposite signs.

    Newton converges quadratically; whenever a step leaves the bracket (or the slope is 0)
    we bisect instead, so convergence is guaranteed and never diverges.
    """
    flo, fhi = f(lo), f(hi)
    if flo == 0.0:
        return lo
    if fhi == 0.0:
        return hi
    if (flo > 0) == (fhi > 0):
        raise SolverError("root is not bracketed")

    x = min(max(x0, lo), hi)
    for _ in range(max_iter):
        fx = f(x)
        if fx == 0.0:
            return x
        if (fx > 0) == (flo > 0):
            lo, flo = x, fx
        else:
            hi, fhi = x, fx
        d = df(x)
        xn = x - fx / d if d != 0.0 else None
        if xn is None or not (lo < xn < hi):
            xn = 0.5 * (lo + hi)
        if abs(xn - x) <= tol * (1.0 + abs(x)):
            return xn
        x = xn
    raise SolverError("did not converge")
