// Rung front end. No dependencies. All numbers come from ./data, built by pipeline/build.py.
const $ = (id) => document.getElementById(id);
const usd = (n) => "$" + Math.round(n).toLocaleString("en-US");
const int = (n) => n.toLocaleString("en-US");
const get = (path) => fetch(`data/${path}`).then((r) => { if (!r.ok) throw new Error(path); return r.json(); });
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const SVG = "http://www.w3.org/2000/svg";
const el = (name, attrs = {}, text) => {
  const n = document.createElementNS(SVG, name);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (text != null) n.textContent = text;
  return n;
};

function quartiles(values) {
  const v = [...values].sort((a, b) => a - b);
  const at = (p) => { const i = (v.length - 1) * p, lo = Math.floor(i), hi = Math.ceil(i); return v[lo] + (v[hi] - v[lo]) * (i - lo); };
  return [at(0.25), at(0.5), at(0.75)];
}

// ---------- Combobox: typeahead over [label, count, ...] rows, following the ARIA listbox pattern
function combo(input, list, items, unit, onPick, emptyText) {
  let shown = [], active = -1, committed = "", fresh = false;
  const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant"); active = -1; };
  const render = () => {
    const q = fresh ? "" : input.value.trim().toLowerCase();
    const starts = [], contains = [];
    for (const it of items) { const l = it[0].toLowerCase(); if (!q || l.startsWith(q)) starts.push(it); else if (l.includes(q)) contains.push(it); if (starts.length >= 8) break; }
    shown = [...starts, ...contains].slice(0, 8);
    list.innerHTML = shown.length
      ? shown.map((it, i) => `<li role="option" id="${list.id}-${i}" data-i="${i}"><span>${esc(it[0])}</span><span class="muted num">${int(it[1])} ${unit}</span></li>`).join("")
      : `<li class="empty muted">${emptyText}</li>`;
    list.hidden = false; input.setAttribute("aria-expanded", "true"); input.removeAttribute("aria-activedescendant"); active = -1;
  };
  const mark = (i) => {
    active = (i + shown.length) % shown.length;
    list.querySelectorAll("[role=option]").forEach((li, j) => li.setAttribute("aria-selected", j === active));
    input.setAttribute("aria-activedescendant", `${list.id}-${active}`);
    list.children[active]?.scrollIntoView({ block: "nearest" });
  };
  // When a pick fails to load, its caller puts back the name of what is on screen, so the box and the figure agree.
  const pick = (i) => { const it = shown[i]; if (!it) return; input.value = committed = it[0]; close(); Promise.resolve(onPick(it)).catch(() => { committed = input.value; }); };
  input.addEventListener("focus", () => { committed = input.value; fresh = true; input.select(); render(); });
  input.addEventListener("input", () => { fresh = false; render(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); if (list.hidden) render(); if (shown.length) mark(active + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); if (!list.hidden && shown.length) mark(active < 0 ? shown.length - 1 : active - 1); }
    else if (e.key === "Enter") { e.preventDefault(); if (!list.hidden) pick(active >= 0 ? active : 0); }
    else if (e.key === "Escape") close();
  });
  input.addEventListener("blur", () => setTimeout(() => { close(); input.value = committed; }, 120));
  list.addEventListener("mousedown", (e) => { const li = e.target.closest("[role=option]"); if (li) { e.preventDefault(); pick(+li.dataset.i); input.blur(); } });
}

// ---------- Link state: the address always describes what is on screen, so any view can be shared
const state = new URLSearchParams(location.search);
const setState = (changes) => {
  for (const [k, v] of Object.entries(changes)) { if (v == null || v === "") state.delete(k); else state.set(k, v); }
  const q = state.toString();
  history.replaceState(null, "", (q ? "?" + q : location.pathname) + location.hash);
};

// ---------- Receipts dialog
const dialog = $("receipts");
$("receipts-close").addEventListener("click", () => dialog.close());
dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
function showReceipts(title, sub, head, rows) {
  $("receipts-title").textContent = title;
  $("receipts-sub").textContent = sub;
  $("receipts-table").innerHTML =
    `<thead><tr>${head.map((h, i) => `<th class="${i === head.length - 1 ? "r" : ""}">${h}</th>`).join("")}</tr></thead><tbody>` +
    rows.map((r) => `<tr>${r.map((c, i) => `<td class="${i === 0 ? "mono" : ""} ${i === r.length - 1 ? "r" : ""}">${esc(c)}</td>`).join("")}</tr>`).join("") +
    `</tbody>`;
  dialog.showModal();
}

// ---------- Ladder figure: one continuous staircase, the step percentage on each riser
const fit = (text, px, per = 7.4) => { const max = Math.max(Math.floor(px / per), 4); return text.length > max ? text.slice(0, max - 1).trimEnd() + "…" : text; };
const pctText = (s, digits) => `${s > 0 ? "+" : s < 0 ? "−" : ""}${Math.abs(s).toFixed(digits)}%`;
function drawLadder(svg, employer, ladder, { animate = false } = {}) {
  const rungs = ladder.rungs, k = rungs.length;
  const W = Math.max(svg.parentElement.clientWidth, 340), narrow = W < 620;
  const padL = narrow ? 16 : 32, padR = narrow ? 50 : 72, top = narrow ? 56 : 84, bottom = 84;
  const H = top + bottom + (narrow ? 190 : 250);
  const lo = Math.min(...rungs.map((r) => r.median)), hi = Math.max(...rungs.map((r) => r.median));
  const span = Math.max(hi - lo, hi * 0.35); // a small step is drawn small: every ladder spans at least 35% of its top wage
  const base = lo - (span - (hi - lo)) / 2; // center a short ladder in the frame
  const y = (w) => H - bottom - ((w - base) / span) * (H - top - bottom);
  const tread = (W - padL - padR) / k;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.replaceChildren();

  // Wage axis: faint gridlines with dollar labels at the right edge.
  const tick = [5e3, 1e4, 2e4, 2.5e4, 5e4, 1e5].find((t) => span / t <= 4) || 2e5;
  for (let w = Math.ceil(base / tick) * tick; w <= base + span; w += tick) {
    svg.append(el("line", { class: "grid", x1: padL, x2: W - padR + 8, y1: y(w), y2: y(w) }));
    svg.append(el("text", { class: "tick", x: W - padR + 12, y: y(w) + 4 }, "$" + Math.round(w / 1000) + "k"));
  }

  let d = "";
  rungs.forEach((r, i) => { const x = padL + i * tread, ym = y(r.median); d += `${i ? "L" : "M"}${x},${ym} L${x + tread},${ym} `; });
  const stair = el("path", { class: "stair", d: d.trim() });
  svg.append(stair);

  rungs.forEach((r, i) => {
    const x = padL + i * tread, ym = y(r.median);
    const g = el("g", { class: "rung", tabindex: 0, role: "button",
      "aria-label": `${r.level}: median ${usd(r.median)}, ${r.n} filings${r.step_pct != null ? `, step ${r.step_pct}%` : ""}. Show filings.` });
    g.append(el("rect", { class: "hit", x: x + 2, y: 4, width: tread - 4, height: H - 8, rx: 8 }));
    if (i > 0) {
      const prev = y(rungs[i - 1].median), s = r.step_pct;
      if (s >= 0) g.append(el("line", { class: "riser", x1: x, x2: x, y1: prev, y2: ym }));
      // The step sits in the corner of the stair: on the lower tread, against the riser.
      g.append(el("text", { class: `step ${s < 0 || r.flag ? "step-neg" : ""}`, x: x - (narrow ? 6 : 12), y: Math.min(prev, ym) - (narrow ? 8 : 14), "text-anchor": "end" }, pctText(s, narrow || tread < 150 ? 0 : 1)));
    }
    const room = tread - (narrow ? 10 : 26);
    g.append(el("text", { class: "level", x: x + (narrow ? 6 : 12), y: ym + 22 }, fit(r.level === "Base" ? r.title : r.level, room)));
    g.append(el("text", { class: "wage", x: x + (narrow ? 6 : 12), y: ym + 46 }, narrow || tread < 130 ? "$" + Math.round(r.median / 1000) + "k" : usd(r.median)));
    if (room > 70) g.append(el("text", { class: "count", x: x + (narrow ? 6 : 12), y: ym + 66 }, fit(`${int(r.n)} filings`, room, 6.4)));
    const open = () => showReceipts(
      `${r.title} at ${employer}`,
      `${int(r.n)} filings. Median ${usd(r.median)}; middle half ${usd(r.p25)} to ${usd(r.p75)}.`,
      ["Case number", "Title as filed", "Offered base wage"],
      [...r.filings].sort((a, b) => b[0] - a[0]).map(([w, c, filed]) => [c, filed, usd(w)]));
    g.addEventListener("click", open);
    g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
    svg.append(g);
  });

  // Draw the line once on load. A timer finishes it, so a paused tab still shows the full figure.
  if (animate && !matchMedia("(prefers-reduced-motion: reduce)").matches && stair.animate) {
    const len = stair.getTotalLength();
    stair.style.strokeDasharray = len;
    const anim = stair.animate([{ strokeDashoffset: len }, { strokeDashoffset: 0 }], { duration: 1100, easing: "cubic-bezier(.3,.6,.2,1)", delay: 250, fill: "backwards" });
    const done = () => { stair.style.strokeDasharray = ""; };
    anim.finished.then(done, done);
    setTimeout(() => anim.finish(), 2000);
  }
}

