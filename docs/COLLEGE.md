# Test on a real college timetable

On 24 December 2026 we compared our timetables with the one a real college uses
in the 2026/27 school year: 35 classes, 5 days, 10 periods of 40 minutes. The
college publishes it on its EduPage site. The data is **not** in this
repository, and teachers are numbers in everything we use.

## Get the data

1. Open the public timetable page of the school (`https://SCHOOL.edupage.org/timetable/`).
2. Open the browser console (F12) and run the script below. It repeats the
   request that the page itself makes. Put the timetable number of the page
   where it says `"47"`.
3. Save the two results as `lessons.csv` and `names.json` in `data/college/`,
   which Git ignores.
4. Run `python -m experiments.convert_edupage data/college`, then
   `python -m experiments.college data/college --seconds 120`.

```js
const answer = await fetch("/timetable/server/regulartt.js?__func=regularttGetData", {
  method: "POST", body: JSON.stringify({ __args: [null, "47"], __gsh: "00000000" }),
}).then(r => r.json());
const T = Object.fromEntries(answer.r.dbiAccessorRes.tables.map(t => [t.id, t.data_rows]));
const at = (table, id) => T[table].findIndex(x => x.id === id);
const numbers = {}, number = t => (numbers[t] ??= Object.keys(numbers).length);
const part = {};
T.divisions.forEach(d => d.groupids.forEach((g, i) =>
  part[g] = [at("classes", d.classid), d.id.split(":")[1] || 0, i].join(".")));
const place = c => [c.days ? c.days.indexOf("1") : "x", c.period || "x",
  c.classroomids.map(r => at("classrooms", r)).join("&")].join("-");
const lessons = T.lessons.map(l => [at("subjects", l.subjectid), number(l.teacherids[0]),
  l.groupids.map(g => part[g]).join("+"), l.durationperiods, l.count, l.studentids.length,
  T.cards.filter(c => c.lessonid === l.id).map(place).join(" ")].join(",")).join("\n");
const names = JSON.stringify(Object.fromEntries(
  ["rooms:classrooms", "classes:classes", "subjects:subjects"].map(x => x.split(":"))
    .map(([name, table]) => [name, T[table].map(x => x.name)])));
console.log(lessons); console.log(names);
```

## What the data shows and what we assumed

| | Shown | What we do |
| --- | --- | --- |
| Lessons, their length, class, teacher, room, time | yes | taken over |
| Classes split into parts (English levels, halves) | yes | **Assumed:** the parts stay side by side, as they are now |
| Number of students per lesson | yes | reported only, rooms are fixed |
| Room sizes and equipment | no | **Assumed:** every lesson stays in its current room |
| Room of a few lessons | missing | **Assumed:** a room will be free |
| When teachers are available | no | **Assumed:** only on the days they teach now (`college-days`), or always (`college`) |
| Days a course should be spread over | no | **Assumed:** as many as now, and a class never has the same subject twice in a day (except in the 2 cases where it has now) |
| Difficulty of courses | no | **Assumed:** 5 or more lectures a week is hard. Few qualify, so this hardly matters here |
| 27 lessons without a time | no place | left out on both sides |

One lecture in the stress model is two periods (80 minutes). **Assumed**, because
the limits of the model, such as "5 lectures on a day", count full lectures.
The first period starts at 08:30, while the sleep study is about 08:00 classes.

The model does not look at teachers' idle time, the lunch break or cafeteria. The
people who made the current timetable may have.

## Results

Every option passed the independent clash checker, and so did the current
timetable. Runs of 120 seconds on a 4-core cloud machine, stress weight 2500,
teachers only on their current days, two random seeds. Lower is better.

| | Stress | Average class | Worst-off class | Classes calmer / worse than now |
| --- | --- | --- | --- | --- |
| Timetable in use | 54.3 | 53.2 | 57.8 | |
| A, not stress-aware | 57.0 and 57.1 | | | |
| B, genetic | 53.4 and 53.7 | 51.6 and 52.1 | 58.7 and 58.5 | 26 / 9 and 20 / 13 |
| A, stress-aware local search | 52.0 and 51.8 | 50.0 and 50.2 | 57.8 and 56.8 | 29 / 3 and 29 / 2 |

These runs used three populations of B. The program now runs two, plus
stress-aware A.

- The people who made the current timetable did well: it beats approach A
  without the stress score, and approach B improves on it by less than 1 point.
- Stress-aware A is 2.3 to 2.5 points calmer. The scale of the model only runs
  from 44.5 to 61.9, so that is about 14% of the possible range.
- It gets there with shorter longest days (3.7 lectures instead of 4.5) and
  fewer first or last periods (2.9 instead of 3.5). The price is more idle time
  (0.7 to 0.9 lectures a week instead of 0.2) and more days with classes (4.5 or
  4.6 instead of 4.1).
- With each of the 7 changed assumptions, stress-aware A stayed ahead of the
  current timetable. B did not: it falls behind if long days do not matter.
- About 95% of the lessons move to another time. This shows what is possible
  when planning a new term, not a small correction of this one.

These are predictions of our model. No student was asked, so they do not prove
that students would feel calmer.
