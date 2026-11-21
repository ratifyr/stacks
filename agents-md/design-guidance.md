## Design system

`DESIGN.md` at the repository root is normative: the app's colors, typography and brand assets come
from it. The platform generates `design/tokens.css` (CSS custom properties and `@font-face` rules)
and `design/assets/` (logo, favicon, fonts) from it on every run.

- The running app must load the tokens, through a copy: a bundler refuses a path outside the app's
  root. Copy `design/tokens.css` and `design/assets/` together into the app's own source tree and
  import the copy from there (Next.js, Angular); Blazor copies both to `wwwroot/design/`. Keep the
  copy byte-identical, with `assets/` next to it: its `url("./assets/...")` references resolve there.
- Brand files must be reachable signed out: exclude them from any auth matcher or proxy.
- Colors only via `var(--color-*)`, or `color-mix()` of those tokens with `black`, `white` or
  `transparent`. No literal color anywhere else.
- Serve brand assets byte-identical, with no image optimizer: no resizing, re-encoding or inlining
  through a transform.
- Never edit anything under `design/`: it is regenerated from `DESIGN.md`.
