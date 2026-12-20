#!/usr/bin/env bash
# Count the words of some text files on a coordinator and three workers, by hand, so that every moving
# part is visible. Usage: scripts/wordcount.sh file...   (run `make build` first)
set -euo pipefail
cd "$(dirname "$0")/.."
[ $# -ge 1 ] || { echo "usage: $0 file..." >&2; exit 2; }
scratch=$(mktemp -d)
inputs=$(python3 -c 'import json,os,sys; print(json.dumps([os.path.abspath(p) for p in sys.argv[1:]]))' "$@")
cat > "$scratch/job.json" <<JSON
{"name": "wordcount", "inputs": $inputs,
 "map": ["$PWD/build/wc_map_cpp"], "reduce": ["$PWD/build/wc_reduce_cpp"], "combine": ["$PWD/build/wc_reduce_cpp"],
 "reducers": 3, "work_dir": "$scratch/work", "out_dir": "$scratch/out", "backup": true, "local_disk": true}
JSON
build/mrcoord -job "$scratch/job.json" -listen 127.0.0.1:7711 -events "$scratch/events.jsonl" > "$scratch/summary.json" &
coordinator=$!
sleep 0.2
for name in a b c; do build/mrworker -coordinator http://127.0.0.1:7711 -name "$name" & done
wait "$coordinator"
wait
echo "summary: $(cat "$scratch/summary.json")"
echo "ten most frequent words:"
sort -t "$(printf '\t')" -k2,2nr "$scratch"/out/part-* | head -10
echo "output and event log are in $scratch"
