/* ================================================================== COT tab  (#cot/<date>/<market>)
   Commitments of Traders, read the Larry Williams way. Data: data/cot/index.json, weeks/<date>.json, markets/<id>.json
   (built weekly by cot/build.py). Uses the page's helpers: $, J, fd, esc, num, pct, fmtPx, sortRows, datePicker, dateBtn. */
const COT = { major: true, group: "", q: "", sort: { k: "score", d: -1 }, range: 156, sel: null };
const COT_HI = 80, COT_LO = 20;
const cotDay = iso => ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"][new Date(iso + "T12:00:00Z").getUTCDay()];
const cotStatus = s => s == null ? null : s === "W" ? "Waiting for price" : s === "N" ? "No price data" : s === "T0" ? "Triggered this week"
  : s[0] === "T" ? `Triggered ${s.slice(1)} wk${s.slice(1) === "1" ? "" : "s"} ago` : s;
const cotBias = s => s >= 5 ? "Strong bullish" : s >= 3 ? "Bullish" : s >= 1 ? "Leaning bullish" : s <= -5 ? "Strong bearish" : s <= -3 ? "Bearish" : s <= -1 ? "Leaning bearish" : "Neutral";
const cotCol = s => s >= 3 ? "var(--up)" : s >= 1 ? "#7fcfc6" : s <= -3 ? "var(--down)" : s <= -1 ? "#f19b99" : "var(--muted)";
const cotIdx = (v, rev) => v == null ? '<span class="muted">–</span>'
  : `<span style="color:${(rev ? v <= COT_LO : v >= COT_HI) ? "var(--up)" : (rev ? v >= COT_HI : v <= COT_LO) ? "var(--down)" : "var(--text)"};font-weight:${v >= COT_HI || v <= COT_LO ? 700 : 400}">${Math.round(v)}</span>`;
const cotPill = r => `<span class="pill" style="background:${cotCol(r.score)}22;color:${cotCol(r.score)}" data-tip="${esc(cotWhy(r).join("<br>") || "No points either way")}">${cotBias(r.score)} ${r.score > 0 ? "+" : ""}${r.score}</span>`;
const cotNet = (v, who) => v == null ? "" : `${who} net ${v >= 0 ? "LONG" : "SHORT"} ${Math.abs(Math.round(v)).toLocaleString()} contracts`;
function cotTipH(r){ return esc(`<b>Hedgers (commercials)</b><br>${cotNet(r.cnet, "Now")}<br>26w ${r.c26 ?? "–"} = ${r.c26 ?? "–"}% of the way from their most short (0) to their most long (100) of the last 26 weeks<br>3y ${r.c156 ?? "–"} = the same over 3 years<br>80+ = bullish, 20 or less = bearish`); }
function cotTipC(r){ return esc(`<b>Crowd</b> – same 0–100 scale vs their own last 26 weeks, read in reverse<br>Funds ${r.s26 ?? "–"}: ${cotNet(r.snet, "") || "–"}<br>Public ${r.n26 ?? "–"}: ${cotNet(r.nnet, "") || "–"}<br>20 or less = near their most short = bullish; 80+ = near their most long = bearish`); }
const cotK = v => v == null ? "–" : Math.abs(v) >= 1e6 ? (v / 1e6).toFixed(2) + "M" : Math.abs(v) >= 1e4 ? (v / 1e3).toFixed(1) + "k" : Math.round(v).toLocaleString();
const cotTrig = st => (st || "").startsWith("Triggered");

