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
# A stack's samples/<id>/: the start file (appscan.json) the build stage copies into a generated repo and the
# CI workflow (ci.yml) ratifyr writes there as .github/workflows/ratifyr.yml. Both or neither.
SAMPLE_FILES = ("appscan.json", "ci.yml")
APP_SCHEMA = "https://raw.githubusercontent.com/ratifyr/images/main/appscan/src/appscan/schema/app-1.json"
# The first line of every ci.yml: ratifyr rewrites the workflow only while it is there.
CI_MARKER = "# ratifyr-managed:"
# The workflow ratifyr writes into a repository built on no stack sample: the code scan and its badges only (no
# app scan: how such a repository installs its dependencies is unknown). Optional; checked like a sample's ci.yml.
CODE_WORKFLOW = "github/ratifyr-code.yml"
USES_RE = re.compile(r"^\s*-?\s*uses:\s*(\S+)")
PINNED_ACTION_RE = re.compile(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}")
IMAGE_RE = re.compile(r"ghcr\.io/[\w./-]+(?:[@:][\w:.-]+)?")
PINNED_IMAGE_RE = re.compile(r"ghcr\.io/[\w./-]+@sha256:[0-9a-f]{64}")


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
    if (root / CODE_WORKFLOW).is_file():
        found += _ci_problems(CODE_WORKFLOW, root / CODE_WORKFLOW)
    return found + [p for rel in STAMPED_FILES if (p := _stamped_problem(root, rel))]


def _start_file_problems(rel: str, path: Path) -> list[str]:
    """A sample start file: JSON naming the appscan app schema, some processes, no config names, and no routes
    or anonymous list (the platform writes those for the app it generated)."""
    try:
        app = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"{rel} is not valid JSON: {exc}"]
    if not isinstance(app, dict):
        return [f"{rel} must be an object"]
    found = [] if app.get("$schema") == APP_SCHEMA else [f"{rel}: $schema must be {APP_SCHEMA}"]
    if not isinstance(app.get("processes"), dict) or not app["processes"]:
        found.append(f"{rel}: processes must be a non-empty object")
    found += [f"{rel}: a sample holds no {key} (the platform writes it)" for key in ("routes", "anonymous") if key in app]
    if app.get("config", []) != []:
        found.append(f"{rel}: config must be [] (an app adds the names it needs)")
    return found


def _ci_problems(rel: str, path: Path) -> list[str]:
    """A sample CI workflow: the marker line first, every action pinned to a commit and every image to a digest."""
    lines = path.read_text(encoding="utf-8").splitlines()
    found = [] if lines and lines[0].startswith(CI_MARKER) else [f"{rel}: the first line must start with '{CI_MARKER}'"]
    for number, line in enumerate(lines, 1):
        uses = USES_RE.match(line)
        if uses and not PINNED_ACTION_RE.fullmatch(uses.group(1)):
            found.append(f"{rel}:{number}: action {uses.group(1)} must be pinned to a 40-hex commit sha")
        found += [f"{rel}:{number}: image {ref} must be pinned by @sha256 digest"
                  for ref in IMAGE_RE.findall(line) if not PINNED_IMAGE_RE.fullmatch(ref)]
    return found


def _sample_problems(root: Path, sid: str) -> list[str]:
    """One stack's samples/<id>/: both files or neither, each well-formed."""
    rels = [f"samples/{sid}/{name}" for name in SAMPLE_FILES]
    present = [(root / rel).is_file() for rel in rels]
    if not any(present):
        return []
    found = [f"{rel} is missing (a stack's samples hold both {' and '.join(SAMPLE_FILES)})"
             for rel, there in zip(rels, present) if not there]
    if present[0]:
        found += _start_file_problems(rels[0], root / rels[0])
    if present[1]:
        found += _ci_problems(rels[1], root / rels[1])
    return found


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
    for sid in sorted(seen):
        found += _sample_problems(root, sid)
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
    _self_test_samples(root)
    print("self-test: ok")


def _edit_file(root: Path, rel: str, edit) -> None:
    """Rewrite <rel> in a broken copy: `edit` maps its text to the new text."""
    path = root / rel
    path.write_text(edit(path.read_text(encoding="utf-8")), encoding="utf-8")


def _edit_sample(root: Path, name: str, edit) -> None:
    """Rewrite samples/nextjs-dotnet/<name> in a broken copy (_edit_file)."""
    _edit_file(root, f"samples/nextjs-dotnet/{name}", edit)


def _edit_start_file(root: Path, edit) -> None:
    """Rewrite the nextjs-dotnet sample start file after applying `edit` to the parsed document."""
    def change(text: str) -> str:
        """The start file's text with `edit` applied."""
        app = json.loads(text)
        edit(app)
        return json.dumps(app)
    _edit_sample(root, "appscan.json", change)


def _self_test_samples(root: Path) -> None:
    """A broken sample is refused by name: half a pair, a start file that is not the platform's to ship, a
    workflow without its marker or with an unpinned action or image."""
    cases = {
        "half a pair": (lambda r: (r / "samples" / "nextjs-dotnet" / "ci.yml").unlink(), "ci.yml is missing"),
        "start file not JSON": (lambda r: _edit_sample(r, "appscan.json", lambda t: "{"), "is not valid JSON"),
        "start file not an object": (lambda r: _edit_sample(r, "appscan.json", lambda t: "[]"), "must be an object"),
        "other schema": (lambda r: _edit_start_file(r, lambda a: a.update({"$schema": "x"})), "$schema must be"),
        "no processes": (lambda r: _edit_start_file(r, lambda a: a.update(processes={})), "processes must be"),
        "routes": (lambda r: _edit_start_file(r, lambda a: a.update(routes=[{"path": "/"}])), "holds no routes"),
        "config names": (lambda r: _edit_start_file(r, lambda a: a.update(config=[{"name": "X"}])), "config must be []"),
        "no marker": (lambda r: _edit_sample(r, "ci.yml", lambda t: t.split("\n", 1)[1]), "first line must start"),
        "action by tag": (lambda r: _edit_sample(r, "ci.yml", lambda t: re.sub(r"checkout@[0-9a-f]{40}", "checkout@v7", t)),
                          "actions/checkout@v7 must be pinned"),
        "image by tag": (lambda r: _edit_sample(r, "ci.yml", lambda t: re.sub(r"codescan@sha256:[0-9a-f]{64}", "codescan:latest", t)),
                         "ghcr.io/ratifyr/codescan:latest must be pinned"),
        "code workflow action by tag": (lambda r: _edit_file(r, CODE_WORKFLOW, lambda t: re.sub(r"checkout@[0-9a-f]{40}", "checkout@v7", t)),
                                        f"{CODE_WORKFLOW}:"),
        "code workflow without marker": (lambda r: _edit_file(r, CODE_WORKFLOW, lambda t: t.split("\n", 1)[1]),
                                         f"{CODE_WORKFLOW}: the first line must start"),
    }
    for name, (breaker, expected) in cases.items():
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "stacks"
            shutil.copytree(root, copy, ignore=shutil.ignore_patterns(".git"))
            breaker(copy)
            found = problems(copy)
            assert any(expected in p for p in found), (name, found)
            print(f"self-test: sample {name} -> refused: {found[0]}")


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
