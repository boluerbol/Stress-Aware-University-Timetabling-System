"""Finds the best timetable of a small problem and proves that none is better.

    pip install ortools
    python -m experiments.prove example --seconds 300
    python -m experiments.prove data/itc2007/comp01.ctt --seconds 300 --stress-weight 1000

This is a referee for our own search, not part of the app. It describes the same
problem to CP-SAT, an exact solver by Google, which rules out every timetable with a
cost below the number it prints, for this stress model and this balance of goals.
Rounding makes that number slightly too low, never too high.
"""

import argparse
import math

import numpy as np
from ortools.sat.python import cp_model

from timetabler import builder
from timetabler.bound import stress_limit
from timetabler.instance import load_ctt
from timetabler.ranking import generate, make_option, top_options
from timetabler.scoring import WORST_SHARE, Scorer
from timetabler.stress import OVERLOAD, Parameters, WeekModel, build_network, hard_courses, stress_score

FINE = 1000  # steps per unit of the logarithm below
UNITS = 10_000  # the solver counts in whole numbers


def day_table(model: WeekModel, isolated: np.ndarray, slots: int) -> list[tuple]:
    """Every possible day: which slots are busy, which of them hard, and its features."""
    rows = []
    for busy in range(1 << slots):
        for hard in range(busy + 1):
            if hard & ~busy:
                continue
            bits = [busy >> s & 1 for s in range(slots)] + [hard >> s & 1 for s in range(slots)]
            rows.append((*bits, *map(int, (
                model.lectures[busy], model.gaps[busy], model.edges[busy], busy > 0, model.pairs[hard],
                model.biggest_gap[busy], model.lectures[hard], model.longest_run[busy], model.late[hard],
                model.lectures[busy] == 1, isolated[busy]))))
    return rows