/* the bias score, explained (same points as cot/build.py) */
function cotWhy(r){
  const w = [], c = r.c26;
  if(c != null){ const p = c >= 90 ? 3 : c >= COT_HI ? 2 : c >= 65 ? 1 : c <= 10 ? -3 : c <= COT_LO ? -2 : c <= 35 ? -1 : 0;
    if(p) w.push(`Commercials COT ${Math.round(c)} (${p > 0 ? "+" : ""}${p})`); }
  for(const [k, l, rev] of [["c156","Commercials 3-year",0],["s26","Large specs (funds)",1],["n26","Small specs (public)",1],["lev26","Leveraged funds",1]]){
    const v = r[k]; if(v == null) continue; let p = v >= COT_HI ? 1 : v <= COT_LO ? -1 : 0; if(rev) p = -p;
    if(p) w.push(`${l} ${Math.round(v)} (${p > 0 ? "+" : ""}${p})`); }
  if(r.cchg4 != null && r.chg4 != null){ if(r.cchg4 > 0 && r.chg4 < -2) w.push("Commercials buying into falling prices (+1)");
    else if(r.cchg4 < 0 && r.chg4 > 2) w.push("Commercials selling into rising prices (-1)"); }
  return w;
}
/* what Larry Williams would say (same wording as the e-mail) */
function cotSays(r, m){
  const c = r.c26, st = r.status, lv = r.lvl != null ? fmtPx(r.lvl) : null; let t;
  if(r.setup === "LONG"){
    t = r.one ? `One-sided market: commercials are as long as they've been in 6 months (COT ${Math.round(c)}) while funds and the public are heavily short. This is the classic Williams bullish setup.`
              : `Commercials are unusually long (COT ${Math.round(c)}) – the bullish ingredient Williams looks for.`;
    if(cotTrig(st)) t += " Price has confirmed (weekly close above the prior week's high) – this is the kind of trade he takes, with a stop under the recent swing low.";
    else if(st === "Waiting for price") t += (lv ? ` Price hasn't turned yet. He would wait for a weekly close above ${lv}` : " Price hasn't turned yet – wait for it") + "; commercials are often early.";
    if((r.chg4 || 0) < -6) t += " Price is still falling hard – don't catch the falling knife.";
  } else if(r.setup === "SHORT"){
    t = r.one ? `One-sided market: commercials are as short as they've been in 6 months (COT ${Math.round(c)}) while funds and the public are heavily long. This is the classic Williams bearish setup.`
              : `Commercials are unusually short (COT ${Math.round(c)}) – the bearish ingredient Williams looks for.`;
    if(cotTrig(st)) t += " Price has confirmed (weekly close below the prior week's low) – this is the kind of trade he takes, with a stop above the recent swing high.";
    else if(st === "Waiting for price") t += (lv ? ` Price hasn't turned yet. He would wait for a weekly close below ${lv}` : " Price hasn't turned yet – wait for it") + "; commercials are often early.";
    if((r.chg4 || 0) > 6) t += " Price is still rising strongly – don't fight it until it turns.";
  } else if(c == null) t = "Not enough history for a COT Index yet.";
  else if(c >= 65) t = `Commercials lean long (COT ${Math.round(c)}) but are not at an extreme. Watchlist only – no Williams setup yet.`;
  else if(c <= 35) t = `Commercials lean short (COT ${Math.round(c)}) but are not at an extreme. Watchlist only – no Williams setup yet.`;
  else t = `Commercials are mid-range (COT ${Math.round(c)}). No COT edge – Williams would ignore COT here.`;
  if(m && m.group === "Equities"){
    t += " Stock-index caution: here the 'commercials' are mostly dealers and portfolio hedgers, so the signal is weaker than in commodities";
    t += r.lev26 != null ? `; leveraged funds (hedge funds/CTAs) are at ${Math.round(r.lev26)} on their own index${r.lev26 >= COT_HI ? " – crowded long, a contrarian warning." : r.lev26 <= COT_LO ? " – crowded short, which can fuel a squeeze higher." : "."}` : ".";
  }
  return t;
}
/* "Natural Gas (NG · NYMEX)" - symbol links to TradingView; followed by its exchange */
function cotLabel(m, opt = {}){
  const ex = m.ex || "";
  const tag = m.sym ? (m.tv ? `<a href="https://www.tradingview.com/chart/?symbol=${encodeURIComponent(m.tv)}" target="_blank" rel="noopener" class="cotsym" data-tip="Open ${esc(m.tv)} on TradingView (type ${esc(m.sym)}1! in TradingView)" onclick="event.stopPropagation()">${esc(m.sym)}</a>` : esc(m.sym)) + (ex ? " · " + esc(ex) : "")
                    : ex ? esc(ex) : "";
  return `${opt.bold === false ? esc(m.name) : `<b>${esc(m.name)}</b>`}${tag ? ` <span class="muted" style="font-weight:400">(${tag})</span>` : ""}`;
}
const cotLabelTxt = m => m.name + (m.sym ? ` (${m.sym}${m.ex ? " · " + m.ex : ""})` : m.ex ? ` (${m.ex})` : "");
const cotTrigAgo = st => !st || !st.startsWith("Triggered") ? null : st === "Triggered this week" ? 0 : +st.split(" ")[1];
/* the plain-English action for a setup */
function cotAction(r){
  if(!r.setup) return null;
  const L = r.setup === "LONG", ago = cotTrigAgo(r.status), strong = Math.abs(r.score) >= 3;
  if(r.status === "No price data") return { k: "nopx", tag: "No price data", txt: "No price feed for this market – check the chart yourself." };
  const e = r.m ? cotEdge(r.m, L ? "long" : "short") : null;
  if(e && e.d <= -5 && e.n >= 10) return { k: "weak", tag: "Weak history",
    txt: `${ago != null ? "Price confirmed, but in" : "In"} this market these signals were right only ${e.win}% of the time vs ${e.base}% for a normal week – skip.` };
  if(ago != null && ago <= 2 && strong) return { k: "take", tag: `${L ? "Buy" : "Sell"} candidate`,
    txt: `Price confirmed ${ago === 0 ? "this week" : ago === 1 ? "last week" : "2 weeks ago"}. ${L ? "Stop under the recent swing low." : "Stop above the recent swing high."}` };
  if(ago != null && ago <= 2) return { k: "weak", tag: "Mild", txt: "Price confirmed, but the bias is only mild – lower conviction." };
  if(ago != null) return { k: "late", tag: "Late", txt: `Confirmed ${ago} weeks ago – already moving. Wait for a pullback or the next signal.` };
  return { k: "watch", tag: "Watch", txt: r.lvl != null ? `${L ? "Buy" : "Sell"} only on a weekly close ${L ? "above" : "below"} ${fmtPx(r.lvl)}.` : "Wait for price to turn." };
}
const COT_ACT_STYLE = { take: "background:#f5c54233;color:var(--gold)", watch: "background:#4c9ffe22;color:var(--accent)", late: "background:#8794a322;color:var(--muted)",
  weak: "background:#8794a322;color:var(--muted)", nopx: "background:#8794a322;color:var(--muted)" };
const cotActPill = a => a ? `<span class="pill" style="${COT_ACT_STYLE[a.k]}">${esc(a.tag)}</span>` : "";
/* how this market's own past signals did 8 weeks later vs a normal week */
function cotEdge(m, side){
  const st = (m && m.stats) || {}, t = st[side + "_trig"] || {}, s = st[side + "_setup"] || {}, b = (st.base || {}).up8;
  if(b == null || (!t.n8 && !s.n8)) return null;
  const base = side === "long" ? b : 100 - b, x = t.n8 ? t : s;
  return { win: Math.round(x.win8), base: Math.round(base), d: Math.round(x.win8 - base), n: x.n8, kind: t.n8 ? "triggered" : "setup", t, s };
}
function cotHist(m, side){
  const e = cotEdge(m, side); if(!e) return '<span class="muted">–</span>';
  const c = e.d >= 5 ? "up" : e.d <= -5 ? "down" : "muted";
  const tip = `How this market's past ${side} signals did 8 weeks later (since 2006):<br>Triggered: ${e.t.n8 ? Math.round(e.t.win8) + "% right, avg " + pct(e.t.avg8, 1) + ", " + e.t.n8 + " signals" : "–"}<br>Setup only: ${e.s.n8 ? Math.round(e.s.win8) + "% right, avg " + pct(e.s.avg8, 1) + ", " + e.s.n8 + " signals" : "–"}<br>A normal week: ${e.base}%<br><b>Edge = the difference.</b> Under ~15 signals it's unreliable.`;
  return `<span data-tip="${esc(tip)}"><b class="${c}">${e.d > 0 ? "+" : ""}${e.d} pts</b> <span class="muted">(${e.win}% vs ${e.base}%)</span></span>`;
}
/* one line for NQ / ES: what COT says and whether it matters */
function cotEqLine(r){
  if(!r) return "";
  const m = r.m, a = cotAction(r), e = cotEdge(m, r.score >= 0 ? "long" : "short");
  let t = `${cotLabel(m)}: <span style="color:${cotCol(r.score)}">${cotBias(r.score)} (${r.score > 0 ? "+" : ""}${r.score})</span>`;
  t += a ? ` · ${r.setup === "LONG" ? "bullish" : "bearish"} setup – ${esc(a.txt)}` : " · no COT setup";
  if(r.lev26 != null && (r.lev26 >= COT_HI || r.lev26 <= COT_LO)) t += ` · hedge funds crowded ${r.lev26 >= COT_HI ? "long (flush risk)" : "short (squeeze fuel)"}`;
  if(e && Math.abs(e.d) < 5) t += ` · <span class="muted">COT has had no real edge here (${e.win}% vs ${e.base}% normal)</span>`;
  return t;
}

