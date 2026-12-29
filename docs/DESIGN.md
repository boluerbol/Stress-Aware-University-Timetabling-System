# Design

## The idea in four steps

1. **Read** a problem: courses, teachers, rooms, student groups (curricula).
2. **Build** many clash-free timetables with two approaches, A and B.
3. **Score** each one: a Bayesian network predicts stress for every group.
4. **Show** the three calmest that really differ. A person chooses.

The solver creates timetables and the network only judges them.

## Hard rules

Every timetable must satisfy all of these. `find_clashes` checks them with code
that shares nothing with the solvers, so a solver bug cannot hide itself.

- every lecture is placed
- a room, a teacher or a student group is never in two places at once
- a teacher is never scheduled when unavailable
- the room is large enough

In comp01 the last rule is impossible: 64 lectures need a big room and the two
big rooms offer 60 places a week. The program finds the smallest shortage that
makes a solution possible (one seat) and says so on the page. The original
competition treats room size as a penalty, not a hard rule.

## Approach A: constraint search

Each lecture is a variable. Its domain is every (period, room) it could use.

- **Backtracking** places one lecture at a time and steps back at a dead end.
- **Most constrained first** picks the lecture with the fewest options left,
  because it is the most likely to run out. Lectures that caused dead ends in
  earlier attempts count as more constrained (added for the college timetable,
  which could not be solved in 60 seconds without it).
- **Forward checking** removes options that the new placement rules out.
- **AC-3** repeats that whenever a lecture's options shrink to one period.
- **Random restarts** give up on an unlucky attempt, and also make the
  timetables different from each other.

Local search then lowers the cost. One step moves a lecture. Another swaps two
periods: it moves a lecture to the other period, sends the lectures it clashes
with back the other way, and repeats that until nothing clashes. Only the groups
that a step touches are scored again. The search uses simulated annealing: it sometimes accepts a worse timetable, less
and less often, so that it does not get stuck. In the plain version of A stress plays
no part until the final ranking. Up to 50 timetables are ranked, by the cost formula below.

Real lessons have different lengths and cannot simply swap places. There, most steps
make room instead: one lesson goes anywhere, and every lesson in its way gets the best
free place. If one of them finds none, nothing changes. This found clearly better
timetables for the college in the same time.

## Two wishes beside calm

A person can also ask for an early end of the day and for short gaps, each with an
importance from 0 to 20. Both approaches then add this to the cost:

- **Going home early:** for each class, importance × 500 × the average over the week
  of (last slot / slots in a day)⁵. The high power makes the last slots expensive, so
  one very late day costs more than two that end a little later.
- **Short gaps:** for each class and each teacher, importance × 100 × gap × (1 + gap) / 4
  for every day, where the gap is counted in lectures. One long wait costs more than
  two short ones.

The author asked for the first one after looking at a timetable for their college.
The formulas and numbers are our choice, tuned on that college, and **not measured**.
They do not change the stress score. The benchmark results below are without them.

## Approach B: genetic algorithm

A group of 24 timetables from A's constraint solver evolves. Two good ones are
mixed (each course takes its times from one parent), changed a little, and
repaired where lectures clash. The child replaces the worst one if it is better.

    cost = 1,000,000 x broken rules + 500 x stress + competition penalty

The weight 500 is our choice (`--stress-weight`). It makes one point of stress
worth 5 penalty points, and the slider in the app changes it.

A third variant is **A stress-aware**: the local search of A with the same cost
formula. It is the stretch goal of the proposal and is always labelled, so that
the comparison of A and B stays clear.

## Both together: the search in the app

1. For 40% of the time stress-aware A and B search on their own, one run per core.
2. Then local search continues from the best four different timetables.
3. For the last quarter of the time all cores work on the best two.

Problems with fewer than 100 lessons get four shorter rounds instead of two,
because a round soon gets stuck there. An option shows which approach its timetable started from. "Keep improving"
repeats steps 2 and 3 from the three options. The experiments that compare A and
B do not use this mix.

## How close is it to the best?

Trying every timetable is impossible, so there are two answers.

**A limit, for every problem.** For each group we calculate the calmest week that
its number of lessons and hard lessons allows, as if it were alone. No timetable
can be calmer. It ignores teachers, rooms and shared lessons, so usually it cannot
be reached. The true best lies between our timetable and the limit. A test
compares it with every possible week of a tiny problem.

**A proof, for one small problem.** `experiments/prove.py` gives the app's example
(35 lessons, 4 groups) to CP-SAT, an exact solver. It proved that no timetable has
a cost below 484.58 at importance 10. The best one our search found costs 484.75
(stress 48.3, limit 47.3), and the solver found nothing better. The small
difference is the rounding in the solver's table, worth less than 0.02 stress
points. "Best" means best for our stress model and this balance of the goals.

