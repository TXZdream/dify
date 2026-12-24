#!/usr/bin/env bash
set -euo pipefail
python3 fc/zip/test_warm.py
base="$RUNNER_TEMP/check"
mkdir -p "$base"/{web,plugin,api,layer}
chmod 755 "$base" "$base"/*
for n in web plugin api; do unzip -qo "dist/$n.zip" -d "$base/$n"; done
for f in dist/api-layer-*.zip; do unzip -qo "$f" -d "$base/layer"; done
chmod -R a+rX "$base"
# Read-only code and layers, separate writable tmp directory per service.
cd docker
python3 ../fc/local/config.py
cp ../fc/local/mock.py .
chmod 644 mock.py
python3 - "$base" <<'PY'
import sys,json
from pathlib import Path
base=sys.argv[1]
p=Path('probe.json')
d=json.loads(p.read_text())
s=d["services"]
s["web"]=dict(ports=["127.0.0.1:18762:3000"],environment={"DEPLOY_ENV":"PRODUCTION","CONSOLE_API_URL":"http://api:5001","APP_API_URL":"http://api:5001"})
s["mock"]["image"]="python:3.12-slim-bookworm"
s["mock"]["entrypoint"]=["python3","/mock.py"]
for name,folder in (("plugin_daemon","plugin"),("web","web"),("api","api")):
    service=s[name]
    service.update(image="debian:bookworm-slim", entrypoint=["/bin/bash","/code/bootstrap"],command=[],user="1001:1001",volumes=[f"{base}/{folder}:/code:ro"])
    service.pop("healthcheck",None)
    if name=="api":
        service["volumes"].append(f"{base}/layer:/opt:ro")
        service["volumes"].append("../fc/zip/check_documents.py:/check_documents.py:ro")
        service["environment"].update(OPENDAL_FS_ROOT="/tmp/storage",MIGRATION_ENABLED="true",FC_BUILD_PROFILE="1")
    if folder=="plugin":
        service["environment"].update(DIFY_BOOTSTRAP="true", SERVER_PORT="9000")
        s["api"]["environment"]["PLUGIN_DAEMON_URL"]="http://plugin_daemon:9000"
p.write_text(json.dumps(d))
PY
d() { docker compose -p probe -f probe.json "$@"; }
trap 'd logs --tail 60 web plugin_daemon api mock 2>&1 | cut -c1-230 || true; d exec -T plugin_daemon tail -20 /tmp/dify-plugin.log || true' EXIT
d up -d --wait --wait-timeout 120 db_postgres redis
d exec -T db_postgres createdb -U postgres dify_plugin
d up -d web plugin_daemon api mock
for i in {1..100}; do
    if curl -fs --max-time 4 http://127.0.0.1:18761/health; then break; fi
    if [[ -n $(d ps --status exited -q) ]]; then false; fi
    sleep 2
done
curl -fsS http://127.0.0.1:18761/health
d logs api | grep 'Verified lazy document imports'
# Profile on the exact interpreter and source paths used by FC. Only cache
# compiled packaged sources. No temporary configuration enters the release.
d exec -T -e PYTHONHOME=/opt -e LD_LIBRARY_PATH=/opt -e PYTHONPATH=/code:/opt/site:/code/site api /code/python3.13 -B - < ../fc/zip/bytecode.py
docker cp "$(d ps -q api):/tmp/fc-pyc" "$base/fc-pyc"
python3 ../fc/zip/cache_layers.py "$base" ../dist
for f in ../dist/api-layer-*.zip; do unzip -qo "$f" 'fc-pyc/*' -d "$base/layer"; done
chmod -R a+rX "$base/layer/fc-pyc"
sed -i 's/"FC_BUILD_PROFILE": "1"/"FC_BUILD_PROFILE": "0"/;s/"MIGRATION_ENABLED": "true"/"MIGRATION_ENABLED": "false"/' probe.json
d up -d --no-deps --force-recreate api
curl -fsS --retry-all-errors --retry 50 --retry-delay 1 --max-time 10 http://127.0.0.1:18761/health
d logs api | grep 'fc_start phase=app_ready'
curl -fsS --retry-all-errors --retry 12 --retry-connrefused --retry-delay 2 --max-time 10 -o /dev/null http://127.0.0.1:18762/signin
curl -fsSL --retry 3 'https://marketplace.dify.ai/api/v1/plugins/download?unique_identifier=langgenius/openai_api_compatible:0.0.92@bbb7f06933fe6911112e85a527e607eb210a0eadc6adf1fcee2d7d25220aa3ef' -o openai.difypkg
echo '8d0505a7e6ab3f57f8933757262c1b0240f31f1ff6a4f0e2362074911d01e677  openai.difypkg' | sha256sum -c -
openssl rand -hex 16 > pass
python3 ../fc/local/probe.py init
python3 ../fc/local/plugin.py install
python3 ../fc/local/plugin.py bind llm
FC_TRIAL_IMAGE=zip python3 ../fc/local/enable.py
sed -i 's/"DIFY_BOOTSTRAP": "true"/"DIFY_BOOTSTRAP": "false"/' probe.json
python3 ../fc/local/race.py 5
python3 ../fc/local/plugin.py bind llm responses
python3 ../fc/local/race.py 5 probe.json responses
python3 ../fc/local/probe.py draft

# Restart the same read-only ZIP as the private runner. The console is down
# during these calls, so they cannot silently fall back to the management API.
python3 - <<'PY'
import json
from pathlib import Path
p = Path("probe.json")
cfg = json.loads(p.read_text())
cfg["services"]["api"]["environment"].update(DIFY_FC_ROLE="runtime", MIGRATION_ENABLED="false", DIFY_DEFER_SCHEMAS="true")
p.write_text(json.dumps(cfg))
PY
d up -d --no-deps --force-recreate api
url=http://127.0.0.1:18761
curl -fsS --retry-all-errors --retry 40 --retry-delay 1 --max-time 10 "$url/health"
d logs api | grep 'phase=app_ready .*role=runtime'
for path in /console/api/setup /api/parameters /v1/workflows/logs /threads /socket.io/; do
    test "$(curl -so /dev/null -w '%{http_code}' "$url$path")" = 404
done
test "$(curl -so /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -d '{"response_mode":"blocking","user":"test","inputs":{}}' "$url/v1/workflows/run")" = 401
test "$(curl -so /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -d '{"response_mode":"streaming"}' "$url/v1/workflows/run")" = 400
python3 ../fc/local/race.py 3 probe.json responses
