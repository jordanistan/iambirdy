// Public, read-only side of Birdy's friends album. Lists photos and serves them; it cannot change anything.
const ORIGINS = new Set(['https://iambirdy.com', 'https://www.iambirdy.com']);
const ID = /^[a-z0-9]{8,40}$/;
const LIMIT = 500;

const base = {
  'X-Content-Type-Options': 'nosniff',
  'Content-Security-Policy': "default-src 'none'; frame-ancestors 'none'",
  'Referrer-Policy': 'no-referrer'
};
const cors = origin => origin ? {'Access-Control-Allow-Origin': origin, 'Vary': 'Origin'} : {'Vary': 'Origin'};
const json = (body, status, origin, cache = 'no-store') => new Response(JSON.stringify(body), {
  status, headers: {...base, ...cors(origin), 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': cache}
});

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = request.headers.get('Origin');
    // DEV_ORIGIN is set only in a local, untracked .dev.vars file for testing.
    const allowed = origin && (ORIGINS.has(origin) || origin === env.DEV_ORIGIN) ? origin : null;
    if (request.method !== 'GET' && request.method !== 'HEAD') return json({error: 'method not allowed'}, 405, allowed);

    if (url.pathname === '/friends') {
      const {results} = await env.DB.prepare(
        'SELECT id, caption, alt, width, height, created_at FROM photos ORDER BY created_at DESC, id DESC LIMIT ?'
      ).bind(LIMIT).all();
      const photos = results.map(row => ({
        full: `${url.origin}/photos/${row.id}/full.jpg`,
        thumb: `${url.origin}/photos/${row.id}/thumb.jpg`,
        caption: row.caption, alt: row.alt, width: row.width, height: row.height, added: row.created_at
      }));
      // A short cache keeps the album fresh: a new photo shows up within about a minute.
      return json({photos}, 200, allowed, 'public, max-age=30');
    }

    const match = url.pathname.match(/^\/photos\/([^/]+)\/(full|thumb)\.jpg$/);
    if (match && ID.test(match[1])) {
      const object = await env.PHOTOS.get(`${match[2]}/${match[1]}.jpg`);
      if (!object) return json({error: 'not found'}, 404, allowed);
      return new Response(request.method === 'HEAD' ? null : object.body, {
        headers: {...base, 'Content-Type': 'image/jpeg', 'Cache-Control': 'public, max-age=31536000, immutable',
          'Cross-Origin-Resource-Policy': 'cross-origin', 'ETag': object.httpEtag}
      });
    }
    return json({error: 'not found'}, 404, allowed);
  }
};
