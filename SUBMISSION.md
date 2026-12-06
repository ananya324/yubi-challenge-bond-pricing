# Problem 1 – High-Precision Bond Pricing Engine

**Candidate Name:** [Ananya Sanodiya]
**Institution & Roll Identifier:**[ VIT - Bhopal (23BCY10131)]
**GitHub Repository Link:**[ https://github.com/ananya324/yubi-bond-pricing]
**Target Commit Hash:**[ a381d2e7f980c846a1f0c7378046480581036fa0]

## 1. Problem Definition
Build a deterministic, high-throughput engine that turns a bond term sheet plus market data into prices and risk: coupon schedules with business-day rules, day-count fractions, accrued interest, price↔yield conversion, rate sensitivities, curve valuation, and price elasticity of demand for primary issuance (book-building).

## 2. Solution Approach with Use-Case
**User flow**
1. Describe bonds in JSON (term sheet, quote as yield or clean price), plus a zero curve and order book.
2. Engine builds a cached cash-flow schedule per bond.
3. Returns clean/dirty price, accrued interest, yield-to-maturity.
4. Adds duration, convexity, DV01, z-spread.
5. From the order book, estimates elasticity and the price/yield where the issue size clears.

*Use-case:* a 9.25% annual corporate quoted at 101.20 clean → YTM 8.6148%, DV01 0.0205, z-spread 218 bp.

**Trade-offs**
- float64 maths, Decimal HALF_UP rounding only at output: fast, exact where it matters.
- Safeguarded Newton with bisection fallback: quadratic speed, guaranteed convergence.
- Standard library only: no dependency risk, but slower than NumPy/Rust at extreme scale.

## 3. User Interface Design
Command-line table plus `output/results.csv`; no GUI (a pricing core serves other systems).

## 4. System Architecture & Technical Approach
**Formulation.** m = compounding periods per year, A_i = cash flows, w = fraction of current period left:
dirty(y) = Σ A_i·(1+y/m)^−(w+i); clean = dirty − accrued; accrued = coupon × elapsed fraction of period.
Duration, convexity, DV01 use closed-form derivatives. Z-spread solves Σ A_i·e^−(z(t)+s)t = dirty. Demand is Q = A·P^e; log-log OLS gives elasticity e; clearing price = (size/A)^(1/e).

**Design**
- Frozen dataclasses and tuples: immutable, hashable.
- `lru_cache` on schedules; `PricingContext` precomputes exponents once, so the solver evaluates a short sum.
- Schedules generated backward from maturity (no 31st→30th drift); payment dates roll, accrual stays unadjusted; short first coupons pro-rated.
- Six day counts: ACT/365F, ACT/360, 30/360, 30E/360, ACT/ACT ISDA and ICMA.
- Ordered batch API with optional process pool.

## 5. Invariants, Concurrency & Edge Conditions
**Invariants (103 automated tests)**
- Par: yield = coupon on any coupon date → price 100 (all day counts × 4 frequencies).
- Dirty = clean + accrued; accrued in [0, coupon), zero on coupon dates.
- Price strictly decreasing and convex in yield.
- Yield→price→yield error < 1e-10; analytic risk matches finite differences.
- Independent anchor: 10y 5% semi at 4% = 108.1757.
- Identical results across runs and serial vs parallel.
- Bad input becomes an error row, never a crash.

**Edge cases tested:** leap years, EOM, holiday/weekend rolls, short first coupon, zero-coupon, near-maturity, negative yields, distressed price 1.0, impossible prices, bad settlement dates, malformed bonds/curves, degenerate order books.

## 6. Empirical Benchmarks & Performance Metrics
Environment: Python 3.13, Linux x86-64, 2 vCPU shared VM. Data: 20,000 synthetic bonds (seed 42; 1–30y; annual to monthly; all day counts; holidays), valuation 2026-12-07.

| Measure | Result |
|---|---|
| Yield→price+risk, cold | 3,645/s; p50 130 µs, p99 1,170 µs |
| Yield→price+risk, warm | 19,393/s; p50 33 µs, p99 234 µs |
| Price→yield+risk, warm | 8,694/s; p50 70 µs, p99 556 µs |
| Round-trip max error | 3.4e-11 bp |
| 2 processes | 7,040/s (1.93× serial), bit-identical |
| Errors / determinism | 0 / same SHA-256 digest on rerun |

Single runs; figures vary a few percent. Smoke-scale, not a statistical study.

## 7. Trade-Off Analysis & Scalability Limits
- Memory vs speed: cache holds 65,536 schedules; pure Python favours readability over raw speed.
- **Measured bottleneck:** schedule generation is 84% of cold time. At 10× (200k bonds) cold costs about 55 s per core versus about 10 s warm. Remediation: persist precomputed schedules (term sheets are immutable), vectorise date generation, shard by bond ID across processes, and move the pricing sum to NumPy or Rust.
- Not modelled: ex-coupon periods, amortisation, floaters, options, 30/360 February rules.

## 8. AI Assistance Audit Log
**Tool:** Claude Sonnet 5.5 (Anthropic) drafted code, tests and documents; I reviewed and ran everything.

**Flawed output caught by tests**
1. A generated test asserted modified duration < Macaulay duration. False for negative yields: ModDur = MacDur/(1+y/m) > MacDur when y < 0. The y = −1% case exposed it; the test now asserts the definition.
2. Expected accrued one day before a coupon was written as 4·179/181. Recounting gave 180 of 181 days; the engine was right.
3. A test expected clean price 0 to be rejected, but dirty = clean + accrued > 0 is valid. It now rejects dirty = 0.

All three were wrong assumptions in AI-written tests, not engine bugs.
