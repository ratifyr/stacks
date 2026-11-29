"""Validate a ratifyr stacks checkout: stacks.json against the files beside it.

Run from the repository root:  python3 scripts/validate.py [ROOT] [--baked BAKED.json]
Self-check (builds broken copies and asserts each is refused):  python3 scripts/validate.py --self-test

--baked: the toolchain's baked runtime set (ratifyr ships it as agent/src/sandbox/baked-runtimes.json,
`{"runtimes": {"node": ["26", "24"], ...}}`); with it, every stack's `runtimes` major must be baked.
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
REQUIRED_FILES = ("agents-md/AGENTS.md", "github/copilot-instructions.md", "playwright/playwright.config.ts",
                  "design/guidance.md")
# A stack's optional `runtimes`: the runtime majors it targets, each a runtime the sandbox can install
# (bootstrap.sh: .NET via global.json, Node via mise, Python via uv). Majors only, as strings.
RUNTIME_RE = {"dotnet": re.compile(r"[1-9][0-9]?"), "node": re.compile(r"[1-9][0-9]?"), "python": re.compile(r"3\.[0-9]{1,2}")}


def _runtime_problem(where: str, name: str, major: object, baked: dict[str, list[str]] | None) -> str | None:
    """The problem with one `runtimes` entry, or None when it is a well-formed (and, given the set, baked) major."""
    rx = RUNTIME_RE.get(name)
    if rx is None:
        return f"{where}: runtimes.{name} is not a runtime the sandbox installs (known: {', '.join(RUNTIME_RE)})"
    if not isinstance(major, str) or not rx.fullmatch(major):
        return f"{where}: runtimes.{name} {major!r} must be a major version string matching {rx.pattern}"
    if baked is not None and major not in baked.get(name, []):
        return f"{where}: runtimes.{name} {major} is not baked into the toolchain (baked: {', '.join(baked.get(name, [])) or 'none'})"
    return None


def _runtime_problems(where: str, runtimes: object, baked: dict[str, list[str]] | None) -> list[str]:
    """Shape of one entry's `runtimes`, and, given the baked set, that each named major is baked."""
    if not isinstance(runtimes, dict) or not runtimes:
        return [f'{where}: runtimes must be a non-empty object such as {{"node": "26"}}']
    return [p for name, major in runtimes.items() if (p := _runtime_problem(where, name, major, baked))]


