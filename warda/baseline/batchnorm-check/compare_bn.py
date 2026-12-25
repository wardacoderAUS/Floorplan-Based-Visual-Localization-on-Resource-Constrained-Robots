"""BatchNorm check: F3Loc's networks as released (BatchNorm in training mode) against .eval().

Usage: python compare_bn.py <new_results_dir> <baseline_results_dir>

The baseline folder holds the F3Loc reproduction (gibson_v1). It gives the "as released" side
and the fusion rows; its files are only read.
"""
import csv
import math
import os
import sys

import numpy as np

NAMES = {"d": "mono", "mvd": "multi-view", "comp_s": "hard selection", "comp": "fusion"}
SETS = ("gibson_f", "gibson_g")
NETS = ("d", "mvd", "comp_s")


def read(path):
    if not os.path.exists(path):
        return None
    with open(path) as f:
        f.readline()
        return list(csv.DictReader(f))


def col(rows, name):
    return np.array([float(r[name]) for r in rows])


def paired(a, b):
    """a, b: success per sample (bool), same samples. Difference b - a in points, 95% half-width,
    samples gained and lost."""
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    gained, lost, n = int((b & ~a).sum()), int((a & ~b).sum()), len(a)
    d = (gained - lost) / n
    half = 1.96 * math.sqrt(max(gained + lost - n * d * d, 0)) / n
    return 100 * d, 100 * half, gained, lost


def same_samples(x, y, keys):
    assert len(x) == len(y), f"different number of samples: {len(x)} and {len(y)}"
    for k in keys:
        assert [r[k] for r in x] == [r[k] for r in y], f"samples are not in the same order ({k})"


def wording(d, h):
    return "better" if d - h > 0 else ("worse" if d + h < 0 else "no clear difference")


def main():
    new, base = sys.argv[1], sys.argv[2]
    out = ["# BatchNorm check: F3Loc as released against evaluation mode", ""]
    summary = []

    # 1. control: today's software must still give the baseline's numbers
    c, b = read(f"{new}/obs_gibson_f_d_authors.csv"), read(f"{base}/obs_gibson_f_d.csv")
    if c and b:
        same_samples(b, c, ("data_idx", "scene"))
        rb, rc = 100 * np.mean(col(b, "err_m") < 1), 100 * np.mean(col(c, "err_m") < 1)
        moved = int((np.abs(col(b, "err_m") - col(c, "err_m")) > 0.05).sum())
        ok = abs(rb - rc) <= 0.3
        summary.append(f"- **Control:** mono as released gives R@1m {rc:.1f} now and {rb:.1f} in the "
                       f"baseline run ({moved} of {len(b)} predictions moved by more than 5 cm): "
                       + ("**OK**." if ok else "**STOP: the setup changed, do not use the rows below.**"))

    # 2. single images
    t = ["## Single images (R@1m, %)", "",
         "| Test set | Network | Samples | As released | Evaluation mode | Change (±95%) | Gained / lost | Scenes better / worse |",
         "|---|---|---|---|---|---|---|---|"]
    for ds in SETS:
        for net in NETS:
            a, e = read(f"{base}/obs_{ds}_{net}.csv"), read(f"{new}/obs_{ds}_{net}_eval.csv")
            if not (a and e):
                continue
            same_samples(a, e, ("data_idx", "scene"))
            sa, se = col(a, "err_m") < 1, col(e, "err_m") < 1
            d, h, g, l = paired(sa, se)
            sc = np.array([r["scene"] for r in a])
            ds_scene = [se[sc == s].mean() - sa[sc == s].mean() for s in dict.fromkeys(sc)]
            t.append(f"| {ds} | {NAMES[net]} | {len(a)} | {100 * sa.mean():.1f} | {100 * se.mean():.1f} | "
                     f"{d:+.1f} ± {h:.1f} | {g} / {l} | {sum(x > 0 for x in ds_scene)} / {sum(x < 0 for x in ds_scene)} |")
            if net == "d":
                summary.append(f"- **Mono on {ds}:** {100 * sa.mean():.1f} → {100 * se.mean():.1f} "
                               f"({d:+.1f} ± {h:.1f} points). Evaluation mode: **{wording(d, h)}**.")
    if len(t) > 4:
        out += t + [""]

    # 3. all distances
    t = ["## Single images, every metric (%)", "",
         "| Test set | Network | Mode | R@0.1m | R@0.5m | R@1m | R@1m30° |", "|---|---|---|---|---|---|---|"]
    for ds in SETS:
        for net in NETS + ("comp",):
            for mode, path in (("as released", f"{base}/obs_{ds}_{net}.csv"),
                               ("evaluation", f"{new}/obs_{ds}_{net}_eval.csv")):
                r = read(path)
                if not r:
                    continue
                e, o = col(r, "err_m"), col(r, "err_deg")
                v = [np.mean(e < .1), np.mean(e < .5), np.mean(e < 1), np.mean((e < 1) & (o < 30))]
                label = "evaluation (as released)" if net == "comp" else mode
                t.append(f"| {ds} | {NAMES[net]} | {label} | " + " | ".join(f"{100 * x:.1f}" for x in v) + " |")
    if len(t) > 4:
        out += t + [""]

    # 4. does fusion still help once every network is in evaluation mode?
    t = ["## Does fusion still help? (R@1m, %, every network in evaluation mode)", "",
         "| Test set | Compared with fusion | That network | Fusion | Fusion's advantage (±95%) |", "|---|---|---|---|---|"]
    for ds in SETS:
        f = read(f"{base}/obs_{ds}_comp.csv")
        for net in NETS:
            e = read(f"{new}/obs_{ds}_{net}_eval.csv")
            if not (f and e):
                continue
            same_samples(f, e, ("data_idx", "scene"))
            sf, se = col(f, "err_m") < 1, col(e, "err_m") < 1
            d, h, _, _ = paired(se, sf)
            t.append(f"| {ds} | {NAMES[net]} | {100 * se.mean():.1f} | {100 * sf.mean():.1f} | {d:+.1f} ± {h:.1f} |")
            if net == "d":
                summary.append(f"- **Fusion against corrected mono on {ds}:** {100 * sf.mean():.1f} against "
                               f"{100 * se.mean():.1f} ({d:+.1f} ± {h:.1f} points). Fusion: **{wording(d, h)}**.")
    if len(t) > 4:
        out += t + [""]

    # 5. walks with the filter, as counts because there are only 37
    t = ["## 100-frame walks with the filter (gibson_t)", "",
         "| Network | Mode | Walks that succeed (within 1 m) | SR@1m (%) | Mean RMSE, all walks (m) |", "|---|---|---|---|---|"]
    for net in NETS + ("comp",):
        rel = read(f"{base}/filt_{net}_traj.csv") or read(f"{new}/filt_{net}_authors_traj.csv")
        for mode, r in (("as released", rel), ("evaluation", read(f"{new}/filt_{net}_eval_traj.csv"))):
            if not r:
                continue
            s = col(r, "max_last10_err_m") < 1
            label = "evaluation (as released)" if net == "comp" else mode
            t.append(f"| {NAMES[net]} | {label} | {int(s.sum())} of {len(s)} | {100 * s.mean():.1f} | {col(r, 'rmse_m').mean():.2f} |")
    if len(t) > 4:
        out += t + ["", "Only 37 walks: one walk is 2.7 points, so differences of a few walks can be chance.", ""]

    print("\n".join(out[:2] + ["## In short", ""] + (summary or ["- Nothing finished yet."]) + [""] + out[2:]))


if __name__ == "__main__":
    main()
