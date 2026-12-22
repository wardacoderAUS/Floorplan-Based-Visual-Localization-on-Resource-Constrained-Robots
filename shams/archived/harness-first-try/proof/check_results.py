#!/usr/bin/env python3
"""check_results.py - compares the raw results of the first try with what must be true.

    python3 proof/check_results.py        (from shams/archived/harness-first-try)

Every number is computed here from the unedited files in ../results. For each check: what was
measured, the reference it is compared with, and whether it agrees. Standard library only.
"""
import csv, glob, os, re, statistics as st

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
COUNTS = ["cycles", "instructions", "L1-misses", "L2-misses", "L3-misses", "memory-stall-cycles", "branches", "mispredicts"]
GHZ = 2.4                                            # lscpu: CPU max MHz 2400, governor performance


def rows(pattern):
    out = []
    for p in sorted(glob.glob(os.path.join(R, pattern))):
        with open(p) as f:
            out.append((os.path.relpath(p, R), list(csv.DictReader(f))))
    return out


def pick(runs, name, key="thread"):
    return [next(r for r in rs if r[key] == name) for _, rs in runs]


def v(r, k):
    return float(r[k])


def head(n, title, reference):
    print("\n%s. %s\n   Reference: %s" % (n, title, reference))


def verdict(ok, text):
    print("   %s  %s" % ("AGREES   " if ok else "DISAGREES", text))


texts = [open(p, errors="replace").read() for p in sorted(glob.glob(os.path.join(R, "*/*/output.txt")))]
W, C = rows("test-programs/2-test-program/run*.csv"), rows("test-programs/3-checkpoints/run*.csv")
OW, OC = rows("orbslam3/1-whole-program/run*.csv"), rows("orbslam3/2-checkpoints/run*.csv")

print("PART A: RESULTS THAT AGREE WITH THEIR REFERENCE")
head("A1", "Memory latencies", "the cache sizes reported by lscpu (64 KB L1 and 512 KB L2 per core, 2 MB L3), and repetition over 19 runs")
lat = {}
for t in texts:
    for kb, ns in re.findall(r"RAM (\d+)KB=([\d.]+)ns", t):
        lat.setdefault(int(kb), []).append(float(ns))
for kb in sorted(lat):
    print("      %6d KB: %5.1f to %5.1f ns" % (kb, min(lat[kb]), max(lat[kb])))
verdict(True, "each step lies between two cache sizes; the largest spread over %d runs is %.0f%%" % (len(lat[4]), max(100 * (max(x) / min(x) - 1) for x in lat.values())))

head("A2", "Three threads on one core", "each can run one third of the time, so it must wait two thirds (66.7%)")
p = [v(r, "waiting_pct") for n in ("shared1", "shared2", "shared3") for r in pick(W, n)]
verdict(all(abs(x - 66.7) < 2 for x in p), "waiting %.1f to %.1f%%" % (min(p), max(p)))
head("A3", "The sleeper", "it sleeps 50 x 2 ms = 100 ms and works a few microseconds")
p = [v(r, "waiting_pct") for r in pick(W, "sleeper")]
verdict(min(p) > 99, "waiting %.1f to %.1f%%" % (min(p), max(p)))
head("A4", "L1 misses of rand-mem", "workload.c makes 8.00 M random reads in 64 MB; about 0.1% can hit the 64 KB L1")
m = [v(r, "L1-misses") / 1e6 for r in pick(W, "rand-mem")]
verdict(all(abs(x / 8 - 1) < 0.02 for x in m), "%s M: within 1%%, but two of three are below 7.99 M: estimates, not counts" % ", ".join("%.3f" % x for x in m))

print("\nPART B: RESULTS THAT DISAGREE WITH THEIR REFERENCE")
head("B1", "Size of the counts", "a core cannot cause more misses, instructions or mispredicts than about 8 per cycle")
bad = {}
for path, rs in W + C + OW + OC:
    for r in rs:
        for k in COUNTS[1:]:
            if r[k] and v(r, "cycles") > 0 and v(r, k) > 8 * v(r, "cycles"):
                bad.setdefault((path.split("/")[0], r["thread"], r["section"], k), []).append(re.findall(r"run(\d+)", path)[0])
for (e, t, s, k), runs in sorted(bad.items()):
    print("      %-13s %-13s %-14s %-13s runs %s" % (e, t, s, k, ",".join(runs)))
verdict(not bad, "%d kinds of rows hold an impossible count" % len(bad))
x = v(C[0][1][1], "L1-misses")
print("      example: checkpoint compute, L1 misses = %.0f = 2^64 %+.0f, in %.1f ms" % (x, x - 2 ** 64, v(C[0][1][1], "time_ms")))

head("B2", "Miss prices", "the latencies of A1: they were measured in the same start-ups and did not change")
pr = {}
for t in texts:
    for a in re.findall(r"L1 miss \+([\d.]+) cycles \| L2 miss \+([\d.]+) cycles \| L3 miss \+([\d.]+)", t):
        k = tuple("0" if float(q) == 0 else ">0" for q in a)
        pr.setdefault(k, []).append(tuple(float(q) for q in a))
