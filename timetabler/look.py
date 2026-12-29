"""How the app looks: a dark control room, a hologram of the week and the board."""

from html import escape

import streamlit as st

from .builder import lunch_time

# Subject colours, bright enough to read on the dark tiles.
TILES = ["#5fe0ff", "#ffc35c", "#7df0b2", "#c3a6ff", "#ff9d8a", "#8fb8ff", "#f3e27a", "#ff9fd0",
         "#6fe8dc", "#d0ee7d", "#ffb27a", "#c5d5e0"]

CSS = """
<style>
.stApp { background: linear-gradient(rgb(79 220 255 / .045) 1px, transparent 1px) 0 0 / 44px 44px,
  linear-gradient(90deg, rgb(79 220 255 / .045) 1px, transparent 1px) 0 0 / 44px 44px,
  radial-gradient(70rem 34rem at 72% -4rem, #0e3146, #050c15 72%) #050c15; }
[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 3.2rem; max-width: 1280px; }
.st-key-coach, .st-key-ends, .st-key-scan, [class*="st-key-card-"] { border-color: transparent;
  background: linear-gradient(#4fdcff, #4fdcff) 0 0 / 22px 2px, linear-gradient(#4fdcff, #4fdcff) 0 0 / 2px 22px,
    linear-gradient(#4fdcff, #4fdcff) 100% 100% / 22px 2px, linear-gradient(#4fdcff, #4fdcff) 100% 100% / 2px 22px,
    rgb(12 32 48 / .82); background-repeat: no-repeat; box-shadow: inset 0 0 0 1px #17384b; }
[data-testid^="stBaseButton"] { min-height: 44px; font-weight: 600; }
[data-testid="stBaseButton-primary"] { color: #04202b; box-shadow: 0 0 26px rgb(79 220 255 / .38); font-weight: 700; }
[data-testid="stBaseButton-primary"]:hover { color: #04202b; background: #a5efff; }
[data-testid="stBaseButton-primary"]:disabled { box-shadow: none; }
[data-testid="stTab"] p { font: 600 1.12rem "Exo 2", sans-serif; }
[data-testid="stProgress"] [role="progressbar"] div div { box-shadow: 0 0 16px #4fdcff; }
@media (max-width: 1150px) { .st-key-desk [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
  .st-key-desk [data-testid="stColumn"] { flex: 1 1 100%; min-width: 100%; } }
.place { display: flex; align-items: center; gap: 16px; }
.dial { --p: 0; --l: 0; --c: #4fdcff; position: relative; flex: none; width: 108px; height: 108px; display: grid; place-items: center; }
.dial::before { content: ""; position: absolute; inset: 0; border-radius: 50%;
  background: conic-gradient(var(--c) calc(var(--p) * 1%), #ffb547 0 calc(var(--l) * 1%), #1b3a4d 0);
  -webkit-mask: repeating-conic-gradient(#000 0 7deg, transparent 7deg 10deg), radial-gradient(closest-side, transparent 79%, #000 80%);
  -webkit-mask-composite: source-in; mask: repeating-conic-gradient(#000 0 7deg, transparent 7deg 10deg), radial-gradient(closest-side, transparent 79%, #000 80%);
  mask-composite: intersect; }
.dial::after { content: ""; position: absolute; inset: 17px; border-radius: 50%; border: 1px solid var(--c);
  background: radial-gradient(color-mix(in srgb, var(--c) 34%, transparent), transparent 72%); }
.dial b { z-index: 1; font: 600 2.1rem "Exo 2", sans-serif; color: #fff; }
.place h3 { margin: 0; padding: 0; font-size: 1.4rem; }
.place p { margin: 2px 0 0; font-size: .95rem; color: #a9c9d8; }
.stHtml ul.badges { display: flex; flex-wrap: wrap; gap: 6px; margin: 14px 0 0; padding: 0; list-style: none; }
.stHtml .badges li { margin: 0; padding: 3px 10px; border-radius: 3px; font-size: .88rem; font-weight: 600; background: #4fdcff; color: #04202b; }
.stHtml .badges li.no { background: #10293a; color: #a9c9d8; font-weight: 500; }
.stHtml ul.why { display: grid; gap: 14px; margin: 0; padding: 0; list-style: none; }
.stHtml .why li { margin: 0; }
.why b { display: flex; justify-content: space-between; gap: 10px; }
.why i { display: block; height: 8px; margin: 6px 0; background: repeating-linear-gradient(90deg, #ffb547 0 7px, transparent 7px 10px); }
.why span { font-size: .95rem; }
.scan { overflow-x: auto; }
.scan table { width: 100%; border-collapse: separate; border-spacing: 3px; margin: 0; }
.scan th { padding: 4px 8px; border: 0; font-size: .9rem; font-weight: 600; white-space: nowrap; text-align: center; color: #dcf1fa; }
.scan tbody th { width: 1%; text-align: left; font-weight: 500; }
.scan td { min-width: 46px; height: 32px; padding: 0 6px; border: 0; text-align: center; font-size: .9rem; font-weight: 600;
  background: color-mix(in srgb, #ffb547 calc(var(--v) * 1%), #0f2738); color: #fff; }
.scan td.hot { color: #1d1200; }
</style>
"""

