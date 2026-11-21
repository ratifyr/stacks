## JavaScript / TypeScript

If this repository has no ESLint setup of its own, the pipeline lints it with a pipeline-owned
config (baked into the CI sandbox, never written into this repo) at `eslint --max-warnings=0`
strictness, plus a strict `tsc --noEmit` -- a lint warning or a type error is a build failure,
not advice. A repository that ships its own ESLint config keeps its own lint contract instead.
