#!/usr/bin/env python3
"""compare_tries.py - puts the results of two tries of the harness side by side.

    python3 reproducibility/compare_tries.py <results A> <results B> [output.md]      (from shams/harness)

  e.g.  python3 reproducibility/compare_tries.py ../archived/harness-first-try/results/test-programs \\
            experiments/raspberry-pi-5/test-programs experiments/raspberry-pi-5/first-try-vs-now.md
        (the same with .../orbslam3 for both)

Reads the CSVs and outputs that run_linux.sh and run_orbslam3.sh wrote, in the format of the first try or of
the current harness. For every thread and section: time, raw counts, categories (median and range over the
runs) and the labels of all runs. A "-" means that this try did not measure it. A count that is impossible
for the section's cycles is shown as WRAPPED. Standard library only.
"""
import csv, glob, os, re, statistics, sys
from collections import Counter

# column in the first try -> column now (None: did not exist)
CATS = [("COMPUTE", "compute_pct", "compute_pct"), ("MEMORY", "memory_pct", "memory_pct"), ("FRONT-END", None, "frontend_pct"),
        ("STALLED / UNEXPLAINED", "stalled_pct", "unexplained_pct"), ("KERNEL / SYSTEM", "kernel_pct", "system_pct"),
        ("WAITING", "waiting_pct", "waiting_pct")]
COUNTS = [("cycles", "cycles", "cycles"), ("instructions", "instructions", "instructions"), ("L1 misses", "L1-misses", "L1D-misses"),
          ("L2 misses", "L2-misses", "L2-misses"), ("L3 misses", "L3-misses", "L3-misses"),
          ("back-end stalls", "memory-stall-cycles", "stall-backend"), ("front-end stalls", None, "stall-frontend")]


