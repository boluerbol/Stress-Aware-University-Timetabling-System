"""How the app looks: colours, the picture at the top and the board to play on."""

from base64 import b64encode
from html import escape

import streamlit as st

# Pale tiles, all readable with dark text.
TILES = ["#ffd84d", "#8fe0b0", "#ffb3a7", "#a8d8ff", "#d9c2ff", "#ffc98a", "#9fe3e3", "#f7b8dc",
         "#d3e06b", "#e6d3b8", "#b9c6ff", "#c9d6de"]

CSS = """
<style>
.stApp { background: linear-gradient(#cdeeff, #eefaff 30rem); }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stVerticalBlockBorderWrapper"], .st-key-coach, [class*="st-key-card-"] { background: #fff; }
.block-container { padding-top: 3.2rem; max-width: 1240px; }
[data-testid^="stBaseButton"] { min-height: 44px; font-weight: 700; }
[data-testid="stBaseButton-primary"] { box-shadow: 0 5px 0 #97231b; font-weight: 900; }
[data-testid="stBaseButton-secondary"] { box-shadow: 0 4px 0 #c4dced; }
[data-testid^="stBaseButton"]:active { transform: translateY(4px); box-shadow: none; }
[data-testid="stTab"] p { font-size: 1.1rem; font-weight: 800; }
.hero { box-sizing: border-box; min-height: clamp(270px, 27vw, 330px); border-radius: 28px;
  padding: clamp(18px, 3.5vw, 44px) clamp(18px, 4vw, 48px); }
.hero h1 { margin: 0; padding: 0; font-size: clamp(2rem, 4.6vw, 3.4rem); line-height: 1.02; font-weight: 900; color: #0d1f3c; }
.hero p { max-width: 21rem; margin: .7rem 0 0; font-size: 1.08rem; font-weight: 700; color: #0d1f3c; }
.place { display: flex; align-items: center; gap: 14px; }
.ring { --p: 0; flex: none; width: 92px; height: 92px; border-radius: 50%; display: grid; place-items: center;
  background: radial-gradient(#fff 58%, transparent 60%), conic-gradient(#12924f calc(var(--p) * 1%), #dfe9f0 0); }
.ring b { font-size: 1.75rem; font-weight: 900; }
.place h3 { margin: 0; padding: 0; font-size: 1.35rem; font-weight: 900; }
.place p { margin: 0; font-size: .95rem; }
.stHtml ul.badges { display: flex; flex-wrap: wrap; gap: 6px; margin: 12px 0 0; padding: 0; list-style: none; }
.stHtml .badges li { margin: 0; padding: 3px 11px; border-radius: 99px; font-size: .88rem; font-weight: 800; background: #ffd84d; }
.stHtml .badges li.no { background: #eef3f6; color: #4b5c70; font-weight: 600; }
.stHtml ul.why { display: grid; gap: 14px; margin: 0; padding: 0; list-style: none; }
.stHtml .why li { margin: 0; }
.why b { display: flex; justify-content: space-between; gap: 10px; }
.why i { display: block; height: 12px; margin: 5px 0; border-radius: 9px; background: #ff7a5c; }
.why span { font-size: .95rem; }
</style>
"""

