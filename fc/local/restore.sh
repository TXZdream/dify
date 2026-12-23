#!/usr/bin/env bash
# Local probe only. Preserve all original volumes and the original config.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
[[ -s appid && -s key && -f probe.json && ! -e restored.json ]]
[[ -z $(docker volume ls -q --filter name=probe_recovered --filter name=probe_emptycache) ]]
docker volume inspect probe_plugins >/dev/null
python3 - <<'PY'
import json
from pathlib import Path
d=json.loads(Path('probe.json').read_text())
daemon=d['services']['plugin_daemon']
assert daemon['command']==['/gate']
d['volumes']['recovered']={}
d['volumes']['emptycache']={}
for service in ['api','db_postgres','redis']:
    d['services'][service]['healthcheck'].update(interval='3s',retries=60)
d['services']['redis']['volumes']=['emptycache:/data']
daemon['volumes'][0]='recovered:/app/storage'
daemon['environment'].update(PIP_MIRROR_URL='http://127.0.0.1:1/simple',UV_OFFLINE='1',PIP_NO_INDEX='1')
Path('restored.json').write_text(json.dumps(d))
PY
docker compose -p probe -f probe.json down -t 5
d() { docker compose -p probe -f restored.json "$@"; }
d run --rm --no-deps -u 0 -v probe_plugins:/source:ro --entrypoint sh plugin_daemon \
  -c 'cp -a /source/. /app/storage/ && chown 1001:1001 /app/storage'
d up -d --wait --wait-timeout 120 redis db_postgres mock
d up -d --wait --wait-timeout 210 plugin_daemon api
python3 "$lab/probe.py"
python3 "$lab/probe.py" draft
d logs plugin_daemon 2>&1 | grep 'schema ready'
