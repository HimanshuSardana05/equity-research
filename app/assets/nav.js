/* The five sections and their pages: one navigation for the research desk (page.html) and the Zones page. */
(() => {
  "use strict";
  // [name, icon path, [[page, label], ...]]; the first page opens when the section is tapped
  const NAV = [
    ["Charts", "M7 4v4M7 16v4M5 8h4v8H5zM17 3v5M17 14v6M15 8h4v6h-4z", [["charts", "At a level"], ["best", "Best setups"], ["levels", "Backtest"], ["setups", "Setups"], ["surprises", "Surprises"], ["ranges", "Ranges"], ["zones.html", "Zones"]]],
    ["Movers", "M4 17l6-6 4 4 6-8M15 7h5v5", [["today", "Movers"], ["news", "Filings"]]],
    ["Company", "M5 21V4h9v17M14 9h5v12M3 21h18M8 8h3M8 12h3M8 16h3", [["company", "Chart"], ["scrip", "News"], ["sector", "Peers"]]],
    ["Screen", "M4 5h16l-6 8v6l-4 2v-8z", [["screen", "Screen"], ["factors", "Compare factors"]]],
    ["More", "M5 12h.01M12 12h.01M19 12h.01", [["notes", "Notes"], ["backtest", "Candle backtest"], ["research", "Research"], ["explore", "Explorer"], ["method", "Method"]]]];
  const label = { ...Object.fromEntries(NAV.flatMap(g => g[2])), charts: "Charts", company: "Company" };
  const st = document.createElement("style");
  st.textContent = `
:root{--head:#0b1530}
header.mast{background:var(--head);border-bottom:0;color:#fff}body::before{background:var(--head)}
.mast .brand{color:#fff}.mast .brand small{color:#a9b8d0}
.mast .search input{background:rgba(255,255,255,.1);border-color:rgba(255,255,255,.18);color:#fff;border-radius:999px;padding:8px 14px}.mast .search input::placeholder{color:#a9b8d0}
.mast .sugg{color:var(--ink);border-radius:var(--r)}.mast .sugg div{padding:10px 12px}
.mast #selco{background:rgba(255,255,255,.12);color:#dfe7f4}
.mast nav.tabs{order:0;flex:0 1 auto;gap:4px;margin:0 auto 0 12px}
.mast nav.tabs a{display:flex;align-items:center;gap:7px;padding:8px 12px;color:#b9c6db;border-radius:8px}.mast nav.tabs a:hover{background:rgba(255,255,255,.08);color:#fff}.mast nav.tabs a.on{background:rgba(255,255,255,.14);color:#fff}
nav.tabs svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;flex:none}nav.tabs a:last-child svg{stroke-width:3}
.mast .subtabs{display:flex;flex-wrap:nowrap;gap:4px;padding-block:0;overflow-x:auto;scrollbar-width:none;background:var(--panel);max-width:none;border-bottom:1px solid var(--line);padding-left:max(16px,calc((100vw - 1440px)/2 + 16px),env(safe-area-inset-left,0px))}
.subtabs::-webkit-scrollbar{display:none}
.subtabs a{padding:11px 12px 9px;color:var(--muted);text-decoration:none;font-weight:500;white-space:nowrap;border-bottom:2px solid transparent}.subtabs a:hover{color:var(--ink)}
.subtabs a.on{color:var(--ink);font-weight:600;border-color:var(--accent)}
@media (max-width:760px){
  /* the five sections sit at the bottom, within reach of the thumb */
  .mast .wrap:first-child{flex-wrap:nowrap;gap:10px;padding-block:8px}
  .bn{display:none}.mast .search{flex:1 1 auto;margin:0;order:0}.mast .search input{padding:8px 14px}
  .mast nav.tabs{position:fixed;left:0;right:0;bottom:0;z-index:50;margin:0;display:grid;grid-template-columns:repeat(5,1fr);gap:0;background:var(--panel);border-top:1px solid var(--line);padding:4px 4px calc(4px + env(safe-area-inset-bottom,0px));overflow:visible}
  .mast nav.tabs a{flex-direction:column;gap:2px;padding:6px 2px;font-size:11px;font-weight:600;color:var(--muted);min-height:48px;justify-content:center}.mast nav.tabs a svg{width:22px;height:22px}
  .mast nav.tabs a.on{background:none;color:var(--accent)}
  .subtabs a{font-size:14px}
  body{padding-bottom:64px}
  body.fs-on nav.tabs{display:none!important}
  .ac-fab{bottom:calc(74px + env(safe-area-inset-bottom,0px))!important;padding:13px!important}.ac-fab span{display:none}
  .hn-fab{bottom:calc(74px + env(safe-area-inset-bottom,0px))!important;width:44px!important;height:44px!important}
}`;
  document.head.appendChild(st);
  // page: the open page's key; base: "./" from a separate page such as zones.html
  function draw(page, base = "") {
    const href = v => v.endsWith(".html") ? v : base + "#" + v, open = NAV.find(g => g[2].some(p => p[0] === page)) || NAV[0];
    document.getElementById("tabs").innerHTML = NAV.map(g => `<a href="${href(g[2][0][0])}"${g === open ? ' class="on" aria-current="true"' : ""}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${g[1]}"/></svg><span>${g[0]}</span></a>`).join("");
    const sub = document.getElementById("subtabs");
    sub.innerHTML = open[2].map(([v, l]) => `<a href="${href(v)}" data-v="${v}"${v === page ? ' class="on" aria-current="page"' : ""}>${l}</a>`).join("");
  }
  window.HisNav = { draw, label };
})();
