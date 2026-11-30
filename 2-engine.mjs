// Edits Easy engine: turns a spoken or typed edit command into edit operations,
// applies them to a word-level transcript, and builds a cut list. No network, no API key.
// Runs the same in the browser and in Node. Command understanding is rule based (English plus common Hinglish words).

export const FILLERS = ["um", "umm", "uh", "uhh", "hmm", "erm", "like", "basically", "actually", "matlab", "yaani"];
const NUM_WORDS = { five: 5, ten: 10, fifteen: 15, twenty: 20, thirty: 30, forty: 40, fortyfive: 45, sixty: 60 };

// "..." in the text is a pause (0.9 s). Commas and full stops add a short beat.
export function makeTranscript(text, wordsPerMinute = 150) {
  const per = 60 / Math.max(60, Math.min(260, wordsPerMinute));
  const words = [];
  let t = 0;
  for (const raw of String(text).replace(/\s+/g, " ").trim().split(" ")) {
    if (!raw) continue;
    if (/^(\.{2,}|…)$/.test(raw)) { t += 0.9; continue; }
    const clean = raw.replace(/[^\p{L}\p{N}'’-]/gu, "");
    if (!clean) continue;
    const start = t;
    t += per;
    const end = t;
    if (/[,;]$/.test(raw)) t += 0.15;
    if (/[.!?]$/.test(raw)) t += 0.3;
    words.push({ id: words.length, text: raw, norm: clean.toLowerCase(), start: round(start), end: round(end), cut: false, why: "" });
  }
  return words;
}

const round = (n) => Math.round(n * 100) / 100;

export function newState(words) {
  return { words, aspect: "16:9", captions: null, effects: [], maxSeconds: null, history: [] };
}

function pickLibrary(library, kind, query, fallbackTags = []) {
  const terms = query.toLowerCase().split(/[^a-z0-9]+/).filter((x) => x.length > 2);
  let best = null;
  for (const it of library) {
    if (it.kind !== kind || it.status === "retired") continue;
    const hay = `${it.name} ${it.summary} ${(it.tags || []).join(" ")} ${it.id}`.toLowerCase();
    let score = terms.reduce((s, t) => s + (hay.includes(t) ? 2 : 0), 0);
    score += fallbackTags.reduce((s, t) => s + ((it.tags || []).includes(t) ? 1 : 0), 0);
    if (score > 0 && (!best || score > best.score)) best = { it, score };
  }
  return best && best.it;
}

function findPhrase(words, phrase) {
  const target = phrase.toLowerCase().split(/[^\p{L}\p{N}']+/u).filter(Boolean);
  if (!target.length) return -1;
  for (let i = 0; i + target.length <= words.length; i++) {
    if (target.every((w, k) => words[i + k].norm === w)) return i;
  }
  return -1;
}

// Returns { ops, notes }. notes lists the parts of the command that were not understood.
export function parseCommand(command, library = [], words = []) {
  const text = " " + command.toLowerCase().replace(/[.!]+$/g, "") + " ";
  const ops = [];
  const notes = [];
  const has = (re) => re.test(text);

  if (has(/\bundo\b|\bwapas\b/)) return { ops: [{ type: "undo" }], notes };
  if (has(/\bfiller|\bum+\b|\buh+\b|\bhmm\b/)) ops.push({ type: "removeFillers" });
  if (has(/\b(silences?|silent|pauses?|dead air|gaps?)\b/)) ops.push({ type: "cutPauses", longerThan: 0.5 });

  const trim = text.match(/\b(?:trim|cut|make|keep|shorten)\b[^.]*?\b(\d{1,3}|five|ten|fifteen|twenty|thirty|forty|sixty)\s*(?:s|sec|secs|seconds?)\b/);
  if (trim) ops.push({ type: "trimTo", seconds: NUM_WORDS[trim[1]] || Number(trim[1]) });

  const del = text.match(/\b(?:remove|delete|cut|hata do|hatao)\s+(?:the\s+)?(?:word|words|part|sentence|line)\s+(?:about\s+|with\s+|containing\s+)?["“']?([a-z0-9' ]{2,40}?)["”']?\s*$/);
  if (del) ops.push({ type: "removePhrase", phrase: del[1].trim() });

  if (has(/\b(vertical|reel|reels|shorts?|9\s*:\s*16|portrait)\b/)) ops.push({ type: "aspect", value: "9:16" });
  else if (has(/\b(square|1\s*:\s*1)\b/)) ops.push({ type: "aspect", value: "1:1" });
  else if (has(/\b(landscape|widescreen|16\s*:\s*9)\b/)) ops.push({ type: "aspect", value: "16:9" });

  if (has(/\bcaption|\bsubtitle/)) {
    const q = text.replace(/.*\b(?:captions?|subtitles?)\b/, "");
    const item = pickLibrary(library, "caption", q + " " + text, ["viral"]) || pickLibrary(library, "caption", "bold", []);
    ops.push({ type: "captions", style: item ? item.id : null, name: item ? item.name : "Plain", tags: item ? item.tags || [] : [] });
  }

  const zoom = text.match(/\b(?:zoom|punch|push)(?:\s+in)?\s+(?:on|at|into)\s+["“']?([a-z0-9' ]{2,40}?)["”']?\s*$/);
  if (zoom) {
    const at = findPhrase(words, zoom[1]);
    if (at < 0) notes.push(`Could not find "${zoom[1].trim()}" in the transcript for the zoom.`);
    else {
      const move = pickLibrary(library, "camera", "punch in", []) || { id: "camera/punch-in", name: "Punch in" };
      ops.push({ type: "effect", kind: "camera", ref: move.id, name: move.name, at: words[at].start });
    }
  } else if (has(/\b(zoom|punch in|push in)\b/)) {
    notes.push('Say where to zoom, for example "zoom in on launch".');
  }

  const sfx = text.match(/\b(?:whoosh|sound|sfx|pop|riser)\b(?:\s+(?:on|at)\s+["“']?([a-z0-9' ]{2,40}?)["”']?)?\s*$/);
  if (sfx && has(/\badd\b|\bput\b/)) {
    const wanted = has(/whoosh|woosh/) ? "whoosh woosh" : has(/\bpop\b/) ? "pop" : has(/riser/) ? "riser" : "click";
    const item = pickLibrary(library, "sfx", wanted, []);
    const at = sfx[1] ? findPhrase(words, sfx[1]) : 0;
    if (at < 0) notes.push(`Could not find "${sfx[1]}" for the sound.`);
    else ops.push({ type: "effect", kind: "sfx", ref: item ? item.id : null, name: item ? item.name : wanted, at: words[Math.max(0, at)] ? words[Math.max(0, at)].start : 0 });
  }

  if (!ops.length) notes.push("I did not understand that. Try: remove fillers, cut silences, trim to 30 seconds, add bold captions, make it vertical, zoom in on <word>.");
  return { ops, notes };
}

export function applyOps(state, ops) {
  const next = structuredClone(state);
  const log = [];
  for (const op of ops) {
    if (op.type === "undo") {
      const prev = next.history.pop();
      if (!prev) { log.push("Nothing to undo."); continue; }
      return { state: { ...prev, history: next.history }, log: ["Undid the last command."] };
    }
  }
  const snapshot = structuredClone(state);
  snapshot.history = [];
  let changed = false;
  for (const op of ops) {
    if (op.type === "removeFillers") {
      let n = 0;
      for (const w of next.words) if (!w.cut && FILLERS.includes(w.norm)) { w.cut = true; w.why = "filler"; n++; }
      log.push(`Removed ${n} filler word${n === 1 ? "" : "s"}.`);
      changed ||= n > 0;
    } else if (op.type === "cutPauses") {
      const gaps = findGaps(next.words, op.longerThan);
      for (const g of gaps) g.after.pauseCut = true;
      log.push(`Cut ${gaps.length} pause${gaps.length === 1 ? "" : "s"} longer than ${op.longerThan}s.`);
      changed ||= gaps.length > 0;
    } else if (op.type === "trimTo") {
      next.maxSeconds = op.seconds;
      log.push(`Trimmed the end so the cut is at most ${op.seconds}s.`);
      changed = true;
    } else if (op.type === "removePhrase") {
      const i = findPhrase(next.words, op.phrase);
      if (i < 0) { log.push(`Did not find "${op.phrase}".`); continue; }
      const len = op.phrase.split(/\s+/).filter(Boolean).length;
      for (let k = i; k < i + len; k++) { next.words[k].cut = true; next.words[k].why = "removed"; }
      log.push(`Removed "${op.phrase}".`);
      changed = true;
    } else if (op.type === "aspect") {
      next.aspect = op.value;
      log.push(`Frame set to ${op.value}.`);
      changed = true;
    } else if (op.type === "captions") {
      next.captions = { style: op.style, name: op.name, tags: op.tags };
      log.push(`Captions on, style: ${op.name}.`);
      changed = true;
    } else if (op.type === "effect") {
      next.effects.push({ kind: op.kind, ref: op.ref, name: op.name, at: op.at });
      log.push(`Added ${op.kind === "camera" ? "camera move" : "sound"} "${op.name}" at ${op.at}s.`);
      changed = true;
    }
  }
  if (changed) next.history = [...state.history, snapshot];
  return { state: next, log };
}

function findGaps(words, longerThan) {
  const gaps = [];
  for (let i = 0; i + 1 < words.length; i++) {
    if (words[i].cut) continue;
    const j = nextKept(words, i + 1);
    if (j >= 0 && words[j].start - words[i].end > longerThan) gaps.push({ after: words[i], gap: words[j].start - words[i].end });
  }
  return gaps;
}
const nextKept = (words, from) => words.findIndex((w, i) => i >= from && !w.cut);

// The cut list: ranges of the source to keep, in order, with each range's place on the output timeline.
export function buildCutList(state) {
  const segs = [];
  let out = 0;
  for (let i = 0; i < state.words.length; i++) {
    const w = state.words[i];
    if (w.cut) continue;
    const last = segs[segs.length - 1];
    const joins = last && last.lastIndex === i - 1 && !state.words[i - 1].pauseCut;
    if (joins) { last.end = w.end; last.lastIndex = i; last.words.push(w.id); }
    else segs.push({ start: w.start, end: w.end, lastIndex: i, words: [w.id] });
  }
  const kept = [];
  for (const s of segs) {
    let len = s.end - s.start;
    if (state.maxSeconds != null && out >= state.maxSeconds) break;
    let end = s.end;
    if (state.maxSeconds != null && out + len > state.maxSeconds) { end = s.start + (state.maxSeconds - out); len = end - s.start; }
    kept.push({ sourceStart: round(s.start), sourceEnd: round(end), outputStart: round(out), outputEnd: round(out + len), words: s.words });
    out += len;
  }
  return { segments: kept, duration: round(out), sourceDuration: state.words.length ? state.words[state.words.length - 1].end : 0 };
}

// Caption chunks of up to 4 words, timed on the output timeline.
export function buildCaptions(state, cut = buildCutList(state), maxWords = 4) {
  const byId = new Map(state.words.map((w) => [w.id, w]));
  const lines = [];
  for (const seg of cut.segments) {
    const ids = seg.words.filter((id) => byId.get(id).start < seg.sourceEnd);
    for (let i = 0; i < ids.length; i += maxWords) {
      const group = ids.slice(i, i + maxWords).map((id) => byId.get(id));
      const from = seg.outputStart + (group[0].start - seg.sourceStart);
      const to = seg.outputStart + Math.min(group[group.length - 1].end, seg.sourceEnd) - seg.sourceStart;
      lines.push({ from: round(from), to: round(to), text: group.map((w) => w.text).join(" ") });
    }
  }
  return lines;
}

export function exportPlan(state) {
  const cut = buildCutList(state);
  const mapTime = (t) => {
    const s = cut.segments.find((x) => t >= x.sourceStart && t <= x.sourceEnd);
    return s ? round(s.outputStart + t - s.sourceStart) : null;
  };
  return {
    app: "Edits Easy",
    note: "Cut list and caption plan. Timing comes from the transcript, not from audio analysis.",
    aspect: state.aspect,
    duration: cut.duration,
    segments: cut.segments.map(({ sourceStart, sourceEnd, outputStart }) => ({ sourceStart, sourceEnd, outputStart })),
    captions: state.captions ? { style: state.captions.style, lines: buildCaptions(state, cut) } : null,
    effects: state.effects.map((e) => ({ ...e, outputAt: mapTime(e.at) })).filter((e) => e.outputAt !== null),
  };
}
