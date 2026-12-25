"""int8 for F3Loc's image network, with the head kept in float.

The backbone (all convolutions) becomes int8. The head after the last convolution (attention,
probabilities, depth) stays in float: it is a tiny part of the weights and compute, but its values
do not survive 8 bits. Format: QDQ, symmetric, per-channel weights, so one file works on every
board that has int8.
"""
import inspect
import os
import re

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, shape_inference

BINS = 4096
BACKBONE_OPS = ("Conv", "Relu", "Add", "MaxPool")
HEAD_OPS = ("MatMul", "Gemm", "Softmax", "Mul", "Add", "Concat", "Transpose", "Reshape", "ReduceMean",
            "ReduceSum", "Einsum", "Unsqueeze", "Squeeze", "Div")


def session(path, providers, threads=None, plain=False):
    """plain=True runs the QDQ model as written (float maths plus rounding), so the result does
    not depend on which int8 instructions this processor has."""
    so = ort.SessionOptions()
    so.log_severity_level = 3
    if threads:
        so.intra_op_num_threads = threads
    if plain:
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    return ort.InferenceSession(path, so, providers=providers)


def prepare(src, dst):
    """Same clean-up as the first int8 export: constant folding and shapes."""
    from onnxruntime.quantization.shape_inference import quant_pre_process
    quant_pre_process(src, dst, skip_symbolic_shape=True)
    m = onnx.load(dst)
    for n in [n for n in m.graph.node if n.op_type == "Constant" and n.attribute[0].name == "value"]:
        t = m.graph.initializer.add()          # constants become stored tensors, so the
        t.CopyFrom(n.attribute[0].t)           # quantizer reads their range itself
        t.name = n.output[0]
        m.graph.node.remove(n)
    for i, n in enumerate(m.graph.node):
        if not n.name:
            n.name = f"node_{i}_{n.op_type}"
    onnx.save(m, dst)


def parts(path):
    """Node names per part: stem, layer1..4, conv (last convolution), attention, depth."""
    g = onnx.load(path).graph
    nodes = list(g.node)
    last = max(i for i, n in enumerate(nodes) if n.op_type == "Conv")
    users = {}
    for n in nodes:
        for t in n.input:
            users.setdefault(t, []).append(n)

    def downstream(tensors):
        seen, todo = set(), list(tensors)
        while todo:
            for n in users.get(todo.pop(), []):
                if n.name not in seen:
                    seen.add(n.name)
                    todo += n.output
        return seen
    after = downstream(nodes[last].output)
    # the ReLU (and InstanceNorm) that belong to the last convolution stay with the backbone
    own, t = {nodes[last].name}, nodes[last].output[0]
    while len(users.get(t, [])) == 1 and users[t][0].op_type in ("Relu", "InstanceNormalization"):
        own.add(users[t][0].name)
        t = users[t][0].output[0]
    head = after - own
    soft = [n for n in nodes if n.op_type == "Softmax" and n.name in head]
    assert len(soft) == 2, f"expected 2 softmax steps in the head, found {len(soft)}"
    depth = {soft[-1].name} | downstream(soft[-1].output)
    out = {"conv": own, "attention": head - depth, "depth": depth}
    for n in nodes:
        if n.name in head or n.name in own:
            continue
        # nodes that feed only constants into the head are part of the head
        k = re.search(r"layer([1-4])", n.name)
        out.setdefault(f"layer{k.group(1)}" if k else "stem", set()).add(n.name)
    return out


def _float_tensors(path, names, ops):
    m = shape_inference.infer_shapes(onnx.load(path))
    g = m.graph
    vi = {v.name: v for v in list(g.value_info) + list(g.input) + list(g.output)}
    const = {i.name for i in g.initializer} | {o for n in g.node if n.op_type == "Constant" for o in n.output}
    want = []
    for n in g.node:
        if n.name in names and n.op_type in ops:
            for t in list(n.input) + list(n.output):
                if t in vi and t not in const and t not in want and vi[t].type.tensor_type.elem_type == TensorProto.FLOAT:
                    want.append(t)
    return want, vi


