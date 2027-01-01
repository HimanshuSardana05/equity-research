/* The daily PDF: Ranges, Surprises and Best setups as one big chart a page, notes under each chart.
   It opens the published site (branch "site") in a browser and uses the site's own drawing code, rules and data,
   so the charts always match the site and a new level of the trade logic shows up here without a change.

   node report/daily_pdf.js OUT.pdf [--date YYYY-MM-DD] [--max-ranges 30] [--drop SYM,SYM] [--quality 82]
   --date: stop with exit code 3 when the site's prices are not from that day (holiday, or the update has not finished).
   --drop: leave out the news line of these stocks (the headline search is by name, so read the printed news and drop wrong ones).
   --quality: JPEG quality of the charts; lower makes a smaller file (the mail connector takes about 7.5 MB).
   Prints one line of JSON: as_of, pages and the symbols in each part. */
"use strict";
const { execFileSync } = require("child_process"), fs = require("fs"), os = require("os"), path = require("path");
const { chromium } = require("playwright");
const args = process.argv.slice(2), opt = (k, d) => { const i = args.indexOf(k); return i < 0 ? d : args[i + 1] };
const OUT = args[0], DATE = opt("--date", null), MAX = +opt("--max-ranges", 30), DROP = (opt("--drop", "") || "").split(",").filter(Boolean), REPO = path.resolve(__dirname, "..");
if (!OUT || OUT.startsWith("--")) { console.error("usage: node report/daily_pdf.js OUT.pdf [--date YYYY-MM-DD] [--max-ranges 30]"); process.exit(2) }
const git = (...a) => execFileSync("git", ["-C", REPO, ...a], { maxBuffer: 1 << 28, stdio: ["ignore", "pipe", "pipe"] });
const TYPES = { html: "text/html", js: "text/javascript", json: "application/json", css: "text/css", png: "image/png" };

// the chart library the page asks unpkg for, from the npm registry (unpkg may be blocked where this runs)
function library(url) {
  const [, name, ver, file] = url.match(/unpkg\.com\/([^@/]+)@([^/]+)\/(.+)$/), dir = path.join(os.tmpdir(), `lib-${name}-${ver}`), f = path.join(dir, "package", file);
  if (!fs.existsSync(f)) { fs.mkdirSync(dir, { recursive: true }); execFileSync("npm", ["pack", `${name}@${ver}`, "--silent", "--pack-destination", dir], { cwd: dir });
    execFileSync("tar", ["-xzf", path.join(dir, fs.readdirSync(dir).find(x => x.endsWith(".tgz"))), "-C", dir]) }
  return fs.readFileSync(f);
}

// the same pictures in fewer bytes: about 8% smaller with every pixel unchanged, so the PDF fits the mail connector's limit
function pack(jpgs) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "jpg-")), lib = path.join(os.tmpdir(), "py-mozjpeg-1.3.3");
  try {
    if (!fs.existsSync(lib)) execFileSync("python3", ["-m", "pip", "install", "-q", "--no-deps", "--target", lib, "mozjpeg-lossless-optimization==1.3.3"], { stdio: "ignore" });
    jpgs.forEach((b, i) => fs.writeFileSync(path.join(dir, i + ".jpg"), b));
    execFileSync("python3", ["-c", "import sys,glob,mozjpeg_lossless_optimization as m\nfor f in glob.glob(sys.argv[1]+'/*.jpg'):\n d=open(f,'rb').read();o=m.optimize(d);open(f,'wb').write(o)", dir], { env: { ...process.env, PYTHONPATH: lib } });
    return jpgs.map((b, i) => fs.readFileSync(path.join(dir, i + ".jpg")));
  } catch (e) { console.error("charts not packed: " + e.message); return jpgs } finally { fs.rmSync(dir, { recursive: true, force: true }) }
}

