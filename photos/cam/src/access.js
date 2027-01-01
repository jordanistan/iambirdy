// Checks the Cloudflare Access login token (Cf-Access-Jwt-Assertion) with Web Crypto.
let certCache = {team: '', keys: [], until: 0};

const decode = part => {
  const text = atob(part.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(part.length / 4) * 4, '='));
  return Uint8Array.from(text, c => c.charCodeAt(0));
};
const parse = part => JSON.parse(new TextDecoder().decode(decode(part)));

async function keysFor(team, fetcher) {
  if (certCache.team === team && Date.now() < certCache.until) return certCache.keys;
  const response = await fetcher(`https://${team}/cdn-cgi/access/certs`);
  if (!response.ok) throw new Error('Could not load Access keys');
  const {keys} = await response.json();
  certCache = {team, keys, until: Date.now() + 10 * 60 * 1000};
  return keys;
}

// Returns the signed-in email when the token is valid for this app and owner, otherwise null.
export async function accessEmail(request, env, fetcher = fetch, now = Date.now()) {
  const token = request.headers.get('Cf-Access-Jwt-Assertion');
  const team = (env.ACCESS_TEAM_DOMAIN || '').trim().toLowerCase();
  const audience = (env.ACCESS_AUD || '').trim();
  const owners = (env.OWNER_EMAILS || '').split(',').map(email => email.trim().toLowerCase()).filter(Boolean);
  if (!token || !team || !audience || !owners.length) return null;
  const parts = token.split('.');
  if (parts.length !== 3) return null;
  let header, payload;
  try { header = parse(parts[0]); payload = parse(parts[1]); } catch { return null; }
  if (header.alg !== 'RS256') return null;
  const jwk = (await keysFor(team, fetcher)).find(key => key.kid === header.kid);
  if (!jwk) return null;
  const key = await crypto.subtle.importKey('jwk', jwk, {name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256'}, false, ['verify']);
  const valid = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, decode(parts[2]),
    new TextEncoder().encode(`${parts[0]}.${parts[1]}`));
  if (!valid) return null;
  const audiences = Array.isArray(payload.aud) ? payload.aud : [payload.aud];
  const seconds = now / 1000;
  if (!audiences.includes(audience) || payload.iss !== `https://${team}`) return null;
  if (typeof payload.exp !== 'number' || payload.exp < seconds || (payload.nbf && payload.nbf > seconds + 60)) return null;
  const email = String(payload.email || '').toLowerCase();
  return owners.includes(email) ? email : null;
}

export const resetAccessCache = () => { certCache = {team: '', keys: [], until: 0}; };
