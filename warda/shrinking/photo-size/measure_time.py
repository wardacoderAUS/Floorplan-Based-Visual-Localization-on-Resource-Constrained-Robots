import time,numpy as np,onnxruntime as ort
S={}
for k in 'mqu':
    for w in (640,480,320,240):
        o=ort.SessionOptions(); o.intra_op_num_threads=2; o.log_severity_level=3; S[k,w]=ort.InferenceSession(f'{k}{w}.onnx',o,providers=['CPUExecutionProvider'])
T={k:[] for k in S}
for r in range(25):
    for (k,w),s in S.items():
        x=np.random.rand(1,3,w*3//4,w).astype(np.float32); s.run(None,{'image':x}); a=time.time(); s.run(None,{'image':x}); T[k,w].append(1000*(time.time()-a))
for k,v in T.items(): print(k,'fastest %.0f median %.0f'%(min(v),np.median(v)))
