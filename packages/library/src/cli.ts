/**
 * pnpm lib:check            validate every item (CI runs this; a PR cannot add a broken or duplicate item)
 * pnpm lib:build            compile library/dist/index.json and print counts
 * pnpm lib:find sfx --event key-word --kit style1
 * pnpm lib:find caption --text "glow script" --role hook
 * pnpm tsx packages/library/src/cli.ts measure     fill measured durations/peaks for sfx and music
 * pnpm tsx packages/library/src/cli.ts new <kind> <slug> "<summary>"   scaffold an item folder
 */
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { buildIndex, measureItems, openIndex } from './build';
import { KINDS, type Kind } from './kinds';
import { LIBRARY_ROOT, loadLibrary } from './load';
import { find } from './query';

const [cmd, ...a] = process.argv.slice(2);
const opt = (k: string) => { const i = a.indexOf(`--${k}`); return i >= 0 ? a[i + 1] : undefined; };

if (cmd === 'check') {
  const { items, problems } = loadLibrary();
  for (const p of problems) console.log(`✗ ${p.path}: ${p.msg}`);
  console.log(`${items.length} items, ${problems.length} problems`);
  process.exit(problems.length ? 1 : 0);
} else if (cmd === 'build') {
  const { index, problems } = buildIndex();
  console.log(`index ${index.version}: ${index.items.length} items`, index.counts);
  if (problems.length) { console.log(`${problems.length} problems (pnpm lib:check)`); process.exit(1); }
} else if (cmd === 'find') {
  const idx = openIndex(LIBRARY_ROOT, true);
  const kind = a[0] as Kind;
  const picks = find(idx.items, { kind, event: opt('event'), kit: opt('kit'), role: opt('role'), style: opt('style'), text: opt('text') }, { limit: +(opt('limit') ?? 8), seed: +(opt('seed') ?? 0) });
  for (const p of picks) console.log(`${p.score.toFixed(2)}  ${p.item.id}  — ${p.item.summary}\n      ${p.why.join(', ')}`);
  if (!picks.length) console.log('nothing fits');
} else if (cmd === 'measure') {
  console.log(`measured ${measureItems()} items`);
} else if (cmd === 'new') {
  const [kind, slug, summary] = a as [Kind, string, string];
  if (!(kind in KINDS) || !slug) { console.error(`usage: new <kind> <slug> "<summary>"\nkinds: ${Object.keys(KINDS).join(', ')}`); process.exit(1); }
  const dir = join(LIBRARY_ROOT, kind, slug);
  if (existsSync(dir)) { console.error(`${kind}/${slug} exists`); process.exit(1); }
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'item.json'), JSON.stringify({ id: `${kind}/${slug}`, kind, name: slug, status: 'authored', owner: process.env.EDITEASY_OWNER ?? 'ishaan', provenance: { source: 'hand' }, summary: summary ?? 'TODO one line: what it is and when to use it', tags: [], roles: [], weight: 0.5, files: [], data: {} }, null, 2) + '\n');
  writeFileSync(join(dir, 'card.md'), `# ${slug}\n\nWhen to use:\n\nWhen never:\n\nWhy it works:\n`);
  console.log(`created library/${kind}/${slug}`);
} else {
  console.log('commands: check | build | find <kind> [--event --kit --role --style --text] | measure | new <kind> <slug> "<summary>"');
}
