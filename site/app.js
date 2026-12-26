"use strict";
// Energy Manager tariff plan library. Plain JS, no build. Plan names are other people's text: the DOM is built from
// text nodes only (h()), never innerHTML.

const STATES = ["NSW", "ACT", "VIC", "QLD", "SA", "TAS"];
const IMPORT_BUCKETS = [
  // key, label, window count, colour
  ["peak", "Peak", 3, "#d64545"],
  ["shoulder", "Shoulder", 3, "#e0a100"],
  ["offpeak", "Off-peak", 3, "#2b7bd6"],
  ["additional", "Additional", 1, "#7a5af5"],
  ["free", "Free", 1, "#1d9a4f"],
];
const EXPORT_COLOURS = ["#0f7a6c", "#3aa391", "#8fcfc2", "#2f5d57", "#5fb8a8", "#b5e0d7", "#1c4842"];
// Plan file v3 (main-v3): periods with days (mon..sun) and months (1-12); missing means every day / all year
const DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const FEATURES = {
  free: "Free Window",
  grid: "Grid Charging",
  battery: "Battery Export Window",
  cap: "Export Cap",
  tiered: "Tiered Feed-in",
};
// How the page heading names a feature filter ("Electricity Plans … with a Free Window")
const FEATURE_PHRASE = {
  free: "with a Free Window",
  grid: "with Grid Charging",
  battery: "with a Battery Export Window",
  cap: "with an Export Cap",
  tiered: "with a Tiered Feed-in",
};
const STATUS_PHRASE = {
  in_em: "in Energy Manager",
  not_em: "not in Energy Manager yet",
  hand: "hand-made",
  faithful: "converted exactly",
  loss: "converted with simplifications",
};
const PAGE = 200;

const cache = { library: null, states: {}, unsupported: null, postcodes: undefined };
const SAVED_POSTCODE = "em-tariffs-postcode";
const view = { shown: PAGE };

// ---------- helpers ----------
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") el.className = value;
    else if (key === "style") el.style.cssText = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

async function getJSON(url) {
  const res = await fetch(url, { cache: "no-cache" });
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  return res.json();
}

async function library() {
  if (!cache.library) cache.library = await getJSON("data/library.json");
  return cache.library;
}

async function statePlans(state) {
  if (!cache.states[state]) {
    const data = await getJSON(`data/${encodeURIComponent(state)}.json`);
    cache.states[state] = data.plans.map((p) => ({ ...p, types: p.types || [], sum: summarise(p.doc) }));
  }
  return cache.states[state];
}

async function postcodeTable() {
  if (cache.postcodes === undefined) {
    try { cache.postcodes = (await getJSON("data/postcodes.json")).postcodes; } catch { cache.postcodes = null; }
  }
  return cache.postcodes;
}

// The state a postcode's first digit gives, with the ACT's ranges inside NSW's (as UTA's browser).
function postcodeState(code) {
  if (!/^\d{4}$/.test(code) || code[0] === "1") return null;
  const n = Number(code);
  if ((n >= 200 && n <= 299) || (n >= 2600 && n <= 2618) || (n >= 2900 && n <= 2920)) return "ACT";
  if (code[0] === "0") return n >= 800 ? "NT" : null;
  return { 2: "NSW", 3: "VIC", 8: "VIC", 4: "QLD", 9: "QLD", 5: "SA", 6: "WA", 7: "TAS" }[code[0]] || null;
}

// A postcode's state and networks (most plans on Energy Made Easy first).
async function postcodeInfo(code) {
  if (!code) return null;
  const table = await postcodeTable();
  const found = (table && table[code]) || {};
  const networks = Object.keys(found).sort((a, b) => found[b] - found[a] || (a < b ? -1 : 1));
  return { code, region: postcodeState(code), networks };
}

function savedPostcode(value) {
  try {
    if (value === undefined) return localStorage.getItem(SAVED_POSTCODE) || "";
    if (value) localStorage.setItem(SAVED_POSTCODE, value); else localStorage.removeItem(SAVED_POSTCODE);
  } catch { /* storage may be unavailable */ }
  return value || "";
}

const cents = (v) => (v === null || v === undefined ? "–" : `${(v * 100).toFixed(2)}c`);
const dollars = (v) => (v === null || v === undefined ? "–" : `$${Number(v).toFixed(4)}`);
const hm = (t) => (t || "00:00:00").slice(0, 5);
const mins = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));

