# Edit Easy

AI video editing. Moovi is its face. Ishaan and Vignesh.

**Where we are:** a clean start. This repo holds only the **knowledge library** (the raw material of taste) and the
generic skills. No template engine exists yet. The first one comes from Ishaan's first reference, and the engine
grows from that template.

## The road
1. **Template engines.** Each one is a look, nailed, that even the cheapest model, or none, can run.
2. **Agentic editor.** After Effects absorbed: the user's own Claude, Codex or Gemini edits by prompt.
3. **Templates become styles.** The engine invents new components in a style at the same finesse.
4. **Fully custom tasteful edits.**

Throughout, the knowledge library keeps growing and is built so 10,000 items make it better, not heavier
(`docs/LIBRARY.md`).

## What's here
| Path | What |
|---|---|
| `library/` | The knowledge library: 157 captions, 49 caption animations, 27 sfx, 2 sound kits, 21 fonts, 64 camera moves, 1 grade, 1 music bed. Captions' source code is in `library/caption/_impl` |
| `packages/library` | Validates, compiles and searches the library (`pnpm lib:check`, `lib:find`, `lib:new`) |
| `packages/camera` | The camera moves as deterministic code (what `library/camera/*` points to) |
| `.claude/skills/` | Generic skills: ishaan-motion, ishaan-ui, author-english, video-replication |

```bash
pnpm install
pnpm ci                                          # typecheck + tests + library check
pnpm lib:find sfx --event key-word --kit style1
pnpm lib:find caption --text "glow script"
pnpm lib:new sfx my-whoosh "Short airy whoosh for a line wipe"
```
