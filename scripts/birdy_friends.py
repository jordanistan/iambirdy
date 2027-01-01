"""Render the "Friends Birdy has met" album at build time from birdy-friends.json.

Photos posted with Birdy Cam are not in the repo: the page loads them from FEED when it opens
and adds them ahead of these checked-in ones.
"""
from html import escape
import re

PHOTO = r'site-assets/friends/friend-[a-f0-9]{16}\.webp'
THUMB = r'site-assets/friends/thumbs/friend-[a-f0-9]{16}\.webp'
BATCH = 24
FEED = 'https://birdy-photos.birdy-scores.workers.dev/friends'


def render_friends(friends):
    tiles = []
    for item in friends:
        if not re.fullmatch(PHOTO, item.get('src', '')) or not re.fullmatch(THUMB, item.get('thumb', '')):
            raise ValueError('Friend photos must be generated, checked-in WebP copies')
        if not item.get('alt', '').strip() or not item.get('caption', '').strip():
            raise ValueError('Every friend photo needs alt text and a caption')
        src, thumb, alt, caption = map(escape, (item['src'], item['thumb'], item['alt'], item['caption']))
        tiles.append(f'<li class="grid-item" data-kind="image"><a class="grid-thumb" href="{src}" data-type="image" '
                     f'data-caption="{caption}" target="_blank" rel="noopener noreferrer">'
                     f'<img src="{thumb}" alt="{alt}" loading="lazy" decoding="async"></a></li>')
    count = len(friends)
    # The script swaps this line for the live count once the Birdy Cam photos load.
    summary = (f'{count} new {"friend" if count == 1 else "friends"} so far. Pick a photo to see it bigger.'
               if count else 'The first photos are on their way.')
    album = (f'<ul class="photo-grid friends-grid" data-gallery data-batch="{BATCH}" aria-describedby="friends-help">'
             + ''.join(tiles) + '</ul>'
             '<div class="gallery-more" data-gallery-more hidden><p class="micro" data-gallery-status role="status" aria-live="polite"></p>'
             '<button class="button" type="button" data-gallery-next>Show more</button>'
             '<button class="button secondary" type="button" data-gallery-all>Show everything</button></div>')
    return (f'<section class="section friends" id="friends" aria-labelledby="friends-heading" data-friends-feed="{FEED}">'
            '<p class="kicker">THE PET-A-BIRDY RULE / FRIENDS ALBUM</p>'
            '<h2 id="friends-heading">Everyone Birdy has met.</h2>'
            '<p class="lede">The rule: anyone who pets Birdy gets a picture with her. Here’s everyone she’s met.</p>'
            f'<p class="micro" id="friends-help">{summary}</p>'
            + album +
            '<p class="micro">Everyone here said yes to the photo. If you’re in one and want it taken down, '
            '<a href="https://www.instagram.com/nerdy.dirty.birdy/" target="_blank" rel="noopener noreferrer">send Birdy a message</a> '
            'and it will be removed.</p></section>')
