"""Throughput / latency benchmark on a deterministic synthetic book of bonds."""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import random
import statistics
import sys
import time
from datetime import date, timedelta

from .batch import evaluate, evaluate_many
from .bdc import BusinessDayConvention, Calendar
from .bond import Bond
from .cashflows import build_cashflows
from .daycount import DayCount
from .schedule import add_months

VALUATION = date(2026, 12, 7)
_DAYCOUNTS = list(DayCount)
_FREQS = [1, 2, 2, 4, 12]
_BDCS = [BusinessDayConvention.FOLLOWING, BusinessDayConvention.MODIFIED_FOLLOWING]


def generate_items(n: int, seed: int = 42) -> list:
    """n (bond, settle, 'yield', y) items. Same seed -> identical book on every machine."""
    rng = random.Random(seed)
    cal = Calendar(frozenset({date(2026, 12, 25), date(2027, 1, 26)}))
    items = []
    while len(items) < n:
        issue = VALUATION - timedelta(days=rng.randint(0, 3000))
        maturity = add_months(issue, 12 * rng.randint(1, 30) + 6 * rng.randint(0, 1))
        if maturity <= VALUATION + timedelta(days=30):
            continue
        freq = rng.choice(_FREQS)
        coupon = round(rng.uniform(0.04, 0.13) / 0.0025) * 0.0025
        bond = Bond(
            bond_id=f"SYN-{len(items):06d}",
            issue_date=issue,
            maturity_date=maturity,
            coupon_rate=coupon,
            frequency=freq,
            day_count=rng.choice(_DAYCOUNTS),
            bdc=rng.choice(_BDCS),
            calendar=cal,
            eom=rng.random() < 0.3,
        )
        items.append((bond, VALUATION, "yield", rng.uniform(0.04, 0.14)))
    return items


def _percentiles(ns: list) -> dict:
    ns = sorted(ns)
    pick = lambda q: ns[min(len(ns) - 1, int(q * len(ns)))] / 1e3  # noqa: E731  (microseconds)
    return {"p50": pick(0.50), "p95": pick(0.95), "p99": pick(0.99)}


def _timed_pass(items: list):
    lat, results = [], []
    t0 = time.perf_counter()
    for it in items:
        a = time.perf_counter_ns()
        results.append(evaluate(it))
        lat.append(time.perf_counter_ns() - a)
    return results, lat, time.perf_counter() - t0


def _digest(results: list) -> str:
    h = hashlib.sha256()
    for r in results:
        h.update(f"{r.bond_id}|{r.clean!r}|{r.ytm!r}|{r.dv01!r}|{r.error}".encode())
    return h.hexdigest()[:16]


def run(n: int = 20000, seed: int = 42, workers: int = 2) -> dict:
    items = generate_items(n, seed)
    print(f"\nBenchmark: {n:,} synthetic bonds, seed={seed}")
    print(f"Environment: Python {sys.version.split()[0]} | {platform.system()} {platform.machine()} | {os.cpu_count()} CPU(s)")

    build_cashflows.cache_clear()
    res_a, lat_a, t_a = _timed_pass(items)  # cold: schedule + price + risk
    errs = sum(1 for r in res_a if r.error)
    p = _percentiles(lat_a)
    print(f"  yield -> price + risk (cold cache): {n / t_a:>9,.0f} bonds/s | p50 {p['p50']:.0f} us  p95 {p['p95']:.0f} us  p99 {p['p99']:.0f} us | errors {errs}")

    _, lat_w, t_w = _timed_pass(items)  # same operation, schedules now cached
    pw = _percentiles(lat_w)
    print(f"  yield -> price + risk (warm cache): {n / t_w:>9,.0f} bonds/s | p50 {pw['p50']:.0f} us  p95 {pw['p95']:.0f} us  p99 {pw['p99']:.0f} us")

    build_cashflows.cache_clear()
    t0 = time.perf_counter()
    for it in items:
        build_cashflows(it[0])
    t_sched = time.perf_counter() - t0  # leaves the cache warm again for the next pass
    print(f"  schedule generation alone: {t_sched:.2f} s = {t_sched / t_a:.0%} of the cold pass ({t_a:.2f} s)")

    # Warm pass solves yield back from the clean price (round-trip accuracy test).
    back = [(b, s, "clean_price", r.clean) for (b, s, _, _), r in zip(items, res_a) if not r.error]
    res_b, lat_b, t_b = _timed_pass(back)
    pb = _percentiles(lat_b)
    print(f"  clean price -> yield + risk (warm): {len(back) / t_b:>9,.0f} bonds/s | p50 {pb['p50']:.0f} us  p95 {pb['p95']:.0f} us  p99 {pb['p99']:.0f} us")

    max_err_bp = max(abs(rb.ytm - it[3]) for rb, it in zip(res_b, [i for i, r in zip(items, res_a) if not r.error]) if not rb.error) * 1e4
    print(f"  yield round-trip max |error|: {max_err_bp:.2e} bp")

    res_a2 = [evaluate(i) for i in items]
    same = _digest(res_a) == _digest(res_a2)
    print(f"  determinism: run1 {_digest(res_a)} == run2 {_digest(res_a2)} -> {same}")

    out = {"n": n, "cold_per_s": n / t_a, "warm_per_s": len(back) / t_b, "p": p, "pb": pb,
           "max_err_bp": max_err_bp, "deterministic": same, "errors": errs}

    if workers > 1:
        build_cashflows.cache_clear()
        t0 = time.perf_counter()
        res_p = evaluate_many(items, workers=workers)
        t_p = time.perf_counter() - t0
        ident = _digest(res_p) == _digest(res_a)
        print(f"  {workers} worker processes: {n / t_p:>9,.0f} bonds/s ({t_a / t_p:.2f}x vs 1 worker) | identical to serial: {ident}")
        out.update({"parallel_per_s": n / t_p, "speedup": t_a / t_p, "parallel_identical": ident})
    print(f"  median per-bond latency (cold): {statistics.median(lat_a) / 1e3:.0f} us")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    run(a.n, a.seed, a.workers)


if __name__ == "__main__":
    main()
