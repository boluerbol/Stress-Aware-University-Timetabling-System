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
4. Optional: write the bell times of the page into `data/college/times.txt`, one
   line per slot, such as `08:30-09:10`. The app shows them.
5. Run `python -m experiments.convert_edupage data/college`, then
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

## What the page counts

Checked again on 29 December 2026: the timetable had not changed.

| | Names on the page | In our data | Why they differ |
| --- | --- | --- | --- |
| Classes | 37 | 35 | "prep school" has no lessons, and "booked" is not a class but reserved rooms |
| Teachers | 74 | 72 | 2 have no lessons. One of the 72 is the entry "booked", so 71 are people |
| Rooms | 42 | 36 | 5 are offices, and C007 has no lessons. The 36 are 28 classrooms, 7 labs and the sport hall |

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
| Difficulty of courses | no | **Assumed:** 8 subjects are hard by their names, such as mathematics, physics, chemistry and programming |
| 3 room bookings | yes | kept at their time |
| 27 lessons without a time | no place | left out on both sides |

One lecture in the stress model is two periods (80 minutes). **Assumed**, because
the limits of the model, such as "5 lectures on a day", count full lectures.
The first period starts at 08:30, while the sleep study is about 08:00 classes.

Lunch is from 12:10 to 13:00, between periods 5 and 6. The model counts it as a
real break: lessons before and after it are not "in a row", and it is no idle gap.
A lesson may run across lunch, because 67 of the 364 lessons that are longer than
one period do so now. The author, who knows the college, confirmed this: teachers
and students sometimes agree to have a lesson at lunchtime and eat after it.

The stress model looks at students only. Late days and teachers' gaps are separate
goals of the search, see below.

## Results

The author looked at the first timetables and found
them worse than the one in use. They were right. The search looked only at the
stress score, so groups stayed late and teachers waited between lessons. The author
asked that students go home early. Now the search has three goals: a calm week, an
early end of the day, and short gaps for groups and teachers. The last two are
**wishes, not measurements**. [DESIGN.md](DESIGN.md) has the formulas.

120 seconds on 29 December 2026 on a 4-core cloud machine, all three goals at the
app's usual importance of 10, teachers only on their current days:

| | In use | Calm only (60 s) | Three goals, from nothing | **Three goals, from the timetable in use** |
| --- | --- | --- | --- | --- |
| Stress (lower is better) | 56.8 | 53.9 | 56.4 | **55.9** |
| Classes calmer / worse than now | | 31 / 4 | 19 / 14 | **23 / 10** |
| Average end of a day | 14:51 | 15:26 | 14:16 | **14:11** |
| Days that end after 15:10 | 34 of 143 | 101 of 157 | 30 of 167 | **15 of 164** |
| Days that end at 16:40 | 10 | 33 | 2 | **2** |
| Free slots between lessons a week, average class | 0.3 | 2.4 | 0.2 | **0.2** |
| Free slots between lessons a week, average teacher | 1.5 | 3.2 | 0.9 | **0.4** |
| Lessons that move | | 93% | 90% | **82%** |

- **Improving the timetable in use works best.** The app does this for the college
  unless you switch it off. Then both approaches start from nothing. That is the
  comparison of the two approaches, but its result changes more from run to run: an earlier
  run on a laptop had 41 late days and a stress of 56.9, no better than the timetable in use.
- **The goals pull against each other.** A break in the middle of the day makes a
  week calmer in the model, but the day ends later. So most of the calm that the
  search gained before is gone. The sliders in the app decide what matters more.
- **The price is more days with lessons:** 164 instead of 143 for all classes
  together, so a class comes on 4.7 days instead of 4.1. The days are shorter.
- The classes that started in 2026 have 40 or 41 periods a week. They need about 8 a
  day, so 15:10 is as early as they can go home on most days.
- With 12 of 13 changed assumptions about stress, it stays calmer than the timetable
  in use. If long days do not matter, it is 0.2 points worse.
- Results differ a little from run to run. Another run in the app had 22 late days and
  a stress of 55.8. A run on a laptop had 17 late days and a stress of 56.5, with 17
  classes calmer and 17 worse. So the earlier days are a clear gain, and the lower stress is small. It starts with 2 minutes for this problem, because 10 seconds are not enough.

**Calm as the only goal.** Every option passed the independent clash checker, and so did the current
timetable. Runs of 120 seconds on 29 December 2026, with all ten features of
the stress model, on a 4-core cloud machine, stress weight 2000, teachers only
on their current days. Lower is better.

| | Stress | Average class | Worst-off class | Classes calmer / worse than now |
| --- | --- | --- | --- | --- |
| Timetable in use | 56.8 | 55.4 | 61.0 | |
| **App (both approaches together)** | **53.4** | **51.9** | **57.7** | **31 / 2** |
| Limit that no timetable can beat | 49.8 | | | |

- The app's search is 3.4 points calmer. The scale of the model only runs from
  44.5 to 64.7, so that is about 17% of the possible range. It is almost half of
  the way from the timetable in use to the limit. The limit ignores teachers, rooms
  and the shared lessons, so nobody knows how much of the rest is possible.
- It gets there with shorter longest days (3.8 lectures instead of 4.5), fewer
  lectures in a row (2.5 instead of 3.0) and fewer hard lectures in a row (0.3
  instead of 0.8 pairs a week). The price is more idle time (1.0 lectures a week
  instead of 0.2), slightly more hard lectures late in the day (1.0 instead of
  0.8) and more days with classes (4.5 instead of 4.1).
- With each of 13 changed assumptions it stayed ahead of the current timetable,
  by 2.0 to 4.0 points. One of them is the first version of the model with five
  features.

**Before lunch counted as a break**, still with calm as the only goal, the approaches were compared
one by one. These numbers are on another scale, so compare them only with each other:

| | Stress | Classes calmer / worse than now |
| --- | --- | --- |
| Timetable in use | 57.8 | |
| A, not stress-aware | 59.9 | |
| B, genetic | 56.4 | 25 / 9 |
| A, stress-aware local search | 55.2 | 31 / 3 |
| App, with the improved search | 54.6 | 29 / 6 |
| Limit | 51.0 | |

The people who made the current timetable did well: it beats approach A without
the stress score.

About 96% of the lessons move to another time. This shows what is possible
when planning a new term, not a small correction of this one.

These are predictions of our model. No student was asked, so they do not prove
that students would feel calmer.
