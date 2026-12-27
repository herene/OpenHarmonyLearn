#!/bin/sh
# Step 09 single-request script: long-notice baseline (unfiltered, 2/2, n=96)
cd /data/local/tmp/llama_model || exit 1
long_record='Registration opens at eight in the lobby. Visitors bring a badge and sign the attendance sheet. A morning talk covers power adapters, cables, and storage cards. The media team will use room A210 for photos. Check the return desk before borrowing any equipment. Volunteers will move spare monitors to room B104 after lunch. The board demo is in room C305. Students should arrive ten minutes early and sit with their partners. File names must include the group number and date. At the end, disconnect USB cables and leave the workbench clean.'
extract_question='Which room hosts the board demo? Reply with only the room code.'
question="$extract_question Record: $long_record"
prompt=$(printf '<|im_start|>user\n%s<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n' "$question")
./llama-completion -m Qwen3-0.6B-Q8_0.gguf -no-cnv --no-display-prompt \
  -p "$prompt" -c 512 -n 96 -t 2 -tb 2 -ngl 0 --temp 0
