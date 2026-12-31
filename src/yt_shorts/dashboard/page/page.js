/* Draws the figures the dashboard's server sends. It works nothing out: every
   percentage, total and sentence with a number in it comes from figures.py. */
const $ = (s, root = document) => root.querySelector(s);
const make = (tag, props = {}, ...kids) => { const el = Object.assign(document.createElement(tag), props); el.append(...kids); return el; };
const svg = (tag, attrs, text) => { const el = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const k in attrs) el.setAttribute(k, attrs[k]); if (text != null) el.textContent = text; return el; };
const fmt = v => v.toLocaleString("en-US");
const some = (v, noun) => `${fmt(v)} ${noun}${v === 1 ? "" : "s"}`;
const hours = v => `${v.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} h`;
let data = null, period = "weekly", sort = { key: "views", down: true };

/* New content in place of the old, keeping the keyboard where it was */
function redraw(box, ...content) {
  const held = document.activeElement, key = box.contains(held) && held.dataset.key;
  box.replaceChildren(...content);
  if (key) [...box.querySelectorAll("[data-key]")].find(el => el.dataset.key === key)?.focus();
}

/* Growth: headline, comparisons, chart */
function drawGrowth() {
  const d = data[period];
  $("#headline").textContent = d.headline;
  $("#facts").replaceChildren(...d.facts.map(([lead, rest]) => make("p", {}, make("b", { textContent: lead }), rest && `, ${rest}`)));
  for (const [id, words] of [["#note", d.note], ["#sofar", d.sofar]]) { $(id).textContent = words; $(id).hidden = !words; }
  document.querySelectorAll(".switch button").forEach(b => b.setAttribute("aria-pressed", b.value === period));
  $("#chart").hidden = !d.views.length;
  if (d.views.length) drawChart(d);
}

/* Round steps for the scale. Views are whole, so a step is never less than one. */
function scale(top) {
  const raw = top / 4, mag = Math.max(1, 10 ** Math.floor(Math.log10(raw || 1)));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw && Number.isInteger(s));
  return { step, max: Math.max(1, Math.ceil(top / step)) * step };
}

