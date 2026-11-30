import { makeTranscript, newState, parseCommand, applyOps, buildCutList, buildCaptions, exportPlan } from "./engine.mjs";

const $ = (id) => document.getElementById(id);
const SAMPLE = "Hi everyone, um ... today I want to show you, like, how I edit my videos in just a few minutes. " +
  "Basically ... most creators lose hours cutting every pause and every um by hand. ... " +
  "So I built a tool where you just talk, and it does the cutting for you. Actually, it is made for creators in India who speak in two languages. " +
  "Try it on your next reel, and tell me what you think.";
const EXAMPLES = ["remove fillers", "cut the silences", "trim to 20 seconds", "add bold captions", "add glow captions", "make it vertical", "zoom in on tool", "add a whoosh at tool", "undo"];

let library = [];
let state = newState([]);
let videoUrl = null;
let playing = false;

async function init() {
  try { library = await (await fetch("/api/library")).json(); } catch { library = []; }
  $("transcript").value = SAMPLE;
  $("chips").innerHTML = "";
  for (const ex of EXAMPLES) {
    const b = document.createElement("button");
    b.textContent = ex;
    b.onclick = () => { $("command").value = ex; run(ex); };
    $("chips").append(b);
  }
  loadTranscript();
  $("status").textContent = `Nothing is posted anywhere. Library loaded: ${library.length} items. No API key needed.`;
}

function loadTranscript() {
  state = newState(makeTranscript($("transcript").value, Number($("wpm").value)));
  say([`Loaded ${state.words.length} words.`]);
  render();
}

function say(lines, warn = false) {
  for (const l of lines) {
    const li = document.createElement("li");
    li.textContent = l;
    if (warn) li.className = "warn";
    $("log").prepend(li);
  }
  while ($("log").children.length > 8) $("log").lastChild.remove();
}

function run(command) {
  const text = command.trim();
  if (!text) return;
  const parsed = parseCommand(text, library, state.words);
  const applied = applyOps(state, parsed.ops);
  state = applied.state;
  say(applied.log);
  say(parsed.notes, true);
  $("command").value = "";
  render();
}

function render() {
  const cut = buildCutList(state);
  const stage = $("stage");
  stage.className = { "9:16": "a916", "1:1": "a11", "16:9": "a169" }[state.aspect];
  $("badge").textContent = state.aspect + (state.captions ? " · " + state.captions.name : "");
  $("duration").textContent = `Cut: ${cut.duration.toFixed(1)}s of ${cut.sourceDuration.toFixed(1)}s`;
  const wordsEl = $("words");
  wordsEl.innerHTML = "";
  for (const w of state.words) {
    const s = document.createElement("span");
    s.className = "w" + (w.cut ? " cut" : "");
    s.id = "w" + w.id;
    s.textContent = w.text + " ";
    s.title = w.cut ? `Cut (${w.why}). Click to restore.` : "Click to cut this word.";
    s.onclick = () => { w.cut = !w.cut; w.why = w.cut ? "by hand" : ""; render(); };
    wordsEl.append(s);
  }
  $("segments").innerHTML = cut.segments.map((s) => `<li>${s.sourceStart}s to ${s.sourceEnd}s (plays at ${s.outputStart}s)</li>`).join("") || "<li>Everything is cut.</li>";
  showAt(0, cut);
}

function captionAt(t, cut) {
  if (!state.captions) return "";
  const line = buildCaptions(state, cut).find((l) => t >= l.from && t < l.to);
  return line ? line.text : "";
}

function styleCaption(el) {
  const tags = state.captions ? state.captions.tags.join(" ") + " " + state.captions.name.toLowerCase() : "";
  el.className = ["bold", "pill", "glow", "color"].filter((k) => tags.includes(k) || (k === "color" && /colou?r|lime|yellow/.test(tags))).join(" ");
}

function showAt(t, cut = buildCutList(state)) {
  $("clock").textContent = t.toFixed(1) + "s";
  const cap = $("caption");
  styleCaption(cap);
  cap.textContent = captionAt(t, cut) || (state.captions ? "" : "");
  const plan = exportPlan(state);
  $("stage").classList.toggle("zoom", plan.effects.some((e) => e.kind === "camera" && t >= e.outputAt && t < e.outputAt + 1.2));
  const seg = cut.segments.find((s) => t >= s.outputStart && t < s.outputEnd);
  document.querySelectorAll(".w.now").forEach((n) => n.classList.remove("now"));
  if (seg) {
    const src = seg.sourceStart + (t - seg.outputStart);
    const w = state.words.find((x) => !x.cut && src >= x.start && src < x.end);
    if (w) $("w" + w.id)?.classList.add("now");
    return src;
  }
  return null;
}

function playCut() {
  if (playing) { playing = false; $("play").textContent = "Play the cut"; $("player").pause(); return; }
  const cut = buildCutList(state);
  if (!cut.duration) return;
  playing = true;
  $("play").textContent = "Stop";
  const video = $("player");
  const started = performance.now();
  if (videoUrl) video.play().catch(() => {});
  const tick = () => {
    if (!playing) return;
    const t = (performance.now() - started) / 1000;
    if (t >= cut.duration) { playing = false; $("play").textContent = "Play the cut"; video.pause(); showAt(0, cut); return; }
    const src = showAt(t, cut);
    if (videoUrl && src !== null && Math.abs(video.currentTime - src) > 0.35) video.currentTime = src;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

function download() {
  const blob = new Blob([JSON.stringify(exportPlan(state), null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "edits-easy-plan.json";
  a.click();
}

function listen() {
  const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Rec) { say(["Voice input is not supported in this browser. Type the command instead."], true); return; }
  const rec = new Rec();
  rec.lang = "en-IN";
  rec.onresult = (e) => { const said = e.results[0][0].transcript; $("command").value = said; run(said); };
  rec.onerror = (e) => say([`Voice input failed: ${e.error}. Type the command instead.`], true);
  rec.start();
  say(["Listening..."]);
}

$("load").onclick = loadTranscript;
$("send").onclick = () => run($("command").value);
$("command").onkeydown = (e) => { if (e.key === "Enter") run($("command").value); };
$("mic").onclick = listen;
$("play").onclick = playCut;
$("export").onclick = download;
$("wpm").oninput = () => { $("wpmOut").textContent = $("wpm").value; };
$("video").onchange = (e) => {
  const f = e.target.files[0];
  if (!f) return;
  if (videoUrl) URL.revokeObjectURL(videoUrl);
  videoUrl = URL.createObjectURL(f);
  $("player").src = videoUrl;
  $("player").className = "on";
  say(["Video loaded in your browser. It is not uploaded anywhere."]);
};
init();
