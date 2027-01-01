// Run with: npm test (from photos/). Uses Node's built-in test runner and Web Crypto; no network.
import test from 'node:test';
import assert from 'node:assert/strict';
import {accessEmail, resetAccessCache} from '../cam/src/access.js';
import cam, {safeJpeg} from '../cam/src/index.js';
import feed from '../public/src/index.js';

const TEAM = 'birdy.cloudflareaccess.com';
const AUD = 'aud-123';
const OWNER = 'owner@example.com';
const b64 = bytes => Buffer.from(bytes).toString('base64url');
const {publicKey, privateKey} = await crypto.subtle.generateKey(
  {name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256'}, true, ['sign', 'verify']);
const jwk = {...await crypto.subtle.exportKey('jwk', publicKey), kid: 'k1'};
const certs = async url => {
  assert.equal(url, `https://${TEAM}/cdn-cgi/access/certs`);
  return new Response(JSON.stringify({keys: [jwk]}));
};
async function token(claims = {}, key = privateKey) {
  const header = b64(JSON.stringify({alg: 'RS256', kid: 'k1'}));
  const payload = b64(JSON.stringify({aud: [AUD], iss: `https://${TEAM}`, email: OWNER, exp: Date.now() / 1000 + 600, ...claims}));
  const signature = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', key, new TextEncoder().encode(`${header}.${payload}`));
  return `${header}.${payload}.${b64(new Uint8Array(signature))}`;
}
const env = extra => ({ACCESS_TEAM_DOMAIN: TEAM, ACCESS_AUD: AUD, OWNER_EMAILS: `Other@example.com, ${OWNER}`, ...extra});
const signed = async (claims, init = {}, url = 'https://birdy-cam.example.workers.dev/api/photos') =>
  new Request(url, {...init, headers: {...init.headers, 'Cf-Access-Jwt-Assertion': await token(claims)}});

test('accepts only a valid owner token for this app', async () => {
  resetAccessCache();
  assert.equal(await accessEmail(await signed(), env(), certs), OWNER);
  assert.equal(await accessEmail(await signed({email: 'stranger@example.com'}), env(), certs), null);
  assert.equal(await accessEmail(await signed({aud: ['other-app']}), env(), certs), null);
  assert.equal(await accessEmail(await signed({iss: 'https://evil.cloudflareaccess.com'}), env(), certs), null);
  assert.equal(await accessEmail(await signed({exp: Date.now() / 1000 - 5}), env(), certs), null);
  assert.equal(await accessEmail(new Request('https://x/'), env(), certs), null);
  const other = await crypto.subtle.generateKey({name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048,
    publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256'}, true, ['sign']);
  const forged = new Request('https://x/', {headers: {'Cf-Access-Jwt-Assertion': await token({}, other.privateKey)}});
  assert.equal(await accessEmail(forged, env(), certs), null);
  const none = `${b64(JSON.stringify({alg: 'none', kid: 'k1'}))}.${b64(JSON.stringify({aud: [AUD], email: OWNER}))}.`;
  assert.equal(await accessEmail(new Request('https://x/', {headers: {'Cf-Access-Jwt-Assertion': none}}), env(), certs), null);
});

const jfif = [0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10, 0x4a, 0x46, 0x49, 0x46, 0, 1, 1, 0, 0, 1, 0, 1, 0, 0];
const scan = [0xff, 0xda, 0x00, 0x02, 1, 2, 3, 0xff, 0xd9];
test('rejects JPEGs that still carry EXIF/XMP/IPTC blocks', () => {
  assert.equal(safeJpeg(new Uint8Array([...jfif, ...scan])), true);
  const exif = [0xff, 0xe1, 0x00, 0x08, 0x45, 0x78, 0x69, 0x66, 0, 0];
  assert.equal(safeJpeg(new Uint8Array([0xff, 0xd8, ...exif, ...scan])), false);
  assert.equal(safeJpeg(new Uint8Array([...jfif, 0xff, 0xed, 0x00, 0x04, 0, 0, ...scan])), false);
  assert.equal(safeJpeg(new TextEncoder().encode('<svg onload=alert(1)>')), false);
});

// Minimal in-memory stand-ins for D1 and R2.
function fakes() {
  const rows = new Map();
  const objects = new Map();
  const DB = {prepare: sql => ({bind: (...args) => ({
    run: async () => {
      if (sql.startsWith('INSERT')) { const [id, caption, alt, width, height] = args; rows.set(id, {id, caption, alt, width, height, created_at: new Date().toISOString()}); return {meta: {changes: 1}}; }
      if (sql.startsWith('UPDATE')) { const [caption, alt, id] = args; if (!rows.has(id)) return {meta: {changes: 0}}; Object.assign(rows.get(id), {caption, alt}); return {meta: {changes: 1}}; }
      if (sql.startsWith('DELETE')) { rows.delete(args[0]); return {meta: {changes: 1}}; }
    },
    all: async () => ({results: [...rows.values()].reverse()})
  }), all: async () => ({results: [...rows.values()].reverse()})})};
  const PHOTOS = {
    put: async (key, value) => { objects.set(key, value); },
    get: async key => objects.has(key) ? {body: objects.get(key), httpEtag: '"e"'} : null,
    delete: async keys => keys.forEach(key => objects.delete(key))
  };
  return {DB, PHOTOS, rows, objects, ASSETS: {fetch: async () => new Response('<h1>app</h1>', {headers: {'Content-Type': 'text/html'}})}};
}

test('Birdy Cam: locked until set up, owner-only, and full add/edit/remove flow', async () => {
  resetAccessCache();
  const saved = globalThis.fetch;
  globalThis.fetch = certs;
  try {
    const store = fakes();
    assert.equal((await cam.fetch(await signed(), {...store})).status, 503); // no Access settings yet
    const e = {...env(), ...store};
    assert.equal((await cam.fetch(new Request('https://birdy-cam.example.workers.dev/'), e)).status, 403);
    assert.equal((await cam.fetch(await signed({email: 'stranger@example.com'}, {}, 'https://birdy-cam.example.workers.dev/'), e)).status, 403);
    const page = await cam.fetch(await signed({}, {}, 'https://birdy-cam.example.workers.dev/'), e);
    assert.equal(page.status, 200);
    assert.match(page.headers.get('Content-Security-Policy'), /frame-ancestors 'none'/);

    const form = () => {
      const body = new FormData();
      body.append('full', new File([new Uint8Array([...jfif, ...scan])], 'full.jpg', {type: 'image/jpeg'}));
      body.append('thumb', new File([new Uint8Array([...jfif, ...scan])], 'thumb.jpg', {type: 'image/jpeg'}));
      body.append('width', '1600'); body.append('height', '1200'); body.append('caption', '  Met Sam\nat the park ');
      return body;
    };
    const origin = {Origin: 'https://birdy-cam.example.workers.dev'};
    assert.equal((await cam.fetch(await signed({}, {method: 'POST', body: form(), headers: {Origin: 'https://evil.example'}}), e)).status, 403);
    const created = await cam.fetch(await signed({}, {method: 'POST', body: form(), headers: origin}), e);
    assert.equal(created.status, 201);
    const {id, caption, alt} = await created.json();
    assert.equal(caption, 'Met Sam at the park');
    assert.match(alt, /Birdy/);
    assert.ok(store.objects.has(`full/${id}.jpg`) && store.objects.has(`thumb/${id}.jpg`));

    const list = await (await feed.fetch(new Request('https://birdy-photos.example.workers.dev/friends', {headers: {Origin: 'https://iambirdy.com'}}), store)).json();
    assert.equal(list.photos[0].full, `https://birdy-photos.example.workers.dev/photos/${id}/full.jpg`);
    const picture = await feed.fetch(new Request(`https://birdy-photos.example.workers.dev/photos/${id}/thumb.jpg`), store);
    assert.equal(picture.headers.get('Content-Type'), 'image/jpeg');
    assert.equal((await feed.fetch(new Request('https://birdy-photos.example.workers.dev/photos/../x/full.jpg'), store)).status, 404);
    assert.equal((await feed.fetch(new Request('https://birdy-photos.example.workers.dev/friends', {method: 'POST'}), store)).status, 405);

    const edit = await cam.fetch(await signed({}, {method: 'PATCH', body: JSON.stringify({caption: 'Sam!', alt: 'Birdy and Sam'}), headers: origin},
      `https://birdy-cam.example.workers.dev/api/photos/${id}`), e);
    assert.deepEqual(await edit.json(), {id, caption: 'Sam!', alt: 'Birdy and Sam'});
    const gone = await cam.fetch(await signed({}, {method: 'DELETE', headers: origin}, `https://birdy-cam.example.workers.dev/api/photos/${id}`), e);
    assert.equal(gone.status, 200);
    assert.equal(store.rows.size, 0);
    assert.equal(store.objects.size, 0);
  } finally {
    globalThis.fetch = saved;
  }
});
