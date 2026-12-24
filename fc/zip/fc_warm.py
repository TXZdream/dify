"""Best effort only. No redirects, credentials, request replay or model calls."""
import os
import time
from http.client import HTTPSConnection
from urllib.parse import urlsplit

start = time.monotonic()
status = "skipped"
try:
    url = urlsplit(os.environ.get("PLUGIN_DAEMON_URL", ""))
    if (url.scheme == "https" and url.hostname and url.hostname.endswith(".cn-shenzhen-vpc.fcapp.run")
            and url.port in (None, 443) and not url.username and not url.password):
        conn = HTTPSConnection(url.hostname, timeout=25)
        conn.request("GET", "/readyz")
        status = str(conn.getresponse().status)
        conn.close()
except Exception as exc:
    status = type(exc).__name__
print(f"fc_start phase=plugin_probe status={status} elapsed_ms={int((time.monotonic()-start)*1000)}", flush=True)
