#!/bin/bash
# Copies between a data server and a GPU machine without passing through this computer (D149): 1.3 GB in 17 seconds instead of over an hour.
#   direct.sh MACHINE SERVER 'COMMAND'     runs COMMAND on SERVER, in /root/cadence/data, where $P runs a command on the machine
# From the server to the machine:  direct.sh cadence-1 maystro 'tar c -C FOLDER -T FOLDER/files.txt | $P "mkdir -p /data/ordinary && tar x --no-same-owner -C /data/ordinary"'
# From the machine to the server:  direct.sh cadence-1 nutristory '$P "tar c -C /data x" | tar x --no-same-owner -C FOLDER'
# The machine gets no key. The server borrows the key of the machine during this connection only, and nothing of it stays there.
# Before the first copy, this computer must have connected once to the machine: its identity is checked.
set -euo pipefail
cd "$(dirname "$0")/../.."
read -ra POD <<< "$(uv run python training/run/pod.py ssh "$1")"
where=${POD[-1]}
for i in "${!POD[@]}"; do [ "${POD[$i]}" = -p ] && port=${POD[$((i + 1))]}; done
known=$(ssh-keygen -F "[${where#root@}]:$port" -f ~/.ssh/known_hosts | grep -v '^#' | sed -E "s/^[^ ]+/[${where#root@}]:$port/")
[ -n "$known" ] || { echo "Connect once to $1 first"; exit 1; }
box=$(mktemp -d); pid=$(ssh-agent -a "$box/agent" | sed -n 's/.*SSH_AGENT_PID=\([0-9]*\).*/\1/p')
trap 'kill $pid; rm -r "$box"' EXIT
SSH_AUTH_SOCK=$box/agent ssh-add -q ~/.config/cadence/pod_ed25519
server=(ssh -o BatchMode=yes -o ConnectTimeout=20 -o "ForwardAgent=$box/agent" "root@$2")
"${server[@]}" 'cat > /root/cadence/pod_known' <<< "$known"
"${server[@]}" "set -o pipefail; trap 'rm -f /root/cadence/pod_known' EXIT; cd /root/cadence/data || exit 1
[ \$(df -BG --output=avail . | tail -1 | tr -dc 0-9) -ge 25 ] || { echo 'ERROR: under 25 GB of free disk'; exit 1; }
P='nice -n 19 ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/root/cadence/pod_known -o GlobalKnownHostsFile=/dev/null -o ConnectTimeout=15 -p $port $where'
$3"
