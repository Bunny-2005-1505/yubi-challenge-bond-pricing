"""End-to-end run: sample term sheets -> prices/yields/risk, curve pricing, demand elasticity,
self-checks and a throughput benchmark. Writes outputs/results.json and outputs/benchmark.json."""
from __future__ import annotations
import hashlib, json, os, platform, random, sys, time
from datetime import date
from pathlib import Path

import numpy as np

from .batch import BondBatch
from .bond import Bond
from .calendar_utils import Calendar
from .curve import ZeroCurve, price_from_curve, z_spread
from .demand import fit_elasticity
from .pricing import analytics, compile_bond, price_from_yield, yield_from_price

ROOT = Path(__file__).resolve().parents[2]


def _d(s: str) -> date:
    return date.fromisoformat(s)


def load(path: Path):
    doc = json.loads(path.read_text())
    cal = Calendar(_d(h) for h in doc["holidays"])
    bonds = [(r, Bond(_d(r["issue"]), _d(r["maturity"]), r["coupon"], r["freq"], r["dc"],
                      r.get("bdc", "FOLLOWING"), r.get("eom", False))) for r in doc["bonds"]]
    return doc, cal, bonds


def price_sample(doc, cal, bonds):
    settle = _d(doc["settlement_date"])
    curve = ZeroCurve(doc["curve"]["tenors"], doc["curve"]["zeros"])
    rows = []
    for rec, b in bonds:
        cb = compile_bond(b, settle, cal)
        y = yield_from_price(cb, rec["clean_price"])
        a = analytics(cb, y)
        clean_chk, dirty_chk = price_from_yield(cb, y)
        assert abs(clean_chk - rec["clean_price"]) < 1e-8, rec["id"]      # round-trip invariant
        zs = z_spread(cb, curve, rec["clean_price"])
        rows.append({"id": rec["id"], "clean": round(a.clean, 6), "accrued": round(a.accrued, 6),
                     "dirty": round(a.dirty, 6), "ytm_pct": round(y * 100, 5),
                     "mod_dur": round(a.modified, 5), "macaulay": round(a.macaulay, 5),
                     "convexity": round(a.convexity, 5), "dv01": round(a.dv01, 6),
                     "yield_elasticity": round(a.yield_elasticity, 5),
                     "z_spread_bp": round(zs * 1e4, 3),
                     "settle_next_pay": str(next(p.pay_date for p in b.schedule(cal) if p.end > settle))})
    return rows


def demo_elasticity():
    rng = np.random.default_rng(42)                     # fixed seed => reproducible demo data
    p = rng.uniform(98, 102, 300)
    q = 5e6 * (p / 100) ** -2.2 * np.exp(rng.normal(0, 0.05, 300))
    r = fit_elasticity(p, q)
    return {"true_e": -2.2, "est_e": round(r.e, 4), "ci95": [round(x, 4) for x in r.ci95],
            "r2": round(r.r2, 4), "elastic": r.elastic,
            "note": "e<-1: price cut raises revenue (p*q)"}


def synth_bonds(n: int, seed: int = 1):
    r = random.Random(seed)
    dcs = ["30/360", "ACT/360", "ACT/365F", "ACT/ACT ISDA", "30E/360", "ACT/ACT ICMA"]
    return [Bond(date(2018, r.randint(1, 12), r.randint(1, 28)),
                 date(r.randint(2027, 2055), r.randint(1, 12), r.randint(1, 28)),
                 r.uniform(0.0, 0.12), r.choice([1, 2, 4, 12]), r.choice(dcs)) for _ in range(n)]


def benchmark(n_bonds=int(os.environ.get("BENCH_N", 20_000)), ticks=30):
    settle = date(2025, 6, 10)
    bonds = synth_bonds(n_bonds)
    t0 = time.perf_counter(); bb = BondBatch(bonds, settle); t_compile = time.perf_counter() - t0
    rng = np.random.default_rng(5)
    ys = rng.uniform(0.01, 0.15, n_bonds)
    bb.dirty(ys)                                           # warm-up
    lat = []
    for _ in range(ticks):
        ys = ys + rng.normal(0, 0.0005, n_bonds)           # market-data tick
        t = time.perf_counter(); bb.dirty(ys); lat.append(time.perf_counter() - t)
    t = time.perf_counter(); clean = bb.clean(ys); iy = bb.implied_yield(clean); t_solve = time.perf_counter() - t
    # scalar baseline on a sample
    m = 2000; cbs = [compile_bond(b, settle) for b in bonds[:m]]
    t = time.perf_counter()
    for c, y in zip(cbs, ys[:m]): price_from_yield(c, float(y))
    scalar_per = (time.perf_counter() - t) / m
    lat_ms = np.array(lat) * 1e3
    return {"n_bonds": n_bonds, "total_cashflows": bb.n_cashflows,
            "compile_us_per_bond": round(t_compile / n_bonds * 1e6, 1),
            "compile_s": round(t_compile, 3),
            "reprice_all_ms": {"p50": round(float(np.percentile(lat_ms, 50)), 2),
                               "p95": round(float(np.percentile(lat_ms, 95)), 2),
                               "p99": round(float(np.percentile(lat_ms, 99)), 2)},
            "throughput_prices_per_s": int(n_bonds / np.median(lat)),
            "implied_yield_all_s": round(t_solve, 3),
            "yield_roundtrip_max_abs_err": float(np.max(np.abs(iy - ys))),
            "scalar_baseline_us_per_price": round(scalar_per * 1e6, 2),
            "speedup_vs_scalar": round(scalar_per / (np.median(lat) / n_bonds), 1),
            "env": {"python": platform.python_version(), "numpy": np.__version__,
                    "cpu": platform.processor() or platform.machine(), "cores": os.cpu_count()}}


def main() -> int:
    out = ROOT / "outputs"; out.mkdir(exist_ok=True)
    doc, cal, bonds = load(ROOT / "data" / "sample_bonds.json")
    rows = price_sample(doc, cal, bonds)
    el = demo_elasticity()
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    (out / "results.json").write_text(json.dumps({"settlement": doc["settlement_date"], "bonds": rows,
                                                   "demand_elasticity": el, "results_sha256": digest}, indent=2))
    print(f"{'bond':<22}{'clean':>10}{'accr':>9}{'YTM%':>9}{'ModDur':>8}{'Cvx':>9}{'DV01':>8}{'zspd bp':>9}")
    for r in rows:
        print(f"{r['id']:<22}{r['clean']:>10.4f}{r['accrued']:>9.4f}{r['ytm_pct']:>9.4f}"
              f"{r['mod_dur']:>8.3f}{r['convexity']:>9.2f}{r['dv01']:>8.4f}{r['z_spread_bp']:>9.1f}")
    print("\ndemand elasticity:", el)
    print("results sha256:", digest[:16], "(identical on every run => deterministic)")
    bench = benchmark()
    (out / "benchmark.json").write_text(json.dumps(bench, indent=2))
    print("\nbenchmark:", json.dumps(bench, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
