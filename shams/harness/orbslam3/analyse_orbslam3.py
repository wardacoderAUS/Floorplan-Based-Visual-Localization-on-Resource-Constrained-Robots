#!/usr/bin/env python3
"""analyse_orbslam3.py - tables, figures and accuracy for an ORB-SLAM3 experiment folder.

    python3 orbslam3/analyse_orbslam3.py <experiment folder> [<MH_01_easy folder>]
    python3 orbslam3/analyse_orbslam3.py --compare <experiment A> <experiment B>

One experiment (the folder written by run_orbslam3.sh):
  results.md        tables for the README: threads (1-whole-program), sections per thread
                    (2-checkpoints), bottleneck of each thread, tracking time, accuracy
  summary.csv       every thread and section: median, min and max over the runs
  fig_threads.png   where each thread's time went (whole program)
  fig_sections.png  where each section's time went (checkpoints)
Accuracy (needs the dataset folder, for mav0/state_groundtruth_estimate0/data.csv):
  absolute trajectory error (ATE, RMSE) of every run in both modes, after a similarity
  (rotation, translation, scale) alignment, as usual for monocular SLAM. The ground truth
  (body frame) is moved to the camera with cam0/sensor.yaml, as in ORB-SLAM3's evaluation.

Two experiments (--compare): comparison.md and fig_compare.png in the first folder's parent.

Numbers: each run<i>.csv row is the average per call of a section; a table cell is the
median over the runs (min-max in summary.csv). Needs numpy; matplotlib for the figures.
"""
import csv, glob, os, re, statistics, sys
from collections import Counter, defaultdict

import numpy as np

CATS = ["compute_pct", "memory_pct", "stalled_pct", "kernel_pct", "waiting_pct"]
CAT_NAMES = ["COMPUTE", "MEMORY", "STALLED", "KERNEL", "WAITING"]
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]   # fixed categorical order
THREADS = ["Tracking", "LocalMapping", "LoopClosing", "library threads"]
# sections in the order of the program; parent = the section that contains it
ORDER = {
    "Tracking": ["frame-total", "orb-extract", "track", "track-motion", "track-refkf",
                 "bow", "track-localmap", "new-keyframe"],
    "LocalMapping": ["lm-process-kf", "lm-point-cull", "lm-new-points", "lm-neighbors",
                     "local-ba", "lm-kf-cull"],
    "LoopClosing": ["lc-detect", "lc-correct"],
}
PARENT = {"orb-extract": "frame-total", "track": "frame-total", "track-motion": "track",
          "track-refkf": "track", "bow": "track", "track-localmap": "track",
          "new-keyframe": "track"}
CONTAINERS = {"frame-total", "track"}           # contain other sections: never "the bottleneck"


# ---------------------------------------------------------------- reading
def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def read_csv(path):
    with open(path) as f:
        return [{k: (num(v) if num(v) is not None else v) for k, v in r.items()}
                for r in csv.DictReader(f)]


def base_thread(name):
    """'mono_euroc:1234' -> 'mono_euroc' (unnamed threads differ in id from run to run)"""
    return re.sub(r":\d+$", "", str(name))


def combine(rows):
    """several threads of one name in one run -> one row (times added, shares time-weighted)"""
    if len(rows) == 1:
        return dict(rows[0], n=1)
    t = sum(r["time_ms"] or 0 for r in rows) or 1
    out = {"thread": rows[0]["thread"], "section": rows[0]["section"], "n": len(rows)}
    for k, v in rows[0].items():
        if k in ("thread", "section", "label"):
            continue
        vals = [r[k] for r in rows if isinstance(r.get(k), float)]
        if not vals:
            out[k] = None
        elif k.endswith("_pct") or k in ("overlap",):
            out[k] = sum((r[k] or 0) * (r["time_ms"] or 0) for r in rows) / t
        else:
            out[k] = sum(vals)
    out["time_ms"] = t
    out["label"] = max(rows, key=lambda r: r["time_ms"] or 0)["label"]
    return out