HOLO_HTML = '<section><div><h1></h1><p></p><dl></dl></div><canvas></canvas></section>'
HOLO_CSS = """
section { position: relative; display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 6fr); min-height: 350px; color: #dcf1fa; font-family: var(--st-font); }
div { align-self: center; padding: 8px 0; }
h1 { margin: 0; font: 600 clamp(2.2rem, 4.6vw, 3.5rem)/1.04 "Exo 2", sans-serif; color: #fff; }
p { max-width: 27rem; margin: 12px 0 22px; font-size: 1.06rem; line-height: 1.5; color: #b9d7e4; }
dl { display: flex; flex-wrap: wrap; gap: 14px 30px; margin: 0; }
dl div { padding: 0; } dt { font-size: .92rem; color: #a9c9d8; }
dd { margin: 0; font: 600 2rem/1.1 "Exo 2", sans-serif; color: #4fdcff; }
canvas { display: block; width: 100%; height: 350px; cursor: grab; touch-action: pan-y; }
@media (max-width: 700px) { section { grid-template-columns: minmax(0, 1fr); } canvas { height: 270px; } }
"""
# Draws the week as towers: days to the right, lessons to the back, height = groups in class.
HOLO_JS = """
export default function (component) {
  const { data, parentElement } = component;
  const $ = (s) => parentElement.querySelector(s), canvas = $("canvas");
  $("h1").textContent = data.title; $("p").textContent = data.text;
  $("dl").replaceChildren(...data.stats.map(([value, label]) => {
    const box = document.createElement("div"), dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = label; dd.textContent = value; box.append(dd, dt); return box;
  }));
  const state = canvas.holo ??= { turn: 0.55, height: [] };
  state.stop?.();
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const g = canvas.getContext("2d"), D = data.days.length, S = data.slots, peak = Math.max(1, ...(data.load ?? []).flat());
  let frame = 0, drag = null, W = 0, H = 0;

  function draw(ms) {
    const t = ms / 1000, box = Math.min(W / 9.6, H / 5.6), c = Math.cos(state.turn), s = Math.sin(state.turn);
    const at = (x, y, z) => {
      const X = x * c - z * s, Z = x * s + z * c, k = 14 / (14 + Z);
      return [W / 2 + X * box * k, H * 0.62 + (Z * 0.46 - y) * box * k, Z];
    };
    const line = (points, close) => {
      g.beginPath(); points.forEach((p, i) => (i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])));
      if (close) g.closePath();
    };
    const arc = (r, from, to) => Array.from({ length: 49 }, (_, i) => {
      const a = from + ((to - from) * i) / 48; return at(r * Math.cos(a), 0, r * Math.sin(a)); });
    g.clearRect(0, 0, W, H); g.lineJoin = "round";
    const glow = g.createRadialGradient(W / 2, H * 0.62, 0, W / 2, H * 0.62, H * 0.38);
    glow.addColorStop(0, "rgba(79,220,255,.26)"); glow.addColorStop(1, "rgba(79,220,255,0)");
    g.fillStyle = glow; g.fillRect(0, 0, W, H);
    g.strokeStyle = "rgba(79,220,255,.35)"; g.lineWidth = 1; line(arc(4.1, 0, 6.2832)); g.stroke();
    g.strokeStyle = "rgba(79,220,255,.85)"; g.lineWidth = 3;
    [0, 2.1, 4.2].forEach((a) => { line(arc(3.75, a + t * 0.22, a + 1.1 + t * 0.22)); g.stroke(); });
    g.strokeStyle = "rgba(255,181,71,.9)"; g.lineWidth = 2; line(arc(4.35, -t * 0.3, 0.7 - t * 0.3)); g.stroke();
    g.strokeStyle = "rgba(79,220,255,.55)"; g.lineWidth = 1;
    for (let i = 0; i < 72; i++) {
      const a = (i * Math.PI) / 36, r = i % 6 ? 4.2 : 4.32;
      line([at(4.1 * Math.cos(a), 0, 4.1 * Math.sin(a)), at(r * Math.cos(a), 0, r * Math.sin(a))]); g.stroke();
    }
    const dx = 5 / D, dz = 4.4 / S, towers = [];
    for (let d = 0; d < D; d++) for (let l = 0; l < S; l++) {
      const i = d * S + l, x = -2.5 + d * dx, z = -2.2 + l * dz;
      const goal = data.load ? 0.05 + (1.65 * data.load[d][l]) / peak : 0.16 + 0.13 * Math.sin(t * 1.3 + d * 0.9 + l * 0.7);
      state.height[i] = still ? goal : (state.height[i] ?? 0) + (goal - (state.height[i] ?? 0)) * 0.08;
      towers.push([at(x + dx / 2, 0, z + dz / 2)[2], x + dx * 0.12, z + dz * 0.12, dx * 0.76, dz * 0.76, state.height[i], data.load?.[d][l] === peak]);
    }
    towers.sort((a, b) => b[0] - a[0]).forEach(([, x, z, w, e, h, top]) => {
      const rgb = top ? "255,181,71" : "79,220,255", b = [[x, z], [x + w, z], [x + w, z + e], [x, z + e]];
      b.forEach((p, i) => {
        const q = b[(i + 1) % 4];
        line([at(p[0], 0, p[1]), at(q[0], 0, q[1]), at(q[0], h, q[1]), at(p[0], h, p[1])], true);
        g.fillStyle = `rgba(${rgb},.07)`; g.fill(); g.strokeStyle = `rgba(${rgb},.3)`; g.lineWidth = 1; g.stroke();
      });
      line(b.map((p) => at(p[0], h, p[1])), true);
      g.fillStyle = `rgba(${rgb},.36)`; g.fill(); g.strokeStyle = `rgba(${rgb},1)`; g.lineWidth = 1.4; g.stroke();
    });
    g.fillStyle = "#dcf1fa"; g.font = "600 14px 'Exo 2', sans-serif"; g.textAlign = "center";
    const side = at(0, 0, -2.7)[1] > at(0, 0, 2.7)[1] ? -2.75 : 2.75;
    data.days.forEach((name, d) => { const p = at(-2.5 + (d + 0.5) * dx, 0, side); g.fillText(name, p[0], p[1] + 5); });
    if (!still && !drag) state.turn += 0.0016;
    if (!still) frame = requestAnimationFrame(draw);
  }
  const size = () => {
    const k = devicePixelRatio || 1; W = canvas.clientWidth; H = canvas.clientHeight;
    canvas.width = W * k; canvas.height = H * k; g.setTransform(k, 0, 0, k, 0, 0);
    if (still) draw(0);
  };
  const watch = new ResizeObserver(size); watch.observe(canvas); size();
  canvas.onpointerdown = (e) => { drag = e.clientX; canvas.setPointerCapture(e.pointerId); };
  canvas.onpointermove = (e) => { if (drag === null) return; state.turn += (e.clientX - drag) * 0.008; drag = e.clientX; if (still) draw(0); };
  canvas.onpointerup = canvas.onpointercancel = () => { drag = null; };
  if (!still) frame = requestAnimationFrame(draw);
  state.stop = () => { cancelAnimationFrame(frame); watch.disconnect(); };
  return state.stop;
}
"""

