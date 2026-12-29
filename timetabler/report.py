"""Writes the options as one HTML page that opens without a server."""

import json
from pathlib import Path

from .ranking import Option

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def as_data(options: list[Option]) -> dict:
    inst = options[0].timetable.instance
    return {
        "name": inst.name,
        "days": [DAY_NAMES[d] if d < 7 else f"Day {d + 1}" for d in range(inst.days)],
        "slots": inst.slots,
        "curricula": inst.curricula,
        "lengths": {c.id: c.length for c in inst.courses},
        "seatsShort": inst.seats_short,
        "options": [
            {
                "approach": o.timetable.approach,
                "stress": round(o.score.stress * 100, 1),
                "mean": round(o.score.mean_stress * 100, 1),
                "worst": round(o.score.worst_stress * 100, 1),
                "penalty": sum(o.penalties.values()),
                "groupStress": [round(100 * v, 1) for v in o.group_stress.tolist()],
                "reasons": o.group_reasons,
                "lectures": [[p.course, p.day, p.slot, p.room] for p in o.timetable.placements],
            }
            for o in options
        ],
    }


def write_report(path: Path, options: list[Option]) -> None:
    # "<" is escaped so that no course name can close the script element.
    data = json.dumps(as_data(options)).replace("<", "\\u003c")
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
td { overflow-wrap: anywhere; }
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
<p id="why"></p>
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
  `${data.name}: every option is free of clashes. The workload stress score runs from 0 to 100. It is advice from a rough model, not a measurement, so use it to compare options.` +
  (data.seatsShort ? ` The rooms of this problem cannot seat everyone, so a room may be up to ${data.seatsShort} seat(s) too small.` : "");
groups.forEach(g => select.append(el("option", g)));

data.options.forEach((o, i) => {
  const b = el("button", undefined, "option");
  b.append(el("span", o.approach === "current" ? "Timetable in use now" : `Option ${i + 1}`), el("strong", `${o.stress} stress`),
    el("span", `Average group ${o.mean}, worst-off ${o.worst}`),
    el("span", `Competition penalty ${o.penalty}`),
    el("span", { A: "Approach A, constraint search", "A+": "Approach A, stress-aware", B: "Approach B, genetic algorithm",
      improved: "Local search from the timetable in use" }[o.approach] || "For comparison"));
  b.addEventListener("click", () => { current = i; draw(); });
  document.getElementById("options").append(b);
});

function draw() {
  document.querySelectorAll(".option").forEach((b, i) => b.setAttribute("aria-pressed", i === current));
  const o = data.options[current], courses = data.curricula[select.value];
  const g = groups.indexOf(select.value);
  document.getElementById("why").textContent = `Group ${select.value} scores ${o.groupStress[g]}. ` +
    (o.reasons[g].length ? `What raises it: ${o.reasons[g].join(", ")}.` : "Nothing in this week raises it.");
  const grid = document.getElementById("grid");
  grid.replaceChildren();
  const head = el("tr");
  head.append(el("th", "Slot"));
  data.days.forEach(d => head.append(el("th", d)));
  grid.append(head);
  for (let slot = 0; slot < data.slots; slot++) {
    const row = el("tr");
    row.append(el("th", slot + 1));
    data.days.forEach((_, day) => {
      const hit = o.lectures.find(l => l[1] === day && l[2] <= slot && slot < l[2] + data.lengths[l[0]] && courses.includes(l[0]));
      const cell = el("td", hit ? hit[0] : "", hit ? "busy" : "");
      if (hit && hit[3]) cell.append(el("small", `Room ${hit[3]}`));
      row.append(cell);
    });
    grid.append(row);
  }
}
select.addEventListener("change", draw);
document.getElementById("save").addEventListener("click", () => {
  const quote = v => `"${String(v).replaceAll('"', '""')}"`;
  const rows = [["course", "day", "slot", "room"]].concat(
    data.options[current].lectures.map(l => [l[0], data.days[l[1]], l[2] + 1, l[3]]));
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