function route() {
  const hash = decodeURIComponent(location.hash.replace(/^#\/?/, ""));
  const [path, query = ""] = hash.split("?");
  return { parts: path.split("/").filter(Boolean), params: new URLSearchParams(query) };
}

function go(parts, params) {
  const q = params && [...params].length ? `?${params}` : "";
  location.hash = `#/${parts.map(encodeURIComponent).join("/")}${q}`;
}

function setNav(name) {
  for (const a of document.querySelectorAll("[data-nav]")) a.classList.toggle("active", a.dataset.nav === name);
}

// ---------- reading an EM plan ----------
const ent = (e, kind, key) => e[`input_${kind}.other_${key}`];

function slotWindows(e, key, count) {
  const out = [];
  for (let i = 1; i <= count; i++) {
    if (!ent(e, "boolean", `${key}_${i}`)) continue;
    out.push({ i, start: ent(e, "datetime", `${key}_${i}_start`), end: ent(e, "datetime", `${key}_${i}_end`) });
  }
  return out;
}

function windowText(w) {
  return w.start === w.end ? "All day" : `${hm(w.start)}–${hm(w.end) === "00:00" ? "24:00" : hm(w.end)}`;
}

function minutesOfWindow(w) {
  const a = mins(w.start);
  const b = mins(w.end);
  if (a === b) return [[0, 1440]];
  if (b > a) return [[a, b]];
  return [[a, 1440], [0, b]].filter(([x, y]) => y > x);
}

function importSlots(e) {
  return IMPORT_BUCKETS.map(([key, label, count, colour]) => {
    const windows = slotWindows(e, key, count);
    if (!windows.length) return null;
    const rate = key === "free" ? 0 : ent(e, "number", `${key}_tariff`);
    const charge = key === "free"
      ? !!ent(e, "boolean", "free_bat_1")
      : windows.some((w) => ent(e, "boolean", `${key}_bat_${w.i}`));
    return { key, label, colour, rate, windows, charge };
  }).filter(Boolean);
}

function exportSlots(e) {
  const out = [];
  for (let i = 1; i <= 3; i++) {
    if (!ent(e, "boolean", `export_${i}`)) continue;
    out.push({
      i,
      label: `Export ${i}`,
      colour: EXPORT_COLOURS[i - 1],
      rate: ent(e, "number", `export_${i}_tariff`),
      windows: [{ start: ent(e, "datetime", `export_${i}_start`), end: ent(e, "datetime", `export_${i}_end`) }],
      // v2 limit types: fixed = exports stop at the cap; tiered = the rate drops to the excess rate after the
      // allowance and exports go on. A v1 file has no limit type: its limit switch means fixed.
      limit: ent(e, "select", `export_${i}_limit_type`) ?? (ent(e, "boolean", `export_${i}_limit`) ? "fixed" : "none"),
      cap: ent(e, "boolean", `export_${i}_limit`) ? ent(e, "number", `export_${i}_kwh`) : 0,
      allowance: ent(e, "number", `export_${i}_kwh`),
      excess: ent(e, "number", `export_${i}_excess_tariff`) ?? 0,
      monthly: ent(e, "select", `export_${i}_limit_reset`) === "billing_period_daily_average",
      battery: !!ent(e, "boolean", `export_${i}_export`),
      floor: ent(e, "number", `export_${i}_battery_limit`),
    });
  }
  return out;
}

// ---------- plan file v3 ----------
const appliesOn = (p, d, m) => (!p.days || p.days.includes(DAY_KEYS[d])) && (!p.months || p.months.includes(m));

// Indexes on a ring (weekdays, months) as runs: "Mon–Fri", "Sat, Sun", "Nov–Mar"; "" when it's all of them
function ringText(items, labels) {
  const n = labels.length;
  if (items.length === n) return "";
  const set = new Set(items);
  const start = items.find((i) => !set.has((i - 1 + n) % n));
  const runs = [];
  let cur = null;
  for (let k = 0; k < n; k++) {
    const x = (start + k) % n;
    if (set.has(x)) { if (cur) cur[1] = x; else { cur = [x, x]; runs.push(cur); } } else cur = null;
  }
  return runs.map(([a, b]) => (a === b ? labels[a] : b === (a + 1) % n ? `${labels[a]}, ${labels[b]}` : `${labels[a]}–${labels[b]}`)).join(", ");
}

function whenText(days, months) {
  return [ringText(days, DAY_LABELS), ringText(months.map((m) => m - 1), MONTH_LABELS)].filter(Boolean).join(", ") || "Every day";
}

// When a set of schedules applies, in words: one schedule's label, or the days and months they cover together
function whenOf(schs, all) {
  if (schs.length === all.length) return "Every day";
  const combos = schs.flatMap((sc) => sc.days.flatMap((d) => sc.months.map((m) => [d, m])));
  return productRows(combos).map(([ds, ms]) => whenText(ds, ms)).join("; ");
}

// (weekday, month) pairs as few days x months rectangles: months with the same days go together
function productRows(combos) {
  const byMonth = new Map();
  for (const [d, m] of combos) {
    if (!byMonth.has(m)) byMonth.set(m, new Set());
    byMonth.get(m).add(d);
  }
  const rows = new Map();
  for (const [m, ds] of byMonth) {
    const days = [...ds].sort((a, b) => a - b);
    const k = days.join(",");
    if (!rows.has(k)) rows.set(k, [days, []]);
    rows.get(k)[1].push(m);
  }
  return [...rows.values()].map(([ds, ms]) => [ds, ms.sort((a, b) => a - b)]);
}

// Table rows: each slot once, with the schedules it appears in (an 8c feed-in on every schedule is one row)
function rowsAcross(sch, part, key) {
  const rows = new Map();
  for (const sc of sch) {
    for (const s of sc[part]) {
      const k = key(s);
      if (!rows.has(k)) rows.set(k, { slot: s, schs: [] });
      rows.get(k).schs.push(sc);
    }
  }
  return [...rows.values()].map((x) => ({ ...x, when: whenOf(x.schs, sch) }));
}

function v3ImportSlots(periods) {
  const out = [];
  for (const [key, label, , colour] of IMPORT_BUCKETS) {
    const byRate = new Map();
    for (const p of periods.filter((x) => x.type === key)) {
      if (!byRate.has(p.tariff)) byRate.set(p.tariff, { key, label, colour, rate: p.tariff, windows: [], charge: false, periods: [] });
      const slot = byRate.get(p.tariff);
      slot.windows.push({ start: p.start, end: p.end });
      slot.charge = slot.charge || p.allow_battery_charging;
      slot.periods.push(p);
    }
    out.push(...[...byRate.values()].sort((a, b) => b.rate - a.rate));
  }
  return out;
}

// Feed-in slots are named by rate across the whole plan, so "Export 1" is the best-paid one wherever it appears
function v3ExportSlots(periods, rates) {
  const slots = new Map();
  for (const p of periods) {
    const rank = rates.indexOf(p.tariff);
    const k = [p.tariff, p.limit_type, p.limit_kwh, p.excess_tariff, p.allow_battery_export, p.battery_limit_pct].join("|");
    if (!slots.has(k)) {
      slots.set(k, {
        label: `Export ${rank + 1}`, colour: EXPORT_COLOURS[rank % EXPORT_COLOURS.length], rate: p.tariff, windows: [],
        limit: p.limit_type, cap: p.limit_type === "fixed" ? p.limit_kwh : 0, allowance: p.limit_kwh,
        excess: p.excess_tariff ?? 0, monthly: p.limit_reset === "billing_period_daily_average",
        battery: !!p.allow_battery_export, floor: p.battery_limit_pct,
      });
    }
    slots.get(k).windows.push({ start: p.start, end: p.end });
  }
  return [...slots.values()].sort((a, b) => b.rate - a.rate);
}

// The plan's schedules: the days and months whose times and rates are the same. A v2 plan has one, "Every day".
function schedulesOf(doc) {
  if (doc.version !== 3) {
    const e = doc.entities;
    return [{ label: "Every day", days: [0, 1, 2, 3, 4, 5, 6], months: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], imp: importSlots(e), exp: exportSlots(e) }];
  }
  const groups = new Map();
  for (let d = 0; d < 7; d++) {
    for (let m = 1; m <= 12; m++) {
      const imp = doc.import_periods.filter((p) => appliesOn(p, d, m));
      const exp = doc.export_periods.filter((p) => appliesOn(p, d, m));
      // grouped by what's priced (not by period id), so days with the same times and rates are one schedule
      const strip = ({ id, days, months, ...rest }) => JSON.stringify(rest);
      const key = [...imp.map(strip).sort(), "|", ...exp.map(strip).sort()].join(",");
      if (!groups.has(key)) groups.set(key, { combos: [], imp, exp });
      groups.get(key).combos.push([d, m]);
    }
  }
  const rates = [...new Set(doc.export_periods.map((p) => p.tariff))].sort((a, b) => b - a);
  const out = [];
  for (const g of groups.values()) {
    for (const [ds, ms] of productRows(g.combos)) out.push({ label: whenText(ds, ms), days: ds, months: ms, imp: v3ImportSlots(g.imp), exp: v3ExportSlots(g.exp, rates) });
  }
  return out.sort((a, b) => a.months[0] - b.months[0] || a.days[0] - b.days[0]);
}

// When feed-in is paid (rate > 0): kind "all" (every minute), "limited" (some) or "none", the paid windows as
// text, and the paid hours for sorting
// Plan types, as the plan library names them (its engine's plan_types; the import puts them in index.json). Controlled
// Load isn't here: those plans aren't in the catalogue. A plan can be several (Time of Use with Demand and EV Plan).
const PLAN_TYPES = ["Single Rate", "Time of Use", "Demand", "EV Plan"];
// Single Rate and Time of Use describe the import prices, so ticking both means either; the rest must all be there
const PRICE_SHAPES = ["Single Rate", "Time of Use"];
// In the heading: "Time of Use EV Electricity Plans"
const TYPE_WORD = { "Single Rate": "Single Rate", "Time of Use": "Time of Use", Demand: "Demand", "EV Plan": "EV" };

// A type from a link, whatever its case (the library's links before 2026-12-23 say "Time of use")
function planType(name) {
  return PLAN_TYPES.find((t) => t.toLowerCase() === name.trim().toLowerCase());
}

// As the library's browser: plans with none of the types (hand-made ones) only show when nothing is ticked
function typesMatch(p, types) {
  const shapes = types.filter((t) => PRICE_SHAPES.includes(t));
  return (!shapes.length || shapes.some((t) => p.types.includes(t))) &&
    types.filter((t) => !PRICE_SHAPES.includes(t)).every((t) => p.types.includes(t));
}

// A drop-down of tick boxes (as the library's browser); it stays open while ticking (the page re-renders each time)
function typePicker(selected, options, onchange) {
  const shown = [...new Set([...options, ...selected])].sort((a, b) => PLAN_TYPES.indexOf(a) - PLAN_TYPES.indexOf(b));
  const details = h("details", { class: "multi", open: view.typePickerOpen },
    h("summary", {}, selected.length ? selected.join(" + ") : "All Plan Types"),
    h("div", { class: "multi-list" },
      shown.map((t) => h("label", { class: "check" },
        h("input", {
          type: "checkbox", checked: selected.includes(t),
          onchange: (e) => onchange(e.target.checked ? [...selected, t] : selected.filter((x) => x !== t)),
        }), t)),
      selected.length ? h("button", { type: "button", onclick: () => onchange([]) }, "Clear") : null));
  details.addEventListener("toggle", () => { view.typePickerOpen = details.open; });
  // Not a <label>: a click on the summary would tick the first box
  return h("div", { class: "field" }, "Plan Type", details);
}

const FEED_IN_KINDS = { all: "All day", limited: "Limited hours", none: "None" };
const FEED_IN_PHRASE = { all: "with All-day Feed-in", limited: "with Limited-hours Feed-in", none: "with no Feed-in" };

function feedIn(exp) {
  const paid = new Array(1440).fill(false);
  for (const s of exp) {
    if (!(s.rate > 0)) continue;
    for (const w of s.windows) for (const [a, b] of minutesOfWindow(w)) for (let m = a; m < b; m++) paid[m] = true;
  }
  const minutes = paid.filter(Boolean).length;
  if (minutes === 1440) return { kind: "all", text: "All day", hours: 24 };
  if (minutes === 0) return { kind: "none", text: "None", hours: 0 };
  const runs = [];
  for (let m = 0; m < 1440; m++) {
    if (paid[m] && (m === 0 || !paid[m - 1])) runs.push([m, m + 1]);
    else if (paid[m]) runs[runs.length - 1][1] = m + 1;
  }
  if (runs.length > 1 && runs[0][0] === 0 && runs[runs.length - 1][1] === 1440) {
    runs[runs.length - 1][1] = runs[0][1]; // joins across midnight
    runs.shift();
  }
  const hhmm = (m) => `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  const text = runs.map(([a, b]) => `${hhmm(a)}–${b === 1440 ? "24:00" : hhmm(b)}`).join(", ");
  return { kind: "limited", text, hours: minutes / 60 };
}

// Feed-in hours over every schedule: all day only if every schedule pays all day
function feedInAll(sch) {
  const each = sch.map((s) => feedIn(s.exp));
  if (each.every((f) => f.kind === "all")) return each[0];
  if (each.every((f) => f.kind === "none")) return each[0];
  const texts = [...new Set(each.map((f) => f.text))];
  return { kind: "limited", text: texts.length === 1 ? texts[0] : "Varies by day or season", hours: Math.min(...each.map((f) => f.hours)) };
}

function summarise(doc) {
  const sch = schedulesOf(doc);
  const imp = sch.flatMap((s) => s.imp);
  const exp = sch.flatMap((s) => s.exp);
  // the dearest rate of each type, across days and seasons
  const rate = (k) => { const r = imp.filter((s) => s.key === k).map((s) => s.rate); return r.length ? Math.max(...r) : null; };
  const free = imp.find((s) => s.key === "free");
  const freeEveryDay = sch.every((s) => s.imp.some((x) => x.key === "free"));
  return {
    peak: rate("peak"),
    shoulder: rate("shoulder"),
    offpeak: rate("offpeak"),
    free: free ? windowText(free.windows[0]) + (freeEveryDay ? "" : " (some days)") : null,
    fit: exp.length ? Math.max(...exp.map((s) => s.rate)) : 0,
    feedIn: feedInAll(sch),
    supply: doc.version === 3 ? doc.supply_charge : doc.entities["input_number.electricity_provider_daily_charge"],
    schedules: sch.length,
    features: {
      free: !!free,
      grid: imp.some((s) => s.key !== "free" && s.charge),
      battery: exp.some((s) => s.battery),
      cap: exp.some((s) => s.limit === "fixed" && s.cap > 0),
      tiered: exp.some((s) => s.limit === "tiered"),
    },
  };
}

// ---------- shared views ----------
// One bar per schedule: rows = [{ label, slots }] ("Every day" for a v2 plan)
function timeline(rows) {
  return h("div", { class: "timeline" },
    rows.map((r) => h("div", { class: "tl-row" }, h("div", { class: "tl-label" }, r.label), timelineBar(r.slots))),
    h("div", { class: "tl-axis" }, h("div"), h("div", {}, ...["00:00", "06:00", "12:00", "18:00", "24:00"].map((t) => h("span", {}, t)))));
}

function timelineBar(slots) {
  const owner = new Array(1440).fill(null);
  for (const s of slots) for (const w of s.windows) for (const [a, b] of minutesOfWindow(w)) {
    for (let m = a; m < b; m++) owner[m] = s;
  }
  const bar = h("div", { class: "tl-bar" });
  let start = 0;
  for (let m = 1; m <= 1440; m++) {
    if (m < 1440 && owner[m] === owner[start]) continue;
    const s = owner[start];
    const width = ((m - start) / 1440) * 100;
    bar.append(h("div", {
      class: "tl-seg",
      style: `width:${width}%;background:${s ? s.colour : "transparent"}`,
      title: s ? `${s.label}: ${String(Math.floor(start / 60)).padStart(2, "0")}:${String(start % 60).padStart(2, "0")}` +
        `–${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}, ${cents(s.rate)}` : "not covered",
    }, width > 6 && s ? h("span", {}, s.label) : null));
    start = m;
  }
  return bar;
}

function legend(slots) {
  const seen = new Map();
  for (const s of slots) seen.set(`${s.label}|${s.rate}`, s);
  return h("div", { class: "legend" }, [...seen.values()].map((s) => h("span", {}, h("i", { style: `background:${s.colour}` }), `${s.label} ${cents(s.rate)}`)));
}

// Status badges; the plan page adds the feature badges ({ features: true }), the list's Status column doesn't
// (the Features filter covers them there)
function badges(p, { features = false } = {}) {
  const out = [];
  if (p.in_em) out.push(h("span", { class: "badge confirmed", title: "In Energy Manager's Available Electricity Plan list" }, "In Energy Manager"));
  if (p.source === "hand") {
    // Only worth saying beside converted plans
    if (cache.library && cache.library.converted) out.push(h("span", { class: "badge plain", title: "Entered by hand by Energy Manager users" }, "Hand-made"));
  }
  else if (p.status === "faithful") out.push(h("span", { class: "badge ok", title: "Every rate, time and allowance Energy Manager uses is in this file" }, "Exact"));
  else out.push(h("span", { class: "badge warn", title: p.losses.join("\n") }, "Simplified"));
  if (p.problems.length) out.push(h("span", { class: "badge err", title: p.problems.join("\n") }, "Fails 24-hour check"));
  if (features) {
    for (const [key, label] of Object.entries(FEATURES)) if (p.sum.features[key]) out.push(h("span", { class: "badge plain" }, label));
  }
  return out;
}

// ---------- plan list ----------
// A converted plan's name ends with its plan ID, "SolarMax TOU (COV1117612MRE3)" (and a feed-in option, "... FiT A"),
// so labels stay unique in Energy Manager. The page shows the name and the ID apart, as UTA's plan browser does.
const PLAN_ID_TAIL = / \(([A-Z0-9]*\d[A-Z0-9]*)(?: FiT (\w+))?\)$/;
function planParts(p) {
  const m = p.doc.plan.match(PLAN_ID_TAIL);
  if (!m) return { name: p.doc.plan, id: p.plan_id || "" };
  return { name: p.doc.plan.slice(0, m.index) + (m[2] ? ` (FiT ${m[2]})` : ""), id: p.plan_id || m[1] };
}

const COLUMNS = [
  ["Retailer", (p) => p.doc.provider, (p) => p.doc.provider],
  ["Plan", (p) => planParts(p).name, (p) => h("a", { href: planHref(p) }, planParts(p).name), "plan"],
  ["Plan ID", (p) => planParts(p).id, (p) => planParts(p).id || "–", "nowrap centre"],
  // State to Supply /day are centred, headings and values (Justin, 2026-12-04)
  ["State", (p) => p.doc.state, (p) => p.doc.state, "centre"],
  ["Network", (p) => p.doc.dnsp, (p) => p.doc.dnsp, "centre"],
  ["From", (p) => p.doc.effective_from, (p) => p.doc.effective_from, "nowrap centre"],
  ["Peak", (p) => p.sum.peak ?? -1, (p) => cents(p.sum.peak), "num centre"],
  ["Shoulder", (p) => p.sum.shoulder ?? -1, (p) => cents(p.sum.shoulder), "num centre"],
  ["Off-peak", (p) => p.sum.offpeak ?? -1, (p) => cents(p.sum.offpeak), "num centre"],
  ["Free", (p) => p.sum.free || "", (p) => p.sum.free || "–", "nowrap centre"],
  ["Feed-in paid", (p) => p.sum.feedIn.hours, (p) => p.sum.feedIn.text, "nowrap centre"],
  ["Best feed-in", (p) => p.sum.fit, (p) => cents(p.sum.fit), "num centre"],
  ["Supply /day", (p) => p.sum.supply, (p) => dollars(p.sum.supply), "num centre"],
  ["Status", (p) => `${p.in_em ? 0 : 1}${p.status}`, (p) => badges(p)],
];

function planHref(p) {
  const q = route().params.get("postcode") || savedPostcode();
  // p.file is the catalogue path, state folder first ("NSW/…json"), so the link is #/plan/NSW/…json
  return `#/plan/${p.file.split("/").map(encodeURIComponent).join("/")}${q ? `?postcode=${encodeURIComponent(q)}` : ""}`;
}

function postcodeNote(pc, plans) {
  if (!pc.region) return h("p", { class: "notice err" }, `${pc.code} isn't a postcode for a supply address: enter 4 digits (not a PO box).`);
  if (pc.region === "WA" || pc.region === "NT") {
    return h("p", { class: "notice warn" }, `${pc.code} is in ${pc.region}. Energy Manager has no plans for ${pc.region} networks.`);
  }
  if (!pc.networks.length) {
    return h("p", { class: "muted" }, `${pc.code} is in ${pc.region}, but Energy Made Easy lists no plans for it, so all of ${pc.region}'s plans are shown.`);
  }
  const empty = pc.networks.filter((n) => !plans.some((p) => p.doc.dnsp === n));
  return h("p", { class: "muted" }, `${pc.code} is supplied by `,
    pc.networks.flatMap((n, i) => [i ? (i === pc.networks.length - 1 ? " or " : ", ") : "", h("b", {}, n)]),
    pc.networks.length > 1 ? ". Postcodes on a network boundary have two: your bill names yours." : ".",
    plans.some((p) => p.excluded_postcodes.length) ? " Plans not sold at this postcode are hidden." : "",
    empty.length ? ` There are no plans on ${empty.join(" or ")} in the library yet.` : "");
}

async function renderList(params) {
  setNav("list");
  const lib = await library();
  const states = STATES.filter((s) => lib.states[s]);
  if (!params.has("postcode") && !params.has("state") && savedPostcode()) params.set("postcode", savedPostcode());
  const pc = await postcodeInfo((params.get("postcode") || "").trim());
  // A postcode picks its networks' states (2620: Essential Energy in NSW and Evoenergy in the ACT)
  const pcStates = pc && pc.networks.length
    ? [...new Set(pc.networks.flatMap((n) => lib.networks[n] || []))]
    : pc && states.includes(pc.region) ? [pc.region] : [];
  // No state chosen (and no postcode): every state's plans
  const chosen = states.includes(params.get("state")) ? params.get("state") : "";
  view.lastList = location.hash || "#/"; // the plan page's back link returns here
  const scope = pcStates.length ? pcStates : chosen ? [chosen] : states;
  const app = document.getElementById("app");
  app.replaceChildren(h("p", { class: "muted" }, chosen || pcStates.length ? `Loading ${scope.join(" and ")}…` : "Loading the plans…"));
  const outside = pc && pc.region && !pc.networks.length && !states.includes(pc.region); // WA, NT
  const plans = outside ? [] : (await Promise.all(scope.map(statePlans))).flat()
    .filter((p) => !pc || !pc.networks.length || pc.networks.includes(p.doc.dnsp))
    .filter((p) => !pc || !pc.region || !p.excluded_postcodes.includes(pc.code));

  const f = {
    dnsp: params.get("dnsp") || "",
    retailer: params.get("retailer") || "",
    q: (params.get("q") || "").toLowerCase(),
    conv: params.get("conv") || "",
    feature: params.get("feature") || "",
    fit: FEED_IN_KINDS[params.get("fit")] ? params.get("fit") : "",
    types: (params.get("type") || "").split(",").map(planType).filter(Boolean)
      .sort((a, b) => PLAN_TYPES.indexOf(a) - PLAN_TYPES.indexOf(b)),
    sort: params.get("sort") || "Plan",
    dir: params.get("dir") === "desc" ? -1 : 1,
  };
  const set = (key, value) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    if (key === "state" || key === "postcode") { next.delete("dnsp"); next.delete("retailer"); }
    if (key === "state") { next.delete("postcode"); savedPostcode(""); }
    if (key === "postcode") { next.delete("state"); savedPostcode(value); }
    view.shown = PAGE;
    go([], next);
  };
  // Any filter in use (sorting isn't a filter, so it's kept when clearing)
  const filtered = !!(pc || chosen || f.dnsp || f.retailer || f.conv || f.feature || f.fit || f.types.length || f.q);
  const clearFilters = () => {
    savedPostcode("");
    const next = new URLSearchParams();
    for (const key of ["sort", "dir"]) if (params.get(key)) next.set(key, params.get(key));
    view.shown = PAGE;
    go([], next);
  };
  // The heading says what's shown: "Electricity Plans for postcode 2580 on the Essential Energy network from GloBird
  // with a Free Window"
  const where = pc && pc.region ? `for postcode ${pc.code}` : chosen ? `in ${chosen}` : "in all states";
  // "Single Rate or Time of Use Demand", "Time of Use EV"
  const typeWords = [f.types.filter((t) => PRICE_SHAPES.includes(t)).map((t) => TYPE_WORD[t]).join(" or "),
    ...f.types.filter((t) => !PRICE_SHAPES.includes(t)).map((t) => TYPE_WORD[t])].filter(Boolean).join(" ");
  const heading = [typeWords, "Electricity Plans", where,
    f.dnsp ? `on the ${f.dnsp} network` : "",
    f.retailer ? `from ${f.retailer}` : "",
    f.feature ? FEATURE_PHRASE[f.feature] : "",
    // "with a Battery Export Window and All-day Feed-in"
    f.fit ? (f.feature ? `and ${FEED_IN_PHRASE[f.fit].replace(/^with /, "")}` : FEED_IN_PHRASE[f.fit]) : "",
    f.conv && lib.converted ? `(${STATUS_PHRASE[f.conv]})` : "",
    f.q ? `matching “${params.get("q").trim()}”` : ""].filter(Boolean).join(" ");
  document.title = `${heading} - Energy Manager`;

  const inNetwork = plans.filter((p) => !f.dnsp || p.doc.dnsp === f.dnsp);
  const rows = inNetwork.filter((p) =>
    (!f.retailer || p.doc.provider === f.retailer) &&
    (!f.conv || (f.conv === "in_em" ? p.in_em : f.conv === "not_em" ? !p.in_em : p.status === f.conv)) &&
    (!f.feature || p.sum.features[f.feature]) &&
    (!f.fit || p.sum.feedIn.kind === f.fit) &&
    (!f.types.length || typesMatch(p, f.types)) &&
    (!f.q || `${p.label} ${planParts(p).id}`.toLowerCase().includes(f.q)));
  const col = COLUMNS.find((c) => c[0] === f.sort) || COLUMNS[1];
  rows.sort((a, b) => {
    const x = col[1](a), y = col[1](b);
    return (x < y ? -1 : x > y ? 1 : 0) * f.dir || a.label.localeCompare(b.label);
  });

  const options = (values, current, any) => [h("option", { value: "" }, any),
    ...[...new Set(values)].sort().map((v) => h("option", { value: v, selected: v === current }, v))];
  const search = h("input", { type: "search", placeholder: "Plan name or plan ID", value: params.get("q") || "" });
  let timer;
  search.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => set("q", search.value.trim()), 300); });

  const postcodeBox = h("input", {
    type: "text", inputmode: "numeric", maxlength: "4", class: "postcode", placeholder: "e.g. 2580",
    value: params.get("postcode") || "", "aria-label": "Postcode",
  });
  postcodeBox.addEventListener("input", () => {
    const v = postcodeBox.value.trim();
    if (v === "" || v.length === 4) set("postcode", v);
  });
  const filters = h("div", { class: "filters" },
    lib.postcodes ? h("label", {}, "Postcode", postcodeBox) : null,
    h("label", {}, "State", h("select", { onchange: (ev) => ev.target.value && set("state", ev.target.value === "all" ? "" : ev.target.value) },
      pcStates.length ? h("option", { value: "", selected: true }, `From postcode (${pcStates.join(", ")})`) : null,
      h("option", { value: "all", selected: !pcStates.length && !chosen },
        `All states (${states.reduce((n, s) => n + lib.states[s], 0)})`),
      states.map((s) => h("option", { value: s, selected: !pcStates.length && s === chosen }, `${s} (${lib.states[s]})`)))),
    h("label", {}, "Network", h("select", { onchange: (ev) => set("dnsp", ev.target.value) },
      options(plans.map((p) => p.doc.dnsp), f.dnsp, "All networks"))),
    h("label", {}, "Retailer", h("select", { onchange: (ev) => set("retailer", ev.target.value) },
      options(inNetwork.map((p) => p.doc.provider), f.retailer, "All retailers"))),
    typePicker(f.types, PLAN_TYPES.filter((t) => inNetwork.some((p) => p.types.includes(t))),
      (types) => set("type", types.join(","))),
    h("label", {}, "Features", h("select", { onchange: (ev) => set("feature", ev.target.value) },
      h("option", { value: "" }, "All Features"),
      Object.entries(FEATURES).map(([k, v]) => h("option", { value: k, selected: f.feature === k }, v)))),
    h("label", {}, "Feed-in", h("select", { onchange: (ev) => set("fit", ev.target.value) },
      h("option", { value: "" }, "Any Feed-in"),
      Object.entries(FEED_IN_KINDS).map(([k, v]) => h("option", { value: k, selected: f.fit === k }, v)))),
    // Only meaningful with converted plans: without them every plan is in Energy Manager's catalogue
    lib.converted ? h("label", {}, "Status", h("select", { onchange: (ev) => set("conv", ev.target.value) },
      h("option", { value: "" }, "All"),
      lib.extra ? h("option", { value: "in_em", selected: f.conv === "in_em" }, "In Energy Manager") : null,
      lib.extra ? h("option", { value: "not_em", selected: f.conv === "not_em" }, "Not in Energy Manager yet") : null,
      h("option", { value: "hand", selected: f.conv === "hand" }, "Hand-made"),
      h("option", { value: "faithful", selected: f.conv === "faithful" }, "Converted: exact"),
      h("option", { value: "loss", selected: f.conv === "loss" }, "Converted: simplified"))) : null,
    h("label", {}, "Search", search),
    h("div", { class: "field" }, h("span", {}, " "),
      h("button", { type: "button", class: "btn", disabled: !filtered, onclick: clearFilters }, "Clear filters")));

  const head = h("tr", {}, COLUMNS.map(([name, , , cls]) => h("th", {
    class: `sortable ${name === col[0] ? (f.dir > 0 ? "sorted-asc" : "sorted-desc") : ""} ${(cls || "").split(" ").filter((c) => c === "num" || c === "centre").join(" ")}`,
    onclick: () => { const n = new URLSearchParams(params); n.set("sort", name); n.set("dir", name === col[0] && f.dir > 0 ? "desc" : "asc"); go([], n); },
  }, name)));
  const body = h("tbody", {}, rows.slice(0, view.shown).map((p) =>
    h("tr", {}, COLUMNS.map(([, , cell, cls]) => h("td", { class: cls || "" }, cell(p))))));

  app.replaceChildren(...[
    h("h1", {}, heading),
    pc ? postcodeNote(pc, plans) : null,
    h("div", { class: "summary" },
      h("span", {}, h("b", {}, String(rows.length)), pc && pc.networks.length
        ? ` of ${plans.length} plans for ${pc.code}`
        : outside ? ` plans for ${pc.code}` : ` of ${plans.length} plans in ${chosen || "all states"}`),
      lib.extra
        ? h("span", {}, "Plans marked ", h("b", {}, "In Energy Manager"), " are in its ", h("b", {}, "Available Electricity Plan"),
          " list. Converted plans aren't in that list yet: use their settings to set Energy Manager up by hand.")
        : h("span", {}, "These are the plans in Energy Manager's ", h("b", {}, "Available Electricity Plan"),
          " list: open one to see its times, rates and battery settings, and the label to choose.")),
    filters,
    h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, head), body)),
    rows.length > view.shown
      ? h("div", { class: "more-row" }, h("button", { class: "btn", onclick: () => { view.shown += PAGE; render(); } },
        `Show ${Math.min(PAGE, rows.length - view.shown)} more`))
      : null,
    rows.length ? null : h("p", { class: "muted" }, "No plans match these filters.")].filter(Boolean));
}

