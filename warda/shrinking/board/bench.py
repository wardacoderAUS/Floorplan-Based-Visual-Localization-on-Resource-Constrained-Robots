#!/usr/bin/env python3
"""Memory and latency of the localization networks on the Raspberry Pi 5 and the Jetsons (Nano, Orin Nano).

Works with Python 3.6 and TensorRT 8.2 (Jetson Nano) up to TensorRT 10 (Orin Nano).
One script for all boards and both models (F3Loc and UnLoc). It reads a deploy folder made
in Colab (models/*.onnx, golden/, board_manifest.json) and, for each model:

  1. Correctness: runs the golden test images and compares with the outputs Colab expects.
  2. Warm-up: runs until the board temperature stops rising (plan, Appendix C item 4).
  3. Memory: peak extra system memory while the model runs (drop in MemAvailable plus growth in
     swap, sampled every 20 ms; on the Jetsons the CPU and GPU share this memory, so it covers
     both). Pi 5 also gets the peak RSS of the process. A model that does not fit is recorded as
     a result in failures.json, and the run goes on with the next one.
  4. Latency: at least 2000 frames (default), reported as p50 / p99 / p99.9 / max, never a mean.

Backends:
  --backend ort   ONNX Runtime on the CPU (Pi 5). Times preprocessing and network per frame.
  --backend trt   TensorRT through trtexec (Jetson). Builds one engine per precision, times the
                  network with trtexec's per-inference export (includes host<->GPU copies), and
                  times the preprocessing separately on the CPU.

Output (in --out): one CSV per model and precision (settings in the header lines starting
with '#'), plus results.json with one summary row each. summarize.py turns them into
summary.md.

These are micro-benchmarks of the network. The paper's end-to-end numbers go through
Shams's timing harness.
"""
import argparse
import datetime
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np

MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)


# --------------------------------------------------------------------------------------
# Preprocessing (identical to the Colab side)
# --------------------------------------------------------------------------------------

def preprocess(img_bgr_u8, kind, in_shape):
    """uint8 BGR image (as cv2.imread gives it) -> (1, 3, h, w) float32 network input.

    f3loc: F3Loc's datasets: resize (INTER_AREA) if the model is smaller than the image,
           float, BGR->RGB, /255, ImageNet mean/std.
    unloc: UnLoc's dataset normalisation at the native size, then Depth Anything's resize to
           the model size (cubic), as UnLoc's `da_transform` does.
    """
    import cv2
    h, w = int(in_shape[2]), int(in_shape[3])
    img = img_bgr_u8
    if kind == "f3loc" and img.shape[:2] != (h, w):
        img = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
    img = img.astype(np.float32)
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB) / 255.0
    img -= MEAN
    img /= STD
    if kind == "unloc":
        img = cv2.resize(img, (w, h), interpolation=cv2.INTER_CUBIC)
    elif kind != "f3loc":
        raise ValueError(f"unknown preprocessing {kind}")
    return np.ascontiguousarray(img.transpose(2, 0, 1)[None], dtype=np.float32)


# --------------------------------------------------------------------------------------
# Board state: temperature, memory, settings
# --------------------------------------------------------------------------------------

def run(cmd, **kw):
    """subprocess.run that returns text; spelled the way Python 3.6 (Jetson Nano) accepts."""
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, **kw)


def temp_c():
    """Hottest sensor. The Jetson Nano's PMIC-Die sensor always says 100 C, so it is left out."""
    vals = []
    for z in sorted(os.listdir("/sys/class/thermal")) if os.path.isdir("/sys/class/thermal") else []:
        p = f"/sys/class/thermal/{z}/temp"
        if "pmic" in read(f"/sys/class/thermal/{z}/type", "").lower():
            continue
        try:
            vals.append(int(open(p).read().strip()) / 1000.0)
        except Exception:
            pass
    return max(vals) if vals else float("nan")


