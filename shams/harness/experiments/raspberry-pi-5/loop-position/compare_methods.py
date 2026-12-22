#!/usr/bin/env python3
"""compare_methods.py - the share of MEMORY in `lookup`, before and after the correction, for every saved run.

    python3 experiments/raspberry-pi-5/loop-position/compare_methods.py          (from shams/harness; no board needed)

The counts are those saved on the board. "Before" is what the harness printed then; "now" is what the current pmu.c makes of the
same counts (pmu_harness/tests/recompute.c). The runs in this folder were made without saving the prices, so they are
explained with the prices of an acceptance run of the same code: three different ones, to show how much that matters.
"""
import csv, glob, io, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ACC = os.path.join(HERE, "..", "acceptance")
CODE = os.path.join(HERE, "..", "..", "..", "pmu_harness")


def lookup(rows):
    return [r for r in rows if r["section"] == "lookup"][0]


def span(rows, key):
    v = [float(r.get(key) or 0) for r in rows]
    return "%.1f to %.1f" % (min(v), max(v))


def main():
    with tempfile.TemporaryDirectory() as d:
        exe = os.path.join(d, "recompute")
        subprocess.check_call(["gcc", "-O2", "-w", os.path.join(CODE, "tests", "recompute.c"), "-o", exe, "-pthread", "-lm"])

        def again(run, prices):
            out = subprocess.check_output([exe, run, prices], universal_newlines=True, env=dict(os.environ, PMU_CAUSES=""))
            return lookup(csv.DictReader(io.StringIO(out)))
        sets = [(os.path.basename(f), [(os.path.join(f, "checkpoints%d.csv" % i), os.path.join(f, "checkpoints%d.txt" % i)) for i in range(1, 6)])
                for f in sorted(glob.glob(os.path.join(ACC, "commit-*")))]
        for p in (1, 3, 5):
            prices = os.path.join(ACC, "commit-edc8a1f-first", "checkpoints%d.txt" % p)
            sets += [("%s, prices %d" % (n, p), [(c, prices) for c in sorted(glob.glob(os.path.join(HERE, n + "-*.csv")))])
                     for n in ("normal-random", "normal-fixed", "aligned-random")]
        print("| Runs | number | MEMORY before (%) | FRONT-END before (%) | MEMORY now (%) | front-end stalls without a cause now (%) | labels now |")
        print("|---|---:|---:|---:|---:|---:|---|")
        for name, pairs in sets:
            old, new = [], []
            for run, prices in pairs:
                with open(run) as f:
                    old.append(lookup(csv.DictReader(f)))
                new.append(again(run, prices))
            print("| %s | %d | %s | %s | %s | %s | %s |" % (name, len(new), span(old, "memory_pct"), span(old, "frontend_pct"), span(new, "memory_pct"),
                                                          span(new, "fe_no_cause_pct"), ", ".join(sorted(set(r["label"] for r in new)))))


if __name__ == "__main__":
    sys.exit(main())
