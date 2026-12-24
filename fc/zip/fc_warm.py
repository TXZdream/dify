"""Optional parallel HTTPS readiness probes. Deployment owns the target list."""
import json
import os
import re
import time
from http.client import HTTPSConnection
from threading import Thread
from urllib.parse import urlsplit


def probe(index, target):
    start = time.monotonic()
    status = "skipped"
    conn = None
    try:
        url = urlsplit(target)
        if (url.scheme == "https" and re.fullmatch(r"[a-z0-9-]+\.cn-shenzhen-vpc\.fcapp\.run", url.netloc)
                and re.fullmatch(r"/[A-Za-z0-9_/-]+", url.path) and not url.query and not url.fragment):
            conn = HTTPSConnection(url.hostname, timeout=25)
            conn.request("GET", url.path)
            status = str(conn.getresponse().status)
    except Exception as exc:
        status = type(exc).__name__
    finally:
        if conn:
            conn.close()
    ms = int((time.monotonic() - start) * 1000)
    print(f"fc_start phase=warmup index={index} status={status} elapsed_ms={ms}", flush=True)


def main():
    raw = os.environ.get("DIFY_WARMUP_ENDPOINTS")
    if raw is None:
        # Preserve compatibility for console deployments on the original flag.
        targets = [os.environ.get("PLUGIN_DAEMON_URL", "").rstrip("/") + "/readyz"]
    else:
        try:
            targets = json.loads(raw)
        except ValueError:
            return
    if not isinstance(targets, list) or len(targets) > 8 or not all(isinstance(t, str) for t in targets):
        return
    for index, target in enumerate(dict.fromkeys(targets)):
        Thread(target=probe, args=(index, target)).start()


if __name__ == "__main__":
    main()