def meminfo_mb(*keys):
    """Sum of /proc/meminfo entries, in MB."""
    try:
        vals = {l.split(":")[0]: int(l.split()[1]) / 1024.0 for l in open("/proc/meminfo") if ":" in l}
        return sum(vals[k] for k in keys)
    except Exception:
        return float("nan")


def mem_available_mb():
    return meminfo_mb("MemAvailable")


class MemSampler:
    """Memory taken while running, sampled every 20 ms in a background thread.

    The Jetson Nano swaps when its 4 GB run out, which would hide the memory a model needs, so
    memory pushed out to swap is counted too, and reported on its own.
    """

    def __init__(self, period=0.02):
        self.period, self._stop = period, False
        self.avail0, self.swap0 = mem_available_mb(), meminfo_mb("SwapFree")
        self.peak_extra, self.peak_swap = 0.0, 0.0
        self.t = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop:
            swap = max(0.0, self.swap0 - meminfo_mb("SwapFree"))
            self.peak_swap = max(self.peak_swap, swap)
            self.peak_extra = max(self.peak_extra, self.avail0 - mem_available_mb() + swap)
            time.sleep(self.period)

    def __enter__(self):
        self.t.start()
        return self

    def __exit__(self, *a):
        self._stop = True
        self.t.join()


def rss_peak_mb():
    """High-water mark of this process's resident memory (VmHWM)."""
    try:
        for line in open("/proc/self/status"):
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return float("nan")


def read(path, default="n/a"):
    try:
        return open(path).read().strip()
    except Exception:
        return default


def sh(cmd):
    try:
        return run(cmd, shell=True, timeout=30).stdout.strip()
    except Exception:
        return "n/a"


def settings(args):
    s = {
        "date_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "host": platform.node(), "machine": platform.machine(),
        "board": read("/proc/device-tree/model").replace("\x00", ""),
        "kernel": platform.release(), "python": platform.python_version(),
        "backend": args.backend, "core_mask": sh(f"taskset -cp {os.getpid()}").split(":")[-1].strip(),
        "sched": sh(f"chrt -p {os.getpid()}").replace("\n", "; "),
        "kit_git": sh(f"git -C {os.path.dirname(os.path.abspath(__file__))} rev-parse --short HEAD") or "n/a",
        "stressor": args.stressor, "ram_MB": round(meminfo_mb("MemTotal")), "swap_MB": round(meminfo_mb("SwapTotal")),
    }
    if args.backend == "ort":
        import onnxruntime as ort
        s["onnxruntime"] = ort.__version__
        s["ort_threads"] = args.threads
        s["governor"] = read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
        s["cpu_khz_min_max_cur"] = "/".join(read(f"/sys/devices/system/cpu/cpu0/cpufreq/scaling_{k}_freq")
                                            for k in ("min", "max", "cur"))
    else:
        s["trtexec"] = args.trtexec
        s["tensorrt"] = sh("dpkg-query -W -f='${Version}' tensorrt 2>/dev/null") or "n/a"
        s["workspace_MB"] = args.workspace_mb
        s["power_mode"] = sh("nvpmodel -q 2>/dev/null | tr '\\n' ' '")
        s["jetpack_l4t"] = read("/etc/nv_tegra_release").split("\n")[0]
    return s


def warm_up(step, min_s=60, max_s=900, window_s=60, tol_c=0.5, log=print):
    """Run `step()` until the temperature rises less than tol_c over window_s (or max_s)."""
    t0 = time.time()
    hist = []
    while True:
        step()
        now = time.time() - t0
        hist.append((now, temp_c()))
        old = [t for (s, t) in hist if s <= now - window_s]
        if now >= min_s and old and (hist[-1][1] - old[-1]) < tol_c:
            log(f"  warm-up done after {now:.0f} s, temperature {hist[-1][1]:.1f} C (plateau)")
            return now, hist[-1][1]
        if now >= max_s:
            log(f"  warm-up stopped at {max_s} s, temperature {hist[-1][1]:.1f} C (no plateau)")
            return now, hist[-1][1]


