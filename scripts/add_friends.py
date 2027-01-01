#!/usr/bin/env python3
"""Add new "Friends Birdy has met" photos to the album.

Usage: add_friends.py [incoming-folder] [--caption TEXT]

Each photo becomes a metadata-free web copy and a thumbnail with an opaque name.
With ANTHROPIC_API_KEY set, Claude writes the alt text and caption, using --caption
as a note. Without it, --caption (or a generic line) is the caption.
The original file, its name and its metadata are never published.
The default folder, friends-incoming/, is ignored by git so originals stay local.
"""
from __future__ import annotations

import argparse
import base64
from datetime import date
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageCms, ImageOps

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()  # iPhone photos arrive as HEIC
except ImportError:
    pass

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / 'site-assets' / 'friends'
THUMBS = FOLDER / 'thumbs'
MANIFEST = ROOT / 'birdy-friends.json'
LOCAL_INBOX = ROOT / 'friends-incoming'
PHOTOS = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif'}
MAX_BYTES = 50 * 1024 * 1024
MODEL = 'claude-opus-5-5'
# GitHub's upload page fills this in when nothing is typed; it says nothing about the photo.
DEFAULT_MESSAGES = {'add files via upload', 'create', 'update'}
FALLBACK = {'alt': 'Birdy, a speckled brown and white dog, posing for a photo with a new friend',
            'caption': 'Another new friend for Birdy.'}

PROMPT = """This photo is for the "Friends Birdy has met" album on Birdy's personal website. Birdy is a red \
heeler and brown Lab mix with speckled brown and white fur. Her rule: anyone who wants to pet her gets a \
picture with her.

Write two things:
- alt: one sentence of alt text for screen readers (at most 160 characters). Describe what is visible: Birdy, \
the setting and what people are doing.
- caption: one short, warm, playful caption (at most 90 characters) for the album.

Rules:
- Never guess who anyone is. Use a name only if the owner's note below gives one.
- Don't describe anyone's race, ethnicity, age, body, health, or other sensitive traits. "A friend", \
"two friends" or "a new pal" is enough.
- Don't invent places, dates, or events. Mention a place only if the note names it or a sign in the photo \
clearly shows it.
- If Birdy isn't clearly in the photo, describe what is there and keep the caption neutral."""

SCHEMA = {
    'type': 'object',
    'properties': {'alt': {'type': 'string'}, 'caption': {'type': 'string'}},
    'required': ['alt', 'caption'],
    'additionalProperties': False,
}


def to_srgb(image: Image.Image) -> Image.Image:
    """Convert to plain sRGB so colors survive dropping the embedded profile."""
    icc = image.info.get('icc_profile')
    if image.mode not in ('RGB', 'RGBA'):
        image = image.convert('RGBA' if 'transparency' in image.info or image.mode in ('LA', 'PA') else 'RGB')
    if icc:
        try:
            source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            image = ImageCms.profileToProfile(image, source, ImageCms.createProfile('sRGB'), outputMode=image.mode)
        except (ImageCms.PyCMSError, OSError):
            pass
    if image.mode == 'RGBA':
        backdrop = Image.new('RGB', image.size, (255, 250, 242))
        backdrop.paste(image, mask=image.getchannel('A'))
        image = backdrop
    # A fresh image carries pixels only: no EXIF, GPS, XMP or ICC data can come along.
    clean = Image.new('RGB', image.size)
    clean.paste(image)
    return clean


