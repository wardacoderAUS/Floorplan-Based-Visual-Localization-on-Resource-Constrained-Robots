#!/usr/bin/env python3
"""acceptance.py - can the harness be trusted on THIS board? Run it on the board, before any experiment.

    python3 acceptance/acceptance.py [output folder]        (from shams/harness; about 2-4 minutes)

It builds the harness, runs programs whose answer is known, and prints PASS, FAIL or SKIP per line:
  - before running: the compiler kept all the arithmetic of the test programs
  - 5 runs of workload.c under pmurun and 5 runs of checkpoints_example.c (pass 1)
  - 1 run of demo.c (front end), 1 run of workload.c per detail pass, 2 board-only runs of an -O3 build
  - 5 runs of border_case.c and 1 per detail pass: counts and cycles are checked, its label is only printed
A label that names two causes (" + " or " and ") does not pass where one cause is expected.
SKIP: the board does not have the counter the line needs. Exit code 0 only if nothing FAILED.
Everything printed by the runs is kept in the output folder (default: a new folder in /tmp).
"""
import csv, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, "..", "pmu_harness")
RUNS = 5
PASSES = 40e6               # compute (workload.c) and compute-4 (border_case.c): passes of the loop
READS = 8e6                  # rand-mem: random reads in 64 MB (workload.c)
TABLE = 64 * 2 ** 20         # checkpoints_example.c: bytes first touched in "init"
results = {"PASS": 0, "FAIL": 0, "SKIP": 0}
log = []


def say(line=""):
    print(line, flush=True)
    log.append(line)


def check(ok, what, got):
    """ok: True / False / None (= the board cannot tell)"""
    r = "SKIP" if ok is None else "PASS" if ok else "FAIL"
    results[r] += 1
    say("%s  %-62s %s" % (r, what, got))


def build(out, name, sources, flags=("-O2",)):
    exe = os.path.join(out, name)
    subprocess.check_call(["gcc"] + list(flags) + [os.path.join(CODE, s) for s in sources] + ["-o", exe, "-pthread", "-lm"])
    return exe


FP_MULTIPLY = re.compile(r"^\s+(?:v?fn?m(?:add|sub|ul|la|ls)\S*|v?mul[sp][sd]|vfn?m\S+|vn?m(?:ul|la|ls)\.f\S+)\s", re.M)


def multiplies(source, function=None, flags=("-O2",)):
    """floating-point multiplies (alone or fused with an add) in the machine code of one function, or of the whole file"""
    asm = subprocess.check_output(["gcc"] + list(flags) + ["-S", "-o", "-", os.path.join(CODE, source)], universal_newlines=True)
    if function:
        m = re.search(r"^%s:(.*?)^\s+\.size\s+%s," % (function, function), asm, re.M | re.S)
        asm = m.group(1) if m else ""
    return len(FP_MULTIPLY.findall(asm))


def run(out, tag, cmd, **env):
    """run once; return (text, {(thread, section): row of the CSV})"""
    path = os.path.join(out, tag + ".csv")
    e = dict(os.environ, PMU_CSV=path, PMU_SWEEP=os.path.join(out, tag + "-sweep.csv"))
    e.pop("PMU_OFF", None); e.pop("PMU_PASS", None)
    e.update(env)
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=e, universal_newlines=True)
    text = p.communicate()[0]
    with open(os.path.join(out, tag + ".txt"), "w") as f:
        f.write(text)
    rows = {}
    if os.path.exists(path):
        with open(path) as f:
            for r in csv.DictReader(f):
                rows[(r["thread"], r["section"])] = r
    if p.returncode != 0:
        say("      %s ended with code %s" % (tag, p.returncode))
    return text, rows


def val(row, key):
    v = row.get(key) if row else None
    return float(v) if v not in (None, "") else None


def fits(label, want):
    """the expected category (and sub-category, if one is expected), and no second cause beside it"""
    return label.startswith(want) and " and " not in label and not (" / " in want and " + " in label)


