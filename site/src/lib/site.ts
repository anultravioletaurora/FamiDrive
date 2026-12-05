// Where the site is served. GitHub Pages serves a project site at
// https://<owner>.github.io/<repo>/, so the base is the repo's name. A
// custom domain sets SITE_URL and BASE_PATH=/ in the Pages workflow.
export const SITE = process.env.SITE_URL ?? 'https://anultravioletaurora.github.io';
export const BASE = process.env.BASE_PATH ?? '/FamiDrive';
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
