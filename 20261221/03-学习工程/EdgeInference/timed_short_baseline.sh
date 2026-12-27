#!/bin/sh
# Step 09 single-request script: short-essay baseline (original writing, 2/2, n=96)
cd /data/local/tmp/llama_model || exit 1
writing='Write a short paragraph for beginners explaining why a USB cable that can charge a device may fail to connect a development board for debugging. Include three concrete checks.'
question="$writing"
prompt=$(printf '<|im_start|>user\n%s<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n' "$question")
./llama-completion -m Qwen3-0.6B-Q8_0.gguf -no-cnv --no-display-prompt \
  -p "$prompt" -c 512 -n 96 -t 2 -tb 2 -ngl 0 --temp 0
