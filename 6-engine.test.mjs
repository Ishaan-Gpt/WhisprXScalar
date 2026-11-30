import test from "node:test";
import assert from "node:assert/strict";
import { once } from "node:events";
import { makeTranscript, newState, parseCommand, applyOps, buildCutList, buildCaptions, exportPlan } from "../public/engine.mjs";
import { createApp } from "../server.mjs";

const LIB = [
  { id: "caption/bold-pop", kind: "caption", name: "Bold Pop", summary: "bold white words", tags: ["bold", "viral"], status: "imported" },
  { id: "caption/old-glow", kind: "caption", name: "Old Glow", summary: "glow", tags: ["glow"], status: "retired" },
  { id: "caption/soft-glow", kind: "caption", name: "Soft Glow", summary: "glow words", tags: ["glow"], status: "imported" },
  { id: "camera/punch-in", kind: "camera", name: "Punch in", summary: "quick punch in", tags: ["punch"], status: "imported" },
  { id: "sfx/woosh-tight", kind: "sfx", name: "Woosh tight", summary: "short whoosh", tags: ["woosh"], status: "imported" },
];
const TEXT = "Hello um everyone ... today we launch the tool, like, very soon.";

function run(commands, text = TEXT) {
  let state = newState(makeTranscript(text));
  const notes = [];
  for (const c of commands) {
    const p = parseCommand(c, LIB, state.words);
    state = applyOps(state, p.ops).state;
    notes.push(...p.notes);
  }
  return { state, notes };
}

test("transcript timing and pauses", () => {
  const w = makeTranscript("one two ... three");
  assert.equal(w.length, 3);
  assert.ok(w[2].start - w[1].end >= 0.89);
});

test("remove fillers cuts um and like only", () => {
  const { state } = run(["remove fillers"]);
  assert.deepEqual(state.words.filter((w) => w.cut).map((w) => w.norm), ["um", "like"]);
});

test("cut silences shortens the output", () => {
  const before = buildCutList(newState(makeTranscript(TEXT))).duration;
  const { state } = run(["cut the silences"]);
  assert.ok(buildCutList(state).duration < before);
});

test("trim to N seconds caps the duration", () => {
  const { state } = run(["trim to 2 seconds"]);
  assert.ok(buildCutList(state).duration <= 2.001);
});

test("captions pick a live library style, never a retired one", () => {
  const { state } = run(["add glow captions"]);
  assert.equal(state.captions.style, "caption/soft-glow");
  const lines = buildCaptions(state);
  assert.ok(lines.length > 0 && lines.every((l) => l.text.split(" ").length <= 4));
});

test("zoom and sound are placed at the named word", () => {
  const { state } = run(["zoom in on tool", "add a whoosh at launch"]);
  assert.equal(state.effects.length, 2);
  assert.equal(state.effects[0].ref, "camera/punch-in");
  assert.equal(state.effects[1].ref, "sfx/woosh-tight");
});

test("unknown word is reported, not invented", () => {
  const { notes, state } = run(["zoom in on banana"]);
  assert.equal(state.effects.length, 0);
  assert.match(notes[0], /banana/);
});

test("nonsense command changes nothing and says so", () => {
  const { notes, state } = run(["sing me a song"]);
  assert.equal(state.history.length, 0);
  assert.match(notes[0], /did not understand/);
});

test("aspect and undo", () => {
  let { state } = run(["make it vertical"]);
  assert.equal(state.aspect, "9:16");
  state = applyOps(state, parseCommand("undo", LIB, state.words).ops).state;
  assert.equal(state.aspect, "16:9");
});

test("export maps effects onto the cut timeline", () => {
  const { state } = run(["remove fillers", "cut the silences", "add bold captions", "zoom in on tool"]);
  const plan = exportPlan(state);
  assert.equal(plan.app, "Edits Easy");
  assert.ok(plan.segments.length >= 1 && plan.captions.lines.length >= 1);
  assert.ok(plan.effects[0].outputAt >= 0);
});

test("server: health, library and plan work with no key", async () => {
  const server = createApp(LIB).listen(0);
  await once(server, "listening");
  const base = `http://127.0.0.1:${server.address().port}`;
  const health = await (await fetch(base + "/health")).json();
  assert.equal(health.keysNeeded, false);
  const lib = await (await fetch(base + "/api/library?q=glow")).json();
  assert.equal(lib.length, 2);
  const res = await (await fetch(base + "/api/plan", { method: "POST", body: JSON.stringify({ transcript: TEXT, commands: ["remove fillers", "add bold captions"] }) })).json();
  assert.equal(res.plan.captions.style, "caption/bold-pop");
  const page = await fetch(base + "/");
  assert.match(await page.text(), /Edits Easy/);
  assert.equal((await fetch(base + "/../package.json")).status, 404);
  server.close();
});
