// Public, read-only photo wall media. Serves only the web copies: originals/ in the same bucket
// carries GPS data and must never match PATH.
const PATH = /^\/((?:thumbs\/)?birdy-[a-f0-9]{16}\.webp|birdy-[a-f0-9]{16}\.mp4)$/;

const base = {
  'X-Content-Type-Options': 'nosniff',
  'Content-Security-Policy': "default-src 'none'; frame-ancestors 'none'",
  'Referrer-Policy': 'no-referrer'
};
const fail = (status, text, extra) => new Response(text, {status, headers: {...base, 'Cache-Control': 'no-store', ...extra}});

// One "bytes=" range; anything else is ignored, which means the whole file. Safari needs ranges to play video.
export function parseRange(header, size) {
  const match = /^bytes=(\d*)-(\d*)$/.exec(header || '');
  if (!match || (!match[1] && !match[2])) return null;
  const start = match[1] ? Number(match[1]) : Math.max(0, size - Number(match[2]));
  const end = match[1] && match[2] ? Math.min(Number(match[2]), size - 1) : size - 1;
  if (match[1] && match[2] && Number(match[2]) < start) return null;
  return start >= size ? 'unsatisfiable' : {start, end, length: end - start + 1};
}

export default {
  async fetch(request, env) {
    if (request.method !== 'GET' && request.method !== 'HEAD') return fail(405, 'method not allowed', {Allow: 'GET, HEAD'});
    const match = PATH.exec(new URL(request.url).pathname);
    if (!match) return fail(404, 'not found');
    const key = match[1];
    const info = await env.GALLERY.head(key);
    if (!info) return fail(404, 'not found');

    const headers = {...base,
      'Content-Type': key.endsWith('.mp4') ? 'video/mp4' : 'image/webp',
      'Cache-Control': 'public, max-age=31536000, immutable',
      'Cross-Origin-Resource-Policy': 'cross-origin',
      'Accept-Ranges': 'bytes', 'ETag': info.httpEtag};
    const known = (request.headers.get('If-None-Match') || '').split(',').map(tag => tag.trim().replace(/^W\//, ''));
    if (known.includes(info.httpEtag)) return new Response(null, {status: 304, headers});

    const ifRange = request.headers.get('If-Range');
    const range = request.method === 'GET' && (!ifRange || ifRange === info.httpEtag)
      ? parseRange(request.headers.get('Range'), info.size) : null;
    if (range === 'unsatisfiable') return fail(416, 'range not satisfiable', {'Content-Range': `bytes */${info.size}`});
    headers['Content-Length'] = String(range ? range.length : info.size);
    if (range) headers['Content-Range'] = `bytes ${range.start}-${range.end}/${info.size}`;
    if (request.method === 'HEAD') return new Response(null, {headers});

    const object = await env.GALLERY.get(key, range ? {range: {offset: range.start, length: range.length}} : undefined);
    if (!object) return fail(404, 'not found');
    return new Response(object.body, {status: range ? 206 : 200, headers});
  }
};
