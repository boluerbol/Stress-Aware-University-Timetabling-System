"""Writes the options as one HTML page that opens without a server."""

import json
from pathlib import Path

import numpy as np

from .ranking import Option
from .stress import DayClock

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def clock_time(clock: DayClock, slot: int) -> str:
    minutes = round((clock.first_start + slot * clock.slot_hours) * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def as_data(options: list[Option], table: np.ndarray, clock: DayClock) -> dict:
    inst = options[0].timetable.instance
    return {
        "name": inst.name,
        "days": [DAY_NAMES[d] if d < 7 else f"Day {d + 1}" for d in range(inst.days)],
        "times": [clock_time(clock, s) for s in range(inst.slots)],
        "curricula": inst.curricula,
        "options": [
            {
                "solver": o.timetable.solver,
                "stress": round(o.stress * 100, 1),
                "unseated": o.penalties["room_capacity"],
                "early": int((o.patterns & 1).sum()) if clock.first_start < 9 else 0,
                "free": int((o.patterns == 0).sum()),
                "dayStress": np.round(table[o.patterns] * 100).astype(int).tolist(),
                "lectures": [[p.course, p.day, p.slot, p.room] for p in o.timetable.placements],
            }
            for o in options
        ],
    }


def write_report(path: Path, options: list[Option], table: np.ndarray, clock: DayClock) -> None:
    # "<" is escaped so that no course name can close the script element.
    data = json.dumps(as_data(options, table, clock)).replace("<", "\\u003c")
    path.write_text(PAGE.replace("__DATA__", data), encoding="utf-8")


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Timetable options</title>
<style>
:root { color-scheme: light dark; --line: #8884; --accent: #2563eb; --cell: #2563eb1f; }
body { font: 16px/1.5 system-ui, sans-serif; max-width: 60rem; margin: 0 auto; padding: 1.5rem 1rem; }
h1 { font-size: 1.5rem; margin: 0; }
#options { display: grid; grid-template-columns: repeat(auto-fit, minmax(15rem, 1fr)); gap: 1rem; margin: 1.5rem 0; }
.option { font: inherit; color: inherit; text-align: left; background: none; border: 1px solid var(--line); border-radius: 8px; padding: 1rem; cursor: pointer; }
.option[aria-pressed=true] { border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); }
.option strong { display: block; font-size: 1.75rem; line-height: 1.2; }
.option span { display: block; }
.bar { display: flex; flex-wrap: wrap; gap: 1rem; align-items: center; justify-content: space-between; margin-bottom: 1rem; }
.bar button { font: inherit; color: #fff; background: var(--accent); border: 0; border-radius: 6px; padding: .5rem 1rem; cursor: pointer; }
select { font: inherit; padding: .25rem; }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; min-width: 34rem; table-layout: fixed; }
th, td { border: 1px solid var(--line); padding: .5rem; text-align: left; vertical-align: top; height: 2.75rem; }
th { font-weight: 600; }
td.busy { background: var(--cell); }
td small { display: block; }
</style>
</head>
<body>
<h1>Three least stressful timetables</h1>
<p id="intro"></p>
<div id="options"></div>
<div class="bar">
  <label>Student group <select id="group"></select></label>
  <button id="save">Choose this timetable</button>
</div>
<div class="scroll"><table id="grid"></table></div>
<script id="data" type="application/json">__DATA__</script>
<script>
const data = JSON.parse(document.getElementById("data").textContent);
const el = (tag, text, cls) => {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
};
const groups = Object.keys(data.curricula);
const select = document.getElementById("group");
let current = 0;

document.getElementById("intro").textContent =
  `${data.name}: every option is free of clashes. Stress runs from 0 to 100 and is a prediction, best used to compare options.`;
groups.forEach(g => select.append(el("option", g)));

data.options.forEach((o, i) => {
  const b = el("button", undefined, "option");
  b.append(el("span", `Option ${i + 1}`), el("strong", `${o.stress} stress`),
    el("span", `${o.early} early starts, ${o.free} free days across all groups`),
    el("span", o.unseated ? `${o.unseated} seats short in total` : "Every student has a seat"),
    el("span", `Found by the ${o.solver} approach`));
  b.addEventListener("click", () => { current = i; draw(); });
  document.getElementById("options").append(b);
});

function draw() {
  document.querySelectorAll(".option").forEach((b, i) => b.setAttribute("aria-pressed", i === current));
  const o = data.options[current], courses = data.curricula[select.value];
  const stress = o.dayStress[groups.indexOf(select.value)];
  const grid = document.getElementById("grid");
  grid.replaceChildren();
  const head = el("tr");
  head.append(el("th", "Start"));
  data.days.forEach((d, i) => head.append(el("th", `${d} (stress ${stress[i]})`)));
  grid.append(head);
  data.times.forEach((time, slot) => {
    const row = el("tr");
    row.append(el("th", time));
    data.days.forEach((_, day) => {
      const hit = o.lectures.find(l => l[1] === day && l[2] === slot && courses.includes(l[0]));
      const cell = el("td", hit ? hit[0] : "", hit ? "busy" : "");
      if (hit) cell.append(el("small", `Room ${hit[3]}`));
      row.append(cell);
    });
    grid.append(row);
  });
}
select.addEventListener("change", draw);
document.getElementById("save").addEventListener("click", () => {
  const quote = v => `"${String(v).replaceAll('"', '""')}"`;
  const rows = [["course", "day", "start", "room"]].concat(
    data.options[current].lectures.map(l => [l[0], data.days[l[1]], data.times[l[2]], l[3]]));
  const link = el("a");
  link.href = URL.createObjectURL(new Blob([rows.map(r => r.map(quote).join(",")).join("\\r\\n")], { type: "text/csv" }));
  link.download = `chosen-timetable-option-${current + 1}.csv`;
  link.click();
});
draw();
</script>
</body>
</html>
"""
