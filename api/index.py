#!/usr/bin/env python3
"""CF Solved Finder: run `python cf_tool.py`, a page opens in your browser.

Needs only Python 3.7+ (no pip installs). Press Ctrl+C in the terminal to stop.
"""
import json
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CACHE = {}          # handle -> (timestamp, problems)
CACHE_SECONDS = 600


def reduce_status(result):
    """Keep one entry per solved problem (earliest accepted submission)."""
    best = {}
    for s in result:
        p = s.get("problem", {})
        if s.get("verdict") != "OK" or "contestId" not in p:
            continue
        key = (p["contestId"], p["index"])
        t = s.get("creationTimeSeconds", 0)
        if key not in best or t < best[key]["solvedAt"]:
            best[key] = {
                "contestId": p["contestId"],
                "index": p["index"],
                "name": p.get("name", ""),
                "rating": p.get("rating"),
                "tags": p.get("tags", []),
                "solvedAt": t,
            }
    return list(best.values())


def cf_solved(handle):
    key = handle.lower()
    hit = CACHE.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    url = "https://codeforces.com/api/user.status?handle=" + urllib.parse.quote(handle)
    for attempt in range(4):
        try:
            req = Request(url, headers={"User-Agent": "Mozilla/5.0 cf-solved-finder"})
            with urlopen(req, timeout=60) as r:
                data = json.load(r)
        except HTTPError as e:
            try:
                data = json.load(e)
            except Exception:
                raise RuntimeError("Codeforces ne HTTP %s diya" % e.code)
        except URLError as e:
            raise RuntimeError("Codeforces tak nahi pahunch paaye: %s" % e.reason)
        if data.get("status") == "OK":
            problems = reduce_status(data["result"])
            CACHE[key] = (time.time(), problems)
            return problems
        comment = data.get("comment", "")
        if "limit" in comment.lower() and attempt < 3:
            time.sleep(2.2)   # Codeforces allows ~1 request per 2 seconds
            continue
        raise RuntimeError(comment or "Codeforces API error")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype):
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if "handle" not in q and u.path != "/api/solved":
            self._send(200, PAGE, "text/html; charset=utf-8")
        else:
            handle = urllib.parse.parse_qs(u.query).get("handle", [""])[0].strip()
            if not handle:
                self._send(400, json.dumps({"error": "Handle khaali hai"}), "application/json")
                return
            try:
                problems = cf_solved(handle)
                self._send(200, json.dumps({"problems": problems}), "application/json")
            except RuntimeError as e:
                self._send(502, json.dumps({"error": str(e)}), "application/json")

    def log_message(self, *args):
        pass


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CF Solved Finder</title>
<style>
  :root { --bg:#f6f7f9; --card:#fff; --fg:#1b2330; --muted:#667085; --line:#dfe3ea;
          --accent:#1f6feb; --accent-fg:#fff; --good:#1a7f37; --bad:#b42318; }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#11151c; --card:#1a202b; --fg:#e6eaf1; --muted:#8b95a7; --line:#2a3242;
            --accent:#4c8dff; --accent-fg:#0b1220; --good:#3fb950; --bad:#f97066; color-scheme:dark; }
  }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--fg);
         font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
  main { max-width:900px; margin:0 auto; padding:24px 16px 64px; }
  h1 { font-size:1.5rem; margin:0 0 4px; }
  .sub { margin:0 0 18px; color:var(--muted); }
  .panel { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px; }
  form { display:grid; gap:12px; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); }
  label { display:grid; gap:4px; font-size:.8rem; color:var(--muted); min-width:0; }
  input, select { font:inherit; color:var(--fg); background:var(--bg); border:1px solid var(--line);
                  border-radius:6px; padding:8px 10px; min-width:0; width:100%; }
  input:focus-visible, select:focus-visible, button:focus-visible { outline:2px solid var(--accent); outline-offset:1px; }
  button { font:inherit; font-weight:600; background:var(--accent); color:var(--accent-fg);
           border:0; border-radius:6px; padding:9px 14px; cursor:pointer; align-self:end; }
  button:disabled { opacity:.6; cursor:wait; }
  .check { display:flex; align-items:center; gap:8px; color:var(--fg); font-size:.9rem; align-self:end; padding-bottom:8px; }
  .check input { width:auto; }
  .filters { display:grid; gap:12px; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); margin-top:12px;
             padding-top:12px; border-top:1px solid var(--line); }
  #status { margin:16px 0 4px; color:var(--muted); min-height:1.5em; }
  #status.err { color:var(--bad); }
  .group { margin-top:18px; }
  .group h2 { font-size:1rem; margin:0 0 6px; display:flex; gap:10px; align-items:baseline; }
  .group h2 span { color:var(--muted); font-size:.8rem; font-weight:400; }
  ul { list-style:none; margin:0; padding:0; background:var(--card); border:1px solid var(--line); border-radius:10px; overflow:hidden; }
  li { padding:9px 14px; border-bottom:1px solid var(--line); display:grid; gap:2px 12px;
       grid-template-columns:1fr auto; align-items:baseline; }
  li:last-child { border-bottom:0; }
  li a.p { color:var(--fg); text-decoration:none; font-weight:500; min-width:0; overflow-wrap:anywhere; }
  li a.p:hover { color:var(--accent); text-decoration:underline; }
  li .id { color:var(--muted); font-variant-numeric:tabular-nums; margin-right:6px; }
  li .date { color:var(--muted); font-size:.8rem; font-variant-numeric:tabular-nums; white-space:nowrap; }
  li .meta { grid-column:1 / -1; }
  .tag { display:inline-block; font-size:.72rem; color:var(--muted); border:1px solid var(--line);
         border-radius:4px; padding:0 6px; margin:2px 4px 0 0; }
  .no-tags .tag { display:none; }
  .mine { color:var(--good); font-size:.78rem; font-weight:600; margin-left:8px; }