SCENE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 330">
  <defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#35aee8"/><stop offset="1" stop-color="#b9ebff"/></linearGradient></defs>
  <rect width="1200" height="330" fill="url(#sky)"/>
  <circle cx="690" cy="86" r="46" fill="#ffd84d"/><circle cx="690" cy="86" r="66" fill="#ffd84d" opacity=".28"/>
  <g fill="#fff"><path d="M1010 66q8-24 32-18 14-20 36-6 24-4 26 24z" opacity=".9"/></g>
  <path d="M380 330 610 158 720 236 850 128 1040 250 1200 170V330z" fill="#7cc7e6"/>
  <path d="m850 128 42 27-28 9-16-8-26 0zM610 158l34 24-26 6-14-8-26 2z" fill="#fff"/>
  <path d="M0 330V292Q260 232 560 272T1200 226V330z" fill="#5fbf6b"/>
  <path d="M520 330Q820 236 1200 268V330z" fill="#46a757"/>
  <g>
    <path d="M900 268V150h230v118z" fill="#fff4dc"/><path d="M1060 150h70v118h-70z" fill="#ecd9b0"/>
    <path d="M884 150h262l-26-28H910z" fill="#d4372c"/><path d="M1072 122h48l26 28h-74z" fill="#ad2a21"/>
    <path d="M972 122V84l43-34 43 34v38z" fill="#fff4dc"/><path d="m960 88 55-46 55 46z" fill="#d4372c"/>
    <circle cx="1015" cy="99" r="16" fill="#fff" stroke="#14213d" stroke-width="4"/><path d="M1015 90v9l7 5" fill="none" stroke="#14213d" stroke-width="3" stroke-linecap="round"/>
    <path d="M1015 42V16" stroke="#14213d" stroke-width="4"/><path d="M1017 16h34l-9 9 9 9h-34z" fill="#ffd84d"/>
    <path d="M996 268v-48q19-20 38 0v48z" fill="#7a4a2b"/>
    <g fill="#5ab7ea"><path d="M918 170h24v28h-24zM954 170h24v28h-24zM1052 170h24v28h-24zM1088 170h24v28h-24zM918 214h24v28h-24zM954 214h24v28h-24zM1052 214h24v28h-24zM1088 214h24v28h-24z"/></g>
  </g>
  <g>
    <path d="M520 296h74v22h-74z" fill="#c99b12"/><path d="M520 280h74v22h-74z" fill="#ffd84d"/>
    <path d="M610 282h74v28h-74z" fill="#3f9a66"/><path d="M610 264h74v26h-74z" fill="#8fe0b0"/>
    <path d="M700 272h74v28h-74z" fill="#d9705f"/><path d="M700 252h74v28h-74z" fill="#ffb3a7"/>
    <path d="M790 266h74v28h-74z" fill="#8d6bc9"/><path d="M790 244h74v30h-74z" fill="#d9c2ff"/>
  </g>
  <g>
    <path d="M722 216q-15 2-14 24l14 4z" fill="#14213d"/>
    <path d="M720 214h32q6 0 6 8v22h-40v-22q0-8 2-8z" fill="#ff7a1a"/><path d="M742 214h10q6 0 6 8v22h-14z" fill="#d95f08"/>
    <circle cx="737" cy="196" r="17" fill="#f2bd8e"/><path d="M719 194q0-20 20-18 17 2 14 14-12 0-18-6-4 8-16 10z" fill="#3a2417"/>
    <circle cx="743" cy="198" r="2.4" fill="#14213d"/><path d="M736 205q5 4 10 0" fill="none" stroke="#14213d" stroke-width="2.4" stroke-linecap="round"/>
    <path d="m724 243-4 10h10l4-10zm18 0 0 10h12l-3-10z" fill="#14213d"/>
    <path d="M756 222q12-2 14-18" fill="none" stroke="#ff7a1a" stroke-width="8" stroke-linecap="round"/><circle cx="771" cy="201" r="5.5" fill="#f2bd8e"/>
  </g>
</svg>"""
# st.html removes drawings, so the scene goes in as the background of a box.
HERO = f"""
<style>.hero {{ background: #35aee8 url(data:image/svg+xml;base64,{b64encode(SCENE.encode()).decode()})
  right bottom / cover no-repeat; }}