def prove(scorer: Scorer, params: Parameters, seconds: float, hint: np.ndarray | None = None):
    """The best plan found, a cost that none can beat, and whether the two meet."""
    inst, model = scorer.inst, scorer.model
    if inst.periods_per_lecture > 1 or inst.lengths.max() > 1 or inst.slots > 7 or inst.apart.any():
        raise ValueError("Only for problems with lessons of one period and at most 7 slots a day")
    m = cp_model.CpModel()
    courses, periods = range(len(inst.courses)), range(inst.periods)
    x = {(c, p): m.new_bool_var("") for c in courses for p in periods}
    for c in courses:
        m.add(sum(x[c, p] for p in periods) == inst.courses[c].lectures)
        for p in np.flatnonzero(inst.blocked[c]):
            m.add(x[c, int(p)] == 0)
    for p in periods:
        for t in {c.teacher for c in inst.courses}:
            m.add_at_most_one(x[c, p] for c in courses if inst.courses[c].teacher == t)
        for rows, capacities in inst.room_sets:
            for size in {0, *map(int, capacities)}:  # lessons that need more than `size` seats
                many = [x[c, p] for c in np.arange(len(courses))[rows]
                        if inst.seats_needed[c] > size or size == 0]
                m.add(sum(many) <= sum(1 for k in capacities if k > size or size == 0))

    penalty = []
    for c in courses:
        used = [m.new_bool_var("") for _ in range(inst.days)]
        for d, u in enumerate(used):
            m.add(sum(x[c, d * inst.slots + s] for s in range(inst.slots)) >= u)
        missing = m.new_int_var(0, inst.days, "")
        m.add(missing >= inst.courses[c].min_days - sum(used))
        penalty.append(5 * UNITS * missing)

    hard, rows = hard_courses(inst), day_table(model, scorer.isolated, inst.slots)
    base = [stress_score(build_network(params).query("Stress", {"Overload": o})) for o in OVERLOAD]
    # A feature in state k multiplies the chance of staying fine by 1 - cause[k]. With
    # logarithms the product is a sum, and one table turns the sum back into stress.
    # Always rounded down, so that the solver never claims more than is true.
    harm = [[math.floor(-math.log(1 - c) * FINE) for c in cause] for cause in params.causes()]
    top = sum(h[-1] for h in harm)
    fine = [(1 - params.leak) * math.exp(-v / FINE) for v in range(top + 1)]
    value = [math.floor(UNITS * scorer.stress_weight * (f * base[0] + (1 - f) * base[1])) for f in fine]
    costs, group_limits = [], stress_limit(inst, model)[1]
    for members in inst.membership:
        days = []
        for d in range(inst.days):
            slots = [d * inst.slots + s for s in range(inst.slots)]
            busy = [m.new_bool_var("") for _ in slots]
            tough = [m.new_bool_var("") for _ in slots]
            for p, b, h in zip(slots, busy, tough):
                m.add(sum(x[c, p] for c in np.flatnonzero(members)) == b)
                m.add(sum(x[c, p] for c in np.flatnonzero(members * hard)) == h)
            features = [m.new_int_var(0, inst.slots, "") for _ in range(11)]
            m.add_allowed_assignments([*busy, *tough, *features], rows)
            penalty.append(2 * UNITS * features[10])
            days.append(features)
        total = []
        for i, (limits, h) in enumerate(zip(model.limits, harm)):
            values = [day[i] for day in days]
            middle, worst = m.new_bool_var(""), m.new_bool_var("")
            for flag, limit in ((middle, limits[0]), (worst, limits[1])):
                if i in (0, 5, 6, 7):  # a maximum over the days
                    for v in values:
                        m.add(v <= int(limit) - 1).only_enforce_if(~flag)
                else:
                    m.add(sum(values) <= int(limit) - 1).only_enforce_if(~flag)
            m.add_implication(worst, middle)
            total.append(h[1] * middle + (h[2] - h[1]) * worst)
        # The simple limit helps to rule out bad timetables sooner. The 0.999 leaves room
        # for the rounding, which lowers a cost by at most 0.4 with a weight of 1000.
        least = int(UNITS * scorer.stress_weight * group_limits[len(costs)] * 0.999)
        harmed, cost = m.new_int_var(0, top, ""), m.new_int_var(least, value[-1], "")
        m.add(harmed == sum(total))
        m.add_element(harmed, value, cost)
        costs.append(cost)
    worst_cost = m.new_int_var(value[0], value[-1], "")
    m.add_max_equality(worst_cost, costs)
    # Multiplied by 4 x groups, so that the shares 75% and 25% stay whole numbers.
    n, share = len(costs), round(4 * WORST_SHARE)
    m.minimize((4 - share) * sum(costs) + share * n * worst_cost + 4 * n * sum(penalty))
    if hint is not None:
        for (c, p), v in x.items():
            m.add_hint(v, bool(hint[c, p]))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.max_memory_in_mb = 9000
    status = solver.solve(m)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, solver.best_objective_bound / (4 * n * UNITS), False
    plan = np.array([[solver.boolean_value(x[c, p]) for p in periods] for c in courses])
    return plan, solver.best_objective_bound / (4 * n * UNITS), status == cp_model.OPTIMAL


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("problem", help='a .ctt file, or "example" for the lessons the app starts with')
    parser.add_argument("--seconds", type=float, default=300)
    parser.add_argument("--stress-weight", type=float, default=1000, help="1000 is importance 10 in the app")
    args = parser.parse_args()
    inst = builder.build(builder.example()) if args.problem == "example" else load_ctt(args.problem)
    params = Parameters()
    scorer = Scorer(inst, WeekModel(build_network(params), inst.slots), args.stress_weight)
    ours = top_options(inst, scorer.model, generate(inst, scorer.model, 10, stress_weight=args.stress_weight),
                       stress_weight=args.stress_weight)
    start = min(ours, key=lambda o: scorer.cost(o.score))
    print(f"our search, 10 seconds: cost {scorer.cost(start.score):.2f}, stress "
          f"{100 * start.score.stress:.2f}, penalty {start.score.penalty:.0f}", flush=True)
    plan, limit, proven = prove(scorer, params, args.seconds, start.plan)
    if plan is None:
        print("No timetable found in this time.")
    else:
        option = make_option(scorer, "exact", plan)  # raises if our own checker finds a clash
        s = option.score
        print(f"best cost {scorer.cost(s):.2f}, stress {100 * s.stress:.2f}, penalty {s.penalty:.0f}, "
              f"{'search finished' if proven else 'stopped before it finished'}")
    print(f"PROVEN: no timetable has a cost below {limit:.2f}")
    print(f"simple limit of stress alone: {100 * stress_limit(inst, scorer.model)[0]:.2f}")


if __name__ == "__main__":
    main()
