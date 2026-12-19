"""Upstream or local? E. coli at the dock against local rain and river flow.

Reads the published dataset and the saved USGS daily flows, prints every
number, and writes data/source-check.json for the site build.

    .venv/bin/python analysis/source_check.py

No third-party packages: Spearman uses average ranks for ties, and its
two-sided p-value uses the t approximation (the same method as
scipy.stats.spearmanr), with a permutation p-value printed alongside.
"""
import csv
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAUGES = {"01389500": "Little Falls", "01391500": "Saddle"}


# ---------- statistics ----------

def ranks(xs):
    """Average ranks, 1-based; tied values share the mean of their positions."""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def pearson(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    return sab / math.sqrt(saa * sbb)


def betacf(a, b, x):
    """Continued fraction for the incomplete beta function (Numerical Recipes)."""
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / d if abs(d) > 1e-300 else 1e300
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        d = 1 / d if abs(d) > 1e-300 else 1e300
        c = 1 + aa / c if abs(1 + aa / c) > 1e-300 else 1e-300
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        d = 1 / d if abs(d) > 1e-300 else 1e300
        c = 1 + aa / c if abs(1 + aa / c) > 1e-300 else 1e-300
        de = d * c
        h *= de
        if abs(de - 1) < 1e-12:
            break
    return h


def betainc(a, b, x):
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lbt) * betacf(a, b, x) / a
    return 1 - math.exp(lbt) * betacf(b, a, 1 - x) / b


def spearman(x, y, perms=100_000, seed=1):
    """Spearman rho, two-sided t-approximation p, and a permutation p."""
    rx, ry = ranks(x), ranks(y)
    rho = pearson(rx, ry)
    n = len(x)
    df = n - 2
    if abs(rho) >= 1:
        p_t = 0.0
    else:
        t = rho * math.sqrt(df / (1 - rho * rho))
        p_t = betainc(df / 2, 0.5, df / (df + t * t))   # two-sided Student t
    rng = random.Random(seed)
    ry2 = ry[:]
    hits = 0
    for _ in range(perms):
        rng.shuffle(ry2)
        if abs(pearson(rx, ry2)) >= abs(rho) - 1e-12:
            hits += 1
    return {"rho": rho, "p": p_t, "p_perm": (hits + 1) / (perms + 1), "n": n}


def gmean(vals):
    return math.exp(sum(math.log(v) for v in vals) / len(vals))


# ---------- grouping, as the user specified ----------

def rain_class(r):
    return "dry" if r < 0.25 else ("between" if r < 0.5 else "wet")


def tide_direction(stage):
    s = stage.lower()
    if "ebb" in s:                       # first: "low, ebbing; water level elevated by flooding"
        return "falling"
    if "flood" in s or "rising" in s:
        return "rising"
    return "high/slack"


# ---------- data ----------

def load():
    rows = list(csv.DictReader(open(ROOT / "data" / "rutherford-reach-wq-2026.csv")))
    usgs = json.loads((ROOT / "data" / "usgs-discharge-2026.json").read_text())
    samples = []
    for r in rows:
        if r["characteristic_name"] != "Escherichia coli" or r["activity_type"] != "field sample":
            continue
        d = r["activity_start_date"]
        s = {"date": d, "time": r["activity_start_time"], "tide_stage": r["tide_stage"],
             "ecoli": float(r["result_value"]), "rain": float(r["antecedent_rain_48h_in"])}
        for code, short in GAUGES.items():
            day = usgs["sites"][code]["daily"][d]
            s[short] = day["cfs"]
            s[short + "_qual"] = day["qual"]
        s["rain_class"] = rain_class(s["rain"])
        s["tide_dir"] = tide_direction(s["tide_stage"])
        samples.append(s)
    return samples, usgs


def main():
    samples, usgs = load()
    n = len(samples)
    print(f"{n} field samples, {samples[0]['date']} to {samples[-1]['date']}\n")
    print(f"{'date':10} {'time':5} {'E. coli':>7} {'rain':>5} {'class':8} {'LF cfs':>7} {'Saddle':>7} tide")
    for s in samples:
        print(f"{s['date']} {s['time']} {s['ecoli']:7.0f} {s['rain']:5.2f} {s['rain_class']:8} "
              f"{s['Little Falls']:7.0f}{s['Little Falls_qual']:1} {s['Saddle']:6.0f}{s['Saddle_qual']:1} "
              f"{s['tide_dir']:10} ({s['tide_stage']})")

    ec = [s["ecoli"] for s in samples]
    res = {}
    print("\nSpearman correlation with E. coli (two-sided p, t approximation; permutation p)")
    for key, label in (("rain", "48 h rain"), ("Little Falls", "Little Falls flow"), ("Saddle", "Saddle flow")):
        r = spearman([s[key] for s in samples], ec)
        res[key] = r
        print(f"  {label:20} rho = {r['rho']:+.2f}  p = {r['p']:.3f}  perm p = {r['p_perm']:.3f}  n = {r['n']}")
    dry = [s for s in samples if s["rain_class"] == "dry"]
    res_dry = {}
    print(f"\nDry weeks only (n = {len(dry)})")
    for key in ("Little Falls", "Saddle"):
        r = spearman([s[key] for s in dry], [s["ecoli"] for s in dry])
        res_dry[key] = r
        print(f"  {key + ' flow':20} rho = {r['rho']:+.2f}  p = {r['p']:.3f}  perm p = {r['p_perm']:.3f}")

    print("\nGeometric mean E. coli")
    gm = {}
    for field, groups in (("rain_class", ("dry", "between", "wet")),
                          ("tide_dir", ("falling", "rising", "high/slack"))):
        for g in groups:
            vals = [s["ecoli"] for s in samples if s[field] == g]
            if vals:
                gm[g] = {"gm": gmean(vals), "n": len(vals), "min": min(vals), "max": max(vals)}
                print(f"  {g:10} n = {len(vals):2}  GM = {gmean(vals):6.0f}  range {min(vals):.0f} to {max(vals):.0f}")
    print(f"  {'all':10} n = {n:2}  GM = {gmean(ec):6.0f}")

    hi = max(samples, key=lambda s: s["Little Falls"])
    lo = min(samples, key=lambda s: s["Little Falls"])
    print(f"\nHighest Little Falls flow: {hi['date']} {hi['Little Falls']:.0f} cfs, E. coli {hi['ecoli']:.0f}, rain {hi['rain']:.2f}")
    print(f"Lowest Little Falls flow:  {lo['date']} {lo['Little Falls']:.0f} cfs, E. coli {lo['ecoli']:.0f}, rain {lo['rain']:.2f}")

    out = {"n": n, "first": samples[0]["date"], "last": samples[-1]["date"],
           "usgs_retrieved_on": usgs["retrieved_on"], "samples": samples,
           "spearman": res, "spearman_dry": res_dry, "gm": gm, "gm_all": gmean(ec),
           "highest_flow": hi["date"], "lowest_flow": lo["date"]}
    (ROOT / "data" / "source-check.json").write_text(json.dumps(out, indent=1) + "\n")
    print("\nwrote data/source-check.json")


if __name__ == "__main__":
    main()
