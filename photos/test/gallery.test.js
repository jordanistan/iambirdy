// Run with: npm test (from photos/). No network.
import test from 'node:test';
import assert from 'node:assert/strict';
import gallery, {parseRange} from '../gallery/src/index.js';

const HOST = 'https://birdy-gallery.example.workers.dev';
const VIDEO = 'birdy-0123456789abcdef.mp4';
const PHOTO = 'thumbs/birdy-0123456789abcdef.webp';
const objects = new Map([[VIDEO, '0123456789'], [PHOTO, 'photo'], ['originals/iambirdy.jpg', 'has GPS']]);
const env = {GALLERY: {
  head: async key => objects.has(key) ? {size: objects.get(key).length, httpEtag: '"e"'} : null,
  get: async (key, options) => {
    const {offset = 0, length} = options?.range || {};
    return {body: objects.get(key).slice(offset, length === undefined ? undefined : offset + length)};
  }
}};
const get = (path, init) => gallery.fetch(new Request(`${HOST}/${path}`, init), env);

test('serves only published web copies, read-only', async () => {
  const photo = await get(PHOTO);
  assert.equal(photo.status, 200);
  assert.equal(photo.headers.get('Content-Type'), 'image/webp');
  assert.equal(await photo.text(), 'photo');
  for (const path of ['originals/iambirdy.jpg', '', 'birdy-ffffffffffffffff.webp', 'thumbs/../originals/iambirdy.jpg', 'originals%2Fiambirdy.jpg'])
    assert.equal((await get(path)).status, 404, path);
  for (const method of ['PUT', 'POST', 'DELETE']) assert.equal((await get(PHOTO, {method})).status, 405);
});

test('supports byte ranges and revalidation for video', async () => {
  const part = await get(VIDEO, {headers: {Range: 'bytes=2-4'}});
  assert.equal(part.status, 206);
  assert.equal(part.headers.get('Content-Range'), 'bytes 2-4/10');
  assert.equal(await part.text(), '234');
  assert.equal(await (await get(VIDEO, {headers: {Range: 'bytes=-3'}})).text(), '789');
  assert.equal(await (await get(VIDEO, {headers: {Range: 'bytes=7-'}})).text(), '789');
  assert.equal((await get(VIDEO, {headers: {Range: 'bytes=10-'}})).status, 416);
  assert.equal((await get(VIDEO, {headers: {Range: 'bytes=0-1', 'If-Range': '"old"'}})).status, 200);
  assert.equal((await get(VIDEO, {headers: {'If-None-Match': '"e"'}})).status, 304);
  assert.equal((await get(VIDEO, {method: 'HEAD'})).headers.get('Content-Length'), '10');
  assert.deepEqual(parseRange('bytes=0-99', 10), {start: 0, end: 9, length: 10});
  assert.equal(parseRange('bytes=5-2', 10), null);
  assert.equal(parseRange('bytes=-0', 10), 'unsatisfiable');
});
