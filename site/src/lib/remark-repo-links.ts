import type { Root, PhrasingContent } from 'mdast';
import type { VFile } from 'vfile';
import { visit, SKIP } from 'unist-util-visit';
import { resolveRepoLink, ISSUE_RE, issueUrl } from './links';

/**
 * Rewrites the docs' repo-relative links for the site, links "#123" to
 * its issue the way GitHub does, and drops the page's own "# Title"
 * (the layout shows it).
 */
export function remarkRepoLinks() {
  return (tree: Root, file: VFile): void => {
    const from = file.path || file.history[0];

    const first = tree.children.findIndex((n) => n.type === 'heading' && n.depth === 1);
    if (first !== -1) tree.children.splice(first, 1);

    visit(tree, (node) => {
      if (node.type === 'link' || node.type === 'definition') {
        node.url = resolveRepoLink(node.url, from);
      }
    });

    visit(tree, 'text', (node, index, parent) => {
      if (!parent || index === undefined || parent.type === 'link') return;
      const value = node.value;
      const matches = [...value.matchAll(ISSUE_RE)];
      if (matches.length === 0) return;
      const out: PhrasingContent[] = [];
      let last = 0;
      for (const m of matches) {
        const start = (m.index ?? 0) + m[1].length;
        if (start > last) out.push({ type: 'text', value: value.slice(last, start) });
        out.push({ type: 'link', url: issueUrl(m[2]), children: [{ type: 'text', value: `#${m[2]}` }] });
        last = start + m[2].length + 1;
      }
      if (last < value.length) out.push({ type: 'text', value: value.slice(last) });
      // A text node's parent holds phrasing content, so the links fit there.
      (parent.children as PhrasingContent[]).splice(index, 1, ...out);
      return [SKIP, index + out.length];
    });
  };
}
