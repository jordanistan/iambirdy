# Adding photos to "Everyone Birdy has met"

Anyone who pets Birdy gets a picture with her, and the friends album on iambirdy.com shows them all.

## Manual way (for now, no tokens or AI)

Don't upload original photos to this repository on github.com. It is public, and phone photos carry GPS location and camera data that would stay in its history for good.

1. Put the new photos in `friends-incoming/` at the top of this repo. Git ignores that folder, so the originals never leave your computer. JPG, PNG, WebP and iPhone HEIC all work; other files are skipped.
2. Run:

   ```
   scripts/add_friends_local.sh "Met Sam at the farmers market"
   ```

   The caption is optional and applies to every photo in that batch. Leave it off to get "Another new friend for Birdy." The first run sets up `.venv-friends/` with hash-checked dependencies, which takes a minute or two.
3. For each photo, the script writes a 1600px web copy to `site-assets/friends/` and a thumbnail to `site-assets/friends/thumbs/`. Both are rebuilt from the pixels alone, so no location, camera or color-profile data survives, and both get opaque `friend-<hash>.webp` names. The script also adds an entry at the top of `birdy-friends.json` and rebuilds `index.html`.
4. Open `birdy-friends.json` and adjust any `caption` or `alt` text. Alt text is what screen readers announce, so describe what's in the photo. Then run `python3 scripts/build_gallery.py` again.
5. Commit `birdy-friends.json`, `index.html` and `site-assets/`, then push or open a pull request. CI runs the artifact check, which also rejects image metadata, and the site deploys on merge.
6. Empty `friends-incoming/`. Running again on the same photos is harmless; the script skips photos that are already in the album.

Only people with write access to this repo, which means you, can get photos onto the site.

## Removing a photo

Delete its entry from `birdy-friends.json`, delete its two `.webp` files, run `python3 scripts/build_gallery.py`, and commit.

## Later: automatic uploads with AI captions

The private inbox repo `jordanistan/birdy-friends-inbox` already exists, and its workflow is in `friends-inbox/`. When you're ready, the flow is: upload on github.com to the inbox's `incoming/` folder, Claude writes the captions, and a pull request appears here. It needs:

1. The GitHub CLI `workflow` scope (`gh auth refresh -h github.com -s workflow`), so the workflow can be pushed to the inbox.
2. The inbox secrets `IAMBIRDY_TOKEN` (a fine-grained token for only `jordanistan/iambirdy`, with Contents and Pull requests read/write) and `ANTHROPIC_API_KEY`.

See `friends-inbox/README.md`.
