#!/usr/bin/env bash
# Repackage validated linux/amd64 build outputs. No local source builds or cloud credentials.
set -euo pipefail
work="$RUNNER_TEMP/native"
mkdir -p "$work"/{api,web,plugin,libs} dist
for runtime in debian:bookworm-slim python:3.12-slim-bookworm postgres:15-alpine redis:6-alpine; do
    docker pull "$runtime" >/dev/null &
done
cp fc/zip/start-* "$work/"
extract() {
    local name=$1 digest=$2 cid
    shift 2
    cid=$(docker create --platform linux/amd64 "ghcr.io/txzdream/dify-$name@sha256:$digest")
    while (($#)); do
        docker cp "$cid:$1" "$work/$2"
        shift 2
    done
    docker rm "$cid"
}
extract web ccded952ffc8f4368ea4c19e24890cc32e570a7978bef56c9d65f0b36982f06e /app/. web
cp "$(command -v node)" "$work/web/node"
sed -i 's|exec node /app/|exec /code/node /code/|' "$work/web/entrypoint.sh"
extract plugin-daemon 4de4ba2ef5776ea3756da114f3a74e34515767ac627a183da411187e9b966578 \
  /app/. plugin /usr/local/bin/uv plugin/uv
sed 's|exec.Command("/app/main")|exec.Command("/bin/bash", "/code/bootstrap", "daemon")|' fc/local/gate.go > "$work/gate.go"
CGO_ENABLED=0 go build -trimpath -o "$work/plugin/gate" "$work/gate.go"
uv python install 3.12 --install-dir "$work/py" --no-bin
cp -a "$work"/py/cpython-3.12.*-linux-x86_64-gnu "$work/plugin/python"
extract api 87354a496fdbf7c7b9639c3373cea8106757441650bddeed1eed2db1b6f4c962 \
  /app/api/. api /usr/local/lib/python3.13 libs/python3.13 /usr/local/lib/libpython3.13.so.1.0 libs/ \
  /usr/local/bin/python3.13 api/python3.13 /usr/local/share/nltk_data libs/nltk_data
mv "$work/api/.venv/lib/python3.13/site-packages" "$work/libs/site"
mkdir -p "$work/libs/lib"; mv "$work/libs/python3.13" "$work/libs/lib/"
# Include shared libraries absent from a minimal Debian runtime, without replacing glibc.
docker run --rm --entrypoint sh ghcr.io/txzdream/dify-api@sha256:87354a496fdbf7c7b9639c3373cea8106757441650bddeed1eed2db1b6f4c962 \
  -ec 'cd /usr/lib/x86_64-linux-gnu; for f in libssl.so.3 libcrypto.so.3 libcom_err.so.2 libk5crypto.so.3 libgssapi_krb5.so.2 libkrb5.so.3 libkrb5support.so.0 libkeyutils.so.1 libldap-2.5.so.0 liblber-2.5.so.0 libsasl2.so.2 libnsl.so.2 libtirpc.so.3 libcrypt.so.1 libdb-5.3.so libtinfo.so.6 libreadline.so.8 libncursesw.so.6 libgdbm.so.6 libbrotlidec.so.1 libbrotlicommon.so.1 libzstd.so.1 libmagic.so.1 libgmp.so.10 libmpc.so.3 libmpfr.so.6 libgomp.so.1 libsqlite3.so.0 libexpat.so.1 libbz2.so.1.0 libffi.so.8 liblzma.so.5 libuuid.so.1 libstdc++.so.6; do if test -f "$f"; then echo "$f"; fi; done | tar -chf - -T -' | tar -xf - -C "$work/libs"
docker run --rm --entrypoint cat ghcr.io/txzdream/dify-api@sha256:87354a496fdbf7c7b9639c3373cea8106757441650bddeed1eed2db1b6f4c962 /usr/share/misc/magic.mgc > "$work/libs/magic.mgc"
docker run --rm --entrypoint cat ghcr.io/txzdream/dify-api@sha256:87354a496fdbf7c7b9639c3373cea8106757441650bddeed1eed2db1b6f4c962 /etc/ssl/certs/ca-certificates.crt > "$work/libs/ca.pem"
for name in api web plugin; do
    cp "$work/start-$name" "$work/$name/bootstrap"
    chmod +x "$work/$name/bootstrap"
done
python3 fc/zip/runtime_overlay.py "$work/api"
cp fc/zip/fc_{api,warm,runtime}.py "$work/api/"
python3 fc/zip/defer_documents.py "$work"
python3 fc/zip/pack.py "$work"
