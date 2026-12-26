// Shared building blocks. Everything is built with DOM nodes and textContent,
// never innerHTML, because prompts, tool arguments and file paths are shown
// verbatim and must not be parsed as markup.

const SVG_NS = "http://www.w3.org/2000/svg";

export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  add(el, kids);
  return el;
}

function add(el, kids) {
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
}

export function svg(tag, attrs, ...kids) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) if (v != null) el.setAttribute(k, v);
  add(el, kids);
  return el;
}

// ── Formatting ───────────────────────────────────────────────────────────────

const nf = new Intl.NumberFormat("en-US");
const DASH = "–"; // shown for "not recorded"; never 0

export const fmt = {
  n: (v) => (v == null ? DASH : nf.format(Math.round(v))),
  compact(v) {
    if (v == null) return DASH;
    const a = Math.abs(v);
    if (a >= 1e9) return (v / 1e9).toFixed(a >= 1e10 ? 0 : 1) + "B";
    if (a >= 1e6) return (v / 1e6).toFixed(a >= 1e7 ? 0 : 1) + "M";
    if (a >= 1e4) return (v / 1e3).toFixed(0) + "k";
    return nf.format(Math.round(v));
  },
  pct: (v, digits = 1) => (v == null ? DASH : (v * 100).toFixed(v > 0 && v < 0.0995 ? digits : 0) + "%"),
  money: (v) => (v == null || v === 0 ? DASH : "$" + v.toFixed(2)),
  ms(v) {
    if (v == null) return DASH;
    return v >= 60000 ? (v / 60000).toFixed(1) + " min" : v >= 1000 ? (v / 1000).toFixed(1) + " s" : Math.round(v) + " ms";
  },
  mins(v) {
    if (v == null) return DASH;
    if (v < 0.5) return "< 1 min"; // timed, and short
    return v >= 60 ? Math.floor(v / 60) + " h " + Math.round(v % 60) + " m" : Math.round(v) + " min";
  },
  date(iso) {
    if (!iso) return DASH;
    const d = new Date(iso);
    if (isNaN(d)) return String(iso).slice(0, 10);
    return d.toLocaleDateString("en-CA") + " " + d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  },
  second(iso) { // date and time to the second
    const d = new Date(iso || NaN);
    return isNaN(d) ? fmt.date(iso) : d.toLocaleDateString("en-CA") + " " + d.toLocaleTimeString("en-GB");
  },
  day(iso) {
    if (!iso) return DASH;
    const d = new Date(iso);
    return isNaN(d) ? String(iso).slice(0, 10) : d.toLocaleDateString("en-CA");
  },
  ago(iso) {
    if (!iso) return DASH;
    const s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (isNaN(s)) return DASH;
    if (s < 3600) return Math.max(1, Math.round(s / 60)) + " min ago";
    if (s < 86400) return Math.round(s / 3600) + " h ago";
    if (s < 86400 * 60) return Math.round(s / 86400) + " d ago";
    return Math.round(s / 86400 / 30) + " mo ago";
  },
  id: (s) => (s && s.length > 13 ? s.slice(0, 8) + "…" + s.slice(-4) : s || DASH),
};

// ── Layout pieces ────────────────────────────────────────────────────────────

export function section(title, lead, ...kids) {
  return h("section", { class: "sec", id: "sec-" + title.toLowerCase().replace(/[^a-z0-9]+/g, "-") },
    h("h2", null, title), lead ? h("p", { class: "lead" }, lead) : null, kids);
}

// A finding: one sentence with the number in it. tone: good | warn | bad | plain
export function finding(tone, ...text) {
  return h("p", { class: "finding tone-" + (tone || "plain") }, h("span", { class: "dot", "aria-hidden": "true" }), h("span", null, text));
}

export const strong = (t) => h("strong", null, t);

export function note(...text) {
  return h("p", { class: "note" }, text);
}

