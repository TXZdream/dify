"""Split installed Python dependencies across FC layers without splitting packages."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

work = Path(sys.argv[1])
out = Path("dist").resolve()
manifest = {"revision": os.environ["GITHUB_SHA"], "files": {}}


def archive(name, src):
    target = out / (name + ".zip")
    subprocess.run(["zip", "-qy", "-6", "-r", str(target), ".", "-x", "*/__pycache__/*", "*.pyc"], cwd=src, check=True)
    size = target.stat().st_size
    with zipfile.ZipFile(target) as z:
        expanded = sum(f.file_size for f in z.infolist())
    print(name, size, expanded, flush=True)
    if size >= 500_000_000:
        raise ValueError(f"{name} exceeds FC ZIP limit")
    with target.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    manifest["files"][name] = dict(size=size, expanded=expanded, sha256=digest)


def weight(src):
    return sum(f.stat().st_size for f in src.rglob("*") if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc")


for name in ["web", "plugin", "api"]:
    if name == "api":
        shutil.rmtree(work / "api/.venv")
    archive(name, work / name)
site = work / "libs/site"
bins = [work / "libs", work / "extras1", work / "extras2", work / "extras3"]
sizes = [weight(bins[0]) - weight(site), 0, 0, 0]
for p in sorted(site.iterdir(), key=weight, reverse=True):
    i = sizes.index(min(sizes))
    sizes[i] += weight(p)
    if i:
        (bins[i] / "site").mkdir(parents=True, exist_ok=True)
        p.rename(bins[i] / "site" / p.name)
for i, folder in enumerate(bins):
    archive(f"api-layer-{i}", folder)
(out / "manifest.json").write_text(json.dumps(manifest, indent=2))
