import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';

// The docs are read straight from the repo's docs/ folder, so the site
// never holds a copy of them that could drift. Each file's id is its path
// in lower case: "installation", "online-play/ps3".
const docs = defineCollection({
  loader: glob({ pattern: '**/*.md', base: '../docs' }),
});

export const collections = { docs };