export function empty(text, hint) {
  return h("div", { class: "empty" }, h("p", null, text), hint ? h("p", { class: "note" }, hint) : null);
}

// What could not be loaded, why, and a button that tries again.
export function failed(text, why, retry) {
  return h("div", null, empty(text, why), h("p", { class: "actions" }, h("button", { type: "button", onclick: retry }, "Try again")));
}

export function pill(text, tone) {
  return h("span", { class: "pill" + (tone ? " pill-" + tone : "") }, text);
}

// Small bar inside a table cell: value on the left, bar scaled to `max`.
export function meter(value, max, label, tone) {
  const w = max > 0 && value != null ? Math.max(value > 0 ? 2 : 0, Math.round((value / max) * 100)) : 0;
  return h("span", { class: "meter" },
    h("span", { class: "meter-num" }, label),
    h("span", { class: "meter-track" }, h("span", { class: "meter-fill" + (tone ? " fill-" + tone : ""), style: { width: w + "%" } })));
}

// Click-to-open block. `body` is a node or a function returning a node/promise.
export function disclosure(summary, body, { open = false } = {}) {
  const box = h("div", { class: "disc-body", hidden: !open });
  let loaded = false;
  const btn = h("button", { class: "disc-btn", type: "button", "aria-expanded": String(open) },
    h("span", { class: "caret", "aria-hidden": "true" }), summary);
  const fill = async () => {
    if (loaded) return;
    loaded = true;
    try {
      const node = typeof body === "function" ? await body() : body;
      box.replaceChildren(node);
    } catch (e) {
      box.replaceChildren(empty("Could not load this.", e.message));
      loaded = false;
    }
  };
  btn.addEventListener("click", () => {
    const now = box.hidden;
    box.hidden = !now;
    btn.setAttribute("aria-expanded", String(now));
    if (now) fill();
  });
  if (open) fill();
  return h("div", { class: "disc" }, btn, box);
}

// ── Table with sortable columns and expandable rows ──────────────────────────
// cols: [{ key, label, num, render(row), sort(row), width }]
// expand(row) -> node | promise<node>; rows open in place under the row.
const MIN_COL_PX = 40;

// Lets the user drag the right edge of a column header to set that column's
// width. `name` keys the widths in localStorage, so they survive a re-render.
// Double-clicking an edge returns the table to its automatic layout.
function resizable(tbl, head, cols, name) {
  const store = "coworker.colwidths." + name;
  const ths = [...head.children];
  const apply = (widths) => {
    tbl.classList.add("is-resized");
    ths.forEach((th, i) => { th.style.width = widths[i] + "px"; });
    tbl.style.width = widths.reduce((a, b) => a + b, 0) + "px";
  };
  const reset = () => {
    tbl.classList.remove("is-resized");
    ths.forEach((th, i) => { th.style.width = cols[i].width || ""; });
    tbl.style.width = "";
    try { localStorage.removeItem(store); } catch { /* storage is off: nothing was kept */ }
  };
  try {
    const saved = JSON.parse(localStorage.getItem(store)) || {};
    if (cols.every((c) => saved[c.key] >= MIN_COL_PX)) apply(cols.map((c) => saved[c.key]));
  } catch { /* storage is off or holds something else: keep the automatic layout */ }

  tbl.classList.add("can-resize");
  ths.forEach((th, i) => {
    const grip = h("span", { class: "col-grip", "aria-hidden": "true", title: "Drag to resize. Double-click to reset." });
    grip.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      const widths = ths.map((x) => x.getBoundingClientRect().width);
      const startX = e.clientX, startW = widths[i];
      let moved = false;
      grip.setPointerCapture(e.pointerId);
      const move = (ev) => { moved = true; widths[i] = Math.max(MIN_COL_PX, startW + ev.clientX - startX); apply(widths); };
      const up = () => {
        grip.removeEventListener("pointermove", move);
        grip.removeEventListener("pointerup", up);
        if (!moved) return; // a click on the edge is not a resize
        try { localStorage.setItem(store, JSON.stringify(Object.fromEntries(cols.map((c, j) => [c.key, Math.round(widths[j])])))); }
        catch { /* storage is off: the widths last until the next render */ }
      };
      grip.addEventListener("pointermove", move);
      grip.addEventListener("pointerup", up);
    });
    grip.addEventListener("dblclick", reset);
    th.append(grip);
  });
}

