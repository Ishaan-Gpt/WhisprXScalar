// Edit Easy library browser. Zero dependencies, no API keys, no .env needed.
import { createServer } from "node:http";
import { readdirSync, readFileSync, existsSync, statSync } from "node:fs";
import { join } from "node:path";

const PORT = Number(process.env.PORT || 3000);
const ROOT = process.env.LIBRARY_DIR || join(process.cwd(), "library");

function loadItems() {
  const items = [];
  if (!existsSync(ROOT)) return items;
  for (const kind of readdirSync(ROOT)) {
    const kdir = join(ROOT, kind);
    if (!statSync(kdir).isDirectory()) continue;
    for (const slug of readdirSync(kdir)) {
      const f = join(kdir, slug, "item.json");
      if (!existsSync(f)) continue;
      try {
        const it = JSON.parse(readFileSync(f, "utf8"));
        items.push({ id: it.id || `${kind}/${slug}`, kind: it.kind || kind, name: it.name || slug,
          summary: it.summary || "", tags: it.tags || [], status: it.status || "" });
      } catch { /* skip bad item */ }
    }
  }
  return items.sort((a, b) => a.id.localeCompare(b.id));
}

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function page(items, q, kind) {
  const kinds = [...new Set(items.map((i) => i.kind))];
  const ql = q.toLowerCase();
  const shown = items.filter((i) => (!kind || i.kind === kind) &&
    (!ql || `${i.name} ${i.summary} ${i.tags.join(" ")}`.toLowerCase().includes(ql)));
  const cards = shown.map((i) => `<article><small>${esc(i.kind)}</small><h3>${esc(i.name)}</h3>
<p>${esc(i.summary)}</p><div>${i.tags.map((t) => `<span>${esc(t)}</span>`).join("")}</div></article>`).join("");
  const chips = ["", ...kinds].map((k) => `<a class="${k === kind ? "on" : ""}" href="/?kind=${encodeURIComponent(k)}&q=${encodeURIComponent(q)}">${k || "all"}</a>`).join("");
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Edit Easy</title><style>
body{margin:0;font:16px system-ui,sans-serif;background:#0f0f12;color:#f2f2f2}
header{padding:32px 24px 8px}h1{margin:0;font-size:32px}header p{color:#aaa;max-width:640px}
form{padding:0 24px}input{width:100%;max-width:420px;padding:10px 12px;border-radius:8px;border:1px solid #333;background:#1a1a20;color:#fff}
nav{padding:12px 24px;display:flex;gap:8px;flex-wrap:wrap}nav a{color:#ccc;border:1px solid #333;border-radius:99px;padding:4px 12px;text-decoration:none}nav a.on{background:#c6f432;color:#000}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px;padding:12px 24px 40px}
article{background:#1a1a20;border-radius:12px;padding:14px}article h3{margin:4px 0}article p{color:#bbb;font-size:14px}
small{color:#c6f432;text-transform:uppercase;font-size:11px}span{display:inline-block;margin:2px 4px 0 0;padding:1px 8px;background:#2a2a33;border-radius:99px;font-size:12px}
</style></head><body><header><h1>Edit Easy</h1>
<p>Voice-first video editing for Indian creators, coaches and small brands. This screen browses the open knowledge library (${items.length} items) the editor draws its taste from. No API key needed.</p></header>
<form method="get" action="/"><input name="q" value="${esc(q)}" placeholder="Search captions, camera moves, sfx..." aria-label="search">
<input type="hidden" name="kind" value="${esc(kind)}"></form><nav>${chips}</nav>
<main>${cards || "<p>No items match.</p>"}</main></body></html>`;
}

const items = loadItems();
createServer((req, res) => {
  const url = new URL(req.url, "http://localhost");
  if (url.pathname === "/health") { res.writeHead(200, { "content-type": "application/json" }); return res.end(JSON.stringify({ ok: true, items: items.length })); }
  if (url.pathname === "/api/items") { res.writeHead(200, { "content-type": "application/json" }); return res.end(JSON.stringify(items)); }
  if (url.pathname !== "/") { res.writeHead(404); return res.end("Not found"); }
  res.writeHead(200, { "content-type": "text/html; charset=utf-8" });
  res.end(page(items, url.searchParams.get("q") || "", url.searchParams.get("kind") || ""));
}).listen(PORT, "0.0.0.0", () => console.log(`Edit Easy on http://0.0.0.0:${PORT} (${items.length} library items)`));
