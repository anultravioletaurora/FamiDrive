import type { Root, Element } from 'hast';
import { visit } from 'unist-util-visit';

/** Wide tables scroll sideways in their own box instead of the page. */
export function rehypeTables() {
  return (tree: Root): void => {
    visit(tree, 'element', (node, index, parent) => {
      if (node.tagName !== 'table' || !parent || index === undefined) return;
      const cls = parent.type === 'element' ? parent.properties.className : undefined;
      if (Array.isArray(cls) && cls.includes('table-wrap')) return;
      const wrap: Element = {
        type: 'element',
        tagName: 'div',
        properties: { className: ['table-wrap'], tabIndex: 0 },
        children: [node],
      };
      parent.children[index] = wrap;
    });
  };
}
