#!/usr/bin/env python3
"""results.json files (one per board) -> summary.md. Usage: summarize.py OUT.md results_dir [results_dir ...]"""
import json
import os
import sys


def main():
    out, dirs = sys.argv[1], sys.argv[2:]
    lines = ["# Board results: memory and latency of the network", "",
             "Network latency in ms (p50 / p99 / p99.9 / max). Memory: peak extra system memory while the "
             "model runs (on the Jetson this includes the GPU's share, which comes from the same 8 GB). "
             "'valid' means at least 2000 frames and a matching golden check.", ""]
    for d in dirs:
        r = json.load(open(os.path.join(d, "results.json")))
        if not r:
            continue
        st = next(iter(r.values()))["settings"]
        lines += [f"## {st.get('board') or st.get('machine')} ({st['backend']})", "",
                  f"Settings: {', '.join(f'{k}={v}' for k, v in st.items() if k not in ('date_utc',))}", "",
                  "| model | precision | file MB | peak extra memory MB | peak RSS MB | preprocessing p50 ms | network p50 | p99 | p99.9 | max | frames | golden max diff | valid |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for k, v in r.items():
            n = v["network_ms"]
            lines.append(f"| {v['model']} | {v['precision']} | {v['file_MB']:.1f} | "
                         f"{v['memory']['peak_extra_system_MB']:.0f} | "
                         f"{v['memory'].get('peak_rss_MB', float('nan')):.0f} | {v['preprocess_ms']['p50']:.1f} | "
                         f"{n['p50']:.1f} | {n['p99']:.1f} | {n['p99_9']:.1f} | {n['max']:.1f} | {n['n']} | "
                         f"{max(v['golden_diff']):.1e} | {'yes' if v['valid_for_paper'] else 'no'} |")
        lines.append("")
    open(out, "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