export function table({ cols, rows, expand, emptyText = "Nothing recorded for this filter.", limit = 0, sortBy, sortDir = -1, resize }) {
  if (!rows || !rows.length) return empty(emptyText);
  let sort = sortBy ? { key: sortBy, dir: sortDir } : null;
  let shown = limit || rows.length;
  const tbody = h("tbody");
  const more = h("button", { class: "more", type: "button" });
  const val = (col, row) => { const v = col.sort ? col.sort(row) : row[col.key]; return v === "" ? null : v; };

  // A line is made once, so that an opened one stays open when more are shown or the order changes.
  const lines = new Map();
  function make(row) {
    const tr = h("tr", { class: expand ? "can-open" : null });
    cols.forEach((c, i) => {
      const cell = c.render ? c.render(row) : row[c.key];
      const td = h("td", { class: c.num ? "num" : null }, cell == null || cell === "" ? DASH : cell);
      if (i === 0 && expand) td.prepend(h("span", { class: "caret", "aria-hidden": "true" }));
      tr.append(td);
    });
    if (!expand) return [tr];
    const detail = h("tr", { class: "detail", hidden: true }, h("td", { colspan: cols.length }));
    let loaded = false;
    const toggle = async () => {
      const opening = detail.hidden;
      detail.hidden = !opening;
      tr.classList.toggle("is-open", opening);
      tr.setAttribute("aria-expanded", String(opening));
      if (opening && !loaded) {
        loaded = true;
        const td = detail.firstChild;
        td.replaceChildren(h("p", { class: "note" }, "Loading…"));
        try { td.replaceChildren(await expand(row)); }
        catch (e) { td.replaceChildren(empty("Could not load this.", e.message)); loaded = false; }
      }
    };
    tr.tabIndex = 0;
    tr.setAttribute("aria-expanded", "false");
    tr.addEventListener("click", (e) => { if (!e.target.closest("a,button,input,select")) toggle(); });
    tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } });
    return [tr, detail];
  }

  function draw() {
    let list = rows;
    if (sort) {
      const col = cols.find((c) => c.key === sort.key);
      list = [...rows].sort((a, b) => {
        const x = val(col, a), y = val(col, b);
        if (x == null && y == null) return 0;
        if (x == null) return 1; // unknown values sort last in either direction
        if (y == null) return -1;
        return (x > y ? 1 : x < y ? -1 : 0) * sort.dir;
      });
    }
    tbody.replaceChildren();
    for (const row of list.slice(0, shown)) {
      if (!lines.has(row)) lines.set(row, make(row));
      tbody.append(...lines.get(row));
    }
    more.hidden = shown >= list.length;
    more.textContent = `Show ${Math.min(limit || 50, list.length - shown)} more of ${list.length - shown}`;
  }

  const head = h("tr", null, cols.map((c) => {
    const th = h("th", { class: c.num ? "num" : null, style: c.width ? { width: c.width } : null, scope: "col" });
    const btn = h("button", { type: "button", class: "th-btn", title: c.title || null }, c.label);
    btn.addEventListener("click", () => {
      sort = sort && sort.key === c.key ? { key: c.key, dir: -sort.dir } : { key: c.key, dir: c.num ? -1 : 1 };
      head.querySelectorAll("th").forEach((x) => x.removeAttribute("aria-sort"));
      th.setAttribute("aria-sort", sort.dir === 1 ? "ascending" : "descending");
      draw();
    });
    th.append(btn);
    return th;
  }));
  more.addEventListener("click", () => { shown += limit || 50; draw(); });
  draw();
  const tbl = h("table", null, h("thead", null, head), tbody);
  if (resize) resizable(tbl, head, cols, resize);
  return h("div", { class: "table-wrap" }, tbl, more);
}