def frames_for(m, backend, args):
    """--frames, else the manifest's count (a number, or one per backend)."""
    if args.frames:
        return args.frames
    f = m.get("frames", 2000)
    return int(f.get(backend, 2000)) if isinstance(f, dict) else int(f)


def pct(x):
    x = np.asarray(x, dtype=float)
    return dict(p50=float(np.percentile(x, 50)), p99=float(np.percentile(x, 99)),
                p99_9=float(np.percentile(x, 99.9)), max=float(x.max()), n=int(x.size))


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def write_csv(path, header, cols, rows):
    with open(path, "w") as f:
        for k, v in header.items():
            f.write(f"# {k}: {v}\n")
        f.write(",".join(cols) + "\n")
        for r in rows:
            f.write(",".join(f"{v:.4f}" if isinstance(v, float) else str(v) for v in r) + "\n")


# --------------------------------------------------------------------------------------
# Golden check
# --------------------------------------------------------------------------------------

def golden_diff(outputs, expected):
    """Max |difference| over the golden images, per output (metres for depths)."""
    exp = np.asarray(expected, dtype=np.float32)
    got = np.asarray(outputs, dtype=np.float32)
    if exp.ndim == 2:            # (N, 40): one output
        got = got.reshape(exp.shape)
        return [float(np.abs(got - exp).max())]
    got = got.reshape(exp.shape)  # (N, k, 40): k outputs
    return [float(np.abs(got[:, i] - exp[:, i]).max()) for i in range(exp.shape[1])]


# --------------------------------------------------------------------------------------
# ONNX Runtime (Pi 5)
# --------------------------------------------------------------------------------------