# The browser itself speaks. A voice stored on the device is preferred, so that no text leaves it.
VOICE_JS = """
export default function (component) {
  const { data, parentElement } = component, button = parentElement.querySelector("button");
  const synth = window.speechSynthesis;
  button.hidden = !synth;
  button.onclick = () => {
    if (synth.speaking) { synth.cancel(); button.textContent = "Read aloud"; return; }
    const speech = new SpeechSynthesisUtterance(data.text);
    const voices = synth.getVoices().filter((v) => v.lang.startsWith("en"));
    speech.lang = "en-GB"; speech.voice = voices.find((v) => v.localService && v.lang === "en-GB") ?? voices.find((v) => v.localService) ?? null;
    speech.onend = speech.onerror = () => { button.textContent = "Read aloud"; };
    button.textContent = "Stop"; synth.speak(speech);
  };
}
"""
VOICE_CSS = """
button { width: 100%; min-height: 44px; border: 1px solid #1f4a61; border-radius: 4px; background: #0b1a29; color: #dcf1fa; font: 600 16px var(--st-font); cursor: pointer; }
button:hover { border-color: #4fdcff; color: #4fdcff; } button:focus-visible { outline: 3px solid #4fdcff; }
"""

BOARD_CSS = """
.wrap { overflow-x: auto; padding-bottom: 8px; font-family: var(--st-font); color: #dcf1fa; }
.board { display: grid; gap: 5px; min-width: 700px; }
.head, .time { text-align: center; padding: 6px 2px; }
.head { font: 600 17px "Exo 2", sans-serif; color: #4fdcff; }
.time { align-self: center; font-size: 13px; font-weight: 500; white-space: nowrap; color: #a9c9d8; }
.lunch { grid-column: 1 / -1; padding: 7px; border: 1px dashed #2b5a72; border-radius: 4px; text-align: center;
  font-size: 14px; font-weight: 600; color: #ffb547; }
.time b { display: block; font-size: 14.5px; color: #dcf1fa; }
.cell { position: relative; display: grid; gap: 4px; min-height: 70px; padding: 3px; border-radius: 4px; border: 0; font: inherit; color: inherit;
  background: rgb(14 38 55 / .6); box-shadow: inset 0 0 0 1px #15364a; }
.tile { --c: #5fe0ff; font: inherit; text-align: left; color: #dcf1fa; border-radius: 3px; padding: 7px 9px; cursor: grab; min-width: 0; overflow-wrap: anywhere;
  border: 1px solid color-mix(in srgb, var(--c) 62%, transparent); background: linear-gradient(135deg, color-mix(in srgb, var(--c) 30%, #081522), color-mix(in srgb, var(--c) 9%, #081522)); }
.tile b { display: block; font-size: 14.5px; line-height: 1.2; font-weight: 600; color: var(--c); }
.tile span { display: block; font-size: 13px; line-height: 1.3; }
.tile em { display: inline-block; margin-top: 4px; padding: 0 7px; border-radius: 2px; background: #ffb547; color: #1d1200; font-size: 13px; font-style: normal; font-weight: 700; }
.tile:hover { box-shadow: 0 0 16px color-mix(in srgb, var(--c) 45%, transparent); }
.tile.on { background: var(--c); box-shadow: 0 0 26px var(--c); }
.tile.on b, .tile.on span { color: #04141d; }
.tile:focus-visible, .cell:focus-visible { outline: 3px solid #fff; outline-offset: 1px; }
.cell.ok { cursor: pointer; background: rgb(79 220 255 / .17); box-shadow: inset 0 0 0 2px #4fdcff, inset 0 0 24px rgb(79 220 255 / .3); }
.cell.bad { cursor: pointer; background: rgb(255 181 71 / .08); box-shadow: inset 0 0 0 1px #a87328; }
.cell.ok:hover, .cell.bad:hover { filter: brightness(1.5); }
.hint { place-self: center; font: 600 18px "Exo 2", sans-serif; color: #fff; }
.hint small { display: block; font: 500 13px var(--st-font); }
p { margin: 8px 0 0; min-height: 1.5em; font-size: 15px; }
"""

