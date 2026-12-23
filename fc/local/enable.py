"""Switch a bootstrapped local stack to the guarded plugin startup."""

import json
import os
import subprocess
from pathlib import Path
from uuid import UUID

path = Path("probe.json")
config = json.loads(path.read_text())
daemon = config["services"]["plugin_daemon"]
tenant = subprocess.check_output(
    [
        "docker",
        "compose",
        "-p",
        "probe",
        "-f",
        str(path),
        "exec",
        "-T",
        "db_postgres",
        "psql",
        "-U",
        "postgres",
        "dify",
        "-Atc",
        f"select tenant_id from apps where id='{UUID(Path('appid').read_text())}'",
    ],
    text=True,
).strip()
daemon["environment"]["PROBE_TENANT"] = str(UUID(tenant))
daemon["command"] = ["/gate"]
if not os.getenv("FC_TRIAL_IMAGE"):
    daemon["volumes"] = ["plugins:/app/storage", "./gate:/gate:ro"]
port = int(daemon["environment"].get("SERVER_PORT", 5002))
daemon["healthcheck"] = {
    "test": [
        "CMD",
        "/code/python/bin/python3.12" if os.getenv("FC_TRIAL_IMAGE") == "zip" else "/usr/bin/python3",
        "-c",
        f'import urllib.request; urllib.request.urlopen("http://127.0.0.1:{port}/readyz",timeout=1)',
    ],
    "interval": "3s",
    "timeout": "2s",
    "retries": 15,
}
config["services"]["api"]["environment"]["MIGRATION_ENABLED"] = "false"
path.write_text(json.dumps(config))
