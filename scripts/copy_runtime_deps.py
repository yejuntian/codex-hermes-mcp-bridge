#!/usr/bin/env python3
"""Copy an installed distribution closure into an isolated venv.

This is an offline fallback for machines where Hermes already has the MCP SDK
but the configured package index cannot provide it. Files are copied as a
snapshot; the resulting bridge venv does not import from the Hermes venv.
"""

from __future__ import annotations

import shutil
import sys
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from packaging.requirements import Requirement


def copy_distribution(name: str, target: Path, seen: set[str]) -> None:
    normalized = name.lower().replace("_", "-")
    if normalized in seen:
        return
    seen.add(normalized)
    try:
        dist = distribution(name)
    except PackageNotFoundError as exc:
        raise RuntimeError(f"offline dependency is not installed in Hermes runtime: {name}") from exc

    for requirement_text in dist.requires or []:
        requirement = Requirement(requirement_text)
        if requirement.marker and not requirement.marker.evaluate({"extra": ""}):
            continue
        copy_distribution(requirement.name, target, seen)

    for relative in dist.files or []:
        source = Path(dist.locate_file(relative)).resolve()
        try:
            relative_to_root = source.relative_to(Path(dist.locate_file("")).resolve())
        except ValueError:
            continue
        destination = target / relative_to_root
        if source.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
        elif source.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)

    print(f"copied {dist.metadata['Name']}=={dist.version}")


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: copy_runtime_deps.py TARGET_SITE_PACKAGES", file=sys.stderr)
        return 2
    target = Path(sys.argv[1]).resolve()
    target.mkdir(parents=True, exist_ok=True)
    copy_distribution("mcp", target, set())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