function drawChart(d) {
  const { step, max } = scale(Math.max(...d.views, ...d.engaged));
  const box = $("#chart"), W = box.clientWidth, H = +getComputedStyle(box).getPropertyValue("--chart-height"), L = Math.max(46, fmt(max).length * 7.5 + 8), R = 118, T = 32, B = H - 26, last = d.views.length - 1;
  const slot = last ? (W - L - R - 24) / last : 48;
  const x = i => W - R - 12 - (last - i) * slot, y = v => B - (B - T) * v / max;
  const s = svg("svg", { height: H, "aria-hidden": "true" });
  for (let v = 0; v <= max; v += step) s.append(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--divider)" }), svg("text", { x: L - 8, y: y(v) + 4, "text-anchor": "end" }, fmt(v)));
  const every = Math.ceil(58 / slot);
  d.axis.forEach((t, i) => (last - i) % every || s.append(svg("text", { x: x(i), y: H - 6, "text-anchor": "middle" }, t)));
  if (d.mark != null) {
    const m = (x(d.mark) + x(d.mark - 1)) / 2, wide = 226, left = m > wide + 24, at = left ? m - 8 : Math.min(m + 8, W - wide), clear = left || at > m + 4;
    s.append(svg("line", { class: "mark", x1: m, x2: m, y1: clear ? 6 : 23, y2: B, stroke: "var(--text-muted)", "stroke-width": 1.5, "stroke-dasharray": "6 4" }), svg("text", { x: at, y: 16, "text-anchor": left ? "end" : "start" }, "Views counted differently from 16 Nov"));
  }
  const cross = svg("line", { y1: T - 6, y2: B, stroke: "var(--text-muted)", visibility: "hidden" }); s.append(cross);
  const ends = [[d.views, "main", "Views", "view"], [d.engaged, "highlight", "Engaged views", "engaged view"]].map(([v, c, name, noun]) => ({ v, c, name, noun, at: y(v[last]) }));
  let a = ends[0].at, b = ends[1].at; const gap = 40 - (b - a); if (gap > 0) { a -= gap / 2; b += gap / 2; }
  const low = b + 20 - B; if (low > 0) { a -= low; b -= low; }
  ends.forEach((e, k) => {
    const label = [a, b][k];
    s.append(svg("polyline", { points: e.v.map((v, i) => `${x(i)},${y(v)}`).join(" "), fill: "none", stroke: `var(--chart-${e.c})`, "stroke-width": 2.5, "stroke-linejoin": "round", "stroke-linecap": "round" }));
    if (Math.abs(label - e.at) > 3) s.append(svg("line", { x1: x(last) + 7, y1: e.at, x2: x(last) + 17, y2: label, stroke: "var(--text-muted)" }));
    s.append(svg("circle", { cx: x(last), cy: e.at, r: 5, fill: `var(--chart-${e.c})`, stroke: "var(--page)", "stroke-width": 2 }),
      svg("text", { class: "value", x: x(last) + 20, y: label + 3 }, fmt(e.v[last])), svg("text", { x: x(last) + 20, y: label + 19 }, e.name));
  });
  const tip = make("div", { className: "tip", hidden: true });
  const show = i => {
    cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
    tip.replaceChildren(make("span", { className: "muted", textContent: d.names[i] }), ...ends.map(e => { const key = make("i"); key.style.background = `var(--chart-${e.c})`; return make("p", {}, key, make("b", { textContent: fmt(e.v[i]) }), make("span", { className: "muted", textContent: e.v[i] === 1 ? e.noun : `${e.noun}s` })); }));
    tip.hidden = false; tip.style.top = `${T}px`; tip.style.left = `${x(i) > W / 2 ? x(i) - tip.offsetWidth - 12 : x(i) + 12}px`;
  };
  const hide = () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); };
  const spots = d.names.map((name, i) => {
    const el = make("button", { type: "button", tabIndex: i === last ? 0 : -1, onpointerenter: () => show(i), onpointerleave: hide, onfocus: () => show(i), onblur: hide });
    el.dataset.key = name;
    el.setAttribute("aria-label", `${name}: ${some(d.views[i], "view")}, ${some(d.engaged[i], "engaged view")}`);
    const from = Math.max(x(i) - slot / 2, L - 12), to = Math.min(x(i) + slot / 2, W - R + 12);
    el.style.cssText = `left:${from}px;width:${to - from}px;top:${T - 6}px;height:${B - T + 6}px`;
    el.onkeydown = e => { const to = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: last }[e.key]; if (spots[to]) { e.preventDefault(); el.tabIndex = -1; spots[to].tabIndex = 0; spots[to].focus(); } };
    return el;
  });
  const table = make("table", { className: "sr" }, make("caption", { textContent: `Views and engaged views by ${d.unit}` }));
  const rows = [[d.unit === "week" ? "Week" : "Month", "Views", "Engaged views"], ...d.names.map((name, i) => [name, fmt(d.views[i]), fmt(d.engaged[i])])];
  rows.forEach((r, i) => table.append(make("tr", {}, ...r.map(c => make(i ? "td" : "th", { textContent: c })))));
  redraw(box, s, ...spots, tip, table);
}

/* Totals */
function drawTotals() {
  $("#totals").replaceChildren(...data.totals.map(([name, value]) => make("div", {}, make("dt", {}, ...name.split(/ (?=to |per )/).flatMap((part, i) => i ? [" ", make("span", { textContent: part })] : [part])), make("dd", { textContent: value }))));
}

