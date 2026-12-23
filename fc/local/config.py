"""Build an isolated local test project from Dify 1.21.0 docker/ defaults."""

import json
import os
import secrets
import subprocess
from pathlib import Path


def init():
    if not Path(".env").exists():
        keys = [
            "SECRET_KEY",
            "DB_PASSWORD",
            "REDIS_PASSWORD",
            "PLUGIN_DAEMON_KEY",
            "PLUGIN_DIFY_INNER_API_KEY",
            "DIFY_AGENT_LOCAL_SANDBOX_AUTH_TOKEN",
        ]
        with open(".env", "x") as f:
            for key in keys:
                print(key + "=" + secrets.token_hex(32), file=f)
            print(
                """COMPOSE_PROFILES=postgresql
CHECK_UPDATE_URL=
MIGRATION_ENABLED=true
SERVER_WORKER_AMOUNT=1
CONSOLE_WEB_URL=http://127.0.0.1:18761
CONSOLE_API_URL=http://127.0.0.1:18761""",
                file=f,
            )
    upstream = json.loads(
        subprocess.check_output(
            ["docker", "compose", "-p", "probe", "config", "--format", "json"]
        )
    )["services"]
    services = {}
    vols = dict(
        api="store:/app/api/storage",
        redis="cache:/data",
        db_postgres="pg:/var/lib/postgresql/data",
        plugin_daemon="plugins:/app/storage",
    )
    for name, mount in vols.items():
        source = upstream[name]
        service = services[name] = {
            k: source[k]
            for k in ["image", "environment", "command", "entrypoint", "healthcheck"]
            if k in source
        }
        service["volumes"] = [mount]
    services["api"]["ports"] = ["127.0.0.1:18761:5001"]
    services["api"]["volumes"].append(
        "./inline.py:/app/api/services/app_generate_service.py:ro"
    )
    services["api"]["environment"]["PLUGIN_DAEMON_URL"] = "http://plugin_daemon:5002"
    if trial := os.getenv("FC_TRIAL_IMAGE"):
        daemon = services["plugin_daemon"]
        daemon["image"] = trial
        daemon["command"] = ["/bin/bash", "-c", "/app/commandline migrate && exec /app/main"]
    services["mock"] = dict(
        image=services["plugin_daemon"]["image"],
        volumes=["./mock.py:/mock.py:ro"],
        entrypoint=["/usr/bin/python3", "/mock.py"],
    )
    project = dict(
        services=services, volumes={m.split(":")[0]: {} for m in vols.values()}
    )
    Path("probe.json").write_text(json.dumps(project))


if __name__ == "__main__":
    init()
