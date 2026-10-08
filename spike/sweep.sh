#!/bin/zsh
# usage: spike/sweep.sh "<label>" --param k=v ...   -> days-completed histogram over 12 seeds
label=$1; shift
out=$(uv run enduro-agent play --agent dodger "$@" --games 12 --seed 100 --workers 8 --headless --speed 0 --no-ram 2>&1)
hist=$(echo "$out" | grep -oE "[0-9] completed" | sort | uniq -c | awk '{printf "%s:%s ", $2, $1}')
anom=$(echo "$out" | grep -c "!")
echo "$label  days completed -> games: $hist  anomalies: $anom"