// runs in the page: which charts go in, in order, with the words under each
async function plan(MAX) {
  const [R, SP, B, LV] = await Promise.all(["ranges", "surprises", "best", "levels/levels"].map(f => getJSON(`data/${f}.json`)));
  const pr = (x, p) => nf(p, x < 100 ? 2 : 0), sg = x => (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x * 100).toFixed(1) + "%", rup = x => (x < 0 ? "−" : "") + "₹" + Math.round(Math.abs(x)).toLocaleString("en-IN");
  const out = [], short = n => n.replace(/ (Ltd|Limited)\.?$/, "");
  // Ranges: new breaks first, then where two edges meet, then the closest to an edge
  const near = R.near || [], by = Object.fromEntries(near.map(x => [x.symbol, x])), seen = new Set(), cand = [];
  const side = e => `${e.edge === "top" ? "Top" : "Bottom"} of ${RNAME[e.kind].toLowerCase()}${e.to ? ", extended" : ""}`;
  const last = (await company(R.rows[0].symbol)).price.t.at(-2);
  const add = (sym, o) => { if (!seen.has(sym)) { seen.add(sym); cand.push({ sym, ...o, edges: (by[sym] || {}).edges || [] }) } };
  R.rows.filter(x => x.to && x.to >= last && (x.out === "up" || x.out === "down")).forEach(x => add(x.symbol, { row: x, tag: x.out === "up" ? "Broke up" : "Broke down", dir: x.out === "up" ? 1 : -1 }));
  near.filter(x => x.meet).sort((a, b) => a.meet.reduce((s, i) => s + a.edges[i].atr, 0) - b.meet.reduce((s, i) => s + b.edges[i].atr, 0)).forEach(x => add(x.symbol, { near: x, tag: "Two edges meet" }));
  const live = R.rows.filter(x => !x.to), end = x => Math.min(Math.abs(x.pos), Math.abs(1 - x.pos));
  live.filter(x => end(x) <= 0.2).sort((a, b) => end(a) - end(b)).forEach(x => add(x.symbol, { row: x, tag: x.pos > 0.5 ? "Near the top" : "Near the bottom" }));
  near.slice().sort((a, b) => a.edges[0].atr - b.edges[0].atr).forEach(x => add(x.symbol, { near: x, tag: side(x.edges[0]) }));
  for (const c of cand.slice(0, MAX)) {
    const x = c.row || c.near, cl = x.close, E = c.edges, notes = [];
    const band = (n, lo, hi) => { const d = ((cl < lo ? lo : cl > hi ? hi : cl) / cl - 1); notes.push(`${n} ₹${pr(cl, lo)}–${pr(cl, hi)} (${d ? sg(d) : "price is in it"})`) };
    if (c.row && !x.to) { band(`${RNAME[x.kind]} top`, ...x.top); band("bottom", ...x.bottom) } else if (c.row) notes.push(`${RNAME[x.kind]} broken on ${dayName(x.to)}`);
    E.filter(e => !(c.row && sameRange(e, c.row))).slice(0, 2).forEach(e => band(side(e), e.lo, e.hi));
    out.push({ part: "Ranges", sym: c.sym, name: short(x.name), close: cl, tag: c.tag, dir: c.dir || 0, notes, row: c.row || null,
      edges: c.row && x.to ? [...E, { kind: x.kind, from: x.from, found: x.found, to: x.to, lo: x.bottom[0], hi: x.top[1] }] : E });  // a broken range is carried on too
  }
  // Surprises of the latest session
  const ses = (SP.sessions || [])[0];
  SP.picks.filter(x => x.date === ses || (x.state === "fresh" && x.date >= ses)).sort((a, b) => b.score - a.score).filter((x, i, a) => a.findIndex(y => y.symbol === x.symbol) === i)
    .forEach(x => out.push({ part: "Surprises", sym: x.symbol, name: x.short, close: x.last ?? x.close, tag: x.state === "fresh" ? "Not traded yet" : sg(x.ret), dir: x.state === "fresh" ? 0 : Math.sign(x.ret),
      notes: [x.state === "fresh" ? "Came out after the close" : `${SP.types[x.type]} · ${x.volx >= 10 ? Math.round(x.volx) : x.volx.toFixed(1)}x volume${x.record ? " · " + x.record : ""}`], links: x.links.slice(0, 1).filter(l => safeUrl(l.url)), mark: x.state === "traded" ? { date: x.date, dir: x.ret, text: "" } : null }));
  // Best setups: what can still be bought, then what is running
  const order = { new: 0, part: 1, run: 2 }, px = p => "₹" + p.toLocaleString("en-IN", { maximumFractionDigits: 2 }), S0 = B.picks.map(x => ({ x, s: bestState(x, B.rules, 100000) }));
  S0.filter(q => q.s.k in order).sort((a, b) => order[a.s.k] - order[b.s.k] || (a.x.date < b.x.date ? 1 : -1)).forEach(({ x, s }) => {
    const hit = k => s.q && s.q.fills.some(f => f.k === k), dup = B.picks.find(y => y.sym === x.sym && y.date < x.date);
    const notes = [`Buy ${px(x.e[0])}${hit(0) ? " (filled)" : ""} and ${px(x.e[1])}${hit(1) ? " (filled)" : ""}, stop ${px(x.sl)}, target ${px(s.target)}${s.pnl != null ? ` · Now ${rup(s.pnl)} on ₹1 lakh` : ""}${x.due ? ` · Results due ${dayName(x.due)}` : ""}${dup ? ` · Also picked ${dayName(dup.date)}, hold only one` : ""}`];
    out.push({ part: "Setups", sym: x.sym, name: short(x.name), close: x.last, tag: s.k === "run" ? "Running" : s.t, dir: 1, notes, best: { x, target: s.target, fills: [0, 1].map(k => !!hit(k)) } }) });
  // the newest headline of the last two days that names the company, for the charts that have none yet
  const from = new Date(Date.parse(R.as_of) - 864e5).toISOString().slice(0, 10), dull = /share price|stock price|52[- ]week|stocks? to (buy|watch)|top picks|best .*stocks|fundamental check|technical|price target today|live updates|\bvs\b|moving average|DMA|stocks? (in focus|that)|among|check (out|here)|F&O|option|\bhost|analyst meet|schedule/i;
  for (const x of out.filter(x => !x.links)) {
    let w; try { w = await getJSON("data/news/" + x.sym.replace(/&/g, "_") + ".json") } catch (e) { continue }
    const full = short(x.name).toLowerCase(), one = full.split(/[ ,]/)[0], names = [x.sym.toLowerCase(), full, full.split(" ").slice(0, 2).join(" ")];
    const ok = l => l.d.slice(0, 10) >= from && safeUrl(l.url) && !dull.test(l.t) && (names.some(n => l.t.toLowerCase().includes(n)) || (one.length > 5 && !/^(indian?|bharat|national|global|godrej|aditya|reliance|hindustan)$/.test(one) && l.t.toLowerCase().includes(one)));
    const l = w.items.filter(ok).sort((a, b) => (a.theme === "Other") - (b.theme === "Other") || (a.d < b.d ? 1 : -1))[0]; if (l) x.links = [l];
  }
  const levels = LV.levels.map(l => ({ n: l.n, name: l.name, per: l.all[0] ? l.all[1] / l.all[0] : 0, trades: l.all[0], steps: (l.steps || []).map(s => Array.isArray(s) ? s[0] : s.name) }));
  return { as_of: R.as_of, day: dayName(R.as_of), total: { Ranges: seen.size }, out, levels, version: B.rules.version,
    picks: S0.map(({ x, s }) => ({ sym: x.sym, date: dayName(x.date), t: s.t, pnl: s.pnl ?? null })) };
}

