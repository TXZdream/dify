#!/usr/bin/env bash
# Run only in the ephemeral CI project created by bootstrap.sh, never on production storage.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
[[ "${GITHUB_ACTIONS:-}" == true && -s probe.json && ! -e baked.json ]]
: "${IMAGE:?}" "${RUNNER_TEMP:?}" "${GITHUB_ENV:?}"
ctx=$(mktemp -d "$RUNNER_TEMP/plugin.XXXXXX")
docker compose -p probe -f probe.json down -t 5
# Only the isolated plugin tree enters the build context, never API keys or database files.
mkdir "$ctx/storage"
docker run --rm --network none -u 0 -v probe_plugins:/source:ro --entrypoint sh "$IMAGE" \
    -ec 'cd /source; set -- cwd plugin plugin_packages; if test -d assets; then set -- "$@" assets; fi; tar -cf - "$@"'  | tar -xf - -C "$ctx/storage"
test -n "$(find "$ctx/storage/cwd" -name pyvenv.cfg -print -quit)"
python3 - "$ctx/storage" <<'PY'
import json, sys
from pathlib import Path
keys = [x.split("=",1)[1].encode() for x in Path(".env").read_text().splitlines()
        if x.startswith(("SECRET_KEY=", "DB_PASSWORD=", "REDIS_PASSWORD=", "PLUGIN_DAEMON_KEY=",
                         "PLUGIN_DIFY_INNER_API_KEY=", "DIFY_AGENT_LOCAL_SANDBOX_AUTH_TOKEN="))]
keys.extend(Path(f).read_bytes().strip() for f in ("key", "pass"))
for path in Path(sys.argv[1]).rglob("*"):
    if path.is_file() and not path.is_symlink():
        data = path.read_bytes()
        if any(k and k in data for k in keys):
            raise SystemExit("Unexpected credential in plugin files")
PY
baked="${IMAGE%:*}:preinstalled-$GITHUB_SHA"
docker build --provenance=false -t "$baked" --build-arg BASE="$IMAGE" -f "$lab/../Preinstalled.Dockerfile" "$ctx"
export BAKED="$baked"
python3 - <<'PY'
import json, os
from pathlib import Path
d = json.loads(Path("probe.json").read_text())
services = d["services"]
daemon = services["plugin_daemon"]
assert daemon["command"] == ["/gate"]
daemon["image"] = os.environ["BAKED"]
del daemon["volumes"]
del d["volumes"]["plugins"]
daemon["environment"].update(PIP_MIRROR_URL="http://127.0.0.1:1/simple", UV_OFFLINE="1", PIP_NO_INDEX="1")
for name in ("api", "db_postgres", "redis"):
    services[name]["healthcheck"].update(interval="3s", retries=60)
d["volumes"]["emptycache"] = {}
services["redis"]["volumes"] = ["emptycache:/data"]
Path("baked.json").write_text(json.dumps(d))
PY
d() { docker compose -p probe -f baked.json "$@"; }
d up -d --wait --wait-timeout 120 redis db_postgres mock
d up -d --wait --wait-timeout 210 plugin_daemon api
test "$(docker inspect -f '{{len .Mounts}}' probe-plugin_daemon-1)" = 0
test "$(docker inspect -f '{{.Image}}' probe-plugin_daemon-1)" = "$(docker image inspect -f '{{.Id}}' "$baked")"
d logs plugin_daemon 2>&1 | grep 'schema ready'
python3 "$lab/probe.py" draft
python3 "$lab/race.py" 5 baked.json
python3 "$lab/plugin.py" bind llm responses
python3 "$lab/race.py" 5 baked.json responses
python3 "$lab/probe.py" draft
echo "IMAGE=$baked" >> "$GITHUB_ENV"