// ---------- plan page ----------
function controlSettings(e, imp, exp) {
  const items = [];
  const free = imp.find((s) => s.key === "free");
  if (free) {
    const cap = ent(e, "boolean", "free_import_limit") ? ent(e, "number", "free_kwh") : 0;
    items.push(`Free window ${windowText(free.windows[0])}: charge the battery from the grid` +
      (ent(e, "boolean", "free_force_import") ? " and force import" : "") +
      (cap ? `, up to ${cap} kWh a day (then ${cents(ent(e, "number", "free_excess_tariff") || 0)}/kWh)` : "") +
      (ent(e, "boolean", "free_1_restrict") ? `; battery use restricted while under ${ent(e, "number", "free_1_battery_restrict_under")}%` : "") + ".");
  }
  const charging = imp.filter((s) => s.key !== "free" && s.charge);
  items.push(charging.length
    ? `Grid charging allowed in ${charging.map((s) => `${s.label.toLowerCase()} (${s.windows.map(windowText).join(", ")})`).join(" and ")}.`
    : free ? "No grid charging outside the free window." : "No grid charging: the rates don't leave enough margin.");
  for (const s of exp) {
    const per = s.monthly ? "a day on average over the billing period" : "a day";
    if (s.limit === "tiered") items.push(`${s.label} (${windowText(s.windows[0])}): ${cents(s.rate)} for the first ${s.allowance} kWh ${per}, ` +
      (s.excess ? `then ${cents(s.excess)}; exports go on after the allowance.` : "then nothing; exports go on after the allowance, unpaid."));
    if (s.battery) items.push(`${s.label} (${windowText(s.windows[0])}, ${cents(s.rate)}): export from the battery down to ${s.floor}%` +
      (s.limit === "fixed" && s.cap ? `, stopping after ${s.cap} kWh` : "") + ".");
    else if (s.limit === "fixed" && s.cap) items.push(`${s.label} (${windowText(s.windows[0])}): exports stop after ${s.cap} kWh ${per} (nothing is paid after that).`);
  }
  if (!exp.some((s) => s.battery)) items.push("No battery export to the grid: feed-in is from solar only, as no feed-in window pays enough to sell stored energy.");
  return h("ul", { class: "settings" }, items.map((t) => h("li", {}, t)));
}

