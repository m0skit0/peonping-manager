# Project guidance

See [README.md](README.md) for project usage and [PLAN.md](PLAN.md) for the implementation plan.

## Versioning

Use Semantic Versioning (`MAJOR.MINOR.PATCH`). The intended first release is `0.1.0`.

Before 1.0:

- Increment the patch version for backwards-compatible bug fixes.
- Increment the minor version for new functionality or potentially breaking changes. Highlight breaking changes in the release notes.
- Release `1.0.0` when the project is stable enough to support a predictable interface.

After 1.0, increment the major version for breaking changes, the minor version for backwards-compatible features, and the patch version for backwards-compatible fixes.

Consider CLI arguments, configuration formats, supported Python versions, and user-visible behavior that people may rely on when assessing compatibility. Internal Python modules are not a public API unless explicitly designated as such.

## Releases

1. Develop on `develop`, then merge release-ready changes into `main`.
2. Set the version in `pyproject.toml` and update the release notes.
3. Tag the release commit on `main` as `v<version>` (for example, `v0.1.0`), matching the package version without the `v`.
4. Use GitHub Actions to run tests, build a wheel and source distribution, and attach them to a GitHub Release.

For release candidates, use Python-compatible versions such as `0.2.0rc1` and matching tags such as `v0.2.0rc1`. Complete the packaging and clean-install checks in `PLAN.md` before the first release.