def _load_manifest(root: Path) -> tuple[dict | None, list[str]]:
    """stacks.json parsed, or None with the reason it cannot be read as an object."""
    try:
        manifest = json.loads((root / "stacks.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, ["stacks.json is missing"]
    except json.JSONDecodeError as exc:
        return None, [f"stacks.json is not valid JSON: {exc}"]
    if not isinstance(manifest, dict):
        return None, ["stacks.json must be an object"]
    return manifest, []


def _id_problems(where: str, sid: object, seen: set[str]) -> list[str]:
    """An entry's id: well-formed and unique (recorded in `seen` when it is)."""
    if not isinstance(sid, str) or not ID_RE.fullmatch(sid):
        return [f"{where}: id {sid!r} must match {ID_RE.pattern}"]
    if sid in seen:
        return [f"{where}: duplicate id {sid!r}"]
    seen.add(sid)
    return []


def _stack_file_problems(where: str, file: object, root: Path) -> list[str]:
    """An entry's `file`: a path under tech_stacks/ that exists and has a '# ' title near the top."""
    if not isinstance(file, str) or not file.startswith("tech_stacks/") or ".." in Path(file).parts:
        return [f"{where}: file {file!r} must be a path under tech_stacks/"]
    path = root / file
    if not path.is_file():
        return [f"{where}: file {file} does not exist"]
    if not any(line.startswith("# ") for line in path.read_text(encoding="utf-8").splitlines()[:5]):
        return [f"{where}: {file} needs a '# ' title heading near the top (the picker shows it)"]
    return []


def _entry_problems(where: str, entry: object, root: Path, seen: set[str], baked: dict[str, list[str]] | None) -> list[str]:
    """Every problem with one `stacks[]` entry."""
    if not isinstance(entry, dict):
        return [f"{where} must be an object"]
    found = _id_problems(where, entry.get("id"), seen)
    if not isinstance(entry.get("ui"), bool):
        found.append(f"{where}: ui must be true or false")
    if "runtimes" in entry:
        found += _runtime_problems(where, entry["runtimes"], baked)
    return found + _stack_file_problems(where, entry.get("file"), root)


def _stamped_problem(root: Path, rel: str) -> str | None:
    """A stamped file that is missing or has lost its sentinel line or version stamp."""
    path = root / rel
    if not path.is_file():
        return f"{rel} is missing"
    text = path.read_text(encoding="utf-8")
    if SENTINEL not in text or not STAMP_RE.search(text):
        return f"{rel} must keep the '{SENTINEL}' line and an 'aidw-template-version: N' stamp"
    return None


def _tree_problems(root: Path) -> list[str]:
    """The fixed-path files the agent reads: guidance per ecosystem, required files, stamped files."""
    found = [f"{key}/guidance.md is missing (the agent appends it to AGENTS.md)"
             for key in GUIDANCE_KEYS if not (root / key / "guidance.md").is_file()]
    found += [f"{rel} is missing" for rel in REQUIRED_FILES if not (root / rel).is_file()]
    return found + [p for rel in STAMPED_FILES if (p := _stamped_problem(root, rel))]


def problems(root: Path, baked: dict[str, list[str]] | None = None) -> list[str]:
    """Every problem in a stacks checkout at `root`, one message each; empty when it is valid."""
    manifest, found = _load_manifest(root)
    if manifest is None:
        return found
    if manifest.get("schema_version") not in SCHEMA_VERSIONS:
        found.append(f"stacks.json schema_version {manifest.get('schema_version')!r} is not one of {sorted(SCHEMA_VERSIONS)}")
    stacks = manifest.get("stacks")
    if not isinstance(stacks, list) or not stacks:
        return found + ["stacks.json needs a non-empty \"stacks\" list"]
    seen: set[str] = set()
    for i, entry in enumerate(stacks):
        found += _entry_problems(f"stacks[{i}]", entry, root, seen, baked)
    return found + _tree_problems(root)


def _edit_manifest(root: Path, edit) -> None:
    """Rewrite stacks.json in a broken copy after applying `edit` to the parsed document."""
    manifest = json.loads((root / "stacks.json").read_text(encoding="utf-8"))
    edit(manifest)
    (root / "stacks.json").write_text(json.dumps(manifest), encoding="utf-8")


def _first_file(root: Path) -> str:
    """The first catalog entry's stack document (repo-relative)."""
    return json.loads((root / "stacks.json").read_text(encoding="utf-8"))["stacks"][0]["file"]


def _self_test(root: Path) -> None:
    """Breaks copies of the checkout one way each and asserts every break is refused by name."""
    assert problems(root) == [], problems(root)
    cases = {
        "missing file": lambda r: (r / "tech_stacks" / "nextjs-flask.md").unlink(),
        "duplicate id": lambda r: (r / "stacks.json").write_text(
            (r / "stacks.json").read_text(encoding="utf-8").replace('"blazor-dotnet"', '"angular-dotnet"', 1), encoding="utf-8"),
        "bad schema_version": lambda r: (r / "stacks.json").write_text(
            (r / "stacks.json").read_text(encoding="utf-8").replace('"schema_version": 1', '"schema_version": 9'), encoding="utf-8"),
        "missing guidance": lambda r: (r / "node" / "guidance.md").unlink(),
        "stamp removed": lambda r: (r / "python" / "ruff.toml").write_text("line-length = 100\n", encoding="utf-8"),
        "no stacks.json": lambda r: (r / "stacks.json").unlink(),
        "not JSON": lambda r: (r / "stacks.json").write_text("{", encoding="utf-8"),
        "not an object": lambda r: (r / "stacks.json").write_text("[]", encoding="utf-8"),
        "empty stacks": lambda r: _edit_manifest(r, lambda m: m.update(stacks=[])),
        "entry not an object": lambda r: _edit_manifest(r, lambda m: m["stacks"].__setitem__(0, "x")),
        "bad id": lambda r: _edit_manifest(r, lambda m: m["stacks"][0].update(id="Bad Id")),
        "ui not a bool": lambda r: _edit_manifest(r, lambda m: m["stacks"][0].update(ui="yes")),
        "file outside": lambda r: _edit_manifest(r, lambda m: m["stacks"][0].update(file="../x.md")),
        "no title": lambda r: (r / _first_file(r)).write_text("no heading here\n", encoding="utf-8"),
        "required file": lambda r: (r / "agents-md" / "AGENTS.md").unlink(),
        "stamped file missing": lambda r: (r / "python" / "mypy.ini").unlink(),
    }
    expect = {"missing file": "does not exist", "duplicate id": "duplicate id", "bad schema_version": "schema_version",
              "missing guidance": "node/guidance.md", "stamp removed": "python/ruff.toml",
              "no stacks.json": "stacks.json is missing", "not JSON": "not valid JSON", "not an object": "must be an object",
              "empty stacks": "non-empty", "entry not an object": "stacks[0] must be an object", "bad id": "must match",
              "ui not a bool": "ui must be true or false", "file outside": "must be a path under tech_stacks/",
              "no title": "title heading", "required file": "agents-md/AGENTS.md is missing",
              "stamped file missing": "python/mypy.ini is missing"}
    for name, breaker in cases.items():
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "stacks"
            shutil.copytree(root, copy, ignore=shutil.ignore_patterns(".git"))
            breaker(copy)
            found = problems(copy)
            assert any(expect[name] in p for p in found), (name, found)
            print(f"self-test: {name} -> refused: {found[0]}")
    _self_test_runtimes(root)
    print("self-test: ok")


def _self_test_runtimes(root: Path) -> None:
    """`runtimes` shape errors are refused; a valid one passes; with --baked, an unbaked major is refused."""
    baked = {"dotnet": ["11", "10"], "node": ["26", "24"], "python": ["3.15", "3.14"]}
    runs = {
        "unknown runtime": ({"go": "1"}, None, "not a runtime the sandbox installs"),
        "minor, not major": ({"node": "26.1"}, None, "must be a major version string"),
        "python 2": ({"python": "2.7"}, None, "must be a major version string"),
        "number, not string": ({"dotnet": 11}, None, "must be a major version string"),
        "empty object": ({}, None, "non-empty object"),
        "not baked": ({"node": "22"}, baked, "is not baked into the toolchain"),
    }
    for name, (runtimes, baked_set, expected) in [*runs.items(), ("valid", ({"node": "26", "python": "3.15"}, baked, ""))]:
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "stacks"
            shutil.copytree(root, copy, ignore=shutil.ignore_patterns(".git"))
            manifest = json.loads((copy / "stacks.json").read_text(encoding="utf-8"))
            manifest["stacks"][0]["runtimes"] = runtimes
            (copy / "stacks.json").write_text(json.dumps(manifest), encoding="utf-8")
            found = problems(copy, baked_set)
            if not expected:
                assert found == [], (name, found)
                continue
            assert any(expected in p for p in found), (name, found)
            print(f"self-test: runtimes {name} -> refused: {found[0]}")


if __name__ == "__main__":
    args = sys.argv[1:]
    here = Path(__file__).resolve().parents[1]
    if args[:1] == ["--self-test"]:
        _self_test(here)
        sys.exit(0)
    baked_set = None
    if "--baked" in args:
        at = args.index("--baked")
        baked_set = json.loads(Path(args[at + 1]).read_text(encoding="utf-8"))["runtimes"]
        del args[at:at + 2]
    root = Path(args[0]) if args else here
    issues = problems(root, baked_set)
    for issue in issues:
        print(issue)
    print("valid" if not issues else f"{len(issues)} problem(s)")
    sys.exit(1 if issues else 0)
