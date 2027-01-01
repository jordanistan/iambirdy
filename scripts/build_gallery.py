#!/usr/bin/env python3
"""Rebuild only Birdy's gallery section from the checked-in photo list."""
from pathlib import Path
import hashlib, json, re
from birdy_gallery import render_gallery
from birdy_friends import render_friends
root = Path(__file__).resolve().parents[1]
page = root / 'index.html'
html = page.read_text()
gallery = render_gallery(json.loads((root / 'birdy-gallery.json').read_text()))
updated, count = re.subn(r'<section class="section" id="photos"[^>]*>.*?</section>', lambda _: gallery, html, count=1, flags=re.S)
if count != 1:
    raise SystemExit('Expected the existing photo section; refusing to rewrite the page')
friends_file = root / 'birdy-friends.json'
friends = render_friends(json.loads(friends_file.read_text()) if friends_file.exists() else [])
updated, count = re.subn(r'<section class="section friends" id="friends"[^>]*>.*?</section>', lambda _: friends, updated, count=1, flags=re.S)
if count == 0:
    # First build with the album: place it right after the photo wall, and link it from the menu.
    updated, count = re.subn(r'(<section class="section" id="photos"[^>]*>.*?</section>)', lambda m: m.group(1) + friends, updated, count=1, flags=re.S)
if count != 1:
    raise SystemExit('Could not place the friends album; refusing to rewrite the page')
if 'href="#friends"' not in updated:
    updated = updated.replace('<a href="index.html#photos">Gallery</a>', '<a href="index.html#photos">Gallery</a><a href="#friends">Friends</a>', 1)
for extension in ('css', 'js'):
    original = root / 'site-assets' / ('site.' + extension)
    data = original.read_bytes()
    filename = 'site-' + hashlib.sha256(data).hexdigest()[:12] + '.' + extension
    (root / 'site-assets' / filename).write_bytes(data)
    pattern = r'site-assets/site(?:-[a-f0-9]{12})?\.' + extension + r'(?:\?[^"\s]*)?'
    updated = re.sub(pattern, 'site-assets/' + filename, updated)
page.write_text(updated)
print('Birdy photo wall rebuilt')
