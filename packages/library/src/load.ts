/**
 * Loading and checking the library folder. Scales to 10,000+ items: it is one pass over item.json files, every
 * problem is reported with its path, and the compiled index (build.ts) is what runtime code reads.
 */
import { createHash } from 'node:crypto';
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import { Item, validateData } from './schema';
import { KIND_IDS } from './kinds';

export interface Problem { path: string; msg: string }
export interface Loaded { root: string; items: Item[]; problems: Problem[] }

export const LIBRARY_ROOT = resolve(import.meta.dirname, '../../../library');

export function loadLibrary(root = LIBRARY_ROOT): Loaded {
  const items: Item[] = [], problems: Problem[] = [];
  if (!existsSync(root)) return { root, items, problems: [{ path: root, msg: 'library folder missing' }] };
  const fileHash = new Map<string, string>();
  for (const kind of readdirSync(root)) {
    const kdir = join(root, kind);
    if (!statSync(kdir).isDirectory() || kind.startsWith('_') || kind === 'dist') continue;
    if (!(KIND_IDS as string[]).includes(kind)) { problems.push({ path: kind, msg: `unknown kind folder (add it to kinds.ts)` }); continue; }
    for (const slug of readdirSync(kdir)) {
      const dir = join(kdir, slug), mf = join(dir, 'item.json'), rel = relative(root, dir).replace(/\\/g, '/');
      if (!statSync(dir).isDirectory() || slug.startsWith('_')) continue;
      if (!existsSync(mf)) { problems.push({ path: rel, msg: 'no item.json' }); continue; }
      let raw: unknown;
      try { raw = JSON.parse(readFileSync(mf, 'utf8')); } catch (e) { problems.push({ path: rel, msg: `item.json is not JSON: ${(e as Error).message}` }); continue; }
      const r = Item.safeParse(raw);
      if (!r.success) { for (const i of r.error.issues) problems.push({ path: rel, msg: `${i.path.join('.')}: ${i.message}` }); continue; }
      const it = r.data;
      if (it.id !== rel) problems.push({ path: rel, msg: `id "${it.id}" must equal its folder "${rel}"` });
      if (it.kind !== kind) problems.push({ path: rel, msg: `kind "${it.kind}" is in folder "${kind}"` });
      for (const m of validateData(it)) problems.push({ path: rel, msg: m });
      for (const f of it.files) {
        const p = join(dir, f);
        if (!existsSync(p)) { problems.push({ path: rel, msg: `missing file ${f}` }); continue; }
        // the same media file in two items is a duplicate, not a variant: point at the first with "uses"
        const h = createHash('sha1').update(readFileSync(p)).digest('hex');
        const dupe = fileHash.get(h);
        if (dupe) problems.push({ path: rel, msg: `${f} is byte-identical to ${dupe}` });
        else fileHash.set(h, `${rel}/${f}`);
      }
      items.push(it);
    }
  }
  const ids = new Set(items.map(i => i.id));
  for (const it of items) for (const u of it.uses) if (!ids.has(u)) problems.push({ path: it.id, msg: `uses missing item "${u}"` });
  return { root, items, problems };
}

/** Absolute path of a file inside an item's folder. */
export function itemFile(root: string, id: string, file: string) { return join(root, id, file); }
