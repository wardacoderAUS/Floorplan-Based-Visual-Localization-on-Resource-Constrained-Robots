# ORB-SLAM3, 5 runs, checkpoints off, under `pmurun`: one CSV line per thread

| File | What it is |
|---|---|
| `output.txt` | everything ORB-SLAM3 and the harness printed |
| `run<i>.csv` | the harness's numbers of run i |
| `CameraTrajectory_run<i>.txt` | estimated camera pose of every tracked frame (time in ns, position, quaternion) |
| `KeyFrameTrajectory_run<i>.txt` | the same for the keyframes |

Results and what can be trusted: [`../README.md`](../README.md).