# Names come from teachers, so they are only ever set as text, never as HTML.
BOARD_JS = """
export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const root = parentElement.querySelector("#root");
  let held = null;
  const make = (tag, name, text) => {
    const e = document.createElement(tag);
    if (name) e.className = name;
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const place = (l, to) => { held = null; setTriggerValue("move", { course: l.course, old: l.old, new: to }); };
  const signed = (v) => (v > 0 ? "+" : v < 0 ? "\\u2212" : "\\u00b1") + Math.abs(v).toFixed(1);

  function draw(focus) {
    root.replaceChildren();
    const wrap = make("div", "wrap"), board = make("div", "board");
    board.style.gridTemplateColumns = `auto repeat(${data.days.length}, minmax(0, 1fr))`;
    board.append(make("div"));
    data.days.forEach((d) => board.append(make("div", "head", d)));
    data.times.forEach((time, slot) => {
      if (data.lunch && slot === data.lunchAfter) board.append(make("div", "lunch", `Lunch ${data.lunch}`));
      const label = make("div", "time", time);
      label.prepend(make("b", "", `Slot ${slot + 1}`));
      board.append(label);
      data.days.forEach((dayName, day) => {
        const period = day * data.times.length + slot;
        const gain = held ? held.to[period] : undefined;
        const cell = make(gain === undefined ? "div" : "button", "cell");
        if (gain !== undefined) {
          cell.classList.add(gain >= 0 ? "ok" : "bad");
          const hint = make("span", "hint", signed(gain));
          hint.append(make("small", "", gain > 0 ? "calmer" : gain < 0 ? "harder" : "same"));
          cell.append(hint);
          cell.setAttribute("aria-label", `Move to ${dayName}, slot ${slot + 1}, ${time}, calm ${signed(gain)}`);
          const l = held;
          cell.onclick = () => place(l, period);
          cell.ondragover = (e) => e.preventDefault();
          cell.ondrop = (e) => { e.preventDefault(); place(l, period); };
        }
        data.lessons.filter((l) => l.day === day && l.slot <= slot && slot < l.slot + l.length).forEach((l) => {
          const tile = make("button", "tile");
          tile.style.setProperty("--c", l.color);
          tile.append(make("b", "", l.title), make("span", "", l.detail));
          if (l.hard) tile.append(make("em", "", "Hard"));
          const on = held && held.course === l.course && held.old === l.old;
          tile.classList.toggle("on", !!on);
          tile.setAttribute("aria-pressed", !!on);
          tile.draggable = true;
          tile.onclick = () => { held = on ? null : l; draw(`${l.course}@${l.old}`); };
          // Redraw after the browser has taken its picture of the dragged tile.
          tile.ondragstart = (e) => { e.dataTransfer.setData("text/plain", ""); held = l; setTimeout(light, 0); };
          tile.ondragend = () => { if (held) { held = null; draw(); } };
          tile.dataset.id = `${l.course}@${l.old}`;
          cell.append(tile);
        });
        cell.dataset.period = period;
        board.append(cell);
      });
    });
    wrap.append(board);
    const free = held && Object.keys(held.to).length;
    root.append(wrap, make("p", "", !held
      ? "Tap a lesson, or drag it, to see where it can go."
      : free ? `${held.title}: ${free} free places without a clash. The number is the change in calm of the whole timetable.`
      : `${held.title} has no other place without a clash.`));
    if (focus) [...root.querySelectorAll(".tile")].find((t) => t.dataset.id === focus)?.focus({ preventScroll: true });
  }

  // While dragging, the tiles must stay in the page, so only the cells change.
  function light() {
    if (!held) return;
    const l = held;
    root.querySelectorAll(".cell").forEach((cell) => {
      const gain = l.to[cell.dataset.period];
      if (gain === undefined) return;
      cell.classList.add(gain >= 0 ? "ok" : "bad");
      if (!cell.querySelector(".hint")) cell.append(make("span", "hint", signed(gain)));
      cell.ondragover = (e) => e.preventDefault();
      cell.ondrop = (e) => { e.preventDefault(); place(l, Number(cell.dataset.period)); };
    });
  }
  draw();
}
"""


