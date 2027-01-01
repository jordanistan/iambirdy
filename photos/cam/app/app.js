// Birdy Cam: resize and re-encode each photo on the phone, so no GPS or camera data ever leaves it.
const PUBLIC = 'https://birdy-photos.birdy-scores.workers.dev';
const FULL = 1600;
const THUMB = 600;

const $ = selector => document.querySelector(selector);
const fileInput = $('[data-file]');
const preview = $('[data-preview]');
const previewImg = $('[data-preview-img]');
const caption = $('[data-caption]');
const alt = $('[data-alt]');
const uploadButton = $('[data-upload]');
const status = $('[data-status]');
const posted = $('[data-posted]');
const rowTemplate = $('[data-row]');
let picked = null;

const say = (text, error = false) => { status.textContent = text; status.classList.toggle('error', error); };

async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {credentials: 'same-origin', redirect: 'manual', ...options});
  } catch {
    throw new Error('No connection. Try again in a moment.');
  }
  // An expired Cloudflare Access login answers with a redirect to the sign-in page.
  if (response.type === 'opaqueredirect' || response.status === 403) throw new Error('Your login ran out. Reload the app to sign in again.');
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || `Something went wrong (${response.status}).`);
  return body;
}

// Decode with the photo's rotation applied, then draw the bare pixels onto a canvas.
async function decode(file) {
  if ('createImageBitmap' in window) {
    try { return await createImageBitmap(file, {imageOrientation: 'from-image'}); } catch { /* fall back below */ }
  }
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    return image;
  } finally {
    URL.revokeObjectURL(url);
  }
}

function encode(source, box, quality) {
  const width = source.width || source.naturalWidth;
  const height = source.height || source.naturalHeight;
  const scale = Math.min(1, box / Math.max(width, height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  const context = canvas.getContext('2d');
  context.fillStyle = '#fff';
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(source, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => canvas.toBlob(blob => blob
    ? resolve({blob, width: canvas.width, height: canvas.height})
    : reject(new Error('This phone could not convert the photo.')), 'image/jpeg', quality));
}

fileInput.addEventListener('change', async () => {
  const file = fileInput.files[0];
  picked = null;
  uploadButton.disabled = true;
  preview.hidden = true;
  if (!file) return;
  say('Getting the photo ready…');
  try {
    const source = await decode(file);
    const full = await encode(source, FULL, 0.85);
    const thumb = await encode(source, THUMB, 0.78);
    if (source.close) source.close();
    picked = {full, thumb};
    previewImg.src = URL.createObjectURL(full.blob);
    preview.hidden = false;
    uploadButton.disabled = false;
    say('Ready. Add a caption if you like, then post it.');
  } catch (error) {
    say(error.message || 'That file could not be opened as a photo.', true);
  }
});

uploadButton.addEventListener('click', async () => {
  if (!picked) return;
  uploadButton.disabled = true;
  say('Posting…');
  const form = new FormData();
  form.append('full', picked.full.blob, 'full.jpg');
  form.append('thumb', picked.thumb.blob, 'thumb.jpg');
  form.append('width', String(picked.full.width));
  form.append('height', String(picked.full.height));
  form.append('caption', caption.value);
  form.append('alt', alt.value);
  try {
    await api('/api/photos', {method: 'POST', body: form});
    say('Posted! It shows on iambirdy.com within a minute.');
    URL.revokeObjectURL(previewImg.src);
    picked = null;
    fileInput.value = '';
    caption.value = '';
    alt.value = '';
    preview.hidden = true;
    await load();
  } catch (error) {
    uploadButton.disabled = false;
    say(error.message, true);
  }
});

function row(photo) {
  const item = rowTemplate.content.firstElementChild.cloneNode(true);
  const thumb = item.querySelector('[data-thumb]');
  thumb.src = `${PUBLIC}/photos/${photo.id}/thumb.jpg`;
  thumb.alt = photo.alt;
  const editCaption = item.querySelector('[data-edit-caption]');
  const editAlt = item.querySelector('[data-edit-alt]');
  editCaption.value = photo.caption;
  editAlt.value = photo.alt;
  const save = item.querySelector('[data-save]');
  const remove = item.querySelector('[data-delete]');
  save.addEventListener('click', async () => {
    save.disabled = true;
    try {
      const updated = await api(`/api/photos/${photo.id}`, {method: 'PATCH', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({caption: editCaption.value, alt: editAlt.value})});
      editAlt.value = updated.alt;
      save.textContent = 'Saved';
      setTimeout(() => { save.textContent = 'Save'; }, 1500);
    } catch (error) {
      say(error.message, true);
    } finally {
      save.disabled = false;
    }
  });
  // Two taps to remove, so a stray tap can't take a photo down.
  let armed = false;
  remove.addEventListener('click', async () => {
    if (!armed) {
      armed = true;
      remove.textContent = 'Tap again to remove';
      setTimeout(() => { armed = false; remove.textContent = 'Remove'; }, 4000);
      return;
    }
    remove.disabled = true;
    try {
      await api(`/api/photos/${photo.id}`, {method: 'DELETE'});
      item.remove();
      $('[data-count]').textContent = `(${posted.children.length})`;
      say('Removed from the site.');
    } catch (error) {
      remove.disabled = false;
      say(error.message, true);
    }
  });
  return item;
}

async function load() {
  try {
    const {photos, me} = await api('/api/photos');
    $('[data-who]').textContent = me ? `Signed in as ${me}` : '';
    posted.replaceChildren(...photos.map(row));
    $('[data-count]').textContent = `(${photos.length})`;
  } catch (error) {
    say(error.message, true);
  }
}

load();
