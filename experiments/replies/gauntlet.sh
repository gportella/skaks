#!/bin/sh
# Keep candidate and control under the same concurrent load.
set -eu
for rival in sable onyx; do
    sh experiments/replies/external.sh "$rival" base &
    base_pid=$!
    sh experiments/replies/external.sh "$rival" light &
    light_pid=$!
    wait "$base_pid"
    wait "$light_pid"
done
