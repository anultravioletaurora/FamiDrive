// Everything the matrices show is read from the repo's own Markdown at
// build time: the README's "What's in the box" table, USAGE.md (which is
// generated from the option declarations), CONTROLLERS.md's "At a glance"
// and COMPATIBILITY.md's games. Change those files and the site follows.
import fs from 'node:fs';
import path from 'node:path';
import { Marked } from 'marked';
import GithubSlugger from 'github-slugger';
import { REPO_ROOT, resolveRepoLink, ISSUE_RE, issueUrl } from './links';
import { href } from './site';
import {
  mdiDownload, mdiSitemap, mdiTuneVariant, mdiCheckDecagram, mdiGamepadVariant, mdiPuzzle,
  mdiAccessPointNetwork, mdiScaleBalance, mdiBookOpenVariant, mdiBookAlphabet,
} from '@mdi/js';

const read = (rel: string): string => fs.readFileSync(path.join(REPO_ROOT, rel), 'utf8');

function markedFor(fromRel: string): Marked {
  const from = path.join(REPO_ROOT, fromRel);
  return new Marked({
    gfm: true,
    walkTokens(token) {
      if (token.type === 'link') token.href = resolveRepoLink(token.href, from);
    },
  });
}

function linkIssues(md: string): string {
  return md.replace(ISSUE_RE, (_m, pre: string, n: string) => `${pre}[#${n}](${issueUrl(n)})`);
}

export function inline(md: string, fromRel = 'README.md'): string {
  return markedFor(fromRel).parseInline(linkIssues(md)) as string;
}

export function block(md: string, fromRel = 'README.md'): string {
  return markedFor(fromRel).parse(linkIssues(md)) as string;
}

/** A parser that finds nothing means the doc changed shape: fail the build. */
function nonEmpty<T>(items: T[], what: string): T[] {
  if (items.length === 0) throw new Error(`Found no ${what}: did the Markdown it's read from change shape?`);
  return items;
}

// ---------------------------------------------------------------------------
// Markdown tables

/** Splits a table row on its pipes, leaving pipes inside `code` alone. */
function splitRow(line: string): string[] {
  const cells: string[] = [];
  let cur = '';
  let inCode = false;
  const s = line.trim().replace(/^\|/, '').replace(/\|$/, '');
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (c === '\\' && s[i + 1] === '|') {
      cur += '|';
      i++;
    } else if (c === '`') {
      inCode = !inCode;
      cur += c;
    } else if (c === '|' && !inCode) {
      cells.push(cur.trim());
      cur = '';
    } else {
      cur += c;
    }
  }
  cells.push(cur.trim());
  return cells;
}

export interface Table {
  head: string[];
  rows: string[][];
}

/** The first table after a heading line (e.g. "## At a glance"). */
export function tableAfter(md: string, heading: string): Table {
  const lines = md.split('\n');
  let i = lines.findIndex((l) => l.trim() === heading);
  if (i === -1) throw new Error(`No heading "${heading}"`);
  while (i < lines.length && !lines[i].trim().startsWith('|')) i++;
  const head = splitRow(lines[i]);
  const rows: string[][] = [];
  for (i += 2; i < lines.length && lines[i].trim().startsWith('|'); i++) rows.push(splitRow(lines[i]));
  return { head, rows };
}

// ---------------------------------------------------------------------------
// Status marks, as every results page defines them

export type Status = 'ok' | 'catch' | 'no' | 'untested' | 'na';
export const STATUS_LABEL: Record<Status, string> = {
  ok: 'Works',
  catch: 'Works, with a catch',
  no: "Doesn't work",
  untested: 'Untested',
  na: "Doesn't apply",
};
const MARKS: [string, Status][] = [
  ['✅', 'ok'],
  ['🟡', 'catch'],
  ['❌', 'no'],
  ['❔', 'untested'],
];

export function statusOf(text: string): Status | null {
  const t = text.trim();
  for (const [mark, st] of MARKS) if (t.includes(mark)) return st;
  if (t === '—' || t === '-') return 'na';
  return null;
}

/** A cell's HTML with its status mark drawn as a chip. */
export function statusCell(md: string, fromRel: string): string {
  const st = statusOf(md);
  if (!st) return inline(md, fromRel);
  const rest = md
    .replace(/✅|🟡|❌|❔/u, '')
    .replace(/^\s*—\s*$/, '')
    .trim();
  const chip = `<span class="st st-${st}" title="${STATUS_LABEL[st]}"><span class="sr">${STATUS_LABEL[st]}</span></span>`;
  return rest ? `${chip} <span class="st-note">${inline(rest, fromRel)}</span>` : chip;
}

