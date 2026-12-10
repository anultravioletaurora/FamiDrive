import type { Root, Html } from 'mdast';
import { visit } from 'unist-util-visit';

const escape = (s: string): string =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

/**
 * A ```mermaid block becomes a <pre class="mermaid"> holding its source,
 * which the docs page draws in the browser (see [...slug].astro). GitHub
 * draws the same block itself, so the Markdown stays the one copy.
 */
export function remarkMermaid() {
  return (tree: Root): void => {
    visit(tree, 'code', (node, index, parent) => {
      if (node.lang !== 'mermaid' || !parent || index === undefined) return;
      const html: Html = {
        type: 'html',
        value: `<figure class="diagram"><pre class="mermaid">${escape(node.value)}</pre></figure>`,
      };
      parent.children[index] = html;
    });
  };
}