// v3: the same settings in words, saying on which days and in which months each applies
function controlSettingsV3(sch) {
  const items = [];
  const many = sch.length > 1;
  const where = new Map();  // one line per setting, with the schedules it holds in
  const add = (text, sc) => { if (!where.has(text)) where.set(text, []); where.get(text).push(sc); };
  for (const sc of sch) {
    const free = sc.imp.filter((s) => s.key === "free");
    for (const f of free) {
      const p = f.periods[0];
      add(`Free window ${f.windows.map(windowText).join(", ")}: charge the battery from the grid` +
        (p.import_limit_kwh ? `, up to ${p.import_limit_kwh} kWh a day (then ${cents(p.excess_tariff || 0)}/kWh)` : "") +
        (p.restrict_battery_discharge ? `; battery use restricted while under ${p.battery_restrict_under_pct}%` : ""), sc);
    }
    const charging = sc.imp.filter((s) => s.key !== "free" && s.charge);
    add(charging.length
      ? `Grid charging allowed in ${charging.map((s) => `${s.label.toLowerCase()} ${cents(s.rate)}, ${s.windows.map(windowText).join(", ").replace(/^All day$/, "all day")}`).join(" and ")}`
      : free.length ? "No grid charging outside the free window" : "No grid charging: the rates don't leave enough margin", sc);
    for (const x of sc.exp) {
      const per = x.monthly ? "a day on average over the billing period" : "a day";
      const times = x.windows.map(windowText).join(", ");
      if (x.limit === "tiered") add(`${x.label} (${times}): ${cents(x.rate)} for the first ${x.allowance} kWh ${per}, ` +
        (x.excess ? `then ${cents(x.excess)}; exports go on after the allowance` : "then nothing; exports go on after the allowance, unpaid"), sc);
      if (x.battery) add(`${x.label} (${times}, ${cents(x.rate)}): export from the battery down to ${x.floor}%`, sc);
    }
  }
  for (const [text, schs] of where) items.push(`${text}${many && schs.length < sch.length ? ` (${whenOf(schs, sch)})` : ""}.`);
  if (!sch.some((sc) => sc.exp.some((x) => x.battery))) items.push("No battery export to the grid: feed-in is from solar only, as no feed-in window pays enough to sell stored energy.");
  return h("ul", { class: "settings" }, items.map((t) => h("li", {}, t)));
}