// ── Charts (plain SVG and CSS, no library) ───────────────────────────────────

// Horizontal bars: [{ label, value, sub, tone }]
export function bars(items, { format = fmt.n, max, wide = false } = {}) {
  if (!items.length) return empty("Nothing recorded for this filter.");
  const top = max ?? Math.max(...items.map((i) => i.value || 0), 1);
  return h("div", { class: "bars" + (wide ? " wide" : "") }, items.map((i) =>
    h("div", { class: "bar-row" },
      h("span", { class: "bar-label", title: i.label }, i.label),
      h("span", { class: "bar-track" },
        h("span", { class: "bar-fill" + (i.tone ? " fill-" + i.tone : ""), style: { width: Math.max(i.value > 0 ? 0.6 : 0, (i.value / top) * 100) + "%" } })),
      h("span", { class: "bar-value" }, format(i.value), i.sub ? h("span", { class: "bar-sub" }, " " + i.sub) : null))));
}

// Vertical columns over time. series: [{ x, parts: [{ value, tone, name }] }]
// Built from plain boxes so labels keep their shape at any width.
export function columns(series, { height = 120, format = fmt.n, every } = {}) {
  if (!series.length) return empty("Nothing recorded for this filter.");
  const totals = series.map((s) => s.parts.reduce((a, p) => a + (p.value || 0), 0));
  const top = Math.max(...totals, 0);
  if (!top) return empty("Nothing recorded for this filter.");
  const step = every || Math.ceil(series.length / 8);
  const dense = series.length > 45;
  return h("div", { class: "chart" },
    h("p", { class: "chart-max" }, "Tallest bar: " + format(top)),
    h("div", { class: "cols" + (dense ? " dense" : ""), style: { height: height + "px" }, role: "img" }, series.map((s, i) => {
      const tip = `${s.x}: ` + (s.parts.filter((p) => p.value).map((p) => `${p.name ? p.name + " " : ""}${format(p.value)}`).join(", ") || (s.parts.some((p) => p.value != null) ? "0" : "not recorded"));
      return h("div", { class: "col", title: tip },
        s.parts.filter((p) => p.value > 0).reverse().map((p) =>
          h("span", { class: "fill-" + (p.tone || "accent"), style: { height: (p.value / top) * 100 + "%" } })));
    })),
    h("div", { class: "cols-x" + (dense ? " dense" : "") }, series.map((s, i) =>
      h("span", null, i % step === 0 ? (String(s.x).length > 7 ? String(s.x).slice(5) : String(s.x)) : ""))));
}

export function spark(values, tone = "accent") {
  if (!values.length) return h("span");
  const W = 96, H = 22, top = Math.max(...values, 1);
  const pts = values.map((v, i) => `${(i / Math.max(values.length - 1, 1)) * W},${H - 2 - (v / top) * (H - 4)}`).join(" ");
  return svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "spark stroke-" + tone, "aria-hidden": "true" },
    svg("polyline", { points: pts, fill: "none" }));
}

// What comes before what: each node stands in a column to the right of everything it needs,
// and an arrow goes from what comes first to what needs it.
// nodes: [{ name, sub, dim }], edges: [{ from, to }]. A node with no edge is not drawn; the
// caller names those in words. Returns null when no node has an edge.
let flows = 0;

// The edges that close a circle, found by walking from each node along its arrows. Without them
// every node has a column to the right of all it needs; they are drawn running back.
export function closing(edges) {
  const next = new Map(), state = new Map(), back = new Set();
  for (const e of edges) next.set(e.from, [...(next.get(e.from) || []), e]);
  for (const start of next.keys()) {
    if (state.has(start)) continue;
    const path = [[start, 0]];
    state.set(start, "open");
    while (path.length) {
      const top = path[path.length - 1], e = (next.get(top[0]) || [])[top[1]++];
      if (!e) { state.set(top[0], "done"); path.pop(); }
      else if (state.get(e.to) === "open") back.add(e);
      else if (!state.has(e.to)) { state.set(e.to, "open"); path.push([e.to, 0]); }
    }
  }
  return back;
}

