#!/usr/bin/env python3
"""get_euroc.py - download one EuRoC MAV sequence (ASL format) without the whole archive.

    python3 orbslam3/get_euroc.py [sequence] [destination]
    e.g.:   python3 orbslam3/get_euroc.py MH_01_easy ~/datasets
    python3 orbslam3/get_euroc.py --fingerprint ~/datasets/MH_01_easy     (check a copy)

The EuRoC files are hosted on the ETH Research Collection (doi:10.3929/ethz-b-000690084)
as one ZIP per environment (Machine Hall: about 12 GB). This script reads only the parts of
that ZIP that hold the requested sequence, using HTTP range requests, so neither the time nor
the disk space of the full archive is needed. Python standard library only.

Result: <destination>/<sequence>/mav0/... (cam0/data/*.png, state_groundtruth_estimate0/data.csv)
If the server refuses range requests, the script says so and prints the full-download commands.

Own copy: EUROC_ZIP=<file or URL> uses a ZIP of the sequence folder made earlier
(zip -r -0 MH_01_easy.zip MH_01_easy) instead of the ETH archive.
The fingerprint printed at the end (SHA-256 over every file's name and content) is the same
for every correct copy, so a copy can be checked against the one used for the results.
The dataset's licence is "In Copyright - Non-Commercial Use Permitted": keep copies private.
"""
import hashlib, io, os, shutil, sys, urllib.request, zipfile

ARCHIVES = {  # environment prefix -> ZIP on the ETH Research Collection
    "MH": "https://www.research-collection.ethz.ch/server/api/core/bitstreams/7b2419c1-62b5-4714-b7f8-485e5fe3e5fe/content",
    "V1": "https://www.research-collection.ethz.ch/server/api/core/bitstreams/02ecda9a-298f-498b-970c-b7c44334d880/content",
    "V2": "https://www.research-collection.ethz.ch/server/api/core/bitstreams/ea12bc01-3677-4b4c-853d-87c7870b8c44/content",
}
CHUNK = 8 << 20                    # bytes per range request (fewer, larger requests)


class HttpFile(io.RawIOBase):
    """a read-only, seekable file over HTTP range requests (what zipfile needs)"""

    def __init__(self, url):
        req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            if r.status != 206:
                raise IOError("the server does not accept range requests")
            self.url = r.geturl()                                  # after redirects
            self.size = int(r.headers["Content-Range"].split("/")[1])
        self.pos, self.buf, self.buf_at = 0, b"", -1

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def _fetch(self, start, n):
        end = min(start + n, self.size) - 1
        req = urllib.request.Request(self.url, headers={"Range": f"bytes={start}-{end}"})
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    return r.read()
            except OSError as e:
                if attempt == 4:
                    raise
                print(f"  retry ({e})", file=sys.stderr)

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = min(n, self.size - self.pos)
        out = b""
        while n > 0:
            if not (self.buf_at <= self.pos < self.buf_at + len(self.buf)):
                self.buf_at, self.buf = self.pos, self._fetch(self.pos, max(n, CHUNK))
            k = self.pos - self.buf_at
            piece = self.buf[k:k + n]
            out += piece; self.pos += len(piece); n -= len(piece)
        return out

    def readinto(self, b):
        data = self.read(len(b)); b[:len(data)] = data
        return len(data)


def extract(zf, names, dest, strip):
    """extract `names` from zf into dest, removing the leading path `strip`"""
    total = sum(zf.getinfo(n).file_size for n in names)
    done = 0
    for n in names:
        rel = n[len(strip):]
        if not rel or n.endswith("/"):
            continue
        path = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with zf.open(n) as src, open(path, "wb") as dst:
            shutil.copyfileobj(src, dst, CHUNK)
        before = done
        done += zf.getinfo(n).file_size
        if done // 50_000_000 != before // 50_000_000:                 # every 50 MB
            print(f"\r  {done / 1e6:8.0f} / {total / 1e6:.0f} MB", end="", flush=True)
    print()


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--fingerprint":      # used by run_orbslam3.sh
        return print(fingerprint(os.path.expanduser(sys.argv[2])))
    seq = sys.argv[1] if len(sys.argv) > 1 else "MH_01_easy"
    root = os.path.expanduser(sys.argv[2] if len(sys.argv) > 2 else "~/datasets")
    out = os.path.join(root, seq)
    if os.path.isfile(os.path.join(out, "mav0/state_groundtruth_estimate0/data.csv")):
        print("already there:", out); return check(out)
    own = os.environ.get("EUROC_ZIP")
    if own:                                                       # a copy made earlier
        print("own copy:", own)
        if "://" in own:
            local = os.path.join(root, seq + ".zip")
            os.makedirs(root, exist_ok=True)
            with urllib.request.urlopen(own, timeout=120) as r, open(local, "wb") as dst:
                shutil.copyfileobj(r, dst, CHUNK)
            own = local
        with zipfile.ZipFile(own) as z:
            top = z.namelist()[0].split("/")[0]
            z.extractall(out if top == "mav0" else root)
        return check(out)
    url = ARCHIVES[seq[:2]]
    print("archive:", url)
    try:
        outer = zipfile.ZipFile(HttpFile(url))
    except IOError as e:
        print(f"{e}.\nDownload the full archive instead (about 12 GB for the Machine Hall):\n"
              f"  wget -c -O euroc.zip '{url}'\n  unzip -l euroc.zip | grep {seq}\n"
              f"then unzip the {seq} ASL zip it contains into {root}/{seq}")
        sys.exit(1)
    names = [n for n in outer.namelist() if seq in n]
    if not names:
        sys.exit(f"{seq} not found in the archive")
    inner = [n for n in names if n.endswith(seq + ".zip")]       # the ASL-format ZIP
    os.makedirs(out, exist_ok=True)
    if inner:                                                     # a ZIP inside the ZIP
        print("extracting", inner[0])
        local = os.path.join(root, seq + ".zip")
        extract(outer, inner, root, os.path.dirname(inner[0]) + "/")
        with zipfile.ZipFile(local) as z:
            top = z.namelist()[0].split("/")[0]                   # "mav0" or "<seq>"
            z.extractall(out if top == "mav0" else root)
        os.remove(local)
    else:                                                         # folders directly in the ZIP
        mav = [n for n in names if "/mav0/" in n]
        strip = mav[0][:mav[0].index("/mav0/") + 1]
        print("extracting", strip + "mav0/")
        extract(outer, [n for n in mav if n.startswith(strip)], out, strip)
    check(out)


def check(out):
    imgs = len(os.listdir(os.path.join(out, "mav0/cam0/data")))
    gt = os.path.join(out, "mav0/state_groundtruth_estimate0/data.csv")
    print(f"{out}: {imgs} images in cam0, ground truth {'present' if os.path.isfile(gt) else 'MISSING'}")
    if not os.path.isfile(gt):
        sys.exit(1)
    print("fingerprint (cam0 + ground truth):", fingerprint(out))


def fingerprint(out):
    """SHA-256 over the names and contents of cam0/data/* and the ground truth"""
    h = hashlib.sha256()
    files = [f"mav0/cam0/data/{n}" for n in sorted(os.listdir(os.path.join(out, "mav0/cam0/data")))]
    for rel in files + ["mav0/state_groundtruth_estimate0/data.csv"]:
        h.update(rel.encode())
        with open(os.path.join(out, rel), "rb") as fh:
            h.update(hashlib.sha256(fh.read()).digest())
    return h.hexdigest()


if __name__ == "__main__":
    main()