async function viewCOT(date, sel){
  const main = $("#main");
  let idx;
  try{ idx = await J("data/cot/index.json"); }
  catch(e){ main.innerHTML = `<div class="card"><h3>COT – Commitments of Traders</h3><div class="empty">The COT data hasn't been built yet. It appears after the first weekly COT run (Actions → Weekly COT report).</div></div>`; return; }
  cotIdxDates = new Set(idx.dates);
  if(!date || !idx.dates.includes(date)) date = idx.latest;
  const wk = await J(`data/cot/weeks/${date}.json`);
  const MK = Object.fromEntries(idx.markets.map(m => [m.id, m]));
  const rows = wk.rows.map(a => { const o = {}; wk.cols.forEach((c, i) => { if(a[i] != null) o[c] = a[i]; }); o.status = cotStatus(o.status); o.score = o.score || 0; o.m = MK[o.id] || {name: o.id, group: "Other"}; o.act = cotAction(o); return o; });
  COT.sel = sel || null;
  const s = wk.summary || {}, latest = date === idx.latest;
  const nxt = (idx.next || []).find(x => x.asof > idx.latest);
  const RANK = { take: 0, watch: 1, weak: 2, late: 3, nopx: 4 };
  const cmp = (a, b) => (RANK[a.act?.k] ?? 9) - (RANK[b.act?.k] ?? 9) || (b.m.major ? 1 : 0) - (a.m.major ? 1 : 0) || Math.abs(b.score) - Math.abs(a.score);
  const show = r => !COT.major || r.m.major;
  const L = rows.filter(r => r.setup === "LONG" && show(r)).sort(cmp), S = rows.filter(r => r.setup === "SHORT" && show(r)).sort(cmp);
  const groups = [...new Set(idx.markets.map(m => m.group))].sort();
  const li = (a, f = x => esc(x), max = 12) => a && a.length ? a.slice(0, max).map(f).join(", ") + (a.length > max ? ` <span class="muted">+${a.length - max} more</span>` : "") : '<span class="muted">none</span>';
  const pool = (idx.pooled || {})["All majors"] || {}, base8 = (idx.pooled || {})._base_up8;
  // the three-line "what to do" box (major markets only)
  const maj = rows.filter(r => r.m.major && r.act);
  const chip = r => `<span class="chip" data-cot="${r.id}" data-tip="${esc(cotSays(r, r.m))}">${cotLabel(r.m)} <span style="color:${cotCol(r.score)}">${r.score > 0 ? "+" : ""}${r.score}</span></span>`;
  const watchChip = r => `<span class="chip" data-cot="${r.id}" data-tip="${esc(cotSays(r, r.m))}">${cotLabel(r.m)} <span class="muted">${r.setup === "LONG" ? "buy above" : "sell below"}</span> <b>${fmtPx(r.lvl)}</b></span>`;
  const takeL = maj.filter(r => r.act.k === "take" && r.setup === "LONG").sort(cmp), takeS = maj.filter(r => r.act.k === "take" && r.setup === "SHORT").sort(cmp);
  const watch = maj.filter(r => r.act.k === "watch" && r.lvl != null && Math.abs(r.score) >= 3).sort((a, b) => Math.abs(b.score) - Math.abs(a.score));
  const nq = rows.find(r => r.m.sym === "NQ"), es = rows.find(r => r.m.sym === "ES");

  const setupTable = (list, side) => list.length ? `<div class="tbl-wrap"><table><thead><tr><th>Market</th><th>Action</th><th>Bias</th>
      <th class="r" data-tip="Commercials (producers, hedgers – the 'smart money'): where their net position sits vs the last 26 weeks · 3 years, 0–100.<br><b>80+ = bullish</b>, 20 or less = bearish.">Hedgers 26w · 3y</th>
      <th class="r" data-tip="Large speculators (funds) · small speculators (public) on the same 0–100 scale, read the other way round.<br><b>20 or less = crowd heavily short = bullish</b>; 80+ = crowd heavily long = bearish.">Crowd: funds · public</th>
      <th data-tip="How this market's past ${side} signals did 8 weeks later vs a normal week">Edge (history)</th></tr></thead><tbody>
    ${list.map(r => `<tr data-cot="${r.id}" class="${COT.sel === r.id ? "sel" : ""}" style="cursor:pointer">
      <td>${cotLabel(r.m)}${r.one ? ' <span class="pill" style="background:#f5c54222;color:var(--gold)" data-tip="Hedgers at an extreme while funds AND the public are at the opposite extreme – the strongest version">ONE-SIDED</span>' : ""}${r.fresh ? ' <span class="pill" style="background:#4c9ffe22;color:var(--accent)">NEW</span>' : ""}
        <div class="muted" style="font-size:11.5px">${esc(r.m.group)}${r.wk != null ? ` · this week <span class="${cls(r.wk)}">${pct(r.wk, 1)}</span>` : ""}</div></td>
      <td style="white-space:normal;min-width:230px">${cotActPill(r.act)} <span style="font-size:12.5px">${esc(r.act ? r.act.txt : "")}</span></td>
      <td>${cotPill(r)}</td><td class="r" data-tip="${cotTipH(r)}">${cotIdx(r.c26)} · ${cotIdx(r.c156)}</td><td class="r" data-tip="${cotTipC(r)}">${cotIdx(r.s26, 1)} · ${cotIdx(r.n26, 1)}</td>
      <td style="font-size:12.5px">${cotHist(r.m, side)}</td></tr>`).join("")}</tbody></table></div>`
    : `<div class="empty" style="padding:18px 0">No ${side === "long" ? "bullish" : "bearish"} setups${COT.major ? " in the major markets" : ""} this week.</div>`;

  const eq = rows.filter(r => r.m.group === "Equities" && r.m.major);
  main.innerHTML = `
  <style>.cotsym{color:var(--accent);font-weight:650}.cotdo>div{padding:7px 0;border-bottom:1px solid var(--line);display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}.cotdo>div:last-child{border:0}
   .cotdo .lab{min-width:150px;font-weight:650}.cotdo .chip{cursor:pointer}.cotkey{display:flex;gap:18px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin:-4px 0 10px}.cotkey b{color:var(--text)}</style>
  <div class="row" style="margin-bottom:14px;gap:14px">
    <h2>COT · Commitments of Traders</h2>
    ${dateBtn("cotd", date, idx.latest)}
    <span class="muted">Positions as of <b style="color:var(--text)">${cotDay(date)} ${fd(date)}</b>${wk.midweek ? " (mid-week report)" : ""} · released ${cotDay(wk.release)} ${fd(wk.release)}${wk.release_note ? ` <span class="gold">(${esc(wk.release_note)})</span>` : ""}
      · next: ${nxt ? `<b style="color:var(--text)">${cotDay(nxt.release)} ${fd(nxt.release)}</b>${nxt.note ? ` <span class="gold">(${esc(nxt.note)})</span>` : ""}` : "–"}</span>
    ${!latest ? `<button id="cotlatest">Latest ▸</button>` : ""}
    <span style="margin-left:auto" class="seg" id="cotmaj"><button data-v="1" class="${COT.major ? "on" : ""}">Major markets</button><button data-v="0" class="${COT.major ? "" : "on"}">All ${idx.markets.length} markets</button></span>
  </div>
  <div id="cotdet"></div>
  <div class="card"><h3>What to do this week <small>major futures · click a market for its chart · symbols open TradingView</small></h3>
    <div class="cotdo">
      <div><span class="lab up">▲ Buy candidates</span>${takeL.length ? takeL.map(chip).join(" ") : '<span class="muted">none – no bullish setup has been confirmed by price in the last 2 weeks</span>'}</div>
      <div><span class="lab down">▼ Sell candidates</span>${takeS.length ? takeS.map(chip).join(" ") : '<span class="muted">none – no bearish setup has been confirmed by price in the last 2 weeks</span>'}</div>
      <div><span class="lab" style="color:var(--accent)">👀 Watchlist</span>${watch.length ? watch.slice(0, 10).map(watchChip).join(" ") + (watch.length > 10 ? ` <span class="muted">+${watch.length - 10} more below</span>` : "") : '<span class="muted">none</span>'}</div>
      <div><span class="lab">NQ / ES</span><span>${cotEqLine(nq)}<br>${cotEqLine(es)}</span></div>
    </div>
    <p class="note" style="margin:8px 0 0"><b>Candidate</b> = hedgers at an extreme (bias ±3 or more) <i>and</i> price confirmed in the last 2 weeks <i>and</i> this market's past signals haven't done worse than a normal week – still needs your own chart check and a stop. <b>Watchlist</b> = the setup is there but price hasn't turned; it becomes a candidate on a weekly close past the level shown.</p>
    <details style="margin-top:8px"><summary class="muted" style="cursor:pointer;font-size:12.5px">More detail for this week</summary>
      <ul class="note" style="margin:8px 0 0;padding-left:18px;line-height:1.7">
        <li>Setups in all markets: <b class="up">${s.long}</b> bullish, <b class="down">${s.short}</b> bearish (majors: ${s.long_major} / ${s.short_major}). Price confirmed this week on ${s.long_trig} long and ${s.short_trig} short setups.</li>
        <li>One-sided (hedgers vs everyone else): ${li(s.one_sided)}.</li>
        <li>New this week – bullish: ${li(s.new_long)}; bearish: ${li(s.new_short)}.</li>
        <li>Biggest price moves (majors): ${li(s.up, x => `${esc(x[0])} <span class="up">${pct(x[1], 1)}</span>`)}; ${li(s.down, x => `${esc(x[0])} <span class="down">${pct(x[1], 1)}</span>`)}.</li>
        <li class="muted">Leaves out electricity and environmental-credit contracts.</li></ul></details>
  </div>
  <div class="cotkey"><span><b>Hedgers</b> 0–100 = where their net position sits between their most short (0) and most long (100) of the last 26 wks · 3 yrs; 80+ = bullish</span><span><b>Crowd</b> (funds · public) read in reverse: 20 or less = bullish (shown green)</span><span><b>Bias</b> max +7 (+8 for financial futures); +5 or more = strong bullish, –5 or less = strong bearish (hover for the points)</span><span><b>Edge</b> = past signals vs a normal week</span></div>
  <div class="card"><h3><span class="up">▲ Bullish setups</span> <small>hedgers' COT Index ≥ ${COT_HI} · best first</small></h3>${setupTable(L, "long")}</div>
  <div class="card"><h3><span class="down">▼ Bearish setups</span> <small>hedgers' COT Index ≤ ${COT_LO}</small></h3>${setupTable(S, "short")}</div>
  <div class="card"><h3>Stock index futures <small>with the Traders in Financial Futures report</small></h3>
    <div class="tbl-wrap"><table><thead><tr><th>Market</th><th>Bias</th><th class="r">Hedgers 26w · 3y</th><th class="r" data-tip="Hedge funds, CTAs – trend followers. 80+ = crowded long (flush risk), 20 or less = crowded short (squeeze fuel)">Hedge funds</th><th class="r" data-tip="Pension and mutual funds – slow, mostly long">Asset managers</th><th class="r">This week</th><th>Edge (history)</th></tr></thead><tbody>
    ${eq.map(r => `<tr data-cot="${r.id}" style="cursor:pointer"><td>${cotLabel(r.m)}</td><td>${cotPill(r)}</td><td class="r">${cotIdx(r.c26)} · ${cotIdx(r.c156)}</td><td class="r">${cotIdx(r.lev26, 1)}</td><td class="r">${cotIdx(r.am26)}</td><td class="r ${cls(r.wk)}">${pct(r.wk, 1)}</td><td style="font-size:12.5px">${cotHist(r.m, r.score >= 0 ? "long" : "short")}</td></tr>`).join("")}</tbody></table></div>
    <p class="note" style="margin:10px 0 0">For NQ and ES, COT is a <b>weekly lean, not a trade signal</b> – in stock indices the "hedgers" are dealers and big portfolios, and history shows little edge. Use it only to favour one side intraday; the most useful part is hedge funds at an extreme.</p></div>
  <div class="card"><h3>All markets <small id="cotcnt"></small></h3>
    <div class="row" style="margin-bottom:10px"><select id="cotgrp"><option value="">All groups</option>${groups.map(g => `<option ${COT.group === g ? "selected" : ""}>${esc(g)}</option>`).join("")}</select>
      <input id="cotq" placeholder="Filter market or symbol…" value="${esc(COT.q)}" style="width:220px"><span class="muted" style="font-size:12px">Click a column title to sort</span></div>
    <div class="tbl-wrap scroll" id="cotall" style="max-height:720px"></div></div>
  <details class="card" id="cothelp"><summary style="cursor:pointer;font-weight:650">How to read this tab – and when to take a trade</summary>${cotHelp(idx, pool, base8)}</details>`;

  datePicker($("#cotd"), idx.dates, v => { location.hash = "#cot/" + v + (COT.sel ? "/" + COT.sel : ""); });
  $("#cotlatest") && ($("#cotlatest").onclick = () => { location.hash = "#cot" + (COT.sel ? "/" + idx.latest + "/" + COT.sel : ""); });
  document.querySelectorAll("#cotmaj button").forEach(b => b.onclick = () => { COT.major = b.dataset.v === "1"; viewCOT(date, COT.sel); });
  const cols = [["name","Market"],["group","Group"],["actk","Action"],["score","Bias"],["c26","Hedgers 26w"],["c156","Hedgers 3y"],["s26","Funds"],["n26","Public"],["lev26","Hedge funds"],["cchg","Hedgers Δ week"],["oi","Open int."],["px","Close"],["wk","Week"]];
  const draw = () => {
    const q = COT.q.trim().toUpperCase();
    let R = rows.filter(r => show(r) && (!COT.group || r.m.group === COT.group) && (!q || r.m.name.toUpperCase().includes(q) || (r.m.sym || "") === q || (r.m.cftc || "").includes(q)))
      .map(r => Object.assign(r, { name: r.m.name, group: r.m.group, actk: r.act ? RANK[r.act.k] : null }));
    R = sortRows(R, COT.sort.k, COT.sort.d);
    $("#cotcnt").textContent = `${R.length} markets`;
    $("#cotall").innerHTML = `<table><thead><tr>${cols.map(([k, l]) => `<th data-k="${k}" class="${["name","group","actk","score"].includes(k) ? "" : "r"}">${l}${COT.sort.k === k ? (COT.sort.d > 0 ? " ▲" : " ▼") : ""}</th>`).join("")}</tr></thead><tbody>
      ${R.map(r => `<tr data-cot="${r.id}" class="${COT.sel === r.id ? "sel" : ""}" style="cursor:pointer"><td>${cotLabel(r.m)}</td><td class="muted">${esc(r.m.group)}</td>
        <td>${r.act ? `<span class="${r.setup === "LONG" ? "up" : "down"}">${r.setup === "LONG" ? "▲" : "▼"}</span> ${cotActPill(r.act)}` : '<span class="muted">–</span>'}</td>
        <td>${cotPill(r)}</td><td class="r">${cotIdx(r.c26)}</td><td class="r">${cotIdx(r.c156)}</td><td class="r">${cotIdx(r.s26, 1)}</td><td class="r">${cotIdx(r.n26, 1)}</td><td class="r">${cotIdx(r.lev26, 1)}</td>
        <td class="r ${cls(r.cchg)}">${r.cchg == null ? "–" : (r.cchg > 0 ? "+" : "") + cotK(r.cchg)}</td><td class="r">${cotK(r.oi)}</td>
        <td class="r">${fmtPx(r.px)}</td><td class="r ${cls(r.wk)}">${pct(r.wk, 1)}</td></tr>`).join("")}</tbody></table>`;
    $("#cotall").querySelectorAll("th[data-k]").forEach(h => h.onclick = () => { const k = h.dataset.k; COT.sort.d = COT.sort.k === k ? -COT.sort.d : (["name","group","actk"].includes(k) ? 1 : -1); COT.sort.k = k; draw(); });
  };
  draw();
  $("#cotgrp").onchange = e => { COT.group = e.target.value; draw(); };
  $("#cotq").oninput = e => { COT.q = e.target.value; draw(); };
  main.onclick = e => { const tr = e.target.closest("[data-cot]"); if(tr && main.contains(tr) && !e.target.closest("a")){ location.hash = `#cot/${date}/${tr.dataset.cot}`; } };
  if(COT.sel) cotDetail(COT.sel, date, rows.find(r => r.id === COT.sel), MK[COT.sel], idx);
}


