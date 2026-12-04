# Problem 1 – High-Precision Bond Pricing Engine

- **Candidate Name:** Pinnu Hemanth Kumar
- **Institution:** Vellore Institute of Technology, AP
- **Roll Number:** 23BCE9034
- **GitHub Repository Link:** https://github.com/Bunny-2005-1505/yubi-challenge-bond-pricing
- - **Target Commit Hash:** d6d1150 (code frozen; later commits change only this file)

## 1. Problem Definition
Price fixed-income instruments deterministically and at high throughput from term sheets and market data, respecting day-count, schedule and calendar conventions, and quantify price sensitivity to yield and to demand.

## 2. Solution Approach with use case
User flow (desk): (1) load term sheets, calendar, zero curve, quotes; (2) engine builds schedules; (3) from a clean price it returns yield, accrued, dirty price, durations, convexity, DV01, z-spread; (4) for bulk repricing on a market tick, the portfolio is compiled once and repriced in one array pass; (5) RFQ fills feed an elasticity estimator showing whether a price cut raises revenue.
Trade-offs: float64 for speed, validated against a 50-digit Decimal reference (error < 1e-9) rather than Decimal everywhere. Yield maths uses unadjusted scheduled dates (street convention); adjusted dates only drive payment dates.

## 3. User Interface
CLI table plus `outputs/results.json` and `outputs/benchmark.json`. No GUI.

## 4. System Architecture & Technical Approach
Street formula: `P_dirty = Σ CF_i (1+y/f)^-(w+i)`, w = remaining fraction of the current period, `clean = dirty − accrued`. Conventions: ACT/360, ACT/365F, 30/360 US (Feb-end rules), 30E/360, ACT/ACT ISDA (leap-year split), ACT/ACT ICMA (period-relative); FOLLOWING / MODIFIED_FOLLOWING / PRECEDING; backward schedule generation with EOM and short-stub handling; zero-coupon support.
- **Yield solver:** price is strictly decreasing and convex in y, so the root is unique. Safeguarded Newton keeps a bracket and falls back to bisection, so it cannot diverge. Domain is y ≥ −50%.
- **Batch engine:** CSR layout (flat flows/times + offsets) and `np.add.reduceat`, giving a fixed summation order and therefore bitwise-reproducible output.
- **Curve:** log-linear discount-factor interpolation, flat-zero extrapolation; z-spread by bisection.
- **Elasticity:** constant-elasticity model ln q = a + e ln p by OLS with t-based 95% CI; flagged elastic only if the CI excludes −1.

## 5. Invariants, Concurrency & Edge Conditions
Invariants (all tested): price = par at y = coupon on a coupon date; price strictly decreasing and convex in y; yield↔price round-trip < 1e-9 over 300 random bonds; duration/convexity match finite differences; Macaulay = modified×(1+y/f); batch equals scalar to 1e-13; identical inputs give identical bytes and results hash; Decimal parity on 200 random bonds across all six conventions.
Edges: settlement on/after maturity or before issue, on a coupon date, last-day settlement, zero-coupon, Feb-29/EOM rolls, holiday rolls across month-end, short first stub, yields < −50%, non-positive or unattainable prices, no price variation in elasticity data. The engine is pure and immutable, so it is thread-safe without locks.

## 6. Empirical Benchmarks
Environment: Docker python:3.12-slim on a Windows host, NumPy 2.5.4, single-threaded. 20,000 seeded synthetic bonds (1.53M cash flows, mixed conventions, maturities 2027–2055), 30 ticks.
- Reprice all: p50 35.5 ms, p95 47.4 ms, p99 48.6 ms (~564k prices/s)
- Implied yield for all 20,000: 1.16 s, max round-trip error 9.1e-14
- Speedup vs scalar loop: 5.0x in Docker (1.8x native Windows, 10.6x Linux sandbox: platform dependent)
- Compile: 1,091 µs per bond
- Sample run: 8 bonds, hash fe2854fba27468af, identical on Windows, Docker and Linux
- Elasticity demo (seeded synthetic data, true e = −2.2): estimate −2.35, CI [−2.85, −1.86]
Baseline: synthetic data only.

## 7. Trade-Off Analysis & Scalability Limits
Trade-offs: CSR over a padded matrix (far cheaper on skewed cash-flow counts); float64 over Decimal; Python over a compiled language.
At 10x scale (200k bonds, ~15M cash flows) the **bottlenecks are schedule compilation (~3.6 min, pure-Python date maths) and the memory-bound `pow` kernel** (~0.35 s per reprice, ~12 s per yield solve; extrapolated from 20k bonds). Remediation: cache compiled schedules by term-sheet hash; shard across processes (engine is immutable); move compilation and the kernel to Rust/Numba; replace `pow` with incremental discount-factor multiplication.

## 8. AI Assistance Audit Log
Tool: Claude (Anthropic) via claude.ai for code, tests and drafting; all outputs run and verified locally and in Docker.
Flaws found and fixed:
1. **Padded (N,K) layout**: the first batch design padded every bond to the longest schedule (367 flows). Benchmarking showed 340 ms to reprice 100k bonds and 33 s for the yield solve; diagnosis: wasted work on skewed cash-flow counts. Fix: CSR layout (~6x cheaper per bond to reprice, ~17x for the yield solve).
2. **Yield bracket overflow**: lower bound −f+1e-9 made `(1+y/f)^-t` overflow; a random-bond test crashed. Fix: explicit −50% yield floor, with a clear error for unattainable prices.
3. **Wrong constant**: AI-supplied "textbook" price 107.79451 was incorrect; an independent Decimal closed form gives 107.7945811428. The engine was right; the test was fixed.
4. **Bad test assumption**: ACT/ACT ISDA over a calendar year is not exactly 1.0 (leap weighting). Test corrected, not code.