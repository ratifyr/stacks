# Contributing

Contributions are welcome under the MIT license of this repository.

**Developer Certificate of Origin.** Every commit must be signed off (`git commit -s`), certifying the
[Developer Certificate of Origin 1.1](https://developercertificate.org/): you wrote the change or
otherwise have the right to submit it under this repository's license.

Before opening a pull request:

1. `python3 scripts/validate.py` prints `valid`, and `python3 scripts/validate.py --self-test` passes.
2. A changed stamped file (`dotnet/Directory.Build.props`, `python/ruff.toml`, `python/mypy.ini`)
   bumps its `aidw-template-version` stamp.
3. A new stack gets a new, permanent `id`; existing ids are never renamed or reused.
4. Scaffold and build commands use only the toolchain ratifyr's sandbox ships (see README).
