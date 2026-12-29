"""Build sdist then wheel, install into a clean environment and run real consumers."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import venv
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from .artifacts import EPOCH, build
else:
    from artifacts import EPOCH, build


def run(directory, *args, quiet=False, timeout=600):
    env = dict(
        os.environ,
        PYTHONNOUSERSITE="1",
        PYTHONUTF8="1",
        PIP_DISABLE_PIP_VERSION_CHECK="1",
        SOURCE_DATE_EPOCH=str(EPOCH),
    )
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    result = subprocess.run(
        args,
        cwd=directory,
        env=env,
        capture_output=quiet,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if result.returncode:
        if quiet:
            print(result.stdout[-2500:], result.stderr[-2500:], file=sys.stderr)
        raise RuntimeError(f"{args[0]} failed with status {result.returncode}")
    return result.stdout


def build_one(source, kind, target):
    run(
        source,
        sys.executable,
        "-m",
        "build",
        "--no-isolation",
        kind,
        "--outdir",
        target,
        quiet=True,
    )


def check_offline(stage, py, unpacked):
    """Exercise the separate materials a disconnected recipient actually needs."""
    origin = stage / "packet only"
    origin.mkdir()
    name = "01-friday-holiday"
    shutil.copytree(unpacked / "examples" / name, origin / name)
    module = (py, "-I", "-m", "plant_calendars")
    result = run(origin, *module, name, "--save", "offline-friday.json", quiet=True)
    expected = json.loads((unpacked / "expected" / f"{name}.json").read_bytes())
    if json.loads(result) != expected:
        raise RuntimeError("Offline installation disagrees with Friday")

    recipient = stage / "replay only"
    recipient.mkdir()
    shutil.copyfile(origin / "offline-friday.json", recipient / "offline-friday.json")
    replay = run(recipient, *module, "--replay", "offline-friday.json", "--explain", quiet=True)
    if result != replay:
        raise RuntimeError("A record alone could not reproduce the first packet")

    shutil.copytree(unpacked / "demo", recipient / "demo")
    shutil.copyfile(recipient / "demo" / "lake-0.1.0.json", recipient / "lake-0-handoff.json")
    run(
        recipient,
        py,
        "-c",
        "from demo.scenario import reopen; from plant_calendars.cli import read_json; "
        "from pathlib import Path; decision = reopen(read_json(Path('lake-0-handoff.json'))); "
        "timer = decision['timer']; "
        "assert (timer['staffed_seconds'],timer['machine_seconds']) == (5400,4500); "
        "assert decision['purchasing']['short'] == 2 and decision['confirmed_line_ready'] is None",
    )
    print("Offline packet, standalone record and caller handoff verified.", flush=True)


def check(stage, output, *, repeat=False, wheels=None):
    wheel, source, unpacked = build(stage / "first", build_one)
    if repeat:
        again, second, _ = build(stage / "second", build_one)
        for a, b in ((wheel, again), (source, second)):
            if a.read_bytes() != b.read_bytes():
                raise RuntimeError(f"Second build differs for {a.name}")
        print("Two independent builds matched byte for byte.", flush=True)
    consumer = stage / "first caller"
    consumer.mkdir()
    prefix = stage / "clean install"
    venv.EnvBuilder(with_pip=True).create(prefix)
    scripts = prefix / ("Scripts" if os.name == "nt" else "bin")
    py = scripts / ("python.exe" if os.name == "nt" else "python")
    cli = scripts / ("plant-calendars.exe" if os.name == "nt" else "plant-calendars")
    offline = ["--no-index", "--find-links", str(wheels.resolve())] if wheels else []
    run(
        consumer,
        py,
        "-I",
        "-m",
        "pip",
        "install",
        "--no-cache-dir",
        *offline,
        wheel,
        "tzdata==2026.6",
    )
    run(consumer, py, "-I", "-m", "pip", "check")
    run(
        consumer,
        py,
        "-I",
        "-c",
        "from pathlib import Path; import plant_calendars as p, sys, tzdata; "
        "assert Path(p.__file__).is_relative_to(sys.prefix); "
        "print(sys.platform, sys.version.split()[0], p.__version__, tzdata.IANA_VERSION)",
    )
    check_offline(stage, py, unpacked)
    # There is no plant_calendars source tree in this working directory.
    for name in ["examples", "expected", "tests", "demo", "docs", "tools", "report"]:
        shutil.copytree(
            unpacked / name, consumer / name, ignore=shutil.ignore_patterns("__pycache__")
        )
    for path in unpacked.iterdir():
        if path.is_file() and path.name not in {"PKG-INFO", "setup.cfg"}:
            shutil.copyfile(path, consumer / path.name)
    run(consumer, py, "-m", "unittest", "discover", "-q")
    count = len(list((consumer / "expected").glob("*.json")))
    run(consumer, py, "-u", "verify.py", "--run", cli, timeout=60 + 32 * count)
    run(consumer, py, "-m", "demo")
    result = run(consumer, cli, "examples/01-friday-holiday", "--save", "record.json", quiet=True)
    replay = run(consumer, py, "-I", "-m", "plant_calendars", "--replay", "record.json", quiet=True)
    if result != replay or json.loads(replay)["staffed_minutes"] != 90:
        raise RuntimeError("CLI restart did not reproduce the first packet")
    for path in (wheel, source):
        print(path.name, sha256(path.read_bytes()).hexdigest())
        if output is not None:
            output.mkdir(exist_ok=True, parents=True)
            destination = output / path.name
            if destination.is_symlink() or destination.exists():
                if destination.is_symlink() or destination.read_bytes() != path.read_bytes():
                    raise RuntimeError(f"Choose a fresh output directory for {destination.name}")
            else:
                with destination.open("xb") as dest:
                    dest.write(path.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="retain verified local artifacts")
    parser.add_argument("--repeat", action="store_true", help="compare two fresh builds")
    parser.add_argument("--wheels", type=Path, help="install offline from this wheel directory")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="plant check ") as tmp:
        check(Path(tmp).resolve(), args.out, repeat=args.repeat, wheels=args.wheels)