async function cotDetail(id, date, r, m, idx){
  const box = $("#cotdet"); if(!box || !m) return;
  box.innerHTML = `<div class="card"><div class="loading">Loading ${esc(m.name)}…</div></div>`;
  const mf = await J(`data/cot/markets/${id}.json`);
  const st = m.stats || {};
  const sr = (k, side) => { const x = st[k] || {}; if(!x.n) return `<td colspan="3" class="muted">no signals</td>`;
    const base = (st.base || {})["up" + 8]; return [4, 8, 13].map(h => x["n" + h] ? `<td class="r"><b>${Math.round(x["win" + h])}%</b> <span class="muted">avg ${pct(x["avg" + h], 1)}</span></td>` : `<td class="r muted">–</td>`).join(""); };
  const b = st.base || {};
  const H = mf.h, n = H.d.length, i0 = H.d.indexOf(date);
  const last = [...Array(Math.min(12, (i0 < 0 ? n : i0 + 1)))].map((_, k) => (i0 < 0 ? n - 1 : i0) - k);
  box.innerHTML = `<div class="card" style="border-color:#2b4a6b">
    <div class="row" style="margin-bottom:8px"><h3 style="margin:0;font-size:17px">${cotLabel(m)}</h3><span class="muted" style="font-size:12px">${esc(m.cftc)}</span>
      ${r ? cotPill(r) : ""}${r && r.setup ? `<span class="pill ${r.setup === "LONG" ? "L" : "S"}">${r.setup} setup</span> ${cotActPill(cotAction(r))} <span class="muted">${esc((cotAction(r) || {}).txt || "")}</span>` : ""}
      ${m.ticker ? "" : '<span class="muted">no price data for this market</span>'}
      <button id="cotclose" style="margin-left:auto">✕ Close</button></div>
    ${r ? `<p style="margin:4px 0 10px;line-height:1.55"><b>Larry Williams' read:</b> ${esc(cotSays(r, m))}</p>
    <div class="note" style="margin-bottom:10px"><b>Why ${cotBias(r.score).toLowerCase()} ${r.score > 0 ? "+" : ""}${r.score}:</b> ${cotWhy(r).map(esc).join(" · ") || "none"}</div>` : `<p class="muted">No report for this market on ${fd(date)}.</p>`}
    <div class="row" style="margin-bottom:6px"><span class="seg" id="cotrng">${[[52,"1Y"],[156,"3Y"],[260,"5Y"],[520,"10Y"],[0,"All"]].map(([v, l]) => `<button data-v="${v}" class="${COT.range === v ? "on" : ""}">${l}</button>`).join("")}</span>
      <span class="note"><span style="color:#4c9ffe">━ Commercials 26w</span> · <span style="color:#f5a623">━ Funds</span> · <span style="color:#8794a3">━ Public</span>${H.lev26 ? ' · <span style="color:#c77dff">━ Leveraged funds</span>' : ""} · ▲▼ setup starts · ● price trigger</span></div>
    <div id="cotchart" style="position:relative"><canvas id="cotcv"></canvas><div id="cottip" style="position:absolute;top:6px;left:8px;font-size:12px;pointer-events:none;background:#0b0f14cc;padding:4px 8px;border-radius:6px"></div></div>
    <div class="grid2" style="margin-top:12px">
      <div><h3 style="font-size:13px;margin:0 0 6px">How this market's signals did <small class="muted">since 2006 · % that moved the right way</small></h3>
      ${m.stats ? `<table><thead><tr><th>Signal</th><th class="r">4 wks</th><th class="r">8 wks</th><th class="r">13 wks</th><th class="r">n</th></tr></thead><tbody>
        <tr><td class="up">Long – triggered</td>${sr("long_trig")}<td class="r">${(st.long_trig || {}).n || 0}</td></tr>
        <tr><td class="up">Long – setup</td>${sr("long_setup")}<td class="r">${(st.long_setup || {}).n || 0}</td></tr>
        <tr><td class="down">Short – triggered</td>${sr("short_trig")}<td class="r">${(st.short_trig || {}).n || 0}</td></tr>
        <tr><td class="down">Short – setup</td>${sr("short_setup")}<td class="r">${(st.short_setup || {}).n || 0}</td></tr>
        <tr><td class="muted">Any week (up)</td><td class="r muted">${b.up4 ?? "–"}%</td><td class="r muted">${b.up8 ?? "–"}%</td><td class="r muted">${b.up13 ?? "–"}%</td><td class="r muted">${b.n8 || 0}</td></tr></tbody></table>
        <p class="note">Compare each row with "any week": a signal only has an edge if it beats what you'd get by buying (or shorting) on a random week. Under ~15 signals the % is unreliable.</p>`
        : '<p class="note">No price history for this market, so no win rates.</p>'}</div>
      <div><h3 style="font-size:13px;margin:0 0 6px">Last 12 reports</h3><div class="tbl-wrap"><table><thead><tr><th>As of</th><th class="r">Close</th><th class="r">Comm. 26w</th><th class="r">Funds</th><th class="r">Public</th>${H.lev26 ? '<th class="r">Lev.</th>' : ""}<th class="r">Comm. net</th><th class="r">Bias</th><th>Setup</th></tr></thead><tbody>
        ${last.map(k => `<tr><td>${fd(H.d[k])}</td><td class="r">${fmtPx(H.px ? H.px[k] : null)}</td><td class="r">${cotIdx(H.c26[k])}</td><td class="r">${cotIdx(H.s26[k], 1)}</td><td class="r">${cotIdx(H.n26[k], 1)}</td>${H.lev26 ? `<td class="r">${cotIdx(H.lev26[k], 1)}</td>` : ""}<td class="r">${cotK(H.cnet[k])}</td>
          <td class="r" style="color:${cotCol(H.bias[k])}">${H.bias[k] > 0 ? "+" : ""}${H.bias[k]}</td><td>${H.setup[k] === "L" ? `<span class="up">LONG</span>` : H.setup[k] === "S" ? `<span class="down">SHORT</span>` : ""}${H.trig[k] === "T" ? ' <span class="gold">● trig</span>' : ""}</td></tr>`).join("")}</tbody></table></div></div>
    </div></div>`;
  $("#cotclose").onclick = () => { location.hash = `#cot/${date}`; };
  document.querySelectorAll("#cotrng button").forEach(bt => bt.onclick = () => { COT.range = +bt.dataset.v; document.querySelectorAll("#cotrng button").forEach(x => x.classList.toggle("on", x === bt)); cotChart(H, date); });
  cotChart(H, date);
  box.scrollIntoView({ behavior: "smooth", block: "start" });
}