def median_rows(per_run):
    """list (one per run) of rows of the same key -> median row, plus min/max of each field"""
    med, lo, hi = {}, {}, {}
    for k in per_run[0]:
        vals = [r.get(k) for r in per_run if isinstance(r.get(k), (int, float))]
        if vals:
            med[k], lo[k], hi[k] = statistics.median(vals), min(vals), max(vals)
        else:
            med[k] = lo[k] = hi[k] = Counter(r.get(k) for r in per_run).most_common(1)[0][0]
    med["nruns"] = len(per_run)
    return med, lo, hi


def load_mode(folder):
    """{key: [row per run]}; key = thread (whole program) or (thread, section) (checkpoints)"""
    data = defaultdict(list)
    files = sorted(glob.glob(os.path.join(folder, "run*.csv")),
                   key=lambda p: int(re.findall(r"\d+", os.path.basename(p))[0]))
    for path in files:
        groups, seen = defaultdict(list), set()
        for r in read_csv(path):
            name = base_thread(r["thread"])
            if name == "ALL":                          # pmurun's sum of all threads
                continue
            if r["section"] == "whole-program" and name in seen:
                # a thread started later inherits its creator's name (Linux copies it): the first
                # thread of a name is the named one, the others are started by libraries
                # (for example OpenCV's TBB worker pool, started from the Tracking thread)
                name = "library threads"
            seen.add(name)
            r["thread"] = name
            r["total_ms"] = (r["time_ms"] or 0) * (r["runs"] or 0)
            groups[(r["thread"], r["section"])].append(r)
        for (th, sec), rows in groups.items():
            data[th if sec == "whole-program" else (th, sec)].append(combine(rows))
    return data, len(files)


def tracking_times(folder):
    """median / mean tracking time per frame (seconds) printed by the patched mono_euroc"""
    try:
        text = open(os.path.join(folder, "output.txt"), errors="replace").read()
    except OSError:
        return [], []
    med = [float(x) for x in re.findall(r"median tracking time:\s*([0-9.eE+-]+)", text)]
    mean = [float(x) for x in re.findall(r"mean tracking time:\s*([0-9.eE+-]+)", text)]
    return med, mean


# ---------------------------------------------------------------- accuracy
def read_traj(path):
    """EuRoC/TUM format: timestamp tx ty tz qx qy qz qw (timestamp in ns or s)"""
    t, p = [], []
    for line in open(path):
        if not line.strip() or line.startswith("#"):
            continue
        v = [float(x) for x in line.replace(",", " ").split()]
        t.append(v[0]); p.append(v[1:4])
    t = np.array(t)
    if len(t) and t[0] < 1e12:              # seconds -> nanoseconds
        t = t * 1e9
    return t, np.array(p)


def quat_to_R(w, x, y, z):
    n = np.sqrt(w * w + x * x + y * y + z * z)[:, None, None]
    w, x, y, z = (v[:, None, None] / n for v in (w, x, y, z))
    return np.concatenate([
        np.concatenate([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], 2),
        np.concatenate([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], 2),
        np.concatenate([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], 2)], 1)


def read_T_BS(path):
    """camera-to-body transform (4x4) from EuRoC's cam0/sensor.yaml"""
    text = open(path).read()
    data = re.search(r"T_BS:.*?data:\s*\[([^\]]*)\]", text, re.S).group(1)
    return np.array([float(v) for v in data.replace("\n", " ").split(",")]).reshape(4, 4)


def read_groundtruth(path, T_BS=None):
    """EuRoC ground truth: the body (IMU) pose. With T_BS, the camera position instead:
    p_cam = p_body + R_body * t_BS (the camera is a few cm from the body origin, so the
    difference changes as the body rotates and must be removed before comparing)"""
    a = np.loadtxt(path, delimiter=",", comments="#", usecols=range(8))
    p = a[:, 1:4]
    if T_BS is not None:
        R = quat_to_R(a[:, 4], a[:, 5], a[:, 6], a[:, 7])
        p = p + R @ T_BS[:3, 3]
    return a[:, 0], p


