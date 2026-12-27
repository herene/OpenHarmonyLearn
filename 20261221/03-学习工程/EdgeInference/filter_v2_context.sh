#!/bin/sh
set -eu
cd /data/local/tmp/llama_model

run_task() {
  task=$1
  question=$2
  printf '\n=== round=%s task=%s ===\n' "$round" "$task"
  prompt=$(printf '<|im_start|>user\n%s<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n' "$question")
  ./llama-completion -m Qwen3-0.6B-Q8_0.gguf \
    -no-cnv --no-display-prompt -p "$prompt" -c 512 -n "${limit:-96}" -t "$threads" -tb "$threads" -ngl 0 --temp 0
}

short_record='The board demo is in room C305.'
long_record='Registration opens at eight in the lobby. Visitors bring a badge and sign the attendance sheet. A morning talk covers power adapters, cables, and storage cards. The media team will use room A210 for photos. Check the return desk before borrowing any equipment. Volunteers will move spare monitors to room B104 after lunch. The board demo has moved. It is now in room D402. Students should arrive ten minutes early and sit with their partners. File names must include the group number and date. At the end, disconnect USB cables and leave the workbench clean.'
extract_question='Which room hosts the board demo? Reply with only the room code.'

writing='A charging USB cable cannot debug a board. Reply with only one sentence saying the cable may lack data lines, then three short numbered checks: try another data cable, plug directly into the computer instead of a hub, check that the board is detected. No intro or markdown.'
threads=2
case ${1:-tasks} in
tasks)
round=0
run_task warmup "$extract_question Record: $short_record"
for round in 1 2 3; do
  selected=$(printf '%s\n' "$long_record" | sed 's/\./\n/g' | grep -i -A1 'board demo')
  run_task extract-short "$extract_question Record: $selected"
  run_task extract-long "$extract_question Record: $long_record"
  run_task translate 'Translate into Chinese: The lab closes at six. Please return the keys to the front desk before five.'
  run_task generate "$writing"
done
 ;;
threads|budget)
mode=$1
round=0
run_task warmup "$extract_question Record: $short_record"
for round in 1 2 3; do
  case $round in
    1) order="1 2 4" ;;
    2) order="2 4 1" ;;
    3) order="4 1 2" ;;
  esac
  for v in $order; do
    if [ "$mode" = threads ]; then
      threads=$v
    else
      limit=$((24 * v))
    fi
    run_task "t$threads-n${limit:-96}" "$writing"
  done
done
;;
*) exit 2 ;;
esac
printf '\nBOARD_BENCH_DONE\n'
