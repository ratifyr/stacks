#!/usr/bin/env python3
"""Release notes for a `v*` tag, the body of its GitHub Release (.github/workflows/release.yml writes it on each
tag push): the tag's own message, the commits since the previous `v*` tag with dependency updates apart, and every
CVE or GHSA id those commits name (the OpenSSF release_notes and release_notes_vulns criteria).

Reads on stdin the tag's message, then one record per commit (author, subject and body split by \\x1f), each record
ended by \\x1e, as release.yml's git commands write them; prints Markdown.

    python3 scripts/release_notes.py < records
    python3 scripts/release_notes.py --self-test
"""

from __future__ import annotations

import re
import sys

ADVISORY = re.compile(r"\b(?:CVE-\d{4}-\d{4,}|GHSA(?:-[a-z0-9]{4}){3})\b")
NO_ADVISORY = "No change in this release names a publicly known vulnerability (a CVE or GHSA id)."
FIELD, RECORD = "\x1f", "\x1e"


def parse(text: str) -> tuple[str, list[tuple[str, str, str]]]:
    """(the tag's message, its commits as (author, subject, body)) from release.yml's records. Pure."""
    message, *records = text.split(RECORD)
    commits = [r.strip("\n").split(FIELD) for r in records if r.strip()]
    return message, [(c[0], c[1], c[2] if len(c) > 2 else "") for c in commits]


def render(message: str, commits: list[tuple[str, str, str]]) -> str:
    """One release's notes. `commits`: (author, subject, body), newest first; a Renovate author's commits are the
    dependency updates. Pure."""
    own = [subject for author, subject, _ in commits if "renovate" not in author.lower()]
    deps = [subject for author, subject, _ in commits if "renovate" in author.lower()]
    ids = sorted(set(ADVISORY.findall("\n".join([message, *(f"{s}\n{b}" for _, s, b in commits)]))))
    out = [message.strip(), ""]
    for heading, subjects in (("Changes", own), ("Dependency updates", deps)):
        if subjects:
            out += [f"## {heading}", "", *(f"- {s}" for s in subjects), ""]
    out += ["## Security", "", f"Vulnerabilities these changes fix or name: {', '.join(ids)}." if ids else NO_ADVISORY]
    return "\n".join(out) + "\n"


def _self_test() -> None:
    """Fixed records through parse and render: the sections, the Renovate split and the advisory ids."""
    records = (
        "stacks v1.2.0: a summary\n\n" + RECORD
        + f"Andy{FIELD}Python stack on ruff 0.17{FIELD}{RECORD}\n"
        + f"ratifyr-renovate[bot]{FIELD}Update dependency next to v16.1.2 [SECURITY]{FIELD}"
        + f"Fixes CVE-2026-1234 and GHSA-abcd-ef12-3456.\n{RECORD}\n"
        + f"Andy{FIELD}Pin the base image{FIELD}Also CVE-2026-1234.{RECORD}\n"
    )
    text = render(*parse(records))
    assert text.startswith("stacks v1.2.0: a summary\n\n## Changes\n\n- Python stack on ruff 0.17\n- Pin the base image\n")
    assert "## Dependency updates\n\n- Update dependency next to v16.1.2 [SECURITY]\n" in text
    assert text.endswith("fix or name: CVE-2026-1234, GHSA-abcd-ef12-3456.\n"), text
    assert parse(f"m{RECORD}a{FIELD}s{RECORD}") == ("m", [("a", "s", "")])
    bare = render(*parse("stacks v1.0.0\n"))
    assert "## Changes" not in bare and "## Dependency updates" not in bare and bare.endswith(NO_ADVISORY + "\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        _self_test()
        print("release_notes self-test ok")
    elif len(sys.argv) == 1:
        sys.stdout.write(render(*parse(sys.stdin.read())))
    else:
        raise SystemExit(__doc__)
