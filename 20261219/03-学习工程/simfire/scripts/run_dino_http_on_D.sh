#!/system/bin/sh
set -e
ROOT=/data/local/tmp/simfire_dino_20261223
SVC="$ROOT/grounding_dino_infer"
cd "$SVC"
. ./dino_env.sh
exec python3 -u "$ROOT/dino_http_server.py" --host 127.0.0.1 --port 8083 --service-dir "$SVC" --model /data/local/workspace/models/GroundingDINO-tiny-360p/model.hmm --tokenizer /data/local/workspace/models/GroundingDINO-tiny-360p/tokenizer --device 0
