import { describe, expect, it } from 'vitest';
import { find, loadLibrary } from './index';

const { items, problems } = loadLibrary();

describe('knowledge library', () => {
  it('has no problems (ids = folders, files exist, no duplicates, data valid)', () => {
    expect(problems).toEqual([]);
    expect(items.length).toBeGreaterThan(100);
  });
  it('finds a sound for an event in the Style 1 kit', () => {
    const p = find(items, { kind: 'sfx', event: 'key-word', kit: 'style1' });
    expect(p.length).toBeGreaterThan(0);
    expect(p[0].item.data.kits).toContain('style1');
  });
  it('recency pushes a just-used item down, seed keeps ties reproducible', () => {
    const a = find(items, { kind: 'sfx', event: 'pop' }, { seed: 1, limit: 3 });
    const b = find(items, { kind: 'sfx', event: 'pop' }, { seed: 1, limit: 3 });
    expect(a.map(x => x.item.id)).toEqual(b.map(x => x.item.id));
    if (a.length > 1) {
      const c = find(items, { kind: 'sfx', event: 'pop' }, { seed: 1, limit: 3, recent: [a[0].item.id] });
      expect(c[0].item.id).not.toBe(a[0].item.id);
    }
  });
  it('drops items whose needs the moment cannot meet', () => {
    const p = find(items, { kind: 'caption', has: { words: 99 } }, { limit: 50 });
    expect(p.every(x => !x.item.needs.maxWords || x.item.needs.maxWords >= 99)).toBe(true);
  });
});
