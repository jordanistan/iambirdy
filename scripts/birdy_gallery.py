"""Render the media deck at build time; no browser API or album credentials."""
from html import escape
import re

# Photo wall media lives in the Cloudflare R2 bucket birdy-gallery, served by photos/gallery.
HOST = 'https://birdy-gallery.birdy-scores.workers.dev'
ALBUM = 'https://photos.app.goo.gl/hmzCdVn8bEniivNn8'

THUMB = re.escape(HOST) + r'/thumbs/birdy-[a-f0-9]{16}\.webp'
BATCH = 30
# Tile shapes as width/height percentages; site.css has a matching .r<N> class for each. Inline styles are banned by the CSP.
SHAPES = (56, 67, 75, 80, 100, 125, 133, 150, 178, 200)


def shape(item):
    width, height = item.get('width'), item.get('height')
    if not all(type(side) is int and side > 0 for side in (width, height)):
        raise ValueError('Every gallery item needs its preview width and height')
    return min(SHAPES, key=lambda value: abs(value - 100 * width / height))


def wall_order(item):
    # Highlights first, then the rest of Birdy's own photos (captioned ones leading), then Instagram.
    return (not item.get('featured', False), item.get('collection', 'birdy') != 'birdy', not item.get('curated', False))


def render_gallery(media):
    if not media:
        raise ValueError('The gallery needs at least one real photo or video')
    tiles = []
    for item in sorted(media, key=wall_order):
        src = item['src']
        kind = item.get('type', 'image')
        if kind not in ('image', 'video'):
            raise ValueError('Gallery type must be image or video')
        extension = 'webp' if kind == 'image' else 'mp4'
        if not re.fullmatch(re.escape(HOST) + rf'/birdy-[a-f0-9]{{16}}\.{extension}', src):
            raise ValueError('Use a birdy-gallery media URL, not a temporary album URL')
        if not item.get('alt', '').strip():
            raise ValueError('Every gallery item needs accessible text')
        thumb = item.get('thumb', src if kind == 'image' else '')
        if thumb != src and not re.fullmatch(THUMB, thumb):
            raise ValueError('Gallery thumbnails must be birdy-gallery WebP previews')
        collection = item.get('collection', 'birdy')
        if collection not in ('birdy', 'instagram'):
            raise ValueError('Gallery collection must be Birdy or Instagram')
        if not isinstance(item.get('featured', False), bool):
            raise ValueError('Gallery featured must be a boolean')
        if not isinstance(item.get('curated', False), bool):
            raise ValueError('Gallery curated must be a boolean')
        src, thumb, alt, caption = map(escape, (src, thumb, item['alt'], item['caption']))
        badge = '<span class="grid-badge" aria-hidden="true">▶</span>' if kind == 'video' else ''
        # Show reviewed descriptions on the page, not only after the viewer opens.
        visible_caption = f'<p class="grid-caption">{caption}</p>' if item.get('curated', False) else ''
        tiles.append(f'<li class="grid-item r{shape(item)}"><a class="grid-thumb" href="{src}" data-type="{kind}" '
                     f'data-caption="{caption}" target="_blank" rel="noopener noreferrer">'
                     f'<img src="{thumb}" alt="{alt}" loading="lazy" decoding="async">{badge}</a>{visible_caption}</li>')
    return ('<section class="section" id="photos" aria-labelledby="photos-heading">'
            '<p class="kicker">BIRDY UNFILTERED / THE PHOTO ALBUM</p>'
            '<h2 id="photos-heading">The good, the goofy &amp; everything in between.</h2>'
            '<p class="micro" id="photo-wall-help">Bluebonnets, boat rides, blanket forts, birthday pizza and a ridiculous number of great faces. Open any photo to see it full screen, then flip through with arrows or a swipe.</p>'
            f'<ul class="photo-grid" data-gallery data-batch="{BATCH}" aria-describedby="photo-wall-help">' + ''.join(tiles) + '</ul>'
            '<div class="gallery-more" data-gallery-more hidden><p class="sr-only" data-gallery-status role="status" aria-live="polite"></p>'
            '<button class="button" type="button" data-gallery-next>Show more photos</button></div>'
            '<dialog class="lightbox" data-lightbox aria-labelledby="lightbox-caption">'
            '<div class="lightbox-bar"><p class="sr-only" data-lightbox-count></p>'
            '<a class="lightbox-open" data-lightbox-open href="#photos" target="_blank" rel="noopener noreferrer">Open original ↗</a>'
            '<button class="lightbox-close" type="button" data-lightbox-close aria-label="Close viewer">✕</button></div>'
            '<div class="lightbox-stage" data-lightbox-stage></div>'
            '<div class="lightbox-foot"><button class="button secondary" type="button" data-lightbox-prev aria-label="Previous photo">←</button>'
            '<p id="lightbox-caption" data-lightbox-caption></p>'
            '<button class="button secondary" type="button" data-lightbox-next aria-label="Next photo">→</button></div></dialog>'
            f'<div class="actions"><a class="button secondary" href="https://www.instagram.com/nerdy.dirty.birdy/" target="_blank" rel="noopener noreferrer">More on @nerdy.dirty.birdy ↗</a>'
            f'<a class="button secondary" href="{ALBUM}" target="_blank" rel="noopener noreferrer">Google Photos album ↗</a></div>'
            '</section>')
