"""UnLoc network for deployment: export to ONNX (fp32, fp16, int8) and run it inside
UnLoc's own evaluate.py.

What the exported model does (one image, 640x480 Gibson frame):
    input  "image": (1, 3, 518, 686) float32, the image after UnLoc's own preprocessing
                    (ImageNet normalisation by the dataset, then Depth Anything's resize
                    to 518 on the short side, cubic). The resize stays outside the model,
                    in Python/C, exactly as in UnLoc.
    output "loc":   (1, 40) depth per image column (Laplace location)
           "scale": (1, 40) its uncertainty (Laplace scale, > 0)

Five changes against the authors' code, all the same maths:
1. UnLoc's evaluation runs the head's BatchNorm in training mode (the model is never put in
   eval mode), so each image is normalised with its own statistics. For one image this is
   exactly InstanceNorm over (H, W) with the BatchNorm's affine weights. The deploy net
   writes it that way, so the exported model gives the published numbers.
2. The head's attention computes Q.K and then divides by sqrt(128). In fp16, Q.K can pass
   65504 (fp16 maximum) before the division. The deploy net scales Q and K by 128**-0.25
   each first (same result), and drops the clamp at +-1e11, which an fp32 value of Q.K /
   sqrt(128) cannot reach in practice (the check against the original catches it if so).
3. LayerNorm is written out in basic operations. The Jetson Nano's TensorRT (8.2) has no
   LayerNorm and supports ONNX only up to opset 13. Values are divided by 16 before squaring,
   so fp16 does not overflow on the encoder's large activations.
4. The encoder's position table is resized once here instead of inside the model, because
   TensorRT 8.2 has no cubic resize. It is a constant for a fixed image size.
5. The head's normalization divides by 64 before it averages, so the sums fit in fp16.

Only the Depth Anything *encoder* is used by UnLoc (its depth head is loaded but unused),
so only the encoder is exported.
"""
import copy
import hashlib
import os
import subprocess
import sys

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


# --------------------------------------------------------------------------------------
# Deploy network
# --------------------------------------------------------------------------------------

HEAD_SCALE = 64.0


class BasicLayerNorm(nn.Module):
    """nn.LayerNorm over the last dimension, in basic operations and safe in fp16."""

    def __init__(self, ln, s=16.0):
        super().__init__()
        self.weight, self.bias, self.s, self.eps = ln.weight, ln.bias, s, ln.eps / (s * s)

    def forward(self, x):
        x = x / self.s
        x = x - x.mean(dim=-1, keepdim=True)
        return x / torch.sqrt((x * x).mean(dim=-1, keepdim=True) + self.eps) * self.weight + self.bias