function ladderTable(table, ladder) {
  table.innerHTML = `<thead><tr><th>Level</th><th class="r">Filings</th><th class="r hide-m">25th pct.</th><th class="r">Median</th><th class="r hide-m">75th pct.</th><th class="r">Step</th></tr></thead><tbody>` +
    ladder.rungs.map((r) => `<tr><td>${esc(r.title)}</td><td class="r">${int(r.n)}</td><td class="r hide-m">${usd(r.p25)}</td><td class="r">${usd(r.median)}</td><td class="r hide-m">${usd(r.p75)}</td><td class="r">${r.step_pct == null ? "" : pctText(r.step_pct, 1) + (r.flag ? " *" : "")}</td></tr>`).join("") + `</tbody>`;
}

// ---------- Histogram of all steps
function drawHistogram(svg, steps) {
  // Drawn at the width it is shown, so the labels stay the same size on a phone.
  const bins = steps.histogram_5pt_bins, W = svg.clientWidth || 640, H = Math.round(Math.max(200, W * 0.47)), pad = 28, base = H - 34;
  const max = Math.max(...bins.map((b) => b[1])), bw = (W - pad * 2) / bins.length;
  const medianBin = Math.floor(steps.median / 5) * 5;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.replaceChildren(el("line", { x1: pad, x2: W - pad, y1: base, y2: base }));
  bins.forEach(([start, n], i) => {
    const h = (n / max) * (base - 24), x = pad + i * bw;
    svg.append(el("rect", { x: x + 2, y: base - h, width: bw - 4, height: h, rx: 2, class: start === medianBin ? "median" : "" }));
    if (start === medianBin) svg.append(el("text", { x: x + bw / 2, y: base - h - 8, "text-anchor": "middle" }, `${n} steps`));
    if (start % 20 === 0) svg.append(el("text", { x: x + (start >= 80 ? bw : 0), y: base + 20, "text-anchor": start <= -20 ? "start" : start >= 80 ? "end" : "middle" }, start <= -20 ? (W < 480 ? "<−15%" : "below −15%") : start >= 80 ? "80%+" : `${start}%`));
  });
}

