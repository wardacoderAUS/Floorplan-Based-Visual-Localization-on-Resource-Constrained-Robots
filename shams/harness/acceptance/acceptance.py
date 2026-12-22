#!/usr/bin/env python3
"""acceptance.py - can the harness be trusted on THIS board? Run it on the board, before any experiment.

    python3 acceptance/acceptance.py [output folder]        (from shams/harness; about 5-10 minutes)

It builds the harness, runs programs whose answer is known, and prints PASS, FAIL or SKIP per line:
  - before running: the compiler kept all the arithmetic of the test programs
  - 2 board-only runs of an -O3 build
  - workload.c, checkpoints_example.c, border_case.c, fetch_case.c: 1 run per detail pass, then 5 runs of pass 1, which
    get the front-end events of the detail passes (PMU_CAUSES). demo.c: the same with 1 run of pass 1
    (border_case.c: counts and cycles are checked, its label is only printed)
  - workload.c and checkpoints_example.c built with their loops at other positions in memory: the same with 3 runs
The folder also keeps the state of the machine and the checksums of the code (system.txt, code-used.txt).
A label that names two causes (" + " or " and ") does not pass where one cause is expected.
SKIP: the board does not have the counter the line needs. Exit code 0 only if nothing FAILED.
Everything printed by the runs is kept in the output folder (default: a new folder in /tmp).
"""
import csv, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, "..", "pmu_harness")
RUNS = 5
LAYOUT = ("-O2", "-falign-loops=64", "-falign-functions=64")      # the same code, but every loop starts a 64-byte line
CALLS = 4096 * 3000          # fetch_case.c: calls of the small functions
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
    for k in ("PMU_OFF", "PMU_PASS", "PMU_CAUSES", "PMU_MAPS"):
        e.pop(k, None)
    e.update(env)
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=e, universal_newlines=True)
    text = p.communicate()[0]
    with open(os.path.join(out, tag + ".txt"), "w") as f:
        f.write(text)
    if p.returncode != 0:
        say("      %s ended with code %s" % (tag, p.returncode))
    return load(out, tag)


def series(out, tag, cmd, passes, runs):
    """the detail passes, then `runs` runs of pass 1 that use their front-end events: (runs, detail passes)"""
    detail = [run(out, "%s-pass%d" % (tag, p), cmd, PMU_PASS=str(p)) for p in range(2, passes + 1)]
    causes = ":".join(os.path.join(out, "%s-pass%d.csv" % (tag, p)) for p in range(2, passes + 1))
    return [run(out, "%s%d" % (tag, i + 1), cmd, PMU_CAUSES=causes) for i in range(runs)], detail


def load(folder, tag):
    """the output of one run, from its files"""
    rows, path = {}, os.path.join(folder, tag + ".csv")
    with open(os.path.join(folder, tag + ".txt")) as f:
        text = f.read()
    if os.path.exists(path):
        with open(path) as f:
            for r in csv.DictReader(f):
                rows[(r["thread"], r["section"])] = r
    return text, rows


def conditions(out, when):
    """the machine and the code, recorded as for every experiment (reproducibility/conditions.sh)"""
    script = '. "$0"; conditions_%s >> "$1/system.txt" 2>&1' % when + ('; keep_code "$1"' if when == "before" else "")
    subprocess.call(["bash", "-c", script, os.path.join(HERE, "..", "reproducibility", "conditions.sh"), out])


def running_ms(row):
    """time on a core: wall time without WAITING"""
    t, w = val(row, "time_ms"), val(row, "waiting_pct")
    return t * (1 - w / 100) if t is not None and w is not None and w < 100 else None


