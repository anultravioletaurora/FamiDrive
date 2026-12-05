// @ts-check
// Checks the built site in dist/: every page the site should have is
// there, every link inside the site lands on a page that exists, and
// every #anchor names an element on that page. Docs link to each other
// by heading, so a renamed heading in docs/ shows up here.
//
//   bun run build && bun run test
import fs from 'node:fs';
import path from 'node:path';

const DIST = path.resolve('dist');
const BASE = (process.env.BASE_PATH ?? '/FamiDrive').replace(/\/$/, '') + '/';

/** @param {string} dir @returns {string[]} */
function htmlFiles(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) return htmlFiles(p);
    return e.name.endsWith('.html') ? [p] : [];
  });
}

/** @type {Map<string, Set<string>>} */
const idsCache = new Map();
/** @param {string} file @returns {Set<string>} */
function idsOf(file) {
  let ids = idsCache.get(file);
  if (!ids) {
    const html = fs.readFileSync(file, 'utf8');
    ids = new Set([...html.matchAll(/\sid="([^"]+)"/g)].map((m) => decodeHtml(m[1])));
    idsCache.set(file, ids);
  }
  return ids;
}

/** @param {string} s */
function decodeHtml(s) {
  return s
    .replace(/&amp;/g, '&')
    .replace(/&quot;/g, '"')
    .replace(/&#39;|&#x27;/g, "'")
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>');
}

/** The file a site path is served from, or null. @param {string} urlPath */
function fileFor(urlPath) {
  const rel = decodeURIComponent(urlPath.slice(BASE.length));
  const candidates = [path.join(DIST, rel), path.join(DIST, rel, 'index.html')];
  return candidates.find((c) => fs.existsSync(c) && fs.statSync(c).isFile()) ?? null;
}

if (!fs.existsSync(DIST)) {
  console.error('dist/ is missing: run `bun run build` first.');
  process.exit(1);
}

/** @type {string[]} */
const problems = [];

// Every doc in the repo's docs/ folder has a page.
const docsDir = path.resolve('..', 'docs');
/** @param {string} dir @returns {string[]} */
const mdFiles = (dir) =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(dir, e.name);
    return e.isDirectory() ? mdFiles(p) : e.name.endsWith('.md') ? [p] : [];
  });
for (const md of mdFiles(docsDir)) {
  const id = path.relative(docsDir, md).replace(/\.md$/, '').split(path.sep).join('/').toLowerCase();
  if (!fileFor(`${BASE}docs/${id}/`)) problems.push(`docs/${path.relative(docsDir, md)} has no page at docs/${id}/`);
}
for (const page of ['', 'matrix/', 'options/', 'docs/', 'favicon.svg', 'logo.svg']) {
  if (!fileFor(BASE + page)) problems.push(`missing ${BASE}${page}`);
}

let links = 0;
for (const file of htmlFiles(DIST)) {
  const page = '/' + path.relative(DIST, file).split(path.sep).join('/');
  const html = fs.readFileSync(file, 'utf8');
  for (const m of html.matchAll(/\s(?:href|src)="([^"]+)"/g)) {
    const url = decodeHtml(m[1]);
    if (/^[a-z]+:|^\/\//i.test(url)) continue;
    links++;
    const [p, hash] = url.split('#');
    let target = file;
    if (p !== '') {
      if (!p.startsWith(BASE)) {
        problems.push(`${page}: ${url} is outside the site's base (${BASE})`);
        continue;
      }
      const f = fileFor(p);
      if (!f) {
        problems.push(`${page}: ${url} goes nowhere`);
        continue;
      }
      target = f;
    }
    if (hash && target.endsWith('.html') && !idsOf(target).has(decodeURIComponent(hash))) {
      problems.push(`${page}: ${url} has no #${hash} on its page`);
    }
  }
}

if (problems.length) {
  console.error(`${problems.length} problem(s) in the built site:\n`);
  for (const p of problems) console.error(`  - ${p}`);
  process.exit(1);
}
console.log(`Site OK: ${htmlFiles(DIST).length} pages, ${links} internal links checked.`);
