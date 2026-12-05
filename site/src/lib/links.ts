import path from 'node:path';
import { REPO, href } from './site';

// The repo's root: the site lives in site/, one level down. Builds run
// from site/ (bun run build), so the working directory is the anchor.
export const REPO_ROOT = path.resolve(process.cwd(), '..');

/** The site's id for a file in docs/: "docs/Online-Play/PS3.md" -> "online-play/ps3". */
export function docId(relFromRepo: string): string {
  return relFromRepo
    .replace(/^docs\//, '')
    .replace(/\.md$/i, '')
    .toLowerCase();
}

/**
 * Where a link in the repo's Markdown should point on the site.
 *
 * The docs link to each other relatively (INSTALLATION.md#secrets) and to
 * code with ../ (../modules/famidrive/emulators.nix), the way GitHub
 * renders them. On the site a doc becomes /docs/<id>/, and anything that
 * isn't a doc goes to the file on GitHub.
 */
export function resolveRepoLink(url: string, fromFile?: string): string {
  if (!url || /^[a-z][a-z0-9+.-]*:/i.test(url) || url.startsWith('#') || url.startsWith('//')) {
    return url;
  }
  const [rawPath, hash] = url.split('#');
  const anchor = hash !== undefined ? '#' + hash : '';
  const fromDir = fromFile ? path.dirname(fromFile) : REPO_ROOT;
  const target = path.resolve(fromDir, decodeURI(rawPath));
  const rel = path.relative(REPO_ROOT, target).split(path.sep).join('/');
  if (rel.startsWith('..')) return url;
  if (/^docs\/.+\.md$/i.test(rel)) return href(`docs/${docId(rel)}/${anchor}`);
  if (rel === 'README.md') return `${REPO}#${hash ?? 'readme'}`;
  return `${REPO}/blob/main/${rel}${anchor}`;
}

/** "#77" in running text is an issue on GitHub, as GitHub itself links it. */
export const ISSUE_RE = /(^|[\s(])#(\d{1,5})\b/g;
export const issueUrl = (n: string): string => `${REPO}/issues/${n}`;
