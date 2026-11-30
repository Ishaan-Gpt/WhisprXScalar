# The knowledge library

## One item = one folder
```
library/<kind>/<slug>/
  item.json   manifest: id (= folder), kind, name, status, owner, provenance, summary, tags, styles, roles,
              needs, weight, files, uses, impl, data (kind-specific, validated)
  <files>     the media or code it needs
  card.md     optional: when to use, when never, why
```
- **Kinds** are listed in `packages/library/src/kinds.ts`. Adding a kind is one line.
- **Folders starting with `_`** hold shared source, not items (e.g. `caption/_impl`).

## Using it: filter → rank → tailor
`find()` filters hard on structure: kind, style, role, needs, sfx event and kit. It then ranks by:
- the authored weight
- how well the item fits the event
- the learned keep-rate (later)
- minus a penalty for recent use

Ties are broken by the seed, so results are reproducible. A model never reads the library. It sees at most the top
few items with their one-line summaries, which is why the library can grow without bloating any prompt.

## Why it scales
- **CI validates every item:** id equals folder, files exist, no byte-identical duplicates, `uses` resolve, data
  schemas hold.
- **Runtime reads one compiled index** (`pnpm lib:build` → `library/dist/index.json`, not committed).
- **Usage data adjusts ranking at selection time** and never rewrites an item. Authored taste and learned taste stay
  separate.

## Seeded on 2026-11-18 (library material only)
| Kind | Count | From |
|---|---|---|
| caption, caption-animation | 157, 49 | Captions Easy (source in `caption/_impl`) |
| sfx, sound-kit | 27, 2 | Style 1 pack + open CC0/MIT sounds, with their event grammar |
| font | 21 | OFL/Apache fonts |
| camera | 64 | camera moves (code in `packages/camera`) |
| grade | 1 | Natural Punch + LUT |
| music | 1 | Funkorama bed (CC BY, credit required) |
