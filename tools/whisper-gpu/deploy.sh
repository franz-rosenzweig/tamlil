#!/bin/bash
# deploy.sh HOST [BIND]: build and (re)start Tamlil's GPU helper on HOST over SSH.
#
# HOST needs Docker and the NVIDIA container toolkit, and your SSH user in the docker group.
# BIND is where to publish it (default 0.0.0.0:8765); give the machine's tailnet address,
# e.g. 100.64.0.2:8765, to keep it off the local network. Then set WHISPER_HELPER for the worker
# (http://that-address:8765). Run it again after any change to transcribe.py: until then the helper
# refuses jobs and the worker transcribes on its own CPU.
set -euo pipefail
HOST=${1:?usage: deploy.sh HOST [BIND]}
BIND=${2:-0.0.0.0:8765}
HERE=$(cd "$(dirname "$0")" && pwd)
APP=$HERE/../../app/tamlil

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/tamlil"
cp "$HERE/Dockerfile" "$HERE/server.py" "$STAGE/"
cp "$APP/__init__.py" "$APP/config.py" "$APP/transcribe.py" "$STAGE/tamlil/"

ssh "$HOST" 'mkdir -p whisper-gpu/build whisper-gpu/models'
rsync -a --delete "$STAGE/" "$HOST:whisper-gpu/build/"
ssh "$HOST" "cd whisper-gpu/build && docker build -q -t tamlil-whisper-gpu . >/dev/null \
  && { docker rm -f tamlil-whisper-gpu >/dev/null 2>&1 || true; } \
  && docker run -d --name tamlil-whisper-gpu --restart unless-stopped --gpus all \
       -p $BIND:8765 -v \"\$HOME/whisper-gpu/models:/models\" tamlil-whisper-gpu >/dev/null \
  && echo started"
