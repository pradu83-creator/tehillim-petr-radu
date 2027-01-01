#!/usr/bin/env bash
# Independent continuous broadcast to YOUR Icecast server.
# Usage: ICECAST_URL='icecast://source:PASSWORD@YOUR_HOST:8000/prayer.mp3' bash stream_icecast.sh
set -euo pipefail
: "${ICECAST_URL:?Set ICECAST_URL with Icecast source password and host}"
cd "$(dirname "$0")"
[ -s site/cycle.mp3 ] || { echo 'First run python build_audio.py'; exit 1; }
# ffmpeg continues reading in real-time and restarts the file indefinitely.
exec ffmpeg -nostdin -loglevel warning -re -stream_loop -1 -i site/cycle.mp3 \
  -vn -ac 1 -ar 44100 -c:a libmp3lame -b:a 96k -content_type audio/mpeg -f mp3 "$ICECAST_URL"
