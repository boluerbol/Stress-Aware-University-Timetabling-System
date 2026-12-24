"""Command line: python -m timetabler data/itc2007/comp01.ctt"""

import argparse
import sys
from pathlib import Path

from .instance import load_ctt
from .ranking import SOLVERS, generate, top_options
from .report import write_report
from .stress import DayClock, build_network, default_clock, learn_from_survey, stress_table


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="timetabler", description="Find the three least stressful clash-free timetables."
    )
    parser.add_argument("problem", type=Path, help="timetabling problem in .ctt format")
    parser.add_argument("--seconds", type=float, default=60, help="search time (default 60)")
    parser.add_argument("--solver", choices=[*SOLVERS, "both"], default="both")
    parser.add_argument("--survey", type=Path, help="CSV of student answers to train on")
    parser.add_argument("--day-start", type=float, help="hour of the first slot, e.g. 8.5")
    parser.add_argument("--slot-hours", type=float, help="length of one slot in hours")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()

    try:
        inst = load_ctt(args.problem)
        net = build_network()
        if args.survey:
            print(f"Trained on {learn_from_survey(net, args.survey)} survey answers")
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    usual = default_clock(inst.slots)
    clock = DayClock(
        usual.first_start if args.day_start is None else args.day_start,
        args.slot_hours or usual.slot_hours,
    )
    table = stress_table(net, inst.slots, clock)
    solvers = tuple(SOLVERS) if args.solver == "both" else (args.solver,)
    print(f"{inst.name}: {len(inst.courses)} courses, searching for {args.seconds:g} s")
    options = top_options(inst, table, generate(inst, table, args.seconds, args.seed, solvers))
    if not options:
        print("No clash-free timetable found. Try a larger --seconds.", file=sys.stderr)
        return 2

    for i, o in enumerate(options, 1):
        print(
            f"Option {i}: stress {o.stress * 100:.1f}/100, "
            f"ITC penalty {sum(o.penalties.values())}, {o.timetable.solver}"
        )
    args.output.mkdir(parents=True, exist_ok=True)
    page = args.output / f"{args.problem.stem}.html"
    write_report(page, options, table, clock)
    print(f"Open {page.resolve()} to compare them and choose one")
    return 0


if __name__ == "__main__":
    sys.exit(main())
