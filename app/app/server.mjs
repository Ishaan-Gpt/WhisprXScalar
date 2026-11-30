// Edits Easy server. Zero dependencies, no API key. Serves the app, the library list and a plan endpoint.
import { createServer } from "node:http";
import { readdirSync, readFileSync, existsSync, statSync } from "node:fs";
import { join, extname, normalize } from "node:path";
import { fileURLToPath } from "node:url";
import { parseCommand, applyOps, makeTranscript, newState, exportPlan } from "./public/engine.mjs";

const PORT = Number(process.env.PORT || 3000);
const HERE = fileURLToPath(new URL(".", import.meta.url));
const PUBLIC = join(HERE, "public");
const LIBRARY = process.env.LIBRARY_DIR || join(HERE, "..", "library");
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json" };

export function loadLibrary(root = LIBRARY) {
  const items = [];
  if (!existsSync(root)) return items;
  for (const kind of readdirSync(root)) {
    const kdir = join(root, kind);
    if (!statSync(kdir).isDirectory()) continue;
    for (const slug of readdirSync(kdir)) {
      const file = join(kdir, slug, "item.json");
      if (!existsSync(file)) continue;
      try {
        const it = JSON.parse(readFileSync(file, "utf8"));
        items.push({ id: it.id || `${kind}/${slug}`, kind: it.kind || kind, name: it.name || slug, summary: it.summary || "", tags: it.tags || [], status: it.status || "" });
      } catch { /* skip an unreadable item */ }
    }
  }
  return items.sort((a, b) => a.id.localeCompare(b.id));
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let data = "";
    req.on("data", (c) => { data += c; if (data.length > 1e6) { reject(new Error("too large")); req.destroy(); } });
    req.on("end", () => resolve(data));
    req.on("error", reject);
  });
}

const json = (res, code, body) => { res.writeHead(code, { "content-type": "application/json" }); res.end(JSON.stringify(body)); };

export function createApp(library = loadLibrary()) {
  return createServer(async (req, res) => {
    const url = new URL(req.url, "http://localhost");
    try {
      if (url.pathname === "/health") return json(res, 200, { ok: true, library: library.length, keysNeeded: false });
      if (url.pathname === "/api/library") {
        const q = (url.searchParams.get("q") || "").toLowerCase();
        const kind = url.searchParams.get("kind") || "";
        return json(res, 200, library.filter((i) => (!kind || i.kind === kind) && (!q || `${i.name} ${i.summary} ${i.tags.join(" ")}`.toLowerCase().includes(q))));
      }
      if (url.pathname === "/api/plan" && req.method === "POST") {
        const body = JSON.parse((await readBody(req)) || "{}");
        const words = makeTranscript(String(body.transcript || ""), Number(body.wpm) || 150);
        let state = newState(words);
        const log = [];
        const notes = [];
        for (const command of [].concat(body.commands || [])) {
          const parsed = parseCommand(String(command), library, state.words);
          const applied = applyOps(state, parsed.ops);
          state = applied.state;
          log.push(...applied.log);
          notes.push(...parsed.notes);
        }
        return json(res, 200, { log, notes, plan: exportPlan(state) });
      }
      const rel = url.pathname === "/" ? "index.html" : normalize(url.pathname).replace(/^([/\\])+/, "");
      const file = join(PUBLIC, rel);
      if (!file.startsWith(PUBLIC) || !existsSync(file) || !statSync(file).isFile()) { res.writeHead(404); return res.end("Not found"); }
      res.writeHead(200, { "content-type": TYPES[extname(file)] || "application/octet-stream" });
      res.end(readFileSync(file));
    } catch (err) {
      json(res, 400, { error: String(err.message || err) });
    }
  });
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const library = loadLibrary();
  createApp(library).listen(PORT, "0.0.0.0", () => console.log(`Edits Easy on http://0.0.0.0:${PORT} (${library.length} library items, no API key needed)`));
}
