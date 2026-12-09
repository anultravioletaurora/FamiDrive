// Where the site is served: its own domain, at the root. GitHub Pages
// redirects the old https://anultravioletaurora.github.io/FamiDrive/
// links here. SITE_URL and BASE_PATH override these, for serving it
// under a path instead.
export const SITE = process.env.SITE_URL ?? 'https://famidrive.dev';
export const BASE = process.env.BASE_PATH ?? '/';
export const REPO = 'https://github.com/anultravioletaurora/FamiDrive';

/** A path inside the site, with the base in front and a trailing slash. */
export function href(path = ''): string {
  const base = BASE.endsWith('/') ? BASE : BASE + '/';
  const clean = path.replace(/^\/+/, '');
  if (clean === '' || clean.startsWith('#')) return base + clean;
  const [p, hash] = clean.split('#');
  const withSlash = p.endsWith('/') || /\.[a-z0-9]+$/i.test(p) ? p : p + '/';
  return base + withSlash + (hash !== undefined ? '#' + hash : '');
}
