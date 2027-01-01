#!/usr/bin/env bash
# Add the photos in friends-incoming/ to Birdy's friends album, all on this machine.
# Usage: scripts/add_friends_local.sh ["Caption for these photos"]
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
venv="$root/.venv-friends"
if [ ! -x "$venv/bin/python" ]; then
  python3 -m venv "$venv"
  "$venv/bin/pip" install --quiet --require-hashes --only-binary :all: -r "$root/scripts/friends-requirements.txt"
fi
"$venv/bin/python" "$root/scripts/add_friends.py" "$root/friends-incoming" --caption "${1:-}"
echo
echo "Check the new entries at the top of birdy-friends.json, then commit birdy-friends.json, index.html and site-assets/."
echo "Once the commit is in, empty friends-incoming/ so the same photos aren't processed again."
