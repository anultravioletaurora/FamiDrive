import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';
import { unified } from '@astrojs/markdown-remark';
import { remarkRepoLinks } from './src/lib/remark-repo-links';
import { rehypeTables } from './src/lib/rehype-tables';
import { remarkMermaid } from './src/lib/remark-mermaid';
import { rehypeFigures } from './src/lib/rehype-figures';
import { SITE, BASE } from './src/lib/site';

export default defineConfig({
  site: SITE,
  base: BASE,
  trailingSlash: 'always',
  // Astro's HTML compression drops the space where a line of text wraps
  // onto an inline element ("in<a>Compatibility"); the pages are small.
  compressHTML: false,
  integrations: [sitemap()],
  markdown: {
    // remark, so the docs render the way GitHub renders them (GFM, no
    // smart quotes), with the repo's relative links rewritten for the site.
    processor: unified({
      remarkPlugins: [remarkRepoLinks, remarkMermaid],
      rehypePlugins: [rehypeTables, rehypeFigures],
      smartypants: false,
    }),
    shikiConfig: { theme: 'github-dark-dimmed', wrap: false },
  },
});
