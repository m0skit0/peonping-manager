# Peon Ping Manager plan

## Next phase: packaging and GitHub Releases

1. [x] Prepare package metadata, including the project description, README, and GPL-3.0 license, and verify that the package builds as a wheel and source distribution.
2. [x] Test installation and the `peonping-manager` entry point from a built distribution in a clean environment.
3. [x] Add a GitHub Actions workflow that runs tests, builds distributions, and publishes them as assets on a GitHub Release when a version tag is pushed.
4. [x] Document how to install a release and how to create one, including keeping the package version and release tag in sync.

The workflow must still be verified on GitHub, including the first tagged release.

- [ ] Review GitHub Actions workflow triggers.
- [ ] Conduct a code review.

## Project page

- [ ] Add screenshots to the GitHub project page.
- [ ] Add links to the Peon Ping website in the README.

## Outside the first release

Per-sound installation or removal, per-sound enable/disable, audio playback/preview, rotation or binding management, bulk operations, and pack authoring.

- Right-click context menus for available options.
- Filter and group packs by theme (for example, Overwatch).
