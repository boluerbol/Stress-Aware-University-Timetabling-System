"""Checks one link of the stress network, Overload -> Stress, on real students.

    python -m experiments.check_studentlife path/to/dataset_rds

The network assumes that an overloaded week feels like the week of a poor
sleeper. The StudentLife study asked its students about sleep quality (PSQI) and
stress (Perceived Stress Scale) at the start and end of a term. That lets us
test the numbers for good and poor sleepers. It says nothing about timetables.

Data: https://zenodo.org/records/3529253 (CC BY 4.0), a conversion of Wang et
al. 2014, StudentLife. Needs `pip install pyreadr`.
"""

import argparse
from pathlib import Path

import numpy as np
import pyreadr

from timetabler.bayes import BayesianNetwork, Node
from timetabler.stress import OVERLOAD, STRESS, build_network

ANSWERS = {"Never": 0, "Almost never": 1, "Sometime": 2, "Fairly often": 3, "Very often": 4}
REVERSED = ("Q4", "Q5", "Q7", "Q8")  # positively worded questions of the scale
SLEEP_QUALITY = {"Very good": "no", "Fairly good": "no", "Fairly bad": "yes", "Very bad": "yes"}


def load(folder: Path) -> list[dict]:
    """One row per completed pair of questionnaires."""
    scale = pyreadr.read_r(str(folder / "survey" / "PerceivedStressScale.Rds"))[None]
    sleep = pyreadr.read_r(str(folder / "survey" / "psqi.Rds"))[None]
    quality = {(str(r.uid), str(r.type)): SLEEP_QUALITY.get(str(r.Q19)) for r in sleep.itertuples()}
    rows = []
    for record in scale.to_dict("records"):
        points = {f"Q{i}": ANSWERS.get(str(record[f"Q{i}"])) for i in range(1, 11)}
        overload = quality.get((str(record["uid"]), str(record["type"])))
        if None in points.values() or overload is None:
            continue
        total = sum(4 - v if q in REVERSED else v for q, v in points.items())
        rows.append(
            {
                "student": str(record["uid"]),
                "when": str(record["type"]),
                "total": total,
                "Overload": overload,
                "Stress": "low" if total <= 13 else "moderate" if total <= 26 else "high",
            }
        )
    return rows


def two_nodes(table: np.ndarray) -> BayesianNetwork:
    return BayesianNetwork(
        [
            Node("Overload", OVERLOAD, [], np.array([0.5, 0.5])),
            Node("Stress", STRESS, ["Overload"], table),
        ]
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    rows = load(parser.parse_args().folder)
    students = sorted({r["student"] for r in rows})
    print(f"{len(rows)} questionnaires from {len(students)} students\n")

    rng = np.random.default_rng(0)
    for when in ("pre", "post"):
        poor, good = (
            np.array([r["total"] for r in rows if r["when"] == when and r["Overload"] == o])
            for o in ("yes", "no")
        )
        resampled = [
            rng.choice(poor, len(poor)).mean() - rng.choice(good, len(good)).mean()
            for _ in range(5000)
        ]
        low, high = np.percentile(resampled, [2.5, 97.5])
        print(f"{when:4} poor sleepers {poor.mean():.1f} (n={len(poor)}), good {good.mean():.1f} "
              f"(n={len(good)}), difference {poor.mean() - good.mean():.1f}, 95% {low:.1f} to {high:.1f}")
    print("Published study used in the network: 24.4 and 17.6, difference 6.8\n")

    # Hold out one student at a time, learn from the others, predict this one.
    published = two_nodes(build_network().nodes["Stress"].table)
    losses = {"published numbers": [], "learned by counting": [], "ignoring sleep": []}
    for student in students:
        train = [{k: r[k] for k in ("Overload", "Stress")} for r in rows if r["student"] != student]
        learned = two_nodes(np.full((2, 3), 1 / 3))
        learned.learn(train, ["Stress"])
        overall = {s: (sum(r["Stress"] == s for r in train) + 1) / (len(train) + 3) for s in STRESS}
        for r in (r for r in rows if r["student"] == student):
            evidence = {"Overload": r["Overload"]}
            losses["published numbers"].append(-np.log(published.query("Stress", evidence)[r["Stress"]]))
            losses["learned by counting"].append(-np.log(learned.query("Stress", evidence)[r["Stress"]]))
            losses["ignoring sleep"].append(-np.log(overall[r["Stress"]]))
    print("Average surprise (log loss) on students left out, lower is better")
    for name, values in losses.items():
        print(f"  {name:20} {np.mean(values):.3f}")
    print(f"  {'pure guessing':20} {np.log(3):.3f}")

    full = two_nodes(np.full((2, 3), 1 / 3))
    full.learn([{k: r[k] for k in ("Overload", "Stress")} for r in rows], ["Stress"])
    print("\nP(low, moderate, high)   published           learned")
    for i, label in enumerate(("good sleepers", "poor sleepers")):
        a, b = published.nodes["Stress"].table[i], full.nodes["Stress"].table[i]
        print(f"  {label:20} {a.round(2)}  {b.round(2)}")


if __name__ == "__main__":
    main()
