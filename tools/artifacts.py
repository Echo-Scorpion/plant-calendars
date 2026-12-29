"""Make a clean source distribution and check a wheel built from that exact archive."""

import base64
import csv
import gzip
import re
import tarfile
from email.parser import BytesParser
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
# 2026-01-01 UTC. Metadata describes a reproducible build, not a release date.
EPOCH = 1767225600

LICENSE_FILES = {"LICENSE", "NOTICE", "LICENSE.tzdata", "THIRD_PARTY.md"}
EGG = {
    "plant_calendars.egg-info/" + name
    for name in (
        "PKG-INFO",
        "SOURCES.txt",
        "dependency_links.txt",
        "entry_points.txt",
        "requires.txt",
        "top_level.txt",
    )
}


def stage_sources(target: Path) -> set[str]:
    """Use the same literal file list as setuptools, even outside a Git checkout."""
    sources = set()
    lines = (ROOT / "MANIFEST.in").read_text(encoding="utf8").splitlines()
    for line in lines:
        if not line or line.startswith("#") or line == "global-exclude *":
            continue
        command, *paths = line.split()
        if command != "include" or not paths:
            raise RuntimeError(f"Expected an explicit include: {line}")
        for path in paths:
            if path in EGG:
                continue  # Created by the build backend.
            if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(/[A-Za-z0-9_][A-Za-z0-9_.-]*)*", path):
                raise RuntimeError(f"Expected a literal project path: {path}")
            src = ROOT / path
            if path in sources or not src.is_file() or src.resolve() != src:
                raise RuntimeError(f"Unexpected or missing source path {path}")
            dest = target / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(src.read_bytes().replace(b"\r\n", b"\n"))
            sources.add(path)
    return sources


def audit_metadata(raw: bytes) -> None:
    metadata = BytesParser().parsebytes(raw)
    if metadata["License-Expression"] != "Apache-2.0":
        raise RuntimeError("Expected Apache-2.0 metadata")
    if set(metadata.get_all("License-File", [])) != LICENSE_FILES:
        raise RuntimeError("Missing or unexpected license files in package metadata")


def clean_sdist(raw: Path, final: Path, source: Path, expected: set[str]) -> None:
    """Reject unexpected entries. Normalize only filesystem and compression metadata."""
    name = raw.name.removesuffix(".tar.gz")
    payload = {}
    with tarfile.open(raw, "r:gz") as package:
        for entry in package:
            parts = PurePosixPath(entry.name).parts
            if (
                not parts
                or parts[0] != name
                or ".." in parts
                or "\\" in entry.name
                or not (entry.isdir() or entry.isfile())
            ):
                raise RuntimeError(f"Invalid sdist member {entry.name}")
            if entry.isdir():
                continue
            relative = "/".join(parts[1:])
            if relative in payload:
                raise RuntimeError(f"Duplicate sdist member {entry.name}")
            content = package.extractfile(entry).read()
            if relative in expected and content != (source / relative).read_bytes():
                raise RuntimeError(f"Build changed {relative}")
            payload[relative] = content
    difference = set(payload) ^ (expected | EGG | {"PKG-INFO", "setup.cfg"})
    if difference:
        raise RuntimeError(f"Unexpected or missing sdist entries {sorted(difference)}")

    audit_metadata(payload["PKG-INFO"])
    with (
        final.open("xb") as dest,
        gzip.GzipFile(filename="", mode="wb", fileobj=dest, mtime=EPOCH) as gz,
        tarfile.open(fileobj=gz, mode="w") as output,
    ):
        for rel, data in sorted(payload.items()):
            info = tarfile.TarInfo(f"{name}/{rel}")
            info.size, info.mtime = len(data), EPOCH
            output.addfile(info, BytesIO(data))


def audit_wheel(wheel: Path, source: Path) -> None:
    """Verify module contents, recorded digests and the exact install surface."""
    dist = wheel.name.split("-py3-")[0] + ".dist-info/"
    metadata = {
        dist + name
        for name in (
            "METADATA",
            "WHEEL",
            "RECORD",
            "entry_points.txt",
            "top_level.txt",
        )
    }
    licenses = {dist + "licenses/" + name: name for name in LICENSE_FILES}
    modules = {p.relative_to(source).as_posix() for p in (source / "plant_calendars").glob("*.py")}
    with ZipFile(wheel) as package:
        names = package.namelist()
        if len(names) != len(set(names)) or set(names) != modules | metadata | licenses.keys():
            raise RuntimeError("Unexpected or missing files in wheel")
        audit_metadata(package.read(dist + "METADATA"))
        for path, name in licenses.items():
            if package.read(path) != (source / name).read_bytes():
                raise RuntimeError(f"License text changed in wheel: {name}")
        records = list(csv.reader(StringIO(package.read(dist + "RECORD").decode("utf8"))))
        if sorted(r[0] for r in records) != sorted(names):
            raise RuntimeError("Wheel RECORD does not cover the package exactly once")
        for path, digest, size in records:
            body = package.read(path)
            if path in modules and (source / path).read_bytes() != body:
                raise RuntimeError(f"Wheel module changed {path}")
            if path == dist + "RECORD":
                if digest or size:
                    raise RuntimeError("Wheel RECORD should omit its own hash and size")
                continue
            actual = base64.urlsafe_b64encode(sha256(body).digest()).decode("ascii").rstrip("=")
            if digest != "sha256=" + actual or size != str(len(body)):
                raise RuntimeError(f"Wheel RECORD mismatch for {path}")


def build(stage: Path, run) -> tuple[Path, Path, Path]:
    local, artifacts = stage / "source", stage / "artifacts"
    sources = stage_sources(local)
    artifacts.mkdir()
    run(local, "--sdist", stage / "raw")
    (raw,) = (stage / "raw").glob("*.tar.gz")
    sdist = artifacts / raw.name
    clean_sdist(raw, sdist, local, sources)
    unpacked = stage / "unpacked"
    with tarfile.open(sdist) as source:
        source.extractall(unpacked, filter="data")
    (clean,) = unpacked.iterdir()
    run(clean, "--wheel", artifacts)
    (wheel,) = artifacts.glob("*.whl")
    audit_wheel(wheel, local)
    return wheel, sdist, clean