// ---------------------------------------------------------------------------
// Systems: the README's "What's in the box"

export type Kind = 'retroarch' | 'standalone' | 'pc' | 'app';
export interface SystemRow {
  name: string;
  playsWith: string;
  nixpkgs: string;
  saveSync: string;
  synced: boolean;
  source: string;
  kind: Kind;
}

const PC_ROWS = /^(Steam|GOG|Epic|Minecraft)/;

export function systems(): SystemRow[] {
  const t = tableAfter(read('README.md'), "## What's in the box");
  if (t.head.length !== 5) throw new Error(`README's "What's in the box" has ${t.head.length} columns, not 5`);
  return nonEmpty(t.rows, 'systems in the README').map(([name, plays, nix, sync, source]) => {
    let kind: Kind = 'standalone';
    if (/RetroArch/.test(plays)) kind = 'retroarch';
    else if (PC_ROWS.test(name)) kind = 'pc';
    else if (!/emu|Dolphin|Cemu|Eden|PCSX2|RPCS3|PPSSPP|Xenia|Azahar/i.test(plays)) kind = 'app';
    return {
      name: inline(name),
      playsWith: inline(plays),
      nixpkgs: inline(nix),
      saveSync: sync === '—' ? '' : inline(sync),
      synced: sync.trim() !== '—' && sync.trim() !== '',
      source: inline(source),
      kind,
    };
  });
}

// ---------------------------------------------------------------------------
// Options: USAGE.md

export interface Option {
  name: string;
  id: string;
  description: string;
  type: string;
  default: string;
  example: string;
  perPlayer: boolean;
  required: boolean;
}
export interface OptionGroup {
  title: string;
  id: string;
  intro: string;
  options: Option[];
}