def umeyama(src, dst):
    """similarity s, R, t minimising |dst - (s R src + t)| (Umeyama 1991)"""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    xs, xd = src - mu_s, dst - mu_d
    cov = xd.T @ xs / len(src)
    U, D, Vt = np.linalg.svd(cov)
    S = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        S[2, 2] = -1
    R = U @ S @ Vt
    s = np.trace(np.diag(D) @ S) / xs.var(0).sum()
    return s, R, mu_d - s * R @ mu_s


def ate(est_path, gt, max_dt_ns=20e6):
    """RMSE of the position error after Sim(3) alignment; matched poses; scale"""
    te, pe = read_traj(est_path)
    tg, pg = gt
    if len(te) < 3:
        return None
    idx = np.clip(np.searchsorted(tg, te), 1, len(tg) - 1)
    idx -= (te - tg[idx - 1]) < (tg[idx] - te)            # nearest ground-truth time
    ok = np.abs(tg[idx] - te) < max_dt_ns
    if ok.sum() < 3:
        return None
    s, R, t = umeyama(pe[ok], pg[idx[ok]])
    err = pg[idx[ok]] - (s * (R @ pe[ok].T).T + t)
    return {"rmse_m": float(np.sqrt((err ** 2).sum(1).mean())), "poses": int(ok.sum()),
            "scale": float(s)}


def accuracy(exp, dataset):
    gt_path = os.path.join(dataset, "mav0/state_groundtruth_estimate0/data.csv")
    if not os.path.isfile(gt_path):
        return None
    sensor = os.path.join(dataset, "mav0/cam0/sensor.yaml")
    gt = read_groundtruth(gt_path, read_T_BS(sensor) if os.path.isfile(sensor) else None)
    frames = len(glob.glob(os.path.join(dataset, "mav0/cam0/data/*.png")))
    res = {}
    for mode in ("1-whole-program", "2-checkpoints"):
        for kind in ("CameraTrajectory", "KeyFrameTrajectory"):
            for p in sorted(glob.glob(os.path.join(exp, mode, f"{kind}_run*.txt"))):
                i = int(re.findall(r"_run(\d+)", p)[0])
                a = ate(p, gt)
                if a:
                    res.setdefault((mode, i), {})[kind] = a
    return res, frames


# ---------------------------------------------------------------- tables
def f(v, d=1):
    return "-" if v is None or isinstance(v, str) else f"{v:.{d}f}"


def mem_levels(r):
    lv = [(r.get("l1_pct") or 0, "L1"), (r.get("l2_pct") or 0, "L2"), (r.get("l3_pct") or 0, "L3*")]
    tot = sum(v for v, _ in lv)
    return " / ".join(f"{n} {v / tot * 100:.0f}%" for v, n in lv) if tot > 0 else "-"


def hidden_share(r):
    tot = r.get("mem_total_ms") or 0
    return f"{100 * (r.get('mem_hidden_ms') or 0) / tot:.0f}%" if tot > 0 else "-"


def why(r):
    """one-line reason for a bottleneck, from its categories"""
    parts = sorted(zip(CATS, CAT_NAMES), key=lambda c: -(r.get(c[0]) or 0))
    k, name = parts[0]
    text = f"{name} {f(r.get(k), 0)}%"
    if name == "MEMORY" or (r.get("memory_pct") or 0) >= 15:
        text += f"; memory: {mem_levels(r)}, {hidden_share(r)} of its latency hidden"
    if name == "COMPUTE":
        text += f" (issue {f(r.get('issue_pct'), 0)}%, arithmetic waits {f(r.get('arith_pct'), 0)}%)"
    return text


