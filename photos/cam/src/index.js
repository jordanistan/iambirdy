// Birdy Cam: the owner-only app and API for adding friend photos to iambirdy.com.
// Photos arrive already resized and re-encoded by the app, so they carry no GPS or camera data;
// the Worker checks that again before storing anything.
import {accessEmail} from './access.js';

const MAX_FULL = 4 * 1024 * 1024;
const MAX_THUMB = 600 * 1024;
const ID = /^[a-z0-9]{8,40}$/;

const security = {
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer',
  'X-Frame-Options': 'DENY',
  'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob: https://birdy-photos.birdy-scores.workers.dev; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
};
const json = (body, status = 200) => new Response(JSON.stringify(body), {
  status, headers: {...security, 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store'}
});
const clean = (value, max) => String(value ?? '').replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, max);
const defaultAlt = caption => caption
  ? `Birdy, a speckled brown and white dog, posing with a new friend. ${caption}`
  : 'Birdy, a speckled brown and white dog, posing for a photo with a new friend';

// A JPEG straight from a canvas has no EXIF (GPS), XMP or IPTC blocks. Refuse anything that does.
export function safeJpeg(bytes) {
  if (bytes.length < 4 || bytes[0] !== 0xff || bytes[1] !== 0xd8 || bytes[2] !== 0xff) return false;
  let offset = 2;
  while (offset + 4 <= bytes.length) {
    if (bytes[offset] !== 0xff) return false;
    const marker = bytes[offset + 1];
    if (marker === 0xda) return true; // start of image data: every metadata block comes before this
    const length = (bytes[offset + 2] << 8) | bytes[offset + 3];
    if (marker === 0xe1 || marker === 0xed) return false; // APP1 (EXIF, XMP) or APP13 (IPTC)
    offset += 2 + length;
  }
  return false;
}

async function upload(request, env) {
  if (Number(request.headers.get('Content-Length') || 0) > MAX_FULL + MAX_THUMB + 16384) return json({error: 'That photo is too large.'}, 413);
  let form;
  try { form = await request.formData(); } catch { return json({error: 'Could not read the upload.'}, 400); }
  const full = form.get('full');
  const thumb = form.get('thumb');
  if (!(full instanceof File) || !(thumb instanceof File)) return json({error: 'Both the photo and its preview are needed.'}, 400);
  if (full.size > MAX_FULL || thumb.size > MAX_THUMB) return json({error: 'That photo is too large.'}, 413);
  const width = Number(form.get('width'));
  const height = Number(form.get('height'));
  if (![width, height].every(n => Number.isInteger(n) && n > 0 && n <= 2400)) return json({error: 'Bad photo size.'}, 400);
  const fullBytes = new Uint8Array(await full.arrayBuffer());
  const thumbBytes = new Uint8Array(await thumb.arrayBuffer());
  if (!safeJpeg(fullBytes) || !safeJpeg(thumbBytes)) return json({error: 'The photo still had location or camera data, so it was not saved.'}, 400);
  const caption = clean(form.get('caption'), 120);
  const alt = clean(form.get('alt'), 200) || defaultAlt(caption);
  const id = Date.now().toString(36) + crypto.randomUUID().replace(/-/g, '').slice(0, 12);
  const meta = {httpMetadata: {contentType: 'image/jpeg'}};
  await env.PHOTOS.put(`full/${id}.jpg`, fullBytes, meta);
  await env.PHOTOS.put(`thumb/${id}.jpg`, thumbBytes, meta);
  await env.DB.prepare('INSERT INTO photos (id, caption, alt, width, height) VALUES (?, ?, ?, ?, ?)')
    .bind(id, caption, alt, width, height).run();
  return json({id, caption, alt}, 201);
}

export default {
  async fetch(request, env) {
    // Nothing, not even the app's own page, is served without a valid Access login for the owner.
    if (!env.ACCESS_TEAM_DOMAIN || !env.ACCESS_AUD || !env.OWNER_EMAILS) {
      return new Response('Birdy Cam is not set up yet.', {status: 503, headers: {...security, 'Content-Type': 'text/plain; charset=utf-8'}});
    }
    let email = null;
    try { email = await accessEmail(request, env); } catch { email = null; }
    if (!email) return new Response('Sign in with Cloudflare Access to use Birdy Cam.', {status: 403, headers: {...security, 'Content-Type': 'text/plain; charset=utf-8'}});

    const url = new URL(request.url);
    const path = url.pathname;
    if (path.startsWith('/api/')) {
      // Same-origin only: a page on another site can't make the owner's browser change photos.
      const origin = request.headers.get('Origin');
      if (request.method !== 'GET' && origin !== url.origin) return json({error: 'forbidden'}, 403);
      if (path === '/api/photos' && request.method === 'GET') {
        const {results} = await env.DB.prepare('SELECT id, caption, alt, width, height, created_at FROM photos ORDER BY created_at DESC, id DESC LIMIT 500').all();
        return json({photos: results, me: email});
      }
      if (path === '/api/photos' && request.method === 'POST') return upload(request, env);
      const match = path.match(/^\/api\/photos\/([^/]+)$/);
      if (match && ID.test(match[1])) {
        const id = match[1];
        if (request.method === 'PATCH') {
          let body;
          try { body = await request.json(); } catch { return json({error: 'bad json'}, 400); }
          const caption = clean(body.caption, 120);
          const alt = clean(body.alt, 200) || defaultAlt(caption);
          const {meta} = await env.DB.prepare('UPDATE photos SET caption = ?, alt = ? WHERE id = ?').bind(caption, alt, id).run();
          return meta.changes ? json({id, caption, alt}) : json({error: 'not found'}, 404);
        }
        if (request.method === 'DELETE') {
          await env.DB.prepare('DELETE FROM photos WHERE id = ?').bind(id).run();
          await env.PHOTOS.delete([`full/${id}.jpg`, `thumb/${id}.jpg`]);
          return json({deleted: id});
        }
      }
      return json({error: 'not found'}, 404);
    }
    const asset = await env.ASSETS.fetch(request);
    const headers = new Headers(asset.headers);
    for (const [name, value] of Object.entries(security)) headers.set(name, value);
    headers.set('Cache-Control', 'no-store');
    return new Response(asset.body, {status: asset.status, headers});
  }
};
