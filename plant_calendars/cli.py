"""JSON directory adapter. Only structural failures are process failures."""

import argparse
import json
import sys
from pathlib import Path

from .archive import _compare_decision, _record, preview, save_record, verify_record
from .packet import decide
from .review import changes, explain


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _invalid(token):
    raise ValueError(f"Invalid JSON number: {token}")


def read_json(path: Path) -> dict:
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Expected a regular file: {path}")
    return json.loads(
        path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique, parse_constant=_invalid
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", help="directory containing input.json")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--save", type=Path, metavar="FILE", help="archive the decision outside the input"
    )
    modes.add_argument(
        "--replay", type=Path, metavar="FILE", help="verify and recompute an archive"
    )
    modes.add_argument(
        "--compare", type=Path, metavar="FILE", help="compare the packet with an archive"
    )
    modes.add_argument(
        "--preview",
        type=Path,
        metavar="POLICY",
        help="review one proposed calendar against saved decisions",
    )
    parser.add_argument(
        "--change",
        type=Path,
        metavar="EDIT",
        help="with --preview, apply the edit to a matching base policy and compare both ledgers",
    )
    parser.add_argument(
        "--record",
        type=Path,
        action="append",
        default=[],
        metavar="FILE",
        help="saved decision for --preview (repeatable)",
    )
    parser.add_argument(
        "--explain", action="store_true", help="write an interval explanation to stderr"
    )
    args = parser.parse_args(argv)
    if (args.directory is None) != bool(args.replay or args.preview):
        parser.error("give a packet directory, --replay FILE or --preview POLICY")
    if bool(args.preview) != bool(args.record):
        parser.error("use --preview POLICY with one or more --record FILE options")
    if args.change and not args.preview:
        parser.error("use --change EDIT with --preview BASE and saved records")
    try:
        if args.preview:
            edit = read_json(args.change) if args.change else None
            if args.change and not isinstance(edit, dict):
                raise ValueError("Expected a JSON object for --change")
            result = preview(
                (read_json(path) for path in args.record), read_json(args.preview), change=edit
            )
            if args.explain:
                print(
                    f"{result['plant']}  |  {result['outcomes_changed']} changed outcomes "
                    f"from {result['reviewed']} records  |  "
                    f"{result['availability_changes']} changed staffing windows",
                    file=sys.stderr,
                )
                for diff in result["decisions"]:
                    print(changes(diff), file=sys.stderr)
            print(json.dumps(result, ensure_ascii=True, allow_nan=False))
            return 0
        if args.replay:
            decision = verify_record(read_json(args.replay))
        else:
            packet = read_json(args.directory / "input.json")
            decision = decide(packet)
        result = decision.result
        if args.save:
            if args.save.resolve().is_relative_to(args.directory.resolve()):
                raise ValueError("Save the decision outside its input directory")
            save_record(args.save, _record(decision))
        if args.compare:
            result = _compare_decision(read_json(args.compare), decision)
            if args.explain:
                print(changes(result), file=sys.stderr)
        if args.explain:
            print(explain(decision), file=sys.stderr)
        print(json.dumps(result, ensure_ascii=True, allow_nan=False))
        return 0
    except (OSError, ValueError, OverflowError) as exc:
        print(f"plant-calendars: {exc}", file=sys.stderr)
        return 2
