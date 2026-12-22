#!/usr/bin/env python3
"""test_acceptance.py - does the acceptance test notice a wrong harness? No board needed.

    python3 acceptance/test_acceptance.py          (from shams/harness; a few seconds)

It replays runs saved on the Raspberry Pi 5 (experiments/raspberry-pi-5/) through acceptance.py: their counts and prices are
explained again by the current pmu.c, first unchanged, then with one fault put in, and the lines that fail are compared with
the lines that should. What was not measured then is made up, and marked so in the code: fetch_case.c, the front-end events of
demo.c, and workload.c with aligned loops.
A replay says nothing about a board: it uses old numbers and only tests the script.
"""
import contextlib, glob, io, os, shutil, subprocess, sys, tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acceptance as a

BOARD = os.path.join(a.HERE, "..", "experiments", "raspberry-pi-5")
SAVED = os.path.join(BOARD, "acceptance")
FIRST, REPEAT = (os.path.join(SAVED, "commit-edc8a1f-" + x) for x in ("first", "repeat"))
P = "whole-program"
CATS = ["compute_pct", "memory_pct", "frontend_pct", "system_pct", "waiting_pct", "unexplained_pct"]
REPLAY = tempfile.mkdtemp(prefix="pmu-replay-")


def prepare():
    """the saved runs as the current method explains them: their counts and prices through pmu.c (tests/recompute.c)"""
    exe = os.path.join(REPLAY, "recompute")
    subprocess.check_call(["gcc", "-O2", "-w", os.path.join(a.CODE, "tests", "recompute.c"), "-o", exe, "-pthread", "-lm"])

    def again(src, prices, tag, causes=()):
        env = dict(os.environ, PMU_CAUSES=":".join(causes))
        with open(os.path.join(REPLAY, tag + ".csv"), "w") as f:
            subprocess.check_call([exe, src + ".csv", prices + ".txt"], stdout=f, stderr=subprocess.DEVNULL, env=env)
        shutil.copy(prices + ".txt", os.path.join(REPLAY, tag + ".txt"))
    F = lambda name: os.path.join(FIRST, name)
    made_up = os.path.join(REPLAY, "events-demo.csv")            # demo.c had no detail passes then: made-up events
    with open(made_up, "w") as f:
        f.write("thread,section,instructions,mispredicts,L1I-misses,instr-walks\nmain,branchy,900262,90000,1,0\nmain,compute,800276,10,1,0\n")
    for t in ("workload", "border"):
        passes = [F("%s-pass%d" % (t, p)) for p in (2, 3, 4)]
        for p in passes:
            again(p, p, os.path.basename(p))
        for n in range(1, 6):
            again(F(t + str(n)), F(t + str(n)), t + str(n), [p + ".csv" for p in passes])
    for n in range(1, 6):
        again(F("checkpoints%d" % n), F("checkpoints%d" % n), "checkpoints%d" % n)
    again(F("demo1"), F("demo1"), "demo1", [made_up])
    for n in (1, 2, 3):                                          # the build with aligned loops: measured for lookup, init and compute
        again(os.path.join(BOARD, "loop-position", "aligned-random-%d" % n), F("checkpoints1"), "aligned-checkpoints%d" % n)
        again(F("workload%d" % n), F("workload%d" % n), "aligned-workload%d" % n)      # not measured: the normal build again
    for n in (1, 2):
        shutil.copy(F("board-O3-%d.txt" % n), REPLAY)


def made_up_fetch(tag):
    """fetch_case.c has never run on the board: a row as it should be"""
    row = dict((k, "0") for k in CATS + ["scaled", "lost", "backwards"])
    row.update({"thread": "fetch", "section": P, "label": "FRONT-END / instruction fetch", "time_ms": "60", "cycles": "144000000", "stall-frontend": "110000000",
                "frontend_pct": "76", "compute_pct": "24", "fe_no_cause_pct": "0", "pass": "2" if "pass" in tag else "1"})
    if tag.endswith("pass4"):
        row["L1I-misses"] = "12300000"
    return {("fetch", P): row}


def replay(fault):
    """the names of the lines that fail, and the number of lines, when `fault` changes the saved runs"""
    def run(out, tag, cmd, **env):
        if tag.startswith("fetch"):
            text, rows = "", made_up_fetch(tag)
        elif os.path.exists(os.path.join(REPLAY, tag + ".txt")):
            text, rows = a.load(REPLAY, tag)
        else:
            text, rows = "", {}                                  # detail passes that did not exist then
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


def old_division(tag, text, rows):
    """lookup as it was divided before: every front-end stall was called FRONT-END (the repeat, with the run of 24%)"""
    if tag.startswith("checkpoints") and "pass" not in tag:
        old = a.load(REPEAT, tag)[1][("main", "lookup")]
        rows[("main", "lookup")].update({k: old[k] for k in CATS + ["label"]})


def front_end_lost(tag, text, rows):
    """a correction that goes too far: no front-end stall is a cause any more"""
    for k in (("main", "branchy"), ("fetch", P)):
        if k in rows:
            move(rows[k], "frontend_pct", "unexplained_pct", a.val(rows[k], "frontend_pct"))
            rows[k]["label"] = "UNEXPLAINED / front-end stalls"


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
    ("rand-mem: a second cause in the label", on("workload2", "rand-mem", lambda r: r.update(label="COMPUTE / issue and MEMORY / off-chip")), ["rand-mem -> MEMORY", "rand-mem: the same label in both builds"]),
    ("compute: a tie in the label", on("workload2", "compute", lambda r: r.update(label=r["label"] + " + issue")), ["compute -> COMPUTE / waiting on results", "compute: the same label in both builds"]),
    ("a wrapped count", on("checkpoints2", "main", lambda r: r.update({"L2-misses": "18446744073709551000"}), "lookup"), ["no negative or wrapped count in 48 runs"]),
    ("one calibration without prices", no_price, ["memory prices found in all 10 runs"]),
    ("lookup divided as before the correction", old_division,
     ["checkpoint lookup: every category within 3 points of wall time", (SHARE % "checkpoint lookup, both builds")[:62].strip()]),
    ("a correction that removes FRONT-END", front_end_lost,
     ["random branches: FRONT-END high (>= 20%), and not for compute", "fetch -> FRONT-END / instruction fetch"]),
    ("rand-mem: another label with aligned loops", on("aligned-workload2", "rand-mem", lambda r: r.update(label="COMPUTE / issue")), ["rand-mem: the same label in both builds"]),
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
    prepare()
    bad = 0
    for name, fault, want in CASES:
        got, lines = replay(fault)
        ok = got == want
        bad += not ok
        print("%s  %-62s %s" % ("PASS" if ok else "FAIL", name, "%d lines, fails: %s" % (lines, "; ".join(got) or "none")))
    spreads()
    shutil.rmtree(REPLAY)
    print("\n%s (%d failed)" % ("FAIL" if bad else "PASS", bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
