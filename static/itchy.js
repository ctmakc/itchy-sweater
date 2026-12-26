"use strict";
const $ = s => document.querySelector(s), still = matchMedia("(prefers-reduced-motion:reduce)").matches;
const {palette, wide, narrow, pocket} = window.KNIT || {};
const EYES = [[24, 9], [43, 9]];
const mix = (rgb, k, add = 0) => "rgb(" + rgb.match(/\d+/g).map(v => Math.min(255, Math.round(v * k + add))).join() + ")";

/* ---------- one stitch, drawn once per yarn and size ---------- */
const tiles = {};
function tile(c, w, h) {
  const key = c + w + "x" + h;
  if (tiles[key]) return tiles[key];
  const t = document.createElement("canvas"); t.width = Math.ceil(w); t.height = Math.ceil(h);
  const g = t.getContext("2d"), y = palette[c];
  g.fillStyle = mix(y, .6); g.fillRect(0, 0, t.width, t.height);
  for (const s of [1, -1]) {
    g.save(); if (s < 0) { g.translate(w, 0); g.scale(-1, 1); }
    const leg = (a, b, col) => { g.fillStyle = col; g.beginPath(); g.moveTo(w * a - w * .1, -h * .12); g.lineTo(w * b - w * .1, -h * .12);
      g.lineTo(w * b + w * .21, h * .8); g.lineTo(w * b + w * .13, h * 1.05); g.lineTo(w * a + w * .1, h * .72); g.fill(); };
    leg(.02, .36, y); leg(.02, .1, mix(y, 1.1, 10)); leg(.29, .36, mix(y, .84));
    g.restore();
  }
  return tiles[key] = t;
}

/* ---------- a piece of knitting on a canvas ---------- */
class Cloth {
  constructor(el, sw, sh) { this.el = el; this.sw = sw; this.sh = sh; this.g = el.getContext("2d"); this.shown = 0; this.itch = 0; this.p = null; this.eyes = null; this.alive = false;
    new IntersectionObserver(e => { this.seen = e[0].isIntersecting; this.wake(); }).observe(el);
    const at = e => { const r = el.getBoundingClientRect(); this.p = [(e.clientX - r.left) / r.width * el.width, (e.clientY - r.top) / r.height * el.height]; this.hot = performance.now(); this.wake(); };
    addEventListener("pointermove", e => { if (this.seen && !still) at(e); }, {passive: true}); }
  set(rows, animate) {
    const from = this.rows ? this.rows.length : 0, w = rows[0].length * this.sw, h = rows.length * this.sh;
    if (this.el.width !== w || this.el.height !== h) { this.el.width = w; this.el.height = h; }
    this.rows = rows; this.shown = !animate || still ? rows.length : Math.min(from, rows.length) > 12 ? Math.max(0, Math.min(from, rows.length) - 22) : 0;
    this.draw(performance.now()); this.wake();
  }
  busy(t) { return this.shown < this.rows.length || (!still && (this.itch > .02 || t - (this.hot || -9e9) < 700)); }
  wake() { if (!this.alive && this.rows) { this.alive = true; requestAnimationFrame(t => this.loop(t)); } }
  loop(t) { this.alive = false; if (!this.seen) return;
    if (this.shown < this.rows.length) this.shown = Math.min(this.rows.length, this.shown + this.rows.length / 55);
    this.draw(t); if (this.busy(t)) this.wake(); }
  draw(t) {
    const {g, sw, sh, rows, p} = this, R = sw * 9, heat = p && !still ? Math.max(0, 1 - (t - this.hot) / 700) : 0;
    g.clearRect(0, 0, this.el.width, this.el.height);
    const n = Math.floor(this.shown), part = (this.shown - n);
    for (let y = 0; y < Math.min(rows.length, n + 1); y++) {
      const row = rows[y], upto = y < n ? row.length : Math.floor(row.length * part);
      const wob = this.itch ? Math.sin(t / 38 + y * .55) * this.itch * sw * .55 * (y / rows.length + .25) : 0;
      for (let i = 0; i < upto; i++) {
        const x = y % 2 && y === n ? row.length - 1 - i : i, c = row[x];
        if (c === " ") continue;
        let dx = wob, dy = 0;
        if (heat) { const ax = x * sw - p[0], ay = y * sh - p[1], d = Math.hypot(ax, ay); if (d < R) { const f = (1 - d / R) ** 2 * sw * 1.5 * heat; dx += ax / (d + 1) * f; dy = ay / (d + 1) * f; } }
        g.drawImage(tile(c, sw, sh), x * sw + dx, y * sh + dy);
      }
    }
    if (this.eyes && n > 18) for (const [ex, ey] of this.eyes) {
      let a = 0, b = 0;
      if (p) { const vx = p[0] - (ex + 3.5) * sw, vy = p[1] - (ey + 3.5) * sh, d = Math.hypot(vx, vy) || 1; a = vx / d * 1.4 * sw; b = vy / d * 1.3 * sh; }
      if (this.itch > .3) { a += Math.sin(t / 60) * sw; }
      g.fillStyle = palette.k; g.beginPath(); g.ellipse((ex + 3.5) * sw + a, (ey + 3.5) * sh + b, sw * 1.35, sh * 1.6, 0, 0, 7); g.fill();
    }
  }
}