/* price on top, COT indexes underneath, setups and triggers marked */
function cotChart(H, date){
  const wrap = $("#cotchart"), cv = $("#cotcv"); if(!cv) return;
  const n = H.d.length, a = COT.range ? Math.max(0, n - COT.range) : 0, idx = [...Array(n - a)].map((_, k) => a + k);
  const W = wrap.clientWidth, Ht = 430, dpr = window.devicePixelRatio || 1;
  cv.width = W * dpr; cv.height = Ht * dpr; cv.style.width = W + "px"; cv.style.height = Ht + "px";
  const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
  const L = 8, R = 64, T = 26, P1 = H.px ? 210 : 0, gap = H.px ? 16 : 0, P2 = Ht - T - P1 - gap - 22;
  const x = k => L + (k - a) / Math.max(1, n - 1 - a) * (W - L - R);
  g.clearRect(0, 0, W, Ht); g.font = "11px -apple-system,Segoe UI,Arial"; g.lineWidth = 1;
  const sel = H.d.indexOf(date);
  if(sel >= a){ g.strokeStyle = "#4c9ffe55"; g.setLineDash([3, 3]); g.beginPath(); g.moveTo(x(sel), T); g.lineTo(x(sel), Ht - 22); g.stroke(); g.setLineDash([]); }
  // setup shading behind both panes
  idx.forEach(k => { const s = H.setup[k]; if(s !== "L" && s !== "S") return; g.fillStyle = s === "L" ? "#26a69a14" : "#ef535014";
    const w = Math.max(1, (W - L - R) / Math.max(1, n - 1 - a)); g.fillRect(x(k) - w / 2, T, w, Ht - T - 22); });
  let pY = null;
  if(H.px){
    const v = idx.map(k => H.px[k]).filter(z => z != null); const lo = Math.min(...v), hi = Math.max(...v), pad = (hi - lo) * .06 || 1;
    pY = y => T + (1 - (y - lo + pad) / (hi - lo + 2 * pad)) * P1;
    g.strokeStyle = "#232d39"; g.fillStyle = "#8794a3";
    for(let t = 0; t <= 4; t++){ const yv = lo - pad + (hi - lo + 2 * pad) * t / 4, yy = pY(yv); g.beginPath(); g.moveTo(L, yy); g.lineTo(W - R, yy); g.stroke(); g.fillText(fmtPx(yv), W - R + 6, yy + 4); }
    g.strokeStyle = "#e7ebf0"; g.lineWidth = 1.4; g.beginPath(); let on = false;
    idx.forEach(k => { const y = H.px[k]; if(y == null){ on = false; return; } on ? g.lineTo(x(k), pY(y)) : g.moveTo(x(k), pY(y)); on = true; }); g.stroke(); g.lineWidth = 1;
    idx.forEach(k => { const y = H.px[k]; if(y == null) return; const s = H.setup[k], ps = k > 0 ? H.setup[k - 1] : "";
      if((s === "L" || s === "S") && s !== ps){ g.fillStyle = s === "L" ? "#26a69a" : "#ef5350"; g.beginPath();
        const yy = pY(y) + (s === "L" ? 12 : -12), d = s === "L" ? -1 : 1; g.moveTo(x(k), yy + d * 6); g.lineTo(x(k) - 5, yy - d * 3); g.lineTo(x(k) + 5, yy - d * 3); g.fill(); }
      if(H.trig[k] === "T"){ g.fillStyle = "#f5c542"; g.beginPath(); g.arc(x(k), pY(y), 3.2, 0, 7); g.fill(); } });
    g.fillStyle = "#8794a3"; g.fillText("Price (weekly close of the release week)", L + 2, T - 8);
  }
  const t2 = T + P1 + gap, iY = v => t2 + (1 - v / 100) * P2;
  g.fillStyle = "#26a69a12"; g.fillRect(L, iY(100), W - L - R, iY(COT_HI) - iY(100)); g.fillStyle = "#ef535012"; g.fillRect(L, iY(COT_LO), W - L - R, iY(0) - iY(COT_LO));
  g.strokeStyle = "#232d39"; g.fillStyle = "#8794a3";
  [0, 20, 50, 80, 100].forEach(v => { g.beginPath(); g.moveTo(L, iY(v)); g.lineTo(W - R, iY(v)); g.stroke(); g.fillText(v, W - R + 6, iY(v) + 4); });
  g.fillText("COT Index (26 weeks)", L + 2, t2 - 4);
  const line = (arr, col, w = 1.3) => { if(!arr) return; g.strokeStyle = col; g.lineWidth = w; g.beginPath(); let on = false;
    idx.forEach(k => { const y = arr[k]; if(y == null){ on = false; return; } on ? g.lineTo(x(k), iY(y)) : g.moveTo(x(k), iY(y)); on = true; }); g.stroke(); g.lineWidth = 1; };
  line(H.n26, "#8794a3", 1); line(H.s26, "#f5a623", 1.1); line(H.lev26, "#c77dff", 1.1); line(H.c26, "#4c9ffe", 2);
  // x labels (years)
  g.fillStyle = "#8794a3"; let py = ""; idx.forEach(k => { const yr = H.d[k].slice(0, 4); if(yr !== py && k > a){ g.fillText(COT.range && COT.range <= 52 ? fd(H.d[k]) : yr, x(k) + 2, Ht - 6); g.strokeStyle = "#1a222c"; g.beginPath(); g.moveTo(x(k), T); g.lineTo(x(k), Ht - 20); g.stroke(); } py = yr; });
  const tip = $("#cottip");
  const show = k => { tip.innerHTML = `<b>${fd(H.d[k])}</b>${H.px ? ` · ${fmtPx(H.px[k])}` : ""} · <span style="color:#4c9ffe">Comm ${H.c26[k] ?? "–"}</span> · <span style="color:#f5a623">Funds ${H.s26[k] ?? "–"}</span> · <span style="color:#8794a3">Public ${H.n26[k] ?? "–"}</span>${H.lev26 ? ` · <span style="color:#c77dff">Lev ${H.lev26[k] ?? "–"}</span>` : ""} · bias <b style="color:${cotCol(H.bias[k])}">${H.bias[k] > 0 ? "+" : ""}${H.bias[k]}</b>${H.setup[k] === "L" ? ' · <span class="up">LONG setup</span>' : H.setup[k] === "S" ? ' · <span class="down">SHORT setup</span>' : ""}${H.trig[k] === "T" ? ' <span class="gold">● triggered</span>' : ""}`; };
  show(sel >= a ? sel : n - 1);
  cv.onmousemove = e => { const r = cv.getBoundingClientRect(), px = e.clientX - r.left; const k = Math.max(a, Math.min(n - 1, Math.round(a + (px - L) / (W - L - R) * (n - 1 - a)))); show(k); };
  cv.onmouseleave = () => show(sel >= a ? sel : n - 1);
  cv.onclick = e => { const r = cv.getBoundingClientRect(), px = e.clientX - r.left; const k = Math.max(a, Math.min(n - 1, Math.round(a + (px - L) / (W - L - R) * (n - 1 - a))));
    const dd = H.d[k]; if(dd && cotIdxDates.has(dd)) location.hash = `#cot/${dd}/${COT.sel}`; };
}
let cotIdxDates = new Set();