</style>
</head>
<body>
<main>
  <h1>CF Solved Finder</h1>
  <p class="sub">Kisi ke bhi solved problems rating-wise dekho. Problem par click karo, seedha Codeforces khulega.</p>

  <div class="panel">
    <form id="f">
      <label>Unka handle
        <input id="target" required placeholder="e.g. tourist" autocomplete="off">
      </label>
      <label>Aapka handle (optional)
        <input id="me" placeholder="your handle" autocomplete="off">
      </label>
      <label>Min rating
        <input id="lo" type="number" min="0" max="4000" step="100" value="1200">
      </label>
      <label>Max rating
        <input id="hi" type="number" min="0" max="4000" step="100" value="1600">
      </label>
      <label>Target per rating (khaali = no limit)
        <input id="goal" type="number" min="0" step="10" value="150">
      </label>
      <button id="go" type="submit">Find problems</button>
    </form>
    <div class="filters">
      <label class="check"><input id="hide" type="checkbox" checked> Mere already solved hide karo</label>
      <label class="check"><input id="hidetags" type="checkbox"> Topic tags hide karo</label>
      <label>Tag
        <select id="tag"><option value="">All tags</option></select>
      </label>
      <label>Search naam / ID
        <input id="q" placeholder="e.g. 1500A or graph" autocomplete="off">
      </label>
    </div>
  </div>

  <div id="status" role="status"></div>
  <div id="results"></div>
</main>

<script>
const $ = id => document.getElementById(id);
const state = { theirs: null, mineKeys: new Set(), mineCount: {}, target: "", hasMe: false };

// LOGIC-START
function buildGroups(theirs, mineKeys, o) {
  const groups = new Map(); const tags = new Set(); let hidden = 0;
  const limited = o.goal !== null;
  for (const p of theirs) {
    if (!p.rating || p.rating < o.lo || p.rating > o.hi) continue;
    (p.tags || []).forEach(t => tags.add(t));
    if (!groups.has(p.rating)) groups.set(p.rating, []);
    const mine = mineKeys.has(p.contestId + "-" + p.index);
    // target mode me sirf naye (unsolved) problems hi ginte hain
    if (mine && (o.hide || limited)) { hidden++; continue; }
    if (o.tag && !(p.tags || []).includes(o.tag)) continue;
    if (o.q) {
      const id = (p.contestId + p.index).toLowerCase();
      if (!(p.name.toLowerCase().includes(o.q) || id === o.q)) continue;
    }
    groups.get(p.rating).push(Object.assign({ mine: mine }, p));
  }
  const out = Array.from(groups.entries()).sort((a, b) => a[0] - b[0]).map(e => {
    let items = e[1].sort((a, b) => b.solvedAt - a.solvedAt);   // recent solved pehle
    const done = o.mineCount[e[0]] || 0;
    const need = limited ? Math.max(0, o.goal - done) : null;
    if (limited) items = items.slice(0, need);
    return { rating: e[0], items: items, done: done, need: need };
  }).filter(g => g.items.length || g.need === 0);
  return { groups: out, hidden: hidden, tags: Array.from(tags).sort() };
}
// LOGIC-END

function probUrl(p) {
  return p.contestId >= 100000
    ? "https://codeforces.com/gym/" + p.contestId + "/problem/" + p.index
    : "https://codeforces.com/problemset/problem/" + p.contestId + "/" + p.index;
}

