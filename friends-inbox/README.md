# Birdy's friends inbox (private)

Upload photos of Birdy's new friends here. Only people with access to this private repository can upload, and no one else can see what's in it.

## Adding photos

1. On github.com (a phone browser works), open this repository, then open the `incoming` folder.
2. Tap **Add file**, then **Upload files**, and pick one or more photos. JPG, PNG, WebP and iPhone HEIC all work.
3. In the commit message box, you can write a note for the captions, such as `Met Sam and Priya at the farmers market`. The note applies to every photo in that upload. Leave the default text if you have nothing to add. Claude uses a name only if your note gives one.
4. Tap **Commit changes**.

Within a few minutes, the **Add friends to Birdy's album** workflow:

- makes a 1600px web copy and a thumbnail of each photo, with location, camera and color-profile data removed and an opaque file name;
- has Claude write alt text and a short caption for each one (a generic caption is used if that fails);
- opens or updates one pull request in `jordanistan/iambirdy` named **Add new friends to Birdy's album**, which lists each new caption;
- removes the originals from `incoming/`. They stay in this private repo's history, never in the public one.

Review the pull request, fix any caption in `birdy-friends.json` if needed, and merge it. The site deploys by itself.

To take a photo down, delete its entry from `birdy-friends.json` in iambirdy, along with its two files in `site-assets/friends/` and `site-assets/friends/thumbs/`.

## One-time setup

Repository secrets (**Settings → Secrets and variables → Actions**):

- `IAMBIRDY_TOKEN`: a fine-grained personal access token with access to **only** `jordanistan/iambirdy`. It needs Contents read and write, and Pull requests read and write.
- `ANTHROPIC_API_KEY`: a Claude API key from the Claude Console. Each caption request sends the 1600px web copy (not the original) to Anthropic.

The workflow's own source is kept in `jordanistan/iambirdy` under `friends-inbox/`.
