"""Command-line demo: price a JSON book of bonds, print a table, write output/results.csv."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from .batch import evaluate_many
from .curve import z_spread_from_clean
from .demand import classify, clearing_price, clearing_yield, estimate_elasticity
from .loader import load_market
from .pricing import PricingContext, round_half_up


def run(path: str, out_dir: str = "output", workers: int = 1) -> list:
    market = load_market(path)
    settle = market["valuation_date"]
    bonds = {b.bond_id: b for b, _, _ in market["items"]}
    results = evaluate_many(((b, settle, k, v) for b, k, v in market["items"]), workers=workers)

    rows = []
    print(f"\nValuation / settlement date: {settle}\n")
    header = f"{'Bond':<26}{'Clean':>10}{'Accrued':>9}{'Dirty':>10}{'YTM %':>8}{'ModDur':>8}{'Convex':>9}{'DV01':>8}{'Z-sprd bp':>10}"
    print(header)
    print("-" * len(header))
    for r in results:
        if r.error:
            print(f"{r.bond_id:<26}ERROR  {r.error}")
            rows.append({"bond_id": r.bond_id, "error": r.error})
            continue
        z_bp = None
        if market["curve"] is not None:
            z_bp = z_spread_from_clean(bonds[r.bond_id], settle, market["curve"], r.clean) * 1e4
        print(
            f"{r.bond_id:<26}{r.clean:>10.4f}{r.accrued:>9.4f}{r.dirty:>10.4f}"
            f"{r.ytm * 100:>8.4f}{r.mod_dur:>8.3f}{r.convexity:>9.2f}{r.dv01:>8.4f}"
            f"{(f'{z_bp:.1f}' if z_bp is not None else '-'):>10}"
        )
        rows.append(
            {
                "bond_id": r.bond_id,
                "clean": round_half_up(r.clean, 4),
                "accrued": round_half_up(r.accrued, 4),
                "dirty": round_half_up(r.dirty, 4),
                "ytm_pct": round_half_up(r.ytm * 100, 4),
                "macaulay_duration": round_half_up(r.mac_dur, 4),
                "modified_duration": round_half_up(r.mod_dur, 4),
                "convexity": round_half_up(r.convexity, 4),
                "dv01": round_half_up(r.dv01, 6),
                "z_spread_bp": None if z_bp is None else round_half_up(z_bp, 2),
                "error": "",
            }
        )

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fields = ["bond_id", "clean", "accrued", "dirty", "ytm_pct", "macaulay_duration",
              "modified_duration", "convexity", "dv01", "z_spread_bp", "error"]
    with open(out / "results.csv", "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nWrote {out / 'results.csv'}")

    ob = market["orderbook"]
    if ob:
        fit = estimate_elasticity([tuple(o) for o in ob["orders"]])
        px = clearing_price(fit, ob["issue_size"])
        bond = bonds[ob["bond_id"]]
        y = clearing_yield(PricingContext.build(bond, settle), fit, ob["issue_size"])
        print(f"\nDemand analysis for {ob['bond_id']} (order book, {fit.n} price levels)")
        print(f"  elasticity e = {fit.elasticity:.3f} ({classify(fit.elasticity)}), R^2 = {fit.r_squared:.4f}")
        print(f"  issue size {ob['issue_size']} clears at clean price {px:.4f}  ->  yield {y * 100:.4f}%")
    return results


def main() -> None:
    p = argparse.ArgumentParser(description="Bond pricing engine demo")
    p.add_argument("--input", default="data/sample_bonds.json")
    p.add_argument("--out", default="output")
    p.add_argument("--workers", type=int, default=1)
    args = p.parse_args()
    run(args.input, args.out, args.workers)


if __name__ == "__main__":
    main()