def save_webp(image: Image.Image, path: Path, box: int, quality: int) -> bytes:
    copy = image.copy()
    copy.thumbnail((box, box), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    copy.save(buffer, 'WEBP', quality=quality, method=5, exif=b'', icc_profile=None)
    data = buffer.getvalue()
    for marker in (b'EXIF', b'XMP ', b'ICCP'):
        if marker in data:
            raise SystemExit(f'Refusing to write {path.name}: metadata chunk found')
    path.write_bytes(data)
    return data


def hint_from(text: str) -> str:
    text = ' '.join(text.split())
    return '' if text.casefold() in DEFAULT_MESSAGES else text[:300]


def describe(web_copy: bytes, hint: str) -> dict:
    """Ask Claude for alt text and a caption; fall back to generic text on any problem."""
    if not os.environ.get('ANTHROPIC_API_KEY'):
        # No AI yet: the owner's own words are the caption; edit birdy-friends.json to change it.
        return {'alt': FALLBACK['alt'], 'caption': hint or FALLBACK['caption']}
    import anthropic
    note = f"Owner's note about this upload: {hint}" if hint else "The owner left no note about this upload."
    client = anthropic.Anthropic()
    try:
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=2000,
            betas=['server-side-fallback-2026-07-01'],
            fallbacks='default',
            output_config={'effort': 'low', 'format': {'type': 'json_schema', 'schema': SCHEMA}},
            messages=[{'role': 'user', 'content': [
                {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/webp',
                                             'data': base64.standard_b64encode(web_copy).decode()}},
                {'type': 'text', 'text': PROMPT + '\n\n' + note},
            ]}],
        )
    except anthropic.AuthenticationError:
        print('  Claude rejected the API key: using a generic caption')
        return dict(FALLBACK)
    except anthropic.RateLimitError:
        print('  Claude is rate limited: using a generic caption')
        return dict(FALLBACK)
    except anthropic.APIStatusError as error:
        print(f'  Claude API error {error.status_code}: using a generic caption')
        return dict(FALLBACK)
    except anthropic.APIConnectionError:
        print('  Could not reach Claude: using a generic caption')
        return dict(FALLBACK)
    if response.stop_reason != 'end_turn':
        print(f'  Claude stopped with {response.stop_reason}: using a generic caption')
        return dict(FALLBACK)
    try:
        data = json.loads(next(block.text for block in response.content if block.type == 'text'))
        alt, caption = ' '.join(data['alt'].split())[:200], ' '.join(data['caption'].split())[:120]
    except (StopIteration, ValueError, KeyError, AttributeError):
        print('  Unreadable caption reply: using a generic caption')
        return dict(FALLBACK)
    return {'alt': alt or FALLBACK['alt'], 'caption': caption or FALLBACK['caption']}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('incoming', type=Path, nargs='?', default=LOCAL_INBOX)
    parser.add_argument('--caption', '--hint', dest='hint', default='',
                        help="caption for these photos; with a Claude key it's a note for Claude instead")
    args = parser.parse_args()
    if not args.incoming.is_dir():
        raise SystemExit(f'No folder at {args.incoming}: put new photos there first')
    hint = hint_from(args.hint)
    THUMBS.mkdir(parents=True, exist_ok=True)
    friends = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else []
    known = {item['src'] for item in friends}
    sources = sorted((path for path in args.incoming.rglob('*') if path.is_file() and not path.name.startswith('.')),
                     key=lambda path: path.name.casefold())
    added, skipped = [], 0
    for number, source in enumerate(sources, 1):
        label = f'photo {number} of {len(sources)}'  # never log the original filename: the log is public
        if source.suffix.lower() not in PHOTOS:
            print(f'{label}: skipped, not a supported photo type ({source.suffix.lower() or "none"})')
            skipped += 1
            continue
        if source.stat().st_size > MAX_BYTES:
            print(f'{label}: skipped, larger than 50 MB')
            skipped += 1
            continue
        digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
        name = f'friend-{digest}.webp'
        entry = {'src': f'site-assets/friends/{name}', 'thumb': f'site-assets/friends/thumbs/{name}'}
        if entry['src'] in known:
            print(f'{label}: already in the album')
            continue
        try:
            with Image.open(source) as opened:
                image = to_srgb(ImageOps.exif_transpose(opened))
        except (OSError, Image.DecompressionBombError, ValueError):
            print(f'{label}: skipped, could not read the image')
            skipped += 1
            continue
        web_copy = save_webp(image, FOLDER / name, 1600, 80)
        save_webp(image, THUMBS / name, 600, 70)
        print(f'{label}: prepared {name}')
        entry.update(describe(web_copy, hint))
        entry['added'] = date.today().isoformat()
        added.append(entry)
        known.add(entry['src'])
    # Newest first, so new friends show at the top of the album.
    MANIFEST.write_text(json.dumps(added[::-1] + friends, indent=2, ensure_ascii=False) + '\n')
    subprocess.run([sys.executable, str(ROOT / 'scripts' / 'build_gallery.py')], check=True)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a') as out:
            out.write(f'Added {len(added)} friend photo(s); skipped {skipped}.\n\n')
            for item in added:
                out.write(f'- `{item["src"]}`: {item["caption"]}\n')
    print(f'Added {len(added)} friend photo(s); skipped {skipped}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