def per_pass(runs, key):
    """one line per run: what one pass of the loop cost"""
    for i, (_, d) in enumerate(runs):
        r = d.get(key)
        n, c, b = (val(r, k) for k in ("instructions", "cycles", "stall-backend"))
        if c:
            say("      %s, run %d, per pass: %s instructions, %.3f cycles; back-end stalls %s of the cycles; issue %s%%, waiting on results %s%%; %s"
                % (key[0], i + 1, "%.2f" % (n / PASSES) if n is not None else "n/m", c / PASSES, "%.2f%%" % (100 * b / c) if b is not None else "n/m",
                   r.get("issue_pct") or "n/m", r.get("results_pct") or "n/m", r["label"]))


def spread(values):
    v = [x for x in values if x is not None]
    return max(v) - min(v) if v else None


def main():
    if len(sys.argv) > 2 or "-h" in sys.argv[1:] or "--help" in sys.argv[1:]:
        sys.exit(__doc__)
    out = os.path.abspath(sys.argv[1]) if len(sys.argv) == 2 else tempfile.mkdtemp(prefix="pmu-acceptance-")
    if os.path.isdir(out) and os.listdir(out):
        sys.exit("%s is not empty: nothing is overwritten" % out)
    os.makedirs(out, exist_ok=True)
    pmurun = build(out, "pmurun", ["pmu.c", "pmurun.c"])
    pmurun3 = build(out, "pmurun-O3", ["pmu.c", "pmurun.c"], ("-O3", "-march=native"))
    workload = build(out, "workload", ["workload.c"])
    border = build(out, "border_case", ["border_case.c"])
    chk = build(out, "checkpoints", ["pmu.c", "checkpoints_example.c"])
    demo = build(out, "demo", ["pmu.c", "demo.c"])

    say("-- test programs: the compiler kept all the arithmetic --")
    for source, function, want in (("workload.c", "compute", 2), ("demo.c", "arithmetic", 2), ("checkpoints_example.c", None, 3), ("border_case.c", "compute4", 4)):
        n = multiplies(source, function)
        check(n == want, "%s: %d fp multiplies per pass" % (source + (" " + function + "()" if function else ""), want), "%d in the machine code" % n)

    say("\nrunning (output in %s) ..." % out)
    w = [run(out, "workload%d" % (i + 1), [pmurun, workload]) for i in range(RUNS)]
    c = [run(out, "checkpoints%d" % (i + 1), [chk]) for i in range(RUNS)]
    texts = [t for t, _ in w + c]
    m = re.search(r"^pass:\s+\d+ of (\d+)", texts[0], re.M)
    passes = int(m.group(1)) if m else 0
    detail = [run(out, "workload-pass%d" % p, [pmurun, workload], PMU_PASS=str(p)) for p in range(2, passes + 1)]
    b4 = [run(out, "border%d" % (i + 1), [pmurun, border]) for i in range(RUNS)]
    b4_detail = [run(out, "border-pass%d" % p, [pmurun, border], PMU_PASS=str(p)) for p in range(2, passes + 1)]
    demo_rows = run(out, "demo1", [demo])[1]
    o3 = [run(out, "board-O3-%d" % i, [pmurun3])[0] for i in (1, 2)]

    m = re.search(r"^counters:.*$", texts[0], re.M)
    say("\n" + (m.group(0) if m else "no counters line"))
    m = re.search(r"^rejected:.*$", texts[0], re.M)
    if m:
        say(m.group(0))

    say("\n-- counting --")
    have = "cycles" in texts[0]
    check(have, "the board gives cycles", "yes" if have else "no: check perf_event_paranoid and root/VM limits")
    rows = [r for _, d in w + c + detail + b4 + b4_detail for r in d.values()]
    raw = [k for k in (rows[0] if rows else {}) if k == "cycles" or k in COUNTERS]
    wrong = sum(1 for r in rows for k in raw if val(r, k) is not None and not 0 <= val(r, k) < 1e15)
    back = sum(int(val(r, "backwards") or 0) for r in rows)
    check(wrong == 0 and back == 0 if have else None, "no negative or wrapped count in %d runs" % (len(w + c + detail + b4 + b4_detail)), "%d wrong values, %d backwards" % (wrong, back))
    scaled, lost = (sum(int(val(r, k) or 0) for r in rows) for k in ("scaled", "lost"))
    check(scaled == 0 and lost == 0 if have else None, "no counter had to take turns", "%d windows scaled, %d lost" % (scaled, lost))
    clocks = [float(x) for t in texts for x in re.findall(r"clock ([+-][\d.]+)% since", t)]
    check(max(abs(x) for x in clocks) <= 2 if clocks else None, "the clock stays within 2% during a run", "largest change %.1f%%" % max([abs(x) for x in clocks] or [0]))

    say("\n-- prices --")
    levels = [re.findall(r"\+([\d.]+) alone", t) for t in texts]
    good = [[float(x) for x in l] for l in levels if l]
    memory_direct = have and "stall-memory" in re.search(r"^pass:.*$", texts[0], re.M).group(0)
    check(len(good) == len(texts) if have else None, "memory prices found in all %d runs" % len(texts), "%d of %d" % (len(good), len(texts)))
    if good:
        check(all(all(x > 0 for x in g) and g == sorted(g) and len(set(g)) == len(g) for g in good), "prices positive and in order (nearer is cheaper)",
              " / ".join("%.0f" % x for x in good[0]) + " cycles")
        for i in range(min(len(g) for g in good)):
            v = [g[i] for g in good]
            check(max(v) <= 1.10 * min(v) or max(v) - min(v) <= 1, "level %d price stable within 10%% (or 1 cycle)" % (i + 2), "%.1f..%.1f cycles" % (min(v), max(v)))
    ipc = [float(x) for t in texts for x in re.findall(r"peak ([\d.]+) instr", t)]
    ipc3 = [float(x) for t in o3 for x in re.findall(r"peak ([\d.]+) instr", t)]
    check(max(ipc + ipc3) <= 1.03 * min(ipc + ipc3) if ipc and ipc3 and min(ipc + ipc3) > 0 else None, "peak speed the same for -O2 and -O3 -march=native builds",
          "%.2f..%.2f and %.2f..%.2f instr./cycle" % (min(ipc or [0]), max(ipc or [0]), min(ipc3 or [0]), max(ipc3 or [0])))

    say("\n-- known answers (every run must agree) --")
    def label(runs, key, want, what):
        got = [d[key]["label"] if key in d else "missing" for _, d in runs]
        off_core = want.startswith("WAITING")
        check(all(fits(g, want) for g in got) if have or off_core else None, "%s -> %s" % (what, want), ", ".join(sorted(set(got))))
    P = "whole-program"
    label(w, ("compute", P), "COMPUTE / waiting on results", "compute")
    label(w, ("rand-mem", P), "MEMORY", "rand-mem")
    label(w, ("sleeper", P), "WAITING / blocked", "sleeper")
    for i in (1, 2, 3):
        label(w, ("shared%d" % i, P), "WAITING / preempted", "shared%d" % i)
    label(c, ("main", "compute"), "COMPUTE / waiting on results", "checkpoint compute")
    label(c, ("main", "lookup"), "MEMORY", "checkpoint lookup")
    label(c, ("main", "init"), "SYSTEM / page faults", "checkpoint init")
    f = [val(d.get(("main", "init")), "page_faults") for _, d in c]
    page = os.sysconf("SC_PAGE_SIZE")
    if f and f[0]:
        say("      init: %.0f page faults for %d MB = %.0f KB per fault (page size %d KB; more per fault: large pages in use)"
            % (f[0], TABLE >> 20, TABLE / f[0] / 1024, page // 1024))
    b, e = val(demo_rows.get(("main", "branchy")), "frontend_pct"), val(demo_rows.get(("main", "compute")), "frontend_pct")
    check(b >= 20 and b >= 4 * max(e, 1) if b is not None and e is not None else None, "random branches: FRONT-END high (>= 20%), and not for compute",
          "%s%% against %s%%" % (b, e))

    say("\n-- counts --")
    l1 = [val(d.get(("rand-mem", P)), "L1D-misses") for _, d in w]
    l1 = [x for x in l1 if x is not None]
    check(all(abs(x / READS - 1) <= 0.02 for x in l1) if l1 else None, "rand-mem: L1 misses within 2% of 8 M reads", "%.3f..%.3f M" % (min(l1) / 1e6, max(l1) / 1e6) if l1 else "not counted")
    r, s = w[0][1].get(("rand-mem", P)), w[0][1].get(("seq-mem", P))
    lv = lambda x: " / ".join("%.2f" % (val(x, k) / 1e6) if val(x, k) is not None else "n/m" for k in ("L1D-misses", "L2-misses", "L3-misses"))
    say("      misses, M (L1 / L2 / L3): rand-mem %s   seq-mem %s" % (lv(r), lv(s)))
    say("      (seq-mem with far more L3 than L2 misses: the extra lines were fetched ahead by the prefetcher)")
    for name, chains, runs in (("compute", 2, w[:1] + detail), ("compute-4", 4, b4[:1] + b4_detail)):
        n = chains * PASSES
        ops = [val(d.get((name, P)), "fp-ops") for _, d in runs]
        ops = [x for x in ops if x is not None]
        check(all(abs(x / n - 1) <= 0.05 or abs(x / (2 * n) - 1) <= 0.05 for x in ops) if ops else None,
              "%s: %.0f M fp operations (%.0f M if not fused)" % (name, n / 1e6, 2 * n / 1e6), ", ".join("%.0f M" % (x / 1e6) for x in ops) or "not counted")

    say("\n-- two causes of the same size (border_case.c: no expected label) --")
    per_pass(w, ("compute", P))
    per_pass(b4, ("compute-4", P))
    two, four = (sorted(x for x in (val(d.get((name, P)), "cycles") for _, d in runs) if x) for name, runs in (("compute", w), ("compute-4", b4)))
    ok = len(two) == RUNS and len(four) == RUNS
    check(abs(four[RUNS // 2] / two[RUNS // 2] - 1) <= 0.05 if ok else None, "4 chains take the same cycles as 2 (within 5%): not limited by issue",
          "%.3f and %.3f cycles per pass (medians)" % (four[RUNS // 2] / PASSES, two[RUNS // 2] / PASSES) if ok else "not counted")

    say("\n-- repeatability over %d runs (points of wall time) --" % RUNS)
    cats = ["compute_pct", "memory_pct", "frontend_pct", "system_pct", "waiting_pct", "unexplained_pct"]
    def stable(runs, key, name, limit):
        sp = [(spread([val(d.get(key), k) for _, d in runs]) or 0, k[:-4]) for k in cats]
        check(max(sp)[0] <= limit, "%s: every category within %d points" % (name, limit), "largest: %s %.1f" % (max(sp)[1], max(sp)[0]))
    for t in ("compute", "rand-mem", "seq-mem", "sleeper", "shared1", "shared2", "shared3"):
        stable(w, (t, P), t, 3)
    for t in ("compute", "lookup"):
        stable(c, ("main", t), "checkpoint " + t, 3)
    stable(c, ("main", "init"), "checkpoint init", 5)      # one single 16 ms window per run, mostly the OS: less regular

    total = [sum(val(r, k) or 0 for k in cats) for r in rows if (val(r, "pass") or 0) == 1 and (val(r, "time_ms") or 0) > 0]
    check(all(abs(x - 100) <= 1 for x in total), "the categories add up to 100% (+-1) in every row", "%.1f..%.1f%%" % (min(total), max(total)) if total else "-")
    if memory_direct:
        say("      (this board counts memory stalls directly: MEMORY is measured)")

    say("\nRESULT: %s   (%d passed, %d failed, %d skipped)" % ("FAIL" if results["FAIL"] else "PASS", results["PASS"], results["FAIL"], results["SKIP"]))
    for x in ("pmurun", "pmurun-O3", "workload", "border_case", "checkpoints", "demo"):
        os.remove(os.path.join(out, x))
    with open(os.path.join(out, "acceptance.txt"), "w") as fh:
        fh.write("\n".join(log) + "\n")
    return 1 if results["FAIL"] else 0


COUNTERS = ("instructions", "L1D-misses", "L2-misses", "L3-misses", "stall-backend", "stall-memory", "stall-frontend", "stall-dependency",
            "active-cycles", "mispredicts", "fp-ops", "simd-ops", "data-walks", "loads", "stores", "int-ops", "branches", "L1I-misses",
            "L2I-misses", "instr-walks")

if __name__ == "__main__":
    sys.exit(main())
