// Runs the inbox page's own script with no browser, for tests/test_runner.py.
//
//     node tests/inbox_page.js <index.html> <state.json> [<later state.json>]
//
// The page is given the first state as the server's answer and draws itself.
// With a second state it is then asked to check again, the way its timer
// does, and draws the Queue tab from that. Prints what the Queue tab shows
// after each, as JSON: [[{game, sets: [{title, rows: [[title, tag, sub]],
// lines: [text]}]}], ...].
//
// There is no real page here, only the few parts of one that the script
// uses. A part it starts to use and this lacks fails the run, which is the
// signal to add it.
"use strict";
const fs = require("fs");
const vm = require("vm");

const [pagePath, ...statePaths] = process.argv.slice(2);
const html = fs.readFileSync(pagePath, "utf8");
const script = html.slice(html.indexOf("<script>") + "<script>".length, html.lastIndexOf("</script>"));
const states = statePaths.map(p => JSON.parse(fs.readFileSync(p, "utf8")));

class El {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase(); this.kids = []; this.attrs = {}; this.className = "";
    this.style = {}; this.dataset = {}; this.hidden = false; this.disabled = false;
  }
  append(...kids) { for (const k of kids) this.kids.push(k instanceof El ? k : String(k)); }
  replaceChildren(...kids) { this.kids = []; this.append(...kids); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  addEventListener() {}
  get textContent() { return this.kids.map(k => k instanceof El ? k.textContent : k).join(""); }
  set textContent(v) { this.kids = [String(v)]; }
}

const byId = {};
let answer = states[0];
const sandbox = {
  document: {
    createElement: tag => new El(tag),
    getElementById: id => byId[id] || (byId[id] = new El("div")),
    querySelectorAll: () => [],
    activeElement: null, title: "",
  },
  location: {hash: "#queue"}, history: {replaceState() {}},
  fetch: async () => ({ok: true, json: async () => answer}),
  setInterval() {}, setTimeout, clearTimeout, Date, JSON, Math, console,
  encodeURIComponent, isNaN, Error, Object, Set, String, Array, Promise,
};
sandbox.window = {scrollY: 0, scrollTo() {}, addEventListener() {}};

// What the Queue tab shows: under each game's heading, its boxes, each with a title, rows and plain lines.
function queue() {
  const games = [];
  for (const el of byId.queue.kids) {
    if (!(el instanceof El)) continue;
    if (el.tagName === "H2") { games.push({game: el.textContent, sets: []}); continue; }
    if (!games.length || el.className !== "set") continue;
    const set = {title: "", rows: [], lines: []};
    for (const kid of el.kids) {
      if (!(kid instanceof El)) continue;
      if (kid.tagName === "H3") set.title = kid.textContent;
      else if (kid.className === "row") set.rows.push(kid.kids.map(k => k.textContent));
      else if (kid.className === "lockline") set.lines.push(kid.textContent);
    }
    games[games.length - 1].sets.push(set);
  }
  return games;
}

const settle = () => new Promise(done => setTimeout(done, 20));
(async () => {
  // The script's own names (load, data) are not on the sandbox: a line added to it hands load() out.
  vm.runInNewContext(script + "\n;globalThis.__load = load;", sandbox, {filename: "index.html"});
  await settle();
  const seen = [queue()];
  for (const later of states.slice(1)) {
    answer = later;
    await sandbox.__load(false);
    await settle();
    seen.push(queue());
  }
  console.log(JSON.stringify(seen));
})().catch(e => { console.error(String(e && e.stack || e)); process.exit(1); });