/* Shorts: sortable table */
const COLUMNS = [["title", "Short"], ["published", "Published"], ["views", "Views"], ["likes", "Likes"], ["comments", "Comments"], ["watch", "Watch time"]];
const MISSING = { views: "YouTube gives no view count", likes: "Likes are hidden", comments: "Comments are off" };
function compare(p, q) {
  const by = sort.key === "published" ? "date" : sort.key, a = p[by], b = q[by];
  if (a == null || b == null) return (a == null) - (b == null);  // missing values last, whichever way it is sorted
  return (typeof a === "string" ? a.localeCompare(b) : a - b) * (sort.down ? -1 : 1);
}
function cell(short, key) {
  if (key === "title") {
    const link = make("a", { href: short.url, target: "_blank", rel: "noreferrer", textContent: short.title });
    link.dataset.key = short.url;
    return make("th", { className: "title", scope: "row" }, link);
  }
  const td = make("td", { className: key }), value = short[key];
  if (key === "published") td.textContent = value;
  else if (key === "watch") td.textContent = value == null ? "Not yet" : hours(value);
  else if (value != null) td.textContent = fmt(value);
  else {
    const dash = make("span", { textContent: "–", title: MISSING[key] }); dash.setAttribute("aria-hidden", "true");
    td.append(dash, make("span", { className: "sr", textContent: MISSING[key] }));
  }
  return td;
}
function drawShorts() {
  const head = make("tr", {}, ...COLUMNS.map(([key, name]) => {
    const b = make("button", { type: "button", textContent: name, onclick: () => { sort = { key, down: sort.key === key ? !sort.down : key !== "title" }; drawShorts(); } });
    b.dataset.key = key;
    const th = make("th", { className: key, scope: "col" }, b); if (sort.key === key) th.setAttribute("aria-sort", sort.down ? "descending" : "ascending"); return th;
  }));
  const rows = [...data.shorts].sort(compare).map(r => make("tr", {}, ...COLUMNS.map(([key]) => cell(r, key))));
  redraw($("#shorts"), make("caption", { className: "sr", textContent: "Every short that isn’t private" }), make("thead", {}, head), make("tbody", {}, ...rows));
  $("#shorts").hidden = !rows.length; $("#none").hidden = !!rows.length;
  $("#left-out").textContent = data.leftOut; $("#left-out").hidden = !data.leftOut;
}

/* Messages. Commands arrive between backticks. */
const ICONS = {
  problem: [["circle", { cx: 12, cy: 12, r: 9.5 }], ["path", { d: "M12 7v6M12 16.5v.5" }]],
  waiting: [["path", { d: "M12 2.5a9.5 9.5 0 1 1-9.5 9.5" }]],
};
function tell(kind, words) {
  $("#message").hidden = !words;
  if (!words) return;
  const icon = svg("svg", { viewBox: "0 0 24 24", class: kind, fill: "none", stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round", "aria-hidden": "true" });
  icon.append(...ICONS[kind].map(([tag, attrs]) => svg(tag, attrs)));
  $("#message").replaceChildren(icon, make("span", {}, ...words.split("`").map((part, i) => i % 2 ? make("code", { textContent: part }) : part)));
}

/* Getting the figures */
function show({ figures, problem }) {
  if (figures) {
    data = figures;
    $("#channel").textContent = data.channel; document.title = `${data.channel}: dashboard`;
    $("#updated").textContent = data.updated;
    document.querySelectorAll("section").forEach(s => s.hidden = false);
    drawGrowth(); drawTotals(); drawShorts();
  }
  tell("problem", problem);
}
async function ask(method, path) {
  const answer = await fetch(path, { method });
  if (!answer.ok) throw new Error(`${path} answered ${answer.status}`);
  return answer.json();
}
async function refresh() {
  const button = $(".refresh");
  if (button.getAttribute("aria-disabled") === "true") return;
  button.setAttribute("aria-disabled", "true"); button.textContent = "Refreshing";
  if (!data) tell("waiting", "Getting your figures from YouTube");
  try { show(await ask("POST", "/refresh")); }
  catch { tell("problem", "The dashboard isn’t answering. Look at its terminal window, or start it again with `uv run yt-shorts dashboard`."); }
  button.setAttribute("aria-disabled", "false"); button.textContent = "Refresh";
}

document.querySelectorAll(".switch button").forEach(b => b.onclick = () => { period = b.value; drawGrowth(); });
$(".refresh").onclick = refresh;
let width = 0;
new ResizeObserver(([box]) => { if (box.contentRect.width !== width) { width = box.contentRect.width; if (data) drawGrowth(); } }).observe($("#chart"));
ask("GET", "/figures").then(show).catch(() => {}).then(refresh);
