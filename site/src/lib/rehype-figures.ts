import type { Root, Element } from 'hast';
import { visit } from 'unist-util-visit';

/**
 * An image alone in its paragraph (the docs' SVG diagrams) becomes a
 * figure that links to the image itself, so a diagram squeezed into the
 * text column can be opened at full size.
 */
export function rehypeFigures() {
  return (tree: Root): void => {
    visit(tree, 'element', (node, index, parent) => {
      if (node.tagName !== 'p' || !parent || index === undefined) return;
      const kids = node.children.filter((c) => !(c.type === 'text' && c.value.trim() === ''));
      const img = kids[0];
      if (kids.length !== 1 || img.type !== 'element' || img.tagName !== 'img') return;
      const figure: Element = {
        type: 'element',
        tagName: 'figure',
        properties: { className: ['diagram', 'picture'] },
        children: [
          {
            type: 'element',
            tagName: 'a',
            // The href is filled in by the page from the image's built
            // URL: here src is still the doc's relative path.
            properties: { className: ['zoom'], title: 'Open full size' },
            children: [img],
          },
        ],
      };
      parent.children[index] = figure;
    });
  };
}