// runs in the page: draws one chart in a fixed box on top of the page
async function draw(x) {
  clearCharts(); document.querySelectorAll("#rp").forEach(e => e.remove());
  const el = document.createElement("div"); el.id = "rp"; el.className = "chart"; el.style.cssText = "position:fixed;left:0;top:0;width:1180px;height:700px;z-index:9999;background:#fff;border:0;border-radius:0;margin:0"; document.body.appendChild(el);
  const c = await company(x.sym); delete S.cache[x.sym];
  if (x.part === "Setups") { const b = x.best;
    levelChart(el, c, { date: b.x.date, dir: 1, text: "", color: "--good" }, { bars: feedBars(c), lines: [{ p: b.target, color: "--good", title: "Target" }, ...[0, 1].map(k => ({ p: b.x.e[k], color: "--accent", title: `Buy ${k + 1}${b.fills[k] ? " ✓" : ""}` })), { p: b.x.sl, color: "--bad", title: "Stop" }], trade: { date: b.x.date, entry: (b.x.e[0] + b.x.e[1]) / 2, stop: b.x.sl, target: b.target } });
  } else if (x.part === "Ranges") { const IX = candleIndex(c.price), N = candleData(c.price).length, r = x.row, n = N - (IX[r ? r.from : x.edges.map(e => e.from).sort()[0]] ?? 0);
    levelChart(el, c, null, { bars: Math.max(60, r ? Math.min(n + 10, 220) : Math.min(n + 10, 150)), range: r, edges: x.edges.length ? x.edges : null });
  } else levelChart(el, c, x.mark, { bars: feedBars(c) });
  for (let i = 0; i < 8; i++) await new Promise(r => requestAnimationFrame(r));
  return { zones: el.querySelectorAll(".zone").length, swings: el.querySelectorAll(".sw").length, ranges: el.querySelectorAll(".rngs g").length, bars: c.price.t.at(-1) };
}

