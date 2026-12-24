"""Split installed Python dependencies across FC layers without splitting packages."""

from concurrent.futures import ThreadPoolExecutor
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
    subprocess.run(
        ["zip", "-qy", "-2", "-r", str(target), ".", "-x", "*/__pycache__/*", "*.pyc"],
        cwd=src,
        check=True,
    )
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
    return sum(
        f.stat().st_size
        for f in src.rglob("*")
        if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc"
    )


shutil.rmtree(work / "api/.venv")
site = work / "libs/site"
# Remove only dependency test suites. Keep public testing helpers and data.
for package in ("pandas", "numpy", "sympy"):
    for tests in sorted((site / package).rglob("tests"), reverse=True):
        if tests.is_dir() and not tests.is_symlink():
            shutil.rmtree(tests)
bins = [
    work / "libs",
    work / "extras1",
    work / "extras2",
    work / "extras3",
    work / "api",
]
sizes = [weight(bins[0]) - weight(site), 0, 0, 0, weight(work / "api")]
# auditwheel extensions load sibling libraries via $ORIGIN. Keep the
# extension and its .libs directory in the same site, including renamed wheels.
groups = {}
for p in sorted(site.iterdir()):
    if p.name == "__pycache__":
        continue
    key = p.name.removesuffix(".libs")
    if key == "psycopg2_binary":
        key = "psycopg2"
    groups.setdefault(key, []).append(p)
# Leave room for the shared /opt bytecode tree by filling /code first.
sizes[-1] -= 14_000_000
packages = [
    (sum(weight(p) if p.is_dir() else p.stat().st_size for p in paths), paths)
    for paths in groups.values()
]
for size, paths in sorted(packages, reverse=True):
    i = sizes.index(min(sizes))
    sizes[i] += size
    if i:
        (bins[i] / "site").mkdir(parents=True, exist_ok=True)
        for p in paths:
            p.rename(bins[i] / "site" / p.name)
if sizes[-1] + 14_000_000 > 498_000_000:
    raise ValueError("API expanded size exceeds budget")
jobs = [(name, work / name) for name in ("api", "plugin", "web")]
jobs += [(f"api-layer-{i}", folder) for i, folder in enumerate(bins[:4])]
with ThreadPoolExecutor(max_workers=3) as pool:
    list(pool.map(lambda pair: archive(*pair), jobs))
(out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True))