// ---------- Boot
// Each part of the page loads on its own. If its data cannot be fetched, that part says so and the rest still works.
async function part(selector, init) {
  try { await init(); }
  catch (err) {
    console.error(selector, err);
    const note = document.createElement("p");
    note.className = "note load-error"; note.setAttribute("role", "alert");
    note.textContent = "This part of the page could not load its data. Reload to try again.";
    (document.querySelector(`${selector} .shell`) ?? document.querySelector(selector)).append(note);
  }
}
async function main() {
// A reader who scrolls or types while the page loads keeps their place (see loaded() at the end).
let readerMoved = false;
for (const type of ["wheel", "touchstart", "keydown"]) addEventListener(type, () => { readerMoved = true; }, { once: true, passive: true });
let meta, employers = [], titles = [];
// Every part's data starts loading at once; each part still waits for, and handles, its own file.
const early = Object.fromEntries(["grid.json", "laws.json", "ladders.json", "families.json"].map((path) => { const p = get(path); p.catch(() => {}); return [path, p]; }));
try { meta = await get("meta.json"); }
catch (err) { document.documentElement.classList.remove("loading"); return part(".hero", () => { throw err; }); }
await Promise.all([part("#ladders", async () => { employers = await get("employers.json"); }), part("#positions", async () => { titles = await get("titles.json"); })]);

const fills = {
  filings: int(meta.totals.filings), steps: int(meta.totals.steps), "ladder-employers": int(meta.totals.ladder_employers),
  "step-median": meta.steps.median.toFixed(1), "step-p25": meta.steps.p25.toFixed(1), "step-p75": meta.steps.p75.toFixed(1),
  "range-share": meta.range_filings_share.toFixed(1),
  ...(() => { const others = meta.robustness.slice(1).filter((r) => r.variant !== "New employment only").map((r) => r.median);
    const row = (name) => meta.robustness.find((r) => r.variant === name)?.median.toFixed(1);
    return { "rob-lo": Math.min(...others).toFixed(1), "rob-hi": Math.max(...others).toFixed(1), "rob-new": row("New employment only"), "rob-new-n": int(meta.robustness.find((r) => r.variant === "New employment only").steps),
      "rob-n": ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen"][others.length] ?? others.length,
      "rob-new-same": meta.robustness.find((r) => r.variant === "New employment only").same_steps_as_published.toFixed(1),
      "rob-pw": row("Drop filings equal to the reported prevailing wage"), "rob-ws": row("Single-worksite cases only"), "rob-far": row("Drop filings above three times the reported prevailing wage") }; })(),
  "ci-lo": meta.steps.median_interval_95[0].toFixed(1), "ci-hi": meta.steps.median_interval_95[1].toFixed(1),
  "grid-n": int(meta.grid.steps), "grid-floor": meta.grid.floor_step_median.toFixed(1), "grid-corr": meta.grid.correlation.toFixed(2), 
  
  "grid-abs": meta.grid.abs_gap_median.toFixed(1), 
  "grid-low-within": meta.grid.by_share_at_floor[0].within_5_points_share.toFixed(1), "grid-high-within": meta.grid.by_share_at_floor[2].within_5_points_share.toFixed(1),
  "level-reported": meta.wage_level_reported_share.toFixed(1),
  "spread-rung": meta.spread.rung_spread_median.toFixed(1), "between-share": meta.spread.between_share[1].toFixed(1),
  "cover-ladder": meta.coverage.filings_on_a_ladder_share.toFixed(1), "cover-two": meta.coverage.two_rung_ladders_share.toFixed(1),
  ladders: int(meta.totals.ladders), "far-above": meta.far_above_prevailing == null ? undefined : int(meta.far_above_prevailing), "at-pw": meta.at_prevailing_share.toFixed(1), "multi-ws": meta.multi_worksite_share.toFixed(1),
  ...(() => { const a = meta.level_order_check_above_prevailing; return { "order-above-share": a.agree_share.toFixed(1), "order-above-n": int(a.agree + a.tie + a.disagree) }; })(),
};
document.querySelectorAll("[data-meta]").forEach((n) => { n.textContent = fills[n.dataset.meta] ?? n.textContent; });
drawHistogram($("histogram"), meta.steps);

// Offered-wage step against prevailing-wage step. Rows are [floor step, wage step, share of filings at the floor].
let gridPoints = null;
await part("#grid", async () => { gridPoints = await early["grid.json"]; });
function drawGrid() {
  if (!gridPoints) return;
  const svg = $("grid-chart"), W = svg.clientWidth || 520, H = W, pad = 44, lo = -20, hi = 80;
  const at = (v) => Math.max(lo, Math.min(hi, v)), x = (v) => pad + ((at(v) - lo) / (hi - lo)) * (W - pad - 12), y = (v) => H - pad - ((at(v) - lo) / (hi - lo)) * (H - pad - 12);
  const inside = ([f, w]) => f >= lo && f <= hi && w >= lo && w <= hi;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.replaceChildren();
  for (const t of [-20, 0, 20, 40, 60, 80]) {
    svg.append(el("line", { class: "grid", x1: x(t), x2: x(t), y1: y(lo), y2: y(hi) }), el("line", { class: "grid", x1: x(lo), x2: x(hi), y1: y(t), y2: y(t) }),
      el("text", { x: x(t), y: H - pad + 18, "text-anchor": "middle" }, `${t}%`), el("text", { x: pad - 8, y: y(t) + 4, "text-anchor": "end" }, `${t}%`));
  }
  svg.append(el("line", { class: "same", x1: x(lo), y1: y(lo), x2: x(hi), y2: y(hi) }),
    el("path", { class: "dots", d: gridPoints.filter(inside).map(([f, w]) => `M${x(f).toFixed(1)},${y(w).toFixed(1)}h0`).join("") }),
    // Steps beyond the axes are drawn hollow at the edge, so they are not read as exact positions.
    el("path", { class: "clipped", d: gridPoints.filter((p) => !inside(p)).map(([f, w]) => `M${(x(f) - 3).toFixed(1)},${y(w).toFixed(1)}a3,3 0 1,0 6,0a3,3 0 1,0 -6,0`).join("") }),
    el("text", { class: "axis", x: x(hi), y: H - 6, "text-anchor": "end" }, "Step in the prevailing wage"),
    el("text", { class: "axis", x: pad, y: 10 }, "Step in the offered wage"));
}
drawGrid();

// ---------- Pay-range laws
let laws = null;
await part("#laws", async () => { laws = await early["laws.json"]; });
const shortName = (n) => n.replace(/,? (Inc|LLC|L\.L\.C|Corp|Corporation|Co|Company|LP|L\.P|PBC|Ltd)\.?$/i, "").replace(/,$/, "");
const median = (v) => { const s = [...v].sort((a, b) => a - b), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
// A value that rounds to zero is shown as 0.0, with no sign.
const pp = (v, d = 1) => (+Math.abs(v).toFixed(d) && v < 0 ? "−" : "") + Math.abs(v).toFixed(d);
const signed = (v, d = 1) => (+Math.abs(v).toFixed(d) ? (v > 0 ? "+" : "−") : "") + Math.abs(v).toFixed(d);
function lawFacts() {
  const f = { filings: int(laws.filings) }, ca = laws.places.find((p) => p.place === "CA");
  const words = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"], word = (n) => words[n] ?? String(n);
  const share = (n, of, d = 1) => (n / of * 100).toFixed(d);
  const real = laws.switch_rates.real, fake = laws.switch_rates.made_up;
  Object.assign(f, { eligible: int(real.eligible), under10: int(real.changed_under_10_points),
    "under10-share": share(real.changed_under_10_points, real.eligible), "fake-under10-share": share(fake.changed_under_10_points, fake.eligible) });
  if (ca) Object.assign(f, { "ca-rose": int(ca.switches.rose_10_points_or_more), "ca-fell": int(ca.switches.fell_10_points_or_more),
    "rest-rose": int(real.rose_10_points_or_more - ca.switches.rose_10_points_or_more), "rest-fell": int(real.fell_10_points_or_more - ca.switches.fell_10_points_or_more) });
  // The single case. Rows are [half year, filings in the place, of which with a range, filings elsewhere, of which with a range].
  const c = laws.case;
  if (c) {
    const lawHalf = `${c.law_date.slice(0, 4)} H${+c.law_date.slice(5, 7) <= 6 ? 1 : 2}`, pre = c.halves.filter((h) => h[0] < lawHalf);
    const sum = (rows, i) => rows.reduce((t, h) => t + h[i], 0), first = c.halves.find((h) => h[0] === lawHalf), others = c.halves.filter((h) => h[3] >= 20);
    Object.assign(f, { "case-employer": c.employer, "case-pre-n": int(sum(pre, 1)), "case-else-n": int(sum(c.halves, 3)) });
    if (sum(pre, 1)) f["case-pre-share"] = share(sum(pre, 2), sum(pre, 1), 0);
    if (first && first[1]) f["case-first-share"] = share(first[2], first[1], 0);
    if (others.length) f["case-else-max"] = Math.max(...others.map((h) => h[4] / h[3] * 100)).toFixed(1);
  }
  // Employers based in California. Rows are [quarter, switched and at risk among those based there, switched and at risk among the rest].
  const based = ca?.based_here, rate = (r, i) => (r[i + 1] ? r[i] / r[i + 1] * 100 : 0);
  $("law-based-block").hidden = $("law-based-more").hidden = !based;
  if (based) {
    const rows = based.by_quarter, at = rows.findIndex((r) => r[0] === ca.law_quarter), out = based.no_law_states, names = (out?.largest ?? []).map(shortName);
    f["based-distinct"] = int(based.switched_in_either_quarter);
    // One employer at a time: those with enough filings in states without a law to tell, and how many of them switched there too.
    if (out?.before?.[0] && out?.after?.[0]) Object.assign(f, { "out-before": share(out.before[1], out.before[0]), "out-after": share(out.after[1], out.after[0]) });
    if (out) Object.assign(f, { "out-enough": word(out.enough_filings), "out-enough-cap": word(out.enough_filings).replace(/^./, (c) => c.toUpperCase()), "out-mostly": word(out.mostly_ranges) });
    if (names.length > 1) f["based-names"] = names.slice(0, -1).join(", ") + " and " + names.at(-1);
    if (at >= 0 && rows[at + 1]) Object.assign(f, { "based-first": rate(rows[at], 1).toFixed(1), "based-next": rate(rows[at + 1], 1).toFixed(1),
      "based-other-max": Math.max(...rows.filter((_, i) => i !== at && i !== at + 1).map((r) => rate(r, 1))).toFixed(1), "rest-max": Math.max(...rows.map((r) => rate(r, 3))).toFixed(1) });
    // The same two quarters at every other law: switches by employers based in that law's place.
    f["based-elsewhere-max"] = word(Math.max(0, ...laws.places.filter((p) => p !== ca).map((p) => { const r = p.based_here.by_quarter, i = r.findIndex((x) => x[0] === p.law_quarter);
      return i < 0 ? 0 : r[i][1] + (r[i + 1]?.[1] ?? 0); })));
  }
  // Each law beside the made-up laws on its own quarter.
  const matched = laws.places.filter((p) => p.outcomes.range.same_quarter?.same_side > 0);
  if (matched.length) Object.assign(f, { within: `${word(matched.length)} of the ${word(laws.places.length)}`, "within-min": word(Math.min(...matched.map((p) => p.outcomes.range.same_quarter.same_side))) });
  f["other-beyond"] = laws.places.filter((p) => p !== ca && p.outcomes.range.same_quarter?.same_side === 0).map((p) =>
    ` ${p.name}'s ${p.outcomes.range.effect < 0 ? "fall" : "rise"} of ${Math.abs(p.outcomes.range.effect).toFixed(1)} points is also beyond every made-up law on its quarter, on ${int(p.support.employers_both_sides)} employers seen on both sides.`).join("");
  const out = laws.places.filter((p) => p.outcomes.log_markup.same_quarter?.same_side === 0);
  f["markup-outside"] = !out.length ? "; every one is matched by a made-up law on its quarter"
    : out.length === 1 ? `; ${out[0].name}'s, the one estimate beyond every made-up law on its quarter, rests on ${int(out[0].support.employers_both_sides)} employers seen on both sides`
    : `; ${out.length} estimates are beyond every made-up law on their quarter`;
  const r = ca?.outcomes.range;
  if (r && r.effect != null) {
    f["ca-effect"] = pp(r.effect);
    if (r.same_quarter) Object.assign(f, { "ca-sq-n": int(r.same_quarter.n), "ca-sq-high": pp(r.same_quarter.high) });
    if (r.fixed_composition != null) f["ca-fixed"] = pp(r.fixed_composition);
    if (r.influential) Object.assign(f, { "ca-top": r.influential.employer, "ca-without": pp(r.influential.effect_without) });
    const w = ca.raw;
    Object.assign(f, { "ca-raw-before": share(w.before[1], w.before[0]), "ca-raw-after": share(w.after[1], w.after[0]),
      "cmp-raw-before": share(w.comparison_before[1], w.comparison_before[0]), "cmp-raw-after": share(w.comparison_after[1], w.comparison_after[0]) });
  }
  const rates = laws.switch_rates;
  Object.assign(f, { "sw-real": share(real.to_ranges, real.eligible), "sw-fake": rates.made_up_same_quarters.toFixed(1), "sw-total": int(real.to_ranges),
    "sw-elig-else": int(rates.switchers_with_enough_filings_elsewhere), "sw-also": int(rates.switchers_also_switching_elsewhere) });
  if (ca) f["sw-ca"] = int(ca.switches.to_ranges);
  return f;
}
function drawLawCase() {
  const svg = $("law-case"), c = laws.case;
  if (!c) { $("law-case-block").hidden = true; return; }
  const W = svg.clientWidth || 560, H = Math.round(Math.min(340, W * 0.62)), padL = 40, padR = 16, top = 16, bottom = 34;
  const halves = c.halves, x = (i) => padL + (i / halves.length) * (W - padL - padR), y = (v) => top + (1 - v / 100) * (H - top - bottom);
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.replaceChildren();
  for (const t of [0, 25, 50, 75, 100]) svg.append(el("line", { class: "grid", x1: padL, x2: W - padR, y1: y(t), y2: y(t) }), el("text", { class: "tick", x: padL - 8, y: y(t) + 4, "text-anchor": "end" }, `${t}%`));
  halves.forEach((h, i) => { if (h[0].endsWith("H1") && (W >= 520 || +h[0].slice(0, 4) % 2 === 0)) svg.append(el("text", { class: "tick", x: x(i + 1), y: H - 12, "text-anchor": "middle" }, h[0].slice(0, 4))); });
  const lawAt = halves.findIndex((h) => h[0] >= `${c.law_date.slice(0, 4)} H${+c.law_date.slice(5, 7) <= 6 ? 1 : 2}`);
  if (lawAt >= 0) svg.append(el("line", { class: "law-line", x1: x(lawAt), x2: x(lawAt), y1: top, y2: H - bottom }));
  const line = (pick, cls, label) => {
    // Half years with fewer than 20 filings are left out rather than drawn from a handful of cases.
    const pts = halves.map((h, i) => [i, h[pick[0]] >= 20 ? h[pick[1]] / h[pick[0]] * 100 : null]).filter((p) => p[1] !== null);
    if (!pts.length) return;
    svg.append(el("path", { class: cls, d: pts.map(([i, v], j) => `${j ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}H${x(i + 1).toFixed(1)}`).join("") }));
    const high = Math.max(...pts.slice(-4).map((p) => p[1]));
    svg.append(el("text", { class: `end ${cls}-label`, x: x(pts.at(-1)[0] + 1), y: high > 50 ? y(high) + 18 : y(high) - 10, "text-anchor": "end" }, label));
  };
  line([3, 4], "elsewhere", "All other states");
  line([1, 2], "here", `${c.place_name} worksites`);
}
function drawLawBased() {
  const svg = $("law-based"), ca = laws.places.find((p) => p.place === "CA"), rows = ca?.based_here?.by_quarter ?? [];
  if (!rows.length) return;
  const W = svg.clientWidth || 560, H = Math.round(Math.min(340, W * 0.62)), padL = 40, padR = 16, top = 16, bottom = 34;
  const rate = (r, i) => (r[i + 1] ? r[i] / r[i + 1] * 100 : 0), lim = Math.max(4, Math.ceil(Math.max(...rows.map((r) => rate(r, 1))) / 2) * 2);
  const x = (i) => padL + ((i + 0.5) / rows.length) * (W - padL - padR), y = (v) => top + (1 - v / lim) * (H - top - bottom);
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.replaceChildren();
  for (let t = 0; t <= lim; t += 2) svg.append(el("line", { class: "grid", x1: padL, x2: W - padR, y1: y(t), y2: y(t) }), el("text", { class: "tick", x: padL - 8, y: y(t) + 4, "text-anchor": "end" }, `${t}%`));
  rows.forEach((r, i) => { if (r[0].endsWith("Q1")) svg.append(el("text", { class: "tick", x: x(i), y: H - 12, "text-anchor": "middle" }, r[0].slice(0, 4))); });
  const at = rows.findIndex((r) => r[0] === ca.law_quarter);
  if (at >= 0) svg.append(el("line", { class: "law-line", x1: x(at - 0.5), x2: x(at - 0.5), y1: top, y2: H - bottom }));
  // The key sits in the top right, which is empty: after the two quarters at the law both lines stay low.
  const narrow = W < 480;
  [[3, "elsewhere", narrow ? "All others" : "All other employers"], [1, "here", narrow ? "California-based" : "Based in California"]].forEach(([i, cls, label], k) => {
    svg.append(el("path", { class: cls, d: rows.map((r, j) => `${j ? "L" : "M"}${x(j).toFixed(1)},${y(rate(r, i)).toFixed(1)}`).join("") }));
    const ky = top + 14 + (1 - k) * 22, text = el("text", { class: `end ${cls}-label`, x: W - padR, y: ky + 4, "text-anchor": "end" }, label);
    svg.append(text);
    const left = W - padR - text.getComputedTextLength() - 8;
    svg.append(el("path", { class: cls, d: `M${left - 18},${ky}h18` }));
  });
}
// Each law beside the made-up laws on its own quarter. Rows of made_up_laws are [state, quarter, range effect, wage, markup, employers].
function drawLawDots() {
  const svg = $("law-dots"), rows = laws.places.filter((p) => p.outcomes.range.effect != null);
  const fake = (p) => (laws.made_up_laws ?? []).filter((m) => m[1] === p.law_quarter && m[2] != null);
  svg.closest("figure").hidden = !rows.some((p) => fake(p).length);
  if (svg.closest("figure").hidden) return;
  const W = svg.clientWidth || 720, narrow = W < 520, padL = narrow ? 64 : 200, padR = 18, top = 34, rowH = 26, H = top + rows.length * rowH + 28;
  const lim = Math.ceil(Math.max(...rows.flatMap((p) => [p.outcomes.range.effect, ...fake(p).map((m) => m[2])].map(Math.abs))) / 4) * 4;
  const x = (v) => padL + ((v + lim) / (2 * lim)) * (W - padL - padR), r = (n) => 2.5 + Math.sqrt(n) / 9;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.replaceChildren();
  for (const t of [-lim, -lim / 2, 0, lim / 2, lim]) svg.append(el("line", { class: t ? "grid" : "zero", x1: x(t), x2: x(t), y1: top - 8, y2: H - 28 }),
    el("text", { class: "tick", x: x(t), y: H - 10, "text-anchor": "middle" }, signed(t, 0)));
  rows.forEach((p, i) => {
    const cy = top + i * rowH + rowH / 2 - 4, e = p.outcomes.range.effect, beyond = p.outcomes.range.same_quarter?.same_side === 0;
    svg.append(el("text", { class: "row" + (beyond ? " hot" : ""), x: padL - 14, y: cy + 4, "text-anchor": "end" }, narrow ? (p.place === "NY" ? "NY rest" : p.place) : p.name.replace(", outside New York City", " (rest of state)")));
    for (const m of fake(p)) svg.append(el("circle", { class: "fake", cx: x(m[2]).toFixed(1), cy, r: r(m[5]).toFixed(1) }));
    svg.append(el("circle", { class: "real", cx: x(e).toFixed(1), cy, r: r(p.support.employers_both_sides).toFixed(1) }));
    if (beyond) svg.append(el("text", { class: "end here-label", x: x(e) + (e > 0 ? 1 : -1) * (r(p.support.employers_both_sides) + 6), y: cy + 4, "text-anchor": e > 0 ? "start" : "end" }, signed(e)));
  });
  let kx = padL;
  for (const [cls, label] of [["real", "The law"], ["fake", narrow ? "Made-up laws" : "Made-up laws on the same quarter"]]) {
    const text = el("text", { class: "tick", x: kx + 10, y: 14 }, label);
    svg.append(el("circle", { class: cls, cx: kx, cy: 10, r: 4 }), text);
    kx += text.getComputedTextLength() + 34;
  }
}
function drawLawMultiples() {
  const box = $("law-multiples"), all = laws.places.flatMap((p) => p.outcomes.range.series.filter(([k]) => k >= -8 && k < 8).map(([, v]) => Math.abs(v)));
  // One scale for every panel, wide enough for every value, so nothing is clipped.
  const lim = Math.max(4, Math.ceil(Math.max(0, ...all))), W = 220, H = 120, padL = 30, padR = 8, top = 12, bottom = 16;
  const x = (k) => padL + ((k + 8) / 15) * (W - padL - padR), y = (v) => top + (1 - (v + lim) / (2 * lim)) * (H - top - bottom);
  box.replaceChildren();
  for (const p of laws.places) {
    const o = p.outcomes.range, pts = o.series.filter(([k]) => k >= -8 && k < 8), fig = document.createElement("figure");
    fig.className = "multiple" + (p.place === "CA" ? " hot" : "");
    const head = document.createElement("figcaption");
    head.innerHTML = `<b>${esc(p.name.replace(", outside New York City", " (rest of state)"))}</b><span class="muted">${p.law_date.slice(0, 4)}</span><span class="num">${o.effect == null ? "too few quarters" : signed(o.effect) + (o.interval_95 ? ` <i>(${pp(o.interval_95[0])} to ${pp(o.interval_95[1])})</i>` : "")}</span>`;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${p.name}: gap in the share of filings with a range, by quarter from the law` });
    svg.append(el("line", { class: "zero", x1: padL, x2: W - padR, y1: y(0), y2: y(0) }), el("line", { class: "law-line", x1: x(-0.5), x2: x(-0.5), y1: top, y2: H - bottom }),
      el("text", { class: "tick", x: padL - 4, y: y(lim) + 8, "text-anchor": "end" }, `+${lim}`), el("text", { class: "tick", x: padL - 4, y: y(-lim), "text-anchor": "end" }, `−${lim}`));
    if (pts.length) svg.append(el("path", { class: "series", d: pts.map(([k, v], j) => `${j ? "L" : "M"}${x(k).toFixed(1)},${y(v).toFixed(1)}`).join("") }));
    fig.append(head, svg);
    box.append(fig);
  }
}
function lawTables() {
  const cell = (o) => o.effect == null ? "–" : `${signed(o.effect)}${o.interval_95 ? `<span class="ci muted">${pp(o.interval_95[0])} to ${pp(o.interval_95[1])}</span>` : ""}`;
  const plain = (v) => v == null ? "–" : signed(v);
  const place = (name) => name.replace(", outside New York City", " (rest of state)");
  $("law-table").innerHTML = `<thead><tr><th>Place</th><th class="r">Range share, points</th><th class="r">Made-up laws as far, same quarter</th><th class="r">Without the most influential employer</th><th class="r">Fixed employer mix</th><th class="r">Offered wage</th><th class="r">Wage over prevailing wage</th></tr></thead><tbody>` +
    laws.places.map((p) => { const o = p.outcomes, top = o.range.influential;
      return `<tr><td>${esc(place(p.name))}<span class="ci muted">${p.law_date}; ${p.support.pre_quarters} and ${p.support.post_quarters} quarters; ${int(p.support.employers_both_sides)} employers on both sides</span></td><td class="r">${cell(o.range)}</td>` +
        `<td class="r">${o.range.same_quarter ? `${o.range.same_quarter.same_side} of ${o.range.same_quarter.n}` : "–"}</td>` +
        `<td class="r">${top && top.effect_without != null ? `${plain(top.effect_without)}<span class="ci who muted">without ${esc(shortName(top.employer))}</span>` : "–"}</td>` +
        `<td class="r">${plain(o.range.fixed_composition)}</td><td class="r">${cell(o.log_wage)}</td><td class="r">${cell(o.log_markup)}</td></tr>`; }).join("") + `</tbody>`;
  $("law-sources").innerHTML = `<thead><tr><th>Place</th><th>In effect</th><th>Law</th></tr></thead><tbody>` +
    laws.places.map((p) => `<tr><td>${esc(p.name)}</td><td class="num">${p.law_date}</td><td><a href="${esc(p.source)}" rel="noopener">${esc(p.citation)}</a><br><span class="muted">${esc(p.checked)}</span></td></tr>`).join("") + `</tbody>`;
}
function drawLaws() { if (!laws) return; drawLawCase(); drawLawBased(); drawLawDots(); drawLawMultiples(); }
// Rendering sits inside the section's own boundary, so a problem here leaves the rest of the page working.
await part("#laws", async () => {
  if (!laws) return;
  const facts = lawFacts();
  document.querySelectorAll("[data-law]").forEach((n) => { n.textContent = facts[n.dataset.law] ?? n.textContent; });
  lawTables();
  drawLaws();
});

// Method tables
$("source-table").innerHTML = `<thead><tr><th>File</th><th class="r">Rows</th><th>SHA-256</th></tr></thead><tbody>` +
  meta.sources.map((s) => `<tr><td><a href="${s.url}" rel="noopener">${s.file.replace("LCA_Disclosure_Data_", "").replace(".xlsx", "")}</a></td><td class="r">${int(s.rows)}</td><td class="hash" title="${s.sha256}">${s.sha256.slice(0, 16)}…</td></tr>`).join("") + `</tbody>`;
const fc = meta.filter_counts;
const filterRows = [["Rows read from the four files", fc.rows_read], ...(fc.dropped_duplicate_case ? [["Duplicate case numbers", -fc.dropped_duplicate_case]] : []), ["Not certified (denied or withdrawn before certification)", -fc.dropped_not_certified],
  ["Part-time positions", -fc.dropped_part_time], ["Wage outside $20,000 to $2,000,000 a year, or unknown pay unit", -fc.dropped_wage_implausible],
  ["No usable job title or employer", -fc.dropped_no_title_or_employer], ["Filings kept", fc.kept]];
const oc = meta.level_order_check, tested = oc.agree + oc.tie + oc.disagree;
$("order-table").innerHTML = `<tbody>` + [["Upper rung has the higher wage level", oc.agree], ["No difference", oc.tie], ["Upper rung has the lower wage level", oc.disagree]]
  .map(([l, n]) => `<tr><td>${l}</td><td class="r">${int(n)}</td><td class="r">${(n / tested * 100).toFixed(1)}%</td></tr>`).join("") +
  `<tr class="total"><td>Steps tested (${int(oc.untested)} more had too few wage levels filed)</td><td class="r">${int(tested)}</td><td class="r">100%</td></tr></tbody>`;
$("robust-table").innerHTML = `<thead><tr><th>Counting choice</th><th class="r">Steps</th><th class="r">Median step</th></tr></thead><tbody>` +
  meta.robustness.map((r) => `<tr><td>${esc(r.variant)}${r.same_steps_as_published != null ? `<br><span class="muted">those ${int(r.same_steps_n)} steps as published: ${r.same_steps_as_published.toFixed(1)}%</span>` : ""}</td><td class="r">${int(r.steps)}</td><td class="r">${r.median.toFixed(1)}%</td></tr>`).join("") + `</tbody>`;
$("filter-table").innerHTML = `<tbody>` + filterRows.map(([l, n], i) => `<tr class="${i === filterRows.length - 1 ? "total" : ""}"><td>${l}</td><td class="r">${n < 0 ? "−" + int(-n) : int(n)}</td></tr>`).join("") + `</tbody>`;

// Ladders
const empBySlug = new Map(employers.map((e) => [e[3], e]));
let current = null, currentSlug = null;
let employerRequest = 0;
const DEFAULT_EMPLOYER = "google-llc", DEFAULT_FAMILY = "Software Engineer";
// A short note in a section, used when a link asks for something that is not published.
function notice(selector, text) {
  const host = document.querySelector(`${selector} .section-head`), old = host.querySelector(".link-note");
  if (old) old.remove();
  if (!text) return;
  const note = document.createElement("p");
  note.className = "note link-note"; note.setAttribute("role", "status"); note.textContent = text;
  host.append(note);
}
async function loadEmployer(slug, family = 0) {
  const request = ++employerRequest, data = await get(`ladder/${slug}.json`);
  if (request !== employerRequest) return; // a newer pick superseded this one
  notice("#ladders");
  current = data;
  $("employer-input").value = current.employer;
  $("family-select").innerHTML = current.ladders.map((l, i) => `<option value="${i}">${esc(l.family)} (${l.rungs.length} levels)</option>`).join("");
  // `family` is a position in the list (from the opening figure or the comparison) or a family name (from a link).
  const byName = current.ladders.findIndex((l) => l.family === family);
  $("family-select").value = typeof family === "number" ? Math.max(0, Math.min(family, current.ladders.length - 1)) : Math.max(0, byName);
  if (typeof family === "string" && byName < 0) notice("#ladders", `This link asked for "${family}" at ${current.employer}, which has no ladder here. Showing ${current.ladders[0].family}.`);
  currentSlug = slug;
  renderLadder();
}
function renderLadder() {
  if (!current) return;
  const l = current.ladders[+$("family-select").value];
  const isDefault = currentSlug === DEFAULT_EMPLOYER && l.family === DEFAULT_FAMILY;
  setState({ e: isDefault ? null : currentSlug, f: isDefault ? null : l.family });
  $("ladder-employer").textContent = current.employer;
  $("ladder-family").textContent = l.family;
  $("ladder-n").textContent = `${int(l.n)} filings`;
  drawLadder($("main-ladder"), current.employer, l);
  ladderTable($("ladder-table"), l);
  // One sentence that states what the figure shows, built from the same numbers.
  const steps = l.rungs.slice(1), big = steps.reduce((x, y) => (y.step_pct > x.step_pct ? y : x));
  const from = l.rungs[l.rungs.indexOf(big) - 1], mag = (s) => Math.abs(s).toFixed(1) + "%", flagNote = big.flag ? " This step is flagged; see the note below." : "";
  const total = (l.rungs.at(-1).median / l.rungs[0].median - 1) * 100;
  $("ladder-reading").textContent = steps.length === 1
    ? `At ${current.employer}, the median filed wage for ${big.title} is ${big.step_pct === 0 ? "the same as" : `${mag(big.step_pct)} ${big.step_pct < 0 ? "below" : "above"}`} that for ${from.title}: ${usd(big.median)} against ${usd(from.median)}.${flagNote}`
    : `At ${current.employer}, ${l.family} pay ${total >= 0 ? "rises" : "falls"} ${Math.abs(total).toFixed(0)}% from the first level filed to the last. The largest step is ${mag(big.step_pct)}, from ${from.title} to ${big.title}.${flagNote}`;
  const notes = [];
  if (l.rungs.some((r) => r.flag)) notes.push("* A step below −10% or above 60% is marked for review. A level missing between two rungs, a title this employer orders differently, and a different mix of places on the two rungs are all possible. Open the rungs to check the filings.");
  if (l.range_majority) notes.push(`${l.range_share}% of the filings on this ladder state a wage range, and each of those counts at the bottom of its range.`);
  $("ladder-note").textContent = notes.join(" ");
  $("ladder-note").hidden = notes.length === 0;
}
combo($("employer-input"), $("employer-options"), employers, "filings", (hit) => { notice("#ladders"); return loadEmployer(hit[3]).catch((err) => { $("employer-input").value = current?.employer ?? ""; notice("#ladders", "That ladder could not be loaded. Check the connection and choose it again."); throw err; }); }, "No ladder for that name. Employers that do not write levels into job titles appear under Positions.");
const download = (name, head, rows) => {
  const csv = [head, ...rows].map((r) => r.map((c) => /[",\r\n]/.test(String(c)) ? `"${String(c).replace(/"/g, '""')}"` : c).join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);     // Safari cancels a download whose address is revoked at once
};
const copyLink = async (btn, anchor) => {
  const url = location.origin + location.pathname + location.search + anchor, label = btn.textContent;
  try { await navigator.clipboard.writeText(url); btn.textContent = "Link copied"; } catch { prompt("Copy this link", url); }
  setTimeout(() => { btn.textContent = label; }, 1600);
};
$("ladder-link").addEventListener("click", (e) => copyLink(e.target, "#ladders"));
$("ladder-csv").addEventListener("click", () => { if (!current) return; const l = current.ladders[+$("family-select").value];
  download(`rung-${currentSlug}-${l.family.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.csv`, ["employer", "job_family", "level", "normalized_title", "title_as_filed", "dol_case_number", "annual_base_wage_usd"],
    l.rungs.flatMap((r) => r.filings.map(([w, c, filed]) => [current.employer, l.family, r.level, r.title, filed, c, w]))); });
$("family-select").addEventListener("change", () => { notice("#ladders"); renderLadder(); });

const HERO = "amazon-com-services-llc";

// A timer finishes each load animation, so a paused or background tab still shows the full figure.
const finishBy = (anim, done = () => {}) => { anim.finished.then(done, done); setTimeout(() => anim.finish(), 2000); };
// Opening figure: every ladder at once, each drawn as a pole with a mark at every rung.
// Rows are [employer, slug, index, family, flagged, medians, levels], ordered here by the first rung.
let field = [];
await part(".hero", async () => { field = (await early["ladders.json"]).sort((p, q) => p[5][0] - q[5][0] || p[5].at(-1) - q[5].at(-1)); });
let fieldPinned = field.find((r) => r[1] === HERO && r[2] === 0) ?? field[0], fieldShown = fieldPinned, fieldGeom = null;
function drawField(animate = false) {
  if (!field.length) return;
  const svg = $("field"), W = svg.clientWidth || 1100, narrow = W < 640, H = narrow ? 400 : Math.round(Math.min(500, W * 0.42));
  const left = narrow ? 12 : 24, right = narrow ? 44 : 64, top = 32, bottom = 44;
  const all = field.flatMap((r) => r[5]), lo = Math.log(Math.min(...all) * 0.94), hi = Math.log(Math.max(...all) * 1.06);
  const col = (W - left - right) / field.length, x = (i) => left + (i + 0.5) * col;
  const y = (w) => top + (1 - (Math.log(w) - lo) / (hi - lo)) * (H - top - bottom);
  fieldGeom = { x, y, left, col, W, H, narrow, right };
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.replaceChildren();
  for (const t of [50, 75, 100, 150, 200, 300].map((k) => k * 1000).filter((t) => Math.log(t) > lo && Math.log(t) < hi)) {
    svg.append(el("line", { class: "grid", x1: left, x2: W - right, y1: y(t), y2: y(t) }), el("text", { class: "tick", x: W - right + 8, y: y(t) + 4 }, `$${t / 1000}k`));
  }
  svg.append(el("text", { class: "tick", x: left, y: H - 16 }, "Lowest first level"), el("text", { class: "tick", x: W - right, y: H - 16, "text-anchor": "end" }, "Highest first level"));
  // Two paths hold all the marks: one for the poles, one for the rungs.
  const f = (n) => n.toFixed(1), rung = Math.max(col * 0.8, 1.2);
  const poles = el("path", { class: "pole", d: field.map((r, i) => `M${f(x(i))},${f(y(Math.min(...r[5])))}V${f(y(Math.max(...r[5])))}`).join("") });
  const rungs = el("path", { class: "rungs", d: field.map((r, i) => r[5].map((w) => `M${f(x(i) - rung / 2)},${f(y(w))}h${f(rung)}`).join("")).join("") });
  // Scale key: the height of one median step, the same anywhere on a logarithmic axis.
  const kx = left + 18, k0 = y(Math.exp(hi) / 1.06 / (1 + meta.steps.median / 100)), k1 = y(Math.exp(hi) / 1.06);
  svg.append(poles, rungs, el("path", { class: "key", d: `M${kx - 5},${k0}h10M${kx},${k0}V${k1}M${kx - 5},${k1}h10` }),
    el("text", { class: "key-label", x: kx + 12, y: (k0 + k1) / 2 + 4 }, `Scale: this height is a ${meta.steps.median.toFixed(1)}% step`), el("g", { id: "field-hi" }));
  showField(fieldShown, animate);
  if (animate && !matchMedia("(prefers-reduced-motion: reduce)").matches && poles.animate) {
    for (const n of [poles, rungs]) finishBy(n.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 700, easing: "ease-out" }));
  }
}
function showField(row, animate = false) {
  fieldShown = row;
  const { x, y, W, H, narrow, right } = fieldGeom, m = row[5], i = field.indexOf(row), g = $("field-hi"), cx = x(i);
  const flip = cx > W - right - (narrow ? 130 : 330), side = flip ? -1 : 1, anchor = flip ? "end" : "start";
  const line = el("path", { class: "hi", d: `M${cx},${y(m[0])}` + m.slice(1).map((w) => `V${y(w)}`).join(""), pathLength: 1 });
  g.replaceChildren(el("line", { class: "guide", x1: cx, x2: cx, y1: 24, y2: H - 36 }), line);
  // Labels sit beside their rung and are pushed apart when two rungs are close.
  const order = m.map((w, k) => ({ w, k, at: y(w) })).sort((p, q) => q.at - p.at);
  order.forEach((o, n) => { if (n && order[n - 1].at - o.at < 19) o.at = order[n - 1].at - 19; });
  for (const { w, k, at } of order) {
    g.append(el("line", { class: "hi-rung", x1: cx - 7, x2: cx + 7, y1: y(w), y2: y(w) }));
    const label = el("text", { class: "wage", x: cx + side * 14, y: at + 5, "text-anchor": anchor }, narrow ? `$${Math.round(w / 1000)}k` : usd(w));
    if (k) label.append(el("tspan", { class: "step", dx: 8 }, `${w >= m[k - 1] ? "+" : "−"}${Math.abs((w / m[k - 1] - 1) * 100).toFixed(1)}%`));
    if (!narrow) label.append(el("tspan", { class: "level", dx: 8 }, row[6][k] === "Base" ? "No level word" : row[6][k]));
    g.append(label);
  }
  $("field-employer").textContent = row[0];
  $("field-family").textContent = `${row[3]}, ${m.length} levels`;
  if (animate && !matchMedia("(prefers-reduced-motion: reduce)").matches && line.animate) {
    line.setAttribute("stroke-dasharray", 1);
    finishBy(line.animate([{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], { duration: 1100, easing: "cubic-bezier(.3,.6,.2,1)", delay: 300, fill: "backwards" }), () => line.removeAttribute("stroke-dasharray"));
  }
}
// The ladder under the pointer: columns are ordered, so the horizontal position picks it.
function fieldAt(e) {
  const box = $("field").getBoundingClientRect(), i = Math.floor((e.clientX - box.left - fieldGeom.left) / fieldGeom.col);
  return field[i] ?? null;
}
$("field").addEventListener("pointermove", (e) => { if (e.pointerType === "touch") return; const r = fieldAt(e) ?? fieldPinned; if (r !== fieldShown) showField(r); });
$("field").addEventListener("pointerleave", () => { if (fieldShown !== fieldPinned) showField(fieldPinned); });
$("field").addEventListener("click", (e) => { const r = fieldAt(e); if (r) { fieldPinned = r; showField(r); } });
// Keyboard: arrows step through the ladders in the order drawn, Home and End jump to the ends, Enter opens.
$("field").addEventListener("keydown", (e) => {
  const i = field.indexOf(fieldPinned), jump = e.shiftKey ? 10 : 1;
  const to = { ArrowRight: i + jump, ArrowLeft: i - jump, Home: 0, End: field.length - 1 }[e.key];
  if (e.key === "Enter") { e.preventDefault(); $("field-open").click(); }
  else if (to !== undefined && field.length) { e.preventDefault(); fieldPinned = field[Math.max(0, Math.min(field.length - 1, to))]; showField(fieldPinned); }
});
$("field-open").addEventListener("click", async () => { if (!fieldPinned) return; await loadEmployer(fieldPinned[1], fieldPinned[2]); $("ladders").scrollIntoView(); });
drawField(true);
const wantedEmployer = state.get("e"), wantedFamily = state.get("f");
await part("#ladders", async () => {
  // With no index (it failed to load) the link is tried as given, so a reload can still reach it.
  const known = !employers.length || empBySlug.has(wantedEmployer);
  await loadEmployer(wantedEmployer && known ? wantedEmployer : DEFAULT_EMPLOYER, !wantedFamily ? 0 : wantedEmployer && !known ? 0 : wantedFamily);
  if (wantedEmployer && !known) notice("#ladders", "This link asked for an employer that has no ladder here. Showing Google LLC.");
});

// Across employers: one job family, every ladder
let families = {};
await part("#compare", async () => {
  families = await early["families.json"];
  $("compare-family").innerHTML = Object.entries(families).map(([f, rows]) => `<option value="${esc(f)}">${esc(f)} (${rows.length} employers)</option>`).join("");
  if (families[state.get("j")]) $("compare-family").value = state.get("j");
  else if (state.get("j")) notice("#compare", `This link asked for "${state.get("j")}", which is not compared across employers here. Showing ${Object.keys(families)[0]}.`);
  if (["first", "rise"].includes(state.get("s"))) $("compare-sort").value = state.get("s");
});
let compareAll = false;
function renderCompare() {
  if (!families[$("compare-family").value]) return;
  const fam = $("compare-family").value, sort = $("compare-sort").value;
  setState({ j: fam === Object.keys(families)[0] ? null : fam, s: sort === "top" ? null : sort });
  const rise = (r) => r.rungs.at(-1)[1] / r.rungs[0][1] - 1;
  const key = { top: (r) => -r.rungs.at(-1)[1], first: (r) => -r.rungs[0][1], rise: (r) => (r.flag ? 1e6 : 0) - rise(r) }[sort];
  const all = [...families[fam]].sort((a, b) => key(a) - key(b) || a.employer.localeCompare(b.employer)), rows = compareAll ? all : all.slice(0, 24);
  $("compare-count").textContent = all.length;
  $("compare-more").hidden = compareAll || all.length <= 24;
  const svg = $("compare-chart"), W = Math.max(svg.parentElement.clientWidth, 340), narrow = W < 620;
  const nameW = narrow ? 128 : 300, right = narrow ? 54 : 84, top = 44, rowH = narrow ? 30 : 28, H = top + rows.length * rowH + 16;
  const lo = Math.min(...all.flatMap((r) => r.rungs.map((x) => x[1]))), hi = Math.max(...all.flatMap((r) => r.rungs.map((x) => x[1])));
  const x = (w) => nameW + ((w - lo) / (hi - lo || 1)) * (W - nameW - right);
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.replaceChildren();
  const tick = [2e4, 2.5e4, 5e4, 1e5].find((t) => (hi - lo) / t <= (narrow ? 3 : 6)) || 2e5;
  for (let w = Math.ceil(lo / tick) * tick; w <= hi; w += tick) {
    svg.append(el("line", { class: "grid", x1: x(w), x2: x(w), y1: top - 8, y2: H - 8 }));
    svg.append(el("text", { class: "tick", x: x(w), y: top - 16, "text-anchor": "middle" }, "$" + Math.round(w / 1000) + "k"));
  }
  svg.append(el("text", { class: "tick", x: W - 12, y: top - 16, "text-anchor": "end" }, "Rise"));
  rows.forEach((r, i) => {
    const y = top + i * rowH + rowH / 2, first = r.rungs[0], last = r.rungs.at(-1);
    const g = el("g", { class: "row", tabindex: 0, role: "button", "aria-label": `${r.employer}: ${first[0]} ${usd(first[1])} to ${last[0]} ${usd(last[1])}. Open this ladder.` });
    g.append(el("rect", { class: "hit", x: 4, y: y - rowH / 2 + 1, width: W - 8, height: rowH - 2, rx: 6 }));
    g.append(el("text", { class: "name", x: narrow ? 12 : 24, y: y + 4 }, fit(r.employer, nameW - (narrow ? 20 : 44), narrow ? 6.6 : 7.2)));
    g.append(el("line", { class: "span", x1: x(Math.min(first[1], last[1])), x2: x(Math.max(first[1], last[1])), y1: y, y2: y }));
    r.rungs.forEach((rg, j) => {
      const c = el("circle", { class: j === r.rungs.length - 1 ? "dot top" : j === 0 ? `dot first${r.range_majority ? " ring" : ""}` : "dot mid", cx: x(rg[1]), cy: y, r: j === 0 || j === r.rungs.length - 1 ? 5 : 3.5 });
      c.append(el("title", {}, `${rg[0] === "Base" ? fam : rg[0]}: ${usd(rg[1])} (${int(rg[2])} filings)`));
      g.append(c);
    });
    g.append(el("text", { class: `rise${r.flag ? " flagged" : ""}`, x: W - 12, y: y + 4, "text-anchor": "end" }, pctText(rise(r) * 100, 0) + (r.flag ? " *" : "")));
    const open = async () => { await loadEmployer(r.slug, r.index); $("ladders").scrollIntoView(); };
    g.addEventListener("click", open);
    g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
    svg.append(g);
  });
}
$("compare-family").addEventListener("change", () => { compareAll = false; notice("#compare"); renderCompare(); });
$("compare-sort").addEventListener("change", renderCompare);
$("compare-more").addEventListener("click", () => { compareAll = true; renderCompare(); });
renderCompare();

// Positions
let position = null, limit = 12;
let titleSlug = null, titleRequest = 0;
const MIN_LISTED = meta.thresholds.min_ranked_filings;
async function loadTitle(slug, where) {
  const request = ++titleRequest, data = await get(`title/${slug}.json`);
  if (request !== titleRequest) return; // a newer pick superseded this one
  notice("#positions");
  titleSlug = slug; position = data;
  $("title-input").value = position.title;
  const counts = new Map(), cell = new Map(), perEmployer = new Map();
  for (const f of position.filings) {
    counts.set(f[1], (counts.get(f[1]) || 0) + 1);
    cell.set(`${f[0]}|${f[1]}`, (cell.get(`${f[0]}|${f[1]}`) || 0) + 1);
    perEmployer.set(f[0], (perEmployer.get(f[0]) || 0) + 1);
  }
  // A worksite is offered when at least one employer has enough filings there to be listed.
  const listable = new Set([...cell].filter(([, n]) => n >= MIN_LISTED).map(([k]) => +k.split("|")[1]));
  const top = [...counts].filter(([i]) => listable.has(i)).sort((a, b) => b[1] - a[1] || position.locations[a[0]].localeCompare(position.locations[b[0]]));
  $("location-select").innerHTML = `<option value="-1">All worksites</option>` + top.map(([i, n]) => `<option value="${i}">${esc(position.locations[i])} (${int(n)})</option>`).join("");
  const w = where ? position.locations.indexOf(where) : -1;
  if (w >= 0 && listable.has(w)) $("location-select").value = w;
  applyDefaultMinimum();
  limit = 12;
  renderPosition();
}
// Unless the reader chose a minimum, it is 10 where that ranks at least two employers at the worksite shown, else 5.
let minimumChosen = false;
function applyDefaultMinimum() {
  if (minimumChosen || !position) return;
  const loc = +$("location-select").value, per = new Map();
  for (const f of position.filings) if (loc < 0 || f[1] === loc) per.set(f[0], (per.get(f[0]) || 0) + 1);
  $("min-n").value = [...per.values()].filter((n) => n >= 10).length >= 2 ? 10 : MIN_LISTED;
}
function renderPosition() {
  if (!position) return;
  const loc = +$("location-select").value, minN = +$("min-n").value;
  setState({ t: titleSlug === "software-engineer" && loc < 0 ? null : titleSlug, w: loc < 0 ? null : position.locations[loc], n: minimumChosen ? minN : null });
  const rows = position.filings.filter((f) => loc < 0 || f[1] === loc);
  const groups = new Map();
  for (const f of rows) { if (!groups.has(f[0])) groups.set(f[0], []); groups.get(f[0]).push(f); }
  const ranked = [...groups].filter(([, g]) => g.length >= minN).map(([e, g]) => { const [p25, med, p75] = quartiles(g.map((f) => f[2])); return { e, g, p25, med, p75, rangeMajority: 2 * g.filter((f) => f[4]).length >= g.length }; })
    .sort((a, b) => Math.round(b.med) - Math.round(a.med) || position.employers[a.e].localeCompare(position.employers[b.e]));
  ranked.forEach((r, i) => { r.rank = i && Math.round(ranked[i - 1].med) === Math.round(r.med) ? ranked[i - 1].rank : i + 1; });
  const lo = Math.min(...ranked.map((r) => r.p25)), hi = Math.max(...ranked.map((r) => r.p75)), pct = (w) => ((w - lo) / (hi - lo || 1)) * 100;
  $("position-title").textContent = position.title;
  $("position-where").textContent = loc < 0 ? "All worksites" : position.locations[loc];
  $("position-n").textContent = `${int(rows.length)} filings, ${int(ranked.length)} ${ranked.length === 1 ? "employer" : "employers"} with ${minN}+`;
  const table = $("position-table");
  table.innerHTML = ranked.length === 0
    ? `<tbody><tr><td>No employer has ${minN} or more filings for this title here. Lower the minimum or choose all worksites.</td></tr></tbody>`
    : `<thead><tr><th aria-label="Rank"></th><th>Employer</th><th class="r">Filings</th><th class="r">Median</th><th class="hide-m">Middle half of filings, ${usd(lo)} to ${usd(hi)}</th></tr></thead><tbody>` +
      ranked.slice(0, limit).map((r) => `<tr tabindex="0" data-e="${r.e}"><td class="pos">${r.rank}</td><td>${esc(position.employers[r.e])}${r.rangeMajority ? ` <span class="tag" title="At least half of these filings state a wage range. Each of those counts at the bottom of its range.">range floor</span>` : ""}</td><td class="r">${int(r.g.length)}</td><td class="r">${usd(r.med)}</td><td class="hide-m"><div class="bar" title="${usd(r.p25)} to ${usd(r.p75)}"><i style="left:${pct(r.p25)}%;width:${Math.max(pct(r.p75) - pct(r.p25), 0.5)}%"></i><b style="left:${pct(r.med)}%"></b></div></td></tr>`).join("") + `</tbody>`;
  $("position-more").hidden = ranked.length <= limit;
  table.querySelectorAll("tr[tabindex]").forEach((tr) => {
    const r = ranked.find((x) => x.e === +tr.dataset.e);
    const open = () => showReceipts(`${position.title} at ${position.employers[r.e]}`,
      `${int(r.g.length)} filings${loc < 0 ? "" : " in " + position.locations[loc]}. Median ${usd(r.med)}; middle half ${usd(r.p25)} to ${usd(r.p75)}.`,
      ["Case number", "Worksite", "Offered base wage"],
      [...r.g].sort((a, b) => b[2] - a[2]).map((f) => [f[3], position.locations[f[1]], usd(f[2])]));
    tr.addEventListener("click", open);
    tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
  });
}
combo($("title-input"), $("title-options"), titles, "filings", (hit) => { notice("#positions"); return loadTitle(hit[3]).catch((err) => { $("title-input").value = position?.title ?? ""; notice("#positions", "That position could not be loaded. Check the connection and choose it again."); throw err; }); }, "No published position matches. A position needs 30 filings and two employers with 5 or more each.");
$("location-select").addEventListener("change", () => { limit = 12; applyDefaultMinimum(); renderPosition(); });
$("min-n").addEventListener("change", () => { limit = 12; minimumChosen = true; renderPosition(); });
$("position-more").addEventListener("click", () => { limit += 25; renderPosition(); });
$("position-link").addEventListener("click", (e) => copyLink(e.target, "#positions"));
// The download holds the same employers as the table: none with fewer filings than the chosen minimum.
$("position-csv").addEventListener("click", () => { if (!position) return; const loc = +$("location-select").value, minN = +$("min-n").value;
  const rows = position.filings.filter((f) => loc < 0 || f[1] === loc), per = new Map();
  for (const f of rows) per.set(f[0], (per.get(f[0]) || 0) + 1);
  download(`rung-${titleSlug}.csv`, ["title", "employer", "worksite", "dol_case_number", "annual_base_wage_usd"],
    rows.filter((f) => per.get(f[0]) >= minN).map((f) => [position.title, position.employers[f[0]], position.locations[f[1]], f[3], f[2]])); });
const titleBySlug = new Set(titles.map((t) => t[3]));
if (["5", "10", "25", "50"].includes(state.get("n"))) { $("min-n").value = state.get("n"); minimumChosen = true; }
const wantedTitle = state.get("t");
await part("#positions", async () => {
  const known = !titles.length || titleBySlug.has(wantedTitle);
  await loadTitle(wantedTitle && known ? wantedTitle : "software-engineer", state.get("w"));
  if (wantedTitle && !known) notice("#positions", "This link asked for a position that is not published here. Showing Software Engineer.");
});
// A link to a section jumps there before the sections above it are drawn and the fonts load; jump again once both are done,
// then turn on smooth scrolling for clicks. Reloads keep their own position.
const loaded = () => {
  if (!readerMoved && location.hash && performance.getEntriesByType("navigation")[0]?.type === "navigate") $(location.hash.slice(1))?.scrollIntoView();
  document.documentElement.classList.remove("loading");
};
if (document.readyState === "complete") loaded(); else addEventListener("load", loaded, { once: true });

let resizeTimer;
addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => {
  for (const draw of [() => drawHistogram($("histogram"), meta.steps), drawField, drawGrid, drawLaws, renderLadder, renderCompare]) { try { draw(); } catch (err) { console.error(err); } }
}, 150); });
// Back and forward reload only when they change the view in the query; a section link changes only the hash.
addEventListener("popstate", () => { if (new URLSearchParams(location.search).toString() !== state.toString()) location.reload(); });
}
main();