const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
function html(P, shots) {
  const col = d => d > 0 ? "#0a7d4b" : d < 0 ? "#c0322b" : "#4a5568", parts = ["Ranges", "Surprises", "Setups"], rup = v => (v > 0 ? "+" : v < 0 ? "−" : "") + "₹" + Math.round(Math.abs(v)).toLocaleString("en-IN");
  const pages = P.out.map((x, i) => `<section id="p${i}"><header><b>${esc(x.sym)}</b> <span>${esc(x.name)}</span><em style="color:${col(x.dir)}">${esc(x.tag)}</em><i>${x.part}</i></header><img src="${shots[i]}">
    <footer>${(x.links || []).map(l => `<p><a href="${esc(l.url)}">${esc(l.t)}</a> <small>${esc(l.src)}</small></p>`).join("")}${x.part === "Ranges" ? `<p>₹${x.close.toLocaleString("en-IN")} · ${x.notes.map(esc).join(" · ")}</p>` : x.notes.map(n => `<p>${esc(n)}</p>`).join("")}</footer></section>`).join("");
  const index = `<section class="ix"><h1>${esc(P.day)} ${P.as_of.slice(0, 4)}</h1>${parts.map(k => { const L = P.out.map((x, i) => ({ x, i })).filter(q => q.x.part === k), all = P.total[k]; return `<h2>${k} <small>${all > L.length ? `${L.length} of ${all}` : L.length}</small></h2><div class="ch">${L.map(({ x, i }) => `<a href="#p${i}"><b>${esc(x.sym)}</b> <span style="color:${col(x.dir)}">${esc(x.tag)}</span></a>`).join("") || "<span>None today</span>"}</div>` }).join("")}
    <p class="k">R, S and 5m: zones. SH, SL: swing levels. Blue bands: ranges, carried on to the right when extended. Dotted lines: pivots. Research only, not advice.</p></section>`;
  const vs = P.levels.map(l => l.per), lo = Math.min(0, ...vs), hi = Math.max(0, ...vs), W = 1000, n = P.levels.length, bw = Math.min(150, W / n * 0.5), Y = v => 40 + (hi - v) / ((hi - lo) || 1) * 210;
  const evo = `<section class="ix"><h1>Trade logic, level by level</h1><svg viewBox="0 0 ${W} ${320 + 17 * Math.min(6, Math.max(...P.levels.map(l => l.steps.length)))}">${P.levels.map((l, i) => { const x = W / n * (i + .5), a = Y(Math.max(0, l.per)), b = Y(Math.min(0, l.per)), c = col(l.per);
    return `<rect x="${x - bw / 2}" y="${a}" width="${bw}" height="${Math.max(2, b - a)}" rx="4" fill="${c}"/><text x="${x}" y="${l.per < 0 ? b + 20 : a - 9}" fill="${c}" font-weight="700">${rup(l.per)}</text><text x="${x}" y="310" font-weight="600">${l.n}. ${esc(l.name)}</text>${l.steps.slice(0, 6).map((t, k) => `<text class="s" x="${x}" y="${330 + k * 17}">${esc(t)}</text>`).join("")}` }).join("")}<line x1="0" x2="${W}" y1="${Y(0)}" y2="${Y(0)}" stroke="#9aa5b5"/></svg>
    <p class="k">Average per ₹1 lakh trade since 2016, after costs. Rules were chosen after seeing this history.</p><h2>Every pick so far</h2><div class="ch">${P.picks.map(q => `<span><b>${esc(q.sym)}</b> ${esc(q.date)} · ${esc(q.t)}${q.pnl == null ? "" : ` <b style="color:${col(q.pnl)}">${rup(q.pnl)}</b>`}</span>`).join("")}</div></section>`;
  return `<!doctype html><meta charset="utf-8"><title>Trade setups ${P.as_of}</title><style>@page{size:A4 landscape;margin:0}*{box-sizing:border-box}body{margin:0;font:14px/1.4 "IBM Plex Sans",Arial,sans-serif;color:#131b2b}
  section{width:297mm;height:209.5mm;padding:6mm 7mm 5mm;break-after:page;overflow:hidden;display:flex;flex-direction:column}section:last-child{break-after:auto}
  header{display:flex;align-items:baseline;gap:10px;font-size:15px;color:#5b6678;height:9mm}header b{font-size:21px;color:#131b2b}header em{font-style:normal;font-weight:700;font-size:17px}header i{margin-left:auto;font-style:normal}
  img{width:100%;display:block}footer{margin-top:2mm}footer p{margin:0 0 2px}footer a{color:#131b2b;font-weight:600}small{color:#5b6678;font-weight:400}
  h1{font-size:26px;margin:2mm 0}h2{font-size:17px;margin:5mm 0 2mm}.ch{display:flex;flex-wrap:wrap;gap:6px}.ch>*{border:1px solid #d5dbe5;border-radius:6px;padding:3px 9px;color:#131b2b;text-decoration:none;font-size:13px}.k{color:#5b6678;margin:5mm 0 0}svg{width:100%}svg text{text-anchor:middle;font-size:16px;fill:#131b2b}svg .s{font-size:13px;fill:#5b6678}</style>${index}${pages}${evo}`;
}

