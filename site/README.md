# FamiDrive's website

An [Astro](https://astro.build) site, served by GitHub Pages from
[the Site workflow](../.github/workflows/site.yml). It holds no copy of
the docs: every page is built from the repo's own Markdown.

- `/docs/<page>/`: each file in [`docs/`](../docs), with its links
  rewritten (a doc's link to another doc stays on the site; a link to
  code goes to GitHub).
- `/matrix/`: the README's "What's in the box" table, and the results in
  [COMPATIBILITY.md](../docs/COMPATIBILITY.md) (games, graphics cards) and
  [CONTROLLERS.md](../docs/CONTROLLERS.md) ("At a glance").
- `/options/`: [USAGE.md](../docs/USAGE.md), as a searchable table.

Diagrams: a doc's ` ```mermaid ` blocks become `<pre class="mermaid">`
([`src/lib/remark-mermaid.ts`](src/lib/remark-mermaid.ts)), which the docs
page draws in the browser in the site's colours, loading mermaid only
when there's one. An image alone in its paragraph (the SVGs in
`docs/images/`) becomes a figure that opens at full size
([`src/lib/rehype-figures.ts`](src/lib/rehype-figures.ts)).

The parsers are in [`src/lib/data.ts`](src/lib/data.ts). They read the
Markdown's own shape (a table under a heading, a `**Lane: ✅ Verdict.**`
line under a game), so a doc that changes shape fails the build rather
than quietly dropping rows.

```sh
cd site
bun install
bun run dev        # http://localhost:4321/
bun run check      # astro check: TypeScript, strict
bun run build      # into dist/
bun run test       # every page there, every internal link and #anchor lands
```

The look: matte grey and cherry red, with the fonts of Art Book Next,
the ES-DE theme FamiDrive ships (Mulish, and Changa One for headings).
Icons are [Material Design Icons](https://pictogrammers.com/library/mdi/)
from `@mdi/js`, drawn at build time.

The site is served at https://famidrive.dev/, set as the custom domain
in the repo's Settings → Pages, with DNS on Cloudflare pointing at
GitHub Pages (DNS only, not proxied, so GitHub can issue the
certificate). To serve it under a path instead, set `SITE_URL` and
`BASE_PATH` in the workflow.