The search does not get there every time. In 8 runs of 20 seconds it did so 5
times. The others missed by at most 0.4 stress points, or that much in penalty. For the
benchmark problems and the college nothing is proven, only the limit is known.

## The Bayesian network

Ten features of a group's week, all read from the timetable, lead to a hidden
node "overload", which leads to stress (low, moderate, high).

| Feature | States |
| --- | --- |
| Lectures on the longest day | up to 3, 4, 5 or more |
| Idle slots between classes, per week | none, 1-2, 3 or more |
| Lectures in the first or last slot, per week | up to 2, 3-5, 6 or more |
| Days on campus | up to 3, 4, 5 or more |
| Hard lectures back to back, per week | none, 1-2, 3 or more |
| Biggest gap in one day | up to 1, 2, 3 or more |
| Hard lectures on one day | up to 1, 2, 3 or more |
| Lectures in a row without a break | up to 2, 3, 4 or more |
| Hard lectures in the last third of the day, per week | none, 1-2, 3 or more |
| Days with a single lecture | none, 1, 2 or more |

If the day has a lunch break, it counts as a real break: lectures before and after
it are neither "in a row" nor back to back. The benchmark problems have no lunch break.

The proposal had the first five. The author asked for more weight on hard
subjects in a row and on big gaps, and for other patterns that any student would
call tiring. So hard pairs now count more, and the last five rows were added on
29 December 2026.

