"""Exercise real IANA data drift, edited schedules and both offline decision consumers."""

import argparse
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from demo import scenario
from plant_calendars import PolicyError, ZoneRules, capture, compare, replay

ROOT = Path(__file__).resolve().parents[1]
OLD = "06a47e5700f3081aab02b2e513160914ff0694bce9947d6b76ebd6bf57cfc5d1"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def require(condition, description):
    if not condition:
        raise RuntimeError(description)


def check(wheel):
    require(
        sha256(wheel.read_bytes()).hexdigest() == OLD, "Expected the pinned tzdata 2025.3 wheel"
    )
    require(ZoneRules.installed("UTC").release == "2026f", "Install requirements-dev.txt first")
    originals = []
    records = []
    current_answers_changed = 0
    with ZipFile(wheel) as provider:

        def archived_rules(zone):
            return ZoneRules(zone, "2025c", provider.read("tzdata/zoneinfo/" + zone))

        for path in sorted((ROOT / "examples").glob("*/input.json")):
            packet = json.loads(path.read_bytes())
            name = path.parent.name
            wanted = json.loads((ROOT / "expected" / (name + ".json")).read_bytes())
            zones = {packet[key]["zone"] for key in ("calendar", "destination") if key in packet}
            saved = capture(packet, zones={k: archived_rules(k) for k in zones})
            require(canonical(saved["result"]) == canonical(wanted), f"Initial answer for {name}")
            originals.append((name, canonical(saved), wanted))
            # Amend the original policy after capture, including a real date closure.
            day = packet["start"][:10]
            policy = packet["calendar"]
            dates = set(policy.get("closed_dates", []))
            policy["closed_dates"] = sorted(dates ^ {day})
            if name == "44-earlier-receipt":
                # Closing the first shift brings a missing wall time into range.
                # Check the rejection, then supply the planner's corrected shift.
                try:
                    compare(saved, packet)
                except PolicyError as exc:
                    require("nonexistent_time" in str(exc), "Unexpected revised schedule error")
                else:
                    raise RuntimeError("The invalid spring boundary was silently accepted")
                policy["weekly"]["sun"][1][0] = "03:30"
            diff = compare(saved, packet)
            require(diff["policy_changed"] and diff["zone_rules_changed"], f"No change in {name}")
            current_answers_changed += bool(diff["changed_fields"])
            require(canonical(saved) == originals[-1][1], f"Record overwritten for {name}")

        island = json.loads((ROOT / "demo/havana/input.json").read_bytes())
        old = archived_rules("America/Havana")
        current = ZoneRules.installed(old.zone)
        saved = capture(island, zones={old.zone: old})
        diff = compare(saved, island)
        require(
            not diff["policy_changed"] and old.digest != current.digest,
            "Havana comparison must isolate a real zone change",
        )
        for key in ("elapsed_minutes", "staffed_minutes"):
            require(
                (diff["before"][key], diff["after"][key]) == (240, 180), f"Unexpected Havana {key}"
            )
        originals.append(("Havana", canonical(saved), deepcopy(diff["before"])))

        for plant in ("lake", "river"):
            data = scenario.load(plant)
            old = archived_rules(data["calendar"]["zone"])
            record = scenario.freeze(data, zone_rules=old)
            records.append((plant, canonical(record), deepcopy(record["decision"])))
            data["calendar"]["closed_dates"] = [data["start"][:10]]
            require(
                scenario.review(data)["timer"] != record["decision"]["timer"],
                f"Amendment did not affect {plant}",
            )

    # No file or old zone provider is open. Replay checks the full decision and trace.
    require(len(originals) >= 27, "Missing calendar examples")
    for name, raw, expected in originals:
        require(
            canonical(replay(json.loads(raw))) == canonical(expected), f"Replay failed for {name}"
        )
    for plant, raw, expected in records:
        require(
            canonical(scenario.reopen(json.loads(raw))) == canonical(expected), f"Reopen {plant}"
        )
    print(
        f"2025c -> 2026f and edited closures: {current_answers_changed}/{len(originals) - 1} "
        "current packet results changed."
    )
    print("Havana, same calendar: 240 -> 180 staffed minutes. Frozen replay: 240.")
    print(
        f"Verified {len(originals)}/{len(originals)} calendar decisions with full traces "
        f"and {len(records)}/{len(records)} consumer handoffs."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path, help="local tzdata-2025.3-py2.py3-none-any.whl")
    check(parser.parse_args().wheel)