def collect(path, images, providers, names, ops, chunk_mb=1200, log=print):
    """Largest |value| and a histogram of |value| for every tensor that may become int8."""
    want, vi = _float_tensors(path, names, ops)

    def size(t):
        return 4 * int(np.prod([max(1, d.dim_value) for d in vi[t].type.tensor_type.shape.dim] or [1]))
    chunks = [[]]
    for t in want:
        if chunks[-1] and sum(map(size, chunks[-1])) + size(t) > chunk_mb * 1e6:
            chunks.append([])
        chunks[-1].append(t)
    top, hist = {t: 0.0 for t in want}, {}
    tmp = path + ".calib.onnx"
    for c, ts in enumerate(chunks):
        m = onnx.load(path)
        have = {o.name for o in m.graph.output} | {i.name for i in m.graph.input}
        m.graph.output.extend(vi[t] for t in ts if t not in have)
        onnx.save(m, tmp)
        s = session(tmp, providers)
        inp = s.get_inputs()[0].name
        ask = [t for t in ts if t != inp]
        for step in ("max", "hist"):
            for x in images:
                res = dict(zip(ask, s.run(ask, {inp: x[None]})))
                if inp in ts:
                    res[inp] = x
                for t, v in res.items():
                    a = np.abs(v).ravel()
                    if step == "max":
                        top[t] = max(top[t], float(a.max()))
                    else:
                        hist[t] = hist.get(t, 0) + np.histogram(a, bins=BINS, range=(0, max(top[t], 1e-6)))[0]
        del s
        log(f"    calibration pass {c + 1}/{len(chunks)}")
    os.remove(tmp)
    return top, hist


def choose_ranges(path, top, hist, method):
    """The range each tensor keeps in int8: 'max' or a percentile ('p99.99'), or 'mse' (smallest
    rounding + clipping error)."""
    out = {}
    for t, m in top.items():
        m = max(m, 1e-6)
        h = hist[t].astype(np.float64)
        width = m / BINS
        if method == "max":
            r = m
        elif method.startswith("p"):
            r = (np.searchsorted(np.cumsum(h), float(method[1:]) / 100 * h.sum()) + 1) * width
        elif method == "mse":
            x = (np.arange(BINS) + 0.5) * width
            best = (np.inf, m)
            for r in np.linspace(0.1, 1.0, 91) * m:
                s = r / 127
                best = min(best, (float((h * (x - np.clip(np.round(x / s), 0, 127) * s) ** 2).sum()), r))
            r = best[1]
        else:
            raise ValueError(method)
        out[t] = float(min(r, m))
    # What a ReLU sets to zero does not need a range: before it, use the range from after it.
    for n in onnx.load(path).graph.node:
        if n.op_type == "Relu" and n.input[0] in out and n.output[0] in out:
            out[n.input[0]] = out[n.output[0]]
    return out


def quantize(path, dst, ranges, names, ops):
    """int8 only for the nodes in `names`."""
    from onnxruntime.quantization import CalibrationMethod, QuantFormat, QuantType, quantize_static
    from onnxruntime.quantization.calibrate import TensorData, TensorsData
    m = onnx.load(path)
    td = TensorsData(CalibrationMethod.MinMax, {
        t: TensorData(lowest=np.array(-r, np.float32), highest=np.array(r, np.float32)) for t, r in ranges.items()})
    chosen = [n.name for n in m.graph.node if n.name in names and n.op_type in ops]
    assert chosen, "nothing to quantize"
    extra = {"ActivationSymmetric": True, "WeightSymmetric": True}
    kinds = sorted({n.op_type for n in m.graph.node if n.name in chosen})
    from onnxruntime.quantization.qdq_quantizer import QDQQuantizer
    q = QDQQuantizer(m, True, False, QuantType.QInt8, QuantType.QInt8, td, chosen, [], kinds, extra)
    q.quantize_model()
    q.model.save_model_to_file(dst, False)
    done = onnx.load(dst, load_external_data=False)
    assert any(n.op_type == "QuantizeLinear" for n in done.graph.node), "no int8 in the result"
    return len(chosen)


def float_after_last_conv(path):
    """True if nothing after the last convolution's ReLU goes through int8."""
    g = onnx.load(path, load_external_data=False).graph
    soft = [n for n in g.node if n.op_type == "Softmax"]
    made = {o: n for n in g.node for o in n.output}
    return all(made[t].op_type != "DequantizeLinear" for n in soft for t in n.input if t in made)


def run_images(sess, images):
    name = sess.get_inputs()[0].name
    return np.stack([sess.run(None, {name: x[None]})[0].reshape(-1) for x in images])


def compare(out, ref):
    """Depth error against the full-precision network, in metres."""
    e = np.abs(out - ref)
    return dict(mean_m=float(e.mean()), p95_m=float(np.percentile(e, 95)),
                corr=float(np.corrcoef(out.ravel(), ref.ravel())[0, 1]) if out.std() > 0 else 0.0,
                distinct=int(len(np.unique(np.round(out, 3)))), min_m=float(out.min()))