def number(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def load(folder):
    """{part: {(thread, section): [row per run]}}, format (0 first try, 1 now), texts"""
    parts, new = {}, None
    for path in sorted(glob.glob(os.path.join(folder, "*", "run*.csv"))):
        with open(path) as f:
            rows = list(csv.DictReader(f))
        if not rows:
            continue
        new = 0 if "stalled_pct" in rows[0] else 1
        seen = set()
        for r in rows:
            name = re.sub(r":\d+$", "", r["thread"])              # thread ids differ from run to run
            if name in seen and r["section"] == "whole-program":
                continue                                          # further threads of a library
            if r["section"] == "whole-program":
                seen.add(name)
            parts.setdefault(os.path.basename(os.path.dirname(path)), {}).setdefault((name, r["section"]), []).append(r)
    if new is None:
        sys.exit("no */run*.csv in " + folder)
    texts = [open(p, errors="replace").read() for p in sorted(glob.glob(os.path.join(folder, "*", "output.txt")))]
    return parts, new, texts


def cell(rows, col, unit=1.0, digits=1):
    if not rows or col is None:
        return "-"
    v = [(number(r.get(col)), number(r.get("cycles"))) for r in rows]
    v = [(a, c) for a, c in v if a is not None]
    if not v:
        return "-"
    if not col.endswith("_pct") and any(c and a > 8 * c for a, c in v):
        return "WRAPPED"
    v = [a * unit for a, _ in v]
    m, lo, hi = statistics.median(v), min(v), max(v)
    s = "%.*f" % (digits, m)
    return s if "%.*f" % (digits, lo) == "%.*f" % (digits, hi) else "%s (%.*f-%.*f)" % (s, digits, lo, digits, hi)


def labels(rows):
    if not rows:
        return "-"
    return "; ".join("%s (%dx)" % (l, n) for l, n in Counter(r["label"] for r in rows).most_common())


def prices(texts, new):
    out = Counter()
    for t in texts:
        if new:
            for line in re.findall(r"^levels:.*$", t, re.M):
                p = re.findall(r"\+([\d.]+) alone, \+([\d.]+) overlapped", line)
                out[" / ".join("%s..%s" % (b, a) for a, b in p) if p else "calibration failed"] += 1
        else:
            for p in re.findall(r"L1 miss \+([\d.]+) cycles \| L2 miss \+([\d.]+) cycles \| L3 miss \+([\d.]+)", t):
                out[" / ".join(p)] += 1
    return out


def main():
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    a, b = sys.argv[1], sys.argv[2]
    (pa, na, ta), (pb, nb, tb) = load(a), load(b)
    kind = ("first try", "current harness")
    md = ["# Comparison of two tries", "", "| | Results | Format |", "|---|---|---|", "| A | `%s` | %s |" % (a, kind[na]), "| B | `%s` | %s |" % (b, kind[nb]), "",
          "Median over the runs, range in brackets. `-`: not measured. WRAPPED: an impossible count.", ""]
    if na != nb and any(k[0] == "compute" or k[1] == "compute" for p in (pa, pb) for part in p.values() for k in part):
        md += ["**The arithmetic differs between the tries.** Per pass, `compute` and `shared1..3` had 3 floating-point operations and 5",
               "instructions in the first try, and have 2 and 4 now; the checkpoint `compute` had 1 and 3, and has 3 and 5 now. The time of a",
               "pass of `compute` is the same, 4.00 cycles, because it waits for one chain; a pass of the checkpoint `compute` takes longer, about 4.4",
               "instead of 4.0 cycles (Raspberry Pi 5). The share of back-end stalls differs too, so compare these rows by their label, not by numbers. See `pmu_harness/CHANGES.md`, \"The first acceptance run\" and \"The second acceptance run\".", ""]
    for part in sorted(set(pa) & set(pb)):
        A, B = pa[part], pb[part]
        keys = [k for k in A if k in B] + [k for k in A if k not in B] + [k for k in B if k not in A]
        name = lambda k: k[0] if k[1] == "whole-program" else "%s: %s" % k
        md += ["## " + part, "", "### Labels and time", "", "| Thread / section | time A (ms) | time B (ms) | labels A | labels B |", "|---|---:|---:|---|---|"]
        md += ["| %s | %s | %s | %s | %s |" % (name(k), cell(A.get(k), "time_ms", 1, 2), cell(B.get(k), "time_ms", 1, 2), labels(A.get(k)), labels(B.get(k))) for k in keys]
        md += ["", "### Categories (% of the time)", "", "| Thread / section | | " + " | ".join(c for c, _, _ in CATS) + " |", "|---|---|" + "---:|" * len(CATS)]
        for k in keys:
            for tag, rows, new in (("A", A.get(k), na), ("B", B.get(k), nb)):
                md.append("| %s | %s | %s |" % (name(k), tag, " | ".join(cell(rows, c[1 + new]) for c in CATS)))
        md += ["", "### Raw counts (millions per run of the section)", "", "| Thread / section | | " + " | ".join(c for c, _, _ in COUNTS) + " |", "|---|---|" + "---:|" * len(COUNTS)]
        for k in keys:
            for tag, rows, new in (("A", A.get(k), na), ("B", B.get(k), nb)):
                md.append("| %s | %s | %s |" % (name(k), tag, " | ".join(cell(rows, c[1 + new], 1e-6, 3) for c in COUNTS)))
        md.append("")
    md += ["## Memory prices found at start-up (cycles)", "", "First try: price of an L1 / L2 / L3 miss. Now: data from the 2nd level / 3rd level / main memory, overlapped..alone.", "",
           "| | prices | start-ups |", "|---|---|---:|"]
    for tag, t, new in (("A", ta, na), ("B", tb, nb)):
        md += ["| %s | %s | %d |" % (tag, p, n) for p, n in prices(t, new).most_common()]
    text = "\n".join(md) + "\n"
    if len(sys.argv) == 4:
        with open(sys.argv[3], "w") as f:
            f.write(text)
        print("written:", sys.argv[3])
    else:
        print(text)


if __name__ == "__main__":
    main()