// Roughly how many ordinary letters wide a text is: Chinese characters take two, capitals more than one.
const wide = (c) => (c > "\u10ff" ? 1.9 : /[A-Zmw@%]/.test(c) ? 1.35 : 1);
const units = (text) => [...text].reduce((sum, c) => sum + wide(c), 0);
function cut(text, most) {
  if (units(text) <= most) return text;
  let kept = "", used = 1;
  for (const c of text) { used += wide(c); if (used > most) break; kept += c; }
  return kept + "…";
}
export function flow(nodes, edges, { label = "" } = {}) {
  const linked = new Set(edges.flatMap((e) => [e.from, e.to]));
  const shown = nodes.filter((n) => linked.has(n.name));
  if (!shown.length) return null;
  // A node's column is one more than the furthest column of what it needs.
  const back = closing(edges), ahead = edges.filter((e) => !back.has(e));
  const col = new Map(shown.map((n) => [n.name, 0]));
  for (let round = 0; round < shown.length; round++) {
    let moved = false;
    for (const e of ahead) {
      const next = col.get(e.from) + 1;
      if (col.get(e.to) < next) { col.set(e.to, next); moved = true; }
    }
    if (!moved) break;
  }
  const COL = 210, ROW = 52, BOX_H = 38, PAD = 20, CHARS = 24, MAX_W = 190; // a box is never wider, so columns keep a gap
  const rows = new Map(), at = new Map();
  for (const n of shown) {
    const c = col.get(n.name), r = rows.get(c) || 0;
    rows.set(c, r + 1);
    const text = cut(n.name, CHARS), sub = cut(n.sub || "", CHARS / 0.85);
    const w = Math.min(MAX_W, Math.max(64, Math.round(18 + 7.1 * Math.max(units(text), units(sub) * 0.85))));
    at.set(n.name, { x: PAD + c * COL, y: PAD + r * ROW, w, text, sub, c });
  }
  // The boxes of a column are equally wide, so an arrow that leaves one does not cross its neighbour.
  for (const c of rows.keys()) {
    const boxes = [...at.values()].filter((b) => b.c === c), w = Math.max(...boxes.map((b) => b.w));
    for (const b of boxes) b.w = w;
  }
  const W = PAD * 2 + Math.max(...col.values()) * COL + Math.max(...[...at.values()].map((b) => b.w));
  const H = PAD * 2 + (Math.max(...rows.values()) - 1) * ROW + BOX_H;
  const tip = "flow-tip-" + ++flows;
  const said = edges.map((e) => `${e.from} comes before ${e.to}`).join("; ");
  return h("div", { class: "flow-wrap" },
    svg("svg", { class: "flow", width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": (label ? label + ": " : "") + said },
      svg("defs", null, svg("marker", { id: tip, viewBox: "0 0 8 8", refX: 7, refY: 4, markerWidth: 7, markerHeight: 7, orient: "auto" },
        svg("path", { d: "M0,0 L8,4 L0,8 z", class: "flow-tip" }))),
      edges.map((e) => {
        const a = at.get(e.from), b = at.get(e.to);
        const sx = a.x + a.w, sy = a.y + BOX_H / 2, tx = b.x, ty = b.y + BOX_H / 2, bend = Math.max(36, Math.abs(tx - sx) / 2);
        // An arrow that passes a column would run behind the boxes there, so it runs between two rows instead.
        const lane = ty >= sy ? a.y + BOX_H + (ROW - BOX_H) / 2 : a.y - (ROW - BOX_H) / 2, turn = COL - MAX_W;
        const under = a.y + BOX_H + 3; // an arrow that closes a circle runs back below its own row
        const d = back.has(e)
          ? `M${sx},${sy} C${sx + turn},${sy} ${sx + turn},${under} ${sx},${under} L${tx},${under} C${tx - turn},${under} ${tx - turn},${ty} ${tx},${ty}`
          : b.c - a.c > 1
          ? `M${sx},${sy} C${sx + turn / 2},${sy} ${sx + turn / 2},${lane} ${sx + turn},${lane} L${tx - turn},${lane} C${tx - turn / 2},${lane} ${tx - turn / 2},${ty} ${tx},${ty}`
          : `M${sx},${sy} C${sx + bend},${sy} ${tx - bend},${ty} ${tx},${ty}`;
        return svg("path", { class: "flow-edge" + (back.has(e) ? " is-back" : ""), d, "marker-end": `url(#${tip})` },
          svg("title", null, `${e.from} comes before ${e.to}`));
      }),
      shown.map((n) => {
        const b = at.get(n.name);
        return svg("g", { class: "flow-node" + (n.dim ? " is-dim" : ""), "data-name": n.name },
          svg("title", null, n.name + (n.sub ? ": " + n.sub : "")),
          svg("rect", { x: b.x, y: b.y, width: b.w, height: BOX_H, rx: 8 }),
          svg("text", { x: b.x + 9, y: b.y + (n.sub ? 16 : 23) }, b.text),
          n.sub ? svg("text", { x: b.x + 9, y: b.y + 30, class: "flow-sub" }, b.sub) : null);
      })));
}

const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

// Weekday × hour grid. cells: [{ dow, hour, c }]
export function heatmap(cells) {
  const grid = Array.from({ length: 7 }, () => Array(24).fill(0));
  let top = 0;
  for (const c of cells) { grid[c.dow][c.hour] = c.c; top = Math.max(top, c.c); }
  const order = [1, 2, 3, 4, 5, 6, 0]; // Monday first
  const el = h("div", { class: "heat", role: "img", "aria-label": "Prompts by weekday and hour" });
  el.append(h("span"));
  for (let hr = 0; hr < 24; hr++) el.append(h("span", { class: "heat-hour" }, hr % 3 === 0 ? String(hr).padStart(2, "0") : ""));
  for (const d of order) {
    el.append(h("span", { class: "heat-day" }, DAYS[d]));
    for (let hr = 0; hr < 24; hr++) {
      const v = grid[d][hr];
      const level = v === 0 ? 0 : Math.min(5, 1 + Math.floor((v / top) * 4.999));
      el.append(h("span", { class: "heat-cell lv" + level, title: `${DAYS[d]} ${String(hr).padStart(2, "0")}:00, ${v} prompts` }));
    }
  }
  return el;
}

// Stages narrowing downward: [{ stage, value }]
export function funnel(stages) {
  const top = Math.max(...stages.map((s) => s.value || 0), 1);
  return h("ol", { class: "funnel" }, stages.map((s) =>
    h("li", null,
      h("span", { class: "funnel-num" }, s.value == null ? DASH : fmt.n(s.value)),
      h("span", { class: "funnel-bar", style: { width: (s.value == null ? 0 : s.value / top * 100) + "%" } }),
      h("span", { class: "funnel-label" }, s.stage))));
}

// A row of plain figures separated by hairlines.
export function ledger(items) {
  return h("dl", { class: "ledger" }, items.map((i) =>
    h("div", null, h("dt", null, i.label), h("dd", null, i.value, i.spark || null), i.sub ? h("p", { class: "ledger-sub" }, i.sub) : null)));
}

export function link(text, href, cls) {
  return h("a", { href, class: cls || null }, text);
}

export function pre(text) {
  return h("pre", { class: "raw" }, text == null || text === "" ? "(empty)" : text);
}

// Tool arguments are stored as JSON text; show them indented when they parse.
export function pretty(text) {
  try { return JSON.stringify(JSON.parse(text), null, 2); } catch { return text; }
}
