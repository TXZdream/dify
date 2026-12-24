"""Small FC-only WSGI entry point. Never log request data or configuration."""
import os
import time

started = time.monotonic()
print("fc_start phase=worker", flush=True)

from app import socketio_app as socketio_app  # noqa: E402

print(f"fc_start phase=app_ready worker_ms={int((time.monotonic()-started)*1000)}", flush=True)

if os.environ.get("FC_BUILD_PROFILE") == "1":
    import json
    import sys

    files = sorted({p for m in tuple(sys.modules.values())
                    if isinstance(m, type(sys)) and isinstance(p := vars(m).get("__file__"), str)
                    and p.startswith(("/code/", "/opt/")) and p.endswith(".py")})
    with open("/tmp/fc-imports.json", "w") as out:
        json.dump(files, out)
    import runpy

    runpy.run_path("/check_documents.py")
