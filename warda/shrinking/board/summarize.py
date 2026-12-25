#!/usr/bin/env python3
"""results.json files (one per board) -> summary.md. Usage: summarize.py OUT.md results_dir [results_dir ...]"""
import json
import os
import sys


def num(v, key):
    x = v["memory"].get(key)
    return "–" if x is None else f"{x:.0f}"


def main():
    out, dirs = sys.argv[1], sys.argv[2:]
    lines = ["# Board results: memory and latency of the network", "",
             "Network latency in ms (p50 / p99 / p99.9 / max). Memory: peak extra system memory while the "
             "model runs, including what was pushed to swap (on the Jetsons this covers the GPU too, which shares the same memory). "
             "'valid' means at least 2000 frames and a matching golden check.", ""]
    for d in dirs:
        def load(name):
            p = os.path.join(d, name)
            return json.load(open(p)) if os.path.exists(p) else {}
        r, failed = load("results.json"), load("failures.json")
        if not r and not failed:
            continue
        st = next(iter((r or failed).values()))["settings"]
        lines += [f"## {st.get('board') or st.get('machine')} ({st['backend']})", "",
                  f"Settings: {', '.join(f'{k}={v}' for k, v in st.items() if k not in ('date_utc',))}", "",
                  "| model | precision | file MB | peak extra memory MB | of which swap MB | peak while building MB | peak RSS MB | preprocessing p50 ms | network p50 | p99 | p99.9 | max | frames | golden max diff | valid |",
                  "|" + "---|" * 15]
        for k, v in r.items():
            n = v["network_ms"]
            lines.append(f"| {v['model']} | {v['precision']} | {v['file_MB']:.1f} | "
                         f"{v['memory']['peak_extra_system_MB']:.0f} | "
                         f"{num(v, 'swap_used_MB')} | {num(v, 'build_peak_extra_MB')} | {num(v, 'peak_rss_MB')} | {v['preprocess_ms']['p50']:.1f} | "
                         f"{n['p50']:.1f} | {n['p99']:.1f} | {n['p99_9']:.1f} | {n['max']:.1f} | {n['n']} | "
                         f"{max(v['golden_diff']):.1e} | {'yes' if v['valid_for_paper'] else 'no'} |")
        lines.append("")
        if failed:
            lines += ["Did not run:", ""] + [f"- {k}: **{v['reason']}** (details in failures.json)" for k, v in failed.items()] + [""]
    open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