function availability(p, code) {
  const excluded = p.excluded_postcodes;
  if (p.source === "hand") {
    return h("p", { class: "muted" }, `Hand-made plans have no postcode list: check with ${p.doc.provider} that it's sold at your address.`);
  }
  if (code && /^\d{4}$/.test(code)) {
    return excluded.includes(code)
      ? h("div", { class: "notice err" }, h("b", {}, `Not sold at ${code}. `),
        `${p.doc.provider} doesn't offer this plan at ${code}, though ${p.doc.dnsp} supplies it.`)
      : h("p", { class: "muted" }, `Sold at ${code}, as far as Energy Made Easy says.`);
  }
  if (!excluded.length) return h("p", { class: "muted" }, `Sold everywhere on the ${p.doc.dnsp} network.`);
  return h("details", {}, h("summary", {}, `Not sold at ${excluded.length} postcode${excluded.length === 1 ? "" : "s"} on the ${p.doc.dnsp} network`),
    h("p", { class: "muted" }, excluded.join(", ")));
}

function download(p) {
  const blob = new Blob([JSON.stringify(p.doc, null, 2) + "\n"], { type: "application/json" });
  const a = h("a", { href: URL.createObjectURL(blob), download: p.file.split("/").pop() });
  document.body.append(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}

async function renderPlan(state, file, params) {
  setNav("list");
  const app = document.getElementById("app");
  const plans = await statePlans(state);
  const p = plans.find((x) => x.file === file);
  if (!p) {
    app.replaceChildren(h("h1", {}, "Plan not found"), h("p", {}, h("a", { href: "#/" }, "Back to the plans")));
    return;
  }
  // The plan ID is in the plan name (so same-name offers stay apart) and shown below as Plan ID
  const planName = planParts(p).name;
  document.title = `${p.doc.provider}: ${planName} - Energy Manager`;
  const e = p.doc.entities;
  const sch = schedulesOf(p.doc);
  const many = sch.length > 1;
  const imp = sch.flatMap((x) => x.imp);
  const exp = sch.flatMap((x) => x.exp);
  const copyBtn = h("button", { class: "btn" }, "Copy label");
  copyBtn.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(p.label); copyBtn.textContent = "Copied"; } catch { copyBtn.textContent = "Copy failed"; }
    setTimeout(() => { copyBtn.textContent = "Copy label"; }, 1500);
  });

  // With several schedules (v3: weekdays, weekends, seasons), each row says when it applies
  const daysCell = (label) => (many ? [h("td", {}, label)] : []);
  const importRows = rowsAcross(sch, "imp", (s) => [s.label, s.rate, s.windows.map(windowText), s.charge].join("|"))
    .map(({ slot: s, when }) => h("tr", {},
      h("td", { class: "nowrap" }, h("i", { class: "dot", style: `background:${s.colour}` }), s.label),
      ...daysCell(when),
      h("td", { class: "num" }, cents(s.rate)),
      h("td", {}, s.windows.map(windowText).join(", ")),
      h("td", {}, s.charge ? "Yes" : "No")));
  const exportRows = rowsAcross(sch, "exp", (s) => [s.label, s.rate, s.windows.map(windowText), s.limit, s.allowance, s.excess, s.battery, s.floor].join("|"))
    .map(({ slot: s, when }) => h("tr", {},
    h("td", { class: "nowrap" }, h("i", { class: "dot", style: `background:${s.colour}` }), s.label),
    ...daysCell(when),
    h("td", { class: "num" }, cents(s.rate)),
    h("td", {}, s.windows.map(windowText).join(", ")),
    h("td", {}, s.limit === "tiered" ? `${s.allowance} kWh, then ${s.excess ? cents(s.excess) : "unpaid"}`
      : s.limit === "fixed" && s.cap ? `${s.cap} kWh, then stops` : "–"),
    h("td", {}, s.battery ? `Yes, down to ${s.floor}%` : "No")));
  const importHead = ["Period", ...(many ? ["Days"] : []), "Rate", "Times", "Grid charging"];
  const exportHead = ["Slot", ...(many ? ["Days"] : []), "Rate", "Times", "Daily limit", "Battery export"];

  app.replaceChildren(...[
    h("p", {}, view.lastList
      ? h("a", { href: view.lastList }, "← Back to the plans")
      : params.get("postcode")
        ? h("a", { href: `#/?postcode=${encodeURIComponent(params.get("postcode"))}` }, `← Plans at ${params.get("postcode")}`)
        : h("a", { href: `#/?state=${encodeURIComponent(state)}` }, `← ${state} plans`)),
    h("div", { class: "card" },
      h("div", { class: "plan-head" },
        h("div", {},
          h("h1", {}, `${p.doc.provider}: ${planName}`),
          h("div", {}, badges(p, { features: true }))),
        h("div", { class: "actions" },
          h("button", { class: p.in_em ? "btn" : "btn primary", onclick: () => download(p) }, "Download Energy Manager file"),
          p.source_url ? h("a", { class: "btn", href: p.source_url, rel: "noopener" }, "Energy Made Easy") : null,
          p.uta_url ? h("a", { class: "btn", href: p.uta_url, rel: "noopener" }, "Source plan (UTA)") : null,
          p.github_url ? h("a", { class: "btn", href: p.github_url, rel: "noopener" }, "Plan file on GitHub") : null)),
      p.in_em
        ? h("div", { class: "label-box" }, h("span", { class: "muted" }, "Choose in Energy Manager:"), h("code", {}, p.label), copyBtn)
        : h("div", { class: "label-box" }, h("span", { class: "muted" }, "Label once it's in Energy Manager:"), h("code", {}, p.label)),
      h("div", { class: "facts" },
        h("div", {}, h("span", {}, "State"), p.doc.state),
        h("div", {}, h("span", {}, "Network"), p.doc.dnsp),
        h("div", {}, h("span", {}, "Effective from"), p.doc.effective_from),
        h("div", {}, h("span", {}, "Plan ID"), planParts(p).id || "–"),
        h("div", {}, h("span", {}, "Supply charge"), `${dollars(p.sum.supply)} a day`),
        h("div", {}, h("span", {}, "Checked against source"), p.doc.source_checked || "–"))),
    p.in_em ? null : h("div", { class: "notice warn" }, h("b", {}, "Not in Energy Manager's plan list yet. "),
      "Energy Manager loads its list from ",
      h("a", { href: "https://github.com/ha-energymanager/energy-manager-tariffs", rel: "noopener" }, "ha-energymanager/energy-manager-tariffs"),
      ", which doesn't have the converted plans, and it can't import a downloaded file. Until the plan is added there, " +
      "enter the times, rates and battery settings below in Energy Manager's custom tariff settings."),
    p.problems.length
      ? h("div", { class: "notice err" }, h("b", {}, "Fails Energy Manager's 24-hour check. "),
        h("ul", {}, p.problems.map((t) => h("li", {}, t))))
      : null,
    p.source === "hand"
      ? h("div", { class: "notice ok" }, h("b", {}, "Hand-made. "),
        "Entered by hand by Energy Manager users and in Energy Manager's plan list. Disabled slots in these files can " +
        "hold leftover values; only enabled slots are shown.")
      : p.losses.length
        ? h("div", { class: "notice warn" }, h("b", {}, "Simplified for Energy Manager. "),
          "Energy Manager can't hold everything in this plan:", h("ul", {}, p.losses.map((t) => h("li", {}, t))))
        : h("div", { class: "notice ok" }, h("b", {}, "Exact conversion. "),
          "Every rate, time window and allowance in this plan is in the Energy Manager file, as Energy Made Easy lists it."),
    p.notes.length ? h("p", { class: "muted small" }, `Also: ${p.notes.join("; ").replace(/\.$/, "")}.`) : null,
    availability(p, params.get("postcode") || ""),
    p.types.length ? h("p", { class: "muted" }, h("b", {}, "Plan type: "), p.types.join(", "),
      p.types.includes("Demand") ? ". It has a demand charge, which Energy Manager doesn't include, so its bills will " +
        "be higher than Energy Manager shows." : "") : null,
    h("div", { class: "grid-2" },
      h("div", { class: "card" }, h("h2", { style: "margin-top:0" }, "Buying (import)"),
        timeline(sch.map((x) => ({ label: x.label, slots: x.imp }))), legend(imp),
        h("table", {}, h("thead", {}, h("tr", {}, importHead.map((t) => h("th", {}, t)))), h("tbody", {}, importRows))),
      h("div", { class: "card" }, h("h2", { style: "margin-top:0" }, "Selling (feed-in)"),
        timeline(sch.map((x) => ({ label: x.label, slots: x.exp }))), legend(exp),
        h("p", { class: "muted" }, h("b", {}, "Feed-in paid: "), p.sum.feedIn.kind === "all"
          ? "all day"
          : p.sum.feedIn.kind === "none" ? "never (no feed-in rate)" : `${p.sum.feedIn.text} only; nothing at other times`,
          p.sum.feedIn.kind !== "none" && exp.some((s) => s.limit === "fixed" && s.cap > 0 && s.rate > 0) ? ". A daily cap stops exports in a capped slot." : "."),
        h("table", {}, h("thead", {}, h("tr", {}, exportHead.map((t) => h("th", {}, t)))), h("tbody", {}, exportRows)))),
    h("div", { class: "card", style: "margin-top:16px" }, h("h2", { style: "margin-top:0" }, "What Energy Manager will do"),
      p.doc.version === 3 ? controlSettingsV3(sch) : controlSettings(e, imp, exp),
      h("p", { class: "muted small" }, "These are the plan's starting settings. You can change them in Energy Manager after importing.")),
    h("details", {}, h("summary", {}, "Energy Manager file (JSON)"), h("pre", { class: "json" }, JSON.stringify(p.doc, null, 2)))]
    .filter(Boolean));
}

