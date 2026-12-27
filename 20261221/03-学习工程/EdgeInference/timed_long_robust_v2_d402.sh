#!/bin/sh
# Step 09 single-request script: hardened long-notice candidate (fast tb4 when the snippet has a room code; context/full fallback on 2/2)
cd /data/local/tmp/llama_model || exit 1
long_record='Registration opens at eight in the lobby. Visitors bring a badge and sign the attendance sheet. A morning talk covers power adapters, cables, and storage cards. The media team will use room A210 for photos. Check the return desk before borrowing any equipment. Volunteers will move spare monitors to room B104 after lunch. The board demo has moved. It is now in room D402. Students should arrive ten minutes early and sit with their partners. File names must include the group number and date. At the end, disconnect USB cables and leave the workbench clean.'
extract_question='Which room hosts the board demo? Reply with only the room code.'
selected=$(printf '%s\n' "$long_record" | sed 's/\./\n/g' | grep -i 'board demo')
if printf '%s\n' "$selected" | grep -q 'room [A-Z][0-9][0-9][0-9]'; then
  threads='-t 2 -tb 4'
else
  selected=$(printf '%s\n' "$long_record" | sed 's/\./\n/g' | grep -i -A1 'board demo')
  threads='-t 2 -tb 2'
  if ! printf '%s\n' "$selected" | grep -q 'room [A-Z][0-9][0-9][0-9]'; then
    selected=$long_record
  fi
fi
question="$extract_question Record: $selected"
prompt=$(printf '<|im_start|>user\n%s<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n' "$question")
./llama-completion -m Qwen3-0.6B-Q8_0.gguf -no-cnv --no-display-prompt \
  -p "$prompt" -c 512 -n 96 $threads -ngl 0 --temp 0