def board(lessons: list[dict], days: list[str], times: list[str], lunch_after: int, key: str):
    """The week as tiles. Returns {"course", "old", "new"} when a lesson was moved."""
    # Registered on every run, because a new session needs it as well.
    component = st.components.v2.component(
        "timetable_board", html='<div id="root"></div>', css=BOARD_CSS, js=BOARD_JS
    )
    data = {"lessons": lessons, "days": days, "times": times,
            "lunchAfter": lunch_after, "lunch": lunch_time(times, lunch_after)}
    return component(key=key, data=data, on_move_change=lambda: None).move


def hologram(title: str, words: str, stats: list[tuple], days: list[str], slots: int, load) -> None:
    """The banner: a title, a few figures and the week in 3D. `load` is day x slot, or None."""
    st.components.v2.component("week_hologram", html=HOLO_HTML, css=HOLO_CSS, js=HOLO_JS)(
        key="hologram",
        data={"title": title, "text": words, "stats": [[str(v), label] for v, label in stats],
              "days": days, "slots": slots, "load": load},
    )


def voice(words: str) -> None:
    """A button that reads the words aloud."""
    st.components.v2.component(
        "coach_voice", html='<button type="button">Read aloud</button>', css=VOICE_CSS, js=VOICE_JS
    )(key="voice", data={"text": words})


