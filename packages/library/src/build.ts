/**
 * Compile the library into library/dist/index.json: every manifest, plus kind counts and a content hash.
 * Runtime code (templates, the agent tools, later the browser) reads this one file, never the folders.
 * Also: `measure` fills sfx/music measurements (duration, peak time) into item.json once, from the audio itself.
 */
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { LIBRARY_ROOT, loadLibrary } from './load';
import type { Item } from './schema';

export interface LibraryIndex { version: string; built: string; counts: Record<string, number>; items: Item[] }

export function buildIndex(root = LIBRARY_ROOT): { index: LibraryIndex; problems: ReturnType<typeof loadLibrary>['problems'] } {
  const { items, problems } = loadLibrary(root);
  const counts: Record<string, number> = {};
  for (const i of items) counts[i.kind] = (counts[i.kind] ?? 0) + 1;
  const sorted = [...items].sort((a, b) => a.id.localeCompare(b.id));
  const version = createHash('sha1').update(JSON.stringify(sorted)).digest('hex').slice(0, 12);
  const index = { version, built: new Date().toISOString(), counts, items: sorted };
  mkdirSync(join(root, 'dist'), { recursive: true });
  writeFileSync(join(root, 'dist', 'index.json'), JSON.stringify(index));
  return { index, problems };
}

/** The compiled index, building it first when it is missing or stale-by-choice. */
export function openIndex(root = LIBRARY_ROOT, rebuild = false): LibraryIndex {
  const f = join(root, 'dist', 'index.json');
  if (rebuild || !existsSync(f)) return buildIndex(root).index;
  return JSON.parse(readFileSync(f, 'utf8'));
}

/** Measure an audio file: duration and when its loudest moment happens (for align: "peak"). */
export function measureAudio(file: string): { durMs: number; peakMs: number; peakDb: number } {
  const sr = 8000;
  const pcm = execFileSync('ffmpeg', ['-v', 'error', '-nostdin', '-i', file, '-ac', '1', '-ar', String(sr), '-f', 'f32le', '-'], { maxBuffer: 1 << 28 });
  const s = new Float32Array(pcm.buffer, pcm.byteOffset, Math.floor(pcm.byteLength / 4));
  let peak = 0, at = 0;
  for (let i = 0; i < s.length; i++) { const v = Math.abs(s[i]); if (v > peak) { peak = v; at = i; } }
  return { durMs: Math.round((s.length / sr) * 1000), peakMs: Math.round((at / sr) * 1000), peakDb: +(20 * Math.log10(peak || 1e-9)).toFixed(1) };
}

export function measureItems(root = LIBRARY_ROOT): number {
  const { items } = loadLibrary(root);
  let n = 0;
  for (const it of items) {
    if ((it.kind !== 'sfx' && it.kind !== 'music') || (it.data as { measured?: unknown }).measured || !it.files[0]) continue;
    const f = join(root, it.id, 'item.json');
    const raw = JSON.parse(readFileSync(f, 'utf8'));
    raw.data.measured = measureAudio(join(root, it.id, it.files[0]));
    writeFileSync(f, JSON.stringify(raw, null, 2) + '\n');
    n++;
  }
  return n;
}
