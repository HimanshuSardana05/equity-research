/* Backtest of the trade logic, level by level (#levels). Data: pipeline/levels_backtest.py; levels: config/trade_levels.json.
   Uses $, esc, getJSON, dayName and go from page.html. */
(() => {
  "use strict";
  const css = `
.lv{display:grid;gap:var(--s4);grid-template-columns:minmax(0,1fr)}.lv h1,.lv h3{margin:0}.lv .card{display:grid;gap:12px;grid-template-columns:minmax(0,1fr);align-content:start}
.lv-2{display:grid;gap:var(--s4);grid-template-columns:minmax(0,1fr)}@media(min-width:900px){.lv-2{grid-template-columns:repeat(2,minmax(0,1fr))}}
.lv-r{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 10px;align-items:baseline;width:100%;text-align:left;background:none;border:1px solid transparent;border-radius:8px;padding:8px;color:inherit;font:inherit}
button.lv-r{cursor:pointer}button.lv-r:hover{background:var(--soft)}button.lv-r[aria-pressed=true]{border-color:var(--accent);background:color-mix(in srgb,var(--accent) 7%,transparent)}
.lv-r b{font-weight:600}.lv-r small{color:var(--muted);font-size:12px}.lv-v{font-family:var(--f-mono);white-space:nowrap}.lv-b{grid-column:1/-1;position:relative;height:14px;background:linear-gradient(var(--line),var(--line)) var(--z) 0/1px 100% no-repeat}
.lv-b i{position:absolute;top:1px;bottom:1px;min-width:2px;border-radius:3px;background:var(--c)}.lv-b u{position:absolute;top:-9px;height:10px;width:1px;background:var(--muted);opacity:.6}
.lv-d{font-size:12px;font-weight:600;padding:1px 7px;border-radius:99px;white-space:nowrap;margin-left:6px}
.lv svg{display:block;width:100%;overflow:visible;touch-action:pan-y}.lv svg text{fill:var(--muted);font-size:11px;font-family:var(--f-mono)}.lv svg .nm{fill:var(--ink);font-weight:600}
.lv-t{position:relative}.lv-t canvas{display:block;width:100%;touch-action:pan-y;cursor:pointer}.lv-tip{position:absolute;z-index:3;pointer-events:none;background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:8px;box-shadow:var(--shadow);padding:6px 9px;font-size:12px;line-height:1.5;white-space:nowrap}
.lv-l{display:grid;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:6px;max-height:420px;overflow:auto}.lv-l h4{grid-column:1/-1;margin:8px 0 0;font-size:12px;color:var(--muted);font-weight:600}
.lv-l a{display:flex;justify-content:space-between;gap:8px;padding:7px 9px;border:1px solid var(--line);border-radius:8px;color:var(--ink);text-decoration:none;font-size:13px}.lv-l a:hover{border-color:var(--accent)}.lv-l a>span:first-child{min-width:0}.lv-l a b{display:block;overflow:hidden;text-overflow:ellipsis}.lv-l small{color:var(--muted);font-size:11px;white-space:nowrap}
@media(min-width:900px){#lv-x{columns:2;column-gap:var(--s4)}#lv-x>*{break-inside:avoid}.lv-g{break-after:avoid}}.lv-g{font-size:12px;color:var(--muted);font-weight:600;margin:4px 8px -6px}.lv .kpis{grid-template-columns:repeat(auto-fit,minmax(104px,1fr))}`;
  const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);
  const KEY = "his.levels.bt", M = { by: "per", when: "all", n: 0 };
  try { const s = JSON.parse(localStorage.getItem(KEY) || "{}"); if (["per", "sum"].includes(s.by)) M.by = s.by; if (["all", "new"].includes(s.when)) M.when = s.when } catch (e) { }
  const abs = v => { v = Math.abs(v); return v >= 1e7 ? (v / 1e7).toFixed(2) + " cr" : v >= 1e5 ? (v / 1e5).toFixed(1) + " lakh" : Math.round(v).toLocaleString("en-IN") };
  const rs = v => (Math.round(v) > 0 ? "+" : Math.round(v) < 0 ? "−" : "") + "₹" + abs(v), col = v => v > 0 ? "var(--good)" : v < 0 ? "var(--bad)" : "var(--muted)";
  const seg = (id, label, o, v) => `<div class="seg" id="${id}" role="group" aria-label="${label}">${o.map(([k, t]) => `<button data-x="${k}" class="${k === v ? "on" : ""}" aria-pressed="${k === v}">${t}</button>`).join("")}</div>`;
  const val = s => { const [n, v] = s[M.when]; return M.by === "sum" ? v : n ? v / n : 0 };
  const chip = d => `<span class="lv-d ${Math.round(d) >= 0 ? "p-good" : "p-bad"}">${Math.round(d) >= 0 ? "▲" : "▼"} ₹${abs(d)}</span>`;
  // a bar from a to b on a shared scale; prev: a small tick joins it to the bar above
  const scale = vs => { const lo = Math.min(0, ...vs), hi = Math.max(0, ...vs), w = hi - lo || 1; return v => (v - lo) / w * 100 };
  const bar = (X, a, b, c, tick) => `<span class="lv-b" style="--z:${X(0)}%"><i style="left:${Math.min(X(a), X(b))}%;width:${Math.abs(X(b) - X(a))}%;--c:${c}"></i>${tick ? `<u style="left:${X(a)}%"></u>` : ""}</span>`;
  const nice = m => { const p = 10 ** Math.floor(Math.log10(m || 1)); return [1, 2, 2.5, 5, 10].map(k => k * p).find(k => k >= m) };
  const ticks = (lo, hi) => { const s = nice((hi - lo) / 4), o = []; for (let v = Math.ceil(lo / s) * s; v <= hi + 1e-9; v += s)o.push(Math.round(v)); return o };
  const tip = (box, html, x, y) => { let t = box.querySelector(".lv-tip"); if (!html) { if (t) t.remove(); return } if (!t) { t = document.createElement("div"); t.className = "lv-tip"; box.appendChild(t) } t.innerHTML = html; t.style.left = Math.max(0, Math.min(box.clientWidth - t.offsetWidth, x - t.offsetWidth / 2)) + "px"; t.style.top = Math.max(0, y - t.offsetHeight - 12) + "px" };
  const monthName = m => new Date(m + "-15").toLocaleDateString("en-IN", { month: "short", year: "numeric" });

  async function view() {
    const v = $("#view"); v.innerHTML = '<div class="empty">Loading the backtest…</div>'; let D;
    try { D = await getJSON("data/levels/levels.json") } catch (e) { v.innerHTML = '<div class="empty">The backtest appears after the next data update.</div>'; return }
    const here = () => location.hash.slice(1) === "levels"; if (!here()) return;
    const L = D.levels, last = L.at(-1), yrs = (Date.parse(D.as_of) - Date.parse(D.from)) / 31557600000, lev = () => L.find(l => l.n === M.n) || last; if (!L.some(l => l.n === M.n)) M.n = last.n;
    v.innerHTML = `<div class="lv"><div><h1>Backtest</h1><p class="muted" style="margin:4px 0 0">Every setup in all ${D.stocks} stocks, ₹1,00,000 in each trade, after live-market costs. <a href="#best">Best setups</a></p></div>
     <div class="row" style="flex-wrap:wrap;gap:8px">${seg("lv-by", "Measure", [["per", "₹ a trade"], ["sum", "₹ in total"]], M.by)}${seg("lv-w", "Period", [["all", "Since " + D.from.slice(0, 4)], ["new", "Since 2025"]], M.when)}</div>
     <div class="lv-2"><section class="card"><h3>Levels of knowledge</h3><div id="lv-a"></div></section><section class="card"><h3 id="lv-ct"></h3><div id="lv-c"></div></section></div>
     <section class="card"><h3 id="lv-kt"></h3><div class="kpis" id="lv-k"></div></section>
     <div class="lv-2"><section class="card"><h3>Total profit over time</h3><div class="lv-t" id="lv-t"></div><p class="note" style="margin:0">The rules were chosen after seeing this history. Only live trades test them.</p></section><section class="card"><h3 id="lv-yt"></h3><div class="lv-t" id="lv-y"></div></section></div>
     <section class="card"><h3 id="lv-dt"></h3><div class="lv-t" id="lv-d"></div></section>
     <section class="card"><div class="row between" style="flex-wrap:wrap;gap:8px"><h3>Day by day</h3><select id="lv-m" aria-label="Month"></select></div><div class="lv-l" id="lv-l"></div></section>
     <section class="card"><h3>Tried on level ${last.n}, left out</h3><div id="lv-x"></div></section>
     <details class="card"><summary style="cursor:pointer;font-weight:600">How to read this</summary><ul style="margin:0;padding-left:1.2em;line-height:1.6">
      <li>Live trades are the ones picked after a level's own date. Everything before that flatters the level.</li>
      <li>It uses today's Nifty 500 members. Stocks that failed and left the index are missing, which also flatters the results.</li>
      <li>Costs are ${D.costs.charges * 100}% a trade, limits fill only ${D.costs.through * 100}% past their price, and stops give away ${D.costs.slip * 100}%. Shorts need futures and are counted at the same size for comparison.</li>
      <li>The steps inside a level are added one after another, so their order affects each one's share. Open trades are counted at the last close, ${esc(dayName(D.as_of))}.</li></ul></details></div>`;
    const keep = () => { try { localStorage.setItem(KEY, JSON.stringify({ by: M.by, when: M.when })) } catch (e) { } };
    for (const [id, k] of [["lv-by", "by"], ["lv-w", "when"]]) $("#" + id).onclick = e => { const b = e.target.closest("button"); if (!b) return; M[k] = b.dataset.x; $("#" + id).querySelectorAll("button").forEach(x => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b) }); keep(); bars() };

    function bars() {
      const X = scale(L.map(val)), cur = lev(), i = L.indexOf(cur), prev = L[i - 1];
      $("#lv-a").innerHTML = L.map((l, j) => { const a = val(l); return `<button class="lv-r" data-n="${l.n}" aria-pressed="${l === cur}"><span><b>${l.n}. ${esc(l.name)}</b></span><span class="lv-v" style="color:${col(a)}">${rs(a)}${j ? chip(a - val(L[j - 1])) : ""}</span>${bar(X, 0, a, col(a))}</button>` }).join("");
      $("#lv-a").onclick = e => { const b = e.target.closest("[data-n]"); if (b) { M.n = +b.dataset.n; bars(); level(); $(`#lv-a [data-n="${M.n}"]`).focus({ preventScroll: true }) } };
      $("#lv-ct").textContent = prev ? `What changed in level ${cur.n}` : "Where it started";
      if (!prev) $("#lv-c").innerHTML = (cur.start || []).map(([a, b]) => `<div class="lv-r"><small>${esc(a)}</small><b>${esc(b)}</b></div>`).join("");
      else {
        const vs = [val(prev), ...cur.steps.map(val)], Y = scale(vs), row = (t, s, v, b) => `<div class="lv-r"><span><b>${t}</b>${s ? ` <small>${s}</small>` : ""}</span><span class="lv-v">${v}</span>${b}</div>`;
        $("#lv-c").innerHTML = row("Level " + prev.n, "", rs(vs[0]), bar(Y, 0, vs[0], "var(--muted)")) + cur.steps.map((s, k) => { const d = vs[k + 1] - vs[k]; return row(esc(s.name), esc(s.was) + " → " + esc(s.now), `<span style="color:${col(d)}">${rs(d)}</span>`, bar(Y, vs[k], vs[k + 1], col(d), true)) }).join("") + row("Level " + cur.n, "", rs(vs.at(-1)), bar(Y, 0, vs.at(-1), "var(--accent)"));
      }
      const base = val(last), T = D.tried.map(t => ({ ...t, d: val(t) - base })), Z = scale(T.map(t => t.d)); let g = "";
      $("#lv-x").innerHTML = T.map(t => `${t.g !== g ? `<div class="lv-g">${esc(g = t.g)}</div>` : ""}<div class="lv-r"><span>${esc(t.name)}</span><span class="lv-v" style="color:${col(t.d)}">${rs(t.d)}</span>${bar(Z, 0, t.d, col(t.d))}</div>`).join("");
    }

    const W = el => Math.max(280, el.clientWidth);
    function lines() {
      const el = $("#lv-t"), w = W(el), h = 240, pl = 58, pr = 58, pb = 22, C = L.map(l => { let s = 0; return l.months.map(x => s += x) }), all = C.flat(), lo = Math.min(0, ...all), hi = Math.max(0, ...all), n = D.months.length;
      const x = i => pl + (w - pl - pr) * i / (n - 1), y = v => 8 + (h - 8 - pb) * (1 - (v - lo) / (hi - lo)), cur = lev(), ends = L.map((l, j) => ({ l, y: y(C[j].at(-1)) })).sort((a, b) => a.y - b.y);
      ends.forEach((e, i) => { if (i) e.y = Math.max(e.y, ends[i - 1].y + 13) });
      const yr = D.months.map((m, i) => [m, i]).filter(([m]) => m.endsWith("-01") && +m.slice(0, 4) % (w < 520 ? 4 : 2) === 0);
      el.innerHTML = `<svg height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="Total profit of each level by month">${ticks(lo, hi).map(t => `<line x1="${pl}" x2="${w - pr}" y1="${y(t)}" y2="${y(t)}" stroke="var(--line)" stroke-width="${t ? 1 : 2}"/><text x="${pl - 6}" y="${y(t) + 4}" text-anchor="end">${t ? abs(t).replace(" lakh", "L").replace(" cr", "Cr").replace(/\.0+(?=\D)/, "").replace(/^/, t < 0 ? "−" : "") : "₹0"}</text>`).join("")}${yr.map(([m, i]) => `<text x="${x(i)}" y="${h - 5}" text-anchor="middle">${m.slice(0, 4)}</text>`).join("")}
       ${L.map((l, j) => [l, j]).sort((a, b) => (a[0] === cur) - (b[0] === cur)).map(([l, j]) => `<path d="M${C[j].map((v, i) => x(i).toFixed(1) + "," + y(v).toFixed(1)).join("L")}" fill="none" stroke="${l === cur ? "var(--accent)" : "var(--muted)"}" stroke-width="2" stroke-linejoin="round" opacity="${l === cur ? 1 : .55}"/>`).join("")}${ends.map(e => `<text class="${e.l === cur ? "nm" : ""}" x="${w - pr + 6}" y="${e.y + 4}">Level ${e.l.n}</text>`).join("")}<line id="lv-x1" y1="8" y2="${h - pb}" stroke="var(--muted)" visibility="hidden"/></svg>`;
      const mv = e => { const r = el.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, Math.round((e.clientX - r.left - pl) / (w - pl - pr) * (n - 1)))), q = $("#lv-x1"); q.setAttribute("x1", x(i)); q.setAttribute("x2", x(i)); q.setAttribute("visibility", "visible"); tip(el, `<b>${monthName(D.months[i])}</b><br>${L.map((l, j) => `Level ${l.n}: ${rs(C[j][i])}`).reverse().join("<br>")}`, x(i), 90) };
      el.onpointermove = el.onpointerdown = mv; el.onpointerleave = () => { tip(el); $("#lv-x1")?.setAttribute("visibility", "hidden") };
    }
    function years() {
      const el = $("#lv-y"), l = lev(), w = W(el), h = 240, pl = 8, pb = 22, R = l.years, lo = Math.min(0, ...R.map(r => r[1])), hi = Math.max(0, ...R.map(r => r[1])), y = v => 22 + (h - 22 - pb - 16) * (1 - (v - lo) / (hi - lo || 1)), s = (w - pl) / R.length, b = Math.min(38, s - 4);
      $("#lv-yt").textContent = `Level ${l.n}, year by year`;
      const sh = v => { const a = abs(v).replace(" lakh", "L").replace(" cr", "Cr"); return (v < 0 ? "−" : "") + (Math.abs(v) < 1e5 ? Math.round(Math.abs(v) / 1000) + "k" : a) };
      el.innerHTML = `<svg height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="Profit of level ${l.n} by year">${R.map(([q, v], i) => { const c = pl + s * i + s / 2, t = Math.min(y(0), y(v)), H = Math.max(2, Math.abs(y(v) - y(0))); return `<g data-i="${i}"><rect x="${pl + s * i}" y="0" width="${s}" height="${h}" fill="transparent"/><rect x="${c - b / 2}" y="${t}" width="${b}" height="${H}" rx="3" fill="${col(v)}"/><text x="${c}" y="${v < 0 ? t + H + 12 : t - 5}" text-anchor="middle" style="font-size:${s < 34 ? 9 : 11}px">${sh(v)}</text><text x="${c}" y="${h - 3}" text-anchor="middle">${w < 520 ? "’" + String(q).slice(2) : q}</text></g>` }).join("")}<line x1="${pl}" x2="${w}" y1="${y(0)}" y2="${y(0)}" stroke="var(--line)" stroke-width="2"/></svg>`;
      el.onpointermove = el.onpointerdown = e => { const g = e.target.closest("[data-i]"); if (g) { const i = +g.dataset.i; tip(el, `<b>${R[i][0]}</b> ${rs(R[i][1])}`, pl + s * i + s / 2, 50) } }; el.onpointerleave = () => tip(el);
    }
    function level() {
      const l = lev(), [n, sum, won] = l.all, need = l.peak * D.amount, lv = l.live;
      $("#lv-kt").textContent = `Level ${l.n}, since ${D.from.slice(0, 4)}`;
      $("#lv-k").innerHTML = [[n.toLocaleString("en-IN"), "trades"], [Math.round(won / n * 100) + "%", "made money"], ["₹" + abs(need), "most money needed at once"], [(sum < 0 ? "−" : "+") + Math.abs(sum / need / yrs * 100).toFixed(1) + "%", "a year on that money"], ["−₹" + abs(l.dip), "worst fall"], [lv[0] ? `<span style="color:${col(lv[1])};font-size:inherit">${rs(lv[1])}</span>` : "None yet", `live, ${lv[0]} trade${lv[0] === 1 ? "" : "s"} since ${dayName(l.date)}`]].map(([a, b]) => `<div class="kpi"><b>${a}</b><span>${b}</span></div>`).join("");
      lines(); years(); dots();
    }
    let R = null, pts = [], req = 0;
    async function dots() {
      const l = lev(), id = ++req; $("#lv-dt").textContent = `Every trade in level ${l.n}`; $("#lv-d").innerHTML = '<div class="empty">Loading trades…</div>'; $("#lv-l").innerHTML = ""; $("#lv-m").innerHTML = ""; R = null;
      let q; try { q = await getJSON(`data/levels/level${l.n}.json`) } catch (e) { if (id === req && here()) $("#lv-d").innerHTML = '<div class="empty">The trades did not load.</div>'; return }
      if (id !== req || !here()) return; R = q; plot();
      const ms = [...new Set(R.rows.map(r => R.days[r[1]].slice(0, 7)))].sort().reverse(); $("#lv-m").innerHTML = ms.map(m => `<option value="${m}">${monthName(m)}</option>`).join(""); $("#lv-m").onchange = month; month();
    }
    function plot() {
      const el = $("#lv-d"), w = W(el), h = 260, pl = 46, pb = 20, r = Math.max(2, window.devicePixelRatio || 1), F = R.rows.filter(t => t[3] !== "none" && t[3] !== "new"), top = F.reduce((a, t) => Math.max(a, Math.abs(t[4])), 1), lim = Math.min(top, 40000), n = R.days.length;
      el.innerHTML = `<canvas width="${w * r}" height="${h * r}" style="height:${h}px" role="img" aria-label="Profit or loss of every trade by date"></canvas>`;
      const c = el.firstChild.getContext("2d"), cs = getComputedStyle(document.documentElement), k = a => cs.getPropertyValue(a).trim(), x = i => pl + 4 + (w - pl - 10) * i / (n - 1), y = v => 8 + (h - 8 - pb) * (1 - (Math.max(-lim, Math.min(lim, v)) + lim) / (2 * lim)); c.scale(r, r);
      c.font = "11px " + (k("--f-mono") || "monospace"); c.textAlign = "right";
      for (const t of ticks(-lim, lim)) { c.fillStyle = k("--line"); c.fillRect(pl, y(t) - (t ? .5 : 1), w - pl, t ? 1 : 2); c.fillStyle = k("--muted"); c.fillText((t < 0 ? "−" : "") + (t ? Math.abs(t) / 1000 + "k" : "₹0"), pl - 6, y(t) + 4) }
      c.textAlign = "center"; let was = ""; R.days.forEach((d, i) => { const q = d.slice(0, 4); if (q !== was) { was = q; if (+q % (w < 520 ? 4 : 2) === 0) c.fillText(q, Math.max(pl + 12, Math.min(w - 16, x(i))), h - 4) } });
      c.globalAlpha = F.length > 3000 ? .35 : .75; pts = F.map(t => ({ t, x: x(t[1]), y: y(t[4]) })); for (const p of pts) { c.fillStyle = k(p.t[4] > 0 ? "--good" : "--bad"); c.beginPath(); c.arc(p.x, p.y, F.length > 3000 ? 1.8 : 3, 0, 7); c.fill() }
      let hit = null; const find = e => { const b = el.getBoundingClientRect(), X = e.clientX - b.left, Y = e.clientY - b.top; let q = null, m = 324; for (const p of pts) { const d = (p.x - X) ** 2 + (p.y - Y) ** 2; if (d < m) { m = d; q = p } } hit = q; tip(el, q && `<b>${esc(q.t[0])}</b> ${q.t[2] > 0 ? "long" : "short"}, ${dayName(R.days[q.t[1]])} ${R.days[q.t[1]].slice(0, 4)}<br><span style="color:${col(q.t[4])}">${rs(q.t[4])}</span>, ${q.t[5]} session${q.t[5] === 1 ? "" : "s"}`, q && q.x, q && q.y) };
      el.onpointermove = find; el.onpointerdown = find; el.onpointerleave = () => tip(el); el.onclick = () => { if (hit) { $("#lv-m").value = R.days[hit.t[1]].slice(0, 7); month() } };
    }
    const NAME = { new: "waiting", none: "not filled", open: "open" };
    function month() {
      const m = $("#lv-m").value, S = R.rows.filter(t => R.days[t[1]].startsWith(m)).reverse().sort((a, b) => b[1] - a[1]);
      $("#lv-l").innerHTML = S.map(t => { const off = t[3] === "new" || t[3] === "none"; return `<a href="#company-${encodeURIComponent(t[0].replace(/&/g, "-amp-"))}"><span><b>${esc(t[0])}</b><small><span style="color:${t[2] > 0 ? "var(--good)" : "var(--bad)"}">${t[2] > 0 ? "▲ long" : "▼ short"}</span> ${esc(dayName(R.days[t[1]]))}</small></span><span class="lv-v" style="color:${off ? "var(--muted)" : col(t[4])}">${off ? NAME[t[3]] : rs(t[4]) + (t[3] === "open" ? "*" : "")}</span></a>` }).join("") + (S.some(t => t[3] === "open") ? '<h4>* still open, at the last close</h4>' : ""); $("#lv-l").scrollTop = 0;
    }
    bars(); level();
    let wid = innerWidth; const rz = () => { if (!$("#lv-t")) { removeEventListener("resize", rz); return } if (innerWidth !== wid) { wid = innerWidth; lines(); years(); if (R) plot() } }; addEventListener("resize", rz);
  }
  window.HisLevels = { view };
})();
