#!/bin/sh
# Step 09 single-request script: short-essay candidate (revised writing, 2/2, n=48)
cd /data/local/tmp/llama_model || exit 1
writing='A charging USB cable cannot debug a board. Reply with only one sentence saying the cable may lack data lines, then three short numbered checks: try another data cable, plug directly into the computer instead of a hub, check that the board is detected. No intro or markdown.'
question="$writing"
prompt=$(printf '<|im_start|>user\n%s<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n' "$question")
./llama-completion -m Qwen3-0.6B-Q8_0.gguf -no-cnv --no-display-prompt \
  -p "$prompt" -c 512 -n 48 -t 2 -tb 2 -ngl 0 --temp 0