// ---------- not available ----------
async function renderUnsupported(params) {
  setNav("unsupported");
  if (!cache.unsupported) cache.unsupported = (await getJSON("data/unsupported.json")).plans;
  const lib = await library();
  const src = lib.source;
  const all = cache.unsupported;
  const state = params.get("state") || "";
  const rows = all.filter((p) => !state || p.state === state);
  const app = document.getElementById("app");
  app.replaceChildren(
    h("h1", {}, "Plans not available in Energy Manager"),
    h("p", { class: "prose" }, `These ${all.length} residential plans are in the ${src.name} library but don't fit ` +
      `Energy Manager's plan format. Plans with a controlled load (${lib.counts.skipped_controlled_load}) aren't listed here or converted: ` +
      "see How plans are converted."),
    h("div", { class: "filters" }, h("label", {}, "State", h("select", {
      onchange: (ev) => go(["unsupported"], ev.target.value ? new URLSearchParams({ state: ev.target.value }) : null),
    }, h("option", { value: "" }, "All states"), [...new Set(all.map((p) => p.state))].sort()
      .map((s) => h("option", { value: s, selected: s === state }, s))))),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Retailer", "Plan", "State", "Network", "Why"].map((t) => h("th", {}, t)))),
      h("tbody", {}, rows.map((p) => h("tr", {},
        h("td", {}, p.retailer), h("td", {}, h("a", { href: `${src.files}${p.uta_file}`, rel: "noopener" }, p.plan)),
        h("td", {}, p.state), h("td", {}, p.dnsp), h("td", {}, p.reason)))))));
}

