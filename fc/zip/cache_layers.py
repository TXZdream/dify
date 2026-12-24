"""Split a read-only pycache prefix across the existing /opt layer mounts."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

root = Path(sys.argv[1])
dist = Path(sys.argv[2])
manifest = dist / "manifest.json"
lock = json.loads(manifest.read_bytes())
layers = sorted(dist.glob("api-layer-*.zip"))
assert len(layers) == 4
sizes = [lock["files"][layer.stem]["expanded"] for layer in layers]
assigned = [[] for _ in layers]
files = sorted((root / "fc-pyc").rglob("*.pyc"))
# Keep source files as a fallback. Prioritize application modules, then small
# dependencies to maximize coverage within the layer size budget.
for path in sorted(files, key=lambda p: (p.relative_to(root).parts[1] != "code", p.stat().st_size)):
    i = sizes.index(min(sizes))
    size = path.stat().st_size
    if sizes[i] + size <= 498_000_000:
        sizes[i] += size
        assigned[i].append(path)
print("Cached startup modules", sum(map(len, assigned)), "of", len(files), flush=True)
assert sum(map(len, assigned)) >= len(files) * 0.99
for layer, paths, expanded in zip(layers, assigned, sizes):
    with zipfile.ZipFile(layer, "a", compression=zipfile.ZIP_DEFLATED, compresslevel=2) as z:
        for path in paths:
            z.write(path, path.relative_to(root))
    with zipfile.ZipFile(layer) as z:
        assert sum(x.file_size for x in z.infolist()) == expanded
    with layer.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    lock["files"][layer.stem].update(sha256=digest, expanded=expanded, size=layer.stat().st_size)
    print(layer.stem, expanded)
manifest.write_text(json.dumps(lock, indent=2, sort_keys=True))
