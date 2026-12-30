# ratifyr stacks

[![validate](https://github.com/ratifyr/stacks/actions/workflows/validate.yml/badge.svg)](https://github.com/ratifyr/stacks/actions/workflows/validate.yml)
[![CodeQL](https://github.com/ratifyr/stacks/actions/workflows/codeql.yml/badge.svg)](https://github.com/ratifyr/stacks/security/code-scanning)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/ratifyr/stacks/badge)](https://scorecard.dev/viewer/?uri=github.com/ratifyr/stacks)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/19044/badge)](https://www.bestpractices.dev/projects/19044)
[![Code Health](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fratifyr%2Fstacks%2Fbadges%2Fbadges%2Fhealth.json)](https://github.com/ratifyr/stacks/actions/workflows/quality.yml)
[![security](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fratifyr%2Fstacks%2Fbadges%2Fbadges%2Fsecurity.json)](https://github.com/ratifyr/stacks/actions/workflows/quality.yml)
[![maintainability](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fratifyr%2Fstacks%2Fbadges%2Fbadges%2Fmaintainability.json)](https://github.com/ratifyr/stacks/actions/workflows/quality.yml)
[![complexity](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fratifyr%2Fstacks%2Fbadges%2Fbadges%2Fcomplexity.json)](https://github.com/ratifyr/stacks/actions/workflows/quality.yml)
[![duplication](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fratifyr%2Fstacks%2Fbadges%2Fbadges%2Fduplication.json)](https://github.com/ratifyr/stacks/actions/workflows/quality.yml)
[![coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fratifyr%2Fstacks%2Fbadges%2Fbadges%2Fcoverage.json)](https://github.com/ratifyr/stacks/actions/workflows/quality.yml)
[![License: MIT](https://img.shields.io/github/license/ratifyr/stacks)](LICENSE)

The tech-stack templates [ratifyr](https://github.com/ratifyr/ratifyr) copies into the repositories it
builds: one document per stack, the convention files written into a generated repository, and the
`AGENTS.md` paragraphs for each language ecosystem. MIT-licensed, so everything here that lands in
your repository is yours to keep, change and ship.

**Naming.** The repository is `ratifyr/stacks`; a checkout directory is `stacks/`. There is no
repository called `ratifyr-stacks`.

## What each file is for

| Path | Used by ratifyr for |
|---|---|
| `stacks.json` | The catalog: one entry per stack (`id`, `file`, `ui`, optional `runtimes`). The picker lists these. |
| `tech_stacks/<id>.md` | The stack document shown in the tech-stack picker, editable before approval, then written to `.ai-dev-workflow/tech-stack.md` in the target repository. Its first `# ` heading is the title the picker shows. |
| `agents-md/AGENTS.md` | The `AGENTS.md` written into a new repository. |
| `github/copilot-instructions.md` | `.github/copilot-instructions.md` for GitHub Copilot. |
| `github/ratifyr-code.yml` | The CI workflow ratifyr writes as `.github/workflows/ratifyr.yml` into a repository built on no stack sample: codescan on every push and pull request and the code badges on the `badges` branch. No appscan: how such a repository installs its dependencies is unknown, so its running app is scanned in ratifyr's own run only. Pinned and marked like a sample's `ci.yml`. |
| `playwright/playwright.config.ts` | The Playwright config the end-to-end stage gives the model as the reference shape. |
| `dotnet/Directory.Build.props` | Written at a .NET solution root: analyzers and build rules. |
| `python/ruff.toml`, `python/mypy.ini` | Written at a Python project root: lint and typing rules. |
| `<key>/guidance.md` (`dotnet`, `node`, `python`, `design`) | The paragraph appended to the target repository's `AGENTS.md` for that ecosystem. |
| `dotnet/previous-guidance/*.md` | Earlier versions of a paragraph, so a repository onboarded earlier gets the paragraph replaced in place instead of a second copy. |
| `samples/<id>/appscan.json` | The stack's start file: how each process builds and starts, dev and prod ([schema](https://raw.githubusercontent.com/ratifyr/images/main/appscan/src/appscan/schema/app-1.json)). The build stage copies it to the target repository's root and changes only what that app differs in. ratifyr's end-to-end stage and the appscan Action both boot the app from it. No `routes`, `anonymous` or config names here: the platform and the app add those. |
| `samples/<id>/ci.yml` | The CI workflow ratifyr writes into the target repository as `.github/workflows/ratifyr.yml`: codescan and appscan on every push and pull request, and the README badges kept current on the `badges` branch. Actions are pinned by commit and images by digest; its first line marks it as ratifyr's, and deleting that line makes the file the repository's own. A stack has both sample files or neither. |
| `scripts/validate.py` | Checks `stacks.json` against the files (CI runs it on every PR and tag). |

The guidance paragraphs moved here from ratifyr's agent (`agent/src/preflight_nodes.py`), byte for
byte:

| File | Came from |
|---|---|
| `dotnet/guidance.md` | `_DOTNET.guidance` |
| `dotnet/previous-guidance/before-v4.md` | `_DOTNET.previous_guidance[0]` (the paragraph before template v4) |
| `node/guidance.md` | `_NODE.guidance` |
| `python/guidance.md` | `_PYTHON.guidance` |
| `design/guidance.md` | `_DESIGN.guidance` (appended once the target repository has a `design/` folder) |

Which ecosystems exist (.NET, JavaScript/TypeScript, Python, plus the design paragraph) is decided by
the agent. A fork can change every file and paragraph; adding a fourth ecosystem such as Java or Go is
an agent change.

## Rules for changing a file

- **A stack `id` is stable forever.** It is stamped into every session's approved tech stack. Add new
  ids; never rename or reuse one.
- **`ui`** says whether the stack has a user interface (end-to-end tests and screenshots run for UI
  stacks). It replaces guessing from the id.
- **`runtimes`** (optional) names the runtime majors a stack targets, as strings:
  `{"dotnet": "11", "node": "26", "python": "3.15"}`, each key optional. Name one only when the stack
  document itself pins it; the five stacks here target whatever the toolchain defaults to, so they
  name none. `scripts/validate.py --baked <file>` and ratifyr's startup check compare it with the
  toolchain's baked set (ratifyr ships it as `agent/src/sandbox/baked-runtimes.json`), so a stack
  can never silently target a dropped runtime: ratifyr refuses a key it cannot install at all and
  warns about a major it would install on demand.
- **The version stamp.** `dotnet/Directory.Build.props`, `python/ruff.toml` and `python/mypy.ini`
  carry the line `DO NOT MODIFY THIS FILE DURING FEATURE WORK` and an `aidw-template-version: N`
  stamp. ratifyr rewrites the copy in a target repository only when the bundled stamp is higher, so
  **any change to one of these files must bump its stamp**, or repositories onboarded earlier never
  receive it. Keep both lines.
- **Stack documents** have no fixed heading contract (ratifyr reports a missing field honestly), but
  the five here share these sections, and a new one should too: Overview, Stack facts, Repository
  layout, Package managers, Scaffolding commands, Build & run commands, Testing, Conventions,
  Authentication, Security headers, Observability.
- **Scaffold and build commands run inside ratifyr's sandbox image**, so they may only use the
  toolchain it ships (below). A fork that needs more tools builds its own sandbox
  `FROM ghcr.io/ratifyr/ratifyr-sandbox@sha256:…` and adds them with `apt-get install`.

## The sandbox toolchain

> The toolchain image carries the two newest GA majors of each runtime — .NET, Node.js and Python —
> and defaults to the newest. A new major is added on its GA day (never a preview or RC); the major
> two back leaves the image in the same change and stays available on demand. A repository selects
> its runtime with the file its ecosystem already uses (`global.json`; `.nvmrc`, `.node-version`,
> `.tool-versions`, `mise.toml` or `package.json` `engines`; `.python-version` or `requires-python`).
> A version that is not in the image but still supported by its vendor is installed at session start
> from the vendor and cached on the host. Frameworks and their CLIs (Angular, Next.js, Vite, Nuxt,
> Astro, Expo, TypeScript, Prettier …) are not part of the image: they are the project's own npm
> dependencies at the version its lockfile says, and scaffolding runs `npx -p <package>@latest`.

The exact versions of every tool in a given image are listed in `SUPPORTED-TOOLCHAINS.md` in
[`ratifyr/images`](https://github.com/ratifyr/images), generated from that image's lock.

## Forking for your own stacks

1. Fork this repository (or create your own with the same layout).
2. Replace, add or delete stacks: one `tech_stacks/<id>.md` per stack and one `stacks.json` entry
   each, with a new `id` that is stable from then on. Keep at least one stack.
3. Change the convention files and paragraphs as you like; bump the stamp on any stamped file you
   change.
4. Run `python3 scripts/validate.py` (and `python3 scripts/validate.py --self-test`) until it prints
   `valid`; add `--baked <ratifyr's agent/src/sandbox/baked-runtimes.json>` when a stack names
   `runtimes`. ratifyr runs the same checks at startup and refuses to start on a broken checkout.
5. Point ratifyr at your fork, either way:

| Way | How |
|---|---|
| Baked into your agent image | `docker build --build-arg TEMPLATES_REPO=https://github.com/acme/stacks.git --build-arg TEMPLATES_REF=v3 agent/` |
| Mounted, no rebuild | compose `volumes: ["./stacks:/app/templates:ro"]` (on Azure, an Azure Files mount), with `AIDW_TEMPLATES_DIR` left at its default `templates` — or set `AIDW_TEMPLATES_DIR` to wherever you mount it |

Validate a checkout with the exact checks the agent uses (once ratifyr's public agent image exists):
`docker run --rm -v "$PWD:/stacks:ro" ghcr.io/ratifyr/ratifyr-agent:<tag> python -m src.templates_check /stacks`.

## License

MIT, see `LICENSE`. Files ratifyr copies from here into a generated repository are under this MIT
license, never under the ratifyr License. Packages a stack file references (NuGet analyzers, npm and
PyPI packages) are restored by your own build under their own licenses.