async function load(handle) {
  const r = await fetch("/api/solved?handle=" + encodeURIComponent(handle));
  const j = await r.json();
  if (!r.ok || j.error) throw new Error(handle + ": " + (j.error || "HTTP " + r.status));
  return j.problems;
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function render() {
  if (!state.theirs) return;
  const o = {
    lo: +$("lo").value || 0, hi: +$("hi").value || 4000,
    hide: $("hide").checked && state.hasMe,
    goal: $("goal").value.trim() === "" ? null : Math.max(0, Math.floor(+$("goal").value)),
    mineCount: state.mineCount,
    tag: $("tag").value, q: $("q").value.trim().toLowerCase()
  };
  const res = buildGroups(state.theirs, state.mineKeys, o);

  const sel = $("tag"), cur = sel.value;
  sel.textContent = "";
  sel.appendChild(new Option("All tags", ""));
  res.tags.forEach(t => sel.appendChild(new Option(t, t)));
  sel.value = res.tags.includes(cur) ? cur : "";

  const box = $("results"); box.textContent = "";
  let total = 0;
  res.groups.forEach(g => {
    total += g.items.length;
    const sec = el("section", "group");
    const h = el("h2", "", String(g.rating));
    let info = g.items.length + (g.items.length === 1 ? " problem" : " problems");
    if (g.need !== null) {
      info = g.need === 0
        ? "Target complete \u2713 (" + g.done + "/" + o.goal + ")"
        : "Done " + g.done + "/" + o.goal + " \u00b7 " + g.need + " baaki \u00b7 " + g.items.length + " dikh rahe hain";
    }
    h.appendChild(el("span", "", info));
    sec.appendChild(h);
    const ul = el("ul");
    g.items.forEach(p => {
      const li = el("li");
      const a = el("a", "p");
      a.href = probUrl(p); a.target = "_blank"; a.rel = "noopener";
      a.appendChild(el("span", "id", p.contestId + p.index));
      a.appendChild(document.createTextNode(p.name));
      li.appendChild(a);
      li.appendChild(el("span", "date", new Date(p.solvedAt * 1000).toLocaleDateString()));
      const meta = el("div", "meta");
      (p.tags || []).forEach(t => meta.appendChild(el("span", "tag", t)));
      if (p.mine) meta.appendChild(el("span", "mine", "\u2713 aapne solve kiya hai"));
      li.appendChild(meta);
      ul.appendChild(li);
    });
    if (g.items.length) sec.appendChild(ul);
    box.appendChild(sec);
  });

  const st = $("status"); st.className = "";
  st.textContent = total || res.groups.length
    ? state.target + " ke " + total + " problems (" + o.lo + "\u2013" + o.hi + ")" +
      (res.hidden ? ", aapke " + res.hidden + " solved hide hain." : ".")
    : "Is filter me koi problem nahi mila." + (res.hidden ? " (" + res.hidden + " aapne already solve kiye hain)" : "");
}

$("f").addEventListener("submit", async ev => {
  ev.preventDefault();
  const st = $("status"), btn = $("go");
  const target = $("target").value.trim(), me = $("me").value.trim();
  st.className = ""; st.textContent = "Submissions la raha hoon\u2026 (bade accounts me 5-10 sec lag sakte hain)";
  btn.disabled = true;
  try {
    const theirs = await load(target);
    const mine = me ? await load(me) : [];
    state.theirs = theirs; state.target = target; state.hasMe = !!me;
    state.mineKeys = new Set(mine.map(p => p.contestId + "-" + p.index));
    state.mineCount = {};
    mine.forEach(p => { if (p.rating) state.mineCount[p.rating] = (state.mineCount[p.rating] || 0) + 1; });
    try { localStorage.setItem("cf_me", me); } catch (e) {}
    render();
  } catch (e) {
    st.className = "err"; st.textContent = "Error: " + e.message;
  } finally { btn.disabled = false; }
});

["lo", "hi", "goal", "hide", "tag", "q"].forEach(id => {
  $(id).addEventListener(id === "hide" || id === "tag" ? "change" : "input", render);
});
function applyTagVisibility() {
  $("results").classList.toggle("no-tags", $("hidetags").checked);
  try { localStorage.setItem("cf_hidetags", $("hidetags").checked ? "1" : "0"); } catch (e) {}
}
$("hidetags").addEventListener("change", applyTagVisibility);
$("goal").addEventListener("input", () => {
  try { localStorage.setItem("cf_goal", $("goal").value); } catch (e) {}
});
try {
  $("me").value = localStorage.getItem("cf_me") || "";
  const goal = localStorage.getItem("cf_goal");
  if (goal !== null) $("goal").value = goal;
  $("hidetags").checked = localStorage.getItem("cf_hidetags") === "1";
} catch (e) {}
applyTagVisibility();
</script>
</body>
</html>
"""


class handler(Handler):   # Vercel isi naam ko dhundta hai
    pass


def main():
    server = None
    for port in range(8765, 8776):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if server is None:
        sys.exit("Koi free port nahi mila (8765-8775).")
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    print("CF Solved Finder chal raha hai: " + url)
    print("Band karne ke liye Ctrl+C dabao.")
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBand.")


if __name__ == "__main__":
    main()