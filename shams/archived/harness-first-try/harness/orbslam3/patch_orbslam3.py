#!/usr/bin/env python3
"""patch_orbslam3.py - add harness checkpoints to ORB-SLAM3 (UZ-SLAMLab/ORB_SLAM3).

    python3 patch_orbslam3.py <ORB_SLAM3 folder> <pmu_harness folder>

What it changes (nothing else):
  1. copies pmu.c and pmu.h into ORB_SLAM3/pmu/ and adds pmu.c to the library in CMakeLists.txt
  2. System::System: pmu_init() before the worker threads start (the hardware sweep runs once);
     the calling thread (the main thread, which runs Tracking) is named Tracking
  3. LocalMapping::Run, LoopClosing::Run: name the thread in the report
  4. one PMU_SCOPE("name") line at the top of each function listed in SECTIONS below:
     each call of the function becomes one run of that section
  5. CMake: C++11 -> C++14 (needed by recent Pangolin/Eigen), OpenCV 4.4 -> any OpenCV 4
  6. Examples/Monocular/mono_euroc.cc: print the median and mean tracking time per frame at
     the end (the example already measures it, but no longer prints it); it is the same
     measurement with and without checkpoints, so it shows what the checkpoints cost
Running it twice does nothing the second time.
"""
import os, re, shutil, sys

# file -> [(function signature as it starts in the file, section name)]
SECTIONS = {
    "src/Tracking.cc": [
        ("Sophus::SE3f Tracking::GrabImageMonocular(", "frame-total"),   # whole frame
        ("void Tracking::Track()",                     "track"),         # tracking after extraction
        ("bool Tracking::TrackWithMotionModel()",      "track-motion"),
        ("bool Tracking::TrackReferenceKeyFrame()",    "track-refkf"),
        ("bool Tracking::TrackLocalMap()",             "track-localmap"),
        ("void Tracking::CreateNewKeyFrame()",         "new-keyframe"),
    ],
    "src/Frame.cc": [
        ("void Frame::ExtractORB(",                    "orb-extract"),   # ORB features
        ("void Frame::ComputeBoW()",                   "bow"),
    ],
    "src/LocalMapping.cc": [
        ("void LocalMapping::ProcessNewKeyFrame()",    "lm-process-kf"),
        ("void LocalMapping::MapPointCulling()",       "lm-point-cull"),
        ("void LocalMapping::CreateNewMapPoints()",    "lm-new-points"),
        ("void LocalMapping::SearchInNeighbors()",     "lm-neighbors"),
        ("void LocalMapping::KeyFrameCulling()",       "lm-kf-cull"),
    ],
    "src/Optimizer.cc": [
        ("void Optimizer::LocalBundleAdjustment(KeyFrame *pKF,", "local-ba"),
    ],
    "src/LoopClosing.cc": [
        ("bool LoopClosing::NewDetectCommonRegions()", "lc-detect"),
        ("void LoopClosing::CorrectLoop()",            "lc-correct"),
    ],
}
THREADS = {  # thread names (at most 15 characters)
    "src/LocalMapping.cc": ("void LocalMapping::Run()", "LocalMapping"),
    "src/LoopClosing.cc":  ("void LoopClosing::Run()",  "LoopClosing"),
}
INCLUDE = '#include "pmu.h"  /* harness checkpoints */\n'
TIMES = """    {   /* added for the harness: tracking time per frame (measured by the example itself) */
        vector<float> v(vTimesTrack.begin(), vTimesTrack.end());
        sort(v.begin(), v.end());
        double s = 0; for (float t : v) s += t;
        cout << "median tracking time: " << v[v.size() / 2] << endl;
        cout << "mean tracking time: " << s / v.size() << endl;
    }
"""

def insert_after_brace(text, signature, line):
    """put `line` right after the opening brace of the function that starts with `signature`"""
    i = text.find("\n" + signature)
    if i < 0:
        sys.exit(f"not found: {signature}")
    j = text.index("{", i)
    return text[:j + 1] + "\n    " + line + text[j + 1:]

def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    orb, harness = sys.argv[1], sys.argv[2]
    os.makedirs(f"{orb}/pmu", exist_ok=True)
    for f in ("pmu.c", "pmu.h"):
        shutil.copy(f"{harness}/{f}", f"{orb}/pmu/{f}")

    files = set(SECTIONS) | set(THREADS) | {"src/System.cc"}
    for rel in sorted(files):
        path = f"{orb}/{rel}"
        text = open(path).read()
        if INCLUDE in text:
            print("already patched:", rel)
            continue
        for sig, name in SECTIONS.get(rel, []):
            text = insert_after_brace(text, sig, f'PMU_SCOPE("{name}");')
        if rel in THREADS:
            sig, name = THREADS[rel]
            text = insert_after_brace(text, sig, f'pmu_thread("{name}");')
        if rel == "src/System.cc":
            text = insert_after_brace(text, "System::System(", 'pmu_init(); pmu_thread("Tracking");  /* hardware sweep, before the threads start */')
        first_include = text.index("#include")
        text = text[:first_include] + INCLUDE + text[first_include:]
        open(path, "w").write(text)
        print("patched:", rel)

    cm = f"{orb}/CMakeLists.txt"
    text = open(cm).read()
    if "pmu/pmu.c" not in text:
        text = text.replace("-std=c++11", "-std=c++14").replace("CXX11", "CXX14")
        text = re.sub(r"find_package\(OpenCV 4\.4\)", "find_package(OpenCV 4 REQUIRED)", text)
        text = text.replace("include_directories(\n", "include_directories(\n${PROJECT_SOURCE_DIR}/pmu\n", 1)
        text = text.replace("add_library(${PROJECT_NAME} SHARED\n", "add_library(${PROJECT_NAME} SHARED\npmu/pmu.c\n", 1)
        open(cm, "w").write(text)
        print("patched: CMakeLists.txt")

    ex = f"{orb}/Examples/Monocular/mono_euroc.cc"
    text = open(ex).read()
    if TIMES not in text:
        if "    SLAM.Shutdown();\n" not in text:
            sys.exit("not found: SLAM.Shutdown() in mono_euroc.cc")
        text = text.replace("    SLAM.Shutdown();\n", "    SLAM.Shutdown();\n" + TIMES, 1)
        open(ex, "w").write(text)
        print("patched: Examples/Monocular/mono_euroc.cc")

if __name__ == "__main__":
    main()