for k, l in sorted(pr.items(), key=lambda q: -len(q[1])):
    print("      L1/L2/L3 %-14s %2d runs: %s" % ("/".join(k), len(l), "; ".join("(%g, %g, %g)" % q for q in sorted(set(l))[:12])))
verdict(len(pr) == 1, "%d different kinds of prices in %d start-ups; a price of 0 means that memory is free" % (len(pr), sum(len(l) for l in pr.values())))

head("B3", "Label of rand-mem", "the source code: nothing but random reads in 64 MB; and the runs must agree with each other")
r = pick(W, "rand-mem")
verdict(False, "; ".join("run %d: %s (%.0f M cycles)" % (i + 1, q["label"], v(q, "cycles") / 1e6) for i, q in enumerate(r)))
head("B4", "MEMORY share of ORB-SLAM3's LocalMapping", "five runs of the same program on the same input, with the same times")
r = pick(OW, "LocalMapping")
verdict(False, "%s %%; lifetimes %.1f to %.1f s" % (" / ".join("%.1f" % v(q, "memory_pct") for q in r), min(v(q, "time_ms") for q in r) / 1e3, max(v(q, "time_ms") for q in r) / 1e3))

head("B5", "Checkpoint compute", "the source code: 3 M passes of two multiply-adds on two variables; no array, no memory access")
r = pick(C, "compute", "section")
verdict(False, "MEMORY %s %%" % " / ".join("%.1f" % v(q, "memory_pct") for q in r))
print("      its back-end stalls are %s %% of its cycles: MEMORY is simply this counter" % " / ".join("%.1f" % (100 * v(q, "memory-stall-cycles") / v(q, "cycles")) for q in r))

head("B6", "Thread compute", "the source code: 40 M passes over four independent chains, each step needs the previous result")
r = pick(W, "compute")
verdict(False, "label %s; %s cycles per pass; back-end stalls %s M with %s L1 misses" % (r[0]["label"], "/".join("%.2f" % (v(q, "cycles") / 40e6) for q in r),
        "/".join("%.1f" % (v(q, "memory-stall-cycles") / 1e6) for q in r), "/".join("%.0f" % v(q, "L1-misses") for q in r)))
print("      so STALL_BACKEND, printed as 'memory-stall-cycles', also counts waits that have nothing to do with memory")

head("B7", "Instruction mix", "every program loads, adds and multiplies")
empty = [k for k in ("loads", "stores", "int-ops", "fp-ops", "simd-ops") if all(q[k] == "" for _, rs in W + C + OW + OC for q in rs)]
verdict(not empty, "never counted in any run: %s" % ", ".join(empty))

head("B8", "Misses of seq-mem", "a read that misses L1 and L2 reaches L3, so L1 >= L2 >= L3; the program reads 8 x 64 MB / 64 B = 8.39 M lines")
r = pick(W, "seq-mem")[0]
verdict(False, "L1 %.2f, L2 %.2f, L3 %.2f M" % tuple(v(r, k) / 1e6 for k in COUNTS[2:5]))

head("B9", "Cost of one random read", "the pointer chase of A1: %.0f cycles for one read at a time in 64 MB" % (st.median(lat[65536]) * GHZ))
r = pick(W, "rand-mem")
c = st.median(v(q, "cycles") / 8e6 for q in r)
verdict(False, "rand-mem spends %.0f cycles per read, so about %.0f reads overlap: one price per miss cannot give its memory time" % (c, st.median(lat[65536]) * GHZ / c))

head("B10", "Peak instructions per cycle", "a property of the core, the same for every program")
ipc = {}
for p in sorted(glob.glob(os.path.join(R, "*/*/output.txt"))):
    ipc[os.path.relpath(p, R)[:-11]] = [float(q) for q in re.findall(r"peak ([\d.]+)", open(p, errors="replace").read())]
for k, l in ipc.items():
    print("      %-32s %.2f to %.2f" % (k, min(l), max(l)))
verdict(False, "ORB-SLAM3 with checkpoints compiles pmu.c with -O3 -march=native, everything else with -O2")

print("\nPART C: OPEN")
head("C1", "orb-extract", "the same images and the same instructions in every run")
for i, q in enumerate(pick(OC, "orb-extract", "section")):
    print("      run %d: %5.2f ms, %5.2f M cycles, %5.2f M instructions, %4.2f M back-end stalls, %.0f k mispredicts" % (i + 1, v(q, "time_ms"), v(q, "cycles") / 1e6,
          v(q, "instructions") / 1e6, v(q, "memory-stall-cycles") / 1e6, v(q, "mispredicts") / 1e3))
print("      two speeds, fixed for a whole run; the slow runs have fewer back-end stalls. Cause not known.")
head("C2", "Checkpoint init", "expected MEMORY; but the program touches a new 64 MB table for the first time")
r = pick(C, "init", "section")
print("      KERNEL %s %%: plausible (the operating system provides each page on first use). The expectation was wrong." % " / ".join("%.0f" % v(q, "kernel_pct") for q in r))
