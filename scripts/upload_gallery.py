#!/usr/bin/env python3
"""Upload gallery-media/ to the R2 bucket birdy-gallery, after checking that no metadata is left in it.

Needs a wrangler login and `npm install` in photos/. Safe to repeat: names are content hashes.
"""
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / 'gallery-media'
NAME = re.compile(r'(?:thumbs/)?birdy-[a-f0-9]{16}\.webp|birdy-[a-f0-9]{16}\.mp4')
MARKERS = (b'Exif\x00\x00', b'<x:xmpmeta', b'http://ns.adobe.com/xap/', b'Photoshop 3.0', b'GPSInfo')
TYPES = {'.webp': 'image/webp', '.mp4': 'video/mp4'}

batches = {suffix: [] for suffix in TYPES}
for path in sorted(MEDIA.rglob('*')):
    if not path.is_file():
        continue
    key = path.relative_to(MEDIA).as_posix()
    if not NAME.fullmatch(key):
        raise SystemExit(f'Unexpected file: {key}')
    data = path.read_bytes()
    markers = MARKERS + ((b'EXIF', b'XMP ', b'ICCP') if path.suffix == '.webp' else ())
    if any(marker in data for marker in markers):
        raise SystemExit(f'Metadata found in {key}; nothing was uploaded')
    batches[path.suffix].append({'key': key, 'file': str(path)})
if not any(batches.values()):
    raise SystemExit('gallery-media/ is empty; run scripts/import_gallery_media.py first')

with tempfile.TemporaryDirectory() as folder:
    for suffix, files in batches.items():
        if not files:
            continue
        listing = Path(folder) / f'{suffix[1:]}.json'
        listing.write_text(json.dumps(files))
        subprocess.run(['npx', '--no-install', 'wrangler', 'r2', 'bulk', 'put', 'birdy-gallery', '--remote',
                        '--filename', str(listing), '--content-type', TYPES[suffix],
                        '--cache-control', 'public, max-age=31536000, immutable'], cwd=ROOT / 'photos', check=True)
print(f'Uploaded {sum(map(len, batches.values()))} files')
