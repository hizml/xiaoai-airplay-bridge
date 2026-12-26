#!/usr/bin/env bash
set -euo pipefail
image=local/xiaoai-bridge:2.0.0
docker load -i xiaoai-bridge-amd64.tar
docker compose -f quickstart.yaml config -q
net=$(docker network create --internal "test-bridge-$$")
trap 'if [[ -n ${cid:-} ]]; then docker rm -f "$cid" >/dev/null; fi; docker network rm "$net" >/dev/null' EXIT
cid=$(docker run -d --platform linux/amd64 --network "$net" --entrypoint /bin/sh "$image" -c 'export LAN_IP=$(hostname -i | cut -d" " -f1); exec /bin/sh /bridge/start.sh')
timeout 95 docker exec -i -e PYTHONPATH=/bridge "$cid" python3 -B - < tests/integration.py || { docker logs --tail 20 "$cid"; exit 1; }