def run_ort(name, m, deploy, golden_imgs, expected, args, log):
    import onnxruntime as ort
    path = f"{deploy}/models/{m['file']}"
    base_rss = rss_peak_mb()
    so = ort.SessionOptions()
    so.intra_op_num_threads = args.threads
    so.log_severity_level = 3
    with MemSampler() as ms:
        sess = ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])
        inp = sess.get_inputs()[0]
        shape = m["input_shape"]

        def infer(x):
            return sess.run(None, {inp.name: x})

        # 1. golden
        outs = []
        for im in golden_imgs:
            o = infer(preprocess(im, m["preprocess"], shape))
            outs.append(np.stack([np.asarray(v).reshape(-1) for v in o]) if len(o) > 1 else np.asarray(o[0]).reshape(-1))
        diffs = golden_diff(outs, expected)
        log(f"  golden: max |diff| per output {['%.2e' % d for d in diffs]} (tolerance {m['golden_tol']})")

        # 2. warm-up on the real pipeline (preprocessing + network)
        x0 = golden_imgs[0]
        warm_s, warm_c = warm_up(lambda: infer(preprocess(x0, m["preprocess"], shape)),
                                 min_s=args.warmup_min, max_s=args.warmup_max, log=log)

        # 3./4. measured window
        rows, pre_ms, net_ms, tot_ms = [], [], [], []
        n = frames_for(m, "ort", args)
        for i in range(n):
            im = golden_imgs[i % len(golden_imgs)]
            t0 = time.perf_counter()
            x = preprocess(im, m["preprocess"], shape)
            t1 = time.perf_counter()
            infer(x)
            t2 = time.perf_counter()
            p, q = (t1 - t0) * 1e3, (t2 - t1) * 1e3
            pre_ms.append(p); net_ms.append(q); tot_ms.append(p + q)
            rows.append((i, p, q, p + q, temp_c() if i % 50 == 0 else ""))
            if (i + 1) % max(1, n // 10) == 0:
                log(f"  {i + 1}/{n} frames, network p50 so far {np.percentile(net_ms, 50):.1f} ms")
    mem = dict(peak_extra_system_MB=ms.peak_extra, swap_used_MB=ms.peak_swap, peak_rss_MB=rss_peak_mb(),
               rss_before_model_MB=base_rss)
    return dict(golden_diff=diffs, warmup_s=warm_s, temp_c=warm_c, memory=mem,
                preprocess_ms=pct(pre_ms), network_ms=pct(net_ms), total_ms=pct(tot_ms)), \
        ("frame", "preprocess_ms", "network_ms", "total_ms", "temp_c"), rows


# --------------------------------------------------------------------------------------
# TensorRT via trtexec (Jetson)
# --------------------------------------------------------------------------------------

class DoesNotFit(RuntimeError):
    """The model ran out of memory on this board."""


def trtexec(args, *a):
    cmd = [args.trtexec] + list(a)
    r = run(cmd)
    if r.returncode != 0:
        text = r.stdout[-3000:] + "\n" + r.stderr[-2000:]
        killed = r.returncode in (-9, 137)       # Linux stops the process when memory runs out
        if killed or re.search(r"out of memory|OutOfMemory|bad_alloc|NvMapMemAlloc|Cannot allocate memory", text, re.I):
            raise DoesNotFit(f"trtexec ran out of memory{' (stopped by Linux)' if killed else ''}\n{text}")
        raise RuntimeError(f"trtexec failed: {' '.join(cmd)}\n{text}")
    return r.stdout


def build_flags(args):
    """TensorRT 8.2 (Jetson Nano) and TensorRT 10 (Orin Nano) name these two options differently."""
    h = run([args.trtexec, "--help"])
    text = h.stdout + h.stderr
    return ["--skipInference" if "--skipInference" in text else "--buildOnly",
            f"--memPoolSize=workspace:{args.workspace_mb}" if "--memPoolSize" in text else f"--workspace={args.workspace_mb}"]


def has_int8_gpu():
    """The Jetson Nano's GPU has no int8 instructions; the Orin Nano's does."""
    board = read("/proc/device-tree/model", "").lower()
    return not ("jetson nano" in board or "jetson-nano" in board)


def parse_export_output(path):
    """trtexec --exportOutput JSON: [{name, dimensions, values}, ...] -> {name: array}."""
    data = json.load(open(path))
    return {d["name"]: np.asarray(d["values"], dtype=np.float32) for d in data}


def run_trt(name, m, prec, deploy, golden_imgs, expected, args, log, work):
    path = f"{deploy}/models/{m['file']}"
    engine = f"{work}/{name}_{prec}.plan"
    flags = {"fp32": [], "fp16": ["--fp16"], "int8": args.trt_int8_flags.split()}[prec]
    inp_name = m["input_name"]
    shape = m["input_shape"]
    if not os.path.exists(engine):
        log(f"  building TensorRT engine ({prec}) ...")
        t0 = time.time()
        with MemSampler() as mb:
            trtexec(args, f"--onnx={path}", f"--saveEngine={engine}.part", *(flags + build_flags(args)))
        os.replace(engine + ".part", engine)
        json.dump(dict(build_s=time.time() - t0, build_peak_extra_MB=mb.peak_extra, build_swap_MB=mb.peak_swap),
                  open(engine + ".json", "w"))
        log(f"  engine built in {time.time() - t0:.0f} s, peak extra memory {mb.peak_extra:.0f} MB (swap {mb.peak_swap:.0f} MB)")

    # 1. golden: one trtexec call per image, inputs as raw float32
    outs = []
    for i, im in enumerate(golden_imgs):
        fin, fout = f"{work}/in_{i}.bin", f"{work}/out_{i}.json"
        preprocess(im, m["preprocess"], shape).tofile(fin)
        trtexec(args, f"--loadEngine={engine}", f"--loadInputs={inp_name}:{fin}",
                f"--exportOutput={fout}", "--iterations=1", "--warmUp=0", "--duration=0")
        o = parse_export_output(fout)
        vals = [o[k].reshape(-1) for k in m["output_names"]]
        outs.append(np.stack(vals) if len(vals) > 1 else vals[0])
    diffs = golden_diff(outs, expected)
    log(f"  golden: max |diff| per output {['%.2e' % d for d in diffs]} (tolerance {m['golden_tol']})")

    # inputs for timing: the first golden image
    fin = f"{work}/in_0.bin"

    # 2. warm-up: 30 s trtexec runs until the temperature plateaus
    warm_s, warm_c = warm_up(lambda: trtexec(args, f"--loadEngine={engine}", f"--loadInputs={inp_name}:{fin}",
                                             "--duration=30", "--warmUp=0"),
                             min_s=args.warmup_min, max_s=args.warmup_max, log=log)

    # 3./4. measured window, with memory sampled meanwhile
    n = frames_for(m, "trt", args)
    times = f"{work}/{name}_{prec}_times.json"
    with MemSampler() as ms:
        outp = trtexec(args, f"--loadEngine={engine}", f"--loadInputs={inp_name}:{fin}",
                       f"--iterations={n}", "--duration=0", "--warmUp=500", "--useSpinWait",
                       f"--exportTimes={times}")
    t = json.load(open(times))
    lat = [r.get("latencyMs", r.get("computeMs")) for r in t]
    comp = [r.get("computeMs", r.get("latencyMs")) for r in t]
    dev_mem = re.findall(r"(?:GPU memory|device memory|Device Memory)[^\n]*", outp)

    # preprocessing on the CPU, separately
    pre = []
    for i in range(min(n, 500)):
        im = golden_imgs[i % len(golden_imgs)]
        t0 = time.perf_counter()
        preprocess(im, m["preprocess"], shape)
        pre.append((time.perf_counter() - t0) * 1e3)
    rows = [(i, lat[i], comp[i]) for i in range(len(lat))]
    mem = dict(peak_extra_system_MB=ms.peak_extra, swap_used_MB=ms.peak_swap, trtexec_memory_lines=dev_mem[:4],
               engine_MB=os.path.getsize(engine) / 1e6)
    if os.path.exists(engine + ".json"):
        mem.update(json.load(open(engine + ".json")))
    return dict(golden_diff=diffs, warmup_s=warm_s, temp_c=warm_c, memory=mem,
                preprocess_ms=pct(pre), network_ms=pct(lat), network_compute_only_ms=pct(comp)), \
        ("frame", "latency_ms_incl_copies", "compute_ms"), rows


# --------------------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deploy", help="deploy folder from Colab (models/, golden/, board_manifest.json)")
    ap.add_argument("--backend", choices=["ort", "trt"], required=True)
    ap.add_argument("--models", default="", help="comma-separated model names (default: manifest's 'default' list)")
    ap.add_argument("--precisions", default="", help="trt only: comma-separated, e.g. fp32,fp16,int8")
    ap.add_argument("--out", default="results")
    ap.add_argument("--frames", type=int, default=0, help="measured frames (default: manifest, >= 2000)")
    ap.add_argument("--threads", type=int, default=4, help="ort: intra-op threads")
    ap.add_argument("--warmup-min", type=float, default=120)
    ap.add_argument("--warmup-max", type=float, default=900)
    ap.add_argument("--trtexec", default=shutil.which("trtexec") or "/usr/src/tensorrt/bin/trtexec")
    ap.add_argument("--trt-int8-flags", default="--int8", help="trtexec flags for QDQ int8 models")
    ap.add_argument("--workspace-mb", type=int, default=0, help="trt: memory TensorRT may use for scratch (default: a quarter of the RAM, at most 2048)")
    ap.add_argument("--stressor", default="none", help="recorded only (contention experiments)")
    args = ap.parse_args()
    if not args.workspace_mb:
        args.workspace_mb = int(min(2048, max(256, meminfo_mb("MemTotal") / 4)))

    deploy = os.path.abspath(args.deploy)
    man = json.load(open(f"{deploy}/board_manifest.json"))
    os.makedirs(args.out, exist_ok=True)
    log_f = open(f"{args.out}/bench.log", "a")

    def log(s):
        print(s, flush=True)
        log_f.write(s + "\n"); log_f.flush()

    golden_imgs = np.load(f"{deploy}/golden/{man['golden']['images']}")
    names = [s for s in args.models.split(",") if s] or man.get("default", list(man["models"]))
    if args.backend == "ort" and len(names) > 1:
        # One fresh process per model. In a shared one, a model reuses memory the model before it
        # left behind, and its own memory looks far too small.
        log_f.close()
        for name in names:
            subprocess.call([sys.executable, os.path.abspath(__file__)] + sys.argv[1:] + ["--models", name])
        return
    st = settings(args)
    log(f"== {st['board'] or st['machine']} | backend {args.backend} | models {names}")
    res_path = f"{args.out}/results.json"
    results = json.load(open(res_path)) if os.path.exists(res_path) else {}
    fail_path = f"{args.out}/failures.json"
    failures = json.load(open(fail_path)) if os.path.exists(fail_path) else {}
    work = tempfile.mkdtemp(prefix="bench_") if args.backend == "ort" else os.path.join(args.out, "engines")
    os.makedirs(work, exist_ok=True)

    for name in names:
        m = man["models"][name]
        expected = np.load(f"{deploy}/golden/{m['expected']}")
        if args.backend == "ort":
            jobs = [m["precision"]]
        else:
            jobs = [p for p in (args.precisions.split(",") if args.precisions else m["trt_precisions"])
                    if p in m["trt_precisions"]]
        for prec in jobs:
            key = f"{name}@{prec}"
            if key in results:
                log(f"-- {key}: done already, skipping (delete it from results.json to rerun)")
                continue
            if prec == "int8" and args.backend == "trt" and not has_int8_gpu():
                log(f"-- {key}: skipped, this board's GPU has no int8 (use fp16)")
                continue
            log(f"-- {key}  ({m['file']}, {m['file_MB']:.1f} MB, input {m['input_shape']})")
            try:
                if args.backend == "ort":
                    r, cols, rows = run_ort(name, m, deploy, golden_imgs, expected, args, log)
                else:
                    r, cols, rows = run_trt(name, m, prec, deploy, golden_imgs, expected, args, log, work)
            except (DoesNotFit, MemoryError, RuntimeError) as e:
                fits = not isinstance(e, (DoesNotFit, MemoryError))
                failures[key] = dict(reason="error" if fits else "does not fit in memory", detail=str(e)[-1500:], settings=st)
                json.dump(failures, open(fail_path, "w"), indent=1)
                log(f"   FAILED: {failures[key]['reason']}\n{str(e)[-800:]}")
                continue
            failures.pop(key, None)
            json.dump(failures, open(fail_path, "w"), indent=1)
            tol = m["golden_tol"] * (4 if prec == "fp16" and m["precision"] == "fp32" else 1)
            r["golden_ok"] = bool(max(r["golden_diff"]) <= tol)
            r["golden_tol"] = tol
            r["model"], r["precision"], r["file_MB"] = name, prec, m["file_MB"]
            r["model_sha256"] = sha256(f"{deploy}/models/{m['file']}")
            r["valid_for_paper"] = bool(r["network_ms"]["n"] >= 2000 and r["golden_ok"])
            r["settings"] = st
            hdr = dict(st, model=name, precision=prec, model_sha256=r["model_sha256"],
                       warmup_s=round(r["warmup_s"]), temp_after_warmup_c=r["temp_c"],
                       golden_max_diff=r["golden_diff"], golden_ok=r["golden_ok"])
            write_csv(f"{args.out}/{name}_{prec}.csv", hdr, cols, rows)
            results[key] = r
            json.dump(results, open(res_path, "w"), indent=1)
            nm = r["network_ms"]
            log(f"   network ms p50 {nm['p50']:.2f}  p99 {nm['p99']:.2f}  p99.9 {nm['p99_9']:.2f}  max {nm['max']:.2f}"
                f"  (n={nm['n']}) | peak extra memory {r['memory']['peak_extra_system_MB']:.0f} MB (swap {r['memory']['swap_used_MB']:.0f})"
                f" | golden {'OK' if r['golden_ok'] else 'MISMATCH'}")
    log(f"results: {res_path}")


if __name__ == "__main__":
    main()
