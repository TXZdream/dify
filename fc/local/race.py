"""After bootstrap, recreate just the daemon then immediately submit N real Dify runs."""

import concurrent.futures
import subprocess
import sys
import time
from pathlib import Path

import requests


def count():
    result = subprocess.run(["docker", "logs", "probe-mock-1"], capture_output=True)
    result.check_returncode()
    path = b"/v1/responses" if "responses" in sys.argv else b"/v1/chat/completions"
    return result.stderr.count(b"POST " + path + b" ")


def run(i):
    s = requests.Session()
    s.trust_env = False
    with s.post(
        "http://127.0.0.1:18761/v1/workflows/run",
        headers={"Authorization": "Bearer " + Path("key").read_text().strip()},
        json={
            "inputs": {"text": "probe"},
            "user": "test" + str(i),
            "response_mode": "blocking",
        },
        timeout=45,
    ) as response:
        if not response.ok:
            print(response.text[:260])
        response.raise_for_status()
        data = response.json()["data"]
        return (
            data["id"],
            data["status"],
            data["outputs"],
            round(time.monotonic() - start, 2),
        )


if __name__ == "__main__":
    n = int(sys.argv[1])
    before = count()
    t = time.monotonic()
    subprocess.run(
        [
            "docker",
            "compose",
            "-p",
            "probe",
            "-f",
            sys.argv[2] if len(sys.argv) > 2 else "probe.json",
            "up",
            "--no-deps",
            "-d",
            "--force-recreate",
            "plugin_daemon",
        ],
        check=True,
    )
    start = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(n) as pool:
        results = list(pool.map(run, range(n)))
    calls = count() - before
    print(
        "responses" if "responses" in sys.argv else "chat/completions",
        "recreate",
        round(start - t, 2),
        "s, runs:",
        [r[1:] for r in results],
        "mock calls:",
        calls,
    )
    assert len({r[0] for r in results}) == n
    assert all(r[1] == "succeeded" and r[2] == {"result": "mock-ok"} for r in results)
    assert calls == n
