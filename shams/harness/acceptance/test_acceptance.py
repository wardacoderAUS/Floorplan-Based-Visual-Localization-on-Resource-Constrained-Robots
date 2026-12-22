#!/usr/bin/env python3
"""test_acceptance.py - does the acceptance test notice a wrong harness? No board needed.

    python3 acceptance/test_acceptance.py          (from shams/harness; a few seconds)

It replays runs saved on the Raspberry Pi 5 (experiments/raspberry-pi-5/acceptance/) through acceptance.py, first unchanged,
then with one fault put into the numbers, and compares the lines that fail with the lines that should.
A replay says nothing about a board: it uses old numbers and only tests the script.
"""
import contextlib, copy, glob, io, os, sys, tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acceptance as a

SAVED = os.path.join(a.HERE, "..", "experiments", "raspberry-pi-5", "acceptance")
REPLAY = os.path.join(SAVED, "commit-d3ab4b0")
P = "whole-program"
CATS = ["compute_pct", "memory_pct", "frontend_pct", "system_pct", "waiting_pct", "unexplained_pct"]


def replay(fault):
    """the names of the lines that fail, and the number of lines, when `fault` changes the saved runs"""
    def run(out, tag, cmd, **env):
        text, rows = a.load(REPLAY, tag)
        rows = copy.deepcopy(rows)
        return fault(tag, text, rows) or text, rows

    def build(out, name, sources, flags=()):
        open(os.path.join(out, name), "w").close()
        return name
    a.run, a.build, a.conditions = run, build, lambda out, when: None
    a.log[:] = []
    a.results.update(PASS=0, FAIL=0, SKIP=0)
    with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
        sys.argv = ["acceptance.py", d]
        a.main()
    return [l[6:68].strip() for l in a.log if l.startswith("FAIL")], sum(a.results.values())


def wait_more(row, ms):
    """the thread really was off its core for `ms` more: wall time grows, running time does not"""
    t, w = a.val(row, "time_ms"), a.val(row, "waiting_pct")
    for k in CATS:
        x = (a.val(row, k) or 0) * t / 100 + (ms if k == "waiting_pct" else 0)
        row[k] = "%.2f" % (100 * x / (t + ms))
    row["time_ms"] = "%.4f" % (t + ms)


def move(row, src, dst, points):
    row[src] = "%.2f" % (a.val(row, src) - points)
    row[dst] = "%.2f" % ((a.val(row, dst) or 0) + points)


def on(tag, thread, change, section=P):
    """a fault in one thread (or section) of one run"""
    def fault(t, text, rows):
        if t == tag:
            change(rows[(thread, section)])
    return fault


def no_price(tag, text, rows):
    if tag == "workload4":
        return text.replace(" alone", " xxxxx")


def slower(tag, text, rows):
    if tag.startswith("border"):
        r = rows[("compute-4", P)]
        r["cycles"] = "%.0f" % (1.2 * a.val(r, "cycles"))


SHARE, TIME = "%s: every category within 3 points of running time", "%s: running time within 2%%"
CASES = [
    ("the saved runs, unchanged", lambda *x: None, []),
    ("seq-mem really lost its core for 20 ms", on("workload3", "seq-mem", lambda r: wait_more(r, 20)), []),
    ("seq-mem: 4 points of COMPUTE called MEMORY in one run", on("workload3", "seq-mem", lambda r: move(r, "compute_pct", "memory_pct", 4)), [SHARE % "seq-mem"]),
    ("rand-mem: 5 points of MEMORY called UNEXPLAINED in one run", on("workload1", "rand-mem", lambda r: move(r, "memory_pct", "unexplained_pct", 5)), [SHARE % "rand-mem"]),
    ("compute: 4 points of COMPUTE called SYSTEM in one run", on("workload5", "compute", lambda r: move(r, "compute_pct", "system_pct", 4)), [SHARE % "compute"]),
    ("seq-mem: 2.5 points of running time called WAITING", on("workload4", "seq-mem", lambda r: move(r, "compute_pct", "waiting_pct", 2.5)), [TIME % "seq-mem"]),
    ("shared1: 5 points of WAITING called COMPUTE", on("workload3", "shared1", lambda r: move(r, "waiting_pct", "compute_pct", 5)), ["shared1: every category within 3 points of wall time"]),
    ("sleeper: 4 points of WAITING called SYSTEM", on("workload3", "sleeper", lambda r: move(r, "waiting_pct", "system_pct", 4)), ["sleeper: every category within 3 points of wall time"]),
    ("rand-mem: a second cause in the label", on("workload2", "rand-mem", lambda r: r.update(label="COMPUTE / issue and MEMORY / off-chip")), ["rand-mem -> MEMORY"]),
    ("compute: a tie in the label", on("workload2", "compute", lambda r: r.update(label=r["label"] + " + issue")), ["compute -> COMPUTE / waiting on results"]),
    ("a wrapped count", on("checkpoints2", "main", lambda r: r.update({"L2-misses": "18446744073709551000"}), "lookup"), ["no negative or wrapped count in 21 runs"]),
    ("one calibration without prices", no_price, ["memory prices found in all 10 runs"]),
    ("4 chains 20% slower than 2", slower, ["4 chains take the same cycles as 2 (within 5%): not limited by i"[:62].strip()]),
]


def spreads():
    """the numbers behind the limits: largest spread over the 5 runs of each saved test"""
    print("\nlargest spread of a category over 5 runs, in points of wall time / of running time; spread of the running time")
    for folder in sorted(glob.glob(os.path.join(SAVED, "commit-*"))):
        w = [a.load(folder, "workload%d" % i)[1] for i in range(1, 6)]
        cells = []
        for t in ("compute", "rand-mem", "seq-mem"):
            rs = [d[(t, P)] for d in w]
            wall = max(a.spread([a.val(r, k) for r in rs]) or 0 for k in CATS)
            run = max(a.spread([a.of_running(r, k) for r in rs]) or 0 for k in CATS if k != "waiting_pct")
            ms = [a.running_ms(r) for r in rs]
            cells.append("%s %.2f / %.2f, %.2f%%" % (t, wall, run, 100 * (max(ms) / min(ms) - 1)))
        shared = max(a.spread([a.val(d[("shared%d" % i, P)], "waiting_pct") for d in w]) for i in (1, 2, 3))
        print("  %-16s %s   (WAITING of shared1..3: %.2f, wall time)" % (os.path.basename(folder), "   ".join(cells), shared))


def main():
    bad = 0
    for name, fault, want in CASES:
        got, lines = replay(fault)
        ok = got == want
        bad += not ok
        print("%s  %-62s %s" % ("PASS" if ok else "FAIL", name, "%d lines, fails: %s" % (lines, "; ".join(got) or "none")))
    spreads()
    print("\n%s (%d failed)" % ("FAIL" if bad else "PASS", bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