@media (max-width: 700px) {{ .stHtml .hero {{ min-height: 350px; background-size: auto 205px; }} }}</style>
<section class="hero"><h1>Timetable Quest</h1>
<p>Build a week without clashes, then make it as calm as you can.</p></section>
"""

BOARD_CSS = """
.wrap { overflow-x: auto; padding-bottom: 8px; font-family: var(--st-font); color: #14213d; }
.board { display: grid; gap: 6px; min-width: 740px; }
.head, .time { font-weight: 800; text-align: center; padding: 6px 2px; }
.time { align-self: center; font-size: 13px; font-weight: 700; white-space: nowrap; }
.cell { position: relative; display: grid; gap: 4px; min-height: 66px; padding: 4px; border-radius: 14px; background: rgb(255 255 255 / .72); border: 0; font: inherit; color: inherit; }
.tile { font: inherit; text-align: left; color: #14213d; border: 0; border-radius: 11px; padding: 7px 9px; cursor: grab;
  box-shadow: 0 4px 0 rgb(20 33 61 / .22); min-width: 0; overflow-wrap: anywhere; }
.tile b { display: block; font-size: 14px; line-height: 1.15; font-weight: 800; }
.tile span { display: block; font-size: 13px; line-height: 1.25; }
.tile em { display: inline-block; margin-top: 3px; padding: 0 7px; border-radius: 9px; background: #14213d; color: #fff; font-size: 13px; font-style: normal; font-weight: 700; }
.tile.on { outline: 4px solid #14213d; transform: translateY(-3px); }
.tile:focus-visible, .cell:focus-visible { outline: 4px solid #1769c2; outline-offset: 1px; }
.cell.ok { cursor: pointer; background: #d2f3de; box-shadow: inset 0 0 0 3px #12924f; }
.cell.bad { cursor: pointer; background: #ffe6cf; box-shadow: inset 0 0 0 3px #c65a00; }
.hint { place-self: center; font-weight: 900; font-size: 15px; }
.hint small { display: block; font-size: 13px; font-weight: 700; }
p { margin: 8px 0 0; min-height: 1.5em; font-size: 15px; }
@media (prefers-reduced-motion: no-preference) { .tile { transition: transform .12s; } .tile:hover { transform: translateY(-2px); } }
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
      board.append(make("div", "time", time));
      data.days.forEach((dayName, day) => {
        const period = day * data.times.length + slot;
        const gain = held ? held.to[period] : undefined;
        const cell = make(gain === undefined ? "div" : "button", "cell");
        if (gain !== undefined) {
          cell.classList.add(gain >= 0 ? "ok" : "bad");
          const hint = make("span", "hint", signed(gain));
          hint.append(make("small", "", gain > 0 ? "calmer" : gain < 0 ? "harder" : "same"));
          cell.append(hint);
          cell.setAttribute("aria-label", `Move to ${dayName} ${time}, calm ${signed(gain)}`);
          const l = held;
          cell.onclick = () => place(l, period);
          cell.ondragover = (e) => e.preventDefault();
          cell.ondrop = (e) => { e.preventDefault(); place(l, period); };
        }
        data.lessons.filter((l) => l.day === day && l.slot <= slot && slot < l.slot + l.length).forEach((l) => {
          const tile = make("button", "tile");
          tile.style.background = l.color;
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


def board(lessons: list[dict], days: list[str], times: list[str], key: str):
    """The week as tiles. Returns {"course", "old", "new"} when a lesson was moved."""
    # Registered on every run, because a new session needs it as well.
    component = st.components.v2.component(
        "timetable_board", html='<div id="root"></div>', css=BOARD_CSS, js=BOARD_JS
    )
    data = {"lessons": lessons, "days": days, "times": times}
    return component(key=key, data=data, on_move_change=lambda: None).move


def medal(name: str, calm: float, detail: str, badges: list[tuple[str, bool]]) -> str:
    items = "".join(f'<li class="{"yes" if won else "no"}">{escape(text)}</li>' for text, won in badges)
    return (
        f'<div class="place"><div class="ring" style="--p:{calm:.0f}" role="img" '
        f'aria-label="Calm level {calm:.0f} of 100"><b>{calm:.0f}</b></div>'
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
