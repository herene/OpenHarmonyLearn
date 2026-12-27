#!/bin/sh
set -eu
cd "$(dirname "$0")"
m=Qwen3-0.6B-Q8_0.gguf
d=/data/local/tmp/llama_model
python3 - "$m" <<'PY'
import hashlib, sys
h = hashlib.sha256()
with open(sys.argv[1], 'rb') as f:
    for chunk in iter(lambda:f.read(1024*1024), b''):
        h.update(chunk)
print(sys.argv[1], h.hexdigest())
if h.hexdigest() != '9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031':
    sys.exit("模型校验失败，请检查文件。")
PY
hdc shell "mkdir -p $d"
for f in llama-completion smoke.sh bench.sh "$m"; do
  hdc file send "$f" "$d/$f"
done
hdc shell "cd $d && chmod 755 llama-completion && ls -l && wc -c < $m"
