# Problem 1 – High-Precision Bond Pricing Engine

Deterministic bond pricing: term-sheet conventions, day-counts, business-day calendars, cash-flow
schedules (incl. stubs / EOM), price<->yield, duration/convexity/DV01, zero-curve pricing + z-spread,
price elasticity of demand, and a vectorised batch engine.

## Run (one command, ~15 s on 1 core)
```
make run          # docker build + run on data/sample_bonds.json
make run-local    # same without Docker (needs: pip install -r requirements.txt)
make test         # 36 tests
```
Outputs: console table + `outputs/results.json` (with SHA-256 of results) + `outputs/benchmark.json`.
Set `BENCH_N=100000` for a larger benchmark (compile step then takes ~1 min).

## Execution flow
```
term sheet (Bond) --schedule()--> Periods (unadjusted accrual dates, adjusted pay dates, coupons)
   --compile_bond(settle)--> CompiledBond (times in periods, flows, accrued)      [once per bond/settle]
   --> price_from_yield / yield_from_price / analytics                            [scalar, exact]
   --> BondBatch (CSR arrays) --> dirty / implied_yield / modified_duration       [vectorised]
market data: ZeroCurve (log-linear DF) --> price_from_curve / z_spread
order flow:  fit_elasticity (log-log OLS + 95% CI)
```
## Layout
`src/bondengine/{daycount,calendar_utils,bond,pricing,batch,curve,demand}.py`, `tests/`, `data/`.
