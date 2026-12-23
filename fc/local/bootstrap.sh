#!/usr/bin/env bash
# Run from a clean Dify 1.21.0 docker/ directory on an isolated test Docker daemon.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
[[ -f ../api/services/app_generate_service.py && ! -e .env && ! -e probe.json ]]
[[ -z $(docker ps -aq --filter name=probe-) && -z $(docker volume ls -q --filter name=probe_) ]]
if curl -s --max-time 1 http://127.0.0.1:18761/health >/dev/null; then echo 'Port occupied' >&2; exit 1; fi
d() { docker compose -p probe -f probe.json "$@"; }
plugin='langgenius/openai_api_compatible:0.0.92@bbb7f06933fe6911112e85a527e607eb210a0eadc6adf1fcee2d7d25220aa3ef'
curl -fsSL --retry 2 "https://marketplace.dify.ai/api/v1/plugins/download?unique_identifier=$plugin" -o openai.difypkg
echo '8d0505a7e6ab3f57f8933757262c1b0240f31f1ff6a4f0e2362074911d01e677  openai.difypkg' | sha256sum -c -
patch -o inline.py ../api/services/app_generate_service.py < "$lab/debug-inline.patch"
cp "$lab/mock.py" .
chmod 644 inline.py mock.py
if [[ -z ${FC_TRIAL_IMAGE:-} ]]; then
    CGO_ENABLED=0 go build -o gate "$lab/gate.go"
    chmod 755 gate
fi
python3 "$lab/config.py"
openssl rand -hex 16 >pass
d up -d --wait --wait-timeout 150 db_postgres redis
d run --rm --no-deps -u 0 --entrypoint chown plugin_daemon 1001:1001 /app/storage
d run --rm --no-deps -u 0 --entrypoint chown api 1001:1001 /app/api/storage
d up -d plugin_daemon mock api
if [[ -n ${FC_TRIAL_IMAGE:-} ]]; then
    test "$(docker inspect -f '{{.Image}}' probe-plugin_daemon-1)" = "$(docker image inspect -f '{{.Id}}' "$FC_TRIAL_IMAGE")"
fi
for i in {1..150}; do
    if curl -fs --max-time 2 http://127.0.0.1:18761/health; then break; fi
    sleep 1
done
python3 "$lab/probe.py" init
python3 "$lab/plugin.py" install
for i in {1..120}; do
    if d logs plugin_daemon 2>&1 | grep 'local runtime ready' >/dev/null; then break; fi
    sleep 1
done
python3 "$lab/plugin.py" bind llm
python3 "$lab/enable.py"
python3 "$lab/race.py" 5
python3 "$lab/probe.py" draft