def portable_encoder(vit, in_hw):
    """The same encoder (weights shared, the original is not touched) without LayerNorm layers
    and with the position table fixed for one input size."""
    v = copy.deepcopy(vit, {id(p): p for p in vit.parameters()})
    for mod in list(v.modules()):
        for name, ch in list(mod.named_children()):
            if isinstance(ch, nn.LayerNorm):
                setattr(mod, name, BasicLayerNorm(ch))
    n = (in_hw[0] // vit.patch_size) * (in_hw[1] // vit.patch_size) + 1
    with torch.no_grad():
        dummy = torch.zeros(1, n, vit.pos_embed.shape[-1], device=vit.pos_embed.device)
        v.register_buffer("fixed_pos", vit.interpolate_pos_encoding(dummy, *in_hw).clone().contiguous())
    v.interpolate_pos_encoding = lambda x, w, h: v.fixed_pos
    return v


class DeployNet(nn.Module):
    """UnLocDepthNet (encoder of UnLocDepthModule) for one preprocessed image, no mask."""

    def __init__(self, unloc_depth_net, img_hw=(480, 640), in_hw=(518, 686)):
        super().__init__()
        feat = unloc_depth_net.depth_feature
        self.vit = portable_encoder(feat.da.pretrained, in_hw)
        self.fH, self.fW = img_hw[0] // 16, img_hw[1] // 16

        conv, bn = feat.conv.convbn.convbn[0], feat.conv.convbn.convbn[1]
        self.conv = conv
        self.bn_weight = nn.Parameter(bn.weight.detach().clone(), requires_grad=False)
        self.bn_bias = nn.Parameter(bn.bias.detach().clone(), requires_grad=False)
        self.bn_eps = bn.eps

        self.q_proj, self.k_proj, self.v_proj = feat.q_proj, feat.k_proj, feat.v_proj
        self.fc_loc, self.fc_scale = unloc_depth_net.fc_loc, unloc_depth_net.fc_scale

        # Positional encodings depend only on the feature-map size: precompute them.
        with torch.no_grad():
            pos_x = torch.linspace(0, 1, self.fW) - 0.5
            pos_y = torch.linspace(0, 1, self.fH) - 0.5
            gx, gy = torch.meshgrid(pos_x, pos_y, indexing="ij")
            pos_2d = feat.pos_mlp_2d(torch.stack((gx, gy), dim=-1)).reshape(1, -1, 32)
            pos_1d = feat.pos_mlp_1d(pos_x.reshape(-1, 1)).reshape(1, self.fW, 32)
        self.register_buffer("pos_2d", pos_2d.contiguous())
        self.register_buffer("pos_1d", pos_1d.contiguous())

    def forward(self, image):
        f = self.vit.get_intermediate_layers(image, reshape=True)[0]
        f = F.interpolate(f, size=(self.fH, self.fW), mode="bilinear", align_corners=True)
        x = self.conv(f)
        # BatchNorm in training mode with batch 1 == InstanceNorm (biased variance). Dividing by
        # HEAD_SCALE first does not change the result; it keeps the sums over 1200 values inside
        # fp16 (without it they reach 1.2e7, and fp16 stops at 65504). Averaging rows and then
        # columns keeps the sums short, so fp16 rounds less.
        x = x / HEAD_SCALE
        mean = x.mean(dim=3, keepdim=True).mean(dim=2, keepdim=True)
        var = ((x - mean) ** 2).mean(dim=3, keepdim=True).mean(dim=2, keepdim=True)
        x = (x - mean) / torch.sqrt(var + self.bn_eps / HEAD_SCALE ** 2)
        x = x * self.bn_weight.view(1, -1, 1, 1) + self.bn_bias.view(1, -1, 1, 1)
        x = F.relu(x)

        query = x.mean(dim=2).permute(0, 2, 1)                       # (1, fW, 128)
        kv = x.flatten(2).permute(0, 2, 1)                           # (1, fH*fW, 128)
        # UnLoc builds pos_2d with meshgrid(x, y, "ij") and reshapes it to (fW*fH); we keep
        # exactly that order (it is what the trained weights saw).
        kv = torch.cat((kv, self.pos_2d), dim=-1)
        query = torch.cat((query, self.pos_1d), dim=-1)
        q, k, v = self.q_proj(query), self.k_proj(kv), self.v_proj(kv)
        s = q.shape[-1] ** -0.25
        attn = torch.softmax(torch.matmul(q * s, (k * s).transpose(1, 2)), dim=-1)
        out = torch.matmul(attn, v)                                  # (1, fW, 128)
        loc = self.fc_loc(out).squeeze(-1)
        scale = F.softplus(self.fc_scale(out)).squeeze(-1)
        return loc, scale


def load_frame(png_path):
    """One Gibson frame exactly as UnLoc's GibsonTrajectoryDataset returns it: (3, H, W)."""
    import cv2
    img = cv2.imread(png_path, cv2.IMREAD_COLOR).astype(np.float32)
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB) / 255.0
    img -= (0.485, 0.456, 0.406)
    img /= (0.229, 0.224, 0.225)
    return np.ascontiguousarray(img.transpose(2, 0, 1), dtype=np.float32)


def preprocess(unloc_depth_net, img_chw):
    """(3, H, W) normalised float image -> (1, 3, 518, W') network input, as UnLoc does."""
    t = unloc_depth_net.depth_feature.da_transform
    out = t({"image": np.ascontiguousarray(img_chw.transpose(1, 2, 0))})["image"]
    return np.ascontiguousarray(out[None], dtype=np.float32)


# --------------------------------------------------------------------------------------
# Export, fp16, int8
# --------------------------------------------------------------------------------------

def export_onnx(net, example, path, opset=13):
    """Export DeployNet to one ONNX file (weights inside the file). Opset 13 is the newest that
    the Jetson Nano's TensorRT reads; newer boards read it too, so all boards use one file."""
    import onnx
    net = net.eval()
    tmp = path + ".tmp.onnx"
    torch.onnx.export(net, (torch.from_numpy(example),), tmp, dynamo=False,
                      input_names=["image"], output_names=["loc", "scale"],
                      opset_version=opset, do_constant_folding=True)
    m = onnx.load(tmp, load_external_data=True)
    onnx.save(m, path)                        # single file
    for f in os.listdir(os.path.dirname(path) or "."):
        if f.startswith(os.path.basename(tmp)):
            os.remove(os.path.join(os.path.dirname(path) or ".", f))
    return "torchscript"


