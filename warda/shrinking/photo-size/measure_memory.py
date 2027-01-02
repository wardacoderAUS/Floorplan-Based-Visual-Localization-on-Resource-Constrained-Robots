import sys,ctypes,gc,numpy as np,onnxruntime as ort
def rd(k): return int([l for l in open('/proc/self/status') if l.startswith(k)][0].split()[1])*1024/1e6
trim=lambda:(gc.collect(),ctypes.CDLL('libc.so.6').malloc_trim(0))
w=int(sys.argv[1]);h=w*3//4
b=rd('VmRSS'); o=ort.SessionOptions(); o.intra_op_num_threads=2; o.enable_cpu_mem_arena=False; o.enable_mem_pattern=False
s=ort.InferenceSession((sys.argv[2] if len(sys.argv)>2 else 'm')+f'{w}.onnx',o,providers=['CPUExecutionProvider'])
x=np.random.rand(1,3,h,w).astype(np.float32); s.run(None,{'image':x}); trim(); net=rd('VmRSS')
open('/proc/self/clear_refs','w').write('5'); s.run(None,{'image':x}); pk=rd('VmHWM')
print(w,h,'network held %.0f MB, extra while working %.0f MB, total %.0f MB'%(net-b,pk-net,pk-b))