(async () => {
  try { git("fetch", "-q", "--depth=1", "origin", "+site:refs/remotes/origin/site") } catch (e) { console.error("could not fetch the site branch: " + e.stderr); process.exit(1) }
  const as_of = JSON.parse(git("show", "origin/site:data/ranges.json")).as_of;
  if (DATE && as_of !== DATE) { console.error(`the site has prices of ${as_of}, not ${DATE}`); process.exit(3) }
  const br = await chromium.launch();
  try {
    const page = await br.newPage({ viewport: { width: 1180, height: 900 }, deviceScaleFactor: 2, colorScheme: "light" }), errs = [];
    page.on("pageerror", e => errs.push(e.message));
    await page.route("**/*", r => { const u = new URL(r.request().url());
      if (u.hostname === "report.local") { const p = decodeURIComponent(u.pathname.slice(1)) || "index.html"; try { return r.fulfill({ body: git("show", "origin/site:" + p), contentType: TYPES[p.split(".").pop()] || "application/octet-stream" }) } catch (e) { return r.fulfill({ status: 404, body: "" }) } }
      if (u.hostname === "unpkg.com") return r.fulfill({ body: library(u.href), contentType: TYPES.js });
      if (/(^|\.)(googleapis|gstatic)\.com$/.test(u.hostname)) return r.continue();
      return r.abort() });
    await page.goto("http://report.local/#method", { waitUntil: "load", timeout: 60000 });
    await page.evaluate(() => document.fonts.ready.then(() => 0));
    const P = await page.evaluate(plan, MAX); P.out.forEach(x => { if (DROP.includes(x.sym) && x.part !== "Surprises") delete x.links });
    const shots = [], bare = [];
    for (const x of P.out) {
      const d = await page.evaluate(draw, x); if (!d.zones && !d.swings) bare.push(x.sym); if (d.bars !== P.as_of) errs.push(`${x.sym} ends on ${d.bars}`);
      shots.push(await page.locator("#rp").screenshot({ type: "jpeg", quality: +opt("--quality", 82) }));
    }
    if (errs.length) console.error("page errors: " + [...new Set(errs)].join("; "));
    const pdf = await br.newPage(); await pdf.setContent(html(P, pack(shots).map(b => "data:image/jpeg;base64," + b.toString("base64"))), { waitUntil: "load" });
    fs.mkdirSync(path.dirname(path.resolve(OUT)), { recursive: true });
    await pdf.pdf({ path: OUT, preferCSSPageSize: true, printBackground: true });
    const syms = k => P.out.filter(x => x.part === k).map(x => `${x.sym} (${x.tag})`);
    console.log(JSON.stringify({ as_of: P.as_of, pages: P.out.length + 2, mb: +(fs.statSync(OUT).size / 1e6).toFixed(1), ranges: syms("Ranges"), ranges_all: P.total.Ranges, surprises: syms("Surprises"), setups: syms("Setups"), news: P.out.filter((x, i, a) => x.links && x.links[0] && a.findIndex(y => y.sym === x.sym) === i).map(x => ({ part: x.part, sym: x.sym, tag: x.tag, t: x.links[0].t, src: x.links[0].src, url: x.links[0].url })), no_levels: bare }));
  } finally { await br.close() }
})().catch(e => { console.error(e); process.exit(1) });