# Operations this network may use, all supported by TensorRT 8.2 (onnx-tensorrt 8.2-GA, docs/operators.md)
TRT82_OPS = set("""Add And Cast Clip Concat Constant ConstantOfShape Conv DequantizeLinear Div Einsum Equal Erf
Expand Flatten Gather Gemm Greater Identity InstanceNormalization Less MatMul Max Min Mul Neg Not Or Pad Pow
QuantizeLinear ReduceMean ReduceSum Relu Reshape Resize Shape Sigmoid Slice Softmax Softplus Split Sqrt Squeeze Sub Tanh
Tile Transpose Unsqueeze Where""".split())


def trt82_problems(path):
    """Reasons why the Jetson Nano's TensorRT 8.2 would refuse this file (empty list: none found)."""
    import onnx
    m = onnx.load(path, load_external_data=False)
    out = [f"opset {o.version} (newest supported: 13)" for o in m.opset_import if o.domain in ("", "ai.onnx") and o.version > 13]
    out += [f"operation {t} is not supported" for t in sorted({n.op_type for n in m.graph.node} - TRT82_OPS)]
    if any(n.op_type == "Resize" and any(a.name == "mode" and a.s == b"cubic" for a in n.attribute) for n in m.graph.node):
        out.append("cubic Resize is not supported")
    return out


def to_fp16(src, dst):
    """fp16 weights and maths, fp32 input/output (for the Jetson's TensorRT fp16 mode)."""
    import onnx
    from onnxconverter_common import float16
    m = onnx.load(src)
    m16 = float16.convert_float_to_float16(m, keep_io_types=True, disable_shape_infer=True)
    onnx.save(m16, dst)


def activation_matmuls(path):
    """MatMul nodes whose two inputs are both activations (attention Q.K and attn.V)."""
    import onnx
    m = onnx.load(path, load_external_data=False)
    inits = {i.name for i in m.graph.initializer}
    consts = {o for n in m.graph.node if n.op_type == "Constant" for o in n.output}
    # follow Transpose/Reshape/Cast of initializers too
    derived = set(inits) | consts
    for n in m.graph.node:
        if n.op_type in ("Transpose", "Reshape", "Cast", "Identity", "Unsqueeze") and n.input and n.input[0] in derived:
            derived.update(n.output)
    return [n.name for n in m.graph.node
            if n.op_type == "MatMul" and not any(i in derived for i in n.input)]


def head_nodes(path):
    """Everything after the last convolution: UnLoc's own small head. It stays in float, because
    its outputs are the distances themselves and it is under 1% of the network."""
    import onnx
    nodes = list(onnx.load(path, load_external_data=False).graph.node)
    last = max(i for i, n in enumerate(nodes) if n.op_type == "Conv")
    reach, names = set(nodes[last].output), []
    for n in nodes[last + 1:]:
        if reach & set(n.input):
            reach |= set(n.output)
            names.append(n.name)
    return names


BINS = 8192
METHODS = {"max": "largest value", "p99.99": "99.99th percentile", "mse": "smallest rounding error"}


def calibrate(path, calib_arrays, providers, op_types=("Conv", "MatMul", "Gemm"),
                     exclude=(), chunk_mb=1500, log=print):
    """Largest |value| and a histogram of |value| for the activations int8 needs, in chunks.

    ONNX Runtime's own calibrator adds two reduce nodes per tensor to one big graph; for a
    ViT that graph needs several times the memory of the model (6 GB for ViT-S here, far more
    for ViT-L). This asks the plain model for a few tensors at a time instead.
    """
    import onnx
    m = onnx.load(path)
    m_inf = onnx.shape_inference.infer_shapes(m)
    vi = {v.name: v for v in list(m_inf.graph.value_info) + list(m_inf.graph.output) + list(m_inf.graph.input)}
    inits = {i.name for i in m.graph.initializer}
    want = []
    for n in m.graph.node:
        if n.op_type in op_types and n.name not in exclude:
            for t in list(n.input) + list(n.output):
                if t and t not in inits and t in vi and vi[t].type.tensor_type.elem_type == onnx.TensorProto.FLOAT \
                        and t not in want:
                    want.append(t)

    def nbytes(t):
        d = [x.dim_value if x.dim_value > 0 else 1 for x in vi[t].type.tensor_type.shape.dim]
        return 4 * int(np.prod(d)) if d else 4
    chunks, cur, size = [], [], 0
    for t in want:
        if cur and size + nbytes(t) > chunk_mb * 1e6:
            chunks.append(cur); cur, size = [], 0
        cur.append(t); size += nbytes(t)
    if cur:
        chunks.append(cur)
    log(f"  calibration: {len(want)} tensors in {len(chunks)} passes x {len(calib_arrays)} images")
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    top, hist = {t: 0.0 for t in want}, {}
    tmp = path + ".calib.onnx"
    for ci, names in enumerate(chunks):
        mc = onnx.load(path)
        have = {o.name for o in mc.graph.output}
        for t in names:
            if t not in have:
                mc.graph.output.append(vi[t])
        onnx.save(mc, tmp)
        del mc
        sess = session(tmp, providers)
        outs = [o.name for o in sess.get_outputs()]
        idx = [outs.index(t) for t in names]
        for step in ("max", "hist"):
            for x in calib_arrays:
                res = sess.run(None, {"image": x})
                for t, i in zip(names, idx):
                    v = torch.from_numpy(res[i]).to(dev).abs().float()
                    if step == "max":
                        top[t] = max(top[t], float(v.max()))
                    else:
                        h = torch.histc(v, bins=BINS, min=0, max=max(top[t], 1e-6)).double().cpu().numpy()
                        hist[t] = hist.get(t, 0) + h
        del sess
        log(f"    pass {ci + 1}/{len(chunks)} done")
    os.remove(tmp)
    return top, hist