def heat(calm: float) -> str:
    return "#4fdcff" if calm >= 60 else "#ffb547" if calm >= 35 else "#ff6f5e"


def scan(groups: list[str], rows: list[tuple[str, list[float]]]) -> str:
    """A table of reasons x groups. The brighter a cell, the more calm that reason costs."""
    top = max((max(points) for _, points in rows), default=0) or 1
    return grid(groups, [(name, [(f"{p:.0f}" if p else "", p / top) for p in points]) for name, points in rows])


def grid(groups: list[str], rows: list[tuple[str, list[tuple[str, float]]]]) -> str:
    """A table with one column per group. A cell is a text and how bright it is, from 0 to 1."""
    head = "".join(f"<th>{escape(g)}</th>" for g in groups)
    body = "".join(
        f"<tr><th>{escape(name)}</th>" + "".join(
            f'<td style="--v:{100 * v:.0f}" class="{"hot" if v > .5 else ""}">{escape(text)}</td>'
            for text, v in cells) + "</tr>"
        for name, cells in rows)
    return f'<div class="scan"><table><thead><tr><th></th>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def medal(name: str, calm: float, limit: float, detail: str, badges: list[tuple[str, bool]]) -> str:
    items = "".join(f'<li class="{"yes" if won else "no"}">{escape(text)}</li>' for text, won in badges)
    return (
        f'<div class="place"><div class="dial" style="--p:{calm:.0f};--l:{limit:.0f};--c:{heat(calm)}" role="img" '
        f'aria-label="Calm level {calm:.0f}, limit {limit:.0f}"><b>{calm:.0f}</b></div>'
        f"<div><h3>{escape(name)}</h3><p>{escape(detail)}</p></div></div>"
        f'<ul class="badges">{items}</ul>'
    )


def why(rows: list[tuple[str, float, str]]) -> str:
    """Reasons with a bar each: what, how many calm points it costs, what to do."""
    widest = max(points for _, points, _ in rows)
    return '<ul class="why">' + "".join(
        f"<li><b><span>{escape(what)}</span><span>−{points:.0f}</span></b>"
        f'<i style="width:{100 * points / widest:.0f}%"></i><span>{escape(advice)}</span></li>'
        for what, points, advice in rows
    ) + "</ul>"
