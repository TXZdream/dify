"""Executed by the packaged Python in an isolated GitHub Actions smoke container."""
import importlib.util
import json
import py_compile
import sys
from pathlib import Path

sys.pycache_prefix = "/tmp/fc-pyc"
files = json.loads(Path("/tmp/fc-imports.json").read_text())
assert len(files) > 500
for path in files:
    source = Path(path).resolve()
    if source.suffix != ".py" or not source.is_file() or source.parts[1] not in ("code", "opt"):
        continue
    py_compile.compile(str(source), cfile=importlib.util.cache_from_source(path),
                       dfile=path, doraise=True,
                       invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