def choose_ranges(top, hist, method):
    """The range each tensor keeps in int8: its largest value, a percentile, or the range with the
    smallest rounding + clipping error."""
    from onnxruntime.quantization.calibrate import CalibrationMethod, TensorData, TensorsData
    data = {}
    for t, m in top.items():
        m = max(m, 1e-6)
        h, width, r = hist[t], m / BINS, m
        if method.startswith("p"):
            r = (np.searchsorted(np.cumsum(h), float(method[1:]) / 100 * h.sum()) + 1) * width
        elif method == "mse":
            x = (np.arange(BINS) + 0.5) * width
            tries = np.geomspace(0.01, 1.0, 120) * m
            err = [float((h * (x - np.clip(np.round(x / (c / 127)), 0, 127) * (c / 127)) ** 2).sum()) for c in tries]
            r = tries[int(np.argmin(err))]
        r = float(min(r, m))
        data[t] = TensorData(lowest=np.array([-r], np.float32), highest=np.array([r], np.float32))
    return TensorsData(CalibrationMethod.MinMax, data)


def quantize_int8(src, dst, calib_arrays, providers, select=None, log=print):
    """Static int8, QDQ format, symmetric, per-channel weights (same recipe as the
    repaired F3Loc model). With `select` (other training images), three ways of choosing the ranges
    are tried and the one with the smallest distance error on them is kept. Conv/MatMul/Gemm with a weight are quantized; the two attention MatMuls between
    activations stay in float (standard for ViTs; int8 there costs accuracy), and so does the head
    after the last convolution. Returns (number of MatMuls left in float, number of
    QuantizeLinear nodes, {method: average distance error in metres})."""
    import onnx
    matmuls = {n.name for n in onnx.load(src, load_external_data=False).graph.node if n.op_type in ("MatMul", "Gemm")}
    excl = sorted(set(activation_matmuls(src)) | (set(head_nodes(src)) & matmuls))
    top, hist = calibrate(src, calib_arrays, providers, exclude=set(excl), log=log)

    def write(method, path):
        _write_int8(src, path, choose_ranges(top, hist, method), excl)
    scores = {}
    if select:
        run = lambda p: (lambda s: np.stack([s.run(None, {"image": x})[0][0] for x in select]))(session(p, providers))
        ref = run(src)
        for method in METHODS:
            write(method, dst + ".try.onnx")
            scores[method] = float(np.abs(run(dst + ".try.onnx") - ref).mean())
            log(f"    ranges by {METHODS[method]}: average distance error {scores[method]:.3f} m")
        os.remove(dst + ".try.onnx")
    write(min(scores, key=scores.get) if scores else "max", dst + ".part")
    os.replace(dst + ".part", dst)
    n_q = sum(n.op_type == "QuantizeLinear" for n in onnx.load(dst, load_external_data=False).graph.node)
    assert n_q > 0, "int8 model has no QuantizeLinear nodes: calibration ranges did not match"
    return len(excl), n_q, scores