def thread_table(whole):
    keys = [t for t in THREADS if t in whole] + sorted(k for k in whole if k not in THREADS)
    out = ["| Thread | time (s) | COMPUTE | MEMORY | STALLED | KERNEL | WAITING | preempted | blocked "
           "| memory levels | exposed / hidden memory (ms) | label |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|"]
    rows = {}
    for k in keys:
        m, lo, hi = median_rows(whole[k])
        rows[k] = (m, lo, hi)
        n = f" (x{m['n']:.0f})" if (m.get("n") or 1) > 1 else ""
        out.append(f"| {k}{n} | {m['time_ms'] / 1e3:.2f} | " + " | ".join(f(m.get(c)) for c in CATS)
                   + f" | {f(m.get('preempted_pct'))} | {f(m.get('blocked_pct'))} | {mem_levels(m)} "
                   f"| {f(m.get('mem_exposed_ms'), 0)} / {f(m.get('mem_hidden_ms'), 0)} | {m['label']} |")
    return out, rows


def section_tables(cps):
    out, rows, bottlenecks = [], {}, {}
    threads = [t for t in THREADS if any(k[0] == t for k in cps)]
    for th in threads:
        secs = [s for s in ORDER.get(th, []) if (th, s) in cps]
        secs += sorted(s for (t, s) in cps if t == th and s not in secs)
        out += [f"\n**{th}**\n",
                "| Section | calls | ms / call | total (s) | COMPUTE | MEMORY | STALLED | KERNEL | WAITING "
                "| memory levels | hidden memory | label |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|"]
        for s in secs:
            m, lo, hi = median_rows(cps[(th, s)])
            rows[(th, s)] = (m, lo, hi)
            name = ("&nbsp;&nbsp;" * depth(s)) + s
            out.append(f"| {name} | {m['runs']:.0f} | {f(m['time_ms'], 2)} | {m['total_ms'] / 1e3:.2f} | "
                       + " | ".join(f(m.get(c)) for c in CATS)
                       + f" | {mem_levels(m)} | {hidden_share(m)} | {m['label']} |")
        leaves = [s for s in secs if s not in CONTAINERS]
        if leaves:
            b = max(leaves, key=lambda s: rows[(th, s)][0]["total_ms"])
            busy = sum(rows[(th, s)][0]["total_ms"] for s in secs if s not in PARENT)
            bottlenecks[th] = (b, rows[(th, b)][0], busy)
    return out, rows, bottlenecks


def depth(s):
    d = 0
    while s in PARENT:
        s, d = PARENT[s], d + 1
    return d


# ---------------------------------------------------------------- figures
def plot_split(rows, labels, title, path, value_fmt):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib missing: no figure", path)
        return
    n = len(rows)
    fig, ax = plt.subplots(figsize=(8, 0.42 * n + 1.3), dpi=150)
    y = np.arange(n)[::-1]
    left = np.zeros(n)
    for c, name, col in zip(CATS, CAT_NAMES, COLORS):
        v = np.array([r.get(c) or 0 for r in rows])
        ax.barh(y, v, left=left, color=col, edgecolor="white", linewidth=1.5, height=0.62, label=name)
        for yi, l, w in zip(y, left, v):
            if w >= 9:
                ax.text(l + w / 2, yi, f"{w:.0f}", ha="center", va="center", fontsize=7, color="#191919")
        left += v
    ax.set_yticks(y, labels, fontsize=8)
    for yi, r in zip(y, rows):
        ax.text(101.5, yi, value_fmt(r), va="center", fontsize=7.5, color="#666666")
    ax.set_xlim(0, 100)
    ax.set_xlabel("share of the time (%)", fontsize=8, color="#666666")
    ax.tick_params(axis="x", labelsize=7, colors="#666666")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    ax.tick_params(axis="y", length=0)
    ax.set_title(title, fontsize=9, loc="left", color="#191919", pad=22)
    ax.legend(ncol=5, fontsize=7, frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0),
              handlelength=1.2, columnspacing=1.2, borderaxespad=0.2)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- one experiment
