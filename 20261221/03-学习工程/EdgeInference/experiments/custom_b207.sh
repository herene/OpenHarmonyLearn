#!/bin/sh
# Section 02: same prompt with the record room changed from C305 to B207.
cd /data/local/tmp/llama_model || exit 1
question='The board demo is in room B207. Which room hosts the demo? Reply with only the room code.'
prompt=$(printf '<|im_start|>user\n%s<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n' "$question")
./llama-completion -m Qwen3-0.6B-Q8_0.gguf -no-cnv --no-display-prompt \
  -p "$prompt" -c 512 -n 96 -t 2 -tb 2 -ngl 0 --temp 0