def of_running(row, key):
    """a category as a share of the running time instead of the wall time"""
    v, w = val(row, key), val(row, "waiting_pct")
    return v if v is None or w is None or w >= 100 else 100 * v / (100 - w)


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
    conditions(out, "before")
    pmurun = build(out, "pmurun", ["pmu.c", "pmurun.c"])
    pmurun3 = build(out, "pmurun-O3", ["pmu.c", "pmurun.c"], ("-O3", "-march=native"))
    workload = build(out, "workload", ["workload.c"])
    border = build(out, "border_case", ["border_case.c"])
    chk = build(out, "checkpoints", ["pmu.c", "checkpoints_example.c"])
    demo = build(out, "demo", ["pmu.c", "demo.c"])
    fetch = build(out, "fetch_case", ["fetch_case.c"])
    workload2 = build(out, "aligned-workload", ["workload.c"], LAYOUT)
    chk2 = build(out, "aligned-checkpoints", ["pmu.c", "checkpoints_example.c"], LAYOUT)

    say("-- test programs: the compiler kept all the arithmetic --")
    for source, function, want in (("workload.c", "compute", 2), ("demo.c", "arithmetic", 2), ("checkpoints_example.c", None, 3), ("border_case.c", "compute4", 4)):
        n = multiplies(source, function)
        check(n == want, "%s: %d fp multiplies per pass" % (source + (" " + function + "()" if function else ""), want), "%d in the machine code" % n)

    asm = subprocess.check_output(["gcc", "-O2", "-S", "-o", "-", os.path.join(CODE, "fetch_case.c")], universal_newlines=True)
    n = len(set(re.findall(r"^\s+(?:bl|callq?|jal)\s+(f1[0-9a-f]{3})\b", asm, re.M)))
    check(n == 4096, "fetch_case.c: 4096 different functions are called", "%d in the machine code" % n)

    say("\nrunning (output in %s) ..." % out)
    o3 = [run(out, "board-O3-%d" % i, [pmurun3])[0] for i in (1, 2)]
    m = re.search(r"^pass:\s+\d+ of (\d+)", o3[0], re.M)
    passes = int(m.group(1)) if m else 0
    w, detail = series(out, "workload", [pmurun, workload], passes, RUNS)
    c, c_detail = series(out, "checkpoints", [chk], passes, RUNS)
    b4, b4_detail = series(out, "border", [pmurun, border], passes, RUNS)
    fe, fe_detail = series(out, "fetch", [pmurun, fetch], passes, RUNS)
    dm, dm_detail = series(out, "demo", [demo], passes, 1)
    w2, w2_detail = series(out, "aligned-workload", [pmurun, workload2], passes, 3)
    c2, c2_detail = series(out, "aligned-checkpoints", [chk2], passes, 3)
    demo_rows, texts = dm[0][1], [t for t, _ in w + c]
    everything = w + detail + c + c_detail + b4 + b4_detail + fe + fe_detail + dm + dm_detail + w2 + w2_detail + c2 + c2_detail

    m = re.search(r"^counters:.*$", texts[0], re.M)
    say("\n" + (m.group(0) if m else "no counters line"))
    m = re.search(r"^rejected:.*$", texts[0], re.M)
    if m:
        say(m.group(0))

    say("\n-- counting --")
    have = "cycles" in texts[0]
    check(have, "the board gives cycles", "yes" if have else "no: check perf_event_paranoid and root/VM limits")
    rows = [r for _, d in everything for r in d.values()]
    raw = [k for k in (rows[0] if rows else {}) if k == "cycles" or k in COUNTERS]
    wrong = sum(1 for r in rows for k in raw if val(r, k) is not None and not 0 <= val(r, k) < 1e15)
    back = sum(int(val(r, "backwards") or 0) for r in rows)
    check(wrong == 0 and back == 0 if have else None, "no negative or wrapped count in %d runs" % len(everything), "%d wrong values, %d backwards" % (wrong, back))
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
    n = [val(d.get(("fetch", P)), "L1I-misses") for _, d in fe_detail]
    n = [x / CALLS for x in n if x is not None]
    if n:
        label(fe, ("fetch", P), "FRONT-END / instruction fetch", "fetch")
    else:
        check(None, "fetch -> FRONT-END / instruction fetch", "instruction-cache misses are not counted here")
    check(min(n) >= 0.5 if n else None, "fetch: at least one instruction-cache miss per two calls", "%.2f per call" % n[0] if n else "not counted")
    for i, (_, d) in enumerate(fe):
        r = d.get(("fetch", P))
        if val(r, "cycles"):
            say("      fetch, run %d: %.2f cycles per call; front-end stalls %.1f%% of the cycles; FRONT-END %s%%, front-end stalls without a cause %s%%"
                % (i + 1, val(r, "cycles") / CALLS, 100 * (val(r, "stall-frontend") or 0) / val(r, "cycles"), r.get("frontend_pct") or "n/m", r.get("fe_no_cause_pct") or "n/m"))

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

    say("\n-- repeatability over %d runs --" % RUNS)
    cats = ["compute_pct", "memory_pct", "frontend_pct", "system_pct", "waiting_pct", "unexplained_pct"]
    def stable(runs, key, name, limit):
        sp = [(spread([val(d.get(key), k) for _, d in runs]) or 0, k[:-4]) for k in cats]
        check(max(sp)[0] <= limit, "%s: every category within %d points of wall time" % (name, limit), "largest: %s %.1f" % (max(sp)[1], max(sp)[0]))
    # Threads that should run all the time test how the running time is divided. The operating system may still take
    # their core for a moment, which is not a fault of the harness: so shares of the RUNNING time, and the running time itself.
    for t in ("compute", "rand-mem", "seq-mem"):
        rs = [d.get((t, P)) for _, d in w]
        sp = [(spread([of_running(r, k) for r in rs]) or 0, k[:-4]) for k in cats if k != "waiting_pct"]
        check(max(sp)[0] <= 3, "%s: every category within 3 points of running time" % t, "largest: %s %.2f" % (max(sp)[1], max(sp)[0]))
        ms = [running_ms(r) for r in rs]
        ok = None not in ms and min(ms) > 0
        check(max(ms) <= 1.02 * min(ms) if ok else None, "%s: running time within 2%%" % t, "%.2f..%.2f ms (%.2f%%)" % (min(ms), max(ms), 100 * (max(ms) / min(ms) - 1)) if ok else "not measured")
        if ok:
            off = [val(r, "time_ms") - x for r, x in zip(rs, ms)]
            say("      %s waited %s ms (no limit: decided by the operating system)" % (t, " / ".join("%.2f" % x for x in off)))
    # Threads whose answer IS the waiting: shares of wall time.
    for t in ("sleeper", "shared1", "shared2", "shared3"):
        stable(w, (t, P), t, 3)
    for t in ("compute", "lookup"):
        stable(c, ("main", t), "checkpoint " + t, 3)
    stable(c, ("main", "init"), "checkpoint init", 5)      # one single 16 ms window per run, mostly the OS: less regular

    say("\n-- loops at other positions in memory (built with %s) --" % " ".join(LAYOUT[1:]))
    # The same instructions at other addresses. If the time does not change, the reasons must not change either. If it does
    # change, the position is a real cause for this program and board, and its shares may differ: then nothing is judged.
    def median(v):
        v = sorted(x for x in v if x is not None)
        return v[len(v) // 2] if v else None
    for key, name, one, two, limit in ([(("main", s), "checkpoint " + s, c, c2, 5 if s == "init" else 3) for s in ("init", "compute", "lookup")]
                                       + [((t, P), t, w, w2, 3) for t in ("compute", "rand-mem", "seq-mem")]):
        A, B = ([d[key] for _, d in runs if key in d] for runs in (one, two))
        ta, tb = (median([running_ms(r) for r in x]) for x in (A, B))
        known = have and ta and tb
        same = known and abs(tb / ta - 1) <= 0.02
        la, lb = (sorted(set(r["label"] for r in x)) for x in (A, B))
        gap = max((abs((median([of_running(r, k) or 0 for r in A]) or 0) - (median([of_running(r, k) or 0 for r in B]) or 0)), k[:-4]) for k in cats if k != "waiting_pct") if A and B else (0, "-")
        fa, fb = (median([100 * (val(r, "stall-frontend") or 0) / val(r, "cycles") for r in x if val(r, "cycles")]) or 0 for x in (A, B))
        if known:
            say("      %s: %.4f and %.4f ms (%+.1f%%); front-end stalls counted: %.1f%% and %.1f%% of the cycles%s"
                % (name, ta, tb, 100 * (tb / ta - 1), fa, fb, "" if same else "; the TIME changes with the position: not judged"))
        check(la == lb if same else None, "%s: the same label in both builds" % name, ", ".join(sorted(set(la + lb))))
        check(gap[0] <= limit if same else None, "%s: every category within %d points of running time" % (name + ", both builds", limit), "largest: %s %.1f" % (gap[1], gap[0]))

    total = [sum(val(r, k) or 0 for k in cats) for r in rows if (val(r, "pass") or 0) == 1 and (val(r, "time_ms") or 0) > 0]
    check(all(abs(x - 100) <= 1 for x in total), "the categories add up to 100% (+-1) in every row", "%.1f..%.1f%%" % (min(total), max(total)) if total else "-")
    if memory_direct:
        say("      (this board counts memory stalls directly: MEMORY is measured)")

    say("\nRESULT: %s   (%d passed, %d failed, %d skipped)" % ("FAIL" if results["FAIL"] else "PASS", results["PASS"], results["FAIL"], results["SKIP"]))
    for x in ("pmurun", "pmurun-O3", "workload", "border_case", "checkpoints", "demo", "fetch_case", "aligned-workload", "aligned-checkpoints"):
        os.remove(os.path.join(out, x))
    conditions(out, "after")
    with open(os.path.join(out, "acceptance.txt"), "w") as fh:
        fh.write("\n".join(log) + "\n")
    return 1 if results["FAIL"] else 0


COUNTERS = ("instructions", "L1D-misses", "L2-misses", "L3-misses", "stall-backend", "stall-memory", "stall-frontend", "stall-dependency",
            "active-cycles", "mispredicts", "fp-ops", "simd-ops", "data-walks", "loads", "stores", "int-ops", "branches", "L1I-misses",
            "L2I-misses", "instr-walks")

if __name__ == "__main__":
    sys.exit(main())
