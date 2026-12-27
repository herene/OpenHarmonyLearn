#!/bin/sh
set -eu

work_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
runner=${1:-"$work_dir/llama-completion"}
prompt=$(printf '<|im_start|>user\nWhat is 2 + 2? Answer with one number.<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n')

exec "$runner" -m "$work_dir/Qwen3-0.6B-Q8_0.gguf" \
  -no-cnv --no-display-prompt -p "$prompt" -c 256 -n 16 -t 2 -ngl 0 --temp 0
