#!/bin/bash
# Runs prepare.py on a server, in one container that needs no connection (D115). Everything is in /root/cadence.
#   server.sh install                    builds transcribe.cpp for this processor, installs Python packages, downloads the models
#   server.sh start sample --hours 1 --minutes-per-file 30      the same command goes on after a stop
#   server.sh start english --lang en --hours 1 --minutes-per-file 30     English
#   server.sh status sample | log | stop
# The code comes from the user's computer, from the root of the repo:
#   tar c training/data cad/__init__.py cad/lab.py cad/speech.py cad/store.py | ssh SERVER 'mkdir -p /root/cadence/code && tar x -C /root/cadence/code'
# To remove everything: docker rm -f cadence-data; docker rmi IMAGE (if nothing else uses it); rm -r /root/cadence
set -euo pipefail
HOME_=/root/cadence
IMAGE=python:3.12.12-slim-trixie
COMMIT=fcdf11ce393741db1bf7a84c9d3b6d74c6684866
LIMITS=(--cpus 4 --cpu-shares 128 --memory 3g --memory-swap 3g)
PREPARE=(/cadence/env/bin/python /cadence/code/training/data/prepare.py)

room() {   # the server's own programs come first
    local memory disk
    memory=$(awk '/MemAvailable/ {print int($2 / 1024)}' /proc/meminfo)
    disk=$(df -BG --output=avail "$HOME_" | tail -1 | tr -dc 0-9)
    echo "Free: $memory MB of memory, $disk GB of disk"
    [ "$memory" -ge 3500 ] || { echo "Under 3500 MB of free memory: ask the user"; exit 1; }
    [ "$disk" -ge 25 ] || { echo "Under 25 GB of free disk: ask the user"; exit 1; }
}

case "${1:-}" in
install)
    mkdir -p "$HOME_"; room
    docker run --rm --init --name cadence-install "${LIMITS[@]}" -v "$HOME_":/cadence "$IMAGE" nice -n 19 bash -euc "
        apt-get update -qq
        apt-get install -y -qq --no-install-recommends git g++ cmake ninja-build ca-certificates > /dev/null
        [ -d /cadence/src/.git ] || git init -q /cadence/src
        cd /cadence/src
        git fetch -q --depth 1 https://github.com/handy-computer/transcribe.cpp $COMMIT
        git checkout -q FETCH_HEAD
        cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DTRANSCRIBE_BUILD_TESTS=OFF -DBUILD_SHARED_LIBS=OFF -DGGML_OPENMP=OFF > /dev/null
        cmake --build build -j 2 --target transcribe-cli | tail -1
        mkdir -p /cadence/bin && cp build/bin/transcribe-cli /cadence/bin/
        [ -x /cadence/env/bin/python ] || python -m venv /cadence/env
        /cadence/env/bin/pip install -q --no-cache-dir -r /cadence/code/training/data/requirements.txt
        ${PREPARE[*]} models"
    # The same image without the build tools: does everything still start?
    docker run --rm --init "${LIMITS[@]}" -v "$HOME_":/cadence "$IMAGE" bash -euc "
        /cadence/bin/transcribe-cli --help > /dev/null 2>&1 || [ \$? -lt 126 ]
        ${PREPARE[*]} check"
    ;;
start)
    shift
    # One work at a time: the finished or stopped container of ours is replaced, its data stays in the folder
    if docker top cadence-data -eo pid,comm 2> /dev/null | grep -q python; then echo "Already running"; exit 1; fi
    room
    docker rm -f cadence-data > /dev/null 2>&1 || true
    # Starts again after an error (1 minute later) or a reboot. Once finished it only sleeps, so that Docker does not start it over.
    # TINI_KILL_PROCESS_GROUP: "stop" reaches the script and the model, not only the shell
    docker run -d --init --name cadence-data --restart unless-stopped -e TINI_KILL_PROCESS_GROUP=1 "${LIMITS[@]}" --log-opt max-size=10m -v "$HOME_":/cadence "$IMAGE" \
        nice -n 19 bash -c '"$@" && exec sleep infinity; sleep 60; exit 1' cadence "${PREPARE[@]}" run "$@" > /dev/null
    echo "Started. You can close the connection."
    ;;
status)
    docker ps -a -f name='^cadence-data$' --format 'Container   {{.Status}}'
    docker run --rm --network none -v "$HOME_":/cadence:ro "$IMAGE" "${PREPARE[@]}" status "$2"
    ;;
log) docker logs --tail 40 cadence-data ;;
stop) docker stop cadence-data > /dev/null; echo "Stopped. The same start command goes on." ;;
*) sed -n '2,10p' "$0"; exit 1 ;;
esac
