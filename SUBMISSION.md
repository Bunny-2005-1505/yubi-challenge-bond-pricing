# Problem 1 – High-Precision Bond Pricing Engine
**Candidate Name:** PINNU HEMANTH KUMAR
**Institution & Roll Identifier:** VELLORE INSTITUTE OF TECHNOLOGY - AP & 23BCE9034
**GitHub Repository Link:** https://github.com/Bunny-2005-1505/yubi-challenge-bond-pricing
**Target Commit Hash:** [SHA]

## 1. Problem Definition
Price fixed-income instruments deterministically and at high throughput from term sheets and market data, respecting day-count, schedule and calendar conventions, and quantify price sensitivity to yield and to demand.

## 2. Solution Approach with use case
User flow (desk): (1) load term sheets, calendar, zero curve, quotes; (2) engine builds schedules; (3) given a clean price it returns yield, accrued, dirty price, Macaulay/modified duration, convexity, DV01, z-spread; (4) for bulk repricing on a market tick, the portfolio is compiled once and repriced in a single array pass; (5) RFQ fills are fed to an elasticity estimator that says whether a price cut raises revenue.
Trade-offs: float64 for speed, validated against a 50-digit Decimal reference (error < 1e-9) rather than Decimal everywhere. Yield maths uses unadjusted scheduled dates (street convention); adjusted dates only drive payment dates.

## 3. User Interface
CLI table plus `outputs/results.json` and `outputs/benchmark.json`. No GUI.

## 4. System Architecture & Technical Approach
Street formula: `P_dirty = Σ CF_i (1+y/f)^-(w+i)`, w = remaining fraction of the current period, `clean = dirty − accrued`. Conventions: ACT/360, ACT/365F, 30/360 US (with Feb-end rules), 30E/360, ACT/ACT ISDA (leap-year split), ACT/ACT ICMA (period-relative); FOLLOWING / MODIFIED_FOLLOWING / PRECEDING; backward schedule generation with EOM and short-stub handling; zero-coupon support.
- **Yield solver:** price is strictly decreasing and convex in y, so the root is unique. Safeguarded Newton keeps a bracket and falls back to bisection, so it cannot diverge. Domain is y ≥ −50%.
- **Batch engine:** CSR layout (flat flows/times + offsets) and `np.add.reduceat`, giving a fixed summation order and therefore bitwise-reproducible output.
- **Curve:** log-linear discount-factor interpolation, flat-zero extrapolation; z-spread by bisection.
- **Elasticity:** constant-elasticity model ln q = a + e ln p by OLS with t-based 95% CI; flagged elastic only if the CI excludes −1.

## 5. Invariants, Concurrency & Edge Conditions
Invariants (all tested): price = par at y = coupon on a coupon date; price strictly decreasing and convex in y; yield↔price round-trip < 1e-9 over 300 random bonds; modified duration/convexity match central finite differences; Macaulay = modified×(1+y/f); batch equals scalar to 1e-13; identical inputs give identical bytes and an identical results hash; Decimal parity holds on 200 random bonds across all six conventions.
Edges: settlement on/after maturity or before issue, settlement on a coupon date, last-day settlement, zero-coupon, Feb-29/EOM rolls, holiday rolls across month-end, short first stub, yields < −50%, non-positive prices, unattainable prices, no price variation in elasticity data. The engine is pure and immutable, so it is thread-safe without locks.

## 6. Empirical Benchmarks
Environment: Docker (python:3.12-slim, Linux container on Windows host), NumPy 2.5.4, x86_64, single-threaded code. 20,000 synthetic bonds (seeded; 1.53M cash flows; random day-counts, frequencies, maturities 2027–2055), 30 market ticks.
- Reprice all: p50 35.5 ms, p95 47.4 ms, p99 48.6 ms (~564k prices/s)
- Implied yield for all 20,000: 1.16 s, max round-trip error 9.1e-14
- Speedup vs scalar Python loop: 5.0x (measured 1.8x native Windows, 10.6x on a Linux sandbox, so the gain depends on platform and load)
- Compile: 1,091 µs per bond
- Sample run: 8 bonds, hash fe2854fba27468af, identical on Windows, Docker and Linux
- Elasticity demo (seeded synthetic data, true e = −2.2): estimate −2.35, CI [−2.85, −1.86]
Baseline: synthetic bonds/yields; no real market data.

## 7. Trade-Off Analysis & Scalability Limits
Trade-offs: CSR is less convenient than a padded matrix but far cheaper on skewed cash-flow counts; float64 over Decimal; Python over a compiled language.
At 10x scale (200k bonds, ~15M cash flows), the **bottlenecks are schedule compilation (~3.6 min single-threaded, from pure-Python date maths) and the memory-bound `pow` kernel** (~0.35 s per full reprice, ~12 s for the implied-yield solve; extrapolated from 20k-bond measurements). Remediation: cache compiled schedules keyed by (term-sheet hash, settle date); shard bonds across processes (the engine is immutable, so no locking); move schedule generation and the pricing kernel to Rust/Numba; replace `pow` with incremental discount-factor multiplication.

## 8. AI Assistance Audit Log
Tool: [CONFIRM: Claude via claude.ai].
Flaws found and fixed during construction:
1. **Padded (N,K) layout**: the first batch design padded every bond to the longest schedule (367 flows). Benchmarking showed 340 ms to reprice 100k bonds and 33 s for the yield solve; diagnosis: wasted work on skewed cash-flow counts. Fix: CSR layout (measured: ~6x cheaper per bond to reprice, ~17x cheaper per bond for the yield solve).
2. **Yield bracket overflow**: lower bound −f+1e-9 made `(1+y/f)^-t` overflow; a random-bond test crashed. Fix: explicit −50% yield floor, with a clear error for unattainable prices.
3. **Wrong constant**: AI-supplied "textbook" price 107.79451 was incorrect. Independent Decimal closed form gives 107.7945811428. The engine was right; the test was fixed.
4. **Bad test assumption**: ACT/ACT ISDA over a calendar year is not exactly 1.0 (leap weighting). Test corrected, not code.
