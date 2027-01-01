#!/usr/bin/env python3
"""Print the pull request text: every friend photo on this branch that main doesn't have yet."""
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
main = subprocess.run(['git', 'show', 'origin/main:birdy-friends.json'], cwd=root, capture_output=True, text=True)
known = {item['src'] for item in json.loads(main.stdout or '[]')} if main.returncode == 0 else set()
new = [item for item in json.loads((root / 'birdy-friends.json').read_text()) if item['src'] not in known]
print(f"{len(new)} new {'photo' if len(new) == 1 else 'photos'} for **Everyone Birdy has met**. "
      "Claude wrote the captions and alt text. If one needs fixing, edit `birdy-friends.json` in this PR. "
      "Merge to publish.\n")
for item in new:
    print(f"- **{item['caption']}**  \n  Alt text: {item['alt']}  \n  `{item['thumb']}`")
