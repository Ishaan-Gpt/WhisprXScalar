# CLAUDE.md: Edit Easy

- A clean start. Nothing from metahack or Moovi comes in except library material (sfx, captions, fonts, camera, grades,
  music) and generic skills. Don't port engines, templates, reference analyses or editing rules from those repos.
- **The first template engine comes from Ishaan's first reference.** The engine, the skills and the components grow
  from that template. Don't build ahead of it.
- **Library first:** every reusable piece of taste becomes an item in `library/<kind>/<slug>/` (`pnpm lib:new`) with
  provenance, never a constant hidden in code. `pnpm lib:check` must pass.
- **Zero cost:** never add a paid API the product calls. Models are the user's own, or none.
- **Never commit** keys, clips, renders or reference media. Library media must be ours or openly licensed, with its
  licence in the item.
- Taste is Ishaan's: propose options, list the defaults, wait for his yes.