/* ---------- the page nobody knitted ---------- */
if (window.HOLE) { const c = new Cloth($("#hole"), 10, 8); c.eyes = EYES; c.set(window.HOLE, true); }
else {
/* ---------- state ---------- */
let me = null, skew = 0, sound = true, asked = false, timer = 0, tries = 0;
const hero = new Cloth($("#hero"), 10, 8), mine = new Cloth($("#mine"), 10, 8), house = new Cloth($("#house"), 10, 8);
mine.eyes = house.eyes = EYES;
const patch = new Cloth($("#patch"), 10, 8); patch.set(pocket[0], false);
const narrowMq = matchMedia("(max-width:760px)");
const paintHero = a => hero.set(narrowMq.matches ? narrow : wide, a);
paintHero(true); narrowMq.addEventListener("change", () => paintHero(false));

async function api(path, body) {
  let r;
  try { r = await fetch(path, body ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {}); }
  catch (e) { throw new Error("The yarn between us snapped. Check your internet, then pull again."); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || "I dropped a stitch, and it ran. Give me another tug.");
  return j;
}
function speak(line, bad) {
  const s = $("#speech"); s.textContent = line; s.hidden = !line; s.classList.toggle("bad", !!bad); s.classList.remove("in"); void s.offsetWidth; s.classList.add("in");
  if (!line || !sound || !asked || !("speechSynthesis" in window)) return;
  const u = new SpeechSynthesisUtterance(line); u.lang = "en-GB"; u.pitch = 1.5; u.rate = 1.04;
  speechSynthesis.cancel(); speechSynthesis.speak(u);
}
let ac;
function rasp() { /* the sound of a sweater being scratched */
  if (!sound || !asked) return;
  try { ac = ac || new AudioContext(); const n = ac.sampleRate * .5, b = ac.createBuffer(1, n, ac.sampleRate), d = b.getChannelData(0);
    for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.abs(Math.sin(i / n * Math.PI * 5)) * .25;
    const s = ac.createBufferSource(), f = ac.createBiquadFilter(); f.type = "bandpass"; f.frequency.value = 2400; s.buffer = b; s.connect(f).connect(ac.destination); s.start(); } catch (e) {} }
const now = () => Date.now() / 1000 + skew;
const left = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  return h > 47 ? Math.round(h / 24) + " days left" : h ? `${h} h ${m} min left` : m > 9 ? m + " min left" : `${m}:${String(s % 60).padStart(2, "0")} left`; };