**Hard subjects** are found by name: mathematics, statistics and physics (the
author's examples), and similar ones such as chemistry and programming. A person
can change the list in the app. Competition problems have codes instead of names,
so there a course with 5 or more lectures a week counts as hard.

**Noisy-OR.** Three states for ten features give 59,049 combinations, far too many
to set one by one. Instead each bad feature is a separate chance of overload,
and a student stays fine only if all of them fail.

**Variable elimination** answers "how likely is high stress?" by multiplying
only the tables that mention an unknown node, then summing that node out. Tests
compare it with the slow, obvious method of adding up every combination.

**Score.** P(high) + half of P(moderate), from 0 to 100. With our numbers the
calmest possible week scores 44.5 and the worst 64.7, so a difference of a
few points is not small. A timetable's score is 75% the average group and 25%
the worst-off group, so that one group cannot be sacrificed for the others.
The app shows this as **calm**: 100 is the best possible week and 0 the worst.

### Which numbers are real

The network has not learned any numbers from student answers. These come from
published studies:

| Number | Source |
| --- | --- |
| Students sleep 7.4 h on average, spread 1.3 h (940 students) | [PMC10487416](https://pmc.ncbi.nlm.nih.gov/articles/PMC10487416/) |
| They sleep 1.16 h less before an 08:00 class (181 students) | [Yeo et al. 2023](https://pmc.ncbi.nlm.nih.gov/articles/PMC10129866/) |
| Stress scale 0-40: good sleepers 17.57 (spread 6.72), poor sleepers 24.38 (6.23), 1,684 students | [PMC9915447](https://pmc.ncbi.nlm.nih.gov/articles/PMC9915447/) |

These are our assumptions:

- An overloaded week feels like the week of a poor sleeper.
- Stress scores follow a bell curve, cut at the usual limits of the scale.
- A night under 6 hours is a short night, and overload in a week without bad
  features is as common as short nights are normally.
- Many first or last slots act like 08:00 classes. The study covers early
  classes only. Late ones are our addition.
- The effects of all features except early lectures, and where their limits lie.
  Ten sliders in the app make each effect weaker or stronger.
- Which subjects are hard. ITC-2007 has no ratings.

The studies show that things occur together, not that one causes the other.

### One link checked on real students

StudentLife (Wang et al. 2014, Dartmouth) followed students for one term. A
[public copy](https://zenodo.org/records/3529253) contains 80 usable pairs of
sleep and stress questionnaires from 45 of them. It has no class times, so it
can only test the last link, overload to stress, and only under our assumption
that overload feels like poor sleep. `experiments/check_studentlife.py` does it.

| | Published study we use | StudentLife, term start | StudentLife, term end |
| --- | --- | --- | --- |
| Good sleepers | 17.6 | 16.9 (33 students) | 17.2 (29) |
| Poor sleepers | 24.4 | 21.4 (10) | 22.8 (8) |
| Difference | 6.8 | 4.5 (95% range -1.5 to 9.8) | 5.6 (-0.9 to 11.5) |

We also predicted each student's stress level without using that student's own
answers. Lower log loss is better:

| Method | Log loss |
| --- | --- |
| Published numbers (used in the network) | 0.877 |
| Learned by counting from the other students, Laplace smoothing | 0.927 |
| Ignoring sleep | 0.933 |
| Guessing | 1.099 |

The published numbers did best, so the network keeps them. The group is small
and the ranges include zero, so this supports the numbers but does not prove
them. How a timetable's features cause overload remains untested.

### Learning

`BayesianNetwork.learn` counts answers and adds one imaginary answer to every
cell (Laplace smoothing). Overload is never observed, so each answer counts
partly as "yes" and partly as "no", in the proportions the network currently
believes, and the counting is repeated until it settles. This is called
expectation-maximisation. It is tested on made-up data from a known network,
which shows that the code works and says nothing about real students.

## The app: board and coach

The board shows one group, teacher or room. When a lesson is picked up, every
place without a clash shows how the calm of the whole timetable would change.
Each move passes the independent clash checker before it is shown.

The coach asks the network "what if this were different?": it sets one feature
of a week to its best state and reports how many calm points that brings. Its
best move comes from trying every lesson in every place. It is this project's
own model, not a chat service, so it is free and no names leave the app.
"Read aloud" uses the voice of the browser. It prefers one stored on the device;
where there is none, some browsers send the spoken text (the group name and the
advice) to their own voice service.

The hologram at the top shows the open timetable: the height of a tower is the
number of groups in class at that time. The stress scan is a table of all groups
and all ten reasons, in calm points.

A teacher's own tables become a problem without a file (`builder.py`). Its
limits: each lesson fills one place, and a lesson can ask for only one type of room.

- **Hours off** block single lessons for a teacher, days off block whole days.
- **Special rooms:** a room with a type, such as Computers, is kept for the
  lessons that ask for that type. Other lessons never use it, even if it is free.
  This keeps the search simple. A room that should serve everyone has no type.

The example has a computer lab. Its programming lessons share one teacher and
never overlap, so the lab rules out no plan and the proof above still holds.

## Evaluation without a survey

| Question | Test |
| --- | --- |
| Are the timetables free of clashes? | independent checker |
| Is the inference correct? | comparison with full enumeration |
| Which solver techniques matter? | switch them off one at a time |
| Does aiming for low stress help? | A not ranked, A ranked, A stress-aware, B |
| Do our assumptions decide the result? | change them and score again |
| Do the sleep and stress numbers fit other students? | StudentLife, students held out |

**What this cannot show:** that a timetable's score matches what real students
feel. That needs data with both timetables and stress.

## First results

On a 4-core cloud machine, not the laptop. Small runs, so treat them as a first
look.

**Solver techniques** (24 December 2026, 4 runs of up to 3 seconds, comp01, comp02, comp05, comp11):

- Plain backtracking solved only comp11.
- With most-constrained-first ordering alone, 15 of 16 runs succeeded.
- With ordering and forward checking, all 16 succeeded, each problem in a
  median of 0.2 seconds or less.
- AC-3 on top changed nothing: exactly the same number of steps. With this
  ordering, a lecture with one option left is placed next anyway, so forward
  checking already does AC-3's work.

**Approaches** (29 December 2026, with all ten features, 15 seconds, average of
2 runs, lower is better):

| Problem | A not ranked | A ranked | A stress-aware | B genetic |
| --- | --- | --- | --- | --- |
| comp01 stress | 62.1 | 62.0 | 60.5 | 60.9 |
| comp02 stress | 57.8 | 57.8 | 57.0 | 57.7 |
| comp03 stress | 57.1 | 57.1 | 56.2 | 56.6 |
| comp05 stress | 56.0 | 56.0 | 55.8 | 55.8 |
| comp11 stress | 63.5 | 62.4 | 60.3 | 61.7 |
| comp01 penalty | 4 | 4 | 4 | 10 |
| comp02 penalty | 140 | 140 | 88 | 180 |
| comp03 penalty | 144 | 144 | 104 | 194 |
| comp05 penalty | 538 | 538 | 416 | 478 |
| comp11 penalty | 0 | 0 | 0 | 1 |

"A not ranked" is A's timetable with the lowest penalty. "A ranked" picks from the
same timetables by the balance of stress and penalty used in approach B.

- B finds calmer timetables than A on all five problems, but on comp02 and comp05
  by only 0.1 and 0.2 points. That is too little to count after two runs. On the
  others it is 0.5 to 1.8 points.
- Ranking alone made little difference: 0 to 1.1 points.
- Adding the stress score to A's local search (the stretch goal) beats B on four
  of the five and equals it on comp05, with a lower penalty on all five. It
  spends its time on 3 timetables and plain A on up to 50, so part of its lower
  penalty comes from that.
- With 13 changed assumptions B stayed level with or ahead of A in 63 of 65
  checks. The two exceptions are on comp02, by 0.1 and 0.2 points.
- These numbers include the improved local search. Before it, B's lead over A was
  0.3 to 1.5 points.
- Scores from before 29 December are not comparable, because the scale changed.

## Next

See [IMPROVE.md](IMPROVE.md).
