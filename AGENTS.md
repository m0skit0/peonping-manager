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
2. Set the version in `pyproject.toml` and update [CHANGELOG.md](CHANGELOG.md).
3. Before tagging, run the tests and packaging checks from an environment with the project installed:

   ```sh
   python -m pip install build twine
   python -m unittest discover -s tests
   python -m build
   python -m twine check dist/*
   python scripts/check_distribution.py dist wheel
   python scripts/check_distribution.py dist sdist
   ```

   Use a clean `dist/` directory so it contains only the intended version.
4. Push `main`, then tag the release commit as `v<version>` (for example, `git tag v0.1.1`) and push the tag (`git push origin v0.1.1`). The tag must match the package version without the `v`.
5. GitHub Actions runs tests and checks both built distributions before attaching them to a GitHub Release. It rejects a mismatched tag or a commit not reachable from `main` and marks prereleases accordingly. Confirm the release contains both a wheel and a source archive, and review its generated notes against `CHANGELOG.md`.

For release candidates, use Python-compatible versions such as `0.2.0rc1` and matching tags such as `v0.2.0rc1`.

The workflow creates a new release and does not replace an existing one. If it fails, investigate the Actions logs and rerun it when appropriate; do not move an already published release tag.
