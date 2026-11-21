"""Validate a ratifyr stacks checkout: stacks.json against the files beside it.

Run from the repository root:  python3 scripts/validate.py [ROOT]
Self-check (builds broken copies and asserts each is refused):  python3 scripts/validate.py --self-test
Stdlib only. Exit 0 = valid; exit 1 = every problem printed, one per line.

The ratifyr agent runs the same checks at startup (templates_check.py) and refuses to start on a
broken checkout; this script lets a fork find the problem in its own CI first.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

SCHEMA_VERSIONS = {1}
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
# The AGENTS.md paragraph each convention ecosystem appends; the ecosystems themselves are defined by
# the agent (preflight_nodes._applicable_ecosystems), so this list changes only with the agent.
GUIDANCE_KEYS = ("dotnet", "node", "python", "design")
# Files the agent writes into a target repo and upgrades by version stamp: each must keep both lines.
STAMPED_FILES = ("dotnet/Directory.Build.props", "python/ruff.toml", "python/mypy.ini")
SENTINEL = "DO NOT MODIFY THIS FILE DURING FEATURE WORK"
STAMP_RE = re.compile(r"aidw-template-version:\s*\d+")
# Files the agent reads by fixed path today (template_loader / graph.py prompt injection).
REQUIRED_FILES = ("agents-md/AGENTS.md", "agents-md/design-guidance.md", "github/copilot-instructions.md",
                  "playwright/playwright.config.ts")


def problems(root: Path) -> list[str]:
    found: list[str] = []
    try:
        manifest = json.loads((root / "stacks.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ["stacks.json is missing"]
    except json.JSONDecodeError as exc:
        return [f"stacks.json is not valid JSON: {exc}"]
    if not isinstance(manifest, dict):
        return ["stacks.json must be an object"]
    if manifest.get("schema_version") not in SCHEMA_VERSIONS:
        found.append(f"stacks.json schema_version {manifest.get('schema_version')!r} is not one of {sorted(SCHEMA_VERSIONS)}")
    stacks = manifest.get("stacks")
    if not isinstance(stacks, list) or not stacks:
        return found + ["stacks.json needs a non-empty \"stacks\" list"]
    seen: set[str] = set()
    for i, entry in enumerate(stacks):
        where = f"stacks[{i}]"
        if not isinstance(entry, dict):
            found.append(f"{where} must be an object")
            continue
        sid, file, ui = entry.get("id"), entry.get("file"), entry.get("ui")
        if not isinstance(sid, str) or not ID_RE.fullmatch(sid):
            found.append(f"{where}: id {sid!r} must match {ID_RE.pattern}")
        elif sid in seen:
            found.append(f"{where}: duplicate id {sid!r}")
        else:
            seen.add(sid)
        if not isinstance(ui, bool):
            found.append(f"{where}: ui must be true or false")
        if not isinstance(file, str) or not file.startswith("tech_stacks/") or ".." in Path(file).parts:
            found.append(f"{where}: file {file!r} must be a path under tech_stacks/")
            continue
        path = root / file
        if not path.is_file():
            found.append(f"{where}: file {file} does not exist")
        elif not any(line.startswith("# ") for line in path.read_text(encoding="utf-8").splitlines()[:5]):
            found.append(f"{where}: {file} needs a '# ' title heading near the top (the picker shows it)")
    for key in GUIDANCE_KEYS:
        if not (root / key / "guidance.md").is_file():
            found.append(f"{key}/guidance.md is missing (the agent appends it to AGENTS.md)")
    for rel in REQUIRED_FILES:
        if not (root / rel).is_file():
            found.append(f"{rel} is missing")
    for rel in STAMPED_FILES:
        path = root / rel
        if not path.is_file():
            found.append(f"{rel} is missing")
            continue
        text = path.read_text(encoding="utf-8")
        if SENTINEL not in text or not STAMP_RE.search(text):
            found.append(f"{rel} must keep the '{SENTINEL}' line and an 'aidw-template-version: N' stamp")
    return found


def _self_test(root: Path) -> None:
    assert problems(root) == [], problems(root)
    cases = {
        "missing file": lambda r: (r / "tech_stacks" / "nextjs-flask.md").unlink(),
        "duplicate id": lambda r: (r / "stacks.json").write_text(
            (r / "stacks.json").read_text(encoding="utf-8").replace('"blazor-dotnet"', '"angular-dotnet"', 1), encoding="utf-8"),
        "bad schema_version": lambda r: (r / "stacks.json").write_text(
            (r / "stacks.json").read_text(encoding="utf-8").replace('"schema_version": 1', '"schema_version": 9'), encoding="utf-8"),
        "missing guidance": lambda r: (r / "node" / "guidance.md").unlink(),
        "stamp removed": lambda r: (r / "python" / "ruff.toml").write_text("line-length = 100\n", encoding="utf-8"),
    }
    expect = {"missing file": "does not exist", "duplicate id": "duplicate id", "bad schema_version": "schema_version",
              "missing guidance": "node/guidance.md", "stamp removed": "python/ruff.toml"}
    for name, breaker in cases.items():
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "stacks"
            shutil.copytree(root, copy, ignore=shutil.ignore_patterns(".git"))
            breaker(copy)
            found = problems(copy)
            assert any(expect[name] in p for p in found), (name, found)
            print(f"self-test: {name} -> refused: {found[0]}")
    print("self-test: ok")


if __name__ == "__main__":
    args = sys.argv[1:]
    here = Path(__file__).resolve().parents[1]
    if args[:1] == ["--self-test"]:
        _self_test(here)
        sys.exit(0)
    root = Path(args[0]) if args else here
    issues = problems(root)
    for issue in issues:
        print(issue)
    print("valid" if not issues else f"{len(issues)} problem(s)")
    sys.exit(1 if issues else 0)