// ---------- about ----------
async function renderAbout() {
  setNav("about");
  const lib = await library();
  const src = lib.source;
  const c = lib.counts;
  const li = (...t) => h("li", {}, ...t);
  const month = new Date(2000, lib.month - 1, 1).toLocaleString("en-AU", { month: "long" });
  // From scripts/em_rules.json via library.json (older builds: the values when they were made)
  const rules = lib.rules || { battery_export_min_rate: 0.2, grid_charge_min_spread: 0.15, battery_floor: 80,
    charge_cost_from: "solar_when_no_grid_charging" };
  const cents = (d) => `${Math.round(d * 100)}c`;
  const repo = "https://github.com/ha-energymanager/energy-manager-tariffs";
  // v3 (main-v3): periods with days and months; v2: the helper slots, the same times every day
  const v3 = lib.plan_file_version === 3;
  const checked = `Every plan here is checked against that${c.hand_problems ? `: ${c.hand_problems} fail` : " and passes"}.`;
  const canHold = [h("h2", {}, "What Energy Manager can hold"),
    v3
      ? h("ul", {},
        li("Import periods, each with its own rate and times, and the days of the week and months it applies to: " +
          "weekday and weekend rates, and seasons."),
        li("Feed-in periods the same way, each with its own rate, an optional daily allowance and the rate after it."),
        li("Free windows, with an optional daily allowance and the rate after it."),
        li("On every day of the week in every month, import times must cover the whole day once, with no gaps or " +
          `overlaps, and so must feed-in times. ${checked}`),
        li("Older plans (plan file version 2) keep working: they have the same times every day of the year."))
      : h("ul", {},
        li("One rate each for peak, shoulder and off-peak, with up to 3 time windows each; one extra \"additional\" window; one free window."),
        li("Up to 3 feed-in windows, each with its own rate, and a daily kWh cap after which exports stop."),
        li("The same times every day of the year."),
        li(`Import times must cover the whole day once, with no gaps or overlaps, and so must feed-in times. ${checked}`))];
  if (!lib.converted) {
    document.getElementById("app").replaceChildren(h("div", { class: "prose" },
      h("h1", {}, "About these plans"),
      h("p", {}, `These ${c.hand} plans are Energy Manager's plan catalogue: `, h("code", {}, "tariffs/index.json"),
        " and its plan files in ", h("a", { href: repo, rel: "noopener" }, "ha-energymanager/energy-manager-tariffs"),
        ". Each was entered by hand in Energy Manager and exported."),
      h("h2", {}, "Using a plan in Energy Manager"),
      h("ul", {},
        li("Set your ", h("b", {}, "Electricity Distributor"), ": Energy Manager only lists plans on that network."),
        li("Press ", h("b", {}, "Refresh Electricity Plans"), ", choose the plan's label in ", h("b", {}, "Available Electricity Plan"),
          " (copy it from the plan's page here), then press ", h("b", {}, "Import Selected Electricity Plan"), "."),
        li("The plan's battery settings are a starting point: change them to suit your battery and house.")),
      lib.postcodes ? h("p", {}, "The Postcode box shows the plans on your postcode's network or networks. " +
        "These plans have no list of where they're sold, so check with the retailer that one is offered at your address.") : null,
      ...canHold,
      h("h2", {}, "Adding a plan"),
      h("p", {}, "See ", h("a", { href: `${repo}/blob/main/CONTRIBUTING.md`, rel: "noopener" }, "CONTRIBUTING.md"),
        ": create the plan in Energy Manager, export it, and send it as a pull request with its line in index.json.")));
    return;
  }
  document.getElementById("app").replaceChildren(h("div", { class: "prose" },
    h("h1", {}, "How plans are converted"),
    h("p", {}, `The library holds ${c.hand} hand-made plans and plans converted automatically from the `,
      h("a", { href: src.url, rel: "noopener" }, src.name),
      ` library: ${c.faithful} exactly, ${c.loss} simplified, and ${c.unsupported} couldn't be converted.`),
    h("h2", {}, "Which plans are in Energy Manager"),
    lib.extra
      ? h("p", {}, "Energy Manager loads its Available Electricity Plan list from ",
        h("a", { href: repo, rel: "noopener" }, "ha-energymanager/energy-manager-tariffs"),
        ". Plans marked In Energy Manager are in it. The others aren't in it yet, and Energy Manager can't import " +
        "a downloaded file, so set one up by hand from its plan page until it's added.")
      : h("p", {}, "All of them: Energy Manager loads its Available Electricity Plan list from ",
        h("a", { href: repo, rel: "noopener" }, "ha-energymanager/energy-manager-tariffs"),
        `, and the converted plans are brought into it each week from the ${src.name} library. Set your `,
        h("b", {}, "Electricity Distributor"), ", press ", h("b", {}, "Refresh Electricity Plans"), ", choose the plan's label in ",
        h("b", {}, "Available Electricity Plan"), " and press ", h("b", {}, "Import Selected Electricity Plan"), "."),
    h("h2", {}, "Which plans"),
    h("ul", {},
      li("Residential plans only."),
      li(`No plans with a controlled load (${c.skipped_controlled_load} left out). Homes with solar and a battery are expected to heat ` +
        "water from solar, a solar-surplus diverter, or cheap or free import times rather than a controlled-load circuit."),
      li("Networks Energy Manager supports. Western Australia isn't included."),
      li("Plan Type, as the library names it: Single Rate or Time of Use (one import price, or several), Demand (a " +
        "demand charge, which Energy Manager doesn't include) and EV Plan (the plan's name says it's for electric " +
        "vehicles). Hand-made plans have none, so they only show when no type is ticked."),
      li("Enter a postcode to see only its network's plans, without the plans Energy Made Easy says aren't sold there. " +
        "Energy Manager itself still lists every plan on your network. Postcodes and their networks are from the " +
        "AER's Energy Made Easy data, kept in this repository's postcodes.json.")),
    ...canHold,
    h("h2", {}, "When a plan is simplified"),
    h("ul", {},
      v3 ? null : li(`Different weekend times: the weekday times are used.`),
      v3 ? null : li(`Seasonal times: the season covering ${month} is used.`),
      li("Block rates (e.g. the first 15 kWh a day at one price): the first rate is used."),
      li("A free window's allowance with no published rate after it: the rate after it is taken as 0."),
      li("Demand charges are left out; they don't change the time-of-use rates.")),
    h("h2", {}, "Battery settings"),
    h("ul", {},
      v3
        ? li("On a day with a free window, the battery charges from the grid there and nowhere else.")
        : li("With a free window, the battery charges from the grid there and nowhere else."),
      v3
        ? li(`On other days, grid charging is allowed in that day's cheapest period when the plan's dearest rate costs at least ${cents(rules.grid_charge_min_spread)} more.`)
        : li(`Without one, grid charging is allowed in the cheapest period when peak costs at least ${cents(rules.grid_charge_min_spread)} more.`),
      li(`Battery export is turned on only in a feed-in window that pays at least ${cents(rules.battery_export_min_rate)} a kWh ` +
        `and more than the stored energy cost, after 10% battery losses and 5c a kWh for battery wear, down to ${rules.battery_floor}% charge. ` +
        "Elsewhere feed-in is from solar only, at whatever it pays."),
      li({
        grid: "Stored energy is taken to cost the plan's cheapest import rate.",
        solar: "Stored energy is taken to be solar, costing the feed-in it would otherwise have earned.",
        solar_when_no_grid_charging: "Stored energy is taken to be solar, costing the feed-in it would otherwise have earned, " +
          "unless the plan charges the battery from the grid: then it's taken to cost the cheapest import rate, so grid energy " +
          "is never sold for less than it cost.",
      }[rules.charge_cost_from || "grid"]),
      li("Feed-in that drops to a lower rate after so many kWh a day is a tiered feed-in: the first rate up to the allowance, then the lower " +
        "rate (or nothing), and exports go on."),
      li("Flat-rate plans are one all-day shoulder period.")),
    h("p", { class: "muted" }, "These are starting settings. Change them in Energy Manager to suit your battery and house.")));
}

// ---------- router ----------
async function render() {
  const { parts, params } = route();
  try {
    document.title = "Energy Manager - Tariff Plan Library"; // the list and plan pages set their own
    const lib = await library();
    // Without converted plans there's nothing "not available", and About describes the catalogue
    const notAvailable = document.querySelector('[data-nav="unsupported"]');
    if (notAvailable) notAvailable.hidden = !lib.converted;
    const about = document.querySelector('[data-nav="about"]');
    if (about) about.textContent = lib.converted ? "How plans are converted" : "About";
    if (parts[0] === "plan" && parts.length >= 3) await renderPlan(parts[1], parts.slice(1).join("/"), params);
    else if (parts[0] === "unsupported" && lib.converted) await renderUnsupported(params);
    else if (parts[0] === "about") await renderAbout();
    else await renderList(params);
    document.getElementById("built").textContent = ` Built ${lib.built_at.slice(0, 10)}.`;
  } catch (err) {
    document.getElementById("app").replaceChildren(h("p", { class: "notice err" }, `Couldn't load the library: ${err.message}`));
  }
}

window.addEventListener("hashchange", () => { render(); window.scrollTo(0, 0); });
render();