def _write_int8(src, dst, ranges, excl):
    import inspect
    import onnx
    from onnxruntime.quantization import CalibrationMethod, QuantFormat, QuantType, quantize_static
    kw = dict(quant_format=QuantFormat.QDQ, per_channel=True,
              activation_type=QuantType.QInt8, weight_type=QuantType.QInt8,
              op_types_to_quantize=["Conv", "MatMul", "Gemm"], nodes_to_exclude=excl,
              calibrate_method=CalibrationMethod.MinMax,
              extra_options={"ActivationSymmetric": True, "WeightSymmetric": True})
    if "calibration_cache_path" in inspect.signature(quantize_static).parameters:
        from onnxruntime.quantization.calibrate import save_tensors_data
        cache = dst + ".ranges.json"
        save_tensors_data(ranges, cache)
        quantize_static(src, dst, None, calibration_cache_path=cache, **kw)
        os.remove(cache)
    else:  # older ONNX Runtime: same quantizer, ranges passed directly
        from onnxruntime.quantization.qdq_quantizer import QDQQuantizer
        q = QDQQuantizer(onnx.load(src), True, False, QuantType.QInt8, QuantType.QInt8, ranges,
                         [], excl, ["Conv", "MatMul", "Gemm"], kw["extra_options"])
        q.quantize_model()
        q.model.save_model_to_file(dst, False)


def session(path, providers):
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.log_severity_level = 3
    if "fp16" in os.path.basename(path):
        # ONNX Runtime's optimizer can hang on fp16 files; the maths is the same without it
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    return ort.InferenceSession(path, so, providers=providers)


# --------------------------------------------------------------------------------------
# Memory: peak RAM of one ONNX Runtime CPU inference, in a fresh process
# --------------------------------------------------------------------------------------

_MEM_CHILD = r"""
import sys, numpy as np, onnxruntime as ort
def rss():  # high-water mark of this process (VmHWM; ru_maxrss would carry over from the parent)
    for line in open("/proc/self/status"):
        if line.startswith("VmHWM:"):
            return int(line.split()[1]) / 1024
path, default = sys.argv[1], [int(s) for s in sys.argv[2].split(",")]
r0 = rss()
so = ort.SessionOptions(); so.log_severity_level = 3
s = ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])
r1 = rss()
inp = s.get_inputs()[0]
shape = [d if isinstance(d, int) else default[i] for i, d in enumerate(inp.shape)]
dt = np.float16 if "float16" in inp.type else np.float32
x = np.random.default_rng(0).standard_normal(shape).astype(dt)
s.run(None, {inp.name: x})
r2 = rss()
print(f"{r0:.1f} {r1:.1f} {r2:.1f}")
"""


def peak_ram_mb(path, default_shape=(1, 3, 480, 640), timeout=1800):
    """Peak RSS in MB of a fresh process: (runtime only, + loaded model, + one inference).
    The input shape is read from the model; `default_shape` fills dynamic dimensions."""
    r = subprocess.run([sys.executable, "-c", _MEM_CHILD, path, ",".join(map(str, default_shape))],
                       capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-2000:])
    r0, r1, r2 = map(float, r.stdout.split()[-3:])
    return r0, r1, r2


# --------------------------------------------------------------------------------------
# Hook used by evaluate.py: run the ONNX model in place of the PyTorch network
# --------------------------------------------------------------------------------------

class OnnxEncoder(nn.Module):
    """Stands in for UnLocDepthNet inside evaluate.py.

    Same preprocessing (UnLoc's own transform), then the ONNX model. Outputs are cached per
    image (by a hash of the image) in `cache_dir`, so the five walk lengths, which use the
    same frames, run the network once per frame, and a disconnected run resumes.
    Timings in the step CSVs are therefore not meaningful for these runs.
    """

    def __init__(self, unloc_depth_net, onnx_path, providers, cache_dir):
        super().__init__()
        self.ref = unloc_depth_net
        self.path = onnx_path
        self.providers = providers
        self.sess = None
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.hits = self.misses = 0

    def forward(self, x, mask=None):
        assert mask is None and x.shape[0] == 1, "deploy model: one image, no mask"
        img = x[0].detach().cpu().numpy()
        key = hashlib.blake2b(img.tobytes(), digest_size=16).hexdigest()
        f = os.path.join(self.cache_dir, key + ".npy")
        if os.path.exists(f):
            out = np.load(f)
            self.hits += 1
        else:
            if self.sess is None:
                self.sess = session(self.path, self.providers)
            inp = preprocess(self.ref, img)
            loc, scale = self.sess.run(None, {"image": inp})
            out = np.stack([loc[0], scale[0]]).astype(np.float32)
            np.save(f + ".tmp.npy", out)
            os.replace(f + ".tmp.npy", f)
            self.misses += 1
        dev = x.device
        loc = torch.from_numpy(out[0:1].copy()).to(dev)
        scale = torch.from_numpy(out[1:2].copy()).to(dev)
        return loc, scale, None, None