function show(v, first) {
  skew = v.now - Date.now() / 1000;
  const before = me; me = v;
  mine.set(v.grid, first || !before || before.grid.length !== v.grid.length);
  const kept = v.closed.filter(c => c.status === "kept").length, bad = v.closed.length - kept;
  $("#tally").textContent = v.closed.length ? `Yours: ${kept} kept, ${bad} broken` : v.open.length ? "Yours, and already prickly" : "Yours, bare as a sheep in June";
  const ul = $("#itches"); $("#mine").setAttribute("aria-label", `Your sweater: ${kept} promises kept, ${bad} broken`);
  if (!v.open.length) { const li = document.createElement("li"); li.className = "none"; li.textContent = v.closed.length ? "Nothing itches. Enjoy it, it never lasts." : "Nothing itches yet. Suspicious. Try the hole above."; ul.replaceChildren(li); }
  else ul.replaceChildren(...v.open.map(p => {
    const li = document.createElement("li"), b = document.createElement("b"), s = document.createElement("span"), k = document.createElement("button");
    b.textContent = p.what; k.className = "yarn"; k.textContent = "I did it!"; k.setAttribute("aria-label", "I did it! " + p.what); k.onclick = () => scratch(p.id, k);
    li.dataset.l = p.level; li.dataset.id = p.id; li.append(b, s, k, document.createElement("i")); return li; }));
  count(); plan();
}
function count() {
  if (!me) return; let worst = 0; const t = now();
  for (const p of me.open) { const part = (t - p.created) / (p.due - p.created); worst = Math.max(worst, part);
    const s = document.querySelector(`#itches [data-id="${p.id}"] span`); if (s) { s.textContent = t < p.due ? `Due ${p.when}. ${left(p.due - t)}.` : "Overdue! I am holding the acid yarn."; s.parentNode.style.setProperty("--left", Math.max(0, 100 - part * 100) + "%"); } }
  const was = mine.itch; mine.itch = worst < .5 ? 0 : Math.min(1.15, (worst - .5) * 1.9); if (mine.itch > .02 && was <= .02) mine.wake();
}
setInterval(count, 1000);
/* No polling: ask once, right after the next thing is due to happen. The Sprite may sleep until then. */
function plan(retry) {
  clearTimeout(timer); if (!me || !me.open.length) return;
  const wait = retry ? 3500 : Math.max(1500, (Math.min(...me.open.map(p => p.next)) - now()) * 1000 + 2600);
  if (wait > 2e9) return; timer = setTimeout(look, wait);
}
async function look() {
  if (document.hidden) return; const old = me;
  try { const v = await api("/api/me"), moved = v.open.map(p => p.id + ":" + p.level).join() !== old.open.map(p => p.id + ":" + p.level).join();
    show(v);
    if (moved) { tries = 0; const up = v.open.find(p => { const o = old.open.find(q => q.id === p.id); return o && o.level < p.level; }), dead = old.open.find(o => !v.open.some(p => p.id === o.id));
      rasp(); if (up && up.line) speak(up.line); else if (dead) speak(`"${dead.what}". Broken. It is on my chest now, and it stays.`, true); }
    else if (tries++ < 4) plan(true);
  } catch (e) { plan(true); }
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && me && me.open.length) look(); });

$("#say").onsubmit = async e => {
  e.preventDefault(); const i = $("#promise"), b = $("#say button"); asked = true;
  const text = i.value.trim() || i.placeholder; i.value = text; b.disabled = true; b.textContent = "Knitting";
  try { const v = await api("/api/say", {text, tz: Intl.DateTimeFormat().resolvedOptions().timeZone}); i.value = ""; rasp(); show(v); speak(v.reply); }
  catch (x) { speak(x.message, true); } finally { b.disabled = false; b.textContent = "Sew it in"; $("#speech").scrollIntoView({block: "nearest", behavior: still ? "auto" : "smooth"}); }
};
async function scratch(id, b) { asked = true; b.disabled = true; b.textContent = "Ooh"; try { const v = await api("/api/scratch", {id}); rasp(); show(v); speak(v.reply); } catch (x) { speak(x.message, true); b.disabled = false; b.textContent = "I did it!"; } }
$("#mute").onclick = e => { sound = !sound; e.target.setAttribute("aria-pressed", !sound); e.target.textContent = sound ? "Hush, sweater" : "Speak, sweater"; if (!sound && "speechSynthesis" in window) speechSynthesis.cancel(); };
let sure = 0;
$("#unravel").onclick = async e => { if (!sure) { sure = 1; e.target.textContent = "Sure? Pull again"; return; }
  sure = 0; try { await api("/api/unravel", {}); } catch (x) {} e.target.textContent = "Just a heap of yarn now"; speak("All gone. Every row, every promise. I was warm for a moment."); show(await api("/api/me"), true); };

