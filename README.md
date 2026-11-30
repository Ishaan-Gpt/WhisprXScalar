# Edits Easy

Talk to your video. Say what you want ("remove the ums, cut the pauses, make it a vertical Short with bold captions") and the app builds the edit.

## The problem
For many Indian creators, coaches and small shops, video brings in customers, but editing it by hand takes hours: cutting every pause and filler, adding captions, resizing for Shorts and Reels. Most editors are built for people who already know timelines. Many of these creators also speak in two languages in one video.

## Who it is for
Indian creators, coaches and small brands who make short talking videos and are not editors.

## What works today
Open the app on port 3000 and you get a working transcript editor driven by commands:
- Paste a transcript (use `...` for pauses). The sample text loads by default.
- Type or speak (browser Speak button, Web Speech API) commands such as `remove fillers`, `cut the silences`, `trim to 20 seconds`, `add bold captions`, `make it vertical`, `zoom in on <word>`, `add a whoosh at <word>`, `undo`.
- Words are cut or restored (you can also click any word), and a cut list is built.
- Captions use a style picked from the knowledge library in `library/`. The preview approximates the style with CSS from its tags.
- Camera moves and sounds are chosen from the same library and placed at the word you name.
- "Play the cut" previews the result. You can load your own video file; it stays in your browser and is not uploaded.
- "Download edit plan" saves the cut list, captions and effects as JSON.

## What is not built yet
- No speech-to-text for the video's audio. Timing is estimated from the words per minute, not measured from audio.
- No video rendering or export of an edited video file, and nothing is posted anywhere.
- Commands are understood by simple rules (English plus a few Hinglish words), not by a language model. Anything it does not understand is reported, not guessed.
- The captions' real animated look (in `library/caption/_impl`) is not wired into the preview.
- Not tested with real users yet. No performance numbers are claimed.

## Run it
Needs Docker. No API key and no `.env` file are needed.
```bash
docker compose up --build
```
Then open http://localhost:3000. Without Docker, with Node 22 or newer:
```bash
node app/server.mjs
```
Run the tests:
```bash
node --test app/test/engine.test.mjs
```
`.env.example` lists the optional `PORT` setting.

## Layout
| Path | What |
|---|---|
| `app/server.mjs` | Dependency-free server: the app, `/api/library`, `/api/plan`, `/health` |
| `app/public/engine.mjs` | Command parser, transcript model, cut list and caption plan |
| `app/public/app.js`, `index.html`, `style.css` | The screen |
| `app/test/engine.test.mjs` | Tests for the engine and the server |
| `library/` | Knowledge library: captions, caption animations, sfx, fonts, camera moves, grade, music |
| `packages/library`, `packages/camera` | Library tooling (`pnpm lib:check`, `lib:find`) and camera moves as code |

## Roadmap
Real audio transcription on the user's own machine or model, then rendering, then template engines built from the library. The library is built so 10,000 items make it better, not heavier (`docs/LIBRARY.md`).

By Ishaan and Vignesh.