def analyse(exp, dataset=None):
    whole, n1 = load_mode(os.path.join(exp, "1-whole-program"))
    cps, n2 = load_mode(os.path.join(exp, "2-checkpoints"))
    md = [f"<!-- generated by orbslam3/analyse_orbslam3.py from {n1} + {n2} runs -->",
          "### Per thread (1-whole-program: pmurun, checkpoints off)",
          "Share of each thread's lifetime (%); median of the runs. Memory levels: share of the "
          "memory time at each level (* shared L3: estimate).\n"]
    t_lines, t_rows = thread_table(whole) if whole else (["(no data)"], {})
    md += t_lines
    md += ["\n### Per section (2-checkpoints)",
           "Average per call; median of the runs. Indented sections are inside the one above; "
           "`frame-total` and `track` contain other sections."]
    s_lines, s_rows, bott = section_tables(cps) if cps else (["(no data)"], {}, {})
    md += s_lines
    md += ["\n### Bottleneck of each thread", "| Thread | section | share of the thread's measured time | why |",
           "|---|---|---:|---|"]
    for th, (s, r, busy) in bott.items():
        md.append(f"| {th} | `{s}` | {100 * r['total_ms'] / busy:.0f}% | {why(r)} |")

    md += ["\n### Tracking time per frame (printed by mono_euroc)",
           "| Mode | median (ms) | mean (ms) | runs |", "|---|---:|---:|---:|"]
    tt = {}
    for mode in ("1-whole-program", "2-checkpoints"):
        med, mean = tracking_times(os.path.join(exp, mode))
        tt[mode] = (med, mean)
        if med:
            md.append(f"| {mode} | {1e3 * statistics.median(med):.2f} ({1e3 * min(med):.2f}-{1e3 * max(med):.2f}) "
                      f"| {1e3 * statistics.median(mean):.2f} | {len(med)} |")
    if all(tt[m][0] for m in tt):
        a, b = statistics.median(tt["1-whole-program"][1]), statistics.median(tt["2-checkpoints"][1])
        md.append(f"\nCheckpoint cost on the mean tracking time: {100 * (b - a) / a:+.1f}%.")

    acc = accuracy(exp, dataset) if dataset else None
    if acc:
        res, frames = acc
        md += ["\n### Accuracy (ATE after Sim(3) alignment, camera trajectory vs ground truth)",
               "| Mode | run | ATE RMSE (cm) | frames with a pose | keyframes | keyframe ATE (cm) |",
               "|---|---:|---:|---:|---:|---:|"]
        per_mode = defaultdict(list)
        for (mode, i), r in sorted(res.items()):
            c, k = r.get("CameraTrajectory"), r.get("KeyFrameTrajectory")
            if c:
                per_mode[mode].append(c["rmse_m"])
            md.append(f"| {mode} | {i} | {f(c and 100 * c['rmse_m'], 2)} | "
                      f"{c['poses'] if c else '-'} / {frames} | {k['poses'] if k else '-'} | "
                      f"{f(k and 100 * k['rmse_m'], 2)} |")
        md.append("")
        for mode, v in per_mode.items():
            md.append(f"- {mode}: ATE {100 * statistics.mean(v):.2f} cm mean, "
                      f"{100 * min(v):.2f}-{100 * max(v):.2f} cm over {len(v)} runs")

    open(os.path.join(exp, "results.md"), "w").write("\n".join(md) + "\n")

    # summary.csv: median, min, max of the main fields
    fields = ["time_ms", "runs", "total_ms"] + CATS + ["issue_pct", "arith_pct", "l1_pct", "l2_pct", "l3_pct",
              "preempted_pct", "blocked_pct", "explained_pct", "mem_total_ms", "mem_exposed_ms", "mem_hidden_ms"]
    with open(os.path.join(exp, "summary.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["mode", "thread", "section", "nruns"] + [f"{x}_{s}" for x in fields for s in ("median", "min", "max")]
                   + ["label"])
        for mode, rows in (("whole-program", {(k, "whole-program"): v for k, v in t_rows.items()}), ("checkpoints", s_rows)):
            for (th, sec), (m, lo, hi) in rows.items():
                w.writerow([mode, th, sec, m["nruns"]] + [("" if not isinstance(d.get(x), (int, float)) else round(d[x], 4))
                            for x in fields for d in (m, lo, hi)] + [m["label"]])

    if t_rows:
        keys = list(t_rows)
        plot_split([t_rows[k][0] for k in keys], keys, "Where each thread's time went (whole program)",
                   os.path.join(exp, "fig_threads.png"), lambda r: f"{r['time_ms'] / 1e3:.1f} s")
    if s_rows:
        keys = list(s_rows)                                       # program order, nested indented
        plot_split([s_rows[k][0] for k in keys],
                   [f"{k[0]}: " + "  " * depth(k[1]) + k[1] + (" (contains others)" if k[1] in CONTAINERS else "")
                    for k in keys],
                   "Where each section's time went (per call, checkpoints)",
                   os.path.join(exp, "fig_sections.png"), lambda r: f"{r['time_ms']:.2f} ms x {r['runs']:.0f}")
    print("written:", ", ".join(p for p in ("results.md", "summary.csv", "fig_threads.png", "fig_sections.png")
                                 if os.path.exists(os.path.join(exp, p))), "in", exp)
    return t_rows, s_rows, bott, tt, acc


# ---------------------------------------------------------------- two boards
def compare(a, b):
    na, nb = os.path.basename(a.rstrip("/")), os.path.basename(b.rstrip("/"))
    ra, rb = analyse(a), analyse(b)
    md = [f"### {na} vs {nb}", "",
          f"| Thread / section | {na} ms/call | {nb} ms/call | ratio | {na} label | {nb} label |",
          "|---|---:|---:|---:|---|---|"]
    for k, (m, _, _) in ra[0].items():
        if k in rb[0]:
            mb = rb[0][k][0]
            md.append(f"| {k} (whole thread, s) | {m['time_ms'] / 1e3:.2f} | {mb['time_ms'] / 1e3:.2f} | "
                      f"{m['time_ms'] / mb['time_ms']:.2f} | {m['label']} | {mb['label']} |")
    common = [k for k in ra[1] if k in rb[1]]
    for k in common:
        m, mb = ra[1][k][0], rb[1][k][0]
        md.append(f"| {k[0]}: {k[1]} | {f(m['time_ms'], 2)} | {f(mb['time_ms'], 2)} | "
                  f"{m['time_ms'] / mb['time_ms']:.2f} | {m['label']} | {mb['label']} |" if mb["time_ms"] else "")
    md += ["", "Ratio > 1: the first board is slower."]
    out = os.path.join(os.path.dirname(os.path.abspath(a)), "comparison.md")
    open(out, "w").write("\n".join(md) + "\n")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        keys = [k for k in common if k[1] not in CONTAINERS]
        y = np.arange(len(keys))[::-1]
        fig, ax = plt.subplots(figsize=(8, 0.4 * len(keys) + 1.2), dpi=150)
        for j, (res, name, col) in enumerate(((ra, na, COLORS[0]), (rb, nb, COLORS[1]))):
            v = [res[1][k][0]["time_ms"] for k in keys]
            ax.barh(y + (0.2 if j == 0 else -0.2), v, height=0.38, color=col, label=name)
        ax.set_xscale("log")
        ax.set_yticks(y, [f"{k[0]}: {k[1]}" for k in keys], fontsize=8)
        ax.set_xlabel("time per call (ms, log scale)", fontsize=8, color="#666666")
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.legend(fontsize=7, frameon=False)
        fig.tight_layout()
        fig.savefig(os.path.join(os.path.dirname(out), "fig_compare.png"), bbox_inches="tight")
        plt.close(fig)
    except ImportError:
        pass
    print("written:", out)


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 3 and args[0] == "--compare":
        compare(args[1], args[2])
    elif len(args) in (1, 2):
        analyse(args[0], os.path.expanduser(args[1]) if len(args) == 2 else None)
    else:
        sys.exit(__doc__)