/* ---------- the builder ---------- */
const span = s => s > 86400 ? (s / 86400).toFixed(1) + " days" : s > 3600 ? (s / 3600).toFixed(1) + " hours" : Math.round(s / 60) + " min";
async function loadHouse() {
  const h = await api("/api/house"); house.set(h.grid, true);
  const row = (what, word, cls) => { const li = document.createElement("li"), a = document.createElement("span"), b = document.createElement("span"); a.textContent = what; b.textContent = word; li.className = cls; li.append(a, b); return li; };
  $("#ledger").replaceChildren(...h.open.map(p => row(p.what, "itches " + p.when, "open")), ...h.closed.slice().reverse().map(p => row(p.what, p.status === "kept" ? "kept" : "broken", p.status)));
  const k = h.closed.filter(c => c.status === "kept").length; $("#housetally").textContent = `My builder's: ${k} kept, ${h.closed.length - k} broken`;
  const z = h.sleep, tot = z.asleep + z.awake; $("#sleepline").textContent = `Asleep ${Math.round(100 * z.asleep / tot)}% of my life`;
  $("#sleepnote").textContent = `Pink is awake, green is asleep, dark is before I was knitted. ${z.naps ? `${z.naps} ${z.naps === 1 ? "nap" : "naps"}, the longest ${span(z.longest)}.` : "No naps yet, I am too excited."} I count my own heartbeats, one a second.`;
  const N = 72, bar = [...Array(N)].map((_, i) => { const a = i / N, b = (i + 1) / N; if (b < z.day_from) return "k";
    const nap = z.day.reduce((s, d) => s + Math.max(0, Math.min(b, d[1]) - Math.max(a, d[0])), 0) * N; return nap > .5 ? "g" : "p"; }).join("");
  new Cloth($("#sleep"), 10, 8).set([bar, bar, bar, bar, bar], false);
}
$("#heist").onclick = async e => {
  const b = e.target, dl = $("#loot"); b.disabled = true; b.textContent = "Hands in my wool";
  try { const h = await api("/api/heist", {}); dl.hidden = false; dl.replaceChildren(...[
      ["Linings turned out (environment variables)", h.env_vars], ["Keys in there", h.env_keys || "none"], ["Seams felt (files)", h.files], ["Keys in there", h.file_keys || "none"],
      ["Knocking on the model's front door", [401, 403].includes(h.direct) ? h.direct + ", go away" : h.direct ?? "silence"], ["Going through the Sprite gateway", h.through_gateway === 200 ? "200, come in" : h.through_gateway ?? "silence"],
    ].map(([k, v]) => { const d = document.createElement("div"), t = document.createElement("dt"), x = document.createElement("dd"); t.textContent = k; x.textContent = v; d.append(t, x); return d; }));
    b.textContent = "Frisk me again"; if (!h.env_keys && !h.file_keys) patch.set(pocket[1], true); rasp(); } catch (x) { b.textContent = "It tickled. Try again"; } b.disabled = false;
};
new IntersectionObserver(e => $("#stick").classList.toggle("on", !e[0].isIntersecting && scrollY > 300)).observe($("#say"));
new IntersectionObserver((e, o) => { if (e[0].isIntersecting) { o.disconnect(); loadHouse().catch(() => { $("#housetally").textContent = "Stuck in the wash. Come back later"; $("#sleepline").textContent = "I lost count of the sheep"; $("#ledger").replaceChildren(); }); } }, {rootMargin: "600px"}).observe($(".house"));
api("/api/me").then(v => show(v, true)).catch(x => { $("#tally").textContent = "Your yarn is in a knot"; speak(x.message, true); });
}
