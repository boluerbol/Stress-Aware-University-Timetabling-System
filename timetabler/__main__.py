"""Command line: python -m timetabler data/itc2007/comp01.ctt"""

import argparse
import sys
from pathlib import Path

from .instance import load_ctt
from .ranking import STRESS_WEIGHT, generate, top_options
from .report import write_report
from .stress import WeekModel, build_network


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="timetabler", description="Find the three least stressful clash-free timetables."
    )
    parser.add_argument("problem", type=Path, help="timetabling problem in .ctt format")
    parser.add_argument("--seconds", type=float, default=60, help="search time (default 60)")
    parser.add_argument("--approach", choices=["A", "B", "AB"], default="AB")
    parser.add_argument(
        "--stress-weight",
        type=float,
        default=STRESS_WEIGHT,
        help="how much low stress counts against the ITC penalty (default 500)",
    )
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()

    try:
        inst = load_ctt(args.problem)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    model = WeekModel(build_network(), inst.slots, inst.periods_per_lecture)
    print(f"{inst.name}: {len(inst.courses)} courses, searching for {args.seconds:g} s")
    candidates = generate(
        inst, model, args.seconds, args.seed, args.approach, args.stress_weight
    )
    options = top_options(inst, model, candidates, stress_weight=args.stress_weight)
    if not options:
        print("No clash-free timetable found. Try a larger --seconds.", file=sys.stderr)
        return 2

    for i, o in enumerate(options, 1):
        print(
            f"Option {i}: stress {o.score.stress * 100:.1f} "
            f"(average group {o.score.mean_stress * 100:.1f}, worst-off {o.score.worst_stress * 100:.1f}), "
            f"ITC penalty {sum(o.penalties.values())}, approach {o.timetable.approach}"
        )
    args.output.mkdir(parents=True, exist_ok=True)
    page = args.output / f"{args.problem.stem}.html"
    write_report(page, options)
    print(f"Open {page.resolve()} to compare them and choose one")
    return 0


if __name__ == "__main__":
    sys.exit(main())
