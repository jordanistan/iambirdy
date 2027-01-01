#!/usr/bin/env python3
"""Regression checks for Birdy's curated gallery and its privacy-safe markup."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from birdy_gallery import HOST, SHAPES, render_gallery

items = json.loads((ROOT / "birdy-gallery.json").read_text())
assert len(items) == 589, "Unexpected gallery size; inspect the import before changing totals"
assert sum(item["collection"] == "birdy" for item in items) == 343
assert sum(item["collection"] == "instagram" for item in items) == 246
assert sum(item.get("featured") is True for item in items) == 19
assert sum(item.get("curated") is True for item in items) == 59
assert all(item.get("alt", "").strip() and item.get("caption", "").strip() for item in items)

html = render_gallery(items)
assert html.count('class="grid-item r') == len(items)
assert html.count('class="grid-caption"') == 59
assert "Public copies are optimized for the web" not in html
assert "Bluebonnets, boat rides, blanket forts" in html
# One wall, no filters or totals: highlights lead, and the Instagram import comes last.
assert "data-gallery-filter" not in html and "data-gallery-collection" not in html and ">589<" not in html and "589 photos" not in html
order = re.findall(r'class="grid-thumb" href="([^"]+)"', html)
by_src = {item["src"]: item for item in items}
assert all(by_src[src].get("featured") for src in order[:19])
assert all(by_src[src]["collection"] == "instagram" for src in order[-246:])
css = (ROOT / "site-assets/site.css").read_text()
assert all(f".r{value}{{" in css for value in SHAPES), "A tile shape has no style"

for key, val in (
    ("collection", "unknown"),
    ("featured", "yes"),
    ("curated", "yes"),
    ("width", 0),
    ("src", "https://example.com/birdy-06cb4074424dc62b.webp"),
    ("src", HOST + "/originals/iambirdy.jpg"),
):
    altered = [dict(items[0], **{key: val})]
    try:
        render_gallery(altered)
    except ValueError:
        pass
    else:
        raise AssertionError(f"Unsafe {key} accepted")

escaped = render_gallery([dict(items[0], caption='<script>danger</script>')])
assert '&lt;script&gt;' in escaped and '<script>danger</script>' not in escaped
page = (ROOT / "index.html").read_text()
for text in ("Big ears.<br>Bigger personality.", "Eight years. One slice of pizza.", "Tent up. Birdy down.", "What does Birdy get excited about?"):
    assert text in page, f"Missing Birdy-specific page copy: {text}"
assert "A pink collar.<br>A world to explore." not in page
assert "A name, a setting, and the details" not in page
assert "Public copies are optimized for the web" not in page
assert page.count('class="grid-caption"') == 59
# CI cannot see the bucket, so at least every gallery URL on the page must be one the photo list names.
known = {item[key] for item in items for key in ("src", "thumb")}
used = set(re.findall(re.escape(HOST) + r"/[^\s\"]+", page))
assert used and used <= known, f"Unknown gallery media: {sorted(used - known)[:3]}"
assert "site-assets/gallery/" not in page
print("Birdy editorial checks: 589 items, 59 visible reviewed captions, truthful story sections verified")