function cotHelp(idx, pool, base8){
  const p = k => pool[k] || {};
  const w = (x, h = 8) => x["win" + h] == null ? "–" : x["win" + h] + "%";
  return `<div class="note" style="margin-top:10px;font-size:13px;color:#c8d0da;line-height:1.7;columns:2 420px;column-gap:28px">
  <p><b>Reading a row – example.</b> "NZ Dollar (6N) · Hedgers 98 · 98 · Crowd 3 · 15 · Strong bullish +7": hedgers are about as long as they've been in 6 months (98) and in 3 years (98); funds (3) and the public (15) are about as short as they've been – the crowd is on the other side. The score adds it up: +3 hedgers, +1 hedgers 3y, +1 funds, +1 public, +1 hedgers buying into a falling price = +7. Then the <b>Action</b> column tells you whether price has confirmed it.</p>
  <p><b>Symbols.</b> Shown in brackets – e.g. Corn (ZC · CBOT), Gold (GC · COMEX), Cocoa (CC · ICE US), NZ Dollar (6N · CME). In TradingView type the symbol plus <b>1!</b> for the continuous contract (6N1!, ZC1!, NQ1!), or click the symbol here.</p>
  <p><b>What the COT report is.</b> Every week the CFTC publishes who holds futures positions: <b>commercials</b> (producers and users hedging their business – farmers, miners, oil companies, banks), <b>large speculators</b> (funds, CTAs – mostly trend followers) and <b>small speculators</b> (the public). Positions are as of Tuesday's close and released Friday 3:30 pm New York – Saturday morning in Melbourne. The CFTC has announced a move to two reports a week (Monday positions on Wednesday, Wednesday positions on Friday); this tab picks that up by itself when it starts, and marks Monday reports as "mid-week".</p>
  <p><b>Holidays.</b> When a US federal holiday falls on the Wednesday, Thursday or Friday of the week, the release moves to the next business day (usually Monday) – e.g. Thanksgiving, Christmas, New Year. If Tuesday is a holiday, Monday's positions are used. The "Next report" box shows the expected date with the reason.</p>
  <p><b>Williams' idea.</b> Commercials buy when prices are low and sell when prices are high – it's their business. So when they are buying more than at any time in the last 6 months, the downside is usually getting tired; when they are selling more than ever, the upside is. They are not good timers – they are often weeks early – which is why the COT is a <b>setup</b>, never an entry.</p>
  <p><b>COT Index (0–100).</b> Where this week's net position (longs – shorts) sits between its lowest and highest of the last 26 weeks (Williams' lookback); "3y" uses 156 weeks for context. <span class="up">80+</span> = most long in 6 months, <span class="down">20 or less</span> = most short. For commercials, high is bullish. For funds and the public it's the opposite: when they are the most long they've been, there's no one left to buy.</p>
  <p><b>Setups.</b> <span class="up">Bullish</span> when the commercials' 26-week index is ≥ 80, <span class="down">bearish</span> when ≤ 20. <b>NEW</b> = it reached the zone this week. <b>ONE-SIDED</b> = commercials at an extreme and both funds and the public at the opposite extreme – the strongest version.</p>
  <p><b>Triggers.</b> The price confirmation: a weekly close (the Friday of the release week) above the previous week's high for longs, below the previous week's low for shorts. "Waiting" shows the level that would trigger it. "Triggered 2 wks ago" = it fired recently and the setup is still on.</p>
  <p><b>Bias score</b> (hover any bias to see its points): commercials 26w ±1 to ±3, commercials 3y ±1, funds ±1 (reversed), public ±1 (reversed), leveraged funds ±1 (reversed, financial futures only), and ±1 when commercials have been buying into a falling market (or selling into a rising one) over 4 weeks. <b>+5 or more = strong bullish</b>, +3/+4 bullish, +1/+2 leaning; the same below zero for bearish. The highest possible is +7 (+8 for financial futures, which also count hedge funds).</p>
  <p><b>History / probability.</b> For every market with prices we replay the same rules since 2006 – using only the data that was out at the time – and count how often the price was higher (longs) or lower (shorts) 4, 8 and 13 weeks after the release. Compare with "any week": the edge is the difference, not the % itself. Across all major markets: bullish triggered setups won <b>${w(p("long_trig"))}</b> after 8 weeks (n=${p("long_trig").n || 0}), plain bullish setups <b>${w(p("long_setup"))}</b> (n=${p("long_setup").n || 0}); bearish triggered <b>${w(p("short_trig"))}</b> (n=${p("short_trig").n || 0}), plain <b>${w(p("short_setup"))}</b> (n=${p("short_setup").n || 0}); a random week was up ${base8 ?? "–"}% of the time. Few signals = unreliable numbers, and the past doesn't promise the future.</p>
  <p><b>Should I take the trade?</b> Only when all of these line up: (1) a setup – ideally one-sided or a bias of ±5; (2) the price trigger has fired; (3) this market's history shows its signals beat "any week"; (4) you can place a stop beyond the recent swing (Williams uses the swing low/high) and the size keeps the loss small. "Waiting for price" = put it on a watchlist, don't trade it. Skip it if price is still crashing (or rocketing) against the setup, if the market is thin, or if the trigger is far away. COT works best in commodities (grains, softs, meats, metals, energy) and reasonably in currencies and bonds.</p>
  <p><b>Stock indices and NQ.</b> In equity futures the commercials are dealers and portfolio hedgers, so the classic signal is weaker – a bullish COT bias is a <b>lean, not a buy signal</b>. Read it with the Traders in Financial Futures columns: leveraged funds ≤ 20 (crowded short) has often come before sharp squeezes higher; ≥ 80 (crowded long) before shake-outs. For day trading NQ: when the weekly bias is bullish, prefer long setups intraday and be quicker to take profit on shorts; when bearish, the reverse; when neutral, trade your intraday signals as usual. Never hold a day trade overnight because of COT.</p>
  <p><b>Other columns.</b> Comm. net = commercials' longs minus shorts (contracts); Δ week = change since last report; % of OI = net as a share of open interest; Close and Week = the futures price (Yahoo continuous contract) and its weekly change. Markets without a Yahoo price still get the COT read, but no trigger or history.</p>
  <p class="muted">Data: CFTC Commitments of Traders – Legacy and Traders in Financial Futures, futures only. Updated ${esc(idx.updated_utc)} UTC. Not financial advice.</p></div>`;
}
