"""Review a policy edit against named minute windows without changing any files."""

import argparse
import json
from pathlib import Path
import sys
from textwrap import wrap

from plant_calendars import capture, preview
from plant_calendars.cli import read_json


def _require_answer(name, answer):
    if answer["status"] != "ok":
        raise ValueError(f"{name} has no comparable window ({answer['code']})")


def review(calendar, plan, change):
    """Run a fresh paired comparison. Protect operational results and staffed UTC slots."""
    if not isinstance(plan, dict) or set(plan) - {"windows", "protect"}:
        raise ValueError("Expected windows and an optional protect list")
    windows, protected = plan.get("windows"), plan.get("protect", [])
    if not isinstance(windows, dict) or not windows:
        raise ValueError("Give at least one named window")
    if (
        not isinstance(protected, list)
        or any(not isinstance(key, str) or key not in windows for key in protected)
        or len(protected) != len(set(protected))
    ):
        raise ValueError("Use distinct window names in protect")
    if not isinstance(change, dict):
        raise ValueError("Expected a change object")

    # Keep distinct resource scopes and observation cutoffs separate. Only
    # identical requests in this one run can share a decision.
    records = []
    groups = {}
    for name, request in windows.items():
        if not isinstance(name, str) or not name.strip() or not name.isprintable():
            raise ValueError("Windows need printable names")
        if (
            not isinstance(request, dict)
            or "calendar" in request
            or request.get("operation", "window") != "window"
        ):
            raise ValueError(f"{name} must be a minute window without its own calendar")
        key = json.dumps(request, sort_keys=True, allow_nan=False)
        if key in groups:
            groups[key].append(name)
            continue
        groups[key] = [name]
        try:
            record = capture({"calendar": calendar, **request})
        except ValueError as exc:
            raise ValueError(f"Cannot measure {name}: {exc}") from exc
        _require_answer(name, record["result"])
        records.append(record)

    report = preview(records, calendar, change=change)
    failures = []
    for names, diff in zip(groups.values(), report["decisions"], strict=True):
        _require_answer(names[0], diff["after"])
        affected = bool(set(diff["changed_fields"]) - {"version"} or diff["availability_changed"])
        guards = [n for n in names if n in protected]
        diff.update(names=names, protected=guards, timing_changed=affected)
        if affected:
            failures.extend(guards)
    return {**report, "protected_changes": failures}


def _pair(before, after):
    return str(after) if before == after else f"{before} -> {after}"


def _wait(trace):
    seconds = sum(item["seconds"] for item in trace["receiving_wait"])
    minutes, remainder = divmod(seconds, 60)
    if remainder:
        raise ValueError("Expected a whole-minute wait")
    return minutes


def summary(report):
    """Keep quantities, the actual dock reading and after-edit ownership together."""
    lines = []
    for item in report["decisions"]:
        before, after = item["before"], item["after"]
        names, guards = item["names"], item["protected"]
        flags = []
        if guards:
            flags.append("protected" if names == guards else "protected " + ", ".join(guards))
        flags.append("changed" if item["timing_changed"] else "unchanged")
        if item["availability_changed"]:
            flags.append("slots changed")
        work = _pair(before["staffed_minutes"], after["staffed_minutes"])
        wait = _pair(_wait(item["before_trace"]), _wait(item["after_trace"]))
        receipt = _pair(before["first_usable"], after["first_usable"])
        owners = "  ".join(f"{day}={n}" for day, n in after["by_start_date"]) or "none"
        lines.append(f"{' + '.join(names)} [{', '.join(flags)}]")
        lines.append(f"  staffed {work} min | wait {wait} min")
        if not item["timing_changed"] and guards:
            continue
        lines.append(f"  receipt {receipt}")
        lines.append(f"  owners (min) {owners}")
        if item["availability_changed"] and before["staffed_minutes"] == after["staffed_minutes"]:
            for side in ("before", "after"):
                for row in item[side + "_trace"]["staffing"]:
                    if not row["exclusions"]:
                        lines.append(f"  {side} {row['start']} -> {row['end']}")
    return "\n".join(
        part for line in lines for part in wrap(line, width=80, subsequent_indent="    ")
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("calendar", type=Path, help="base policy JSON")
    parser.add_argument("plan", type=Path, help="named windows and protected neighbors")
    parser.add_argument("change", type=Path, help="proposed amendment JSON")
    parser.add_argument("--json", action="store_true", help="include both full interval traces")
    args = parser.parse_args(argv)
    try:
        report = review(read_json(args.calendar), read_json(args.plan), read_json(args.change))
        print(json.dumps(report, indent=2) if args.json else summary(report))
    except (ValueError, OSError, OverflowError) as exc:
        print(f"impact: {exc}", file=sys.stderr)
        return 2
    return int(bool(report["protected_changes"]))


if __name__ == "__main__":
    raise SystemExit(main())