export function options(): OptionGroup[] {
  const md = read('docs/USAGE.md').replace(/<!--[\s\S]*?-->/g, '');
  const slugger = new GithubSlugger();
  const groups: OptionGroup[] = [];
  // "## Group" sections, each with "### `option`" entries.
  const sections = md.split(/^## /m).slice(1);
  for (const section of sections) {
    const [titleLine, ...rest] = section.split('\n');
    const title = titleLine.trim();
    const groupId = slugger.slug(title);
    if (title === 'Contents') continue;
    const body = rest.join('\n');
    const [intro, ...opts] = body.split(/^### /m);
    const group: OptionGroup = { title, id: groupId, intro: block(intro.trim(), 'docs/USAGE.md'), options: [] };
    for (const o of opts) {
      const [nameLine, ...lines] = o.split('\n');
      const name = nameLine.trim().replace(/^`|`$/g, '');
      const text = lines.join('\n');
      const field = (label: string): string => {
        const m = text.match(new RegExp(`^- \\*\\*${label}:\\*\\* ?(.*(?:\\n(?!- \\*\\*)(?:  .*|[ \t]*))*)`, 'm'));
        return m ? m[1].trim() : '';
      };
      const descEnd = text.search(/^- \*\*Type:\*\*/m);
      const description = (descEnd === -1 ? text : text.slice(0, descEnd)).trim();
      const def = field('Default');
      const ex = field('Example');
      const dedent = (s: string) => s.replace(/^ {2}/gm, '');
      group.options.push({
        name,
        id: slugger.slug(name),
        description: block(description, 'docs/USAGE.md'),
        type: field('Type'),
        default: def ? block(dedent(def), 'docs/USAGE.md') : '',
        example: ex ? block(dedent(ex), 'docs/USAGE.md') : '',
        perPlayer: name.includes('.players.<name>.'),
        // USAGE.md writes "none; required when used" for an option with no default.
        required: !def || /^none\b/.test(def),
      });
    }
    for (const o of group.options) {
      if (!o.type) throw new Error(`USAGE.md: ${o.name} has no "- **Type:**" line`);
    }
    groups.push(group);
  }
  return nonEmpty(groups, 'option groups in USAGE.md');
}

// ---------------------------------------------------------------------------
// Controllers: CONTROLLERS.md's "At a glance"

export interface ControllerMatrix {
  head: string[];
  rows: { name: string; connection: string; cells: string[]; statuses: (Status | null)[] }[];
}

export function controllers(): ControllerMatrix {
  const md = read('docs/CONTROLLERS.md');
  const t = tableAfter(md, '## At a glance');
  return {
    head: t.head,
    rows: nonEmpty(t.rows, 'controllers in CONTROLLERS.md').map(([name, conn, ...cells]) => ({
      name: inline(name.replace(/\]\(#/, `](${href('docs/controllers/')}#`), 'docs/CONTROLLERS.md'),
      connection: inline(conn, 'docs/CONTROLLERS.md'),
      cells: cells.map((c) => statusCell(c, 'docs/CONTROLLERS.md')),
      statuses: cells.map(statusOf),
    })),
  };
}

// ---------------------------------------------------------------------------
// Games: COMPATIBILITY.md

export interface GameResult {
  game: string;
  anchor: string;
  platform: string;
  detail: string;
  status: Status;
  verdict: string;
}

export function games(): GameResult[] {
  const md = read('docs/COMPATIBILITY.md');
  const start = md.indexOf('\n## Games');
  const end = md.indexOf('\n## ', start + 5);
  const section = md.slice(start, end === -1 ? undefined : end);
  const slugger = new GithubSlugger();
  // Headings before "## Games" use up slugs too, so count them first.
  for (const m of md.slice(0, start).matchAll(/^#{1,6} (.+)$/gm)) slugger.slug(m[1]);
  slugger.slug('Games');
  const out: GameResult[] = [];
  for (const chunk of section.split(/^### /m).slice(1)) {
    const [titleLine, ...lines] = chunk.split('\n');
    const game = titleLine.trim();
    const anchor = slugger.slug(game);
    // Each result is a paragraph that opens with "**Lane: ✅ Verdict.**".
    const paras = lines.join('\n').split(/\n\s*\n/).map((p) => p.replace(/\s*\n\s*/g, ' ').trim());
    for (const p of paras) {
      const m = p.match(/^\*\*(.+?): (✅|🟡|❌|❔)\s*(.*?)\*\*/u);
      if (!m) continue;
      const [lane, mark, verdict] = [m[1], m[2], m[3]];
      const [platform, ...detail] = lane.split(', ');
      out.push({
        game,
        anchor,
        platform: platform.replace(/ through .*/, ''),
        detail: inline(detail.join(', '), 'docs/COMPATIBILITY.md'),
        status: statusOf(mark) ?? 'untested',
        verdict: inline(verdict.replace(/\.$/, ''), 'docs/COMPATIBILITY.md'),
      });
    }
  }
  return nonEmpty(out, 'game results in COMPATIBILITY.md');
}

export function graphicsCards(): Table & { cells: string[][] } {
  const t = tableAfter(read('docs/COMPATIBILITY.md'), '## Graphics cards');
  return {
    ...t,
    cells: t.rows.map((r) =>
      r.map((c, i) =>
        i === r.length - 1
          ? statusCell(c.replace(/\(#test-consoles\)/g, `(${href('docs/compatibility/')}#test-consoles)`), 'docs/COMPATIBILITY.md')
          : inline(c, 'docs/COMPATIBILITY.md'),
      ),
    ),
  };
}

// ---------------------------------------------------------------------------
// The docs, in the order the README lists them

export const DOC_ORDER = [
  'installation',
  'architecture',
  'usage',
  'compatibility',
  'controllers',
  'modding',
  'online-play/ps3',
  'comparison',
  'glossary',
];

export const DOC_BLURB: Record<string, string> = {
  installation: 'A fresh NixOS install or moving an existing one over, secrets, and updating.',
  architecture: 'What the flake, the module and each package do, from boot to a game on the TV.',
  usage: 'Every famidrive.* option a console can set.',
  compatibility: 'Game-by-game results from real consoles.',
  controllers: "Each pad's results and notes.",
  modding: 'Nexus Mods collections, Thunderstore, and texture packs and mods for emulators.',
  'online-play/ps3': 'RPCN accounts, disc keys, and how a PS3 game gets online.',
  comparison: 'FamiDrive next to the other ways to put a PC under a TV, and when to pick one of those.',
  glossary: 'The words the docs, options and code use, and what each one means here.',
};

export const DOC_ICON: Record<string, string> = {
  installation: mdiDownload,
  architecture: mdiSitemap,
  usage: mdiTuneVariant,
  compatibility: mdiCheckDecagram,
  controllers: mdiGamepadVariant,
  modding: mdiPuzzle,
  'online-play/ps3': mdiAccessPointNetwork,
  comparison: mdiScaleBalance,
  glossary: mdiBookAlphabet,
  default: mdiBookOpenVariant,
};

export function docTitle(body: string | undefined, id: string): string {
  const m = body?.match(/^# (.+)$/m);
  return m ? m[1].trim() : id;
}
